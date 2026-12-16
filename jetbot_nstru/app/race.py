"""Race day panel: tune on the browser tabs, then KEY1 on the robot runs the clock for the whole run.

KEY1 (short press): start the run and its clock from READY, pause the robot to re-place it (the clock keeps
running), then go on from the same clock. Hold KEY1 for 2 s to clear the clock for the next run. A parked run
keeps its time on the OLED until that hold, so a stray press cannot wipe it. No time limit; a lost line pauses
a KEY1 run the same way. A KEY1 run keeps going when the browser loses the robot; Stop / Space on the page
still ends it. A run started with the page's Start button behaves like the mission tab.
"""
from .page import replace_required
from .line import LinePanel
from .race_support import Marker
from .mission import LOG_PATH, LOST_LINE_STOP, MissionPanel, bonus_parts
from .pid import PidPanel
from .signs import SignPanel
from .trim import TrimPanel
from ..fsm import CROSS, PARKING, MissionState

KEY_DEBOUNCE = 0.5  # s; a contact bounce or a second press sooner than this is ignored
KEY_HOLD = 2.0  # s held down = clear the clock for the next run
PARK_BONUS = 3.0  # rules: the only bonus, for stopping on the T line


def parking_bonus(events):
    """Seconds of bonus under the race rules: 3 s if the robot parked, nothing else."""
    return PARK_BONUS if bonus_parts(events)["parked"] else 0.0


class KeyPresses:
    """Turns the key level read every frame into "press" (a short press, on release) and "hold" events."""

    def __init__(self, debounce=KEY_DEBOUNCE, hold=KEY_HOLD):
        self.debounce, self.hold = debounce, hold
        self._down = False
        self._last = float("-inf")  # when the last accepted press went down
        self._since = None  # when the current accepted press went down
        self._held = False

    def cancel_press(self):
        # Keep the physical level until release. Resetting the whole reader
        # would interpret another held frame as a new down edge.
        self._since = None

    def update(self, down, now):
        """"press" when a short press is let go, "hold" once a press lasts `hold` s, otherwise None.

        A press that starts under `debounce` s after the last one is a contact bounce and is ignored.
        """
        event = None
        if down and not self._down:
            if now - self._last >= self.debounce:
                self._since = self._last = now
            else:
                self._since = None
        elif down and self._since is not None and not self._held and now - self._since >= self.hold:
            event, self._held = "hold", True
        elif not down and self._down:
            if self._since is not None and not self._held:
                event = "press"
            self._since, self._held = None, False
        self._down = down
        return event


def open_key1():
    """The board's KEY1, or None when it can't be read (no GPIO library, e.g. on a laptop)."""
    from ..hardware import Key1
    try:
        return Key1()
    except Exception as exc:
        print("อ่านปุ่ม KEY1 ไม่ได้ ({})".format(exc))
        return None


class RacePanel(MissionPanel):
    """MissionPanel plus KEY1. It keeps the name "mission" so the page script and the /live screen work unchanged."""

    title = "แข่ง (KEY1)"
    time_limit = None  # rules: no time limit; a stuck robot is re-placed or the judge ends the run
    bonus_rule = staticmethod(parking_bonus)
    controls = replace_required(MissionPanel.controls,
        ("<h2>วิ่งภารกิจเต็ม (Module 6–7)</h2>", '<h2>วันแข่ง: KEY1 เริ่มจับเวลา · กดอีกครั้งหยุดรถเพื่อวางใหม่ (เวลาเดินต่อ) · กดค้าง 2 วินาทีล้างเวลา</h2>\n'
        '<p class="hint" id="mission_key" aria-live="polite"></p>'))
    script = MissionPanel.script + """
const missionShow = panels.mission.show;
panels.mission.show = s => { missionShow(s); $("mission_key").textContent = s.key; };
"""

    def __init__(self, ctx, key=None, watch_only=False, log_path=LOG_PATH):
        """key: anything with pressed(); None opens the board's KEY1, False means no key."""
        super().__init__(ctx, watch_only=watch_only, log_path=log_path)
        self.key = open_key1() if key is None else (key or None)
        self.presses = KeyPresses()
        self.key_run = False  # the current run was started with KEY1
        self.resume_sign = None
        self.paused = False  # stopped for a re-placement; the clock keeps running
        self.replacements = 0
        self._oled = None  # OLED text to show after this frame, over the FSM's own word

    def _key_down(self):
        return self.key.pressed()

    def step(self, frame, now, fps):
        down = self._key_down() if self.key is not None else False
        if down is None:
            self.presses = KeyPresses()
            self.halt("อ่านปุ่ม KEY1 ไม่ได้ ตรวจการเชื่อมต่อ")
            return frame, None
        event = self.presses.update(down, now) if self.key is not None else None
        with self._lock:
            if self.paused:
                self.elapsed = now - self.started
            if self.paused and self.resume_sign and now >= self.resume_sign.pending_until:
                label = self.resume_sign.pending
                self.resume_sign = None
                self.expired_sign = label
                self.message = "คำสั่ง {} หมดอายุแล้ว วางรถก่อนป้าย {} เพื่ออ่านใหม่".format(label, label)
                self._event("EXPIRED", label)
                self._oled = "READ " + label
        if event == "press":
            self._toggle(now)
        elif event == "hold":
            self._clear()
        picture, motors = super().step(frame, now, fps)
        with self._lock:
            text, self._oled = self._oled, None
        if text is not None:
            self.ctx.show(text)
        return picture, motors

    def page_optional(self):
        with self._lock:
            return self.running and self.key_run and self.practice != "calibrate"

    def _toggle(self, now):
        with self._lock:
            if self.running and self.practice in ("calibrate", "route"):
                self._finish("ยุติการสาธิตด้วย KEY1", False)
            elif self.running:
                self._pause("หยุดด้วย KEY1")
            elif self.paused:
                self._resume(now)
            elif self.result is not None and self.result["finished"]:
                self.message = "จบภารกิจแล้ว กดค้าง KEY1 2 วินาทีเพื่อล้างเวลาก่อนเริ่มรอบใหม่"
                return
            else:
                self._start()
                self.key_run = True
                self.message = ("กด KEY1 อีกครั้งเพื่อจบการสาธิต" if self.practice in ("route", "calibrate")
                                else "เริ่มด้วย KEY1 · กดอีกครั้งเพื่อหยุดวางรถใหม่")
        self.ctx.beep()

    def _clear(self):
        with self._lock:
            if self.running or self.paused:
                self._finish("ล้างเวลาด้วย KEY1 (ไม่จบภารกิจ)", finished=False)
            self._new_run()
            self.result, self.paused, self.replacements, self.key_run = None, False, 0, False
            self.message, self.level = "พร้อม: วางรถที่ START แล้วกด KEY1", ""
            self._oled = "READY"
        self.ctx.beep()

    # ---- helpers (call with the lock held) -----------------------------------------------------------------

    def _start(self):
        self.key_run = False  # the page's Start button; _toggle sets it after a KEY1 press
        self.paused, self.replacements = False, 0
        super()._start()

    def _pause(self, why):
        self.presses.cancel_press()
        self.running, self.paused = False, True
        self.resume_sign = None
        # P is committed on entry to CROSS, not while it is still a pending sign.
        if (self.run_state.mode in ("PARK_APPROACH", "PARK_OFFSET") or
                (self.run_state.mode == CROSS and self.run_state.after_cross == PARKING)):
            self.parking = True
        if self.studio and self.practice == "full":
            if self.parking:
                why += " วางบนเส้นตรงหลังแยก P ก่อนถึง T"
            elif (self.run_state.mode in ("FOLLOW", "SEARCH", "ALIGN") and
                  not self.run_state.turn_direction and self.run_state.pending):
                self.resume_sign = self.run_state
                why += " วางก่อนแยกเดิม หากพักนานให้เริ่มก่อนป้าย"
            elif self.run_state.turn_direction:
                why += " จัดรถให้ตรงบนเส้นทางออกของแยก หลังจุดเขียวเดิม"
            elif self.run_state.locked:
                why += " วางบนเส้นหลังจุดเขียวเดิม ก่อนถึงป้ายถัดไป"
            elif self.run_state.mode in ("THINK", "FAILED", "STOP_WAIT"):
                why += " วางก่อนป้ายเพื่ออ่านใหม่"
            elif self.run_state.mode == "ALIGN" and not self.run_state.turn_direction:
                why += " วางรถกลับบนเส้นก่อนถึงแยก"
            elif self.run_state.mode == CROSS:
                why += " จัดรถให้ตรงบนเส้นทางออกของแยก"
        self.replacements += 1
        self._event("PAUSE", why)
        self.message = "{}: วางรถใหม่ครั้งที่ {} · เวลายังเดิน · กด KEY1 วิ่งต่อ".format(why, self.replacements)
        self.level = "bad"
        self._oled = "PAUSE {}".format(self.replacements)

    def _resume(self, now):
        previous = self.run_state
        self.run_state = MissionState()
        if self.studio and (previous.locked or previous.mode == CROSS or previous.turn_direction):
            # Re-check the exit lane from scratch after the car was moved.
            self.run_state = MissionState(locked=True, ignore_until=now + self.cfg.cooldown)
        if self.practice == "park" or (self.studio and self.parking):
            self.run_state = MissionState(mode="PARK_APPROACH")
        elif self.resume_sign and now < self.resume_sign.pending_until:
            self.run_state = self.run_state._replace(pending=self.resume_sign.pending,
                                                     pending_until=self.resume_sign.pending_until,
                                                     remembered=self.resume_sign.remembered)
        elif self.resume_sign:
            self.expired_sign = self.resume_sign.pending
        self.resume_sign = None
        self.review.failure = ""
        self._event("RESUME", None)
        self.voter.reset()
        self.marker = Marker()
        self.driving.reset()
        self.pid.reset()
        self.lost_since, self.wide_since, self._last = None, None, now
        self.running, self.paused = True, False
        self.message, self.level = "วิ่งต่อ (วางรถใหม่ครั้งที่ {})".format(self.replacements), ""
        self._oled = "GO"
        if self.expired_sign:
            self.message = "อ่านป้าย {} ใหม่ก่อนถึงจุดเขียว".format(self.expired_sign)

    def _fault(self, message):
        self.review.failure = message
        if self.key_run and self.practice == "full":
            self._pause(message)
        else:
            super()._fault(message)

    def _lost_line(self):
        if self.key_run and self.practice == "full":
            self._pause("ไม่เห็นเส้นนานเกิน {:.0f} วินาที".format(LOST_LINE_STOP))
        else:
            super()._lost_line()

    def _finish(self, message, finished):
        super()._finish(message, finished)
        self.paused = False
        if finished and self.result is not None:
            self._oled = "{:.1f} s".format(self.elapsed)  # the official time stays on the OLED

    def _snapshot(self):
        if self.key is None:
            key = "ไม่พบปุ่ม KEY1: ใช้ปุ่ม Start บนหน้านี้ (รถจะหยุดถ้าปิดหน้าเว็บ)"
        elif self.paused:
            key = "หยุดวางรถใหม่ครั้งที่ {} · เวลายังเดิน · กด KEY1 วิ่งต่อ · กดค้าง 2 วินาทีล้างเวลา".format(
                self.replacements)
        elif self.running and self.key_run and self.practice in ("route", "calibrate"):
            key = "กด KEY1 อีกครั้งเพื่อหยุดและยุติรอบนี้"
        elif self.running and self.key_run:
            key = "กำลังวิ่ง เริ่มด้วย KEY1 · Wi-Fi หลุดรถก็ยังวิ่งต่อ · กด KEY1 เพื่อหยุดวางรถใหม่"
        elif self.running:
            key = "กำลังวิ่ง เริ่มจากหน้าเว็บ · ห้ามปิดหน้านี้ · กด KEY1 หยุดวางรถใหม่ หรือ Space เพื่อจบรอบ"
        elif self.result is not None and self.result["finished"]:
            key = "จบภารกิจ {:.1f} วินาที · กดค้าง KEY1 2 วินาทีเพื่อล้างเวลาก่อนรอบใหม่".format(self.result["elapsed"])
        else:
            key = "พร้อม: วางรถที่ START แล้วกด KEY1 (ต้องอยู่แท็บนี้)"
        if self.paused and self.expired_sign:
            key = "คำสั่ง {} หมดอายุแล้ว วางรถก่อนป้าย {} แล้วกด KEY1".format(
                self.expired_sign, self.expired_sign)
        return dict(super()._snapshot(), key=key, paused=self.paused, replacements=self.replacements)

# Tab order for jetbot_race.py: the race tab first, so KEY1 works without opening the page at all.
RACE_PANELS = [RacePanel, TrimPanel, LinePanel, PidPanel, SignPanel]
