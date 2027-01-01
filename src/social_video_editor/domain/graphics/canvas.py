"""What a graphic draws on: a small canvas interface (implemented by the Skia adapter).

Templates only use these calls, so they run without any drawing library (RecordingCanvas keeps the
calls in a list: used by the tests and to check a graphic without rendering it).
Colors are "#RRGGBB"; fonts are roles of the theme ("display", "number", "label").
A gradient's `stops` are (position 0-1, color, alpha) in order, e.g. [(0, "#FFFFFF", 1), (1, "#FFFFFF", 0)].
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from typing import Protocol

from .paths import Path


class Canvas(Protocol):
    W: int
    H: int

    def save(self) -> None: ...
    def restore(self) -> None: ...
    def translate(self, dx: float, dy: float) -> None: ...
    def rotate(self, degrees: float, cx: float = 0.0, cy: float = 0.0) -> None: ...
    def scale(self, sx: float, sy: float | None = None, cx: float = 0.0, cy: float = 0.0) -> None: ...
    def push_alpha(self, alpha: float) -> None:
        """Everything drawn until the matching restore() is composited as one layer at `alpha`."""
    def push_blur(self, sigma: float, alpha: float = 1.0) -> None:
        """Everything drawn until the matching restore() is one layer, blurred softly (`sigma` px: depth of
        field, soft shadows). The whole frame is blurred unless a clip() came first: clip to stay fast."""
    def kept(self, key: str, draw: Callable[[Canvas], None]) -> None:
        """What `draw(canvas)` draws, worked out once per canvas and copied from then on: the part of a place that
        never changes (its blurs are what costs most). `key` names it; nothing in it may depend on the time. It is
        a picture of its own, laid over what is there: a light in it adds only to what `draw` itself paints. Under
        a scale or a place that changes with every frame it is drawn again each time: keep it out of those."""
    def page(self, key: str, w: float, h: float, quad: list[tuple[float, float]], draw: Callable[[Canvas], None]) -> None:
        """What `draw(canvas)` draws on a flat w × h page, worked out once (`key` names it: nothing in it may depend on the
        time) and laid from then on with its corners (top left, top right, bottom right, bottom left) at the 4 points of
        `quad`: the ground of a place seen by a camera that moves. One page is kept at a time, w × h pixels at most (and PAGE_PIXELS)."""
    def later(self, draw: Callable[[Canvas, float], None], t: float) -> None:
        """`draw(canvas, t)`: something small on top of everything that does not come back with each ambient loop
        (kit.sparkles). The renderer may leave it out of the picture it reuses and draw it over it, at its own `t`."""
    def perspective(self, box: tuple[float, float, float, float], quad: list[tuple[float, float]]) -> None:
        """What follows is drawn as if the rectangle `box` (x, y, w, h) had its corners (top left, top right,
        bottom right, bottom left) at the 4 points of `quad`. Use it between save() and restore()."""
    def clip(self, path: Path) -> None: ...
    def fill(self, path: Path, color: str, alpha: float = 1.0) -> None: ...
    def stroke(self, path: Path, color: str, width: float, alpha: float = 1.0, cap: str = "round",
               join: str = "round") -> None: ...
    def fill_linear(self, path: Path, start: tuple[float, float], end: tuple[float, float], stops: list[tuple],
                    alpha: float = 1.0) -> None:
        """Fills the path with a gradient that runs from the point `start` to the point `end`."""
    def fill_radial(self, path: Path, center: tuple[float, float], radius: float, stops: list[tuple],
                    alpha: float = 1.0) -> None:
        """Fills the path with a gradient that runs from `center` out to `radius`."""
    def light(self, x: float, y: float, radius: float, color: str, alpha: float = 0.3, mode: str = "screen") -> None:
        """A soft spot of light: it only brightens what is under it. mode: "screen" (never burns out) / "add"."""
    def halftone(self, path: Path, color: str, cell: float, angle: float, radius: float, alpha: float = 1.0) -> None:
        """Fills the path with a grid of dots (a printed shadow instead of a blurred one)."""
    def text(self, text: str, x: float, y: float, font: str, size: float, color: str, alpha: float = 1.0) -> None:
        """One line; (x, y) is the left end of the baseline. Emoji are drawn in color, at the `alpha` of the line."""
    def text_path(self, text: str, x: float, y: float, font: str, size: float) -> Path:
        """The outline of one line of text, to fill / stroke / move like any path. An emoji in it has no outline: filled where
        it was asked for it is seen in color, moved away (the depth of thick letters) or stroked it is its silhouette."""
    def measure(self, text: str, font: str, size: float) -> float: ...
    def image(self, file: str, x: float, y: float, w: float, h: float, alpha: float = 1.0) -> None:
        """An image fitted inside the box (aspect kept, centered)."""
    def sticker(self, file: str, x: float, y: float, w: float, h: float, border: float, border_color: str,
                outline: float, outline_color: str) -> None:
        """An image as a die-cut sticker: a border that follows its silhouette (or its frame when
        it has no transparency) and an outline around the border."""


PAGE_PIXELS = 14_000_000        # the most a page (Canvas.page) has at full size: about 75 MB with its smaller copies
LIGHT_FALLOFF = ((0.0, 1.0), (0.25, 0.66), (0.5, 0.31), (0.75, 0.08), (1.0, 0.0))     # share of the radius → strength


@contextmanager
def saved(cv: Canvas):
    cv.save()
    try:
        yield cv
    finally:
        cv.restore()


@contextmanager
def faded(cv: Canvas, alpha: float):
    """What is drawn inside is one layer at `alpha`, closed again on the way out (push_alpha has a restore() of its own,
    besides the one of saved(): forgetting it moves everything that comes later)."""
    if alpha < 1:
        cv.push_alpha(alpha)
    try:
        yield cv
    finally:
        if alpha < 1:
            cv.restore()


def check_quad(box, quad) -> None:
    """ValueError unless the 4 points can be the corners of the rectangle seen from somewhere (convex)."""
    pts = [tuple(p) for p in quad]
    turns = []
    for i in range(len(pts)):
        (ax, ay), (bx, by), (cx, cy) = pts[i], pts[(i + 1) % len(pts)], pts[(i + 2) % len(pts)]
        turns.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    if len(pts) != 4 or box[2] <= 0 or box[3] <= 0 or not (all(k > 1e-9 for k in turns) or all(k < -1e-9 for k in turns)):
        raise ValueError(f"perspective: these are not the corners of a surface: {quad}")


def fake_measure(text: str, font: str, size: float) -> float:
    """Text width without a font engine (0.55 em per character); enough to lay out and test."""
    return len(text) * size * 0.55


class RecordingCanvas:
    """A canvas that draws nothing and remembers every call as (name, args…)."""

    def __init__(self, W: int, H: int):
        self.W, self.H = W, H
        self.calls: list[tuple] = []

    def _rec(self, name: str, *args) -> None:
        self.calls.append((name, *args))

    def save(self): self._rec("save")
    def restore(self): self._rec("restore")
    def translate(self, dx, dy): self._rec("translate", dx, dy)
    def rotate(self, degrees, cx=0.0, cy=0.0): self._rec("rotate", degrees, cx, cy)
    def scale(self, sx, sy=None, cx=0.0, cy=0.0): self._rec("scale", sx, sx if sy is None else sy, cx, cy)
    def push_alpha(self, alpha): self._rec("push_alpha", alpha)
    def push_blur(self, sigma, alpha=1.0): self._rec("push_blur", sigma, alpha)
    def kept(self, key, draw): draw(self)
    def page(self, key, w, h, quad, draw):
        self._rec("page", key, w, h, tuple(tuple(p) for p in quad))
    def later(self, draw, t): draw(self, t)
    def perspective(self, box, quad): self._rec("perspective", tuple(box), tuple(tuple(p) for p in quad))
    def clip(self, path): self._rec("clip", path)
    def fill(self, path, color, alpha=1.0): self._rec("fill", path, color, alpha)

    def stroke(self, path, color, width, alpha=1.0, cap="round", join="round"):
        self._rec("stroke", path, color, width, alpha)

    def fill_linear(self, path, start, end, stops, alpha=1.0):
        self._rec("fill_linear", path, tuple(start), tuple(end), tuple(stops), alpha)

    def fill_radial(self, path, center, radius, stops, alpha=1.0):
        self._rec("fill_radial", path, tuple(center), radius, tuple(stops), alpha)

    def light(self, x, y, radius, color, alpha=0.3, mode="screen"):
        self._rec("light", x, y, radius, color, alpha, mode)

    def halftone(self, path, color, cell, angle, radius, alpha=1.0):
        self._rec("halftone", path, color, cell, angle, radius, alpha)

    def text(self, text, x, y, font, size, color, alpha=1.0):
        self._rec("text", text, x, y, font, size, color, alpha)

    def text_path(self, text, x, y, font, size) -> Path:
        self._rec("text_path", text, x, y, font, size)
        return Path(native=("text", text, x, y, font, size))

    def measure(self, text, font, size) -> float:
        return fake_measure(text, font, size)

    def image(self, file, x, y, w, h, alpha=1.0): self._rec("image", file, x, y, w, h, alpha)

    def sticker(self, file, x, y, w, h, border, border_color, outline, outline_color):
        self._rec("sticker", file, x, y, w, h, border)

    # helpers for assertions
    def texts(self) -> list[str]:
        """Every string drawn (as text or as an outline), in order, without repeats."""
        return list(dict.fromkeys(c[1] for c in self.calls if c[0] in ("text", "text_path")))

    def count(self, name: str) -> int:
        return sum(1 for c in self.calls if c[0] == name)
