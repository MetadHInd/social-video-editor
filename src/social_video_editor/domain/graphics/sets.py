"""What the full-frame templates with volume share (device, stamps, flip_counter, options, pile, radar,
kinetic_title): the place they happen in, their headings, the colors of a group of things, when each one enters and
cards seen in perspective.

The place is the element "place": a wall lit from the horizon and a floor in perspective, in the colors of the
theme. A pack that registers its own "place" moves all of these templates to it at once.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from contextlib import contextmanager

from ..models import PlanError
from . import colors, kit, motion, space
from .canvas import Canvas, saved
from .icons import ICONS, label_icon
from .lands import between, seconds_of
from .paths import Path, Point, circle, poly, rect, round_rect
from .scene import BEAMS, Scene, Stage, element
from .spec import number, seconds, split_list
from .theme import ink, is_light

MOVING = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".gif", ".mpg", ".mpeg", ".ts", ".ogv")    # pictures that play
LAP = motion.LOOP_TICKS / motion.ON_TWOS_FPS          # seconds of the ambient loop
BLEED = 60                                            # px a drawing goes on past the frame


# ── time ─────────────────────────────────────────────────────────────────────
def sway(t: float, offset: float = 0.0, cycles: int = 1) -> float:
    """-1…1, smooth at any frame rate, back where it was with each ambient loop."""
    return math.sin(2 * math.pi * (cycles * t / LAP + offset))


def alive(st: Stage) -> bool:
    return bool(st.theme["motion"].get("ambient", True))


def moment(file: str, t: float) -> str:
    """The name of the picture a video shows at second `t` (for canvas.image)."""
    return f"{file}#t={max(t, 0.0):.4f}"


def second(spec: dict, key: str, default: float) -> float:
    """A second written by the user, 0 included."""
    return 0.0 if spec.get(key) == 0 and spec.get(key) is not False else seconds(spec, key, default)


def times(spec: dict, n: int, dur: float, name: str, first: float = 0.5, step: float = 0.7, rest: float = 0.6,
          key: str = "times") -> list[float]:
    """When each of n things happens: the seconds written in `times`, else one after another every `step`
    seconds from `first` ("-": between its neighbours). They never go back, and they are drawn together as much as it takes for the last one to
    have `rest` seconds left (a short graphic shows everything too)."""
    values = seconds_of(spec.get(key), name, key)
    if all(v is None for v in values):
        room = max(dur - rest, 0.0)
        first = min(first, room * 0.4)
        step = min(step, (room - first) / max(n - 1, 1))
        return [first + i * step for i in range(n)]
    last, top = max(dur - min(rest, 0.35), 0.0), 0.0
    values = [*values, *[None] * (n - len(values))][:n]
    told = max((i for i, v in enumerate(values) if v is not None), default=-1)
    for i, v in enumerate(values):
        if v is not None:
            top = values[i] = max(v, top, 0.0)
        elif i > told:
            values[i] = values[i - 1] + step if i else first
    return [min(at, last) for at in between(values, last)]


# ── reading ──────────────────────────────────────────────────────────────────
def some(spec: dict, key: str, name: str, most: int, least: int = 1) -> list[str]:
    """The things of a list, between `least` and `most` of them."""
    items = split_list(spec.get(key))
    if not items or not any(items):
        raise PlanError(f"Graphic '{name}' needs '{key}'")
    if not least <= len(items) <= most:
        raise PlanError(f"Graphic '{name}' takes {least} to {most} {key}, not {len(items)}")
    return items


def icons_for(spec: dict, labels: Sequence[str], name: str, key: str = "icons") -> list[str | None]:
    """The illustration of each label: the one written in `icons` ("-": none), else the one its words name."""
    asked = split_list(spec.get(key)) if spec.get(key) not in (None, "") else []
    out: list[str | None] = []
    for i, label in enumerate(labels):
        want = asked[i].strip().lower() if i < len(asked) else ""
        if want in ("-", "none", "no"):
            out.append(None)
        elif want:
            found = want if want in ICONS else label_icon(want)
            if found is None:
                raise PlanError(f"Graphic '{name}': no illustration called '{asked[i]}' ({', '.join(sorted(ICONS))}; - = none)")
            out.append(found)
        else:
            out.append(label_icon(label))
    return out


def which(value, labels: Sequence[str], name: str, key: str = "highlight") -> int | None:
    """The position of the thing named by its label or its number (from 1); None when nothing is asked."""
    if value in (None, ""):
        return None
    text = str(value).strip().casefold()
    for i, label in enumerate(labels):
        if label.casefold() == text:
            return i
    v = number(value) if re.fullmatch(r"[+-]?[0-9]+(\.[0-9]*)?", text) else None
    if v is None or v != int(v) or not 1 <= int(v) <= len(labels):
        raise PlanError(f"Graphic '{name}': {key} '{value}' is not one of its labels or a number from 1 to {len(labels)}")
    return int(v) - 1


# ── color ────────────────────────────────────────────────────────────────────
def palette(st: Stage, first: str | None = None) -> list[str]:
    """Colors for the things of a group, `first` (default: the accent) before the others: the inks of the theme
    when it has enough of them, else the other colors it has."""
    c = st.theme["colors"]
    start = first or ink(st.theme, None)[0]
    inks = list(st.theme["inks"].values())
    rest = inks if len(inks) >= 4 else [*inks, c["ghost_a"], c["ghost_b"], c["metal"], c["alert"]]
    out = [start]
    for x in rest:
        if all(_apart(x, y) > 0.1 for y in out):
            out.append(x)
    return out


def _apart(a: str, b: str) -> float:
    return math.dist(colors.to_oklab(a)[:3], colors.to_oklab(b)[:3])


def on(st: Stage, color: str) -> str:
    """The theme's ink or paper: whichever is read better on a color."""
    c = st.theme["colors"]
    light = colors.to_oklab(color)[0]
    a, b = colors.to_oklab(c["ink"])[0], colors.to_oklab(c["paper"])[0]
    return c["ink"] if abs(light - a) >= abs(light - b) else c["paper"]


def wall_of(st: Stage, color: str, amount: float) -> str:
    return colors.mix(st.theme["colors"]["bg"], color, amount)


def lit(st: Stage) -> bool:
    """Whether the theme wants soft lights (`decor.lights`): without them the place is flat color."""
    return float(st.theme["decor"].get("lights") or 0) > 0


def floor_color(st: Stage, color: str, second: str | None = None) -> str:
    """The floor of the element "place" by its horizon."""
    dim = 0.55 if is_light(st.theme) else 1.0
    return colors.mix(wall_of(st, second or st.theme["colors"]["ghost_a"], 0.34 * dim), color, 0.10)


# ── the place ────────────────────────────────────────────────────────────────
@element("place")
def place(cv: Canvas, st: Stage, x: float, y: float, t: float = 0.0, color: str | None = None, kind: str = "rays",
          second: str | None = None, floor: float = 0.0, **_) -> None:
    """Where the graphic happens: a wall lit from (x, y) — its horizon is at `y` — and a floor in perspective.
    kind: "rays" (beams from the horizon), "panels" (a wall of tall panels), "rings" (circles around the point),
    "none" (only the light). floor (0-1): how much more light falls on the floor, for a frame with nothing written at
    its foot. Nothing here may move: it is drawn once."""
    c = st.theme["colors"]
    color = color or ink(st.theme, None)[0]
    second = second or c["ghost_a"]
    light = is_light(st.theme)
    b = st.px(BLEED)
    W, H = st.W, st.H
    dim = 0.55 if light else 1.0
    top, near = wall_of(st, second, 0.12 * dim), colors.mix(wall_of(st, second, 0.46 * dim), color, 0.12)
    cv.fill_linear(rect(-b, -b, W + 2 * b, y + b), (0, 0), (0, y), [(0, top, 1), (0.5, wall_of(st, second, 0.27 * dim), 1), (1, near, 1)])
    line = colors.mix(c["bg"], c["ink"] if light else c["paper"], 0.16)
    if kind == "rays":
        reach, n = math.hypot(W, H) * 1.2, 26
        with saved(cv):
            cv.clip(rect(-b, -b, W + 2 * b, y + b))
            for i in range(0, n, 2):
                a0, a1 = (math.pi * (1 + k / n) for k in (i + 0.1, i + 1.05))
                beam = poly([(x, y), (x + reach * math.cos(a0), y + reach * math.sin(a0)), (x + reach * math.cos(a1), y + reach * math.sin(a1))])
                if not lit(st):
                    cv.fill(beam, colors.mix(color, second, 0.6), 0.10 * dim)
                    continue
                cv.fill_radial(beam, (x, y), reach * 0.8, [(0, color, 0.15 * dim), (0.45, second, 0.15 * dim), (1, second, 0.0)])
    elif kind == "panels":
        n = 6 if st.vertical else 11
        w = (W + 2 * b) / n
        for i in range(n):
            px = -b + i * w
            tone = 0.13 + 0.13 * motion.noise(i * 5.3 + n)
            panel = rect(px + w * 0.07, -b, w * 0.86, y + b - st.px(34))
            cv.fill_linear(panel, (0, 0), (0, y), [(0, second, 0.02), (0.75, color if i % 3 == 1 else second, tone * 1.5 * dim),
                                                   (1, color, tone * 1.7 * dim)])
            cv.stroke(poly([(px, -b), (px, y)], closed=False), c["bg"], st.px(7), 0.5, cap="butt")
            for k in (0.18, 0.5, 0.82):                       # rivets
                cv.fill(circle(px + w * 0.16, y * k, st.px(5)), line, 0.8)
        cv.fill(rect(-b, y - st.px(30), W + 2 * b, st.px(12)), line, 0.7)
    elif kind == "rings":
        with saved(cv):
            cv.clip(rect(-b, -b, W + 2 * b, y + b))
            for i in range(9, 0, -1):
                cv.stroke(circle(x, y, st.px(150) * i), color if i % 2 else second, st.px(5), 0.16 * dim * (1 - i / 11))
    # the floor: a grid that runs to the horizon
    ground = rect(-b, y, W + 2 * b, H - y + b)
    cv.fill_linear(ground, (0, y), (0, H), [(0, floor_color(st, color, second), 1), (0.4, wall_of(st, second, (0.2 + 0.12 * floor) * dim), 1),
                                            (1, wall_of(st, second, 0.08 + 0.20 * floor * dim), 1)])
    if floor > 0 and lit(st):                                # the light of the wall, mirrored
        with saved(cv):
            cv.clip(ground)
            far = (H - y) * 1.15
            cv.scale(W * 0.75 / far, 1.0, x, y)
            cv.fill_radial(rect(-3 * W, y, 7 * W, H - y + b), (x, y + (H - y) * 0.45), far * 0.62,
                           [(0, colors.mix(color, second, 0.45), 0.24 * floor * dim), (1, second, 0.0)])
    with saved(cv):
        cv.clip(ground)
        deep = max(H - y, st.px(80))
        for i in range(-16, 17):
            cv.stroke(poly([(x + i * st.px(46), y), (x + i * st.px(46) * (1 + 5.2 * deep / st.px(620)), H + b)], closed=False),
                      line, st.px(2.6), 0.6, cap="butt")
        k = 1.0
        while k < 40:
            ly = y + st.px(620) * 1.15 / k
            if ly < H + b and ly - y > st.px(8):
                cv.stroke(poly([(-b, ly), (W + b, ly)], closed=False), line, st.px(2.6), min(0.7, 2.2 / k), cap="butt")
            k *= 1.32
    if st.theme["decor"].get("glow", True) and lit(st):
        wide = max(W, H) * 0.62
        for lx, r, col, a in ((x, wide, color, 0.20), (x - 0.42 * W, wide * 0.6, second, 0.14), (x + 0.46 * W, wide * 0.55, second, 0.12)):
            if light:
                cv.fill_radial(rect(-b, -b, W + 2 * b, H + 2 * b), (lx, y), r, [(0, col, a * 0.7), (1, col, 0.0)])
            else:
                cv.light(lx, y, r, col, a)
    cv.fill(rect(-b, y - st.px(2), W + 2 * b, st.px(4)), color, 0.5 * dim)
    halftone = st.theme["halftone"]
    if float(halftone.get("shadow_offset", 0)) > 0:          # printed: dots where the light ends
        cell, r = st.px(halftone["cell"] * 1.3), st.px(halftone["radius"])
        cv.halftone(rect(-b, -b, W + 2 * b, y * 0.3 + b), c["shadow"], cell, halftone["angle"], r * 0.9, 0.35)
        cv.halftone(rect(-b, H * 0.93, W + 2 * b, H * 0.07 + b), c["shadow"], cell, halftone["angle"], r, 0.4)


class Placed(Scene):
    """A scene in the element "place". A template sets `ground` (the point of the horizon under its subject) and
    `kind` in layout()."""

    still_place = True
    kind = "rays"
    scales = (1.0,)
    color = ""

    def ground(self) -> Point:
        st = self.st
        return st.center[0], st.H * (0.6 if st.vertical else 0.62)

    def scenery(self, cv: Canvas, t: float) -> None:
        kit.draw_element("place", cv, self.st, *self.ground(), 0.0, color=self.color or None, kind=self.kind,
                         floor=1.0 if self.st.vertical and not self.spec.get("caption") else 0.0)

    def horizon_line(self) -> float | None:
        return self.ground()[1]

    @property
    def through(self) -> float:
        """The beams go on over footage, faint."""
        return BEAMS if self.kind == "rays" else 0.0

    def on_stage(self) -> bool:
        return True                                          # with the lights and particles of the theme


# ── words ────────────────────────────────────────────────────────────────────
def fit_rows(st: Stage, text: str, font: str, size: float, max_w: float, max_rows: int = 2, least: float = 0.45) -> tuple[list[str], float]:
    """The text in at most `max_rows` lines no wider than `max_w`, at the largest size up to `size`. A text that is too
    long even at `least` of that size takes the lines it needs; a word wider than all makes everything smaller."""
    if not str(text).strip():
        return [], size
    s = size
    while True:
        rows = kit.balanced(st, text, font, s, max_w)
        if (len(rows) <= max_rows or s <= size * least) and all(st.measure(r, font, s) <= max_w + 0.5 for r in rows):
            return rows, s
        if s < size * 0.12:
            return rows, s
        s *= 0.94


def heading(cv: Canvas, st: Stage, rows: Sequence[str], x: float, y: float, size: float, t: float = 9.0, anchor: str = "left",
            color: str | None = None, squiggle: bool = True, font: str = "display") -> None:
    """Large letters over a place: paper with an ink edge, so they are read on any light. `y`: the first baseline."""
    if not rows:
        return
    c = st.theme["colors"]
    face, dark = c["paper"] if not is_light(st.theme) else "#FFFFFF", c["ink"]
    if colors.to_oklab(dark)[0] > 0.6:                          # a light theme that writes in dark: its paper is the edge
        face, dark = dark, c["paper"]
    col, name = ink(st.theme, color)
    edge = max(size * 0.13, st.px(float(st.theme["poster"].get("outline") or 0)))
    steps = int(st.theme["poster"].get("extrude") or 0)
    lh = size * 1.08
    paths, widths = [], []
    for k, row in enumerate(rows):
        w = st.measure(row, font, size)
        widths.append(w)
        paths.append(cv.text_path(row, x - (w if anchor == "right" else w / 2 if anchor == "center" else 0), y + k * lh, font, size))
    depth = size * 0.075 if steps else size * 0.045
    for p in paths:
        cv.stroke(p.moved(depth, depth), dark, edge)
        cv.stroke(p, dark, edge)
    for p in paths:
        cv.fill(p.moved(depth, depth), col, 1.0 if steps else 0.85)
    for p in paths:
        cv.stroke(p, dark, edge * 0.35)
        cv.fill(p, face)
    if squiggle:
        w = min(max(widths) * 0.6, st.px(300))
        x0 = x - (w if anchor == "right" else w / 2 if anchor == "center" else 0)
        kit.thread(cv, st, kit.squiggle(x0, x0 + w, y + (len(rows) - 1) * lh + size * 0.42, size * 0.07),
                   0.35 + 0.65 * motion.ease_out(motion.progress(t, 0.0, 0.5)))


def source(cv: Canvas, scene: Scene, x: float, y: float) -> None:
    """The source over a place: larger and clearer than on a plain background, whose light it would be lost in."""
    st, c = scene.st, scene.st.theme["colors"]
    strong = max((c["ink"], c["paper"]), key=lambda k: abs(colors.to_oklab(k)[0] - colors.to_oklab(c["bg"])[0]))
    kit.source_line(cv, st, scene.source, x, y, size=scene.z(34),
                    color=colors.mix(c["muted"], strong, 0.6))


def heading_height(rows: Sequence[str], size: float) -> float:
    """From the top of its letters to under its underline."""
    return (len(rows) - 1) * size * 1.08 + size * 1.42 if rows else 0.0


def centered(size: float) -> float:
    """How far under the middle of a line its baseline is."""
    return size * 0.35


# ── solids and what is drawn on them ─────────────────────────────────────────
@contextmanager
def on_quad(cv: Canvas, quad: Sequence[Point], w: float, h: float):
    """Draws what is inside on a flat w × h page seen as the four points (as space.Face.corners)."""
    with saved(cv):
        cv.perspective((0.0, 0.0, w, h), list(quad))
        yield cv


def visible(quad: Sequence[Point]) -> bool:
    """Whether a page seen in perspective shows its face and is not almost edge-on."""
    area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(quad, (*quad[1:], quad[0]))) / 2
    long = max(math.dist(a, b) for a, b in zip(quad, (*quad[1:], quad[0])))
    turns = [(b[0] - a[0]) * (d[1] - b[1]) - (b[1] - a[1]) * (d[0] - b[0])
             for a, b, d in ((quad[i], quad[(i + 1) % 4], quad[(i + 2) % 4]) for i in range(4))]
    return area > long * 2 and all(k > 1e-3 for k in turns)


def shade_under(cv: Canvas, st: Stage, quad: Iterable[Point], dx: float, dy: float, alpha: float = 0.4) -> None:
    """The shadow a flat thing throws on what is right behind it."""
    path = poly([(x + dx, y + dy) for x, y in quad])
    h, c = st.theme["halftone"], st.theme["colors"]
    if float(h.get("shadow_offset", 0)) > 0:
        cv.halftone(path, c["shadow"], st.px(h["cell"]), h["angle"], st.px(float(h["radius"]) + 0.6), min(alpha * 2, 1.0))
    else:
        cv.fill(path, c["shadow"], alpha)


def spin(x: float, y: float, z: float, yaw: float = 0.0, pitch: float = 0.0, roll: float = 0.0) -> space.Vec:
    """A point turned around the origin, like space.Solid.turned: roll, then pitch, then yaw (degrees)."""
    for degrees, i, j in ((roll, 0, 1), (pitch, 1, 2), (yaw, 2, 0)):
        if degrees:
            a, v = math.radians(degrees), [x, y, z]
            w = list(v)
            w[i], w[j] = v[i] * math.cos(a) - v[j] * math.sin(a), v[i] * math.sin(a) + v[j] * math.cos(a)
            x, y, z = w
    return x, y, z


def plate(cv: Canvas, st: Stage, cx: float, cy: float, w: float, h: float, *, yaw: float = 0.0, pitch: float = 0.0, roll: float = 0.0,
          thick: float = 0.0, color: str, side: str | None = None, radius: float = 0.0, lift: float = 0.0, shadow: float = 0.4,
          scale: float = 1.0) -> list[Point] | None:
    """A thick card (px) whose middle is seen at (cx, cy), turned in degrees: its shadow, its side and its face.
    → the four corners of the face (None when it is seen from behind or edge-on), for on_quad(…, w, h).
    lift: how far (px) it is from what is behind it: its shadow falls further away."""
    c = st.theme["colors"]
    eye = 3.2 * max(st.W, st.H)
    w, h, thick, r = w * scale, h * scale, thick * scale, min(radius * scale, w * scale / 2, h * scale / 2)

    def seen(x: float, y: float, z: float) -> Point:
        a, b, d = spin(x, -y, z, yaw, pitch, -roll)
        k = eye / (eye - d)
        return cx + a * k, cy - b * k

    def border(z: float) -> list[Point]:
        if r <= 0.5:
            return [seen(x, y, z) for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
        out = []
        for ox, oy, a0 in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
            out += [seen(ox + r * math.cos(math.radians(a0 + 90 * k / 6)), oy + r * math.sin(math.radians(a0 + 90 * k / 6)), z) for k in range(7)]
        return out

    front, back = border(thick / 2), border(-thick / 2)
    if shadow > 0:
        off = st.px(10) + lift
        shade_under(cv, st, back, off * 0.7, off, shadow)
    body = space._hull([*front, *back])
    line = st.px(float(st.theme["stroke"]["outline"]))
    halo = st.px(float(st.theme["stroke"]["halo"])) if line > 0 else 0.0
    if halo > 0:
        cv.stroke(poly(body), c["paper"], line + 2 * halo)
    if line > 0:
        cv.stroke(poly(body), c["ink"], line)
    if thick > 0:
        cv.fill(poly(body), side or colors.darken(color, 0.4))
    quad = [seen(x, y, thick / 2) for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
    if not visible(quad):
        cv.fill(poly(front), colors.darken(color, 0.25))
        return None
    cv.fill(poly(front), color)
    if line > 0:
        cv.stroke(poly(front), c["ink"], line * 0.6)
    else:                                                    # a lit edge gives a flat theme its volume too
        cv.stroke(poly(front), colors.lighten(color, 0.35), st.px(2.5), 0.8)
    return quad


def gloss(cv: Canvas, st: Stage, page: Path, w: float, h: float, at: float, alpha: float = 0.16) -> None:
    """A band of light that crosses a page; `at` 0-1: where it is (outside: nothing)."""
    if not -0.35 < at < 1.35:
        return
    x = -0.6 * w + at * 2.0 * w
    with saved(cv):
        cv.clip(page)
        band = poly([(x, 0), (x + 0.34 * w, 0), (x + 0.34 * w - 0.35 * h, h), (x - 0.35 * h, h)])
        cv.fill_linear(band, (x, 0), (x + 0.34 * w, 0), [(0, "#FFFFFF", 0.0), (0.5, "#FFFFFF", alpha), (1, "#FFFFFF", 0.0)])


def floaters(cv: Canvas, st: Stage, spots: Sequence[tuple[float, float, float]], t: float, color: str | None = None, seed: int = 0,
             come: float = 0.0) -> None:
    """Small solid tiles that hang in the air and turn slowly: they fill the sides of a subject without saying
    anything. spots: (x, y, size) in pixels, four at most, each with another drawing; they pop in one after another from
    second `come` - 0.3 on."""
    if not spots or not st.theme["decor"].get("glow", True):
        return
    cols = palette(st, color)
    live = 1.0 if alive(st) else 0.0
    paper = st.theme["colors"]["paper"]
    for i, (x, y, size) in enumerate(spots[:4]):
        p = motion.progress(t, come - 0.3 + i * 0.09, 0.5)
        if p <= 0:
            continue
        n = motion.noise(seed + i * 3.7)
        grown = motion.action(p, 0.0, 0.0, 1.8)
        col = cols[(i + seed) % len(cols)]
        quad = plate(cv, st, x + live * size * 0.07 * sway(t, n), y + live * size * 0.16 * sway(t, n + 0.3) + (1 - grown) * size,
                     size, size, yaw=(n - 0.5) * 70 + live * 14 * sway(t, n * 1.7), pitch=14 * (motion.noise(seed + i) - 0.5) + live * 7 * sway(t, n + 0.5),
                     roll=(n - 0.5) * 36 + live * 4 * sway(t, n + 0.1), thick=size * 0.24, color=col, radius=size * 0.27, lift=size * 0.35, shadow=0.22,
                     scale=max(grown, 0.02))
        if quad is None:
            continue
        with on_quad(cv, quad, 100, 100):
            mark = colors.mix(col, paper if on(st, col) == paper else st.theme["colors"]["ink"], 0.75)
            kind = (i + seed) % 4
            if kind == 0:                                    # a message
                for k, w in enumerate((56, 40, 50)):
                    cv.fill(round_rect(22, 27 + k * 18, w, 10, 5), mark)
            elif kind == 1:                                  # a chart
                for k, h in enumerate((22, 36, 52)):
                    cv.fill(round_rect(24 + k * 19, 76 - h, 13, h, 4), mark)
            elif kind == 2:                                  # done
                cv.stroke(poly([(26, 52), (43, 68), (74, 34)], closed=False), mark, 12)
            else:                                            # play
                cv.fill(poly([(37, 27), (74, 50), (37, 73)]), mark)


# ── arrangements ─────────────────────────────────────────────────────────────
Room = tuple[float, float, float, float]            # x0, y0, x1, y1 in pixels


def lay_words(scene: Scene, size: float, column: float = 0.0, max_rows: int = 2, under: float = 0.0) -> Room:
    """Places the kicker, the title and the source of a scene and returns the room left for its subject. column: in a
    landscape frame, the share of the width where the words stand at the left (0: always on top). under: the height
    something else of that column takes under the title."""
    st, sp, z = scene.st, scene.spec, scene.z
    x0, y0, x1, y1 = st.safe
    scene.kicker, scene.source = str(sp.get("kicker") or ""), str(sp.get("source") or "")
    text = str(sp.get("title") or "")
    beside = bool(column) and not st.vertical and bool(text or scene.kicker)
    room = st.safe_w * (column if beside else 1.0)
    scene.rows, scene.size = fit_rows(st, text, "display", size, room, 4 if beside else max_rows)
    kick = z(64) if scene.kicker else 0.0
    while beside and scene.rows and scene.size > size * 0.25 and kick + heading_height(scene.rows, scene.size) + under > y1 - y0:
        scene.rows, scene.size = fit_rows(st, text, "display", scene.size * 0.94, room, 4)      # (a low frame and a long title)
    high = kick + heading_height(scene.rows, scene.size)
    top = max((y0 + y1 - high) / 2, y0) if beside else y0
    scene.words_x, scene.kicker_y, scene.title_y = x0, top + z(22), top + kick + scene.size * 0.86
    scene.source_y = y1 - z(8)
    low = y1 - (z(44) if scene.source and not beside else 0.0)
    if beside:
        return x0 + room + z(70), y0, x1 + st.W * 0.03, y1
    return x0, top + high + (z(30) if high else 0.0), x1, low


def draw_words(cv: Canvas, scene: Scene, t: float) -> None:
    """The words lay_words placed."""
    st, z = scene.st, scene.z
    if scene.kicker:
        kit.tag(cv, st, scene.kicker, scene.words_x, scene.kicker_y, z(34), fill=scene.color, color=on(st, scene.color))
    heading(cv, st, scene.rows, scene.words_x, scene.title_y, scene.size, t, color=scene.spec.get("color"))
    source(cv, scene, st.safe[0], scene.source_y)


def best_grid(n: int, room: Room, gap: float, aspect: tuple[float, float] = (0.7, 2.4), least_cols: int = 1) -> tuple[int, int, float, float]:
    """(columns, rows, width, height) of the grid that gives n cards the most useful area: what is wider or
    taller than `aspect` (width / height) does not count, and empty places cost a little."""
    w, h = room[2] - room[0], room[3] - room[1]
    best = None
    for cols in range(least_cols, n + 1):
        rows = math.ceil(n / cols)
        cw, ch = (w - gap * (cols - 1)) / cols, (h - gap * (rows - 1)) / rows
        if min(cw, ch) <= 0:
            continue
        useful = min(cw, ch * aspect[1]) * min(ch, cw / aspect[0]) * (1 - 0.05 * (cols * rows - n))
        if best is None or useful > best[0]:
            best = (useful, cols, rows, cw, ch)
    return best[1:]


def grid_cells(n: int, cols: int, rows: int, cw: float, ch: float, room: Room, gap: float) -> list[Point]:
    """The middles of n cards in rows, centered in the room; a short last row is centered too."""
    x0, y0, x1, y1 = room
    top = (y0 + y1 - rows * ch - (rows - 1) * gap) / 2
    out = []
    for i in range(n):
        r, k = divmod(i, cols)
        here = min(cols, n - r * cols)
        left = (x0 + x1 - here * cw - (here - 1) * gap) / 2
        out.append((left + k * (cw + gap) + cw / 2, top + r * (ch + gap) + ch / 2))
    return out


def name_rows(st: Stage, text: str, size: float, max_w: float, max_h: float, font: str = "label") -> tuple[list[str], float]:
    """A name in as few lines as let it be large, inside max_w × max_h."""
    best: tuple[list[str], float] = ([text], 0.0)
    for rows in (1, 2, 3):
        got, s = fit_rows(st, text, font, min(size, max_h / (rows * 1.12)), max_w, rows, least=0.02)
        if s > best[1] * 1.12 and len(got) * s * 1.12 <= max_h * 1.01:
            best = got, s
    return best if best[1] else fit_rows(st, text, font, min(size, max_h / 3.4), max_w, 3)


def write_rows(cv: Canvas, st: Stage, rows: Sequence[str], x: float, cy: float, size: float, color: str, anchor: str = "center",
               font: str = "label") -> None:
    """Lines of plain letters around the height `cy`."""
    lh = size * 1.12
    y = cy - (len(rows) - 1) * lh / 2 + centered(size)
    for k, row in enumerate(rows):
        kit.text(cv, st, row, x, y + k * lh, font, size, color, anchor)


def tick(cv: Canvas, st: Stage, x: float, y: float, r: float) -> None:
    """A solid green disc with a check: something is chosen, done or reached."""
    c = st.theme["colors"]
    green = c.get("good") or st.theme["inks"].get("green") or "#12A150"
    cv.fill(circle(x + r * 0.12, y + r * 0.2, r), c["shadow"], 0.35)
    cv.fill(circle(x, y + r * 0.1, r), colors.darken(green, 0.4))
    cv.fill(circle(x, y, r), green)
    cv.stroke(circle(x, y, r * 0.93), "#FFFFFF", r * 0.13)
    cv.stroke(poly([(x - r * 0.42, y + r * 0.03), (x - r * 0.1, y + r * 0.36), (x + r * 0.46, y - r * 0.32)], closed=False), "#FFFFFF", r * 0.24)
