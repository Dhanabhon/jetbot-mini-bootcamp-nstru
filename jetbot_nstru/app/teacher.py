"""The Studio sign lab. Only the paired POST routes can return saved photos."""
import base64
import hashlib
from pathlib import Path
import re
import threading

import cv2
import numpy as np

from .. import sign_learning as ml
from ..signs import Detection, STUDIO_CONFIG, SignVoter, classify, detect_sign, sign_features
from .core import Panel
from .ai_health import LOAD_MIB
from .ai_preview import Preview
from .ai_encoder import Encoder
from .signs import DATASET_DIR, Viewer, render
from .teacher_ui import CONTROLS, SCRIPT


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("ค่านอกช่วงที่กำหนด")
    return value


class Teacher(Panel):
    name = "signs"
    title = "สอน AI"
    controls = CONTROLS
    script = SCRIPT

    def __init__(self, ctx, directory=DATASET_DIR, demo=False):
        super().__init__(ctx)
        self.demo = demo
        self.folder = Path(directory)
        self.viewer = Viewer(str(self.folder), ml.NAMES)
        self.features = ml.Features(True) if demo else Encoder()
        self.config = self.applied_config = STUDIO_CONFIG
        self.models = {}
        self.message = ""
        for slot in range(1, 4):
            if self.path(slot).is_file():
                try:
                    self.models[slot] = ml.load(self.path(slot), demo)
                except Exception:
                    self.message = "อ่านโมเดลไม่ได้ในช่อง {}".format(slot)
        self.preview = self.active = None
        self.mode = "classic"
        self.reading = None
        self.threshold, self.votes = 70, 4
        self.applied_threshold, self.applied_votes = .7, 4
        self.scores, self.history = [], []
        self.training = False
        self.runtime = None if demo else Preview(self)
        self.input_preview = None
        self.input_time = float("-inf")
        self.status = "idle"
        self.stop = threading.Event()
        self.progress = {}
        self.last = float("-inf")
        self.scene = "none"
        self.classic = None
        self.minimum = 5 if demo else 20

    def path(self, slot):
        return self.folder / ("model-{}.npz".format(slot))

    def state(self):
        with self._lock:
            ai = self.runtime
            health = getattr(self.ctx, "ai_health", None)
            values = health.current() if health else None
            return dict(counts=dict(self.viewer.counts), minimum=self.minimum, demo=self.demo,
                        aiStage=ai.stage if ai else 0, aiError=ai.error if ai else "",
                        aiIssue=ai.issue() if ai else "", trainIssue=ai.issue(True) if ai else "",
                        cold=bool(ai and ai.minimum() == LOAD_MIB), ram=values and values["freeMiB"], aiMinimum=ai.minimum() if ai else None,
                        trainMinimum=ai.minimum(True) if ai else None, releasing=bool(ai and ai.releasing),
                        canRelease=bool(ai and ai.can_release()),
                        inputPreview=self.input_preview, trainStatus=self.status,
                        training=self.training, progress=dict(self.progress), history=list(self.history),
                        message=self.message, scores=self.scores, classic=self.classic,
                        preview=self.preview, mode=self.mode, activeSlot=self.active,
                        threshold=self.threshold, votes=self.votes, scene=self.scene,
                        balance=round(self.config.turn_balance*100), extent=round(self.config.square_extent*100),
                        appliedThreshold=round(100*self.applied_threshold), appliedVotes=self.applied_votes,
                        models={str(i): {k: m[k] for k in ("accuracy", "count", "validation", "method", "matrix", "fallback") if k in m}
                                for i, m in self.models.items()})

    def _files(self, label):
        folder = self.folder / label
        if folder.is_symlink():
            raise ValueError("เปิดโฟลเดอร์ภาพนี้ไม่ได้")
        return [p for p in folder.glob("*.jpg") if not p.is_symlink() and p.is_file()]

    @staticmethod
    def _photo_id(path):
        # Older classes may include imported JPEGs with non-Studio names.
        if re.fullmatch("[a-f0-9]{12}", path.stem):
            return path.stem
        return "legacy-" + hashlib.sha256(path.name.encode("utf-8")).hexdigest()

    def _photo(self, label, photo):
        if not isinstance(photo, str):
            raise ValueError("รหัสภาพไม่ถูกต้อง")
        for path in self._files(label):
            if self._photo_id(path) == photo:
                return path
        raise ValueError("ไม่พบภาพนี้ ลองเปิดคลังอีกครั้ง")

    def _gallery(self, label, page):
        try:
            files = sorted(self._files(label), key=lambda f: (f.stat().st_mtime_ns, f.name), reverse=True)
        except OSError:
            raise ValueError("อ่านคลังภาพไม่ได้ ลองเปิดคลังอีกครั้ง")
        page = min(page, max(0, (len(files)-1)//6))
        photos = []
        for path in files[page*6:page*6+6]:
            image = cv2.imread(str(path))
            src = None
            if image is not None:
                ok, jpg = cv2.imencode(".jpg", cv2.resize(image, (128, 96)))
                if ok:
                    src = base64.b64encode(jpg).decode("ascii")
            photos.append(dict(id=self._photo_id(path), src=src))
        self.viewer.counts[label] = len(files)
        return dict(photos=photos, total=len(files), page=page)

    def handle(self, action, data):
        label = data.get("label")
        if action in ("/scene", "/snap", "/gallery", "/photo", "/delete") and label not in ml.NAMES:
            raise ValueError("เลือกประเภทป้ายก่อน")
        if action == "/stop_train":
            self.stop.set()
            return self.state()
        if self.training:
            raise ValueError("รอให้ฝึกเสร็จ หรือหยุดฝึกก่อน")
        if self.runtime and self.runtime.releasing:
            raise ValueError("กำลังคืน RAM ให้รถ")
        if action == "/release":
            if not self.runtime or data.get("confirm") is not True:
                raise ValueError("ตรวจสถานะ AI และยืนยันก่อนคืน RAM")
            self.runtime.release()
        elif action == "/scene" and self.demo:
            self.scene = label
            self.input_preview = None
            self.last = float("-inf")
        elif action == "/snap":
            if self.ctx.clock() - self.last > 1:
                raise ValueError("รอภาพใหม่จากกล้อง")
            result = self.viewer.handle(action, data)
            self.message = result["message"]
            if result["saved"]:
                self.message = "เก็บภาพแล้ว"
            else:
                raise ValueError(self.message)
        elif action == "/gallery":
            return self._gallery(label, integer(data.get("page", 0), 0, 10000))
        elif action in ("/photo", "/delete"):
            path = self._photo(label, data.get("id"))
            if action == "/photo":
                try:
                    raw = path.read_bytes()
                except OSError:
                    raise ValueError("เปิดภาพไม่ได้ ลองเปิดคลังอีกครั้ง")
                return dict(src=base64.b64encode(raw).decode("ascii"))
            try:
                path.unlink()
            except OSError:
                raise ValueError("ลบภาพไม่ได้ ลองเปิดคลังอีกครั้ง")
            self.viewer.counts[label] = len(self._files(label))
            self.message = "ลบภาพแล้ว"
        elif action == "/set":
            if "mask" in data:
                self.viewer.handle(action, data)
            if "threshold" in data:
                self.threshold = integer(data["threshold"], 30, 99)
            if "balance" in data:
                self.config = self.config._replace(turn_balance=integer(data["balance"], 5, 50)/100.)
            if "extent" in data:
                self.config = self.config._replace(square_extent=integer(data["extent"], 75, 99)/100.)
            if "votes" in data:
                self.votes = integer(data["votes"], 1, 7)
        elif action == "/train":
            slot = integer(data.get("slot"), 1, 3)
            if self.active == slot:
                raise ValueError("เลือกช่องอื่นเพื่อเก็บโมเดลที่ใช้อยู่")
            if slot in self.models and data.get("replace") is not True:
                raise ValueError("ยืนยันก่อนเขียนทับโมเดล")
            if min(self.viewer.counts.values()) < self.minimum:
                raise ValueError("เก็บภาพให้ครบทั้ง 6 กลุ่มก่อน")
            epochs = integer(data.get("epochs"), 1, 30)
            rate = data.get("rate")
            if rate not in (.1, .5, 1.5) or type(data.get("augment")) is not bool:
                raise ValueError("ตรวจค่าฝึกอีกครั้ง")
            if self.runtime:
                if self.runtime.stage in (1, 2, 3):
                    raise ValueError("รอ AI เตรียมพร้อมก่อนฝึก")
                issue = self.runtime.issue(True)
                if issue:
                    self.runtime.event("training_blocked", slot)
                    raise ValueError(issue)
                self.runtime.reset()
                self.runtime.event("training", slot)
                self.preview = None
            self.status = "reading"
            self.stop.clear()
            self.training, self.progress, self.history = True, dict(epochs=epochs, slot=slot), []
            self.message, self.scores = "กำลังอ่านภาพ", []
            self.worker = threading.Thread(target=self._train, args=(slot, epochs, rate, data["augment"]), daemon=True)
            self.worker.start()
        elif action == "/preview":
            slot = integer(data.get("slot"), 1, 3)
            if slot not in self.models:
                raise ValueError("ยังไม่มีโมเดลในช่องนี้")
            if self.runtime:
                if self.runtime.stage in (1, 2, 3) or self.runtime.busy() and self.runtime.stage != 4:
                    raise ValueError("กำลังเตรียม AI กรุณารอ")
                if self.preview == slot and self.runtime.stage == 4:
                    return self.state()
                self.runtime.begin(slot)
            self.preview, self.scores = slot, []
            self.input_preview = None
            self.message = "ยกป้ายให้กล้องดู"
        elif action == "/deploy":
            mode = data.get("mode")
            if mode not in ("classic", "ai", "hybrid"):
                raise ValueError("เลือกวิธีอ่านป้าย")
            if mode != "classic" and data.get("slot", self.preview) != self.preview:
                raise ValueError("ช่องที่เลือกเปลี่ยนไป กรุณาทดสอบอีกครั้ง")
            if data.get("votes", self.votes) != self.votes or data.get("threshold", self.threshold) != self.threshold:
                raise ValueError("กำลังปรับค่า รอให้ค่าบนรถตรงกันแล้วกดใช้อีกครั้ง")
            if mode != "classic" and (not self.scores or self.preview not in self.models or
                                      self.ctx.clock() - self.last > 1):
                raise ValueError("ทดสอบโมเดลกับภาพสดก่อนใช้งาน")
            if mode != "classic" and self.runtime:
                if not self.runtime.verified(self.preview) or not 0 <= self.ctx.clock()-self.runtime.scored_at <= 1:
                    raise ValueError("รอผล AI จากภาพสดก่อนส่งไปใช้")
                issue = self.runtime.issue()
                if issue:
                    raise ValueError(issue)
            self.mode = mode
            self.active = None if mode == "classic" else self.preview
            self.applied_config = self.config
            self.race.detector = self.detect
            self.race.voter = SignVoter(2*self.votes-1, self.votes)
            self.applied_threshold, self.applied_votes = self.threshold / 100., self.votes
            self.message = "ตั้งค่าวิธีอ่านป้ายสำเร็จแล้ว"
            return dict(self.state(), applied=True)
        else:
            return None
        return self.state()

    def _train(self, slot, epochs, rate, augment):
        class ResourcesUnavailable(Exception):
            pass

        def report(values):
            if self.runtime and values.get("images"):
                self.runtime.warm = True
            issue = self.runtime.issue(True) if self.runtime else ""
            if issue:
                raise ResourcesUnavailable(issue)
            with self._lock:
                self.progress.update(values)
                if "epoch" in values:
                    self.status = "fitting"
                    self.message = "กำลังฝึก"
                    self.history.append(values)
        try:
            if self.runtime and self.runtime.busy():
                # Drain the last preview on the training thread, outside Workshop.gate.
                self.runtime.future.result(timeout=15)
            if self.stop.is_set():
                self.status = "cancelled"
                self.message = "หยุดฝึกแล้ว เก็บโมเดลเดิมไว้"
                return
            result = ml.fit(self.folder, self.features, epochs, rate, augment, self.stop, report)
            if result is None or self.stop.is_set():
                self.status = "cancelled"
                self.message = "หยุดฝึกแล้ว เก็บโมเดลเดิมไว้"
            else:
                self.status = "saving"
                ml.save(self.path(slot), result)
                with self._lock:
                    self.models[slot] = result
                    self.preview = slot
                    self.input_preview = None
                    self.progress["best"] = result["accuracy"]
                    self.status = "complete"
                    self.message = "บันทึกโมเดลช่อง {} แล้ว ลองยกป้ายใหม่ให้กล้องดู".format(slot)
        except ResourcesUnavailable:
            self.status = "cancelled"
            self.message = "หยุดฝึกเพราะทรัพยากรไม่พร้อม เก็บโมเดลเดิมไว้ เมื่อพร้อมให้เริ่มฝึกอีกครั้ง"
        except Exception as exc:
            self.status = "error"
            self.message = "ฝึกไม่ได้ ตรวจภาพ พื้นที่ว่าง และ ResNet18 ({})".format(str(exc)[:120])
        finally:
            if self.runtime:
                self.runtime.event("training_"+self.status, slot)
            self.training = False

    def predict(self, frame, slot):
        m = self.models[slot]
        if m.get("method", ml.FULL) == ml.CROP:
            frame = ml.model_input(frame, ml.CROP, sign_features(frame, STUDIO_CONFIG))
        return ml.softmax(ml.normalize(self.features(frame), m["center"]) @ m["weights"])

    def detect(self, frame, cfg):
        self.reading = None
        self.candidate = False
        if self.mode == "classic":
            return detect_sign(frame, self.applied_config)
        if self.runtime and not self.runtime.verified(self.active):
            # A restored preset may be the first use after a reboot. Never
            # initialize the encoder on the camera thread, or arm before ready.
            self.runtime.step(frame, self.active, self.ctx.clock())
            return None
        if self.runtime and self.runtime.busy():
            return None
        # Skip idle inference when the same preflight would block KEY1.
        # Never discard a sign mid-run because of a transient sensor value.
        if self.runtime and not self.race.running and self.runtime.issue():
            return None
        feature = sign_features(frame, self.applied_config)
        self.candidate = feature is not None
        scores = self.predict(frame, self.active)
        i = int(scores.argmax())
        name, score = ml.NAMES[i].upper(), float(scores[i])
        if name == "NONE":
            return None
        reason = ""
        if score < self.applied_threshold:
            reason = "ต่ำกว่าเกณฑ์ {}%".format(round(100*self.applied_threshold))
        elif not feature:
            reason = "ไม่พบกรอบป้าย"
        elif self.mode == "hybrid":
            classic = classify(feature, self.applied_config)
            if classic is None or classic.label != name:
                reason = "Classic อ่านต่างกัน"
        self.reading = (name, score, reason)
        return None if reason else Detection(name, score, feature.box)

    def halt(self, message):
        if self.runtime:
            self.runtime.reset()
            if not self.training:
                self.preview = None
        self.last = float("-inf")
        self.scores = []
        self.input_preview = None

    def _preview_input(self, frame, feature, now):
        model = self.models.get(self.preview)
        method = model.get("method", ml.FULL) if model else ml.CROP
        if (self.input_preview and self.input_preview["method"] == method
                and self.input_preview["found"] == bool(feature) and 0 <= now-self.input_time < .2):
            return
        image = ml.model_input(frame, method, feature)
        if self.demo:
            image = cv2.resize(image[:150], (16, 12), interpolation=cv2.INTER_AREA)
        else:
            image = cv2.resize(image, (224, 224))
        ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 78])
        self.input_time = now
        from .camera import photo_warning
        lighting = getattr(self.ctx, "lighting", None)
        self.input_preview = dict(quality=photo_warning(frame, feature), lighting=lighting.warning(model) if lighting else "",
                                  method=method, src=base64.b64encode(jpg).decode("ascii") if ok else "",
                                  found=bool(feature), small=bool(feature and min(feature.box[2:]) < 32),
                                  dark=bool(np.mean(image) < 50))

    def step(self, frame, now, fps):
        self.viewer.put_frame(frame)
        self.last = now
        features = sign_features(frame, self.config)
        self._preview_input(frame, features, now)
        classic = classify(features, self.config) if features else None
        self.classic = classic.label.lower() if classic else "none"
        if not self.training and self.preview and self.runtime:
            self.runtime.step(frame, self.preview, now)
            if self.runtime.error or self.runtime.interrupted:
                self.message = self.runtime.error or "หยุดทดสอบแล้ว เมื่อพร้อมให้เลือกโมเดลอีกครั้ง"
                self.preview = None
        elif not self.training and self.preview:
            try:
                self.scores = self.predict(frame, self.preview).tolist()
            except Exception as exc:
                self.preview, self.scores = None, []
                self.message = "ทดสอบไม่ได้ ({})".format(str(exc)[:120])
        return render(frame, features, classic.label if classic else None, self.viewer.current_mask(), fps, self.config), None
