"""An illustration as the pieces it is made of: to turn it into another one (morph.py) or to draw it line by line (sketch.py).

`parts` are its fills and strokes in the order they are painted, in the units of its 100-box. Words, dots, lights and what is
clipped inside something else are left out: whoever uses them shows the illustration itself before and after.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .icons import ICONS, Pen, _Cast
from .paths import Path, Point
from .scene import Stage

GAP = 0.75                    # what it costs to leave a piece without a partner (a perfect partner costs 0)
SPECK = 0.35                  # units: a piece smaller than this is not seen


@dataclass(frozen=True)
class Part:
    path: Path
    color: str
    width: float = 0.0          # of the stroke; 0: it is a fill
    alpha: float = 1.0

    @property
    def middle(self) -> Point:
        x0, y0, x1, y1 = self.path.bounds()
        return (x0 + x1) / 2, (y0 + y1) / 2

    @property
    def size(self) -> float:
        x0, y0, x1, y1 = self.path.bounds()
        return math.hypot(x1 - x0, y1 - y0)


class _Keep(_Cast):
    """A canvas that keeps the pieces drawn on it."""

    def __init__(self, cv):
        super().__init__(cv)
        self.parts: list[Part] = []

    def fill(self, path: Path, color: str, alpha: float = 1.0) -> None:
        self._keep(path, color, 0.0, alpha)

    def stroke(self, path: Path, color: str, width: float, alpha: float = 1.0, cap: str = "round", join: str = "round") -> None:
        A, B, C, D, _, _ = self.at
        self._keep(path, color, width * math.sqrt(abs(A * D - B * C)), alpha)

    def _keep(self, path: Path, color: str, width: float, alpha: float) -> None:
        alpha = min(alpha * self.alpha, 1.0)
        if self.clipped or alpha <= 0.02 or not path.cmds:
            return
        part = Part(self.placed(path), color, width, alpha)
        if part.size > SPECK:
            self.parts.append(part)


class _Nowhere:
    """What a canvas has to know to be written on, for one that is never seen."""

    def __init__(self, st: Stage):
        self.W, self.H, self.measure = st.W, st.H, st.measure

    def text_path(self, *_) -> Path:
        return Path()


def parts(st: Stage, name: str, size: float, color: str, t: float = 0.0, active: float = 1.0) -> list[Part]:
    """The pieces of the illustration `name` as draw_icon paints it `size` pixels across."""
    kept = _Keep(_Nowhere(st))
    ICONS[name](Pen(kept, st, size / 100, color, t, active))
    return kept.parts


def pairs(a: Sequence[Part], b: Sequence[Part]) -> list[tuple[Part | None, Part | None]]:
    """What each piece of `a` becomes in `b` (None: it goes, or it comes from nothing). The order both are painted in is kept,
    so the first and the last picture are the illustrations themselves; within it, each piece goes with the one that is
    nearest in place and size. A fill never becomes a stroke."""
    n, m = len(a), len(b)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i or j:
                best[i][j] = min([best[i - 1][j] + GAP] * bool(i) + [best[i][j - 1] + GAP] * bool(j)
                                 + [best[i - 1][j - 1] + _apart(a[i - 1], b[j - 1])] * bool(i and j))
    out: list[tuple[Part | None, Part | None]] = []
    i, j = n, m
    while i or j:
        if i and j and best[i][j] == best[i - 1][j - 1] + _apart(a[i - 1], b[j - 1]):
            i, j = i - 1, j - 1
            out.append((a[i], b[j]))
        elif i and best[i][j] == best[i - 1][j] + GAP:
            i -= 1
            out.append((a[i], None))
        else:
            j -= 1
            out.append((None, b[j]))
    return out[::-1]


def _apart(a: Part, b: Part) -> float:
    if bool(a.width) != bool(b.width):
        return math.inf
    return math.dist(a.middle, b.middle) / 100 + 0.35 * abs(math.log(max(a.size, 1.0) / max(b.size, 1.0)))


def svg(path: Path, k: float = 1.0) -> str:
    """The path, `k` times larger, as the `d` of an SVG. Pieces of no length are left out: Revideo cannot change them into others."""
    out, at = [], None
    for c in path.placed_cmds():
        said = [f"{v * k:.2f}" for v in c[1:]]
        points = list(zip(said[::2], said[1::2]))
        if c[0] not in "MZ" and all(p == at for p in points):
            continue
        out.append(" ".join([c[0], *said]))
        at = points[-1] if points else None
    return " ".join(out)


def flat(path: Path, per: int = 10) -> list[list[Point]]:
    """The lines of a path as points, one list for each of its pieces."""
    out: list[list[Point]] = []
    for c in path.placed_cmds():
        if c[0] == "M":
            out.append([c[1:]])
        elif c[0] == "L":
            out[-1].append(c[1:])
        elif c[0] == "C":
            (x0, y0), (x1, y1, x2, y2, x3, y3) = out[-1][-1], c[1:]
            for k in range(1, per + 1):
                s = k / per
                r = 1 - s
                out[-1].append((r ** 3 * x0 + 3 * r * r * s * x1 + 3 * r * s * s * x2 + s ** 3 * x3,
                                r ** 3 * y0 + 3 * r * r * s * y1 + 3 * r * s * s * y2 + s ** 3 * y3))
        elif out[-1][-1] != out[-1][0]:
            out[-1].append(out[-1][0])
    return [line for line in out if len(line) > 1]


def contours(pieces: Sequence[Part], least: float = 4.0) -> list[list[Point]]:
    """The lines somebody would draw to make the illustration: each outline once, the large ones first and no specks."""
    seen, out = set(), []
    for part in pieces:
        for line in flat(part.path):
            key = tuple(round(v) for p in (line[0], line[len(line) // 2], line[len(line) // 3]) for v in p) + (len(line),)
            xs, ys = zip(*line)
            if key in seen or max(max(xs) - min(xs), max(ys) - min(ys)) < least:
                continue
            seen.add(key)
            out.append(line)
    return out
