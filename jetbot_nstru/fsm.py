"""Mission state machine (Module 6): pre-fetch the sign, act on the green marker.

step() is a pure function: same state + observation + time in, same new state + command out.
That makes it testable without a robot, and the notebook loop stays a thin shell around it:

    state = MissionState()
    while state.mode not in (DONE, FAILED):
        obs = observe(frame)                      # from detect_line + SignVoter
        state, cmd = step(state, obs, time.monotonic())
        apply(cmd)                                # PID for "follow", raw motors otherwise
"""
from typing import NamedTuple, Optional, Tuple

from .signs import LEFT, PARKING, RIGHT, STOP, STRAIGHT

FOLLOW = "FOLLOW"
CROSS = "CROSS"
TURN_LEFT = "TURN_LEFT"
TURN_RIGHT = "TURN_RIGHT"
STOP_WAIT = "STOP_WAIT"
PARK_APPROACH = "PARK_APPROACH"
DONE = "DONE"
FAILED = "FAILED"
PARK_OFFSET = "PARK_OFFSET"


class MissionConfig(NamedTuple):
    green_trigger: float = 0.85  # act when the green box bottom passes this fraction of frame height
    cross_time: float = 0.35  # s; drive straight onto the intersection before turning
    cross_speed: float = 0.35
    turn_speed: float = 0.35
    min_turn_time: float = 0.35  # s; ignore the line we are turning away from
    max_turn_time: float = 2.0  # s; stop when the exit lane is not confirmed
    turn_done_error: float = 0.3  # |error| below this after min_turn_time = new line found
    stop_time: float = 3.2  # s; rules need 3 s with wheels still, keep a margin
    cooldown: float = 1.0  # s after an action where green markers and signs are ignored
    park_width: float = 0.7
    sign_timeout: float = 2.5
    turn_confirm: int = 3
    park_speed: float = 0.20
    park_offset: float = 0.0  # seconds after confirmed T
    park_confirm: int = 3
    green_confirm: int = 3
    green_area: int = 400
    green_margin: float = .15
    sign_speed: float = .23
    approach_speed: float = .20


class Observation(NamedTuple):
    line_found: bool
    error: float  # normalised line error, -1..1
    width_ratio: float  # LineResult.width_ratio
    green_bottom: Optional[float]  # green box bottom / frame height, None when not visible
    sign: Optional[str]  # label confirmed by SignVoter
    shape: str = "lane"
    heading: Optional[float] = 0.
    marker_ready: bool = True


class MissionState(NamedTuple):
    mode: str = FOLLOW
    pending: Optional[str] = None  # sign read ahead of the next green marker
    after_cross: Optional[str] = None  # what CROSS hands over to: LEFT, RIGHT, PARKING or None
    entered_at: float = 0.0  # time the current mode started
    ignore_until: float = 0.0
    pending_until: float = 0.0
    departed: bool = False
    count: int = 0
    locked: bool = False
    tees: int = 0


class Command(NamedTuple):
    kind: str  # "follow" (caller runs PID), "drive" (use left/right as given) or "stop"
    left: float = 0.0
    right: float = 0.0
    display: Optional[str] = None  # new OLED text, None = leave the screen as it is
    beep: bool = False


def _enter(state: MissionState, mode: str, now: float, **changes) -> MissionState:
    return state._replace(mode=mode, entered_at=now, **changes)


def _finish_action(state: MissionState, now: float, cfg: MissionConfig) -> MissionState:
    return MissionState(entered_at=now, ignore_until=now + cfg.cooldown, locked=True)


def _track(obs, cfg):
    if not obs.line_found or obs.shape == "T":
        return Command("stop")
    if obs.shape in ("cross", "wide"):
        return Command("drive", cfg.cross_speed, cfg.cross_speed)
    return Command("follow")


def _follow(state, obs, now, cfg):
    # A terminal bar is a stop even when the parking sign was missed.
    # Only PARK_APPROACH may award a finish.
    if obs.shape == "T" and obs.line_found and obs.green_bottom is None:
        state = state._replace(tees=state.tees + 1)
        if state.tees >= cfg.park_confirm:
            return _enter(state, FAILED, now), Command("stop", display="CHECK P")
        return state, Command("stop")
    if state.tees:
        state = state._replace(tees=0)
    if state.locked:
        # Five clear frames can release early between close junctions.
        # Even after the timer expires, never repeat a marker still in view.
        clear = obs.green_bottom is None and obs.line_found and obs.shape in ("lane", "curve")
        n = state.count + 1 if clear else 0
        if n < 2 or (now < state.ignore_until and n < 5):
            return state._replace(count=n), _track(obs, cfg)
        state = state._replace(locked=False, count=0, ignore_until=now)
    if state.pending and now >= state.pending_until:
        state = state._replace(pending=None)
    changed = obs.sign is not None and state.pending != obs.sign
    if obs.sign:
        state = state._replace(pending=obs.sign, pending_until=now + cfg.sign_timeout)
    if obs.marker_ready and obs.line_found and obs.green_bottom is not None and obs.green_bottom >= cfg.green_trigger:
        action = state.pending or STRAIGHT
        if action == STOP:
            return _enter(state, STOP_WAIT, now), Command("stop", display=STOP, beep=changed)
        after = action if action in (LEFT, RIGHT, PARKING) else None
        return (_enter(state, CROSS, now, after_cross=after),
                Command("drive", cfg.cross_speed, cfg.cross_speed, action if changed else None, changed))
    cmd = _track(obs, cfg)
    if changed:
        cmd = cmd._replace(display=obs.sign, beep=True)
    return state, cmd


def _turn(state, obs, now, cfg):
    elapsed = now - state.entered_at
    if elapsed >= cfg.max_turn_time:
        return _enter(state, FAILED, now), Command("stop", display="TURN LOST")
    departed = state.departed or not obs.line_found or abs(obs.error) > .45
    aligned = (departed and elapsed >= cfg.min_turn_time and obs.line_found
               and obs.shape == "lane" and obs.width_ratio < .45
               and obs.heading is not None and abs(obs.heading) <= .14
               and abs(obs.error) < cfg.turn_done_error)
    count = state.count + 1 if aligned else 0
    if count >= cfg.turn_confirm:
        return _finish_action(state, now, cfg), Command("follow")
    state = state._replace(departed=departed, count=count)
    if aligned:
        return state, Command("stop")
    speed = cfg.turn_speed if state.mode == TURN_RIGHT else -cfg.turn_speed
    return state, Command("drive", speed, -speed)


def step(state: MissionState, obs: Observation, now: float,
         cfg: MissionConfig = MissionConfig()) -> Tuple[MissionState, Command]:
    if state.mode == FOLLOW:
        return _follow(state, obs, now, cfg)

    if state.mode == STOP_WAIT:
        if now - state.entered_at < cfg.stop_time:
            return state, Command("stop")
        if not obs.line_found:
            return _enter(state, FAILED, now), Command("stop", display="LOST STOP")
        return (_enter(state, CROSS, now, after_cross=None),
                Command("drive", cfg.cross_speed, cfg.cross_speed))

    if state.mode == CROSS:
        if now - state.entered_at < cfg.cross_time:
            return state, Command("drive", cfg.cross_speed, cfg.cross_speed)
        if state.after_cross == LEFT:
            return _enter(state, TURN_LEFT, now), Command("drive", -cfg.turn_speed, cfg.turn_speed)
        if state.after_cross == RIGHT:
            return _enter(state, TURN_RIGHT, now), Command("drive", cfg.turn_speed, -cfg.turn_speed)
        if state.after_cross == PARKING:
            return MissionState(mode=PARK_APPROACH, entered_at=now), _track(obs, cfg)
        return _finish_action(state, now, cfg), _track(obs, cfg)

    if state.mode in (TURN_LEFT, TURN_RIGHT):
        return _turn(state, obs, now, cfg)

    if state.mode == PARK_APPROACH:
        # Arm parking only after leaving the last intersection on a visible lane.
        left_cross = state.departed or (obs.line_found and obs.shape == "lane" and obs.green_bottom is None)
        tee = (left_cross and obs.line_found and obs.shape == "T"
               and obs.green_bottom is None and obs.width_ratio >= cfg.park_width)
        count = state.count + 1 if tee else 0
        state = state._replace(count=count, departed=left_cross)
        if count >= cfg.park_confirm:
            if cfg.park_offset > 0:
                return _enter(state, PARK_OFFSET, now), Command("drive", cfg.park_speed, cfg.park_speed)
            return _enter(state, DONE, now), Command("stop", display="PARKED", beep=True)
        if not obs.line_found or tee:
            return state, Command("stop")
        if obs.shape == "T":
            return _enter(state, FAILED, now), Command("stop", display="CHECK T")
        if obs.shape in ("cross", "wide"):
            return state, Command("drive", cfg.park_speed, cfg.park_speed)
        return state, Command("follow")

    if state.mode == PARK_OFFSET:
        if not obs.line_found:
            return _enter(state, FAILED, now), Command("stop", display="LOST")
        if now-state.entered_at >= cfg.park_offset:
            return _enter(state, DONE, now), Command("stop", display="PARKED", beep=True)
        return state, Command("drive", cfg.park_speed, cfg.park_speed)

    return state, Command("stop")
