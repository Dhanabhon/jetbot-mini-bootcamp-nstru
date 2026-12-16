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
    h.last = dict(inputMv=4900, tempC=35, freeMiB=2500)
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


def test_05_ram_trace_and_live_recovery(tmp_path):
    app,t,r = lab(tmp_path)
    h = healthy(app,tmp_path)
    h.runtime = t.runtime
    h.last.update(freeMiB=2498, tempC=25.5, inputMv=5056)
    t.features = lambda frame: np.zeros(512)
    assert t.state()["aiMinimum"] == h.snapshot()["minimum"] == 2304
    app.handle("/signs/preview", {"slot":1})
    tick(app)
    t.runtime.future.result(timeout=1)
    for ram in (749,723,713):
        h.last["freeMiB"] = ram
        tick(app)
        assert t.state()["ram"] == ram
        assert not t.state()["aiIssue"] and not h.snapshot()["issue"]
        assert t.runtime.stage == 4
    assert app.handle("/signs/deploy", {"mode":"ai"})["applied"]
    h.last["freeMiB"] = 639
    time.sleep(.21)
    tick(app)
    assert t.preview is None and not t.scores and not t.runtime.verified(1)
    assert app.handle("/signs/deploy", {"mode":"classic"})["applied"]
    assert "RAM" in t.state()["aiIssue"]
    h.last["freeMiB"] = 640
    assert not t.state()["aiIssue"] and not t.state()["aiError"]
    assert "RAM" not in t.state()["message"]
    with pytest.raises(ValueError):
        app.handle("/signs/deploy", {"mode":"ai"})
    app.handle("/signs/preview", {"slot":1})
    wait_live(app,t)
    assert t.runtime.verified(1) and t.mode == "classic" and not r.running


def test_workload_limits_and_training_abort(tmp_path, monkeypatch):
    app,t,_ = lab(tmp_path)
    h = healthy(app,tmp_path)
    t.viewer.counts = dict.fromkeys(t.viewer.counts, 30)
    options = dict(slot=2,epochs=10,rate=.5,augment=True)
    t.features = Mock(return_value=np.zeros(512))
    h.last["freeMiB"] = 2303
    for action,data in (("train",options),("preview",dict(slot=1))):
        with pytest.raises(ValueError,match="RAM"):
            app.handle("/signs/"+action,data)
    t.features.assert_not_called()
    h.last["freeMiB"] = 2304
    app.handle("/signs/preview", {"slot":1})
    wait_live(app,t)
    h.last["freeMiB"] = 703
    assert not t.state()["aiIssue"] and t.state()["trainIssue"]
    with pytest.raises(ValueError,match="RAM"):
        app.handle("/signs/train",options)
    h.last["freeMiB"] = 704
    def fit(folder, features, epochs, rate, augment, stop, report):
        report(dict(images=1))
        h.last["freeMiB"] = 703
        report(dict(images=2))
        pytest.fail("did not stop on low RAM")
    monkeypatch.setattr("jetbot_nstru.app.teacher.ml.fit",fit)
    app.handle("/signs/train",options)
    t.worker.join(timeout=1)
    assert t.status == "cancelled" and not t.training and not t.path(2).exists()
    assert t.state()["aiMinimum"] == 640 and t.state()["trainMinimum"] == 704


def test_release_returns_to_classic_preserves_files_and_blocks_concurrent_use(tmp_path,monkeypatch):
    from jetbot_nstru.app.ai_encoder import Encoder
    from jetbot_nstru.sign_learning import save
    app,t,r = lab(tmp_path)
    h = healthy(app,tmp_path)
    save(t.path(1),t.models[1])
    original = t.path(1).read_bytes()
    monkeypatch.setattr(Encoder,"__call__",lambda self, frame:np.zeros(512))
    entered,finish = threading.Event(), threading.Event()
    def release():
        entered.set()
        finish.wait(2)
    monkeypatch.setattr(t.features,"release",release)
    app.handle("/signs/preview",dict(slot=1))
    wait_live(app,t)
    app.handle("/signs/deploy",dict(mode="ai"))
    with pytest.raises(ValueError):
        app.handle("/signs/release",dict(confirm=1))
    assert t.mode == "ai"
    try:
        app.handle("/signs/release",dict(confirm=True))
        assert entered.wait(1)
        assert app.handle("/ping",{})["state"]["releasing"]
        for path in ("/signs/preview","/signs/train","/signs/release","/mission/start"):
            with pytest.raises(ValueError):
                app.handle(path,dict(slot=1,confirm=True))
        app.handle("/halt",{})
        assert not r.running and not r.armed
    finally:
        finish.set()
    t.runtime.pool.submit(lambda:None).result(1)
    assert not t.runtime.busy() and not t.runtime.validated and not t.scores
    assert t.active is t.preview is None and t.mode == "classic"
    assert t.path(1).read_bytes() == original and 1 in t.models
    h.last["freeMiB"] = 713
    assert t.state()["cold"] and not t.state()["canRelease"]
    with pytest.raises(ValueError,match="RAM"):
        app.handle("/signs/preview",dict(slot=1))


def test_encoder_disconnect_cannot_cold_restart_during_race(monkeypatch):
    from jetbot_nstru.app.ai_encoder import Encoder
    import socket
    enc = Encoder()
    enc.channel,peer = socket.socketpair()
    peer.close()
    enc.process = Mock()
    monkeypatch.setattr(enc,"_start",Mock())
    with pytest.raises((OSError,EOFError)):
        enc(line_frame())
    with pytest.raises(RuntimeError):
        enc(line_frame())
    enc._start.assert_not_called()
    enc.release()
    assert not enc.failed and enc.process is None
