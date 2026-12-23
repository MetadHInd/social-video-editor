"""`options`: 2 to 8 choices, one of them lit when it is said. Two split the screen along a diagonal that moves
towards the loser; more are thick tiles in a staggered grid, and the chosen one comes forward."""
from __future__ import annotations

import math

from . import colors, kit, motion, sets
from .canvas import Canvas, saved
from .icons import draw_icon, icon_ink
from .links import figures, wordless
from .paths import circle, poly, rect, round_rect
from .scene import template
from .theme import ink

MOST = 8
LEAST = 42                    # px of the letters of a name under which its drawing gives it room
LOST, OUT = 0.66, 0.42         # how far the color of a tile that lost goes to the background, and the veil on it
TURN = 0.5                    # seconds the choice takes


@template("options")
class Options(sets.Placed):
    """items ("Option; Option", 2 to 8) · highlight (the chosen one: its label or its number) · at (second it is said) ·
    icons (one per item, "-" = none) · title · kicker · source · color"""

    default_dur = 4.5
    beat_share = 0.7
    kind = "panels"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, _ = ink(st.theme, sp.get("color"))
        self.items = sets.some(sp, "items", "options", MOST, 2)
        self.chosen = sets.which(sp.get("highlight"), self.items, "options")
        self.icons = sets.icons_for(sp, self.items, "options")
        at = sets.second(sp, "at", min(1.6, self.dur * 0.42))
        self.at = min(max(at, 0.0), max(self.dur - 0.6, 0.0))
        self.settle = self.at + TURN + 0.25 if self.chosen is not None else min(1.1, self.dur * 0.7)
        self.tones = sets.palette(st, sp.get("color") and self.color)
        self.split = len(self.items) == 2
        if self.split:
            self._lay_split()
        else:
            self._lay_grid()
        self.block = (0.0, 0.0)

    def _said(self, t: float) -> float:
        return motion.progress(t, self.at, TURN) if self.chosen is not None else 0.0

    # ── two: the split screen ────────────────────────────────────────────────
    def _lay_split(self) -> None:
        st, z = self.st, self.z
        room = sets.lay_words(self, z(100), max_rows=2 if st.vertical else 1)
        self.top = room[1] if self.rows or self.kicker else 0.0
        x0, y0, x1, y1 = room
        self.lean = 0.10 * (st.H if st.vertical else st.W)           # how far the diagonal goes from one side to the other
        self.start_at = self.top if st.vertical else 0.0
        long = y1 - self.start_at if st.vertical else st.W
        self.mid = self.start_at + long / 2                          # the middle of the cut with nobody chosen
        self.shift = 0.09 * long if self.chosen is not None else 0.0
        self.long = long
        size = z(150)
        half_w = (x1 - x0) * 0.52 if st.vertical else (st.W * 0.5 - self.shift - x0 - self.lean * 0.3) * 0.86
        half_h = long * 0.22 if st.vertical else (y1 - y0) * 0.27
        self.names = [sets.name_rows(st, item, size, half_w, half_h, "display") for item in self.items]
        common = min(s for _, s in self.names) * 1.25
        self.names = [(r, min(s, common)) for r, s in self.names]
        under = max(size * (0.62 + 1.06 * len(rows)) for rows, size in self.names)        # what a name takes under its drawing
        self.art = min(long * 0.36, st.W * 0.41) if st.vertical else min((y1 - y0 - under) * 0.93, st.W * 0.32)
        self.high = self.art * 1.05 + under                                               # (landscape) of a drawing and its name
        self.room = room

    def _cut(self, t: float) -> float:
        """Where the middle of the cut is: it comes in swinging and goes away from the chosen one."""
        q = motion.action(motion.progress(t, -0.3, 0.8), 0.0, 0.0, 1.5)
        said = motion.action(self._said(t), 0.12, 0.10, 1.6)
        live = 0.006 * self.long * sets.sway(t) if sets.alive(self.st) else 0.0
        way = {0: 1.0, 1: -1.0, None: 0.0}[self.chosen]
        return self.mid + (1 - q) * 0.16 * self.long + way * self.shift * said + live

    def _halves(self, cut: float):
        """The two halves of the screen as polygons (past its edges)."""
        st, b, k = self.st, 0.16 * max(self.st.W, self.st.H), self.lean / 2       # (the outer camera starts further away)
        W, H = st.W, st.H
        if st.vertical:
            grow = k * (1 + 2 * b / W)
            a, c = (-b, cut + grow), (W + b, cut - grow)
            return [(-b, -b), (W + b, -b), c, a], [a, c, (W + b, H + b), (-b, H + b)]
        grow = k * (1 + 2 * b / H)
        a, c = (cut + grow, -b), (cut - grow, H + b)
        return [(-b, -b), a, c, (-b, H + b)], [a, (W + b, -b), (W + b, H + b), c]

    def _draw_split(self, cv: Canvas, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        cut, said = self._cut(t), motion.ease_in_out(self._said(t))
        halves = self._halves(cut)
        for i, area in enumerate(halves):
            col = self.tones[i % len(self.tones)]
            lost = said if self.chosen is not None and i != self.chosen else 0.0
            deep = colors.mix(col, c["bg"], 0.24 + 0.34 * lost)
            far = colors.mix(col, c["bg"], 0.62 + 0.18 * lost)
            shape = poly(area)
            x0, y0, x1, y1 = shape.bounds()
            cv.fill_linear(shape, (x0, y0) if i == 0 else (x1, y1), (x1, y1) if i == 0 else (x0, y0), [(0, far, 1), (1, deep, 1)])
            with saved(cv):
                cv.clip(shape)
                cx, cy = self._middle(i, cut)
                turn = (t / sets.LAP / 14 if sets.alive(st) else 0.0) + i * 0.5        # beams that turn behind the drawing: 14 of them, so a loop closes
                for k in range(14):
                    a0, a1 = 2 * math.pi * (k / 14 + turn), 2 * math.pi * ((k + 0.5) / 14 + turn)
                    r = max(st.W, st.H)
                    beam = poly([(cx, cy), (cx + r * math.cos(a0), cy + r * math.sin(a0)), (cx + r * math.cos(a1), cy + r * math.sin(a1))])
                    cv.fill(beam, colors.lighten(col, 0.25), 0.16 * (1 - 0.8 * lost))
                for k in range(5):                                   # rings that go out from it
                    p = ((t / sets.LAP if sets.alive(st) else 0.3) + k / 5) % 1.0
                    cv.stroke(circle(cx, cy, self.art * (0.55 + 1.3 * p)), colors.lighten(col, 0.4), st.px(6), 0.22 * (1 - p) * (1 - lost))
        # the cut: a thick bar of paper with its shadow
        a, b = halves[1][0], halves[1][1] if st.vertical else halves[1][3]
        bar = poly([a, b], closed=False)
        w = z(26)
        off = (0.0, z(16)) if st.vertical else (z(16), 0.0)
        cv.stroke(bar.moved(*off), c["shadow"], w, 0.4)
        cv.stroke(bar, c["ink"], w * 1.35)
        cv.stroke(bar, c["paper"], w)
        run = ((t / sets.LAP) % 1.0) * 1.6 - 0.3 if sets.alive(st) else 9.0
        if 0 < run < 1:                                              # a light runs along it
            cv.stroke(poly([(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k) for k in (run, min(run + 0.12, 1.0))], closed=False), self.color, w * 0.55)
        if not st.vertical and self.top:                             # the question has a band of its own over the cut
            far, high = 0.16 * st.W, self.top - z(16)
            band = rect(-far, -far, st.W + 2 * far, high + far)
            cv.fill(band.moved(0, z(12)), c["shadow"], 0.35)
            cv.fill_linear(band, (0, 0), (0, high), [(0, colors.mix(c["bg"], c["ghost_a"], 0.10), 1), (1, colors.mix(c["bg"], c["ghost_a"], 0.30), 1)])
            cv.fill(rect(-far, high - z(9), st.W + 2 * far, z(9)), self.color)
        order = (0, 1) if self.chosen != 0 else (1, 0)
        for i in order:
            self._half(cv, i, cut, t)
        self._or(cv, cut, t)

    def _middle(self, i: int, cut: float) -> tuple[float, float]:
        """The middle of the drawing of a half."""
        st = self.st
        x0, y0, x1, y1 = self.room
        if st.vertical:
            a, b = (self.start_at, cut) if i == 0 else (cut, y1 - st.px(10))
            cy = (a + b) / 2 + (-1 if i == 0 else 1) * self.lean * 0.02
            return (x1 - self.art * 0.50 if i == 0 else x0 + self.art * 0.50), cy
        a, b = (x0, cut) if i == 0 else (cut, x1)
        return (a + b) / 2 - (0.02 * st.W if i == 0 else -0.02 * st.W), (y0 + y1 - self.high) / 2 + self.art * 0.53

    def _half(self, cv: Canvas, i: int, cut: float, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        x0, y0, x1, y1 = self.room
        col = self.tones[i % len(self.tones)]
        q = motion.action(motion.progress(t, -0.35 + 0.12 * i, 0.7), 0.0, 0.0, 1.3)
        said = self._said(t)
        won, lost = (motion.action(said, 0.1, 0.05, 2.0), 0.0) if i == self.chosen else (0.0, motion.ease_in_out(said) if self.chosen is not None else 0.0)
        cx, cy = self._middle(i, cut)
        s = self.art * (0.7 + 0.3 * q) * (1 + (0.14 if st.vertical else 0.05) * won - 0.16 * lost)
        come = (1 - q) * z(260) * (1 if i == 0 else -1)
        live = 1.0 if sets.alive(st) else 0.0
        bx, by = (cx + come, cy) if st.vertical else (cx, cy + abs(come) * 0.6)
        quad = sets.plate(cv, st, bx, by, s, s, yaw=(14 if i == 0 else -14) * (1 - 0.5 * won) + live * 7 * sets.sway(t, i * 0.4),
                          pitch=6 + live * 4 * sets.sway(t, i * 0.4 + 0.25), roll=(-4 if i == 0 else 4) * (1 - won), thick=s * 0.16,
                          color=colors.mix(c["paper"], col, 0.10 + 0.25 * lost), side=colors.darken(col, 0.25), radius=s * 0.2, lift=z(50), shadow=0.4)
        if quad is not None:
            with sets.on_quad(cv, quad, 100, 100):
                if self.icons[i]:
                    draw_icon(cv, st, self.icons[i], 50, 50, 78, icon_ink(st, self.icons[i], None)[0], t, 1.0 if i == self.chosen and said > 0 else 0.3)
                else:
                    kit.text(cv, st, "AB"[i], 50, 77, "number", 76, colors.darken(col, 0.15), "center")
                sets.gloss(cv, st, round_rect(0, 0, 100, 100, 20), 100, 100, ((t / sets.LAP + 0.4 * i) % 1.0) * 2.4 - 0.6 if live else 9.0, 0.25)
        rows, size = self.names[i]
        size *= 1 + 0.06 * won
        lh = size * 1.06
        if st.vertical:
            nx = x0 if i == 0 else x1
            top = cy - (len(rows) - 1) * lh / 2 + size * 0.36
            anchor = "left" if i == 0 else "right"
            nx += (1 if i == 0 else -1) * -(1 - q) * z(60)
        else:
            nx, anchor = cx, "center"
            top = (y0 + y1 - self.high) / 2 + self.art * 1.07 + size * 1.10
        face = colors.mix("#FFFFFF" if colors.to_oklab(c["paper"])[0] > 0.9 else c["paper"], colors.mix(col, c["bg"], 0.5), 0.40 * lost)
        for k, row in enumerate(rows):
            path = cv.text_path(row, nx - (st.measure(row, "display", size) * {"left": 0.0, "right": 1.0, "center": 0.5}[anchor]), top + k * lh, "display", size)
            cv.stroke(path.moved(size * 0.05, size * 0.06), c["ink"], size * 0.15)
            cv.stroke(path, c["ink"], size * 0.15)
            cv.fill(path, face)
        if i == self.chosen and said > 0:
            p = motion.action(motion.progress(t, self.at + 0.12, 0.4), 0.0, 0.0, 2.2)
            if p > 0:
                r = self.art * 0.20
                kit.burst(cv, st, bx, by, s * 0.60, s * 0.60, z(46), c["paper"], appear=motion.clamp01(p), t=t, spread=60)
                sets.tick(cv, st, bx + s * 0.44, by - s * 0.44, r * max(p, 0.01))

    def _or_y(self) -> float:
        """(landscape) How high the disc is, in shares of the frame: between the two drawings."""
        return min(((self.room[1] + self.room[3] - self.high) / 2 + self.art * 0.53) / self.st.H, 0.62)

    def _or(self, cv: Canvas, cut: float, t: float) -> None:
        """The disc in the middle of the cut; it leaves when one is chosen."""
        st, z, c = self.st, self.z, self.st.theme["colors"]
        p = motion.action(motion.progress(t, -0.1, 0.5), 0.0, 0.0, 1.8) * (1 - motion.ease_in_out(motion.progress(t, self.at, 0.25)) if self.chosen is not None else 1.0)
        if p <= 0.02 or wordless(cv):
            return
        word = "o" if st.language == "es" else "or"
        r = z(58 if st.vertical else 112 if st.W >= 1.3 * st.H else 74) * p * (1 + 0.05 * sets.sway(t, 0.1, 2))
        x, y = ((self.room[0] + self.room[2]) / 2, cut + self.lean * (0.5 - (self.room[0] + self.room[2]) / 2 / st.W)) if st.vertical else (
            cut + self.lean * (0.5 - self._or_y()), st.H * self._or_y())
        for k, col in ((1.18, c["ink"]), (1.08, c["paper"]), (0.92, self.color)):
            cv.fill(circle(x, y + (r * 0.12 if k > 1.1 else 0), r * k), col)
        kit.text(cv, st, word, x, y + r * 0.27, "display", r * 0.95, sets.on(st, self.color), "center")

    # ── three or more: tiles ─────────────────────────────────────────────────
    def _lay_grid(self) -> None:
        st, z, n = self.st, self.z, len(self.items)
        room = sets.lay_words(self, z(112), max_rows=2 if st.vertical else 1)
        step = z(34)                                                 # neighbors stand a little higher or lower
        room = (room[0] - z(14), room[1] + step * 0.6, room[2] + z(14), room[3] - z(14) - step * 0.6)
        gap = z(38 if n < 7 else 30)
        # three in portrait are wide bars; the rest, two columns; in landscape, rows of up to four
        low = not st.vertical and st.W >= 1.3 * st.H                  # (not a square)
        cols = (1 if n == 3 else 2) if st.vertical else n if n <= (4 if low else 3) else math.ceil(n / 2)
        rows = math.ceil(n / cols)
        cw = (room[2] - room[0] - gap * (cols - 1)) / cols * (0.92 if cols == 1 else 1.0)
        ch = min((room[3] - room[1] - gap * (rows - 1)) / rows, cw * (1.35 if low or st.vertical else 1.6))
        self.cw, self.ch, self.cols = cw, ch, cols
        self.places = [(x, y + (step if (i % cols) % 2 else -step) * (0.5 if cols > 1 else 0.0))
                       for i, (x, y) in enumerate(sets.grid_cells(n, cols, rows, cw, ch, room, gap))]
        if cols == 1:                                                # bars: one to the left, the next to the right
            self.places = [(x + (step if i % 2 else -step) * 0.4, y) for i, (x, y) in enumerate(self.places)]
        # the drawing at the left or over the name, as large as leaves the names large enough to be read
        best = None
        for wide, share in (((True, 1.0), (True, 0.74), (False, 0.72)) if cw > ch * 1.5 else ((False, 1.0), (False, 0.72))):
            boxes = self._boxes(wide, share)
            nw, nh = boxes[1][2:]
            fitted = [sets.name_rows(st, item, nh * (0.42 if wide else 0.86), nw, nh) for item in self.items]
            least = min(s for _, s in fitted)
            if best is None or least > best[0] * 1.08:
                best = (least, wide, boxes, fitted)
            if best[0] >= z(LEAST):
                break
        least, self.wide, (self.icon_box, self.name_box), fitted = best
        self.names = [(r, min(s, least * 1.4)) for r, s in fitted]

    def _boxes(self, wide: bool, share: float):
        """(the drawing: middle and side; the name: left, top, width, height) on a tile."""
        cw, ch = self.cw, self.ch
        if wide:
            side = min(ch * 0.80, cw * 0.36) * share
            left = ch * 0.10 + side + ch * 0.12
            return (ch * 0.10 + side / 2, ch / 2, side), (left, ch * 0.10, cw - left - cw * 0.05, ch * 0.80)
        side = min(cw * 0.72, ch * 0.58) * share
        top = ch * 0.09 + side * 1.08
        return (cw / 2, ch * 0.07 + side / 2, side), (cw * 0.05, top, cw * 0.90, ch * 0.95 - top)

    def _draw_grid(self, cv: Canvas, t: float) -> None:
        order = [i for i in range(len(self.items)) if i != self.chosen] + ([self.chosen] if self.chosen is not None else [])
        for i in order:
            self._tile(cv, i, t)

    def _dimmed(self, i: int) -> str:
        """The color of a name once another one won: quieter, and still read (4.5 to 1) on its tile as it is by then."""
        c = self.st.theme["colors"]
        tile = colors.mix(colors.mix(self.tones[i % len(self.tones)], c["bg"], LOST), c["bg"], OUT)
        face = max((c["ink"], c["paper"]), key=lambda x: colors.contrast(x, tile))
        for quiet in (0.35, 0.25, 0.15, 0.05, 0.0):
            tone = colors.mix(face, tile, quiet)
            if colors.contrast(tone, tile) >= 4.5:
                return tone
        return max((face, "#FFFFFF", "#000000"), key=lambda x: colors.contrast(x, tile))

    def _tile(self, cv: Canvas, i: int, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        w, h, (cx, cy) = self.cw, self.ch, self.places[i]
        q = motion.action(motion.progress(t, -0.45 + 0.06 * i, 0.65), 0.0, 0.0, 1.4)
        if q <= 0:
            return
        said, live = self._said(t), 1.0 if sets.alive(st) else 0.0
        won = motion.action(said, 0.12, 0.08, 2.0) if i == self.chosen else 0.0
        lost = motion.ease_in_out(said) if self.chosen is not None and i != self.chosen else 0.0
        col = self.tones[i % len(self.tones)]
        # it looks at each one for a moment before the choice: a light that goes from tile to tile
        looked = 0.0
        if self.chosen is None or t < self.at:
            n = len(self.items)
            k = (t / (sets.LAP / n) if live else -9.0) % n
            looked = max(0.0, 1 - abs((k - i + n / 2) % n - n / 2) * 1.3)
        base = colors.mix(col, c["bg"], 0.06 + (LOST - 0.06) * lost)
        lit = colors.lighten(base, 0.14 * looked + 0.05 * max(won, 0.0))
        x = (i % self.cols) - (self.cols - 1) / 2
        big = 1 + 0.08 * won - 0.10 * lost + 0.02 * looked
        # a chosen tile at the edge grows inwards
        x0, _, x1, _ = st.safe
        cx = min(max(cx, x0 - z(14) + w * big / 2), x1 + z(14) - w * big / 2)
        quad = sets.plate(cv, st, cx, cy + (1 - q) * z(170) - z(10) * won, w, h, yaw=-9 * x * (1 - won) + (1 - q) * (60 if i % 2 else -60) + live * 4 * sets.sway(t, i * 0.21),
                          pitch=6 * (1 - 0.5 * won) + (1 - q) * 25 + live * 2.5 * sets.sway(t, i * 0.21 + 0.25), roll=(1 - q) * 12, thick=z(48) * (1 - 0.5 * lost),
                          color=lit, side=colors.darken(col, 0.42), radius=z(38), lift=z(24) + z(56) * won, scale=max(0.6 + 0.4 * q, 0.05) * big, shadow=0.42)
        if quad is None:
            return
        face = sets.on(st, col)
        page = round_rect(0, 0, w, h, z(38))
        with sets.on_quad(cv, quad, w, h):
            with saved(cv):
                cv.clip(page)
                cv.fill_linear(rect(0, 0, w, h * 0.5), (0, 0), (0, h * 0.5), [(0, "#FFFFFF", 0.22 * (1 - lost)), (1, "#FFFFFF", 0.0)])
                ix, iy, s = self.icon_box
                cv.fill(circle(ix, iy, s * 0.56), colors.mix(lit, c["paper"], 0.82 - 0.4 * lost))
                if self.icons[i]:
                    draw_icon(cv, st, self.icons[i], ix, iy, s * 0.84, icon_ink(st, self.icons[i], None)[0], t, 1.0 if won > 0 else looked)
                else:
                    with figures(cv):
                        kit.text(cv, st, chr(65 + i), ix, iy + s * 0.245, "number", s * 0.68, colors.darken(col, 0.35), "center")
                sets.gloss(cv, st, page, w, h, ((t / sets.LAP + i * 0.31) % 1.0) * 3 - 0.6 if live else 9.0, 0.16)
                if lost > 0:                                         # the others go out
                    cv.fill(rect(0, 0, w, h), c["bg"], OUT * lost)
            rows, size = self.names[i]
            nx, ny, nw, nh = self.name_box
            ink_c = colors.mix(face, self._dimmed(i), motion.progress(lost, 0.3, 0.4)) if lost else face
            sets.write_rows(cv, st, rows, nx if self.wide else nx + nw / 2, ny + nh / 2, size, ink_c, "left" if self.wide else "center")
            if won > 0:
                cv.stroke(round_rect(z(9), z(9), w - z(18), h - z(18), z(30)), c["paper"], z(11) * min(won, 1.0))
        if i == self.chosen and said > 0:
            p = motion.action(motion.progress(t, self.at + 0.12, 0.4), 0.0, 0.0, 2.2)
            if p > 0:
                corner = quad[1]
                sets.tick(cv, st, corner[0] - z(30), corner[1] + z(26), z(52) * max(p, 0.01))

    # ── the scene ────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        if self.split:
            self._draw_split(cv, t)
        else:
            self._draw_grid(cv, t)
        sets.draw_words(cv, self, t)

    def shines(self) -> float:
        return self.at if self.chosen is not None else self.settle

    def sounds(self):
        return [("whoosh", 0.0), *([("pop", round(self.at, 3))] if self.chosen is not None else [])]

    def lines(self):
        return [x for x in (self.kicker, " ".join(self.rows), *self.items, self.source) if x]


__all__ = ["Options"]
