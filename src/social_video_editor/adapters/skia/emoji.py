"""Emoji as small pictures: the font of a graphic does not have them, and the ones in color have no outline.

Each one is drawn once with the color font of the system (system/fonts.emoji_font), square and one em wide whatever the
font says of its size, and scaled from then on.
"""
from __future__ import annotations

import math

import numpy as np

from ...domain.text_units import scalars
from ..system import fonts as system_fonts

SIDE = 160                # pixels of a picture: the largest ones Apple's font has
KEPT = 128                # pictures kept (100 KB each)
RISE = 0.86               # of its side, how much is over the baseline: its middle is the one of a capital letter
WIDE = 1.08               # its place in a line, in letter sizes
COLOR_SPREAD = 24         # difference between channels from which a drawing is in color
AROUND = 16               # copies that make its contour
CONTOURS = 64             # contours kept, each one of a size and a width


class Emoji:
    def __init__(self, skia):
        self.sk = skia
        self._face, self._pictures = False, {}
        self._shaper = None
        self._contours: dict = {}

    @property
    def face(self):
        """The color font; None when there is none, or when it is not drawn in color here."""
        if self._face is False:
            path = system_fonts.emoji_font()
            self._face = self.sk.Typeface.MakeFromFile(str(path)) if path else None
            if self._face is not None:
                pixels = self._drawn("\U0001F600")
                seen = pixels[pixels[..., 3] > 128][:, :3].astype(int) if pixels is not None else np.zeros((0, 3), int)
                if not len(seen) or (seen.max(axis=1) - seen.min(axis=1)).max() < COLOR_SPREAD:
                    self._face = None
        return self._face

    def picture(self, unit: str):
        """The picture of an emoji (its simplest form when the font does not have the whole of it); None: there is none."""
        if unit in self._pictures:
            self._pictures[unit] = self._pictures.pop(unit)
        else:
            pixels = self._drawn(unit) if self.face is not None else None
            while len(self._pictures) >= KEPT:
                self._pictures.pop(next(iter(self._pictures)))
            self._pictures[unit] = None if pixels is None else self.sk.Image.fromarray(
                pixels, colorType=self.sk.kRGBA_8888_ColorType, alphaType=self.sk.kPremul_AlphaType)
        return self._pictures[unit]

    def _drawn(self, unit: str) -> np.ndarray | None:
        sk, parts = self.sk, scalars(unit)
        if len(parts) == 1 and "\U0001F1E6" <= parts[0] <= "\U0001F1FF":       # half a flag is a box with a letter in it
            return None
        if not parts or any(not self._face.unicharToGlyph(ord(c)) for c in parts):
            return None
        advance = sk.Font(self._face, SIDE).measureText(parts[0])
        if advance <= 0:
            return None
        size, base = SIDE * SIDE / advance, 2 * SIDE
        pixels = np.zeros((3 * SIDE, SIDE, 4), np.uint8)
        surface = sk.Surface(pixels, sk.kRGBA_8888_ColorType, sk.kPremul_AlphaType)
        if len(parts) == 1 and "\u20e3" not in unit:
            surface.getCanvas().drawString(parts[0], 0, base, sk.Font(self._face, size), sk.Paint(AntiAlias=True))
        else:
            line = self._shaped(unit, size)
            if line is None:                                  # (half a flag says nothing; the first of a family is still a person)
                return None if "\U0001F1E6" <= parts[0] <= "\U0001F1FF" or len(parts) == 1 else self._drawn(parts[0])
            line.paint(surface.getCanvas(), 0, base - line.AlphabeticBaseline)
        surface.flushAndSubmit()
        rows = np.flatnonzero((pixels[..., 3] > 16).any(axis=1))
        if not len(rows):
            return None
        top = min(max(round((rows[0] + rows[-1] + 1 - SIDE) / 2), 0), 2 * SIDE)
        return pixels[top:top + SIDE].copy()

    def _shaped(self, unit: str, size: float):
        """An emoji of several characters as one drawing; None when skia or the font cannot join them."""
        try:
            text = self.sk.textlayout
            if self._shaper is None:
                provider = text.TypefaceFontProvider()
                provider.registerTypeface(self._face, "emoji")
                fonts = text.FontCollection()
                fonts.setDefaultFontManager(provider)
                self._shaper = fonts, self.sk.Unicodes.ICU.Make()
            fonts, unicode = self._shaper
            if unicode is None:
                return None
            style = text.TextStyle()
            style.setFontFamilies(["emoji"])
            style.setFontSize(size)
            builder = text.ParagraphBuilder(text.ParagraphStyle(), fonts, unicode)
            builder.pushStyle(style)
            builder.addText(unit)
            line = builder.Build()
            line.layout(20 * size)
        except (AttributeError, TypeError, RuntimeError):     # (older bindings)
            return None
        return line if 0 < line.LongestLine < 1.5 * SIDE else None

    # ── on a canvas ──────────────────────────────────────────────────────────
    def paint(self, cv, unit: str, x: float, base: float, size: float, alpha: float) -> None:
        """In color, `size` pixels wide, on the baseline `base`."""
        paint = self.sk.Paint(AntiAlias=True)
        paint.setAlphaf(max(0.0, min(alpha, 1.0)))
        self._lay(cv, unit, x, base, size, paint)

    def shape(self, cv, unit: str, x: float, base: float, size: float, color: int, width: float = 0.0) -> None:
        """Its silhouette in one color; with a `width`, the contour a line that wide would leave around it."""
        sk, solid, level = self.sk, color | 0xFF000000, (color >> 24) / 255
        flat = sk.Paint(AntiAlias=True, ColorFilter=sk.ColorFilters.Blend(solid, sk.BlendMode.kSrcIn))
        flat.setAlphaf(level)
        if width <= 0:
            self._lay(cv, unit, x, base, size, flat)
            return
        if self.picture(unit) is None or size <= 0:
            return
        whole, k = max(round(size), 1), size / max(round(size), 1)       # (letters that grow use the one of the nearest pixel)
        picture, edge = self._contour(unit, whole, max(round(width / k * 2) / 2, 0.5))
        cv.drawImageRect(picture, sk.Rect.MakeXYWH(x - edge * k, base - (RISE * whole + edge) * k, picture.width() * k, picture.height() * k),
                         sk.SamplingOptions(sk.FilterMode.kLinear), flat)

    def _contour(self, unit: str, size: int, width: float):
        """(the contour of an emoji in white, how much room it leaves around it): drawn once, as it is many copies."""
        key = unit, size, width
        if key in self._contours:
            self._contours[key] = self._contours.pop(key)
            return self._contours[key]
        sk, r = self.sk, width / 2
        edge = math.ceil(r) + 2
        side = size + 2 * edge
        surface = sk.Surface.MakeRasterN32Premul(side, side)
        cv, base = surface.getCanvas(), edge + RISE * size
        white = sk.Paint(AntiAlias=True, ColorFilter=sk.ColorFilters.Blend(0xFFFFFFFF, sk.BlendMode.kSrcIn))
        for k in range(AROUND):
            a = 2 * math.pi * k / AROUND
            self._lay(cv, unit, edge + r * math.cos(a), base + r * math.sin(a), size, white)
        out, inset = sk.Paint(AntiAlias=True, BlendMode=sk.BlendMode.kDstOut), min(r, 0.03 * size)
        self._lay(cv, unit, edge + inset, base - inset * (2 * RISE - 1), size - 2 * inset, out)
        while len(self._contours) >= CONTOURS:
            self._contours.pop(next(iter(self._contours)))
        self._contours[key] = surface.makeImageSnapshot(), edge
        return self._contours[key]

    def _lay(self, cv, unit: str, x: float, base: float, size: float, paint) -> None:
        sk, picture = self.sk, self.picture(unit)
        if picture is not None and size > 0:
            cv.drawImageRect(picture, sk.Rect.MakeXYWH(x, base - RISE * size, size, size),
                             sk.SamplingOptions(sk.FilterMode.kLinear, sk.MipmapMode.kLinear), paint)
