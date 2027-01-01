"""Cut-out subjects: how good a mask is, where the picture's interest is, what to do with both (pure math).

A subject finder (ports.SubjectFinder) gives a mask per photo: 1 on the thing in front (a statue, a person,
a tower), 0 on the rest. Not every mask is worth showing: one that touches the sides is a cropped thing, one
that covers everything is no subject, one in fifty pieces is noise. `grade` says how good it is (0–1).
"""
from __future__ import annotations

import numpy as np

SUBJECT_VERSION = 2
MIN_SCORE = 0.55                      # a mask under this is never shown as a cut-out
AREA = (0.03, 0.10, 0.45, 0.75)       # share of the picture: none … good from … to … none
SIDE_LIMIT = 0.10                     # share of the left / right / top border the mask may cover


def ramp(x: float, a: float, b: float) -> float:
    """0 at a, 1 at b (b may be smaller than a), clamped."""
    return float(min(max((x - a) / (b - a), 0.0), 1.0))


def bounding_box(mask: np.ndarray, level: float = 0.5) -> tuple[float, float, float, float] | None:
    """(x0, y0, x1, y1) of the mask as shares of the picture; None for an empty one."""
    on = np.asarray(mask) > level
    if not on.any():
        return None
    ys, xs = np.flatnonzero(on.any(axis=1)), np.flatnonzero(on.any(axis=0))
    h, w = on.shape
    return xs[0] / w, ys[0] / h, (xs[-1] + 1) / w, (ys[-1] + 1) / h


def grade(mask: np.ndarray, largest_piece: float = 1.0) -> dict:
    """{"score", "area", "box", "sides", "solid"} of a mask (floats 0–1, H×W).

    largest_piece: share of the mask in its biggest connected piece (the adapter counts it)."""
    m = np.asarray(mask, float)
    box = bounding_box(m)
    if box is None:
        return {"score": 0.0, "area": 0.0, "box": None, "sides": 0.0, "solid": 0.0}
    on = m > 0.5
    area = float(on.mean())
    a0, a1, a2, a3 = AREA
    size = min(ramp(area, a0, a1), ramp(area, a3, a2))
    sides = float(max(on[:, :2].mean(), on[:, -2:].mean(), on[:2, :].mean()))
    free = ramp(sides, SIDE_LIMIT * 2.5, 0.0)
    soft = float(((m > 0.1) & (m < 0.9)).sum() / max(on.sum(), 1))       # an unsure mask is grey all over
    sure = ramp(soft, 0.35, 0.08)
    x0, y0, x1, y1 = box
    solid = area / max((x1 - x0) * (y1 - y0), 1e-6)
    score = size * (0.25 + 0.75 * free) * (0.4 + 0.6 * sure) * (0.5 + 0.5 * ramp(largest_piece, 0.5, 0.95))
    return {"score": round(float(score), 3), "area": round(area, 4), "sides": round(sides, 4),
            "solid": round(float(solid), 3), "box": [round(float(v), 4) for v in box]}


def crop_window(w: int, h: int, W: int, H: int, focus: tuple[float, float], zoom: float = 1.0) -> tuple[float, float, float, float]:
    """The part of a w×h picture that fills a W×H frame around `focus` (shares), zoomed in by `zoom` ≥ 1:
    (left, top, width, height) in picture pixels, always inside the picture."""
    scale = max(W / w, H / h) * max(zoom, 1.0)
    cw, ch = W / scale, H / scale
    left = min(max(focus[0] * w - cw / 2, 0.0), w - cw)
    top = min(max(focus[1] * h - ch / 2, 0.0), h - ch)
    return left, top, cw, ch


def focus_of(report: dict) -> tuple[float, float]:
    """Where a photo is looked at: the center of its subject when it is a good one, else of its salient
    area, else the middle."""
    for box in ((report.get("grade") or {}).get("box") if (report.get("grade") or {}).get("score", 0) >= 0.3 else None,
                report.get("salient")):
        if box:
            return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return 0.5, 0.5


def base_row(mask: np.ndarray) -> int:
    """The row a cut-out is cut at so that it rises from the bottom edge of the frame instead of floating: the last
    one where it is still as wide as its foot (a base seen from a corner, legs or torn edges stay out of the frame).
    Never more than a quarter of its height is lost."""
    solid = np.asarray(mask) > 0.5
    rows = np.flatnonzero(solid.any(axis=1))
    if not rows.size:
        return 0
    top, bottom = int(rows[0]), int(rows[-1]) + 1
    low = top + int((bottom - top) * 0.75)
    width = solid[low:bottom].sum(axis=1)
    return low + int(np.flatnonzero(width >= 0.90 * width.max())[-1]) + 1


def standing(mask: np.ndarray, labels: np.ndarray, foot: int) -> np.ndarray:
    """The mask with only the pieces that reach its foot: a second person cut at the knees would hang in the air.

    labels: the number of the piece of every pixel (0 = none)."""
    reach = max(int((foot - np.flatnonzero((mask > 0.5).any(axis=1))[0]) * 0.02), 2)
    keep = np.unique(labels[max(foot - reach, 0):foot])
    return np.where(np.isin(labels, keep[keep > 0]), mask, 0)
