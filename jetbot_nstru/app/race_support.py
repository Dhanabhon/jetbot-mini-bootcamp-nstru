"""Camera evidence and bounded, local review for the latest run."""
import base64
from collections import deque

import cv2

from ..line import through_cross
from .ai_health import LOW_MV


class PassedSign:
    """Reject a lingering sign through brief detection gaps after a crossing."""

    def __init__(self):
        self.label = self.box = None
        self.absent = 0

    def consume(self, label, detection):
        self.label = label
        self.box = detection.box if detection and detection.label == label else None
        self.absent = 0

    def repeated(self, detection):
        if not self.label:
            return False
        if not detection or detection.label != self.label:
            self.absent += 1
            if self.absent >= 3:
                self.label = None
            return False
        if self.absent and self.box:
            x, y, w, h = self.box
            a, b, width, height = detection.box
            # A disjoint, much smaller sign after a gap can be the next one.
            separate = a >= x+w or x >= a+width or b >= y+h or y >= b+height
            if separate and width*height < .55*w*h:
                self.label = None
                return False
        self.box, self.absent = detection.box, 0
        return True


class Marker:
    def __init__(self):
        self.waiting = self.creep_since = None
        self.clear_evidence()

    def clear_evidence(self):
        self.cross_at = self.green_at = self.confirmed_bottom = None
        self.cross = False
        self.reset_votes()

    def reset_votes(self):
        self.count = 0
        self.previous = None

    def update(self, line, obs, cfg, now):
        # The two features can enter the camera ROI in either order.
        # Never carry evidence across a camera stall, a lost road or a terminal T.
        if not obs.line_found or obs.shape == "T":
            self.clear_evidence()
            return False
        if obs.shape == "cross" and through_cross(line):
            self.cross_at = now
        self.cross = self.cross_at is not None and now-self.cross_at <= .45
        box = line.green_box
        if not box:
            self.reset_votes()
            return (self.cross and self.green_at is not None and now-self.green_at <= .30
                    and self.waiting is not None)
        x, y, w, h = box
        centre = (x + w/2) / line.mask.shape[1]
        if not (cfg.green_margin <= centre <= 1-cfg.green_margin and .35 <= w/h <= 3):
            self.green_at = None
            self.reset_votes()
            return False
        if self.previous:
            prev_t, prev_x, prev_y = self.previous
            if now-prev_t > .30 or abs(prev_x-centre) > .16 or obs.green_bottom < prev_y-.10:
                self.clear_evidence()
        self.count += 1
        self.previous = now, centre, obs.green_bottom
        if self.count >= cfg.green_confirm and obs.green_bottom >= cfg.green_trigger:
            self.green_at = now
            self.confirmed_bottom = obs.green_bottom
            return self.cross
        self.green_at = None
        return False


class RunReview:
    """No disk writes, no images in ping/live, no unbounded frame queues."""
    labels = {"THINK": "หยุดตัดสินใจ", "ALIGN": "จัดแนว", "SEARCH": "ค้นหาเส้น", "STALL": "ตรวจล้อ",
              "READ": "ยืนยันป้าย", "CROSS": "ถึงจุดเขียว", "TURN_LEFT": "เริ่มเลี้ยวซ้าย",
              "TURN_RIGHT": "เริ่มเลี้ยวขวา", "EXIT": "จับเส้นใหม่", "LOST": "เส้นหาย",
              "DONE": "จอดแล้ว", "FAILED": "หยุดตรวจทาง", "SEEN": "เริ่มเห็นป้าย",
              "STOP_WAIT": "หยุดรอ", "SIGN": "อ่านป้ายสำเร็จ", "PAUSE": "พักรถ"}

    def __init__(self):
        self.photos = deque(maxlen=24)
        self.tips = []
        self.failure = ""
        self.last_side = 0
        self.swings = deque(maxlen=4)
        self.last_sign = None
        self.last_seen = -10.
        self.serial = 0

    def tip(self, message):
        if message not in self.tips:
            self.tips.append(message)

    def inspect(self, frame, panel, events, obs, previous):
        t, m = panel.elapsed, panel.monitor
        mode = panel.run_state.mode
        if mode == "FOLLOW" and obs.shape in ("lane", "curve") and abs(obs.error) > .20:
            side = 1 if obs.error > 0 else -1
            if self.last_side and self.last_side != side:
                self.swings.append(t)
                if len(self.swings) == 4 and t-self.swings[0] < 3:
                    self.tip("รถส่ายหลายครั้ง ลองลด Kp ทีละ 0.01 หรือเพิ่ม Kd ทีละ 0.005 แล้วลองใหม่")
            self.last_side = side
        if m["reason"]:
            self.tip("มีป้ายที่ไม่ผ่านเกณฑ์ ตรวจแสง ระยะป้าย และภาพฝึกในหน้าสอน AI")
        if m["fps"] < 10:
            self.tip("ภาพมาช้า ลองลดความเร็วขณะอ่านป้าย")
        if (m["sign"] or m["candidate"]) and (m["sign"] or "candidate") != self.last_sign and t-self.last_seen > .35:
            events.insert(0, (t, "SEEN", m["sign"]))
            self.last_seen = t
        self.last_sign = m["sign"] or ("candidate" if m["candidate"] else None)
        if previous.turn_direction and mode == "FOLLOW":
            events.append((t, "EXIT", None))
        for _, event, text in events:
            if event == "EXPIRED":
                self.tip("ป้ายหมดอายุก่อนถึงแยก ตรวจตำแหน่งจุดเขียวและเวลาจำป้าย")
            if event == "LOST" and previous.mode != "FOLLOW":
                self.tip("เส้นหาย ลองลดความเร็วและตรวจกรอบภาพในหน้ามองเส้น")
            if event == "LOST" and previous.mode == "FOLLOW":
                self.tip("หลุดเส้น ลองลดเพดานกำลังทีละ 5% แล้วทดสอบโค้งเดิม")
            if event == "DONE" and text == "PARKED":
                self.tip("ตรวจล้อที่เส้น T ถ้าเลยเส้น ลดเวลาขยับต่อทีละ 0.05 วินาที หรือปรับลดกำลังจอด")
            if event == "STALL":
                self.tip("ตรวจแรงออกตัวและทดสอบล้อ หากพื้นเรียบมาก ภาพอาจคล้ายเดิมแม้รถขยับ")
            if event == "FAILED":
                self.tip({"CHECK GAP": "ลดความเร็วก่อนจุดเขียว ตรวจระยะห่างระหว่างแยกและกรอบมองเส้น",
                          "SIGN CONFLICT": "ตรวจว่ามีหลายป้ายในภาพหรือไม่ เพิ่มภาพฝึกจากมุมที่อ่านผิด",
                          "SIGN TIME": "ตรวจจุดเขียวและระยะห่างจากป้าย",
                          "SEARCH LOST": "วางรถกลับบนเส้นและลดความเร็วทางโค้ง",
                          "ALIGN POWER": "ทดสอบแรงหมุนอีกครั้ง แล้วตรวจค่ากำลังเลี้ยวและเพดานที่หน้าตามเส้น",
                          "ALIGN LOST": "ตรวจแนวหลังเลี้ยวและความเร็วหมุน",
                          "CHECK ROAD": "ตรวจเส้นที่ทางแยก",
                          "TURN LOST": "หาเส้นใหม่ไม่เจอ ลองลดความเร็วหมุนและตรวจเวลาเข้าจุดตัด",
                          "CHECK P": "เห็นเส้น T แต่ยังไม่เข้าจอด ทดสอบป้าย P และจุดเขียวสุดท้ายอีกครั้ง"
                          }.get(text, "ตรวจเส้นทางเข้าจอดและลดเวลาขยับต่อหลังเห็นเส้น T"))
            if event == "CROSS" and not panel.run_state.pending and t-self.last_seen < 1.5:
                self.tip("เห็นป้ายแต่ยังยืนยันไม่ทัน ลองลดความเร็วอ่านป้าย")
        # One photo per frame, prioritising the decision over the first sighting.
        labels = [self.labels[k] for _, k, _ in events if k in self.labels]
        if not labels:
            return
        try:
            ok, data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        except cv2.error:
            return
        if ok and data.size <= 80000:
            self.serial += 1
            self.photos.append((self.serial, {
                "title": "{:.1f} s  {}".format(t, " / ".join(labels)),
                "sign": m["sign"] or panel.run_state.pending, "confidence": m["confidence"] if m["sign"] else None,
                "shape": m["shape"], "green": m["green"], "wheels": m["wheels"], "reader": m["reader"],
                "votes": m["votes"], "need": m["need"], "fps": m["fps"], "mode": mode,
            }, data.tobytes()))

    def photo(self, number):
        for serial, meta, data in self.photos:
            if serial == number:
                return dict(meta, jpeg=base64.b64encode(data).decode("ascii"))
        raise ValueError("ภาพนี้หมดอายุแล้ว")


def readiness(panel):
    m, ctx = panel.monitor, panel.ctx
    checks = []
    def check(name, value, level="ok"):
        checks.append((name, value, level))

    lighting = getattr(ctx, "lighting", None)
    if lighting:
        teacher = panel.classroom.app.teacher if panel.classroom else None
        warning = lighting.warning(teacher.models.get(teacher.active) if teacher else None)
        if warning:
            check("แสง", warning, "warn")
    if panel.camera_at is None or ctx.clock()-panel.camera_at > 1:
        check("กล้อง", "รอภาพสด", "bad")
    else:
        fps = m.get("fps", 0)
        check("กล้อง", "{} FPS".format(fps), "warn" if fps < 10 else "ok")
        frames = panel.settings["green_confirm"]
        if panel.practice not in ("line", "sign", "calibrate", "park") and fps and frames/fps >= .6:
            check("จุดเขียว", "{} ภาพที่ {} FPS อาจยืนยันไม่ทัน ลองลดความเร็วก่อนจุดเขียวหรือจำนวนภาพ".format(
                frames, fps), "warn")
    if panel.vision_error:
        check("อ่านป้าย", "อ่านภาพไม่ได้ ตรวจโมเดล", "bad")
    else:
        check("อ่านป้าย", m.get("reader", "classic").upper() + (" #{}".format(m["slot"]) if m.get("slot") else ""))
    if panel.classroom:
        d = panel.driving
        check("รูปแบบ", "NSTRU" if d.profile == "nstru" else "วิทยากร ไม่นับคะแนน")
        teacher = panel.classroom.app.teacher
        runtime = getattr(teacher, "runtime", None)
        issue = runtime.ready_for_race() if runtime else ""
        if issue:
            check("AI", issue, "bad")
        elif panel.needs_ai():
            check("AI", "ทดสอบและเลือก AI ที่หน้าสอน AI หรือเลือกซ้อมเต็มสนาม", "bad")
        elif panel._eligible():
            check("AI", "เลือกโมเดลช่อง {}".format(panel.classroom.app.teacher.active))
        if d.profile in ("nstru", "demo") and panel.practice not in ("sign", "calibrate"):
            missing = 4 - len(d.values)
            check("สอบเทียบ", "เหลือ {} ขั้น".format(missing) if missing else "ครบ 4 ขั้น",
                  "warn" if missing else "ok")
            floor = max([d.values.get(k, 0) for k in ("left","right","launch")])
            stages = [("อ่านป้าย", "sign_speed"), ("เข้าจุดเขียว", "approach_speed"),
                      ("ข้ามแยก", "cross_speed"), ("เข้าจอด", "park_speed")]
            low_power = False
            for label, setting in stages:
                power = round(100*min(panel.settings[setting], d.ceiling))
                if power < floor:
                    low_power = True
                    check(label, "{}% ต่ำกว่าแรงขั้นต่ำ {}% ลองฝึกช่วงนี้".format(power, floor), "warn")
            if floor and not missing and not low_power:
                check("กำลังขับ", "ครบทุกช่วงตั้งแต่ {}%".format(floor))
            turn_limit = min(.28, panel.settings["turn_speed"]) if d.profile == "demo" else panel.settings["turn_speed"]
            if "pivot" in d.values and not d.search_power(turn_limit):
                check("จัดแนว", "แรงหมุนเกินเพดาน รถจะหยุดเมื่อจำเป็นต้องปรับแนว", "warn")
            elif d.search and not d.search_power(turn_limit):
                check("ค้นหาเส้น", "กำลังหมุนเกินเพดาน รถจะหยุดเมื่อหลุดเส้น", "warn")
    if panel.practice == "route" and panel.ctx.clock() >= panel.driving.route_until:
        check("เส้นทาง", "ยืนยันเส้นทางก่อนเริ่ม", "bad")
    if panel.practice == "calibrate":
        if panel.driving.power/100. > ctx.pid["max_speed"]:
            check("ทดสอบล้อ", "ลดกำลังให้ไม่เกิน PID", "bad")
        if panel.watch_only:
            check("ทดสอบล้อ", "ปิดดูอย่างเดียว", "bad")
    elif panel.driving.profile in ("demo", "nstru") and max(panel.driving.values.values(), default=0) > round(ctx.pid["max_speed"]*100):
        check("ตั้งล้อ", "กำลังขั้นต่ำสูงกว่าเพดาน PID", "bad")
    if panel.practice not in ("sign", "calibrate"):
        lost = m.get("shape", "lost") == "lost"
        check("เส้น", "วางรถบนเส้น" if lost else "มองเห็น", "warn" if lost else "ok")
    check("ตั้งล้อ", "{:.2f} / {:.2f}".format(ctx.trim.left_gain, ctx.trim.right_gain))
    check("PID", "Kp {kp}  Kd {kd}".format(**ctx.pid))
    volts = ctx.battery()
    health = getattr(ctx, "ai_health", None)
    if health:
        values = health.current()
        mv = values and values["inputMv"]
        check("ไฟเข้า Jetson", "{:.3f} V".format(mv/1000.) if mv is not None else "อ่านไม่ได้",
              "ok" if mv is not None and mv >= LOW_MV else "warn")
    check("แบตเตอรี่", "{:.1f} V".format(volts) if volts else "อ่านค่าไม่ได้",
          "ok" if volts and volts >= 11.1 else "warn")
    if getattr(panel, "requires_key", False):
        key_ok = panel.key is not None and not panel.key_fault
        check("KEY1", "พบปุ่ม" if key_ok else "ตรวจปุ่ม", "ok" if key_ok else "bad")
        driver = callable(getattr(ctx.robot, "set_motors", None))
        check("มอเตอร์", "พบไดรเวอร์" if driver else "ไม่พบไดรเวอร์", "ok" if driver else "bad")
    return checks
