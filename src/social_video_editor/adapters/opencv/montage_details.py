"""The small things of a flat montage: letters that move like what they say, glints, stars, dust in the light, the
corners of a viewfinder, the tape and the handwriting of a print. Everything is added light or paper: the photos keep
their colors. Deterministic: the same frame is always the same."""
from __future__ import annotations

import math

import numpy as np

from ...domain.montage import NEON, letter_pose

DUST = {"day": ((255, 250, 232),), "sunset": ((255, 200, 120), (255, 226, 170)), "neon": NEON}
TAPE = {"day": (255, 214, 130), "sunset": (255, 176, 130), "neon": (214, 190, 255)}
PEN = (38, 46, 74)


def moved_letters(mask: np.ndarray, cuts: list[int], box: tuple[int, int], motion: str, age: float, phase: float) -> np.ndarray:
    """The word with every letter where its motion has it. cuts: the columns between letters; box: its first and last row."""
    import cv2

    H, W = mask.shape
    top, bottom = box
    tall = bottom - top
    out = np.zeros_like(mask)
    pad = int(tall * 0.12)
    for j, (x0, x1) in enumerate(zip(cuts, cuts[1:])):
        dy, angle, stretch, level = letter_pose(motion, j, age, phase)
        if level <= 0 or x1 <= x0:
            continue
        part = mask[max(top, 0):bottom, x0:x1]
        gx0, gx1 = max(x0 - pad, 0), min(x1 + pad, W)
        M = cv2.getRotationMatrix2D(((x1 - x0) / 2, part.shape[0] / 2), angle, 1.0)
        M[1] *= stretch
        M[1, 2] += part.shape[0] / 2 * (1 - stretch) + max(top, 0) + dy * tall
        M[0, 2] += x0 - gx0
        out[:, gx0:gx1] = np.maximum(out[:, gx0:gx1], cv2.warpAffine(part, M, (gx1 - gx0, H)) * level)
    return out


def sweep(shape: tuple[int, int], x: float, width: float, slant: float = 0.35) -> np.ndarray:
    """A slanted band of light 0–1 whose middle is at column x (at mid height)."""
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    return np.exp(-(((xx + slant * (yy - shape[0] / 2) - x) / max(width, 1e-6)) ** 2)).astype(np.float32)


def add_light(frame: np.ndarray, sprite: np.ndarray, x: float, y: float, color, level: float) -> None:
    """Adds sprite × color × level to the frame, centered at (x, y), in place."""
    h, w = sprite.shape
    x0, y0 = int(round(x - w / 2)), int(round(y - h / 2))
    a, b = max(x0, 0), max(y0, 0)
    c, d = min(x0 + w, frame.shape[1]), min(y0 + h, frame.shape[0])
    if c <= a or d <= b or level <= 0.01:
        return
    light = sprite[b - y0:d - y0, a - x0:c - x0, None] * (np.float32(color) * level)
    frame[b:d, a:c] = np.minimum(frame[b:d, a:c] + light, 255).astype(np.uint8)


class Lights:
    """Dust, stars and glints, drawn from a few sprites made once."""

    def __init__(self, W: int, H: int, look: str, seed: int = 11):
        self.W, self.H, self.look = W, H, look
        rng = np.random.default_rng(seed)
        self.dust = [{"x": rng.random(), "y": rng.random(), "r": 2.0 + 5.0 * rng.random() ** 2, "v": 0.02 + 0.05 * rng.random(),
                      "sway": rng.random() * 6.28, "c": int(rng.integers(0, 9)), "a": 0.25 + 0.5 * rng.random()} for _ in range(26)]
        self.near = [{"x": (0.02 + 0.11 * rng.random()) if k % 2 else (0.87 + 0.11 * rng.random()), "y": rng.random(),
                      "r": 11 + 13 * rng.random(), "v": 0.07 + 0.06 * rng.random(), "sway": rng.random() * 6.28,
                      "c": int(rng.integers(0, 9)), "a": 0.10 + 0.12 * rng.random()} for k in range(7)]
        self.stars = [(rng.random(), 0.02 + 0.40 * rng.random() ** 1.3, 0.35 + 0.65 * rng.random(), rng.random() * 6.28) for _ in range(30)]
        self._soft: dict[int, np.ndarray] = {r: self._ball(r) for r in {self._px(p["r"]) for p in self.dust + self.near}}
        self.glint = self._glint(int(0.21 * W) | 1)
        self.star = self._glint(int(0.040 * W) | 1)

    def _px(self, r: float) -> int:
        return max(int(round(r * self.W / 1080)), 1)

    @staticmethod
    def _ball(r: int) -> np.ndarray:
        y, x = np.ogrid[-2.5 * r:2.5 * r + 1, -2.5 * r:2.5 * r + 1]
        return np.exp(-((x * x + y * y) / (1.1 * r * r))).astype(np.float32)

    @staticmethod
    def _glint(size: int) -> np.ndarray:
        """A four-pointed star with a soft heart."""
        a = np.linspace(-1, 1, size, dtype=np.float32)
        x, y = np.meshgrid(a, a)
        fade = np.clip(1 - np.sqrt(x * x + y * y), 0, 1)
        rays = np.exp(-np.abs(y) / 0.016) * (1 - np.abs(x)) ** 1.5 + np.exp(-np.abs(x) / 0.016) * (1 - np.abs(y)) ** 1.5
        return np.clip(rays * fade + 1.1 * np.exp(-(x * x + y * y) / 0.008), 0, 1).astype(np.float32)

    def float_dust(self, frame: np.ndarray, t: float, pulse: float, near: bool = False) -> None:
        """Specks going up through the light; `near`: a few large ones, soft, only at the sides, in front of everything."""
        colors = DUST.get(self.look, DUST["day"])
        for p in self.near if near else self.dust:
            y = (p["y"] - p["v"] * t) % 1.0
            x = p["x"] + 0.012 * math.sin(1.7 * t + p["sway"])
            level = p["a"] * (0.65 + 0.35 * math.sin(3.1 * t + p["sway"])) * (1 + 0.5 * pulse) * min(y / 0.08, (1 - y) / 0.08, 1.0)
            add_light(frame, self._soft[self._px(p["r"])], x * self.W, y * self.H, colors[p["c"] % len(colors)], level)

    def night(self, frame: np.ndarray, t: float, level: float) -> None:
        """A sky of stars that twinkle, each at its own pace."""
        for x, y, size, phase in self.stars:
            add_light(frame, self.star, x * self.W, y * self.H, (255, 250, 235), level * size * (0.55 + 0.45 * math.sin(7 * t + phase)))

    def glints(self, frame: np.ndarray, cuts: list[int], box: tuple[int, int], age: float, level: float) -> None:
        """Sparkles on the corners of the letters, one after another."""
        n = len(cuts) - 1
        for k in range(min(n, 5)):
            j = (k * 2 + 1) % n
            x = cuts[j] + (cuts[j + 1] - cuts[j]) * (0.16 if k % 2 else 0.84)
            y = box[0] + (box[1] - box[0]) * (0.05 if k % 3 else 0.93)
            since = (age - 0.05 - 0.13 * k) % 0.80
            add_light(frame, self.glint, x, y, (255, 255, 250), level * math.sin(math.pi * min(since / 0.34, 1.0)) if age > 0.13 * k else 0)


def viewfinder(frame: np.ndarray, rect: tuple[float, float, float, float], level: float, locked: float) -> None:
    """The four corners of a camera's frame (x0, y0, x1, y1 in pixels), white, golden once it is in focus; in place."""
    import cv2

    if level <= 0.02:
        return
    W = frame.shape[1]
    x0, y0, x1, y1 = (int(round(v)) for v in rect)
    arm, thick = int(0.075 * W), max(int(round(0.0055 * W)), 1)
    light = np.zeros(frame.shape[:2], np.uint8)
    for x, y, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        cv2.line(light, (x, y), (x + sx * arm, y), 255, thick, cv2.LINE_AA)
        cv2.line(light, (x, y), (x, y + sy * arm), 255, thick, cv2.LINE_AA)
    a = light.astype(np.float32)[..., None] / 255 * level
    color = np.float32((255, 255, 255)) * (1 - locked) + np.float32((255, 208, 64)) * locked
    frame[:] = (frame * (1 - a) + color * a).astype(np.uint8)


def put_tape(paper: np.ndarray, alpha: np.ndarray, corner: tuple[float, float], angle: float, W: int, color) -> tuple[np.ndarray, np.ndarray]:
    """A piece of see-through paper tape over a corner of a print: (paper, alpha)."""
    import cv2

    long, short = 0.150 * W, 0.046 * W
    u = np.float32([math.cos(math.radians(angle)), math.sin(math.radians(angle))])
    v = np.float32([-u[1], u[0]])
    teeth = 7
    side = [(0.5 + (0.012 if k % 2 else -0.012), -0.5 + k / teeth) for k in range(teeth + 1)]             # torn ends
    points = [np.float32(corner) + u * long * a + v * short * b for a, b in side + [(-a, -b) for a, b in side]]
    shape = np.zeros(alpha.shape, np.uint8)
    cv2.fillPoly(shape, [np.int32(np.round(np.stack(points) * 16))], 255, cv2.LINE_AA, 4)
    a = shape.astype(np.float32) / 255
    under = cv2.GaussianBlur(a, (0, 0), 0.004 * W + 0.01) * alpha
    out = paper.astype(np.float32) * (1 - 0.16 * under[..., None])
    solid = a * np.where(alpha > 0.5, 0.74, 1.0)
    out = out * (1 - solid[..., None]) + np.float32(color) * solid[..., None]
    return out.astype(np.uint8), np.maximum(alpha, a * 0.88)


def handwriting(text: str, font: tuple[str, int], size: int) -> np.ndarray:
    """A line written by hand, slightly uphill: float32 mask."""
    from PIL import Image, ImageDraw, ImageFont

    f = ImageFont.truetype(font[0], size, index=font[1])
    x0, y0, x1, y1 = f.getbbox(text)
    im = Image.new("L", (x1 - x0 + 8, y1 - y0 + 8), 0)
    ImageDraw.Draw(im).text((4 - x0, 4 - y0), text, font=f, fill=255)
    return np.asarray(im.rotate(1.2, Image.BICUBIC, expand=True), np.float32) / 255
