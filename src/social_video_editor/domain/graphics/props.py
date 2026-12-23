"""What the graphics that show an object share (code, screen, list, product_card, headline, title): the room they
happen in, solids with a flat front, illustrations with a thickness, thick letters and texts that always fit.

What has words on it is drawn as an oblique solid: its front is flat to the camera, so the words are read
straight, and its side goes up and to the right. The light comes from the upper left. Everything is made of the
colors, fonts and strokes of the theme: an ink outline, dotted shadows and wobbling strokes when it has them.

The room is the element "studio": a pack that registers its own moves all of these graphics to it at once.
The theme's `decor.style` chooses the look: "solid" (default) or "flat", the drawings made before this one.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from . import icons, kit, motion
from .canvas import Canvas, saved
from .colors import mix, to_oklab
from .icons import draw_icon
from .paths import Path, Point, circle, oval, poly, rect, round_rect
from .scene import BEAMS, TEMPLATES, Scene, Stage, element
from .space import _hull
from .theme import ink, is_light

LAP = motion.LOOP_TICKS / motion.ON_TWOS_FPS          # seconds of the ambient loop
BLEED = 70                                            # px a place goes on past the frame
RISE, SIDE = 0.55, 0.62                               # where the back of a solid is: share of its depth up, and to the right
MIN_TEXT = 24.0                                       # px at 1080: a text is cut before it gets smaller than this


def solid(name: str, flat: type[Scene]):
    """Registers a template with volume over its flat drawing (Scene.flat): the one of decor.style: flat, and the one
    that is drawn when what is asked does not fit in the place of this one."""
    def register(cls: type[Scene]) -> type[Scene]:
        cls.name, cls.flat = name, flat
        TEMPLATES[name] = cls
        return cls
    return register


# ── time ─────────────────────────────────────────────────────────────────────
def alive(st: Stage) -> bool:
    return bool(st.theme["motion"].get("ambient", True))


def sway(st: Stage, t: float, offset: float = 0.0, cycles: int = 1) -> float:
    """-1…1, smooth at any frame rate and back where it was with each ambient loop (0 when nothing moves)."""
    return math.sin(2 * math.pi * (cycles * t / LAP + offset)) if alive(st) else 0.0


def spring(t: float, start: float, dur: float = 0.55, over: float = 1.0) -> float:
    """0 → 1 from `start`: past it, a little back and still at `start + dur` (what lands with weight)."""
    p = (t - start) / dur if dur > 0 else 1.0
    if p <= 0 or p >= 1:
        return 0.0 if p <= 0 else 1.0
    return 1 - math.exp(-6.2 * p) * math.cos(over * 2.6 * math.pi * p) * (1 - p * p)


def ring(t: float, at: float, dur: float = 0.6, cycles: float = 2.0) -> float:
    """1 … 0 with swings under 0: what is left of a knock given at `at`."""
    p = (t - at) / dur
    return 0.0 if p < 0 or p >= 1 else math.exp(-3.4 * p) * math.cos(cycles * 2 * math.pi * p) * (1 - p)


def spread(n: int, first: float, last: float, most: float = 9.0) -> list[float]:
    """n instants from `first` on, `most` seconds apart at most, none after `last`."""
    if n <= 1:
        return [first] * n
    step = min(max(last - first, 0.0) / (n - 1), most)
    return [first + i * step for i in range(n)]


# ── colors ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Tone:
    """The colors of a room and its things, worked out from the theme."""

    light: bool
    wall: str                 # away from the lamp…
    wall_lit: str             # …and under it
    desk: str
    desk_lit: str
    seam: str                 # joints, panels, edges in the shade
    text: str                 # written on the wall
    quiet: str                # …less important: still readable
    ink: str
    shadow: str
    screen: str               # a screen that shows dark
    on_screen: str            # words on it
    metal: str                # the body of a device, lit


_TONES: dict = {}


def tone(st: Stage) -> Tone:
    c = st.theme["colors"]
    key = tuple(sorted((k, str(v)) for k, v in c.items()))
    if key not in _TONES:
        bg, paper, cool, warm, device = c["bg"], c["paper"], c["ghost_a"], c["metal"], c["device"]
        screen = mix(device, "#05060A", 0.55) if lightness(device) < 0.6 else device
        words = max((paper, c["ink"], "#F4F4F0"), key=lambda x: contrast(x, screen))
        if is_light(st.theme):
            out = Tone(True, mix(bg, cool, 0.20), mix(bg, "#FFFFFF", 0.55), mix(mix(bg, warm, 0.42), paper, 0.12), mix(mix(bg, warm, 0.22), "#FFFFFF", 0.3),
                       mix(bg, paper, 0.30), paper, mix(c["muted"], paper, 0.45), c["ink"], mix(paper, cool, 0.2), screen, words,
                       mix("#C9CDD8", bg, 0.25))
        else:
            warm = mix(warm, "#C06A32", 0.45)
            wood = mix(bg, warm, 0.42)
            out = Tone(False, mix(bg, cool, 0.15), mix(bg, cool, 0.52), mix(wood, cool, 0.10), mix(mix(bg, warm, 0.74), cool, 0.05),
                       mix(bg, "#000000", 0.45), paper, mix(c["muted"], paper, 0.5), c["ink"], "#000000", screen, words,
                       mix(device, paper, 0.44))
        if len(_TONES) > 40:
            _TONES.clear()
        _TONES[key] = out
    return _TONES[key]


def lightness(color: str) -> float:
    return to_oklab(color)[0]


def luminance(color: str) -> float:
    def linear(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(int(color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """1 (the same) … 21 (black and white), as WCAG counts it."""
    x, y = sorted((luminance(a), luminance(b)))
    return (y + 0.05) / (x + 0.05)


def on(st: Stage, color: str) -> str:
    """The theme's ink or paper: whichever is read better on a color."""
    c = st.theme["colors"]
    return max((c["ink"], c["paper"]), key=lambda x: contrast(x, color))


def legible(color: str, over: str, words: str, least: float = 3.2) -> str:
    """A color for words over another: moved towards `words` (the sure one) until it is read."""
    for p in (0.0, 0.2, 0.35, 0.5, 0.65, 0.8):
        if contrast(out := mix(color, words, p), over) >= least:
            return out
    return words


def many(st: Stage, first: str | None = None) -> list[str]:
    """Colors for things of equal weight, the color of the graphic before the others."""
    c = st.theme["colors"]
    out = [first or ink(st.theme, None)[0]]
    for x in (c["ghost_a"], c["ghost_b"], c["metal"], c["alert"], *st.theme["inks"].values()):
        if all(math.dist(to_oklab(x)[:3], to_oklab(y)[:3]) > 0.12 for y in out):
            out.append(x)
    return out


# ── the look of a stroke ─────────────────────────────────────────────────────
def line(st: Stage) -> float:
    return st.px(float(st.theme["stroke"]["outline"]))


def printed(st: Stage) -> bool:
    """Whether shadows are dotted (a printed theme) instead of soft."""
    return float(st.theme["halftone"].get("shadow_offset", 0)) > 0


def glows(st: Stage) -> bool:
    return bool(st.theme["decor"].get("glow", True))


def inked(cv: Canvas, st: Stage, path: Path, share: float = 1.0) -> None:
    if line(st) > 0:
        cv.stroke(path, st.theme["colors"]["ink"], line(st) * share)


def dots(cv: Canvas, st: Stage, path: Path, alpha: float = 0.8, more: float = 0.6) -> None:
    h = st.theme["halftone"]
    cv.halftone(path, st.theme["colors"]["shadow"], st.px(h["cell"]), h["angle"], st.px(float(h["radius"]) + more), alpha)


def lit(cv: Canvas, st: Stage, x: float, y: float, r: float, color: str, alpha: float, flat: float = 1.0) -> None:
    """Light of a color falling on what is there (`flat` < 1: lying on the desk). On a light stage it tints."""
    if alpha <= 0.004 or r <= 1 or not glows(st):
        return
    with saved(cv):
        cv.translate(x, y)
        cv.scale(1.0, flat)
        cv.fill_radial(circle(0, 0, r), (0, 0), r, [(0, color, 1), (0.35, color, 0.55), (0.7, color, 0.14), (1, color, 0)], alpha)


def contact(cv: Canvas, st: Stage, x: float, y: float, rx: float, alpha: float = 0.5, flat: float = 0.16) -> None:
    """The shadow a thing leaves where it stands."""
    if alpha <= 0.01 or rx <= 1:
        return
    if printed(st):
        return dots(cv, st, oval(x, y, rx, rx * flat), min(alpha * 1.6, 1.0))
    with saved(cv):
        cv.translate(x, y)
        cv.scale(1.0, flat)
        s = tone(st).shadow
        cv.fill_radial(circle(0, 0, rx), (0, 0), rx, [(0, s, 1), (0.5, s, 0.7), (1, s, 0)], alpha)


# ── the room ─────────────────────────────────────────────────────────────────
@element("studio")
def studio(cv: Canvas, st: Stage, x: float, y: float, t: float = 0.0, color: str | None = None, kind: str = "desk",
           shelf: float | None = None, **_) -> None:
    """Where an object is shown: a wall lit around (x, y·0.6), and from `y` down what it stands on. kind: "desk" (a
    wooden table), "stage" (a smooth floor under a string of lamps), "curtain" (a dark curtain and one spotlight),
    "rays" (a smooth floor and beams of light on the wall) or "table" (a table seen from above, no wall: (x, y) is the
    middle of its light). shelf: the height of a shelf with things on it, out of focus. Nothing here may move: it is
    drawn once."""
    p, W, H, b = tone(st), st.W, st.H, st.px(BLEED)
    color = color or ink(st.theme, None)[0]
    if kind == "table":
        return _table(cv, st, x, y, color)
    far = max(W, H)
    wall = rect(-b, -b, W + 2 * b, y + b)
    cv.fill(wall, p.wall)
    cv.fill_radial(wall, (x, y * 0.62), 0.78 * far, [(0, p.wall_lit, 1), (0.4, p.wall_lit, 0.62), (1, p.wall_lit, 0)])
    if kind == "curtain":
        _curtain(cv, st, x, y, color)
        return _top(cv, st, x, y, color, kind)
    if glows(st):
        cv.fill_radial(wall, (x, y * 0.62), 0.46 * far, [(0, color, 0.24 if not p.light else 0.15), (1, color, 0)])
    # panels: something for the eye to measure the wall with
    step = st.px(190)
    n = math.ceil((W + 2 * b) / step)
    for i in range(n + 1):
        px = -b + i * step
        cv.fill_linear(rect(px, -b, step, y + b), (px, 0), (px + step, 0),
                       [(0, "#FFFFFF", 0.055 if not p.light else 0.3), (0.12, "#FFFFFF", 0.0), (0.9, p.seam, 0.0), (1, p.seam, 0.42 if not p.light else 0.14)])
    # light that comes in through a window out of the picture
    beam = "#FFFFFF" if p.light else mix(st.theme["colors"]["ghost_a"], "#FFFFFF", 0.55)
    if kind == "rays":
        _rays(cv, st, x, y, color)
    with saved(cv):
        cv.clip(wall)
        for k in range(0 if kind == "rays" else 3):
            bx = W * 0.06 + k * st.px(210)
            lean = 0.42 * y
            pane = poly([(bx + lean, y * 0.10), (bx + lean + st.px(170), y * 0.10), (bx + st.px(170), y * 0.74), (bx, y * 0.74)])
            cv.fill_linear(pane, (0, y * 0.1), (0, y * 0.74), [(0, beam, 0.13), (1, beam, 0.03)])
    if shelf is not None:
        _shelf(cv, st, shelf, color)
    if kind == "stage":
        _lamps(cv, st, color)
    if printed(st):
        cell = st.px(st.theme["halftone"]["cell"] * 1.3)
        cv.halftone(rect(-b, -b, W + 2 * b, y * 0.22 + b), p.shadow, cell, 45, st.px(2.6), 0.3)
    _top(cv, st, x, y, color, kind)


def _rays(cv: Canvas, st: Stage, x: float, y: float, color: str) -> None:
    """Beams that open from the horizon, of the two colors of the stage."""
    second, dim = st.theme["colors"]["ghost_a"], 0.6 if is_light(st.theme) else 1.0
    reach, n, b = 1.2 * math.hypot(st.W, st.H), 26, st.px(BLEED)
    with saved(cv):
        cv.clip(rect(-b, -b, st.W + 2 * b, y + b))
        for i in range(0, n, 2):
            a, z = (math.pi * (1 + k / n) for k in (i + 0.1, i + 1.05))
            beam = poly([(x, y), (x + reach * math.cos(a), y + reach * math.sin(a)), (x + reach * math.cos(z), y + reach * math.sin(z))])
            if glows(st):
                cv.fill_radial(beam, (x, y), 0.8 * reach, [(0, color, 0.26 * dim), (0.45, second, 0.24 * dim), (1, second, 0.03)])
            else:
                cv.fill(beam, mix(color, second, 0.6), 0.10 * dim)


def _curtain(cv: Canvas, st: Stage, x: float, y: float, color: str) -> None:
    """A heavy curtain in the dark and the round light of one lamp on it."""
    p, c, W, b = tone(st), st.theme["colors"], st.W, st.px(BLEED)
    wall = rect(-b, -b, W + 2 * b, y + b)
    cloth = mix(mix(c["bg"], c["ghost_b"], 0.40), p.shadow, 0.22) if not p.light else mix(c["bg"], c["ghost_b"], 0.20)
    cv.fill(wall, cloth)
    fold, at, i = st.px(112), -b, 0
    while at < W + b:                                             # folds, each of its own width
        w = fold * (0.75 + 0.6 * motion.noise(i * 3.7))
        cv.fill_linear(rect(at, -b, w, y + b), (at, 0), (at + w, 0),
                       [(0, p.shadow, 0.55 if not p.light else 0.20), (0.32, "#FFFFFF", 0.09 if not p.light else 0.5), (0.55, "#FFFFFF", 0.02),
                        (1, p.shadow, 0.60 if not p.light else 0.22)])
        at, i = at + w, i + 1
    far = max(W, st.H)
    cv.fill_radial(wall, (x, 0.60 * y), 0.42 * far, [(0, mix(color, "#FFFFFF", 0.6), 0.34 if not p.light else 0.75), (0.5, mix(color, "#FFFFFF", 0.35), 0.16 if not p.light else 0.35), (1, color, 0)])
    cv.fill_linear(wall, (0, 0), (0, y), [(0, p.shadow, 0.55 if not p.light else 0.10), (0.4, p.shadow, 0.0), (1, p.shadow, 0.0)])
    if printed(st):
        cv.halftone(rect(-b, -b, W + 2 * b, y * 0.22 + b), p.shadow, st.px(st.theme["halftone"]["cell"] * 1.3), 45, st.px(2.6), 0.3)


def _table(cv: Canvas, st: Stage, x: float, y: float, color: str) -> None:
    """A wooden table from above, a warm light on it and the window's."""
    p, W, H, b = tone(st), st.W, st.H, st.px(BLEED)
    whole = rect(-b, -b, W + 2 * b, H + 2 * b)
    cv.fill(whole, p.desk)
    step = st.px(210)
    for i in range(math.ceil((W + 2 * b) / step)):
        px = -b + i * step
        board = rect(px, -b, step, H + 2 * b)
        cv.fill(board, "#FFFFFF" if motion.noise(i * 3.3) > 0.5 else p.shadow, 0.05 * motion.noise(i * 1.3))
        cv.fill_linear(board, (px, 0), (px + step, 0), [(0, "#FFFFFF", 0.10), (0.05, "#FFFFFF", 0.0), (0.93, p.shadow, 0.0), (1, p.shadow, 0.5 if not p.light else 0.2)])
        for k in range(7):                                        # its grain
            gx, gy = px + step * (0.12 + 0.76 * motion.noise(i * 5 + k)), H * motion.noise(i * 2.7 + k * 1.9)
            long = st.px(160 + 380 * motion.noise(i + k * 3.1))
            cv.stroke(poly([(gx, gy), (gx + st.px(7), gy + long * 0.5), (gx, gy + long)], closed=False), p.seam, st.px(2.6), 0.32)
    cv.fill_radial(whole, (x, y), 0.68 * max(W, H), [(0, p.desk_lit, 0.95), (0.45, p.desk_lit, 0.45), (1, p.shadow, 0.35 if not p.light else 0.08)])
    beam = "#FFFFFF" if p.light else mix(st.theme["colors"]["metal"], "#FFFFFF", 0.5)
    for k in range(4):
        bx = W * 0.02 + k * st.px(250)
        cv.fill(poly([(bx + 0.5 * H, -b), (bx + 0.5 * H + st.px(200), -b), (bx + st.px(200), H + b), (bx, H + b)]), beam, 0.055)
    if glows(st):
        lit(cv, st, x, y, 0.5 * max(W, H), color, 0.10)
    if printed(st):
        cv.halftone(rect(-b, H * 0.8, W + 2 * b, H * 0.2 + b), p.shadow, st.px(st.theme["halftone"]["cell"] * 1.3), 45, st.px(2.6), 0.35)


def _lamps(cv: Canvas, st: Stage, color: str) -> None:
    """A string of small lamps across the top, far behind and out of focus."""
    c, W = st.theme["colors"], st.W
    n = 7 if st.vertical else 12
    top = st.safe[1] * 0.42
    pts = [(W * (i - 0.3) / (n - 0.6), top + st.px(26) * math.sin(math.pi * ((i * 0.5) % 1.0)) + st.px(12) * motion.noise(i * 3.7)) for i in range(n + 1)]
    cv.stroke(poly(pts, closed=False), tone(st).seam, st.px(3), 0.7)
    for i, (px, py) in enumerate(pts):
        col = (mix(c["metal"], "#FFFFFF", 0.35), color, mix(c["ghost_a"], "#FFFFFF", 0.4))[i % 3]
        r = st.px(13 + 9 * motion.noise(i * 1.9))
        lit(cv, st, px, py + r, r * 3.6, col, 0.34 if not is_light(st.theme) else 0.2)
        cv.fill(circle(px, py + r, r), mix(col, "#FFFFFF", 0.2), 0.55)


def _shelf(cv: Canvas, st: Stage, y: float, color: str) -> None:
    p, c, b = tone(st), st.theme["colors"], st.px(BLEED)
    k = 1.0 if st.vertical else 0.8                                # smaller things in a wide frame: the wall over them is for words
    W = st.W / k
    y /= k
    cv.save()
    cv.scale(k)
    calm = [mix(x, p.wall_lit, 0.62 if not p.light else 0.5) for x in many(st, color)]
    cv.save()
    cv.clip(rect(-b, y - st.px(300), W + 2 * b, st.px(360)))
    cv.push_blur(st.px(3.5))
    px, i = -b * 0.5, 0
    while px < W + b:
        kind = int(motion.noise(i * 7.3 + 2) * 5)
        if kind in (0, 1, 3):                                     # books
            for j in range(3 + int(3 * motion.noise(i * 2.2))):
                w, h = st.px(24 + 20 * motion.noise(i * 5.1 + j)), st.px(130 + 80 * motion.noise(i * 3.3 + j * 1.7))
                book = rect(px, y - h, w, h)
                cv.fill(book, calm[(i + j) % len(calm)])
                cv.fill(rect(px, y - h, w * 0.24, h), "#FFFFFF", 0.13)
                cv.fill(rect(px, y - h * 0.8, w, st.px(9)), p.seam, 0.35)
                px += w + st.px(3)
            px += st.px(46)
        elif kind == 2:                                          # a plant
            pot = poly([(px, y - st.px(62)), (px + st.px(90), y - st.px(62)), (px + st.px(76), y), (px + st.px(14), y)])
            for j in range(9):
                a = math.radians(-160 + 140 * j / 8)
                tip = (px + st.px(45) + st.px(105) * math.cos(a), y - st.px(60) + st.px(120) * math.sin(a))
                mid = (px + st.px(45) + st.px(60) * math.cos(a - 0.35), y - st.px(60) + st.px(66) * math.sin(a - 0.35))
                cv.fill(poly([(px + st.px(38), y - st.px(58)), mid, tip, (px + st.px(54), y - st.px(58))]), mix("#2E9E6B", p.wall, 0.35 + 0.05 * (j % 3)))
            cv.fill(pot, mix(c["metal"], p.wall, 0.4))
            px += st.px(150)
        else:                                                      # a box with a light, a speaker
            w = st.px(150)
            cv.fill(round_rect(px, y - st.px(112), w, st.px(112), st.px(12)), mix(c["device"], p.wall_lit, 0.35))
            cv.fill(circle(px + w * 0.36, y - st.px(56), st.px(34)), p.seam, 0.6)
            cv.fill(circle(px + w * 0.78, y - st.px(56), st.px(8)), color, 0.9)
            px += w + st.px(50)
        i += 1
    board = rect(-b, y, W + 2 * b, st.px(20))
    cv.fill(board, mix(p.desk_lit, p.wall, 0.3))
    cv.fill(rect(-b, y, W + 2 * b, st.px(5)), "#FFFFFF", 0.2)
    cv.fill_linear(rect(-b, y + st.px(20), W + 2 * b, st.px(34)), (0, y + st.px(20)), (0, y + st.px(54)), [(0, p.shadow, 0.4), (1, p.shadow, 0)])
    cv.restore()
    cv.restore()
    cv.restore()


def _top(cv: Canvas, st: Stage, x: float, y: float, color: str, kind: str) -> None:
    p, W, H, b = tone(st), st.W, st.H, st.px(BLEED)
    area, deep = rect(-b, y, W + 2 * b, H - y + b), H - y + b
    wood = kind == "desk"
    base, near = (p.desk, p.desk_lit) if wood else (mix(p.wall, p.wall_lit, 0.25), mix(p.wall_lit, color, 0.12))
    if kind == "curtain" and not p.light:                          # the hall is dark but for the light of the lamp
        plum = mix(p.wall, st.theme["colors"]["ghost_b"], 0.20)
        base, near = mix(plum, p.shadow, 0.35), mix(mix(plum, p.wall_lit, 0.45), color, 0.10)
    cv.fill_linear(rect(-b, y - st.px(90), W + 2 * b, st.px(90)), (0, y - st.px(90)), (0, y), [(0, p.shadow, 0), (1, p.shadow, 0.42 if not p.light else 0.14)])
    cv.fill_linear(area, (0, y), (0, H), [(0, mix(near, base, 0.35), 1), (0.45, base, 1), (1, mix(base, p.shadow, 0.42 if not p.light else 0.1), 1)])
    cv.fill_radial(area, (x, y + 0.24 * deep), 0.62 * max(W, H), [(0, near, 0.85), (1, near, 0)])
    with saved(cv):
        cv.clip(area)
        if wood:                                                    # boards that run away from the viewer, with their grain
            for i in range(-9, 10):
                top, low = x + i * st.px(118), x + i * st.px(330)
                nxt_t, nxt_l = top + st.px(118), low + st.px(330)
                if motion.noise(i * 4.1) > 0.45:
                    cv.fill(poly([(top, y), (nxt_t, y), (nxt_l, H + b), (low, H + b)]), "#FFFFFF" if i % 2 else p.shadow, 0.035)
                cv.stroke(poly([(top, y), (low, H + b)], closed=False), p.seam, st.px(4), 0.6)
                for k in (0.24, 0.45, 0.74):
                    s = k + 0.1 * (motion.noise(i * 2.7 + k) - 0.5)
                    a = 0.1 + 0.5 * motion.noise(i + k)
                    ax, bx = top + (nxt_t - top) * s, low + (nxt_l - low) * s
                    cv.stroke(poly([(ax + (bx - ax) * a, y + deep * a), (ax + (bx - ax) * (a + 0.3), y + deep * (a + 0.3))], closed=False),
                              p.seam, st.px(2.4), 0.36)
        else:                                                       # a polished floor: rings of light around the spot
            for k in (3, 2, 1):
                cv.stroke(oval(x, y + 0.42 * deep, st.px(330) * k, st.px(92) * k), mix(near, "#FFFFFF", 0.3), st.px(3), 0.30 / k)
            for i in range(-12, 13):
                cv.stroke(poly([(x + i * st.px(95), y), (x + i * st.px(420), H + b)], closed=False), p.seam, st.px(2.5), 0.24)
    cv.fill(rect(-b, y - st.px(2), W + 2 * b, st.px(5)), mix(near, "#FFFFFF", 0.35), 0.8)
    if glows(st):
        lit(cv, st, x, y + 0.3 * deep, 0.5 * max(W, H), color, 0.06, 0.4)
    inked(cv, st, poly([(-b, y), (W + b, y)], closed=False))


class Placed(Scene):
    """A graphic about an object in the element "studio". layout() sets `horizon` (where the desk starts), `lamp_x`
    and `kind`."""

    scales = (1.0,)              # they size themselves
    still_place = True
    kind = "desk"
    shelf: float | None = None
    color = ""
    horizon = 0.0
    lamp_x: float | None = None

    def scenery(self, cv: Canvas, t: float) -> None:
        x = self.st.center[0] if self.lamp_x is None else self.lamp_x
        kit.draw_element("studio", cv, self.st, x, self.horizon, 0.0, color=self.color or None, kind=self.kind, shelf=self.shelf)

    def horizon_line(self) -> float | None:
        return self.horizon if self.horizon > 0 and self.kind != "table" else None

    @property
    def through(self) -> float:
        """The beams go on over footage, faint."""
        return BEAMS if self.kind == "rays" else 0.0

    def on_stage(self) -> bool:
        return True                                                 # with the lights and particles of the theme


# ── words that fit ───────────────────────────────────────────────────────────
def fitted(st: Stage, text: str, font: str, size: float, width: float, rows: int = 2, least: float | None = None) -> tuple[list[str], float]:
    """(lines, size) of a text at the largest size, `size` at most, at which it takes `rows` lines of `width` pixels.
    "|" forces the breaks. One that does not fit at the `least` size (default MIN_TEXT) is cut with an ellipsis."""
    text = " ".join(str(text).split())
    if not text:
        return [], size
    least = min(least if least is not None else st.px(MIN_TEXT), size)
    forced = [r.strip() for r in text.split("|") if r.strip()]
    if len(forced) > 1:
        wide = max(st.measure(r, font, 100) for r in forced)
        size = min(size, 100 * width / wide) if wide else size
        if size >= least or len(forced) > rows:
            return forced, size
        text = " ".join(forced)
    while True:
        out = kit.balanced(st, text, font, size, width)
        if len(out) <= rows and all(st.measure(r, font, size) <= width for r in out):
            return out, size
        if size <= least + 0.01:
            break
        size = max(size * 0.94, least)
    out = kit.wrap(st, text, font, size, width)
    if len(out) > rows:
        out = out[:rows]
        out[-1] += "…"
    return [shortened(st, r, font, size, width) for r in out], size


def whole(st: Stage, text: str, font: str, size: float, width: float, rows: int = 2, high: float = math.inf) -> tuple[list[str], float]:
    """(lines, size) of a text that may not be cut (a value, where something is from): a little smaller, then in `rows`
    lines (`high` pixels at most), then as small as it takes."""
    text = " ".join(str(text).replace("|", " ").split())
    wide = st.measure(text, font, size)
    if wide <= width or rows < 2 or " " not in text or wide * 0.87 <= width:
        return [text] if text else [], size * min(width / wide, 1.0) if wide else size
    while True:
        out = kit.balanced(st, text, font, size, width)
        if len(out) <= rows and 1.12 * size * len(out) <= high and all(st.measure(r, font, size) <= width for r in out):
            return out, size
        size *= 0.95


def credit(cv: Canvas, st: Stage, lines: Sequence[str], size: float, x: float, y: float, anchor: str = "left", alpha: float = 0.85) -> None:
    """Where something is from, on the wall: its last line at baseline y."""
    for i, row in enumerate(reversed(lines)):
        kit.text(cv, st, row, x, y - i * 1.2 * size, "label", size, tone(st).text, anchor, alpha=alpha)


def shortened(st: Stage, row: str, font: str, size: float, width: float) -> str:
    while st.measure(row, font, size) > width and len(row) > 2:
        row = row.rstrip("…")[:-1].rstrip() + "…"
    return row


class Heading:
    """The title of a graphic, in thick letters on the wall, with its underline."""

    def __init__(self, st: Stage, text, size: float, x: float, y: float, width: float, rows: int = 2, anchor: str = "left"):
        self.st, self.x, self.y, self.anchor, self.width = st, x, y, anchor, width
        self.rows, self.size = fitted(st, text, "display", size, width, rows, st.px(36)) if text else ([], size)
        self.h = (len(self.rows) * 1.08 * self.size + st.px(44)) if self.rows else 0.0
        self.bottom = y + self.h

    def draw(self, cv: Canvas, t: float, color: str | None = None) -> None:
        st = self.st
        for k, row in enumerate(self.rows):
            w = st.measure(row, "display", self.size)
            x = self.x - (w / 2 if self.anchor == "center" else 0)
            letters(cv, st, row, x, self.y + (k + 0.8) * 1.08 * self.size, "display", self.size, tone(st).text, self.size * 0.09)
        if self.rows:
            y = self.bottom - st.px(16)
            x0 = self.x - (st.px(120) if self.anchor == "center" else 0)
            kit.thread(cv, st, kit.squiggle(x0, x0 + st.px(240), y, st.px(6)), 0.3 + 0.7 * motion.ease_out(motion.progress(t, 0.0, 0.45)))


def letters(cv: Canvas, st: Stage, text: str, x: float, base: float, font: str, size: float, color: str, depth: float,
            side: str | None = None, ink_name: str | None = None, shake: float = 0.0) -> None:
    """A line of text cut out of something thick: (x, base) is the left end of its baseline, on its front."""
    path = cv.text_path(text, x, base, font, size)
    dark = side or mix(color, tone(st).shadow, 0.62)
    if is_light(st.theme):                                          # dark letters on a light wall: a soft side
        dark = mix(dark, tone(st).wall_lit, 0.55)
    n = min(max(math.ceil(depth / st.px(2.6)), 1), 12)
    edge = max(line(st), 0.0)
    if edge > 0:
        cv.stroke(path.moved(depth * 0.7, depth * 0.8), st.theme["colors"]["ink"], 2 * edge)
        cv.stroke(path, st.theme["colors"]["ink"], 2 * edge)
    else:                                                           # a soft dark rim: read over any light
        cv.stroke(path.moved(depth * 0.9, depth * 1.1), tone(st).shadow if not is_light(st.theme) else dark, size * 0.05, 0.35 if not is_light(st.theme) else 0.22)
    for k in range(n, 0, -1):
        cv.fill(path.moved(depth * 0.7 * k / n, depth * 0.8 * k / n), dark)
    dx, dy = kit.registration(st, ink_name, shake)
    cv.fill(path.moved(dx, dy) if dx or dy else path, color)


# ── solids with a flat front ─────────────────────────────────────────────────
def _corners(x: float, y: float, w: float, h: float, r: float) -> list[Point]:
    r = max(0.0, min(r, w / 2, h / 2))
    if r < 0.5:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    out, n = [], 5 if r < 40 else 16
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        out += [(cx + r * math.cos(math.radians(a0 + 90 * k / n)), cy + r * math.sin(math.radians(a0 + 90 * k / n))) for k in range(n + 1)]
    return out


def slab(cv: Canvas, st: Stage, x: float, y: float, w: float, h: float, depth: float, color: str, radius: float | None = None,
         side: str | None = None, lift: float = 0.0, shadow: float = 0.4, ink_name: str | None = None, shake: float = 0.0,
         shine: float = 1.0) -> Path | None:
    """A thick plate whose front is the rectangle (x, y, w, h), exactly; → that front. `lift`: how far from what is
    behind it floats: its shadow falls further away and softer."""
    if w <= 1 or h <= 1:
        return None
    p = tone(st)
    r = st.px(float(st.theme["box"].get("radius", 0))) if radius is None else radius
    front, around = round_rect(x, y, w, h, r), _corners(x, y, w, h, r)
    dx, dy = depth * SIDE, -depth * RISE
    if shadow > 0:
        off = st.px(12) + lift
        cast = round_rect(x + off * 0.5, y + off, w, h, r)
        if printed(st):
            dots(cv, st, cast, min(shadow * 2, 1.0))
        else:                                                       # soft, without a blur: shapes that add up
            for k in range(4):
                g = (st.px(4) + lift * 0.28) * (k - 0.6)
                cv.fill(round_rect(x + off * 0.5 - g, y + off - g, w + 2 * g, h + 2 * g, r + max(g, 0)), p.shadow, shadow * (0.34 - 0.06 * k))
    body = poly(_hull([*around, *((a + dx, b + dy) for a, b in around)]))
    dark = side or mix(color, p.shadow, 0.5)
    if line(st) > 0:
        if float(st.theme["stroke"]["halo"]) > 0:
            cv.stroke(body, st.theme["colors"]["paper"], line(st) + 2 * st.px(float(st.theme["stroke"]["halo"])))
        cv.stroke(body, st.theme["colors"]["ink"], line(st))
    if depth > 0:
        cv.fill_linear(body, (x, y + dy), (x + w * 0.2 + dx, y + h), [(0, mix(color, "#FFFFFF", 0.45), 1), (0.16, mix(dark, color, 0.35), 1), (1, dark, 1)])
    ox, oy = kit.registration(st, ink_name, shake)
    face = front.moved(ox, oy) if ox or oy else front
    cv.fill_linear(face, (x, y), (x + min(0.3 * h, w), y + h), [(0, mix(color, "#FFFFFF", 0.14 * shine), 1), (0.6, color, 1), (1, mix(color, p.shadow, 0.08), 1)])
    if line(st) > 0:
        inked(cv, st, front, 0.7)
    else:                                                           # the edge the lamp catches
        cv.stroke(front, mix(color, "#FFFFFF", 0.6), st.px(2.4), 0.55 * shine)
    return front


def gloss(cv: Canvas, st: Stage, page: Path, x: float, y: float, w: float, h: float, at: float, alpha: float = 0.16) -> None:
    """A band of light that crosses a page; `at` 0-1: where it is (outside: nothing)."""
    if not -0.2 < at < 1.2 or not glows(st):
        return
    bx, wide, lean = x - 0.5 * w + at * 1.7 * w, 0.2 * w + 0.12 * h, 0.4 * h
    with saved(cv):
        cv.clip(page)
        band = poly([(bx + lean, y), (bx + lean + wide, y), (bx + wide, y + h), (bx, y + h)])
        cv.fill_linear(band, (bx, y), (bx + wide, y + wide * 0.4), [(0, "#FFFFFF", 0.0), (0.5, "#FFFFFF", alpha), (1, "#FFFFFF", 0.0)])


# ── illustrations with a thickness ───────────────────────────────────────────
_FEET: dict = {}


def foot_of(st: Stage, name: str, size: float) -> float:
    """How far below its middle an illustration of `size` px ends."""
    k = size / 100
    key = (name, icons.ICONS[name], round(k * 20), st.theme["stroke"]["outline"], st.theme["stroke"]["halo"])
    if key not in _FEET:
        from .probe import ProbeCanvas

        cast = icons._Cast(ProbeCanvas(100, 100, st.measure))
        icons.ICONS[name](icons._CastPen(cast, st, k, "#808080", 0.0, 0.0))
        lows = [b[3] + w / 2 for group in cast.groups.values() for path, w, _ in group if (b := path.bounds())]
        if len(_FEET) > 400:
            _FEET.clear()
        _FEET[key] = max(lows, default=46.0)
    return _FEET[key] * k


def standee(cv: Canvas, st: Stage, name: str, x: float, foot: float, size: float, color: str | None = None, t: float = 0.0,
            active: float = 0.0, squash: float = 0.0, turn: float = 0.0, hop: float = 0.0, shadow: float = 0.55, thick: float = 1.0) -> None:
    """An illustration as a thick solid standing on (x, foot). `squash`: how much it is pressed down (negative:
    stretched); `turn`: degrees it leans; `hop`: pixels it is in the air."""
    if size <= 2:
        return
    color = color or icons.icon_ink(st, name)[0]
    k = size / 100
    depth = min(size * 0.13, st.px(46)) * thick
    if shadow > 0:
        far = 1 / (1 + 3 * hop / size)
        contact(cv, st, x + depth * 0.2, foot, size * 0.52 * (0.6 + 0.4 * far), shadow * far)
    low = foot_of(st, name, size)
    cast = icons._Cast(cv)
    icons.ICONS[name](icons._CastPen(cast, st, k, color, t, active))
    parts = [part for alpha, group in cast.groups.items() if alpha > 0.5 for part in group]
    body = mix(st.theme["colors"]["device"], color, 0.42)             # its side: dark, with some of its color
    with saved(cv):
        cv.translate(x, foot - hop)
        if turn:
            cv.rotate(turn)
        if squash:
            cv.scale(1 + 0.45 * squash, 1 - squash)
        cv.translate(0, -low)
        with saved(cv):
            cv.scale(k)
            n = min(max(math.ceil(depth / st.px(4.5)), 1), 8)
            for i in range(n, 0, -1):
                f = i / n
                side = mix(body, tone(st).shadow, 0.16 + 0.34 * f)
                with saved(cv):
                    cv.translate(depth * SIDE * f / k, -depth * RISE * f / k)
                    for path, width, filled in parts:
                        if filled:
                            cv.fill(path, side)
                        if width:
                            cv.stroke(path, side, width)
        draw_icon(cv, st, name, 0.0, 0.0, size, color, t, active)


def bits(cv: Canvas, st: Stage, x: float, y: float, since: float, reach: float, colors: Sequence[str], n: int = 14, seed: int = 0,
         spread_deg: float = 150.0, up: float = 1.0, dur: float = 0.9) -> None:
    """Small solid pieces that fly out of a point when something lands there, `since` seconds ago."""
    if not 0 <= since < dur:
        return
    p = since / dur
    for i in range(n):
        a = math.radians(-90 + spread_deg * (i / max(n - 1, 1) - 0.5) + 14 * (motion.noise(seed + i * 3.1) - 0.5))
        far = reach * (0.55 + 0.6 * motion.noise(seed + i * 5.3)) * motion.ease_out(p)
        px, py = x + math.cos(a) * far, y + math.sin(a) * far * up + reach * 0.5 * p * p
        s = st.px(13 + 13 * motion.noise(seed + i * 1.7)) * (1 - p) ** 0.6
        with saved(cv):
            cv.rotate(motion.noise(seed + i) * 360 + 400 * p, px, py)
            cv.fill(rect(px - s / 2, py - s / 2, s, s * 0.7), colors[i % len(colors)])


def shock(cv: Canvas, st: Stage, x: float, y: float, since: float, r: float, color: str, flat: float = 1.0, dur: float = 0.55) -> None:
    """A ring that opens around a landing."""
    if 0 <= since < dur:
        p = since / dur
        with saved(cv):
            cv.translate(x, y)
            cv.scale(1.0, flat)
            cv.stroke(circle(0, 0, r * (0.35 + 0.75 * motion.ease_out(p))), color, st.px(16) * (1 - p) + 0.5, 0.85 * (1 - p))


def steam(cv: Canvas, st: Stage, x: float, y: float, h: float, t: float, alpha: float = 0.3) -> None:
    """Steam over a hot cup: two threads that rise and wave."""
    for k in (0, 1):
        pts = [(x + (k - 0.5) * h * 0.26 + h * 0.075 * math.sin(2 * math.pi * (s / 7 * 1.3 - t / LAP + k * 0.4)) * (0.3 + s / 7), y - h * s / 7)
               for s in range(8)] if alive(st) else []
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            cv.stroke(poly([a, b], closed=False), "#FFFFFF", st.px(9) * (0.5 + i / 9), alpha * math.sin(math.pi * (i + 0.7) / 7.4))


def mug(cv: Canvas, st: Stage, x: float, foot: float, h: float, color: str) -> None:
    """A cup on the desk (still; its steam is `steam`)."""
    w, p = h * 0.8, tone(st)
    contact(cv, st, x + h * 0.12, foot, w * 0.95, 0.55)
    handle = oval(x + w * 0.6, foot - h * 0.52, w * 0.3, h * 0.26)
    if line(st) > 0:
        cv.stroke(handle, p.ink, h * 0.13 + 2 * line(st))
    cv.stroke(handle, mix(color, p.shadow, 0.35), h * 0.13)
    body = Path((("M", x - w / 2, foot - h * 0.94), ("L", x - w * 0.44, foot - h * 0.1), ("C", x - w * 0.4, foot + h * 0.05, x + w * 0.4, foot + h * 0.05, x + w * 0.44, foot - h * 0.1),
                 ("L", x + w / 2, foot - h * 0.94), ("Z",)))
    cv.fill_linear(body, (x - w / 2, 0), (x + w / 2, 0), [(0, mix(color, "#FFFFFF", 0.28), 1), (0.35, color, 1), (1, mix(color, p.shadow, 0.5), 1)])
    inked(cv, st, body)
    rim = oval(x, foot - h * 0.94, w / 2, h * 0.115)
    cv.fill(rim, mix(color, "#FFFFFF", 0.45))
    inked(cv, st, rim, 0.8)
    cv.fill(oval(x, foot - h * 0.93, w * 0.42, h * 0.08), mix("#5A3420", p.shadow, 0.35))


def cup(cv: Canvas, st: Stage, x: float, y: float, r: float, color: str) -> None:
    """A cup of coffee on its saucer, seen from above (still)."""
    p = tone(st)
    for k in range(4):
        cv.fill(circle(x + r * 0.22, y + r * 0.3, r * (1.48 + 0.05 * k)), p.shadow, 0.13)
    plate = mix("#F4F4F0", color, 0.12)
    cv.fill_linear(circle(x, y, r * 1.5), (x - r, y - r), (x + r, y + r), [(0, mix(plate, "#FFFFFF", 0.6), 1), (1, mix(plate, p.shadow, 0.3), 1)])
    inked(cv, st, circle(x, y, r * 1.5))
    cv.stroke(circle(x, y, r * 1.2), mix(plate, p.shadow, 0.35), r * 0.05, 0.7)
    a = math.radians(-32)
    handle = poly([(x + r * 0.8 * math.cos(a), y + r * 0.8 * math.sin(a)), (x + r * 1.42 * math.cos(a), y + r * 1.42 * math.sin(a))], closed=False)
    cv.stroke(handle, mix(color, p.shadow, 0.45), r * 0.34)
    cv.stroke(handle, color, r * 0.22)
    cv.fill_linear(circle(x, y, r), (x - r, y - r), (x + r, y + r), [(0, mix(color, "#FFFFFF", 0.5), 1), (0.5, color, 1), (1, mix(color, p.shadow, 0.5), 1)])
    inked(cv, st, circle(x, y, r))
    cv.fill(circle(x, y, r * 0.84), mix(color, p.shadow, 0.55))
    cv.fill_radial(circle(x, y + r * 0.03, r * 0.79), (x - r * 0.25, y - r * 0.2), r, [(0, "#8A5530", 1), (1, "#4A2814", 1)])
    cv.stroke(circle(x - r * 0.08, y - r * 0.05, r * 0.5), "#C79A6B", r * 0.05, 0.55)


def own_marker() -> bool:
    """Whether a pack draws the marker its own way (a character, a pen)."""
    return kit.ELEMENTS["marker"] is not kit.marker


def ball(cv: Canvas, st: Stage, x: float, y: float, r: float, color: str, turn: float = 0.0) -> None:
    """A solid ball with two bands, `turn` degrees rolled."""
    p = tone(st)
    with saved(cv):
        cv.rotate(turn, x, y)
        cv.fill(circle(x, y, r), color)
        cv.clip(circle(x, y, r))
        cv.stroke(poly([(x - r, y - r * 0.1), (x + r, y - r * 0.1)], closed=False), on(st, color), r * 0.16)
        cv.fill(circle(x, y + r * 0.95, r * 0.55), mix(color, "#FFFFFF", 0.55))
    whole = circle(x, y, r)
    cv.fill_radial(whole, (x - r * 0.35, y - r * 0.42), r * 1.45, [(0, "#FFFFFF", 0.75), (0.3, "#FFFFFF", 0.12), (0.62, p.shadow, 0.05), (1, p.shadow, 0.62)])
    inked(cv, st, whole)


def slot(cv: Canvas, st: Stage, x: float, y: float, w: float, h: float, radius: float) -> None:
    """The empty place of a plate that has not come yet: what is still to come is seen from the first frame."""
    p, hole = tone(st), round_rect(x, y, w, h, radius)
    cv.fill_linear(hole, (x, y), (x, y + h), [(0, p.shadow, 0.42 if not p.light else 0.20), (1, p.shadow, 0.16 if not p.light else 0.07)])
    cv.stroke(hole, p.text, st.px(3), 0.24)


def pedestal(cv: Canvas, st: Stage, x: float, top: float, rx: float, h: float, color: str, flat: float = 0.2) -> None:
    """A round stand: (x, top) is the middle of its upper face, rx its half width. Still; `rim` lights it."""
    p, c = tone(st), st.theme["colors"]
    ry = rx * flat
    contact(cv, st, x + rx * 0.06, top + h, rx * 1.22, 0.7, flat)
    for grow, y0, y1, col in ((1.10, top + h * 0.66, top + h, mix(p.metal, p.shadow, 0.35)), (1.0, top, top + h * 0.72, p.metal)):
        r, e = rx * grow, ry * grow
        side = Path((("M", x - r, y0), ("L", x - r, y1), ("C", x - r, y1 + e * 1.33, x + r, y1 + e * 1.33, x + r, y1), ("L", x + r, y0), ("Z",)))
        cv.fill_linear(side, (x - r, 0), (x + r, 0), [(0, mix(col, p.shadow, 0.25), 1), (0.24, mix(col, "#FFFFFF", 0.28), 1), (0.55, col, 1), (1, mix(col, p.shadow, 0.62), 1)])
        inked(cv, st, side)
        cv.fill_radial(oval(x, y0, r, e), (x - r * 0.3, y0 - e * 0.3), r * 1.5, [(0, mix(col, "#FFFFFF", 0.55), 1), (1, mix(col, "#FFFFFF", 0.12), 1)])
        inked(cv, st, oval(x, y0, r, e), 0.8)
    cv.stroke(oval(x, top, rx * 0.86, ry * 0.84), mix(c["paper"], color, 0.3), st.px(3), 0.5)


def rim(cv: Canvas, st: Stage, x: float, top: float, rx: float, h: float, color: str, level: float, flat: float = 0.2) -> None:
    """The ring of light of a pedestal, `level` 0-1."""
    if level > 0:
        y = top + h * 0.4
        band = Path((("M", x - rx, y), ("C", x - rx, y + rx * flat * 1.33, x + rx, y + rx * flat * 1.33, x + rx, y)))
        cv.stroke(band, color, st.px(20), 0.25 * level)
        cv.stroke(band, mix(color, "#FFFFFF", 0.35), st.px(7), level)


def place_on(cv: Canvas, quad: Sequence[Point], w: float, h: float, draw: Callable[[Canvas], None]) -> None:
    """Draws on a flat w × h page seen as four points (top left, top right, bottom right, bottom left)."""
    with saved(cv):
        cv.perspective((0.0, 0.0, w, h), list(quad))
        draw(cv)
