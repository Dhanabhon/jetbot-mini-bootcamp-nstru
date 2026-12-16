"""Traffic sign recognition with colour and shape (Module 5).

The five sticker signs in stickers/ are told apart like this:
  red blob                      -> STOP (the only red sign)
  blue blob, square (extent~1)  -> PARKING
  blue blob, round (extent~.78) -> arrow; white pixels in the top half lean towards the arrow head
"""
from collections import Counter, deque
from typing import NamedTuple, Optional, Tuple

import cv2
import numpy as np

from .line import Box, largest_contour

LEFT, RIGHT, STRAIGHT, STOP, PARKING = "LEFT", "RIGHT", "STRAIGHT", "STOP", "PARKING"
LABELS = (LEFT, RIGHT, STRAIGHT, STOP, PARKING)


class SignConfig(NamedTuple):
    search_bottom: float = 0.6  # only search above this fraction of frame height; signs stand above the floor
    blue_lower: Tuple[int, int, int] = (100, 120, 50)
    blue_upper: Tuple[int, int, int] = (130, 255, 255)
    red_lower1: Tuple[int, int, int] = (0, 120, 70)  # red wraps around hue 0, so it needs two ranges
    red_upper1: Tuple[int, int, int] = (10, 255, 255)
    red_lower2: Tuple[int, int, int] = (170, 120, 70)
    red_upper2: Tuple[int, int, int] = (180, 255, 255)
    white_s_max: int = 70
    white_v_min: int = 150
    min_area: int = 250  # px; about a 18x18 sign, i.e. still far away
    max_aspect: float = 1.5  # w/h or h/w; rejects long blobs like a blue table edge
    square_extent: float = 0.9  # contour area / box area above this = square sign
    turn_balance: float = 0.15  # top-half white balance beyond this = turn arrow
    adaptive: bool = False


# Studio cameras see a dim, oblique print as well as bright synthetic stickers.
# Keep the notebook thresholds independent from the Studio model input contract.
STUDIO_CONFIG = SignConfig(adaptive=True, square_extent=.86, search_bottom=.80, blue_lower=(95, 75, 30),
                           red_lower1=(0, 125, 45), red_upper1=(5, 255, 255),
                           red_lower2=(166, 105, 45), max_aspect=2.0, white_v_min=75)


class Detection(NamedTuple):
    label: str
    confidence: float  # 0..1, how clearly the deciding feature passed its threshold
    box: Box


def colour_masks(hsv: np.ndarray, cfg: SignConfig) -> Tuple[np.ndarray, np.ndarray]:
    blue = cv2.inRange(hsv, np.array(cfg.blue_lower), np.array(cfg.blue_upper))
    red = cv2.inRange(hsv, np.array(cfg.red_lower1), np.array(cfg.red_upper1)) | cv2.inRange(
        hsv, np.array(cfg.red_lower2), np.array(cfg.red_upper2)
    )
    kernel = np.ones((5, 5), np.uint8)
    return (cv2.morphologyEx(blue, cv2.MORPH_CLOSE, kernel), cv2.morphologyEx(red, cv2.MORPH_CLOSE, kernel))


def arrow_balance(hsv_crop: np.ndarray, contour_in_crop, cfg: SignConfig) -> float:
    """(left - right) / total of white pixels in the top half of the sign.

    > 0 means the arrow head is on the left. Eroding the sign shape first drops the white rim.
    """
    height, width = hsv_crop.shape[:2]
    shape = np.zeros((height, width), np.uint8)
    cv2.drawContours(shape, [contour_in_crop], -1, 1, -1)
    inner = cv2.erode(shape, np.ones((3, 3), np.uint8), iterations=max(1, int(0.12 * width)))
    white = (hsv_crop[:, :, 1] < cfg.white_s_max) & (hsv_crop[:, :, 2] > cfg.white_v_min) & (inner > 0)
    top = white[: height // 2]
    left = int(top[:, : width // 2].sum())
    right = int(top[:, width // 2 :].sum())
    return (left - right) / float(max(1, left + right))


def _studio_arrow(hsv, contour, cfg):
    """Measure the white head relative to the local sign, abstaining on blank discs."""
    h, w = hsv.shape[:2]
    inside = np.zeros((h, w), np.uint8)
    cv2.drawContours(inside, [contour], -1, 1, -1)
    inner = cv2.erode(inside, np.ones((3, 3), np.uint8),
                      iterations=max(1, int(.08 * min(w, h))), borderValue=0) > 0
    value = hsv[:, :, 2]
    if not inner.any():
        return None
    # The unlit arrow is grey. Use the colour of the printed ink as a reference.
    floor = max(42, min(150, int(np.median(value[inner])) - 8))
    white = inner & (hsv[:, :, 1] < cfg.white_s_max) & (value > floor)
    ys, xs = np.nonzero(white)
    head = xs[ys < h / 2.]
    if (len(head) < max(4, .012*w*h) or len(xs)-len(head) < max(3, .009*w*h)
            or len(xs) > .62*inner.sum() or np.ptp(ys) < h*.32):
        return None
    return float(np.clip(((w-1)*.5 - head.mean()) * 3.5 / w, -1, 1))


def _plausible(contour, cfg: SignConfig) -> bool:
    _, _, w, h = cv2.boundingRect(contour)
    return max(w, h) / float(max(1, min(w, h))) <= cfg.max_aspect


class SignFeatures(NamedTuple):
    """What detect_sign measured on the biggest sign blob, for showing while tuning."""

    colour: str  # "blue" or "red"
    box: Box
    extent: float  # contour area / box area: ~0.78 round, ~1.0 square
    balance: Optional[float]  # top-half white (left - right) / total; None for red signs
    readable: bool = True


def sign_features(frame: np.ndarray, cfg: SignConfig = SignConfig()) -> Optional[SignFeatures]:
    """Colour, box, extent and arrow balance of the biggest sign in the upper part of the frame, or None."""
    studio = cfg.adaptive
    search = frame[: int(frame.shape[0] * cfg.search_bottom)]
    hsv = cv2.cvtColor(search, cv2.COLOR_BGR2HSV)
    if studio:
        # Lower the brightness floor only in a dim scene, keeping hue bounds fixed.
        light = int(cv2.mean(hsv[:, :, 2])[0])
        v = max(18, min(30, light // 5))
        cfg = cfg._replace(blue_lower=cfg.blue_lower[:2] + (v,))
    blue, red = colour_masks(hsv, cfg)
    candidates = []
    for colour, mask in (("blue", blue), ("red", red)):
        contour = largest_contour(mask, cfg.min_area)
        if contour is not None and _plausible(contour, cfg):
            # A brightened shirt or backdrop may fill a corner of the search area.
            # Prefer an intact card over a corner cut off on both axes. A lone
            # cropped sign is still usable when approaching it at close range.
            x, y, w, h = cv2.boundingRect(contour)
            corner = (x == 0 or x+w == search.shape[1]) and (y == 0 or y+h == search.shape[0])
            candidates.append((not (studio and corner), cv2.contourArea(contour), colour, contour))
    if not candidates:
        return None

    _, _, colour, contour = max(candidates, key=lambda item: item[:2])
    x, y, w, h = cv2.boundingRect(contour)
    extent = cv2.contourArea(contour) / float(w * h)
    if studio:
        # Close breaks across the white printing before measuring tilted cards.
        contour = cv2.convexHull(contour)
        rw, rh = cv2.minAreaRect(contour)[1]
        extent = min(1., cv2.contourArea(contour) / max(1., rw*rh))
    balance = None
    readable = True
    if colour == "blue" and extent < cfg.square_extent:
        measure = _studio_arrow if studio else arrow_balance
        balance = measure(hsv[y : y + h, x : x + w], contour - [x, y], cfg)
        readable = balance is not None
    return SignFeatures(colour, (x, y, w, h), extent, balance, readable)


def classify(features: SignFeatures, cfg: SignConfig = SignConfig()) -> Optional[Detection]:
    """Turn measured features into a label: red is STOP, square blue is PARKING, round blue follows the arrow."""
    if not features.readable:
        return None
    if features.colour == "red":
        return Detection(STOP, 1.0, features.box)
    if features.balance is None:
        confidence = (features.extent - .78) / max(.01, cfg.square_extent - .78)
        return Detection(PARKING, min(1.0, max(0., confidence)), features.box)
    confidence = min(1.0, abs(features.balance) / (2 * cfg.turn_balance))
    if features.balance > cfg.turn_balance:
        return Detection(LEFT, confidence, features.box)
    if features.balance < -cfg.turn_balance:
        return Detection(RIGHT, confidence, features.box)
    return Detection(STRAIGHT, 1.0 - confidence, features.box)


def detect_sign(frame: np.ndarray, cfg: SignConfig = SignConfig()) -> Optional[Detection]:
    """Biggest sign in the upper part of the frame, or None."""
    features = sign_features(frame, cfg)
    return classify(features, cfg) if features else None


def white_mask(hsv: np.ndarray, cfg: SignConfig = SignConfig()) -> np.ndarray:
    """255 where a pixel counts as the white of an arrow (low saturation, bright)."""
    return (((hsv[:, :, 1] < cfg.white_s_max) & (hsv[:, :, 2] > cfg.white_v_min)) * 255).astype(np.uint8)


class SignVoter:
    """Majority vote over the last few frames so one blurred frame cannot change the plan."""

    def __init__(self, window: int = 7, min_votes: int = 4):
        if not 0 < min_votes <= window:
            raise ValueError("need 0 < min_votes <= window, got {} and {}".format(min_votes, window))
        self.min_votes = min_votes
        self._recent = deque(maxlen=window)

    def update(self, label: Optional[str]) -> Optional[str]:
        """Add this frame's label (None = no sign) and return the confirmed label, if any."""
        self._recent.append(label)
        counts = Counter(item for item in self._recent if item is not None)
        if not counts:
            return None
        best, votes = counts.most_common(1)[0]
        return best if votes >= self.min_votes else None

    def tally(self):
        votes = Counter(v for v in self._recent if v)
        return max(votes.values(), default=0), self._recent.maxlen

    def reset(self) -> None:
        self._recent.clear()
