"""The title with volume: thick words that stand on a stage, and what they talk about in full action."""

from __future__ import annotations

import math

from . import kit, motion, props, templates
from .canvas import Canvas
from .colors import mix
from .icons import find_icon
from .links import wordless
from .props import Placed, tone
from .spec import required
from .solid_cards import asked_icon


@props.solid("title", flat=templates.Title)
class Title(Placed, templates.Title):
    """A section title or hook phrase as thick words that stand on a stage. Its illustration falls on them (tall
    frame) or beside them (wide frame) and the knock runs from word to word; without one, the marker does it.

    text ("|" forces the line breaks) · kicker · icon (phone, battery…; default: what the text names; none) · color
    """

    kind = "rays"

    def layout(self) -> None:
        st, sp, px = self.st, self.spec, self.st.px
        self.textv = str(required(sp, "text", "title"))
        self.kicker, self.ink_name = str(sp.get("kicker") or ""), sp.get("color")
        self.color, self.ink = props.ink(st.theme, self.ink_name)
        self.icon = asked_icon(sp, "title")
        if self.icon is None:
            self.icon = find_icon(self.textv.replace("|", " ")) or ""
        x0, y0, x1, y1 = st.safe
        wide = st.W > 1.2 * st.H
        self.side = wide and bool(self.icon)                       # its illustration beside the words, not on them
        over = 0.8 * (0.60 * st.safe_w if self.side else st.safe_w)          # the board its kicker hangs on
        self.kicker_rows, self.kicker_size = props.whole(st, self.kicker, "label", px(44), over - px(75))
        self.board = (len(self.kicker_rows) * 1.2 + 0.7) * self.kicker_size
        top = y0 + (self.board + px(34) if self.kicker else 0)
        self.floor = y1 - px(70)
        height = self.floor - top
        self.actor = 0.0
        if self.side:
            self.actor = min(0.36 * st.safe_w, height * 0.92)
        elif self.icon:
            self.actor = min(height * 0.46, px(600), 0.7 * st.safe_w)
        self.ball = 0.0 if self.icon else min(px(250), 0.24 * height)
        left = x0 + (self.actor + px(70) if self.side else 0)
        max_w = x1 - left - px(26)
        room = height - (0 if self.side else (self.actor + px(24)) if self.icon else self.ball + px(20))
        forced = [r.strip() for r in self.textv.split("|") if r.strip()]
        options = [forced] if len(forced) > 1 else [r for n in range(1, 7) if (r := kit.split_lines(st, self.textv, "display", 100, n))]
        best = None
        for rows in options:                                       # the line count that gives the largest letters…
            widths = [st.measure(r, "display", 100) for r in rows]
            size = min(100 * max_w / max(widths), room / (len(rows) * kit.POSTER_LINE), px(300))
            if best is not None and min(widths) < 0.4 * max(widths) and size < 1.5 * best[0]:
                continue                                           # …without leaving a short word alone on a line
            if best is None or size > best[0] * 1.04:
                best = (size, rows)
        if best[0] < px(90) and len(forced) == 1:                  # a whole sentence: as many lines as it takes
            size = px(150)
            while size > best[0]:
                rows = kit.balanced(st, self.textv, "display", size, max_w)
                if len(rows) * size * kit.POSTER_LINE <= room and all(st.measure(r, "display", size) <= max_w for r in rows):
                    best = (size, rows)
                    break
                size *= 0.95
        self.size, self.rows = best
        self.lh = self.size * kit.POSTER_LINE
        self.widest = max(st.measure(r, "display", self.size) for r in self.rows)
        self.height = len(self.rows) * self.lh
        self.depth = min(max(self.size * 0.13, px(9)), px(30))
        self.cx = left + max_w / 2
        spare = max(height - max(self.height, 1.16 * self.actor) if self.side else room - self.height, 0.0)
        self.floor -= spare * (0.5 if self.side else 0.42)         # few words: everything comes to the middle
        self.block = (self.widest, self.height)
        self.top = self.floor - self.height
        self.cy = self.top + self.height / 2
        self.words = []                                            # (word, x, baseline, width)
        space = st.measure(" ", "display", self.size)
        for r, row in enumerate(self.rows):
            x = self.cx - st.measure(row, "display", self.size) / 2
            for word in row.split():
                w = st.measure(word, "display", self.size)
                self.words.append((word, x, self.top + r * self.lh + 0.86 * self.size, w))
                x += w + space
        # where it lands: on the floor beside the words, or on top of them
        if self.side:
            self.stand = (x0 + self.actor / 2 + px(10), self.floor + px(6))
        else:
            self.stand = (self.cx, self.top + 0.13 * self.size)
        self.horizon = self.floor - (0.26 * self.actor if self.side else 0.5 * self.lh)
        self.lamp_x = self.stand[0] if self.side else self.cx
        d = self.dur
        self.lands = min(0.14, 0.07 * d)
        self.run = min(0.62, 0.28 * d)                             # what the knock takes to reach the last word
        far = [math.hypot(x + w / 2 - self.stand[0], b - self.size * 0.35 - self.stand[1]) for _, x, b, w in self.words]
        self.hits = [self.lands + 0.03 + self.run * (k - min(far)) / max(max(far) - min(far), 1) for k in far]
        self.again = self.lands + self.run + min(0.35, 0.14 * d)   # it jumps once more, higher, and turns
        self.air = min(0.62, 0.26 * d)
        self.settle = min(self.again + self.air + 0.45, 0.97 * d)

    def focus(self) -> tuple[float, float]:
        return self.cx, self.cy

    def _hop(self, t: float) -> tuple[float, float, float]:
        """(height, squash, turn) of what jumps: falling at frame 0, a second jump, small ones for as long as it lasts."""
        tall = self.actor or self.ball
        hop = squash = turn = 0.0
        if t < self.lands:
            p = 1 - t / self.lands
            hop, squash, turn = tall * 0.16 * p, -0.10 * p, -7 * p
        up = motion.progress(t, self.again, self.air)
        if 0 < up < 1:
            hop += 4 * up * (1 - up) * tall * (0.20 if self.icon else 1.0)
            turn += 13 * math.sin(2 * math.pi * up)
        for at, force in ((self.lands, 0.26), (self.again + self.air, 0.18)):
            squash += force * props.ring(t, at, 0.5)
        squash += 0.14 * math.sin(math.pi * motion.clamp01((t - self.again + 0.12) / 0.14))          # it takes a run-up
        if t > self.settle:
            hop += tall * (0.045 if self.icon else 0.22) * abs(props.sway(self.st, t))
            turn += 1.6 * props.sway(self.st, t, 0.3)
        return hop, squash, turn

    def draw(self, cv: Canvas, t: float) -> None:
        st, px = self.st, self.st.px
        cv.kept("shade", self._shade)
        x, foot = self.stand
        light = max(props.ring(t, self.lands, 0.8, 0.5), props.ring(t, self.again + self.air, 0.8, 0.5), 0.0)
        props.lit(cv, st, x, foot - 0.5 * (self.actor or self.ball), 1.05 * (self.actor or 2 * self.ball), self.color, 0.30 + 0.35 * light + 0.05 * props.sway(st, t))
        for at in (self.lands, self.again + self.air):
            props.shock(cv, st, x, foot, t - at, (self.actor or 1.6 * self.ball) * 0.8, self.color, flat=0.22)
        for k, at in enumerate((self.lands, self.again + self.air)):
            props.bits(cv, st, x, foot, t - at, 0.85 * max(self.actor, 1.6 * self.ball), [self.color, *props.many(st, self.color)[1:4]], n=16, seed=5 + 31 * k, spread_deg=170, up=0.7)
        if self.side:
            self._actor(cv, t)
        self._words(cv, t)
        if not self.side:
            self._actor(cv, t)
        if self.kicker and not wordless(cv):
            self._sign(cv, t)
        self._thread(cv, t, px(9))

    def _shade(self, cv: Canvas) -> None:
        """What the words and their illustration cover of the light of the floor."""
        props.contact(cv, self.st, self.cx + self.depth, self.floor + self.depth, 0.55 * self.widest, 0.5, 0.07)

    def _actor(self, cv: Canvas, t: float) -> None:
        st, (x, foot) = self.st, self.stand
        hop, squash, turn = self._hop(t)
        if self.icon:
            active = max(props.ring(t, self.lands, 0.9, 1), props.ring(t, self.again, 1.0, 1), 0.0)
            props.standee(cv, st, self.icon, x, foot - self._give(t), self.actor, self.color, t, active=active, squash=min(squash, 0.3), turn=turn, hop=hop,
                          shadow=0.55 if self.side else 0.0)
            return
        r = self.ball / 2                                          # the marker: a ball, or whatever a pack draws
        with kit.saved(cv):
            cv.translate(x, foot - hop - r - self._give(t))
            cv.scale(1 + 0.4 * squash, 1 - 0.8 * squash)
            if props.own_marker():
                kit.draw_element("marker", cv, st, 0, 0, t, color=self.color, scale=self.ball / st.px(46))
            else:
                props.ball(cv, st, 0, 0, r, self.color, 9 * props.sway(st, t) + turn * 3)

    def _give(self, t: float) -> float:
        """The first row gives way under what falls on it."""
        return 0.0 if self.side else -0.10 * self.size * props.ring(t, self.lands + 0.03, 0.55)

    def _words(self, cv: Canvas, t: float) -> None:
        st, p = self.st, tone(self.st)
        turn = -1.0
        if props.alive(st) and t > self.settle:                    # later a light goes over them, word by word
            turn = motion.loop(t) * (len(self.words) + 1.5)
        for i, ((word, x, base, w), hit) in enumerate(zip(self.words, self.hits)):
            knock = props.ring(t, hit, 0.55)
            come = motion.ease_out(motion.progress(t, hit - 0.04, 0.16))
            shine = max(1 - (t - hit) / 0.5, 0.0) if t >= hit else 0.0
            after = max(1 - abs(turn - i - 0.5), 0.0) if turn >= 0 else 0.0
            face = mix(p.text, self.color, min(max(shine, 0.75 * after), 1.0) if props.contrast(self.color, p.wall) > 2.2 else 0.0)
            face = face if come >= 1 else mix(mix(p.text, p.wall, 0.16), face, come)            # before: read, in half light
            lean = (-3.5 if i % 2 else 3.0) * (1 - come) + 2.2 * knock * (1 if i % 2 else -1)
            dy = 0.10 * self.size * knock - 0.03 * self.size * after
            with kit.tilted(cv, lean, x + w / 2, base):
                props.letters(cv, st, word, x, base + dy, "display", self.size, face, self.depth, mix(self.color, p.shadow, 0.52), self.ink_name, abs(knock) * 0.5)

    def _sign(self, cv: Canvas, t: float) -> None:
        """The kicker on a board that hangs from the top of the frame and swings with every knock."""
        st, px, c = self.st, self.st.px, self.st.theme["colors"]
        size = self.kicker_size
        w, h = max(st.measure(r, "label", size) for r in self.kicker_rows) + 1.7 * size, self.board
        x, y = self.cx, st.safe[1]
        swing = 3.2 * props.ring(t, 0.0, 1.0, 1.5) + 2.2 * props.ring(t, self.again + self.air, 0.9) + 0.5 * props.sway(st, t, 0.1)
        with kit.tilted(cv, swing, x, -px(60)):
            for k in (-1, 1):
                cord = kit.poly([(x + k * w * 0.36, -px(80)), (x + k * w * 0.36, y + px(12))], closed=False)
                cv.stroke(cord, tone(st).shadow, px(9), 0.5)
                cv.stroke(cord, tone(st).metal, px(5))
            props.slab(cv, st, x - w / 2, y, w, h, px(16), c["paper"], px(14), side=mix(self.color, tone(st).shadow, 0.25), lift=px(14))
            for k, row in enumerate(self.kicker_rows):
                kit.text(cv, st, row, x, y + h / 2 + ((k - (len(self.kicker_rows) - 1) / 2) * 1.2 + 0.35) * size, "label", size, props.on(st, c["paper"]), "center")

    def _thread(self, cv: Canvas, t: float, wave: float) -> None:
        """A line of light drawn on the floor under the words; the marker leads it when something else jumps."""
        st = self.st
        y = self.floor + self.depth + st.px(38)
        drawn = motion.ease_out(motion.progress(t, self.lands + 0.5 * self.run, min(0.5, 0.2 * self.dur)))
        a, b = self.cx - 0.42 * self.widest, self.cx + 0.42 * self.widest
        part = kit.thread(cv, st, kit.squiggle(a, b, y, wave, 4), drawn)
        if drawn > 0 and part and self.icon:
            bob = -abs(props.sway(st, t, 0.0, 2)) * st.px(16) if drawn >= 1 else 0.0
            kit.draw_element("marker", cv, st, part[-1][0], part[-1][1] + bob, t, scale=1.2)

    def sounds(self):
        return [("pop", self.lands), ("whoosh", self.again), ("pop", self.again + self.air)]
