"""Where things end up when a graphic is drawn: a canvas that draws nothing and works out the box of every
text and shape in frame coordinates, through any translate / rotate / scale / perspective.

The camera uses it to keep the words inside the safe zone, templates to leave room for an element a pack
may have replaced (element_box), and tests to check that nothing covers a text.
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .canvas import RecordingCanvas, check_quad

Box = tuple[float, float, float, float]          # x0, y0, x1, y1
Quad = tuple[tuple[float, float], ...]           # its corners from the top left one on, as they turn
Pane = tuple[Quad, bool]                         # …and whether they are square
ASCENT, DESCENT = 0.76, 0.2                      # of a line of text, in letter sizes
VISIBLE = 0.05                                   # alpha under which something does not count


def homography(box: tuple[float, float, float, float], quad) -> np.ndarray:
    """The 3×3 matrix that takes the corners of the rectangle (x, y, w, h) to the 4 points of `quad`."""
    check_quad(box, quad)
    x, y, w, h = box
    rows, out = [], []
    for (sx, sy), (dx, dy) in zip([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], quad):
        rows += [[sx, sy, 1, 0, 0, 0, -dx * sx, -dx * sy], [0, 0, 0, sx, sy, 1, -dy * sx, -dy * sy]]
        out += [dx, dy]
    return np.append(np.linalg.solve(np.array(rows, float), np.array(out, float)), 1.0).reshape(3, 3)


def union(boxes: list[Box]) -> Box | None:
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def holds(quad: Quad, other: Quad, slack: float = 1.0) -> bool:
    """Whether the corners of `other` are inside the convex `quad` (or `slack` pixels out of it at most)."""
    turn = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(quad, quad[1:] + quad[:1]))
    for (ax, ay), (bx, by) in zip(quad, quad[1:] + quad[:1]):
        long = float(np.hypot(bx - ax, by - ay))
        for x, y in other:
            if ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) * (1 if turn > 0 else -1) < -slack * long:
                return False
    return True


class ProbeCanvas(RecordingCanvas):
    """Records like RecordingCanvas and also keeps text_boxes [(text, box)], shapes [(call, box)] and pictures [(box,
    the four corners of what is seen of it from its top left one on, or None when its clip is not that simple, whether
    they are square and not round)]."""

    def __init__(self, W: int, H: int, measure: Callable[[str, str, float], float] | None = None):
        super().__init__(W, H)
        self._measure = measure
        self._m = np.eye(3)
        self._stack: list[tuple[np.ndarray, float, Box | None, Pane | None]] = []
        self._alpha = 1.0
        self._clip: Box | None = None                  # what is outside is not drawn
        self.text_boxes: list[tuple[str, Box]] = []
        self.shapes: list[tuple[str, Box]] = []
        self.pictures: list[tuple[Box, Quad | None, bool]] = []
        self._pane: Pane | None = None                 # the corners of the clip; None with a clip: not four of them

    def _concat(self, m) -> None:
        self._m = self._m @ np.array(m, float)

    def _box(self, x0: float, y0: float, x1: float, y1: float) -> Box:
        p = self._m @ np.array([[x0, x1, x1, x0], [y0, y0, y1, y1], [1, 1, 1, 1]], float)
        xs, ys = p[0] / p[2], p[1] / p[2]
        return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())

    def _quad(self, x0: float, y0: float, x1: float, y1: float) -> Quad:
        p = self._m @ np.array([[x0, x1, x1, x0], [y0, y0, y1, y1], [1, 1, 1, 1]], float)
        return tuple((float(x / w), float(y / w)) for x, y, w in p.T)

    def _through_pane(self, quad: Quad, square: bool = True) -> Pane | None:
        """The corners of what is seen of `quad` when it covers the clip or is whole inside it."""
        if self._clip is None:
            return quad, square
        pane = self._pane
        return None if pane is None else pane if holds(quad, pane[0]) else (quad, square) if holds(pane[0], quad) else None

    def _picture(self, box: tuple[float, float, float, float], alpha: float = 1.0) -> None:
        n = len(self.shapes)
        self._shape("image", box, alpha=alpha)
        if len(self.shapes) > n:
            corners, square = self._through_pane(self._quad(*box)) or (None, True)
            self.pictures.append((self.shapes[-1][1], corners, square))

    def _seen(self, box: Box) -> Box | None:
        """The part of a box inside the clip."""
        if self._clip is None:
            return box
        a, b = box, self._clip
        x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None

    def page(self, key, w, h, quad, draw):
        super().page(key, w, h, quad, draw)
        xs, ys = zip(*quad)
        self._shape("page", self._box(min(xs), min(ys), max(xs), max(ys)))

    def _shape(self, name: str, box, grow: float = 0.0, alpha: float = 1.0) -> None:
        if box is not None and alpha * self._alpha > VISIBLE:
            seen = self._seen(self._box(box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow))
            if seen:
                self.shapes.append((name, seen))

    # ── state ────────────────────────────────────────────────────────────────
    def save(self):
        super().save()
        self._stack.append((self._m.copy(), self._alpha, self._clip, self._pane))

    def restore(self):
        super().restore()
        if self._stack:
            self._m, self._alpha, self._clip, self._pane = self._stack.pop()

    def clip(self, path):
        super().clip(path)
        box = path and path.bounds()
        if box:
            # (what is seen through a triangle or a star has no four corners to tell)
            curved = any(c[0] == "C" for c in path.cmds)
            self._pane = self._through_pane(self._quad(*box), not curved) if curved or _is_box(path, box) else None
            box = self._box(*box)
            self._clip = self._seen(box) or (box[0], box[1], box[0], box[1])       # (nothing left: an empty one)

    def push_alpha(self, alpha):
        super().push_alpha(alpha)
        self._stack.append((self._m.copy(), self._alpha, self._clip, self._pane))
        self._alpha *= alpha

    def push_blur(self, sigma, alpha=1.0):
        super().push_blur(sigma, alpha)
        self._stack.append((self._m.copy(), self._alpha, self._clip, self._pane))
        self._alpha *= alpha

    def translate(self, dx, dy):
        super().translate(dx, dy)
        self._concat([[1, 0, dx], [0, 1, dy], [0, 0, 1]])

    def rotate(self, degrees, cx=0.0, cy=0.0):
        super().rotate(degrees, cx, cy)
        c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
        self._concat([[c, -s, cx - c * cx + s * cy], [s, c, cy - s * cx - c * cy], [0, 0, 1]])

    def scale(self, sx, sy=None, cx=0.0, cy=0.0):
        super().scale(sx, sy, cx, cy)
        sy = sx if sy is None else sy
        self._concat([[sx, 0, cx - sx * cx], [0, sy, cy - sy * cy], [0, 0, 1]])

    def perspective(self, box, quad):
        super().perspective(box, quad)
        self._concat(homography(box, quad))

    # ── drawing ──────────────────────────────────────────────────────────────
    def measure(self, text, font, size) -> float:
        return self._measure(text, font, size) if self._measure else super().measure(text, font, size)

    def fill(self, path, color, alpha=1.0):
        super().fill(path, color, alpha)
        self._shape("fill", path and path.bounds(), alpha=alpha)

    def stroke(self, path, color, width, alpha=1.0, cap="round", join="round"):
        super().stroke(path, color, width, alpha, cap, join)
        self._shape("stroke", path and path.bounds(), width / 2, alpha)

    def fill_linear(self, path, start, end, stops, alpha=1.0):
        super().fill_linear(path, start, end, stops, alpha)
        self._shape("fill", path and path.bounds(), alpha=alpha)

    def fill_radial(self, path, center, radius, stops, alpha=1.0):
        super().fill_radial(path, center, radius, stops, alpha)
        box = path and path.bounds()
        if box and stops[-1][2] == 0:                 # it fades to nothing: only its heart is something one sees
            (x, y), r = center, 0.6 * radius
            box = (max(box[0], x - r), max(box[1], y - r), min(box[2], x + r), min(box[3], y + r))
        self._shape("fill", box, alpha=alpha)

    def image(self, file, x, y, w, h, alpha=1.0):
        super().image(file, x, y, w, h, alpha)
        self._picture((x, y, x + w, y + h), alpha)

    def sticker(self, file, x, y, w, h, border, border_color, outline, outline_color):
        super().sticker(file, x, y, w, h, border, border_color, outline, outline_color)
        self._picture((x, y, x + w, y + h))

    def _text(self, text, x, y, font, size, alpha=1.0) -> None:
        if str(text).strip() and alpha * self._alpha > VISIBLE:
            w = self.measure(text, font, size)
            seen = self._seen(self._box(x, y - size * ASCENT, x + w, y + size * DESCENT))
            if seen:
                self.text_boxes.append((text, seen))

    def text(self, text, x, y, font, size, color, alpha=1.0):
        super().text(text, x, y, font, size, color, alpha)
        self._text(text, x, y, font, size, alpha)

    def text_path(self, text, x, y, font, size):
        self._text(text, x, y, font, size)
        return super().text_path(text, x, y, font, size)


def _is_box(path, box: Box) -> bool:
    """Whether a path of straight lines is its own bounding box."""
    x0, y0, x1, y1 = box
    corners = {(round(x, 3), round(y, 3)) for c in path.placed_cmds() if c[0] != "Z" for x, y in [c[1:]]}
    return corners == {(round(x, 3), round(y, 3)) for x in (x0, x1) for y in (y0, y1)}
