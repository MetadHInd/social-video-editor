"""Puts the layers of a graphic together, frame by frame: the camera, the lights and the particles.

Drawing a layer is the slow part, so each layer is drawn once per state (Scene.frame_state) and kept as
a picture cut to what it covers; a frame only moves those pictures (OpenCV) and blends them. The camera
moves at the full frame rate while the drawing inside a layer may hold for two frames ("on twos").

The pictures kept are limited to `cap_mb`: what does not fit is drawn again when it comes back in the
loop. The first ones stay (a loop larger than the memory would never find what it needs otherwise).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...domain.graphics import atmosphere, kit, links
from ...domain.graphics.camera import FOREGROUND, IDENTITY, SCENERY, SUBJECT, Affine
from ...domain.graphics.motion import LAPS, LOOP_TICKS, ON_TWOS_FPS
from ...domain.graphics.scene import Scene
from ...domain.graphics.theme import is_light
from .backing import Backing, Looks

LIGHT_FPS = 15            # the breathing of the lights changes this often: in steps too small to see, and cheap
STILL = 0.1               # pixels: a place that drifts less than this between two frames is the same picture
CACHE_MB = 256.0          # pictures kept per graphic (a 1080p layer is 8 MB before cutting it to its content)


class PictureCache:
    """Pictures by key, up to a number of megabytes. Never evicts: what does not fit is not kept."""

    def __init__(self, cap_mb: float):
        self.cap = int(cap_mb * 1e6)
        self.used = 0
        self._kept: dict = {}

    def get(self, key):
        return self._kept.get(key)

    def take(self, size: int) -> bool:
        """Whether there is room for `size` bytes more: they are counted from then on."""
        if self.used + size > self.cap:
            return False
        self.used += size
        return True

    def reserve(self, size: int) -> None:
        """Counts what is kept even when there is no room for it: the other pictures have less."""
        self.used += size

    def give_back(self, size: int) -> None:
        self.used -= size

    def put(self, key, value, pixels: np.ndarray) -> bool:
        if not self.take(pixels.nbytes):
            return False
        self._kept[key] = value
        return True

    def __len__(self) -> int:
        return len(self._kept)


@dataclass
class Picture:
    """Premultiplied RGBA pixels whose top left corner is at (x, y) of the frame. None = nothing drawn."""

    pixels: np.ndarray | None
    x: int = 0
    y: int = 0


def _slanted(end: np.ndarray) -> np.ndarray:
    """Which rows belong to an edge that runs at a slant (or bends): row after row it moves by a pixel at most, and
    no single column holds half of it. The short pieces beside one belong to it (the corner of a sheet under it)."""
    slants = []
    cuts = np.flatnonzero((np.abs(np.diff(end)) > 1) | ((end[1:] == 0) != (end[:-1] == 0))) + 1
    for a, b in zip([0, *cuts], [*cuts, len(end)]):
        if end[a]:
            slants.append([a, b, np.unique(end[a:b], return_counts=True)[1].max() < 0.5 * (b - a)])
    out, some = np.zeros(len(end), dtype=bool), any(slanted for _, _, slanted in slants)
    for a, b, slanted in slants:
        out[a:b] = slanted or some and b - a < 0.05 * len(end)
    return out


def continue_past(pixels: np.ndarray, margin: int, edges: tuple[str, ...], near: int, inside: int = 3) -> None:
    """Continues, in the margin around the frame, a drawing cut straight at the edges of the frame (a table, a
    wall that ends there): the margin mirrors what is just inside, so a camera that uncovers a few pixels of it
    finds more of the same. near, inside: how far beyond and inside the frame that cut may be. What bends or ends by itself out
    there is left as it is, and so is what crosses the edge at a slant (a tilted page): its mirror would be a
    piece of it out of place."""
    sides = {"left": pixels, "right": pixels[:, ::-1], "top": pixels.transpose(1, 0, 2),
             "bottom": pixels[::-1].transpose(1, 0, 2)}
    for edge in ("left", "right", "top", "bottom"):               # the last two also fill the corners
        if edge not in edges or margin < 3:
            continue
        side = sides[edge]
        solid = side[:, :margin + inside, 3] >= 250
        end = np.where(solid[:, -1], solid.argmax(axis=1), 0)     # per row: where the drawing ends (0: beyond the margin)
        end[_slanted(end)] = 0
        ends, rows = np.unique(end[end >= max(margin - near, 1)], return_counts=True)
        at_frame = np.abs(ends - margin) <= 2                     # there even a thin thing is a cut, not its own end
        for e in ends[(rows > 0.05 * len(side)) | (at_frame & (rows >= 3))]:
            at = np.flatnonzero(end == e)
            side[at, :e] = side[at, e + 1:2 * e + 1][:, ::-1]


class Compositor:
    """The frames of one layered scene (Scene.layered)."""

    def __init__(self, skia, scene: Scene, canvas, cap_mb: float = CACHE_MB, looks: Looks | None = None,
                 seconds: float = 0.0):
        """canvas(margin=0, pixels=None): makes a SkiaCanvas for the scene's stage. looks: what the renderer already knows of
        the footage it put behind other scenes; seconds: how long it is seen, when that is more than its own time."""
        import cv2

        self.cv2, self.sk, self.scene, self.st = cv2, skia, scene, scene.st
        self.W, self.H = self.st.W, self.st.H
        self.camera = scene.shot()
        self.seed = sum(map(ord, scene.name))
        self.cache = PictureCache(cap_mb)
        self._loose = getattr(self.camera, "loose", ())        # (a camera of the scene's own may not have it)
        self.margin = max(self.camera.margin(SUBJECT), self.camera.margin(FOREGROUND))
        self._sheet = canvas(margin=self.margin)              # layers are drawn here
        self._sheet.budget = self.cache                       # (what it keeps by itself counts too)
        self._frame = np.zeros((self.H, self.W, 4), np.uint8)
        self._top = canvas(pixels=self._frame)                # and put together here
        self._rooms = np.zeros((2, self.H * self.W * 4), np.uint8)
        self._bare: dict = {}                                 # layer → (state, its picture without the words)
        self._moving: dict = {}                               # the last picture of each layer while it moves
        self.on_stage = scene.on_stage()
        self._sign = -1.0 if is_light(self.st.theme) else 1.0     # a light stage is tinted: what the color lacks is taken away
        self._shines = scene.shines()
        self.alive = bool(self.st.theme["motion"].get("ambient", True))
        scene.laps = LAPS
        self._loops = self.alive and type(scene).frame_state is Scene.frame_state      # a state is its place in one ambient loop…
        self._short = self._loops                             # …for the subject too, unless what varies is mixed in it
        self._asides: dict = {}                               # state of the subject → what is drawn over its picture
        self._own_place = type(scene).scenery is not Scene.scenery
        self._still = self._own_place and scene.still_place
        # what stands on a still place stays on it: both are seen by the same camera, so the place keeps its margin
        self._pad = self.margin if self._still and scene.parallax and scene.parallax[0] == scene.parallax[1] else 0
        some = atmosphere.particles(self.st, self.seed) if self.on_stage else []
        self.far, self.near = [p for p in some if not p.near], [p for p in some if p.near]
        self._lights = [(x, *self._reach_of(self._light_picture(x, self._pad))) for x in atmosphere.lights(self.st, self.seed)] if self.on_stage else []
        self._lights = [x for x in self._lights if x[1].size]
        self._entrance = self._entrance_light() if self.on_stage else None
        self._lit: tuple = (None, None, None)                 # (place, light step, the place with its lights)
        self._behind: tuple | None = None                     # (lit place, camera, entrance light, the picture of the three)
        self._base = self._draw_place(lambda cv: scene.scenery(cv, 0.0), self._pad) if self._still else None if self._own_place else self._draw_place(
            lambda cv: kit.scenery(cv, self.st, 0.0, self.seed, part="base"))
        self._footage = Backing(cv2, scene, looks or Looks(), self._pad, self._base if self._base is not None else self._draw_place(
            lambda cv: scene.scenery(cv, 0.0)), self._lights, self._entrance, self._sign,
            max(scene.dur, seconds)) if scene.footage is not None else None
        self._has_front = type(scene).foreground is not Scene.foreground
        self._caption = self._cut(self._draw(lambda cv: scene.caption(cv, scene.settle)))
        fixed = [self._sheet.pixels, self._frame, self._rooms, self._base, self._caption.pixels, *(p for _, p, _ in self._lights),
                 self._entrance and self._entrance[0]]
        self.cache.used += sum(p.nbytes for p in fixed if p is not None)     # these count too
        if self._footage is not None:
            self.cache.used += self._footage.nbytes

    @property
    def readings(self) -> list:
        """How each word is read over the footage behind the graphic (backing.Reading); empty without footage."""
        return self._footage.readings if self._footage is not None else []

    def close(self) -> None:
        """Stops reading the footage; a frame drawn later starts again."""
        if self._footage is not None:
            self._footage.close()

    def share_pages(self, pages: dict) -> None:
        """The pages (canvas.page) it draws are kept in `pages`, and those already there are not drawn again."""
        self._sheet.pages = pages
        self.cache.used += sum(level.nbytes for levels in pages.values() for level in levels)

    # ── drawing layers ───────────────────────────────────────────────────────
    def _draw(self, fn, varied: bool = True) -> np.ndarray:
        self._sheet.begin()
        self.st.varied = varied                               # only here: a flat graphic on this stage stays the same
        try:
            fn(self._sheet)
        finally:
            self.st.varied = False
        return self._sheet.pixels

    def _subject(self, fn) -> Picture:
        pixels = self._draw(fn)
        if self._loose:
            continue_past(pixels, self.margin, self._loose, round(self.st.px(40)), max(round(self.st.px(5)), 2))
        return self._cut(pixels)

    def _draw_place(self, fn, pad: int = 0) -> np.ndarray:
        """A layer that fills the frame (and `pad` pixels around it), as RGB. It comes back whole with each ambient loop."""
        m = self.margin - pad
        full = self._draw(fn, varied=False)
        return self.cv2.cvtColor(full[m:m + self.H + 2 * pad, m:m + self.W + 2 * pad], self.cv2.COLOR_RGBA2RGB)

    def _cut(self, pixels: np.ndarray) -> Picture:
        """A copy of what was drawn, without the empty part around it."""
        x, y, w, h = self.cv2.boundingRect(self.cv2.extractChannel(pixels, 3))
        if w == 0 or h == 0:
            return Picture(None)
        return Picture(pixels[y:y + h, x:x + w].copy(), x - self.margin, y - self.margin)

    def _light_picture(self, light: atmosphere.Light, pad: int = 0) -> np.ndarray:
        """A light at full strength on black (dithered, so it shows no bands): the frames add a share of it — or
        take it away, on a light stage: there it is made of what the color of the light lacks."""
        color = light.color if self._sign > 0 else _complement(light.color)
        return self._draw_place(lambda cv: cv.light(light.x, light.y, light.radius, color, light.alpha, "add"), pad)

    def _reach_of(self, light: np.ndarray) -> tuple[np.ndarray, tuple[slice, slice]]:
        """The part of a light's picture that is not black, and where it is."""
        x, y, w, h = self.cv2.boundingRect(light.max(axis=2))
        spot = (slice(y, y + h), slice(x, x + w))
        return light[spot].copy(), spot

    def _entrance_light(self) -> tuple[np.ndarray, tuple[slice, slice]] | None:
        """(pixels, where they go) of the spot the graphic comes in with."""
        color = getattr(self.scene, "color", None)
        light = atmosphere.entrance_light(self.st, color if isinstance(color, str) and color.startswith("#") else None,
                                          self.scene.focus())
        if light is None:
            return None
        spot = (slice(max(int(light.y - light.radius), 0), min(int(light.y + light.radius) + 1, self.H)),
                slice(max(int(light.x - light.radius), 0), min(int(light.x + light.radius) + 1, self.W)))
        pixels = self._light_picture(light)[spot].astype(np.int16)
        rough = np.random.default_rng(7).integers(-2, 3, pixels.shape[:2] + (1,), np.int16)      # it is shown at a part of
        pixels += rough * (pixels.max(axis=2, keepdims=True) > 2)                                # its strength: still no bands
        return np.clip(pixels, 0, 255).astype(np.uint8), spot

    @staticmethod
    def _once_a_loop(key: tuple, td: float, loops: bool) -> tuple[tuple, float]:
        """The state of the first ambient loop that looks like this one."""
        if key[0] != "settled" or not loops:
            return key, td
        phase = key[1] % LOOP_TICKS
        return ("settled", phase), td - (key[1] - phase) / ON_TWOS_FPS

    def _state(self, layer: str, state: tuple[tuple, float], draw, cut):
        """The picture of a layer in a state (Scene.frame_state): kept, or drawn now."""
        key, td = state
        kept = self.cache.get((layer, key)) if key[0] == "settled" else None
        if kept is not None:
            return kept
        last = self._moving.get(layer)
        if last is not None and last[0] == key:
            return last[1]
        picture = cut(lambda cv: draw(cv, td))
        if key[0] == "settled":
            pixels = picture.pixels if isinstance(picture, Picture) else picture
            self.cache.put((layer, key), picture, pixels if pixels is not None else np.empty(0, np.uint8))
        self._moving[layer] = (key, picture)
        return picture

    def _bare_picture(self, layer: str, key: tuple, td: float, draw, cut) -> Picture:
        """A layer without its words."""
        kept = self._bare.get(layer)
        if kept is None or kept[0] != key:
            self._sheet.wordless, self._sheet.aside = True, []
            try:
                kept = self._bare[layer] = (key, cut(lambda cv: draw(cv, td)))
            finally:
                self._sheet.wordless, self._sheet.aside = False, None
        return kept[1]

    def _put_subject(self, t: float) -> None:
        """The subject, and over it what changes from one ambient loop to the next: that way its picture serves
        every loop. (When something of that kind is under a clip or a layer, each loop has its own pictures.)
        While its words fade (Scene.words_level) the drawing holds, and its picture goes over one without them."""
        level = self.scene.words_level(t)
        full = self.scene.frame_state(t) if level >= 1.0 else resting(self.scene, t)
        state = self._once_a_loop(*full, self._short)
        if state[0] not in self._asides:
            aside = self._sheet.aside = []
            picture = self._state(SUBJECT, state, self.scene.draw, self._subject)
            self._sheet.aside = None
            if self._short and self._sheet.mixed and state[0][0] == "settled":
                self._short = False
                if state != full:
                    self._moving.pop(SUBJECT, None)
                    return self._put_subject(t)
            if state[0][0] != "settled":
                self._asides = {k: v for k, v in self._asides.items() if k[0] == "settled"}
            self._asides[state[0]] = aside
        else:
            self._sheet.aside = []                            # (drawn again when it was not kept: the same things)
            picture = self._state(SUBJECT, state, self.scene.draw, self._subject)
            self._sheet.aside = None
        m = self.camera.matrix(SUBJECT, t)
        if level < 1.0:
            self._blend(self._bare_picture(SUBJECT, *state, self.scene.draw, self._subject), m)
        if level > 0.0:
            self._blend(picture, m, level)
        for place, draw in self._asides[state[0]]:
            cv = self._top.cv
            cv.save()
            cv.concat(self.sk.Matrix.MakeAll(*m, 0, 0, 1))
            cv.translate(-self.margin, -self.margin)
            cv.concat(place)
            draw(self._top, full[1])
            cv.restore()

    def _put_front(self, t: float) -> None:
        """What the graphic draws in front of its subject; its words go when the others do."""
        scene, m = self.scene, self.camera.matrix(FOREGROUND, t)
        level = scene.words_level(t)
        state = scene.frame_state(t) if level >= 1.0 else resting(scene, t)

        def cut(fn) -> Picture:
            return self._cut(self._draw(fn))
        if level < 1.0:
            self._blend(self._bare_picture(FOREGROUND, *state, scene.foreground, cut), m)
        if level > 0.0:
            self._blend(self._state(FOREGROUND, state, scene.foreground, cut), m, level)

    # ── putting them together ────────────────────────────────────────────────
    def _place(self, t: float) -> np.ndarray:
        if self._own_place and not self._still:
            return self._state(SCENERY, self._once_a_loop(*self.scene.frame_state(t), self._loops), self.scene.scenery, self._draw_place)
        return self._base

    def _over_footage(self, t: float) -> np.ndarray:
        """The footage in the wall of the place, both seen by the same camera."""
        cv2, foot, m = self.cv2, self._footage, self.camera.matrix(SUBJECT if self._pad else SCENERY, t)
        part = foot.fixed_part(self._place(t))
        level = atmosphere.entrance_level(t, self.alive, self._shines) if self._entrance else 0.0
        if self._behind is None or self._behind[0] is not part or _apart(m, self._behind[1], self.W, self.H) >= STILL:
            self._behind = (part, m, 0.0, self._place_picture(part, m, 0.0))
        out = foot.moving_part(t, m)
        cv2.add(out, self._behind[3], dst=out)
        if level > 0.002:
            pixels, spot = self._entrance
            cv2.addWeighted(out[spot], 1.0, pixels, self._sign * level, 0.0, dst=out[spot])
        return out

    def _lit_place(self, t: float) -> np.ndarray:
        place = self._place(t)
        if not self._lights:
            return place
        step = math.floor(t * LIGHT_FPS + 1e-6)
        if self._lit[0] is not place or self._lit[1] != step:
            lit = place.copy()
            for light, pixels, spot in self._lights:
                self.cv2.addWeighted(lit[spot], 1.0, pixels, self._sign * light.level(step / LIGHT_FPS), 0.0, dst=lit[spot])
            self._lit = (place, step, lit)
        return self._lit[2]

    def _backdrop(self, t: float) -> np.ndarray:
        """The place under its lights, seen by the camera. While it drifts less than STILL pixels, the last one."""
        if self._footage is not None:
            return self._over_footage(t)
        place, m = self._lit_place(t), self.camera.matrix(SUBJECT if self._pad else SCENERY, t)
        level = atmosphere.entrance_level(t, self.alive, self._shines) if self._entrance else 0.0
        if self._behind is not None and self._behind[0] is place and abs(self._behind[2] - level) < 0.004 and _apart(
                m, self._behind[1], self.W, self.H) < STILL:
            return self._behind[3]
        picture = self._place_picture(place, m, level)
        self._behind = (place, m, level, picture)
        return picture

    def _place_picture(self, place: np.ndarray, m: Affine, level: float) -> np.ndarray:
        cv2 = self.cv2
        if m != IDENTITY or self._pad:
            place = cv2.warpAffine(place, _pixel_matrix(m, -self._pad, -self._pad, 0, 0), (self.W, self.H), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REPLICATE)
        if level > 0.002:
            pixels, spot = self._entrance
            place = place.copy() if m == IDENTITY else place
            cv2.addWeighted(place[spot], 1.0, pixels, self._sign * level, 0.0, dst=place[spot])
        return place

    def _room(self, w: int, h: int) -> list[np.ndarray]:
        """Two RGBA pictures to work on, in memory that is used again for every frame."""
        return [room[:w * h * 4].reshape(h, w, 4) for room in self._rooms]

    def _blend(self, picture: Picture, m: Affine = IDENTITY, level: float = 1.0) -> None:
        """Puts a picture on the frame, moved by the camera (cubic sampling: the letters stay sharp)."""
        if picture.pixels is None:
            return
        cv2, pixels, x, y = self.cv2, picture.pixels, picture.x, picture.y
        if m != IDENTITY:
            h, w = pixels.shape[:2]
            corners = [(m[0] * a + m[1] * b + m[2], m[3] * a + m[4] * b + m[5]) for a in (x, x + w) for b in (y, y + h)]
            x0 = max(math.floor(min(c[0] for c in corners)) - 1, 0)
            y0 = max(math.floor(min(c[1] for c in corners)) - 1, 0)
            x1 = min(math.ceil(max(c[0] for c in corners)) + 1, self.W)
            y1 = min(math.ceil(max(c[1] for c in corners)) + 1, self.H)
            if x1 <= x0 or y1 <= y0:
                return
            moved, limit = self._room(x1 - x0, y1 - y0)
            cv2.warpAffine(pixels, _pixel_matrix(m, x, y, x0, y0), (x1 - x0, y1 - y0), dst=moved, flags=cv2.INTER_CUBIC,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
            alpha = cv2.extractChannel(moved, 3)               # cubic sampling overshoots at the edges
            cv2.merge([alpha, alpha, alpha, alpha], dst=limit)
            pixels = cv2.min(moved, limit, dst=moved)
            x, y = x0, y0
        image = self.sk.Image.fromarray(np.ascontiguousarray(pixels), colorType=self.sk.kRGBA_8888_ColorType,
                                        alphaType=self.sk.kPremul_AlphaType, copy=False)
        if level < 1.0:
            self._top.cv.drawImage(image, x, y, self.sk.SamplingOptions(), self.sk.Paint(Alphaf=max(level, 0.0)))
        else:
            self._top.cv.drawImage(image, x, y)

    def _live(self, layer: str, t: float, draw, depth: float | None = None) -> None:
        """Small moving things, drawn anew for every frame under the camera of their layer."""
        a, b, c, d, e, f = self.camera.matrix(layer, t, depth)
        cv = self._top.cv
        cv.save()
        cv.concat(self.sk.Matrix.MakeAll(a, b, c, d, e, f, 0, 0, 1))
        draw(self._top)
        cv.restore()

    def frame(self, t: float) -> np.ndarray:
        """The frame at `t` as RGB (H×W×3)."""
        cv2, st, scene = self.cv2, self.st, self.scene
        cv2.cvtColor(self._backdrop(t), cv2.COLOR_RGB2RGBA, dst=self._frame)
        if not self._own_place and self._footage is None:         # (its pulses run along traces the footage hides)
            self._live(SCENERY, t, lambda cv: kit.scenery(cv, st, t, self.seed, part="life"))
        if self.far:
            self._live(SCENERY, t, lambda cv: atmosphere.draw_particles(cv, st, self.far, t), atmosphere.FAR_DEPTH)
        self._put_subject(t)
        if self._has_front:
            self._put_front(t)
        if self.near:
            self._live(FOREGROUND, t, lambda cv: atmosphere.draw_particles(cv, st, self.near, t))
        level = scene.caption_level(t)
        if level > 0.0:
            self._blend(self._caption, level=level)
        return cv2.cvtColor(self._frame, cv2.COLOR_RGBA2RGB)


def resting(scene: Scene, t: float) -> tuple[tuple, float]:
    """The state to draw while the words fade: once the graphic has settled, the one it had when they started."""
    since = links.words_fading_from(scene.words_until)
    held = scene.frame_state(since) if since is not None and 0 <= since <= t else None
    return held if held is not None and held[0][0] == "settled" else scene.frame_state(t)


def _apart(m: Affine, n: Affine, W: int, H: int) -> float:
    """How far apart two cameras put a corner of the frame, at most (pixels)."""
    return max(max(abs((m[k] - n[k]) * x + (m[k + 1] - n[k + 1]) * y + m[k + 2] - n[k + 2]) for k in (0, 3))
               for x in (0, W) for y in (0, H))


def _complement(color: str) -> str:
    return "#" + "".join(f"{255 - int(color[i:i + 2], 16):02X}" for i in (1, 3, 5))


def _pixel_matrix(m: Affine, x: float, y: float, x0: float, y0: float) -> np.ndarray:
    """The camera's matrix (frame coordinates) for the pixels of a picture placed at (x, y), written to a
    window that starts at (x0, y0). OpenCV counts from the middle of a pixel, the canvas from its corner."""
    a, b, c, d, e, f = m
    ox, oy = x + 0.5, y + 0.5
    return np.array([[a, b, a * ox + b * oy + c - 0.5 - x0], [d, e, d * ox + e * oy + f - 0.5 - y0]], np.float64)
