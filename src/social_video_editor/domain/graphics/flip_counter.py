"""`flip_counter`: a number that turns like the leaves of a split-flap calendar until it lands: days, hours, money."""
from __future__ import annotations

import math

from ..models import PlanError
from .amounts import read_amount
from . import colors, kit, motion, sets
from .canvas import Canvas, saved
from .icons import draw_icon, icon_ink, label_icon
from .links import figures, wordless
from .paths import circle, rect, round_rect
from .scene import template
from .spec import format_number, required
from .theme import ink

MOST_FLIPS = 16               # leaves a cell turns at most: the rest of the count is skipped evenly
FLIP = 0.26                   # seconds a leaf takes to fall
SEPARATORS = ".,\u00a0\u202f"


@template("flip_counter")
class FlipCounter(sets.Placed):
    """to (the number it lands on) · from (default 0) · step (how much each leaf changes) · prefix ("$") · unit ("days") ·
    label · title · kicker · icon · times (one second: when it lands) · source · color"""

    default_dur = 4.5
    beat_share = 0.6
    kind = "rings"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, _ = ink(st.theme, sp.get("color"))
        self._read()
        self.label = str(sp.get("label") or "")
        icon = str(sp.get("icon") or "").strip().lower()
        self.icon = sets.icons_for({"icons": icon}, [""], "flip_counter")[0] if icon and icon != "-" else None if icon == "-" else (
            label_icon(self.unit) or label_icon(self.label))
        self._place()
        self.settle = max(self.lands + FLIP + 0.4, 0.9)
        self.block = (0.0, 0.0)

    # ── the count ────────────────────────────────────────────────────────────
    def _read(self) -> None:
        sp, st = self.spec, self.st
        required(sp, "to", "flip_counter")
        said = {k: read_amount(sp[k], st.language, f"Graphic 'flip_counter': {k}") if sp.get(k) not in (None, "") else None for k in ("to", "from", "step")}
        goal = said["to"]
        for k in ("from", "step"):
            if said[k] and said[k].unit and said[k].unit != goal.unit:
                raise PlanError(f"Graphic 'flip_counter': to and {k} are not in the same unit: '{sp['to']}', '{sp[k]}'")
        to, start = goal.value, said["from"].value if said["from"] else 0.0
        # what is written with the number is not lost: "$1,250" has a prefix, "80%" a unit
        self.prefix, self.unit = (str(sp.get(k) or got.strip()) for k, got in (("prefix", goal.before), ("unit", goal.after)))
        step = said["step"].value if said["step"] else None
        if said["step"] and not step:
            raise PlanError(f"Graphic 'flip_counter': step must be a number other than 0, not {sp.get('step')!r}")
        places = max(a.decimals for a in said.values() if a)
        if max(len(format_number(v, st.language, places)) for v in (to, start)) > 13:
            raise PlanError("Graphic 'flip_counter' shows up to 13 characters: shorten the number (1.2 with unit=\"million\")")
        way = to - start
        size = abs(step) if step else max(abs(way) / MOST_FLIPS, 10.0 ** -places)
        n = max(math.ceil(abs(way) / size - 1e-9), 0)
        shown = min(n, MOST_FLIPS)
        values = [start + math.copysign(min(round(k * n / shown) * size, abs(way)), way) for k in range(shown)] + [to] if n else [to]
        texts = [format_number(v, st.language, places) for v in values]
        wide = max(len(x) for x in texts)
        if way < 0 and all(x.strip().isdigit() for x in texts):       # it counts down: 07, as a calendar says it
            texts = [x.zfill(wide) for x in texts]
        self.texts = [t for i, t in enumerate(x.rjust(wide) for x in texts) if i == 0 or t != texts[i - 1].rjust(wide)]
        flips = len(self.texts) - 1
        at = sp.get("times")
        lands = sets.times({"times": at}, 1, self.dur, "flip_counter")[0] if at not in (None, "") else min(self.dur * 0.55, 0.5 + 0.17 * flips, 2.8)
        # it comes in already turning, and each leaf waits a little more than the one before
        self.changes = [-0.12 + (lands + 0.12) * (k / flips) ** 1.45 for k in range(flips + 1)][1:] if flips else []
        self.lands = self.changes[-1] if self.changes else 0.0

    def _cells(self, t: float) -> list[tuple[str, str, float]]:
        """(the character before, the one after, how far the leaf fell) of each place."""
        k = sum(1 for at in self.changes if at <= t)
        now = self.texts[k]
        if k == 0:
            return [(c, c, 1.0) for c in now]
        since = t - self.changes[k - 1]
        gap = (self.changes[k] if k < len(self.changes) else 9e9) - self.changes[k - 1]
        p = motion.progress(since, 0.0, min(FLIP, gap))
        return [(a, b, p if a != b else 1.0) for a, b in zip(self.texts[k - 1], now)]

    # ── where things are ─────────────────────────────────────────────────────
    def _place(self) -> None:
        st, z = self.st, self.z
        # in landscape a short number stands as high as the frame, with all the words at its left
        self.beside = not st.vertical and len(self.texts[0]) + bool(self.prefix) <= 4 and any(self.spec.get(k) for k in ("title", "kicker", "unit", "label"))
        words = self.beside and bool(self.unit or self.label)
        x0, y0, x1, y1 = sets.lay_words(self, z(130 if self.beside else 118), column=0.42 if self.beside else 0.0, under=z(300) if words else 0.0, max_rows=2 if st.vertical else 1)
        if self.beside and not (self.rows or self.kicker):
            x0 = st.safe[0] + st.safe_w * 0.42 + z(70)
        around = "display"
        # the words around the number: the prefix is a cell of its own, the unit a tag, the label under all
        n = [0.36 if any(c in SEPARATORS for c in place) else 1.0 for place in zip(*self.texts)]
        self.parts = ([0.8 * min(len(self.prefix), 3) if self.prefix else 0.0], n)
        total = sum(n) + (self.parts[0][0] if self.prefix else 0.0)
        foot = z(150) if (self.unit or self.label) else z(20)
        if not st.vertical and (self.unit or self.label):
            foot = z(20) if self.beside else z(140)
        self.pad = z(34)
        wide, high = x1 - x0 + z(20) - 2 * self.pad, y1 - y0 - foot - 2 * self.pad - z(60)
        gap = 0.07
        cw = wide / (total + gap * (len(n) - 1 + bool(self.prefix)))
        self.cw = min(cw, high / 1.05, z(470))
        self.ch = min(self.cw * 2.5, high)
        self.gap = gap * self.cw
        self.board_w = total * self.cw + self.gap * (len(n) - 1 + bool(self.prefix)) + 2 * self.pad
        self.board_h = self.ch + 2 * self.pad
        ring = z(40)
        used = self.board_h + ring + foot
        self.cx = (x0 + x1) / 2 if not st.vertical else x0 - z(10) + self.board_w / 2 if self.board_w > (x1 - x0) * 0.86 else (x0 + x1) / 2
        self.cy = y0 + (y1 - y0 - used) / 2 + ring + self.board_h / 2
        self.under = self.cy + self.board_h / 2 + foot * 0.62
        self.words = " ".join(x for x in (self.unit, self.label) if x)
        if words:                                        # the unit and the label under the title
            x0, x1 = st.safe[0], st.safe[0] + st.safe_w * 0.42
            foot = z(150)
            title = (len(self.rows) - 1) * self.size * 1.08 + self.size * 0.56 if self.rows else 0.0
            up = foot * (1.0 if self.unit and self.label else 0.6) if self.rows or self.kicker else 0.0
            self.kicker_y -= up
            self.title_y -= up
            self.under = self.title_y + title + foot * 0.62 if self.rows else self.kicker_y + foot * 0.7 if self.kicker else (y0 + y1) / 2
        self.unit_size = min(kit.fit_size(st, self.unit, around, z(92), (x1 - x0) * (0.42 if self.label and not self.beside else 0.85)), z(92)) if self.unit else 0.0
        used_w = st.measure(self.unit, around, self.unit_size) + z(80) if self.unit and not self.beside else 0.0
        self.label_rows, self.label_size = sets.name_rows(st, self.label, z(58 if self.unit else 84), x1 - x0 - used_w - z(20), foot * (0.95 if self.beside else 0.82)) if self.label else ([], 0.0)
        self.words_x = st.safe[0]
        if words and not (self.rows or self.kicker):      # only a number and what it is: large, together and centered
            most = st.safe_w - self.board_w - z(110)
            self.unit_size = min(kit.fit_size(st, self.unit, around, z(170), most * 0.85), z(170)) if self.unit else 0.0
            self.label_rows, self.label_size = sets.name_rows(st, self.label, z(130), most, z(330)) if self.label else ([], 0.0)
            wide = max([st.measure(r, "label", self.label_size) for r in self.label_rows]
                       + [st.measure(self.unit, around, self.unit_size) + self.unit_size * 0.9 if self.unit else 0.0])
            self.words_x = (st.W - wide - z(110) - self.board_w) / 2
            self.cx = self.words_x + wide + z(110) + self.board_w / 2
            self.under = self.cy - (len(self.label_rows) * self.label_size * 0.56 if self.unit else 0.0)
        # the leaves already gone, in the air at both sides or over and under the board
        side = (st.W - self.board_w) / 2 if not self.beside else 0.0
        self.spots = []
        if side > z(170):
            s = min(side * 0.42, z(170))
            self.spots = [(self.cx + k * (self.board_w / 2 + side * 0.52), self.cy + dy * self.board_h, s * f)
                          for k, dy, f in ((-1, -0.32, 1.0), (1, 0.12, 1.05), (-1, 0.16, 0.75), (1, -0.45, 0.8))]
        elif st.vertical and y1 - y0 - used > z(330):
            free = (y1 - y0 - used) / 2
            s = min(free * 0.55, z(170))
            self.spots = [(st.W * (0.2 + 0.25 * k), y0 + free * (0.45 if k % 2 else 0.6), s * (1 - 0.16 * (k % 2))) for k in range(3)]
            self.spots += [(st.W * (0.24 + 0.25 * k), y1 - free * (0.45 if k % 2 else 0.3), s * (0.84 + 0.16 * (k % 2))) for k in range(3)]

    def ground(self):
        return self.cx, min(self.cy + self.board_h * 0.36, self.st.H * 0.74)

    def focus(self):
        return self.cx, self.cy

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        live = 1.0 if sets.alive(st) else 0.0
        q = motion.action(motion.progress(t, -0.35, 0.8), 0.0, 0.0, 1.2)
        thud = motion.shake(t - self.lands, 1.0) if t >= self.lands and self.changes else 0.0
        tick = max((motion.shake(t - at, 1.0) for at in self.changes if at <= t), default=0.0)
        self._leaves(cv, t)
        sets.draw_words(cv, self, t)
        body = c["device"]
        yaw = (1 - q) * 48 + live * 5 * sets.sway(t)
        pitch = 6 + (1 - q) * 14 + live * 2 * sets.sway(t, 0.3) - 1.4 * tick - 3 * thud
        grown = max(0.7 + 0.3 * q, 0.1) * (1 + 0.03 * thud)
        w, h = self.board_w, self.board_h
        # its feet, on the floor
        for side in (-1, 1):
            fx = self.cx + side * w * 0.33
            sets.plate(cv, st, fx, self.cy + h * 0.5 * grown + z(6), z(150), z(34), pitch=20, yaw=yaw * 0.5, thick=z(46), color=colors.lighten(body, 0.1),
                       side=colors.darken(body, 0.3), radius=z(12), shadow=0.35)
        quad = sets.plate(cv, st, self.cx, self.cy, w, h, yaw=yaw, pitch=pitch, roll=(1 - q) * -5, thick=z(64), color=colors.lighten(body, 0.06),
                          side=colors.darken(self.color, 0.25), radius=z(40), lift=z(40), scale=grown, shadow=0.5)
        if quad is not None:
            with sets.on_quad(cv, quad, w, h):
                self._board(cv, t)
        landed = motion.progress(t, self.lands, 0.3)
        if landed > 0 and self.changes:
            kit.burst(cv, st, self.cx, self.cy, w / 2 + z(26), h / 2 + z(20), z(48), self.color, appear=landed, t=t, spread=30.0)
        self._under(cv, t)

    def _board(self, cv: Canvas, t: float) -> None:
        st, w, h = self.st, self.board_w, self.board_h
        z, cells = self.z, self._cells(t)
        cv.stroke(round_rect(z(12), z(12), w - z(24), h - z(24), z(30)), self.color, z(5), 0.9)
        x = self.pad
        if self.prefix:
            pw = self.parts[0][0] * self.cw
            size = kit.fit_size(st, self.prefix, "number", self.ch * 0.6, pw * 0.92)
            kit.text(cv, st, self.prefix, x + pw / 2, h / 2 + size * 0.36, "number", size, self.color, "center")
            x += pw + self.gap
        for (a, b, p), k in zip(cells, self.parts[1]):
            cw = k * self.cw
            if k < 1:                                   # a point or a comma: printed on the board
                if b.strip():
                    size = self.ch * 0.5
                    kit.text(cv, st, b, x + cw / 2, self.pad + self.ch * 0.86, "number", size, self.color, "center")
            else:
                self._cell(cv, x, self.pad, cw, self.ch, a, b, p)
            x += cw + self.gap
        shine = ((t / sets.LAP) % 1.0) * 2.4 - 0.5 if sets.alive(st) else 9.0
        sets.gloss(cv, st, round_rect(0, 0, w, h, z(40)), w, h, shine, 0.12)

    def _half(self, cv: Canvas, x: float, y: float, w: float, h: float, char: str, top: bool, shade: float = 0.0) -> None:
        """The upper or the lower half of a leaf with its character."""
        st, c = self.st, self.st.theme["colors"]
        paper = c["paper"]
        r, half = w * 0.09, h / 2
        with saved(cv):
            cv.clip(rect(x - 2, y - 2, w + 4, half + 1) if top else rect(x - 2, y + half + 1, w + 4, half + 2))
            leaf = round_rect(x, y, w, h, r)
            cv.fill_linear(leaf, (0, y), (0, y + h), [(0, colors.mix(paper, c["ink"], 0.10), 1), (0.49, paper, 1), (0.5, colors.mix(paper, c["ink"], 0.13), 1),
                                                      (1, paper, 1)])
            if char.strip():
                size = min(h * 0.92, w * 1.22 / max(st.measure(char, "number", 100) / 100, 0.35) * 0.62)
                tall = min(max(h * 0.76 / (size * 0.72), 1.0), 2.2)      # the figures fill a tall leaf
                cv.scale(1.0, tall, x + w / 2, y + h / 2)
                with figures(cv, self.figures_stay):
                    kit.text(cv, st, char, x + w / 2, y + h / 2 + size * 0.36, "number", size, c["ink"], "center")
                cv.scale(1.0, 1 / tall, x + w / 2, y + h / 2)
            if shade > 0:
                cv.fill(leaf, c["shadow"], shade)

    def _cell(self, cv: Canvas, x: float, y: float, w: float, h: float, before: str, after: str, p: float) -> None:
        c = self.st.theme["colors"]
        cv.fill(round_rect(x - w * 0.025, y - h * 0.012, w * 1.05, h * 1.035, w * 0.1), c["ink"])
        for k in (0.03, 0.018):                         # the leaves waiting under it
            cv.fill(round_rect(x, y + h * k, w, h, w * 0.09), colors.mix(c["paper"], c["ink"], 0.35 if k > 0.02 else 0.2))
        fall = p * p * (3 - 2 * p) if p < 1 else 1.0
        self._half(cv, x, y, w, h, after, True, 0.35 * (1 - fall))
        self._half(cv, x, y, w, h, before if p < 1 else after, False, 0.4 * max(fall * 2 - 1, 0.0) if p < 1 else 0.0)
        if 0 < p < 1:                                   # the leaf in the air: the old one down to the hinge, the new one from it
            a = math.pi * fall
            up, reach = a < math.pi / 2, math.cos(a)
            grow = 0.16 * math.sin(a) * w
            mid = y + h / 2
            edge = mid - h / 2 * reach
            if abs(edge - mid) > h * 0.012:
                quad = ([(x - grow, edge), (x + w + grow, edge), (x + w, mid), (x, mid)] if up
                        else [(x, mid), (x + w, mid), (x + w + grow, edge), (x - grow, edge)])
                with saved(cv):
                    cv.perspective((x, y if up else mid, w, h / 2), quad)
                    self._half(cv, x, y, w, h, before if up else after, up, 0.30 * math.sin(a))
        cv.fill(rect(x - w * 0.02, y + h / 2 - h * 0.006, w * 1.04, h * 0.012), c["ink"])
        for side in (0.0, 1.0):                         # the hinge
            cv.fill(round_rect(x + side * w - w * 0.035, y + h * 0.455, w * 0.07, h * 0.09, w * 0.02), c["metal"])
        for at in (0.27, 0.73):                         # and the rings it hangs from
            cv.fill(circle(x + w * at, y + h * 0.045, w * 0.035), colors.mix(c["paper"], c["ink"], 0.7))
            cv.stroke(round_rect(x + w * at - w * 0.022, y - h * 0.055, w * 0.044, h * 0.105, w * 0.022), c["metal"], w * 0.02)

    def _leaves(self, cv: Canvas, t: float) -> None:
        """Loose leaves in the air, blank: a figure on them would be read as part of the number."""
        st, z = self.st, self.z
        c = st.theme["colors"]
        live = 1.0 if sets.alive(st) else 0.0
        for i, (x, y, s) in enumerate(self.spots):
            p = motion.ease_out(motion.progress(t, -0.35 + 0.08 * i, 0.9))
            n = motion.noise(i * 4.3 + 1)
            px = self.cx + (x - self.cx) * (0.55 + 0.45 * p) + live * s * 0.06 * sets.sway(t, n)
            py = y + (1 - p) * z(150) + live * s * 0.14 * sets.sway(t, n + 0.4)
            quad = sets.plate(cv, st, px, py, s * 0.78, s, yaw=(n - 0.5) * 60 + (1 - p) * 200 + live * 16 * sets.sway(t, n + 0.2),
                              pitch=live * 9 * sets.sway(t, n + 0.6), roll=(n - 0.5) * 46 + live * 5 * sets.sway(t, n + 0.7), thick=s * 0.05,
                              color=colors.mix(c["paper"], self.color, 0.0 if i % 2 else 0.55), radius=s * 0.08, lift=s * 0.2, shadow=0.25)
            if quad is not None:
                w = s * 0.78
                with sets.on_quad(cv, quad, w, s):
                    cv.fill(rect(0, s / 2, w, s / 2), c["ink"], 0.10)
                    cv.fill(rect(0, s / 2 - s * 0.010, w, s * 0.020), c["ink"], 0.7)
                    for at in (0.27, 0.73):                      # the holes of the rings, and the hinge
                        cv.fill(circle(w * at, s * 0.10, s * 0.035), c["ink"], 0.75)
                        cv.fill(round_rect(w * (at - 0.27) / 0.46 - s * 0.03, s * 0.44, s * 0.06, s * 0.12, s * 0.02), c["metal"])

    def _under(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.z
        if not (self.unit or self.label):
            return
        c = st.theme["colors"]
        p = motion.action(motion.progress(t, -0.3, 0.5), 0.0, 0.0, 1.4)
        lw = max((st.measure(r, "label", self.label_size) for r in self.label_rows), default=0.0)
        uw = st.measure(self.unit, "display", self.unit_size) + self.unit_size * 0.9 if self.unit else 0.0
        gap = z(28) if self.unit and self.label else 0.0
        art = min(self.unit_size * 1.9, z(150)) if self.icon and self.unit and (self.rows or self.kicker or not self.beside) else 0.0
        if art and uw + (0.0 if self.beside else gap + lw) + art + z(20) > st.safe_w * (0.42 if self.beside else 1.0):
            art = 0.0
        under = self.beside and bool(self.unit) and bool(self.label_rows)       # the label has a line of its own
        whole = uw + gap + lw + (art + z(20) if art else 0.0)
        x = self.words_x if self.beside else min(max(self.cx - whole / 2, st.safe[0]), max(st.safe[2] - whole, st.safe[0]))
        y = self.under + (1 - p) * z(16)
        if art:
            draw_icon(cv, st, self.icon, x + art / 2, y, art, icon_ink(st, self.icon, None)[0], t, 0.6)
            x += art + z(20)
        if self.unit:
            s = self.unit_size
            beat = 1 + 0.10 * motion.shake(t - self.lands, 1.0) if t >= self.lands else 1.0
            quad = None if wordless(cv) else sets.plate(
                cv, st, x + uw / 2, y, uw, s * 1.5, yaw=5 * sets.sway(t, 0.4) if sets.alive(st) else 0.0, pitch=6, thick=z(22), color=self.color,
                radius=s * 0.25, lift=z(12), scale=max(p, 0.05) * beat, shadow=0.4)
            if quad is not None:
                with sets.on_quad(cv, quad, uw, s * 1.5):
                    kit.text(cv, st, self.unit, uw / 2, s * 1.1, "display", s, sets.on(st, self.color), "center")
            x += uw + gap
        if self.label_rows:
            size, lh = self.label_size, self.label_size * 1.12
            if under:
                x, y = self.words_x, y + self.unit_size * 0.95 + z(20) + len(self.label_rows) * lh / 2
            top = y - (len(self.label_rows) - 1) * lh / 2 + sets.centered(size)
            for k, row in enumerate(self.label_rows):   # on the floor, with an edge so that it is read
                path = cv.text_path(row, x, top + k * lh, "label", size)
                cv.stroke(path, c["ink"], size * 0.22)
                cv.fill(path, c["paper"])

    def shines(self) -> float:
        return self.lands

    def sounds(self):
        ticks = self.changes[:-1]
        keep = [at for i, at in enumerate(ticks) if at >= 0 and (i == 0 or at - ticks[i - 1] > 0.07)]
        return [("whoosh", 0.0), *(("keystroke", round(at, 3)) for at in keep), *([("pop", round(self.lands, 3))] if self.changes else [])]

    def lines(self):
        # (the number is not here: each leaf has one figure of it)
        return [x for x in (self.kicker, " ".join(self.rows), self.prefix, self.unit, self.label, self.source) if x]


__all__ = ["FlipCounter"]
