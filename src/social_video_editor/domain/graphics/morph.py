"""`morph`: a thing on a lit pedestal turns into another one when it is said, its pieces travelling and changing shape and
color (a scene of renderer/, drawn in Chrome: films.py). Where there is no Chrome it spins like a coin and comes round as
the next one, at the same seconds."""
from __future__ import annotations

import math

from ..models import PlanError
from . import colors, kit, motion, outlines, sets
from .canvas import Canvas, saved
from .films import Film
from .icons import draw_icon, icon_ink
from .links import wordless
from .paths import circle, oval, poly, round_rect
from .scene import template
from .theme import ink

MOST = 4
LONG = 0.85                   # seconds a change takes
BEFORE = 0.3                  # …and how long before the thing is said it starts
REST = 0.25                   # between two changes, at least
WAIT = 0.3                    # share of the change the last piece waits before it moves
BLEND = 0.08                  # seconds in which the drawing and the picture of its pieces take each other's place
AROUND = 1.5                  # the picture is this many times the drawing: what sticks out of its box fits


def _lit(color: str) -> str:
    """An ink with light on it, where a piece takes the next one: two inks far apart mix into browns and grays, two pale ones
    do not. A dark one stays as it is (lighter, it is a gray)."""
    return colors.lighten(color, 0.55) if colors.to_oklab(color)[0] > 0.5 else color


@template("morph")
class Morph(sets.Placed):
    """items ("Thing; Thing", 2 to 4: each one becomes the next) · icons (one per item; default by its words) · times (second
    each one is said; the first is there from the start) · title · kicker · source · color"""

    default_dur = 5.0
    beat_share = 0.7
    kind = "rays"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, _ = ink(st.theme, sp.get("color"))
        self.items = sets.some(sp, "items", "morph", MOST, 2)
        self.icons = sets.icons_for(sp, self.items, "morph")
        missing = [item for item, icon in zip(self.items, self.icons) if icon is None]
        if missing:
            raise PlanError(f"Graphic 'morph': there is no illustration for '{missing[0]}': name one in 'icons' (one per item)")
        n = len(self.items)
        at = sets.times(sp, n, self.dur, "morph", first=0.0, step=max(1.1, min(1.7, (self.dur - 1.4) / max(n - 1, 1))), rest=1.0)
        self._when(at)
        self.settle = min(self.start[-1] + self.long + 0.45, self.dur)
        self.tones = sets.palette(st, sp.get("color") and self.color)
        self._place()
        self._film()
        self.block = (0.0, 0.0)

    def _when(self, at: list[float]) -> None:
        """The second each change starts (start[0]: the first thing, there before the graphic)."""
        n = len(self.items) - 1
        near = min((b - a for a, b in zip(at[1:], at[2:])), default=self.dur)      # (things said in a row change faster, so none is late or early)
        self.long = min(LONG, max(min((self.dur - 0.5) / n, near) - REST, 0.3))
        last = self.dur - 0.35 - self.long
        starts = [max(t - BEFORE, 0.35) for t in at[1:]]
        for i in range(1, n):
            starts[i] = max(starts[i], starts[i - 1] + self.long + REST)
        for i in range(n - 1, -1, -1):                       # (all of them fit in the graphic)
            starts[i] = max(min(starts[i], last - (n - 1 - i) * (self.long + REST)), 0.0)
        self.start = [-9.0, *starts]

    # ── what is where ────────────────────────────────────────────────────────
    def _place(self) -> None:
        st, z, n = self.st, self.z, len(self.items)
        self.wide = st.W >= 1.3 * st.H
        beside = self.wide and bool(self.spec.get("title") or self.spec.get("kicker"))
        disc = z(150 if self.wide else 172)
        x0, y0, x1, y1 = sets.lay_words(self, z(118), column=0.36 if beside else 0.0, max_rows=2 if st.vertical else 1, under=disc * 1.5 if beside else 0.0)
        x1 = min(x1, st.safe[2])
        step = disc * 1.62
        if beside:                                           # the chain under the title
            disc = min(disc, (st.safe_w * 0.33) / (1 + 1.62 * (n - 1)))
            up = max(min(disc * 0.62, self.kicker_y - z(22) - y0), 0.0)             # (the two of them in the middle of the column)
            self.kicker_y, self.title_y = self.kicker_y - up, self.title_y - up
            top = self.title_y + (len(self.rows) - 1) * self.size * 1.08 + self.size * 0.55 if self.rows else self.kicker_y + z(60)
            low = min(y1, self.source_y - z(64)) if self.source else y1
            self.disc = min(disc, max((low - top) / 1.12, disc * 0.45))
            down = max(min(top + self.disc * 0.75, low - self.disc * 0.57), top + self.disc * 0.5)
            step = self.disc * 1.62
            self.chain = [(st.safe[0] + self.disc / 2 + i * step, down) for i in range(n)]
        elif self.wide:                                      # a column at the left
            self.disc = min(disc, (y1 - y0) / (1.5 * n))
            step = self.disc * 1.5
            self.chain = [(x0 + self.disc / 2, (y0 + y1) / 2 + (i - (n - 1) / 2) * step) for i in range(n)]
            x0 += self.disc * 1.4
        else:
            self.disc = min(disc, st.safe_w / (1.62 * n), (y1 - y0) * 0.2)
            step = self.disc * 1.62
            y1 -= self.disc * 1.14
            self.chain = [((x0 + x1) / 2 + (i - (n - 1) / 2) * step, y1 + self.disc * 0.52) for i in range(n)]
        w, h = x1 - x0, y1 - y0
        letters = min(z(96 if st.vertical else 84), h * 0.15)
        names = [sets.name_rows(st, item, letters, w * 0.82, letters * 1.35) for item in self.items]
        self.plate_h = letters * 1.5
        self.names = names
        self.plate_w = min(max(max(st.measure(r, "label", s) for r in rows) for rows, s in names) + letters * 1.1, w)
        self.cx = (x0 + x1) / 2
        self.plate_y = y1 - self.plate_h / 2 - z(8)
        self.art = min(w * (0.80 if st.vertical else 0.66), (h - self.plate_h) * 0.84)
        self.rx = min(self.art * 0.62, w * 0.47)             # the pedestal
        self.ry = self.rx * 0.20
        self.high = self.art * 0.10
        foot = self.plate_y - self.plate_h / 2 - z(4)
        spare = max((foot - self.ry * 0.9 - self.high) - y0 - self.art * 1.02, 0.0)
        self.top = foot - self.ry * 0.9 - self.high - spare * 0.25     # the middle of its upper face
        self.cy = self.top - self.art * 0.50

    def ground(self):
        return self.cx, self.top - self.ry * 0.2

    def focus(self):
        return self.cx, self.cy

    # ── the change ───────────────────────────────────────────────────────────
    def _film(self) -> None:
        """The picture of each change, piece by piece."""
        self.films: list[Film] = []
        if not self.st.films:
            return
        side = min(int(round(self.art * AROUND)), 4096)
        k = self.art / 100
        # only what each change says matters, not when: the same change is the same film
        for a, b in zip(self.icons, self.icons[1:]):
            before, after = (outlines.parts(self.st, name, self.art, icon_ink(self.st, name, None)[0], active=0.0) for name in (a, b))
            moves = [self._travel(was, now, k) for was, now in outlines.pairs(before, after)]
            self.films.append(Film("morph", side, side, self.long, {"moves": moves}))
        self.film = self.films[0]

    def _travel(self, was: outlines.Part | None, now: outlines.Part | None, k: float) -> dict:
        a, b = was or now, now or was
        x, y = a.middle
        turn = (math.atan2(y, x) / (2 * math.pi)) % 1.0      # the pieces leave one after another, around the thing
        return {"from": outlines.svg(was.path, k) if was else None, "to": outlines.svg(now.path, k) if now else None,
                "middle": [round(v * k, 2) for v in a.middle], "color": [a.color, b.color], "lit": [_lit(c) if a.color != b.color else c for c in (a.color, b.color)],
                "width": [round(a.width * k, 3), round(b.width * k, 3)], "alpha": [round(a.alpha, 3), round(b.alpha, 3)],
                "at": round(self.long * WAIT * turn, 3), "long": round(self.long * (1 - WAIT) - 0.04, 3)}

    def _now(self, t: float) -> tuple[int, float]:
        """(what is there, how much of the change to it is done)."""
        i = max(k for k in range(len(self.items)) if t >= self.start[k])
        return i, motion.progress(t, self.start[i], self.long)

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        i, p = self._now(t)
        tone = self._tone(i, p)
        self._behind(cv, t, tone, p)
        self._pedestal(cv, t, tone)
        self._thing(cv, t, i, p, tone)
        self._scan(cv, t, tone)
        self._chain(cv, t, i, p)
        self._name(cv, t, i, p)
        sets.draw_words(cv, self, t)

    def _tone(self, i: int, p: float) -> str:
        now = self.tones[i % len(self.tones)]
        return now if i == 0 or p >= 1 else colors.turn(self.tones[(i - 1) % len(self.tones)], now, motion.ease_in_out(p))

    def _hit(self, t: float) -> float:
        """What is left of the last arrival (0-1)."""
        return max((motion.shake(t - at, 1.0) for at in (0.12, *(s + self.long * 0.94 for s in self.start[1:])) if t >= at), default=0.0)

    def _behind(self, cv: Canvas, t: float, tone: str, p: float) -> None:
        """Rings and dashes that turn behind the thing, faster while it changes."""
        st, live = self.st, sets.alive(self.st)
        kit.glow(cv, st, self.cx, self.cy, self.art * 0.62, tone, t)
        turn = 360 / 24 * 2 * (t / sets.LAP) if live else 0.0
        for k, (r, n, w) in enumerate(((0.60, 24, 9), (0.69, 36, 5))):
            for j in range(0, n, 2):
                a = 2 * math.pi * j / n + math.radians(turn * (1 if k == 0 else -2 / 3))
                arc = [(self.cx + self.art * r * math.cos(a + s * math.pi / n), self.cy + self.art * r * math.sin(a + s * math.pi / n)) for s in (0, 0.5, 1)]
                cv.stroke(poly(arc, closed=False), tone, st.px(w), 0.65 - 0.25 * k)
        for k in range(3):                                   # rings that go out when a new one arrives
            for at in (0.12, *(s + self.long * 0.94 for s in self.start[1:])):
                q = (t - at - 0.07 * k) / 0.6
                if 0 < q < 1:
                    cv.stroke(circle(self.cx, self.cy, self.art * (0.40 + 0.5 * motion.ease_out(q))), tone, st.px(18) * (1 - q) + 1, 0.8 * (1 - q))

    def _pedestal(self, cv: Canvas, t: float, tone: str) -> None:
        st, c, x, y, rx, ry, h = self.st, self.st.theme["colors"], self.cx, self.top, self.rx, self.ry, self.high
        hit = self._hit(t)
        line = st.px(float(st.theme["stroke"]["outline"]))
        cv.fill(oval(x, y + h * 1.65, rx * 1.16, ry * 1.2), c["shadow"], 0.45)
        for k, (wide, up, low) in enumerate(((1.10, 0.72, 1.45), (1.0, 0.0, 0.85))):        # two steps
            a, b = y + h * up, y + h * low
            side = [(x + rx * wide * math.cos(math.pi * j / 24), b + ry * wide * math.sin(math.pi * j / 24)) for j in range(25)]
            body = poly([(x + rx * wide, a), *side, (x - rx * wide, a)])
            top = oval(x, a, rx * wide, ry * wide)
            if line:
                cv.stroke(body, c["ink"], line)
                cv.stroke(top, c["ink"], line)
            deep = colors.mix(tone, c["bg"], 0.35 + 0.2 * (k == 0))
            cv.fill_linear(body, (x - rx * wide, 0), (x + rx * wide, 0), [(0, colors.lighten(deep, 0.12), 1), (0.38, deep, 1), (1, colors.darken(deep, 0.45), 1)])
            cv.fill(top, colors.mix(deep, c["paper"], 0.16))
        cv.fill(oval(x, y, rx * 0.86, ry * 0.86), colors.mix(tone, c["paper"], 0.35 + 0.4 * hit))
        cv.stroke(oval(x, y, rx * 0.70, ry * 0.70), c["paper"], st.px(5), 0.8)
        lamps = 9
        for j in range(lamps):                               # lights that run along its edge
            a = math.pi * (j + 0.5) / lamps
            lit = not sets.alive(st) or (j - int(t * motion.ON_TWOS_FPS / 2)) % 4 == 0 or hit > 0.3
            cv.fill(circle(x - rx * 1.05 * math.cos(a), y + h * 1.08 + ry * 1.05 * math.sin(a), st.px(9)), c["paper"] if lit else tone, 1.0 if lit else 0.6)

    def _thing(self, cv: Canvas, t: float, i: int, p: float, tone: str) -> None:
        st = self.st
        live = 1.0 if sets.alive(st) else 0.0
        come = motion.action(motion.progress(t, -0.25, 0.55), 0.0, 0.0, 1.5)
        fall = -(1 - come) * self.art * 0.9
        hit = self._hit(t)
        beat = math.sin(math.pi * p) if i and p < 1 else 0.0
        bob = live * self.art * 0.012 * sets.sway(t, 0.1)
        cv.fill(oval(self.cx, self.top, self.art * 0.34 * (1 - 0.35 * beat), self.ry * 0.5), st.theme["colors"]["shadow"], 0.28)
        with saved(cv):
            cv.translate(self.cx, self.cy + fall + bob - self.art * 0.05 * beat)
            cv.rotate(live * 1.6 * sets.sway(t, 0.35) + 7 * math.sin(2 * math.pi * p) * (beat > 0))
            cv.scale(1 + 0.07 * hit - 0.10 * beat, 1 - 0.06 * hit + 0.04 * beat, 0.0, self.art * 0.45)
            if not i or p >= 1:
                self._icon(cv, i, t)
            elif self.films:
                self._pieces(cv, i, t)
            else:
                self._coin(cv, i, p, t)
        if beat > 0:
            self._sparks(cv, i, p, tone)

    def _icon(self, cv: Canvas, i: int, t: float, alpha: float = 1.0) -> None:
        if alpha <= 0:
            return
        if alpha < 1:
            cv.push_alpha(alpha)
        draw_icon(cv, self.st, self.icons[i], 0, 0, self.art, icon_ink(self.st, self.icons[i], None)[0], t)
        if alpha < 1:
            cv.restore()

    def _pieces(self, cv: Canvas, i: int, t: float) -> None:
        since, film = t - self.start[i], self.films[i - 1]
        side = self.art * AROUND
        if since < BLEND:
            self._icon(cv, i - 1, t)
        cv.image(film.at(since), -side / 2, -side / 2, side, side, min((since + 0.02) / BLEND, 1.0))
        self._icon(cv, i, t, motion.progress(since, self.long - BLEND, BLEND))

    def _coin(self, cv: Canvas, i: int, p: float, t: float) -> None:
        turn = math.cos(3 * math.pi * motion.ease_in_out(p))
        with saved(cv):
            cv.scale(max(abs(turn), 0.04), 1.0)
            self._icon(cv, i if p >= 0.5 else i - 1, t)

    def _sparks(self, cv: Canvas, i: int, p: float, tone: str) -> None:
        """Bits that go around the thing while it changes."""
        c = self.st.theme["colors"]
        for k in range(16):
            n = motion.noise(k * 3.1 + i * 7)
            a = 2 * math.pi * (k / 16 + 0.55 * motion.ease_in_out(p) * (1 + 0.5 * n))
            r = self.art * (0.40 + 0.26 * n) * (0.75 + 0.35 * math.sin(math.pi * p))
            x, y = self.cx + r * math.cos(a), self.cy + r * math.sin(a) * 0.9
            s = self.art * (0.012 + 0.022 * motion.noise(k * 1.7 + 2)) * math.sin(math.pi * p) ** 0.5
            col = (tone, c["paper"], self.tones[(i - 1) % len(self.tones)])[k % 3]
            if k % 2:
                cv.fill(circle(x, y, s), col)
            else:
                with kit.tilted(cv, 90 * n + 240 * p, x, y):
                    cv.fill(round_rect(x - s, y - s, 2 * s, 2 * s, s * 0.35), col)

    def _scan(self, cv: Canvas, t: float, tone: str) -> None:
        """A ring of light that goes up and down around the thing (only its near half, over it)."""
        if not sets.alive(self.st):
            return
        way = 0.5 - 0.5 * math.cos(2 * math.pi * t / sets.LAP)
        y = self.top - self.art * 0.92 * way
        near = [(self.cx + self.rx * 0.92 * math.cos(a), y + self.ry * 0.8 * math.sin(a)) for a in (math.pi * j / 24 for j in range(25))]
        cv.stroke(poly(near, closed=False), tone, self.st.px(16), 0.22)
        cv.stroke(poly(near, closed=False), self.st.theme["colors"]["paper"], self.st.px(4), 0.75)

    def _chain(self, cv: Canvas, t: float, i: int, p: float) -> None:
        """All of them in a row, joined: the ones to come are not told before their time."""
        st, c, r = self.st, self.st.theme["colors"], self.disc / 2
        for k, (a, b) in enumerate(zip(self.chain, self.chain[1:])):
            far = math.dist(a, b)
            ux, uy = (b[0] - a[0]) / far, (b[1] - a[1]) / far
            p0, p1 = (a[0] + ux * r * 1.12, a[1] + uy * r * 1.12), (b[0] - ux * r * 1.12, b[1] - uy * r * 1.12)
            cv.stroke(poly([p0, p1], closed=False), colors.mix(c["bg"], c["paper"], 0.45), st.px(10))
            done = 1.0 if k + 1 < i or k + 1 == i and p >= 1 else motion.ease_out(p) if k + 1 == i else 0.0
            if done > 0:
                cv.stroke(poly([p0, (p0[0] + (p1[0] - p0[0]) * done, p0[1] + (p1[1] - p0[1]) * done)], closed=False), self.tones[(k + 1) % len(self.tones)], st.px(14))
        for k, (x, y) in enumerate(self.chain):
            there = motion.action(motion.progress(t, -0.3 + 0.07 * k, 0.5), 0.0, 0.0, 1.5)
            if there <= 0:
                continue
            told = k < i or k == 0 or k == i and p >= 0.6
            on = k == i and p >= 0.6 or k == i - 1 and p < 0.6 or i == 0 == k
            pop = 1 + 0.22 * motion.shake(t - self.start[k] - self.long * 0.6, 1.0) if k and told else 1.0
            size = r * there * pop * (1.08 if on else 0.94)
            tone = self.tones[k % len(self.tones)]
            cv.fill(circle(x, y + r * 0.13, size * 1.04), c["shadow"], 0.4)
            cv.fill(circle(x, y, size * 1.04), c["ink"])
            cv.fill(circle(x, y, size), tone if told else colors.mix(tone, c["bg"], 0.55))
            cv.fill(circle(x, y, size * 0.84), c["paper"] if told else colors.mix(c["bg"], c["paper"], 0.22))
            if told:
                draw_icon(cv, st, self.icons[k], x, y, size * 1.22, icon_ink(st, self.icons[k], None)[0], t, 1.0 if on else 0.0)
            else:
                for j in range(3):                           # three dots that wait
                    up = motion.wave(t, 0.15 * j, 2) if sets.alive(st) else 0.5
                    cv.fill(circle(x + (j - 1) * size * 0.36, y - size * 0.12 * up, size * 0.10), c["paper"], 0.9)

    def _name(self, cv: Canvas, t: float, i: int, p: float) -> None:
        """What it is now, on a plate that turns over with each change. It goes with the words: a plate is nothing without them."""
        if wordless(cv):
            return
        st = self.st
        half = motion.clamp01((p - 0.25) / 0.5) if i else 1.0
        k = i if half >= 0.5 else i - 1
        tilt = 90 * (2 * half if half < 0.5 else 2 * half - 2) if i and p < 1 else 0.0
        come = motion.action(motion.progress(t, -0.2, 0.5), 0.0, 0.0, 1.4)
        tone = self.tones[k % len(self.tones)]
        live = 1.0 if sets.alive(st) else 0.0
        quad = sets.plate(cv, st, self.cx, self.plate_y + (1 - come) * self.z(200), self.plate_w, self.plate_h, pitch=max(min(tilt, 84), -84) + 5 + live * 2 * sets.sway(t, 0.6),
                          yaw=live * 3 * sets.sway(t, 0.2), thick=self.z(26), color=tone, side=colors.darken(tone, 0.45), radius=self.plate_h * 0.24, lift=self.z(16), shadow=0.4)
        if quad is None:
            return
        with sets.on_quad(cv, quad, self.plate_w, self.plate_h):
            page = round_rect(0, 0, self.plate_w, self.plate_h, self.plate_h * 0.24)
            sets.gloss(cv, st, page, self.plate_w, self.plate_h, ((t / sets.LAP) % 1.0) * 3 - 0.6 if live else 9.0, 0.25)
            rows, size = self.names[k]
            sets.write_rows(cv, st, rows, self.plate_w / 2, self.plate_h / 2, size, sets.on(st, tone))

    def shines(self) -> float:
        return self.start[-1] + self.long

    def sounds(self):
        return [("whoosh", 0.0), *(x for s in self.start[1:] for x in (("whoosh", round(s, 3)), ("pop", round(s + self.long * 0.94, 3))))]

    def lines(self):
        return [x for x in (self.kicker, " ".join(self.rows), self.items[-1], self.source) if x]     # (what is read at the end)


__all__ = ["Morph"]
