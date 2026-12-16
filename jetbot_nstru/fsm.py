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

THINK = "THINK"
ALIGN = "ALIGN"
SEARCH = "SEARCH"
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
    think: float = 0.
    align: bool = False
    demo: bool = False
    search: bool = False
    align_speed: float = .18  # zero means calibrated pivot exceeds the allowed power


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
    clear_since: Optional[float] = None
    tees: int = 0
    side: int = 0
    side_at: float = 0.
    remembered: float = 0.
    centred_at: Optional[float] = None
    road_lost_at: Optional[float] = None
    road_frames: int = 0

    @property
    def turn_direction(self):
        if self.mode == TURN_LEFT:
            return LEFT
        if self.mode == TURN_RIGHT:
            return RIGHT
        if self.mode in (ALIGN, FAILED) and self.after_cross in (LEFT, RIGHT):
            return self.after_cross
        return None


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
    if obs.shape == "T" and obs.line_found:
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
        since = (state.clear_since if state.count else now) if clear else None
        # During cooldown, a new approach must start upstream of the trigger.
        # A brief dropout alone is insufficient evidence of another junction.
        returning = cfg.demo and state.count >= 2 and obs.green_bottom is not None
        if returning:
            distinct = (state.count >= 3 and state.clear_since is not None and
                        now-state.clear_since >= .09 and obs.line_found and
                        obs.green_bottom < cfg.green_trigger)
            if not distinct:
                return _enter(state, FAILED, now), Command("stop", display="CHECK GAP")
        if returning or (n >= 2 and (now >= state.ignore_until or n >= 5)):
            state = state._replace(locked=False, count=0, ignore_until=now)
        else:
            state = state._replace(count=n, clear_since=since)
            # A confirmed sign can be remembered before the marker lock
            # releases, but only on the clear exit lane, never on green.
            if not (cfg.demo and n >= 3 and obs.sign):
                return state, _track(obs, cfg)
    if state.pending and now >= state.pending_until:
        if cfg.demo:
            return _enter(state, FAILED, now), Command("stop", display="SIGN TIME")
        state = state._replace(pending=None)
    if obs.line_found and obs.shape in ("lane", "curve"):
        side = (1 if obs.error > 0 else -1) if abs(obs.error) >= .12 else 0
        state = state._replace(side=side, side_at=now)
    changed = obs.sign is not None and state.pending != obs.sign
    if changed and state.pending and cfg.demo:
        return _enter(state, FAILED, now), Command("stop", display="SIGN CONFLICT")
    if obs.sign:
        first = now if changed else state.remembered
        until = now + cfg.sign_timeout
        if cfg.demo:
            until = min(until, first + 10.)
        state = state._replace(pending=obs.sign, pending_until=until, remembered=first)
    if (cfg.demo and cfg.search and not obs.line_found and state.side and
            now-state.side_at < .3 and obs.green_bottom is None and (changed or not state.pending)):
        return (_enter(state, SEARCH, now, count=0),
                Command("stop", display=obs.sign if changed else None, beep=changed))
    if obs.marker_ready and obs.line_found and obs.green_bottom is not None and obs.green_bottom >= cfg.green_trigger:
        if cfg.think:
            return _enter(state, THINK, now), Command("stop", display=state.pending or STRAIGHT, beep=changed)
        return _junction(state, now, cfg, changed)
    cmd = _track(obs, cfg)
    if changed:
        cmd = cmd._replace(display=obs.sign, beep=True)
    return state, cmd


def _junction(state, now, cfg, changed):
    action = state.pending or STRAIGHT
    if action == STOP:
        return _enter(state, STOP_WAIT, now), Command("stop", display=STOP, beep=changed)
    after = action if action in (LEFT, RIGHT, PARKING) else None
    return (_enter(state, CROSS, now, after_cross=after),
            Command("drive", cfg.cross_speed, cfg.cross_speed, action if changed else None, changed))


def _align(state, obs, now, cfg):
    # Pivot gently around the axle. Never drive forward to search for an exit.
    if (now-state.entered_at >= 1.4 or obs.shape in ("T", "cross")
            or obs.green_bottom is not None
            or (state.road_lost_at is not None and now-state.road_lost_at >= .65)):
        return _enter(state, FAILED, now), Command("stop", display="ALIGN LOST")
    if not obs.line_found or obs.heading is None or obs.shape not in ("lane", "curve"):
        since = now if state.road_lost_at is None else state.road_lost_at
        return state._replace(road_lost_at=since, count=0, road_frames=0), Command("stop")
    if state.road_lost_at is not None:
        if not state.road_frames:
            return state._replace(road_frames=1), Command("stop")
        state = state._replace(road_lost_at=None, road_frames=0)
    error = obs.error + .45 * obs.heading
    if abs(error) <= .13 and abs(obs.heading) <= .12:
        if state.count + 1 >= cfg.turn_confirm:
            # Only an actual turn consumes a junction. Recovery must see the next marker.
            if state.turn_direction is None:
                return MissionState(entered_at=now, pending=state.pending,
                                    pending_until=state.pending_until, remembered=state.remembered), Command("follow")
            return _finish_action(state, now, cfg), Command("follow")
        return state._replace(count=state.count+1), Command("stop")
    if cfg.align_speed <= 0:
        return _enter(state, FAILED, now), Command("stop", display="ALIGN POWER")
    power = min(cfg.align_speed, cfg.turn_speed) * (1 if error > 0 else -1)
    return state._replace(count=0), Command("drive", power, -power)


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
    if aligned and cfg.align:
        return _enter(state, ALIGN, now, count=0, after_cross=state.turn_direction), Command("stop")
    if count >= cfg.turn_confirm:
        return _finish_action(state, now, cfg), Command("follow")
    state = state._replace(departed=departed, count=count)
    if aligned:
        return state, Command("stop")
    speed = cfg.turn_speed if state.mode == TURN_RIGHT else -cfg.turn_speed
    return state, Command("drive", speed, -speed)


def step(state: MissionState, obs: Observation, now: float,
         cfg: MissionConfig = MissionConfig()) -> Tuple[MissionState, Command]:
    if state.mode in (SEARCH, ALIGN) and state.pending and not state.turn_direction:
        if now >= state.pending_until:
            return _enter(state, FAILED, now), Command("stop", display="SIGN TIME")
        if obs.sign and obs.sign != state.pending:
            return _enter(state, FAILED, now), Command("stop", display="SIGN CONFLICT")
    if state.mode == FOLLOW:
        return _follow(state, obs, now, cfg)

    if state.mode == THINK:
        if obs.shape == "T":
            return _enter(state, FAILED, now), Command("stop", display="CHECK ROAD")
        if cfg.demo and obs.sign and state.pending and obs.sign != state.pending:
            return _enter(state, FAILED, now), Command("stop", display="SIGN CONFLICT")
        if state.road_lost_at is not None and (
                now-state.road_lost_at >= .8 or now-state.entered_at >= cfg.think+.8):
            return _enter(state, FAILED, now), Command("stop", display="CHECK ROAD")
        if not obs.line_found:
            since = now if state.road_lost_at is None else state.road_lost_at
            return state._replace(road_lost_at=since, road_frames=0), Command("stop")
        if obs.sign and not state.pending:
            state = state._replace(pending=obs.sign)
        if state.road_lost_at is not None:
            if state.road_frames == 0:
                return state._replace(road_frames=1), Command("stop")
            state = state._replace(road_lost_at=None, road_frames=0)
        if now-state.entered_at < cfg.think:
            return state, Command("stop")
        return _junction(state, now, cfg, False)

    if state.mode == SEARCH:
        elapsed = now-state.entered_at
        if elapsed >= .75 or obs.green_bottom is not None or obs.shape in ("T", "cross", "wide"):
            return _enter(state, FAILED, now), Command("stop", display="SEARCH LOST")
        if obs.line_found:
            return _enter(state, ALIGN, now, count=0, after_cross=None), Command("stop")
        if elapsed < .25:
            return state, Command("stop")
        power = state.side * min(cfg.turn_speed, .18)
        return state, Command("drive", power, -power)

    if state.mode == ALIGN:
        return _align(state, obs, now, cfg)

    if state.mode == STOP_WAIT:
        if obs.shape == "T":
            return _enter(state, FAILED, now), Command("stop", display="CHECK ROAD")
        if now - state.entered_at < cfg.stop_time:
            # Keep the full stop duration. A dropout requires a stable return.
            if not obs.line_found:
                state = state._replace(road_lost_at=now, road_frames=0)
            elif state.road_lost_at is not None:
                state = state._replace(road_frames=1)
            return state, Command("stop")
        if not obs.line_found or state.road_lost_at is not None:
            if not cfg.demo or now - state.entered_at >= cfg.stop_time + .8:
                return _enter(state, FAILED, now), Command("stop", display="LOST STOP")
            if not obs.line_found:
                return state._replace(road_lost_at=now, road_frames=0), Command("stop")
            if not state.road_frames:
                return state._replace(road_frames=1), Command("stop")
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
        if obs.shape in ("lane", "curve"):
            centred = (obs.line_found and obs.green_bottom is None and obs.heading is not None
                       and abs(obs.heading) <= .14 and abs(obs.error) <= .20)
            state = state._replace(centred_at=now if centred else None)
        if cfg.align and tee and state.count == 1 and (
                state.centred_at is None or now - state.centred_at > 1.0):
            return _enter(state, FAILED, now), Command("stop", display="PARK ANGLE")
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
        # The Studio guard stops the wheels at this deadline between frames.
        if now >= state.entered_at + cfg.park_offset:
            return _enter(state, DONE, now), Command("stop", display="PARKED", beep=True)
        if not obs.line_found:
            return _enter(state, FAILED, now), Command("stop", display="LOST")
        return state, Command("drive", cfg.park_speed, cfg.park_speed)

    return state, Command("stop")
