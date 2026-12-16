"""Offline sign learning. Freeze ResNet18, train only a small six-class softmax head."""
import hashlib
import os
import time

import cv2
import numpy as np

from . import cnn
from .signs import LABELS, STUDIO_CONFIG, sign_features

NAMES = tuple(label.lower() for label in LABELS) + ("none",)


FULL = "full-v1"
CROP = "sign-v2"


def model_input(frame, method, feature):
    # A no-sign negative is still needed for training. Racing also requires a box.
    if method == FULL or feature is None:
        return frame
    x, y, w, h = feature.box
    dx, dy = round(w * .08), round(h * .08)
    return frame[max(0, y-dy):y+h+dy, max(0, x-dx):x+w+dx]


def split_photos(files):
    """Keep a contiguous recent block per class, never split a tied timestamp."""
    ordered = sorted((p.stat().st_mtime_ns, p) for p in files)
    if len(ordered) < 2:
        raise ValueError("เก็บภาพให้ครบทุกกลุ่มก่อนฝึก")
    target = len(ordered) - max(1, len(ordered)//5)
    cuts = [i for i in range(1, len(ordered)) if ordered[i-1][0] != ordered[i][0]]
    # Some USB filesystems discard all capture times. Flag the fallback in the UI.
    cut = min(cuts, key=lambda i: abs(i-target)) if cuts else target
    paths = [p for _, p in ordered]
    return paths[:cut], paths[cut:], not cuts


def variation(image, rng):
    # Keep handedness. Tilts and small changes in viewing distance preserve the label.
    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D(((w-1)/2., (h-1)/2.), rng.uniform(-7, 7), rng.uniform(.91, 1.07))
    tilted = cv2.warpAffine(image, matrix, (w, h), borderMode=cv2.BORDER_REPLICATE)
    return cv2.convertScaleAbs(tilted, alpha=rng.uniform(.72, 1.25))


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
            encoder = torch.nn.Sequential(*list(model.children())[:-1]).eval().to(self.device)
            self.mean = torch.tensor(cnn.MEAN, device=self.device).view(3, 1, 1)
            self.std = torch.tensor(cnn.STD, device=self.device).view(3, 1, 1)
            self.encoder = encoder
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
    train, valid, fallback = [], [], False
    for i, name in enumerate(NAMES):
        group = folder / name
        if group.is_symlink():
            raise ValueError("ตรวจโฟลเดอร์ภาพ " + name)
        before, after, tied = split_photos(p for p in group.glob("*.jpg") if not p.is_symlink() and p.is_file())
        fallback |= tied
        train.extend((path, i) for path in before)
        valid.extend((path, i) for path in after)
    total = len(train) + len(valid)
    report(dict(images=0, total=total))
    reading = time.monotonic()
    vectors, labels, lights = [], [], []
    for n, (path, label) in enumerate(valid + train):
        if stop.is_set():
            return
        frame = cv2.imread(str(path))
        if frame is None:
            raise ValueError("เปิดภาพไม่ได้ในกลุ่ม " + NAMES[label])
        if n >= len(valid):
            grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            lights.append(int(np.percentile(grey, 90)))
        image = model_input(frame, CROP, sign_features(frame, STUDIO_CONFIG))
        vectors.append(features(image))
        labels.append(label)
        if augment and n >= len(valid):
            vectors.append(features(variation(image, rng)))
            labels.append(label)
        report(dict(images=n+1, total=total,
                    readLeft=round((time.monotonic()-reading)*(total-n-1)/(n+1))))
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
    labels = (x[:k] @ saved).argmax(1)
    matrix = np.bincount(len(NAMES)*y[:k] + labels, minlength=len(NAMES)**2)
    return dict(center=center, weights=saved, accuracy=best, count=total, validation=k,
                light=int(np.median(lights)), method=CROP, fallback=fallback, matrix=matrix.reshape(len(NAMES), -1).tolist())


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
        method = str(f["method"].item()) if "method" in f else FULL
        if method not in (FULL, CROP):
            raise ValueError("ไม่รู้จักวิธีเตรียมภาพของโมเดล")
        result = dict(center=center, weights=weights, accuracy=float(f["accuracy"]),
                      count=int(f["count"]), validation=int(f["validation"]), method=method)
        if not 0 <= result["accuracy"] <= 1 or not 0 < result["validation"] <= result["count"]:
            raise ValueError("ข้อมูลผลฝึกไม่ถูกต้อง")
        if "light" in f and f["light"].shape == () and f["light"].dtype.kind in "iu":
            light = int(f["light"])
            if 1 <= light <= 255:
                result["light"] = light
        if "matrix" in f:
            m = f["matrix"]
            if (m.shape != (len(NAMES), len(NAMES)) or m.dtype.kind not in "iu" or
                    np.any(m < 0) or int(m.sum()) != result["validation"]):
                raise ValueError("ตารางผลฝึกไม่ถูกต้อง")
            result.update(matrix=m.tolist(), fallback=bool(f["fallback"]) if "fallback" in f else False)
        return result
