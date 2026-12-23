"""`stamps`: a grid of thick cards (illustration and name) that get a tilted stamp one after another: myth or true,
approved, a check, or any short word."""
from __future__ import annotations

import math

from ..models import PlanError
from . import colors, kit, motion, sets
from .canvas import Canvas, saved
from .icons import draw_icon, icon_ink
from .links import figures, wordless
from .paths import circle, poly, rect, round_rect
from .scene import template
from .spec import spoken
from .theme import ink

MOST = 9
WORDS = {  # what is written in `marks` → (good or bad, the word stamped by language); "": the drawn mark alone
    "myth": (False, ("MITO", "MYTH")), "false": (False, ("FALSO", "FALSE")), "falsa": (False, ("FALSA", "FALSE")), "no": (False, ("", "")),
    "true": (True, ("VERDAD", "TRUE")), "verdadero": (True, ("VERDADERO", "TRUE")), "verdadera": (True, ("VERDADERA", "TRUE")),
    "approved": (True, ("APROBADO", "APPROVED")), "aprobada": (True, ("APROBADA", "APPROVED")), "yes": (True, ("", "")),
    "correct": (True, ("CORRECTO", "CORRECT")), "correcta": (True, ("CORRECTA", "CORRECT")),
    "incorrect": (False, ("INCORRECTO", "INCORRECT")), "incorrecta": (False, ("INCORRECTA", "INCORRECT")),
}
SAME = {"mito": "myth", "falso": "false", "verdad": "true", "aprobado": "approved", "correcto": "correct", "incorrecto": "incorrect",
        "x": "no", "cross": "no", "✗": "no",
        "+": "yes", "check": "yes", "ok": "yes", "✓": "yes", "si": "yes", "sí": "yes", "cierto": "true", "right": "yes", "wrong": "no"}
NOTHING = ("", "-")           # no stamp, as "-" is no drawing in `icons`
DOWN = 0.24                   # seconds the stamp takes to come down
HOLD = 0.07                   # …it presses
UP = 0.24                     # …and it takes to leave

Mark = tuple[bool | None, str]


def read_mark(text: str, language: str) -> Mark | None:
    """(good, bad or neither; the word on the stamp, "" = a check or a cross) of one entry of `marks`; None: no stamp."""
    key = text.strip().casefold()
    if key in NOTHING:
        return None
    good, words = WORDS.get(SAME.get(key, key), (None, None))
    if words is None:
        return None, text.strip().upper()
    return good, words[0 if spoken(language) == "es" else 1]


def read_marks(value, n: int, language: str) -> list[Mark | None]:
    """The stamp of each of n cards: one written for all of them, or one each. The engine never fills in what is
    missing: a stamp says that something is true or false."""
    if value in (None, "", []):
        raise PlanError("Graphic 'stamps' needs 'marks': one for all the items (marks=\"check\") or one per item (marks=\"myth, true, -\"; - = no stamp)")
    if isinstance(value, (list, tuple)):
        marks = ["" if v is None else str(v) for v in value]
    else:                                                    # (split_list leaves the empty ones out, and the rest would shift)
        text = str(value)
        marks = text.split(next((s for s in (";", "|") if s in text), ","))
        if len(marks) == n + 1 and not marks[-1].strip():    # a separator at the end
            marks.pop()
    if len(marks) == 1:
        marks *= n
    if len(marks) != n:
        raise PlanError(f"Graphic 'stamps' has {n} items and {len(marks)} marks: write one for all or one per item (- = no stamp)")
    return [read_mark(m, language) for m in marks]


@template("stamps")
class Stamps(sets.Placed):
    """items ("Item; Item", 1 to 9) · marks (needed: one per item, or one for all: myth, true, false, correct, approved, check,
    cross or a short word; "-" or a blank = no stamp) · icons (one per item, "-" = none; default by its words) · times (seconds, one per item) ·
    title · kicker · source · color"""

    default_dur = 5.0
    beat_share = 0.6
    kind = "panels"

    def layout(self) -> None:
        st, sp, z = self.st, self.spec, self.z
        self.color, _ = ink(st.theme, sp.get("color"))
        self.items = sets.some(sp, "items", "stamps", MOST)
        n = len(self.items)
        self.marks = read_marks(sp.get("marks"), n, st.language)
        self.icons = sets.icons_for(sp, self.items, "stamps")
        self.stamped = [i for i, mark in enumerate(self.marks) if mark]
        each = sp.get("times") not in (None, "", [])                 # written: one per item; else the cards with no stamp take no time
        k = n if each else len(self.stamped)
        at = sets.times(sp, k, self.dur, "stamps", first=0.75, step=max(0.42, min(0.8, (self.dur - 1.9) / max(k, 1))), rest=0.7)
        when = dict(zip(range(n) if each else self.stamped, at))
        self.at = [when[i] if self.marks[i] else self.dur + 99.0 for i in range(n)]
        self.last = max((self.at[i] for i in self.stamped), default=0.35)
        self.settle = max(self.last + 0.45, 0.8)
        room = sets.lay_words(self, z(112), max_rows=2 if st.vertical else 1)
        room = (room[0] - z(18), room[1], room[2] + z(18), room[3] - z(12))
        gap = z(34 if n < 7 else 26)
        cols, rows, cw, ch = sets.best_grid(n, room, gap, (0.72, 2.6))
        cw, ch = min(cw, ch * 2.7), min(ch, cw * 1.5)
        self.cw, self.ch = cw, ch
        self.places = sets.grid_cells(n, cols, rows, cw, ch, room, gap)
        self.cols = cols
        self.wide = cw > ch * 1.7
        self.tones = sets.palette(st, sp.get("color") and self.color)
        self._lay_card()
        self.block = (0.0, 0.0)

    def _lay_card(self) -> None:
        """Where the drawing, the name and the stamp go on a card, in its own pixels."""
        st, w, h = self.st, self.cw, self.ch
        if self.wide:                                   # drawing | name over the stamp
            side = min(h * 0.84, w * 0.36)
            self.icon_box = (w * 0.03 + side / 2 + h * 0.05, h / 2, side)
            x0 = 2 * self.icon_box[0] + w * 0.035
            self.name_box = (x0, h * 0.08, w - x0 - w * 0.035, h * 0.42)
            self.mark_box = (x0, h * 0.53, w - x0 - w * 0.04, h * 0.39)
        else:                                           # drawing, stamp over its foot, name
            side = min(w * 0.74, h * 0.55)
            words = any(mark and mark[1] for mark in self.marks)
            self.icon_box = (w / 2 if words else w * 0.42, h * 0.06 + side / 2, side)
            self.name_box = (w * 0.05, h * 0.75, w * 0.9, h * 0.22)
            self.mark_box = (w * 0.05, h * 0.43, w * 0.9, h * 0.28) if words else (w * 0.55, h * 0.37, w * 0.4, h * 0.34)
        nw, nh = self.name_box[2:]
        fitted = [sets.name_rows(st, item, nh * 0.86, nw, nh) for item in self.items]
        common = min(s for _, s in fitted) if len({len(x) for x in self.items}) < 2 else min(max(min(s for _, s in fitted) * 1.35, 1), nh)
        self.names = [(r, min(s, common)) for r, s in fitted]

    # ── time ─────────────────────────────────────────────────────────────────
    def _card(self, i: int, t: float) -> tuple[float, float, float, float]:
        """(how much it is there, yaw, pitch, roll) of a card."""
        p = motion.progress(t, -0.42 + 0.05 * i, 0.6)
        q = motion.action(p, 0.0, 0.0, 1.3)
        live = 1.0 if sets.alive(self.st) else 0.0
        x = (i % self.cols) - (self.cols - 1) / 2
        hit = t - self.at[i]
        bump = math.sin(min(max(hit, 0.0), 0.4) / 0.4 * math.pi * 3) * motion.shake(hit, 1.0) if hit > 0 else 0.0
        yaw = -7 * x / max((self.cols - 1) / 2, 1) + (1 - q) * 55 + live * 3.5 * sets.sway(t, i * 0.17)
        pitch = 5 + (1 - q) * 20 + live * 2.2 * sets.sway(t, i * 0.23 + 0.2) - 9 * bump
        return q, yaw, pitch, 4 * bump + (1 - q) * 9

    def draw(self, cv: Canvas, t: float) -> None:
        sets.draw_words(cv, self, t)
        order = sorted(range(len(self.items)), key=lambda i: self.at[i] <= t + DOWN and t < self.at[i] + 0.4)   # the one being stamped, last
        for i in order:
            self._draw_card(cv, i, t)

    def _draw_card(self, cv: Canvas, i: int, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        q, yaw, pitch, roll = self._card(i, t)
        if q <= 0:
            return
        w, h, (cx, cy) = self.cw, self.ch, self.places[i]
        done = motion.progress(t, self.at[i], 0.25)
        col = self.tones[i % len(self.tones)]
        lift = z(26) * (1 + 0.3 * sets.sway(t, i * 0.17)) * (1 - 0.6 * motion.shake(t - self.at[i], 1.0) if t > self.at[i] else 1.0)
        quad = sets.plate(cv, st, cx, cy + (1 - q) * z(120), w, h, yaw=yaw, pitch=pitch, roll=roll, thick=z(30), color=c["paper"],
                          side=colors.darken(col, 0.18), radius=z(26), lift=lift, scale=max(0.55 + 0.45 * q, 0.05), shadow=0.45)
        if quad is None:
            return
        page = round_rect(0, 0, w, h, z(26))
        ink_c = c["ink"]
        with sets.on_quad(cv, quad, w, h):
            cv.save()
            cv.clip(page)
            tint = colors.mix(c["paper"], col, 0.26)
            if self.wide:
                side = self.icon_box[0] * 2
                cv.fill_linear(rect(0, 0, side, h), (0, 0), (0, h), [(0, tint, 1), (1, colors.mix(c["paper"], col, 0.6), 1)])
            else:
                cv.fill_linear(rect(0, 0, w, h * 0.73), (0, 0), (0, h * 0.73), [(0, tint, 1), (1, colors.mix(c["paper"], col, 0.6), 1)])
            x, y, s = self.icon_box
            if self.icons[i]:
                bob = 0.012 * s * sets.sway(t, i * 0.31) if sets.alive(st) else 0.0
                draw_icon(cv, st, self.icons[i], x, y + bob, s, icon_ink(st, self.icons[i], None)[0], t, 1.0 - 0.6 * done)
            else:                                        # nothing to draw: its number, large
                with figures(cv):
                    kit.text(cv, st, str(i + 1), x, y + s * (0.3 if self.wide else 0.13), "number", s * (0.85 if self.wide else 0.62), colors.darken(col, 0.25), "center")
            sets.gloss(cv, st, page, w, h, ((t / sets.LAP + i * 0.29) % 1.0) * 3 - 0.6 if sets.alive(st) else 9.0, 0.20)
            cv.restore()
            rows, size = self.names[i]
            nx, ny, nw, nh = self.name_box
            sets.write_rows(cv, st, rows, nx if self.wide else nx + nw / 2, ny + nh / 2, size, ink_c, "left" if self.wide else "center")
            self._mark(cv, i, t)
        self._tool(cv, i, quad, t)

    def _tone(self, good: bool | None) -> str:
        c = self.st.theme["colors"]
        if good is None:
            return colors.darken(self.color, 0.2) if colors.to_oklab(self.color)[0] > 0.7 else self.color
        green = c.get("good") or self.st.theme["inks"].get("green") or "#12A150"
        return green if good else c["alert"]

    def _imprint(self, i: int) -> tuple[float, float, float, float, float, float]:
        """(middle x and y, width, height, degrees, letter size) of what the stamp leaves on a card, on its page."""
        _, word = self.marks[i]
        x, y, w, h = self.mark_box
        if word:
            size = kit.fit_size(self.st, word, "display", h * 0.62, w * 0.82)
            bw, bh = self.st.measure(word, "display", size) + size * 0.75, size * 1.38
        else:
            bh = bw = size = min(h * 1.12, w * (0.5 if self.wide else 1.0))
        cx = x + w / 2
        if self.wide:
            cx = min(x + bw / 2 + w * 0.02 + (w - bw) * 0.35, x + w - bw / 2)
        return cx, y + h / 2, bw, bh, (-7 if self.wide else -11) + 3 * (motion.noise(i * 2.1) - 0.5), size

    def _raised(self, i: int, t: float) -> float:
        """How far (px of the page) the stamp is over the card at `t`; 0 while it presses."""
        since = t - self.at[i]
        up = 1 - motion.progress(since, -DOWN, DOWN) ** 2.2 if since < 0 else motion.progress(since, HOLD, UP) ** 1.5
        _, cy, bw, bh, _, _ = self._imprint(i)
        over = cy - bh * 0.56 - 0.86 * min(bh * 1.15, bw * 0.62)     # from the top of its handle to the edge of the card: over it is the title
        return up * max(min(self.z(200), self.ch * 0.5, over + self.z(10)), bh * 1.15)

    def _mark(self, cv: Canvas, i: int, t: float) -> None:
        since = t - self.at[i]
        if since < HOLD or not self.marks[i] or wordless(cv) and self.marks[i][1]:      # what it leaves is under it until it goes up
            return
        z, c = self.z, self.st.theme["colors"]
        good, word = self.marks[i]
        tone = self._tone(good)
        cx, cy, bw, bh, tilt, size = self._imprint(i)
        since -= HOLD
        with saved(cv):
            if since < UP:                                   # only what the stamp has already left in sight
                cv.translate(cx, cy)
                cv.rotate(tilt)
                cv.clip(rect(-self.cw, bh * 0.56 - self._raised(i, t), 2 * self.cw, 2 * self.ch))
                cv.rotate(-tilt)
                cv.translate(-cx, -cy)
            for s in range(7):                               # drops of ink
                a = 2 * math.pi * (s + motion.noise(i + s * 1.7)) / 7
                far = motion.ease_out(motion.progress(since, 0.0, 0.22)) * (0.52 + 0.16 * motion.noise(s + i * 3.1))
                cv.fill(circle(cx + math.cos(a) * bw * far * 1.05, cy + math.sin(a) * bh * far * 1.2, self.mark_box[3] * (0.012 + 0.02 * motion.noise(s * 5.1))), tone)
            with kit.tilted(cv, tilt, cx, cy):
                frame = round_rect(cx - bw / 2, cy - bh / 2, bw, bh, bh * 0.16) if word else circle(cx, cy, bh / 2)
                cv.fill(frame.moved(z(4), z(6)), c["shadow"], 0.28)
                cv.fill(frame, tone)
                inner = round_rect(cx - bw / 2 + bh * 0.075, cy - bh / 2 + bh * 0.075, bw - bh * 0.15, bh * 0.85, bh * 0.1) if word else circle(cx, cy, bh * 0.42)
                cv.stroke(inner, c["paper"], bh * 0.035, 0.9)
                face = "#FFFFFF" if colors.to_oklab(tone)[0] < 0.74 else c["ink"]
                if word:
                    kit.text(cv, self.st, word, cx, cy + sets.centered(size), "display", size, face, "center")
                else:
                    r = bh * 0.22
                    lines = ([[(-1.0, 0.05), (-0.3, 0.75), (1.05, -0.75)]] if good is not False else [[(-0.8, -0.8), (0.8, 0.8)], [(0.8, -0.8), (-0.8, 0.8)]])
                    for pts in lines:
                        cv.stroke(poly([(cx + a * r, cy + b * r) for a, b in pts], closed=False), face, bh * 0.12)
                shine = motion.progress(since, 0.15, 0.5)
                if 0 < shine < 1:
                    with saved(cv):
                        cv.clip(frame)
                        sx = cx - bw + 2 * bw * shine
                        cv.fill(poly([(sx, cy - bh), (sx + bh * 0.4, cy - bh), (sx - bh * 0.3, cy + bh), (sx - bh * 0.7, cy + bh)]), "#FFFFFF", 0.35)

    def _tool(self, cv: Canvas, i: int, quad, t: float) -> None:
        """The rubber stamp: it comes down on the card, presses and leaves. Its base is as wide, as high and as tilted as
        what it prints, so that nothing of it is seen around the stamp."""
        since = t - self.at[i]
        if not self.marks[i] or not -DOWN < since < HOLD + UP:
            return
        st, c = self.st, self.st.theme["colors"]
        cx, cy, bw, bh, tilt, _ = self._imprint(i)
        lift = self._raised(i, t)
        up = min(lift / max(bh, 1.0), 1.5)
        seen = 1 - motion.progress(since, HOLD + UP * 0.6, UP * 0.4)
        tone = self._tone(self.marks[i][0])
        wood, dark = c["metal"], colors.darken(c["metal"], 0.35)
        w, k = bw * 1.08, 1 + 0.12 * up
        s = min(bh * 1.15, bw * 0.62)                        # its handle
        line = max(st.px(float(st.theme["stroke"]["outline"])), 0.0)
        with sets.on_quad(cv, quad, self.cw, self.ch):
            cv.push_alpha(seen)
            with kit.tilted(cv, tilt, cx, cy):
                cv.fill(round_rect(cx - w / 2 + lift * 0.18, cy - bh * 0.45 + lift * 0.12, w, bh, bh * 0.14), c["shadow"], 0.4 * (1 - 0.4 * min(up, 1.0)))
            cv.translate(cx, cy - lift)
            cv.rotate(tilt)
            cv.scale(k, k)
            pieces = [(round_rect(-w / 2, bh * 0.10, w, bh * 0.46, bh * 0.07), tone, colors.darken(tone, 0.35)),     # rubber
                      (round_rect(-w * 0.52, -bh * 0.56, w * 1.04, bh * 0.76, bh * 0.12), wood, dark),               # block
                      (round_rect(-s * 0.13, -bh * 0.56 - s * 0.42, s * 0.26, s * 0.50, s * 0.07), wood, dark),      # neck
                      (circle(0, -bh * 0.56 - s * 0.50, s * 0.24), wood, dark)]                                      # knob
            for path, col, deep in pieces:
                if line:
                    cv.stroke(path, c["ink"], line * 1.4)
                x0, _, x1, _ = path.bounds()
                cv.fill_linear(path, (x0, 0), (x1, 0), [(0, colors.lighten(col, 0.18), 1), (0.35, col, 1), (1, deep, 1)])
            cv.fill(circle(-s * 0.08, -bh * 0.56 - s * 0.58, s * 0.055), "#FFFFFF", 0.55)
            cv.restore()

    def shines(self) -> float:
        return self.last

    def sounds(self):
        return [("whoosh", 0.0), *(("pop", round(self.at[i], 3)) for i in sorted(self.stamped, key=lambda i: self.at[i]))]

    def lines(self):
        words = [mark[1] for mark in self.marks if mark and mark[1]]
        return [x for x in (self.kicker, " ".join(self.rows), *self.items, *words, self.source) if x]


__all__ = ["Stamps", "read_mark"]
