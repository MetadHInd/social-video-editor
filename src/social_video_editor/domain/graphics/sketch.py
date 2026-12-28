"""`sketch`: on a sheet of squared paper a pencil draws a thing line by line and then, one after another as they are said, what
it is made of or carries, each joined to it. When a drawing is done its colors run in."""
from __future__ import annotations

import math

from ..models import PlanError
from . import colors, kit, motion, outlines, sets
from .canvas import Canvas, faded, saved
from .icons import draw_icon, icon_ink
from .links import figures, wordless
from .paths import Path, Point, circle, cut, dashes, length, oval, poly, rect, round_rect
from .scene import template
from .theme import ink

MOST = 6
PART = 0.62                   # seconds the drawing of a part takes
WIRE = 0.22                   # …and the line that goes to it, before
FLOOD = 0.30                  # …and its colors, after
SQUARISH = (0.68, 1.30)       # width over height of the frames with no room for parts under the thing nor at both its sides


@template("sketch")
class Sketch(sets.Placed):
    """subject (the thing) · items ("Part; Part", 1 to 6: what it has inside or is made of) · icon (of the thing) · icons (one per
    item, "-" = none; default by its words) · times (seconds, one per item) · title · kicker · source · color"""

    default_dur = 5.5
    beat_share = 0.5
    kind = "panels"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, _ = ink(st.theme, sp.get("color"))
        self.items = sets.some(sp, "items", "sketch", MOST)
        self.subject = str(sp.get("subject") or "").strip()
        if not self.subject:
            raise PlanError("Graphic 'sketch' needs 'subject': the thing that is drawn")
        self.icon = sets.icons_for({"icons": sp.get("icon")}, [self.subject], "sketch", "icons")[0]
        if self.icon is None:
            raise PlanError(f"Graphic 'sketch': there is no illustration for '{self.subject}': name one in 'icon'")
        self.icons = sets.icons_for(sp, self.items, "sketch")
        n = len(self.items)
        self.at = sets.times(sp, n, self.dur, "sketch", first=1.35, step=max(0.5, min(0.95, (self.dur - 2.4) / n)), rest=1.0)
        self.first = min(1.15, max(self.at[0] - WIRE, 0.45))         # the thing is drawn by then: it starts before the graphic
        self.tones = sets.palette(st, sp.get("color") and self.color)
        self.settle = min(self.at[-1] + PART + FLOOD + 0.2, self.dur)
        self._place()
        self.lines_of = [self._trace(self.icon, self.main[2]), *(self._trace(icon, self.part) if icon else [] for icon in self.icons)]
        self.half = max((abs(x) for line in self.lines_of[0] for x, _ in line), default=50.0) / 100 * self.main[2] * 0.92    # of the drawing, not of its box
        self.wires = [self._wire(i) for i in range(n)]
        self.block = (0.0, 0.0)

    def _trace(self, name: str, size: float) -> list[list[Point]]:
        """What the pencil draws of an illustration, in the units of its box."""
        return outlines.contours(outlines.parts(self.st, name, size, icon_ink(self.st, name, None)[0], active=0.0))

    # ── what is where (on the sheet, in its own pixels) ──────────────────────
    def _place(self) -> None:
        st, z, n = self.st, self.z, len(self.items)
        x0, y0, x1, y1 = sets.lay_words(self, z(112), max_rows=2 if st.vertical else 1)
        self.w, self.h = x1 - x0, y1 - y0 - z(24)
        self.mid = ((x0 + x1) / 2, y0 + self.h / 2)
        w, h, pad = self.w, self.h, z(44)
        self.near = near = n > 1 and SQUARISH[0] < st.W / st.H < SQUARISH[1]
        self.wide = near or w > 1.5 * h                      # its parts are beside it
        gap, letters, square = z(30), 0.42, 0.35
        if near:                                             # the thing at the left, its parts in one column of long rows
            gap, letters, square = z(30 if n < 4 else 14), 0.60, 0.25
            side = min((h - pad - z(150)) / 1.02, w * 0.31)
            self.main = (pad * 0.5 + side * 0.68, (h - z(140)) / 2 + pad * 0.2, side)
            left = self.main[0] + side * 0.68 + z(40)        # (past the compass circles)
            cw = w - pad * 0.7 - left
            ch = min((h - pad * 1.6 - gap * (n - 1)) / n, cw * 0.40)
            gap = max(min((h - pad * 1.6 - ch * n) / n, z(96)), gap)
            self.cells = [(left + cw / 2, h / 2 + (i - (n - 1) / 2) * (ch + gap)) for i in range(n)]
        elif self.wide:                                      # the thing in the middle, its parts at both sides (one: beside it)
            rows, cols = math.ceil(n / 2), 2
            side = min((h - pad - z(150)) / 1.02, w * 0.30)            # (its name goes under it)
            self.main = (w * (0.5 if n > 1 else 0.28), (h - z(140)) / 2 + pad * 0.2, side)
            cw = (w - side * 1.40) / 2 - pad if n > 1 else w * 0.42
            ch = min((h - pad * 1.6 - gap * (rows - 1)) / rows, cw * 0.62)
            here = [[(h / 2 + (r - (len(col) - 1) / 2) * (ch + gap)) for r in range(len(col))] for col in (range(0, n, 2), range(1, n, 2))]
            self.cells = [((pad * 0.8 + cw / 2) if i % 2 == 0 and n > 1 else w - pad * 0.8 - cw / 2, here[i % 2][i // 2]) for i in range(n)]
        else:                                                # the thing over them, in one or two columns
            cols = min(n, 2)
            rows = math.ceil(n / cols)
            left = h - pad * 1.7 - z(176) - rows * z(112) - gap * (rows - 1)      # with parts that can be read
            side = max(min(w * 0.60, h * (0.48 if rows < 3 else 0.38), left / 1.02), h * 0.31)
            self.main = (w / 2, pad + side / 2 + z(6), side)
            room = (pad * 0.7, pad + side * 1.02 + z(176), w - pad * 0.7, h - pad * 0.7)
            across = z(64)                                   # the lines to the rows further down go between the two columns
            cw, ch = (room[2] - room[0] - across * (cols - 1)) / cols, (room[3] - room[1] - gap * (rows - 1)) / rows
            ch = min(ch, cw * (0.62 if cols > 1 else 0.36))
            cells = sets.grid_cells(n, cols, rows, cw, ch, room, gap)
            self.cells = [(w / 2 + (x - w / 2) * (cw + across) / (cw + gap), y) for x, y in cells]
        self.label = sets.name_rows(st, self.subject, z(84), side * (0.95 if near else 1.25), z(92))
        self.cw, self.ch = cw, ch
        self.part = min(ch * 0.76, cw * square)
        room = cw - self.part - ch * 0.30
        fitted = [sets.name_rows(st, item, ch * letters, room, ch * 0.86) for item in self.items]
        least = min(s for _, s in fitted) * 1.35
        self.names = [(r, min(s, least)) for r, s in fitted]

    def _icon_at(self, i: int) -> Point:
        x, y = self.cells[i]
        return x - self.cw / 2 + self.ch * 0.10 + self.part / 2, y

    def _name_edge(self) -> Point:
        """The right end of the plate with the name of the thing and its top, with some air."""
        (x, y, side), (rows, size) = self.main, self.label
        return x + max(self.st.measure(r, "label", size) for r in rows) / 2 + size * 0.45 + self.z(16), y + side * 0.5 - self.z(8)

    def _wire(self, i: int) -> list[Point]:
        """The line from the thing to a part, bent as if it was drawn by hand."""
        (cx, cy, side), (x, y) = self.main, self.cells[i]
        if self.wide:
            way = 1 if x > cx else -1
            a, b = (cx + way * (self.half + self.z(16)), cy + (y - cy) * 0.35), (x - way * self.cw / 2, y)
            u, v = (0.95, 0.75) if self.near else (0.6, 0.4)             # (past the name of the thing, then down)
            if self.near:                                    # one that would go over the name goes along it first, and then down
                right, top = self._name_edge()
                line = outlines.flat(Path((("M", *a), ("C", a[0] + (b[0] - a[0]) * u, a[1], a[0] + (b[0] - a[0]) * v, b[1], *b))), 24)[0]
                if any(px < right and py > top for px, py in line):
                    a = (a[0], min(a[1], top - self.z(10) - (len(self.items) - 1 - i) * self.z(13)))
                    p, w = (right, a[1]), b[0] - right
                    return outlines.flat(Path((("M", *a), ("L", *p), ("C", p[0] + w * 0.7, p[1], p[0] + w * 0.3, b[1], *b))), 24)[0]
            c1, c2 = (a[0] + (b[0] - a[0]) * u, a[1]), (a[0] + (b[0] - a[0]) * v, b[1])
        else:
            foot = cy + side / 2 + self.z(118)
            a = (cx + (x - cx) * 0.30, foot)
            b = (x, y - self.ch / 2)
            if y > min(p[1] for p in self.cells) + 1:        # the rows further down: between the two columns
                b = (x + (self.cw / 2 if x < cx else -self.cw / 2 if x > cx else 0.0), y)
                if x == cx:
                    b = (x, y - self.ch / 2)
                lane = cx + (i - (len(self.items) + 1) / 2) * self.z(15)       # each one down its own way
                c1, c2 = (lane, a[1] + (b[1] - a[1]) * 0.4), (lane, b[1])
                a = (lane, foot)
            else:
                c1, c2 = (a[0], a[1] + (b[1] - a[1]) * 0.6), (b[0], a[1] + (b[1] - a[1]) * 0.35)
        return outlines.flat(Path((("M", *a), ("C", *c1, *c2, *b))), 24)[0]

    def ground(self) -> Point:
        st = self.st
        return st.center[0], st.H * (0.70 if st.vertical else 0.74)

    def focus(self) -> Point:
        return self.mid

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        live = 1.0 if sets.alive(st) else 0.0
        come = motion.action(motion.progress(t, -0.35, 0.6), 0.0, 0.0, 1.3)
        quad = sets.plate(cv, st, self.mid[0], self.mid[1] + (1 - come) * st.H * 0.4, self.w, self.h, yaw=live * 1.6 * sets.sway(t, 0.1) + (1 - come) * 18,
                          pitch=2.5 + live * 1.0 * sets.sway(t, 0.35), roll=(1 - come) * 8, thick=z(30), color=c["paper"], side=colors.darken(self.color, 0.35),
                          radius=z(30), lift=z(40), shadow=0.45)
        if quad is not None:
            with sets.on_quad(cv, quad, self.w, self.h):
                self._sheet(cv, t)
                tip = self._draw_main(cv, t)
                for i in range(len(self.items)):
                    tip = self._draw_part(cv, i, t) or tip
                self._pencil(cv, t, tip)
        sets.draw_words(cv, self, t)

    def _sheet(self, cv: Canvas, t: float) -> None:
        st, z, c, w, h = self.st, self.z, self.st.theme["colors"], self.w, self.h
        line = colors.mix(c["paper"], c["ghost_a"], 0.32)
        with saved(cv):
            cv.clip(round_rect(0, 0, w, h, z(30)))
            step = z(44)
            for k in range(1, int(w / step) + 1):
                cv.stroke(poly([(k * step, 0), (k * step, h)], closed=False), line, st.px(3.4 if k % 5 == 0 else 1.6), 0.8, cap="butt")
            for k in range(1, int(h / step) + 1):
                cv.stroke(poly([(0, k * step), (w, k * step)], closed=False), line, st.px(3.4 if k % 5 == 0 else 1.6), 0.8, cap="butt")
            cx, cy, side = self.main                         # the compass circles of whoever plans it
            for r in (0.56, 0.62):
                cv.stroke(circle(cx, cy, side * r), colors.mix(c["paper"], self.color, 0.55), st.px(4), 0.55)
            a = 2 * math.pi * (t / sets.LAP / 2 if sets.alive(st) else 0.1)
            for half in (0.0, math.pi):
                cv.fill(circle(cx + side * 0.62 * math.cos(a + half), cy + side * 0.62 * math.sin(a + half), z(11)), self.color)
            for s in (-1, 1):
                cv.stroke(poly([(cx + s * side * 0.50, cy), (cx + s * side * 0.68, cy)], closed=False), c["ink"], st.px(3), 0.35)
                cv.stroke(poly([(cx, cy + s * side * 0.50), (cx, cy + s * side * 0.68)], closed=False), c["ink"], st.px(3), 0.35)
        for x, y in ((0.02, 0.0), (0.98, 0.0)):              # tape
            with kit.tilted(cv, -32 if x < 0.5 else 32, x * w, z(14)):
                cv.fill(rect(x * w - z(64), z(14) - z(20), z(128), z(40)), self.color, 0.85)

    def _traced(self, cv: Canvas, n: int, x: float, y: float, size: float, p: float, tone: str) -> Point | None:
        """The first `p` of the lines of drawing n. → where the pencil is, None when it is not drawing."""
        lines, k = self.lines_of[n], size / 100
        if not lines or p <= 0:
            return None
        whole = [length(line) for line in lines]
        left, tip = sum(whole) * min(p, 1.0), None
        width = max(self.z(5.5), size * 0.013)
        for line, long in zip(lines, whole):
            if left <= 0:
                break
            part = cut(line, left / long if long else 1.0)
            left -= long
            pts = [(x + a * k, y + b * k) for a, b in part]
            cv.stroke(poly(pts, closed=False), tone, width)
            tip = pts[-1]
        return tip if p < 1 else None

    def _filled(self, cv: Canvas, name: str, x: float, y: float, size: float, p: float, t: float, active: float) -> None:
        """The illustration with its colors, which run in from its foot."""
        if p <= 0:
            return
        with saved(cv):
            if p < 1:
                top = y + size * (0.75 - 1.5 * p)
                wave = [(x - size + 2 * size * j / 16, top + size * 0.05 * math.sin(j * 1.3 + 9 * p)) for j in range(17)]
                cv.clip(poly([*wave, (x + size, y + size), (x - size, y + size)]))
            draw_icon(cv, self.st, name, x, y, size, icon_ink(self.st, name, None)[0], t, active)

    def _draw_main(self, cv: Canvas, t: float) -> Point | None:
        st, c = self.st, self.st.theme["colors"]
        x, y, side = self.main
        p = motion.progress(t, -0.35, self.first + 0.35)
        since = t - self.first
        beat = 1 + 0.05 * motion.shake(since, 1.0) + 0.03 * max((motion.shake(t - at + WIRE, 1.0) for at in self.at if t >= at - WIRE), default=0.0)
        tip = self._traced(cv, 0, x, y, side * 0.92 * beat, p, c["ink"]) if since < FLOOD else None
        self._filled(cv, self.icon, x, y, side * 0.92 * beat, motion.progress(since, 0.0, FLOOD), t, 0.0)
        rows, size = self.label
        if not wordless(cv):
            wide = max(st.measure(r, "label", size) for r in rows) + size * 0.9
            high = len(rows) * size * 1.12 + size * 0.4
            ly = y + side * 0.5 + high * 0.62
            show = motion.action(motion.progress(t, -0.1, 0.4), 0.0, 0.0, 1.6)
            with kit.tilted(cv, -1.5, x, ly, max(show, 0.01)):
                box = round_rect(x - wide / 2, ly - high / 2, wide, high, size * 0.24)
                cv.fill(box.moved(size * 0.06, size * 0.08), c["shadow"], 0.35)
                cv.fill(box, self.color)
                sets.write_rows(cv, st, rows, x, ly, size, sets.on(st, self.color))
        return tip

    def _draw_part(self, cv: Canvas, i: int, t: float) -> Point | None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        since = t - self.at[i]
        tone = self.tones[(i + 1) % len(self.tones)]
        (cx, cy), (x, y) = self.cells[i], self._icon_at(i)
        w, h = self.cw, self.ch
        frame = round_rect(cx - w / 2, cy - h / 2, w, h, h * 0.16)
        wait = 1 - motion.progress(since, -WIRE, WIRE)
        if wait > 0:                                         # its place, still to be filled
            edge = outlines.flat(frame, 6)[0]
            shift = -(t / sets.LAP) * (z(20) + z(16)) * 3 if sets.alive(st) else 0.0
            for dash in dashes(edge, z(20), z(16), shift):
                cv.stroke(poly(dash, closed=False), colors.mix(c["paper"], c["ink"], 0.42), st.px(5), 0.9 * wait)
        p = motion.ease_out(motion.progress(since, -WIRE, WIRE))
        if p <= 0:
            return None
        wire = cut(self.wires[i], p)
        cv.stroke(poly(wire, closed=False), c["ink"], z(13))
        cv.stroke(poly(wire, closed=False), tone, z(8))
        tip = wire[-1] if p < 1 else None
        if since > 0 and sets.alive(st):                     # what goes along it
            full = self.wires[i]
            q = (t / sets.LAP * 2 + i * 0.27) % 1.0
            px, py = cut(full, q)[-1]
            cv.fill(circle(px, py, z(12)), c["paper"])
            cv.stroke(circle(px, py, z(12)), c["ink"], z(4))
        if since <= 0:
            return tip
        pop = motion.action(motion.progress(since, 0.0, 0.3), 0.0, 0.0, 1.8)
        with kit.tilted(cv, 0.0, cx, cy, 0.9 + 0.1 * pop):
            cv.fill(frame.moved(z(6), z(9)), c["shadow"], 0.28)
            cv.fill(frame, colors.mix(c["paper"], tone, 0.20))
            cv.stroke(frame, c["ink"], z(9))
            cv.stroke(frame, tone, z(5))
            if self.icons[i]:
                drawn = motion.progress(since, 0.0, PART)
                if since < PART + FLOOD:
                    tip = self._traced(cv, i + 1, x, y, self.part * 0.92, drawn, c["ink"])
                self._filled(cv, self.icons[i], x, y, self.part * 0.92, motion.progress(since, PART, FLOOD), t, 0.0)
            else:                                            # nothing to draw: its number, in a circle drawn by hand
                r = self.part * 0.40
                ring = [(x + r * math.cos(a), y + r * math.sin(a) * 0.96) for a in (-1.5 + 6.6 * j / 30 for j in range(31))]
                got = cut(ring, motion.progress(since, 0.0, PART * 0.7))
                if len(got) > 1:
                    cv.stroke(poly(got, closed=False), tone, z(11))
                    tip = got[-1] if since < PART * 0.7 else None
                with figures(cv):
                    kit.text(cv, st, str(i + 1), x, y + r * 0.42, "number", r * 1.2 * motion.clamp01(pop), c["ink"], "center")
            rows, size = self.names[i]
            nx = cx - w / 2 + h * 0.18 + self.part
            show = motion.ease_out(motion.progress(since, 0.0, 0.25))
            with saved(cv):
                cv.clip(rect(nx - size, cy - h, (w + size) * show, 2 * h))
                sets.write_rows(cv, st, rows, nx, cy, size, c["ink"], "left")
        return tip

    def _pencil(self, cv: Canvas, t: float, tip: Point | None) -> None:
        """The pencil, on what it draws; between two drawings it waits over the next one, and at the end it lies on the sheet."""
        z, c, gone = self.z, self.st.theme["colors"], 0.0
        if tip is None:
            i = next((k for k, at in enumerate(self.at) if t < at), None)
            hover = z(26) + z(14) * (motion.wave(t, 0.1, 2) if sets.alive(self.st) else 0.5)
            if i is None:                                    # beside the drawing; where its sides are taken, it is lifted and goes
                x, y, side = self.main
                q = motion.ease_in_out(motion.progress(t, self.at[-1] + PART, 0.45))
                a, b = self.wires[-1][-1], (x + side * 0.60, y + side * 0.34)
                if self.wide:
                    if q >= 1:
                        return
                    gone, b, hover = q, a, hover + z(90) * q
                tip = motion.lerp(a[0], b[0], q), motion.lerp(a[1], b[1], q)
            else:
                a, b = self.main, self.wires[i][0]
                q = motion.ease_in_out(motion.progress(t, max(self.first, self.at[i] - WIRE - 0.35), 0.3))
                tip = motion.lerp(a[0] + a[2] * 0.3, b[0], q), motion.lerp(a[1] - a[2] * 0.1, b[1], q)
        else:
            hover = 0.0
        x, y = tip
        long = min(z(200), self.h * 0.32)            # it hides as little as it can of the names it goes over
        r = long * 0.078
        cv.fill(oval(x + hover * 0.7 + long * 0.14, y + hover * 0.6 + r, long * 0.22, r * 0.9), c["shadow"], (0.22 if hover else 0.10) * (1 - gone))
        with saved(cv), faded(cv, 1 - gone):
            cv.translate(x, y - hover)
            cv.rotate(-52)
            wood, lead = poly([(0, 0), (r * 2.6, -r), (r * 2.6, r)]), poly([(0, 0), (r * 0.95, -r * 0.36), (r * 0.95, r * 0.36)])
            body, metal, rubber = rect(r * 2.6, -r, long - r * 5.2, 2 * r), rect(long - r * 2.6, -r, r * 1.1, 2 * r), round_rect(long - r * 1.5, -r, r * 1.8, 2 * r, r * 0.6)
            for path in (wood, body, metal, rubber):
                cv.stroke(path, c["ink"], z(10))
            cv.fill(wood, "#F0CFA0")
            cv.fill(lead, c["ink"])
            cv.fill(body, self.color)
            cv.fill(rect(r * 2.6, -r, long - r * 5.2, r * 0.66), "#FFFFFF", 0.35)
            cv.fill(rect(r * 2.6, r * 0.34, long - r * 5.2, r * 0.66), c["ink"], 0.22)
            cv.fill(metal, c["metal"])
            cv.fill(rubber, c["alert"])

    def shines(self) -> float:
        return self.first

    def sounds(self):
        return [("whoosh", 0.0), *(("pop", round(at, 3)) for at in self.at)]

    def lines(self):
        return [x for x in (self.kicker, " ".join(self.rows), self.subject, *self.items, self.source) if x]


__all__ = ["Sketch"]
