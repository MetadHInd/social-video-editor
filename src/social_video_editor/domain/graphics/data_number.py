"""`number` in the solid look: a heavy figure that counts while it comes down, lands on its step and makes everything
around it jump. With an `icon`, the thing it is about rides on it (vertical) or stands beside it (landscape)."""
from __future__ import annotations

import math

from . import kit, motion, sets, solids
from .canvas import Canvas, saved
from .colors import mix
from .icons import icon_ink
from .lands import LEAD as COMING, lands
from .links import figures
from .paths import Point, circle, poly
from .scene import template
from .spec import format_number, spoken
from .templates import Number as FlatNumber

CAP = 0.74                     # height of a digit, as a part of the size of its font
LEAD = 1.0                     # from one row to the next
SINK = 0.17                    # what a comma or a "p" goes below its line: the figure stands that much further back
LOW = set(",;pqgyjçQ()/")
WORD = 0.6                     # "million" under the figure, as a part of it
WORDS = {"en": ((1e12, "trillion", "trillion"), (1e9, "billion", "billion"), (1e6, "million", "million")),
         "es": ((1e12, "billón", "billones"), (1e6, "millón", "millones"))}


@template("number")
class Number(FlatNumber):
    """One big figure. Same keys as ever: value, label, unit, prefix, sub, source, icon, from, count, color
    (docs/GRAPHICS.md)."""

    flat = FlatNumber
    scales = (1.0,)
    parallax = (1.0, 1.0, 1.4)
    still_place = True
    waits = False

    def layout(self) -> None:
        st, z, sp = self.st, self.st.px, self.spec
        self._read()
        tall = st.W < 1.3 * st.H
        x0, _, x1, y1 = st.safe
        self.head = solids.Heading(self, z(112 if tall else 92), 2 if tall else 1, text=self.label)
        self.roof = self.head.bottom + z(16)
        self.text_size = z(56 if tall else 46)
        foot = y1 - (z(44) if self.source else 0)
        self.side = bool(self.icon) and not tall
        aside = z(430) if self.side else 0.0
        room_w = st.safe_w - aside
        for apart in (False, True):                                         # a unit that takes too much goes under the figure, with the words
            unit, self.many, self.word = "" if apart else self.unit, 1.0, ""
            says = " ".join(x for x in (self.unit if apart else "", str(sp.get("sub") or "")) if x)
            self.sub_rows, self.sub_size = solids.fitted(st, says, "label", self.text_size, st.safe_w, 3) if says else ([], self.text_size)
            below = len(self.sub_rows) * 1.16 * self.sub_size + z(38) if self.sub_rows else z(20)
            self.floor = foot - below
            free = self.floor - self.roof
            self._size(unit, room_w, free * (0.5 if self.icon and tall else 0.72 if tall else 0.8), z(860 if tall else 600))
            many = tall and self.counts and self.size < z(190)
            if not many and (not self.unit or (self.size >= 0.7 * self._alone and self.unit_size >= z(50))):
                break
        if many:                                                            # too many digits: "$1,284.5 million", when that is the same
            self._in_words(room_w, free * (0.5 if self.icon else 0.8), z(860))
        self.one_unit = unit
        cap = self._tall(self.size)
        d = solids.lift(st, self.depth)
        self.icon_size = 0.0
        if self.side:
            self.icon_size = min(z(420), 0.8 * free)
        elif self.icon:
            self.icon_size = min(z(420), 0.8 * free - cap - 0.5 * d.y - self.sinks * self.size)
        spare = free - cap - d.y - (self.icon_size if self.icon_size and not self.side else 0.0) - 0.6 * cap - z(60)
        if spare > 0:                                                         # not down at the bottom of an empty frame
            up = 0.62 if tall and not self.icon else 0.45
            self.floor -= up * spare
            free -= up * spare
        self.low = self.floor + below + (z(44) if self.source else 0) + 0.022 * st.H         # the step ends under its words
        self.base = self.floor - self.sinks * self.size
        stack = cap + d.y + self.sinks * self.size + (self.icon_size if self.icon and not self.side else 0.0)
        self.drop = min(max(free - stack, 0.0), 0.6 * cap + z(60))             # how far it falls: it is never over the label
        full = self.total_w + d.x
        group = full + aside
        left = x0 + (st.safe_w - group) / 2
        self.icon_x = left + aside * 0.45 if self.side else x0 + st.safe_w / 2
        self.left = left + aside
        self.cx = self.left + full / 2
        self.mid_y = self.base - cap / 2
        self.right = self.left + self.total_w
        self.count_dur = min(0.7, 0.42 * self.dur) if self.counts else 0.0
        self.impact = max(self.count_dur, min(0.28, 0.3 * self.dur))
        self.comes = -0.12                                                    # it is already coming down at the cut
        told = lands(sp, 1, self.dur, "number", "figure")
        self.waits = bool(told)                                               # the step waits for its figure
        if told:
            self.impact, self.comes = told[0], told[0] - COMING
            self.count_dur = COMING - 0.12 if self.counts else 0.0
        self.settle = min(self.impact + 0.8, self.dur)
        self.block = (st.safe_w, st.safe_h * self.fill)
        self._around()

    # ── the size of the figure ───────────────────────────────────────────────
    def _tall(self, size: float) -> float:
        return CAP * size + (len(self.rows) - 1) * LEAD * size + self._word_h(size)

    def _word_h(self, size: float) -> float:
        """What the word under the figure takes, with its air."""
        return WORD * size * 1.02 if self.word else 0.0

    def _in_words(self, room: float, height: float, most: float) -> None:
        """A figure of many digits in millions or billions, larger, only when no digit is lost."""
        st, lang = self.st, spoken(self.st.language)
        for many, one, more in WORDS[lang]:
            v = self.num / many
            if abs(v) < 1:
                continue
            decimals = next((d for d in range(4) if math.isclose(round(v, d) * many, self.num, rel_tol=1e-12)), None)
            if decimals is None:
                continue
            ends = [self.prefix + format_number(x / many, lang, decimals) for x in (self.num, self.start_value)]
            wide = max(st.measure(x, "number", 100) for x in ends) / 100 + 0.62 * 0.2
            word = one if abs(v) == 1 else more
            size = min(most, room / max(wide, WORD * st.measure(word, "number", 100) / 100 + 0.62 * 0.2), height / (CAP + 0.09 + 1.02 * WORD))
            if size < 1.2 * self.size:
                continue
            self.many, self.word, self.short, self.rows, self.size, self.sinks = many, word, decimals, ends[:1], size, 0.0
            self.figure_w = self.total_w = max(*(st.measure(x, "number", size) for x in ends), st.measure(word, "number", WORD * size))
            self.depth = 0.2 * size
            return

    def _text(self, p: float) -> str:
        if self.many == 1.0:
            return super()._text(p)
        v = motion.lerp(self.start_value, self.num, motion.ease_out(p)) / self.many
        return self.prefix + format_number(v, self.st.language, self.short)

    def _size(self, unit: str, room: float, height: float, most: float) -> None:
        """The largest figure that fits, in one row or (words) in up to three."""
        st = self.st
        final = self._text(1.0)
        self.sinks = max(SINK * scale for text, scale in ((final, 1.0), (unit, 0.42)) if set(text) & LOW) if set(final + unit) & LOW else 0.0
        both = [final, self._text(0.0)] if self.counts else [final]
        ratio, gap, deep = 0.42, 0.06, 0.62 * 0.2

        def fit(rows, extra, lines=1) -> float:
            wide = max(st.measure(r, "number", 100) for r in rows) / 100 + extra + deep
            return min(most, room / wide, height / (CAP + (lines - 1) * LEAD + 0.09 + self.sinks))

        extra = gap + ratio * st.measure(unit, "number", 100) / 100 if unit else 0.0
        self.rows, self.size, self._alone = [final], fit(both, extra), fit(both, 0.0)
        if not self.counts and " " in final:
            words = final.split()
            for n in (2, 3):
                if n > len(words):
                    break
                rows = min((self._cut(words, cuts) for cuts in self._cuts(len(words), n)), key=lambda r: max(st.measure(x, "number", 100) for x in r))
                size = fit(rows, extra, n)
                if size > 1.25 * self.size:
                    self.rows, self.size = rows, size
        self.unit_size, self.gap = ratio * self.size, gap * self.size
        self.figure_w = max(st.measure(r, "number", self.size) for r in (both if self.counts else self.rows))
        self.total_w = self.figure_w + (self.gap + st.measure(unit, "number", self.unit_size) if unit else 0.0)
        self.depth = 0.2 * self.size

    @staticmethod
    def _cuts(words: int, rows: int):
        return [(i,) for i in range(1, words)] if rows == 2 else [(i, j) for i in range(1, words) for j in range(i + 1, words)]

    @staticmethod
    def _cut(words: list[str], cuts: tuple[int, ...]) -> list[str]:
        ends = (0, *cuts, len(words))
        return [" ".join(words[a:b]) for a, b in zip(ends, ends[1:], strict=False)]

    def fits(self) -> bool:
        return self.size >= self.st.px(64) and (not self.icon or self.icon_size >= self.st.px(120))

    def _around(self) -> None:
        """Small solids on the step, that jump when the figure lands."""
        st, z = self.st, self.st.px
        self.cubes = []
        d = solids.lift(st, self.depth)
        a, b = (self.left if not self.side else self.icon_x - 0.62 * self.icon_size) - z(26), self.right + d.x + z(26)
        for side, room in ((-1, a), (1, st.W - b)):
            at, k = 0.0, 0
            while k < 3:                                        # away from the figure, one after another, as many as there is room for
                i = 2 * k + (side > 0)
                u, v, w = (motion.noise(m * (i + 1.7)) for m in (3.1, 5.3, 8.9))
                size = z(44 + 44 * v)
                if at + 0.5 * size > room:
                    break
                x = a - at - 1.4 * size if side < 0 else b + at
                self.cubes.append((x, 0.3 + 0.5 * w, size, 1.3 - 0.3 * k + 0.2 * u, i))
                at += 1.4 * size + z(20 + 110 * u)
                k += 1

    # ── hooks ────────────────────────────────────────────────────────────────
    def focus(self) -> Point:
        return self.cx, self.mid_y

    def shines(self) -> float:
        return self.impact

    def on_stage(self) -> bool:
        return True

    def horizon_line(self) -> float:
        return self.floor - solids.lift(self.st, max(1.6 * self.depth, self.st.px(130))).y

    def scenery(self, cv: Canvas, t: float) -> None:
        st = self.st
        deep = max(1.6 * self.depth, st.px(130))
        solids.room(cv, st, self.floor - solids.lift(st, deep).y, self.focus(), self.color, floor=False)
        solids.step(cv, st, self.floor, deep, self.cx, self.color, self.low)

    # ── drawing ──────────────────────────────────────────────────────────────
    def _fall(self, t: float) -> float:
        """How far above its step the figure is: it is already coming down at the cut, and it does not bounce."""
        if self.waits:
            q = motion.progress(t, self.comes, COMING)
            return 0.0 if self._lifts() else self.drop * (1 - q * q)
        q = motion.clamp01((t + 0.12) / (self.impact + 0.12))
        return self.drop * (1 - q * q)

    def _lifts(self) -> bool:
        """Whether the figure comes up from the step with its thing on top (it was standing there), instead of falling."""
        return self.waits and bool(self.icon) and not self.side

    def draw(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.st.px
        p, d = solids.palette(st), solids.lift(st, self.depth)
        since, up = t - self.impact, self._fall(t)
        hit = motion.shake(since) if since >= 0 else 0.0
        near = 1 - up / self.drop if self.drop > 1 else 1.0                    # its shadow closes as it comes
        here, tall = t >= self.comes or not self.waits, 1.0
        if self._lifts():
            near = tall = motion.ease_out(motion.progress(t, self.comes, COMING))
        elif not here:
            near = 0.0
        base = self.base - up
        live = solids.alive(st)
        glow = motion.wave(t, 0.1) if live else 0.5
        ground = self.floor - 0.3 * d.y
        solids.pool(cv, st, self.cx, ground, 0.75 * self.total_w + z(120), self.color, 0.16 + 0.24 * near + 0.08 * glow + 0.2 * min(hit, 1), 0.16)
        solids.contact(cv, st, self.cx, ground, (0.68 - 0.1 * near) * self.total_w, 0.15 + 0.4 * near, 0.09)
        self._ring(cv, since, ground)
        for x, back, size, power, i in self.cubes:
            self._cube(cv, x, back, size, power, i, since)
        if self.side:
            self._thing(cv, self.icon_x, self.floor - 0.35 * d.y, t, since, hit)
        solids.dust(cv, st, self.left, self.right + d.x, self.floor, since, mix(self.color, p.text, 0.3), 1.2)
        press = 0.05 * hit
        if here and tall > 0.01:
            with saved(cv), figures(cv, self.figures_stay):
                cv.translate(0, base)
                cv.scale(1.0, (1 - press) * tall)
                self._figure(cv, t, hit, p)
        if self.icon and not self.side:
            top = base - self._tall(self.size) * (1 - press) * tall - 0.45 * d.y * tall
            self._thing(cv, self.icon_x + 0.3 * d.x, top, t, since, hit)
        self.head.draw(cv, t)
        for k, row in enumerate(self.sub_rows):
            y = self.floor + z(26) + (k + 0.82) * 1.16 * self.sub_size
            kit.text(cv, st, row, st.safe[0] + st.safe_w / 2, y, "label", self.sub_size, p.text, "center", p=kit.printed(t, self.impact + 0.12 + 0.12 * k))
        if self.source:
            sets.source(cv, self, st.safe[0], self.low - 0.022 * st.H - z(8))

    def _figure(self, cv: Canvas, t: float, hit: float, p) -> None:
        """The figure on y = 0, its unit at its right. It counts to its value before it touches the ground."""
        st = self.st
        rows = [self._text(motion.progress(t, self.comes, self.count_dur + 0.12))] if self.counts else self.rows
        for k, row in enumerate(rows):
            y = -(len(rows) - 1 - k) * LEAD * self.size - self._word_h(self.size)
            w = st.measure(row, "number", self.size)
            x = self.left + (self.figure_w - w) * (1.0 if self.counts and not self.word else 0.5)     # (the units stay in their place while it counts)
            solids.extruded(cv, st, row, x, y, "number", self.size, self.color, self.depth, self.ink, hit)
            if solids.alive(st) and t >= self.impact:                                 # the light of the lamp goes over it
                at = x - 0.5 * self.size + motion.loop(t, 0.35) * (w + 1.4 * self.size)
                lean, band = 0.3 * self.size, 0.24 * self.size
                with saved(cv):
                    cv.clip(cv.text_path(row, x, y, "number", self.size))
                    cv.fill(poly([(at, y + 0.1 * self.size), (at + band, y + 0.1 * self.size), (at + band + lean, y - 0.9 * self.size),
                                  (at + lean, y - 0.9 * self.size)]), "#FFFFFF", 0.26)
        if self.word:
            size = WORD * self.size
            solids.extruded(cv, st, self.word, self.left + (self.figure_w - st.measure(self.word, "number", size)) / 2, 0, "number", size,
                            p.text if not p.light else mix(p.text, p.calm, 0.35), 0.6 * self.depth)
        if self.one_unit:
            solids.extruded(cv, st, self.one_unit, self.left + self.figure_w + self.gap, 0, "number", self.unit_size, p.text if not p.light else mix(p.text, p.calm, 0.35),
                          0.6 * self.depth)

    def _thing(self, cv: Canvas, x: float, foot: float, t: float, since: float, hit: float) -> None:
        """What the figure is about: it jumps with the blow, and again, less, for as long as the graphic lasts."""
        st = self.st
        own = st.theme.get("icon_inks") or {}
        color = icon_ink(st, self.icon)[0] if self.icon in own else self.color
        size = self.icon_size
        room = max(foot - size - self.roof, 0.0)
        jump = min(0.3 * size, room) * math.sin(math.pi * motion.progress(since, 0.0, 0.42)) if since >= 0 else 0.0
        rest = 0.0
        if solids.alive(st) and since >= 0.42:
            q = motion.loop(t, 0.55)
            rest = min(0.07 * size, room) * math.sin(math.pi * q / 0.22) if q < 0.22 else 0.0
        landed = motion.shake(since - 0.42) if since >= 0.42 else 0.0
        lean = 5 * math.sin(2 * math.pi * motion.progress(since, 0.0, 0.42)) if since >= 0 else 0.0
        lift = jump + rest
        if self.side:
            solids.pool(cv, st, x, foot, 0.8 * size, color, 0.28, 0.2)
        solids.contact(cv, st, x + 0.06 * size, foot, (0.5 - 0.3 * lift / size) * size, 0.5 * (1 - lift / size), 0.14)
        solids.standee(cv, st, self.icon, x, foot - lift, size, color, t, max(hit, landed), squash=0.08 * landed, turn=lean, shadow=0.0)

    def _ring(self, cv: Canvas, since: float, y: float) -> None:
        """The wave that leaves along the ground."""
        if not 0 <= since < 0.5:
            return
        st, q = self.st, since / 0.5
        r = 0.4 * self.total_w + (0.5 * self.total_w + st.px(260)) * motion.ease_out(q)
        with saved(cv):
            cv.translate(self.cx, y)
            cv.scale(1.0, 0.16)
            cv.stroke(circle(0, 0, r), mix(self.color, "#FFFFFF", 0.4), st.px(26) * (1 - q), 0.8 * (1 - q))

    def _cube(self, cv: Canvas, x: float, back: float, size: float, power: float, i: int, since: float) -> None:
        st, p = self.st, solids.palette(self.st)
        deep = solids.lift(st, max(1.6 * self.depth, st.px(130))).y
        foot = self.floor - back * deep
        q = motion.progress(since, 0.02 * i, 0.3 + 0.16 * power) if since >= 0 else 0.0
        up = st.px(130) * power * math.sin(math.pi * q)
        solids.contact(cv, st, x + 0.6 * size, foot, 0.7 * size, 0.4 * (1 - up / st.px(300)), 0.16)
        with saved(cv):
            cv.translate(x + size / 2, foot - size / 2 - up)
            if 0 < q < 1:
                cv.rotate((-1 if i % 2 else 1) * 90 * motion.ease_in_out(q))
            tint = self.color if i % 3 == 1 else p.calm
            solids.block(cv, st, -size / 2, -size / 2, size, size, 0.6 * size, tint)

    def sounds(self):
        return [("whoosh", 0.0), ("pop", self.impact)]

    def lines(self):
        return [x for x in (" ".join(self.head.rows), " ".join(self.sub_rows), self.source) if x]


__all__ = ["Number"]
