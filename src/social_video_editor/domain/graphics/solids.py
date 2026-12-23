"""The solid look of the data graphics (theme `decor.style: solid`): the place they stand in and the things that
stand in it. `diagram`, `versus`, `line_chart`, `bars` and `number` share it, so they look like one family.

What is measured is drawn as an oblique solid (Block, extruded): its front is flat to the camera, at its exact
size, and its depth goes up and to the right without perspective. So two heights, or two lengths, compare on the screen
exactly as their values do. The light comes from the upper left.

Everything is made of the theme's colors, fonts and strokes: an ink outline, a halftone and strokes that wobble when
it has them; a light stage gets a light place.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from . import icons, kit, motion, sets
from .canvas import Canvas, saved
from .colors import mix, to_oklab
from .links import wordless
from .paths import Path, Point, circle, oval, poly, rect, round_rect
from .scene import ELEMENTS, Scene, Stage
from .spec import format_number, spoken
from .theme import ink, is_light

MIN_TEXT = {True: 34.0, False: 28.0}      # px at 1080, in a frame that is not wide and in one that is: nothing that is read is smaller


def least(st: Stage) -> float:
    """The smallest letters of a graphic: those of a frame that is watched on a phone are larger."""
    return st.px(MIN_TEXT[st.W < 1.3 * st.H])


# ── colors ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Palette:
    """The colors of a place, worked out from the theme."""

    light: bool
    wall: str                 # the wall behind, away from the light…
    wall_lit: str             # …and where it falls
    floor: str
    floor_lit: str
    line: str                 # seams and grids drawn on them
    calm: str                 # a solid that is not the point
    base: str                 # the step things stand on
    text: str
    quiet: str                # secondary text: always readable over the wall
    ink: str
    shadow: str


_PALETTES: dict = {}


def palette(st: Stage) -> Palette:
    c = st.theme["colors"]
    key = tuple(sorted((k, str(v)) for k, v in c.items()))
    if key not in _PALETTES:
        light = is_light(st.theme)
        tint, bg, paper = c["ghost_a"], c["bg"], c["paper"]
        if light:                                          # paper: a white room, tinted by the lamp
            _PALETTES[key] = Palette(True, mix(bg, tint, 0.14), mix(bg, "#FFFFFF", 0.35), mix(bg, tint, 0.24), mix(bg, tint, 0.08),
                                     mix(bg, tint, 0.34), mix(mix(c["muted"], bg, 0.42), tint, 0.16), mix(bg, tint, 0.36),
                                     paper, mix(c["muted"], paper, 0.35), c["ink"], mix(paper, tint, 0.25))
        else:
            deep = mix(bg, tint, 0.13)
            _PALETTES[key] = Palette(False, deep, mix(bg, tint, 0.46), mix(bg, tint, 0.24), mix(bg, tint, 0.55),
                                     mix(bg, mix(tint, paper, 0.4), 0.42), mix(mix(c["muted"], tint, 0.24), paper, 0.12),
                                     mix(bg, tint, 0.36), paper, mix(c["muted"], paper, 0.45), c["ink"], mix(bg, "#000000", 0.55))
        if len(_PALETTES) > 40:
            _PALETTES.pop(next(iter(_PALETTES)))
    return _PALETTES[key]


def many_inks(st: Stage) -> list[str]:
    """The colors of things of equal weight (the stations of a diagram), the accent first."""
    c = st.theme["colors"]
    accent = ink(st.theme, None)[0]
    lift = 0.0 if is_light(st.theme) else 0.18
    return [accent, mix(c["ghost_a"], "#FFFFFF", lift), c["ghost_b"], c["metal"]]


def over(st: Stage, color: str) -> str:
    """The color of the theme that is read on a solid of this color."""
    c = st.theme["colors"]
    dark, clear = sorted((c["bg"], c["paper"]), key=lambda k: to_oklab(k)[0])
    return dark if to_oklab(color)[0] > 0.62 else clear


def other_ink(st: Stage, color: str) -> str:
    """The ink of the theme that looks least like `color`: for the other side of a comparison."""
    here = to_oklab(color)

    def far(k: str) -> float:
        return math.hypot(*(a - b for a, b in zip(to_oklab(k)[1:3], here[1:3])))

    return max(many_inks(st), key=far)


def line_width(st: Stage) -> float:
    return st.px(float(st.theme["stroke"]["outline"]))


def alive(st: Stage) -> bool:
    return bool(st.theme["motion"].get("ambient", True))


def glows(st: Stage) -> bool:
    return bool(st.theme["decor"].get("glow", True))


# ── words ────────────────────────────────────────────────────────────────────
def fitted(st: Stage, text: str, font: str, size: float, width: float, rows: int = 2, smallest: float | None = None) -> tuple[list[str], float]:
    """(rows, size) of a text at the largest size, `size` at most, at which it takes `rows` lines of `width` pixels. A text
    that does not fit at the `smallest` size (default: least(st)) is cut with an ellipsis: never outside its place."""
    smallest = min(least(st) if smallest is None else smallest, size)
    while True:
        for n in range(1, rows + 1):
            got = kit.split_lines(st, text, font, size, n)
            if got and all(st.measure(r, font, size) <= width for r in got):
                return got, size
        if size <= smallest + 0.01:
            break
        size = max(size * 0.93, smallest)
    out = kit.wrap(st, text, font, size, width)
    if len(out) > rows:
        out = out[:rows]
        out[-1] += "…"
    for i, row in enumerate(out):
        while st.measure(row, font, size) > width and len(row) > 2:
            row = row.rstrip("…")[:-1].rstrip() + "…"
        out[i] = row
    return out, size


def plate_size(st: Stage, rows: list[str], size: float) -> tuple[float, float]:
    return (max(st.measure(r, "label", size) for r in rows) + 0.95 * size, (len(rows) * 1.14 + 0.5) * size)


def plate(cv: Canvas, st: Stage, rows: list[str], cx: float, cy: float, size: float, index: int = 0, fill: str | None = None,
          color: str | None = None, scale: float = 1.0, p: float | None = None) -> None:
    """A paper label of one or more rows, centered on (cx, cy): its name on the thing. It goes with its words."""
    if wordless(cv):
        return
    w, h = plate_size(st, rows, size)
    c = st.theme["colors"]
    with kit.tilted(cv, kit.box_tilt(st, index), cx, cy, scale):
        kit.box(cv, st, cx - w / 2, cy - h / 2, w, h, fill=fill)
        for k, row in enumerate(rows):
            y = cy + (k - (len(rows) - 1) / 2) * size * 1.14 + size * 0.35
            kit.text(cv, st, row, cx, y, "label", size, color or c["ink"], "center", p=p)


class Heading:
    """The title of a graphic, in the letters of every title over a place (sets.heading): at the top of the safe zone, or
    at `at` in a column of its own (`width`)."""

    def __init__(self, scene: Scene, size: float, rows: int = 2, text: str | None = None, at: Point | None = None, width: float | None = None):
        st = scene.st
        text = str(scene.spec.get("title") or "").strip() if text is None else text.strip()
        self.st, self.rows, self.size, self.color = st, [], size, scene.spec.get("color")
        self.x, self.y0 = at or st.safe[:2]
        width = (width or st.safe_w) - 0.14 * size                  # (its edge and its shadow go a little further than its letters)
        if "|" in text:
            self.rows = [r.strip() for r in text.split("|") if r.strip()]
            self.size = min(kit.fit_size(st, r, "display", size, width) for r in self.rows)
        elif text:
            self.rows, self.size = sets.fit_rows(st, text, "display", size, width, rows, 0.5)
            if len(self.rows) > rows + 1:                               # a whole paragraph: cut, never over the figures
                self.rows, self.size = fitted(st, text, "display", 0.5 * size, width, rows + 1, 0.4 * size)
        self.bottom = self.y0 + sets.heading_height(self.rows, self.size)      # the end of its underline
        self.wide = max((st.measure(r, "display", self.size) for r in self.rows), default=0.0)

    def draw(self, cv: Canvas, t: float) -> None:
        sets.heading(cv, self.st, self.rows, self.x + 0.05 * self.size, self.y0 + 0.86 * self.size, self.size, t, color=self.color)


# ── figures in fewer letters ─────────────────────────────────────────────────
_SHORT = {"en": ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")), "es": ((1e6, "M"), (1e3, "k"))}


def short_figure(v: float, language: str, decimals: int = 2) -> str:
    """The same figure in fewer letters: 1240000 → "1.24M" ("1,24M" in Spanish), 3e18 → "3E18"."""
    if abs(v) >= 1e15:
        size, sign = math.floor(math.log10(abs(v))), "E{}"
        many = 10.0 ** size
        sign = sign.format(size)
    else:
        many, sign = next(((m, s) for m, s in _SHORT[spoken(language)] if abs(v) >= m), (1.0, ""))
    text = f"{v / many:.{decimals}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return format_number(v / many, language, len(text.partition(".")[2])) + sign


def exactly_short(values: Sequence[float], language: str) -> list[str] | None:
    """The figures in fewer letters when that changes none of them, else None."""
    for decimals in range(4):
        out = [short_figure(v, language, decimals) for v in values]
        many = [_worth(v) for v in values]
        if all(math.isclose(round(v / m, decimals) * m, v, rel_tol=1e-9, abs_tol=1e-9) for v, m in zip(values, many)):
            return out
    return None


def _worth(v: float) -> float:
    return 10.0 ** math.floor(math.log10(abs(v))) if abs(v) >= 1e15 else 1e6 if abs(v) >= 1e6 else 1e3 if abs(v) >= 1e3 else 1.0


# ── the place ────────────────────────────────────────────────────────────────
def past(st: Stage) -> float:
    """How far beyond the frame a place goes on: more than any move of the camera uncovers."""
    return 0.6 * max(st.W, st.H)


def room(cv: Canvas, st: Stage, horizon: float, at: Point, color: str, floor: bool = True) -> None:
    """A lit room up to (and past) every edge of the frame: a wall with panels, a lamp that falls on `at` in the color
    of the graphic, and a floor from `horizon` down. It never changes: the renderer draws it once."""
    p, W, H, m = palette(st), st.W, st.H, past(st)
    reach = max(W, H)
    wall = rect(-m, -m, W + 2 * m, (horizon if floor else H + m) + m)
    cv.fill(wall, p.wall)
    cv.fill_radial(wall, (at[0], at[1]), 0.72 * reach, [(0, p.wall_lit, 1), (0.45, p.wall_lit, 0.55), (1, p.wall_lit, 0)])
    if glows(st):
        cv.fill_radial(wall, (at[0], at[1]), 0.42 * reach, [(0, color, 0.20 if not p.light else 0.16), (1, color, 0)])
    # tall panels: something for the eye to measure depth with
    step = st.px(216)
    for i in range(-int(m / step) - 1, int((W + m) / step) + 2):
        x = (W % step) / 2 + i * step
        cv.fill_linear(rect(x, -m, st.px(3), horizon + m), (0, 0), (0, horizon), [(0, p.line, 0.15), (0.6, p.line, 0.75), (1, p.line, 0.35)])
        if i % 2 == 0:
            cv.fill_linear(rect(x, -m, step, horizon + m), (x, 0), (x + step, 0), [(0, p.line, 0.13), (1, p.line, 0.0)])
    for k, (lx, lean) in enumerate(((0.16, 0.24), (0.86, -0.22))):        # two beams from above
        x = lx * W
        beam = poly([(x - st.px(30), -m), (x + st.px(30), -m), (x + lean * reach + st.px(230), horizon), (x + lean * reach - st.px(130), horizon)])
        cv.fill_linear(beam, (x, -m), (x + lean * reach, horizon), [(0, p.text if not p.light else "#FFFFFF", 0.13), (1, p.text if not p.light else "#FFFFFF", 0.0)])
    if floor:
        ground(cv, st, horizon, at[0], color)


def ground(cv: Canvas, st: Stage, horizon: float, x: float, color: str) -> None:
    """The floor of a room, from `horizon` down, lit under `x`."""
    p, W, H, m = palette(st), st.W, st.H, past(st)
    area = rect(-m, horizon, W + 2 * m, H + m - horizon)
    cv.fill_linear(area, (0, horizon), (0, H), [(0, p.floor_lit, 1), (0.35, mix(p.floor_lit, p.floor, 0.6), 1), (1, p.floor, 1)])
    deep = H + m - horizon
    with saved(cv):
        cv.clip(area)
        for i in range(-9, 10):                            # boards that run to a point far behind the wall
            cv.stroke(poly([(x + i * st.px(120), horizon), (x + i * st.px(560), H + m)], closed=False), p.line, st.px(3), 0.55)
        for k in (0.10, 0.27, 0.54, 0.95):
            cv.stroke(poly([(-m, horizon + k * deep), (W + m, horizon + k * deep)], closed=False), p.line, st.px(3), 0.45)
    cv.fill(rect(-m, horizon - st.px(3), W + 2 * m, st.px(6)), p.line)


def pool(cv: Canvas, st: Stage, cx: float, cy: float, rx: float, color: str, alpha: float = 0.5, flat: float = 0.24) -> None:
    """Light lying on the floor: an ellipse that fades out."""
    if alpha <= 0.004 or not glows(st):
        return
    with saved(cv):
        cv.translate(cx, cy)
        cv.scale(1.0, flat)
        cv.fill_radial(circle(0, 0, rx), (0, 0), rx, [(0, color, 1), (0.45, color, 0.42), (1, color, 0)], alpha)


def contact(cv: Canvas, st: Stage, cx: float, cy: float, rx: float, alpha: float = 0.5, flat: float = 0.2) -> None:
    """The soft shadow a thing leaves where it stands (dotted in a printed theme)."""
    p, h = palette(st), st.theme["halftone"]
    if float(h.get("shadow_offset", 0)) > 0:
        cv.halftone(oval(cx, cy, rx, rx * flat), st.theme["colors"]["shadow"], st.px(h["cell"]), h["angle"], st.px(float(h["radius"]) + 0.6), alpha)
        return
    with saved(cv):
        cv.translate(cx, cy)
        cv.scale(1.0, flat)
        cv.fill_radial(circle(0, 0, rx), (0, 0), rx, [(0, p.shadow, 1), (0.55, p.shadow, 0.6), (1, p.shadow, 0)], alpha)


def dust(cv: Canvas, st: Stage, x0: float, x1: float, y: float, since: float, color: str, power: float = 1.0) -> None:
    """What flies up along a floor line when something heavy lands on it, `since` seconds ago."""
    if not 0 <= since < 0.75:
        return
    p = since / 0.75
    for i in range(14):
        a, b, d = (motion.noise(i * k + 3.1) for k in (7.7, 3.3, 5.9))
        side = -1 if i % 2 else 1
        x = (x0 if side < 0 else x1) - side * a * 0.24 * (x1 - x0) + side * st.px(150 + 190 * b) * motion.ease_out(p) * power
        lift = st.px(50 + 120 * d) * power * math.sin(math.pi * min(p * 1.15, 1.0))
        r = st.px(7 + 15 * b) * (1 - p) * power
        if r > 0.5:
            cv.fill(circle(x, y - lift, r), color if i % 3 else palette(st).text, 0.75 * (1 - p))


# ── solids with a flat front ─────────────────────────────────────────────────
@dataclass(frozen=True)
class Lift:
    """Where the back of a solid is on the screen, from its front: `x` to the right, `y` up."""

    x: float
    y: float


def lift(st: Stage, depth: float) -> Lift:
    return Lift(depth * 0.62, depth * 0.44)


def _edge(cv: Canvas, st: Stage, path: Path) -> None:
    line = line_width(st)
    if line > 0:
        cv.stroke(path, palette(st).ink, line)


def block(cv: Canvas, st: Stage, x: float, y: float, w: float, h: float, depth: float, color: str, ink_name: str | None = None,
          shake: float = 0.0, lit: float = 1.0, cap: str | None = None) -> None:
    """A solid whose front is the rectangle (x, y, w, h), exactly. `cap`: the color of its top (default: its own, lit)."""
    if w <= 0 or h <= 0:
        return
    d = lift(st, depth)
    dark = st.theme["colors"]["bg"] if not palette(st).light else st.theme["colors"]["paper"]
    top = poly([(x, y), (x + d.x, y - d.y), (x + w + d.x, y - d.y), (x + w, y)])
    side = poly([(x + w, y), (x + w + d.x, y - d.y), (x + w + d.x, y + h - d.y), (x + w, y + h)])
    front = rect(x, y, w, h)
    rx, ry = kit.registration(st, ink_name, shake)
    line = line_width(st)
    if line > 0:
        cv.stroke(poly([(x, y), (x + d.x, y - d.y), (x + w + d.x, y - d.y), (x + w + d.x, y + h - d.y), (x + w, y + h), (x, y + h)]),
                  palette(st).ink, 2 * line)
    cv.fill_linear(side, (x + w, y - d.y), (x + w, y + h), [(0, mix(color, dark, 0.42), 1), (1, mix(color, dark, 0.66), 1)])
    cv.fill(top, cap or mix(color, "#FFFFFF", 0.42))
    cv.fill_linear(front.moved(rx, ry) if rx or ry else front, (x, y), (x + w * 0.25, y + h),
                   [(0, mix(color, "#FFFFFF", 0.16 * lit), 1), (0.45, color, 1), (1, mix(color, dark, 0.26), 1)])
    if float(st.theme["halftone"].get("shadow_offset", 0)) > 0:
        kit.shade(cv, st, side, 0.5)
    thin = min(st.px(5), 0.2 * w, 0.2 * h)
    cv.fill(rect(x, y, w, thin), "#FFFFFF", 0.5 * lit)                      # the two edges the lamp catches
    cv.fill(rect(x, y, thin, h), "#FFFFFF", 0.26 * lit)
    for path in (top, side, front):
        _edge(cv, st, path)


def slot(cv: Canvas, st: Stage, x: float, y: float, w: float, h: float, depth: float) -> None:
    """The empty place of a block: a faint glass case as large as the whole scale."""
    p, d = palette(st), lift(st, depth)
    glass = "#FFFFFF" if not p.light else st.theme["colors"]["paper"]
    cv.fill(rect(x, y, w, h), glass, 0.055)
    cv.fill(poly([(x + w, y), (x + w + d.x, y - d.y), (x + w + d.x, y + h - d.y), (x + w, y + h)]), glass, 0.03)
    cv.fill(poly([(x, y), (x + d.x, y - d.y), (x + w + d.x, y - d.y), (x + w, y)]), glass, 0.10)
    cv.stroke(rect(x, y, w, h), glass, st.px(2.5), 0.2)


def step(cv: Canvas, st: Stage, y: float, depth: float, lit_at: float, color: str, low: float | None = None) -> None:
    """The step a graphic stands on: a solid across the whole frame, from its front edge `y` down to the floor (`low`;
    by default below everything that is read)."""
    p, m, W, H = palette(st), past(st), st.W, st.H
    d = lift(st, depth)
    low = max(st.safe[3] + 0.022 * H if low is None else low, y + st.px(120))
    if low < H:
        ground(cv, st, low, lit_at, color)
    top = rect(-m, y - d.y, W + 2 * m, d.y)
    face = rect(-m, y, W + 2 * m, min(low, H + m) - y)
    cv.fill(top, mix(p.base, p.floor_lit, 0.55))
    cv.fill_radial(top, (lit_at, y), 0.6 * W, [(0, mix(p.floor_lit, "#FFFFFF", 0.22), 1), (1, p.floor_lit, 0)])
    cv.fill_linear(face, (0, y), (0, low), [(0, mix(p.base, p.floor_lit, 0.35), 1), (0.6, p.base, 1), (1, mix(p.base, p.floor, 0.7), 1)])
    if glows(st):
        cv.fill_radial(face, (lit_at, y), 0.55 * max(W, H), [(0, color, 0.16), (1, color, 0)])
    cv.fill(rect(-m, y, W + 2 * m, st.px(5)), mix(p.floor_lit, "#FFFFFF", 0.42))
    if low < H:                                             # a strip of light where it meets the floor, and its reflection
        cv.fill(rect(-m, low - st.px(16), W + 2 * m, st.px(16)), p.shadow, 0.35)
        cv.fill(rect(-m, low - st.px(10), W + 2 * m, st.px(5)), mix(color, "#FFFFFF", 0.3), 0.85)
        if glows(st):
            shine = rect(-m, low, W + 2 * m, min(st.px(150), H + m - low))
            cv.fill_linear(shine, (0, low), (0, low + st.px(150)), [(0, color, 0.30), (1, color, 0)])
    if line_width(st) > 0:
        for at in (y, y - d.y, *((low,) if low < H else ())):
            cv.stroke(poly([(-m, at), (W + m, at)], closed=False), p.ink, line_width(st))


# ── things: illustrations with a thickness ───────────────────────────────────
def standee(cv: Canvas, st: Stage, name: str, x: float, foot: float, size: float, color: str, t: float = 0.0, active: float = 0.0,
            depth: float | None = None, squash: float = 0.0, turn: float = 0.0, shadow: float = 0.5) -> None:
    """An illustration as a thick solid standing on (x, foot): its side goes the way of every other solid. `squash`: how
    much it is pressed down (negative: stretched), as when it lands; `turn`: degrees it leans."""
    if size <= 1:
        return
    k = size / 100
    depth = size * 0.17 if depth is None else depth
    d = lift(st, depth)
    if shadow > 0:
        contact(cv, st, x + d.x * 0.5, foot - d.y * 0.3, size * 0.5, shadow)
    dark = st.theme["colors"]["bg"] if not palette(st).light else st.theme["colors"]["paper"]
    cast = icons._Cast(cv)
    icons.ICONS[name](icons._CastPen(cast, st, k, color, t, active))
    low = _foot(name, st, k)
    with saved(cv):
        cv.translate(x, foot)
        if turn:
            cv.rotate(turn)
        cv.scale(1 + 0.5 * squash, 1 - squash)
        with saved(cv):
            cv.translate(0, -low * k)
            cv.scale(k)
            steps = min(max(math.ceil(math.hypot(d.x, d.y) / st.px(3.2)), 1), 9)
            parts = [part for alpha, group in cast.groups.items() if alpha > 0.5 for part in group]
            for i in range(steps, 0, -1):
                f = i / steps
                tint = mix(color, dark, 0.44 + 0.24 * f)
                with saved(cv):
                    cv.translate(d.x * f / k, -d.y * f / k)
                    for path, width, filled in parts:
                        if filled:
                            cv.fill(path, tint)
                        if width:
                            cv.stroke(path, tint, width)
            with saved(cv):                                # a thin lit rim on the side of the lamp
                cv.translate(-0.9, -0.7)
                for path, width, filled in parts:
                    if width and filled:
                        cv.stroke(path, mix(color, "#FFFFFF", 0.62), width)
        with saved(cv):                                    # (without the theme's icon_depth: it already has a side)
            cv.translate(0, -low * k)
            cv.scale(k)
            icons.ICONS[name](icons.Pen(cv, st, k, color, t, active))


_FEET: dict = {}


def _foot(name: str, st: Stage, k: float) -> float:
    """How far below the middle of its 100-box an illustration ends."""
    key = (name, icons.ICONS[name], round(k * 20), st.theme["stroke"]["outline"], st.theme["stroke"]["halo"])
    if key not in _FEET:
        from .probe import ProbeCanvas

        cast = icons._Cast(ProbeCanvas(100, 100, st.measure))
        icons.ICONS[name](icons._CastPen(cast, st, k, "#808080", 0.0, 0.0))
        lows = [b[3] + w / 2 for group in cast.groups.values() for path, w, _ in group if (b := path.bounds())]
        if len(_FEET) > 400:
            _FEET.clear()
        _FEET[key] = max(lows, default=46.0)
    return _FEET[key]


def crate(cv: Canvas, st: Stage, x: float, foot: float, size: float, color: str, t: float = 0.0, squash: float = 0.0, active: float = 0.0) -> None:
    """A thing without an illustration: a solid box with a lit screen (its name goes on its label)."""
    w, h, depth = size * 0.8, size * 0.62 * (1 - squash), size * 0.26
    contact(cv, st, x + depth * 0.3, foot, size * 0.56, 0.5)
    block(cv, st, x - w / 2, foot - h, w, h, depth, color)
    p = palette(st)
    face = round_rect(x - w * 0.37, foot - h * 0.86, w * 0.74, h * 0.6, st.px(8))
    cv.fill(face, mix(p.ink if not p.light else p.text, color, 0.12))
    for i, long in enumerate((0.8, 0.55, 0.68)):
        lit = 0.5 + 0.5 * (motion.wave(t, i * 0.3) if alive(st) else 1)
        cv.fill(rect(x - w * 0.31, foot - h * (0.76 - 0.17 * i), w * 0.62 * long, h * 0.07), mix(color, "#FFFFFF", 0.3), min(0.35 + 0.5 * lit + active, 1.0))


# ── heavy letters ────────────────────────────────────────────────────────────
def extruded(cv: Canvas, st: Stage, text: str, x: float, base: float, font: str, size: float, color: str, depth: float,
             ink_name: str | None = None, shake: float = 0.0) -> None:
    """A line of text cut out of something thick: (x, base) is the left end of its baseline."""
    d = lift(st, depth)
    dark = st.theme["colors"]["bg"] if not palette(st).light else st.theme["colors"]["paper"]
    path = cv.text_path(text, x, base, font, size)
    steps = min(max(math.ceil(math.hypot(d.x, d.y) / st.px(3.4)), 1), 22)
    line = line_width(st)
    if line > 0:
        for i in (steps, steps // 2, 0):
            cv.stroke(path.moved(d.x * i / steps, -d.y * i / steps), palette(st).ink, 2 * line)
    for i in range(steps, 0, -1):
        f = i / steps
        cv.fill(path.moved(d.x * f, -d.y * f), mix(color, dark, round(0.42 + 0.26 * f, 2)))
    rx, ry = kit.registration(st, ink_name, shake)
    cv.fill(path.moved(-st.px(2.5), -st.px(2.5)), mix(color, "#FFFFFF", 0.6))                      # the edge the lamp catches
    cv.fill_linear(path.moved(rx, ry) if rx or ry else path, (0, base - size * 0.74), (0, base),
                   [(0, mix(color, "#FFFFFF", 0.22), 1), (0.5, color, 1), (1, mix(color, dark, 0.2), 1)])


# ── the marker ───────────────────────────────────────────────────────────────
def runner(cv: Canvas, st: Stage, x: float, y: float, t: float, scale: float, color: str) -> None:
    """The theme's marker with its light around it. The engine's own dot becomes a ball; a pack's one is drawn as it is."""
    r = st.px(15) * scale
    if glows(st):
        cv.fill_radial(circle(x, y, r * 3.4), (x, y), r * 3.4, [(0, color, 0.55), (0.4, color, 0.22), (1, color, 0)])
    if ELEMENTS["marker"] is not kit.marker:
        kit.draw_element("marker", cv, st, x, y, t, scale=scale)
        return
    p = palette(st)
    cv.fill(circle(x, y, r + st.px(5)), p.ink if not p.light else p.text)
    ball = p.text if not p.light else "#FFFFFF"
    cv.fill_radial(circle(x, y, r), (x - 0.35 * r, y - 0.4 * r), 1.7 * r, [(0, "#FFFFFF", 1), (0.45, ball, 1), (1, mix(ball, color, 0.75), 1)])
