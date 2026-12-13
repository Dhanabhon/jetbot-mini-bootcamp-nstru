"""Offline sign learning. Freeze ResNet18, train only a small six-class softmax head."""
import hashlib
import os
import time

import cv2
import numpy as np

from . import cnn
from .signs import LABELS

NAMES = tuple(label.lower() for label in LABELS) + ("none",)


class Features:
    def __init__(self, demo):
        self.demo = demo
        self.encoder = None

    def __call__(self, frame):
        if self.demo:
            return cv2.resize(frame[:150], (16, 12), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()/255
        import torch
        if self.encoder is None:
            weights = os.path.join(cnn.MODEL_DIR, cnn.WEIGHTS_NAME)
            with open(weights, "rb") as f:
                digest = hashlib.sha256()
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != "f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec":
                raise ValueError("ไฟล์ ResNet18 ไม่ตรงกับชุดติดตั้ง")
            self.device = cnn._device()
            model = cnn.resnet18(len(NAMES), weights)
            self.encoder = torch.nn.Sequential(*list(model.children())[:-1]).eval().to(self.device)
            self.mean = torch.tensor(cnn.MEAN, device=self.device).view(3, 1, 1)
            self.std = torch.tensor(cnn.STD, device=self.device).view(3, 1, 1)
        rgb = cv2.cvtColor(cv2.resize(frame, (cnn.INPUT_SIZE, cnn.INPUT_SIZE)), cv2.COLOR_BGR2RGB)
        with torch.no_grad():
            x = torch.from_numpy(rgb).to(self.device).permute(2, 0, 1).float()/255
            return self.encoder(((x-self.mean)/self.std).unsqueeze(0)).cpu().numpy().ravel()


def normalize(x, center):
    x = x - center
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-6)


def softmax(x):
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def fit(folder, features, epochs, rate, augment, stop, report):
    rng = np.random.RandomState(42)
    train, valid = [], []
    for i, name in enumerate(NAMES):
        files = sorted((folder / name).glob("*.jpg"))
        rng.shuffle(files)
        split = max(1, len(files)//5)
        valid.extend((path, i) for path in files[:split])
        train.extend((path, i) for path in files[split:])
    total = len(train) + len(valid)
    vectors, labels = [], []
    for n, (path, label) in enumerate(valid + train):
        if stop.is_set():
            return
        frame = cv2.imread(str(path))
        if frame is None:
            raise ValueError("เปิดภาพไม่ได้ในกลุ่ม " + NAMES[label])
        vectors.append(features(frame))
        labels.append(label)
        if augment and n >= len(valid):
            # Brightness only. Mirroring an arrow would reverse its meaning.
            vectors.append(features(cv2.convertScaleAbs(frame, alpha=rng.uniform(.72, 1.25))))
            labels.append(label)
        report(dict(images=n+1, total=total))
    k = len(valid)
    x = np.stack(vectors)
    center = x[k:].mean(0)
    x = normalize(x, center)
    y = np.asarray(labels)
    targets = np.eye(len(NAMES), dtype=np.float32)[y]
    w = np.zeros((x.shape[1], len(NAMES)), dtype=np.float32)
    start = time.monotonic()
    best, saved = -1, None
    for epoch in range(1, epochs+1):
        order = rng.permutation(len(x)-k) + k
        for j in range(0, len(order), 8):
            if stop.is_set():
                return
            batch = order[j:j+8]
            error = softmax(x[batch] @ w) - targets[batch]
            w -= (rate / len(batch)) * (x[batch].T @ error)
        scores = softmax(x @ w)
        accuracy = float((scores[:k].argmax(1) == y[:k]).mean())
        loss = float(-np.log(np.maximum(scores[np.arange(k, len(y)), y[k:]], 1e-8)).mean())
        if accuracy >= best:
            best, saved = accuracy, w.copy()
        report(dict(epoch=epoch, accuracy=accuracy, loss=loss,
                    left=round((time.monotonic()-start)*(epochs-epoch)/epoch)))
    return dict(center=center, weights=saved, accuracy=best, count=total, validation=k)


def save(path, result):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as f:
        np.savez(f, **result)
    os.replace(str(tmp), str(path))


def load(path, demo):
    with np.load(str(path), allow_pickle=False) as f:
        center, weights = f["center"], f["weights"]
        if center.shape != (576 if demo else 512,) or weights.shape != (center.size, len(NAMES)):
            raise ValueError("ขนาดโมเดลไม่ตรงกับเครื่อง")
        if not np.isfinite(weights).all() or not np.isfinite(center).all():
            raise ValueError("ข้อมูลโมเดลไม่สมบูรณ์")
        return dict(center=center, weights=weights, accuracy=float(f["accuracy"]),
                    count=int(f["count"]), validation=int(f["validation"]))
