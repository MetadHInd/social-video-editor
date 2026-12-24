"""Light 3D for graphics: solids seen by a camera and drawn as flat shapes on the 2D canvas.

    solids = [box(0, 0, 0, 1, 2.4, 1, "#2F7BFF"), cylinder(2, 0, 0, 0.6, 0.3, "#FFB000")]
    cam = Camera(yaw=30, pitch=20).fit(corners(solids), st.safe)       # vertical or landscape: it fits
    draw(cv, solids, cam, look=Look.of(st))

The world is right-handed: x to the right, **y up**, z towards the viewer; the ground is y = 0. Units are
whatever the caller likes (fit() scales them to pixels). It only uses fill / stroke / halftone.

Every solid is a prism: an outline and a depth (a box is a rectangle, a coin is a circle, a phone is a
rounded rectangle, a word is the outline of its letters). That makes hidden faces exact inside a solid:
its two caps never cover each other, and its walls are sorted by a tree (BSP) built once per outline, so
letters with holes and corners come out right from any side.

Between solids: two that can be separated by a plane have one right order (the one on the camera's side
is painted last), and the solids are sorted by those pairs, never by the distance to their centers, which
fails with a tall one beside a short one. The limits:
  - solids that go through each other, or one sitting in the hollow of another (a ball inside a ring, a
    box between two letters of one word), have no such plane: the nearest guess is painted, and a line
    where they cross is never drawn. Build them from separate solids that only touch;
  - three or more that overlap in a ring (A over B over C over A) have no order: the farthest goes first;
  - shadows fall on the ground, not on other solids.
"""
from __future__ import annotations

import heapq
import math
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache

from . import colors
from .canvas import Canvas
from .paths import Path, Point

Vec = tuple[float, float, float]
CREASE = math.cos(math.radians(30))      # walls that turn more than this meet at an edge worth a line
TURN = math.radians(15)                  # a curve is cut into pieces that turn less than this
SIDES = (32, 48, 64, 96, 128, 192, 256)  # a circle is drawn with one of these…
ROUND_ERROR = 0.25                       # …the first that is off by less than this many pixels
DOTS_FADE = 0.14                         # how much darker than the limit a face is when its dots are fully in
BASE_TONE = 0.72                         # a face this lit shows the color it was given
SEAM = 0.7                               # pixels a piece of a curve reaches under the next one
TONES = 24                               # steps between dark and lit: a round side becomes a few clean bands


def _add(a: Vec, b: Vec, k: float = 1.0) -> Vec:
    return a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k


def _sub(a: Vec, b: Vec) -> Vec:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _finite(what: str, *values: float) -> None:
    if not all(map(math.isfinite, values)):
        raise ValueError(f"{what} must be finite numbers, not {', '.join(str(v) for v in values if not math.isfinite(v))}")


def _unit(a: Vec) -> Vec:
    _finite("the parts of a direction", *a)
    n = math.sqrt(_dot(a, a))
    if n < 1e-12:
        raise ValueError("a direction cannot be (0, 0, 0)")
    return a[0] / n, a[1] / n, a[2] / n


def _positive(what: str, *values: float) -> None:
    if not all(math.isfinite(v) and v > 0 for v in values):
        raise ValueError(f"{what} must be greater than 0")


# ── camera ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Camera:
    """Looks at `target` from `distance` away. `yaw` turns it around the target to the right and `pitch`
    raises it (degrees): (0, 0) is straight from the front, pitch 90 from above.

    `fov` is the angle (degrees) seen across `size` pixels: small = a long lens, nearly flat; large = strong
    perspective. `ortho` has no perspective at all, and shows things at the target at the same size.
    `center` is the pixel where the target appears. `detail` (set by fit) is how many pixels a unit measured
    when the scene was framed: round solids choose their number of sides by it, so it stays the same during
    the whole shot, also if the camera orbits or comes closer (None: by the size at the target right now)."""

    yaw: float = 0.0
    pitch: float = 0.0
    distance: float = 10.0
    target: Vec = (0.0, 0.0, 0.0)
    fov: float = 30.0
    ortho: bool = False
    center: Point = (0.0, 0.0)
    size: float = 1000.0
    detail: float | None = None

    def __post_init__(self):
        _finite("the angles, the target and the center of a camera", self.yaw, self.pitch, *self.target, *self.center)
        _positive("the distance and the size of a camera", self.distance, self.size)
        if not 0 < self.fov < 170:
            raise ValueError("the field of view of a camera goes from 0 to 170 degrees")

    @classmethod
    def at(cls, position: Vec, target: Vec = (0.0, 0.0, 0.0), **options) -> Camera:
        """A camera placed at a point, looking at another."""
        d = _sub(position, target)
        n = math.sqrt(_dot(d, d))
        _positive("the distance from a camera to its target", n)
        return cls(math.degrees(math.atan2(d[0], d[2])), math.degrees(math.asin(max(-1.0, min(d[1] / n, 1.0)))), n,
                   target, **options)

    @classmethod
    def isometric(cls, **options) -> Camera:
        """The classic isometric view: three sides at the same scale, no perspective."""
        return cls(**{"yaw": 45.0, "pitch": math.degrees(math.atan(1 / math.sqrt(2))), "ortho": True, **options})

    @cached_property
    def axes(self) -> tuple[Vec, Vec, Vec]:
        """(right, up, towards the camera) as directions of the world."""
        y, p = math.radians(self.yaw), math.radians(self.pitch)
        cy, sy, cp, sp = math.cos(y), math.sin(y), math.cos(p), math.sin(p)
        return (cy, 0.0, -sy), (-sy * sp, cp, -cy * sp), (sy * cp, sp, cy * cp)

    @cached_property
    def eye(self) -> Vec:
        return _add(self.target, self.axes[2], self.distance)

    @cached_property
    def focal(self) -> float:
        return self.size / 2 / math.tan(math.radians(self.fov) / 2)

    @property
    def near(self) -> float:
        """Nothing closer than this is drawn (faces are cut there); an orthographic view has no limit."""
        return -math.inf if self.ortho else self.distance * 1e-3

    def view(self, p: Vec) -> Vec:
        """(right, up, depth) from the camera."""
        r, u, b = self.axes
        d = _sub(p, self.target)
        return _dot(d, r), _dot(d, u), self.distance - _dot(d, b)

    def _turn(self, d: Vec) -> Vec:
        """A direction of the world as the camera sees it: (right, up, away)."""
        r, u, b = self.axes
        return _dot(d, r), _dot(d, u), -_dot(d, b)

    def _screen(self, v: Vec) -> Point:
        k = self.focal / (self.distance if self.ortho else max(v[2], self.near))
        return self.center[0] + v[0] * k, self.center[1] - v[1] * k

    def project(self, p: Vec) -> tuple[float, float, float]:
        """(x, y, depth) of a point: pixels, and how far in front of the camera it is (≤ 0 = behind it,
        where x and y mean nothing)."""
        v = self.view(p)
        return *self._screen(v), v[2]

    def polygon(self, pts: Iterable[Vec], closed: bool = True) -> list[Point]:
        """A flat polygon (or a line) on the screen, without what is behind the camera."""
        return self._cut([self.view(p) for p in pts], closed)

    def _cut(self, view: Sequence[Vec], closed: bool = True) -> list[Point]:
        near = self.near
        if all(v[2] >= near for v in view):
            return [self._screen(v) for v in view]
        out: list[Vec] = []
        for i, b in enumerate(view):
            a = view[i - 1]
            if (i or closed) and (a[2] >= near) != (b[2] >= near):
                out.append(_add(a, _sub(b, a), (near - a[2]) / (b[2] - a[2])))
            if b[2] >= near:
                out.append(b)
        return [self._screen(v) for v in out]

    def fit(self, points: Iterable[Vec], box: tuple[float, float, float, float]) -> Camera:
        """This camera, from the same angle, moved so the points fill the box (x0, y0, x1, y1) in pixels and
        sit in its middle. `fov` is then the angle across the longer side of the box, so the perspective is
        alike in a vertical and in a landscape frame.

        Fit once, in layout, with everything the graphic will show: fitting a moving scene again on each
        frame makes the picture breathe. To orbit, fit in a slightly smaller box and use `turned`."""
        pts = list(points)
        w, h = box[2] - box[0], box[3] - box[1]
        for p in pts:
            _finite("the points a camera fits", *p)
        _finite("the box a camera fits in", *box)
        if not pts:
            raise ValueError("nothing to fit: give the camera at least one point")
        _positive("the box a camera fits in", w, h)
        spans = [(min(c), max(c)) for c in ([_dot(p, a) for p in pts] for a in self.axes)]
        target = (0.0, 0.0, 0.0)
        for a, (lo, hi) in zip(self.axes, spans):
            target = _add(target, a, (lo + hi) / 2)
        cam = replace(self, target=target, center=(0.0, 0.0), size=max(w, h))
        view = [cam.view(p) for p in pts]
        flat = [(x, y, cam.distance - depth) for x, y, depth in view]        # third: how much nearer than the target
        reach = math.dist([s[0] for s in spans], [s[1] for s in spans]) / 2
        f = cam.focal

        def bounds(d: float) -> tuple[float, float, float, float]:
            ks = [f / (d if self.ortho else d - z) for _, _, z in flat]
            xs = [x * k for (x, _, _), k in zip(flat, ks)]
            ys = [-y * k for (_, y, _), k in zip(flat, ks)]
            return min(xs), min(ys), max(xs), max(ys)

        def fits(d: float) -> bool:
            b = bounds(d)
            return b[2] - b[0] <= w and b[3] - b[1] <= h

        d = cam.distance
        if reach > 1e-9:
            near = max(z for _, _, z in flat) + 0.02 * reach if not self.ortho else 1e-6 * reach
            far = near + reach
            while not fits(far):
                far *= 2
            if fits(near):
                far = near
            for _ in range(48):
                mid = (near + far) / 2
                near, far = (near, mid) if fits(mid) else (mid, far)
            d = far
        b = bounds(d)
        return replace(cam, distance=d, detail=f / d, center=((box[0] + box[2] - b[0] - b[2]) / 2, (box[1] + box[3] - b[1] - b[3]) / 2))

    def turned(self, yaw: float = 0.0, pitch: float = 0.0) -> Camera:
        """The camera a few degrees further around the same target."""
        return replace(self, yaw=self.yaw + yaw, pitch=self.pitch + pitch)


# ── outlines ─────────────────────────────────────────────────────────────────
@dataclass(frozen=True, eq=False)
class Outline:
    """The flat shape of a prism, in its own (u, v) with v up. `loops` list points by index with the
    inside on their left (so holes run the other way); each wall is
    (a, b, nu, nv, edge line at a?, edge line at b?) with its normal pointing out."""

    points: tuple[Point, ...]
    loops: tuple[tuple[int, ...], ...]
    walls: tuple[tuple, ...]
    hull: tuple[Point, ...]                   # its convex hull
    convex: bool
    rounding: tuple[float, float, float] | None = None     # a rounded rectangle: half sides inside the corners, radius
    tree: tuple | None = None                 # walls sorted by a BSP (None when convex: they never overlap)

    def reach(self, a: float, b: float) -> tuple[float, float]:
        """(lowest, highest) of a·u + b·v over the shape."""
        if self.rounding:
            hu, hv, r = self.rounding
            top = abs(a) * hu + abs(b) * hv + r * math.hypot(a, b)
            return -top, top
        ds = [a * u + b * v for u, v in self.hull]
        return min(ds), max(ds)


def _hull(pts: Iterable[Point]) -> list[Point]:
    """Convex hull, counterclockwise with y up."""
    ps = sorted(set(pts))
    if len(ps) < 3:
        return ps

    def half(seq):
        out: list[Point] = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(ps) + half(reversed(ps))


def _convex_outline(pts: Sequence[Point], rounding: tuple[float, float, float] | None) -> Outline:
    n = len(pts)
    normals = []
    for i, (u, v) in enumerate(pts):
        du, dv = pts[(i + 1) % n][0] - u, pts[(i + 1) % n][1] - v
        k = math.hypot(du, dv)
        normals.append((dv / k, -du / k))
    crease = [normals[i - 1][0] * normals[i][0] + normals[i - 1][1] * normals[i][1] < CREASE for i in range(n)]
    walls = tuple((i, (i + 1) % n, *normals[i], crease[i], crease[(i + 1) % n]) for i in range(n))
    return Outline(tuple(pts), (tuple(range(n)),), walls, tuple(pts), True, rounding)


@lru_cache(maxsize=256)
def _rounded(w: float, h: float, r: float, sides: int = SIDES[0]) -> Outline:
    """A rectangle centered on (0, 0) with round corners (r = half of both sides: a circle), which together
    have `sides` pieces."""
    hu, hv = w / 2 - r, h / 2 - r
    if r <= 0:
        return _convex_outline([(-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv)], (hu, hv, 0.0))
    steps = sides // 4
    pts: list[Point] = []
    for corner, (cu, cv) in enumerate(((hu, hv), (-hu, hv), (-hu, -hv), (hu, -hv))):
        for i in range(steps + 1):
            a = math.pi / 2 * (corner + i / steps)
            p = cu + r * math.cos(a), cv + r * math.sin(a)
            if not pts or math.dist(p, pts[-1]) > 1e-9 * (w + h):
                pts.append(p)
    if math.dist(pts[0], pts[-1]) <= 1e-9 * (w + h):
        pts.pop()
    return _convex_outline(pts, (hu, hv, r))


def _seen(o: Outline, cam: Camera) -> Outline:
    """The outline with its curves as fine as this camera needs."""
    if not o.rounding or o.rounding[2] <= 0:
        return o
    hu, hv, r = o.rounding
    needed = math.pi * math.sqrt(r * (cam.detail or cam.focal / cam.distance) / (2 * ROUND_ERROR))
    sides = next((n for n in SIDES if n >= needed), SIDES[-1])
    return o if sides == SIDES[0] else _rounded(2 * (hu + r), 2 * (hv + r), r, sides)


# ── flattening paths ─────────────────────────────────────────────────────────
def _bezier(pts: Sequence[Point], s: float) -> Point:
    while len(pts) > 1:
        pts = [(a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s) for a, b in zip(pts, pts[1:])]
    return pts[0]


def _pieces(pts: Sequence[Point], tolerance: float) -> int:
    """How many straight pieces draw a curve with its control points: by its error and by how much it turns."""
    bend = max(math.hypot(a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]) for a, b, c in zip(pts, pts[1:], pts[2:]))
    legs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]) if math.dist(a, b) > 1e-12]
    turn = sum(abs(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])) for a, b in zip(legs, legs[1:]))
    return max(1, math.ceil(math.sqrt(0.75 * bend / tolerance)) if tolerance > 0 else 1, math.ceil(turn / TURN))


def _commands(path: Path):
    """The path as ("M" | "L" | "C" | "Z", points…), whoever made it."""
    if path.native is None:
        for c in path.cmds:
            yield c[0], [(c[i], c[i + 1]) for i in range(1, len(c), 2)]
    elif isinstance(path.native, tuple):         # RecordingCanvas has no letters: a block for each one
        _, text, x, y, _, size = path.native
        for i, ch in enumerate(text):
            if ch.strip():
                x0, x1 = x + (i + 0.08) * size * 0.55, x + (i + 0.92) * size * 0.55
                yield "M", [(x0, y)]
                yield from (("L", [p]) for p in ((x1, y), (x1, y - 0.7 * size), (x0, y - 0.7 * size)))
                yield "Z", []
    else:                                        # the canvas's own path, read as (verb, points from the last one)
        for verb, pts in path.native:
            verb, ps = int(verb), [(p.x(), p.y()) for p in pts]
            if verb == 0:
                yield "M", ps
            elif verb == 1:
                yield "L", ps[1:]
            elif verb in (2, 3):                 # a quadratic (or an arc, close to one) as a cubic
                k = 2 / 3 if verb == 2 else 0.5522847498
                a, b, c = ps
                yield "C", [(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k),
                            (c[0] + (b[0] - c[0]) * k, c[1] + (b[1] - c[1]) * k), c]
            elif verb == 4:
                yield "C", ps[1:]
            else:
                yield "Z", []


def flatten(path: Path, tolerance: float | None = None) -> list[list[Point]]:
    """The contours of any path (its own commands or a text outline of the canvas) as polylines, curves cut
    into straight pieces off by at most `tolerance` (default: 1/600 of the size of the path)."""
    cmds = list(_commands(path))
    every = [p for _, pts in cmds for p in pts]
    if not every:
        return []
    if tolerance is None:
        tolerance = max(max(p[i] for p in every) - min(p[i] for p in every) for i in (0, 1)) / 600
    out: list[list[Point]] = []
    for kind, pts in cmds:
        if kind == "M":
            out.append([pts[0]])
        elif kind == "Z":
            if out and len(out[-1]) > 1:
                out.append([out[-1][0]])          # what comes next starts where this one closed
        elif kind == "L":
            out[-1].append(pts[0])
        else:
            curve = [out[-1][-1], *pts]
            n = _pieces(curve, tolerance)
            out[-1] += [_bezier(curve, i / n) for i in range(1, n)] + [pts[-1]]
    dx, dy = path.dx, path.dy
    return [[(x + dx, y + dy) for x, y in c] for c in out if len(c) > 1]


def _splits(edges: list[tuple[Point, Point]], tiny: float) -> list[set[float]]:
    """Where (0-1 along it) each edge is touched or crossed by the others."""
    cuts: list[set[float]] = [set() for _ in edges]
    boxes = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in edges]
    order = sorted(range(len(edges)), key=lambda i: boxes[i][0])
    for n, i in enumerate(order):
        (ax, ay), (bx, by) = edges[i]
        rx, ry, box = bx - ax, by - ay, boxes[i]
        li = math.hypot(rx, ry)
        for j in order[n + 1:]:
            other = boxes[j]
            if other[0] > box[2] + tiny:
                break
            if other[1] > box[3] + tiny or other[3] < box[1] - tiny:
                continue
            (cx, cy), (dx, dy) = edges[j]
            sx, sy = dx - cx, dy - cy
            lj = math.hypot(sx, sy)
            qx, qy, det = cx - ax, cy - ay, rx * sy - ry * sx
            if abs(det) > 1e-9 * li * lj:
                s, r = (qx * sy - qy * sx) / det, (qx * ry - qy * rx) / det
                if -tiny <= s * li <= li + tiny and -tiny <= r * lj <= lj + tiny:
                    cuts[i].add(s)
                    cuts[j].add(r)
            elif abs(qx * ry - qy * rx) <= tiny * li:                 # on the same line
                cuts[i].update(((px - ax) * rx + (py - ay) * ry) / li ** 2 for px, py in edges[j])
                cuts[j].update(((px - cx) * sx + (py - cy) * sy) / lj ** 2 for px, py in edges[i])
    margins = [tiny / math.dist(a, b) for a, b in edges]
    return [{s for s in c if m < s < 1 - m} for c, m in zip(cuts, margins)]


def _inside(x: float, y: float, edges: list[tuple[Point, Point]]) -> bool:
    turns = 0
    for (ax, ay), (bx, by) in edges:
        if (ay <= y) != (by <= y):
            if (x - ax) * (by - ay) < (bx - ax) * (y - ay) if by > ay else (x - ax) * (by - ay) > (bx - ax) * (y - ay):
                turns += 1 if by > ay else -1
    return turns != 0


@lru_cache(maxsize=256)
def _outline(loops: tuple[tuple[Point, ...], ...]) -> Outline:
    """An outline from closed contours drawn in any direction, that may overlap (letters of a variable font,
    an icon made of pieces): only the border of the whole remains, with the inside on its left."""
    size = max(max(p[i] for c in loops for p in c) - min(p[i] for c in loops for p in c) for i in (0, 1))
    tiny = size * 1e-6
    edges = [(a, b) for c in loops for a, b in zip(c, (*c[1:], c[0])) if math.dist(a, b) > tiny]
    index: dict[tuple[int, int], int] = {}
    points: list[Point] = []

    def number(p: Point) -> int:
        key = round(p[0] / tiny / 8), round(p[1] / tiny / 8)
        if key not in index:
            index[key] = len(points)
            points.append(p)
        return index[key]

    border: dict[tuple[int, int], Point] = {}                # (a, b) → normal
    for (a, b), cuts in zip(edges, _splits(edges, tiny)):
        stops = [a, *((a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s) for s in sorted(cuts)), b]
        k = math.dist(a, b)
        nu, nv = (b[1] - a[1]) / k, -(b[0] - a[0]) / k         # to the right of a → b
        for p, q in zip(stops, stops[1:]):
            mu, mv, off = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, tiny * 20
            right, left = _inside(mu + nu * off, mv + nv * off, edges), _inside(mu - nu * off, mv - nv * off, edges)
            i, j = number(p), number(q)
            if left != right and i != j:
                border[(i, j) if left else (j, i)] = (nu, nv) if left else (-nu, -nv)
    if len(border) < 3:
        raise ValueError("an outline without area cannot be extruded (it needs closed contours)")
    leaving: dict[int, list[int]] = {}
    arriving: dict[int, list[int]] = {}
    for i, j in border:
        leaving.setdefault(i, []).append(j)
        arriving.setdefault(j, []).append(i)

    def crease(at: int) -> bool:
        if len(leaving.get(at, ())) != 1 or len(arriving.get(at, ())) != 1:
            return True
        n, m = border[(arriving[at][0], at)], border[(at, leaving[at][0])]
        return n[0] * m[0] + n[1] * m[1] < CREASE

    walls = [(i, j, *n, crease(i), crease(j)) for (i, j), n in border.items()]
    left_over = {i: list(js) for i, js in leaving.items()}
    rings = []
    for start in leaving:
        while left_over[start]:
            ring, now = [start], left_over[start].pop()
            while now != start and left_over.get(now):
                ring.append(now)
                now = left_over[now].pop()
            rings.append(tuple(ring))
    hull = _hull(points)
    convex = len(rings) == 1 and _area([points[i] for i in rings[0]]) > (1 - 1e-6) * _area(hull)
    tree = None if convex else _tree(walls, points)              # it may add points where it cuts a wall
    return Outline(tuple(points), tuple(rings), tuple(walls), tuple(hull), convex, None, tree)


def _area(pts: Sequence[Point]) -> float:
    return sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(pts, (*pts[1:], pts[0]))) / 2


def _tree(walls: list[tuple], points: list[Point]) -> tuple | None:
    """BSP of the walls: (point, normal, walls on that line, behind, in front). Seen from any place, painting
    the far side of each line, then its walls, then the near side never puts a wall over a nearer one."""
    tiny = 1e-7 * max(math.dist(points[w[0]], points[w[1]]) for w in walls) + 1e-9 * max(
        max(abs(c) for c in p) for p in points)

    def side(w: tuple, u: float, v: float, nu: float, nv: float) -> tuple[float, float]:
        (au, av), (bu, bv) = points[w[0]], points[w[1]]
        return (au - u) * nu + (av - v) * nv, (bu - u) * nu + (bv - v) * nv

    root: list = [None]
    todo = [(walls, root, 0)]
    while todo:
        group, parent, slot = todo.pop()
        best, best_cost = group[0], math.inf
        for w in group[::max(1, len(group) // 7)]:
            u, v = points[w[0]]
            cost = 0.0
            balance = 0
            for other in group:
                da, db = side(other, u, v, w[2], w[3])
                if min(da, db) < -tiny and max(da, db) > tiny:
                    cost += 6
                else:
                    balance += 1 if da + db > 0 else -1
            cost += abs(balance)
            if cost < best_cost:
                best, best_cost = w, cost
        u, v = points[best[0]]
        nu, nv = best[2], best[3]
        on, behind, front = [], [], []
        for w in group:
            da, db = side(w, u, v, nu, nv)
            if max(abs(da), abs(db)) <= tiny or w is best:
                on.append(w)
            elif max(da, db) <= tiny:
                behind.append(w)
            elif min(da, db) >= -tiny:
                front.append(w)
            else:
                (au, av), (bu, bv), s = points[w[0]], points[w[1]], da / (da - db)
                points.append((au + (bu - au) * s, av + (bv - av) * s))
                m = len(points) - 1
                first, second = (w[0], m, w[2], w[3], w[4], False), (m, w[1], w[2], w[3], False, w[5])
                (front if da > 0 else behind).append(first)
                (front if db > 0 else behind).append(second)
        node = [u, v, nu, nv, tuple(on), None, None]
        parent[slot] = node
        if behind:
            todo.append((behind, node, 5))
        if front:
            todo.append((front, node, 6))
    return root[0]


# ── solids ───────────────────────────────────────────────────────────────────
FACES = {"front": (1, 2, 3), "back": (-1, 2, -3), "right": (-3, 2, 1), "left": (3, 2, -1),
         "top": (1, -3, 2), "bottom": (1, 3, -2)}           # face → its right, up and outward axes (±1 x, ±2 y, ±3 z)


@dataclass(frozen=True, eq=False)
class Solid:
    """An outline with depth, placed in the world. Make it with box / slab / cylinder / extrude; move and
    turn it with `moved` and `turned`."""

    outline: Outline
    depth: float
    center: Vec
    axes: tuple[Vec, Vec, Vec]            # its own x, y, z as directions of the world
    size: Vec                             # its box along those axes
    upright: bool                         # the outline lies on the floor (a box, a coin) or faces the front (a phone, a word)
    color: str
    cap: str | None = None                # another color for the two flat ends (the front of a letter, the top of a coin)
    name: str = ""
    round: bool = field(default=False)
    empty: bool = False                   # it was given a size of 0 or less: nothing to draw, no shadow

    def __post_init__(self):
        if not math.isfinite(sum(self.center) + sum(map(sum, self.axes))):
            raise ValueError(f"a solid must be placed and turned with finite numbers (its center is {self.center})")
        for c in (self.color, self.cap):
            if not colors.is_color(c) and (c is not None or c is self.color):
                raise ValueError(f"not a color for a solid: {c!r} (write it as #RRGGBB)")

    @cached_property
    def frame(self) -> tuple[Vec, Vec, Vec]:
        """Directions of the outline's u and v and of the depth."""
        x, y, z = self.axes
        return (x, (-z[0], -z[1], -z[2]), y) if self.upright else (x, y, z)

    def moved(self, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> Solid:
        return replace(self, center=_add(self.center, (dx, dy, dz)))

    def turned(self, yaw: float = 0.0, pitch: float = 0.0, roll: float = 0.0, about: Vec | None = None) -> Solid:
        """Turned in degrees around `about` (default: its center): first `roll` (like a wheel, to the left),
        then `pitch` (its top comes towards the viewer), then `yaw` (its front turns to the right)."""
        def turn(v: Vec) -> Vec:
            for degrees, i, j in ((roll, 0, 1), (pitch, 1, 2), (yaw, 2, 0)):
                if degrees:
                    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
                    w = list(v)
                    w[i], w[j] = v[i] * c - v[j] * s, v[i] * s + v[j] * c
                    v = tuple(w)
            return v
        center = self.center if about is None else _add(about, turn(_sub(self.center, about)))
        return replace(self, center=center, axes=tuple(turn(a) for a in self.axes))

    def point(self, x: float, y: float, z: float) -> Vec:
        """A point of the solid's own box (-1…1 on each axis: (0, 1, 0) is the middle of its top)."""
        p = self.center
        for a, half, k in zip(self.axes, self.size, (x, y, z)):
            p = _add(p, a, half / 2 * k)
        return p

    def corners(self) -> list[Vec]:
        """The 8 corners of its box."""
        return [self.point(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]

    def face(self, name: str, cam: Camera) -> Face:
        """A side of its box as the camera sees it, to put flat content on it: front, back, left, right, top
        or bottom."""
        if name not in FACES:
            raise ValueError(f"unknown face '{name}' (options: {', '.join(FACES)})")

        def direction(k: int) -> Vec:
            return tuple(math.copysign(1.0, k) if i == abs(k) - 1 else 0.0 for i in range(3))
        r, u, n = map(direction, FACES[name])
        spots = [self.point(*_add(_add(n, r, a), u, b)) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
        out = _sub(self.point(*n), self.center)
        towards = cam.axes[2] if cam.ortho else _sub(cam.eye, spots[0])
        return Face(cam, tuple(spots), not self.empty and _dot(out, towards) > 0)

    def span(self, n: Vec) -> tuple[float, float]:
        """(lowest, highest) of the solid along a direction."""
        u, v, w = self.frame
        lo, hi = self.outline.reach(_dot(n, u), _dot(n, v))
        mid, half = _dot(n, self.center), abs(_dot(n, w)) * self.depth / 2
        return mid + lo - half, mid + hi + half


@dataclass(frozen=True)
class Face:
    """A flat side of a solid on the screen."""

    camera: Camera
    spots: tuple[Vec, Vec, Vec, Vec]      # top left, top right, bottom right, bottom left as one reads it
    visible: bool

    @cached_property
    def corners(self) -> tuple[Point, ...]:
        """The four corners in pixels: top left, top right, bottom right, bottom left (as one reads the face)."""
        return tuple(self.camera.project(p)[:2] for p in self.spots)

    @property
    def aspect(self) -> float:
        """Width over height of the real face (to design content of the right shape); 0 for a face without height."""
        tl, tr, _, bl = self.spots
        high = math.dist(tl, bl)
        return math.dist(tl, tr) / high if high else 0.0

    def at(self, x: float, y: float) -> Point:
        """The pixel of a point of the face: (0, 0) = top left, (1, 1) = bottom right."""
        tl, tr, _, bl = self.spots
        return self.camera.project(_add(_add(tl, _sub(tr, tl), x), _sub(bl, tl), y))[:2]

    def place(self, path: Path, w: float, h: float) -> Path:
        """A path designed on a flat w × h page (y down, like any graphic) as it looks printed on the face, in
        perspective. Texts too: `face.place(cv.text_path(…), w, h)`."""
        return _path([[self.at(x / w, y / h) for x, y in c] for c in flatten(path)])


Y_UP = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _sizes(what: str, *values: float) -> tuple[bool, list[float]]:
    """(is there nothing to draw?, the sizes, never under 0). An animation that shrinks something with a spring
    goes a little under 0 on the way: that is an empty solid, not a mistake."""
    _finite(what, *values)
    return min(values) <= 0, [max(v, 0.0) for v in values]


_NOTHING = _rounded(1.0, 1.0, 0.0)        # the outline of an empty solid (never drawn)


def box(x: float, y: float, z: float, w: float, h: float, d: float, color: str, cap: str | None = None,
        name: str = "") -> Solid:
    """A box standing on (x, y, z) — the middle of its base — `w` wide, `h` high, `d` deep. As in the other
    solids, a size of 0 or less gives one that draws nothing."""
    empty, (w, h, d) = _sizes("the sides of a box", w, h, d)
    return Solid(_NOTHING if empty else _rounded(w, d, 0.0), h, (x, y + h / 2, z), Y_UP, (w, h, d), True, color, cap, name,
                 empty=empty)


def slab(x: float, y: float, z: float, w: float, h: float, d: float, radius: float, color: str, cap: str | None = None,
         name: str = "") -> Solid:
    """A standing plate with round corners facing the front (a phone, a card), its base centered on (x, y, z)."""
    empty, (w, h, d) = _sizes("the sides of a slab", w, h, d)
    _finite("the radius of a slab", radius)
    r = max(0.0, min(radius, w / 2, h / 2))
    return Solid(_NOTHING if empty else _rounded(w, h, r), d, (x, y + h / 2, z), Y_UP, (w, h, d), False, color, cap, name,
                 r > 0, empty)


def cylinder(x: float, y: float, z: float, r: float, h: float, color: str, cap: str | None = None,
             name: str = "") -> Solid:
    """A round column, a disc or a coin of radius `r` standing on (x, y, z)."""
    empty, (r, h) = _sizes("the radius and the height of a cylinder", r, h)
    return Solid(_NOTHING if empty else _rounded(2 * r, 2 * r, r), h, (x, y + h / 2, z), Y_UP, (2 * r, h, 2 * r), True, color,
                 cap, name, True, empty)


def extrude(shape: Path | Sequence[Point], depth: float, color: str, at: Vec = (0.0, 0.0, 0.0), height: float | None = None,
            cap: str | None = None, name: str = "", tolerance: float | None = None) -> Solid:
    """A flat shape with thickness, facing the front: a path (an icon, a word with `lettering`, holes included)
    or the points of a polygon, in page coordinates (y down). It stands on `at`, the middle of its base, and is
    `height` high (default: the size it was drawn at). `tolerance`: how far, in the units of the path, its curves may
    be from the real ones (default 1/600 of its size; less for a shape that fills the frame)."""
    loops = flatten(shape, tolerance) if isinstance(shape, Path) else [list(shape)]
    if not loops:
        raise ValueError("nothing to extrude: the shape is empty")
    xs, ys = [p[0] for c in loops for p in c], [p[1] for c in loops for p in c]
    _finite("the points of a shape to extrude", *xs, *ys)
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    _positive("the width and the height of a shape to extrude", w, h)
    empty, (depth, high) = _sizes("the depth and the height of an extrusion", depth, h if height is None else height)
    k = high / h
    outline = _NOTHING
    if not empty:                                            # the same whatever its size and place: worked out once
        outline = _scaled(_outline(tuple(tuple((round((x - x0) / h - w / h / 2, 7), round(0.5 - (y - y0) / h, 7)) for x, y in c)
                                         for c in loops)), high)
    return Solid(outline, depth, (at[0], at[1] + high / 2, at[2]), Y_UP, (w * k, high, depth), False, color, cap, name, True,
                 empty)


def lettering(cv: Canvas, text: str, font: str, size: float) -> Path:
    """The outline of a word to extrude: `cv.text_path`, but a character the font does not have raises an error
    instead of becoming an empty box (or nothing) made solid."""
    def drawn(ch: str) -> list:
        path = cv.text_path(ch, 0, 0, font, 100)
        return [] if isinstance(path.native, tuple) else list(_commands(path))

    path = cv.text_path(text, 0, 0, font, size)
    if not isinstance(path.native, tuple):                   # RecordingCanvas has no font to ask
        box_sign = drawn("\U0010FFFF")                       # never a character: what the font draws for one it lacks
        missing = [ch for ch in dict.fromkeys(text) if unicodedata.category(ch)[0] not in "ZCM"
                   and drawn(ch) in ([], box_sign)]
        if missing:
            raise ValueError(f"the font of '{font}' has no {', '.join(repr(ch) for ch in missing)}: use other text or font")
    return path


@lru_cache(maxsize=256)
def _scaled(o: Outline, k: float) -> Outline:
    def node(n):
        return n and [n[0] * k, n[1] * k, *n[2:]]

    root = node(o.tree)
    todo = [root] if root else []
    while todo:                                              # not recursive: the tree of a curve is deep
        n = todo.pop()
        for i in (5, 6):
            n[i] = node(n[i])
            if n[i]:
                todo.append(n[i])
    return replace(o, points=tuple((u * k, v * k) for u, v in o.points), hull=tuple((u * k, v * k) for u, v in o.hull),
                   tree=root)


def corners(solids: Iterable[Solid]) -> list[Vec]:
    """The corners of all of them, for Camera.fit."""
    return [p for s in solids for p in s.corners()]


# ── light and look ───────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Light:
    """One lamp far away: `towards` points at it from the scene; `ambient` (0-1) is what the darkest side gets."""

    towards: Vec = (-0.45, 0.8, 0.6)
    ambient: float = 0.12

    @cached_property
    def direction(self) -> Vec:
        return _unit(self.towards)


@lru_cache(maxsize=2048)
def shade(color: str, tone: float) -> str:
    """The color of a face that gets `tone` of the light (0 = none, 1 = all)."""
    tone = min(max(tone, 0.0), 1.0)
    if tone >= BASE_TONE:
        return colors.lighten(color, 0.3 * (tone - BASE_TONE) / (1 - BASE_TONE))
    return colors.darken(color, 0.55 * (BASE_TONE - tone) / BASE_TONE)


@dataclass(frozen=True)
class Look:
    """How solids are inked, in pixels (0 = without)."""

    ink: str = "#0B0B0D"
    outline: float = 0.0                  # line around the silhouette, half on each side of it
    edge: float = 0.0                     # line where two faces meet
    dots: tuple[float, float, float] | None = None        # halftone on the dark faces and the shadow: cell, angle, radius
    dots_below: float = 0.42              # faces with less light than this get dots (they fade in, not all at once)
    dots_alpha: float = 0.35
    shadow: str | None = "#000000"        # shadow on the ground (None = none)
    shadow_alpha: float = 0.35

    @classmethod
    def of(cls, st, **options) -> Look:
        """The look of a stage's theme: its ink outline and its halftone, when it has them."""
        c, h, line = st.theme["colors"], st.theme["halftone"], st.px(float(st.theme["stroke"]["outline"]))
        printed = float(h.get("shadow_offset", 0)) > 0
        base = {"ink": c["ink"], "outline": line, "edge": line * 0.5, "shadow": c["shadow"],
                "dots": (st.px(h["cell"]), h["angle"], st.px(h["radius"])) if printed else None}
        return cls(**{**base, **options})


# ── drawing ──────────────────────────────────────────────────────────────────
def _path(polygons: Iterable[Sequence[Point]], closed: bool = True) -> Path:
    cmds: list[tuple] = []
    for pts in polygons:
        if len(pts) > 1:
            cmds.append(("M", *pts[0]))
            cmds += [("L", x, y) for x, y in pts[1:]]
            if closed:
                cmds.append(("Z",))
    return Path(tuple(cmds))


def _widened(quad: list[Point], before: float, after: float) -> list[Point]:
    """A wall a bit longer (pixels) at its two ends, so no line shows where two pieces of a curve meet."""
    a, b, c, d = quad
    x, y = b[0] - a[0], b[1] - a[1]
    k = math.hypot(x, y)
    if k < 0.5:                                                # nearly edge-on
        return quad
    x, y, before, after = x / k, y / k, min(before, k), min(after, k)
    return [(a[0] - x * before, a[1] - y * before), (b[0] + x * after, b[1] + y * after),
            (c[0] + x * after, c[1] + y * after), (d[0] - x * before, d[1] - y * before)]


def _border(walls: Iterable[tuple], cap: int, hidden: Iterable[tuple]) -> list[list[int]]:
    """The loops (points as in _ends) around everything that is seen of a solid: the edges that only one of its
    seen faces has. `hidden`: the walls that are not seen, whose other side is the cap."""
    steps: dict[int, list[int]] = {}
    ends: dict[int, int] = {}                                  # walls that end at a point, less those that start there
    for a, b, *_ in walls:
        if cap <= 0:
            steps.setdefault(2 * b + 1, []).append(2 * a + 1)
        if cap >= 0:
            steps.setdefault(2 * a, []).append(2 * b)
        ends[a], ends[b] = ends.get(a, 0) - 1, ends.get(b, 0) + 1
    for a, b, *_ in hidden if cap else ():
        i, j = (2 * a + 1, 2 * b + 1) if cap > 0 else (2 * b, 2 * a)
        steps.setdefault(i, []).append(j)
    for i, n in ends.items():
        for _ in range(abs(n)):
            steps.setdefault(2 * i + (n < 0), []).append(2 * i + (n > 0))
    loops = []
    for start in steps:
        while steps[start]:
            loop, now = [start], steps[start].pop()
            while now != start and steps.get(now):
                loop.append(now)
                now = steps[now].pop()
            loops.append(loop)
    return loops


def _outer(loops: list[list[Point]]) -> list[list[Point]]:
    """The lines around the area that some loops cover together: without the stretches where one passes behind or
    in front of another. Whether a stretch is on the border can only change where two lines cross."""
    loops = [[p for i, p in enumerate(c) if math.dist(p, c[i - 1]) > 1e-3] for c in loops]
    edges = [(a, b) for c in loops for a, b in zip(c, (*c[1:], c[0])) if len(c) > 2]
    cuts = iter(_splits(edges, 1e-4))
    out: list[list[Point]] = []
    for c in loops:
        if len(c) < 3:
            continue
        lines: list[list[Point]] = [[c[0]]]
        for a, b in zip(c, (*c[1:], c[0])):
            for s in sorted(next(cuts)):
                p = a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s
                lines[-1].append(p)
                lines.append([p])
            lines[-1].append(b)
        if len(lines) > 1:                                     # the last one goes on in the first
            lines[0] = lines.pop() + lines[0][1:]
        for line in lines:
            a, b = max(zip(line, line[1:]), key=lambda ab: math.dist(*ab))
            k = math.dist(a, b)
            if k < 1e-3:
                continue
            x, y, nx, ny = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (b[1] - a[1]) / k * 0.02, (a[0] - b[0]) / k * 0.02
            if _inside(x + nx, y + ny, edges) != _inside(x - nx, y - ny, edges):
                out.append(line)
    return out


def _facing(s: Solid, o: Outline, eye: Vec | None, towards: Vec) -> tuple[list[tuple], int]:
    """(walls turned to the viewer from far to near, which cap it sees: 1, -1 or 0 = none). `o`: the outline to
    use, its own or a finer one. The viewer is a point (`eye`) or, when that is None, infinitely far in the
    direction `towards`."""
    u, v, w = s.frame
    d = towards if eye is None else _sub(eye, s.center)
    eu, ev, ew = _dot(d, u), _dot(d, v), _dot(d, w)
    pts, far = o.points, eye is None

    def seen(wall: tuple) -> bool:
        if far:
            return eu * wall[2] + ev * wall[3] > 1e-9
        a = pts[wall[0]]
        return (eu - a[0]) * wall[2] + (ev - a[1]) * wall[3] > 1e-9

    reach = 1e-9 if far else s.depth / 2
    cap = 1 if ew > reach else -1 if ew < -reach else 0
    if o.tree is None:
        return [wall for wall in o.walls if seen(wall)], cap
    out: list[tuple] = []
    stack: list = [o.tree]
    while stack:
        n = stack.pop()
        if n is None:
            continue
        if type(n) is tuple:                                  # walls whose turn has come
            out += [wall for wall in n if seen(wall)]
            continue
        pu, pv, nu, nv, on, behind, front = n
        ahead = (eu * nu + ev * nv if far else (eu - pu) * nu + (ev - pv) * nv) > 0
        stack += (front, on, behind) if ahead else (behind, on, front)     # the last one is taken first
    return out, cap


def _ends(cam: Camera, centre: Vec, u: Vec, v: Vec, w: Vec, h: float,
          points: Sequence[Point]) -> tuple[list[Vec], list[Point] | None]:
    """The points of the outline at both ends of a solid (point i: 2·i at the back end, 2·i + 1 at the front one),
    from the camera and in pixels (None when some are behind it). `centre`, `u`, `v`, `w`: where the solid's center
    is and what a step along its outline and its depth is, all as the camera sees them. `h`: half its depth."""
    (cx, cy, cz), (ux, uy, uz), (vx, vy, vz) = centre, u, v
    wx, wy, wz = w[0] * h, w[1] * h, w[2] * h
    view: list[Vec] = []
    for a, b in points:
        x, y, z = cx + a * ux + b * vx, cy + a * uy + b * vy, cz + a * uz + b * vz
        view.append((x - wx, y - wy, z - wz))
        view.append((x + wx, y + wy, z + wz))
    f, (px, py) = cam.focal, cam.center
    if cam.ortho:
        k = f / cam.distance
        return view, [(px + x * k, py - y * k) for x, y, _ in view]
    if min(p[2] for p in view) < cam.near:
        return view, None
    return view, [(px + x * f / z, py - y * f / z) for x, y, z in view]


@dataclass
class _Run:
    """Faces that do not cover each other, painted together, and then their lines."""

    faces: list[tuple[float, bool, list[list[Point]]]] = field(default_factory=list)     # tone, is a cap, polygons
    edges: list[list[Point]] = field(default_factory=list)       # where two faces that are seen meet: a thin line
    ends: tuple[int, int] = (-1, -1)                             # first and last point of a run of walls

    def add(self, tone: float, cap: bool, polygons: list[list[Point]]) -> None:
        if self.faces and self.faces[-1][:2] == (tone, cap):
            self.faces[-1][2].extend(polygons)                   # the same color: one shape
        else:
            self.faces.append((tone, cap, polygons))


class _Sketch:
    """A solid as the camera sees it: its faces from far to near, and where on the screen it is."""

    def __init__(self, s: Solid, cam: Camera, light: Light):
        self.solid = s
        o = _seen(s.outline, cam)
        u, v, w = s.frame
        centre = cam.view(s.center)
        view, pts = _ends(cam, centre, *(cam._turn(a) for a in (u, v, w)), s.depth / 2, o.points)
        whole = pts is not None
        self.simple = whole and o.convex                       # its silhouette is the hull of its points
        walls, cap = _facing(s, o, None if cam.ortho else cam.eye, cam.axes[2])
        lu, lv, lw = (_dot(light.direction, a) for a in (u, v, w))
        rest = 1 - light.ambient

        def tone(dot: float) -> float:                         # wraps around: the far side still has a shape
            return light.ambient + rest * max(0.5 + 0.5 * dot, 0.0) ** 1.3

        def polygon(ids: Sequence[int], closed: bool = True) -> list[Point]:
            return [pts[i] for i in ids] if whole else cam._cut([view[i] for i in ids], closed)

        self.runs = [_Run()] if self.simple else []
        near = 1 if cap > 0 else 0
        for a, b, nu, nv, edge_a, edge_b in walls:
            t = tone(nu * lu + nv * lv)
            curved = not (edge_a and edge_b)
            if curved:                                         # a curve becomes a few bands; a flat face keeps its exact tone
                t = round(t * TONES) / TONES
            quad = polygon((2 * a, 2 * b, 2 * b + 1, 2 * a + 1))
            if whole and curved:                               # each piece reaches under the next one
                quad = _widened(quad, 0.0 if edge_a else SEAM, 0.0 if edge_b else SEAM)
            edges = [polygon((2 * i, 2 * i + 1), False) for i, edge in ((a, edge_a), (b, edge_b)) if edge]
            # walls that follow each other never cover each other: their lines wait for all of them
            run = self.runs[-1] if self.runs else None
            if run and a == run.ends[1]:
                run.ends = run.ends[0], b
            elif run and b == run.ends[0]:
                run.ends = a, run.ends[1]
            elif not self.simple:
                run = _Run(ends=(a, b))
                self.runs.append(run)
            run.add(t, False, [quad])
            run.edges += edges
        if cap:
            rings = [[2 * i + near for i in (ring if cap > 0 else ring[::-1])] for ring in o.loops]
            loops = [c for c in map(polygon, rings) if c]
            if not self.simple:
                self.runs.append(_Run())
            self.runs[-1].add(tone(lw * cap), True, loops)
            self.runs[-1].edges += [[*c, c[0]] for c in loops]
        if not self.simple:                                    # with the walls as they were before the tree cut some
            seen = _facing(s, replace(o, tree=None), None if cam.ortho else cam.eye, cam.axes[2])[0]
            known = {wall[:2] for wall in seen}
            border = _border(seen, cap, [wall for wall in o.walls if wall[:2] not in known])
            self.border = [c for c in map(polygon, border) if len(c) > 2]
        self.faces = [f for run in self.runs for f in run.faces]
        spots = pts if whole else [p for f in self.faces for q in f[2] for p in q]
        if spots:
            xs, ys = [p[0] for p in spots], [p[1] for p in spots]
            self.box = min(xs), min(ys), max(xs), max(ys)
        self.empty = not spots or not self.faces
        self.spots = spots
        self.depth = centre[2]

    @cached_property
    def hull(self) -> list[Point]:
        return _hull(self.spots)

    @cached_property
    def silhouette(self) -> list[list[Point]]:
        """Polygons that together are its shape on the screen, all running the same way round."""
        return [self.hull[::-1]] if self.simple else self.border

    @cached_property
    def contour(self) -> list[list[Point]]:
        """The line around that shape."""
        return [[*self.hull, self.hull[0]]] if self.simple else _outer(self.border)

    @cached_property
    def under(self) -> str:
        """Its middle color, for the hair of a pixel that shows between two faces."""
        return shade(self.solid.color, sum(f[0] for f in self.faces) / len(self.faces))

    def paint(self, cv: Canvas, look: Look) -> None:
        """The ink goes half inside and half outside the silhouette. So where two solids touch, the line between
        them is the same whichever is painted last (all that one can ink over the other is within half a line
        of the other's own contour), and nothing jumps when the camera crosses from one side to the other."""
        s = self.solid
        if len(self.faces) > 1:
            cv.fill(_path(self.silhouette), self.under)
        for run in self.runs:
            for tone, cap, polygons in run.faces:
                path = _path(polygons)
                cv.fill(path, shade(s.cap if cap and s.cap else s.color, tone))
                if look.dots and tone < look.dots_below:
                    alpha = round(min((look.dots_below - tone) / DOTS_FADE, 1.0) * 32) / 32        # few tiles to keep
                    if alpha > 0:
                        cv.halftone(path, look.ink, *look.dots, look.dots_alpha * alpha)
            if look.edge > 0 and run.edges:
                cv.stroke(_path(run.edges, closed=False), look.ink, look.edge)
        if look.outline > 0:
            cv.stroke(_path(self.contour, closed=False), look.ink, look.outline)


def _apart(a: Solid, b: Solid) -> tuple[Vec, float]:
    """The plane (normal, position along it) that best separates two solids, with `a` on its low side."""
    best: tuple[float, Vec, float] | None = None
    slack = 1e-7 * (max(a.size) + max(b.size))

    def attempt(n: Vec) -> bool:
        nonlocal best
        k = math.sqrt(_dot(n, n))
        if k < 1e-7:
            return False
        n = n[0] / k, n[1] / k, n[2] / k
        (a0, a1), (b0, b1) = a.span(n), b.span(n)
        for gap, at, sign in ((b0 - a1, (a1 + b0) / 2, 1.0), (a0 - b1, (b1 + a0) / 2, -1.0)):
            if best is None or gap > best[0] + slack:
                best = gap, (n[0] * sign, n[1] * sign, n[2] * sign), at * sign
        return best[0] >= -slack

    def candidates():
        yield from a.axes
        if b.axes != a.axes:
            yield from b.axes
        between = _sub(b.center, a.center)
        yield between
        for s, other in ((a, b), (b, a)):
            if s.round:                                        # its side has a normal for every direction
                w = s.frame[2]
                for p in (other.center, *other.corners()):
                    d = _sub(p, s.center)
                    yield _add(d, w, -_dot(d, w))
        for s in (a, b):
            if s.outline.rounding is None:                     # a free shape: the sides of its hull
                u, v, _ = s.frame
                hull = s.outline.hull
                for p, q in zip(hull, (*hull[1:], hull[0])):
                    yield _add((u[0] * (q[1] - p[1]), u[1] * (q[1] - p[1]), u[2] * (q[1] - p[1])), v, p[0] - q[0])
        if b.axes != a.axes:
            yield from (_cross(x, y) for x in a.axes for y in b.axes)

    for n in candidates():
        if attempt(n):
            break
    return best[1], best[2]


def _overlap(a: Sequence[Point], b: Sequence[Point]) -> bool:
    """Whether two convex polygons share some area."""
    if len(a) < 3 or len(b) < 3:
        return False
    for poly in (a, b):
        for p, q in zip(poly, (*poly[1:], poly[0])):
            nx, ny = q[1] - p[1], p[0] - q[0]
            da, db = [x * nx + y * ny for x, y in a], [x * nx + y * ny for x, y in b]
            slack = 1e-6 * math.hypot(nx, ny)
            if max(da) <= min(db) + slack or max(db) <= min(da) + slack:
                return False
    return True


def _sorted(sketches: list[_Sketch], cam: Camera, margin: float) -> list[_Sketch]:
    """Far to near: whatever another one can cover goes before it."""
    n = len(sketches)
    over: list[set[int]] = [set() for _ in range(n)]           # i → those painted after it
    under: list[set[int]] = [set() for _ in range(n)]
    for i, a in enumerate(sketches):
        ax0, ay0, ax1, ay1 = a.box[0] - margin, a.box[1] - margin, a.box[2] + margin, a.box[3] + margin
        for j in range(i + 1, n):
            b = sketches[j]
            if b.box[0] >= ax1 or b.box[2] <= ax0 or b.box[1] >= ay1 or b.box[3] <= ay0:
                continue
            normal, at = _apart(a.solid, b.solid)
            side = _dot(normal, cam.axes[2]) if cam.ortho else _dot(normal, cam.eye) - at
            if abs(side) > 1e-9:
                first, last = (i, j) if side > 0 else (j, i)
                over[first].add(last)
                under[last].add(first)
    ready = [(-s.depth, i) for i, s in enumerate(sketches) if not under[i]]
    heapq.heapify(ready)
    left, out = set(range(n)), []
    checked = False
    while left:
        if not ready:                                          # a ring: forget the pairs that do not really overlap
            if not checked:
                checked = True
                for i in left:
                    for j in [j for j in over[i] if not _overlap(sketches[i].hull, sketches[j].hull)]:
                        over[i].discard(j)
                        under[j].discard(i)
                ready = [(-sketches[i].depth, i) for i in left if not under[i]]
                heapq.heapify(ready)
            if not ready:                                      # a true one: the farthest goes first
                ready = [min((-sketches[i].depth, i) for i in left)]
        _, i = heapq.heappop(ready)
        if i not in left:
            continue
        left.discard(i)
        out.append(sketches[i])
        for j in over[i]:
            under[j].discard(i)
            if j in left and not under[j]:
                heapq.heappush(ready, (-sketches[j].depth, j))
    return out


def paint_order(solids: Sequence[Solid], cam: Camera, light: Light = Light(), margin: float = 0.0) -> list[Solid]:
    """The solids that can be seen, from the first to paint to the last. `margin`: pixels drawn around each."""
    return [k.solid for k in _sorted(_sketches(solids, cam, light), cam, margin)]


def _sketches(solids: Iterable[Solid], cam: Camera, light: Light) -> list[_Sketch]:
    return [k for k in (_Sketch(s, cam, light) for s in solids if not s.empty) if not k.empty]


def shadow_path(solids: Iterable[Solid], cam: Camera, light: Light = Light()) -> Path:
    """The shadow of the solids on the ground, as one shape (so two shadows that overlap are not darker). Empty
    when the light or the camera is not above the ground."""
    d = light.direction
    if d[1] <= 0.02 or (cam.axes[2][1] if cam.ortho else cam.eye[1]) <= 0:
        return Path()
    polygons: list[list[Point]] = []
    for s in solids:
        if s.empty or s.span((0.0, 1.0, 0.0))[1] <= 1e-9:      # nothing of it is above the ground
            continue
        o = _seen(s.outline, cam)
        walls, cap = _facing(s, o, None, d)                       # the faces the light sees cover the whole shadow
        # falling on the ground along the light is linear too: the shadow is the solid with other directions
        view, pts = _ends(cam, cam.view(_add(s.center, d, -s.center[1] / d[1])),
                          *(cam._turn(_add(a, d, -a[1] / d[1])) for a in s.frame), s.depth / 2, o.points)
        faces = [[2 * a, 2 * b, 2 * b + 1, 2 * a + 1] for a, b, *_ in walls]
        if cap:
            side = 1 if cap > 0 else 0
            faces += [[2 * i + side for i in (ring if cap > 0 else ring[::-1])] for ring in o.loops]
        polygons += [[pts[i] for i in f] if pts else cam._cut([view[i] for i in f]) for f in faces]
    return _path(polygons)


def draw(cv: Canvas, solids: Sequence[Solid], cam: Camera, light: Light = Light(), look: Look = Look(),
         after: Callable[[Solid], None] | None = None, halo: dict[str, tuple[str, float]] | None = None) -> None:
    """Draws the solids: shadows on the ground, then each solid from far to near. `after(solid)` is called when
    a solid has just been painted, before the ones in front of it: the moment to put content on its faces.
    `halo`: solid name → (color, pixels), a line around its silhouette, outside the ink (a dark thing on a dark place)."""
    if look.shadow:
        path = shadow_path(solids, cam, light)
        if path.cmds and look.dots:
            cv.halftone(path, look.shadow, *look.dots)
        elif path.cmds:
            cv.fill(path, look.shadow, look.shadow_alpha)
    sketches = _sketches(solids, cam, light)
    if look.outline <= 0:
        # two shapes side by side let a hair of the background through where they meet, unless they are filled at
        # once: first the shapes of each color together, so between two coins of a pile there is only coin
        same: dict[str, list[_Sketch]] = {}
        for k in sketches:
            same.setdefault(k.solid.color, []).append(k)
        for group in same.values():
            if len(group) > 1:
                cv.fill(_path(c for k in group for c in k.silhouette), group[0].under)
    for k in _sorted(sketches, cam, look.outline / 2):
        if halo and k.solid.name in halo:
            color, width = halo[k.solid.name]
            cv.stroke(_path(k.contour, closed=False), color, look.outline + 2 * width)
        k.paint(cv, look)
        if after:
            after(k.solid)


def ground(cam: Camera, x0: float, z0: float, x1: float, z1: float) -> Path:
    """A rectangle of the ground (y = 0), to fill it."""
    _finite("the corners of the ground", x0, z0, x1, z1)
    return _path([cam.polygon([(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)])])


def ground_grid(cam: Camera, x0: float, z0: float, x1: float, z1: float, step: float) -> Path:
    """The lines of a grid on the ground, to stroke them: every `step` units, from one corner to the other."""
    _positive("the step of a grid", step)
    _finite("the corners of the ground", x0, z0, x1, z1)
    nx, nz = math.floor((x1 - x0) / step + 1e-6), math.floor((z1 - z0) / step + 1e-6)
    lines = [((x0 + i * step, 0, z0), (x0 + i * step, 0, z1)) for i in range(nx + 1)]
    lines += [((x0, 0, z0 + i * step), (x1, 0, z0 + i * step)) for i in range(nz + 1)]
    return _path([cam.polygon(line, closed=False) for line in lines], closed=False)
