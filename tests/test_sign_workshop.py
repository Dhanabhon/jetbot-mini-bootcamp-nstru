import pytest

from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import Workshop, RacePanel
from jetbot_nstru.app.teacher import Teacher
from jetbot_nstru.sign_learning import NAMES
from jetbot_nstru.signs import SignConfig
from studio_demo import Track, draw_sign


def make_lab(folder):
    ctx = Context({}, clock=lambda: 0)
    panel = Teacher(ctx, folder, demo=True)
    race = RacePanel(ctx, key=False)
    return panel, Workshop([panel, race], ctx)


def frame(label, now=0):
    image = Track().frame()
    draw_sign(image, label, now)
    return image


def test_teach_test_apply_reopen(tmp_path):
    panel, app = make_lab(tmp_path)
    config = dict(slot=1, epochs=20, rate=1.5, augment=True)
    with pytest.raises(ValueError):
        app.handle('/signs/train', config)
    for name in NAMES:
        for n in range(5):
            app.step(frame(name, n*.02), 0, 20)
            app.handle('/signs/snap', dict(label=name))
    app.handle('/signs/train', config)
    panel.worker.join(10)
    assert panel.state()['models']['1']['validation'] == 6
    assert len(panel.history) == 20
    app.step(frame('stop'), 0, 20)
    app.handle('/signs/set', dict(threshold=40, votes=2))
    for mode in ['ai', 'hybrid', 'classic']:
        app.handle('/signs/deploy', dict(mode=mode))
        assert panel.race.detector(frame('stop'), SignConfig()).label == 'STOP'
        assert panel.race.voter.min_votes == 2
        if mode == 'ai':
            with pytest.raises(ValueError):
                app.handle('/signs/train', dict(config, replace=True))
            assert panel.detect(frame('none'), SignConfig()) is None
    panel, app = make_lab(tmp_path)
    assert 1 in panel.models and panel.mode == 'classic'
    with pytest.raises(ValueError):
        app.handle('/signs/deploy', dict(mode='ai'))
    app.handle('/signs/preview', dict(slot=1))
    app.step(frame('stop'), 0, 20)
    assert len(panel.scores) == 6


def test_gallery_and_lock(tmp_path):
    panel, app = make_lab(tmp_path)
    app.step(frame('left'), 0, 20)
    app.handle('/signs/snap', dict(label='left'))
    result = app.handle('/signs/gallery', dict(label='left'))
    assert result['total'] == 1
    for invalid in [dict(label='../left', id='a'*12), dict(label='left', id='../123')]:
        with pytest.raises(ValueError):
            app.handle('/signs/delete', invalid)
    app.handle('/signs/delete', dict(label='left', id=result['photos'][0]['id']))
    assert not panel.state()['counts']['left']
    panel.training = True
    with pytest.raises(ValueError):
        app.handle('/select', dict(panel='mission'))
    app.handle('/signs/stop_train', {})
    assert panel.stop.is_set()
