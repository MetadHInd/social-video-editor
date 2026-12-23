"""`list`, `product_card`, `headline` and `title` with volume: somebody or something that acts, in a place, and the
words on thick plates around it. The flat drawings (templates.py) stay for decor.style: flat, and as a base for packs."""
from __future__ import annotations

import math

from ..models import PlanError
from . import kit, motion, props, templates
from .canvas import Canvas
from .colors import mix
from .icons import ICONS, find_icon
from .lands import LEAD, lands
from .links import wordless
from .paths import circle, poly, rect, round_rect
from .props import Heading, Placed, on, slab, tone
from .solid_screens import coin
from .spec import pairs, required, split_list


NO_ICON = ("-", "none", "ninguno", "ninguna", "no")


def asked_icon(spec: dict, template: str) -> str | None:
    """The illustration of the key `icon` ("none" or "-": without one, given back as ""); None when it was not given."""
    given = spec.get("icon")
    if given in (None, ""):
        return None
    if given is False or str(given).strip().lower() in NO_ICON:
        return ""
    name = templates._icon_name(given)
    if not name:
        raise PlanError(f"Graphic '{template}': no illustration called '{given}' ({', '.join(sorted(ICONS))})")
    return name


# ── list ─────────────────────────────────────────────────────────────────────
@props.solid("list", flat=templates.ListScene)
class ListScene(Placed, templates.ListScene):
    """1-6 points and somebody who hands them out: a large illustration throws each one to its place, jumps for the
    good ones and shakes for the bad ones; then they light up in turns.

    items="first; second; third" · title · marks: "n" numbers (default), "+" checks, "-" crosses, or
    one per item ("+,-,+") · icon (who hands them out; default: what the title or the points name) · color
    """

    kind = "stage"                      # under its string of lamps

    def layout(self) -> None:
        st, sp, px = self.st, self.spec, self.st.px
        self.items = split_list(required(sp, "items", "list"))
        n = len(self.items)
        if not 1 <= n <= 6:
            raise PlanError(f"Graphic 'list' takes 1 to 6 items, not {n}")
        marks = split_list(sp.get("marks")) or ["n"]
        self.marks = [marks[i % len(marks)] for i in range(n)]
        self.color, self.ink = props.ink(st.theme, sp.get("color"))
        named = [find_icon(it) for it in self.items]
        icon = asked_icon(sp, "list")
        self.icon = icon if icon is not None else find_icon(str(sp.get("title") or "")) or next((x for x in named if x), None) or (
            "warning" if set(self.marks) == {"-"} else "clipboard")         # (its sheet has checks: not for what is not to be done)
        self.icons = [x if x != self.icon else None for x in named]        # a point that names a thing carries it
        x0, y0, x1, y1 = st.safe
        wide, title = not st.vertical and st.W > 1.2 * st.H, sp.get("title")
        floor = y1 - px(6) if sp.get("caption") else st.H * (0.885 if st.vertical else 0.93)        # nothing is said under it: down to there
        if wide and not self.icon:                                         # the points alone, in the middle
            half = min(0.40 * st.safe_w, px(720))
            self.head = Heading(st, title, px(76), st.center[0], y0, st.safe_w, 1, "center")
            left, top, x1 = st.center[0] - half, self.head.bottom + (px(24) if self.head.rows else px(10)), st.center[0] + half
            col = 0.0
        elif wide:
            col = st.safe_w * 0.37
            self.head = Heading(st, title, px(76), x0, y0 + px(8), col, 3)
            left, top = x0 + col + (px(70) if col else 0), y0 + px(10)
        else:
            self.head = Heading(st, title, px(92), x0, y0, st.safe_w, 2)
            left, top = x0, self.head.bottom + (px(24) if self.head.rows else px(16))
        self.title_rows = self.head.rows
        want = 0.0 if wide or not self.icon else max(px(590 if n <= 2 else 530 if n == 3 else 400 if n == 4 else 280), 0.16 * st.H + px(120))      # for the one who throws them
        room = (floor if want else y1) - top - want
        size = px({1: 78, 2: 68, 3: 60}.get(n, 54) * (0.92 if wide else 1.0))
        while True:
            self.pad = 0.62 * size
            self.badge_r = 0.82 * size
            text_w = [x1 - left - px(20) - 2 * self.badge_r - 1.9 * self.pad - (1.9 * size if ic else 0) for ic in self.icons]
            self.rows = [kit.wrap(st, it, "label", size, w) for it, w in zip(self.items, text_w)]
            self.heights = [max(len(r) * 1.18 * size + 1.5 * self.pad, 2.2 * size) for r in self.rows]
            gap = 0.42 * size
            total = sum(self.heights) + gap * (n - 1)
            fits = total <= room and all(st.measure(r, "label", size) <= w + 1 for rows, w in zip(self.rows, text_w) for r in rows)
            if (fits and max(map(len, self.rows)) <= 2) or size <= px(30):
                break
            size *= 0.95
        self.size, self.lh = size, 1.18 * size
        fits = total <= y1 - top and all(st.measure(r, "label", size) <= w + 1 for rows, w in zip(self.rows, text_w) for r in rows)
        self.block = (st.safe_w if fits else 2 * st.safe_w, min(0.9 * st.safe_h, y1 - y0))
        spare = max((y1 - top - total) if wide else (room - total), 0.0)
        gap += min(spare / max(n, 1) * 0.6, (0.5 if wide or self.icon else 1.2) * size)
        total = sum(self.heights) + gap * (n - 1)
        y = top + (max(y1 - top - total, 0) / 2 if wide else min(max(room - total, 0) / 2, px(40) if self.icon else st.H))
        self.plates = []
        for h, rows in zip(self.heights, self.rows):
            self.plates.append((left + px(4), y, x1 - left - px(24), h))
            y += h + gap
        # who throws them, standing on the floor
        if wide:
            cx = x0 + col / 2 if col else st.center[0]
            self.hero = min(px(520), floor - px(56) - self.head.bottom - px(20), col * 0.92)
        else:
            cx = st.center[0] + px(10)
            self.hero = min(px(680), floor - px(50) - (y - gap) - px(56))
        if not self.icon or self.hero < px(120):
            self.hero = 0.0
        self.stand_h = px(56)
        self.foot = (cx, floor - self.stand_h)
        if self.hero and not wide:                                         # few points: halfway between the title and who throws them
            down = 0.5 * max(self.foot[1] - self.hero - px(56) - (y - gap), 0.0)
            self.plates = [(a, b + down, w, h) for a, b, w, h in self.plates]
        self.horizon = self.foot[1] - 0.34 * max(self.hero, px(220))
        self.lamp_x = cx
        d = self.dur
        inks = [self.color, *(x for x in props.many(st, self.color) if props.contrast(x, st.theme["colors"]["alert"]) > 1.0 and x != self.color)]
        self.tints = [inks[i % len(inks)] if m == "n" else self.color for i, m in enumerate(self.marks)]      # numbers: each in an ink
        self.starts = [s - min(0.10, 0.05 * d) for s in props.spread(n, 0.0, min(0.62 * d, d - 0.9) if d > 1.8 else 0.4 * d, 1.5)]
        self.fly = min(0.42, 0.16 * d)
        told = lands(sp, n, d, "list")
        if told:
            self.fly = LEAD
            self.starts = [at - LEAD for at in told]
        self.settle = self.starts[-1] + self.fly + 0.5

    def focus(self) -> tuple[float, float]:
        if self.hero:
            return self.foot[0], self.foot[1] - self.hero / 2
        x, y, w, h = self.plates[0]
        return x + w / 2, y + h / 2

    def _lands(self, i: int) -> float:
        return self.starts[i] + self.fly

    def draw(self, cv: Canvas, t: float) -> None:
        st = self.st
        self.head.draw(cv, t)
        if not wordless(cv):
            cv.kept("slots", self._slots)
        if self.hero:
            self._thrower(cv, t)
        turn = -1
        if props.alive(st) and t > self.settle:                           # then they light up in turns
            turn = int(motion.loop(t) * max(len(self.items), 2))
        for i in range(len(self.items)):
            self._point(cv, t, i, i == turn)

    def _slots(self, cv: Canvas) -> None:
        """Where each point goes, cut into the wall."""
        st, px, p = self.st, self.st.px, tone(self.st)
        for i, (x, y, w, h) in enumerate(self.plates):
            props.slot(cv, st, x, y, w, h, min(px(22), h * 0.3))
            r = self.badge_r
            cv.stroke(circle(x + r * 0.95 + px(10), y + h / 2, r * 0.8), p.text, px(3), 0.24)

    def _thrower(self, cv: Canvas, t: float) -> None:
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        x, foot = self.foot
        rx = max(self.hero * 0.52, px(150))
        cv.kept("stand", lambda k: props.pedestal(k, st, x, foot, rx, self.stand_h, self.color))
        hop = squash = turn = 0.0
        light, color = 0.45 + 0.1 * props.sway(st, t), self.color
        for i, mark in enumerate(self.marks):
            since = t - self.starts[i]
            if -0.12 <= since < 0.75:
                squash += 0.14 * math.sin(math.pi * motion.clamp01((since + 0.12) / 0.16)) + 0.10 * props.ring(since, 0.42, 0.33)
                up = math.sin(math.pi * motion.clamp01((since - 0.02) / 0.40))
                hop += up * self.hero * (0.05 if mark == "-" else 0.17)
                if mark == "-":
                    turn += 9 * props.ring(since, 0.04, 0.6, 3)
                    color = c["alert"]
                light = max(light, 1 - since)
        if t > self.settle:
            hop += self.hero * 0.05 * max(props.sway(st, t, 0.0, 2), 0) ** 2
            turn += 2.0 * props.sway(st, t, 0.25)
        props.rim(cv, st, x, foot, rx, self.stand_h, color, min(max(light, 0.0), 1.0))
        props.lit(cv, st, x, foot - self.hero * 0.45, self.hero * 0.95, color, 0.34 * light + 0.12)
        props.standee(cv, st, self.icon, x, foot + rx * 0.05, self.hero, self.color if self.icon != "warning" else c["alert"], t, active=min(light, 1.0) if t < self.settle else 0.0,
                      squash=min(squash, 0.25), turn=turn, hop=hop)

    def _point(self, cv: Canvas, t: float, i: int, lit: bool) -> None:
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        since = t - self.starts[i]
        if since < 0 or wordless(cv):
            return
        x, y, w, h = self.plates[i]
        cx, cy = x + w / 2, y + h / 2
        mark = self.marks[i]
        color = {"-": c["alert"], "+": c.get("good", self.color)}.get(mark, self.tints[i])
        p = motion.ease_in_out(motion.clamp01((since + 0.06) / (self.fly + 0.06)))
        if self.hero and p < 1:
            ax, ay = self.foot[0], self.foot[1] - 0.7 * self.hero
            k = 0.16 + 0.84 * p ** 1.6                                     # small until it is at its height: never over another's words
            mx, my = motion.lerp(ax, cx, p), motion.lerp(ay, cy, motion.ease_out(p))
            tilt = (-14 if i % 2 else 11) * (1 - p)
        else:
            k, mx, my, tilt = (1.0 if self.hero else 0.7 + 0.3 * p), cx, cy, 0.0
        land = props.ring(t, self._lands(i), 0.45)
        push = px(9) * land
        tilt += kit.box_tilt(st, i) * 0.7 * p
        glow = 1.0 if lit else 0.0
        with kit.tilted(cv, tilt, mx, my, k * (1 + 0.012 * glow)):
            left, top = mx - w / 2, my - h / 2 + push
            slab(cv, st, left, top, w, h, px(22), c["paper"], min(px(22), h * 0.3), side=mix(color, tone(st).shadow, 0.28),
                 lift=px(16) * (1 - 0.4 * abs(land)), shadow=0.42 * p)
            cv.fill(round_rect(left + px(8), top + h - px(15), w - px(16), px(7), px(3.5)), color, 0.55 + 0.45 * glow)
            r = self.badge_r
            bx = left + r * 0.95 + px(10)
            stamp = motion.progress(t, self._lands(i) - 0.06, 0.22)
            mk = {"+": "check", "-": "cross", "n": str(i + 1)}.get(mark, mark)
            tx = left + 2 * r + 1.15 * self.pad
            base = top + h / 2 - (len(self.rows[i]) - 1) * self.lh / 2 + self.size * 0.33
            for j, row in enumerate(self.rows[i]):
                cv.text(row, tx, base + j * self.lh, "label", self.size, on(st, c["paper"]))
            if self.icons[i]:
                bob = max(props.sway(st, t, i * 0.21, 2), 0) * px(7)
                props.standee(cv, st, self.icons[i], left + w - 1.35 * self.size, top + 0.88 * h, 1.75 * self.size, None, t,
                              active=max(land, 0) + 0.7 * glow, hop=bob, shadow=0.35, thick=0.7)
            coin(cv, st, bx, top + h / 2, r * (1 + 0.16 * land + 0.05 * glow), color, mk, motion.ease_out(stamp) if mk in ("check", "cross") else 1.0)
        if self._lands(i) <= t and mark != "-":
            props.bits(cv, st, bx, top + h / 2, t - self._lands(i), px(140), [color, *props.many(st, color)[1:3]], n=9, seed=i * 7, spread_deg=300, dur=0.5)

    def sounds(self):
        return [ev for i, s in enumerate(self.starts) for ev in ((("whoosh", max(s, 0.0)),) if i == 0 else ()) + (("pop", max(self._lands(i), 0.0)),)]


# ── product card ─────────────────────────────────────────────────────────────
# where on a product its facts point to: in the order of the plates beside it (from top to bottom), and by the column of
# the plates under it (left, right; the second row between them)
SPOTS = {True: ((0.66, 0.24), (0.30, 0.44), (0.78, 0.58), (0.46, 0.74)), False: ((0.24, 0.46), (0.80, 0.48), (0.44, 0.66), (0.60, 0.28))}


def lanes(ends: list[tuple[float, float]]) -> list[int]:
    """The lane of each of some lines that go from one place to another across the same channel, both given along it
    in one order: 0 is the nearest to where they arrive. With these, none crosses another."""
    n = len(ends)
    order = sorted(range(n), key=lambda i: ends[i])
    on = [i for i in order if ends[i][1] >= ends[i][0]]                    # those that go forward: the first one turns last
    back = [i for i in order if ends[i][1] < ends[i][0]]                   # those that come back: the last one does
    out = [0] * n
    for group in (on, back[::-1]):
        for k, i in enumerate(group):
            out[i] = k
    return out


@props.solid("product_card", flat=templates.ProductCard)
class ProductCard(Placed, templates.ProductCard):
    """A product on a stand under a lamp: it comes in turning and goes on slowly to one side and the other; each fact
    lights a spot on it and a line runs from there to its plate.

    name · image (file; a PNG cut-out looks best; without it an illustration: `icon`, or what the name says) ·
    specs="Capacity:2 TB; Read:14900 MB/s" · price · source · icon · color
    """

    kind = "curtain"

    def layout(self) -> None:
        st, sp, px = self.st, self.spec, self.st.px
        self.product = str(required(sp, "name", "product_card"))
        self.image = str(sp.get("image") or "")
        size = st.image_size(self.image) if self.image else None
        if self.image and size is None:
            raise PlanError(f"Graphic 'product_card': image not found or not readable: {self.image}")
        self.specs = pairs(sp.get("specs"))
        self.priced = bool(sp.get("price"))
        if self.priced:
            self.specs.append(("Precio" if st.language == "es" else "Price", str(sp["price"])))
        n = len(self.specs)
        if n > 4:
            raise PlanError(f"Graphic 'product_card' shows up to 4 facts, not {n}")
        self.color, self.ink = props.ink(st.theme, sp.get("color"))
        self.tints = (lambda inks: [inks[i % len(inks)] for i in range(max(n, 1))])(props.many(st, self.color))         # an ink for each fact
        self.icon = asked_icon(sp, "product_card") or find_icon(self.product) or "parcel"
        self.source = str(sp.get("source") or "")
        x0, y0, x1, y1 = st.safe
        wide = not st.vertical and st.W > 1.2 * st.H
        gap = px(28)
        self.beside = wide
        # where it is from: under everything; a long one in two rows takes some of the place over it
        self.credit = props.whole(st, self.source, "label", px(30), st.safe_w * (0.42 if wide and n else 1.0))
        y1 -= max(len(self.credit[0]) - 1, 0) * 1.2 * self.credit[1]
        if wide:
            col = st.safe_w * (0.50 if n else 1.0)
            self.head = Heading(st, self.product, px(78), x0, y0 + px(4), col if n else st.safe_w, 2)
            px0, pw = x0 + col + px(60), x1 - px(20) - (x0 + col + px(60))
            ph = min((y1 - y0 - px(30) - gap * (n - 1)) / max(n, 1), px(190))
            top = (y0 + y1) / 2 - (ph * n + gap * (n - 1)) / 2 + px(10)
            self.plates = [(px0, top + i * (ph + gap), pw, ph) for i in range(n)]
            self.stand_x, floor = x0 + col / 2 - (px(10) if n else 0), y1 - px(6)
        else:
            self.head = Heading(st, self.product, px(100), x0, y0, st.safe_w, 2)
            ph, half = px(178), (st.safe_w - px(20) - gap) / 2
            rows = math.ceil(n / 2)
            top = y1 - rows * ph - (rows - 1) * gap - px(4)
            self.plates = []
            for i in range(n):
                alone = i == n - 1 and n % 2
                self.plates.append((x0 + (0 if alone or i % 2 == 0 else half + gap), top + (i // 2) * (ph + gap), 2 * half + gap if alone else half, ph))
            self.stand_x, floor = st.center[0], (top - px(74) if n else y1 - px(20))
        self.title_rows = self.head.rows
        self.stand_h = px(64)
        self.stand_y = floor - self.stand_h
        # the picture, as large as the place over the stand
        room_w = (st.safe_w * (0.96 if not wide else 0.50 if n else 0.8)) - px(30)
        room_h = self.stand_y - px(34) - self.head.bottom - px(24)
        self.border = max(st.px(float(st.theme["sticker"]["border"])), 0.0)
        aspect = size[0] / max(size[1], 1) if size else 1.0
        w = min(room_w, room_h * aspect)
        self.shown = (w, w / aspect)
        self.stand_r = min(max(0.42 * w, px(210)), px(330) if st.vertical else px(300))
        self.float_h = px(30)
        self.center = (self.stand_x, self.stand_y - self.float_h - self.shown[1] / 2)
        self.horizon = self.stand_y - 0.30 * max(self.shown[1], px(200))
        self.lamp_x = self.stand_x
        self.block = (st.safe_w, 0.92 * st.safe_h) if room_h > px(120) else (2 * st.safe_w, 0)
        d = self.dur
        first = min(0.30, 0.10 * d)
        self.starts = props.spread(n, first, max(0.62 * d, first), 1.4)
        self.settle = min((self.starts[-1] if n else first) + 0.75, 0.97 * d)

    def focus(self) -> tuple[float, float]:
        return self.center

    def shines(self) -> float:
        return 0.2

    # ── the thing that turns ─────────────────────────────────────────────────
    def _yaw(self, t: float) -> float:
        come = motion.ease_out(motion.progress(t, -0.12, 0.8))
        return math.radians(-13 + 12 * props.sway(self.st, t) - 62 * (1 - come))

    def _seen(self, u: float, v: float, back: float, yaw: float, lift: float) -> tuple[float, float]:
        """Where a point of the picture is seen: (u, v) from its middle, `back` pixels behind its front."""
        x, z = u * math.cos(yaw) - back * math.sin(yaw), -u * math.sin(yaw) - back * math.cos(yaw)
        far = 3.6 * max(self.shown)
        s = far / (far - z)
        return self.center[0] + x * s, self.center[1] - lift + v * s

    def _spot(self, i: int, t: float) -> tuple[float, float]:
        w, h = self.shown
        a, b = SPOTS[self.beside][i]
        k = 0.8 if not self.image else 1.0
        return self._seen((a - 0.5) * w * k, (b - 0.5) * h * k, 0.0, self._yaw(t), self._lift(t))

    def _lift(self, t: float) -> float:
        px = self.st.px
        return px(8) * props.sway(self.st, t, 0.3) + px(150) * (1 - props.spring(t, -0.12, 0.7))

    def _thing(self, cv: Canvas, t: float) -> None:
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        w, h = self.shown
        yaw, lift = self._yaw(t), self._lift(t)
        if not self.image:
            knock = max((props.ring(t, s, 0.5) for s in self.starts), default=0.0)
            return props.standee(cv, st, self.icon, self.stand_x, self.stand_y - self.float_h, h, self.color, t, active=max(knock, 0), turn=math.degrees(yaw + 0.22) * 0.25,
                                 hop=max(lift, 0) + px(10), shadow=0.0)
        depth, layers = min(px(46), 0.14 * min(w, h)), 3
        dark = mix(c["device"], tone(st).shadow, 0.35)
        for i in range(layers, -1, -1):
            back = depth * i / layers
            quad = [self._seen(u, v, back, yaw, lift) for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
            edge = (dark if i > 1 else mix(dark, c["paper"], 0.35)) if i else c["paper"]
            props.place_on(cv, quad, w, h, lambda page, e=edge, i=i: page.sticker(
                self.image, 0, 0, w, h, self.border or (px(4) if i else 0), e, 0 if i else props.line(st), c["ink"]))

    def _beam(self, cv: Canvas) -> None:
        """The stand and the light of the lamp over it."""
        st, px = self.st, self.st.px
        x, top, r = self.stand_x, self.stand_y, self.stand_r
        if props.glows(st):
            light = mix(self.color, "#FFFFFF", 0.7)
            y = -px(props.BLEED)
            for wide, more in ((1.0, 1.0), (0.72, 0.7)):
                cone = poly([(x - r * 0.24 * wide, y), (x + r * 0.24 * wide, y), (x + r * 1.10 * wide, top), (x - r * 1.10 * wide, top)])
                cv.fill_linear(cone, (0, y), (0, top), [(0, light, 0.30 * more), (1, light, 0.08 * more)])
        props.pedestal(cv, st, x, top, r, self.stand_h, self.color)
        for x, y, w, h in self.plates:
            props.slot(cv, st, x, y, w, h, px(18))

    def draw(self, cv: Canvas, t: float) -> None:
        st, px = self.st, self.st.px
        cv.kept("stand", self._beam)
        self.head.draw(cv, t)
        x, y = self.center
        hit = max((1 - motion.progress(t, s, 0.6) for s in self.starts if t >= s), default=0.0)
        props.rim(cv, st, self.stand_x, self.stand_y, self.stand_r, self.stand_h, self.color, 0.55 + 0.45 * hit)
        props.lit(cv, st, x, y, max(self.shown) * 0.6, self.color, 0.30 + 0.05 * props.sway(st, t) + 0.16 * hit)
        lift = max(self._lift(t), 0)
        props.contact(cv, st, self.stand_x, self.stand_y, min(self.shown[0] * 0.42, self.stand_r * 0.84) * (1 - min(lift / px(400), 0.5)), 0.6, 0.18)
        self._thing(cv, t)
        turn = -1
        if props.alive(st) and t > self.settle and self.specs:
            turn = int(motion.loop(t) * max(len(self.specs), 2))
        for i, start in enumerate(self.starts):
            if t >= start and not wordless(cv):
                self._lead(cv, t, i, start, i == turn)
        for i, start in enumerate(self.starts):
            if t >= start:
                self._fact(cv, t, i, start + min(0.22, 0.06 * self.dur), i == turn)
        if self.source:
            props.credit(cv, st, *self.credit, self.plates[0][0] if self.beside and self.plates else st.safe[0], st.safe[3] + px(34))

    def _lead(self, cv: Canvas, t: float, i: int, start: float, lit: bool) -> None:
        """The spot on the product and the line that runs from it to the plate."""
        st, px = self.st, self.st.px
        sx, sy = self._spot(i, t)
        x, y, w, h = self.plates[i]
        pts = self._way(i, t)
        color = self.tints[i]
        part = kit.cut(pts, motion.ease_out(motion.progress(t, start, min(0.32, 0.09 * self.dur))))
        if len(part) > 1:
            path = poly(part, closed=False)
            cv.stroke(path, tone(st).shadow if not tone(st).light else "#FFFFFF", px(12), 0.45)
            cv.stroke(path, color, px(8 if lit else 5))
        flash = 1 - motion.progress(t, start, 0.5)
        pulse = 0.5 + 0.5 * props.sway(st, t, i * 0.25, 2)
        props.lit(cv, st, sx, sy, px(120), color, 0.75 * flash + (0.45 if lit else 0.14))
        cv.fill(circle(sx, sy, px(19 + 3 * pulse + 10 * flash)), st.theme["colors"]["ink"])
        cv.fill(circle(sx, sy, px(13 + 3 * pulse + 9 * flash)), color)
        cv.fill(circle(sx, sy, px(5)), "#FFFFFF")
        props.shock(cv, st, sx, sy, t - start, px(120), color)

    def _way(self, i: int, t: float) -> list[tuple[float, float]]:
        """The line of a fact: square turns, each in a lane of its own next to the plates, and none across another or
        over a plate: those of a second row go down between the plates of the first."""
        px, n = self.st.px, len(self.plates)
        spots, (x, y, w, h) = [self._spot(k, t) for k in range(n)], self.plates[i]
        sx, sy = spots[i]
        if self.beside:
            rest = lanes([(SPOTS[True][k][1], (p[1] + p[3] / 2 - self.center[1]) / self.shown[1] + 0.5) for k, p in enumerate(self.plates)])
            lane = x - px(20 + 14 * rest[i])
            return [(sx, sy), (lane, sy), (lane, y + h / 2), (x + px(4), y + h / 2)]
        first = self.plates[0][1]
        middle = self.st.safe[0] + (self.st.safe_w - px(20)) / 2
        pair = n == 4
        to = [p[0] + p[2] / 2 if p[1] == first else middle + (px(-7 if k % 2 == 0 else 7) if pair else 0.0) for k, p in enumerate(self.plates)]
        rest = lanes([(SPOTS[False][k][0], (x1 - self.center[0]) / self.shown[0] + 0.5) for k, x1 in enumerate(to)])
        lane = first - px(22 + 13 * rest[i])
        pts = [(sx, sy), (sx, lane), (to[i], lane)]
        if y > first and pair:
            turn = y - px(14)
            return [*pts, (to[i], turn), (x + w / 2, turn), (x + w / 2, y + px(4))]
        return [*pts, (to[i], y + px(4))]

    def _fact(self, cv: Canvas, t: float, i: int, start: float, lit: bool) -> None:
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        if t < start or wordless(cv):
            return
        label, value = self.specs[i]
        x, y, w, h = self.plates[i]
        p = props.spring(t, start, 0.5)
        price = self.priced and i == len(self.specs) - 1
        tint = self.tints[i]
        body = self.color if price else c["paper"]
        with kit.tilted(cv, kit.box_tilt(st, i) * 0.7, x + w / 2, y + h / 2, (0.55 + 0.45 * p) * (1.015 if lit else 1.0)):
            slab(cv, st, x, y, w, h, px(22), body, px(18), side=mix(tint if not price else c["paper"], tone(st).shadow, 0.35), lift=px(18), shadow=0.42 * min(p, 1.0),
                 ink_name=self.ink if price else None)
            words = on(st, body)
            named, small = props.whole(st, label, "label", px(34), w - px(60), 1)
            rows, size = props.whole(st, value, "number", min(px(84), 0.50 * h), w - px(60), 2, 0.56 * h)
            cv.text(named[0] if named else "", x + px(30), y + (0.30 if len(rows) < 2 else 0.255) * h, "label", small, words, 0.72)
            for k, row in enumerate(rows):
                middle = y + (0.61 if len(rows) < 2 else 0.605) * h + (k - (len(rows) - 1) / 2) * 1.04 * size
                kit.text(cv, st, row, x + px(30), middle + size * 0.36, "number", size, words, p=kit.printed(t, start - 0.05))
            if not price:
                cv.fill(rect(x + px(30), y + h - px(16), (w - px(60)) * motion.ease_out(motion.progress(t, start + 0.1, 0.5)), px(7)), tint, 1.0 if lit else 0.7)

    def sounds(self):
        return [("whoosh", 0.0), *(("pop", s + 0.2) for s in self.starts)]


# ── headline ─────────────────────────────────────────────────────────────────
@props.solid("headline", flat=templates.Headline)
class Headline(Placed, templates.Headline):
    """The front page of a newspaper that drops on a table, seen from above: who published it is its name, a real
    marker pen runs over the key words (or underlines the whole headline) and its picture is alive. The paper is light
    and its ink dark on any stage; one to three words are printed very large.

    text · outlet (who published it; without it the page just says "News") · date · highlight (words of the text to mark) · icon (what its picture shows;
    default: what the text names) · color
    """

    kind = "table"
    own_picture = True                  # the page on its table fills the frame

    def layout(self) -> None:
        st, sp, px = self.st, self.spec, self.st.px
        self.textv = str(required(sp, "text", "headline"))
        self.outlet, self.date = str(sp.get("outlet") or sp.get("source") or ""), str(sp.get("date") or "")
        self.outlet = self.outlet or ("Noticias" if str(st.language).startswith("es") else "News")
        inks = [st.theme["colors"][k] for k in ("paper", "ink")]
        self.paper = max((*inks, "#F2EDE1"), key=lambda x: (props.lightness(x) > 0.86, -inks.index(x) if x in inks else -9))
        self.words_ink = max((*inks, "#17171B"), key=lambda x: props.contrast(x, self.paper))
        few = len(self.textv.replace("|", " ").split()) <= 3
        self.color, self.ink = props.ink(st.theme, sp.get("color"))
        self.icon = asked_icon(sp, "headline")
        if self.icon is None:
            self.icon = find_icon(self.textv) or "globe"
        x0, y0, x1, y1 = st.safe
        cx = st.center[0]
        self.wide = st.W > 1.2 * st.H
        w = min(st.safe_w + px(44), px(1520)) if self.wide else st.safe_w + px(44)
        self.shift = -px(40) if self.wide else 0.0                          # a cup stands beside the page
        x, top = cx - w / 2 + self.shift, y0 - px(40)
        bottom = st.H + px(90) if self.wide else y1 + px(120)
        self.rect = (x, top, w, bottom - top)
        self.pad = px(46)
        self.text_x, inner = x + self.pad, w - 2 * self.pad
        # its name, a rule, the date
        self.name_rows, self.name_size = props.whole(st, self.outlet, "display", px(88 if not self.wide else 72), inner * 0.94)
        y = y0 + px(4)
        self.name_y = y + self.name_size * 0.78
        y += self.name_size * (1.02 + 1.06 * (len(self.name_rows) - 1)) + (px(16) if self.name_rows else px(8))
        self.rule_y = y
        self.small = px(30)
        y += px(58)
        self.text_y = y + px(20)
        room = (y1 - self.text_y) * (0.62 if not self.wide else 0.70)
        size = px((150 if not self.wide else 128) * (2.1 if few else 1.0))
        words = max(self.textv.replace("|", " ").split(), key=lambda q: st.measure(q, "display", 100))
        self.beside = self.wide and bool(self.icon)                          # a wide page: its picture beside the headline
        self.share = (0.44 if few else 0.33) if self.beside else 0.0            # of the page, for its picture
        inner *= 0.97 - self.share if self.beside else 1.0
        self.few = few
        size = min(size, 100 * inner / max(st.measure(words, "display", 100), 1))
        while True:
            self.rows = kit.balanced(st, self.textv, "display", size, inner)
            if len(self.rows) * size * 1.1 <= room or size <= px(40):
                break
            size *= 0.95
        self.size, self.lh = size, 1.1 * size
        self.under = self.text_y + len(self.rows) * self.lh + px(34)          # where the small print starts
        self.block = (st.safe_w, min(max(self.under - y0, 0.9 * st.safe_h), 0.92 * st.safe_h) if self.under <= y1 else 2 * st.safe_h)
        self.marks = self._marks(str(sp.get("highlight") or ""))
        self.horizon, self.lamp_x = self.text_y + len(self.rows) * self.lh / 2, cx
        d = self.dur
        self.fall = min(0.42, 0.16 * d)
        self.mark_start = min(self.fall + 0.16, 0.2 * d)
        n = len(self.marks) or 1
        self.mark_dur = min(max(0.45 * n + 0.2, 0.16 * d), 0.38 * d)
        self.settle = min(self.mark_start + self.mark_dur + 0.5, 0.97 * d)

    def focus(self) -> tuple[float, float]:
        if not self.marks:
            return self.rect[0] + self.rect[2] / 2, self.text_y + len(self.rows) * self.lh / 2
        r, a, b = self.marks[len(self.marks) // 2]
        return self.text_x + (a + b) / 2, self.text_y + (r + 0.5) * self.lh

    def shines(self) -> float:
        return self.fall

    # ── the page ─────────────────────────────────────────────────────────────
    def _picture(self) -> tuple[float, float, float, float]:
        x, _, w, _ = self.rect
        inner = w - 2 * self.pad
        if self.beside:
            top = self.text_y + self.st.px(10)
            return x + w - self.pad - self.share * inner, top, self.share * inner, self.st.safe[3] - top
        h = max(min(self.st.safe[3] - self.under, (0.80 if self.few else 0.62) * inner), 0.0)
        return x + self.pad, self.under, min(inner * (0.72 if self.few else 0.5), h * 1.5), h

    def _sheets(self, cv: Canvas) -> None:
        """The paper with everything printed on it but the headline and what is alive in its picture."""
        st, px = self.st, self.st.px
        x, y, w, h = self.rect
        cx, cy = x + w / 2, y + h / 2
        words = self.words_ink
        for k, deg in ((2, 1.5), (1, -1.1)):
            with kit.tilted(cv, deg, cx, cy):
                slab(cv, st, x + px(5) * k, y + px(8) * k, w, h, px(4), mix(self.paper, tone(st).shadow, 0.12 * k), 0, shadow=0.45 if k == 2 else 0.2, lift=px(20), shine=0.3)
        slab(cv, st, x, y, w, h, px(8), self.paper, 0, shadow=0.35, shine=0.5)
        cv.fill_linear(rect(x, y, w, h), (x, y), (x + w, y + h * 0.4), [(0, "#FFFFFF", 0.10), (0.5, "#FFFFFF", 0.0), (1, tone(st).shadow, 0.12)])
        left, right = x + self.pad, x + w - self.pad
        for k, row in enumerate(self.name_rows):
            kit.text(cv, st, row, cx, self.name_y + k * 1.06 * self.name_size, "display", self.name_size, words, "center")
        cv.fill(rect(left, self.rule_y, right - left, px(6)), words)
        cv.fill(rect(left, self.rule_y + px(50), right - left, px(3)), words)
        if self.date:
            cv.text(props.shortened(st, self.date, "label", self.small, (right - left) * 0.7), left, self.rule_y + px(38), "label", self.small, words, 0.8)
        for k in range(3):
            cv.fill(rect(right - px(26) - k * px(38), self.rule_y + px(18), px(24), px(20)), self.color if k == 0 else words, 1.0 if k == 0 else 0.35)
        self._print(cv, words)

    def _print(self, cv: Canvas, words: str) -> None:
        """The small print: columns of lines (nothing one could try to read) around the place of the picture."""
        st, px = self.st, self.st.px
        x, y, w, h = self.rect
        ix, iy, iw, ih = self._picture()
        has = bool(self.icon) and ih > px(130)
        left, right = x + self.pad, x + w - self.pad
        n = 4 if self.wide else 3
        gap = px(30)
        cw = (right - left - gap * (n - 1)) / n
        top = self.under
        for i in range(n):
            cx, yy, k = left + i * (cw + gap), top, 0
            while yy < min(y + h - px(30), st.H + px(60)):
                a, b = cx, cx + cw
                if has and yy < iy + ih + px(20):
                    a, b = (a, min(b, ix - gap)) if self.beside else (max(a, ix + iw + gap), b)
                if b - a > px(50):
                    end = b if (k * 7 + i * 3) % 9 else a + (b - a) * 0.55
                    if k == 0 and b - a > 0.6 * cw:
                        cv.fill(rect(a, yy, (b - a) * 0.8, px(17)), words, 0.62)
                    else:
                        cv.fill(rect(a, yy, end - a, px(9)), words, 0.26)
                yy += px(34) if k == 0 else px(23)
                k += 1

    def draw(self, cv: Canvas, t: float) -> None:
        st = self.st
        x, y, w, h = self.rect
        cx, cy = x + w / 2, min(y + h / 2, st.H * 0.5)
        cv.kept("cup", lambda k: self._things(k))
        p = motion.ease_out(motion.progress(t, -0.08, self.fall + 0.08))
        still = t >= self.fall
        knock = props.ring(t, self.fall * 0.8, 0.4)
        tilt = kit.box_tilt(st) - 0.5
        if still:
            def page(k: Canvas) -> None:
                with kit.tilted(k, tilt, cx, cy):
                    self._sheets(k)
            cv.kept("page", page)
        # it lands from the side of its cup, whole inside the frame
        with kit.saved(cv), kit.tilted(cv, tilt + 2.6 * (1 - p), cx, cy, 1 + 0.05 * (1 - p) + (0.006 * knock if not still else 0)):
            cv.translate(st.px(64) * (1 - p), -st.px(46) * (1 - p))
            if not still:
                self._sheets(cv)
            self._alive(cv, t)
            self._headline(cv, t)
        self._pen(cv, t, tilt, cx, cy)
        self._steam(cv, t)

    def _alive(self, cv: Canvas, t: float) -> None:
        """The picture of the page: what the news is about, moving."""
        st, px = self.st, self.st.px
        x, y, w, h = self._picture()
        if not self.icon or h <= px(130):
            return
        frame = rect(x, y, w, h)
        cv.fill_linear(frame, (x, y), (x + w, y + h), [(0, mix(self.color, "#FFFFFF", 0.30), 1), (1, mix(self.color, tone(st).shadow, 0.25), 1)])
        cv.halftone(frame, st.theme["colors"]["ink"], px(16), 45, px(3.2), 0.18)
        cv.fill_radial(frame, (x + w / 2, y + h * 0.45), w * 0.6, [(0, "#FFFFFF", 0.5), (1, "#FFFFFF", 0.0)])
        hop = max(props.sway(st, t, 0.0, 2), 0) * px(10)
        size = min(h * 0.80, w * 0.80)
        props.standee(cv, st, self.icon, x + w / 2, y + h / 2 + props.foot_of(st, self.icon, size), size, None, t, active=max(props.ring(t, self.mark_start + self.mark_dur, 0.6), 0),
                      hop=hop, turn=2.5 * props.sway(st, t, 0.2), shadow=0.5, thick=0.8)
        cv.stroke(frame, st.theme["colors"]["ink"] if props.line(st) else self.words_ink, px(5))

    def _headline(self, cv: Canvas, t: float) -> None:
        if wordless(cv):                                                      # what marks the words goes with them
            return
        st, px = self.st, self.st.px
        words = self.words_ink
        for r, a, b, part, _ in self._strokes(t):
            if part > 0:
                y = self.text_y + r * self.lh + self.size * 0.02
                edge = px(9)
                top, low = y + self.size * 0.10, y + self.size * 0.93
                x0, x1 = self.text_x + a - edge, self.text_x + a + part * (b - a) + edge * (1 if part >= 1 else 0.2)
                ink = poly([(x0, top + px(5)), (x0 + (x1 - x0) * 0.5, top), (x1, top + px(3)), (x1 + px(5), (top + low) / 2), (x1 - px(2), low),
                            (x0 + (x1 - x0) * 0.4, low + px(4)), (x0 - px(4), low - px(2))])
                cv.fill(ink, self.color)
                cv.fill(rect(x0, low - self.size * 0.12, max(x1 - x0, 0), self.size * 0.12), mix(self.color, tone(st).shadow, 0.3), 0.35)
        for r, row in enumerate(self.rows):
            base = self.text_y + r * self.lh + self.size * 0.82
            cv.text(row, self.text_x, base, "display", self.size, words)
            for k, a, b, part, _ in self._strokes(t):
                if k == r and part > 0 and on(st, self.color) != words:      # words the ink of the page would not be read on
                    with kit.saved(cv):
                        cv.clip(rect(self.text_x + a - px(6), base - self.size, part * (b - a) + px(6), self.size * 1.3))
                        cv.text(row, self.text_x, base, "display", self.size, on(st, self.color))
        if not self.marks:                                                    # nothing to mark: a line under all of it
            wide = max(st.measure(row, "display", self.size) for row in self.rows)
            y = self.text_y + len(self.rows) * self.lh + px(4)
            part = kit.cut(kit.squiggle(self.text_x, self.text_x + wide, y, px(7), 5), self._run(t))
            if len(part) > 1:
                cv.stroke(poly(part, closed=False), self.color, px(15))

    def _run(self, t: float) -> float:
        return motion.ease_in_out(motion.progress(t, self.mark_start, self.mark_dur))

    def _strokes(self, t: float):
        """(row, x0, x1, share already marked, whether the pen is on it) for every piece of the key words."""
        total, out = sum(b - a for _, a, b in self.marks) or 1.0, []
        done = self._run(t) * total
        for r, a, b in self.marks:
            part = motion.clamp01((done + 0.01) / (b - a)) if done > 0 else 0.0
            out.append((r, a, b, part, 0 < part < 1))
            done -= b - a
        return out

    def _pen(self, cv: Canvas, t: float, tilt: float, cx: float, cy: float) -> None:
        """The marker pen: over the words while it marks them, then it lies down where nothing is written."""
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        x, y, w, _ = self.rect
        rest = (st.safe[2] - px(330 if not self.wide else 40), min(st.safe[3] - px(20), st.H - px(200)))
        run = self._run(t)
        if self.marks:
            pieces = self._strokes(t)
            r, a, b, part, _ = next((s for s in pieces if s[3] < 1), pieces[-1])
            tip = (self.text_x + a + part * (b - a), self.text_y + r * self.lh + self.size * 0.62)
        else:
            wide = max(st.measure(row, "display", self.size) for row in self.rows)
            tip = (self.text_x + wide * run, self.text_y + len(self.rows) * self.lh + px(4) + px(7) * math.sin(run * 30))
        rad = math.radians(tilt)
        dx, dy = tip[0] - cx, tip[1] - cy
        tip = (cx + dx * math.cos(rad) - dy * math.sin(rad), cy + dx * math.sin(rad) + dy * math.cos(rad))
        come = motion.ease_out(motion.progress(t, -0.03, self.mark_start + 0.03))
        away = motion.ease_in_out(motion.progress(t, self.mark_start + self.mark_dur + 0.06, min(0.55, 0.14 * self.dur)))
        start = (tip[0] + px(420), tip[1] + px(520))
        at = (motion.lerp(start[0], tip[0], come), motion.lerp(start[1], tip[1], come))
        at = (motion.lerp(at[0], rest[0], away), motion.lerp(at[1], rest[1], away))
        up = (1 - come) * px(120) + math.sin(math.pi * away) * px(90)
        angle = 48 + 4 * math.sin(run * 22) * (1 if 0 < run < 1 else 0) + away * (-30 if not self.wide else 32) + 1.2 * props.sway(st, t) * away
        long, r = px(430), px(33)
        for lift, dark in ((up * 0.6 + px(16), True), (0.0, False)):
            with kit.tilted(cv, angle, at[0] + (lift * 0.7 if dark else 0), at[1] + (lift if dark else 0)):
                ox, oy = at[0] + (lift * 0.7 if dark else 0), at[1] + (lift if dark else 0)
                nib = poly([(ox - px(4), oy - px(9)), (ox + px(34), oy - px(15)), (ox + px(34), oy + px(15)), (ox + px(6), oy + px(11))])
                neck = poly([(ox + px(30), oy - px(17)), (ox + px(78), oy - r), (ox + px(78), oy + r), (ox + px(30), oy + px(17))])
                body = round_rect(ox + px(74), oy - r, long, 2 * r, px(12))
                if dark:
                    for s in (nib, neck, body):
                        cv.fill(s, tone(st).shadow, 0.30)
                    continue
                if props.line(st) > 0:
                    for s in (nib, neck, body):
                        cv.stroke(s, c["ink"], 2 * props.line(st))
                cv.fill(nib, mix(self.color, tone(st).shadow, 0.15))
                shell = c["device"]
                for s, col in ((neck, mix(shell, "#FFFFFF", 0.25)), (body, self.color)):
                    cv.fill_linear(s, (0, oy - r), (0, oy + r), [(0, mix(col, "#FFFFFF", 0.25), 1), (0.28, mix(col, "#FFFFFF", 0.5), 1), (0.5, col, 1), (1, mix(col, tone(st).shadow, 0.55), 1)])
                cv.fill_linear(rect(ox + px(150), oy - r, px(190), 2 * r), (0, oy - r), (0, oy + r), [(0, mix(shell, "#FFFFFF", 0.3), 1), (0.3, mix(shell, "#FFFFFF", 0.45), 1), (1, mix(shell, "#000000", 0.5), 1)])
                cv.fill(rect(ox + px(74) + long - px(46), oy - r, px(12), 2 * r), shell, 0.8)
        if props.own_marker():
            kit.draw_element("marker", cv, st, *self._perch(), t, color=self.color, scale=st.u * 1.3)

    def _perch(self) -> tuple[float, float]:
        x, y, w, _ = self.rect
        return x + w * 0.80, max(y, self.st.px(70))

    def _things(self, cv: Canvas) -> None:
        cx, cy, r = self._cup()
        props.cup(cv, self.st, cx, cy, r, self.color)

    def _cup(self) -> tuple[float, float, float]:
        st, px = self.st, self.st.px
        return (st.W - px(152), st.H * 0.32, px(80)) if self.wide else (st.W - px(176), st.H - px(180), px(92))

    def _steam(self, cv: Canvas, t: float) -> None:
        x, y, r = self._cup()
        props.steam(cv, self.st, x, y, r * 2.2, t, 0.34)

    def sounds(self):
        return [("pop", self.fall * 0.8), ("whoosh", self.mark_start)]
