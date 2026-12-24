"""The pixels of the drawn transitions: two pictures in, one out, for a progress `p` between 0 and 1.

It works on the video's own planes (luma at full size, the two color planes at half: "nv12"), never on RGB: half
the pixels to move, and what a transition does not touch keeps the exact values of the clip it comes from, so its
first and last frames are the neighbours' own. The geometry is domain/transition_motion.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...domain import transition_motion as tm

BLUR_SHARE = 0.35           # slide: how much of the way of one frame is blurred along it…
BLUR_MOST = 0.035           # …and at most this share of the frame
SHADOW = 0.26               # the darkest a soft shadow gets
GLINT = 0.3                 # opacity of the light line along the edge of a facet
GLOW = 0.3                  # …and of the halo of the dot
TRAIL = 7                   # positions of the dot before this one that its tail joins…
TRAIL_STEP = 0.3            # …this many frames apart
RIM = 0.16                  # the dark edge of the dot, as a share of its radius…
DARK = 0.85                 # …and its opacity
BAND = 96                   # rows of a picture mixed at a time: they fit in the processor's own memory
LOW = 8                     # shadows are drawn this many times smaller


@dataclass
class Planes:
    """A picture: luma (H×W) and color (H/2×W/2×2), limited range as in the video."""

    y: np.ndarray
    uv: np.ndarray

    @classmethod
    def of(cls, raw, W: int, H: int) -> Planes:
        a = np.frombuffer(raw, np.uint8)
        return cls(a[:W * H].reshape(H, W), a[W * H:].reshape(H // 2, W // 2, 2))


def yuv(color: str) -> tuple[int, int, int]:
    """"#RRGGBB" in the planes of the video (BT.709, limited range)."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return (round(16 + (46.742 * r + 157.243 * g + 15.874 * b) / 256), round(128 + (-25.765 * r - 86.674 * g + 112.439 * b) / 256),
            round(128 + (112.439 * r - 102.129 * g - 10.310 * b) / 256))


class Painter:
    """One transition between two pictures of W×H pixels."""

    def __init__(self, name: str, W: int, H: int, marks: tm.Marks, n: int):
        import cv2

        self.cv2, self.W, self.H, self.marks, self.n = cv2, W, H, marks, max(n, 2)
        self.name = tm.drawable(name, marks, W, H)
        self.point = tm.opens_from(name, marks) if self.name == "wipe_circle" else marks.point
        self._room: dict = {}
        self._screen: tuple | None = None                       # through: the tone of the screen it goes into
        if self.name == "wipe_circle":
            (cx, cy), _, _ = tm.circle(0, W, H, self.point)
            self._far = [np.sqrt((np.arange(w, dtype=np.float32) * k + (k - 1) / 2 + 0.5 - cx)[None, :] ** 2
                                 + (np.arange(h, dtype=np.float32) * k + (k - 1) / 2 + 0.5 - cy)[:, None] ** 2)
                         for w, h, k in ((W, H, 1), (W // 2, H // 2, 2))]
        elif self.name == "crystal":
            self._facets = tm.facets(W, H, marks.point)
        elif self.name == "follow":
            self._ink = yuv(marks.color)
        self.side = tm.side_of(marks.leave, W, H) if self.name == "follow" else "right"

    def frame(self, old: Planes, new: Planes, p: float) -> Planes:
        """The picture at `p`; at the ends, the very pictures given."""
        if p <= 0:
            return old
        paint = getattr(self, f"_{self.name}")      # (kept in self it would be a cycle: the planes would outlive the painter)
        return new if p >= 1 else paint(old, new, p)

    # ── moving and mixing planes ─────────────────────────────────────────────
    def _planes(self, key: str) -> Planes:
        """A picture to work on, in memory that is used again for every frame."""
        if key not in self._room:
            self._room[key] = Planes(np.empty((self.H, self.W), np.uint8), np.empty((self.H // 2, self.W // 2, 2), np.uint8))
        return self._room[key]

    def _place(self, src: Planes, zoom: float, dx: float, dy: float, key: str) -> Planes:
        """src enlarged by `zoom` and moved: x' = zoom·x + dx. Beyond its edges, its edge goes on."""
        cv2, out = self.cv2, self._planes(key)
        for k, (a, b) in enumerate(((src.y, out.y), (src.uv, out.uv))):
            s = 1.0 if k == 0 else 0.5
            m = np.array([[zoom, 0, 0.5 * zoom - 0.5 + dx * s], [0, zoom, 0.5 * zoom - 0.5 + dy * s]], np.float64)
            cv2.warpAffine(a, m, (b.shape[1], b.shape[0]), dst=b, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return out

    def _slide(self, src: Planes, dx: int, dy: int, key: str) -> Planes:
        """src moved by an even number of whole pixels along one side; beyond its edge, its edge goes on."""
        out = self._planes(key)
        for k, (a, b) in enumerate(((src.y, out.y), (src.uv, out.uv))):
            d = (dy or dx) // (1 if k == 0 else 2)
            if not dy:                                          # sideways: the same on the turned picture
                a, b = a.swapaxes(0, 1), b.swapaxes(0, 1)
            n = a.shape[0]
            d = min(max(d, 1 - n), n - 1)
            if d >= 0:
                b[d:], b[:d] = a[:n - d], a[:1]
            else:
                b[:d], b[d:] = a[-d:], a[-1:]
        return out

    def _mix(self, under: np.ndarray, over: np.ndarray, level: np.ndarray) -> None:
        """over on top of under, in place; level: float32, 0-1, the size of the plane."""
        self.cv2.blendLinear(over, under, level, 1.0 - level, dst=under)

    def _dim(self, plane: np.ndarray, level) -> None:
        """Takes light away from a luma plane, in place (16 is black). level: what is left of it."""
        cv2 = self.cv2
        if np.isscalar(level):
            cv2.convertScaleAbs(plane, dst=plane, alpha=float(level), beta=16 * (1 - float(level)))
        else:
            plane[:] = cv2.add(cv2.multiply(plane, level, dtype=cv2.CV_32F), 16 * (1 - level), dtype=cv2.CV_8U)

    # ── the transitions ──────────────────────────────────────────────────────
    def _wipe_circle(self, old: Planes, new: Planes, p: float) -> Planes:
        cv2, W, H = self.cv2, self.W, self.H
        (cx, cy), r, soft = tm.circle(p, W, H, self.point)
        w = tm.weight(p)
        out = self._place(old, 1 + 0.05 * w, -0.05 * w * cx, -0.05 * w * cy, "out")
        z = 0.07 * (1 - w)
        inside = self._place(new, 1 + z, -z * cx, -z * cy, "in") if z > 1e-4 else new
        ring = 0.05 * min(W, H)                                 # a soft shadow around the opening gives it depth
        for k, (a, b, far) in enumerate(((out.y, inside.y, self._far[0]), (out.uv, inside.uv, self._far[1]))):
            s = 1 if k == 0 else 2
            x0, x1 = max(int((cx - r - ring) / s) - 1, 0), min(int((cx + r + ring) / s) + 2, a.shape[1])
            y0, y1 = max(int((cy - r - ring) / s) - 1, 0), min(int((cy + r + ring) / s) + 2, a.shape[0])
            if x1 <= x0 or y1 <= y0:
                continue
            for top in range(y0, y1, BAND):
                spot = (slice(top, min(top + BAND, y1)), slice(x0, x1))
                d = cv2.subtract(far[spot], float(r))           # pixels outside the circle
                part = np.ascontiguousarray(a[spot])
                if k == 0:
                    away = np.clip(d / np.float32(ring), 0, 1)
                    self._dim(part, 1 - np.float32(SHADOW * tm.smooth(p, 0, 0.15)) * (1 - away) ** 2)
                self._mix(part, np.ascontiguousarray(b[spot]), np.clip(0.5 - d / np.float32(soft), 0, 1))
                a[spot] = part
        return out

    def _crystal(self, old: Planes, new: Planes, p: float) -> Planes:
        cv2, W, H = self.cv2, self.W, self.H
        z = 0.06 * (1 - tm.weight(p))
        out = self._place(new, 1 + z, -z * W / 2, -z * H / 2, "out")
        poses = [(f, *tm.facet_pose(f, p, W, H)) for f in self._facets]
        pieces = []
        for f, h, level, lit in sorted(poses, key=lambda x: -x[0].delay):     # the first to go is the nearest one
            if level > 0.004:
                pieces.append((h, np.array([tm.through_point(h, *c) for c in f.corners], np.float32), level, lit))
        shade = np.zeros((H // LOW + 1, W // LOW + 1), np.uint8)
        drop = 0.02 * min(W, H) * tm.smooth(p, 0, 0.4)
        for _, quad, level, _ in pieces:
            cv2.fillConvexPoly(shade, np.round((quad + (0, drop)) / LOW * 16).astype(np.int32), int(255 * level), cv2.LINE_AA, 4)
        size = max(int(0.03 * min(W, H) / LOW) * 2 + 1, 3)
        shade = cv2.resize(cv2.GaussianBlur(shade, (size, size), 0), (W, H), interpolation=cv2.INTER_LINEAR)
        out.y[:] = cv2.subtract(out.y, cv2.multiply(cv2.subtract(out.y, 16), shade, scale=SHADOW * tm.smooth(p, 0, 0.12) / 255))
        for h, quad, level, lit in pieces:
            self._facet(out, old, np.array(h, np.float64), quad, level, lit, p)
        return out

    def _facet(self, out: Planes, old: Planes, h: np.ndarray, quad: np.ndarray, level: float, lit: float, p: float) -> None:
        cv2, W, H = self.cv2, self.W, self.H
        x0, y0 = (max(int(math.floor(v)) - 2, 0) // 2 * 2 for v in quad.min(axis=0))
        x1, y1 = (min(int(math.ceil(v)) + 3, m) // 2 * 2 for v, m in zip(quad.max(axis=0), (W, H)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        thin = max(min(W, H) / 540, 1.0)
        for k, (a, b) in enumerate(((out.y, old.y), (out.uv, old.uv))):
            s = 1 if k == 0 else 2
            ox, oy, w, h1 = x0 // s, y0 // s, (x1 - x0) // s, (y1 - y0) // s
            # pixel centres: +0.5 before, back to the frame's scale, the facet's move, and the way back
            inn = np.array([[s, 0, s / 2], [0, s, s / 2], [0, 0, 1]], np.float64)
            back = np.array([[1 / s, 0, -ox - 0.5], [0, 1 / s, -oy - 0.5], [0, 0, 1]], np.float64)
            moved = cv2.warpPerspective(b, back @ h @ inn, (w, h1), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            shape = np.zeros((h1, w), np.uint8)
            pts = np.round(((quad / s) - (ox, oy)) * 16).astype(np.int32)
            cv2.fillConvexPoly(shape, pts, 255, cv2.LINE_AA, 4)
            if k == 0:
                self._dim(moved, 1 + (lit - 1) * level)
                line = np.zeros((h1, w), np.uint8)
                cv2.polylines(line, [pts], True, 255, int(round(thin * 2)), cv2.LINE_AA, 4)
                edge = cv2.multiply(line, 1.0, scale=GLINT * tm.smooth(p, 0, 0.12) / 255, dtype=cv2.CV_32F)
                self._mix(moved, np.full_like(moved, 226), edge)
            spot = (slice(oy, oy + h1), slice(ox, ox + w))
            part = np.ascontiguousarray(a[spot])
            self._mix(part, moved, cv2.multiply(shape, 1.0, scale=level / 255, dtype=cv2.CV_32F))
            a[spot] = part

    def _blank(self, out: Planes, old: Planes, area: tm.Box, d: tm.Dive) -> None:
        """The area turns into a plain screen of its own background, so that nothing is read under the next picture."""
        if d.window:                                            # (where it is by now)
            area = tuple((v - m) / d.zoom for v, m in zip(d.opening, (d.dx, d.dy, d.dx, d.dy)))
        x0, y0, x1, y1 = (max(int(v) // 2, 0) for v in area)
        if self._screen is None:                                # its commonest tone, found once
            y = old.y[y0 * 2:y1 * 2, x0 * 2:x1 * 2][::3, ::3]
            tone = int(np.bincount(y.ravel() >> 3).argmax()) * 8 + 4
            uv = old.uv[y0:y1, x0:x1][::2, ::2].reshape(-1, 2)
            self._screen = (tone, *(int(v) for v in np.median(uv, axis=0)))
        box = tuple(v * d.zoom + m for v, m in zip(area, (d.dx, d.dy, d.dx, d.dy)))
        for a, value, s in ((out.y, self._screen[0], 1), (out.uv, self._screen[1:], 2)):
            ox, oy = max(int(box[0] / s), 0), max(int(box[1] / s), 0)
            ex, ey = min(int(math.ceil(box[2] / s)), a.shape[1]), min(int(math.ceil(box[3] / s)), a.shape[0])
            if ex <= ox or ey <= oy:
                return
            spot = (slice(oy, ey), slice(ox, ex))
            part = np.ascontiguousarray(a[spot])
            flat = np.empty_like(part)
            flat[:] = value
            if d.window:                                        # so close, the round corners of the screen are seen: they stay
                h, w = part.shape[:2]
                self._mix(part, flat, self._opening(d, s, ox, oy, w, h, d.empty))
                a[spot] = part
                continue
            a[spot] = self.cv2.addWeighted(flat, d.empty, part, 1 - d.empty, 0)

    def _through(self, old: Planes, new: Planes, p: float, leaving: bool = False) -> Planes:
        cv2, W, H = self.cv2, self.W, self.H
        area = tm.usable_area(self.marks.area, W, H)
        d = tm.dive(p, W, H, area, leaving and W > H, tm.corners_at(self.marks, 1 - p if leaving else p), self.marks.square)
        out = self._place(old, d.zoom, d.dx, d.dy, "out")
        if d.empty > 0 and d.level < 1:                          # (under a whole sheet nobody sees it)
            self._blank(out, old, area, d)
        self._dim(out.y, d.lit)
        x0, y0 = (max(int(math.floor(v)), 0) // 2 * 2 for v in d.opening[:2])
        x1, y1 = (min(int(math.ceil(v / 2)) * 2, m) for v, m in zip(d.opening[2:], (W, H)))
        if x1 - x0 < 2 or y1 - y0 < 2 or d.level <= 0:
            return out
        raised = leaving and H >= W and d.window is None            # a sheet as narrow as the frame needs an edge to be seen as one
        if raised:
            self._edge(out.y, d, lambda far, m: -np.float32(SHADOW * d.level) * (1 - np.clip(far / m, 0, 1)) ** 2 * (far > 0))
        k = (d.sheet[2] - d.sheet[0]) / W                       # how large the next picture is drawn
        src, half = new, 1
        while k * half < 0.6 and half < 8:                      # much smaller: from a reduced copy, so it does not flicker
            half *= 2
        for i, (a, b) in enumerate(((out.y, src.y), (out.uv, src.uv))):
            s = 1 if i == 0 else 2
            if half > 1:
                b = cv2.resize(b, (max(b.shape[1] // half, 1), max(b.shape[0] // half, 1)), interpolation=cv2.INTER_AREA)
            zx, zy = k * (W / s) / b.shape[1], k * (H / s) / b.shape[0]
            ox, oy, w, h = x0 // s, y0 // s, (x1 - x0) // s, (y1 - y0) // s
            m = np.array([[zx, 0, 0.5 * zx - 0.5 + d.sheet[0] / s - ox], [0, zy, 0.5 * zy - 0.5 + d.sheet[1] / s - oy]], np.float64)
            if d.window and k > 1 - 1e-9:                       # it is in its place: only the window goes on opening
                moved = b[oy:oy + h, ox:ox + w]
            else:
                moved = cv2.warpAffine(b, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            for top in range(0, h, BAND):
                rows = min(BAND, h - top)
                spot = (slice(oy + top, oy + top + rows), slice(ox, ox + w))
                part = np.ascontiguousarray(a[spot])
                self._mix(part, np.ascontiguousarray(moved[top:top + rows]), self._opening(d, s, ox, oy + top, w, rows, d.level))
                a[spot] = part
        if raised:
            thin = max(min(W, H) / 400, 1.0)
            self._edge(out.y, d, lambda far, m: np.float32(GLINT * d.level) * np.clip(1.5 - np.abs(far + thin) / thin, 0, 1))
        return out

    def _edge(self, plane: np.ndarray, d: tm.Dive, light) -> None:
        """Light added (or taken away) around the border of the sheet. light(pixels outside it, how far it may reach) → its
        share, -1 to 1."""
        m = 0.05 * min(self.W, self.H)
        a, b, c, e = d.opening
        r = max(min(d.corner, (c - a) / 2, (e - b) / 2), 0.5)
        x0, y0, x1, y1 = max(int(a - m), 0), max(int(b - m), 0), min(int(c + m) + 1, self.W), min(int(e + m) + 1, self.H)
        deep = r + 3 * max(min(self.W, self.H) / 400, 1.0)               # nothing changes further inside than this
        left, right = min(int(a + deep) + 1, x1), max(int(c - deep), x0)
        top, low = min(int(b + deep) + 1, y1), max(int(e - deep), y0)
        if left >= right or top >= low:
            strips = [(x0, y0, x1, y1)]
        else:
            strips = [(x0, y0, x1, top), (x0, low, x1, y1), (x0, top, left, low), (right, top, x1, low)]
        for sx0, sy0, sx1, sy1 in strips:
            for y in range(sy0, sy1, BAND):
                rows = slice(y, min(y + BAND, sy1))
                xs, ys = np.arange(sx0, sx1, dtype=np.float32) + 0.5, np.arange(rows.start, rows.stop, dtype=np.float32) + 0.5
                if not len(xs):
                    continue
                dx, dy = np.maximum(a + r - xs, xs - c + r)[None, :], np.maximum(b + r - ys, ys - e + r)[:, None]
                far = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - r
                part = plane[rows, sx0:sx1].astype(np.float32)
                share = light(far.astype(np.float32), m)
                plane[rows, sx0:sx1] = np.clip(part + np.where(share > 0, 235 - part, part - 16) * share, 0, 255).astype(np.uint8)

    def _opening(self, d: tm.Dive, s: int, ox: int, oy: int, w: int, h: int, level: float) -> np.ndarray:
        """The rounded window the next picture is seen through, soft at its edge."""
        soft = max(0.006 * min(self.W, self.H) / s, 1.0)
        xs, ys = np.arange(w, dtype=np.float32) + ox + 0.5, np.arange(h, dtype=np.float32) + oy + 0.5
        a, b, c, e = (v / s for v in d.opening)
        r = max(min(d.corner / s, (c - a) / 2, (e - b) / 2), soft / 2)      # (inside it, whole)
        if d.window:                                            # the area as it is drawn, which may be turned
            far = [np.float32(q) * xs[None, :] + (np.float32(v) * ys + np.float32(m / s + r))[:, None] for q, v, m in tm.sides(d.window)]
            far = self.cv2.magnitude(np.maximum(np.maximum(far[1], far[3]), 0), np.maximum(np.maximum(far[0], far[2]), 0))
            return np.clip((r + soft / 2 - far) / soft, 0, 1) * np.float32(level)

        def out(v, lo, hi, end):                                # how far beyond the straight part (an edge past the frame: none)
            low = np.maximum(lo + r - v, 0) if lo > 0.5 else np.zeros_like(v)
            high = np.maximum(v - (hi - r), 0) if hi < end - 0.5 else np.zeros_like(v)
            return np.maximum(low, high)

        dx, dy = out(xs, a, c, self.W / s), out(ys, b, e, self.H / s)
        far = self.cv2.sqrt(self.cv2.add(np.repeat((dx * dx)[None, :], h, 0), np.repeat((dy * dy)[:, None], w, 1)))
        return np.clip((r + soft / 2 - far) / soft, 0, 1).astype(np.float32) * np.float32(level)

    def _out_of(self, old: Planes, new: Planes, p: float) -> Planes:
        """`through` backwards. In a wide frame the screen it comes out of is there, whole, from the start; in the others,
        where it is nearly as wide as the frame, it lights up at the end, when the sheet is gone from it."""
        return self._through(new, old, 1 - p, leaving=True)

    def _glide(self, old: Planes, new: Planes, p: float) -> Planes:
        cv2, W, H = self.cv2, self.W, self.H
        (ax, ay), (bx, by), speed = tm.slide(p, W, H, self.side)
        ax, ay, bx, by = (2 * round(v / 2) for v in (ax, ay, bx, by))      # whole pixels of the color planes too
        out = self._slide(old, ax, ay, "out")
        flat = self.side in ("top", "bottom")
        span, at = (H, by) if flat else (W, bx)
        soft = 0.09 * span * math.sin(math.pi * tm.weight(p))   # the edge between them is a gradient, not a line
        come = self._slide(new, bx, by, "in")
        for k, (a, b) in enumerate(((out.y, come.y), (out.uv, come.uv))):
            s = 1 if k == 0 else 2
            n = a.shape[0] if flat else a.shape[1]
            v = np.arange(n, dtype=np.float32) + 0.5
            inside = (v - at / s) if at > 0 else (at + span) / s - v         # how far inside the next picture
            ramp = np.clip(inside / max(soft / s, 1.0), 0, 1)
            ramp = (ramp * ramp * (3 - 2 * ramp)).astype(np.float32)
            keep = np.flatnonzero(ramp > 0)
            if len(keep) == 0:
                continue
            i, j = int(keep[0]), int(keep[-1]) + 1
            top, end = (i, j) if flat else (0, a.shape[0])
            for y in range(top, end, BAND):
                spot = (slice(y, min(y + BAND, end)), slice(None) if flat else slice(i, j))
                part = np.ascontiguousarray(a[spot])
                level = np.repeat(ramp[spot[0]][:, None], part.shape[1], 1) if flat else np.repeat(ramp[None, i:j], part.shape[0], 0)
                self._mix(part, np.ascontiguousarray(b[spot]), level)
                a[spot] = part
        reach = min(BLUR_SHARE * speed / (self.n - 1), BLUR_MOST * span)
        if reach >= 2:                                          # it is going fast: blurred along its way, like a real camera
            for plane, r in ((out.y, reach), (out.uv, reach / 2)):      # (a bell, not a box: a box shows each letter twice)
                k = max(int(r * 0.6), 1) | 1
                for _ in range(2):                              # two boxes in a row make the bell, at the cost of a box
                    cv2.blur(plane, (1, k) if flat else (k, 1), dst=plane, borderType=cv2.BORDER_REPLICATE)
        return out

    def _follow(self, old: Planes, new: Planes, p: float) -> Planes:
        cv2, W, H = self.cv2, self.W, self.H
        out = self._glide(old, new, p)
        (x, y), size = tm.dot(p, W, H, self.side, self.marks.leave, self.marks.land)
        r = 0.02 * min(W, H) * size
        if r < 0.5:
            return out
        tail = tm.tail(p, W, H, self.side, self.marks.leave, self.marks.land, TRAIL_STEP / (self.n - 1), TRAIL)
        halo = 3.2 * r
        xs, ys = [q[0] for q in tail], [q[1] for q in tail]
        x0, y0 = max(int(min(xs) - halo) // 2 * 2, 0), max(int(min(ys) - halo) // 2 * 2, 0)
        x1, y1 = min(int(max(xs) + halo) // 2 * 2 + 2, W), min(int(max(ys) + halo) // 2 * 2 + 2, H)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return out
        ball = np.zeros((y1 - y0, x1 - x0), np.uint8)

        def at(q):
            return int(round((q[0] - x0) * 16)), int(round((q[1] - y0) * 16))

        for k in range(TRAIL - 1, 0, -1):                       # a tail that thins out and fades
            thick = max(int(round(1.7 * r * (1 - k / TRAIL))), 1)
            cv2.line(ball, at(tail[k]), at(tail[k - 1]), int(200 * (1 - k / TRAIL)), thick, cv2.LINE_AA, 4)
        cv2.circle(ball, at((x, y)), int(round(r * 16)), 255, -1, cv2.LINE_AA, 4)
        thin = max(r * RIM, 1.0)                                # a thin dark edge, so it is seen over anything
        dark = np.zeros_like(ball)
        cv2.circle(dark, at((x, y)), int(round((r + thin) * 16)), int(DARK * size * 255), -1, cv2.LINE_AA, 4)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        glow = np.clip(1 - ((xx - x) ** 2 + (yy - y) ** 2) / (halo * halo), 0, 1) ** 2 * (GLOW * size)
        half = ((x1 - x0) // 2, (y1 - y0) // 2)
        ink, u, v = self._ink
        layers = ((glow.astype(np.float32), ink, (u, v)), (dark.astype(np.float32) / 255, 20, (128, 128)),
                  (ball.astype(np.float32) / 255, ink, (u, v)))
        for a, lv, value, s in ((a, lv, value, s) for level, y, c in layers for a, lv, value, s in (
                (out.y, level, y, 1), (out.uv, cv2.resize(level, half, interpolation=cv2.INTER_AREA), c, 2))):
            spot = (slice(y0 // s, y1 // s), slice(x0 // s, x1 // s))
            part = np.ascontiguousarray(a[spot])
            self._mix(part, np.full(part.shape, value, np.uint8), lv)
            a[spot] = part
        return out
