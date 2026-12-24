"""Choreography of a graphic as data: tweens composed in time and read at any instant.

    tl = chain(
        all_(tween("y", 0, 0.6, start=300, ease="out_back"), tween("alpha", 1.0, 0.3, start=0.0)),
        wait(0.4),
        tween("y", -40, 0.3),                       # no start: it goes on from where "y" was
    )
    tl.dur                                          # 1.3
    tl.at(0.5)                                      # {"y": …, "alpha": 1.0}

A Timeline never changes and holds no clock: `tl.at(t)` depends on `t` alone, so the frames of a graphic
can be drawn in any order, twice, or in parallel.

Reading a name at `t`:
  - before its first track it holds that track's first value; after the last one, the value it ended on;
  - at any other moment **the track that started last rules** (of two that start together, the one written
    last), from its start until another one starts, also after it ends. A track that starts while another is
    still running therefore cuts it off for good: nothing is added up and the old one never comes back.
    One written without `start` picks up the value the other had at that instant, so there is no jump.

The easings, the spring and its presets are ported from Motion Canvas (MIT): see THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import math
import numbers
from bisect import bisect_right
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import lru_cache

from . import colors

Ease = Callable[[float], float]
Value = float | str | tuple


# ── easings: 0…1 → 0…1 (back and elastic go outside on the way) ───────────────
def linear(p: float) -> float:
    return p


def _power(n: int) -> tuple[Ease, Ease, Ease]:
    return (lambda p: p ** n, lambda p: 1 - (1 - p) ** n,
            lambda p: 2 ** (n - 1) * p ** n if p < 0.5 else 1 - (-2 * p + 2) ** n / 2)


def _in_sine(p: float) -> float:
    return 1 - math.cos(p * math.pi / 2)


def _out_sine(p: float) -> float:
    return math.sin(p * math.pi / 2)


def _in_out_sine(p: float) -> float:
    return -(math.cos(math.pi * p) - 1) / 2


def _in_expo(p: float) -> float:
    return 0.0 if p == 0 else 2 ** (10 * p - 10)


def _out_expo(p: float) -> float:
    return 1.0 if p == 1 else 1 - 2 ** (-10 * p)


def _in_circ(p: float) -> float:
    return 1 - math.sqrt(1 - p * p)


def _out_circ(p: float) -> float:
    return math.sqrt(1 - (p - 1) ** 2)


def _halves(start: Ease, end: Ease) -> Ease:
    """The in-out of a pair: the first at double speed, then the second."""
    return lambda p: start(2 * p) / 2 if p < 0.5 else (1 + end(2 * p - 1)) / 2


def in_back(s: float = 1.70158) -> Ease:
    """Pulls back before it leaves; the larger `s`, the further."""
    return lambda p: (s + 1) * p ** 3 - s * p * p


def out_back(s: float = 1.70158) -> Ease:
    """Goes past the target and returns; the larger `s`, the further."""
    return lambda p: 1 + (s + 1) * (p - 1) ** 3 + s * (p - 1) ** 2


def in_out_back(s: float = 1.70158, v: float = 1.525) -> Ease:
    k = s * v
    return lambda p: ((2 * p) ** 2 * ((k + 1) * 2 * p - k) / 2 if p < 0.5
                      else ((2 * p - 2) ** 2 * ((k + 1) * (2 * p - 2) + k) + 2) / 2)


def in_elastic(s: float = 2.094395) -> Ease:
    return lambda p: float(p) if p in (0, 1) else -(2 ** (10 * p - 10)) * math.sin((p * 10 - 10.75) * s)


def out_elastic(s: float = 2.094395) -> Ease:
    return lambda p: float(p) if p in (0, 1) else 2 ** (-10 * p) * math.sin((p * 10 - 0.75) * s) + 1


def in_out_elastic(s: float = 1.39626) -> Ease:
    def ease(p: float) -> float:
        if p in (0, 1):
            return float(p)
        swing = math.sin((20 * p - 11.125) * s)
        return -(2 ** (20 * p - 10)) * swing / 2 if p < 0.5 else 2 ** (-20 * p + 10) * swing / 2 + 1
    return ease


def out_bounce(n: float = 7.5625, d: float = 2.75) -> Ease:
    """Falls on the target and bounces three times."""
    def ease(p: float) -> float:
        for until, middle, floor in ((1, 0.0, 0.0), (2, 1.505, 0.75), (2.5, 2.25, 0.9375)):
            if p < until / d:
                return n * (p - middle / d) ** 2 + floor
        return n * (p - 2.625 / d) ** 2 + 0.984375
    return ease


def in_bounce(n: float = 7.5625, d: float = 2.75) -> Ease:
    out = out_bounce(n, d)
    return lambda p: 1 - out(1 - p)


def in_out_bounce(n: float = 7.5625, d: float = 2.75) -> Ease:
    return _halves(in_bounce(n, d), out_bounce(n, d))


def _table() -> dict[str, Ease]:
    families = {"sine": (_in_sine, _out_sine, _in_out_sine),
                "expo": (_in_expo, _out_expo, _halves(_in_expo, _out_expo)),
                "circ": (_in_circ, _out_circ, _halves(_in_circ, _out_circ)),
                "back": (in_back(), out_back(), in_out_back()),
                "elastic": (in_elastic(), out_elastic(), in_out_elastic()),
                "bounce": (in_bounce(), out_bounce(), in_out_bounce())}
    families |= {name: _power(n) for n, name in enumerate(("quad", "cubic", "quart", "quint"), 2)}
    return {"linear": linear} | {f"{way}_{name}": fn for name, trio in families.items()
                                 for way, fn in zip(("in", "out", "in_out"), trio)}


EASINGS: dict[str, Ease] = _table()          # "in_sine", "out_back", "in_out_cubic"…


def easing(ease: str | Ease) -> Ease:
    """An easing by name, or the function itself (any `f(0…1)`, `motion.action` too)."""
    if callable(ease):
        return ease
    if ease not in EASINGS:
        raise ValueError(f"unknown easing '{ease}' (options: {', '.join(sorted(EASINGS))})")
    return EASINGS[ease]


# ── spring ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Spring:
    """A mass pulled from 0 to 1 by a spring. Motion Canvas steps the same physics 120 times a second, so
    an instant needs all the ones before it; here the damped oscillator is solved exactly (a closed form),
    so any instant costs the same. The two differ by the error of those steps: at most 0.07 of the trip in the
    presets, while it swings; both rest on the same target.
    `velocity`: the speed it already has at 0, in trips per second."""

    mass: float
    stiffness: float
    damping: float
    velocity: float = 0.0

    def __post_init__(self):
        if not (self.mass > 0 and self.stiffness > 0 and self.damping > 0):
            raise ValueError("a spring needs mass, stiffness and damping greater than 0 (without damping it never stops)")

    def state(self, t: float) -> tuple[float, float]:
        """(position, speed) `t` seconds after it is let go."""
        if t <= 0:
            return 0.0, self.velocity
        decay = self.damping / (2 * self.mass)
        w2 = self.stiffness / self.mass - decay * decay
        x0, v0 = -1.0, self.velocity                             # measured from the target
        b = v0 + decay * x0
        if abs(w2) < 1e-9:                                       # critically damped
            fade = math.exp(-decay * t)
            x, v = (x0 + b * t) * fade, (b - decay * (x0 + b * t)) * fade
        elif w2 > 0:                                             # it swings
            w = math.sqrt(w2)
            fade, c, s = math.exp(-decay * t), math.cos(w * t), math.sin(w * t)
            x = fade * (x0 * c + b / w * s)
            v = fade * (b * c - x0 * w * s) - decay * x
        else:                                                    # it crawls in: two decays
            w = math.sqrt(-w2)
            slow, fast = w - decay, -w - decay
            k = (v0 - fast * x0) / (2 * w)
            x = k * math.exp(slow * t) + (x0 - k) * math.exp(fast * t)
            v = k * slow * math.exp(slow * t) + (x0 - k) * fast * math.exp(fast * t)
        return 1 + x, v

    def position(self, t: float) -> float:
        return self.state(t)[0]

    def settle(self, tolerance: float = 0.001) -> float:
        """Seconds until it is at rest on the target: the first of 120 instants a second at which both the
        distance and the speed are under `tolerance`."""
        return _settle(self, tolerance)


@lru_cache(maxsize=256)
def _settle(spring: Spring, tolerance: float) -> float:
    if tolerance <= 0:
        raise ValueError("the tolerance of a spring must be greater than 0")
    for k in range(1, 120 * 120):
        x, v = spring.state(k / 120)
        if abs(1 - x) < tolerance and abs(v) < tolerance:
            return k / 120
    raise ValueError("this spring takes more than two minutes to settle: give it more damping")


SPRINGS: dict[str, Spring] = {
    "default": Spring(0.05, 10, 0.5),
    "beat": Spring(0.13, 5.7, 1.2, 10.0),
    "plop": Spring(0.2, 20.0, 0.68),
    "bounce": Spring(0.08, 4.75, 0.05),
    "swing": Spring(0.39, 19.85, 2.82),
    "jump": Spring(0.04, 10.0, 0.7, 8.0),
    "strike": Spring(0.03, 20.0, 0.9, 4.8),
    "smooth": Spring(0.16, 15.35, 1.88),
}


# ── values ───────────────────────────────────────────────────────────────────
def _checked(name: str, value) -> Value:
    if isinstance(value, (tuple, list)) and value:
        return tuple(_checked(name, v) for v in value)
    if colors.is_color(value):
        return value
    if isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value):
        return int(value) if isinstance(value, numbers.Integral) else float(value)       # numpy's numbers too
    raise ValueError(f"'{name}': {value!r} cannot be animated (use a number, #RRGGBB or a tuple of them)")


def _alike(a: Value, b: Value) -> bool:
    if isinstance(a, tuple) or isinstance(b, tuple):
        return isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b) and all(map(_alike, a, b))
    return isinstance(a, str) == isinstance(b, str)


def interpolate(a: Value, b: Value, p: float) -> Value:
    """Between two numbers, two colors, or two tuples of those (part by part)."""
    if p == 0:
        return a
    if p == 1:
        return b
    if isinstance(a, tuple):
        return tuple(interpolate(x, y, p) for x, y in zip(a, b))
    return colors.mix(a, b, p) if isinstance(a, str) else a + (b - a) * p


# ── tracks and their composition ─────────────────────────────────────────────
@dataclass(frozen=True)
class Track:
    """One name going from `first` to `last` between two instants."""

    name: str
    at: float
    dur: float
    first: Value | None        # None: from the value the name has at that instant
    last: Value
    ease: Ease

    @property
    def end(self) -> float:
        return self.at + self.dur

    def value(self, t: float) -> Value:
        p = 1.0 if t >= self.end else max(t - self.at, 0.0) / self.dur
        q = self.ease(p)
        return interpolate(self.first, self.last, float(round(q)) if abs(q - round(q)) < 1e-12 else q)


class Timeline:
    """Tracks placed in time. Made with tween / spring / hold / wait and composed with chain / all_ /
    sequence / stagger / delay / loop; every piece is a Timeline too, so they nest freely."""

    __slots__ = ("tracks", "dur", "_lanes")

    def __init__(self, tracks: Iterable[Track] = (), dur: float = 0.0):
        self.tracks = tuple(tracks)
        self.dur = dur
        self._lanes: dict[str, tuple[list[float], list[Track]]] | None = None

    def _by_name(self) -> dict[str, tuple[list[float], list[Track]]]:
        """Each name's tracks by start, with the missing first values filled in (worked out once, the first
        time the timeline is read: it depends on nothing but the tracks)."""
        if self._lanes is None:
            lanes: dict[str, tuple[list[float], list[Track]]] = {}
            for tr in sorted(self.tracks, key=lambda tr: tr.at):         # stable: ties keep the written order
                starts, lane = lanes.setdefault(tr.name, ([], []))
                if tr.first is None:
                    if not lane:
                        raise ValueError(f"'{tr.name}' has no value to start from: give its first tween a start")
                    tr = replace(tr, first=lane[-1].value(tr.at))
                if not _alike(tr.first, tr.last):
                    raise ValueError(f"'{tr.name}' cannot go from {tr.first!r} to {tr.last!r}")
                starts.append(tr.at)
                lane.append(tr)
            self._lanes = lanes
        return self._lanes

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self._by_name())

    def value(self, name: str, t: float) -> Value:
        """The value of `name` at `t` seconds (any `t`: before 0 and after the end too)."""
        lanes = self._by_name()
        if name not in lanes:
            raise KeyError(f"nothing in the timeline is called '{name}' (names: {', '.join(lanes) or 'none'})")
        if math.isnan(t):
            raise ValueError(f"'{name}' cannot be read at a time that is not a number (nan)")
        starts, lane = lanes[name]
        i = bisect_right(starts, t) - 1
        return lane[i].value(t) if i >= 0 else lane[0].first

    def at(self, t: float) -> dict[str, Value]:
        """Every value at `t` seconds, by name."""
        return {name: self.value(name, t) for name in self._by_name()}

    def span(self, name: str) -> tuple[float, float]:
        """(start, end) of everything that happens to `name`: to place a sound, or to know when it settled."""
        self.value(name, 0.0)
        lane = self._by_name()[name][1]
        return lane[0].at, max(tr.end for tr in lane)

    def _moved(self, by: float) -> tuple[Track, ...]:
        return tuple(replace(tr, at=tr.at + by) for tr in self.tracks) if by else self.tracks


def _seconds(what: str, value: float) -> float:
    if not (math.isfinite(value) and value >= 0):
        raise ValueError(f"{what} must be 0 or more seconds, not {value!r}")
    return float(value)


def tween(name: str, to: Value, dur: float, start: Value | None = None, ease: str | Ease = "in_out_cubic") -> Timeline:
    """`name` goes to `to` in `dur` seconds, from `start` (default: from the value it has by then)."""
    dur = _seconds("the duration of a tween", dur)
    first = None if start is None else _checked(name, start)
    return Timeline([Track(name, 0.0, dur, first, _checked(name, to), easing(ease))], dur)


def hold(name: str, value: Value) -> Timeline:
    """`name` takes `value` at once (0 seconds long)."""
    return tween(name, value, 0.0, start=value)


def spring(name: str, to: Value, preset: str | Spring = "smooth", start: Value | None = None, dur: float | None = None,
           tolerance: float = 0.001) -> Timeline:
    """`name` is pulled to `to` by a spring and swings until it rests there. It lasts what the spring needs
    to settle (from 0.6 s, "strike", to 4 s, "plop", and 22 s, "bounce"), or is played faster or slower to
    settle in `dur`."""
    if isinstance(preset, str):
        if preset not in SPRINGS:
            raise ValueError(f"unknown spring '{preset}' (options: {', '.join(SPRINGS)})")
        preset = SPRINGS[preset]
    rest = preset.settle(tolerance)
    return tween(name, to, rest if dur is None else dur, start,
                 lambda p: 1.0 if p >= 1 else preset.position(p * rest))


def wait(dur: float) -> Timeline:
    """Nothing happens for `dur` seconds."""
    return Timeline((), _seconds("a wait", dur))


def sequence(step: float, *parts: Timeline) -> Timeline:
    """Each part starts `step` seconds after the one before it started (they may overlap)."""
    step = _seconds("the step of a sequence", step)
    return Timeline([tr for i, part in enumerate(parts) for tr in part._moved(i * step)],
                    max((i * step + part.dur for i, part in enumerate(parts)), default=0.0))


def all_(*parts: Timeline) -> Timeline:
    """All at once; it lasts what the longest one does."""
    return sequence(0.0, *parts)


def chain(*parts: Timeline) -> Timeline:
    """One after another."""
    tracks: list[Track] = []
    now = 0.0
    for part in parts:
        tracks += part._moved(now)
        now += part.dur
    return Timeline(tracks, now)


def delay(dur: float, part: Timeline) -> Timeline:
    """The part, `dur` seconds later."""
    return chain(wait(dur), part)


def loop(times: int, part: Timeline) -> Timeline:
    """The part, `times` times in a row. For something that never ends, read one round with
    `part.at(t % part.dur)`."""
    if isinstance(times, bool) or not isinstance(times, numbers.Integral) or times < 0:
        raise ValueError(f"a loop repeats a whole number of times, not {times!r}")
    return chain(*[part] * int(times))


def stagger(step: float, items: Iterable, make: Callable[..., Timeline]) -> Timeline:
    """`make(item)` for each item, each `step` seconds after the one before:
    `stagger(0.1, range(4), lambda i: spring(f"bar{i}", 1.0, start=0.0))`."""
    return sequence(step, *(make(item) for item in items))
