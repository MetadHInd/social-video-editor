"""Real footage under a graphic: a video or a photo in the PLACE behind the things, never instead of the things.

Pure rules, no files and no drawing: what a graphic asks for (`backdrop`), how the picture is toned with the colors of
the theme, how much of it is seen at each point of the frame (less at the edges, less where the floor of the scene is,
least behind the words) and whether the words are still read over it. That last part is measured, not assumed: the
contrast of every word against the composed picture, over several moments of the footage, is compared with the one it
has over the plain place, and the shade behind the words grows until it holds (`Shares.settle`).

A graphic asks for it with `backdrop`: a file ("street.mp4", a photo), {"footage": file}, {"broll": "city at night"}
(found by `sve broll`), "footage" (one of the project's own) or "none". adapters/skia/backing.py reads and blends it.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from ..models import PlanError
from .camera import number
from .colors import mix
from .probe import Box, ProbeCanvas
from .theme import is_light

PROJECT, NOTHING = "footage", "none"           # the values of `backdrop` that are not a file
OFF = {"none", "no", "false", "off", "0", "-", "place", ""}
KEYS = {"footage", "broll", "start", "focus_x", "focus_y", "auto"}
MOVING = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".gif", ".mpg", ".mpeg", ".ts", ".ogv")
STILLS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif")

READ, READ_LARGE = 4.5, 3.0           # contrast letters need, and very large ones (WCAG AA)…
HARDEST = 3                # moments of the footage looked at again while the shade of a word grows…
SKIM = 1500                # …chosen with about this many of the pixels behind it
OUTLINE = 0.05             # an outline this thick (share of the size of the letters) is enough to read them on anything
LARGE = 96.0               # px at 1080 from which letters are very large
PLENTY = 7.0               # …and the one past which more is not read better (AAA): the plain place may have 15
SHADE, SHADE_MOST = 0.30, 0.94        # how much shade the words have at least and at most
SHADE_STEP = 0.07
WORST = 4                  # percentile of the contrast under a word that counts: its worst pixels, not one speck
SLOWEST = 0.5              # a clip that is too short is played slower, at most to this…
CROSS = 0.7                # …and then goes round, each pass dissolving into the next (seconds)


# ── what is asked for ────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Ask:
    """What a graphic wants behind it."""

    file: str = ""
    query: str = ""
    project: bool = False                       # any footage of the project
    start: float | None = None                  # seconds into the clip (None: from its beginning)
    focus: tuple[float | None, float | None] = (None, None)    # what the crop keeps in the middle (None: found by its detail)
    auto: bool = False                          # chosen by the engine: nobody wrote it on this graphic


def asked(spec: dict) -> Ask | None:
    """What the keys `backdrop` and `backdrop_query` of a graphic ask for; None: the normal place."""
    value, query = spec.get("backdrop"), str(spec.get("backdrop_query") or "").strip()
    if value is None or value is True:
        return Ask(query=query) if query else Ask(project=True) if value else None
    if value is False:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in OFF:
            return Ask(query=query) if query and not text else None
        return Ask(project=True, query=query) if text.lower() == PROJECT else Ask(file=text, query=query)
    if not isinstance(value, dict):
        raise PlanError(f"backdrop: a file, 'footage', 'none', {{footage: file}} or {{broll: \"what to look for\"}}, not {value!r}")
    unknown = sorted(str(k) for k in value if str(k) not in KEYS and not str(k).startswith("_"))
    if unknown:
        raise PlanError(f"backdrop: unknown key '{unknown[0]}'. Options: footage (a file), broll (what to look for), start, focus_x, focus_y")
    file, query = str(value.get("footage") or "").strip(), str(value.get("broll") or query).strip()
    if not file and not query:
        raise PlanError("backdrop: it needs 'footage' (a file) or 'broll' (what to look for)")

    def share(key: str) -> float | None:
        return None if value.get(key) in (None, "") else number(value[key], f"backdrop {key}", 0, 1)

    start = None if value.get("start") in (None, "") else number(value["start"], "backdrop start", 0, hint=" of seconds")
    return Ask(file, query, False, start, (share("focus_x"), share("focus_y")), bool(value.get("auto")))


def with_file(spec: dict, file: str, **more) -> dict:
    """The spec with that file behind it; what was asked for (its words, its start) stays."""
    ask = asked(spec) or Ask()
    value = {"footage": file, **({"broll": ask.query} if ask.query else {}), **({"start": ask.start} if ask.start is not None else {}),
             **{k: v for k, v in zip(("focus_x", "focus_y"), ask.focus) if v is not None}, **({"auto": True} if ask.auto else {}),
             **{k: v for k, v in more.items() if v is not None}}
    return {**{k: v for k, v in spec.items() if k != "backdrop_query"}, "backdrop": value}


def without(spec: dict) -> dict:
    return {k: v for k, v in spec.items() if k not in ("backdrop", "backdrop_query")}


def is_moving(file: str) -> bool:
    return str(file).lower().endswith(MOVING)


def is_footage(file: str) -> bool:
    """Whether a file name is one of a video or a photo."""
    return str(file).lower().endswith(MOVING + STILLS)


@dataclass(frozen=True)
class Look:
    """The theme's `backdrop`: how footage is treated."""

    footage: bool = True
    tint: float = 0.15        # 0: its own colors · 1: only the theme's
    strength: float = 0.9     # how much of it is seen where nothing else is
    blur: float = 4.0          # px at 1080
    zoom: float = 0.07         # how much it grows while it is on screen
    vignette: float = 0.5
    floor: float = 0.05        # how much of it shows on the floor of the scene


def look_of(theme: dict) -> Look:
    """PlanError when a value is not a number in its range."""
    given = theme.get("backdrop") or {}
    unknown = sorted(set(map(str, given)) - set(Look.__dataclass_fields__))
    if unknown:
        raise PlanError(f"theme backdrop: unknown key '{unknown[0]}'. Options: {', '.join(Look.__dataclass_fields__)}")
    most = {"blur": 40.0, "zoom": 0.4}
    out = {k: number(v, f"theme backdrop.{k}", 0, most.get(k, 1.0)) for k, v in given.items() if k != "footage" and v is not None}
    on = given.get("footage", True)
    return Look(footage=on is not False and str(on).strip().lower() not in OFF, **out)


@dataclass(frozen=True)
class Footage:
    """What is behind one graphic."""

    file: str
    start: float = 0.0
    focus: tuple[float | None, float | None] = (None, None)
    look: Look = Look()

    @property
    def moving(self) -> bool:
        return is_moving(self.file)


def of_scene(scene) -> tuple[Footage | None, str]:
    """(the footage behind a scene, what to tell the user when it asked for one and will not have it)."""
    look, ask = look_of(scene.st.theme), asked(scene.spec)
    if ask is None:
        return None, ""
    quiet = ask.auto or ask.project
    if scene.overlay:
        return None, "" if quiet else "it is drawn over the video, it has no place behind it: its backdrop is ignored"
    if not scene.takes_footage():
        return None, "" if quiet else "it draws the whole frame itself: its backdrop is ignored"
    if not look.footage:
        return None, "" if quiet else "the theme turns footage off (backdrop.footage: false): its backdrop is ignored"
    if not ask.file:
        if ask.query:
            return None, f"no clip yet for its backdrop “{ask.query}”: drawn over its normal place (run `sve broll <project>`)"
        return None, "no footage in the project to put behind it: drawn over its normal place"
    known = scene.st.clip(ask.file) if is_moving(ask.file) else scene.st.photo(ask.file)
    if known is None:
        raise PlanError(f"backdrop: not found or not a readable video or photo: {ask.file}")
    return Footage(ask.file, ask.start or 0.0, ask.focus, look), ""


# ── time ─────────────────────────────────────────────────────────────────────
class Moment(NamedTuple):
    """What is seen at an instant: second `at` of the clip (pass number `lap`) and, while one pass dissolves into the next,
    second `before` of the pass before it, `mix` of the way (1: only `at`)."""

    at: float
    lap: int = 0
    before: float | None = None
    mix: float = 1.0


@dataclass(frozen=True)
class Timing:
    """How a clip of `length` seconds fills `dur` seconds from `start` on, without a jump: as it is; from a little earlier; slower;
    or slower and round again, each pass dissolving into the next."""

    start: float
    speed: float
    lap: float = math.inf      # seconds from one pass to the next
    cross: float = 0.0         # seconds two of them are seen at once

    def moment(self, t: float) -> Moment:
        if self.lap == math.inf:
            return Moment(self.start + t * self.speed)
        k = max(int(math.floor(t / self.lap + 1e-9)), 0)
        u = t - k * self.lap
        at = self.start + u * self.speed
        if k == 0 or u >= self.cross:
            return Moment(at, k)
        p = u / self.cross
        return Moment(at, k, self.start + (u + self.lap) * self.speed, p * p * (3 - 2 * p))


def timing(length: float, start: float, dur: float) -> Timing:
    start = min(max(start, 0.0), max(length - 0.05, 0.0))
    if length - start >= dur:
        return Timing(start, 1.0)
    start = max(length - dur, 0.0)
    left = max(length - start, 1e-3)
    if left >= dur * SLOWEST:
        return Timing(start, min(left / dur, 1.0))
    speed = max(SLOWEST, 0.7) if left < 1.0 else SLOWEST
    whole = left / speed
    cross = min(CROSS, whole / 3)
    return Timing(start, speed, whole - cross, cross)


# ── tone ─────────────────────────────────────────────────────────────────────
class Tones(NamedTuple):
    dark: str                  # what the dark parts of the footage become…
    bright: str                # …and the bright ones
    shade: str                 # what is behind the words: what they are read on best
    edge: str                  # what the vignette goes to


def tones(theme: dict) -> Tones:
    c = theme["colors"]
    bg, tint, paper = c["bg"], c["ghost_a"], c["paper"]
    if is_light(theme):
        return Tones(mix(bg, tint, 0.42), mix(bg, "#FFFFFF", 0.7), mix(bg, "#FFFFFF", 0.55), mix(bg, tint, 0.16))
    return Tones(mix(bg, tint, 0.16), mix(mix(tint, paper, 0.64), bg, 0.20), mix(bg, tint, 0.05), mix(bg, tint, 0.06))


def rgb(color: str) -> np.ndarray:
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


GRAY = np.array([0.299, 0.587, 0.114], np.float32)


def matrix(samples: np.ndarray, theme: dict, look: Look) -> np.ndarray:
    """The 3 × 4 matrix (RGB 0-255 → RGB 0-255) that tones the footage: its light evened out (a white desk and a street at night
    both end near the middle: one matrix for the whole clip, so nothing pumps), then between the two tones of the theme,
    keeping some of its own color."""
    gray = (samples.reshape(-1, 3).astype(np.float32) @ GRAY) / 255
    low, mid, high = (float(x) for x in np.percentile(gray, (4, 50, 96)))
    light = is_light(theme)
    aim = 0.62 if light else 0.40
    to = mid + (aim - mid) * (0.75 if (mid > aim) != light else 0.4)       # the side that would hide the words is corrected more
    gain = min(max(0.62 / max(high - low, 0.05), 0.72), 1.5)
    t = tones(theme)
    own = 1 - look.tint
    plain = 0.75 * own                                                     # the less it is tinted, the less blue its grays are: skin stays skin
    dark, bright = (c * (1 - plain) + float(c @ GRAY) * plain for c in (rgb(t.dark), rgb(t.bright)))
    duo = np.outer((bright - dark) / 255, GRAY)                            # gray → between the two tones
    keep = np.eye(3, dtype=np.float32) - np.outer(np.ones(3), GRAY)        # what is not gray in a color
    m = duo * gain + keep * own * min(max(gain, 0.85), 1.1)
    shift = dark + (bright - dark) * (to - mid * gain)
    return np.concatenate([m, shift[:, None]], axis=1).astype(np.float32)


# ── words ────────────────────────────────────────────────────────────────────
class Word(NamedTuple):
    text: str
    box: Box                       # pixels of the frame
    colors: tuple[str, ...]        # of its letters (of a gradient, the one in the middle)
    size: float                    # its letters
    edged: bool = False            # they have a thick outline of their own, that tells them apart from anything


class _Reader(ProbeCanvas):
    """Finds the words that lie straight on the place: not those on a card, a sign or a solid drawn before them."""

    def __init__(self, W, H, measure):
        super().__init__(W, H, measure)
        self._solid: list[np.ndarray] = []                    # polygons that hide what is behind them
        self._outlines: dict = {}                             # letters drawn as a path: place → Word (the last fill is their face)
        self._written: list[Word] = []
        self._covered: set[tuple] = set()
        self._edged: set[tuple] = set()                       # (text, color of its outline)

    def _covers(self, path, alpha) -> None:
        if alpha * self._alpha < 0.85 or not path or not path.cmds:
            return
        pts = _outline(path)
        if len(pts) >= 3:
            q = self._m @ pts.T
            self._solid.append((q[:2] / q[2]).T)

    def _hidden(self, box: Box) -> bool:
        x0, y0, x1, y1 = box
        dx, dy = 0.06 * (x1 - x0), 0.2 * (y1 - y0)
        pts = [(x0 + dx, y0 + dy), (x1 - dx, y0 + dy), (x1 - dx, y1 - dy), (x0 + dx, y1 - dy), ((x0 + x1) / 2, (y0 + y1) / 2)]
        return any(all(_inside(p, x, y) for x, y in pts) for p in self._solid)

    def _letters(self, path, colors, alpha) -> bool:
        kind = path is not None and path.native
        if not isinstance(kind, tuple) or kind[0] != "text":
            return False
        _, text, x, y, font, size = kind
        if alpha * self._alpha >= 0.6 and str(text).strip():
            w = self.measure(text, font, size)
            box = self._box(x + path.dx, y + path.dy - 0.76 * size, x + path.dx + w, y + path.dy + 0.2 * size)
            size *= _scale(self._m)
            # (the side of thick letters is the same word a little further: its face, the last one drawn, is what is read)
            key = next((k for k in self._outlines if k[0] == text and math.dist(k[1:], box[:2]) < 0.8 * size), (text, *box[:2]))
            before = self._outlines.get(key)
            hidden = before is None and self._hidden(box) or before is not None and before[1]
            self._outlines[key] = (Word(text, box, tuple(colors), size), hidden)
        return True

    def stroke(self, path, color, width, *args, **kwargs):
        super().stroke(path, color, width, *args, **kwargs)
        kind = path is not None and path.native
        if isinstance(kind, tuple) and kind[0] == "text" and width >= OUTLINE * kind[5]:
            self._edged.add((kind[1], color))

    def fill(self, path, color, alpha=1.0):
        super().fill(path, color, alpha)
        if not self._letters(path, (color,), alpha):
            self._covers(path, alpha)

    def fill_linear(self, path, start, end, stops, alpha=1.0):
        super().fill_linear(path, start, end, stops, alpha)
        if not self._letters(path, [stops[len(stops) // 2][1]], alpha):
            self._covers(path, alpha * min(a for *_, a in stops))

    def fill_radial(self, path, center, radius, stops, alpha=1.0):
        super().fill_radial(path, center, radius, stops, alpha)
        if not self._letters(path, [stops[len(stops) // 2][1]], alpha):
            self._covers(path, alpha * min(a for *_, a in stops))

    def image(self, file, x, y, w, h, alpha=1.0):
        super().image(file, x, y, w, h, alpha)
        self._covers(_rect(x, y, w, h), alpha)

    def text(self, text, x, y, font, size, color, alpha=1.0):
        super().text(text, x, y, font, size, color, alpha)
        if alpha * self._alpha >= 0.6 and str(text).strip():
            box = self._box(x, y - 0.76 * size, x + self.measure(text, font, size), y + 0.2 * size)
            if self._hidden(box):
                self._covered.add((text, (color,)))
            else:
                self._written.append(Word(text, box, (color,), size * _scale(self._m)))

    def words(self) -> list[Word]:
        found = [*self._written, *(w for w, hidden in self._outlines.values() if not hidden)]
        return [w._replace(edged=any(text == w.text and contrast(luminance(rgb(edge)), w.colors) >= READ for text, edge in self._edged)) for w in found]

    def on_things(self) -> set[tuple]:
        """The words (text, colors) that are read on something solid."""
        return {(w.text, w.colors) for w, hidden in self._outlines.values() if hidden} | self._covered


def _outline(path) -> np.ndarray:
    """The points of a closed path (n × 3), its curves followed."""
    out: list[tuple[float, float]] = []
    for c in path.cmds:
        if len(c) < 3:
            continue
        if len(c) > 3 and out:
            a, pts = out[-1], [*zip(c[1::2], c[2::2])]
            for p in (0.25, 0.5, 0.75):
                q = [a, *pts]
                while len(q) > 1:
                    q = [(u[0] + (v[0] - u[0]) * p, u[1] + (v[1] - u[1]) * p) for u, v in zip(q, q[1:])]
                out.append(q[0])
        out.append((c[-2], c[-1]))
    return np.array([[x + path.dx, y + path.dy, 1.0] for x, y in out], float)


def _rect(x, y, w, h):
    from .paths import rect

    return rect(x, y, w, h)


def _scale(m: np.ndarray) -> float:
    return math.sqrt(abs(m[0, 0] * m[1, 1] - m[0, 1] * m[1, 0])) if abs(m[2, 2]) > 1e-9 else 1.0


def _inside(poly: np.ndarray, x: float, y: float) -> bool:
    a, b = poly, np.roll(poly, -1, axis=0)
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return bool(np.count_nonzero(cross & (x < at)) % 2)


def words_on(scene) -> list[Word]:
    """The words of a scene that are read straight on its place, wherever they are from the moment they come in."""
    st, out, carried = scene.st, {}, set()
    for t in sorted({0.25 * scene.settle, 0.6 * scene.settle, scene.settle, (scene.settle + scene.dur) / 2, max(scene.dur - 0.04, 0.0)}):
        cv = _Reader(st.W, st.H, st.measure)
        scene.draw(cv, t)
        if t >= scene.settle:                               # (its plate may come after it: what counts is how it ends)
            carried |= cv.on_things()
        for w in cv.words():
            x0, y0, x1, y1 = max(w.box[0], 0.0), max(w.box[1], 0.0), min(w.box[2], st.W), min(w.box[3], st.H)
            if x1 - x0 < 2 or y1 - y0 < 2:
                continue
            step = max(st.px(12), 0.25 * w.size)            # (a word that moves is a few places, not one per frame)
            out[(w.text if t >= scene.settle else "", w.colors, *(round(v / step) for v in (x0, y0, x1, y1)))] = w._replace(box=(x0, y0, x1, y1))
    found = sorted((w for w in out.values() if (w.text, w.colors) not in carried), key=lambda w: (w.box[0] - w.box[2]) * (w.box[3] - w.box[1]))
    words: list[Word] = []
    for w in found:                                         # (one inside another of its kind is read when that one is)
        if not any(w.colors == k.colors and w.edged == k.edged and w.size >= 0.9 * k.size and _within(w.box, k.box, st.px(6)) for k in words):
            words.append(w)
    return words


def _within(a: Box, b: Box, spare: float) -> bool:
    return a[0] >= b[0] - spare and a[1] >= b[1] - spare and a[2] <= b[2] + spare and a[3] <= b[3] + spare


# ── how well they are read ───────────────────────────────────────────────────
_LINEAR = np.array([(v / 255) / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in range(256)], np.float32)
_EYE = np.array([0.2126, 0.7152, 0.0722], np.float32)


def luminance(pixels: np.ndarray) -> np.ndarray:
    """Relative luminance (WCAG) of RGB pixels 0-255."""
    return _LINEAR[np.clip(np.rint(pixels), 0, 255).astype(np.uint8)] @ _EYE


def contrast(light: np.ndarray, colors: Sequence[str]) -> float:
    """How well letters of these colors are read on pixels of this luminance: at their worst, but for a few specks."""
    worst = math.inf
    for color in colors:
        own = float(luminance(rgb(color)))
        c = (np.maximum(light, own) + 0.05) / (np.minimum(light, own) + 0.05)
        worst = min(worst, float(np.percentile(c, WORST)))
    return worst


class Reading(NamedTuple):
    """How a word is read: over the footage, over the plain place, what was asked for, and the shade it took."""

    word: Word
    footage: float
    place: float
    asked: float
    shade: float


# ── how much is seen where ───────────────────────────────────────────────────
class Shares:
    """How much of each point of the frame is footage (`footage`), the scene's own place (`place`), the shade behind the words
    (`shade`) and the dark of the edges (`edge`): four pictures h × w that add up to 1.

    size: (w, h) of those pictures; box: the part of the frame they cover (x0, y0, x1, y1, a little more than all of it when
    the camera needs a margin); horizon: where the floor of the scene starts (None: it has none); under: how much of the place is
    seen through the footage where there is no floor."""

    def __init__(self, size: tuple[int, int], box: Box, W: int, H: int, look: Look, horizon: float | None, words: list[Word],
                 focus: tuple[float, float] | None = None, under: float = 0.0):
        self.w, self.h = size
        self.under = under
        self.look, self.words = look, words
        self.unit = min(W, H) / 1080
        self.k = self.w / (box[2] - box[0])                       # pixels of these pictures per pixel of the frame
        self.x0, self.y0 = box[:2]
        ys = (np.arange(self.h, dtype=np.float32) + 0.5) / self.k + box[1]
        xs = (np.arange(self.w, dtype=np.float32) + 0.5) / self.k + box[0]
        self.floor = np.zeros((self.h, self.w), np.float32)
        seat = np.zeros_like(self.floor)
        if horizon is not None and horizon < H + 200 * self.unit:
            self.floor += _smooth((ys - horizon) / (9 * self.unit) + 1.4)[:, None]
            seat += (0.45 * np.exp(-np.maximum(horizon - ys, 0) / (75 * self.unit)) * (ys < horizon))[:, None]       # the wall darkens where it meets the floor
        cx, cy = focus or (W / 2, H / 2)
        cx, cy = 0.5 * cx + 0.25 * W, 0.4 * cy + 0.3 * H
        far = np.sqrt(((xs[None, :] - cx) / (0.78 * W)) ** 2 + ((ys[:, None] - cy) / (0.78 * H)) ** 2)
        dim = look.vignette * _smooth((far - 0.35) / 0.75)
        self.dim = 1 - (1 - dim) * (1 - seat)
        self.levels = [SHADE] * len(words)
        self.spots = [self._spot(w) for w in words]
        self._masks = [self._mask(w) for w in words]
        self.readings: list[Reading] = []
        self._share()

    def _spot(self, word: Word) -> tuple[slice, slice]:
        """Where a word is in these pictures (with the room the camera may move it)."""
        pad = 10 * self.unit
        x0, y0, x1, y1 = word.box
        a, b = int((x0 - pad - self.x0) * self.k), int(math.ceil((x1 + pad - self.x0) * self.k))
        c, d = int((y0 - pad - self.y0) * self.k), int(math.ceil((y1 + pad - self.y0) * self.k))
        a, c = min(max(a, 0), self.w - 1), min(max(c, 0), self.h - 1)
        return slice(c, max(min(d, self.h), c + 1)), slice(a, max(min(b, self.w), a + 1))

    def _mask(self, word: Word) -> np.ndarray:
        """The shape of the shade behind a word: 1 on it, 0 where it ends."""
        x0, y0, x1, y1 = word.box
        out = []
        for a, b, start, n, soft in ((y0, y1, self.y0, self.h, 210.0), (x0, x1, self.x0, self.w, 300.0)):
            at = (np.arange(n, dtype=np.float32) + 0.5) / self.k + start
            away = np.maximum(np.maximum(a - 8 * self.unit - at, at - b - 8 * self.unit), 0.0)
            out.append(away / (soft * self.unit))
        return 1 - _smooth(np.sqrt(out[0][:, None] ** 2 + out[1][None, :] ** 2))         # round corners: no box is seen

    def _share(self) -> None:
        clear = np.ones((self.h, self.w), np.float32)             # what several shades leave between them: they melt into one
        most = np.zeros_like(clear)
        for mask, level in zip(self._masks, self.levels):
            spot = level * mask
            most = np.maximum(most, spot)
            clear *= 1 - 0.35 * spot
        shade = np.minimum(np.maximum(most, 1 - clear), SHADE_MOST)
        wall = 1 - self.floor
        seen = max(self.look.strength - self.under, 0.0) * wall + self.look.floor * self.floor
        self.footage = seen * (1 - shade) * (1 - self.dim * wall)
        self.shade = shade * wall + 0.0
        self.place = self.floor * (1 - self.look.floor * (1 - shade)) + wall * self.under * (1 - shade) * (1 - self.dim)
        self.edge = np.maximum(1 - self.footage - self.shade - self.place, 0.0)

    def compose(self, toned: np.ndarray, place: np.ndarray, tone: Tones, glow: np.ndarray | None = None, spot=(slice(None), slice(None))) -> np.ndarray:
        """The picture behind the things (float RGB; only its part `spot`) from the toned footage and the scene's place, h × w × 3."""
        share = self.place[spot][..., None]
        out = (toned[spot] * self.footage[spot][..., None] + place[spot] * share + rgb(tone.shade) * self.shade[spot][..., None]
               + rgb(tone.edge) * self.edge[spot][..., None])
        return np.clip(out if glow is None else out + glow[spot] * (1 - share), 0, 255)

    def _read(self, i: int, sample: np.ndarray, place: np.ndarray, tone: Tones, glow, skim: bool = False) -> float:
        spot = self.spots[i]
        if skim:
            step = max(int(math.sqrt((spot[0].stop - spot[0].start) * (spot[1].stop - spot[1].start) / SKIM)), 1)
            spot = slice(spot[0].start, spot[0].stop, step), slice(spot[1].start, spot[1].stop, step)
        return contrast(luminance(self.compose(sample, place, tone, glow, spot)), self.words[i].colors)

    def settle(self, samples: Sequence[np.ndarray], place: np.ndarray, plain: np.ndarray, tone: Tones,
               glow: np.ndarray | None = None) -> list[Reading]:
        """Strengthens the shade behind each word until it is read over every sample as well as over the plain place (as far as
        PLENTY), and at least at READ; SHADE_MOST is the limit. plain: the place as it is without footage, with its lights."""
        if not self.words:
            return []
        light = luminance(plain)
        before = [contrast(light[spot], w.colors) for spot, w in zip(self.spots, self.words)]
        need = []
        for spot, w, b in zip(self.spots, self.words, before):
            least = READ_LARGE if w.size >= LARGE * self.unit else READ
            on_floor = float(self.floor[spot].mean()) > 0.3               # (what is behind it is the scene's own: as good as there)
            if w.edged and b < READ_LARGE:                                 # (only its outline tells it apart, here as over the place)
                need.append(0.0)
                continue
            need.append(min(b, PLENTY) if on_floor or w.edged else max(min(b, PLENTY), least))
        # the moments of the footage each word is read worst over: the shade grows until it is read there
        hard = []
        for i in range(len(self.words)):
            every = [self._read(i, x, place, tone, glow, skim=True) for x in samples]
            hard.append(sorted(range(len(samples)), key=every.__getitem__)[:HARDEST])
        now = [0.0] * len(self.words)
        weak = list(range(len(self.words)))
        for _ in range(2 * int((SHADE_MOST - SHADE) / SHADE_STEP) + 4):
            for i in weak:                                  # (the ones that were read already only gain from more shade)
                now[i] = min(self._read(i, samples[j], place, tone, glow) for j in hard[i])
            weak = [i for i in weak if now[i] < need[i] * 1.02 and self.levels[i] < SHADE_MOST]
            if not weak:
                break
            for i in [i for i in weak if float(self.floor[self.spots[i]].mean()) <= 0.9] or weak:
                short = min(max((need[i] * 1.02 - now[i]) / max(need[i], 1.0) * 3, 1.0), 3.0)
                self.levels[i] = min(self.levels[i] + SHADE_STEP * short, SHADE_MOST)
            self._share()
        now = [min(self._read(i, samples[j], place, tone, glow) for j in hard[i]) for i in range(len(self.words))]
        self.readings = [Reading(*x) for x in zip(self.words, now, before, need, self.levels)]
        return self.readings


def _smooth(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


# ── the project's own footage ────────────────────────────────────────────────
def spoken_words(spec: dict) -> set[str]:
    """The words a graphic says, to find the footage that goes with them."""
    from ..footage import words

    said = [str(spec.get(k) or "") for k in ("title", "text", "label", "name", "items", "nodes", "data", "caption", "kicker", "query", "said")]
    return {w for w in words(" ".join(said)) if len(w) > 3}


def share_out(graphics: Sequence[set[str]], files: Sequence[tuple[str, set[str]]]) -> list[int]:
    """Which file goes behind each graphic (its words) → positions in `files` (a file, the words it was found with): the one that
    shares most words with it; among equals the least seen, and never the one before it while there is another."""
    seen, out = [0] * len(files), []
    for said in graphics:
        last = out[-1] if out else -1
        best = max(range(len(files)), key=lambda i: (i != last, len(said & files[i][1]) - seen[i] * 0.6, -i))
        seen[best] += 1
        out.append(best)
    return out
