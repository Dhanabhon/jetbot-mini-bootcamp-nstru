"""Read-only, offline validation. Run python -m tools.check_studio_signs /path/to/signs."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile
import threading

import cv2
import numpy as np

from jetbot_nstru import sign_learning as ml
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.teacher import Teacher
from jetbot_nstru.signs import detect_sign, STUDIO_CONFIG


def folds(paths):
    """Keep each timestamp together. Each image is tested exactly once."""
    for name in ml.NAMES:
        group = sorted((p.stat().st_mtime_ns, p) for p in paths if p.parent.name == name)
        for i, (stamp, path) in enumerate(group):
            if i == 0 or stamp != group[i-1][0]:
                fold = i*5//len(group)
            yield path, fold


def metrics(title, records):
    raw = np.zeros((6, 6), dtype=int)
    accepted = np.zeros_like(raw)
    for path, label, result in records:
        y = ml.NAMES.index(path.parent.name)
        raw[y, label] += 1
        accepted[y, ml.NAMES.index(result.label.lower()) if result else 5] += 1
    correct = int(np.trace(accepted[:3, :3]))
    print(title, 'images', raw.sum(), 'top', raw.trace(), 'arrows', raw[:3].sum(),
          'top', raw[:3, :3].trace(), 'accepted correct', correct,
          'wrong', accepted[:3, :5].sum()-correct, 'skipped', accepted[:3, 5].sum())
    print('Top choices, then accepted (none includes abstentions)')
    print(raw)
    print(accepted, flush=True)


def check(root):
    paths = sorted(p for name in ml.NAMES for p in (root/name).glob('*.jpg') if not p.is_symlink())
    features = ml.Features(False)
    cache = {}

    def encode(image):
        key = (image.shape, hashlib.sha256(image.tobytes()).digest())
        if key not in cache:
            cache[key] = features(image)
        return cache[key]

    def read(panel, path):
        frame = cv2.imread(str(path))
        top = panel.predict(frame, panel.active).argmax()
        return path, top, panel.detect(frame, STUDIO_CONFIG)

    print('Columns', ml.NAMES)
    classic = []
    for path in paths:
        sign = detect_sign(cv2.imread(str(path)), STUDIO_CONFIG)
        classic.append((path, ml.NAMES.index(sign.label.lower()) if sign else 5, sign))
    metrics('Classic', classic)
    panel = Teacher(Context({}), root)
    panel.features = encode
    for slot in panel.models:
        panel.active = slot
        for mode in ('ai', 'hybrid'):
            panel.mode = mode
            metrics('Existing slot {} {} (may overlap training)'.format(slot, mode),
                    [read(panel, p) for p in paths])
    groups = dict(folds(paths))
    results = []
    for fold in range(5):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for name in ml.NAMES:
                (folder/name).mkdir()
            for p in paths:
                if groups[p] != fold:
                    shutil.copy2(str(p), str(folder/p.parent.name/p.name))
            panel = Teacher(Context({}), folder)
            panel.features = encode
            panel.models[1] = ml.fit(folder, encode, 30, .5, True, threading.Event(), lambda _: None)
            panel.active, panel.mode = 1, 'ai'
            results.extend(read(panel, p) for p in paths if groups[p] == fold)
            print('Test block', fold+1, 'cumulative images', len(results), flush=True)
    metrics('Five held-out time blocks, 70% per frame', results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    import torch
    torch.set_num_threads(min(4, torch.get_num_threads()))
    check(args.folder)
