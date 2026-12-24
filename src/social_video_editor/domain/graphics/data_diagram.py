"""`diagram` in the solid look: the things stand on lit plinths on a board seen from above, joined by cables; the camera
follows the packet from one to the next and opens at the end, when everything is read at once.

The layout is worked out for that last picture (the wide shot): the places on the board, how the cables go around the
things and where their labels sit without covering anything. The rest of the shot is the same board from nearer.
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from ..models import PlanError
from . import kit, motion, solids, space
from .camera import pulse_of
from .canvas import Canvas
from .colors import contrast, mix, to_oklab
from .icons import ICONS, icon_ink, label_icon
from .paths import Path, Point, circle, poly, rect
from .scene import template
from .spec import required, split_list
from .templates import Diagram as FlatDiagram
from .templates import _icon_name, arrivals
from .theme import ink

Box = tuple[float, float, float, float]
MOST = 8                       # things
FOV, PITCH = 24.0, 50.0
PLINTH, RISE = 0.62, 0.15      # radius and height of a plinth
THING = 1.24                   # size of what stands on it
CABLE = 0.2                    # width of a cable
LEAST = 80                     # pixels of a thing at 1080: smaller is not read
RATE = 60                      # the way of the packet is worked out this many times a second
PAUSE, MOVE = 0.3, 0.28        # seconds the camera rests when something arrives, and the least it takes to go to the next two


def _hits(a: Box, b: Box, air: float = 0.0) -> float:
    """How much two boxes overlap, as a share of the smaller one (0 = apart)."""
    w = min(a[2], b[2]) - max(a[0], b[0]) + air
    h = min(a[3], b[3]) - max(a[1], b[1]) + air
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])), 1.0)


def _curve(a: Point, b: Point, bow: float, square: float = 0.6, n: int = 28) -> list[Point]:
    """From a to b, bent sideways by `bow`; the less `square`, the more it leaves and arrives sideways."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    far = math.hypot(dx, dz) or 1.0
    nx, nz = -dz / far, dx / far
    out = []
    for i in range(n + 1):
        u = i / n
        k = bow * (1 - (2 * u - 1) ** 2) ** square
        out.append((a[0] + dx * u + nx * k, a[1] + dz * u + nz * k))
    return out


def _trimmed(pts: list[Point], a: Point, b: Point, off: float) -> list[Point]:
    """The part of a line that is outside the plinths of its two ends."""
    kept = [p for p in pts if math.dist(p, a) > off and math.dist(p, b) > off]
    return kept if len(kept) > 4 else pts[len(pts) // 2 - 3:len(pts) // 2 + 3]


class _View:
    """The board from one place of the camera."""

    def __init__(self, cam: space.Camera):
        self.cam = cam
        self.axes = np.array(cam.axes)
        self.target = np.array(cam.target)

    def __call__(self, pts) -> np.ndarray:
        """(x, y, pixels per unit) of points of the world (n × 3)."""
        d = (np.asarray(pts, float) - self.target) @ self.axes.T
        k = self.cam.focal / np.maximum(self.cam.distance - d[:, 2], 0.05 * self.cam.distance)
        return np.stack([self.cam.center[0] + d[:, 0] * k, self.cam.center[1] - d[:, 1] * k, k], axis=1)

    def one(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        return tuple(self([(x, y, z)])[0].tolist())

    def ground(self, sx: float, sy: float) -> Point:
        """The place of the board (x, z) under a pixel."""
        r, u, b = self.cam.axes
        dx, dy, f = sx - self.cam.center[0], self.cam.center[1] - sy, self.cam.focal
        ray = [r[i] * dx + u[i] * dy - b[i] * f for i in range(3)]
        eye = self.cam.eye
        k = eye[1] / max(-ray[1], 1e-6)
        return eye[0] + ray[0] * k, eye[2] + ray[2] * k


@template("diagram")
class Diagram(FlatDiagram):
    """How something works: 2-8 things on a board and the cables between them. The camera follows what travels, one
    step at a time, and opens at the end. Same keys as ever: nodes, edges, icons, title, layout (docs/GRAPHICS.md)."""

    camera = "none"                                        # it has its own (an asked `camera` still moves the picture)
    scales = (1.0,)
    flat = FlatDiagram
    still_place = True
    through = 0.42                      # the ground its town stands on

    # ── reading ──────────────────────────────────────────────────────────────
    def layout(self) -> None:
        st, sp = self.st, self.spec
        names, given = [], []
        for item in split_list(required(sp, "nodes", "diagram")):
            name, _, color = item.partition(":")
            names.append(name.strip())
            given.append(color.strip() or None)
        n = len(names)
        if not 2 <= n <= MOST:
            raise PlanError(f"Graphic 'diagram' takes 2 to {MOST} nodes, not {n}")
        self.names = names
        asked = split_list(sp.get("icons"))
        if asked and len(asked) != n:
            raise PlanError(f"Graphic 'diagram': 'icons' needs one entry per node ({n}), not {len(asked)}")
        self.icons = [None if a == "-" else _icon_name(a) for a in asked] if asked else [label_icon(nm) for nm in names]
        for a, found in zip(asked, self.icons):
            if a != "-" and found is None:
                raise PlanError(f"Graphic 'diagram': no illustration called '{a}' ({', '.join(sorted(ICONS))})")
        own, inks = st.theme.get("icon_inks") or {}, solids.many_inks(st)
        self.fills = [(icon_ink(st, ic, g) if ic else ink(st.theme, g)) if g or ic in own else (inks[i % len(inks)], None)
                      for i, (ic, g) in enumerate(zip(self.icons, given))]
        self.color = inks[0]
        c = st.theme["colors"]                                         # the words on each color: the ones of the theme if they are read
        dark = max((c["bg"], c["ink"], c["paper"]), key=lambda k: -to_oklab(k)[0])
        self.over = [max((dark, "#FFFFFF"), key=lambda k, f=fill: contrast(k, f) * (1.5 if k == dark else 1.0)) for fill, _ in self.fills]
        parsed = self._links(self._step(n - 1) >= 0.1)
        self.flow = self._is_flow(parsed, sp.get("layout"))
        low = st.H < 1.5 * st.W                                        # (many things need the height)
        self.head = solids.Heading(self, st.px((92 if n < 6 else 80) if low else 108 if n < 6 else 96), 1 if low else 2)
        self.title_rows = self.head.rows
        self._times(parsed)
        self._places(parsed)
        self._journey()
        self._town()
        self.block = (min(self.span[0], st.safe_w), min(self.span[1], st.safe_h * self.fill))

    def _step(self, steps: int) -> float:
        """The seconds each of so many steps has, with the wide shot at the end taken off."""
        return (self.dur - min(0.3, 0.12 * self.dur) - min(max(0.27 * self.dur, 0.45), 2.0)) / max(steps, 1)

    def _times(self, parsed: list) -> None:
        """When each step starts. A short graphic plays them over one another; a long one takes its time."""
        self.t0 = min(0.3, 0.12 * self.dur)
        self.seg = min(self._step(len(parsed)), 2.3)
        if parsed and self.seg < 0.1:
            raise PlanError(f"Graphic 'diagram': {len(parsed)} steps do not fit in {self.dur} s (give it more 'dur')")
        self.follows = bool(parsed) and self.dur >= 2.4 and self.seg >= 0.9
        # it travels while the camera waits, and the camera goes to the next two things while it waits
        self.travel_dur = max(min(0.55 * self.seg, self.seg - PAUSE - MOVE), 0.3) if self.follows else max(0.75 * self.seg, 0.3)
        first = self.t0 + 0.1 * self.seg
        self.leaves = [first + i * self.seg for i in range(len(parsed))]
        self.arrives = [a + self.travel_dur for a in self.leaves]
        self.travels, self.gaps = [self.travel_dur] * len(parsed), [self.seg] * len(parsed)      # of each step, and what it has
        told = arrivals(self.spec, len(parsed), self.dur)
        if told:                                                       # it gets to each thing when the thing is said
            self.arrives = told[1:]
            self.gaps = [b - a for a, b in zip(told, told[1:], strict=False)]
            self.follows = self.dur >= 2.4 and self.arrives[0] >= 0.5 and all(g >= 0.9 for g in self.gaps[1:])
            self.travels = [min(0.55 * g, g - PAUSE - MOVE, 1.3) if self.follows and k else min(0.75 * g, 1.3) for k, g in enumerate(self.gaps)]
            self.leaves = [at - way for at, way in zip(self.arrives, self.travels, strict=True)]
        self.end = self.arrives[-1] if parsed else self.t0
        self.settle = min(self.end + (PAUSE + 0.75 if self.follows else 0.4), self.dur)

    # ── the wide shot ────────────────────────────────────────────────────────
    def _cells(self, parsed: list, swing: bool = False) -> list[Point]:
        """(column, row) of each thing. swing: what is alone in its step goes from side to side also next to a branch."""
        st, n = self.st, len(self.names)
        self.back: set = set()
        if self.flow:
            step, self.back = self._flow_steps(parsed)
            layers: list[list[int]] = [[] for _ in range(max(step) + 1)]
            order: dict[int, float] = {}
            for i in sorted(range(n), key=lambda i: (step[i], i)):
                before = [order[a] for a, b, _ in parsed if b == i and (a, b) not in self.back and a in order]
                layers[step[i]].append(i)
                order[i] = sum(before) / len(before) if before else 0.0
            looped = {i for edge in self.back for i in edge}
            out: list[Point] = [(0.0, 0.0)] * n
            for r, layer in enumerate(layers):
                layer.sort(key=lambda i: (order[i], i in looped, i))
                for k, i in enumerate(layer):
                    order[i] = k - (len(layer) - 1) / 2
                    # alone in its step: to one side and the other in turn, so the steps can be nearer
                    alone = len(layer) == 1 if swing else all(len(q) == 1 for q in layers[max(r - 1, 0):r + 2])
                    side = (1 if r % 2 else -1) if alone and len(layers) > 2 else 0
                    out[i] = (order[i] + (0.5 if len(layers) > 3 else 0.2) * side, r) if st.vertical else (
                        r + 0.42 * (k % 2), order[i] + 0.22 * side)
            return out
        if st.vertical:
            return [(0.5 if i % 2 else -0.5, float(i)) for i in range(n)] if n <= 5 else self._snake(bool(parsed))      # a zigzag down the board
        return [(float(i), 0.42 * (i % 2) if n > 2 else 0.0) for i in range(n)] if n <= 5 else self._snake(bool(parsed))

    def _snake(self, joined: bool = True, cols: int = 0) -> list[Point]:
        """Many things in little room, in rows (default: two by two in vertical, two rows in landscape). With cables each row
        turns back, so they make one path; without them nothing leads the eye and they are read as a text."""
        n, tall = len(self.names), self.st.vertical
        cols = cols or (2 if tall else -(-n // 2))
        last = n - (n - 1) // cols * cols                              # how many in the last row
        out = []
        for i in range(n):
            row, k = divmod(i, cols)
            back = joined and row % 2
            shift = 0.5 * (cols - last) * (-1 if back else 1) if i >= n - last else 0.0
            col = cols - 1 - k if back else k
            out.append((col + shift * (not joined), row + (0.22 * col if joined and cols == 2 else 0.0)))
        return out

    def _camera(self, spots: list[Point], area: Box, most: float) -> tuple[_View, float]:
        """The nearest camera from which everything is inside `area`, and the size of the smallest thing."""
        cx = sum(p[0] for p in spots) / len(spots)
        cz = sum(p[1] for p in spots) / len(spots)
        base = space.Camera(0.0, PITCH, 10.0, (cx, 0.0, cz), FOV, size=max(self.st.W, self.st.H))
        feet = [(x, 0.0, z) for x, z in spots]

        def union(view: _View) -> Box:
            boxes = [b for i in range(len(spots)) for b in self._boxes(view, spots, i)]
            return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)

        near, far = 3.0, 80.0
        for _ in range(12):
            mid = math.sqrt(near * far)
            view = _View(replace(base, distance=mid))
            b = union(view)
            if b[2] - b[0] <= area[2] - area[0] and b[3] - b[1] <= area[3] - area[1] and view(feet)[:, 2].max() <= most:
                far = mid
            else:
                near = mid
        cam = replace(base, distance=far)
        b = union(_View(cam))
        view = _View(replace(cam, center=((area[0] + area[2] - b[0] - b[2]) / 2, (area[1] + area[3] - b[1] - b[3]) / 2)))
        self.span = (b[2] - b[0], b[3] - b[1])
        return view, float(view(feet)[:, 2].min())

    def _boxes(self, view: _View, spots: list[Point], i: int) -> tuple[Box, Box]:
        """The thing `i` and its name on the screen."""
        x, z = spots[i]
        sx, sy, k = view.one(x, RISE, z)
        rows, size = self._name_at(i, k)
        w, h = solids.plate_size(self.st, rows, size)
        ty = view.one(x, 0.0, z + PLINTH)[1] + 0.06 * k + h / 2
        half = 0.5 * THING * k
        return (sx - half - 0.02 * k, sy - THING * k, sx + half + 0.1 * k, sy + 0.1 * k), (sx - w / 2, ty - h / 2, sx + w / 2, ty + h / 2)

    def _name_at(self, i: int, k: float) -> tuple[list[str], float]:
        """The rows and the size of a name when a thing is `k` pixels wide."""
        k = round(k / 4) * 4
        key = (i, k)
        if key not in self._names:
            st = self.st
            most = min(max(0.19 * k, st.px(34)), st.px(56))
            longest = max(st.measure(w, "label", solids.least(st)) + st.px(2) for w in self.names[i].split() or [""])
            self._names[key] = solids.fitted(st, self.names[i], "label", most, max(1.5 * k - most, st.px(120), min(longest, st.px(330))), 3)
        return self._names[key]

    def _places(self, parsed: list) -> None:
        st = self.st
        self._names: dict = {}
        x0, y0, x1, y1 = st.safe
        top = self.head.bottom + st.px(26) if self.head.rows else y0
        cells = self._cells(parsed)
        loops = any(self._around(i, j) for i, j, _ in parsed)
        side = st.px(56) if loops else st.px(8)
        under = st.px(40) if loops and not st.vertical else st.px(6)
        if self.back and not st.vertical:                                # room behind the things for what goes back
            top += st.px(110)
        area = (x0 + side, top, x1 - side, y1 - under)
        joined = [(i, j, solids.plate_size(st, [lb], st.px(32))[0] if lb else 0.0) for i, j, lb in parsed]
        found = self._best(cells, area, joined)
        if (found[0][3] < st.px(110) or found[0][5] >= 0.02) and len(cells) > 4:
            for cols in ((3, 4) if 1.5 * st.W > st.H > st.W / 1.5 else (0,)):
                found += self._best(self._snake(bool(parsed), cols), area, joined)
            found.sort(key=lambda b: -b[0])
        best = found[0]
        if self.flow and st.vertical and len(cells) > 4:
            found = sorted(found + self._best(self._cells(parsed, True), area, joined), key=lambda b: -b[0])
            best = found[0]
        tried = []
        for q, one in enumerate(found[:30]):                             # the first of the good ones where the cables and what they say have room
            if q and (one[5] >= 0.02 or one[3] < max(0.7 * best[3], st.px(LEAST))):
                continue
            _, self.spots, self.wide, self.s, self.span, self.clash = one
            self.boxes = [self._boxes(self.wide, self.spots, i) for i in range(len(self.spots))]
            self.centers = [((b[0][0] + b[0][2]) / 2, (b[0][1] + b[0][3]) / 2) for b in self.boxes]
            tangle = self._cables(parsed) + 3 * self._labels()
            tried.append((tangle + 0.8 * (best[0] - one[0]), q, dict(vars(self))))
            if tangle <= 0:
                break
        vars(self).update(min(tried, key=lambda x: x[:2])[2])
        n = len(self.names)
        if n > 5 and not self.fits():                                   # (up to five go to the flat one)
            raise PlanError(f"Graphic 'diagram': {n} things with these names do not fit in a frame of {st.W}×{st.H}: use fewer, shorter names or two graphics")

    def _best(self, cells: list[Point], area: Box, joined: list) -> list[tuple]:
        """[(score, places, camera, size of a thing, what it takes on the screen, how much things cover each other)], the best
        first: the distances between columns and rows at which the things are largest, apart, and there is some cable to see."""
        st, found = self.st, []
        for gx in (1.35, 1.6, 1.9, 2.25, 2.7, 3.2, 3.8, 4.5):
            for gz in (1.0, 1.2, 1.45, 1.75, 2.1, 2.5, 3.0, 3.6):
                spots = [(c * gx, r * gz) for c, r in cells]
                view, size = self._camera(spots, area, st.px(430))
                boxes = [self._boxes(view, spots, i) for i in range(len(spots))]
                clash = sum(_hits(a, b, st.px(10)) for i, ab in enumerate(boxes) for j, bb in enumerate(boxes) if j > i for a in ab for b in bb)
                cramped = 0.0
                for i, j, w in joined:
                    a, b = boxes[i][0], boxes[j][0]
                    if w and min(a[3], b[3]) - max(a[1], b[1]) > 0.4 * size:       # room between them for what the cable says
                        cramped += max(0.0, w + st.px(30) - (max(a[0], b[0]) - min(a[2], b[2]))) / w
                    cramped += 1.6 * max(0.0, 1.0 - (math.dist(spots[i], spots[j]) - 2 * PLINTH))
                fill = (self.span[0] / (area[2] - area[0])) * (self.span[1] / (area[3] - area[1]))
                score = size / st.px(170) + 0.5 * min(fill, 1.0) - 16 * clash - 0.45 * cramped / max(len(joined), 1)
                found.append((score, spots, view, size, self.span, clash))
        return sorted(found, key=lambda b: -b[0])

    def fits(self) -> bool:
        return self.clash < 0.02 and self.s >= self.st.px(LEAST)

    def _heart(self, i: int) -> Box:
        """The middle of a thing: a cable may pass behind its edges, not end behind it."""
        x0, y0, x1, y1 = self.boxes[i][0]
        return x0 + 0.2 * (x1 - x0), y0 + 0.45 * (y1 - y0), x1 - 0.2 * (x1 - x0), y1 - 0.1 * (y1 - y0)

    def _around(self, i: int, j: int) -> bool:
        return abs(i - j) > 1 or (i, j) in self.back

    # ── cables ───────────────────────────────────────────────────────────────
    def _screen(self, pts: list[Point]) -> list[Point]:
        return [(x, y) for x, y, _ in self.wide([(x, 0.0, z) for x, z in pts]).tolist()]

    def _cables(self, parsed: list) -> float:
        """Each cable bends as little as it can to go around the things, their names and the cables before it, and ends at
        the edge of its plinth. → how much they are over something, all together"""
        st = self.st
        solid = [b for pair in self.boxes for b in pair]
        gap = max(kit.element_box("marker", st, scale=self._runner_scale(self.s))) + st.px(6)
        self.edges, used, tangle = [], [], 0.0
        x0, _, x1, y1 = st.safe
        for i, j, label in parsed:
            a, b = self.spots[i], self.spots[j]
            far = math.dist(a, b)
            best = None
            both = any(q[:2] == (j, i) for q in parsed)                # there is another one back: each to its side
            for square, bow in ((q, w) for w in (0.12, -0.12, 0.35, -0.35, 0.6, -0.6, 0.9, -0.9, 1.25, -1.25, 1.7, -1.7, 2.2, -2.2, 2.8, -2.8, 3.6, -3.6, 4.6, -4.6) for q in ((0.6, 0.36, 0.2) if abs(w) > 0.5 else (0.6,))):
                if both and not 0.3 < abs(bow):
                    continue
                way = _trimmed(_curve(a, b, bow * min(1.0, 0.35 + far / 4), square, min(max(28, int(5 * far)), 80)), a, b, PLINTH + 0.1)
                on = self._screen(way)
                names = [self.boxes[i][1], self.boxes[j][1], *(self._heart(q) for q in (i, j))]             # it starts and ends clear of its two things and their names
                free = [q for q, (x, y) in enumerate(on) if not any(b[0] - gap < x < b[2] + gap and b[1] - gap < y < b[3] + gap for b in names)]
                if len(free) > 7:
                    way, on = way[free[0]:free[-1] + 1], on[free[0]:free[-1] + 1]
                cost, over = 0.55 * abs(bow) + 0.0001 * (bow < 0), 0.0
                cost += 5.0 * max(math.dist(way[-1], b) - PLINTH - 0.16, 0.0) + 0.5 * max(math.dist(way[0], a) - PLINTH - 0.16, 0.0)
                tip = max(len(on) // 6, 5)
                for k, (x, y) in enumerate(on):
                    ends = {i, j} if k < tip or k >= len(on) - tip else set()        # near its ends it may pass behind its own things
                    for m, box in enumerate(solid):
                        if box[0] - st.px(12) < x < box[2] + st.px(12) and box[1] - st.px(8) < y < box[3] + st.px(12):
                            mine = m // 2 in ends and m % 2 == 0
                            cost += (0.05 if mine else 0.22) * (28 / len(on))
                            over += 0.0 if mine else 1 / len(on)
                    if not (x0 < x < x1 and self.head.bottom < y < y1 + st.px(20)):
                        cost += 0.35 * (28 / len(on))
                    if any(abs(x - u) + abs(y - v) < 0.34 * self.s for u, v in used):
                        cost += 0.2 * (28 / len(on))
                        over += (0.5 if tip < k < len(on) - tip else 0.0) / len(on)
                cost += 12 * over
                if best is None or cost < best[0]:
                    best = (cost, way, on, over)
            _, way, on, over = best
            tangle += over
            used += on[len(on) // 7:-(len(on) // 7)]
            self.edges.append({"from": i, "to": j, "way": way, "pts": on, "label": label, "label_at": on[len(on) // 2], "anchor": "center", "free": True, "told": True})
        return tangle

    def _labels(self) -> int:
        """What the cables say, each in turn; when one is left without a place, it chooses before the others. → how many
        have none"""
        turn, best = [k for k, e in enumerate(self.edges) if e["label"]], None
        for _ in range(5):
            lost = self._say(turn)
            if best is None or len(lost) < best[0]:
                best = (len(lost), [dict(e) for e in self.edges])
            again = lost + [k for k in turn if k not in lost]
            if not lost or again == turn:
                break
            turn = again
        for e, kept in zip(self.edges, best[1]):
            e.update(kept)
        return best[0]

    def _say(self, turn: list[int]) -> list[int]:
        """What a cable says goes beside it: where its own cable is the nearest, and over no thing, plinth, name, cable or
        other label, nor on the way of the packet. → those that have no such place"""
        st, lost = self.st, []
        self.edge_size = min(max(0.14 * self.s, solids.least(st)), st.px(42))
        left, up, right, down = kit.element_box("marker", st, scale=self._runner_scale(self.s))
        taken = [b for pair in self.boxes for b in pair]
        for x, z in self.spots:
            on = self.wide([(x + PLINTH * 1.1 * a, 0.0, z + PLINTH * 1.1 * b) for a, b in ((-1, 0), (1, 0), (0, -1), (0, 1))])
            taken.append((on[:, 0].min(), on[:, 1].min(), on[:, 0].max(), on[:, 1].max()))
        if self.head.rows:
            taken.append((st.safe[0], 0.0, st.safe[2], self.head.bottom))
        said: list[Box] = []
        ways = [np.array(e["pts"]) for e in self.edges]
        half = 0.75 * CABLE * self.s

        def over(boxes: np.ndarray, others: np.ndarray, air: float) -> np.ndarray:
            """How much of each box is over the others (0 = nothing)."""
            w = np.minimum(boxes[:, None, 2], others[None, :, 2]) - np.maximum(boxes[:, None, 0], others[None, :, 0]) + air
            h = np.minimum(boxes[:, None, 3], others[None, :, 3]) - np.maximum(boxes[:, None, 1], others[None, :, 1]) + air
            return (np.clip(w, 0, None) * np.clip(h, 0, None)).sum(axis=1)

        def away(boxes: np.ndarray, pts: np.ndarray) -> np.ndarray:
            dx = np.maximum(np.maximum(boxes[:, None, 0] - pts[None, :, 0], pts[None, :, 0] - boxes[:, None, 2]), 0)
            dy = np.maximum(np.maximum(boxes[:, None, 1] - pts[None, :, 1], pts[None, :, 1] - boxes[:, None, 3]), 0)
            return np.hypot(dx, dy).min(axis=1)

        for m in turn:
            e, best = self.edges[m], None
            for lines, most in ((1, self.edge_size), (2, self.edge_size), (2, solids.least(st))):
                rows, size = solids.fitted(st, e["label"], "label", most, st.px(420) if lines == 1 else max(max(st.measure(x, "label", most) for x in e["label"].split()) + 1, st.px(150)), lines)
                w, h = solids.plate_size(st, rows, size)
                pts, n = ways[m], len(ways[m])
                at = np.arange(1, n - 1)
                run = pts[at + 1] - pts[at - 1]
                run /= np.maximum(np.linalg.norm(run, axis=1, keepdims=True), 1e-6)
                spots, costs = [], []
                for turned in (0, 180, 40, -40, 140, -140, 70, -70, 110, -110):      # square to the cable, on one side or the other, or aslant
                    c, q = math.cos(math.radians(turned)), math.sin(math.radians(turned))
                    nx, ny = -run[:, 1] * c - run[:, 0] * q, run[:, 0] * c - run[:, 1] * q
                    for more in (0, 14, 34, 62):
                        d = np.abs(nx) * (w / 2 + right) + np.abs(ny) * (h / 2 + max(up, down)) + st.px(8 + more)
                        spots.append(np.stack([pts[at, 0] + nx * d, pts[at, 1] + ny * d], axis=1))
                        costs.append(0.012 * np.abs(at - n / 2) + 0.002 * more + 0.12 * (turned % 180 != 0))
                xy, cost = np.concatenate(spots), np.concatenate(costs)
                xy[:, 0] = np.clip(xy[:, 0], st.safe[0] + w / 2 + st.px(6), st.safe[2] - w / 2 - st.px(6))
                boxes = np.concatenate([xy - (w / 2, h / 2), xy + (w / 2, h / 2)], axis=1)
                bad = over(boxes, np.array(taken), st.px(6)) / (w * h)
                if said:
                    bad += over(boxes, np.array(said), st.px(30)) / (w * h)
                bad += over(boxes, np.concatenate([np.concatenate([q - half, q + half], axis=1) for q in ways]), 0) / (w * h)
                own = away(boxes, pts)
                for k, q in enumerate(ways):
                    if k != m:
                        bad += 0.5 * (away(boxes, q) < 1.15 * own + st.px(10))
                bad += 0.5 * (own > 0.9 * self.s) + 9.0 * ((boxes[:, 1] < st.safe[1]) | (boxes[:, 3] > st.safe[3]))
                k = int(np.argmin(9 * bad + cost))
                if best is None or 9 * bad[k] + cost[k] < best[0]:
                    best = (9 * bad[k] + cost[k], bad[k], tuple(xy[k].tolist()), tuple(boxes[k].tolist()), rows, size)
                if bad[k] <= 1e-6:
                    break
            _, bad, e["label_at"], box, e["rows"], e["size"] = best
            e["free"] = bad <= 1e-6
            # over a name, a thing or another label neither of the two would be read: it is left out, and `warnings` says so
            e["told"] = e["free"] or float(over(np.array([box]), np.array(taken + said), 0)[0]) < 0.03 * (box[2] - box[0]) * (box[3] - box[1])
            lost += [] if e["free"] else [m]
            e["place"] = self.wide.ground(*e["label_at"])
            if e["told"]:
                said.append(box)
        return lost

    def warnings(self) -> list[str]:
        out = [e["label"] for e in self.edges if e["label"] and not e["told"]]
        tight = [e["label"] for e in self.edges if e["label"] and e["told"] and not e["free"]]
        again = "shorten what the arrows say, or use fewer things"
        return ([f"diagram: there is no room for {', '.join(repr(x) for x in out)}, left out: {again}"] if out else []) + (
            [f"diagram: there is little room for {', '.join(repr(x) for x in tight)}: {again}"] if tight else [])

    # ── the way of the camera ────────────────────────────────────────────────
    def _packet(self, t: float) -> tuple[Point, int]:
        """Where what travels is on the board at `t`, and which cable it is on (-1: it has not left)."""
        k = max((i for i, s in enumerate(self.leaves) if t >= s), default=-1)
        if k < 0:
            return (self.edges[0]["way"][0] if self.edges else self.spots[0]), -1
        way = self.edges[k]["way"]
        q = motion.ease_in_out(motion.progress(t, self.leaves[k], self.travels[k])) * (len(way) - 1)
        i = min(int(q), len(way) - 2)
        a, b, f = way[i], way[i + 1], q - i
        at = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        if k + 1 < len(self.edges) and t > self.arrives[k]:                    # over to where the next cable starts
            nxt, p = self.edges[k + 1]["way"][0], motion.progress(t, self.arrives[k], max(self.leaves[k + 1] - self.arrives[k], 0.01))
            at = (at[0] + (nxt[0] - at[0]) * p, at[1] + (nxt[1] - at[1]) * p)
        elif k + 1 == len(self.edges) and t > self.arrives[k]:                 # and at the end onto the plinth, off the tip of its arrow
            (cx, cz), p = self.spots[self.edges[k]["to"]], motion.ease_out(motion.progress(t, self.arrives[k], 0.3))
            far = math.dist(at, (cx, cz)) or 1.0
            rim = (cx + (at[0] - cx) * 0.8 * PLINTH / far, cz + (at[1] - cz) * 0.8 * PLINTH / far)
            at = (at[0] + (rim[0] - at[0]) * p, at[1] + (rim[1] - at[1]) * p)
        return at, k

    def _journey(self) -> None:
        """The shots: each step from as near as lets its two things, their names and what the cable says be seen whole
        between the title and the caption; several steps in one when that is almost as near. The camera waits while
        something travels, rests when it arrives, and is in the next place before that one leaves."""
        st, n = self.st, max(int(self.dur * RATE) + 2, 4)
        at = np.array([self._packet(i / RATE + 0.12)[0] for i in range(n)], float)
        pad = int(0.75 * RATE)
        bell = np.exp(-0.5 * (np.arange(-pad, pad + 1) / (0.2 * RATE)) ** 2)
        bell /= bell.sum()
        self._way = [np.convolve(np.concatenate([np.full(pad, v[0]), v, np.full(pad, v[-1])]), bell, "valid") for v in at.T]      # it leans to the packet
        self.top = self.head.bottom if self.head.rows else 0.0
        self.under = kit.caption_box(st, str(self.spec["caption"]))[1] if self.spec.get("caption") else float(st.H)
        cam = self.wide.cam
        wide = (*cam.target, math.log(cam.distance), *cam.center, PITCH, 0.0)
        self.keys: list[tuple[float, float, tuple]] = []                # (from, until, where the camera is)
        if not self.follows:
            self.keys = [(0.0, self.dur, wide)]
            return
        steps, k = [], 0
        near = 1.3 * sorted(self._shot([q])[1] for q in range(len(self.edges)))[len(self.edges) // 3]     # all from about as near: it goes along, not in and out
        while k < len(self.edges):
            shot, size = self._shot([k], near)
            last = k
            while last + 1 < len(self.edges):
                more, s = self._shot(list(range(k, last + 2)), near)
                if self.gaps[last + 1] >= 1.05 or (s < 0.72 * size and s < 0.95 * st.px(290)):
                    break
                last, shot = last + 1, more
            steps.append((k, last, shot))
            k = last + 1
        for q, (a, b, shot) in enumerate(steps):
            there = self.leaves[a] - (0.02 if q else 0.0)
            if q and self._holds(steps[q - 1][2], range(a, b + 1)):    # already whole in the last one: the camera takes its time
                there = self.arrives[b] - 0.12
            self.keys.append((there, self.arrives[b] + PAUSE, shot))
        come = tuple(u + (v - u) * 0.3 for u, v in zip(steps[0][2], wide))      # (already coming in at the cut)
        self.keys.insert(0, (-0.25, -0.25, come))
        out = min(0.75, max(self.dur - self.end - PAUSE, 0.3))
        self.keys.append((self.end + PAUSE + out, self.dur + 9, wide))

    def _bounds(self, view: _View, steps) -> tuple[Box, float]:
        """What the things of these steps, their names and what is said take on the screen, and the size of the smallest."""
        who = sorted({q for k in steps for q in (self.edges[k]["from"], self.edges[k]["to"])})
        boxes = [b for q in who for b in (self._boxes(view, self.spots, q)[0], self._name_box(view, q))]
        boxes += [self._label_box(view, self.edges[k]) for k in steps if self.edges[k]["label"] and self.edges[k]["told"]]
        size = min(view.one(self.spots[q][0], RISE, self.spots[q][1])[2] for q in who)
        return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)), size

    def _area(self, air: float) -> Box:
        """Where the camera keeps what is going on: between the title and the caption."""
        x0, y0, x1, y1 = self.st.safe
        top, low = (self.top + self.st.px(12) if self.head.rows else y0), min(y1, self.under - self.st.px(24))
        return x0 + air, top + air, x1 - air, low - air

    def _holds(self, shot: tuple, steps) -> bool:
        x, y, z, far, cx, cy, pitch, _ = shot
        b, _ = self._bounds(_View(replace(self.wide.cam, target=(x, y, z), distance=math.exp(far), center=(cx, cy), pitch=pitch)), steps)
        area = self._area(self.st.px(20))
        return b[0] >= area[0] and b[1] >= area[1] and b[2] <= area[2] and b[3] <= area[3]

    def _shot(self, steps: list[int], most: float = 1e9) -> tuple[tuple, float]:
        """(the place of the camera from which these steps are seen whole, how large a thing is in it)."""
        st, who = self.st, sorted({q for k in steps for q in (self.edges[k]["from"], self.edges[k]["to"])})
        area = self._area(st.px(44))
        spots = [self.spots[q] for q in who]
        mid = [(min(v) + max(v)) / 2 for v in zip(*spots)]
        base = replace(self.wide.cam, target=(mid[0], 0.3, mid[1]), center=(0.0, 0.0), pitch=PITCH - 4.0, yaw=0.0)

        close = min(max(1.6 * self.s, st.px(300)), st.px(400 if st.vertical else 330), most)
        near, far = 2.0, self.wide.cam.distance * 1.05
        for _ in range(12):
            dist = math.sqrt(near * far)
            b, size = self._bounds(_View(replace(base, distance=dist)), steps)
            if b[2] - b[0] <= area[2] - area[0] and b[3] - b[1] <= area[3] - area[1] and size <= close:
                far = dist
            else:
                near = dist
        b, size = self._bounds(_View(replace(base, distance=far)), steps)
        center = ((area[0] + area[2] - b[0] - b[2]) / 2, (area[1] + area[3] - b[1] - b[3]) / 2)
        return (*base.target, math.log(far), *center, base.pitch, 1.0), size

    def _at(self, t: float) -> _View:
        """The camera at `t`."""
        q = max((i for i, k in enumerate(self.keys) if t >= k[0]), default=0)
        _, until, where = self.keys[q]
        if t > until and q + 1 < len(self.keys):
            start, _, after = self.keys[q + 1]
            f = motion.ease_in_out(motion.progress(t, until, max(start - until, 0.01)))
            if q == 0:                                                 # from the cut: it was moving already
                f = motion.ease_out(motion.progress(t, until, max(start - until, 0.01)))
            where = tuple(a + (b - a) * f for a, b in zip(where, after))
        x, y, z, far, cx, cy, pitch, near = where
        i = min(max(t * RATE, 0.0), len(self._way[0]) - 1.001)
        k = int(i)
        px, pz = (float(v[k] + (v[k + 1] - v[k]) * (i - k)) for v in self._way)
        breath = 1.0 if self.follows else 1 + 0.035 * (1 - motion.ease_out(t / max(self.settle, 0.5)))       # a short one comes in from a bit farther
        lean, most = 0.1 * near, self.st.px(28) * math.exp(far) / self.wide.cam.focal        # (little: what is seen whole stays whole)
        dx, dz = (min(max((a - b) * lean, -most), most) for a, b in ((px, x), (pz, z)))
        return _View(replace(self.wide.cam, target=(x + dx, y, z + dz), distance=math.exp(far) * breath,
                             center=(cx, cy), yaw=1.6 * near * math.sin(0.9 * t + 0.4), pitch=pitch))

    def _seen(self, box: Box) -> float:
        """How much something is seen (0-1): it fades out before it goes behind the title or the caption."""
        soft = self.st.px(46)
        over = max(self.top + self.st.px(4) - box[1] if self.head.rows else 0.0, box[3] - self.under + self.st.px(4) if self.under < self.st.H else 0.0)
        return motion.clamp01(1 - over / soft)

    def _runner_scale(self, k: float) -> float:
        return min(max(k / self.st.px(165), 0.9), 2.2)

    def _marker(self, t: float) -> Point:
        """Where the packet is on the screen at `t`."""
        (x, z), _ = self._packet(t)
        return self._at(t).one(x, 0.05, z)[:2]

    def focus(self) -> Point:
        return self.centers[self.edges[-1]["to"]] if self.edges else self.st.center

    def pulse(self) -> float:
        return 0.6 * pulse_of(self.st.theme)

    # ── what surrounds it ────────────────────────────────────────────────────
    def _town(self) -> None:
        """Low blocks all over the board, away from everything that is read: the place the things are in."""
        st, rnd = self.st, motion.noise
        clear = [(b[0] - st.px(16), b[1] - st.px(16), b[2] + st.px(26), b[3] + st.px(16)) for pair in self.boxes for b in pair]
        for e in self.edges:
            if e["label"] and e["told"]:
                (x, y), (w, h) = e["label_at"], solids.plate_size(st, e["rows"], e["size"])
                clear.append((x - w / 2 - st.px(14), y - h / 2 - st.px(14), x + w / 2 + st.px(14), y + h / 2 + st.px(14)))
        ways = [p for e in self.edges for p in e["way"][::3]]
        (ax, az), (bx, bz) = self.wide.ground(-0.35 * st.W, -0.12 * st.H), self.wide.ground(1.35 * st.W, 1.12 * st.H)
        fx = self.wide.ground(1.35 * st.W, -0.12 * st.H)[0]
        mid = self.wide.cam.target[0]
        half = max(abs(v - mid) for v in (ax, bx, fx))
        pitch = max(0.62, math.sqrt(2 * half * (bz - az) / 520))           # (at most some 250 of them)
        self.town: list[list[tuple]] = []
        for r in range(int((bz - az) / pitch) + 1):
            z, row = az + r * pitch, []
            for q in range(int(2 * half / pitch) + 1):
                a, b, c, d = (rnd(r * 13.7 + q * k + 5) for k in (3.1, 7.3, 5.7, 9.1))
                x = mid - half + q * pitch + 0.12 * (b - 0.5)
                w, deep, tall = 0.22 + 0.3 * b, 0.22 + 0.24 * c, 0.06 + 0.5 * d ** 2
                if a < 0.42 or min(math.dist((x, z), s) for s in self.spots) < 1.06 or min((math.dist((x, z), p) for p in ways), default=9) < 0.5:
                    continue
                on = self.wide([(x + s * w / 2, y, z + u * deep / 2) for s in (-1, 1) for y in (0, tall) for u in (-1, 1)])
                box = (on[:, 0].min(), on[:, 1].min(), on[:, 0].max(), on[:, 1].max())
                if box[2] < -0.3 * st.W or box[0] > 1.3 * st.W or any(_hits(box, c2) > 0 for c2 in clear):
                    continue
                row.append((x, z, w, deep, tall, a))
            if row:
                self.town.append(row)

    def _draw_town(self, cv: Canvas, view: _View, t: float) -> None:
        st, p = self.st, solids.palette(self.st)
        front, side, top = mix(p.floor, p.line, 0.35), mix(p.floor, p.ink if not p.light else p.text, 0.18), mix(p.floor_lit, p.line, 0.6)
        lights = [mix(f[0], p.floor, 0.2) for f in self.fills]
        rim = mix(p.floor_lit, p.text, 0.3)
        eye, m, line = view.cam.eye[0], st.px(40), solids.line_width(st)
        for r, row in enumerate(self.town):
            corners = [(x + s * w / 2, y, z + u * d / 2) for x, z, w, d, h, _ in row for y in (0.0, h) for s, u in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
            on = view(corners)[:, :2].reshape(len(row), 8, 2).tolist()
            fronts, sides, tops, lamps, insets = [], [], [], [], []
            for (x, _, w, _, _, a), c in zip(row, on):
                xs, ys = [q[0] for q in c], [q[1] for q in c]
                if max(xs) < -m or min(xs) > st.W + m or max(ys) < -m or min(ys) > st.H + m:
                    continue
                fronts.append((c[0], c[1], c[5], c[4]))
                sides.append((c[1], c[2], c[6], c[5]) if x + w / 2 < eye else (c[0], c[3], c[7], c[4]))
                tops.append(c[4:])
                mx, my = sum(q[0] for q in c[4:]) / 4, sum(q[1] for q in c[4:]) / 4
                insets.append([(mx + 0.66 * (u - mx), my + 0.66 * (v - my)) for u, v in c[4:]])
                if a > 0.8:
                    lamps.append(((c[4][0] + c[6][0]) / 2, (c[4][1] + c[6][1]) / 2, a, c[5][0] - c[4][0]))
            if not fronts:
                continue
            for quads, tint in ((sides, side), (fronts, front), (tops, top)):
                path = space._path(quads)
                cv.fill(path, tint)
                if line > 0:
                    cv.stroke(path, p.ink, 0.5 * line)
            if insets:                                             # a plate on each roof
                cv.stroke(space._path(insets), rim, st.px(2.5), 0.9)
            for q, (x, y, a, wide) in enumerate(lamps):          # a lamp on some of them
                lit = motion.wave(t, a * 7, 1) if solids.alive(st) else 0.7
                cv.fill(circle(x, y, 0.13 * wide), lights[(q + r) % len(lights)], 0.25 + 0.7 * lit)

    # ── drawing ──────────────────────────────────────────────────────────────
    def scenery(self, cv: Canvas, t: float) -> None:
        st, p = self.st, solids.palette(self.st)
        m = solids.past(st)
        area = rect(-m, -m, st.W + 2 * m, st.H + 2 * m)
        cv.fill(area, p.floor)
        cv.fill_radial(area, st.center, 0.62 * max(st.W, st.H), [(0, p.floor_lit, 1), (0.5, p.floor_lit, 0.55), (1, p.floor_lit, 0)])

    def on_stage(self) -> bool:
        return True

    def _ribbon(self, view: _View, way: list[Point], width: float, y: float = 0.02) -> Path:
        """A band of the board along a line."""
        w = np.asarray(way, float)
        d = np.gradient(w, axis=0)
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        off = np.stack([-d[:, 1], d[:, 0]], axis=1) * width / 2
        both = np.concatenate([w + off, (w - off)[::-1]])
        return poly([tuple(q) for q in view(np.stack([both[:, 0], np.full(len(both), y), both[:, 1]], axis=1))[:, :2].tolist()])

    def _draw_cable(self, cv: Canvas, view: _View, k: int, t: float) -> None:
        st, p, e = self.st, solids.palette(self.st), self.edges[k]
        way, color = e["way"], self.fills[e["to"]][0]
        dark = mix(p.floor, p.ink if not p.light else p.text, 0.62)
        cv.fill(self._ribbon(view, way, CABLE * 1.5, 0.0).moved(st.px(4), st.px(7)), p.shadow, 0.35)
        cv.fill(self._ribbon(view, way, CABLE * 1.3), dark)
        cv.fill(self._ribbon(view, way, CABLE * 0.62), mix(p.line, p.floor_lit, 0.2))
        done = motion.ease_in_out(motion.progress(t, self.leaves[k], self.travels[k]))
        last = len(way) - 1
        if done > 0.01:
            lit = way[:max(int(done * last), 1) + 1]
            if solids.glows(st):
                cv.fill(self._ribbon(view, lit, CABLE * 3.2, 0.0), color, 0.12)
            cv.fill(self._ribbon(view, lit, CABLE * 0.66), color)
            cv.fill(self._ribbon(view, lit, CABLE * 0.2), mix(color, "#FFFFFF", 0.65), 0.8)
        if done >= 1 and solids.alive(st):                       # it stays in use: light goes along it
            for shift in (0.0, 0.5):
                u = motion.loop(t, 0.31 * k + shift) * last
                a, b = max(int(u) - 2, 0), min(int(u) + 2, last)
                cv.fill(self._ribbon(view, way[a:b + 1], CABLE * 0.6, 0.03), "#FFFFFF", 0.85 * math.sin(math.pi * u / last))
        (ax, az), (bx, bz) = way[-3], way[-1]                      # the arrow, painted on the board
        far = math.dist((ax, az), (bx, bz)) or 1.0
        ux, uz = (bx - ax) / far, (bz - az) / far
        back, wide = (bx - 0.2 * ux, bz - 0.2 * uz), 1.15 * CABLE
        head = [(bx + 0.12 * ux, bz + 0.12 * uz), (back[0] - wide * uz, back[1] + wide * ux), (back[0] + wide * uz, back[1] - wide * ux)]
        path = poly([(x, y) for x, y, _ in view([(x, 0.04, z) for x, z in head]).tolist()])
        cv.stroke(path, dark, st.px(9))
        cv.fill(path, color if done > 0.9 else mix(p.line, p.text, 0.35))

    def _state_of(self, i: int, t: float) -> tuple[list[float], float, float]:
        """(when the packet has come to the thing `i`, how lit it is, the shake of the last arrivals)."""
        came = [a for a, e in zip(self.arrives, self.edges) if e["to"] == i and t >= a]
        started = bool(self.edges) and self.edges[0]["from"] == i
        on = 1.0 if started or not self.edges else motion.ease_out((t - min(came)) / 0.3) if came else 0.0
        hit = sum(motion.shake(t - a) for a in came) + (motion.shake(t - self.leaves[0]) if started and t >= self.leaves[0] else 0.0)
        return came, on, hit

    def _draw_light(self, cv: Canvas, view: _View, i: int, t: float) -> None:
        """The light a thing throws on the board, under the cables."""
        x, z = self.spots[i]
        cx, cy, k = view.one(x, 0.0, z)
        _, on, hit = self._state_of(i, t)
        breath = 0.85 + 0.15 * motion.wave(t, i * 0.23) if solids.alive(self.st) else 1.0
        if -2 * k < cx < self.st.W + 2 * k and -2 * k < cy < self.st.H + 2 * k:
            solids.pool(cv, self.st, cx, cy, 1.9 * k, self.fills[i][0], 0.14 + 0.38 * on * breath + 0.3 * min(hit, 1), 0.72)

    def _draw_station(self, cv: Canvas, view: _View, i: int, t: float) -> None:
        st, p = self.st, solids.palette(self.st)
        x, z = self.spots[i]
        cx, cy, k = view.one(x, 0.0, z)
        if cx < -1.6 * k or cx > st.W + 1.6 * k or cy < -1.2 * k or cy > st.H + 2.4 * k:
            return
        color = self.fills[i][0]
        came, on, hit = self._state_of(i, t)
        drop = 1 - motion.ease_out(motion.progress(t, 0.05 * i, 0.34))
        ring = [(math.cos(a), math.sin(a)) for a in (2 * math.pi * q / 36 for q in range(36))]

        def around(r: float, y: float) -> list[Point]:
            return [(q[0], q[1]) for q in view([(x + r * c, y, z + r * s) for c, s in ring]).tolist()]

        since = [t - a for a in came if t - a < 0.7]
        for s in since:                                            # a ring that opens on the board when it arrives
            cv.stroke(poly(around(PLINTH + 1.5 * motion.ease_out(s / 0.7), 0.01)), color, st.px(8) * (1 - s / 0.7), 0.9 * (1 - s / 0.7))
        low, high = around(PLINTH, 0.0), around(PLINTH, RISE)
        dark = p.ink if not p.light else p.text
        cv.fill(poly(around(PLINTH * 1.1, 0.0)).moved(0.07 * k, 0.06 * k), p.shadow, 0.4)
        hull = poly(space._hull([*low, *high]))
        body, xs = mix(p.base, p.text, 0.16), [q[0] for q in low]
        cv.fill_linear(hull, (min(xs), 0), (max(xs), 0), [(0, mix(body, "#FFFFFF", 0.22), 1), (0.45, body, 1), (1, mix(body, dark, 0.45), 1)])
        if solids.line_width(st) > 0:
            cv.stroke(hull, p.ink, solids.line_width(st))
        cv.fill(poly(high), mix(p.floor_lit, p.text, 0.22 if not p.light else 0.06))
        if on > 0:
            cv.fill(poly(around(PLINTH * 0.84, RISE)), color, 0.22 * on)
        cv.stroke(poly(around(PLINTH * 0.86, RISE)), mix(p.line, color, 0.25 + 0.75 * on), (0.045 + 0.02 * on) * k)
        sx, sy, k = view.one(x, RISE, z)
        jump = 0.22 * k * sum(math.sin(math.pi * s / 0.34) for s in since if s < 0.34) + 0.35 * k * drop
        rest = 0.03 * k * motion.wave(t, i * 0.31) if solids.alive(st) else 0.0
        foot, squash = sy + 0.06 * k - jump - rest, 0.1 * math.sin(math.pi * min(hit, 1))
        if self.icons[i]:
            solids.contact(cv, st, sx + 0.05 * k, sy + 0.05 * k, 0.46 * k, 0.55, 0.3)
            solids.standee(cv, st, self.icons[i], sx - 0.04 * k, foot, THING * k * (1 + 0.07 * hit), color, t, min(1.2 * hit, 1.0), squash=squash, shadow=0.0)
        else:
            solids.crate(cv, st, sx - 0.06 * k, foot, THING * k * (1 + 0.07 * hit), color, t, squash, min(hit, 1.0))

    def _name_box(self, view: _View, i: int) -> Box:
        """The name of a thing on the screen: as large, beside it, as in the wide shot."""
        x, z = self.spots[i]
        wide = self.wide.one(x, RISE, z)[2]
        sx, _, k = view.one(x, RISE, z)
        w, h = (v * k / wide for v in solids.plate_size(self.st, *self._name_at(i, wide)))
        top = view.one(x, 0.0, z + PLINTH)[1] + 0.06 * k
        return sx - w / 2, top, sx + w / 2, top + h

    def _label_box(self, view: _View, e: dict) -> Box:
        x, y, unit = view.one(e["place"][0], 0.0, e["place"][1])
        grow = unit / self.wide.one(e["place"][0], 0.0, e["place"][1])[2]
        w, h = (v * grow for v in solids.plate_size(self.st, e["rows"], e["size"]))
        return x - w / 2, y - h / 2, x + w / 2, y + h / 2

    def _draw_name(self, cv: Canvas, view: _View, i: int, t: float) -> None:
        x, z = self.spots[i]
        rows, size = self._name_at(i, self.wide.one(x, RISE, z)[2])
        x0, y0, x1, y1 = self._name_box(view, i)
        self._plate(cv, rows, (x0 + x1) / 2, (y0 + y1) / 2, size * (y1 - y0) / solids.plate_size(self.st, rows, size)[1], i)

    def _plate(self, cv: Canvas, rows: list[str], x: float, y: float, size: float, index: int, alpha: float = 1.0, **more) -> None:
        """Words on the board. They fade out before they leave the safe zone or go under the title."""
        x0, y0, x1, y1 = self.st.safe
        w, h = solids.plate_size(self.st, rows, size)
        spare = min(x - w / 2 - x0, y - h / 2 - max(self.top, y0), x1 - x - w / 2, min(y1, self.under) - y - h / 2)
        alpha *= motion.clamp01((spare + 1) / self.st.px(6))
        if alpha <= 0.06:
            return
        if alpha < 0.98:
            cv.push_alpha(alpha)
        solids.plate(cv, self.st, rows, x, y, size, index, **more)
        if alpha < 0.98:
            cv.restore()

    def draw(self, cv: Canvas, t: float) -> None:
        st, p = self.st, solids.palette(self.st)
        view = self._at(t)
        step, m = 0.78, st.px(80)
        spots = [view.ground(x, y) for x in (-m, st.W + m) for y in (-m, st.H + m)]
        (ax, bx), (az, bz) = ((min(v), max(v)) for v in zip(*spots))
        lines = [((x, 0.0, az), (x, 0.0, bz)) for x in np.arange(math.floor(ax / step), bx / step + 1) * step]
        lines += [((ax, 0.0, z), (bx, 0.0, z)) for z in np.arange(math.floor(az / step), bz / step + 1) * step]
        cv.stroke(space._path(view([q for ln in lines for q in ln])[:, :2].reshape(-1, 2, 2).tolist(), closed=False), p.line, st.px(2.5), 0.6)
        self._draw_town(cv, view, t)
        seen = [min(self._seen(self._boxes(view, self.spots, i)[0]), self._seen(self._name_box(view, i))) for i in range(len(self.names))]

        def shown(alpha: float, draw, *what) -> None:
            if alpha > 0.02:
                if alpha < 0.98:
                    cv.push_alpha(alpha)
                draw(cv, view, *what, t)
                if alpha < 0.98:
                    cv.restore()

        for i in range(len(self.names)):
            shown(seen[i], self._draw_light, i)
        for k, e in enumerate(self.edges):
            shown(min(seen[e["from"]], seen[e["to"]]), self._draw_cable, k)
        (px, pz), now = self._packet(t)
        order = sorted(range(len(self.names)), key=lambda i: self.spots[i][1])
        waiting = bool(self.edges)
        for i in order:
            if waiting and self.spots[i][1] > pz + 0.15:
                self._draw_packet(cv, view, t, px, pz, now)
                waiting = False
            shown(seen[i], self._draw_station, i)
        if waiting:
            self._draw_packet(cv, view, t, px, pz, now)
        for i in order:
            shown(seen[i], self._draw_name, i)
        for k, e in enumerate(self.edges):
            q = motion.progress(t, self.leaves[k] - 0.05, 0.28)
            held = min(seen[e["from"]], seen[e["to"]])                       # (it goes with its cable)
            if e["label"] and e["told"] and q > 0 and held > 0.02:
                x0, y0, x1, y1 = self._label_box(view, e)
                size = e["size"] * (y1 - y0) / solids.plate_size(st, e["rows"], e["size"])[1]
                self._plate(cv, e["rows"], (x0 + x1) / 2, (y0 + y1) / 2, size, k + 1, held, fill=self.fills[e["to"]][0],
                            color=self.over[e["to"]], scale=motion.stamp_scale(q, 0.5))
        self._haze(cv)
        self.head.draw(cv, t)

    def _draw_packet(self, cv: Canvas, view: _View, t: float, x: float, z: float, now: int) -> None:
        st = self.st
        sx, sy, k = view.one(x, 0.05, z)
        color, scale = self.fills[self.edges[max(now, 0)]["to"]][0], self._runner_scale(k)
        solids.pool(cv, st, sx, sy, 0.75 * k, color, 0.75, 0.7)
        if now >= 0 and t < self.settle:
            kit.trail(cv, st, "marker", self._marker, t, scale=scale)
        rest = st.px(5) * motion.wave(t, 0.1, 2) if solids.alive(st) and t >= self.end else 0.0
        solids.runner(cv, st, sx, sy - rest, t, scale, color)

    def _haze(self, cv: Canvas) -> None:
        """The far end of the board goes into the dark, and the title is read over it."""
        st, p = self.st, solids.palette(self.st)
        m, low = solids.past(st), (self.head.bottom + st.px(130)) if self.head.rows else 0.11 * st.H
        strong, knee = (1.0, max(self.head.bottom - st.px(20), 1.0) / low) if self.head.rows else (0.7, 0.4)
        cv.fill_linear(rect(-m, -m, st.W + 2 * m, low + m), (0, 0), (0, low), [(0, p.wall, strong), (knee, p.wall, strong * 0.88), (0.5 + 0.5 * knee, p.wall, strong * 0.34), (1, p.wall, 0)])

    def sounds(self):
        return [("whoosh", 0.0)] + [("pop", a) for a in self.arrives]

    def lines(self):
        return [x for x in (" ".join(self.title_rows), *self.names, *(e["label"] for e in self.edges if e.get("told"))) if x]


__all__ = ["Diagram"]
