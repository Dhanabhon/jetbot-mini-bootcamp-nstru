"""Exercise the real Workshop gate with the robot path, without importing CUDA."""
import threading
import time
from unittest.mock import Mock

import numpy as np
import pytest

from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import Workshop, RacePanel, Teacher, Tuning, LinePanel
from test_app import line_frame
from test_race import FakeKey


def lab(tmp_path):
    ctx = Context({}, robot=Mock(), battery=lambda:12., save=lambda **kwargs:None)
    teacher = Teacher(ctx, tmp_path)
    teacher.models[1] = dict(count=202, validation=39, accuracy=.95, method="full-v1",
                             center=np.zeros(512), weights=np.zeros((512,6)))
    race = RacePanel(ctx, key=FakeKey(), log_path=str(tmp_path/"race.csv"))
    app = Workshop([teacher, race, Tuning(ctx), LinePanel(ctx)], ctx)
    return app, teacher, race


def tick(app):
    return app.step(line_frame(), app.ctx.clock(), 30)


def wait_live(app, t):
    until = time.monotonic()+2
    while time.monotonic()<until:
        tick(app)
        if t.scores:
            return
        time.sleep(.01)
    pytest.fail(str(t.state()))


def test_cold_prediction_must_not_hold_the_heartbeat_gate(tmp_path):
    app,t,r = lab(tmp_path)
    entered,release = threading.Event(),threading.Event()
    def slow(frame):
        entered.set()
        release.wait(4)
        return np.zeros(512)
    t.features = slow
    challenge = app.handle("/ping", {})["challenge"]
    app.handle("/signs/preview", {"slot":1})
    camera = threading.Thread(target=tick,args=(app,))
    camera.start()
    try:
        assert entered.wait(1)
        camera.join(.3)
        assert not camera.is_alive(), "AI inference blocked the camera under Workshop.gate"
        assert app.handle("/ping", {"_ack":challenge})["confirmed"]
        with pytest.raises(ValueError):
            app.handle("/signs/preview", {"slot":1})
        with pytest.raises(ValueError):
            app.handle("/signs/deploy", {"mode":"ai"})
        assert not r.running and not r.armed
    finally:
        release.set()
        camera.join(1)
    wait_live(app,t)


def healthy(app, folder):
    from jetbot_nstru.app.ai_health import AIHealth
    h = app.ctx.ai_health = AIHealth(folder, Mock())
    h.last = dict(inputMv=4900, tempC=35, freeMiB=2000)
    h.updated = time.monotonic()
    return h


@pytest.mark.parametrize("key,value", [("freeMiB",767),("freeMiB",None),("inputMv",4749),("tempC",80)])
def test_low_resources_block_preview_and_training_without_touching_encoder(tmp_path,key,value):
    app,t,_ = lab(tmp_path)
    h = healthy(app,tmp_path)
    h.last[key] = value
    t.features = Mock()
    t.viewer.counts = dict.fromkeys(t.viewer.counts, 30)
    with pytest.raises(ValueError):
        app.handle("/signs/preview",{"slot":1})
    with pytest.raises(ValueError):
        app.handle("/signs/train",dict(slot=2,epochs=10,rate=.5,augment=True))
    tick(app)
    t.features.assert_not_called()
    assert not t.training and not t.preview and t.state()["aiIssue"]


def test_check_before_arming_and_again_on_physical_press(tmp_path):
    from test_race import press
    app,t,r = lab(tmp_path)
    h = healthy(app,tmp_path)
    t.features = lambda image:np.zeros(512)
    app.handle("/signs/preview",dict(slot=1))
    wait_live(app,t)
    app.handle("/signs/deploy",dict(mode="ai",slot=1))
    app.handle("/select",{"panel":"mission"})
    tick(app)
    h.last["inputMv"]=4700
    t.features = Mock(return_value=np.zeros(512))
    tick(app)
    t.features.assert_not_called()
    assert not r.state()["can_arm"]
    with pytest.raises(ValueError):
        app.handle("/mission/start",{})
    h.last["inputMv"]=4900
    app.handle("/mission/start",{})
    assert r.armed
    h.last["tempC"]=82
    _, motors=press(r,r.key,time.monotonic())
    assert not r.running and not r.armed and motors is None
    assert not r.state()["can_arm"]


def test_preset_cannot_run_cold_encoder_on_main_thread(tmp_path):
    app,t,r = lab(tmp_path)
    app.handle("/select",{"panel":"mission"})
    t.active,t.mode=1,"ai"
    app.handle("/mission/preset",dict(slot=1,action="save",name="one"))
    t.active,t.mode=None,"classic"
    waiting,release=threading.Event(),threading.Event()
    def slow(frame):
        assert threading.current_thread()!=threading.main_thread()
        waiting.set()
        release.wait(3)
        return np.zeros(512)
    t.features=slow
    app.handle("/mission/preset",dict(slot=1,action="load",confirm=True))
    try:
        tick(app)
        assert waiting.wait(.5)
        assert not r.state()["can_arm"]
        with pytest.raises(ValueError):
            app.handle("/mission/start",{})
    finally:
        release.set()
    t.runtime.future.result(timeout=1)
    tick(app)
    assert r.state()["can_arm"]


def test_slow_worker_does_not_deliver_old_frames_or_reactivate_after_stop(tmp_path):
    app,t,_ = lab(tmp_path)
    t.features=lambda f: np.zeros(512)
    t.handle("/preview",dict(slot=1))
    t.step(line_frame(),1.,20)
    t.runtime.future.result(timeout=1)
    t.step(line_frame(),2.1,20)
    assert not t.scores and t.runtime.stage==3
    app.handle("/halt",{})
    t.runtime.future.result(timeout=1)
    tick(app)
    assert not t.scores and t.preview is None
    with pytest.raises(ValueError):
        app.handle("/signs/deploy",{"mode":"ai"})


def test_preview_capped_but_race_predictions_still_every_frame(tmp_path):
    app,t,_ = lab(tmp_path)
    t.features=Mock(return_value=np.zeros(512))
    t.handle("/preview",dict(slot=1))
    start=time.monotonic()
    for i in range(30):
        t.step(line_frame(),start+i/30.,30)
        if t.runtime.future:
            t.runtime.future.result(timeout=1)
    assert 4<=t.features.call_count<=5
    t.active,t.mode=1,"ai"
    t.features.reset_mock()
    for _ in range(10):
        t.detect(line_frame(),t.config)
    assert t.features.call_count==10


def test_worker_error_recovers_with_new_choice(tmp_path):
    app,t,_ = lab(tmp_path)
    t.features=Mock(side_effect=RuntimeError("device unavailable"))
    t.handle("/preview",dict(slot=1))
    tick(app)
    assert isinstance(t.runtime.future.exception(timeout=1),RuntimeError)
    tick(app)
    assert t.state()["aiError"] and not t.preview and not t.scores
    t.features=lambda f: np.zeros(512)
    t.handle("/preview",dict(slot=1))
    wait_live(app,t)
    assert not t.state()["aiError"]


def test_jetson_rail_selection_excludes_pmic_and_ignores_missing_sensors(tmp_path):
    from jetbot_nstru.app.ai_health import Sensors,problem
    def put(path,text):
        path=tmp_path/path
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text)
    put("proc/meminfo","MemAvailable: 1048576 kB\n")
    v=Sensors(tmp_path).sample()
    assert v["inputMv"] is None and v["tempC"] is None
    for i,(zone,n) in enumerate((("AO-therm",30000),("PMIC-Die",100000),("CPU-therm",36000),("GPU-therm",49000))):
        folder="sys/class/thermal/thermal_zone%d/" % i
        put(folder+"type",zone)
        put(folder+"temp",str(n))
    folder="sys/bus/i2c/drivers/ina3221x/6-0040/iio:device0/"
    for i,name in enumerate(["POM_5V_GPU","POM_5V_IN"]):
        put(folder+"rail_name_"+str(i),name)
        put(folder+"in_voltage%d_input"%i,str(4700+i*150))
    v=Sensors(tmp_path).sample()
    assert v==dict(inputMv=4850,tempC=49.,freeMiB=1024)
    assert not problem(v)


def test_reboot_log_ignores_partial_tail_and_rotates(tmp_path,monkeypatch):
    from jetbot_nstru.app import ai_health
    h=ai_health.AIHealth(tmp_path,Mock())
    h.record("prepare",1)
    with h.path.open("ab") as f:
        f.write(b'{"broken":')
    new=ai_health.AIHealth(tmp_path,Mock())
    new.stop.set()
    new._run()
    assert new.recent[-1]["event"]=="prepare"
    monkeypatch.setattr(ai_health,"MAX_LOG",10)
    new.record("service_start")
    assert (tmp_path/"studio-ai.jsonl.1").exists()
    assert "service_start" in new.path.read_text()
    assert "prepare" not in new.path.read_text()
