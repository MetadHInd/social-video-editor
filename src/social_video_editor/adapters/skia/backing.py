"""Real footage behind a graphic, frame by frame (the rules are in domain/graphics/backing.py).

The picture behind the things is made of two parts. What does not change (the floor of the scene, the shade behind the words,
the dark of the edges) is worked out once, at full size. The footage changes with every frame: FFmpeg cuts it to the shape of
the frame at a part of its size (it is seen a little out of focus anyway), it is toned, dimmed, lit and moved by the
camera there, and then it is enlarged. So a frame costs one small picture, one enlargement and one sum.

Before the first frame a few moments of the footage are looked at, spread over the time it is on screen: they say how to tone it,
where its subject is (what the crop keeps) and how much shade the words need to be read over it.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np

from ...domain.footage import detail_profile, framing, subject_span
from ...domain.graphics import backing
from ...domain.graphics.backing import Footage, Moment, Shares, timing
from ...domain.graphics.camera import IDENTITY
from ...domain.graphics.scene import Scene
from ...domain.models import PlanError
from ..ffmpeg.filters import sdr_chain
from ..ffmpeg.runner import call
from ..system.tools import FFMPEG
from .clips import Clip

SMALL = 324                # pixels of the short side of the pictures the footage is worked on in
GLANCE = 180               # …and of the ones that are measured
EVERY = 0.27               # seconds of the clip between the moments looked at before the first frame: a shot this long is not missed
LOOKS = 5, 400             # …at least, and at most
SEEN = 320                 # longer side of those looks
STAYS = 0.5                # how lit the entrance light is while the words are read


class Looks:
    """What is known of a file before it is drawn: a few whole frames of the piece that is used. Kept by the renderer, so
    several stills of one graphic look only once."""

    def __init__(self):
        self._kept: dict = {}

    def of(self, footage: Footage, dur: float) -> tuple[list[np.ndarray], float]:
        """(small RGB frames, seconds it lasts: 0 for a photo)."""
        path = Path(footage.file).expanduser()
        if not path.is_file():
            raise PlanError(f"backdrop: file not found: {footage.file}")
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, round(footage.start, 3), round(dur, 3))
        if key not in self._kept:
            while len(self._kept) >= 8:
                self._kept.pop(next(iter(self._kept)))
            self._kept[key] = self._moving(path, footage, dur) if footage.moving else ([photo(path, SEEN)], 0.0)
        return self._kept[key]

    def _moving(self, path: Path, footage: Footage, dur: float) -> tuple[list[np.ndarray], float]:
        clip = Clip(None, str(path))
        if not clip.ok:
            raise PlanError(f"backdrop: not a readable video: {footage.file}")
        plan = timing(clip.length, footage.start, dur)
        span = min(dur * plan.speed, clip.length - plan.start)
        k = min(SEEN / max(clip.size), 1.0)
        w, h = max(round(clip.size[0] * k / 2) * 2, 2), max(round(clip.size[1] * k / 2) * 2, 2)
        looks = min(max(math.ceil(span / EVERY) + 1, LOOKS[0]), LOOKS[1])
        chain = f"fps={(looks - 1) / max(span, 0.05):.4f}:round=near,scale={w}:{h}:flags=area,{sdr_chain(clip.info)},format=rgb24"
        piece = ["-ss", f"{plan.start:.4f}", "-t", f"{max(span, 0.05) * (1 + 0.6 / looks):.4f}"]
        frames: list[np.ndarray] = []
        for before, after in ((piece, []), ([], piece)):        # (a file that cannot be jumped into is read from its beginning)
            r = call([FFMPEG, "-nostdin", "-v", "error", "-skip_frame", "noref", *before, "-i", str(path), *after, "-map", "0:v:0",
                      "-an", "-sn", "-vf", chain, "-frames:v", str(looks + 1), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            n = len(r.stdout or b"") // (w * h * 3)
            frames = list(np.frombuffer(r.stdout[:n * w * h * 3], np.uint8).reshape(n, h, w, 3)) if n else []
            if frames:
                break
        if not frames:                                          # one frame
            one = Clip(None, str(path), cover=(w, h, 0.5, 0.5))
            got = one.pixels(0)
            one.close()
            if got is None:
                raise PlanError(f"backdrop: not a readable video: {footage.file}")
            frames = [got]
        return frames, clip.length if len(clip.times) > 1 else 0.0


    def problem(self, file: str) -> str | None:
        """Why a file cannot go behind a graphic (its first picture is read), or None."""
        path = Path(file).expanduser()
        if not path.is_file():
            return f"file not found: {file} (a name is relative to the project folder)"
        try:
            if not backing.is_moving(file):
                photo(path, 64)
                return None
            clip = Clip(None, str(path), cover=(64, 36, 0.5, 0.5))
            seen = clip.ok and clip.pixels(0) is not None
            clip.close()
            return None if seen else f"not a readable video: {file}"
        except PlanError as e:
            return str(e).removeprefix("backdrop: ")


def _huge(path) -> PlanError:
    from PIL import Image

    return PlanError(f"backdrop: {path} is too large a photo (over {2 * (Image.MAX_IMAGE_PIXELS or 0) // 10 ** 6} million pixels): use a smaller copy of it")


def photo(path: Path, side: int) -> np.ndarray:
    """A photo as RGB, the way up it was taken, at most about `side` pixels on its longer side."""
    from PIL import Image

    from ..ffmpeg.photo_encoder import load_photo
    from ..ffmpeg.probe import _heif_support

    _heif_support()                                             # (a phone's photos, when that extra is installed)
    try:
        img = load_photo(path, side).convert("RGB")
    except Image.DecompressionBombError:
        raise _huge(path) from None
    except (OSError, ValueError, SyntaxError) as e:             # (SyntaxError: a broken PNG)
        raise PlanError(f"backdrop: not a readable photo: {path} ({e})") from None
    k = side / max(img.size)
    if k < 1:
        img = img.resize((max(round(img.width * k), 1), max(round(img.height * k), 1)))
    return np.asarray(img, np.uint8)


def photo_size(file: str) -> tuple[int, int] | None:
    """(width, height) of a photo as it is stored; None when it cannot be read."""
    from PIL import Image

    from ..ffmpeg.probe import _heif_support

    _heif_support()
    try:
        with Image.open(Path(file).expanduser()) as img:
            return img.size
    except Image.DecompressionBombError:
        raise _huge(file) from None
    except (OSError, ValueError, SyntaxError):
        return None


def focus_of(frames: list[np.ndarray], W: int, H: int, asked: tuple[float | None, float | None]) -> tuple[float, float]:
    """The part of the footage the crop keeps in the middle (shares): what was asked for, else where its subject is, as for a clip
    of `sve broll`."""
    h, w = frames[0].shape[:2]
    wide = w * H > h * W
    found = 0.5
    if asked[0 if wide else 1] is None:
        some = frames[::max(len(frames) // 3, 1)][:3]
        profiles = [detail_profile(f, 1 if wide else 0) for f in some]
        shape = framing(w, h, W, H, subject_span(profiles))
        found = shape["focus"] if shape["mode"] in ("crop", "fit") else 0.5
    return (asked[0] if asked[0] is not None else found if wide else 0.5), (asked[1] if asked[1] is not None else 0.5 if wide else found)


def cover(cv2, frame: np.ndarray, w: int, h: int, focus: tuple[float, float]) -> np.ndarray:
    """The frame filling w × h, cut around the focus."""
    fh, fw = frame.shape[:2]
    k = max(w / fw, h / fh)
    cw, ch = min(w / k, fw), min(h / k, fh)
    x, y = (fw - cw) * focus[0], (fh - ch) * focus[1]
    x0, y0, x1, y1 = round(x), round(y), max(round(x + cw), round(x) + 1), max(round(y + ch), round(y) + 1)
    return cv2.resize(frame[y0:y1, x0:x1], (w, h), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)


class Backing:
    """The footage behind one scene, ready to be drawn at any instant.

    pad: pixels drawn around the frame (as the place it goes with); lights: [(light, pixels, where)] of the compositor, on the
    same padded frame; sign: -1 on a light stage, whose lights take away."""

    def __init__(self, cv2, scene: Scene, looks: Looks, pad: int, place: np.ndarray, lights: list, entrance, sign: float, dur: float):
        self.cv2, self.scene, self.pad = cv2, scene, pad
        self.footage: Footage = scene.footage
        self.look = self.footage.look
        st = scene.st
        W, H = st.W, st.H
        self.full = (W + 2 * pad, H + 2 * pad)
        k = min(SMALL / min(W, H), 1.0)
        self.w, self.h = max(round(self.full[0] * k), 8), max(round(self.full[1] * k), 8)
        self.k = (self.w / self.full[0], self.h / self.full[1])
        self._view = max(round(W * k), 8), max(round(H * k), 8)                # the frame without the margin, at that size
        self._out = self._view[0] / W, self._view[1] / H
        self.dur = max(dur, 0.1)
        frames, length = looks.of(self.footage, self.dur)
        self.focus = focus_of(frames, self.full[0], self.full[1], self.footage.focus)
        grow = 1 + self.look.zoom
        self.big = (math.ceil(self.w * grow), math.ceil(self.h * grow))        # the footage as it is read: enough for its closest view
        self.timing = timing(length, self.footage.start, self.dur) if length > 0 else None
        self._clips: list[Clip] = []
        self._photo = None if length > 0 else self._still(frames)
        # tone and shares, from what was looked at
        glance = GLANCE / min(W, H)
        gw, gh = max(round(self.full[0] * glance), 8), max(round(self.full[1] * glance), 8)
        samples = [self._grown(cover(cv2, f, gw, gh, self.focus), k / max(len(frames) - 1, 1)) for k, f in enumerate(frames)]
        if self.timing is not None and self.timing.lap < self.dur:             # it goes round: its later passes are seen larger
            samples += [self._grown(cover(cv2, f, gw, gh, self.focus), 1.0) for f in frames]
        self.matrix = backing.matrix(np.stack(samples), st.theme, self.look)
        self.tone = backing.tones(st.theme)
        box = (-pad, -pad, W + pad, H + pad)
        horizon, words, focus = scene.horizon_line(), backing.words_on(scene), scene.focus()
        self.steady = sign < 0                                  # a light stage: its lights do not breathe over footage
        glows = [self._shrunk(p, spot, gw, gh) * sign for _, p, spot in lights]
        glow = sum(glows) if glows else np.zeros((gh, gw, 3), np.float32)
        small = cv2.resize(place, (gw, gh), interpolation=cv2.INTER_AREA).astype(np.float32)
        shine = self._entrance(entrance, gw, gh) * sign
        measure = Shares((gw, gh), box, W, H, self.look, horizon, words, focus, scene.through)
        toned = [self._tone(s) for s in samples]
        toned += [np.max(toned, axis=0), np.min(toned, axis=0)]                # …and what crosses a word between two of those moments
        lit = np.clip(small + glow, 0, 255)
        self.readings = measure.settle(toned, lit, np.clip(lit + shine, 0, 255), self.tone, glow + shine)
        shares = Shares((self.w, self.h), box, W, H, self.look, horizon, words, focus, scene.through)
        shares.levels = list(measure.levels)
        shares._share()
        self._amount = np.repeat(shares.footage[..., None], 3, axis=2)
        self._lights = [(light, self._shrunk(p, spot, self.w, self.h) * sign * (1 - shares.place[..., None])) for light, p, spot in lights]
        self._place_share = self._enlarged(shares.place)
        rest = (backing.rgb(self.tone.shade) * shares.shade[..., None] + backing.rgb(self.tone.edge) * shares.edge[..., None])
        self._rest = self._enlarged(rest)
        rough = np.random.default_rng(11).random((self.full[1], self.full[0], 1), np.float32)     # no bands in the shades
        self._rest += rough - 0.5
        self._part: tuple = (None, None)
        self._lit_fixed = [(light, p, spot) for light, p, spot in lights]
        self._sign = sign
        sigma = self.look.blur * st.u * self.k[0]
        self._sigma = math.sqrt(max(sigma ** 2 - 0.35 ** 2, 0.0))              # (enlarging it blurs it a little already)
        self._glow: tuple = (None, None)

    # ── before the first frame ───────────────────────────────────────────────
    def _grown(self, picture: np.ndarray, p: float) -> np.ndarray:
        """A look as it is seen that far into the graphic (0-1): the footage grows while it is on screen."""
        h, w = picture.shape[:2]
        z = 1 + self.look.zoom * p
        m = np.array([[z, 0, (w - 1) / 2 * (1 - z)], [0, z, (h - 1) / 2 * (1 - z)]], np.float64)
        return self.cv2.warpAffine(picture, m, (w, h), flags=self.cv2.INTER_LINEAR, borderMode=self.cv2.BORDER_REPLICATE) if z > 1.001 else picture

    def _shrunk(self, pixels: np.ndarray, spot, w: int, h: int) -> np.ndarray:
        whole = np.zeros((self.full[1], self.full[0], 3), np.uint8)
        whole[spot] = pixels
        return self.cv2.resize(whole, (w, h), interpolation=self.cv2.INTER_AREA).astype(np.float32)

    def _entrance(self, entrance, w: int, h: int) -> np.ndarray:
        if entrance is None:
            return np.zeros((h, w, 3), np.float32)
        pixels, (rows, cols) = entrance
        return self._shrunk(pixels, (slice(rows.start + self.pad, rows.stop + self.pad), slice(cols.start + self.pad, cols.stop + self.pad)), w, h) * STAYS

    def _enlarged(self, x: np.ndarray) -> np.ndarray:
        out = self.cv2.resize(x.astype(np.float32), self.full, interpolation=self.cv2.INTER_LINEAR)
        return out if out.ndim == 3 else out[..., None]

    def _still(self, frames) -> np.ndarray:
        if self.footage.moving:                                 # a video of one frame
            return cover(self.cv2, frames[0], *self.big, self.focus)
        side = max(self.big) * 3                                # (a crop of a long photo needs more than the frame)
        return cover(self.cv2, photo(Path(self.footage.file).expanduser(), side), *self.big, self.focus)

    def _tone(self, frame: np.ndarray) -> np.ndarray:
        """In the colors of the theme (RGB 0-255)."""
        return self.cv2.transform(frame, self.matrix)

    # ── every frame ──────────────────────────────────────────────────────────
    def _clip(self, lap: int) -> Clip:
        """Two passes that dissolve into each other are read by two decoders."""
        while len(self._clips) <= lap % 2:
            self._clips.append(Clip(None, self.footage.file, cover=(*self.big, *self.focus)))
        return self._clips[lap % 2]

    def _frame(self, lap: int, at: float) -> np.ndarray:
        """The footage at second `at`; played slower than it was filmed, two frames melt so that it does not step."""
        clip = self._clip(lap)
        k = clip.number(at)
        a = clip.pixels(k)
        if a is None:
            raise PlanError(f"backdrop: no picture can be read from {self.footage.file} at {at:.1f} s")
        if self.timing.speed >= 0.98 or k + 1 >= len(clip.times):
            return a
        p = (at - clip.times[k]) / max(clip.times[k + 1] - clip.times[k], 1e-6)
        if p < 0.04:
            return a
        b = clip.pixels(k + 1)
        return self.cv2.addWeighted(a, 1 - p, b, p, 0) if p < 0.96 else b

    def raw(self, t: float) -> np.ndarray:
        """The footage at second `t` of the graphic, cut to the shape of the frame, a little larger than it is worked on."""
        if self._photo is not None:
            return self._photo
        m: Moment = self.timing.moment(t)
        now = self._frame(m.lap, m.at)
        if m.before is None:
            return now
        return self.cv2.addWeighted(self._frame(m.lap - 1, m.before), 1 - m.mix, now, m.mix, 0)

    def _seen(self, t: float) -> np.ndarray:
        """The same, at the zoom of that instant."""
        p = min(max(t / self.dur, 0.0), 1.0)
        z = (1 + self.look.zoom * p) * self.w / self.big[0], (1 + self.look.zoom * p) * self.h / self.big[1]
        frame = self.raw(t)
        a, b = frame.shape[1] / 2, frame.shape[0] / 2
        m = np.array([[z[0], 0, self.w / 2 - z[0] * a + 0.5 * z[0] - 0.5], [0, z[1], self.h / 2 - z[1] * b + 0.5 * z[1] - 0.5]], np.float64)
        out = self.cv2.warpAffine(frame, m, (self.w, self.h), flags=self.cv2.INTER_LINEAR, borderMode=self.cv2.BORDER_REPLICATE)
        return self.cv2.GaussianBlur(out, (0, 0), self._sigma) if self._sigma > 0.3 else out

    def moving_part(self, t: float, camera: tuple[float, ...]) -> np.ndarray:
        """What changes with every frame, at full size: the footage as the camera sees it, with the lights of the stage."""
        cv2 = self.cv2
        out = cv2.multiply(self._tone(self._seen(t)), self._amount, dtype=cv2.CV_32F)
        if self._lights:
            step = 0 if self.steady else math.floor(t * 15 + 1e-6)
            if self._glow[0] != step:
                self._glow = (step, sum(p * light.level(step / 15) for light, p in self._lights))
            out = cv2.add(out, self._glow[1])
        if self._sign < 0:                                       # (lights that take away)
            np.maximum(out, 0, out=out)
        out = cv2.convertScaleAbs(out)
        (a, b), (c, d), p, m = self.k, self._out, self.pad, camera
        if p or m != IDENTITY:
            # its pixels → the frame with its margin → what the camera sees → the pixels of a small frame
            m = np.array([[m[0] * c / a, m[1] * c / b, (m[2] - p * (m[0] + m[1])) * c], [m[3] * d / a, m[4] * d / b, (m[5] - p * (m[3] + m[4])) * d]])
            m[:, 2] += (m[:, 0] + m[:, 1]) / 2 - 0.5              # (counted from the middle of a pixel)
            out = cv2.warpAffine(out, m, self._view, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return cv2.resize(out, (self.scene.st.W, self.scene.st.H), interpolation=cv2.INTER_LINEAR)

    def fixed_part(self, place: np.ndarray) -> np.ndarray:
        """What does not change while the place is the same: its floor under its lights, the shades and the edges."""
        if self._part[0] is not place:
            lit = place
            for light, pixels, spot in self._lit_fixed:
                lit = lit.copy() if lit is place else lit
                self.cv2.addWeighted(lit[spot], 1.0, pixels, self._sign * self._dim(light), 0.0, dst=lit[spot])
            out = lit.astype(np.float32) * self._place_share + self._rest
            self._part = (place, np.clip(np.rint(out), 0, 255).astype(np.uint8))
        return self._part[1]

    def _dim(self, light) -> float:
        """The lights breathe; on the floor, which does not, they stay as low as they get: what is written there is read as well
        as over the plain place at its dimmest."""
        return min(light.level(k * self.dur / 24) for k in range(25))

    @property
    def nbytes(self) -> int:
        return self._rest.nbytes + self._place_share.nbytes + self._amount.nbytes * 4 + self.full[0] * self.full[1] * 3

    def close(self) -> None:
        for clip in self._clips:
            clip.close()
