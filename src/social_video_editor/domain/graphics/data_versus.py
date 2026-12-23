"""`versus` in the solid look: two things face to face on their podiums, and what is compared as solid bars that grow from
the middle, both sides of a row on one scale. With a single row the podiums are the bars: they rise under the things.
"""
from __future__ import annotations

import math

from . import kit, motion, sets, solids
from .canvas import Canvas, saved
from .charts import Versus as FlatVersus
from .colors import mix
from .icons import icon_ink
from .lands import LEAD, lands
from .links import wordless
from .paths import circle, poly
from .scene import template


@template("versus")
class Versus(FlatVersus):
    """Two things face to face and up to five figures of each. Same keys as ever: left, right, rows, icons, title,
    source, color (docs/GRAPHICS.md)."""

    flat = FlatVersus
    scales = (1.0,)
    parallax = (1.0, 1.0, 1.4)
    still_place = True

    def layout(self) -> None:
        st = self.st
        self._read()
        self.inks = (self.color, solids.other_ink(st, self.color))
        self.tints = [icon_ink(st, ic)[0] if ic and ic in (st.theme.get("icon_inks") or {}) else c for ic, c in zip(self.icons, self.inks)]
        n = len(self.rows)
        self.duel = n == 1 and self.bars[0]                            # one figure each: the podiums are the bars
        self.tall = st.vertical if self.duel else st.W < 1.3 * st.H    # (a square is too narrow for the rows between the things)
        self.low = st.H < 1.5 * st.W                                   # little height for two things and their rows
        self.head = solids.Heading(self, st.px((88 if n < 4 else 76) if self.low else 108 if n < 4 else 96), 1 if self.low else 2)
        self.title_rows = self.head.rows
        x0, y0, x1, y1 = st.safe
        self.cx = (x0 + x1) / 2
        self.foot = y1 - (st.px(44) if self.source else 0)
        self.top = self.head.bottom + st.px(20)
        self._times(n)
        if self.duel:
            self._duel()
        elif self.tall:
            self._stacked(n)
        else:
            self._between(n)
        self.block = (st.safe_w, st.safe_h * self.fill)

    def _times(self, n: int) -> None:
        t0, tail = min(0.6, 0.2 * self.dur), min(1.3, 0.38 * self.dur)
        step = min(max((self.dur - t0 - tail) / n, 0.08), 1.5)
        self.starts = [t0 + i * step for i in range(n)]
        self.grow = min(0.55, max(0.9 * step, 0.25))
        self.slam = min(0.34, 0.6 * t0)
        self.rise, self.rising = self.starts[0] * 0.55, self.grow * 1.7          # a duel: its podiums are the bars
        told = lands(self.spec, n, self.dur, "versus", "rows")
        if told:
            self.starts, self.grow = [at - LEAD for at in told], LEAD
            self.rise, self.rising = self.starts[0], LEAD
        self.crown = min(self.starts[-1] + self.grow + 0.12, self.dur - 0.1)
        self.settle = min(self.crown + 0.6, self.dur)

    # ── the three compositions ───────────────────────────────────────────────
    def _named(self) -> float:
        """The names, as large as they fit on their podiums. → how high a podium must be to carry them"""
        st = self.st
        size, width = st.px(50 if self.tall else 44), 0.86 * self.pod_w - st.px(40)
        for lines in ((1, 2) if self.tall and self.low else (2,)):
            self.names = [solids.fitted(st, name, "label", size, width, lines) for name in (self.left, self.right)]
            if not any(row.endswith("…") for rows, _ in self.names for row in rows):
                break
        return max(solids.plate_size(st, rows, size)[1] for rows, size in self.names) + st.px(26)

    def _lines(self) -> None:
        """The words of each row, in a strip as high as they need, and the bars under it."""
        st, z = self.st, self.st.px
        least, width = solids.least(st), 2 * (self.track + self.gap_mid)
        self.value_size = max(self.value_size, least)
        self.label_size = max(self.label_size, least)
        self.air = 0.12 * self.value_size + solids.lift(st, z(30)).y + 0.6 * solids.line_width(st)
        free = self.pitch - z(12) - self.air
        self.words: list[tuple[list[str], float]] = []
        for (label, a, b, _), bars, nums in zip(self.rows, self.bars, self.nums):
            figures = max(st.measure(self._shown(v, n, 1.0), "number", self.value_size) for v, n in zip((a, b), nums)) if bars else 0.0
            wide = max(0.34 * width, width - 2 * (figures + 0.96 * self.value_size + z(30))) if bars else 0.9 * width
            rows, size = solids.fitted(st, label, "label", self.label_size, wide, 1)
            if bars and (size < self.label_size or rows[0].endswith("…")):      # in two, when there is room for them over a bar
                two, large = solids.fitted(st, label, "label", self.label_size, wide, 2)
                if free - 1.08 * len(two) * large >= z(24):
                    rows, size = two, large
            self.words.append((rows, size))
        self.bands = [max(self.value_size, 1.08 * len(rows) * size) for rows, size in self.words]
        self.bar_h = max(min(self.bar_h, *(free - b for b, bars in zip(self.bands, self.bars) if bars)), z(14)) if any(self.bars) else self.bar_h

    def _stacked(self, n: int) -> None:
        """Vertical: the two things on a step, and the rows on the front of the step."""
        st = self.st
        half = st.safe_w / 2
        self.side_x = (self.cx - 0.52 * half, self.cx + 0.52 * half)
        self.pod_w = 0.78 * half
        room, high = self.foot - self.top, self._named()
        self.pitch = min(max(0.56 * room / n, st.px(100)), (room - high - st.px(66 if self.low else 108) - st.px(112 if self.low else 180)) / n, st.px(205))
        self.floor = self.foot - n * self.pitch - st.px(34)
        self.row_top = [self.floor + st.px(34) + i * self.pitch for i in range(n)]
        self.pod_h = max(min(st.px(150), 0.24 * (self.floor - self.top)), high)
        self.size = min(self.floor - self.top - self.pod_h - st.px(30 if self.low else 74), 0.86 * half)
        self.track, self.gap_mid = half - st.px(24), st.px(12)
        self.value_size = min(st.px(64), 0.36 * self.pitch)
        self.label_size, self.bar_h = min(st.px(40), 0.27 * self.pitch), min(st.px(62), 0.32 * self.pitch)
        self._lines()
        self.vs = (self.cx - st.px(10), self.floor - 0.5 * self.pod_h, st.px(60))
        self.depth = st.px(56)

    def _between(self, n: int) -> None:
        """Landscape: a thing at each side, large, and the rows between them."""
        st = self.st
        self.floor = self.foot - st.px(26)
        self.pod_w = 0.225 * st.safe_w
        self.side_x = (st.safe[0] + self.pod_w / 2, st.safe[2] - self.pod_w / 2 - st.px(24))
        self.pod_h = max(st.px(176), self._named())
        self.size = min(self.floor - self.top - self.pod_h - st.px(56), 1.02 * self.pod_w)
        r, under = st.px(56 if n < 5 else 46), st.px(44 if n < 5 else 28)
        aside = self.head.wide < self.cx - r - st.safe[0] - st.px(70)
        self.vs = (self.cx, (st.safe[1] if aside else self.top) + r + st.px(16), r)      # beside the title when there is room
        top = self.vs[1] + r + st.px(20)
        self.pitch = min((self.foot - under - top) / n, st.px(176))
        spare = self.foot - under - top - n * self.pitch
        self.row_top = [top + spare / 2 + i * self.pitch for i in range(n)]
        self.gap_mid = st.px(12)
        self.track = (self.side_x[1] - self.side_x[0] - self.pod_w) / 2 - st.px(66)
        self.value_size = min(st.px(64), 0.44 * self.pitch)
        self.label_size, self.bar_h = min(st.px(40), 0.30 * self.pitch), min(st.px(56), 0.36 * self.pitch)
        self._lines()
        self.depth = st.px(64)

    def _duel(self) -> None:
        """One figure each: two podiums from the same floor, as high as their figures."""
        st = self.st
        self.floor = self.foot - st.px(220 if st.vertical else 168)
        half = st.safe_w / 2
        off = (0.5 if st.vertical else 0.36) * half
        self.side_x = (self.cx - off, self.cx + off)
        self.pod_w = (0.72 if st.vertical else 0.46) * half
        self._named()
        room = self.floor - self.top
        self.size = min((0.36 if st.vertical else 0.38) * room, 0.92 * self.pod_w)
        self.most = room - self.size - st.px(36)
        self.pod_h, self.depth = 0.0, st.px(84)
        a, b = self.sizes[0]
        self.heights = [self.most * v / max(a, b) for v in (a, b)]
        self.value_size = min(kit.fit_size(st, self._shown(v, n, 1.0), "number", st.px(104 if st.vertical else 92), 0.72 * self.pod_w)
                              for v, n in zip(self.rows[0][1:3], self.nums[0]))
        self.vs = (self.cx, self.floor - st.px(100), st.px(66))
        self.row_top, self.pitch = [self.floor], st.px(200)

    def fits(self) -> bool:
        return self.size >= self.st.px(105) and (self.duel or self.pitch >= max(self.bands) + self.air + self.st.px(24))

    # ── hooks ────────────────────────────────────────────────────────────────
    def focus(self):
        side = self.champion
        if side is None:
            return self.cx, self.floor - 0.4 * self.size
        return self.side_x[side], self.floor - self._height(side, self.dur) - 0.5 * self.size

    def shines(self) -> float:
        return self.crown

    def on_stage(self) -> bool:
        return True

    def horizon_line(self) -> float:
        return self.floor - solids.lift(self.st, 2.4 * self.depth).y

    def scenery(self, cv: Canvas, t: float) -> None:
        st = self.st
        d = solids.lift(st, 2.4 * self.depth)
        solids.room(cv, st, self.floor - d.y, (self.cx, self.floor - 0.9 * self.size), self.inks[0], floor=False)
        for side in (0, 1):                                            # the light of each side on the wall behind it
            solids.pool(cv, st, self.side_x[side], self.floor - 0.7 * self.size - self.pod_h, 1.3 * self.pod_w, self.inks[side], 0.34, 1.1)
        solids.step(cv, st, self.floor, 2.4 * self.depth, self.cx, self.inks[0])

    # ── drawing ──────────────────────────────────────────────────────────────
    def _height(self, side: int, t: float) -> float:
        """How high a podium is at `t`."""
        if not self.duel:
            up = motion.action(motion.progress(t, self.crown, 0.45)) if self.champion == side else 0.0
            return self.pod_h + self.st.px(34) * up
        low = min(self.st.px(16), self.heights[side])
        p = motion.progress(t, self.rise, self.rising)
        return max(low, self.heights[side] * motion.ease_out(p)) if p < 1 else self.heights[side]

    def _won(self, i: int, side: int, t: float) -> bool:
        return self.rows[i][3] == side and t >= self.starts[i] + self.grow

    def _color(self, i: int, side: int, t: float) -> str:
        """Its own color; once a row has a winner, the other side goes quiet."""
        best = self.rows[i][3]
        p = motion.ease_out(motion.progress(t, self.starts[i] + self.grow, 0.25))
        return self.inks[side] if best in (None, side) else mix(self.inks[side], solids.palette(self.st).calm, 0.85 * p)

    def _check(self, cv: Canvas, x: float, y: float, r: float, i: int, t: float) -> None:
        if wordless(cv):
            return
        st = self.st
        mp = motion.progress(t, self.starts[i] + self.grow, 0.28)
        kit.badge(cv, st, x, y, r, st.theme["colors"]["paper"], scale=motion.stamp_scale(motion.ease_out(mp), 0.4))
        kit.draw_element("check", cv, st, x, y, t, color=st.theme["colors"].get("good", self.color), p=motion.ease_out(mp), size=1.15 * r)

    def _corner(self, cv: Canvas, side: int, t: float) -> None:
        """A podium with its thing on top, and its name on the front."""
        st = self.st
        x, w, h, color = self.side_x[side], self.pod_w, self._height(side, t), self.inks[side]
        champion = self.champion == side and t >= self.crown
        came = 1 - motion.ease_out(motion.progress(t, 0.0, 0.42))
        away = (-1 if side == 0 else 1) * st.px(120) * came
        x += away
        hit = motion.shake(t - self.slam)
        d = solids.lift(st, self.depth)
        solids.contact(cv, st, x + d.x * 0.6, self.floor, 0.66 * w, 0.5, 0.12)
        glow = motion.wave(t, 0.5 * side) if solids.alive(st) else 0.5
        solids.pool(cv, st, x, self.floor, 0.95 * w, color, 0.3 + 0.12 * glow + (0.3 if champion else 0.0), 0.16)
        body = self._color(0, side, t) if self.duel else mix(color, solids.palette(st).base, 0.1 if champion else 0.44)
        if h > 0.5:
            solids.block(cv, st, x - w / 2, self.floor - h, w, h, self.depth, body, self.ink if champion else None)
        if self.duel:
            self._rungs(cv, x, h, t)
        top = self.floor - h
        hop = min(st.px(54), max(top - d.y * 0.42 - self.size - self.head.bottom - st.px(8), 0.0)) * abs(math.sin(math.pi * motion.progress(t, self.crown, 0.5))) if champion else 0.0
        bob = st.px(5) * motion.wave(t, 0.37 * side) if solids.alive(st) else 0.0
        fall = st.px(70) * came
        lean = (3.0 if side == 0 else -3.0) * hit
        foot = top - d.y * 0.42 - hop - bob - fall
        live = motion.shake(t - self.crown) if champion else 0.6 * hit
        if self.icons[side]:
            solids.contact(cv, st, x + d.x * 0.5, top - d.y * 0.4, 0.44 * self.size, 0.45, 0.14)
            solids.standee(cv, st, self.icons[side], x + d.x * 0.3, foot, self.size, self.tints[side], t, live, squash=0.09 * hit, turn=lean, shadow=0.0)
        else:
            solids.crate(cv, st, x + d.x * 0.2, foot, 0.94 * self.size, self.tints[side], t, 0.09 * hit, live)
        if champion:
            box = (x - self.size / 2, foot - self.size, self.size, self.size)
            kit.sparkles(cv, st, box, t, seed=17, size=st.px(26), appear=motion.progress(t, self.crown, 0.3))
        self._name(cv, side, x, top, h, t, champion)

    def _name(self, cv: Canvas, side: int, x: float, top: float, h: float, t: float, champion: bool) -> None:
        st = self.st
        fill, color = (self.inks[side], st.theme["colors"]["bg"] if not solids.palette(st).light else "#FFFFFF") if champion else (None, None)
        rows, size = self.names[side]
        if self.duel:
            y = self.floor + st.px(60 if st.vertical else 48)
        else:
            y = top + 0.5 * self.pod_h
        solids.plate(cv, st, rows, x, y, size, side, fill, color)

    def _rungs(self, cv: Canvas, x: float, h: float, t: float) -> None:
        """The same marks on both podiums, every tenth of the larger one: something to count the heights with."""
        st = self.st
        p = solids.palette(st)
        for k in range(1, 10):
            y = k * self.most / 10
            if y < h - st.px(6):
                long = 0.2 if k == 5 else 0.1
                cv.stroke(poly([(x - self.pod_w / 2, self.floor - y), (x + (long - 0.5) * self.pod_w, self.floor - y)], closed=False), p.ink, st.px(4), 0.4, cap="butt")

    def _emblem(self, cv: Canvas, t: float) -> None:
        st, c = self.st, self.st.theme["colors"]
        x, y, r = self.vs
        p = motion.progress(t, self.slam - 0.16, 0.2)
        if t < self.slam - 0.16 and self.slam > 0.2 or wordless(cv):
            return
        since = t - self.slam
        rock = 5.0 * (motion.wave(t, 0.1) - 0.5) if solids.alive(st) else 0.0
        size = (1.9 - 0.9 * motion.ease_out(p)) * (1 + 0.1 * motion.shake(since))
        told = not self.duel and self.champion is not None and t >= self.crown
        if told:
            size *= 1.12 + 0.3 * motion.shake(t - self.crown)
        if 0 <= since < 0.5:                                           # a ring opens from the blow
            q = since / 0.5
            cv.stroke(circle(x, y, r * (1.1 + 1.6 * motion.ease_out(q))), self.color, st.px(12) * (1 - q), 0.8 * (1 - q))
        with kit.tilted(cv, -6 + rock, x, y, size):
            d = solids.lift(st, st.px(44))
            dark = c["bg"] if not solids.palette(st).light else c["paper"]
            for i in range(8, 0, -1):
                cv.fill(circle(x + d.x * i / 8, y - d.y * i / 8, r), mix(self.color, dark, 0.45 + 0.02 * i))
            kit.badge(cv, st, x, y, r, self.color)
            said, size = "VS", 0.95 * r
            if told:                                                   # it ends as the score, in the order of the two sides
                said = f"{self.wins[0]}–{self.wins[1]}"
                size = kit.fit_size(st, said, "number", size, 1.62 * r)
            kit.text(cv, st, said, x, y + 0.36 * size, "number", size, c["ink"], "center")

    # ── the rows ─────────────────────────────────────────────────────────────
    def _row(self, cv: Canvas, i: int, t: float) -> None:
        st, z = self.st, self.st.px
        p = solids.palette(st)
        _, a, b, _ = self.rows[i]
        y, start = self.row_top[i], self.starts[i]
        line = y + 0.5 * self.bands[i]                                  # the middle of the words
        bar = y + self.bands[i] + self.air
        q = motion.progress(t, start, self.grow)
        on = t >= start
        width = 2 * (self.track + self.gap_mid)
        texts = [self._shown(v, n, q) for v, n in zip((a, b), self.nums[i])]
        finals = [self._shown(v, n, 1.0) for v, n in zip((a, b), self.nums[i])]
        r = 0.4 * self.value_size
        if self.bars[i]:
            rows, size = self.words[i]
            most = (width - max(st.measure(k, "label", size) for k in rows)) / 2 - 2.4 * r - z(30)
            self._words(cv, rows, self.cx, line, size, p.text if on else p.quiet)
            for side, (text, final) in enumerate(zip(texts, finals)):
                sign = -1 if side == 0 else 1
                x = self.cx + sign * self.gap_mid
                bx = x if side else x - self.track
                solids.slot(cv, st, bx, bar, self.track, self.bar_h, z(30))
                full = self.track * self.sizes[i][side] / max(self.sizes[i])
                cur = full * motion.ease_out(q)
                color = self._color(i, side, t)
                if cur > 0.5:
                    won = self._won(i, side, t)
                    shake = motion.shake(t - start - self.grow) if won else 0.0
                    solids.block(cv, st, x if side else x - cur, bar, cur, self.bar_h, z(30), color, self.ink if won and side == 0 else None, shake)
                    self._sweep(cv, x, bar, cur, sign, i, t)
                if q > 0:
                    size = kit.fit_size(st, final, "number", self.value_size, most)
                    end = self.cx + sign * width / 2
                    kit.text(cv, st, text, end, line + 0.36 * size, "number", size, p.text, "left" if side == 0 else "right", p=kit.printed(t, start))
                    if self._won(i, side, t):
                        self._check(cv, end - sign * (st.measure(final, "number", size) + z(16) + r), line, r, i, t)
            return
        rows, size = self.words[i]                                      # words, or what cannot be compared
        self._words(cv, rows, self.cx, line, size, p.text if on else p.quiet)
        if q <= 0:
            return
        for side, val in enumerate((a, b)):
            sign = -1 if side == 0 else 1
            rows, size = solids.fitted(st, val, "label", max(0.74 * self.value_size, solids.least(st)), 0.44 * width - 2.2 * r, 1)
            x, cy = self.cx + sign * width / 4, bar + 0.42 * self.bar_h
            won = self._won(i, side, t)
            solids.plate(cv, st, rows, x, cy, size, i + side, self._color(i, side, t) if won else None,
                       (st.theme["colors"]["bg"] if not p.light else "#FFFFFF") if won else None, scale=motion.stamp_scale(q, 0.5))
            if won:
                self._check(cv, x + sign * (solids.plate_size(st, rows, size)[0] / 2 + 1.1 * r), cy, r, i, t)

    def _words(self, cv: Canvas, rows: list[str], x: float, y: float, size: float, color: str) -> None:
        for k, row in enumerate(rows):
            kit.text(cv, self.st, row, x, y + (k - (len(rows) - 1) / 2) * 1.05 * size + 0.35 * size, "label", size, color, "center")

    def _sweep(self, cv: Canvas, x: float, y: float, w: float, sign: int, i: int, t: float) -> None:
        """A light that goes along a bar now and then."""
        if not solids.alive(self.st) or t < self.starts[i] + self.grow or w < self.bar_h:
            return
        at = motion.loop(t, 0.23 * i) * (w + self.bar_h)
        a, b = max(at - 0.7 * self.bar_h, 0.0), min(at, w)
        if b > a:
            lo, hi = sorted((x + sign * a, x + sign * b))
            cv.fill(poly([(lo, y), (hi, y), (hi, y + self.bar_h), (lo, y + self.bar_h)]), "#FFFFFF", 0.22)

    def _face(self, cv: Canvas, t: float) -> None:
        """What is compared in a duel, and the figures on the podiums (under them when one is too low for its figure)."""
        st = self.st
        p, q = solids.palette(st), motion.progress(t, self.rise, self.rising)
        label, a, b, _ = self.rows[0]
        low = min(self.heights) < 1.5 * self.value_size
        y = self.floor + st.px(166 if st.vertical else 122)
        size = st.px(44)
        between = 2 * abs(self.side_x[1] - self.cx) if not st.vertical or low else 0.94 * st.safe_w
        rows, size = solids.fitted(st, label, "label", size, between - (1.0 * self.pod_w if low else 0), 1)
        self._words(cv, rows, self.cx, y, size, p.text)
        for side, (val, num) in enumerate(zip((a, b), self.nums[0])):
            x = self.side_x[side]
            text = self._shown(val, num, q)
            at = y + 0.36 * self.value_size if low else self.floor - self._height(side, t) + 1.12 * self.value_size
            size = self.value_size * (0.8 if low else 1.0)
            if not low and self._height(side, t) < 1.4 * self.value_size:
                continue
            color = p.text if low else self._over(self._color(0, side, t))
            kit.text(cv, st, text, x, at, "number", size, color, "center")
            if self._won(0, side, t):
                self._check(cv, x + self.pod_w / 2 - st.px(8), self.floor - self._height(side, t) + st.px(10), st.px(40), 0, t)

    def _over(self, color: str) -> str:
        """The ink that is read on a solid of this color."""
        return solids.over(self.st, color)

    def draw(self, cv: Canvas, t: float) -> None:
        st = self.st
        for side in (0, 1):
            self._corner(cv, side, t)
        solids.dust(cv, st, self.side_x[0] - self.pod_w / 2, self.side_x[1] + self.pod_w / 2, self.floor, t - self.slam, self.color, 0.7)
        if self.duel:
            self._face(cv, t)
        else:
            for i in range(len(self.rows)):
                self._row(cv, i, t)
        self._emblem(cv, t)
        if self.champion is not None and t >= self.crown:              # the marker lands over the winner
            with saved(cv):
                fall = st.px(160) * (1 - motion.ease_out(motion.progress(t, self.crown, 0.35)))
                bob = st.px(8) * motion.wave(t, 0.2, 2) if solids.alive(st) else 0.0
                x = self.side_x[self.champion] + (-0.42 if self.duel else 0.5) * self.pod_w - st.px(6)
                y = self.floor - self._height(self.champion, t) - st.px(34)
                solids.runner(cv, st, x, y - fall - bob, t, 1.25, self.inks[self.champion])
        self.head.draw(cv, t)
        if self.source:
            sets.source(cv, self, st.safe[0], st.safe[3] - st.px(8))


__all__ = ["Versus"]
