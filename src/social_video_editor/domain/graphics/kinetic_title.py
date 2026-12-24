"""`kinetic_title`: solid words that spring in one by one, in rows as wide as the frame: the short ones large, the
chosen one on a slab of color."""
from __future__ import annotations

import itertools
import math
import re

from ..models import PlanError
from . import colors, kit, motion, sets
from . import timeline as tl
from .canvas import Canvas, saved
from .links import wordless
from .paths import round_rect
from .scene import template
from .spec import required
from .theme import ink, is_light

FREE = 0.045                    # what a word may grow at each side: of the gap (0.30) the edges and the thickness take 0.185
MOST = 14
SPRING = 0.55                 # seconds a word takes to stand still
TINT = 0.2                    # …and the slab under it to take its color: five or six frames
LINE = 1.0                    # height of a row, in letter sizes


def _plain(word: str) -> str:
    return word.casefold().strip(".,;:!?¡¿\"'()«»…")


def find_words(words: list[str], wanted) -> tuple[int, int] | None:
    """(first, last) of the words said in `wanted` (or of its number, from 1); None when nothing is asked."""
    if wanted in (None, ""):
        return None
    keys, said = [_plain(w) for w in words], [_plain(w) for w in str(wanted).split()]
    for i in range(len(keys) - len(said) + 1):
        if said and keys[i:i + len(said)] == said:
            return i, i + len(said) - 1
    if re.fullmatch(r"[0-9]+", str(wanted).strip()) and 1 <= int(wanted) <= len(words):
        return int(wanted) - 1, int(wanted) - 1
    raise PlanError(f"Graphic 'kinetic_title': highlight '{wanted}' is not in its text")


@template("kinetic_title")
class KineticTitle(sets.Placed):
    """text (up to 14 words; "|" starts a row, else the rows are chosen so that the words are large) · highlight (the word or
    words on the slab: they get a row of their own) · times (second each word is said) · kicker · source · color"""

    default_dur = 3.0
    beat_share = 0.8
    kind = "rays"

    def layout(self) -> None:
        st, sp, z = self.st, self.spec, self.z
        self.color, _ = ink(st.theme, sp.get("color"))
        text = str(required(sp, "text", "kinetic_title"))
        lines = [part.split() for part in text.split("|") if part.split()]
        self.words = [w for line in lines for w in line]
        if not self.words:
            raise PlanError("Graphic 'kinetic_title' needs 'text'")
        if len(self.words) > MOST:
            raise PlanError(f"Graphic 'kinetic_title' takes up to {MOST} words, not {len(self.words)} (use 'callouts' or 'bullets' for more)")
        self.chosen = find_words(self.words, sp.get("highlight"))
        n = len(self.words)
        self.at = sets.times(sp, n, self.dur, "kinetic_title", first=0.0, step=min(0.26, max(self.dur * 0.55 / n, 0.05)), rest=0.7)
        self.settle = self.at[-1] + SPRING + 0.1
        self.kicker, self.source = str(sp.get("kicker") or ""), str(sp.get("source") or "")
        x0, y0, x1, y1 = st.safe
        self.kicker_y = y0 + z(24)
        y0 += z(84) if self.kicker else 0.0
        y1 -= z(56) if self.source else 0.0
        self.room = (x0, y0, x1, y1)
        self.units = [st.measure(w, "display", 1000) / 1000 for w in self.words]
        self.space = 0.30
        self._rows(lines if len(lines) > 1 else None)
        self.spring = tl.spring("p", 1.0, "default", start=0.0, dur=SPRING)
        self.block = (0.0, 0.0)

    # ── the rows ─────────────────────────────────────────────────────────────
    def _width(self, a: int, b: int) -> float:
        """Of the words a…b-1 on one row, in letter sizes."""
        slab = 0.36 if self.chosen and a <= self.chosen[0] and self.chosen[1] < b else 0.0
        return sum(self.units[a:b]) + self.space * (b - a - 1) + slab

    def _sized(self, cuts: tuple[int, ...]) -> tuple[list[float], float]:
        """The letter size of each row and how much of the room they fill."""
        x0, y0, x1, y1 = self.room
        w, h = x1 - x0, y1 - y0
        most = h * (0.36 if self.st.vertical else 0.46)
        sizes = [min(w / self._width(a, b), most) for a, b in itertools.pairwise(cuts)]
        whole = sum(sizes) * LINE + self._gap() * (len(sizes) - 1)
        if whole > h:                                            # the large ones give more than the small ones
            weight = [1.7 if self.chosen and a <= self.chosen[0] < b else 1.0 for a, b in itertools.pairwise(cuts)]      # the chosen one less
            low, high = 0.0, max(sizes)
            for _ in range(24):
                cap = (low + high) / 2
                if sum(min(s, cap * k) for s, k in zip(sizes, weight)) * LINE + self._gap() * (len(sizes) - 1) > h:
                    high = cap
                else:
                    low = cap
            sizes = [min(s, low * k) for s, k in zip(sizes, weight)]
        filled = sum(s * s * self._width(a, b) for s, (a, b) in zip(sizes, itertools.pairwise(cuts))) / (w * h)
        return sizes, filled

    def _gap(self) -> float:
        return self.z(20)

    def _rows(self, given: list[list[str]] | None) -> None:
        n = len(self.words)
        if given:
            cuts = tuple(itertools.accumulate((len(r) for r in given), initial=0))
        else:
            fixed = set() if self.chosen is None else {self.chosen[0], self.chosen[1] + 1} - {0, n}
            inside = set() if self.chosen is None else set(range(self.chosen[0] + 1, self.chosen[1] + 1))
            free = [k for k in range(1, n) if k not in fixed and k not in inside]
            best = None
            for picks in range(min(len(free), 6) + 1):
                for some in itertools.combinations(free, picks):
                    cuts = (0, *sorted((*fixed, *some)), n)
                    sizes, filled = self._sized(cuts)
                    small = min(sizes) / self.z(100)
                    even = min(sizes) / max(sizes)
                    score = filled * min(small, 1.6) ** 0.7 * (0.55 + even) ** 0.4
                    if best is None or score > best[0]:
                        best = (score, cuts)
            cuts = best[1]
        sizes, _ = self._sized(cuts)
        x0, y0, x1, y1 = self.room
        whole = sum(sizes) * LINE + self._gap() * (len(sizes) - 1)
        y = y0 + (y1 - y0 - whole) / 2
        self.places = []                                         # of each word: the middle of its letters, their size and their width
        for (a, b), s in zip(itertools.pairwise(cuts), sizes):
            w = self._width(a, b) * s
            x = (x0 + x1 - w) / 2
            mid = y + s * LINE / 2
            for i in range(a, b):
                here = self.chosen is not None and self.chosen[0] <= i <= self.chosen[1]
                if here and i == self.chosen[0]:
                    x += 0.18 * s
                self.places.append((x + self.units[i] * s / 2, mid, s, self.units[i] * s))
                x += (self.units[i] + self.space) * s + (0.18 * s if here and i == self.chosen[1] else 0.0)
            y += s * LINE + self._gap()
        self.cuts = cuts

    def ground(self):
        return (self.room[0] + self.room[2]) / 2, self.st.H * (0.66 if self.st.vertical else 0.74)

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.z
        for i in range(len(self.words)):                         # the place of the words to come
            if t < self.at[i] + 0.12 and not self._on_slab(i):
                self._ghost(cv, i, 1 - motion.progress(t, self.at[i] - 0.05, 0.17))
        if self.chosen:
            self._slab(cv, t)
        for i in range(len(self.words)):
            if t >= self.at[i] - 0.10 and not self._on_slab(i):
                self._word(cv, i, t)
        if self.kicker:
            kit.tag(cv, st, self.kicker, self.room[0], self.kicker_y, z(36), fill=self.color, color=sets.on(st, self.color))
        sets.source(cv, self, st.safe[0], st.safe[3] - z(8))

    def _on_slab(self, i: int) -> bool:
        return self.chosen is not None and self.chosen[0] <= i <= self.chosen[1]

    def _path(self, cv: Canvas, i: int):
        """The letters of a word around (0, 0)."""
        _, _, s, w = self.places[i]
        return cv.text_path(self.words[i], -w / 2, sets.centered(s), "display", s)

    def _ghost(self, cv: Canvas, i: int, alpha: float) -> None:
        x, y, s, _ = self.places[i]
        c = self.st.theme["colors"]
        tone = c["ink"] if is_light(self.st.theme) else c["paper"]
        with saved(cv):
            cv.translate(x, y)
            path = self._path(cv, i)
            cv.fill(path, tone, 0.07 * alpha)
            cv.stroke(path, tone, max(s * 0.012, 2.0), 0.30 * alpha)

    def _pose(self, i: int, t: float) -> tuple[float, float, float, float, float]:
        """(x, y, degrees, scale, how much it is there) of a word on its way."""
        x, y, s, w = self.places[i]
        since = t - self.at[i] + 0.10
        p = self.spring.at(max(since, 0.0))["p"]
        a, b = next(row for row in itertools.pairwise(self.cuts) if row[0] <= i < row[1])
        ways = ((0.0, 1.0), (-1.0, 0.15), (1.0, 0.15), (0.0, -1.0))
        dx, dy = ways[i % 4] if self.st.vertical else ways[(i + 1) % 4]
        if dx and b - a > 1:                                     # from outside its row, never over the word beside it
            dx, dy = (-1.0, 0.15) if i == a else (1.0, 0.15) if i == b - 1 else (0.0, dx)
        far = 1 - p
        # what it goes past its place and its size: a little, and between two words no more than the free gap allows
        past, spare = 0.041 * self.st.W, 0.05 * self.st.W
        if b - a > 1:
            past, spare = 0.02 * s, 2 * FREE * s
        x += dx * (far * self.st.W * 0.34 if far > 0 else max(far * 0.041 * self.st.W, -past))
        y += dy * max(far, -0.04) * s * 1.5
        turn = (14 if i % 2 else -14) * far
        scale = 0.45 + 0.55 * p if p < 1 else 1 + min(0.55 * (p - 1), spare / max(w, 1.0))
        later = sum(motion.shake(t - at, 1.0) for at in self.at[i + 1:] if t >= at)      # the next ones push it
        y -= later * s * 0.022
        if sets.alive(self.st):
            y += s * 0.018 * sets.sway(t, i * 0.19)
            x += s * 0.012 * sets.sway(t, i * 0.19 + 0.25)
            turn += 0.7 * sets.sway(t, i * 0.31)
            # and once they are all in, they are said again: one after another they grow a little
            k = (t / sets.LAP * len(self.words)) % len(self.words)
            near = min(abs(k - i), len(self.words) - abs(k - i))
            scale = max(scale, min(scale * (1 + 0.04 * max(0.0, 1 - near) * motion.progress(t, self.settle, 0.4)), 1 + spare / max(w, 1.0)))
        return x, y, turn, scale, motion.progress(since, 0.0, 0.10)

    def _word(self, cv: Canvas, i: int, t: float) -> None:
        st, c = self.st, self.st.theme["colors"]
        x, y, turn, scale, there = self._pose(i, t)
        s = self.places[i][2]
        edge = max(s * 0.10, st.px(float(st.theme["poster"].get("outline") or 0)))
        deep = s * 0.085
        with saved(cv):
            cv.translate(x, y)
            cv.rotate(turn)
            cv.scale(scale, scale)
            if there < 1:
                cv.push_alpha(there)
            path = self._path(cv, i)                             # (asked for here, so that where it is drawn is known)
            cv.stroke(path.moved(deep * 1.5, deep * 2.0), c["shadow"], edge, 0.30)
            cv.stroke(path.moved(deep, deep), c["ink"], edge)
            cv.stroke(path, c["ink"], edge)
            side = colors.mix(self.color, c["bg"], 0.25)
            n = max(math.ceil(deep * scale * math.sqrt(2) / 1.6), 1)      # its thickness: a copy each 1.6 px, so no step is seen
            for k in range(n, 0, -1):
                cv.fill(path.moved(deep * k / n, deep * k / n), side if k > n / 6 else self.color)
            top = "#FFFFFF" if colors.to_oklab(c["paper"])[0] > 0.9 else c["paper"]
            cv.stroke(path, c["ink"], edge * 0.30)
            cv.fill_linear(path, (0, -s * 0.4), (0, s * 0.4), [(0, top, 1), (0.55, top, 1), (1, colors.mix(top, c["ghost_a"], 0.22), 1)])
            if there < 1:
                cv.restore()

    def _slab(self, cv: Canvas, t: float) -> None:
        """The chosen words on a thick slab that swings in before them."""
        if wordless(cv):
            return
        st, z = self.st, self.z
        a, b = self.chosen
        first, last = self.places[a], self.places[b]
        s = first[2]
        if first[1] != last[1]:                                  # (rows of the user can split them: each word has its own)
            for i in range(a, b + 1):
                self._one_slab(cv, i, i, t)
            return
        self._one_slab(cv, a, b, t)
        done = motion.progress(t, self.at[b] + 0.1, 0.35)
        alone = a in self.cuts and b + 1 in self.cuts
        if done > 0 and alone and not st.vertical:
            w = last[0] + last[3] / 2 - first[0] + first[3] / 2 + 0.36 * s
            kit.burst(cv, st, (first[0] - first[3] / 2 + last[0] + last[3] / 2) / 2, first[1], w / 2 + z(30), s * 0.5, z(46), self.color, appear=done, t=t, spread=36)

    def _one_slab(self, cv: Canvas, a: int, b: int, t: float) -> None:
        st, c = self.st, self.st.theme["colors"]
        first, last = self.places[a], self.places[b]
        s = first[2]
        x0, x1 = first[0] - first[3] / 2 - 0.18 * s, last[0] + last[3] / 2 + 0.18 * s
        w, h = x1 - x0, s * 0.98
        since = t - self.at[a] + 0.16
        p = self.spring.at(max(since, 0.0))["p"] if since > 0 else 0.0
        live = 1.0 if sets.alive(st) else 0.0
        # before it is said, the slab is there, folded back: nothing on it yet
        shown = 0.0 if since <= 0 else p
        wait = colors.mix(c["bg"], c["ghost_a"], 0.55)
        lit = motion.progress(since, 0.0, TINT)                 # its color comes slower than it turns: it is large, and light
        beat = motion.shake(t - self.at[b], 1.0) if t >= self.at[b] else 0.0
        quad = sets.plate(cv, st, (x0 + x1) / 2, first[1], w, h, yaw=(1 - shown) * -38 + live * 4 * sets.sway(t, 0.1), pitch=(1 - shown) * 24 + 4 + live * 2 * sets.sway(t, 0.35),
                          roll=-1.6 + (1 - shown) * -5, thick=s * 0.17, color=colors.mix(wait, self.color, lit),
                          side=colors.mix(colors.darken(wait, 0.35), colors.darken(self.color, 0.42), lit), radius=s * 0.13, lift=s * 0.14, shadow=0.45, scale=0.86 + 0.14 * shown + 0.05 * beat)
        if quad is None:
            return
        face = sets.on(st, self.color)
        with sets.on_quad(cv, quad, w, h):
            run = motion.progress(t, self.at[b] + 0.15, 0.6)
            sets.gloss(cv, st, round_rect(0, 0, w, h, s * 0.13), w, h, run if 0 < run < 1 else ((t / sets.LAP) % 1.0) * 3 - 0.8 if live else 9.0, 0.30)
            for i in range(a, b + 1):
                q = self.spring.at(max(t - self.at[i] + 0.08, 0.0))["p"] if t >= self.at[i] - 0.08 else 0.0
                x = self.places[i][0] - x0
                with saved(cv):
                    cv.translate(x, h / 2)
                    if q <= 0.02:
                        cv.stroke(self._path(cv, i), face, s * 0.012, 0.35)
                        continue
                    grown = min(0.4 + 0.6 * q, 1.05)              # (never past the slab)
                    cv.scale(grown, grown)
                    path = self._path(cv, i)
                    cv.fill(path.moved(s * 0.025, s * 0.03), colors.darken(self.color, 0.35), 0.6)
                    cv.fill(path, face)

    def shines(self) -> float:
        return self.at[self.chosen[1]] if self.chosen else self.at[-1]

    def sounds(self):
        out = [("whoosh", 0.0)]
        last = -1.0
        for i, at in enumerate(self.at):                         # not a rattle: one each 0.18 s at most, and the chosen one always
            if at - last >= 0.18 or (self.chosen and i == self.chosen[0]):
                out.append(("pop" if self.chosen and i == self.chosen[0] else "keystroke", round(at, 3)))
                last = at
        return sorted(out, key=lambda x: x[1])

    def lines(self):
        return [x for x in (self.kicker, *self.words, self.source) if x]


__all__ = ["KineticTitle", "find_words"]
