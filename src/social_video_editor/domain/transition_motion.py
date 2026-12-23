"""Where everything goes during a drawn transition (transitions.DRAWN): pure geometry of the progress `p`,
0 = only the picture that leaves, 1 = only the one that comes. The pixels are adapters/opencv/transition_painter.py.

They all move with weight: they start slowly, travel, and land softly (`weight`). None of them lights up or
darkens the whole frame, and none cuts. What a transition starts from comes in Marks: the point the outgoing
picture is about, the screen or area the camera goes into, the dot it goes after. A picture that has none gets
the plain slide (`drawable`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .graphics.links import AREA_LEAST, AREA_MOST
from .graphics.motion import clamp01, noise

Point = tuple[float, float]
Box = tuple[float, float, float, float]                 # x0, y0, x1, y1
Homography = tuple[tuple[float, float, float], ...]

CLEAR = 0.1                 # share of the frame
SIDES = ("right", "left", "bottom", "top")
FALLBACK = "glide"          # what `through`, `out_of` and `follow` become when there is nothing to go into or after
LEAST_SECONDS = 0.3         # shorter than this a drawn transition is not seen for what it is: a dissolve instead
WORDS_GONE = 0.2            # the words of the outgoing graphic are gone at this share of it: nothing has moved much yet
EMPTY = 0.2                 # through: the screen is blank at this share of it, and only then the next picture comes up on it
WORDS_COME = 0.6            # out_of: those of the graphic it comes out into wait until this one
BESIDE = ("glide", "follow")            # the next picture comes in next to the other one, never over it
SEED = 5                    # the facets are always the same ones
PARALLAX = 0.8              # glide: the picture that leaves travels this share of the way


@dataclass(frozen=True)
class Marks:
    """What a transition starts from, in pixels of the frame."""

    point: Point | None = None          # what the outgoing picture is about: the circle opens there
    area: Box | None = None             # the area to travel into (`through`: of the outgoing one; `out_of`: of the next)
    leave: Point | None = None          # follow: where the dot starts, in the outgoing picture…
    land: Point | None = None           # …and where it arrives, in the next one
    color: str = "#F2B632"              # the dot's


def weight(p: float) -> float:
    """0 → 1 like something heavy: it takes a moment to start and lands without a bump."""
    q = clamp01(p) ** 0.9
    return q * q * q * (q * (6 * q - 15) + 10)


def smooth(p: float, start: float = 0.0, end: float = 1.0) -> float:
    q = clamp01((p - start) / (end - start))
    return q * q * (3 - 2 * q)


def progress(frame: int, n: int) -> float:
    """The progress at one of the n frames of a transition: the first shows the old picture as it is, the last
    the new one as it is."""
    return 0.0 if n < 2 else frame / (n - 1)


def drawable(name: str, marks: Marks, W: int, H: int) -> str:
    """The transition that can be drawn with these marks: itself, or the plain slide."""
    if name in ("through", "out_of") and usable_area(marks.area, W, H) is None:
        return FALLBACK
    return FALLBACK if name == "follow" and marks.leave is None else name


def usable_area(area: Box | None, W: int, H: int) -> Box | None:
    """The part of an area inside the frame, or None when there is nothing to travel into."""
    if area is None:
        return None
    x0, y0, x1, y1 = max(area[0], 0.0), max(area[1], 0.0), min(area[2], float(W)), min(area[3], float(H))
    w, h = (x1 - x0) / W, (y1 - y0) / H
    return (x0, y0, x1, y1) if min(w, h) >= AREA_LEAST and min(w, h) <= AREA_MOST else None


# ── wipe_circle ──────────────────────────────────────────────────────────────
def circle(p: float, W: int, H: int, point: Point | None) -> tuple[Point, float, float]:
    """(centre, radius, softness of its edge) of the opening."""
    cx, cy = point or (W / 2, H / 2)
    cx, cy = min(max(cx, 0.0), W), min(max(cy, 0.0), H)
    far = max(math.hypot(x - cx, y - cy) for x in (0, W) for y in (0, H))
    soft = 0.014 * min(W, H)
    return (cx, cy), weight(p) * (far + 2 * soft) - soft / 2, soft


# ── crystal ──────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Facet:
    corners: tuple[Point, ...]          # in the outgoing picture
    centre: Point
    away: Point                         # unit vector: where it slides to
    delay: float                        # share of the transition it waits
    turn: float                         # degrees it turns, about an axis across the way it goes
    spin: float                         # degrees it turns in the plane


def _cut_by(poly: list[Point], a: Point, b: Point) -> list[Point]:
    """The part of a convex polygon nearer to `a` than to `b`."""
    mx, my, nx, ny = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, b[0] - a[0], b[1] - a[1]
    side = [(x - mx) * nx + (y - my) * ny for x, y in poly]
    out = []
    for k, (q, d) in enumerate(zip(poly, side)):
        r, e = poly[k - 1], side[k - 1]
        if (d <= 0) != (e <= 0):
            t = e / (e - d)
            out.append((r[0] + (q[0] - r[0]) * t, r[1] + (q[1] - r[1]) * t))
        if d <= 0:
            out.append(q)
    return out


def facets(W: int, H: int, point: Point | None) -> list[Facet]:
    """A few large convex pieces that tile the frame, and how each one goes: away from `point`, the nearest first."""
    px, py = point or (W / 2, H / 2)
    long, short = max(W, H), min(W, H)
    rows, cols = (4, 2) if H > W else (2, 4) if W > H else (3, 3)
    if long / short > 2.2:                                 # a very long frame
        rows, cols = (5, 2) if H > W else (2, 5)
    seeds = []
    for r in range(rows):
        for c in range(cols):
            k = SEED + r * cols + c
            seeds.append(((c + 0.5 + 0.62 * (noise(k) - 0.5)) * W / cols, (r + 0.5 + 0.62 * (noise(k + 50) - 0.5)) * H / rows))
    reach = max(math.hypot(x - px, y - py) for x, y in seeds) or 1.0
    out = []
    for k, s in enumerate(seeds):
        poly: list[Point] = [(0.0, 0.0), (float(W), 0.0), (float(W), float(H)), (0.0, float(H))]
        for other in seeds:
            if other is not s and poly:
                poly = _cut_by(poly, s, other)
        if len(poly) < 3:
            continue
        cx, cy = sum(x for x, _ in poly) / len(poly), sum(y for _, y in poly) / len(poly)
        dx, dy = cx - px, cy - py
        d = math.hypot(dx, dy)
        dx, dy = (dx / d, dy / d) if d > 1 else (0.0, -1.0)
        out.append(Facet(tuple(poly), (cx, cy), (dx, dy), 0.22 * min(d / reach, 1.0), 50 + 22 * noise(k + 90),
                         14 * (noise(k + 130) - 0.5) * 2))
    return out


def facet_pose(f: Facet, p: float, W: int, H: int) -> tuple[Homography, float, float]:
    """(where its pixels go, how opaque it is, how much light it gets: 1 = as it was)."""
    q = weight((p - f.delay) / (1 - 0.22))
    reach = 0.5 * math.hypot(W, H) * q
    tx, ty = f.away[0] * reach, f.away[1] * reach + 0.05 * H * q * q
    a, b = math.radians(f.turn * q), math.radians(f.spin * q)
    ux, uy = f.away                                        # it tips over the axis across its way: its far side goes back
    ca, cb, sb = math.cos(a), math.cos(b), math.sin(b)
    # turned by `a` out of the plane along (ux, uy), then by `b` in it
    m = ((1 + (ca - 1) * ux * ux, (ca - 1) * ux * uy), ((ca - 1) * ux * uy, 1 + (ca - 1) * uy * uy))
    r = ((cb * m[0][0] - sb * m[1][0], cb * m[0][1] - sb * m[1][1]), (sb * m[0][0] + cb * m[1][0], sb * m[0][1] + cb * m[1][1]))
    z = (math.sin(a) * ux, math.sin(a) * uy)
    focal = 2.4 * max(W, H)
    near = focal * (1 - 0.12 * q)                          # …and comes a little closer
    cx, cy = f.centre
    ox, oy = cx + tx, cy + ty                              # x' = ox + focal·(r·d) / (near + z·d), d = point − centre
    h20, h21 = z[0], z[1]
    h22 = near - z[0] * cx - z[1] * cy
    rows = []
    for (r0, r1), o in ((r[0], ox), (r[1], oy)):
        rows.append((focal * r0 + o * h20, focal * r1 + o * h21, -focal * (r0 * cx + r1 * cy) + o * h22))
    lit = 1 - 0.3 * math.sin(a) * (0.55 - 0.45 * (ux * -0.6 + uy * -0.8))
    return (rows[0], rows[1], (h20, h21, h22)), 1 - smooth(q, 0.45, 0.95), lit


def through_point(h: Homography, x: float, y: float) -> Point:
    w = h[2][0] * x + h[2][1] * y + h[2][2]
    return (h[0][0] * x + h[0][1] * y + h[0][2]) / w, (h[1][0] * x + h[1][1] * y + h[1][2]) / w


# ── through / out_of ─────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Dive:
    """One instant of the travel into an area: `zoom`, `dx`, `dy` (x' = zoom·x + dx) move the picture that has the
    area; the next one is drawn on `sheet`, seen through `opening`, `level` opaque; the first is `lit`."""

    zoom: float
    dx: float
    dy: float
    sheet: Box
    opening: Box
    corner: float
    level: float
    lit: float
    empty: float = 0.0                  # how blank the area is by now: the screen goes off before the next picture is on it


def dive(p: float, W: int, H: int, area: Box, leaving: bool = False) -> Dive:
    """leaving: seen backwards (`out_of` in a wide frame): the picture in the area is not blanked, it melts into the sheet."""
    x0, y0, x1, y1 = area
    fw = max(x1 - x0, (y1 - y0) * W / H)                   # the smallest piece shaped like the frame around the area
    fh = fw * H / W
    fw, fh = min(fw, W), min(fh, H)
    fx = min(max((x0 + x1 - fw) / 2, 0.0), W - fw)
    fy = min(max((y0 + y1 - fh) / 2, 0.0), H - fh)
    w = weight(p)
    zoom = (W / fw) ** w                                   # an even approach: each instant grows by the same share
    u = (1 - 1 / zoom) / (1 - fw / W) if fw < W - 1e-6 else w
    dx, dy = -fx * u * zoom, -fy * u * zoom

    def seen(b: Box) -> Box:
        return b[0] * zoom + dx, b[1] * zoom + dy, b[2] * zoom + dx, b[3] * zoom + dy

    grow = smooth(p, 0.35, 0.92)                           # the opening takes the whole view before it gets there
    f = (fx, fy, fx + fw, fy + fh)
    opening = tuple(a + (b - a) * grow for a, b in zip(area, f))
    return Dive(zoom, dx, dy, seen(f), seen(opening), 0.03 * min(W, H) * (1 - grow),
                smooth(p, 0.03, 0.34) if leaving else smooth(p, EMPTY, 0.4), 1 - 0.3 * smooth(p, 0.1, 0.8),
                0.0 if leaving else smooth(p, 0.0, EMPTY))


# ── glide / follow ───────────────────────────────────────────────────────────
def side_of(point: Point | None, W: int, H: int) -> str:
    """The edge the dot leaves by: the right one, unless it starts clearly at another (within CLEAR of it)."""
    if point is None:
        return "right"
    x, y = point[0] / W, point[1] / H
    far = {"right": 1 - x, "left": x, "bottom": 1 - y, "top": y}
    near = min(SIDES, key=lambda s: far[s])
    return near if far[near] <= CLEAR < far["right"] else "right"


def slide(p: float, W: int, H: int, side: str) -> tuple[Point, Point, float]:
    """(where the outgoing picture is, where the next one is, how far the view moves per unit of `p`), in pixels."""
    ux, uy = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}[side]
    span = W if ux else H
    w = weight(p)
    speed = (weight(min(p + 0.01, 1.0)) - weight(max(p - 0.01, 0.0))) / 0.02 * span
    old, new = -PARALLAX * w * span, (1 - w) * span
    return (ux * old, uy * old), (ux * new, uy * new), speed


def dot(p: float, W: int, H: int, side: str, leave: Point, land: Point | None) -> tuple[Point, float]:
    """(where the dot is on the frame, its size 0-1): it comes out of its place, runs ahead of the camera over the
    edge and settles where the next picture has its own."""
    land = land or (W / 2, H / 2)
    ux, uy = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}[side]
    ahead, w = weight(min(p * 1.22, 1.0)), weight(p)
    x = leave[0] + (land[0] + ux * W - leave[0]) * ahead - ux * W * w
    y = leave[1] + (land[1] + uy * H - leave[1]) * ahead - uy * H * w
    arc = 0.07 * min(W, H) * math.sin(math.pi * ahead)     # it does not go in a straight line
    x, y = x - abs(uy) * arc, y - abs(ux) * arc
    return (x, y), smooth(p, 0.0, 0.16) * (1 - smooth(p, 0.84, 1.0))


def tail(p: float, W: int, H: int, side: str, leave: Point, land: Point | None, step: float, k: int) -> list[Point]:
    """Where the dot has been, on the frame of `p`: k points, the first is where it is. They are places of the scene,
    which the camera has moved over since, not of the screen: that way the tail is always behind it."""
    ux, uy = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}[side]
    out = []
    for j in range(k):
        q = max(p - step * j, 0.0)
        (x, y), _ = dot(q, W, H, side, leave, land)
        gone = weight(q) - weight(p)
        out.append((x + ux * W * gone, y + uy * H * gone))
    return out
