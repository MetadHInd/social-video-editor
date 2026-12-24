"""`device`: a screen recording or a screenshot on the screen of a solid phone, tablet or laptop that turns, comes
closer and settles. One area of the screen can rise from it as a slab, and finger taps show when they happen.

A recording plays in step with the graphic (canvas.image is asked for the moment of the video, sets.moment), so each
frame is drawn anew while it plays; a screenshot settles into the usual ambient loop.
"""
from __future__ import annotations

import math
from dataclasses import replace

from ..models import PlanError
from . import colors, kit, motion, sets, space
from . import timeline as tl
from .canvas import Canvas, saved
from .links import wordless
from .paths import circle, poly, rect, round_rect
from .scene import template
from .spec import number, required, seconds, split_list
from .theme import ink

KINDS = ("phone", "tablet", "laptop")
SCREENS = {"phone": (0.42, 2.4), "tablet": (0.6, 1.7), "laptop": (1.3, 2.0)}        # shapes a screen may have (width / height)
BEZEL = {"phone": 0.035, "tablet": 0.05, "laptop": 0.035}      # share of the short side
THICK = {"phone": 0.085, "tablet": 0.05, "laptop": 0.03}
CORNER = {"phone": 0.13, "tablet": 0.07, "laptop": 0.045}
PAGE = 1000.0                                                  # a screen is drawn on a page this wide
TAP = 0.75                                                     # seconds a tap is seen
DIMMED = 1.5                                                   # …and how long the rest stays darker once it is up
RAISE = 0.55                                                   # seconds an area takes to rise


def _group(value, sizes: tuple[int, ...], what: str) -> list[float]:
    parts = split_list(value) if not isinstance(value, (list, tuple)) else [str(v) for v in value]
    nums = [number(p) for p in parts]
    if len(nums) not in sizes or any(v is None for v in nums):
        raise PlanError(f"Graphic 'device': {what}, not {value!r}")
    return nums


def read_taps(value) -> list[tuple[float, float, float | None]]:
    """[(x, y, second or None)] from "0.5, 0.3, 1.2; 0.7, 0.8, 2.5" (x and y are fractions of the screen)."""
    if value in (None, "", []):
        return []
    if isinstance(value, (list, tuple)):
        groups = list(value) if isinstance(value[0], (list, tuple, str)) else [value]
    else:
        groups = [g for g in str(value).split(";") if g.strip()]
    out = []
    for g in groups:
        x, y, *at = _group(g, (2, 3), "a tap is 'x, y, second' with x and y from 0 to 1 (several taps: separated by ;)")
        if not (0 <= x <= 1 and 0 <= y <= 1) or (at and at[0] < 0):
            raise PlanError(f"Graphic 'device': a tap is 'x, y, second' with x and y from 0 to 1, not {g!r}")
        out.append((x, y, at[0] if at else None))
    return out


class _Screen:
    """One device: its picture, its shape and where it stands."""

    def __init__(self, scene, file: str, kind: str | None, start: float):
        st = scene.st
        self.file, self.start = file, start
        about = st.clip(file) if file.lower().endswith(sets.MOVING) else None
        self.length = about[2] if about else 0.0
        self.plays = about is not None
        size = about[:2] if about else None if file.lower().endswith(sets.MOVING) else st.image_size(file)
        if not size or min(size) <= 0:
            raise PlanError(f"Graphic 'device': image or video not found or not readable: {file}")
        if self.plays and start >= self.length:
            raise PlanError(f"Graphic 'device': clip_start {start:g} is past the end of {file} ({self.length:.1f} s)")
        self.shape = size[0] / size[1]
        self.kind = kind or ("phone" if self.shape < 0.65 else "tablet" if self.shape < 1.3 else "laptop")
        lo, hi = SCREENS[self.kind]
        self.aspect = min(max(self.shape, lo), hi)              # of the screen; the picture covers it
        # in units: the screen of any device has the same area, so a phone beside a laptop is still read
        self.sw, self.sh = math.sqrt(self.aspect), 1 / math.sqrt(self.aspect)
        b = BEZEL[self.kind] * min(self.sw, self.sh)
        self.b = b
        self.w, self.h = self.sw + 2 * b, self.sh + 2 * b
        self.d = THICK[self.kind] * min(self.w, self.h)
        self.r = CORNER[self.kind] * min(self.w, self.h)
        self.x = self.y = 0.0
        self.scrolls = self.shape < self.aspect * 0.97          # a long page: it goes down through it
        self.page = (PAGE, PAGE / self.aspect)

    def playing(self, t: float) -> bool:
        return self.plays and self.start + t < self.length + 0.05

    def name(self, t: float) -> str:
        return sets.moment(self.file, min(self.start + t, self.length)) if self.plays else self.file

    def picture_box(self, scroll: float) -> tuple[float, float, float, float]:
        """Where the whole picture goes on the page so that it covers it; scroll 0-1: from its top to its end."""
        w, h = self.page
        if self.shape < self.aspect:
            ph = w / self.shape
            return 0.0, -(ph - h) * scroll, w, ph
        pw = h * self.shape
        return (w - pw) / 2, 0.0, pw, h


@template("device")
class Device(sets.Placed):
    """A screenshot or a screen recording (file) on a solid device.

    image (a picture or a video, relative to the project) · device (phone, tablet, laptop; default by its shape) ·
    clip_start (second of the video it starts at) · image2, device2, clip_start2 (a second screen beside it) · area
    ("x, y, width, height", 0-1: the part of the screen that rises) · area_at (second) · taps ("x, y, second; …") ·
    label (a note) · title · kicker · source · color
    """

    default_dur = 5.0
    beat_share = 0.6
    kind = "rays"

    def layout(self) -> None:
        st, sp = self.st, self.spec
        self.color, self.ink = ink(st.theme, sp.get("color"))
        self.screens = []
        for n in ("", "2"):
            if n and sp.get("image2") in (None, ""):
                break
            file = str(required(sp, "image" + n, "device"))
            kind = str(sp.get("device" + n) or "").strip().lower() or None
            if kind and kind not in KINDS:
                raise PlanError(f"Graphic 'device': device{n} '{kind}' is not one of {', '.join(KINDS)}")
            start = seconds(sp, "clip_start" + n, 0.0)
            if not (math.isfinite(start) and start >= 0):
                raise PlanError(f"Graphic 'device': clip_start{n} must be 0 or more seconds, not {sp.get('clip_start' + n)!r}")
            self.screens.append(_Screen(self, file, kind, start))
        self._read_moments()
        self._place_words()
        self._place_devices()
        self.block = (0.0, 0.0)

    # ── what happens ─────────────────────────────────────────────────────────
    def _read_moments(self) -> None:
        sp = self.spec
        self.arrive = min(1.25, self.dur * 0.6)
        self.settle = self.arrive
        self.area = None
        if sp.get("area") not in (None, "", []):
            x, y, w, h = _group(sp["area"], (4,), "area is 'x, y, width, height' as fractions of the screen (0 to 1)")
            if min(x, y) < 0 or min(w, h) < 0.02 or x + w > 1.0001 or y + h > 1.0001:
                raise PlanError(f"Graphic 'device': area is 'x, y, width, height' inside the screen (0 to 1), not {sp['area']!r}")
            self.area = (x, y, w, h)
        at = sets.second(sp, "area_at", min(1.5, self.dur * 0.4))
        self.area_at = min(max(at, 0.0), max(self.dur - RAISE, 0.0))
        if self.area:
            self.settle = max(self.settle, self.area_at + RAISE + 0.25)
        taps = read_taps(sp.get("taps"))
        clock = self.arrive * 0.8
        self.taps = []
        for x, y, when in taps:
            clock = when if when is not None else clock + (0.9 if self.taps else 0.0)
            self.taps.append((x, y, clock))
        if self.taps:
            self.settle = max(self.settle, max(when for _, _, when in self.taps) + TAP)
        self.scroll_end = self.dur
        if any(s.scrolls for s in self.screens):
            self.settle = self.dur                             # it moves until the end

    def _scroll(self, s: _Screen, t: float) -> float:
        if not s.scrolls:
            return 0.0
        a, b = min(0.5, self.dur * 0.2), max(self.dur - 0.5, 0.1)
        if s is self.screens[0] and self.area:                 # it stops where the area is
            b = max(self.area_at - 0.05, a + 0.1)
        return motion.ease_in_out(motion.progress(t, a, max(b - a, 0.1)))

    # ── where things are ─────────────────────────────────────────────────────
    def _place_words(self) -> None:
        st, sp, z = self.st, self.spec, self.z
        x0, y0, x1, y1 = st.safe
        self.kicker, self.source, self.label = (str(sp.get(k) or "") for k in ("kicker", "source", "label"))
        self.column = not st.vertical and bool(sp.get("title"))        # landscape: the words stand beside the device
        wide = all(s.aspect > 1.1 for s in self.screens)
        share = (0.36 if wide or len(self.screens) > 1 else 0.44) if self.column else 1.0
        room = st.safe_w * share
        self.rows, self.size = sets.fit_rows(st, str(sp.get("title") or ""), "display", z(104 if st.vertical else 116), room,
                                             2 if st.vertical else 4)
        k_h = z(64) if self.kicker else 0.0
        self.words_x = x0
        words_h = k_h + sets.heading_height(self.rows, self.size)
        note = bool(self.label) and not self.area
        self.note_size = kit.fit_size(st, self.label, "label", z(44), room * 0.86) if self.label else 0.0
        if self.column:
            whole = words_h + (z(90) if note else 0)
            top = max((y0 + y1) / 2 - whole / 2, y0)
        else:
            top = y0
        self.kicker_y = top + z(22)
        self.title_y = top + k_h + self.size * 0.86
        under = top + words_h
        self.note_at = (x0, under + z(36)) if note else None
        self.source_y = y1 - z(8)
        gap = z(24)
        # only the words need the safe zone: the device goes down to the narration box, or almost to the edge without one
        said = str(sp.get("caption") or "")
        floor = kit.caption_box(st, said)[1] - z(18) if said else st.H * (0.90 if st.vertical else 0.93)
        if self.column:
            self.room = (x0 + room + z(40), min(max(floor - st.H * 0.88, st.H * 0.03), y0), st.W * 0.97, floor)
        else:
            if self.source:                                    # under the title: the foot of the frame is not for words
                self.source_y = under + z(30)
                under += z(46)
                self.note_at = (x0, under + z(36)) if note else None
            top = under + (z(78) if note else 0) + (gap if words_h or self.source else 0)
            side = 0.035 * st.W if wide or len(self.screens) > 1 else x0           # only the words need the safe zone
            self.room = (side, top, st.W - side if side < x0 else x1, floor)

    def _place_devices(self) -> None:
        a = self.screens[0]
        if len(self.screens) > 1:
            b = self.screens[1]
            rx0, ry0, rx1, ry1 = self.room
            beside = (rx1 - rx0) / (a.w + b.w), (ry1 - ry0) / max(a.h, b.h)
            above = (rx1 - rx0) / max(a.w, b.w), (ry1 - ry0) / (a.h + b.h)
            if min(beside) >= min(above):
                gap = 0.16 * min(a.w, b.w)
                a.x, b.x = -(b.w + gap) / 2, (a.w + gap) / 2
                b.y = 0.05 * a.h
            else:
                gap = 0.2 * min(a.h, b.h)
                a.x, b.x = -0.03 * a.w, 0.03 * a.w
                a.y = b.h + gap
        yaw, pitch = (13.0, 4.0) if not self.column else (-13.0, 4.0)
        self.rest = (yaw, pitch)
        # framed at rest, with the room its slow sway takes
        points = [p for yaw_, pitch_ in ((yaw, pitch), (yaw * 0.25, pitch - 2))
                  for s in self.screens for x in self._solids(s, yaw_, pitch_, 0.0) for p in x.corners()]
        x0, y0, x1, y1 = self.room
        inset = 0.01 * min(x1 - x0, y1 - y0)
        self.cam = space.Camera(0, 7, fov=24).fit(points, (x0 + inset, y0 + inset, x1 - inset, y1 - inset * 2))
        body = next(x for x in self._solids(a, yaw, pitch, 0.0) if x.name == "body")
        self.page_px = math.dist(*self._corners(a, body, self.cam)[:2]) / a.page[0]        # of the page of a screen, at rest
        side = -1.0 if self.column else 1.0
        self.moves = tl.all_(tl.spring("turn", 0.0, "smooth", start=1.0, dur=self.arrive),
                             tl.tween("near", 1.0, self.arrive * 0.85, start=0.0, ease="out_cubic"),
                             tl.spring("up", 0.0, "smooth", start=1.0, dur=self.arrive * 0.9))
        self.side = side
        self.spots = self._free_spots()
        foot = self.cam.project((0.0, 0.0, 0.0))
        self.foot = foot[:2]

    def _free_spots(self) -> list[tuple[float, float, float]]:
        """Where there is room for something small in the air: at both sides of the devices, clear of the words."""
        st = self.st
        boxes = []
        for s in self.screens:
            xs, ys = zip(*(self.cam.project(p)[:2] for x in self._solids(s, *self.rest, 0.0) for p in x.corners()))
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
        x0, y0, x1, y1 = (f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
        left = self.words_x + st.safe_w * 0.4 if self.column else 0.0
        out = []
        for side, free in ((-1, x0 - left), (1, st.W - x1)):
            if self.column and side < 0:
                continue
            size = min(free * 0.42, st.px(150))
            if size < st.px(50):
                continue
            mid = left + free * 0.47 if side < 0 else x1 + free * 0.53
            heights = (0.16, 0.50, 0.82) if self.column else (0.12, 0.66) if side < 0 else (0.34, 0.86)       # one side and then the other
            for k, at in enumerate(heights):
                out.append((mid + (k % 2 - 0.5) * side * free * 0.12, y0 + at * (y1 - y0), size * (0.8 + 0.3 * ((k + (side > 0)) % 2))))
        top, bottom = self.room[1], max(self.room[3], st.safe[3]) - st.px(20)
        if st.vertical and not out:                             # a wide one leaves a band above and another below
            for free, y in ((y0 - top, top + (y0 - top) * 0.5), (bottom - y1, y1 + (bottom - y1) * 0.55)):
                size = min(free * 0.5, st.px(150))
                if size > st.px(50):
                    out += [(st.W * at, y + (k % 2 - 0.5) * free * 0.14, size * (0.85 + 0.25 * (k % 2))) for k, at in enumerate((0.27, 0.74))]
        return out

    def ground(self):
        x, y = self.foot
        return x, min(max(y - 0.13 * self.st.H, 0.3 * self.st.H), 0.8 * self.st.H)

    def focus(self):
        x0, y0, x1, y1 = self.room
        return (x0 + x1) / 2, (y0 + y1) / 2

    def _pose(self, t: float) -> tuple[float, float, float, float, float]:
        """(yaw, pitch, roll, how far it still is, how high it still is) at `t`."""
        v = self.moves.at(t)
        turn, yaw, pitch = v["turn"], *self.rest
        live = 1.0 if sets.alive(self.st) else 0.0
        level = motion.ease_in_out(motion.progress(t, self.area_at, RAISE)) if self.area else 0.0
        yaw = yaw * (1 - 0.55 * level) + self.side * 46 * turn + live * 2.4 * sets.sway(t)
        pitch = pitch * (1 - 0.6 * level) + 12 * turn + live * 1.1 * sets.sway(t, 0.3)
        for _, _, at in self.taps:                              # a tap pushes it a little
            pitch -= 1.6 * motion.shake(t - at, 1.0) * motion.progress(t, at, 0.04)
        return yaw, pitch, -self.side * 9 * turn, (1 - v["near"]) * 0.26, 0.16 * v["up"]

    def _solids(self, s: _Screen, yaw: float, pitch: float, roll: float, t: float = 99.0) -> list[space.Solid]:
        """The device standing on the ground, turned about its middle."""
        c = self.st.theme["colors"]
        mid = (s.x, s.y + s.h / 2, 0.0)
        body = c["device"]
        if s.kind == "laptop":
            deep = s.h * 0.62
            base = space.slab(s.x, s.y - deep / 2, 0, s.w, deep, s.d * 1.5, s.r * 0.8, colors.lighten(body, 0.12), name="base").turned(
                pitch=-90, about=(s.x, s.y, 0)).moved(0, s.d * 0.75, deep / 2)
            lid = space.slab(s.x, s.y, 0, s.w, s.h, s.d, s.r, colors.lighten(body, 0.12), cap=c["ink"], name="body").turned(
                pitch=-9, about=(s.x, s.y, 0)).moved(0, s.d * 1.55, -s.d * 0.3)
            mid = (s.x, s.y + s.h * 0.4, s.h * 0.2)
            solids = [base, lid]
            pitch, roll = pitch + 5, roll * 0.5
        else:
            solids = [space.slab(s.x, s.y, 0, s.w, s.h, s.d, s.r, colors.lighten(body, 0.16), cap=c["ink"], name="body")]
            if s.kind == "phone" and s.h > s.w:                 # its buttons
                solids += [space.box(s.x + side * (s.w / 2 + 0.006 * s.w), s.y + s.h * at, 0, 0.018 * s.w, s.h * high, s.d * 0.4,
                                     colors.lighten(body, 0.28), name="button")
                           for side, at, high in ((1, 0.62, 0.12), (-1, 0.72, 0.06), (-1, 0.62, 0.06))]
        return [x.turned(yaw, pitch, roll, about=mid) for x in solids]

    # ── drawing ──────────────────────────────────────────────────────────────
    def frame_state(self, t: float):
        if any(s.playing(t) for s in self.screens):             # as often as the output has frames
            return ("moving", round(t, 4)), t
        return super().frame_state(t)

    def draw(self, cv: Canvas, t: float) -> None:
        st = self.st
        yaw, pitch, roll, far, up = self._pose(t)
        cam = replace(self.cam, distance=self.cam.distance * (1 + far))
        if self.column or st.vertical:
            cam = replace(cam, center=(cam.center[0] + self.side * -0.10 * st.W * far, cam.center[1] - up * 0.1 * st.H))
        look = space.Look.of(st)
        halo = {n: (st.theme["colors"]["paper"], st.px(float(st.theme["stroke"]["halo"]) or 2.0)) for n in ("body", "base")}
        standing = []
        for s in self.screens[::-1]:
            y, p, r = yaw, pitch, roll
            if s is not self.screens[0]:                        # the second one follows the first
                y, p, r, _, _ = self._pose(max(t - 0.14, 0.0))
                y = y * 0.8 - 0.4 * self.rest[0]
            standing.append((s, self._solids(s, y, p, r)))
        shade = space.shadow_path([x for _, solids in standing for x in solids], cam)      # on the floor: under everything
        if shade.cmds:
            if look.dots:
                cv.halftone(shade, look.shadow, *look.dots)
            else:
                cv.fill(shade, look.shadow, look.shadow_alpha)
        for s, solids in standing:
            self._reflection(cv, s, solids, cam, t)
        sets.floaters(cv, st, self.spots, t, self.color, seed=1, come=-0.25)
        for s, solids in standing:
            space.draw(cv, solids, cam, look=replace(look, shadow=None), halo=halo,
                       after=lambda solid, s=s: self._surface(cv, s, solid, cam, t))
        if self.area and not wordless(cv):
            body = next(x for x in self._solids(self.screens[0], yaw, pitch, roll) if x.name == "body")
            self._raised(cv, body, cam, t)
        self._words(cv, t)

    def _corners(self, s: _Screen, body: space.Solid, cam: space.Camera, box=(0.0, 0.0, 1.0, 1.0), lift: float = 0.0) -> list:
        """The corners in pixels of a part of the screen (fractions), `lift` units in front of it."""
        x, y, w, h = box

        def at(u: float, v: float):
            px, py = (s.b + u * s.sw) / s.w * 2 - 1, 1 - (s.b + v * s.sh) / s.h * 2
            return cam.project(body.point(px, py, 1 + 2 * lift / s.d))[:2]
        return [at(x, y), at(x + w, y), at(x + w, y + h), at(x, y + h)]

    def _glass(self, s: _Screen):
        w, h = s.page
        return round_rect(0, 0, w, h, CORNER[s.kind] * 0.72 * min(w, h))

    def _surface(self, cv: Canvas, s: _Screen, solid: space.Solid, cam: space.Camera, t: float) -> None:
        if solid.name == "base":
            self._keyboard(cv, s, solid, cam)
        if solid.name != "body":
            return
        quad = self._corners(s, solid, cam)
        if not solid.face("front", cam).visible or not sets.visible(quad):
            return
        st, c = self.st, self.st.theme["colors"]
        w, h = s.page
        glass = self._glass(s)
        with sets.on_quad(cv, quad, w, h):
            cv.save()
            cv.clip(glass)
            cv.fill(rect(0, 0, w, h), c["ink"])
            cv.image(s.name(t), *s.picture_box(self._scroll(s, t)))
            first = s is self.screens[0]
            if first and self.area:
                p = motion.ease_out(motion.progress(t, self.area_at, RAISE * 0.8))
                if p > 0:
                    later = motion.ease_in_out(motion.progress(t, self.area_at + RAISE + DIMMED, 0.6))
                    cv.fill(rect(0, 0, w, h), c["ink"], (0.33 - 0.13 * later) * p)
            if first:
                self._taps(cv, s, t)
            cv.restore()
            if s.kind == "phone" and h > w:                     # the camera
                cv.fill(round_rect(w * 0.36, h * 0.013, w * 0.28, w * 0.075, w * 0.0375), c["ink"])
                cv.fill(circle(w * 0.6, h * 0.013 + w * 0.0375, w * 0.014), colors.lighten(c["device"], 0.25))
            sweep = (t / (sets.LAP * 1.0)) % 1.0 * 2.2 - 0.4 if sets.alive(st) else 9.0
            sets.gloss(cv, st, glass, w, h, t / 0.9 if t < 0.9 else sweep, 0.2 if t < 0.9 else 0.10)

    def _keyboard(self, cv: Canvas, s: _Screen, base: space.Solid, cam: space.Camera) -> None:
        front = base.face("front", cam)                         # (it was laid on its back: its front looks up)
        if not front.visible:
            return
        c, body = self.st.theme["colors"], colors.lighten(self.st.theme["colors"]["device"], 0.12)
        w, h = 1000.0, 1000.0 / (base.size[0] / base.size[1])
        if not sets.visible(front.corners):
            return
        with sets.on_quad(cv, front.corners, w, h):
            cv.fill(round_rect(60, h * 0.07, w - 120, h * 0.5, 18), colors.darken(body, 0.45))
            for r in range(4):
                for k in range(13):
                    kw = (w - 150) / 13
                    if r == 3 and 3 <= k <= 8:
                        if k == 3:
                            cv.fill(round_rect(75 + k * kw + 4, h * (0.09 + 0.115 * r), kw * 6 - 8, h * 0.095, 8), c["device"])
                        continue
                    cv.fill(round_rect(75 + k * kw + 4, h * (0.09 + 0.115 * r), kw - 8, h * 0.095, 8), c["device"])
            cv.fill(round_rect(w * 0.34, h * 0.64, w * 0.32, h * 0.29, 14), colors.darken(body, 0.25))

    def _reflection(self, cv: Canvas, s: _Screen, solids: list[space.Solid], cam: space.Camera, t: float) -> None:
        """The screen mirrored on the floor, fading as it goes down."""
        if s.kind == "laptop" or s.y > 0.2 * s.h:
            return
        body = next(x for x in solids if x.name == "body")

        def under(x: float, y: float):
            px, py, pz = body.point(x, y, 1.0)
            return cam.project((px, -py, pz))[:2]
        quad = [under(-1, -1), under(1, -1), under(1, 1), under(-1, 1)]     # top left, top right… of the mirrored picture
        if not sets.visible(quad):
            return
        w, h = s.page
        c = self.st.theme["colors"]
        with sets.on_quad(cv, quad, w, h):
            cv.clip(round_rect(0, 0, w, h, CORNER[s.kind] * min(w, h)))
            cv.scale(1, -1, 0, h / 2)
            name, place, bands = s.name(t), s.picture_box(self._scroll(s, t)), 9
            for k in range(bands):                              # fainter and fainter, band by band
                with saved(cv):
                    deep = h * 0.36 / bands
                    cv.clip(rect(0, h - (k + 1) * deep, w, deep + 1))
                    cv.fill(rect(0, 0, w, h), c["ink"], 0.4 * (1 - k / bands) ** 1.5)
                    cv.image(name, *place, alpha=0.32 * (1 - k / bands) ** 1.5)

    def _taps(self, cv: Canvas, s: _Screen, t: float) -> None:
        w, h = s.page
        c = self.st.theme["colors"]
        for x, y, at in self.taps:
            since = t - at
            if not -0.35 < since < TAP:
                continue
            cx, cy, r = x * w, y * h, 0.075 * min(w, h * 1.4)
            come = motion.ease_out(motion.progress(since, -0.35, 0.35))
            gone = 1 - motion.progress(since, 0.25, 0.3)
            press = 1.0 - 0.28 * motion.clamp01(1 - abs(since) / 0.12)
            for k in (0.0, 0.16):                               # two waves
                p = motion.progress(since, k, 0.5)
                if 0 < p < 1:
                    cv.stroke(circle(cx, cy, r * (0.8 + 2.4 * motion.ease_out(p))), self.color, r * 0.26 * (1 - p) + 2, 1 - p)
            if gone > 0:                                        # the fingertip
                fx, fy = cx + (1 - come) * 2.2 * r, cy + (1 - come) * 3.2 * r
                cv.fill(circle(fx + r * 0.12, fy + r * 0.2, r * press * 1.08), c["shadow"], 0.35 * come * gone)
                cv.fill(circle(fx, fy, r * press), c["paper"], 0.82 * come * gone)
                cv.stroke(circle(fx, fy, r * press), self.color, r * 0.16, come * gone)

    def _slab(self, t: float):
        """(where the raised area is on the screen, in fractions, how far it rose, its lift in units)."""
        s = self.screens[0]
        x, y, w, h = self.area
        if s.scrolls:                                           # its fractions are of the whole picture
            _, top, _, high = s.picture_box(self._scroll(s, t))
            y, h = (top + y * high) / s.page[1], h * high / s.page[1]
            y = min(max(y, 0.0), max(1 - h, 0.0))
        p = motion.progress(t, self.area_at, RAISE)
        q = motion.action(p, anticipation=0.12, back=0.02, overshoot=1.2) if p < 1 else 1.0
        big = min(max((1.24 if s.kind == "phone" and s.w < s.h else 0.94) / w, 1.0), 1.9, max(0.8 / h, 1.0))
        k = 1 + (big - 1) * q
        nw, nh = w * k, h * k
        spare = 0.03
        nx = min(max(x + w / 2 - nw / 2, min(-spare, (1 - nw) / 2)), max(1 + spare - nw, (1 - nw) / 2))
        foot = self._foot(nw) * min(q, 1.0)                     # its label goes under it, on the screen too
        ny = min(max(y + h / 2 - nh / 2, 0.02), max(0.98 - nh - foot, 0.02))
        return (nx, ny, nw, nh), q, (0.02 + 0.13 * q) * s.w, (x, y, w, h)

    def _foot(self, wide: float) -> float:
        """How high the strip with the label is, in fractions of the screen; `wide`: of the raised area."""
        if not self.label:
            return 0.0
        w, h = self.screens[0].page
        return min(self._foot_letters(wide) * 1.7, h * 0.2) / h

    def _foot_letters(self, wide: float) -> float:
        """The letters of the label, on the page of the screen."""
        w = self.screens[0].page[0]
        return kit.fit_size(self.st, self.label, "label", self.st.px(46 if self.st.vertical else 40) / self.page_px, max(wide, self._most_strip()) * w * 0.94)

    def _most_strip(self) -> float:
        """How wide the strip may be, in fractions of the screen: past its edges where there is room for it."""
        return 1.06 if self.st.vertical else 1.36

    def _raised(self, cv: Canvas, body: space.Solid, cam: space.Camera, t: float) -> None:
        if t < self.area_at:
            return
        s, st, c = self.screens[0], self.st, self.st.theme["colors"]
        box, q, lift, _ = self._slab(t)
        lift *= 1 + (0.10 * sets.sway(t, 0.15) if sets.alive(st) else 0.0)
        face, back = self._corners(s, body, cam, box, lift), self._corners(s, body, cam, box, lift - 0.035 * s.w)
        if not sets.visible(face):
            return
        on_screen = self._corners(s, body, cam, box, 0.002)
        sets.shade_under(cv, st, on_screen, st.px(16) * q, st.px(26) * q, 0.45 * min(q, 1.0))
        landed = motion.ease_out(motion.progress(t, self.area_at + RAISE * 0.55, 0.3))
        if self.label and landed > 0:
            self._strip(cv, s, body, cam, box, lift, landed)
        hull = space._hull([*face, *back])
        line = max(st.px(float(st.theme["stroke"]["outline"])), 0.0)
        if line:
            cv.stroke(poly(hull), c["paper"], line + 2 * st.px(float(st.theme["stroke"]["halo"])))
            cv.stroke(poly(hull), c["ink"], line)
        cv.fill(poly(hull), colors.darken(self.color, 0.3))
        w, h = s.page
        aw, ah = box[2] * w, box[3] * h
        with sets.on_quad(cv, face, aw, ah):
            cv.fill(rect(0, 0, aw, ah), self.color)
            edge = 0.016 * w * min(q, 1.0)
            cv.clip(rect(edge, edge, aw - 2 * edge, ah - 2 * edge))
            ax, ay, w0, h0 = self.area
            px, py, pw, ph = s.picture_box(self._scroll(s, t))
            if not s.scrolls:                                   # its fractions are of the screen: of the picture behind it
                ax, ay, w0, h0 = (ax * w - px) / pw, (ay * h - py) / ph, w0 * w / pw, h0 * h / ph
            kx, ky = aw / (w0 * pw), ah / (h0 * ph)
            cv.scale(kx, ky)
            cv.image(s.name(t), -ax * pw, -ay * ph, pw, ph)
            cv.scale(1 / kx, 1 / ky)
            run = (t - self.area_at) / 0.9
            sets.gloss(cv, st, rect(0, 0, aw, ah), aw, ah, run - 0.2, 0.28)
        mx = (face[0][0] + face[1][0]) / 2
        wide = face[1][0] - face[0][0]
        if not self.spots:
            kit.sparkles(cv, st, (mx - wide / 2, face[0][1], wide, face[2][1] - face[1][1]), t, seed=17, size=st.px(24), appear=landed)

    def _strip(self, cv: Canvas, s: _Screen, body: space.Solid, cam: space.Camera, box: tuple[float, float, float, float], lift: float, p: float) -> None:
        """The label, on a strip that comes out from under the raised area; the screen goes dark right under it, so no line
        of it is seen cut in half."""
        st, c = self.st, self.st.theme["colors"]
        w, h = s.page
        x, y, wide, high = box
        size, foot = self._foot_letters(wide), self._foot(wide)
        need = min(max(wide, (st.measure(self.label, "label", size) + size * 0.8) / w), max(wide, self._most_strip()))
        x = min(max(x + (wide - need) / 2, min(-0.03, (1 - need) / 2)), max(1.03 - need, (1 - need) / 2))
        top = y + high - 0.004 - foot * (1 - p)
        end = top + foot
        under = self._corners(s, body, cam)
        if sets.visible(under) and end < 1:
            with sets.on_quad(cv, under, w, h):
                cv.clip(self._glass(s))
                fade = min(0.10, 1 - end) * h
                cv.fill_linear(rect(0, end * h - 2, w, fade), (0, end * h), (0, end * h + fade), [(0, c["ink"], 0.95), (0.45, c["ink"], 0.75), (1, c["ink"], 0.0)])
        quad = self._corners(s, body, cam, (x, top, need, foot), lift * 0.9)
        if not sets.visible(quad):
            return
        with sets.on_quad(cv, quad, need * w, foot * h):
            strip = round_rect(0, -foot * h * 0.3, need * w, foot * h * 1.3, foot * h * 0.16)
            cv.stroke(strip, c["ink"], w * 0.012)
            cv.fill(strip, self.color)
            kit.text(cv, st, self.label, need * w / 2, foot * h / 2 + sets.centered(size), "label", size, sets.on(st, self.color), "center")

    def _words(self, cv: Canvas, t: float) -> None:
        st, z = self.st, self.z
        if self.kicker:
            kit.tag(cv, st, self.kicker, self.words_x, self.kicker_y, z(34), fill=self.color, color=sets.on(st, self.color), p=1.0)
        sets.heading(cv, st, self.rows, self.words_x, self.title_y, self.size, t, color=self.spec.get("color"))
        if self.note_at:
            kit.tag(cv, st, self.label, *self.note_at, self.note_size, p=motion.progress(t, self.arrive * 0.4, 0.3), index=1)
        sets.source(cv, self, st.safe[0], self.source_y)

    def shines(self) -> float:
        return self.area_at + RAISE if self.area else self.arrive * 0.7

    def sounds(self):
        out = [("whoosh", 0.0)]
        if self.area:
            out.append(("whoosh", round(self.area_at, 3)))
        return sorted(out + [("pop", round(at, 3)) for _, _, at in self.taps if at < self.dur], key=lambda x: x[1])

    def lines(self):
        return [x for x in (self.kicker, " ".join(self.rows), self.label, self.source) if x]


__all__ = ["Device", "read_taps"]
