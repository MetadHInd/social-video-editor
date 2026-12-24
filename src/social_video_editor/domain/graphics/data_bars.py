"""`bars` in the solid look: solid columns that rise from zero (or lie on their side when names or figures are long), the
one that is the point in color, and a line at its height to compare the others with.

Fronts face the camera, all from the same zero and on one scale. When something is below zero, zero is a shelf: what is
under it hangs from it.
"""
from __future__ import annotations

import math

from ..models import PlanError
from . import kit, motion, sets, solids
from .canvas import Canvas
from .colors import mix
from .icons import ICONS, icon_ink, label_icon
from .lands import LEAD, lands
from .paths import Point, circle, poly, rect
from .scene import template
from .templates import Bars as FlatBars
from .templates import _icon_name


@template("bars")
class Bars(FlatBars):
    """Compare 1-8 values. Same keys as ever: data, unit, prefix, title, source, highlight, max, color; and `icon`, the thing
    that is measured (default: the one of the labels or of the title; `-` = none) (docs/GRAPHICS.md)."""

    flat = FlatBars
    scales = (1.0,)
    parallax = (1.0, 1.0, 1.4)
    still_place = True

    def layout(self) -> None:
        st, z, sp = self.st, self.st.px, self.spec
        self._read()
        n, tall = len(self.values), st.W < 1.3 * st.H
        self.tall = tall
        self.foot = st.safe[3] - (z(44) if self.source else 0)
        asked = str(sp.get("icon") or "").strip()
        named = [] if asked == "-" else [label_icon(lb) for lb in self.labels]
        self.icons: list[str | None] = [None] * n
        many = sum(1 for ic in named if ic) * 2 > n
        thing = _icon_name(asked) if asked and asked != "-" else None if asked or many else label_icon(str(sp.get("title") or "").replace("|", " ")) if sp.get("title") else None
        if asked and asked != "-" and thing is None:
            raise PlanError(f"Graphic 'bars': no illustration called '{asked}' ({', '.join(sorted(ICONS))})")
        self.beside = thing if not tall and n <= 4 else None            # large, at the left, when there is room for it
        if thing and not self.beside:
            self.icons[self.hi] = thing                                 # or on the one that is the point
        elif not thing and many:                                        # each thing on its own column
            self.icons = named
        self.up = kit.element_box("marker", st, scale=1.2)[1]
        self.stand = False
        ways = (True, False) if not tall and n <= 5 else (False,)        # wide: the words in a column of their own, and the bars as tall as the frame lets them
        for icons in (self.icons, [None] * n):                          # (the columns matter more than what stands on them)
            for column in ways:
                if not self.stand:
                    self.icons = icons
                    self._title(column)
                    self.stand = self._columns()
        if not self.stand:
            self._lying()
        self.title_rows = self.head.rows
        self._times(n)
        self.block = (st.safe_w, st.safe_h * self.fill)

    def _times(self, n: int) -> None:
        """One after another, and the one that is the point the last; or each one at its time (lands.py)."""
        told = lands(self.spec, n, self.dur, "bars", "bars")
        if told:
            self.grow = LEAD
            self.starts = [at - LEAD for at in told]
            self.landed, self.leveled = told[self.hi], told[-1]
            self.settle = min(told[-1] + 0.7, self.dur)
            return
        rest = min(max(0.36 * self.dur, 0.4), 2.2)
        self.grow = min(0.75, 0.4 * self.dur)
        pace = min(max((self.dur - rest - self.grow) / max(n - 0.6, 1), 0.03), 0.9)
        order = [i for i in range(n) if i != self.hi] + [self.hi]
        self.starts = [0.0] * n
        for k, i in enumerate(order):
            self.starts[i] = (k - 0.4 * (n > 1)) * pace - (0.12 if n == 1 else 0.0)      # (at the cut the first is already rising)
        self.landed = self.starts[self.hi] + self.grow
        self.leveled = self.landed                                     # when its line goes along the others
        self.settle = min(self.landed + 0.7, self.dur)

    def _title(self, column: bool) -> None:
        """The title over the bars, or (column) at their left, with the thing that is measured under it."""
        st, z = self.st, self.st.px
        x0, y0, _, _ = st.safe
        self.roof, self.left = y0, x0
        if column and (self.beside or str(self.spec.get("title") or "").strip()):
            wide = 0.31 * st.safe_w
            self.head = solids.Heading(self, z(104), 3, width=wide)
            high = self.head.bottom - y0
            self.thing_size = min(z(360), self.foot - y0 - high - z(110)) if self.beside else 0.0
            if not self.beside:                                         # (in the middle of its column)
                self.head = solids.Heading(self, z(104), 3, at=(x0, y0 + 0.4 * max(self.foot - y0 - high, 0.0)), width=wide)
            self.left = x0 + wide + z(70)
            return
        self.head = solids.Heading(self, z(108 if self.tall else 80), 2 if self.tall else 1)
        self.roof = self.head.bottom + z(12)
        if self.beside:
            self.left, self.thing_size = x0 + z(470), min(z(400), 0.72 * (self.foot - z(90) - self.roof))

    # ── the two compositions ─────────────────────────────────────────────────
    def _columns(self) -> bool:
        """Standing columns. False when names or figures would be too small to read under and over them, or they too low."""
        st, z = self.st, self.st.px
        n, tall, least = len(self.values), self.tall, solids.least(st)
        x1, wide = st.safe[2], st.safe[2] - self.left
        pitch = min(wide / n, z(400 if tall else 330))
        self.bar = min(0.66 * pitch, z(300)) if tall else min(0.56 * pitch, z(168))
        self.depth = min(z(110), 0.42 * self.bar) if tall else min(z(54), 0.36 * self.bar)
        d = solids.lift(st, self.depth)
        self.name_size = z(44 if tall else 38)
        names = [solids.fitted(st, lb, "label", self.name_size, pitch - z(20), 2) if lb else ([], self.name_size) for lb in self.labels]
        self.name_size = min(size for _, size in names)
        names = [solids.fitted(st, lb, "label", self.name_size, pitch - z(20), 2)[0] if lb else [] for lb in self.labels]
        size = z(108 if tall else 88)
        size *= min(1.0, *((pitch - z(14)) / self._wide(v, size) for v in self.values))
        if n > 1 and (size < z(44) or self.name_size < least - 0.01 or any(r.endswith("…") for rows in names for r in rows)):
            return False
        self.name_rows, self.value_size, self.unit_size = names, size, self._unit(size)
        left = self.left + (x1 - self.left - n * pitch) / 2
        self.xs = [left + (i + 0.5) * pitch - 0.35 * d.x for i in range(n)]
        self.names_h = (max((len(r) for r in names), default=0) * 1.12 * self.name_size + z(34)) if any(names) else z(10)
        self.floor = self.foot - self.names_h - z(14 if tall else 4)
        self.thing = min(0.92 * self.bar, z(230 if tall else 150)) if any(self.icons) else 0.0
        under = self.value_size * 1.15 + z(12) + self._under(min(self.values) == self.values[self.hi]) if min(self.values) < 0 else 0.0
        room = self.floor - under - self.roof                           # for the whole scale, and for each with what it carries
        whole, tops = self.top - self.low, [max(v, 0.0) - self.low for v in self.values]
        while True:
            over = [self.value_size * 0.8 + (0.4 * d.y + 1.1 * self.thing + z(26) if self.icons[i] else d.y + (self.up + z(20) if i == self.hi else z(22)))
                    for i in range(n)]
            self.scale = min((room - d.y - z(16)) / whole, *((room - o) / max(v, 0.01 * whole) for o, v in zip(over, tops)))
            if tall or not self.thing or self.thing <= 0.235 * max(tops) * self.scale:
                break
            self.thing *= 0.93                                          # what stands on them is not the point: under a quarter of the tallest
        self.zero = self.floor - under + self.low * self.scale
        self.span = (left, left + n * pitch)
        return self.scale * whole >= (z(240) if tall else 0.4 * st.H if self.low >= 0 else z(300))

    def _unit(self, size: float) -> float:
        """The letters of the unit beside a figure of this size."""
        return min(max(0.5 * size, solids.least(self.st)), size)

    def _under(self, here: bool) -> float:
        """Air between a hanging column and its figure: the marker goes there on the one that is the point."""
        return 0.7 * self.up if here else 0.0

    def _lying(self) -> None:
        """Bars on their side, one under another: for many values, long names or long figures."""
        st, z = self.st, self.st.px
        n, tall = len(self.values), self.tall
        x0, _, x1, _ = st.safe
        self.icons, self.thing, self.beside = [None] * n, 0.0, None
        self._title(False)
        self.floor = self.foot - z(8)
        room = self.floor - self.roof - z(16)
        self.pitch = min(room / n, z(230 if tall else 150))
        self.bar = min((0.42 if tall else 0.52) * self.pitch, z(96 if tall else 74))
        self.depth = min(0.7 * self.bar, z(60))
        d = solids.lift(st, self.depth)
        least = solids.least(st)
        self.name_size = max(min(z(46 if tall else 38), 0.3 * self.pitch if tall else 0.42 * self.pitch), least)
        size = max(min(z(84 if tall else 72), 0.4 * self.pitch if tall else 0.6 * self.pitch), least)
        if tall:                                                       # (the words are over the bar)
            self.bar = min(self.bar, self.pitch - 1.12 * max(self.name_size, size) - z(6))
        size *= min(1.0, *((0.52 if tall else 0.27) * st.safe_w / self._wide(v, size) for v in self.values))
        self.value_size, self.unit_size = size, self._unit(size)
        wide = max(self._wide(v, size) for v in self.values)
        two = 1 if tall or self.pitch < z(96) else 2
        name_w = st.safe_w - wide - z(40) if tall else 0.3 * st.safe_w
        names = [solids.fitted(st, lb, "label", self.name_size, name_w, two) if lb else ([], self.name_size) for lb in self.labels]
        self.name_rows, self.name_sizes = [r for r, _ in names], [s for _, s in names]
        if tall:
            left, right = x0, x1 - d.x
        else:
            left = x0 + max((st.measure(r, "label", s) for rows, s in names for r in rows), default=0.0) + z(30)
            right = x1 - wide - d.x - z(30)
        self.span = (left, right)
        self.scale = (right - left) / (self.top - self.low)
        self.zero = left - self.low * self.scale
        top = self.roof + (room - n * self.pitch) / 2 + z(8)
        self.ys = [top + (i + 1) * self.pitch - self.bar - (0.04 * self.pitch if tall else 0.5 * (self.pitch - self.bar) - 0.5 * d.y) for i in range(n)]

    def fits(self) -> bool:
        st = self.st
        return self.value_size >= st.px(30) and (self.stand or self.span[1] - self.span[0] > 0.3 * st.safe_w)

    # ── figures ──────────────────────────────────────────────────────────────
    def _wide(self, v: float, size: float) -> float:
        st = self.st
        w = max(st.measure(self._text(x), "number", size) for x in (v, 0.5 * v))
        return w + (st.px(10) + st.measure(self.unit, "number", self._unit(size)) if self.unit else 0.0)

    def _figure(self, cv: Canvas | None, i: int, x: float, y: float, p: float, anchor: str) -> None:
        """A value with its unit; it counts as its bar grows, so both always say the same. (Without a canvas: only its place.)"""
        st, z = self.st, self.st.px
        text = self._text(self.values[i] * p)
        ink = solids.palette(st)
        w = st.measure(text, "number", self.value_size)
        full = w + (z(10) + st.measure(self.unit, "number", self.unit_size) if self.unit else 0.0)
        left = x - {"left": 0.0, "center": 0.5, "right": 1.0}[anchor] * full
        left = min(max(left, st.safe[0]), st.safe[2] - full)
        self._words.append((left - z(12), y - 0.8 * self.value_size, left + full + z(12), y + 0.24 * self.value_size))
        if cv is None:
            return
        color = mix(self.color, ink.text, 0.25 if not ink.light else 0.1) if i == self.hi else ink.text
        shown = kit.printed(self._now, self.starts[i])
        kit.text(cv, st, text, left, y, "number", self.value_size, color, p=shown)
        if self.unit:
            kit.text(cv, st, self.unit, left + w + z(10), y, "number", self.unit_size, ink.text, p=shown)

    def _grown(self, i: int, t: float) -> float:
        """How much of a bar is there at `t` (0-1). It never goes past its value."""
        return motion.ease_out(motion.progress(t, self.starts[i], self.grow))

    def _tint(self, i: int) -> str:
        p = solids.palette(self.st)
        return self.color if i == self.hi else mix(p.calm, self.color, 0.1)

    # ── hooks ────────────────────────────────────────────────────────────────
    def focus(self) -> Point:
        at = self.zero - self.values[self.hi] * self.scale if self.stand else self.zero + self.values[self.hi] * self.scale
        return (self.xs[self.hi], at) if self.stand else (at, self.ys[self.hi] + self.bar / 2)

    def shines(self) -> float:
        return max(self.landed, 0.0)

    def on_stage(self) -> bool:
        return True

    def horizon_line(self) -> float:
        return self.floor - solids.lift(self.st, self._deep()).y

    def _deep(self) -> float:
        return 1.8 * self.depth if self.stand else self.st.px(110)

    def scenery(self, cv: Canvas, t: float) -> None:
        st = self.st
        deep = self._deep()
        d = solids.lift(st, deep)
        x = self.xs[self.hi] if self.stand else self.span[0]
        solids.room(cv, st, self.floor - d.y, self.focus(), self.color, floor=False)
        solids.step(cv, st, self.floor, deep, x, self.color)

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        st = self.st
        self._now, self._words = t, []
        (self._draw_columns if self.stand else self._draw_lying)(cv, t)
        self.head.draw(cv, t)
        if self.source:
            sets.source(cv, self, st.safe[0], st.safe[3] - st.px(8))

    def _shelf(self, cv: Canvas) -> None:
        """Zero, when something is below it."""
        st, z = self.st, self.st.px
        if self.low >= 0:
            return
        p = solids.palette(st)
        a, b = self.span
        if self.stand:
            d = solids.lift(st, self.depth)
            cv.fill(poly([(a, self.zero), (a + d.x, self.zero - d.y), (b + d.x, self.zero - d.y), (b, self.zero)]), p.text, 0.16)
            cv.fill(rect(a, self.zero - z(3), b - a, z(6)), p.text, 0.9)
        else:
            for y in self.ys:
                cv.fill(rect(self.zero - z(3), y - 0.14 * self.bar, z(6), 1.28 * self.bar), p.text, 0.9)

    def _draw_columns(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.st.px
        p, d, w = solids.palette(st), solids.lift(st, self.depth), self.bar
        full = self.top * self.scale
        for i, x in enumerate(self.xs):                                 # the place of each one, as tall as the scale
            solids.contact(cv, st, x + 0.6 * d.x, self.floor, 0.62 * w, 0.4, 0.12)
            if full > 1:
                solids.slot(cv, st, x - w / 2, self.zero - full, w, full, self.depth)
        self._shelf(cv)
        order = sorted(range(len(self.xs)), key=lambda i: self.xs[i])
        later = []
        for i in order:
            x, v, q = self.xs[i], self.values[i], self._grown(i, t)
            h = abs(v) * self.scale * q
            here, since = i == self.hi, t - self.starts[i] - self.grow
            hit = motion.shake(since) if since >= 0 else 0.0
            y = self.zero - h if v >= 0 else self.zero
            if here:
                glow = motion.wave(t, 0.2) if solids.alive(st) else 0.5
                solids.pool(cv, st, x, self.floor, 1.25 * w, self.color, (0.25 + 0.1 * glow) * q + 0.2 * min(hit, 1), 0.2)
            if h > 0.5:
                solids.block(cv, st, x - w / 2, y, w, h, self.depth, self._tint(i), self.ink if here else None, hit if here else 0.0)
                self._sweep(cv, x - w / 2, y, w, h, i, t)
            tip = self.zero - h if v >= 0 else self.zero                # where a thing stands: on it, or on the shelf
            size = hop = rest = 0.0
            over = d.y
            if self.icons[i]:
                size = self.thing * (0.6 + 0.4 * motion.ease_out(motion.clamp01((t + 0.2) / 0.3)))
                hop = 0.12 * size * math.sin(math.pi * motion.progress(since, 0, 0.3)) if since >= 0 else 0.0
                rest = z(4) * motion.wave(t, 0.31 * i) if solids.alive(st) else 0.0
                over = 0.4 * d.y + 1.1 * self.thing + hop + rest             # (its figure goes up with it)
            lift = (self.up + z(20)) if here and not self.icons[i] else z(22)
            at = (x, self.zero + h + self._under(here) + self.value_size * 0.95) if v < 0 else (x + 0.35 * d.x, tip - over - lift)
            if t >= self.starts[i]:
                self._figure(None, i, *at, q, "center")
            later.append((i, x, tip, q, hit, size, hop + rest, at))
        self._level(cv, t)                                             # behind the things and off the words
        for i, x, tip, q, hit, size, up, at in later:
            here = i == self.hi
            if self.icons[i]:
                own = st.theme.get("icon_inks") or {}
                color = self.color if here else icon_ink(st, self.icons[i])[0] if self.icons[i] in own else p.calm
                solids.contact(cv, st, x + 0.5 * d.x, tip - 0.45 * d.y, 0.42 * size, 0.45, 0.16)
                solids.standee(cv, st, self.icons[i], x + 0.35 * d.x, tip - 0.4 * d.y - up, size, color, t, hit, squash=0.08 * hit, shadow=0.0)
            if t >= self.starts[i]:
                self._figure(cv, i, *at, q, "center")
            color = p.text if here or q > 0.05 else p.quiet
            for k, row in enumerate(self.name_rows[i]):
                kit.text(cv, st, row, x, self.floor + z(24) + (k + 0.8) * 1.12 * self.name_size, "label", self.name_size, color, "center")
        if self.beside:                                                 # the thing itself, that jumps when its figure lands
            hit = motion.shake(t - self.landed) if t >= self.landed else 0.0
            size = self.thing_size
            came = 1 - motion.ease_out(motion.clamp01((t + 0.12) / 0.4))
            hop = 0.14 * size * math.sin(math.pi * motion.progress(t, self.landed, 0.34))
            rest = z(5) * motion.wave(t, 0.4) if solids.alive(st) else 0.0
            x = (st.safe[0] + self.left - z(70)) / 2
            solids.pool(cv, st, x, self.floor - 0.4 * d.y, 0.9 * size, self.color, 0.3, 0.2)
            solids.contact(cv, st, x + 0.08 * size, self.floor - 0.35 * d.y, 0.5 * size, 0.55, 0.14)
            solids.standee(cv, st, self.beside, x - z(200) * came, self.floor - 0.3 * d.y - hop - rest, size, self.color, t, hit, squash=0.1 * hit, shadow=0.0)
        tip = self.zero - self.values[self.hi] * self.scale * self._grown(self.hi, t)
        at = (self.xs[self.hi] - 0.5 * w, tip) if self.icons[self.hi] else (self.xs[self.hi] + 0.5 * d.x, tip - 0.5 * d.y * (self.values[self.hi] >= 0))
        self._ride(cv, *at, t)
        solids.dust(cv, st, self.xs[self.hi] - w / 2, self.xs[self.hi] + w / 2 + d.x, self.floor, t - self.landed, self.color, 0.7)

    def _level(self, cv: Canvas, t: float) -> None:
        """A line at the height of the one that is the point, along all the others."""
        st, z = self.st, self.st.px
        q = motion.ease_out(motion.progress(t, self.leveled + 0.05, 0.45))
        if q <= 0 or len(self.values) < 2 or not self.values[self.hi]:
            return
        v = self.values[self.hi] * self.scale
        a, b = self.span
        if self.stand:
            x, y = self.xs[self.hi], self.zero - v
            pts = [[(x - self.bar / 2, y), (x - self.bar / 2 - (x - self.bar / 2 - a) * q, y)], [(x + self.bar / 2, y), (x + self.bar / 2 + (b - x - self.bar / 2) * q, y)]]
        else:
            x, y, top, low = self.zero + v, self.ys[self.hi], self.ys[0], self.ys[-1] + self.bar
            pts = [[(x, y), (x, y - (y - top) * q)], [(x, y + self.bar), (x, y + self.bar + (low - y - self.bar) * q)]]
        along = 0 if self.stand else 1
        for a, b in pts:
            parts, across = [sorted((a[along], b[along]))], a[1 - along]
            for box in self._words:                                   # it stops at each side of a word
                if box[1 - along] - z(6) < across < box[3 - along] + z(6):
                    parts = [cut for lo, hi in parts for cut in ((lo, min(hi, box[along])), (max(lo, box[along + 2]), hi)) if cut[1] - cut[0] > z(14)]
            for lo, hi in parts:
                line = [(lo, across), (hi, across)] if self.stand else [(across, lo), (across, hi)]
                if math.dist(*line) <= z(8):
                    continue
                kit.rail(cv, st, line, t, color=mix(self.color, solids.palette(st).text, 0.45), width=z(5), alpha=0.9)

    def _ride(self, cv: Canvas, x: float, y: float, t: float) -> None:
        """The marker on the tip of the one that is the point."""
        st = self.st
        if t < self.starts[self.hi]:
            return
        bob = st.px(6) * motion.wave(t, 0.1, 2) if solids.alive(st) and t >= self.landed else 0.0
        since = t - self.landed
        if 0 <= since < 0.5:
            q = since / 0.5
            cv.stroke(circle(x, y, st.px(24) + st.px(90) * motion.ease_out(q)), self.color, st.px(10) * (1 - q), 0.8 * (1 - q))
        solids.runner(cv, st, x, y - bob, t, 1.2, self.color)

    def _sweep(self, cv: Canvas, x: float, y: float, w: float, h: float, i: int, t: float) -> None:
        """A light that goes along a bar, from zero outwards."""
        if not solids.alive(self.st) or t < self.starts[i] + self.grow:
            return
        long, wide = (h, w) if self.stand else (w, h)
        band = 0.35 * wide
        if long < 2 * band:
            return
        at = motion.loop(t, 0.19 * i) * (long + band)
        a, b = max(at - band, 0.0), min(at, long)
        if b <= a:
            return
        if self.stand:
            box = rect(x, y + h - b, w, b - a) if self.values[i] >= 0 else rect(x, y + a, w, b - a)
        else:
            box = rect(x + a, y, b - a, h) if self.values[i] >= 0 else rect(x + w - b, y, b - a, h)
        cv.fill(box, "#FFFFFF", 0.2)

    def _draw_lying(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.st.px
        p, d, h = solids.palette(st), solids.lift(st, self.depth), self.bar
        a, b = self.span
        for i, y in enumerate(self.ys):
            v, q = self.values[i], self._grown(i, t)
            w = abs(v) * self.scale * q
            here, since = i == self.hi, t - self.starts[i] - self.grow
            hit = motion.shake(since) if since >= 0 and here else 0.0
            solids.slot(cv, st, a, y, b - a, h, self.depth)
            if w > 0.5:
                solids.block(cv, st, self.zero if v >= 0 else self.zero - w, y, w, h, self.depth, self._tint(i), self.ink if here else None, hit)
                self._sweep(cv, self.zero if v >= 0 else self.zero - w, y, w, h, i, t)
            color = p.text if here or q > 0.05 else p.quiet
            size, rows = self.name_sizes[i], self.name_rows[i]
            if self.tall:
                line = y - d.y - z(12) - 0.6 * solids.line_width(st)
                for row in rows:
                    kit.text(cv, st, row, st.safe[0], line, "label", size, color)
                    self._words.append((st.safe[0], line - 0.85 * size, st.safe[0] + st.measure(row, "label", size) + z(12), line + 0.2 * size))
                if t >= self.starts[i]:
                    self._figure(cv, i, st.safe[2], line, q, "right")
            else:
                mid = y + h / 2
                for k, row in enumerate(rows):
                    kit.text(cv, st, row, a - z(30), mid + (k - (len(rows) - 1) / 2) * 1.08 * size + 0.35 * size, "label", size, color, "right")
                if t >= self.starts[i]:
                    self._figure(cv, i, b + d.x + z(30), mid + 0.36 * self.value_size, q, "left")
        self._shelf(cv)
        self._level(cv, t)
        tip = self.zero + self.values[self.hi] * self.scale * self._grown(self.hi, t)
        self._ride(cv, tip, self.ys[self.hi] + h / 2, t)

    def sounds(self):
        return [("whoosh", 0.0), ("pop", max(self.landed, 0.0))]

    def lines(self):
        return [x for x in (" ".join(self.title_rows), *(" ".join(r) for r in self.name_rows), self.source) if x]


__all__ = ["Bars"]
