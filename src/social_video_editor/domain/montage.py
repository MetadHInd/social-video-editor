"""Montage shots: many photos in a few seconds, on the beat (pure logic: what is on screen at each moment).

A plan shot {"type": "montage", "style": …, "photos": […], "beats": 8}:

  silhouette   one cut-out subject, lit and in focus, stays in front, the largest thing in the picture, while
               each photo comes in filling the whole back, out of focus, and then
               becomes a large paper print, sharp and in its own colors
  burst        full-frame photos, one per slice of a beat, each with a small push
  depth        one photo opened in two layers: the background moves less than its subject
  tunnel       a flight between hanging photos (3D)
  wheel        a big wheel whose cabins are the photos, over water (3D)

"words": [{"text": "NIGHT", "at": 1.2, "end": 2.4}] go BEHIND the subject when there is one (seconds of the
shot), "focus": [x, y] says where to look in a `depth` photo, "focuses" the same for each of "photos", "captions" what is written by hand on
the print of each one. A word moves like what it says (WORD_MOTIONS). "flicker": true changes their typeface on every
change of photo. The 3D styles need Blender; without it they are drawn as a burst (application/montage.py).
"""
from __future__ import annotations

import math

from .models import PlanError

STYLE_VERSIONS = {"tunnel": 2, "wheel": 2, "silhouette": 4, "burst": 1, "depth": 1}      # the same, for one style only (3D: data/blender/montage_scenes.py)
MONTAGE_VERSION = 8
STYLES = ("silhouette", "burst", "depth", "tunnel", "wheel")
STYLES_3D = ("tunnel", "wheel")
SUBJECT_STYLES = ("silhouette", "depth")
RATES = {"silhouette": 4.0, "burst": 2.0, "depth": 0.0, "tunnel": 0.0, "wheel": 0.0}   # photos per beat
MAX_CHANGES_PER_SECOND = 12.0
BEAT_SECONDS = 0.5                  # without music
SUBJECT_TALL, SUBJECT_WIDE = 0.78, 0.97      # height of a cut-out, and its width at most (shares of the frame)
WORD_IN, WORD_OUT = 0.07, 0.18      # seconds a word takes to come in and to leave

# The colors of the words and of the light of each time of day (sRGB). The photos keep their own colors.
LOOKS = {
    "day": {"ink": (255, 246, 226), "accent": (255, 186, 66), "glow": 0.12, "bloom": 0.06},
    "sunset": {"ink": (226, 34, 40), "accent": (255, 236, 205), "glow": 0.12, "bloom": 0.08},
    "neon": {"ink": (255, 62, 172), "accent": (140, 255, 96), "glow": 0.22, "bloom": 0.14},
}
FLICKER_FONTS = ("Impact", "Didot:2", "DIN Condensed Bold", "Bodoni 72:2", "Phosphate:1", "Rockwell:2", "SignPainter:0",
                 "Futura:4", "MarkerFelt:1", "Copperplate:2", "AmericanTypewriter:1", "Brush Script")


NEON = ((255, 62, 172), (140, 255, 96), (255, 160, 50), (90, 150, 255))       # edges and sparks of the 3D styles


def look_of(name: str | None) -> dict:
    if name not in LOOKS:
        raise PlanError(f"montage: unknown look '{name}'. Options: {', '.join(LOOKS)}")
    return LOOKS[name]


def check_shot(data: dict, index: int = 0) -> dict:
    """The shot's settings with their defaults; PlanError says what is wrong."""
    where = f"Shot {index} (montage)"
    style = data.get("style") or "burst"
    if style not in STYLES:
        raise PlanError(f"{where}: unknown style '{style}'. Options: {', '.join(STYLES)}")
    photos = data.get("photos") or []
    if not isinstance(photos, list) or not photos:
        raise PlanError(f"{where} needs a non-empty 'photos' list")
    look = data.get("look") or "day"
    if look not in LOOKS:
        raise PlanError(f"{where}: unknown look '{look}'. Options: {', '.join(LOOKS)}")
    if style == "silhouette" and not data.get("subject"):
        raise PlanError(f"{where}: the silhouette style needs a 'subject' (the photo whose subject is cut out)")
    words = []
    for w in data.get("words") or []:
        if not isinstance(w, dict) or not str(w.get("text") or "").strip():
            raise PlanError(f"{where}: every word needs a 'text' ({w!r})")
        words.append({**w, "text": str(w["text"]).strip(), "at": float(w.get("at", 0.0))})
    rate = data.get("rate", RATES[style])
    rates = [float(r) for r in (rate if isinstance(rate, (list, tuple)) else [rate, rate])]
    if len(rates) != 2 or min(rates) < 0:
        raise PlanError(f"{where}: 'rate' is photos per beat, a number or [at the start, at the end]")
    focus = data.get("focus")
    if focus is not None:
        if not isinstance(focus, (list, tuple)) or len(focus) != 2 or not all(0 <= float(x) <= 1 for x in focus):
            raise PlanError(f"{where}: 'focus' is [x, y], two shares of the photo from 0 to 1")
        focus = [float(x) for x in focus]
    return {"style": style, "photos": photos, "look": look, "words": words, "rate": rates,
            "flicker": bool(data.get("flicker")), "subject": data.get("subject"), "focus": focus,
            "captions": [None if c is None else str(c) for c in data.get("captions") or []],
            "focuses": [None if f is None else [float(f[0]), float(f[1])] for f in data.get("focuses") or []]}


def change_times(dur: float, beats: list[float], rate: list[float]) -> list[float]:
    """When a new photo comes in (0 first), `rate` = photos per beat going from its first to its second value.

    Every beat is cut in a whole number of equal slices, so the changes always meet again on the beat."""
    if max(rate) <= 0:
        return [0.0]
    inner = [b for b in sorted(beats) if 0.05 < b < dur - 0.02]
    step = (inner[-1] - inner[0]) / (len(inner) - 1) if len(inner) > 1 else BEAT_SECONDS
    marks = [0.0, *inner] if inner else [k * step for k in range(max(int(dur / step), 1))]
    out: list[float] = []
    for k, start in enumerate(marks):
        end = marks[k + 1] if k + 1 < len(marks) else dur
        r = rate[0] + (rate[1] - rate[0]) * start / max(dur, 1e-6)
        if r < 1 and k % max(int(round(1 / max(r, 1e-6))), 1):       # less than one per beat: some beats keep the photo
            continue
        n = max(int(round(r * (end - start) / step)), 1)
        n = max(min(n, int((end - start) * MAX_CHANGES_PER_SECOND)), 1)
        out += [start + (end - start) * i / n for i in range(n)]
    return [round(t, 4) for t in out if t < dur - 0.02] or [0.0]


def slot_at(times: list[float], t: float) -> int:
    """Index of the change on screen at t."""
    k = 0
    for i, start in enumerate(times):
        if t + 1e-6 >= start:
            k = i
    return k


def beat_pulse(t: float, beats: list[float], decay: float = 0.16) -> float:
    """1 on a beat, dying away in ~`decay` seconds."""
    past = [t - b for b in beats if b <= t + 1e-6]
    return math.exp(-min(past) / decay) if past else 0.0


def subject_size(ratio: float, aspect: float, edge_to_edge: bool) -> float:
    """Width (share of the frame) of a cut-out that is the largest thing in the picture, whatever its shape.

    ratio: width / height of the cut-out; aspect: of the frame; a group that goes from side to side of its photo is cut
    by the edges of the frame."""
    if edge_to_edge:
        return 1.05
    return min(SUBJECT_TALL * ratio / aspect, SUBJECT_WIDE)


def print_place(slot: int) -> tuple[float, float]:
    """How a print lies behind the subject: its middle (share of the frame's width) and its angle in degrees."""
    return (0.47, 0.53)[slot % 2], (3.5, -3.0, 4.5, -4.5, 2.5, -3.5)[slot % 6]


def focus_level(since: float, length: float) -> float:
    """0 while a photo fills the back, out of focus; 1 when it has become a print. It comes in on the beat and
    settles halfway to the next photo."""
    lasts = min(0.16, 0.35 * length)
    x = min(max((since - (0.5 * length - lasts)) / max(lasts, 1e-6), 0.0), 1.0)
    return 1 - (1 - x) ** 2.4


def word_level(word: dict, t: float, dur: float) -> float:
    """Opacity 0–1 of a word at t: it comes in at once and leaves softly."""
    start, end = word["at"], float(word.get("end") or dur)
    if t < start - 1e-6 or t > end:
        return 0.0
    return min((t - start) / WORD_IN + 0.35, 1.0) * min(max((end - t) / WORD_OUT, 0.0), 1.0)


WORD_MOTIONS = {                       # what a word says → how its letters move
    "shine": ("shine", "shining", "light", "lights", "glow", "gold", "brilla", "brillar", "luz", "luces", "oro"),
    "stars": ("night", "nights", "star", "stars", "moon", "sky", "dream", "noche", "noches", "estrella", "estrellas", "luna", "cielo"),
    "dance": ("dance", "dancing", "party", "music", "baila", "bailar", "bailando", "fiesta", "música"),
    "rise": ("begin", "begins", "rise", "up", "sun", "start", "morning", "empieza", "comienza", "sube", "sol", "mañana"),
    "heart": ("feel", "touch", "love", "heart", "kiss", "siento", "sentir", "amor", "corazón", "beso"),
    "open": ("look", "eyes", "see", "open", "mira", "mirar", "ojos", "ver", "abre"),
}
LETTER_LATE = 0.018                    # seconds between one letter and the next


def word_motion(text: str) -> str:
    """How a word moves: a key of WORD_MOTIONS, or "land" for any other."""
    plain = text.casefold().strip(" .,!?¡¿'\"")
    return next((m for m, said in WORD_MOTIONS.items() if plain in said), "land")


def letter_pose(motion: str, j: int, age: float, phase: float) -> tuple[float, float, float, float]:
    """(down, degrees, stretch, opacity) of letter j of a word `age` seconds old; down in heights of the word.

    phase: beats since the first one (2.5 = halfway from the third to the fourth)."""
    late = age - j * LETTER_LATE
    if motion == "open":                                              # an eyelid: all at once, from a line
        return 0.0, 0.0, 1 - 0.94 * math.exp(-max(age, 0.0) / 0.05), 1.0
    if late < 0:
        return 0.0, 0.0, 1.0, 0.0
    still = math.exp(-late / 0.045)
    level = min(late / 0.05 + 0.3, 1.0)
    if motion == "rise":
        return 0.55 * still, 0.0, 1.0, level
    if motion == "dance":
        sway = math.cos(math.pi * phase) * (1 if j % 2 else -1)
        return 0.055 * sway - 0.10 * still, 3.2 * sway, 1.0, level
    return -0.16 * still, 0.0, 1.0, level


def heart(age: float) -> float:
    """How much larger a word is while its heart beats: twice, close together, every 0.93 s."""
    a = age % 0.93
    return 0.07 * math.exp(-a / 0.07) + (0.05 * math.exp(-(a - 0.20) / 0.08) if a >= 0.20 else 0.0)


def beat_phase(t: float, beats: list[float]) -> float:
    """Beats since the first one, with its fraction."""
    step = (beats[-1] - beats[0]) / (len(beats) - 1) if len(beats) > 1 else BEAT_SECONDS
    return (t - (beats[0] if beats else 0.0)) / max(step, 1e-6)


MONTHS = {"es": "ene feb mar abr may jun jul ago sep oct nov dic".split(), "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()}


def caption_of(place: str | None, taken: str | None, language: str = "es") -> str | None:
    """What is written on a print: "Lisboa, 14 may" ("Lisbon, May 14"). None: nothing is known about it."""
    day = None
    try:
        month, number = int(str(taken)[5:7]), int(str(taken)[8:10])
        name = MONTHS.get(language[:2], MONTHS["en"])[month - 1]
        day = f"{number} {name}" if language[:2] == "es" else f"{name} {number}"
    except (ValueError, IndexError):
        pass
    return ", ".join(x for x in (place, day) if x) or None


WORD_PLACES = (0.40, 0.33, 0.26, 0.20, 0.15)      # heights tried for a word behind a subject (share of the frame)
HIDDEN_MAX = 0.30                                 # more of it covered than this: it cannot be read


def word_place(hidden: list[float]) -> int:
    """Which of the places tried a word takes, from the share of it the subject covers at each one: the first
    that can be read, else the least covered."""
    return next((i for i, h in enumerate(hidden) if h <= HIDDEN_MAX), min(range(len(hidden)), key=lambda i: hidden[i]))


def words_at(words: list[dict], t: float, dur: float) -> list[tuple[int, float]]:
    """[(index, level)] of the words on screen."""
    return [(i, a) for i, w in enumerate(words) if (a := word_level(w, t, dur)) > 0]


def wanted_photos(shot: dict, dur: float, beats: list[float]) -> int:
    """How many photos the shot has time to show."""
    s = check_shot(shot)
    return len(change_times(dur, beats, s["rate"])) if s["style"] in ("silhouette", "burst") else len(s["photos"])
