"""`pile`: receipts or cards that fall from above, turn in the air and stack, each one leaving the name of the one
before in sight; the total counts up as they land."""
from __future__ import annotations

import math

from ..models import PlanError
from .amounts import Amount, read_amount, same_unit
from . import colors, kit, motion, sets
from .canvas import Canvas, saved
from .icons import draw_icon, icon_ink
from .links import figures, wordless
from .paths import Path, circle, poly, rect, round_rect
from .scene import template
from .spec import pairs
from .theme import ink

MOST = 8
FALL = 0.6                    # seconds in the air
LOOKS = ("receipt", "card")


def _as_given(value) -> list:
    """The values of the items as they came: a plain number of the plan (1.125) is not a text to be read."""
    if isinstance(value, dict):
        return list(value.values())
    if not isinstance(value, (list, tuple)):
        return [None] * len(pairs(value))
    out: list = []
    for item in value:
        out += [item.get("value")] if isinstance(item, dict) else [item[1]] if isinstance(item, (list, tuple)) and len(item) == 2 else _as_given(str(item))
    return out


@template("pile")
class Pile(sets.Placed):
    """items ("Rent:$800; Food:$300" or only names, 1 to 8) · total (yes or 1: their sum, counting up as they land; no or 0: none;
    or a text shown at the end) · look (receipt, card; default: receipts when there are values) · icons (one per item, "-" = none) · times
    (second each one lands) · label (beside the total; default "Total") · title · kicker · source · color"""

    default_dur = 5.0
    beat_share = 0.6
    kind = "panels"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, _ = ink(st.theme, sp.get("color"))
        items = pairs(sp.get("items"))
        if not items:
            raise PlanError("Graphic 'pile' needs 'items' (\"Rent:$800; Food:$300\")")
        if len(items) > MOST:
            raise PlanError(f"Graphic 'pile' takes 1 to {MOST} items, not {len(items)}")
        self.items = [(a, b) if a else (b, "") for a, b in items]
        n = len(self.items)
        self.kinds = str(sp.get("look") or ("receipt" if any(v for _, v in self.items) else "card")).strip().lower()
        if self.kinds not in LOOKS:
            raise PlanError(f"Graphic 'pile': look '{sp.get('look')}' is not one of {', '.join(LOOKS)}")
        self.icons = sets.icons_for(sp, [name for name, _ in self.items], "pile")
        self._read_total(sp.get("total"))
        self.at = sets.times(sp, n, self.dur, "pile", first=0.12, step=max(0.4, min(0.75, (self.dur - 1.9) / n)), rest=1.0)
        self.settle = self.at[-1] + 0.6
        self.tones = sets.palette(st, sp.get("color") and self.color)
        self._place()
        self.block = (0.0, 0.0)

    def _read_total(self, asked) -> None:
        where = "Graphic 'pile'"
        self.values: list[Amount] = []
        text = str(asked).strip().lower() if asked is not None else ""
        self.sum = asked is True or text in ("yes", "true", "si", "sí", "1", "sum", "suma")
        self.total = "" if self.sum or asked is False or text in ("", "no", "false", "0") else str(asked).strip()
        if self.sum:
            if not all(v for _, v in self.items):
                raise PlanError("Graphic 'pile': total=yes adds the values up, so each item needs one (\"Rent:$800\"); or write the total as a text")
            self.values = self._amounts(where)
            self.total = self._running(len(self.items))
        self.word = str(self.spec.get("label") or "Total")

    def _amounts(self, where: str) -> list[Amount]:
        texts, given = [v for _, v in self.items], _as_given(self.spec.get("items"))
        out = [read_amount(raw if isinstance(raw, (int, float)) and not isinstance(raw, bool) else text, self.st.language, where) for raw, text in zip(given, texts)]
        same_unit(out, texts, where)
        return out

    def _running(self, k: int) -> str:
        like = max(self.values, key=lambda a: len(a.after))      # (days, not day)
        return like.written(math.fsum(a.value for a in self.values[:k]), self.st.language, max(a.decimals for a in self.values))

    def warnings(self) -> list[str]:
        """A total written by hand that its own items contradict."""
        if self.sum or not self.total:
            return []
        try:
            said, amounts = read_amount(self.total, self.st.language, ""), self._amounts("")
        except PlanError:                                        # words, or things that are not added up
            return []
        true = math.fsum(a.value for a in amounts)
        if said.unit != amounts[0].unit or abs(true - said.value) <= 0.5 * 10 ** -said.decimals + 1e-9:
            return []
        shown = said.written(true, self.st.language, max(a.decimals for a in amounts))
        return [f"the total says {self.total}, but its items add up to {shown} (total=yes writes the sum)"]

    def _place(self) -> None:
        st, z, n = self.st, self.z, len(self.items)
        beside = not st.vertical and any(self.spec.get(k) for k in ("title", "kicker", "total"))
        x0, y0, x1, y1 = sets.lay_words(self, z(130 if beside else 112), column=0.40 if beside else 0.0, under=z(158) * 1.24 if self.total else 0.0, max_rows=2 if st.vertical else 1)
        band = z(158)                                            # the total
        self.total_box = None
        if self.total and beside:
            words = bool(self.rows or self.kicker)
            up = band * 0.62 if words else 0.0
            self.kicker_y -= up
            self.title_y -= up
            top = self.title_y + max(len(self.rows) - 1, 0) * self.size * 1.08 + self.size * 0.62 + z(26) if self.rows else (
                self.kicker_y + z(70) if self.kicker else (y0 + y1) / 2 - band / 2)
            self.total_box = (st.safe[0], top, st.safe_w * 0.40, band)
            if not words:
                x0 = st.safe[0] + st.safe_w * 0.40 + z(70)
        elif self.total:
            self.total_box = (x0, y1 - band - z(6), x1 - x0, band)
            y1 -= band + z(24)
        wide, high = x1 - x0, y1 - y0
        # each one leaves a strip of the one before in sight; the last is seen whole
        self.w = min(wide * 0.93, high * 1.25)
        tail = 1.5 if n > 2 else 2.3 if n == 2 else 0.0
        self.strip = min(high * 0.94 / (n + tail), z(230)) if n > 1 else min(high * 0.4, z(260))
        self.h = min(max(self.strip * 2.5, self.w * 0.42), high * 0.94 - (n - 1) * self.strip)
        whole = (n - 1) * self.strip + self.h
        top = y0 + (high - whole) / 2
        cx = (x0 + x1) / 2
        self.under_words = y0 if st.vertical and (self.rows or self.kicker) else None
        self.rest = []
        for i in range(n):
            side = -1 if i % 2 else 1
            most = min(math.degrees(0.24 * self.strip / self.w), 3.0)        # what is under it is still read at both ends
            lean = side * most * (0.45 + 0.55 * motion.noise(i * 3.3)) if n > 1 else -2.0
            self.rest.append((cx + side * wide * 0.018, top + i * self.strip + self.h / 2, lean))
        self.sheets = [(cx + (motion.noise(k) - 0.5) * wide * 0.06, top + whole * (0.30 + 0.2 * k), (motion.noise(k * 7.7) - 0.5) * 15) for k in range(3)]
        s = min(self.strip * 0.86, self.h * 0.5, self.w * 0.26)
        self.icon = s * 0.92
        self.pad = self.w * 0.045
        left = self.pad + self.icon + self.w * 0.03
        self.name_x = left
        value_w = max((st.measure(v, "number", 100) for _, v in self.items), default=0.0) / 100
        self.value_size = min(s * 0.62, self.w * 0.36 / value_w) if value_w else 0.0
        room = self.w - left - self.pad - (value_w * self.value_size + self.w * 0.03 if value_w else 0.0)
        fitted = [sets.name_rows(st, name, s * 0.60, room, s * 0.88) for name, _ in self.items]
        common = min(x for _, x in fitted) * 1.35
        self.names = [(r, min(x, common)) for r, x in fitted]
        self.band_h = s

    def ground(self):
        x = sum(p[0] for p in self.rest) / len(self.rest)
        return x, self.st.H * (0.56 if self.st.vertical else 0.60)

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        self._table(cv, t)
        if self.total_box:
            self._total(cv, t)
        for i in range(len(self.items)):
            self._one(cv, i, t)
        sets.draw_words(cv, self, t)                             # over what falls: it is always read

    def _table(self, cv: Canvas, t: float) -> None:
        """Blank sheets already on the table: the pile has a place from the first instant."""
        st, c = self.st, self.st.theme["colors"]
        for k, (x, y, lean) in enumerate(self.sheets):
            tone = colors.mix(colors.mix(c["ghost_a"], c["paper"], 0.16 + 0.12 * k), c["bg"], 0.42 - 0.1 * k)
            nudge = 1.5 * sum(motion.shake(t - at, 1.0) for at in self.at if t >= at)
            w, h = self.w * 0.98, max(self.h * 1.05, self.strip * (len(self.items) + 1) * 0.55)
            quad = sets.plate(cv, st, x, y, w, h, yaw=0, pitch=8, roll=lean + nudge, thick=self.z(14), color=tone, side=colors.darken(tone, 0.3),
                              radius=self.z(14), lift=self.z(8), shadow=0.35)
            if quad is not None:
                with sets.on_quad(cv, quad, w, h):
                    for r in range(9):
                        cv.fill(round_rect(w * 0.08, h * (0.08 + r * 0.1), w * (0.84 if r % 3 else 0.55), h * 0.022, h * 0.011), c["paper"], 0.10)

    def _outline(self, w: float, h: float) -> Path:
        if self.kinds == "card":
            return round_rect(0, 0, w, h, self.z(24))
        teeth, deep = 18, self.z(15)                             # paper torn along a saw
        pts = [(0.0, 0.0), (w, 0.0)]
        for k in range(teeth, -1, -1):
            pts += [(w * k / teeth, h)]
            if k:
                pts += [(w * (k - 0.5) / teeth, h - deep)]
        return poly(pts)

    def _one(self, cv: Canvas, i: int, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        since = t - self.at[i]
        if since < -FALL:
            return
        x, y, lean = self.rest[i]
        col = self.tones[i % len(self.tones)]
        live = 1.0 if sets.alive(st) else 0.0
        side = -1 if i % 2 else 1
        air = 1 - motion.progress(since, -FALL, FALL)            # 1: just let go … 0: on the pile
        drop = air ** 1.35
        thud = motion.shake(since, 1.0) if since >= 0 else 0.0
        later = sum(motion.shake(t - at, 1.0) for at in self.at[i + 1:] if t >= at)     # what falls on it shakes it
        if self.under_words is None:
            px, high = x + side * drop * self.w * 0.35, (y + self.h) * 1.02
        else:                                                    # thrown in from a side, under the title: it never passes behind it
            px, high = x + side * drop * (st.W * 0.5 + self.w * 0.85), max(y - self.h * 0.5 - self.under_words, 0.0) * 0.55
        py = y - drop * high + z(8) * math.sin(min(max(since, 0.0), 0.25) / 0.25 * math.pi) + z(4) * later
        yaw = side * (165 if self.under_words is None else 40) * air ** 1.5 + live * 1.1 * sets.sway(t, i * 0.2) * (1 - air)
        pitch = 9 + (55 if self.under_words is None else 25) * math.sin(math.pi * air) * 0.6 + live * 0.9 * sets.sway(t, i * 0.13 + 0.3) * (1 - air)
        roll = lean + side * (34 if self.under_words is None else 12) * drop + side * 1.6 * thud * math.sin(since * 40) + 0.8 * later * side
        scale = 1 + (0.38 if self.under_words is None else 0.12) * drop + 0.03 * thud
        w, h = self.w, self.h
        paper = colors.mix(c["paper"], col, 0.06)
        last = i == len(self.items) - 1
        # the paper is a plate with no thickness to speak of; a card is thick
        quad = sets.plate(cv, st, px, py, w, h, yaw=yaw, pitch=pitch, roll=roll, thick=z(26 if self.kinds == "card" else 9), color=paper,
                          side=colors.darken(col, 0.2) if self.kinds == "card" else colors.mix(paper, c["ink"], 0.35),
                          radius=z(24) if self.kinds == "card" else 0.0, lift=z(10) + z(200) * drop, scale=scale, shadow=0.45 * (1 - 0.5 * drop))
        if quad is None:
            return
        name, value = self.items[i]
        with sets.on_quad(cv, quad, w, h):
            page = self._outline(w, h)
            with saved(cv):
                cv.clip(page)
                band = self.band_h * 1.06
                cv.fill_linear(rect(0, 0, w, band), (0, 0), (w, 0), [(0, colors.mix(paper, col, 0.62), 1), (1, colors.mix(paper, col, 0.24), 1)])
                cv.fill(rect(0, band, w, z(5)), col)
                self._body(cv, i, w, h, band, col, last)
                sets.gloss(cv, st, page, w, h, ((t / sets.LAP + i * 0.27) % 1.0) * 3 - 0.6 if live else 9.0, 0.18)
            mid = self.band_h * 0.53
            ix = self.pad + self.icon / 2
            if self.icons[i]:
                cv.fill(circle(ix, mid, self.icon * 0.5), c["paper"], 0.85)
                draw_icon(cv, st, self.icons[i], ix, mid, self.icon * 0.78, icon_ink(st, self.icons[i], None)[0], t, max(thud, 0.0))
            else:
                cv.fill(circle(ix, mid, self.icon * 0.42), colors.darken(col, 0.15))
                with figures(cv):
                    kit.text(cv, st, str(i + 1), ix, mid + self.icon * 0.17, "number", self.icon * 0.48, sets.on(st, colors.darken(col, 0.15)), "center")
            rows, size = self.names[i]
            sets.write_rows(cv, st, rows, self.name_x, mid, size, c["ink"], "left")
            if value:
                kit.text(cv, st, value, w - self.pad, mid + self.value_size * 0.36, "number", self.value_size, c["ink"], "right")
        if 0 <= since < 0.4:                                     # dust where it lands
            p = motion.ease_out(motion.progress(since, 0.0, 0.4))
            for k in range(8):
                away = (k % 4 + 1) / 4
                sx = -1 if k < 4 else 1
                cv.fill(circle(x + sx * (w / 2 + z(20) + z(70) * p * away), y + h * (0.1 + 0.35 * motion.noise(k + i)) - z(30) * p * away, z(13) * (1 - p) + 1),
                        colors.mix(c["paper"], col, 0.3), 0.7 * (1 - p))

    def _body(self, cv: Canvas, i: int, w: float, h: float, top: float, col: str, last: bool) -> None:
        """What is printed under the name: faint lines and a bar code (only seen whole on the last one)."""
        c = self.st.theme["colors"]
        room = h - top
        if room < self.z(40):
            return
        line = colors.mix(c["paper"], c["ink"], 0.22)
        if self.kinds == "card":
            for k in range(3):
                cv.fill(round_rect(self.pad, top + room * (0.24 + 0.22 * k), w * (0.62 - 0.13 * k), room * 0.09, room * 0.045), line, 0.7)
            cv.fill(circle(w - self.pad - room * 0.3, top + room * 0.5, room * 0.24), colors.mix(c["paper"], col, 0.55))
            cv.stroke(poly([(w - self.pad - room * 0.41, top + room * 0.5), (w - self.pad - room * 0.33, top + room * 0.59),
                            (w - self.pad - room * 0.19, top + room * 0.40)], closed=False), c["ink"], room * 0.05, 0.7)
            return
        n = 3
        for k in range(n):
            y = top + room * (0.20 + 0.20 * k)
            cv.fill(round_rect(self.pad, y, w * (0.34 - 0.07 * (k % 2)), room * 0.07, room * 0.03), line, 0.8)
            cv.fill(round_rect(w * 0.47, y, w * 0.10, room * 0.07, room * 0.03), line, 0.8)
        x, right = w * 0.64, w - self.pad                        # the bar code
        k = 0
        while x < right:
            bar = self.w * (0.004 + 0.009 * motion.noise(k * 1.9 + i))
            cv.fill(rect(x, top + room * 0.18, min(bar, right - x), room * 0.54), c["ink"], 0.85)
            x += bar + self.w * (0.005 + 0.006 * motion.noise(k * 2.7 + i + 5))
            k += 1

    def _total(self, cv: Canvas, t: float) -> None:
        if wordless(cv):
            return
        st, z = self.st, self.z
        x, y, w, h = self.total_box
        landed = sum(1 for at in self.at if t >= at)
        text = self._running(landed) if self.sum else self.total
        q = motion.action(motion.progress(t, -0.3, 0.6), 0.0, 0.0, 1.4)
        beat = max((motion.shake(t - at, 1.0) for at in self.at if t >= at), default=0.0)
        done = motion.progress(t, self.at[-1], 0.35)
        live = 1.0 if sets.alive(st) else 0.0
        quad = sets.plate(cv, st, x + w / 2, y + h / 2, w, h, yaw=(1 - q) * -50 + live * 2.5 * sets.sway(t, 0.5), pitch=6 + live * 1.5 * sets.sway(t, 0.2), thick=z(36),
                          color=self.color, side=colors.darken(self.color, 0.38), radius=z(30), lift=z(24), scale=max(q, 0.05) * (1 + 0.035 * beat + 0.02 * done))
        if quad is None:
            return
        face = sets.on(st, self.color)
        with sets.on_quad(cv, quad, w, h):
            size = kit.fit_size(st, self.total, "number", h * 0.80, w * 0.60)
            label = kit.fit_size(st, self.word, "label", h * 0.36, w * 0.92 - st.measure(self.total, "number", size) - z(30))
            kit.text(cv, st, self.word, w * 0.045, h / 2 + label * 0.35, "label", label, face)
            if self.sum or done > 0:
                grow = 1.0 if self.sum else motion.stamp_scale(done, 1.8)
                with kit.tilted(cv, 0.0, w * 0.955 - st.measure(self.total, "number", size) / 2, h / 2, grow):
                    kit.text(cv, st, text, w * 0.955, h / 2 + size * 0.36, "number", size, face, "right")
            else:                                                # not said yet
                kit.text(cv, st, "?", w * 0.955, h / 2 + size * 0.36, "number", size, face, "right")
            run = motion.progress(t, self.at[-1] + 0.1, 0.7)
            sets.gloss(cv, st, round_rect(0, 0, w, h, z(30)), w, h, run if 0 < run < 1 else ((t / sets.LAP) % 1.0) * 3 - 0.6 if live else 9.0, 0.3)
        if done > 0 and st.vertical:
            kit.sparkles(cv, st, (x, y, w, h), t, seed=5, appear=done)

    def shines(self) -> float:
        return self.at[-1]

    def sounds(self):
        return [("whoosh", 0.0), *(("pop", round(t, 3)) for t in self.at)]

    def lines(self):
        value = [x for pair in self.items for x in pair if x]
        return [x for x in (self.kicker, " ".join(self.rows), *value, *((self.word, self.total) if self.total else ()), self.source) if x]


__all__ = ["Pile"]
