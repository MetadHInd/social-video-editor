"""The graphics that go over the picture, as solid things: thick notes and plates that land with a spring and leave a
small shadow. They keep clear of the presenter's face (FACE) and of the subtitles, and draw nothing anywhere else."""

from __future__ import annotations

from . import kit, motion, overlays, props, templates
from .canvas import Canvas
from .colors import mix
from .icons import icon_ink
from .paths import poly, rect, round_rect
from .props import on, tone

FACE = {True: (0.31, 0.25, 0.69, 0.455), False: (0.375, 0.08, 0.625, 0.62)}      # x0, y0, x1, y1 of the frame, by "is it vertical"
LAND = 0.5              # seconds one of them takes to land


def _leave(scene, t: float, close: float = overlays.CLOSE) -> float:
    return 1 - motion.ease_in_out(motion.progress(t, scene.exit_at, close))


# ── callouts ─────────────────────────────────────────────────────────────────
@props.solid("callouts", flat=overlays.Callouts)
class Callouts(overlays.Callouts):
    """Solid notes that spring up around the presenter: a thick token with its illustration and its name on a plate,
    a figure on a plate of the accent color, or a word underlined by hand.

    items="Phone; Memory; 2 min" · times="0.4, 1.6, 3" · icons="phone, ram, -" (default: by label) ·
    link=true (in a row, joined by arrows: a small diagram that builds up) · color
    """

    # where the tokens go, first to last: beside the face and under it
    PLACES_VERTICAL = ((0.22, 0.145), (0.73, 0.15), (0.22, 0.525), (0.73, 0.535), (0.24, 0.68), (0.72, 0.685))
    PLACES_LANDSCAPE = ((0.15, 0.25), (0.85, 0.27), (0.15, 0.58), (0.85, 0.60))
    PLACES_MANY = ((0.15, 0.195), (0.85, 0.195), (0.15, 0.43), (0.85, 0.43), (0.15, 0.665), (0.85, 0.665))

    def layout(self) -> None:
        super().layout()                                            # what it says, its illustrations and its times
        st, px, n = self.st, self.st.px, len(self.items)
        tall = st.H >= st.W
        many = not tall and n > 4 and not self.link
        self.r = min(self.r, px(104 if tall else 74 if self.link else 86 if many else 100))
        x0, y0, x1, y1 = st.safe
        slots = self.PLACES_VERTICAL if tall else self.PLACES_MANY if many else self.PLACES_LANDSCAPE
        lane = (x1 - x0) / n                                        # in a row each has its own, as wide as the others
        self.plates, self.said_rows, at = [], [], []
        for i, (label, name) in enumerate(zip(self.items, self.icons)):
            if self.link and i == 0:                                # a row: one size for all its names
                self.sizes = [min(kit.fit_size(st, it, "label", px(40), min(2.7 * self.r, lane - px(100)), px(16)) for it in self.items)] * n
            most = st.W * (0.31 if tall else 0.20)
            rows, size = [label], self.sizes[i]
            if not self.link:                                       # in two rows before it gets small
                rows, size = props.whole(st, label, "label", px((40 if name else 72) * (1 if tall else 0.92)), most * (1 if name else 1.1))
                if size < px(34) and not many:
                    rows, size = props.whole(st, label, "label", px(34), min(most * 1.5, 0.44 * (x1 - x0)))
            self.said_rows.append(rows)
            w = max(st.measure(r, "label", size) for r in rows) + 1.3 * size
            h = (1.62 + 1.12 * (len(rows) - 1) + (0 if name or label[:1].isdigit() else 0.26)) * size        # (a word: with its line under it)
            half = max(w / 2, self.r if name else 0) + px(14)
            up, low = (self.r, self.r + 0.72 * h) if name else (h / 2, h / 2)
            cx, cy = (x0 + (i + 0.5) * lane, self.at[i][1]) if self.link else (st.W * slots[i][0], st.H * slots[i][1])
            cx = min(max(cx, x0 + half), x1 - half)
            cy = min(max(cy, y0 + up + px(18)), y1 - low - px(18))
            at.append((cx, cy))
            self.sizes[i] = size
            self.plates.append((w, h, half, up, low))
        self.at = [(cx, min(y for _, y in at)) for cx, _ in at] if self.link else at       # a row is level

    def box(self, i: int) -> tuple[float, float, float, float]:
        """What note i covers at rest."""
        (cx, cy), (_, _, half, up, low) = self.at[i], self.plates[i]
        return cx - half, cy - up, cx + half, cy + low

    def draw(self, cv: Canvas, t: float) -> None:
        st, out = self.st, _leave(self, t)
        if self.link and out >= 1:
            self._arrows(cv, t)
        for i, start in enumerate(self.times):
            p = props.spring(t, start, LAND, 0.8) * out
            if t < start or p <= 0.02:
                continue
            cx, cy = self.at[i]
            low = self.plates[i][4]
            rest = t - start >= LAND
            swing = (9 if i % 2 else -9) * props.ring(t, start, 0.75) + (kit.box_tilt(st, i) * 0.6 + 1.1 * props.sway(st, t, i * 0.23)) * (1 if rest else p)
            lift = st.px(5) * props.sway(st, t, i * 0.31) if rest else 0.0
            with kit.boiled(cv, st, 70 + i, t, cx, cy), kit.tilted(cv, swing, cx, cy + low, p):      # it grows out of its foot
                self._note(cv, t, i, cx, cy + lift, t - start)

    def _arrows(self, cv: Canvas, t: float) -> None:
        st, px = self.st, self.st.px
        for i in range(1, len(self.items)):
            p = motion.ease_out(motion.progress(t, self.times[i] - 0.05, 0.35))
            (ax, ay), (bx, _) = self.at[i - 1], self.at[i]
            reach = [self.r if self.icons[k] else self.plates[k][0] / 2 for k in (i - 1, i)]
            a, b = ax + reach[0] + px(20), bx - reach[1] - px(14)
            if p <= 0 or b - a < px(24):
                continue
            tip, half, head = a + (b - a) * p, px(9), px(24)
            neck = max(tip - head, a)
            arrow = poly([(a, ay - half), (neck, ay - half), (neck, ay - 2.3 * half), (tip, ay), (neck, ay + 2.3 * half), (neck, ay + half), (a, ay + half)])
            cv.fill(arrow.moved(px(5), px(9)), tone(st).shadow, 0.35)
            cv.fill(arrow.moved(px(3), px(5)), mix(self.color, tone(st).shadow, 0.55))
            props.inked(cv, st, arrow)
            cv.fill(arrow, self.color)

    def _note(self, cv: Canvas, t: float, i: int, cx: float, cy: float, since: float) -> None:
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        label, name, size, (w, h, *_) = self.items[i], self.icons[i], self.sizes[i], self.plates[i]
        side = mix(self.color, tone(st).shadow, 0.30)
        if name:
            r = self.r
            props.slab(cv, st, cx - r, cy - r, 2 * r, 2 * r, px(18), c["paper"], r, side=side, shadow=0.34, lift=px(4))
            cv.stroke(kit.circle(cx, cy, r * 0.88), icon_ink(st, name)[0], px(5), 0.75)
            hop = max(props.sway(st, t, i * 0.31, 2), 0) * px(9)
            props.standee(cv, st, name, cx, cy + r * 0.62, r * 1.30, None, t, active=max(1 - since / 0.8, 0.0), hop=hop, shadow=0.30, thick=0.7,
                          squash=0.16 * props.ring(since, 0.10, 0.5))
            cy += r + 0.22 * h
        figure = not name and label[:1].isdigit()                   # a figure: on the accent color
        color = self.color if figure else c["paper"]
        words = on(st, color)
        props.slab(cv, st, cx - w / 2, cy - h / 2, w, h, px(16), color, min(px(16), h * 0.3), side=mix(color, tone(st).shadow, 0.5) if figure else side, shadow=0.34)
        word, rows = not name and not figure, self.said_rows[i]
        first = cy + 0.35 * size - 0.56 * size * (len(rows) - 1) - (0.13 * size if word else 0)
        for k, row in enumerate(rows):
            kit.text(cv, st, row, cx, first + 1.12 * k * size, "label", size, words, "center")
        if word:                                                    # underlined by hand, clear of the tails of its letters
            under = first + (1.12 * (len(rows) - 1) + 0.36) * size
            line = kit.cut(kit.squiggle(cx - w * 0.38, cx + w * 0.38, under, px(3), 5), motion.ease_out(motion.progress(since, 0.18, 0.3)))
            if len(line) > 1:
                cv.stroke(poly(line, closed=False), self.color, px(7))


# ── plates of words ──────────────────────────────────────────────────────────
def _plate(cv: Canvas, scene, x: float, y: float, w: float, h: float, strip: float, shine: float = 0.0) -> None:
    """A thick plate with a strip of the accent color; `shine`: 0-1 it has just landed."""
    st, c, px = scene.st, scene.st.theme["colors"], scene.st.px
    r = min(px(14), h * 0.2)
    props.slab(cv, st, x, y, w, h, px(15), c["paper"], r, side=mix(scene.color, tone(st).shadow, 0.30), shadow=0.32)
    with kit.saved(cv):
        cv.clip(round_rect(x, y, w, h, r))
        cv.fill(rect(x, y, strip * (1 + 0.8 * shine), h), scene.color)
        cv.fill(rect(x, y, px(4), h), "#FFFFFF", 0.35)


def _set(st, text: str, size: float, width: float, rows: int, least: float) -> tuple[list[str], float]:
    """All the words in at most `rows` lines if a size down to `least` allows it (never cut)."""
    whole = kit.fit_size(st, text, "label", size, width, 1.0)
    if whole >= 0.8 * size:                                         # a little smaller and it is one line
        return [text], whole
    while True:
        out = kit.balanced(st, text, "label", size, width)
        if (len(out) <= rows and all(st.measure(r, "label", size) <= width + 1 for r in out)) or size <= least:
            return out, size
        size *= 0.95


@props.solid("bullets", flat=overlays.Bullets)
class Bullets(overlays.Bullets):
    """Short lines on thick plates stacked at the side of the presenter: each one slides in and lands with a spring.

    items="No extra battery; Back in an instant" · times="0.5, 2.4" · color
    """

    TOP = (0.475, 0.30)

    def layout(self) -> None:
        super().layout()
        st, px = self.st, self.st.px
        tall = st.H >= st.W
        up = 1.2 if tall else 1.0
        most, top = st.W * (0.66 if tall else 0.25), st.H * self.TOP[0 if tall else 1]
        size = px(46) * up
        while True:                                                 # all the lines, above the subtitles
            fit = [_set(st, item, size, most, 2 if tall else 3, 0.62 * size) for item in self.items]
            self.size = min(s for _, s in fit)
            self.rows = [kit.balanced(st, item, "label", self.size, most) for item in self.items]
            self.lh = 1.16 * self.size
            self.pad_x, self.pad_y, self.strip = 0.52 * self.size, 0.42 * self.size, 0.30 * self.size
            self.heights = [len(rows) * self.lh + 2 * self.pad_y - px(6) for rows in self.rows]
            gap = 0.5 * self.size
            if sum(self.heights) + gap * (len(self.items) - 1) <= st.safe[3] - top or size <= px(24):
                break
            size *= 0.94
        self.widths = [max(st.measure(r, "label", self.size) for r in rows) + self.strip + 2 * self.pad_x for rows in self.rows]
        self.ys, y = [], top
        for h in self.heights:
            self.ys.append(y)
            y += h + gap
        self.settle = self.times[-1] + LAND + 0.1
        self.exit_at = max(self.dur - overlays.CLOSE, self.settle)

    def draw(self, cv: Canvas, t: float) -> None:
        st, px, out = self.st, self.st.px, _leave(self, t)
        said = None
        newest = max((i for i, s in enumerate(self.times) if t >= s + 0.2), default=None)
        for i, (rows, y, w, h, start) in enumerate(zip(self.rows, self.ys, self.widths, self.heights, self.times)):
            if t < start:
                continue
            come = props.spring(t, start, LAND, 0.7) - (1 - out)
            away = -(self.x + w + px(40)) * (1 - come)
            if self.x + away + w <= 0:
                continue
            turn = kit.box_tilt(st, i) * 0.6 + 2.6 * props.ring(t, start + 0.12, 0.6)
            with kit.boiled(cv, st, 90 + i, t, self.x, y + h / 2), kit.tilted(cv, turn, self.x, y + h / 2):
                x = self.x + away
                _plate(cv, self, x, y, w, h, self.strip, max(1 - (t - start) / 0.8, 0.0))
                for k, row in enumerate(rows):
                    kit.text(cv, st, row, x + self.strip + self.pad_x, y + self.pad_y + k * self.lh + self.size * 0.8, "label", self.size,
                             on(st, st.theme["colors"]["paper"]))
                if i == newest and out >= 1:                        # the one being said
                    said = (i, x + w)
        if said:                                                    # the marker comes in from the right and stays beside it
            i, edge = said
            left, up, right, low = kit.element_box("marker", st, scale=1.1)
            rest = min(edge + px(24) + left, st.W - px(16) - right)
            come = motion.ease_out(motion.progress(t, self.times[i] + 0.2, 0.4))
            hop = px(6) * props.sway(st, t, 0.0, 2) + px(22) * max(props.ring(t, self.times[i] + 0.55, 0.6, 1.5), 0)
            far = st.W + left if st.H >= st.W else rest + px(70)      # (beside the face it only grows there)
            if come > 0.02:
                kit.draw_element("marker", cv, st, motion.lerp(far, rest, come), self.ys[i] + self.heights[i] / 2 + (up - low) / 2 - hop, t, scale=1.1 if st.H >= st.W else 1.1 * come)


@props.solid("lower_third", flat=templates.LowerThird)
class LowerThird(templates.LowerThird):
    """A small thick plate over the video, in the bottom-left corner of the safe zone: who is talking, what is on
    screen, or where a clip comes from. In a landscape frame it ends clear of the subtitles.

    text · kicker (small line above: "Video", "On the channel"…) · color
    """

    def layout(self) -> None:
        super().layout()
        st, px = self.st, self.st.px
        self.rows, self.size = _set(st, self.textv, self.size, st.W * (0.56 if st.vertical else 0.30), 2, px(34))
        if len(self.rows) > 2:                                      # a long one: wider before smaller
            self.rows, self.size = _set(st, self.textv, self.size, st.W * (0.74 if st.vertical else 0.36), 2, px(26))
        grow = max(px(30) / self.k_size, 1.0)
        self.k_size, self.head = self.k_size * grow, self.head * grow
        self.lh = 1.16 * self.size
        if not st.vertical and len(self.rows) > 1 and self.kicker:          # three lines beside a face: closer together, under it
            self.lh, self.pad_y, self.head = 1.10 * self.size, px(11), self.k_size + px(5)
        inner = max([st.measure(r, "label", self.size) for r in self.rows] + ([st.measure(self.kicker, "label", self.k_size)] if self.kicker else []))
        bottom = self.y + self.h
        self.w = inner + 2 * self.pad_x + self.strip
        self.h = 2 * self.pad_y + self.head + len(self.rows) * self.lh - px(8)
        self.y = bottom - self.h
        self.settle = LAND + 0.15
        self.exit_at = max(self.dur - 0.2, self.settle)

    def draw(self, cv: Canvas, t: float) -> None:
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        out = _leave(self, t, 0.2)
        grow = props.spring(t, 0.0, LAND, 0.7) * out
        if grow <= 0.03:
            return
        turn = kit.box_tilt(st) - 7 * props.ring(t, 0.0, 0.8, 1.5)
        x, y = self.x, self.y
        with kit.tilted(cv, turn * (0.3 + 0.7 * out), x, y + self.h, grow):
            _plate(cv, self, x, y, self.w, self.h, self.strip, max(1 - t / 0.9, 0.0))
            tx, words = x + self.strip + self.pad_x, on(st, c["paper"])
            if self.kicker:
                kit.text(cv, st, self.kicker, tx, y + self.pad_y + self.k_size * 0.82, "label", self.k_size, words, alpha=0.7)
            for k, row in enumerate(self.rows):
                kit.text(cv, st, row, tx, y + self.pad_y + self.head + k * self.lh + self.size * 0.8, "label", self.size, words)
            if t >= 0.2 and out >= 1:                               # the marker lands on it
                jump = px(4) * props.sway(st, t, 0.0, 2) + px(60) * (1 - motion.ease_out(motion.progress(t, 0.2, 0.3)))
                kit.draw_element("marker", cv, st, x + self.w - px(34), y - px(12) - jump, t, scale=0.9)
