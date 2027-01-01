"""Paints the flat montage styles (domain/montage.py) frame by frame, and gives every montage its finish.

Layers, back to front: the photo of the moment (cover crop around its focus, a push that starts on the change) or,
behind a cut-out, the photo out of focus and then the same one as a paper print,
the words (behind the subject), the cut-out subject, then the finish: bloom, a light on the downbeat, vignette
and film grain. The 3D styles come from Blender without a finish and go through the same `Finish`.
"""
from __future__ import annotations

import math
import threading
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ...domain.montage import (
    WORD_PLACES,
    beat_phase,
    beat_pulse,
    change_times,
    focus_level,
    heart,
    look_of,
    print_place,
    slot_at,
    subject_size,
    word_motion,
    word_place,
    words_at,
)
from ...domain.subjects import base_row, crop_window, standing
from .montage_details import PEN, TAPE, Lights, handwriting, moved_letters, put_tape, sweep, viewfinder

LINE, LINE_COLOR = 5.0, (255, 252, 244)        # the line around a cut-out, in pixels of a 1080-wide frame
OVERSCAN = 1.16                    # canvases are this much larger than the frame: room to push and shake
KEPT_CANVASES = 14
WORKERS = 4                         # frames drawn at the same time
SUBJECT_LIGHT = 0.50                # lightness its middle tones are taken to
WIDEST = 1.08                      # width / height of a print at most
SWEEP = 0.12                       # seconds a photo takes to cover the one before it
PAPER = (250, 247, 240)            # the border of the prints
WORD_WIDTH, WORD_HEIGHT = 0.94, 0.46


def in_focus(rgb: np.ndarray, alpha: np.ndarray, scale: float = 1.0) -> np.ndarray:
    """The subject as the eye looks for it: lit when it was in the shade, with its relief and its detail brought out."""
    import cv2

    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    inside = lab[..., 0][alpha > 0.6]
    if inside.size < 50:
        return rgb
    middle = float(np.clip(np.median(inside) / 255, 0.04, 0.9))
    gamma = float(np.clip(np.log(SUBJECT_LIGHT) / np.log(middle), 0.45, 1.25))
    lut = (np.power(np.arange(256) / 255.0, gamma) * 255).astype(np.uint8)
    L = cv2.LUT(lab[..., 0], lut)
    L = cv2.addWeighted(L, 0.86, cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(L), 0.14, 0)
    fine, wide = cv2.GaussianBlur(L, (0, 0), 1.3 * max(scale, 1.0)), cv2.GaussianBlur(L, (0, 0), 14)
    x = L.astype(np.float32)
    lab[..., 0] = np.clip(x + 0.5 * (x - fine) + 0.06 * (x - wide), 0, 255).astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def outline(alpha: np.ndarray, width: float) -> np.ndarray:
    """A smooth line of `width` pixels around a cut-out (not inside its holes), going a little under its edge so that
    nothing of its old background is left between both."""
    import cv2

    solid = np.zeros(alpha.shape, np.uint8)
    found, _ = cv2.findContours((alpha > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(solid, [c for c in found if cv2.contourArea(c) > alpha.size * 2e-4], -1, 255, cv2.FILLED)
    r = max(int(round(width)), 1)
    smooth = ((cv2.GaussianBlur(solid, (0, 0), 0.9 * r + 0.1) > 110) * 255).astype(np.uint8)
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    around = cv2.GaussianBlur(cv2.dilate(cv2.max(smooth, solid), disc), (0, 0), 0.45 * r)
    around = np.clip((around.astype(np.float32) / 255 - 0.25) / 0.5, 0, 1)
    return around * (cv2.erode(solid, disc) == 0)


class Finish:
    """Bloom, beat light, vignette and grain over a uint8 RGB frame (the same for flat and 3D montages)."""

    def __init__(self, W: int, H: int, look: dict, seed: int = 7):
        self.W, self.H, self.look = W, H, look
        y, x = np.ogrid[-1:1:complex(0, H), -1:1:complex(0, W)]
        d = np.sqrt((x * 0.95) ** 2 + (y * 0.85) ** 2)
        shade = 1 - 0.20 * np.clip((d - 0.55) / 0.75, 0, 1) ** 1.6
        self.shade = np.repeat((shade * 255).astype(np.uint8)[:, :, None], 3, axis=2)
        rng = np.random.default_rng(seed)
        self.grain = [rng.normal(0, 2.4, (H // 2 + 32, W // 2 + 32)).astype(np.float32) for _ in range(4)]

    def __call__(self, frame: np.ndarray, k: int, light: float = 0.0, haze: float = 1.0) -> np.ndarray:
        import cv2

        bloom = self.look["bloom"] * haze
        if bloom > 0:
            small = cv2.resize(frame, (self.W // 4, self.H // 4), interpolation=cv2.INTER_AREA)
            bloom *= min(max((175 - float(small.mean())) / 90, 0.0), 1.0)          # a bright sky needs no more light
            high = cv2.subtract(small, np.full_like(small, 130))
            wide = cv2.addWeighted(cv2.GaussianBlur(high, (0, 0), 6), 1.0, cv2.GaussianBlur(high, (0, 0), 24), 1.1, 0)
            frame = cv2.addWeighted(frame, 1.0, cv2.resize(wide, (self.W, self.H)), 1.6 * bloom, 0)
        if light > 0.01:
            frame = cv2.convertScaleAbs(frame, alpha=1 + 0.20 * light, beta=10 * light)
        frame = cv2.multiply(frame, self.shade, scale=1 / 255)
        g = self.grain[k % len(self.grain)]
        ox, oy = (k * 13) % 32, (k * 7) % 32
        noise = cv2.resize(g[oy:oy + self.H // 2, ox:ox + self.W // 2], (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        return np.clip(frame.astype(np.float32) + noise[:, :, None], 0, 255).astype(np.uint8)


class WordArt:
    """The words as alpha masks as large as the frame allows, one per typeface."""

    def __init__(self, W: int, H: int, fonts: list[tuple[str, int]]):
        self.W, self.H, self.fonts, self._made, self._parts = W, H, fonts, {}, {}

    def mask(self, text: str, font: int, y: float = 0.40) -> tuple[np.ndarray, np.ndarray]:
        """(letters, glow), float32 0–1 at frame size, the letters centered at `y` of the height."""
        import cv2
        from PIL import Image, ImageDraw, ImageFont

        key = (text, font % len(self.fonts), round(y, 3))
        if key not in self._made:
            path, face = self.fonts[key[1]]
            probe = ImageFont.truetype(path, 400, index=face)
            x0, y0, x1, y1 = probe.getbbox(text)
            size = 400 * min(self.W * WORD_WIDTH / max(x1 - x0, 1), self.H * WORD_HEIGHT / max(y1 - y0, 1))
            f = ImageFont.truetype(path, int(size), index=face)
            x0, y0, x1, y1 = f.getbbox(text)
            tall = min(max(self.H * 0.26 / max(y1 - y0, 1), 1.0), 1.9)       # short lines are stretched: they fill the frame
            w, h = x1 - x0, y1 - y0
            im = Image.new("L", (w + 8, h + 8), 0)
            ImageDraw.Draw(im).text((4 - x0, 4 - y0), text, font=f, fill=255)
            im = im.resize((im.width, int(im.height * tall)), Image.LANCZOS)
            full = Image.new("L", (self.W, self.H), 0)
            full.paste(im, ((self.W - im.width) // 2, int(self.H * y - im.height / 2)))
            m = np.asarray(full, np.float32) / 255
            small = cv2.resize(m, (self.W // 4, self.H // 4), interpolation=cv2.INTER_AREA)
            glow = np.clip(cv2.GaussianBlur(small, (0, 0), 7) * 0.8 + cv2.GaussianBlur(small, (0, 0), 26) * 0.8, 0, 1)
            self._made[key] = m, cv2.resize(glow, (self.W, self.H))
            left = (self.W - im.width) // 2 + 4 - x0
            cuts = [int(round(min(max(left + f.getlength(text[:j]), 0), self.W))) for j in range(len(text))]
            top = int(self.H * y - im.height / 2)
            self._parts[key] = [max(cuts[0] - 6, 0), *cuts[1:], min((self.W + im.width) // 2 + 6, self.W)], (max(top, 0), min(top + im.height, self.H))
        return self._made[key]

    def parts(self, text: str, font: int, y: float) -> tuple[list[int], tuple[int, int]]:
        """(the columns between its letters, its first and last row) of a word already made."""
        return self._parts[text, font % len(self.fonts), round(y, 3)]


class MontagePainter:
    """frames(): n uint8 RGB frames of a flat montage.

    pictures: per photo {"rgb": uint8, "focus": (x, y), "mask": float32 or None}; subject: the same, cut out."""

    def __init__(self, shot: dict, pictures: list[dict], subject: dict | None, W: int, H: int,
                 fonts: list[tuple[str, int]], beats: list[float], strong: list[float], dur: float,
                 hand: tuple[str, int] | None = None):
        self.shot, self.pictures, self.subject = shot, pictures, subject
        self.W, self.H, self.dur, self.beats, self.strong = W, H, dur, beats, strong
        self.look = look_of(shot["look"])
        self.times = change_times(dur, beats, shot["rate"]) if shot["style"] in ("silhouette", "burst") else [0.0]
        self.words = WordArt(W, H, fonts)
        self.finish = Finish(W, H, self.look)
        self.lights, self.hand = Lights(W, H, shot["look"]), hand
        self._canvases: OrderedDict = OrderedDict()
        self._is_wide: dict[int, bool] = {}
        self._lock = threading.RLock()                    # canvases, words and the filled background are made once
        self._cut = self._place_subject() if shot["style"] == "silhouette" and subject else None
        self._buried = False
        self._heights = [float(w["y"]) if "y" in w else self._readable(w["text"]) for w in shot["words"]]

    # ── layers ───────────────────────────────────────────────────────────────
    def _canvas(self, i: int) -> tuple[np.ndarray, np.ndarray | None]:
        """The photo (graded) and its mask covering the frame with room to move."""
        with self._lock:
            return self._make_canvas(i)

    def _make_canvas(self, i: int) -> tuple[np.ndarray, np.ndarray | None]:
        import cv2

        i %= len(self.pictures)
        if i in self._canvases:
            self._canvases.move_to_end(i)
            return self._canvases[i]
        p = self.pictures[i]
        h, w = p["rgb"].shape[:2]
        cw, ch = int(self.W * OVERSCAN), int(self.H * OVERSCAN)
        x, y, ww, hh = crop_window(w, h, cw, ch, p["focus"])
        M = np.array([[ww / cw, 0, x], [0, hh / ch, y]], np.float64)
        flags = cv2.WARP_INVERSE_MAP | (cv2.INTER_AREA if ww > cw else cv2.INTER_CUBIC)
        rgb = cv2.warpAffine(p["rgb"], M, (cw, ch), flags=flags, borderMode=cv2.BORDER_REPLICATE)
        mask = None
        if p.get("mask") is not None:
            m = cv2.resize(p["mask"], (w, h), interpolation=cv2.INTER_LINEAR) if p["mask"].shape != (h, w) else p["mask"]
            mask = cv2.warpAffine(m, M, (cw, ch), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
        self._canvases[i] = rgb, mask
        if len(self._canvases) > KEPT_CANVASES:
            self._canvases.popitem(last=False)
        return self._canvases[i]

    def _view(self, canvas: np.ndarray, zoom: float, dx: float = 0.0, dy: float = 0.0, border=None) -> np.ndarray:
        """The W×H window of a canvas at `zoom` (1 = the whole frame's crop), moved by dx, dy frame pixels."""
        import cv2

        ch, cw = canvas.shape[:2]
        s = 1 / max(zoom, 1 / OVERSCAN)
        M = np.array([[s, 0, cw / 2 - self.W * s / 2 - dx * s], [0, s, ch / 2 - self.H * s / 2 - dy * s]], np.float64)
        return cv2.warpAffine(canvas, M, (self.W, self.H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_CONSTANT if border is not None else cv2.BORDER_REPLICATE)

    def _place_subject(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The cut-out rising from the bottom edge, as large as the frame allows, lit and sharp:
        (rgb, alpha, the line around it) on a canvas."""
        import cv2

        rgb, mask = self.subject["rgb"], self.subject["mask"]
        h, w = rgb.shape[:2]
        mask = cv2.resize(mask, (w, h)) if mask.shape != (h, w) else mask
        mask = standing(mask, cv2.connectedComponents((mask > 0.08).astype(np.uint8))[1], base_row(mask))
        ys, xs = np.flatnonzero((mask > 0.5).any(axis=1)), np.flatnonzero((mask > 0.5).any(axis=0))
        x0, x1, y0, y1 = xs[0], xs[-1] + 1, ys[0], ys[-1] + 1
        y1 = max(base_row(mask), y0 + 1)
        cw, ch = int(self.W * OVERSCAN), int(self.H * OVERSCAN)
        s = self.W * subject_size((x1 - x0) / (y1 - y0), self.W / self.H, x0 <= w * 0.012 and x1 >= w * 0.988) / (x1 - x0)
        bottom = (ch + self.H) / 2 + self.H * 0.03                       # its foot, under the edge even at the widest view
        M = np.array([[s, 0, cw / 2 - s * (x0 + x1) / 2], [0, s, bottom - s * y1]], np.float64)
        a = cv2.warpAffine(mask, M, (cw, ch), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        a = cv2.GaussianBlur(np.clip(a, 0, 1), (0, 0), 1.5 * self.W / 1080 + 0.01)
        a = np.clip((a - 0.46) / 0.34, 0, 1)                                 # a clean edge, just inside the old one
        pic = cv2.warpAffine(rgb, M, (cw, ch), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        return in_focus(pic, a, s), a, outline(a, LINE * self.W / 1080)

    def _readable(self, text: str) -> float:
        """Where a word goes: behind the subject as long as it can still be read, higher when it would be hidden."""
        mask = self._cut[1] if self._cut else self._canvas(0)[1] if self.shot["style"] == "depth" else None
        if mask is None:
            return WORD_PLACES[0]
        alpha = self._view(mask, 1.0, border=0)
        hidden = []
        for y in WORD_PLACES:
            letters, _ = self.words.mask(text, 0, y)
            hidden.append(float((letters * alpha).sum() / max(letters.sum(), 1e-6)))
        self._buried = self._buried or min(hidden) > 0.6                 # a subject as large as the frame: in front of it, then
        return WORD_PLACES[word_place(hidden)]

    def _write(self, frame: np.ndarray, t: float, slot: int) -> np.ndarray:
        import cv2

        for i, level in words_at(self.shot["words"], t, self.dur):
            w = self.shot["words"][i]
            font = slot * 5 + i if self.shot["flicker"] else int(w.get("font", 0))
            with self._lock:
                letters, glow = self.words.mask(w["text"], font, self._heights[i])
                cuts, box = self.words.parts(w["text"], font, self._heights[i])
            age, motion = t - w["at"], word_motion(w["text"])
            if motion == "dance" or age < 0.45:
                letters = moved_letters(letters, cuts, box, motion, age, beat_phase(t, self.beats))
            grow = 1.0 + 0.05 * age + (heart(age) if motion == "heart" else 0.0)
            M = cv2.getRotationMatrix2D((self.W / 2, self.H * self._heights[i]), 0, grow)
            letters = cv2.warpAffine(letters, M, (self.W, self.H)) * level
            shade = cv2.warpAffine(glow, M, (self.W, self.H)) * level
            glow = shade * self.look["glow"]
            ink = np.asarray(self.look["ink" if i % 2 == 0 else "accent"], np.float32)
            f = frame.astype(np.float32)
            shadow = 1 - 0.30 * np.clip(shade * 1.2, 0, 1)[..., None]                    # a little shadow around the word
            f = f * shadow
            f = 255 - (255 - f) * (1 - glow[..., None] * ink / 255 * 0.85)               # its light, screened
            fill = ink
            if motion == "shine":                                                        # a light runs over the letters
                bright = (255, 196, 84) if float(ink.min()) > 190 else (255, 255, 255)
                band = sweep(letters.shape, self.W * (-0.25 + 1.5 * (age % 0.93) / 0.62), 0.085 * self.W)[..., None]
                fill = ink * (1 - band) + np.float32(bright) * band
            f = f * (1 - 0.97 * letters[..., None]) + fill * 0.97 * letters[..., None]
            frame = np.clip(f, 0, 255).astype(np.uint8)
            if motion == "shine":
                self.lights.glints(frame, cuts, box, age, level)
            elif motion == "stars":
                self.lights.night(frame, t, 0.9 * level)
        return frame

    @staticmethod
    def _over(frame: np.ndarray, top: np.ndarray, alpha: np.ndarray) -> np.ndarray:
        a = alpha[..., None]
        return (frame * (1 - a) + top * a + 0.5).astype(np.uint8)

    # ── frames ───────────────────────────────────────────────────────────────
    def frame(self, k: int, fps: float) -> np.ndarray:
        import cv2

        t = k / fps
        slot = slot_at(self.times, t)
        since = t - self.times[slot]
        pulse = beat_pulse(t, self.beats)
        style = self.shot["style"]
        rgb, mask = self._canvas(slot) if not self._cut else (None, None)
        if style == "depth":
            return self.finish(self._depth_frame(rgb, mask, t), k, 0.5 * beat_pulse(t, self.strong, 0.22), haze=0.3)
        push = 1.0 + 0.10 * math.exp(-since / 0.07) + 0.045 * min(since, 1.2)
        side = 26 * math.exp(-since / 0.06) * (1 if slot % 2 else -1)
        if style == "burst":
            frame = self._view(rgb, push, side)
            if self.shot["words"]:
                bare = frame
                frame = self._write(frame, t, slot)
                if mask is not None:
                    frame = self._over(frame, bare, self._view(mask, push, side, border=0))
            return self.finish(frame, k, beat_pulse(t, self.strong, 0.12), haze=0.5)
        frame = self._behind(slot, since) if self._cut else self._view(rgb, push, side)
        self.lights.float_dust(frame, t, pulse)
        frame = self._write(frame, t, slot)
        if self._cut:
            body, alpha, line = self._cut
            zoom = 0.96 + 0.07 * t / self.dur + 0.018 * pulse
            up = 0.11 * self.H * math.exp(-t / 0.075) * (t < 0.6)                         # it comes up from below on the cut
            a, e = self._view(alpha, zoom, 0, up, border=0), self._view(line, zoom, 0, up, border=0)
            halo = cv2.resize(cv2.GaussianBlur(cv2.resize(a, (self.W // 4, self.H // 4)), (0, 0), 9 * self.W / 1080 + 0.01), (self.W, self.H))
            halo = self._view(halo, 1.0, 10 * self.W / 1080, 14 * self.W / 1080)
            frame = (frame * (1 - 0.50 * np.clip(halo - a, 0, 1)[..., None])).astype(np.uint8)      # the shadow it casts on the photo
            frame = self._over(frame, np.float32(LINE_COLOR), e)
            frame = self._over(frame, self._view(body, zoom, 0, up), a)
            self.lights.float_dust(frame, t, pulse, near=True)
        return self.finish(frame, k, 0.6 * beat_pulse(t, self.strong, 0.12), haze=0.3)

    def _print(self, i: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """A photo as a paper print, in its own colors: (rgb, alpha, shadow) on a canvas with room for the shadow."""
        import cv2

        i %= len(self.pictures)
        with self._lock:
            if ("print", i) not in self._canvases:
                rgb = self.pictures[i]["rgb"]
                h, w = rgb.shape[:2]
                if w > h * WIDEST:                                # a wide photo would be a strip: it is printed almost square
                    x, y, ww, hh = crop_window(w, h, int(h * WIDEST), h, self.pictures[i]["focus"])
                    rgb = rgb[int(y):int(y + hh), int(x):int(x + ww)]
                    h, w = rgb.shape[:2]
                s = min(self.W * 0.90 / w, self.H * 0.64 / h)
                w, h, edge, room = int(w * s), int(h * s), int(self.W * 0.020), int(self.W * 0.06)
                self._is_wide[i] = w > h
                text, foot = self._caption(i, w, h)
                small = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
                paper = cv2.copyMakeBorder(small, edge, foot, edge, edge, cv2.BORDER_CONSTANT, value=PAPER)
                for written, x in text:
                    y = edge + h + (foot - written.shape[0]) // 2
                    at = paper[y:y + written.shape[0], x:x + written.shape[1]]
                    written = written[:at.shape[0], :at.shape[1]]
                    at[:] = (at * (1 - 0.88 * written[..., None]) + np.float32(PEN) * 0.88 * written[..., None]).astype(np.uint8)
                paper = cv2.copyMakeBorder(paper, room, room, room, room, cv2.BORDER_CONSTANT, value=PAPER)
                alpha = np.zeros(paper.shape[:2], np.float32)
                alpha[room:-room, room:-room] = 1
                shadow = cv2.GaussianBlur(alpha, (0, 0), room / 3)
                right = print_place(i)[0] < 0.5                    # the corner that is well inside the frame
                corner = (paper.shape[1] - room - edge, room + edge) if right else (room + edge, room + edge)
                paper, alpha = put_tape(paper, alpha, corner, 40 if right else -40, self.W, TAPE[self.shot["look"]])
                self._canvases["print", i] = paper, alpha, shadow
                if len(self._canvases) > KEPT_CANVASES:
                    self._canvases.popitem(last=False)
            return self._canvases["print", i]

    def _caption(self, i: int, w: int, h: int) -> tuple[list[tuple[np.ndarray, int]], int]:
        """([(a line written on print i, its column)], the height of its lower border): all of it on the side the subject
        leaves free, or the place on one side and the day on the other, as large as it fits. An ordinary border when
        there is nothing to say or no room to read it."""
        plain, foot = int(self.W * 0.020), int(self.W * 0.078)
        text = self.shot["captions"][i] if i < len(self.shot["captions"]) else None
        if not text or not self.hand or not self._cut:
            return [], plain
        y = int(self._top(w > h) + plain + h)
        band = self._view(self._cut[1] + self._cut[2], 1.0, border=0)[min(y, self.H - 2):y + foot]
        left = self.W * print_place(i)[0] - w / 2 - plain                                     # the print's first column in the frame
        edge, gap = plain + 0.02 * w, 0.025 * self.W
        taken = np.flatnonzero(band.max(axis=0) > 0.3)
        first, last = (taken[0], taken[-1]) if taken.size else (self.W / 2, self.W / 2)
        room = first - gap - max(left + edge, 0.02 * self.W), min(left + plain + w - 0.02 * w, 0.98 * self.W) - last - gap
        place, _, day = text.partition(", ")
        ways = [[text, None], [None, text], *([[place, day]] if day else [])]
        best: tuple[float, list] = (0.0, [])
        for way in ways:
            size = 0.062 * self.W
            for said, free in zip(way, room):
                if said:
                    size = min(size, 200 * max(free, 0) / max(handwriting(said, self.hand, 200).shape[1], 1))
            if size > best[0] * 1.04:
                best = size, way
        if best[0] < 0.034 * self.W:
            return [], plain
        out = []
        for k, said in enumerate(best[1]):
            if said:
                ink = handwriting(said, self.hand, int(best[0]))[:foot]
                start = max(left + edge, 0.02 * self.W) if k == 0 else min(left + plain + w - 0.02 * w, 0.98 * self.W) - ink.shape[1]
                out.append((ink, int(start - left)))
        return out, foot

    def _top(self, wide: bool) -> float:
        """The row of the top edge of a print."""
        return self.H * (0.055 if wide else 0.025)

    def _soft(self, rgb: np.ndarray, amount: float = 1.0) -> np.ndarray:
        import cv2

        h, w = rgb.shape[:2]
        small = cv2.GaussianBlur(cv2.resize(rgb, (w // 4, h // 4), interpolation=cv2.INTER_AREA), (0, 0), 4.2 * amount * self.W / 1080 + 0.01)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)

    def _passing(self, i: int, since: float) -> np.ndarray:
        """A photo that fills the whole back, out of focus, and goes past: it comes in from a side and never stops."""
        i %= len(self.pictures)
        with self._lock:
            if ("soft", i) not in self._canvases:
                rgb, _ = self._make_canvas(i)
                self._canvases["soft", i] = self._soft(rgb)
            soft = self._canvases["soft", i]
        side = 1 if i % 2 else -1
        return self._view(soft, 1.04, side * self.W * 0.06 * (1 - min(since / 0.9, 2.0)))

    def _behind(self, slot: int, since: float) -> np.ndarray:
        """Behind the subject, one photo at a time: it sweeps in filling everything, out of focus; then it comes into focus
        while it shrinks to a paper print, and what was blurred stays at its back."""
        import cv2

        length = (self.times[slot + 1] if slot + 1 < len(self.times) else self.dur) - self.times[slot]
        sharp = focus_level(since, length)
        frame = self._passing(slot, since)
        if sharp > 0:
            paper, alpha, shadow = self._print(slot)
            x, tilt = print_place(slot)
            h, w = alpha.shape
            room, edge = int(self.W * 0.06), int(self.W * 0.020)
            cover = 1.06 * max(self.W / (w - 2 * (room + edge)), self.H / (h - 2 * (room + edge)))
            size = cover ** (1 - sharp) * (1 + 0.02 * max(since - 0.5 * length, 0.0))
            y = self._top(self._is_wide[slot % len(self.pictures)]) - room + h / 2                                  # its top edge, just inside the frame
            M = cv2.getRotationMatrix2D((w / 2, h / 2), tilt * sharp, size)
            M[:, 2] += self.W * (0.5 + (x - 0.5) * sharp) - w / 2, self.H / 2 + (y - self.H / 2) * sharp - h / 2
            drop = M.copy()
            drop[:, 2] += self.W * 0.010, self.W * 0.018
            whole = (self.W, self.H)
            out = frame.astype(np.float32) * (1 - 0.60 * cv2.warpAffine(shadow, drop, whole)[..., None])
            a = cv2.warpAffine(alpha, M, whole)[..., None]
            taken = since - 0.5 * length                                                 # click: a flash and a gloss on the paper
            light = 0.26 * math.exp(-taken / 0.06) if taken >= 0 else 0.0
            shine = light + 0.20 * sweep((self.H, self.W), self.W * (-0.3 + 1.7 * taken / 0.34), 0.09 * self.W)[..., None] * (0 <= taken < 0.34)
            out = out * (1 - a) + cv2.warpAffine(paper, M, whole, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) * a
            frame = (out + (255 - out) * shine * a).astype(np.uint8)
            if sharp < 1:
                frame = cv2.addWeighted(frame, sharp, self._soft(frame, 1 - 0.6 * sharp), 1 - sharp, 0)
        if sharp < 1:                                                              # the camera looks for it, and has it
            close = 1 + 0.16 * math.exp(-since / 0.07)
            half = self.W * 0.44 * close, self.H * 0.235 * close
            middle = self.W / 2, self.H * 0.30
            viewfinder(frame, (middle[0] - half[0], middle[1] - half[1], middle[0] + half[0], middle[1] + half[1]),
                       min(since / 0.06, 1.0) * (1 - sharp) * 0.95, min(max(since / (0.5 * length), 0.0), 1.0) ** 4)
        if slot and since < SWEEP:                                                 # over what was there
            before = self._behind(slot - 1, self.times[slot] - self.times[slot - 1])
            edge = int(self.W * (1 - (1 - since / SWEEP) ** 3))
            if slot % 2:
                before[:, :edge] = frame[:, self.W - edge:]
            else:
                before[:, self.W - edge:] = frame[:, :edge]
            return before
        return frame

    def _depth_frame(self, rgb: np.ndarray, mask: np.ndarray | None, t: float) -> np.ndarray:
        p = t / self.dur
        ease = 1 - (1 - p) ** 1.7                                 # it opens on the cut and settles
        if mask is None:                                          # nobody to cut out: the camera goes to where to look
            fx, fy = self.shot.get("focus") or self.pictures[0]["focus"]
            zoom = 1.0 + (0.30 if self.shot.get("focus") else 0.12) * ease                # closer when somebody said where
            room = (OVERSCAN * zoom - 1) * 0.99                                          # what is at an edge stays at it
            return self._write(self._view(rgb, zoom, (0.5 - fx) * self.W * room, (0.5 - fy) * self.H * room), t, 0)
        with self._lock:
            if not hasattr(self, "_back"):
                back = _without_subject(rgb, mask)
                self._front = in_focus(rgb, mask)
                rows = np.flatnonzero((mask > 0.5).any(axis=1))
                low = (rows[-1] if rows.size else mask.shape[0]) / mask.shape[0]           # by its feet the ground is the photo's own
                keep = np.clip((np.linspace(0, 1, mask.shape[0]) - (low - 0.10)) / 0.03, 0, 1)[:, None, None]
                self._back = (back * (1 - keep) + rgb * keep).astype(np.uint8)
                self._foot = float(np.clip((rows[-1] if rows.size else self.H) - (mask.shape[0] - self.H) / 2, 0, self.H))
        near, dx = 1.0 + 0.15 * ease, -16 * (ease - 0.5)
        dy = (near - 1) * (self.H / 2 - self._foot)                                     # it grows from where it stands
        frame = self._ground(self._back, (1.0 + 0.04 * ease, 14 * (ease - 0.5), 0.0), (near, dx, dy))
        self.lights.float_dust(frame, t, beat_pulse(t, self.beats))
        frame = frame if self._buried else self._write(frame, t, 0)
        frame = self._over(frame, self._view(self._front, near, dx, dy), self._view(mask, near, dx, dy, border=0))
        return self._write(frame, t, 0) if self._buried else frame

    def _ground(self, canvas: np.ndarray, far: tuple, near: tuple) -> np.ndarray:
        """The background seen as `far` (zoom, dx, dy), except the ground by the subject's feet, which moves with it (`near`)."""
        import cv2

        ch, cw = canvas.shape[:2]
        y = np.arange(self.H, dtype=np.float32)[:, None]
        x = np.arange(self.W, dtype=np.float32)[None, :]
        w = np.clip((y - (self._foot - 0.36 * self.H)) / (0.22 * self.H), 0, 1)
        w = w * w * (3 - 2 * w)
        maps = []
        for zoom, dx, dy in (far, near):
            s = 1 / max(zoom, 1 / OVERSCAN)
            maps.append((s * x + cw / 2 - self.W * s / 2 - dx * s, s * y + ch / 2 - self.H * s / 2 - dy * s))
        mx = maps[0][0] * (1 - w) + maps[1][0] * w
        my = np.repeat(maps[0][1] * (1 - w) + maps[1][1] * w, self.W, axis=1)
        return cv2.remap(canvas, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def frames(self, n: int, fps: float):
        """Drawn a few at a time (OpenCV and numpy work outside Python's lock), handed over in order."""
        ahead: deque = deque()
        with ThreadPoolExecutor(WORKERS, thread_name_prefix="sve-montage") as pool:
            try:
                for k in range(n):
                    ahead.append(pool.submit(self.frame, k, fps))
                    if len(ahead) >= WORKERS * 2:
                        yield np.ascontiguousarray(ahead.popleft().result()).tobytes()
                while ahead:
                    yield np.ascontiguousarray(ahead.popleft().result()).tobytes()
            finally:
                for f in ahead:
                    f.cancel()


def _without_subject(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """The background with the subject's place filled from around it (inpainted small: it stays behind the subject)."""
    import cv2

    h, w = rgb.shape[:2]
    s = 360 / max(h, w)
    small = cv2.resize(rgb, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    hole = cv2.dilate((cv2.resize(mask, (small.shape[1], small.shape[0])) > 0.05).astype(np.uint8), np.ones((5, 5), np.uint8))
    filled = cv2.resize(cv2.GaussianBlur(cv2.inpaint(small, hole, 5, cv2.INPAINT_TELEA), (0, 0), 1.2), (w, h), interpolation=cv2.INTER_CUBIC)
    a = cv2.GaussianBlur(cv2.dilate((mask > 0.05).astype(np.float32), np.ones((7, 7), np.uint8)), (0, 0), 2.5)[..., None]
    return (rgb * (1 - a) + filled * a).astype(np.uint8)
