"""What makes the stage behind a graphic feel like a place with air in it: soft color lights that breathe,
particles floating at different depths, and a light on what the graphic is about: it swells while the graphic
comes in, so the eye goes there first, and stays low behind it, so it stands out from the stage. How much of
each comes from the theme (`decor`: lights, particles, entrance_light); 0 turns a kind off. On a light stage the
lights tint the paper with their color instead of adding to it (it would only get whiter).

Nothing here ever lights the whole frame at once: that light is a local spot of at most MAX_ENTRANCE opacity
that grows over a few frames, and the breathing takes seconds.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import motion
from .canvas import Canvas
from .paths import circle
from .scene import Stage
from .theme import ink, is_light

MAX_LIGHTS, MAX_PARTICLES = 4, 60
LIGHT_ALPHA = 0.22             # of a color light at its brightest
MAX_ENTRANCE = 0.35            # opacity of the entrance light, whatever the theme asks for
ENTRANCE_RISE, ENTRANCE_FALL = 0.24, 1.1        # seconds
STAYS, STAYS_BREATH, STAYS_PERIOD = 0.42, 0.06, 8.3      # share of it that stays on, how much that breathes, seconds
NEAR_SHARE = 0.3               # of the particles float in front, out of focus
FAR_DEPTH = 0.6                # how much the far ones follow the camera (scenery 0.4, subject 1.0)


@dataclass(frozen=True)
class Light:
    x: float
    y: float
    radius: float
    color: str
    alpha: float
    period: float              # seconds of one breath (0 = steady)
    phase: float

    def level(self, t: float) -> float:
        """How bright it is at `t` (0.55–1 of its alpha)."""
        if self.period <= 0:
            return 0.8
        return 0.775 + 0.225 * math.sin(2 * math.pi * (t / self.period + self.phase))


@dataclass(frozen=True)
class Particle:
    x: float
    y: float
    r: float
    alpha: float
    color: str
    near: bool
    rise: float                # pixels per second, upwards
    sway: float                # pixels to each side
    phase: float


def _decor(st: Stage, key: str) -> float:
    return max(float(st.theme["decor"].get(key) or 0), 0.0)


def _alive(st: Stage) -> bool:
    return bool(st.theme["motion"].get("ambient", True))


def lights(st: Stage, seed: int = 0) -> list[Light]:
    """The color lights of the stage: large, low, toward opposite corners, each breathing at its own pace."""
    n = min(int(_decor(st, "lights")), MAX_LIGHTS)
    c = st.theme["colors"]
    colors = [c["ghost_a"], ink(st.theme, None)[0], c["ghost_b"], c["paper"]]
    spots = [(0.12, 0.2), (0.9, 0.8), (0.88, 0.14), (0.1, 0.86)]
    if seed % 2:
        spots = [(1 - x, y) for x, y in spots]
    out = []
    for i in range(n):
        j = (motion.noise(seed * 0.7 + i * 3.1) - 0.5) * 0.12
        x, y = spots[i]
        out.append(Light((x + j) * st.W, (y - j) * st.H, max(st.W, st.H) * (0.5 + 0.08 * (i % 2)), colors[i],
                         LIGHT_ALPHA * (1.0 if i % 2 == 0 else 0.6), (6.3 + 2.3 * i) if _alive(st) else 0.0, i * 0.37))
    return out


def entrance_light(st: Stage, color: str | None = None, at: tuple[float, float] | None = None) -> Light | None:
    """The spot on the point `at` (default: the middle of the safe zone), in the graphic's own color."""
    top = min(_decor(st, "entrance_light"), MAX_ENTRANCE)
    if top <= 0:
        return None
    x, y = at or st.center
    return Light(x, y, 0.6 * min(st.safe_w, st.safe_h), color or ink(st.theme, None)[0], top, 0.0, 0.0)


def entrance_level(t: float, alive: bool = True, peak: float | None = None) -> float:
    """How far that light is lit at `t`: up to 1 at `peak` (default: as soon as it can without a flash), then down
    to a low light that breathes."""
    peak = max(peak if peak is not None else ENTRANCE_RISE, ENTRANCE_RISE)
    rise = min(peak, 2 * ENTRANCE_RISE)
    if t < peak:
        return motion.ease_in_out((t - peak + rise) / rise)
    down = motion.ease_in_out((t - peak) / ENTRANCE_FALL)
    breath = STAYS_BREATH * math.sin(2 * math.pi * t / STAYS_PERIOD) if alive else 0.0
    return 1 + (STAYS + breath - 1) * down


def particles(st: Stage, seed: int = 0) -> list[Particle]:
    """Far ones: small and sharp, all over the stage. Near ones: large, soft and faint, in the bands at both
    sides of the safe zone, so they never float over the words."""
    n = min(int(_decor(st, "particles")), MAX_PARTICLES)
    c = st.theme["colors"]
    accent = ink(st.theme, None)[0]
    tinted = is_light(st.theme)                    # dark and out of focus on a light stage would be a smudge
    n_near = round(n * NEAR_SHARE)
    x0, _, x1, _ = st.safe
    out = []
    for i in range(n):
        a, b, d, e = (motion.noise(seed * 1.3 + i * k + k) for k in (7.7, 11.3, 5.9, 3.7))
        near = i < n_near
        if near:
            r = st.px(16 + 26 * d)
            band = (-r, x0 - 0.6 * r) if i % 2 else (x1 + 0.6 * r, st.W + r)
            x = band[0] + a * max(band[1] - band[0], 0.0)
        else:
            r, x = st.px(1.8 + 3.0 * d * d), a * st.W
        out.append(Particle(x, b * st.H, r, (0.10 + 0.08 * e) if near else 0.16 + 0.34 * e,
                            accent if i % 3 == 0 or (near and tinted) else c["paper"], near,
                            st.px((22 + 20 * e) if near else (7 + 12 * d)) if _alive(st) else 0.0,
                            st.px(16 if near else 9) if _alive(st) else 0.0, e))
    return out


def place(p: Particle, H: float, t: float) -> tuple[float, float, float]:
    """(x, y, alpha) of a particle at `t`: it rises, sways and comes back from below."""
    span = H + 4 * p.r
    y = (p.y + 2 * p.r - p.rise * t) % span - 2 * p.r
    x = p.x + p.sway * math.sin(2 * math.pi * (t / 5.3 + p.phase))
    twinkle = 0.8 + 0.2 * math.sin(2 * math.pi * (t / 3.1 + 2 * p.phase)) if p.rise else 1.0
    return x, y, p.alpha * twinkle


def draw_particles(cv: Canvas, st: Stage, some: list[Particle], t: float) -> None:
    for p in some:
        x, y, alpha = place(p, st.H, t)
        if p.near:                                     # out of focus: a disc with a soft rim
            cv.fill_radial(circle(0, 0, p.r).moved(x, y), (x, y), p.r,
                           [(0.0, p.color, 1.0), (0.55, p.color, 0.8), (1.0, p.color, 0.0)], alpha)
        else:
            cv.fill(circle(0, 0, p.r).moved(x, y), p.color, alpha)
