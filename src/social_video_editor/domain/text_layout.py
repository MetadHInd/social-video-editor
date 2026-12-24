"""Timing of on-screen text (Composite pattern); the Pillow adapter draws the images.

    Layer                       composite: everything shown over the video
      ├── Caption               leaf: one auto-subtitle image (word highlighted), optional pop
      └── Card                  composite: a plan text, positioned on screen
            ├── TextElement     title units, revealed one by one ("typewriter") or all at once
            └── TextElement     optional description, typed after the title

Every node answers cuts() (instants where the picture changes) and state(t) (what is visible),
recursively. The layer turns the cuts into a list of still frames with their durations.
Also here: auto-subtitle grouping, text style resolution and the .srt format.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import NamedTuple

POP = [(0.0, 0.80), (1 / 30, 1.10), (3 / 30, 1.0)]   # pop-in animation: (offset, scale)
BLINK = 0.38                                          # cursor blink period after typing
TYPE_START = 0.04                                     # typing starts this long after the text appears
DESC_PAUSE = 0.14                                     # pause between title and description

# keys a plan text may use to override its style
STYLE_OVERRIDES = ("size", "color", "background", "x", "y", "uppercase", "max_width", "font",
                   "desc_font", "desc_color")


class CardState(NamedTuple):
    key: str
    title: int            # visible title units
    description: int      # visible description units
    cursor: str | None    # "t" (after the title), "d" (after the description) or None


class LayoutNode(ABC):
    def children(self) -> list[LayoutNode]:
        return []

    def walk(self) -> Iterator[LayoutNode]:
        yield self
        for c in self.children():
            yield from c.walk()

    def cuts(self) -> set[float]:
        out: set[float] = set()
        for c in self.children():
            out |= c.cuts()
        return out


class TextElement(LayoutNode):
    """A run of visible units; with reveal times it is typed one unit at a time."""

    def __init__(self, units: list[str], reveal_times: list[float] | None = None):
        self.units, self.reveal_times = list(units), reveal_times

    @property
    def n(self) -> int:
        return len(self.units)

    def state(self, t: float) -> int:
        """Number of visible units at time t."""
        if self.reveal_times is None:
            return self.n
        return sum(1 for x in self.reveal_times if x <= t)

    def cuts(self) -> set[float]:
        return set(self.reveal_times or [])

    def keystrokes(self) -> list[float]:
        """One keystroke per typed unit that is not a space."""
        if self.reveal_times is None:
            return []
        return [t for t, u in zip(self.reveal_times, self.units) if u != " "]


class OnScreen(LayoutNode):
    """Something shown between start and end, centered at (x, y) pixels, optionally popping in."""

    def __init__(self, key: str, start: float, end: float, x: float, y: float, pop: bool):
        self.key, self.start, self.end, self.x, self.y, self.pop = key, start, end, x, y, pop

    def cuts(self) -> set[float]:
        c = {self.start, self.end, *super().cuts()}
        if self.pop:
            c.update(self.start + dt for dt, _ in POP)
        return c

    def keystrokes(self) -> list[float]:
        return []

    def scale(self, t: float) -> float:
        s = 1.0
        if self.pop:
            for dt, k in POP:
                if t >= self.start + dt:
                    s = k
        return s

    @abstractmethod
    def state(self, t: float):
        """Hashable description of the picture at time t."""


class Caption(OnScreen):
    """A fixed image (one auto-subtitle step)."""

    def state(self, t: float):
        return (self.key,)


class Card(OnScreen):
    """A plan text: title + optional description, static or typed letter by letter."""

    def __init__(self, key, start, end, x, y, pop, title: TextElement,
                 description: TextElement | None = None, typing_end: float | None = None):
        super().__init__(key, start, end, x, y, pop)
        self.title, self.description, self.typing_end = title, description, typing_end

    @classmethod
    def static(cls, key, start, end, x, y, title_units, desc_units=None, pop=True) -> Card:
        return cls(key, start, end, x, y, pop, TextElement(title_units),
                   TextElement(desc_units) if desc_units is not None else None)

    @classmethod
    def typewriter(cls, key, start, end, x, y, title_units, desc_units=None, speed: float = 30,
                   pop=True) -> Card:
        """Title typed first, then the description; always done with time left to read (≤ 75 %)."""
        n_t, n_d = len(title_units), len(desc_units or [])
        available = max(end - start - 0.35, 0.3)
        v = max(float(speed), (n_t + n_d) / (0.75 * available))
        t0 = start + TYPE_START
        times_t = [t0 + (k + 1) / v for k in range(n_t)]
        has_desc = desc_units is not None
        t1 = (times_t[-1] if times_t else t0) + (DESC_PAUSE if has_desc else 0)
        times_d = [t1 + (k + 1) / (v * 1.05) for k in range(n_d)] if has_desc else []
        typing_end = (times_d or times_t or [t0])[-1]
        return cls(key, start, end, x, y, pop, TextElement(title_units, times_t),
                   TextElement(desc_units, times_d) if has_desc else None, typing_end)

    def children(self) -> list[LayoutNode]:
        return [self.title] + ([self.description] if self.description else [])

    def _blinks(self) -> list[float]:
        if self.typing_end is None:
            return []
        te = self.typing_end
        return [te + BLINK * (j + 1) for j in range(int((self.end - te) / BLINK))]

    def cuts(self) -> set[float]:
        return super().cuts() | set(self._blinks())

    def keystrokes(self) -> list[float]:
        return [t for c in self.children() for t in c.keystrokes()]

    def state(self, t: float) -> CardState:
        n_t = self.title.state(t)
        n_d = self.description.state(t) if self.description else 0
        if self.typing_end is None:
            return CardState(self.key, n_t, n_d, None)
        has_desc = self.description is not None
        if t < self.typing_end:
            cur = "t" if (n_t < self.title.n or not has_desc) else "d"
        else:
            cur = ("d" if has_desc else "t") if int((t - self.typing_end) / BLINK) % 2 == 1 else None
        return CardState(self.key, n_t, n_d, cur)


class Layer(LayoutNode):
    """Everything drawn over the video."""

    def __init__(self, elements: list[OnScreen]):
        self.elements = list(elements)

    def children(self) -> list[LayoutNode]:
        return self.elements

    def keystrokes(self) -> list[float]:
        return sorted(t for e in self.elements for t in e.keystrokes())

    def frames(self, total: float) -> list[tuple[float, float, list[tuple[OnScreen, object, float]]]]:
        """Still frames: (start, end, [(element, state, scale), …]) covering [0, total]."""
        cuts = sorted(c for c in ({0.0, total} | self.cuts()) if 0 <= c <= total)
        out = []
        for a, b in zip(cuts, cuts[1:]):
            if b - a < 1e-4:
                continue
            mid = (a + b) / 2
            active = [(e, e.state(mid), round(e.scale(mid), 2)) for e in self.elements if e.start <= mid < e.end]
            out.append((a, b, active))
        return out


# ── styles ───────────────────────────────────────────────────────────────────

REFERENCE_SIDE = 1080          # style sizes are written for a 1080-px short side (1080×1920)
LANDSCAPE_TEXT_WIDTH = 1.4     # in landscape, lines wrap within at most 1.4·H (not the whole width)


def text_scale(W: int, H: int) -> float:
    """Factor applied to style sizes: the output's short side over 1080.

    Vertical 1080×1920 (and square) keep W/1080, so they render exactly as before; landscape
    1920×1080 gets 1.0 instead of 1.78 (fonts were too big when scaled by the width).
    """
    return min(W, H) / REFERENCE_SIDE


def text_width(W: int, H: int) -> float:
    """Width that text fractions (subtitles 0.86, style max_width) refer to.

    W in portrait and square (unchanged); capped at 1.4·H in landscape so lines stay readable.
    """
    return min(W, H * LANDSCAPE_TEXT_WIDTH) if W > H else W


def resolve_style(text: dict, styles: dict, scale: float = 1.0) -> dict:
    """Style of a plan text: its named style, the text's own overrides, sizes scaled (see text_scale)."""
    st = dict(styles.get(text.get("style", "simple"), styles["simple"]))
    st.update({k: v for k, v in text.items() if k in STYLE_OVERRIDES})
    st["size"] = int(st["size"] * scale)
    if "desc_size" in st:
        st["desc_size"] = int(st["desc_size"] * scale)
    return st


def text_animation(text: dict, styles: dict) -> str | None:
    return text.get("animation", styles.get(text.get("style", "simple"), {}).get("animation"))


# ── auto subtitles ───────────────────────────────────────────────────────────

def spoken_words(analyses: list[dict], timeline) -> list[dict]:
    """The words of every source as they are heard in the final video: [{"word", "start", "end", "shot"}, …]."""
    from .text_units import clean

    words = []
    clips = list(timeline)
    for k, clip in enumerate(clips):     # every word belongs to ONE shot
        window = clip.piece.source_window()
        if window is None:
            continue
        source, start, end, v = window
        # A transition is shared by the two shots around it; its middle is the cut (Timeline.cut). A word
        # said under it belongs to the shot it is heard in: the one coming in (a sentence that starts under a
        # dissolve keeps its first word), unless the shot going out plays that same moment of the recording
        # (a crossfade inside one take) — then the word goes to the side of the cut it starts on, once.
        prev = clips[k - 1].piece.source_window() if k > 0 and clip.overlap > 0 else None
        nxt = clips[k + 1].piece.source_window() if k + 1 < len(clips) and clips[k + 1].overlap > 0 else None
        cut_in = clip.out_start + clip.overlap / 2
        cut_out = timeline.cut(k) if nxt is not None else float("inf")
        for w in analyses[source].get("words", []):
            if w["start"] < start - 0.02:
                continue
            t0 = clip.out_start + (w["start"] - start) / v
            if w["end"] > end + 0.08 and not (nxt is not None and w["start"] < end and t0 < cut_out):
                continue                                    # must fit inside the shot (or start before its cut)
            if t0 < cut_in and _plays(prev, source, w["start"]):
                continue                                    # the shot going out has it
            if t0 >= cut_out and _plays(nxt, source, w["start"]):
                continue                                    # the shot coming in has it
            t1 = clip.out_start + (min(w["end"], w["start"] + 1.5) - start) / v
            words.append({"word": clean(w["word"]), "start": t0, "end": max(t1, t0 + 0.12), "shot": clip.index})
    return sorted(words, key=lambda w: w["start"])


def subtitle_groups(analyses: list[dict], timeline, cfg: dict) -> list[dict]:
    """Words of every source → groups of 2-3 words in final-video time.

    Returns [{"words": [{"word", "start", "end", "shot"}, …], "start", "end"}, …].
    """
    s = cfg["subtitles"]
    words = spoken_words(analyses, timeline)
    groups, current = [], []
    for w in words:
        if not w["word"]:
            continue
        txt = " ".join(x["word"] for x in current + [w])
        split = current and (len(current) >= s["max_words"] or len(txt) > s["max_chars"]
                             or w["shot"] != current[-1]["shot"]
                             or w["start"] - current[-1]["end"] > 0.5 or current[-1]["word"][-1:] in ".?!,")
        if split:
            groups.append(current)
            current = []
        current.append(w)
    if current:
        groups.append(current)
    if cfg.get("explainer"):                # (the other recipes keep the captions they have always had)
        groups = whole_phrases(groups, int(s["max_words"]), int(s["max_chars"]))
    res = []
    for i, g in enumerate(groups):
        nxt = groups[i + 1][0]["start"] if i + 1 < len(groups) else g[-1]["end"] + 0.4
        res.append({"words": g, "start": g[0]["start"], "end": min(g[-1]["end"] + 0.15, nxt)})
    return res


# words that lead to the next one: a caption that ends on them is read as if something were missing
LEADING = set("y e o u ni que de del a al el la los las lo un una unos unas en con por para sin su sus mi mis tu tus se me te le "
              "les nos si como pero porque cuando muy más and or but the a an of to in on at for with by from your my his her "
              "its their our that if as than very".split())
VERBS = set("es son is are was were".split())            # they lead to the next one too, but read better at the end than "of"
_GROUP, _ALONE, _LEADS, _COMMA = 1.0, 2.0, 1.1, 1.2      # what a caption costs, and what it does to be read badly


def whole_phrases(groups: list[list[dict]], max_words: int, max_chars: int) -> list[list[dict]]:
    """The same words in captions that leave no word alone and do not end on one that leads to the next ("y", "the"), when
    the captions next to them have room. A change of shot, a pause and the end of a sentence still separate them; a comma
    does too, unless a word would be alone."""
    out: list[list[dict]] = []
    run: list[dict] = []
    for g in groups:
        if run and (g[0]["shot"] != run[-1]["shot"] or g[0]["start"] - run[-1]["end"] > 0.5 or run[-1]["word"][-1:] in ".?!"):
            out += _phrases(run, max_words, max_chars)
            run = []
        run = run + g
    return out + (_phrases(run, max_words, max_chars) if run else [])


def _phrases(words: list[dict], max_words: int, max_chars: int) -> list[list[dict]]:
    """The best way to cut a run of words; among equals, the one with the fullest captions first."""
    n = len(words)
    best: list[tuple[float, int]] = [(0.0, n)] * (n + 1)                # from each word on: (cost, where its caption ends)
    for i in range(n - 1, -1, -1):
        options = []
        for j in range(i + 1, min(i + max(max_words, 1), n) + 1):
            text = [w["word"] for w in words[i:j]]
            if j > i + 1 and len(" ".join(text)) > max_chars:
                break
            cost = _GROUP + _ALONE * (j == i + 1 and n > 1) + _COMMA * sum(t.endswith(",") for t in text[:-1])
            last = text[-1].strip("¿¡\"'(«").lower() if j < n else ""
            cost += _LEADS * ((last in LEADING) + 0.6 * (last in VERBS))
            options.append((round(cost + best[j][0], 6), -j))
        cost, end = min(options)
        best[i] = (cost, -end)
    out, i = [], 0
    while i < n:
        out.append(words[i:best[i][1]])
        i = best[i][1]
    return out


def _plays(window, source: int, t: float) -> bool:
    """Whether a shot (its source window) plays second `t` of `source`."""
    return window is not None and window[0] == source and window[1] - 0.02 <= t < window[2]


def _srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


SENTENCE_END = ".?!…"
CLOSING = "\"'»”’)]"


def phrase_groups(words: list[dict], max_words: int = 8) -> list[dict]:
    """A plain transcript's words ([{"word", "start", "end"}]) → subtitle groups for srt_text: phrases of at
    most `max_words` words, or shorter where a word ends a sentence (. ? ! …, before closing quotes). Each
    group ends where its last word ends, never after the next one starts (times always grow)."""
    ordered = sorted((w for w in words if str(w.get("word", "")).strip()), key=lambda w: float(w["start"]))
    groups, current = [], []
    for w in ordered:
        current.append({**w, "word": str(w["word"]).strip()})
        if len(current) >= max(1, max_words) or current[-1]["word"].rstrip(CLOSING)[-1:] in tuple(SENTENCE_END):
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    res = []
    for i, g in enumerate(groups):
        start = float(g[0]["start"])
        end = max(float(g[-1]["end"]), start)
        if i + 1 < len(groups):
            end = max(start, min(end, float(groups[i + 1][0]["start"])))
        res.append({"words": g, "start": start, "end": end})
    return res


def srt_text(groups: list[dict], texts: list[dict]) -> str:
    """Subtitles in .srt format (auto subtitles, or the plan texts if there are none)."""
    items = [(g["start"], g["end"], " ".join(w["word"] for w in g["words"])) for g in groups]
    if not items:
        items = [(t["start"], t["end"], t["text"]) for t in texts]
    items.sort()
    return "\n".join(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(items, 1))
