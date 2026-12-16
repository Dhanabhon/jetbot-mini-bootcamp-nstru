"""Studio image contract, classic abstention and per-slot compatibility."""
import os

import cv2
import numpy as np
import pytest

from jetbot_nstru import sign_learning as ml
from jetbot_nstru.signs import detect_sign, sign_features, STUDIO_CONFIG
from test_sign_workshop import frame, make_lab


@pytest.mark.parametrize("name", ml.NAMES[:-1])
def test_dim_lighting_studio(name):
    image = cv2.convertScaleAbs(frame(name), alpha=.36)
    assert detect_sign(image, STUDIO_CONFIG).label.lower() == name


def test_blank_disc_and_hybrid_abstain(tmp_path):
    image = frame("none")
    cv2.circle(image, (140, 72), 35, (230, 80, 25), -1)
    assert sign_features(image, STUDIO_CONFIG)
    assert detect_sign(image, STUDIO_CONFIG) is None
    teacher, _ = make_lab(tmp_path)
    teacher.step(image, 0., 20)
    teacher.mode = "hybrid"
    teacher.predict = lambda f, n: np.array([0, 0, .99, 0, 0, 0])
    assert teacher.detect(image, STUDIO_CONFIG) is None
    assert teacher.reading[2]


def test_time_split_keeps_ties_together(tmp_path):
    files = []
    for i, stamp in enumerate([11, 9, 12, 12, 10]):
        p = tmp_path / str(i)
        p.touch()
        os.utime(str(p), (stamp, stamp))
        files.append(p)
    before, after, fallback = ml.split_photos(files)
    assert not fallback and len(before) == 3 and len(after) == 2
    assert max(p.stat().st_mtime for p in before) < min(p.stat().st_mtime for p in after)
    assert ml.split_photos(after)[2]


def test_slot_versions_and_inference_input(tmp_path):
    args = dict(center=np.zeros(576), weights=np.zeros((576, 6)), accuracy=.5, count=30, validation=6)
    ml.save(tmp_path / "model-1.npz", args)
    ml.save(tmp_path / "model-2.npz", dict(args, method=ml.CROP))
    ml.save(tmp_path / "model-3.npz", dict(args, method="unknown"))
    panel, _ = make_lab(tmp_path)
    assert set(panel.models) == {1, 2}
    assert panel.models[1]["method"] == ml.FULL
    image = frame("left")
    seen = []
    panel.features = lambda f: seen.append(f) or np.zeros(576)
    panel.predict(image, 1)
    panel.predict(image, 2)
    assert seen[0] is image
    assert seen[1].shape[0] < 100
    assert np.array_equal(seen[1], ml.model_input(image, ml.CROP, sign_features(image, STUDIO_CONFIG)))
    assert ml.model_input(image, ml.CROP, None) is image


def test_matrix_progress_and_apply_ack(tmp_path):
    panel, app = make_lab(tmp_path)
    for label in ml.NAMES:
        for i in range(5):
            app.step(frame(label, .25*i), 0., 20)
            app.handle("/signs/snap", {"label":label})
    options = dict(slot=1, epochs=30, rate=.5, augment=True)
    app.handle("/signs/train", options)
    panel.worker.join(10)
    state = panel.state()
    assert state["trainStatus"] == "complete"
    progress = state["progress"]
    assert progress["images"] == 30 and progress["epoch"] == 30 and progress["slot"] == 1
    m = ml.load(panel.path(1), True)
    cm = np.array(m["matrix"])
    assert m["method"] == ml.CROP and cm.shape == (6, 6)
    assert 0 < m["light"] <= 255
    assert cm.sum() == m["validation"] and cm.trace()/cm.sum() == m["accuracy"]
    assert m["matrix"] == state["models"]["1"]["matrix"]
    app.step(frame('left'), 0., 20)
    assert panel.state()["inputPreview"]["found"]
    for mismatch in (dict(slot=2), dict(threshold=55), dict(votes=2)):
        with pytest.raises(ValueError):
            app.handle("/signs/deploy", dict(mode="ai", **mismatch))
    assert panel.active is None
    reply = app.handle("/signs/deploy", dict(mode="ai", slot=1, votes=4, threshold=70))
    assert reply["applied"] and reply["activeSlot"] == 1 and reply["appliedThreshold"] == 70
    assert "applied" not in panel.state()


def test_stop_keeps_last_model_and_progress(tmp_path, monkeypatch):
    panel, _ = make_lab(tmp_path)
    before = b"previous"
    panel.path(2).write_bytes(before)
    panel.training = True
    panel.stop.set()
    monkeypatch.setattr(ml, 'fit', lambda *args: None)
    panel._train(2, 30, .5, True)
    assert not panel.training and panel.status == "cancelled"
    assert panel.path(2).read_bytes() == before


def test_dark_small_missing_and_no_background_crop(tmp_path):
    panel, _ = make_lab(tmp_path)
    image = np.zeros((240, 320, 3), np.uint8)
    panel.step(image, 0., 20)
    assert panel.input_preview["dark"] and not panel.input_preview["found"]
    cv2.circle(image, (110, 70), 12, (255, 78, 20), -1)
    panel.step(image, 1., 20)
    assert panel.input_preview["small"] and panel.input_preview["found"]
