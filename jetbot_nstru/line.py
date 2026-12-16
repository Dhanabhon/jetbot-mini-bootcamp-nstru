"""Line detection (Module 3): ROI, black-line mask, centroid and the green intersection marker.

All coordinates returned are in full-frame pixels so they can be drawn straight onto the frame.
"""
from typing import NamedTuple, Optional, Tuple

import cv2
import numpy as np

Box = Tuple[int, int, int, int]  # x, y, w, h


class LineConfig(NamedTuple):
    roi_top: float = 0.55  # ROI starts at this fraction of frame height; above it is far floor and signs
    black_v_max: int = 90  # HSV value below this counts as black line
    use_adaptive: bool = False  # adaptive threshold copes with uneven light but breaks up wide blobs
    adaptive_block: int = 31  # must be odd
    adaptive_c: int = 10
    min_line_area: int = 150  # px; smaller blobs are noise or dirt
    green_lower: Tuple[int, int, int] = (35, 80, 50)
    green_upper: Tuple[int, int, int] = (90, 255, 255)
    min_green_area: int = 400


class LineResult(NamedTuple):
    found: bool
    cx: Optional[int]  # line centroid x; None when no line
    cy: Optional[int]
    error: float  # (cx - centre) / half width, in -1..1; 0 when no line
    width_ratio: float  # line blob width / ROI width; near 1 means a horizontal line (T junction)
    green_box: Optional[Box]
    roi_box: Box
    mask: np.ndarray  # ROI-sized binary mask of the line


def roi_box(frame_shape: Tuple[int, ...], cfg: LineConfig) -> Box:
    height, width = frame_shape[:2]
    top = int(height * cfg.roi_top)
    return 0, top, width, height - top


def line_mask(roi_bgr: np.ndarray, cfg: LineConfig) -> np.ndarray:
    """255 where the black line is, 0 elsewhere."""
    if cfg.use_adaptive:
        gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
        mask = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, cfg.adaptive_block, cfg.adaptive_c
        )
    else:
        value = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)[:, :, 2]
        mask = np.where(value < cfg.black_v_max, 255, 0).astype(np.uint8)
    kernel = np.ones((3, 3), np.uint8)
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)


def green_mask(roi_bgr: np.ndarray, cfg: LineConfig) -> np.ndarray:
    hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, np.array(cfg.green_lower), np.array(cfg.green_upper))


def largest_contour(mask: np.ndarray, min_area: float):
    """Largest external contour with at least min_area pixels, or None."""
    found = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = found[-2]  # OpenCV 3 returns 3 values, OpenCV 4 returns 2
    big = [c for c in contours if cv2.contourArea(c) >= min_area]
    return max(big, key=cv2.contourArea) if big else None


def detect_line(frame: np.ndarray, cfg: LineConfig = LineConfig()) -> LineResult:
    box = roi_box(frame.shape, cfg)
    x0, y0, width, height = box
    roi = frame[y0 : y0 + height, x0 : x0 + width]
    mask = line_mask(roi, cfg)
    green = largest_contour(green_mask(roi, cfg), cfg.min_green_area)
    green_box = None
    if green is not None:
        gx, gy, gw, gh = cv2.boundingRect(green)
        green_box = (gx + x0, gy + y0, gw, gh)

    # A detached arm can enter at the top or linger at the bottom after
    # crossing. Keep it from pulling PID away from a single visible stem.
    contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]
    candidates = [c for c in contours if cv2.contourArea(c) >= cfg.min_line_area]
    if len(contours) > 1:
        stems, corners = [], []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if (y + h >= .9 * height and h >= .6 * height and w < .4 * width
                    and cv2.contourArea(contour) >= cfg.min_line_area):
                stems.append(contour)
            elif ((y + h < .55 * height or y > .45 * height)
                  and (x == 0 or x + w == width) and w < .5 * width):
                corners.append(contour)
        if len(stems) == 1 and len(corners) == 1:
            cv2.drawContours(mask, corners, -1, 0, cv2.FILLED)
            candidates = [c for c in candidates if c is not corners[0]]
    line = max(candidates, key=cv2.contourArea) if candidates else None
    if line is None:
        return LineResult(False, None, None, 0.0, 0.0, green_box, box, mask)

    moments = cv2.moments(line)
    cx = int(moments["m10"] / moments["m00"])
    cy = int(moments["m01"] / moments["m00"])
    half = width / 2.0
    error = max(-1.0, min(1.0, (cx - half) / half))
    width_ratio = cv2.boundingRect(line)[2] / float(width)
    return LineResult(True, cx + x0, cy + y0, error, width_ratio, green_box, box, mask)


def lane_heading(line):
    """Horizontal displacement (fraction of image width) from near to far lane.

    Use an independent centre in all three bands. Reject a broken or folded
    line rather than treating the mean of unrelated blobs as a straight exit.
    """
    if not line.found or line.width_ratio >= .45:
        return None
    centres = []
    for band in np.array_split(line.mask, 3):
        columns = np.flatnonzero((band != 0).mean(axis=0) >= .20)
        if len(columns) < 3 or np.any(np.diff(columns) > 4):
            return None
        centres.append(columns.mean() / band.shape[1])
    far, mid, near = centres
    if abs(mid - (far + near)/2) > .08:
        return None
    return float(far - near)


def _level_bar(mask):
    """Estimate the angle only from a coherent black stripe on both sides."""
    h, w = mask.shape
    # The centre contains the longitudinal stem; exclude it from the fit.
    x = np.r_[0:w//3:3, 2*w//3:w:3]
    sample = mask[:, x] != 0
    top = sample.argmax(axis=0)
    bottom = h - sample[::-1].argmax(axis=0)
    valid = ((top > 0) & (bottom < h) & (bottom-top >= 3) &
             (bottom-top <= .45*h) & (sample.sum(axis=0) >= .85*(bottom-top)))
    x = x[valid]
    if (x < w//3).sum() < w/48 or (x >= 2*w//3).sum() < w/48:
        return mask
    y = (top[valid]+bottom[valid])*.5
    dx = x-x.mean()
    slope = dx.dot(y-y.mean()) / dx.dot(dx)
    if not .02 <= abs(slope) <= .30:
        return mask
    if np.mean(np.abs(y-y.mean()-slope*dx) <= max(2, .03*h)) < .85:
        return mask
    matrix = np.array([[1., 0., 0.], [-slope, 1., slope*w/2]])
    return cv2.warpAffine(mask, matrix, (w, h), flags=cv2.INTER_NEAREST)


def visible_stem(line, approaching=False):
    """Check for a narrow road in consecutive rows, independent of a wide bar."""
    if not line.found:
        return False
    black = line.mask != 0
    h, w = black.shape
    depth = max(4, h//6)
    if approaching:
        # A leading arm near the top, with a centred stem still below it.
        if not (black[:h//2].mean(axis=1) >= .25).any():
            return False
        if (black[h//2:, w//3:2*w//3].sum(axis=1) < .02*w).any():
            return False
        bands = [black[-depth:]]
    else:
        bands = [black[:depth], black[-depth:]]
    for band in bands:
        width = band.sum(axis=1)
        middle = band[:, w//3:2*w//3].sum(axis=1)
        if ((middle >= .02*w) & (width <= .28*w)).mean() >= .8:
            return True
    return False


def through_cross(line):
    """A transverse bar with a narrow central track entering and leaving it."""
    black = _level_bar(line.mask) != 0
    h, w = black.shape
    rows = np.flatnonzero(black.mean(axis=1) >= .65)
    if len(rows) < 3:
        return False
    top, bottom = rows[0], rows[-1] + 1
    if bottom-top > .45*h or len(rows) < .8*(bottom-top):
        return False
    # A rounded stem end can protrude a few pixels above a thin T.
    # Require an actual exit continuing beyond that cap.
    exit_lane = black[max(0, top-h//5):top, w//4:3*w//4]
    if top < max(5, .12*h) or (exit_lane.sum(axis=1) >= .015*w).mean() < .8:
        return False
    depth = max(4, h//8)
    for band in (black[max(0, top-depth):top], black[bottom:bottom+depth]):
        if len(band) < 3:
            return False
        columns = band.mean(axis=0) >= .6
        if columns.mean() > .45 or columns[w//4:3*w//4].sum() < .015*w:
            return False
    return True


def track_shape(line):
    """Separate a through-cross from a terminal T and a narrow, aligned exit lane."""
    if not line.found:
        return "lost"
    mask = _level_bar(line.mask)
    h, w = mask.shape
    black = mask != 0
    rows = np.flatnonzero(black.mean(axis=1) >= .65)
    if len(rows) >= 3:
        top, bottom = rows[0], rows[-1] + 1
        # Require a stem connected to the bar from below and clear floor above.
        if (top >= .10*h and bottom <= .87*h and bottom-top <= .44*h
                and len(rows) >= .8*(bottom-top)):
            stem = black[bottom:, w//3:2*w//3]
            if (np.mean(stem.mean(axis=1) > .04) >= .8
                    and black[:top].mean(axis=0).max() < .45):
                return "T"
        return "cross"
    if line.width_ratio > .52:
        return "wide"
    centers = []
    for band in (black[:h//3], black[2*h//3:]):
        x = np.nonzero(band)[1]
        if len(x) < .012 * band.size:
            return "curve"
        centers.append(x.mean()/w)
    return "lane" if abs(centers[0]-centers[1]) < .18 else "curve"
