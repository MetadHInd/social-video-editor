"""The camera over a full-frame graphic: slow moves over three layers at different depths, and a small beat
with the music. Pure math: a pose per layer and instant, that the renderer applies to the layer's picture.

The layers follow the camera by their depth (theme motion.parallax: scenery 0.4, subject 1.0, foreground
1.4), which is what makes a flat drawing look deep. The camera has an intention: it arrives while the graphic
comes in, already moving at the cut, and settles into a slow drift that lasts to the end, so there is always
life but the words are read almost still. It leans towards the point the graphic is about (Scene.focus).

Two promises hold for the whole move:
  - no layer shows the end of its drawing: the scenery is enlarged just enough to cover the frame, and so
    is a subject with something drawn up to an edge of the frame (a table, a floor); when its words leave no
    room for that, the renderer continues the drawing past those edges (Camera.loose);
  - the words stay inside the safe zone: the subject is drawn a little smaller when the move needs the room,
    and the move is shortened when that would take more than a few percent. It is made as long as it fits:
    asking for more camera never gives less. A strong beat that eats the room of the move shares it.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from zlib import crc32

from ..models import PlanError
from . import motion

MOVES = ("push", "pull", "pan", "tilt", "orbit", "reveal", "none")
# what each format takes by default; two graphics in a row never take the same one (varied)
AUTO = {"vertical": ("push", "tilt", "pull", "reveal"), "landscape": ("pan", "orbit", "pull", "reveal")}
SCENERY, SUBJECT, FOREGROUND = "scenery", "draw", "foreground"
PARALLAX = (0.4, 1.0, 1.4)

# how far a move goes at amount 1
ZOOM = 0.05                # push / pull: share the subject grows / shrinks
REVEAL = 0.10              # reveal: how much smaller it starts
PAN, TILT = 0.014, 0.012   # share of the frame's width / height, to each side of the middle
ORBIT, ORBIT_DEGREES = 0.022, 0.45      # orbit: it comes in turned this much and is level when it has arrived
CREEP = 0.018              # every sideways move also comes this much closer. Besides being more alive, letters that
                           # slide at one fixed size sharpen and soften all at once, several times a second
ARRIVE = 0.45              # share of the move made while the graphic comes in; the rest is a slow drift
ARRIVAL = (0.7, 1.5)       # seconds the arrival takes, at least and at most
LEAN = 0.5                 # how far from the middle of the safe zone towards the focus its axis is
SLOW = 3.0                 # a shorter graphic moves less, so the speed stays gentle…
LONG, LONGEST = 4.5, 1.5   # …and a longer one moves further (this many times at most): it never looks stopped
MAX_AMOUNT = 4.0
MIN_SCALE = 0.93           # the subject never gets smaller than this to make room for a move

BEAT, DOWNBEAT = 0.007, 0.016      # how much the camera scales on a beat / on the first beat of a bar
BEAT_RISE, BEAT_DECAY = 0.09, 0.17 # seconds: it swells just before the beat (two or three frames), then lets go
MAX_PULSE = 4.0                    # theme motion.pulse: 6 % on the first beat of a bar
MAX_PARALLAX = 3.0

EDGES = ("left", "right", "top", "bottom")
SAMPLES = 24
SOFT_EDGE = 2.0            # pixels: the resampled end of a layer is soft, it stays outside the frame too
MAX_LOOSE = 0.045          # share of the short side of the frame that may be a continued drawing at one edge
Affine = tuple[float, float, float, float, float, float]      # x' = a·x + b·y + c, y' = d·x + e·y + f
IDENTITY: Affine = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
Box = tuple[float, float, float, float]


# what a project written in Spanish calls each move (adapters/files/legacy_es.py translates them)
SPANISH = {"push": "acercar", "pull": "alejar", "pan": "paneo", "tilt": "inclinar", "orbit": "orbita", "reveal": "revelar",
           "none": "ninguna"}


def _off(value) -> bool:
    return value is False or str(value).strip().lower() in ("none", "no", "false", "off", "0", "")


def choose(spec: dict, theme: dict, vertical: bool, name: str = "", after: str | None = None) -> str:
    """The move of a graphic: its own `camera` key, else the theme's motion.camera, else (auto) one that
    suits the format — a different one for different graphics, always the same for the same graphic.
    after: the move of the graphic before it, which is not taken again when there is a choice."""
    asked, where = spec.get("camera"), "camera"
    if asked in (None, ""):
        asked, where = (theme.get("motion") or {}).get("camera"), "theme motion.camera"
        if isinstance(asked, dict):
            asked = asked.get("vertical" if vertical else "landscape", "auto")
        if asked is None:
            return "none"
    if _off(asked):
        return "none"
    options = [str(v).strip().lower() for v in (asked if isinstance(asked, (list, tuple)) else [asked])]
    if options == ["auto"]:
        options = list(AUTO["vertical" if vertical else "landscape"])
    for o in options:
        if o not in MOVES:
            raise PlanError(f"{where}: unknown camera move '{o}'. Options: auto, "
                            + ", ".join(f"{m} ({SPANISH[m]})" for m in MOVES))
    options = [o for o in options if o != after] or options
    return options[_seed(spec, name) % len(options)] if options else "none"


def varied(specs: list[dict], theme: dict, vertical: bool, fixed: Callable[[dict], bool] = lambda spec: False) -> list[dict]:
    """The specs of graphics seen one after another, each with its `camera` chosen so that no two in a row move
    the same way (unless they ask for it). fixed(spec): it is not the theme that chooses here (an overlay, a
    template with a move of its own): left as it is, and so is one whose move does not exist (drawing it says so)."""
    out, last = [], None
    for spec in specs:
        if not fixed(spec):
            try:
                last = choose(spec, theme, vertical, str(spec.get("template") or "").lower(), after=last)
                spec = {**spec, "camera": last}
            except PlanError:
                pass
        out.append(spec)
    return out


def number(value, what: str, least: float = 0.0, most: float = math.inf, hint: str = "") -> float:
    """A number the user wrote, between `least` and `most`; PlanError when it is not one (nan and inf are not)."""
    limits = f"between {least:g} and {most:g}" if most < math.inf else f"{least:g} or more"
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = math.nan
    if isinstance(value, bool) or not math.isfinite(v):
        raise PlanError(f"{what} must be a number{hint}, not {value!r}")
    if not least <= v <= most:
        raise PlanError(f"{what} must be {limits}, not {value}")
    return v


def amount_of(spec: dict, theme: dict) -> float:
    value, where = spec.get("camera_amount"), "camera_amount"
    if value in (None, ""):
        value, where = (theme.get("motion") or {}).get("camera_amount"), "theme motion.camera_amount"
    return 1.0 if value is None else number(value, where, 0, MAX_AMOUNT, " (1 = gentle, 0 = still)")


def pulse_of(theme: dict) -> float:
    """How much the picture beats with the music (theme motion.pulse: 1 = gently, 0 = not at all)."""
    return number((theme.get("motion") or {}).get("pulse") or 0, "theme motion.pulse", 0, MAX_PULSE)


def parallax_of(theme: dict) -> tuple[float, float, float]:
    """(scenery, subject, foreground) from the theme's motion.parallax."""
    value = (theme.get("motion") or {}).get("parallax")
    if value is None:
        return PARALLAX
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise PlanError(f"theme motion.parallax must be three numbers (scenery, subject, foreground), not {value!r}")
    return tuple(number(v, "theme motion.parallax: each depth", 0, MAX_PARALLAX) for v in value)


def _seed(spec: dict, name: str) -> int:
    said = next((str(spec[k]) for k in ("title", "text", "name", "label", "value", "items", "nodes", "data")
                 if spec.get(k)), "")
    return crc32(f"{name}|{said}".encode())


def beat_scale(beats: list, t: float) -> float:
    """How much larger the picture is at `t` because of the music: beats = [[second, downbeat], …] from the
    start of the graphic, in order. Each one swells in BEAT_RISE seconds, peaks on the beat and fades."""
    most = 0.0
    for at, down in beats:
        since = t - at
        if since < -BEAT_RISE:
            break
        near = motion.ease_in_out(1 + since / BEAT_RISE) if since < -1e-6 else math.exp(-max(since, 0.0) / BEAT_DECAY)
        most = max(most, (DOWNBEAT if down else BEAT) * near)
    return most


class Camera:
    """The poses of one graphic. `words`: the box its texts take (it stays inside `safe`); `edges`: the
    frame edges ("left", "top", "right", "bottom") its subject is drawn up to; `focus`: the point the
    graphic is about, which the camera leans towards."""

    def __init__(self, W: int, H: int, move: str = "none", amount: float = 1.0, dur: float = 3.5, settle: float = 1.0,
                 safe: Box | None = None, words: Box | None = None, edges: tuple[str, ...] = (), beats: list | None = None,
                 pulse: float = 1.0, parallax: tuple[float, float, float] = PARALLAX, seed: int = 0,
                 focus: tuple[float, float] | None = None):
        self.W, self.H, self.dur = W, H, max(dur, 1e-3)
        self.move = move if amount > 0 else "none"
        self.arrival = min(max(settle, ARRIVAL[0]), ARRIVAL[1], 0.6 * self.dur)
        safe = safe or (0.0, 0.0, float(W), float(H))
        self.pivot = ((safe[0] + safe[2]) / 2, (safe[1] + safe[3]) / 2)
        if focus is not None:                          # it leans towards it, from the middle of the safe zone
            self.pivot = tuple(m + LEAN * (min(max(f, a), b) - m) for m, f, a, b in zip(self.pivot, focus, safe[:2], safe[2:]))
        self.side = 1 if seed >> 8 & 1 else -1
        self.beats = sorted([float(b[0]), bool(b[1])] for b in beats or []) if pulse > 0 else []
        self.pulse = pulse                             # (what is left of it once the move has its room)
        self.depths = dict(zip((SCENERY, SUBJECT, FOREGROUND), parallax))
        self.reach = amount * min(1.0, max(self.dur / SLOW, 0.4)) * min(max(self.dur / LONG, 1.0) ** 0.5, LONGEST)
        self.base = {SCENERY: 1.0, SUBJECT: 1.0, FOREGROUND: 1.0}
        self.loose: tuple[str, ...] = ()               # frame edges past which the subject's drawing has to go on
        if not self.still:
            self._fit(words, safe, set(edges))

    @property
    def still(self) -> bool:
        return self.move == "none" and not self.beats

    # ── the move ─────────────────────────────────────────────────────────────
    def travel(self, t: float) -> float:
        """How much of the move is done at `t` (0-1): a good part while the graphic comes in, then a drift."""
        return ARRIVE * motion.ease_out(t / self.arrival) + (1 - ARRIVE) * motion.clamp01(t / self.dur)

    def _raw(self, depth: float, t: float) -> tuple[float, float, float, float]:
        """(scale, dx, dy, degrees) of a layer at `depth`, before the layer's own base scale."""
        if self.move == "none":
            return 1.0, 0.0, 0.0, 0.0
        e = self.travel(t)
        swing, k = (2 * e - 1) * self.side, self.reach
        z = -CREEP * k * (1.15 - e)                    # never quite 1, where the sampling of the letters shows most
        dx = dy = deg = 0.0
        if self.move == "push":
            z = -ZOOM * k * (1 - e)
        elif self.move == "pull":
            z = -ZOOM * k * e
        elif self.move == "reveal":
            z = -REVEAL * k * (1 - motion.ease_out(t / self.arrival)) - 0.3 * ZOOM * k * (1 - e)
        elif self.move == "pan":
            dx = PAN * self.W * k * swing * depth
        elif self.move == "tilt":
            dy = TILT * self.H * k * swing * depth
        elif self.move == "orbit":                     # around the subject: what is behind and in front cross over
            dx = ORBIT * self.W * k * swing * (depth - self.depths[SUBJECT])
            deg = -ORBIT_DEGREES * k * self.side * (1 - motion.ease_out(t / self.arrival))      # read level
        return math.exp(depth * z), dx, dy, deg

    def _beat(self, t: float) -> float:
        return 1 + self.pulse * beat_scale(self.beats, t) if self.beats else 1.0

    def matrix(self, layer: str, t: float, depth: float | None = None) -> Affine:
        """Where the picture of a layer goes at `t`: (a, b, c, d, e, f), x' = a·x + b·y + c, y' = d·x + e·y + f.
        depth: another depth for something that lives on that layer (a particle)."""
        if self.still:
            return IDENTITY
        scale, dx, dy, deg = self._raw(self.depths[layer] if depth is None else depth, t)
        scale *= self.base[layer] * self._beat(t)
        c, s = scale * math.cos(math.radians(deg)), scale * math.sin(math.radians(deg))
        px, py = self.pivot
        return c, -s, px + dx - c * px + s * py, s, c, py + dy - s * px - c * py

    # ── the promises ─────────────────────────────────────────────────────────
    def _times(self) -> list[float]:
        return [self.dur * i / SAMPLES for i in range(SAMPLES + 1)] + [self.arrival]

    def _cover(self, layer: str, edges: set[str]) -> float:
        """The base scale at which the layer's own frame edges stay outside the picture during the move."""
        px, py = self.pivot
        need = 0.0
        for t in self._times():
            scale, dx, dy, deg = self._raw(self.depths[layer], t)
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            for x in (0.0, self.W):
                for y in (0.0, self.H):
                    qx, qy = x - px - dx, y - py - dy
                    ux, uy = c * qx + s * qy, -s * qx + c * qy          # from the middle, turned back
                    for edge, u, room in (("right", ux, self.W - px), ("left", -ux, px),
                                          ("bottom", uy, self.H - py), ("top", -uy, py)):
                        if edge in edges and room > 0:
                            need = max(need, (u + SOFT_EDGE) / (scale * room))
        return need

    def _keep(self, words: Box, safe: Box) -> float:
        """The largest base scale at which the box of the words stays inside `safe` during the move."""
        px, py = self.pivot
        most = math.inf
        beat = 1 + self.pulse * max((DOWNBEAT if d else BEAT for _, d in self.beats), default=0.0)
        for t in self._times():
            scale, dx, dy, deg = self._raw(self.depths[SUBJECT], t)
            scale *= beat
            c, s = scale * math.cos(math.radians(deg)), scale * math.sin(math.radians(deg))
            for x in (words[0], words[2]):
                for y in (words[1], words[3]):
                    ux, uy = c * (x - px) - s * (y - py), s * (x - px) + c * (y - py)
                    for u, room in ((ux, safe[2] - px - dx), (-ux, px + dx - safe[0]),
                                    (uy, safe[3] - py - dy), (-uy, py + dy - safe[1])):
                        if u > 0:
                            most = min(most, room / u)
        return most * 0.9998 if most < math.inf else most

    def _fit(self, words: Box | None, safe: Box, edges: set[str]) -> None:
        """The longest move, up to the one asked for, that keeps both promises. The subject is enlarged to cover
        the edges it is drawn up to; when that would cut the move short, its drawing is continued instead."""
        asked, beat = self.reach, self.pulse
        if words is not None:                          # words a template puts outside on purpose stay where they are
            safe = (min(safe[0], words[0]), min(safe[1], words[1]), max(safe[2], words[2]), max(safe[3], words[3]))

        def base_of(reach: float, cover: bool) -> float | None:
            self.reach = reach
            most = self._keep(words, safe) if words is not None else math.inf
            self.base[SUBJECT] = base = max(min(1.0, most), self._cover(SUBJECT, edges) if cover else 0.0)
            if not MIN_SCALE <= base <= most:
                return None
            return base if cover or not edges or self.margin(SUBJECT) <= MAX_LOOSE * min(self.W, self.H) else None

        def longest(cover: bool) -> float:             # -1: not even standing still
            if base_of(asked, cover) is not None:
                return asked
            if base_of(0.0, cover) is None:
                return -1.0
            low, high = 0, math.ceil(asked * 100)      # in fixed steps: the same limit whatever was asked
            while high - low > 1:
                mid = (low + high) // 2
                low, high = (mid, high) if base_of(mid / 100, cover) is not None else (low, mid)
            return low / 100

        def best(share: float) -> tuple[float, bool]:
            self.pulse = beat * share
            covered = longest(True)
            loose = longest(False) if edges and covered < asked else -1.0
            return (loose, False) if loose > covered else (covered, True)

        share, (reach, cover) = 1.0, best(1.0)
        if self.beats and reach < 0.5 * asked:         # the beat takes the room: it gives some of it to the move
            enough, low, high = 0.5 * best(0.0)[0], 0, 16
            while high - low > 1:
                mid = (low + high) // 2
                low, high = (mid, high) if best(mid / 16)[0] >= enough else (low, mid)
            if reach < enough:
                share, (reach, cover) = low / 16, best(low / 16)
        self.pulse = beat * share
        self.reach = max(reach, 0.0)
        self.base[SUBJECT] = base_of(self.reach, cover) or 1.0
        self.loose = () if cover else EDGES
        around = set(EDGES)
        for layer in (SCENERY, FOREGROUND):
            self.base[layer] = max(1.0, self._cover(layer, around))

    def margin(self, layer: str) -> int:
        """How many pixels beyond the frame the layer has to be drawn so the move never runs out of it."""
        if self.still:
            return 0
        out = 0.0
        for t in self._times():
            a, b, c, d, e, f = self.matrix(layer, t)
            det = a * e - b * d
            for x in (0.0, self.W):
                for y in (0.0, self.H):
                    ux, uy = (e * (x - c) - b * (y - f)) / det, (-d * (x - c) + a * (y - f)) / det
                    out = max(out, -ux, ux - self.W, -uy, uy - self.H)
        return int(math.ceil(out)) + 3 if out > 0.01 else 0


def apply(m: Affine, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[1] * y + m[2], m[3] * x + m[4] * y + m[5]
