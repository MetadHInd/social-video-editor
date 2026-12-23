"""`line_chart` in the solid look: the line is the edge of a piece of ground that is built from one point to the next.

Its front face is flat to the camera, so the edge is exactly at the height the axis says; the depth goes behind it. What
has not been reached yet is empty: no ground, no points, only the names on the axis.
"""
from __future__ import annotations

import math

from . import kit, motion, sets, solids
from .canvas import Canvas, saved
from .charts import LineChart as FlatLineChart
from .colors import mix
from .lands import ARRIVES, DRAWN, SEEN, lands, reached
from .links import wordless
from .paths import Point, circle, poly, rect, round_rect
from .scene import template

Box = tuple[float, float, float, float]
LANDING = 0.3                  # seconds the value takes to land over its point


def _over(a: Box, b: Box) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _away(p: Point, line: list[Point]) -> float:
    """How far a point is from a line."""
    best = math.inf
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        dx, dy = bx - ax, by - ay
        f = motion.clamp01(((p[0] - ax) * dx + (p[1] - ay) * dy) / max(dx * dx + dy * dy, 1e-9))
        best = min(best, math.hypot(p[0] - ax - dx * f, p[1] - ay - dy * f))
    return best


def _touches(box: Box, a: Point, b: Point, steps: int = 40) -> bool:
    return any(box[0] <= a[0] + (b[0] - a[0]) * i / steps <= box[2] and box[1] <= a[1] + (b[1] - a[1]) * i / steps <= box[3] for i in range(steps + 1))


@template("line_chart")
class LineChart(FlatLineChart):
    """Values over time as ground that rises and falls. Same keys as ever: data, data2, series, title, unit, prefix, source,
    highlight, min, max, color (docs/GRAPHICS.md)."""

    flat = FlatLineChart
    scales = (1.0,)
    parallax = (1.0, 1.0, 1.4)
    still_place = True

    def layout(self) -> None:
        st = self.st
        z = st.px
        self._read()
        n, tall, low = len(self.labels), st.W < 1.3 * st.H, st.H < 1.15 * st.W        # (low: the height is for the line)
        self.inks = (self.color, solids.other_ink(st, self.color))
        self.head = solids.Heading(self, z(92 if low else 108), 1 if low else 2)
        self.title_rows = self.head.rows
        x0, y0, x1, y1 = st.safe
        self.depth = z(120 if not low else 84 if tall else 104)
        d = solids.lift(st, self.depth)
        self.tick_size, self.x_size, self.small_size = solids.least(st), z(40 if tall else 36), z(40 if tall else 34)
        self.value_size = z(84 if low else 104)
        self.legend_size = z(40 if tall else 34)
        self.foot = y1 - (z(44) if self.source else 0)
        self.legend_y = self.head.bottom + z(34)
        top = self.head.bottom + (z(66) if len(self.series) > 1 and self.names else 0)
        self.tick_texts = [self._tick(v) for v in self.ticks]
        if max(st.measure(x, "label", self.tick_size) for x in self.tick_texts) > 0.14 * st.safe_w:      # the room is for the line
            self.tick_texts = solids.exactly_short(self.ticks, st.language) or self.tick_texts
        self.ceiling = top
        self.gutter = max(st.measure(x, "label", self.tick_size) for x in self.tick_texts) + z(26)
        px, pw = x0 + self.gutter, st.safe_w - self.gutter - d.x
        self.x_rows = [solids.fitted(st, lb, "label", self.x_size, 0.5 * pw, 1) for lb in self.labels]
        self.x_size = min(size for _, size in self.x_rows)
        self.x_rows = [solids.fitted(st, lb, "label", self.x_size, 0.5 * pw, 1)[0][0] for lb in self.labels]
        widths = [st.measure(lb, "label", self.x_size) for lb in self.x_rows]
        self.pad = min(max(widths[0] / 2, widths[-1] / 2 - d.x, z(34)), 0.2 * pw)
        floor = self.foot - z(98 if tall else 76)
        self._fit_value()
        # the plate of the highlighted value needs room over its point; a plate beside the title may start as high as it
        hx = px + self.pad + self.fx[self.hi] * (pw - 2 * self.pad)
        beside = max(min(hx - self.plate_w / 2, x1 - self.plate_w), x0) > x0 + self.head.wide + z(50)
        self.roof = y0 if beside else top
        share = (self.series[0][self.hi] - self.lo) / (self.top - self.lo)
        need = self.roof + self.plate_h + d.y + z(60)
        py = max(top + d.y + 1.5 * self.small_size + z(24), floor - (floor - need) / share if share > 0.05 else 0.0)
        self.plot = (px, py, pw, floor - py)
        self.block = (st.safe_w, st.safe_h * self.fill)
        self.floor = floor
        self.pts = [[(px + self.pad + f * (pw - 2 * self.pad), self._y(v)) for f, v in zip(self.fx, s)] for s in self.series]
        self.base = self._y(min(max(0.0, self.lo), self.top))           # the ground is what is between the line and zero
        self.shown = self._shown_labels(widths)
        self.xl_y = floor + z(64 if tall else 54)
        # the ground is built from point to point, and every point is an arrival
        rest = min(max(0.34 * self.dur, 0.4), 2.4)
        self.seg = min(max((self.dur - rest) / (n - 1.4), 0.04), 1.1)
        self.t_line = -0.4 * self.seg                                  # at the cut the first stretch is already coming up
        self.draw_dur = self.seg * (n - 1)
        self.delay = [0.0, 0.0]
        self.pops = [[self.t_line + i * self.seg for i in range(n)] for _ in self.series]
        self.stamp = self.t_line + self.draw_dur + min(0.08, 0.1 * rest)
        self.settle = min(self.stamp + 0.75, self.dur)
        self.told = lands(self.spec, n, self.dur, "line_chart", "points")
        if self.told:
            self.t_line = self.told[0] - DRAWN - ARRIVES
            self.draw_dur = self.told[-1] - ARRIVES - self.t_line
            self.pops = [[at - SEEN for at in self.told] for _ in self.series]
            self.stamp = self.told[self.hi] - LANDING
            self.settle = min(self.told[-1] + 0.75, self.dur)
        self._plate()
        self._small_values()

    def fits(self) -> bool:
        return self.plot[3] >= self.st.px(220) and self.plot[2] >= self.st.px(400)

    def _shown_labels(self, widths: list[float]) -> list[int]:
        """The names of the axis that have room: the highlighted one, the ends and as many as fit."""
        xs, n = [x for x, _ in self.pts[0]], len(widths)
        kept: list[int] = []
        for i in [self.hi, 0, n - 1, *range(1, n - 1)]:
            if i not in kept and all(abs(xs[i] - xs[k]) >= (widths[i] + widths[k]) / 2 + self.st.px(22) for k in kept):
                kept.append(i)
        return sorted(kept)

    # ── words that must not cover the line ───────────────────────────────────
    def _ridge(self) -> list[Box]:
        """The lines, as small boxes along them, with the depth of the ground over the first one."""
        out, d = [], solids.lift(self.st, self.depth)
        for k, pts in enumerate(self.pts):
            up, right = (d.y, d.x) if k == 0 else (self.st.px(8), 0.0)
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                steps = max(int(math.dist((ax, ay), (bx, by)) / self.st.px(18)), 1)
                for i in range(steps + 1):
                    x, y = ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps
                    out.append((x - self.st.px(8), y - up, x + right, y + self.st.px(8)))
        return out

    def _fit_value(self) -> None:
        st, size = self.st, self.value_size
        self.final = self._value(self.series[0][self.hi])

        def wide(s: float) -> float:
            return st.measure(self.final, "number", s) + (st.px(12) + st.measure(self.unit, "number", 0.5 * s) if self.unit else 0) + 0.62 * s

        if wide(size) > 1.4 * 0.72 * st.safe_w or len(self.final) > 15:                             # too many digits to be read: fewer, when they say the same
            short = solids.exactly_short([self.series[0][self.hi]], st.language)
            self.final = self.prefix + short[0] if short else self.final
        size *= min(0.72 * st.safe_w / wide(size), 1.0)
        self.value_size, self.unit_size = size, 0.5 * size
        self.plate_w, self.plate_h = wide(size), 1.25 * size

    def _plate(self) -> None:
        """Where the highlighted value goes: over its point, inside the safe zone, clear of the lines."""
        st, z = self.st, self.st.px
        w, h = self.plate_w, self.plate_h
        hx, hy = self.pts[0][self.hi]
        d, ridge = solids.lift(st, self.depth), self._ridge()
        x0, _, x1, _ = st.safe
        best = None
        other = self.pts[1][self.hi][1] if len(self.pts) > 1 else None
        for more in (0, 24, 60, 110, 170, 240, -1, -40):               # (below zero: under the point)
            for side in (0.0, -0.3, 0.3, -0.5, 0.5):
                bx = min(max(hx + 0.3 * d.x - w / 2 + side * w, x0), x1 - w)
                by = hy - d.y - z(54 + more) - h if more >= 0 else hy + z(60 - more)
                box = (bx, by, bx + w, by + h)
                cost = sum(_over(box, r) for r in ridge) / (z(30) ** 2) + 0.004 * max(more, 0) + 0.6 * abs(side) + 1.5 * (more < 0)
                cost += 50 * (by < self.roof or by + h > self.floor - z(10))
                if other is not None and min(by, hy) - z(20) < other < max(by + h, hy) + z(20):
                    cost += 6                                           # its stem would point at the other line
                if best is None or cost < best[0]:
                    best = (cost, box)
        self.plate = best[1]

    def _small_values(self) -> None:
        """The other values, each beside its own point and off the lines. When they do not all fit, in fewer letters; and what
        still has no place is left out: the first, the highest and the lowest are the last to go."""
        n, both = len(self.labels), [v for s in self.series for v in s]
        wanted = []
        for k, s in enumerate(self.series):
            key = [0, n - 1, s.index(max(s)), s.index(min(s))] if k else [0, s.index(max(s)), s.index(min(s)), n - 1]
            order = list(dict.fromkeys(key if n > (8 if len(self.series) == 1 else 5) else [*key, *range(n)]))
            wanted += [(q, k, i) for q, i in enumerate(order) if k or i != self.hi]
        wanted = [(k, i) for _, k, i in sorted(wanted)]
        forms = [[self._value(v) for v in both]]
        short = solids.exactly_short(both, self.st.language) if not self.unit else None
        if short and short != forms[0]:
            step = min(b - a for (a, _), (b, _) in zip(self.pts[0], self.pts[0][1:]))
            wide = max(self.st.measure(x, "label", self.small_size) for x in forms[0]) > 1.3 * step or max(map(len, forms[0])) > 13
            forms = [[self.prefix + x for x in short]] if wide else [*forms, [self.prefix + x for x in short]]
        best: dict = {}
        for said in forms:
            got = self._placed(wanted, lambda k, i, said=said: said[k * n + i])
            if len(got) > len(best):
                best = got
        self.small: dict[tuple[int, int], tuple[str, float, float, bool]] = best

    def _placed(self, wanted: list, said) -> dict:
        """{(series, point): (text, middle, bottom, on a label)} of the values that have a place."""
        st, z, n = self.st, self.st.px, len(self.labels)
        two, size = len(self.pts) > 1, self.small_size
        d, ridge = solids.lift(st, self.depth), self._ridge()
        hx, hy = self.pts[0][self.hi]
        ends = [self.plate[3], hy] if self.plate[3] < hy else [hy, self.plate[1]]
        taken = [self.plate, (hx - z(16), ends[0], hx + z(16), ends[1])]            # the sign, and the strip of its pole
        if two:
            taken.append((hx - z(12), hy, hx + z(12), self.floor))
        taken += [(self.plot[0] - z(22) - st.measure(x, "label", self.tick_size), self._y(v) - 0.6 * self.tick_size, self.plot[0] - z(6), self._y(v) + 0.5 * self.tick_size)
                  for v, x in zip(self.ticks, self.tick_texts)]
        dots = [(k, i, (x - z(20), y - z(20), x + z(20), y + z(20))) for k, pts in enumerate(self.pts) for i, (x, y) in enumerate(pts)]
        out = {}
        for k, i in wanted:
            (x, y), text = self.pts[k][i], said(k, i)
            w, h = st.measure(text, "label", size) + z(24 if two else 14), 1.2 * size
            step = min(abs(self.pts[0][j][0] - x) for j in (i - 1, i + 1) if 0 <= j < n)
            far = 0.5 * step
            other = self.pts[1 - k] if two else None
            over = not two or y <= other[i][1]                          # with two lines, each keeps to its own side
            best = None
            for up in ((True, False) if not two else (over, not over)):
                for more in (0, 14, 34, 64) if two or not up else (0, 22, 52, 92):
                    for dx in (0.0, *(s * q * far for q in (0.25, 0.5, 0.75, 1.0) for s in (1, -1))):
                        cx = x + dx
                        low = y - z(24 + more) - (0 if two else d.y - z(12)) if up else y + z(26 + more) + h
                        box = (cx - w / 2, low - h, cx + w / 2, low)
                        if box[0] < st.safe[0] or box[2] > st.safe[2] or box[1] < self.ceiling or low > self.floor - z(8):
                            continue
                        if any(_over(box, b) > 0 for b in taken) or any(_over(box, b) > 0 for q, j, b in dots if (q, j) != (k, i)):
                            continue
                        ground = two or self._on_ground(box)
                        if two:
                            mid = (cx, low - h / 2)
                            if any(_touches(box, a, b) for pts in self.pts for a, b in zip(pts, pts[1:])) or _away(mid, self.pts[k]) > 0.8 * _away(mid, other):
                                continue
                        elif sum(_over(box, r) for r in ridge) > (0.05 * w * h):
                            continue
                        cost = 0.004 * more + 0.8 * abs(dx) / max(far, 1.0) + 0.35 * (ground and not two) + 0.3 * (up != over)
                        if best is None or cost < best[0]:
                            best = (cost, cx, low, box, ground)
            if best:
                _, cx, low, box, ground = best
                out[k, i] = (text, cx, low, ground)
                taken.append((box[0] - z(12), box[1] - z(4), box[2] + z(12), box[3] + z(4)))
        return out

    def _on_ground(self, box: Box) -> bool:
        """Whether a box touches the ground (its front, or its top going back) of the finished chart."""
        d, base = solids.lift(self.st, self.depth), self.base
        line = self.pts[0]
        for i in range(7):
            x = box[0] + (box[2] - box[0]) * i / 6
            for back in (0.0, 0.5, 1.0):
                u = x - back * d.x
                if line[0][0] <= u <= line[-1][0]:
                    k = next(j for j in range(len(line) - 1) if u <= line[j + 1][0])
                    (ax, ay), (bx, by) = line[k], line[k + 1]
                    y = ay + (by - ay) * (u - ax) / max(bx - ax, 1e-6)
                    if box[1] < max(y, base) - back * d.y and box[3] > min(y, base) - back * d.y:
                        return True
        return False

    # ── time ─────────────────────────────────────────────────────────────────
    def _tip(self, t: float) -> float:
        """How many segments are built at `t`: each one leaves and arrives softly, and never goes past its point."""
        if self.told:
            return reached(self.told, t)
        q = motion.clamp01((t - self.t_line) / self.draw_dur) * (len(self.labels) - 1)
        i = min(int(q), len(self.labels) - 2)
        return i + 0.45 * (q - i) + 0.55 * motion.ease_in_out(q - i)

    def _built(self, k: int, t: float) -> list[Point]:
        """The line `k` as far as it goes at `t`."""
        pts, q = self.pts[k], self._tip(t)
        i = min(int(q), len(pts) - 2)
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        f = q - i
        return [*pts[:i + 1], (ax + (bx - ax) * f, ay + (by - ay) * f)] if t >= self.t_line else [pts[0]]

    def _marker(self, t: float) -> Point:
        """On the edge while it is built; then it walks back to the highlighted point, along the edge too."""
        end = self.t_line + self.draw_dur
        if t <= end or self.hi == len(self.labels) - 1:
            return self._built(0, t)[-1]
        walk = min(0.5, 0.6 * max(self.dur - end, 0.1))
        q = self.hi + (len(self.labels) - 1 - self.hi) * (1 - motion.ease_in_out(motion.progress(t, end, walk)))
        i = min(int(q), len(self.labels) - 2)
        (ax, ay), (bx, by) = self.pts[0][i], self.pts[0][i + 1]
        return ax + (bx - ax) * (q - i), ay + (by - ay) * (q - i)

    def shines(self) -> float:
        return self.stamp

    # ── the place ────────────────────────────────────────────────────────────
    def on_stage(self) -> bool:
        return True

    def horizon_line(self) -> float:
        return self.floor - solids.lift(self.st, 1.5 * self.depth).y

    def scenery(self, cv: Canvas, t: float) -> None:
        st = self.st
        d = solids.lift(st, 1.5 * self.depth)
        solids.room(cv, st, self.floor - d.y, self.pts[0][self.hi], self.inks[0], floor=False)
        solids.step(cv, st, self.floor, 1.5 * self.depth, self.pts[0][self.hi][0], self.inks[0])
        if self.footage is None:                                       # (over footage they go with the subject: they are read)
            self._scale_lines(cv)

    def _scale_lines(self, cv: Canvas) -> None:
        st, z = self.st, self.st.px
        p, back = solids.palette(st), solids.lift(st, self.depth)
        px, _, pw, _ = self.plot
        for v in self.ticks:                                           # the scale, on the plane of the front of the ground
            y = self._y(v)
            zero = abs(v) < 1e-9
            cv.stroke(poly([(px - z(10), y), (px + pw + back.x, y)], closed=False), p.text, z(6 if zero else 3), 0.7 if zero else 0.28, cap="butt")

    # ── the ground ───────────────────────────────────────────────────────────
    def _split(self, line: list[Point]) -> list[Point]:
        """The line with a point added wherever it crosses zero."""
        out = [line[0]]
        for a, b in zip(line, line[1:]):
            if (a[1] - self.base) * (b[1] - self.base) < 0:
                f = (self.base - a[1]) / (b[1] - a[1])
                out.append((a[0] + (b[0] - a[0]) * f, self.base))
            out.append(b)
        return out

    def _ground(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.st.px
        p, color = solids.palette(st), self.inks[0]
        line = self._split(self._built(0, t))
        if len(line) < 2 or line[-1][0] - line[0][0] < 0.5:
            return
        d = solids.lift(st, self.depth)
        dark = p.ink if not p.light else p.text
        base, out = self.base, solids.line_width(st)
        roof = [(x, min(y, base)) for x, y in line]                     # below zero the top is the plane of zero
        end = line[-1]
        a, b = min(end[1], base), max(end[1], base)
        if b - a > 0.5:                                                 # the cut at its end
            side = poly([(end[0], a), (end[0] + d.x, a - d.y), (end[0] + d.x, b - d.y), (end[0], b)])
            cv.fill_linear(side, (0, a - d.y), (0, b), [(0, mix(color, dark, 0.45), 1), (1, mix(color, dark, 0.72), 1)])
            if out > 0:
                cv.stroke(side, p.ink, out)
        for (ax, ay), (bx, by) in zip(roof, roof[1:]):                  # the top, lit by how steep it is
            slope = (ay - by) / max(bx - ax, 1e-6)
            quad = poly([(ax, ay), (ax + d.x, ay - d.y), (bx + d.x, by - d.y), (bx, by)])
            tint = mix(color, "#FFFFFF", min(max(0.42 - 0.2 * slope, 0.12), 0.62))
            cv.fill(quad, tint)
            cv.stroke(quad, p.ink if out > 0 else tint, out or z(1.5))
        front = poly([*line, (end[0], base), (line[0][0], base)])
        top = min(y for _, y in self.pts[0])
        low = max(max(y for _, y in self.pts[0]), base)
        cv.fill_linear(front, (0, min(top, base)), (0, low), [(0, mix(color, "#FFFFFF", 0.1), 1), (0.35, color, 1), (1, mix(color, dark, 0.52), 1)])
        with saved(cv):
            cv.clip(front)
            for v in self.ticks:                                        # the scale goes on over it
                y = self._y(v)
                cv.stroke(poly([(line[0][0], y), (end[0], y)], closed=False), dark, z(3), 0.2, cap="butt")
            for x, _ in self.pts[0][1:-1]:                              # a seam at each point
                cv.stroke(poly([(x, self.plot[1] - z(40)), (x, low)], closed=False), dark, z(3), 0.26, cap="butt")
            if float(st.theme["halftone"].get("shadow_offset", 0)) > 0:
                kit.shade(cv, st, rect(line[0][0], low - 0.3 * (low - top), end[0] - line[0][0], 0.3 * (low - top)), 0.3)
            if solids.alive(st):                                          # a light that crosses it
                w = self.plot[2]
                at = line[0][0] - 0.3 * w + motion.loop(t, 0.4) * 1.6 * w
                cv.fill(poly([(at, low), (at + 0.12 * w, low), (at + 0.24 * w, top - z(20)), (at + 0.12 * w, top - z(20))]), "#FFFFFF", 0.12)
        if out > 0:
            cv.stroke(front, p.ink, out)
        cv.stroke(poly(line, closed=False), mix(color, "#FFFFFF", 0.72), z(8))      # the edge: the line itself

    def _second(self, cv: Canvas, t: float) -> None:
        """The other series: a rail in front of the ground."""
        st, z = self.st, self.st.px
        line = self._built(1, t)
        if len(line) < 2 or line[-1][0] - line[0][0] < 0.5:
            return
        p, color = solids.palette(st), self.inks[1]
        path, d = poly(line, closed=False), solids.lift(st, z(34))
        cv.stroke(path.moved(z(5), z(9)), p.shadow, z(14), 0.35)
        for i in range(6, 0, -1):
            cv.stroke(path.moved(d.x * i / 6, -d.y * i / 6), mix(color, p.ink if not p.light else p.text, 0.5), z(12) + 2 * solids.line_width(st))
        if solids.line_width(st) > 0:
            cv.stroke(path, p.ink, z(12) + 2 * solids.line_width(st))
        cv.stroke(path, color, z(12))
        cv.stroke(path.moved(-z(1), -z(3)), mix(color, "#FFFFFF", 0.6), z(3))

    def _dots(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.st.px
        p = solids.palette(st)
        for k, pts in enumerate(self.pts):
            for i, (x, y) in enumerate(pts):
                since = t - self.pops[k][i]
                if since < 0:
                    continue
                here = k == 0 and i == self.hi
                r = z(17 if here else 12) * motion.stamp_scale(motion.progress(since, 0, 0.25), 0.3)
                if since < 0.5 and k == 0:
                    q = since / 0.5
                    cv.stroke(circle(x, y, r + z(56) * motion.ease_out(q)), mix(self.inks[0], "#FFFFFF", 0.5), z(8) * (1 - q), 0.8 * (1 - q))
                cv.fill(circle(x, y, r + z(5)), p.ink if not p.light else p.text)
                cv.fill(circle(x, y, r), "#FFFFFF" if not here else mix(self.inks[k], "#FFFFFF", 0.25))
                if (k, i) in self.small:
                    text, cx, low, ground = self.small[k, i]
                    size, paper, color = self.small_size, st.theme["colors"]["paper"], p.text
                    if len(self.pts) > 1:                                    # with two lines it wears the color of its own
                        paper, color = self.inks[k], solids.over(st, self.inks[k])
                    elif ground:
                        color = st.theme["colors"]["ink"]
                    if ground:
                        w = st.measure(text, "label", size) + z(14 if len(self.pts) == 1 else 24)
                        path = round_rect(cx - w / 2, low - 1.2 * size, w, 1.2 * size, z(9))
                        if len(self.pts) > 1:
                            cv.stroke(path, p.ink if not p.light else p.text, z(7))
                        cv.fill(path, paper, 1.0 if len(self.pts) > 1 else 0.96)
                    kit.text(cv, st, text, cx, low - 0.25 * size, "label", size, color, "center", p=kit.printed(t, self.pops[k][i]))

    def _axis(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.st.px
        p, px = solids.palette(st), self.plot[0]
        for i, v in enumerate(self.ticks):                              # (the lowest one over the edge of the step)
            kit.text(cv, st, self.tick_texts[i], px - z(22), self._y(v) + (0.35 if i else -0.2) * self.tick_size, "label", self.tick_size,
                     p.text if abs(v) < 1e-9 else p.quiet, "right")
        for i in self.shown:
            x, here, been = self.pts[0][i][0], i == self.hi, t >= self.pops[0][i]
            cv.stroke(poly([(x, self.floor + z(8)), (x, self.floor + z(24))], closed=False), p.text, z(5), 0.8 if been else 0.35, cap="butt")
            kit.text(cv, st, self.x_rows[i], x, self.xl_y, "label", self.x_size, p.text if been or here else p.quiet, "center")

    def _legend(self, cv: Canvas) -> None:
        st, z = self.st, self.st.px
        x, y = st.safe[0], self.legend_y
        if len(self.series) < 2 or not self.names:
            return
        each = (st.safe_w - z(60)) / len(self.names)
        for k, name in enumerate(self.names):
            if not name:
                continue
            rows, size = solids.fitted(st, name, "label", self.legend_size, each - z(90), 1)
            solids.block(cv, st, x, y - z(14), z(40), z(26), z(16), self.inks[k])
            kit.text(cv, st, rows[0], x + z(64), y + 0.35 * size, "label", size, solids.palette(st).text)
            x += z(64) + st.measure(rows[0], "label", size) + z(50)

    def draw(self, cv: Canvas, t: float) -> None:
        st = self.st
        if self.footage is not None:
            self._scale_lines(cv)
        self._ground(cv, t)
        self._axis(cv, t)
        if len(self.series) > 1:
            self._second(cv, t)
        self._dots(cv, t)
        self._point(cv, t)
        self._legend(cv)
        self.head.draw(cv, t)
        if self.source:
            sets.source(cv, self, st.safe[0], st.safe[3] - st.px(8))

    def _point(self, cv: Canvas, t: float) -> None:
        """The marker that builds it, and the value it was all about."""
        st, z = self.st, self.st.px
        color = self.inks[0]
        hx, hy = self.pts[0][self.hi]
        landed = motion.progress(t, self.stamp, LANDING)
        if landed > 0:
            kit.rail(cv, st, [(hx, hy + z(26)), (hx, self.floor - z(6))], t, color=solids.over(st, color), width=z(5), alpha=0.75)
        x, y = self._marker(t)
        if t < max(self.stamp, self.t_line + self.draw_dur):
            kit.trail(cv, st, "marker", self._marker, t, scale=1.2)
        elif solids.alive(st):
            y -= z(7) * motion.wave(t, 0.1, 2)
        solids.runner(cv, st, x, y, t, 1.2, color)
        if landed <= 0 or wordless(cv):
            return
        x0, y0, x1, y1 = self.plate
        size, since = self.value_size, t - self.stamp
        scale = motion.stamp_scale(landed, 0.4) + 0.05 * motion.shake(since)
        c = st.theme["colors"]
        text = self.final
        with kit.tilted(cv, kit.box_tilt(st, 1), hx, y1, scale):
            tip = min(max(hx + 0.2 * (x1 - x0) * (1 if hx < x0 else -1 if hx > x1 else 0), x0 + z(30)), x1 - z(30))
            under = y0 > hy
            stem = poly([(tip, y0 if under else y1), (hx, hy + z(30) * (1 if under else -1))], closed=False)
            cv.stroke(stem, c["paper"] if len(self.series) == 1 else color, z(7), 0.95)
            paper = c["paper"] if len(self.series) == 1 else color      # with two lines it says whose value it is
            word = c["ink"] if len(self.series) == 1 else solids.over(st, color)
            solids.block(cv, st, x0, y0, x1 - x0, y1 - y0, z(40), paper, cap=mix(paper, color, 0.25) if paper != color else None)
            vw = kit.text(cv, st, text, x0 + 0.31 * size, (y0 + y1) / 2 + 0.36 * size, "number", size, word)
            if self.unit:
                kit.text(cv, st, self.unit, x0 + 0.31 * size + vw + z(12), (y0 + y1) / 2 + 0.36 * size, "number", self.unit_size, word)
        kit.sparkles(cv, st, (x0, y0, x1 - x0, y1 - y0), t, seed=13, size=z(22), appear=landed)

    def sounds(self):
        return [("whoosh", 0.0), ("pop", self.told[self.hi] if self.told else self.stamp)]

    def lines(self):
        named = self.names if len(self.series) > 1 else []
        return [x for x in (" ".join(self.title_rows), *named, *(self.x_rows[i] for i in self.shown), self.source) if x]


__all__ = ["LineChart"]
