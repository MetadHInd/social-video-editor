"""`radar`: a hub in the middle of a tilted floor sends waves; the nodes around it stand on pedestals, light up when a wave
reaches them and get a check."""
from __future__ import annotations

import math

from . import colors, kit, motion, sets
from .canvas import Canvas, saved
from .icons import draw_icon, icon_ink
from .links import figures, wordless
from .paths import Path, circle, poly, round_rect
from .scene import template
from .theme import ink

MOST = 8
CROSS = 0.5                   # seconds a wave takes to the furthest node


def _meet(a, b, gap: float) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > -gap and min(a[3], b[3]) - max(a[1], b[1]) > -gap


def _outside(line: list, boxes: list) -> list[list]:
    """The parts of a line that are in none of the boxes."""
    parts: list[list] = [[]]
    for x, y in line:
        if any(a <= x <= d and b <= y <= e for a, b, d, e in boxes):
            parts.append([])
        else:
            parts[-1].append((x, y))
    return [part for part in parts if len(part) > 1]


@template("radar")
class Radar(sets.Placed):
    """hub (what sends the waves) · items ("Node; Node", 1 to 8) · icons (one per item, "-" = none) · hub_icon · times
    (second each node lights up) · title · kicker · source · color"""

    default_dur = 5.0
    beat_share = 0.7
    kind = "rings"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, _ = ink(st.theme, sp.get("color"))
        self.items = sets.some(sp, "items", "radar", MOST)
        n = len(self.items)
        self.icons = sets.icons_for(sp, self.items, "radar")
        self.hub = str(sp.get("hub") or "")
        self.hub_icon = sets.icons_for({"icons": sp.get("hub_icon")}, [self.hub], "radar")[0] or ("router" if not self.hub else None)
        self.at = sets.times(sp, n, self.dur, "radar", first=0.7, step=max(0.35, min(0.7, (self.dur - 1.9) / n)), rest=0.8)
        self.settle = self.at[-1] + 0.6
        self.tones = sets.palette(st, sp.get("color") and self.color)
        self._place()
        self.block = (0.0, 0.0)

    def _place(self) -> None:
        st, z, n = self.st, self.z, len(self.items)
        self.tall = st.W < 1.3 * st.H                            # a square is arranged as a portrait frame: there is no room at the side
        beside = not self.tall and bool(self.spec.get("title") or self.spec.get("kicker"))
        x0, y0, x1, y1 = sets.lay_words(self, z(112 if self.tall else 130), column=0.30 if beside else 0.0, max_rows=2 if st.vertical else 1)
        room = (x0, y0, min(x1, st.safe[2]), y1)
        many = (200, 168, 146) if self.tall else (210, 150, 118)
        k = 1.0
        while True:                                              # as large as they can be with nothing on a name
            self._lay(room, z(many[0 if n <= 4 else 1 if n <= 6 else 2]) * k, z(52 if n <= 4 else 46 if n <= 6 else 42) * max(k, 0.75))
            if k < 0.5 or not self._covered():
                break
            k *= 0.95
        self.checks = [self._check_at(i) for i in range(n)]

    def _lay(self, room: sets.Room, tile: float, letters: float) -> None:
        st, z, n = self.st, self.z, len(self.items)
        x0, y0, x1, y1 = room
        # the floor is an ellipse; a node is a tile that stands on it, with its name under the pedestal
        self.tile = min(tile, (x1 - x0) * 0.27)
        self.name_h = letters * 1.75
        t, nh = self.tile, self.name_h
        w = max(t * 1.05, min(z(190 if self.tall else 210), letters * 4.2))
        self.cx = (x0 + x1) / 2
        self.rx = (x1 - x0) / 2 - w / 2
        top, bottom = y0 + t * 1.02, y1 - nh - t * 0.30              # of the feet of the nodes
        self.cy, self.ry = (top + bottom) / 2, (bottom - top) / 2
        self.flat = self.ry / max(self.rx, 1.0)
        self.sides = self.flat < 0.75
        self.places = [(self.cx + self.rx * x, self.cy + self.ry * y) for x, y in self._around(n)]
        self.hub_size = min(t * 1.35, max(self.ry * 1.05, t))
        if not self.sides and n in (3, 5, 7):                        # the name of the node behind it is over the hub
            self.hub_size = max(min(self.hub_size, (self.ry - t * 0.15 - letters * 1.5) / 1.08), t * 0.7)
        self.name_w = w + z(20)
        fitted = [sets.name_rows(st, item, letters, self.name_w, nh) for item in self.items]
        common = min(s for _, s in fitted) * 1.35
        self.names = [(r, min(s, common)) for r, s in fitted]
        wide = self.rx * 0.95
        if self.sides and n > 4:                                 # between the nodes in front of it
            wide = min(wide, 2 * min(abs(x - self.cx) for x, _ in self.places) - t - letters * 1.3)
        self.hub_name = sets.name_rows(st, self.hub, letters * 1.1, max(wide, t * 1.3), nh) if self.hub else ([], 0.0)

    # ── what is where: boxes x0, y0, x1, y1 ──────────────────────────────────
    def _tile_box(self, i: int) -> tuple[float, float, float, float]:
        (x, y), s = self.places[i], self.tile
        return x - 0.5 * s, y - 1.1 * s, x + 0.5 * s, y + 0.2 * s

    def _name_box(self, i: int) -> tuple[float, float, float, float]:
        rows, size = self.names[i]
        half = max(self.st.measure(r, "label", size) for r in rows) / 2 + size * 0.12
        x = min(max(self.places[i][0], self.st.safe[0] + half), self.st.safe[2] - half)
        cy, high = self._name_y(i), len(rows) * size * 0.56
        return x - half, cy - high, x + half, cy + high

    def _name_y(self, i: int) -> float:
        rows, size = self.names[i]
        return self.places[i][1] + self.tile * 0.49 * max(min(self.flat, 0.55), 0.26) + self.z(6) + len(rows) * size * 0.56

    def _hub_boxes(self) -> list[tuple[float, float, float, float]]:
        s = self.hub_size
        out = [(self.cx - 0.52 * s, self.cy - 1.1 * s, self.cx + 0.52 * s, self.cy + 0.24 * s)]
        rows, size = self.hub_name
        if rows:
            w, h, y = self._hub_plate()
            out.append((self.cx - w / 2, y - h / 2, self.cx + w / 2, y + h / 2))
        return out

    def _hub_plate(self) -> tuple[float, float, float]:
        """(width, height, middle) of the name of the hub."""
        rows, size = self.hub_name
        h = len(rows) * size * 1.12 + size * 0.45
        return (max(self.st.measure(r, "label", size) for r in rows) + size * 0.9, h,
                self.cy + self.hub_size * 0.5 * max(min(self.flat, 0.55), 0.26) + h * 0.42)

    def _covered(self) -> bool:
        """Whether something stands on a name, or two things on the same place."""
        n, hub, gap = len(self.items), self._hub_boxes(), self.z(5)
        tiles, names = [self._tile_box(i) for i in range(n)], [self._name_box(i) for i in range(n)]
        for i in range(n):
            others = [*hub, *(tiles[k] for k in range(n) if k != i), *(names[k] for k in range(n) if k != i)]
            if any(_meet(names[i], x, gap) for x in others) or any(_meet(tiles[i], x, -self.tile * 0.06) for x in [*hub, *tiles[:i]]):
                return True
        return False

    def _check_at(self, i: int) -> tuple[float, float]:
        """Where on its tile the check goes, in tiles from its middle: at an upper corner, outwards; at the other one or
        lower when a name is there."""
        x, y = self.places[i]
        names = [self._name_box(k) for k in range(len(self.items)) if k != i] + self._hub_boxes()[1:]
        first = 1 if x >= self.cx - 1 or not self.tall else -1

        def clear(dx: float, dy: float) -> bool:
            cx, cy, r = x + dx * self.tile * 0.88, y + (dy * 0.88 - 0.64) * self.tile, self.tile * 0.23
            return not any(_meet((cx - r, cy - r, cx + r, cy + r), box, 0.0) for box in names)
        spots = [(first * 0.46, -0.42), (-first * 0.46, -0.42), (first * 0.5, 0.0), (-first * 0.5, 0.0), (first * 0.46, 0.34), (-first * 0.46, 0.34)]
        return next((spot for spot in spots if clear(*spot)), spots[0])

    def _around(self, n: int) -> list[tuple[float, float]]:
        """Where each node is around the hub, -1…1 across and in depth. A deep floor (portrait): they go all around it. A
        shallow one (landscape, square), and what stood behind the hub or before it would be hidden: they go at both sides."""
        if self.sides:
            right, left = (n + 1) // 2, n // 2
            angles = {0: (), 1: (0,), 2: (-61, 28), 3: (-58, 0, 58), 4: (-68, -32, 32, 68)}
            turns = [math.radians(a) for a in angles[left][::-1]], [math.radians(a) for a in angles[right]]
            return [*((-math.cos(a), math.sin(a)) for a in turns[0]), *((math.cos(a), math.sin(a)) for a in turns[1])]
        start = {1: 90.0, 2: 0.0, 3: 90.0, 4: 45.0, 5: 90.0, 6: 90.0, 7: 90.0, 8: 22.5}[n]
        out = []
        for i in range(n):
            a = math.radians(start + 360 * i / n + 180 * (n != 1))
            x, y = math.cos(a), math.sin(a)
            out.append((math.copysign(abs(x) ** 0.75, x) if n >= 5 and abs(x) > 1e-6 else x if n < 5 else 0.0, y))     # clear of the hub's column
        return out

    def ground(self):
        return self.cx, max(self.cy - self.ry - self.tile * 0.35, self.st.H * 0.16)

    # ── the floor and its waves ──────────────────────────────────────────────
    def _ellipse(self, k: float) -> Path:
        """The ring that goes through a node when k = 1 (it is seen tilted)."""
        rx, ry = max(self.rx * k, 1.0), max(self.ry * k, 1.0)
        return poly([(self.cx + rx * math.cos(2 * math.pi * i / 72), self.cy + ry * math.sin(2 * math.pi * i / 72)) for i in range(72)])

    def _far(self, i: int) -> float:
        x, y = self.places[i]
        return math.hypot((x - self.cx) / max(self.rx, 1.0), (y - self.cy) / max(self.ry, 1.0))

    def _floor(self, cv: Canvas, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        live = 1.0 if sets.alive(st) else 0.0
        disc = self._ellipse(1.30)
        cv.fill(disc.moved(0, z(30)), c["shadow"], 0.45)
        cv.fill(disc.moved(0, z(18)), colors.mix(c["bg"], c["ghost_a"], 0.62))
        if sets.lit(st):
            near, mid, far = (colors.mix(c["bg"], c["ghost_a"], k) for k in (0.62, 0.40, 0.26))
            cv.fill_radial(disc, (self.cx, self.cy), self.rx * 1.3, [(0, near, 1), (0.6, mid, 1), (1, far, 1)])
        else:
            cv.fill(disc, colors.mix(c["bg"], c["ghost_a"], 0.40))
        with saved(cv):
            cv.clip(disc)
            a = 2 * math.pi * (t / sets.LAP / 2 if live else 0.1)     # the beam that sweeps: two of them, so a loop closes
            for half in (0.0, math.pi):
                for k in range(7):
                    w0, w1 = a + half - 0.13 * k, a + half - 0.13 * (k + 1)
                    far = 1.4
                    cv.fill(poly([(self.cx, self.cy), *((self.cx + self.rx * far * math.cos(w), self.cy + self.ry * far * math.sin(w)) for w in (w0, w1))]),
                            self.color, 0.30 * (1 - k / 7))
        line = colors.mix(c["bg"], c["ghost_a"], 0.95)
        for k in (0.34, 0.67, 1.0):
            cv.stroke(self._ellipse(k), line, st.px(4), 0.75)
        cv.stroke(disc, self.color, st.px(7), 0.9)
        for i, (x, y) in enumerate(self.places):                 # a path to each node; it stays lit
            col = self.tones[i % len(self.tones)]
            p = motion.ease_out(motion.progress(t, self.at[i] - CROSS * 0.7, CROSS * 0.7))
            cv.stroke(poly([(self.cx, self.cy), (x, y)], closed=False), line, st.px(9), 0.7)
            if p > 0:
                cv.stroke(poly([(self.cx, self.cy), (self.cx + (x - self.cx) * p, self.cy + (y - self.cy) * p)], closed=False), col, st.px(11))
                if t >= self.at[i] and live:                     # data runs along it
                    for shift in (0.0, 0.5):
                        q = (t / sets.LAP * 2 + shift + i * 0.21) % 1.0
                        cv.fill(circle(self.cx + (x - self.cx) * q, self.cy + (y - self.cy) * q, st.px(11)), c["paper"])
        for k, start in enumerate(self._waves(t)):               # the waves
            q = (t - start) / CROSS
            if not 0 < q < 1.3:
                continue
            aim = k - 2 if 2 <= k < 2 + len(self.places) else None
            # a whole ring only touches what it lights: it is gone before the first node, unless they are all lit
            gone = 1 - motion.progress(q, 0.7, 0.6) if k >= 2 + len(self.places) else 1 - motion.progress(q, self.near * 0.45, self.near * 0.55)
            self._ring(cv, self._ellipse(q), q, gone)
            if aim is not None:                                  # and the part that goes to its node arrives
                x, y = self.places[aim]
                a = math.atan2((y - self.cy) / max(self.ry, 1.0), (x - self.cx) / max(self.rx, 1.0))
                for wide, alpha in ((0.42, 0.55), (0.24, 1.0)):
                    arc = [(self.cx + self.rx * q * math.cos(a + wide * j / 8), self.cy + self.ry * q * math.sin(a + wide * j / 8)) for j in range(-8, 9)]
                    self._ring(cv, poly(arc, closed=False), q, alpha * motion.progress(q, self.near * 0.3, 0.3) * (1 - motion.progress(q, self._far(aim), 0.25)))

    def _ring(self, cv: Canvas, path: Path, q: float, alpha: float) -> None:
        if alpha > 0:
            cv.stroke(path, self.color, self.st.px(26) * (1 - 0.5 * min(q, 1.4)), 0.55 * alpha)
            cv.stroke(path, self.st.theme["colors"]["paper"], self.st.px(7), 0.95 * alpha)

    @property
    def near(self) -> float:
        """How far the nearest edge of a node is, in shares of the ellipse of the nodes."""
        return max(min(self._far(i) for i in range(len(self.places))) - 0.62 * self.tile / max(self.rx, 1.0), 0.3)

    def _waves(self, t: float) -> list[float]:
        """When each wave starts: two to begin with, the one of each node, and then two in each loop."""
        out = [-0.12, 0.08, *(at - CROSS * self._far(i) for i, at in enumerate(self.at))]
        if sets.alive(self.st) and t > self.at[-1]:              # and it goes on, once in each half loop
            half = sets.LAP / 2
            first = math.floor(t / half)
            out += [k * half for k in (first, first - 1) if k * half >= self.at[-1]]
        return out

    # ── what stands on it ────────────────────────────────────────────────────
    def draw(self, cv: Canvas, t: float) -> None:
        self._floor(cv, t)
        standing = [(y, i) for i, (_, y) in enumerate(self.places)] + [(self.cy, -1)]
        for _, i in sorted(standing):                            # the ones behind first
            if i < 0:
                self._hub(cv, t)
            else:
                self._node(cv, i, t)
        for i in range(len(self.items)):                         # the names, over everything
            rows, size = self.names[i]
            x0, _, x1, _ = self._name_box(i)
            self._name(cv, rows, (x0 + x1) / 2, self._name_y(i), size)
        sets.draw_words(cv, self, t)

    def _pedestal(self, cv: Canvas, x: float, y: float, w: float, h: float, col: str, glow: float) -> None:
        """A short cylinder whose top is `h` over (x, y)."""
        st, c = self.st, self.st.theme["colors"]
        rx, ry = w / 2, w / 2 * max(min(self.flat, 0.55), 0.26)

        def ring(cy: float, k: float = 1.0):
            return [(x + rx * k * math.cos(2 * math.pi * i / 36), cy + ry * k * math.sin(2 * math.pi * i / 36)) for i in range(36)]
        base, top = ring(y), ring(y - h)
        body = poly([(x - rx, y - h), *base[18::-1], (x + rx, y - h)])
        cv.fill(poly(ring(y + st.px(10), 1.12)), c["shadow"], 0.4)
        line = st.px(float(st.theme["stroke"]["outline"]))
        if line:
            for part in (body, poly(top)):
                cv.stroke(part, c["ink"], line)
        cv.fill_linear(body, (x - rx, 0), (x + rx, 0), [(0, colors.lighten(col, 0.10), 1), (0.4, col, 1), (1, colors.darken(col, 0.45), 1)])
        cv.fill(poly(top), colors.lighten(col, 0.22 + 0.2 * glow))
        cv.fill(poly(ring(y - h, 0.74)), colors.mix(colors.lighten(col, 0.3), c["paper"], 0.5 * glow), 0.9)

    def _node(self, cv: Canvas, i: int, t: float) -> None:
        st, c = self.st, self.st.theme["colors"]
        x, y = self.places[i]
        since = t - self.at[i]
        lit = motion.ease_out(motion.progress(since, 0.0, 0.25))
        q = motion.action(motion.progress(t, -0.4 + 0.06 * i, 0.6), 0.0, 0.0, 1.5)
        if q <= 0:
            return
        live = 1.0 if sets.alive(st) else 0.0
        col = self.tones[i % len(self.tones)]
        off = colors.mix(col, c["bg"], 0.45)
        now = colors.mix(off, col, lit)
        s = self.tile
        high = s * 0.20
        self._pedestal(cv, x, y, s * 0.98, high * q, now, lit)
        jump = math.sin(math.pi * motion.progress(since, 0.0, 0.32)) * s * 0.16
        bob = live * s * 0.02 * sets.sway(t, i * 0.27)
        cy = y - high * q - s * 0.44 - jump + bob
        size = s * 0.84 * (0.5 + 0.5 * q) * (1 + 0.08 * lit)
        quad = sets.plate(cv, st, x, cy, size, size, yaw=live * 9 * sets.sway(t, i * 0.23) + (1 - q) * 70,
                          pitch=5 + live * 3 * sets.sway(t, i * 0.23 + 0.25), thick=s * 0.17, color=colors.mix(colors.mix(c["bg"], c["paper"], 0.62), c["paper"], lit),
                          side=colors.darken(now, 0.2), radius=s * 0.19, shadow=0.0)
        if quad is not None:
            with sets.on_quad(cv, quad, 100, 100):
                cv.stroke(round_rect(5, 5, 90, 90, 18), now, 6)
                if self.icons[i]:
                    draw_icon(cv, st, self.icons[i], 50, 50, 72, icon_ink(st, self.icons[i], None)[0], t, lit)
                else:
                    with figures(cv):
                        kit.text(cv, st, self.items[i][:1].upper(), 50, 73, "number", 64, colors.darken(col, 0.2), "center")
                if lit < 1:
                    cv.fill(round_rect(0, 0, 100, 100, 22), c["bg"], 0.38 * (1 - lit))
                sets.gloss(cv, st, round_rect(0, 0, 100, 100, 22), 100, 100, motion.progress(since, 0.05, 0.5) if 0 < since < 0.55 else 9.0, 0.5)
        if 0 <= since < 0.5:                                     # the wave hits it
            p = motion.ease_out(since / 0.5)
            cv.stroke(circle(x, cy, s * (0.5 + 0.5 * p)), col, st.px(14) * (1 - p) + 1, 1 - p)
        k = motion.action(motion.progress(since, 0.1, 0.35), 0.0, 0.0, 2.2)
        if k > 0:
            sets.tick(cv, st, x + self.checks[i][0] * size, cy + self.checks[i][1] * size, s * 0.19 * k)

    def _name(self, cv: Canvas, rows: list[str], x: float, cy: float, size: float) -> None:
        """Letters on the floor, with an edge so that they are read on anything."""
        st, c = self.st, self.st.theme["colors"]
        lh = size * 1.12
        for k, row in enumerate(rows):
            w = st.measure(row, "label", size)
            path = cv.text_path(row, x - w / 2, cy - (len(rows) - 1) * lh / 2 + k * lh + sets.centered(size), "label", size)
            cv.stroke(path, c["ink"], size * 0.24)
            cv.fill(path, c["paper"])

    def _hub(self, cv: Canvas, t: float) -> None:
        st, z, c = self.st, self.z, self.st.theme["colors"]
        s = self.hub_size
        q = motion.action(motion.progress(t, -0.5, 0.6), 0.0, 0.0, 1.4)
        live = 1.0 if sets.alive(st) else 0.0
        beat = max((motion.shake(t - w, 1.0) for w in self._waves(t) if w <= t), default=0.0)
        self._pedestal(cv, self.cx, self.cy, s * 1.05, s * 0.16 * q, self.color, beat)
        cy = self.cy - s * 0.16 - s * 0.46 + live * s * 0.015 * sets.sway(t, 0.1)
        size = s * 0.92 * max(q, 0.05) * (1 + 0.07 * beat)
        away = [(a - z(16), b - z(16), d + z(16), e + z(16)) for a, b, d, e in (self._name_box(i) for i in range(len(self.items)))]
        for k in range(3):                                       # arcs in the air on both sides, cut where a name is
            p = ((t / sets.LAP * 2 if live else 0.4) + k / 3) % 1.0
            r = size * (0.62 + 0.42 * p)
            for side in (0.0, math.pi):
                arc = [(self.cx + r * math.cos(side + a), cy + r * math.sin(side + a)) for a in (-0.5 + 0.05 * j for j in range(21))]
                for part in _outside(arc, away):
                    cv.stroke(poly(part, closed=False), self.color, st.px(9), (1 - p) * 0.9)
        quad = sets.plate(cv, st, self.cx, cy, size, size, yaw=live * 8 * sets.sway(t, 0.6) + (1 - q) * -60, pitch=5, thick=s * 0.2, color=c["paper"],
                          side=colors.darken(self.color, 0.25), radius=s * 0.24, shadow=0.0)
        if quad is not None:
            with sets.on_quad(cv, quad, 100, 100):
                cv.stroke(round_rect(4.5, 4.5, 91, 91, 21), self.color, 7)
                if self.hub_icon:
                    draw_icon(cv, st, self.hub_icon, 50, 50, 76, icon_ink(st, self.hub_icon, None)[0], t, 1.0)
                else:
                    with figures(cv):
                        kit.text(cv, st, self.hub[:1].upper(), 50, 75, "number", 70, colors.darken(self.color, 0.3), "center")
        rows, name = self.hub_name
        if rows and not wordless(cv):
            w, h, y = self._hub_plate()
            plate = sets.plate(cv, st, self.cx, y, w, h, pitch=6, thick=z(14), color=self.color, radius=name * 0.3, shadow=0.35, lift=0.0)
            if plate is not None:
                with sets.on_quad(cv, plate, w, h):
                    sets.write_rows(cv, st, rows, w / 2, h / 2, name, sets.on(st, self.color))

    def shines(self) -> float:
        return self.at[0]

    def sounds(self):
        return [("whoosh", 0.0), *(("pop", round(t, 3)) for t in self.at)]

    def lines(self):
        return [x for x in (self.kicker, " ".join(self.rows), self.hub, *self.items, self.source) if x]


__all__ = ["Radar"]
