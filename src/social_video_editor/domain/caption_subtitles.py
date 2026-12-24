"""Subtitles drawn as the graphics' narration box (`subtitles.style: caption`): every subtitle group
(domain/text_layout.subtitle_groups: the same words, timing and splitting as the default subtitles)
is a paper box from the pack's theme (kit.caption), the word being said marked with an ink band that
grows under it; or word by word (`style: kinetic`): each one springs in when it is said, large letters
with an ink edge that are read over any picture. The whole track is one transparent graphic laid over
the video (like `callouts`).

Where the box goes: its middle at `subtitles.y` of the height, centered, as wide as the default
subtitles may be (text_layout.text_width · 0.86), kept inside the safe zone that `sve check` measures
(between its top and bottom, off the right-hand rail of the apps' buttons in a vertical frame).
"""
from __future__ import annotations

import itertools

from . import check
from .graphics import colors, kit, motion
from .graphics.canvas import Canvas, RecordingCanvas, saved
from .graphics.scene import Scene
from .graphics.theme import ink
from .text_layout import text_scale, text_width

STYLES = ("pillow", "caption", "kinetic")      # subtitles.style: the default Pillow layer, the narration box, word by word
CAPTION, KINETIC = "caption", "kinetic"
DRAWN = (CAPTION, KINETIC)          # the ones that are graphics
SIZE = 1.0                          # the box's letters: this share of subtitles.size
MARK_SECONDS = 0.12                 # the band under a word grows in this long
MARK_STEPS = 4                      # …in this many drawings (frames in between reuse them)
WIDTH = 0.86                        # as wide as the default subtitles' lines may be
SPRING = 0.30                       # kinetic: seconds a word takes to stand still
GROWN = 1.08                        # …and how much larger the one being said is
GAP = 0.28                          # …between two words, in letter sizes (their edges take 0.17 of it)
DROP = 0.30                         # …how far below its place it comes in, in letter sizes
EDGE = 0.17                         # …its ink edge, in letter sizes


def style(cfg: dict) -> str:
    value = str((cfg.get("subtitles") or {}).get("style") or "pillow").strip().lower()
    return value if value in STYLES else "pillow"


def safe_band(cfg: dict, W: int, H: int) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) in pixels: where `sve check` wants every text box."""
    z = check.safe_zone(W, H, check.thresholds(cfg.get("check")))
    left = (z["left"] or 0.0) * W
    right = W - (z["right"] or z["left"] or 0.0) * W
    return left, z["top"] * H, right, z["bottom"] * H


class SubtitleTrack(Scene):
    """The subtitle groups of a whole video, drawn in the narration box. spec: {"groups": [{"words":
    [{"word", "start", "end"}], "start", "end"}], "dur", "y" (0-1), "size" (px), "uppercase", "band":
    [left, top, right, bottom] (px)}."""

    name = "subtitles"
    overlay = True
    scales = (1.0,)

    def layout(self) -> None:
        sp, st = self.spec, self.st
        self.groups = [g for g in sp.get("groups") or [] if g.get("words")]
        upper = bool(sp.get("uppercase", True))
        self.texts = [[(str(w["word"]).upper() if upper else str(w["word"])) for w in g["words"]] for g in self.groups]
        self.size = float(sp.get("size") or st.px(58))
        left, top, right, bottom = (float(v) for v in sp.get("band") or (0, 0, st.W, st.H))
        mid = (left + right) / 2
        half = min(mid - left, right - mid)
        self.cx, self.width = mid, min(float(sp.get("width") or st.W), 2 * half)
        self.boxes: list[tuple[float, float, float, float]] = []
        cy = float(sp.get("y", 0.64)) * st.H
        for i, words in enumerate(self.texts):
            _, _, w, h = kit.caption(RecordingCanvas(st.W, st.H), st, " ".join(words), 0.0, i, x=self.cx, y=0.0,
                                     width=self.width, anchor="center", size=self.size)
            y = min(max(cy - h / 2, top), bottom - h)
            self.boxes.append((self.cx - w / 2, y, w, h))
        self.block = (0.0, 0.0)
        self.settle = 0.0

    def state(self, t: float) -> tuple[int, int, float] | None:
        """(group, word being said, how far its band has grown) at `t`, or None between groups."""
        for i, g in enumerate(self.groups):
            if g["start"] <= t < g["end"]:
                words = g["words"]
                k = max((j for j, w in enumerate(words) if w["start"] <= t), default=0)
                since = t - (g["start"] if k == 0 else words[k]["start"])
                mark = min(int(motion.clamp01(since / MARK_SECONDS) * MARK_STEPS + 1e-9), MARK_STEPS) / MARK_STEPS
                return i, k, mark
        return None

    def frame_state(self, t: float) -> tuple[tuple, float]:
        # never "settled": the renderer keeps only the last drawing of a moving state, so a long video
        # holds one picture in memory, and the frames of one state reuse it
        return ("moving", self.state(t)), t

    def draw(self, cv: Canvas, t: float) -> None:
        s = self.state(t)
        if s is None:
            return
        i, k, mark = s
        x, y, w, h = self.boxes[i]
        kit.caption(cv, self.st, " ".join(self.texts[i]), t, i, highlight=k, x=self.cx, y=y, width=self.width,
                    anchor="center", size=self.size, mark=mark)

    def sounds(self) -> list[tuple[str, float]]:
        return []

    def text_boxes(self) -> list[dict]:
        """Where every group was drawn, for summary.json (`text_boxes`, kind "subtitle")."""
        return [{"kind": "subtitle", "text": " ".join(words), "x": int(x), "y": int(y), "w": int(w), "h": int(h),
                 "start": round(float(g["start"]), 3), "end": round(float(g["end"]), 3)}
                for g, words, (x, y, w, h) in zip(self.groups, self.texts, self.boxes)]


class KineticTrack(SubtitleTrack):
    """The same groups word by word: each one springs in when it is said, larger and in the accent while it is, and
    stays in paper color until its group ends. Nothing moves when a word goes back to its size: its place has room
    for the large one."""

    def layout(self) -> None:
        super().layout()
        st = self.st
        c = st.theme["colors"]
        light, dark = sorted((c["paper"], c["ink"]), key=lambda x: -colors.to_oklab(x)[0])
        self.paper, self.edge = light, dark
        accent = ink(st.theme, None)[0]
        self.accent = accent if colors.to_oklab(accent)[0] > 0.55 else colors.lighten(accent, 0.45)      # it is read on the dark edge
        left, top, right, bottom = (float(v) for v in self.spec.get("band") or (0, 0, st.W, st.H))
        cy = float(self.spec.get("y", 0.64)) * st.H
        self.boxes, self.places, self.sizes = [], [], []
        for words in self.texts:
            room, size = min(self.width, right - left), self.size
            rows = self._rows(words, size, room)
            while size > self.size * 0.35 and (max(self._long(r, size) for r in rows) > room or len(rows) * size * 1.2 + size * (EDGE + DROP) > bottom - top):
                size *= 0.94
                rows = self._rows(words, size, room)
            line = size * 1.2
            high, wide = len(rows) * line + size * EDGE, max(self._long(r, size) for r in rows)
            y = min(max(cy - high / 2, top), bottom - high - size * DROP)      # (they come in from a little below)
            places = []
            for k, row in enumerate(rows):
                x = self.cx - self._long(row, size) / 2 + size * EDGE
                for word in row:
                    w = st.measure(word, "display", size) * GROWN
                    places.append((x + w / 2, y + size * EDGE / 2 + (k + 0.5) * line, w / GROWN))
                    x += w + size * GAP
            self.places.append(places)
            self.sizes.append(size)
            self.boxes.append((self.cx - wide / 2, y, wide, high))

    def _long(self, row: list[str], size: float) -> float:
        return sum(self.st.measure(w, "display", size) * GROWN for w in row) + size * GAP * (len(row) - 1) + 2 * size * EDGE

    def _rows(self, words: list[str], size: float, room: float) -> list[list[str]]:
        """As few rows as fit, of about the same length."""
        n = len(words)
        for count in range(1, n + 1):
            fits = [[words[a:b] for a, b in zip((0, *cut), (*cut, n))] for cut in itertools.combinations(range(1, n), count - 1)] if n <= 12 else []
            fits = [rows for rows in fits if max(self._long(r, size) for r in rows) <= room]
            if fits:
                return min(fits, key=lambda rows: max(self._long(r, size) for r in rows))
        rows: list[list[str]] = [[]]
        for word in words:                                  # one row after another
            if rows[-1] and self._long([*rows[-1], word], size) > room:
                rows.append([])
            rows[-1].append(word)
        return rows

    def state(self, t: float) -> tuple[int, int, float] | None:
        """(group, word being said, seconds since it began, up to when it stands still)."""
        for i, g in enumerate(self.groups):
            if g["start"] <= t < g["end"]:
                words = g["words"]
                k = max((j for j, w in enumerate(words) if w["start"] <= t), default=0)
                since = t - (g["start"] if k == 0 else words[k]["start"])
                return i, k, round(min(since, SPRING), 3)
        return None

    def draw(self, cv: Canvas, t: float) -> None:
        s = self.state(t)
        if s is None:
            return
        i, said, since = s
        for k in range(said):
            back = motion.ease_out(motion.progress(since, 0.0, 0.14)) if k == said - 1 else 1.0
            self._word(cv, i, k, GROWN + (1 - GROWN) * back, 0.0, 1 - back)
        p = motion.progress(since, -0.05, SPRING + 0.05)
        most = GROWN + (GAP - EDGE) * self.sizes[i] / max(self.places[i][said][2], 1.0)         # it goes past its size, never onto the next one
        self._word(cv, i, said, min(GROWN * (0.55 + 0.45 * motion.action(p, 0.0, 0.0, 2.4)), most), 1 - motion.ease_out(p), 1.0)

    def _word(self, cv: Canvas, i: int, k: int, scale: float, far: float, lit: float) -> None:
        x, y, w = self.places[i][k]
        size = self.sizes[i]
        with saved(cv):
            cv.translate(x, y + far * size * DROP)
            cv.rotate(min(9.0, 25.0 * size / max(w, 1.0)) * (-1 if k % 2 else 1) * far)      # a long word tilts less
            cv.scale(scale, scale)
            path = cv.text_path(self.texts[i][k], -w / 2, size * 0.35, "display", size)
            deep = size * 0.055
            cv.stroke(path.moved(deep, deep * 1.6), self.edge, size * EDGE, 0.55)
            cv.stroke(path, self.edge, size * EDGE)
            cv.fill(path.moved(deep, deep), colors.mix(self.edge, self.accent, 0.55 + 0.1 * lit))
            cv.stroke(path, self.edge, size * 0.035)
            cv.fill(path, colors.mix(self.paper, self.accent, lit))


def track(spec: dict, stage) -> SubtitleTrack:
    return (KineticTrack if spec.get("style") == KINETIC else SubtitleTrack)(spec, stage)


def track_spec(groups: list[dict], cfg: dict, W: int, H: int, total: float) -> dict:
    """The SubtitleTrack spec for a video: its groups, place and size from the subtitle settings."""
    s = cfg.get("subtitles") or {}
    scale = text_scale(W, H)
    return {"template": "subtitles", **({"style": KINETIC} if style(cfg) == KINETIC else {}), "dur": round(float(total), 4),
            "groups": [{"words": [{"word": w["word"], "start": round(float(w["start"]), 3),
                                   "end": round(float(w["end"]), 3)} for w in g["words"]],
                        "start": round(float(g["start"]), 3), "end": round(float(g["end"]), 3)} for g in groups],
            "y": float(s.get("y", 0.64)), "size": round(float(s.get("size", 82)) * scale * SIZE, 2),
            "uppercase": bool(s.get("uppercase", True)), "width": round(text_width(W, H) * WIDTH, 1),
            "band": [round(v, 1) for v in safe_band(cfg, W, H)]}
