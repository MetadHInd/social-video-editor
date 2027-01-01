"""Draws graphics with Skia (optional extra `graphics`: pip install skia-python).

SkiaCanvas implements the canvas interface of domain/graphics/canvas.py; SkiaGraphicRenderer turns a
Scene into frames. skia is imported only when a graphic is actually drawn.

A scene says which frames look the same (Scene.frame_state): each distinct state is drawn once and
reused, so a graphic that has settled costs almost nothing per frame. A full-frame graphic with a camera,
lights or particles is put together from its layers (compositor.py); one without them, and any overlay,
is one flat picture per state.
"""
from __future__ import annotations

import importlib.util
import math
import unicodedata
from collections.abc import Iterator
from pathlib import Path as FilePath
from typing import NamedTuple
from weakref import WeakKeyDictionary

import numpy as np

from ...domain.graphics import kit
from ...domain.graphics.canvas import LIGHT_FALLOFF, PAGE_PIXELS, check_quad
from ...domain.graphics.paths import Path
from ...domain.graphics.scene import Scene, Stage
from ...domain.models import UserError
from ...domain.text_units import as_letters, columns, pieces
from ..files.atlas import PackagedAtlas
from ..revideo import films
from ..system import fonts as system_fonts
from ..system.fonts import find_font_file, split_face
from .backing import Looks, photo_size
from .clips import ClipStore
from .compositor import CACHE_MB, Compositor, PictureCache, resting
from .emoji import WIDE, Emoji

MISSING = "skia-python is not installed (pip install \"social-video-editor[graphics]\")"
GRAIN_PHASES = 4
HALFTONE_STEPS = 4        # resolutions of a halftone tile per doubling of the scale (within ±9 % of 1: the plain tile)
MAX_TILES = 256
NEAR = 0.05               # of the letter size: how far from its place an emoji is still painted in color
FALLBACK_FAMILIES = ("Inter", "Helvetica Neue", "Arial", "DejaVu Sans")
MONO_ROLE = "mono"
# monospace fonts tried after the theme's own "mono" (macOS, Linux, Windows): code never falls back to
# a proportional font, whose columns would not line up
MONO_FAMILIES = ("Menlo", "SF Mono", "Monaco", "DejaVuSansMono", "DejaVu Sans Mono", "consola", "Consolas",
                 "LiberationMono-Regular", "Liberation Mono", "NotoSansMono-Regular", "Noto Sans Mono", "cour",
                 "Courier New", "Courier")


def font_file_exact(name: str) -> FilePath | None:
    """A font file by path or file name (no extension), without falling back to another font."""
    return system_fonts.font_file_exact(split_face(name)[0])


def _rgba(color: str, alpha: float = 1.0) -> tuple[int, int, int, int]:
    h = color.lstrip("#")
    a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(round(255 * max(0.0, min(alpha * a, 1.0))))


def _text_of(file: str) -> str | None:
    """A text file as it is; None when it is not there or is not a text."""
    try:
        return FilePath(file).expanduser().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


class Run(NamedTuple):
    """A stretch of a line in one font, or one emoji."""
    text: str
    face: object = None            # None: the font of the line
    picture: bool = False
    fit: float = 1.0               # of the size of the line: a sign taken from another font fits its column of the code
    lacking: bool = False          # no font has it: a box of the font of the line, with the columns of the sign


class FontBook:
    """Theme font roles ("display", "number", "label", "mono") → typefaces. A role is a font file name
    or path, {"file": …, "wght": 900, "wdth": 72} for an instance of a variable font, or a list of
    those tried in order (the first one installed wins). A family name ("DejaVu Sans Mono") is
    found by the system's font manager too. "mono" (code) never falls back to a proportional font:
    after its own list come the usual monospace fonts of each system (MONO_FAMILIES).

    What the font of a line lacks is taken from the others: emoji from the one in color (emoji.py), any other sign from a
    font of the system that has it. In "mono" they take whole columns."""

    def __init__(self, skia, fonts: dict):
        self.skia, self.spec = skia, fonts or {}
        self._faces: dict = {}
        self._fonts: dict = {}
        self.emoji = Emoji(skia)
        self._lines: dict = {}                    # (text, role) → its runs; None: all of it in its own font
        self._others: dict = {}

    def _fallback(self):
        path, _ = find_font_file("")
        face = self.skia.Typeface.MakeFromFile(str(path)) if path else None
        if face is None:
            for family in FALLBACK_FAMILIES:
                face = self.skia.Typeface(family, self.skia.FontStyle.Bold())
                if face is not None:
                    break
        return face

    def candidates(self, role: str) -> list:
        """What a role asks for, in order (a list, or one entry), plus the monospace fonts for "mono"."""
        spec = self.spec.get(role)
        asked = list(spec) if isinstance(spec, (list, tuple)) else ([spec] if spec else [])
        return asked + (list(MONO_FAMILIES) if role == MONO_ROLE else [])

    def _open(self, entry):
        """A typeface for one entry (file name, path, family name or {"file", axes…}); None if missing."""
        axes = {k: v for k, v in entry.items() if k != "file"} if isinstance(entry, dict) else {}
        name = str((entry.get("file") if isinstance(entry, dict) else entry) or "").strip()
        if not name:
            return None
        direct = FilePath(name).expanduser()
        path = direct if direct.is_file() else font_file_exact(name)
        face = self.skia.Typeface.MakeFromFile(str(path)) if path else None
        if face is None and not direct.suffix:            # a family name the system knows ("Courier New")
            face = self.skia.FontMgr.RefDefault().matchFamilyStyle(name, self.skia.FontStyle.Normal())
        if face is not None and axes:
            face = self._instance(face, axes) or face
        return face

    def file(self, role: str) -> str | None:
        """The font file a role is written with (None: a font of the system, which has no file to give)."""
        for entry in self.candidates(role):
            name = str((entry.get("file") if isinstance(entry, dict) else entry) or "").strip()
            if name and self._open(entry) is not None:
                direct = FilePath(name).expanduser()
                path = direct if direct.is_file() else font_file_exact(name)
                return str(path) if path else None
        path, _ = find_font_file("")
        return str(path) if path else None

    def face(self, role: str):
        if role not in self._faces:
            face = None
            for entry in self.candidates(role):
                face = self._open(entry)
                if face is not None:
                    break
            self._faces[role] = face or self._fallback()
        return self._faces[role]

    def _instance(self, face, axes: dict):
        """An instance of a variable font (None when this build of skia cannot make it)."""
        sk = self.skia
        try:
            position = sk.FontArguments.VariationPosition
            coords = position.Coordinates([position.Coordinate(int.from_bytes(tag.encode("ascii"), "big"), float(value))
                                           for tag, value in axes.items()])
            args = sk.FontArguments()
            args.setVariationDesignPosition(position(coords))
            return face.makeClone(args)
        except Exception:                # noqa: BLE001  (older bindings: use static font files instead)
            return None

    def font(self, role: str, size: float, face=None):
        """The font of a role at a size; `face`: another typeface in its place."""
        key = (face.uniqueID() if face is not None else role, round(size * 4) / 4)
        if key not in self._fonts:
            f = self.skia.Font(face if face is not None else self.face(role), key[1])
            f.setSubpixel(True)
            f.setEdging(self.skia.Font.Edging.kAntiAlias)
            self._fonts[key] = f
        return self._fonts[key]

    def measure(self, text: str, role: str, size: float) -> float:
        laid = self.lay(text, role, size)
        return float(self.font(role, size).measureText(text)) if laid is None else laid[1]

    # ── what the font lacks ──────────────────────────────────────────────────
    def runs(self, text: str, role: str) -> list[Run] | None:
        """The line cut where the font changes; None when its own font has all of it."""
        key = (text, role)
        if key not in self._lines:
            if len(self._lines) > 4000:
                self._lines.clear()
            self._lines[key] = self._cut(text, role)
        return self._lines[key]

    def _cut(self, text: str, role: str) -> list[Run] | None:
        own = self.face(role)
        units = None if text.isascii() else pieces(text)
        if own is None or not text or not (units and any(p for _, p in units)) and 0 not in self.font(role, 100).textToGlyphs(text):
            return None
        out: list[Run] = []
        gone = False                                         # an emoji was left out: its space goes too
        for unit, picture in units or pieces(text):
            if picture and self.emoji.picture(unit) is not None:
                run = Run(unit, None, True)
            elif picture and as_letters(unit):
                run = Run(as_letters(unit))
            else:
                sign = unit.replace("\ufe0f", "")
                if picture and (len(sign) > 1 or not own.unicharToGlyph(ord(sign))):
                    gone = True
                    continue
                run = self._sign(sign, own)
            if gone and run.text == " " and (not out or out[-1].text.endswith(" ")):
                gone = False
                continue
            gone = False
            if out and not run.picture and not out[-1].picture and out[-1].face is run.face \
                    and (role != MONO_ROLE or run.face is None and not (run.lacking or out[-1].lacking)):
                out[-1] = Run(out[-1].text + run.text, run.face)
            else:
                out.append(run)
        if gone and out and not out[-1].picture:
            out[-1] = out[-1]._replace(text=out[-1].text.rstrip(" "))
        return None if out == [Run(text)] else out

    def _sign(self, sign: str, own) -> Run:
        """A character in its own font, or in the one the system would write it with (as an emoji if that one is in color)."""
        if own.unicharToGlyph(ord(sign[0])) or unicodedata.category(sign[0])[0] == "C":
            return Run(sign)
        key = (sign, own.uniqueID())
        if key not in self._others:
            face = None
            try:
                face = self.skia.FontMgr.RefDefault().matchFamilyStyleCharacter("", own.fontStyle(), ["en"], ord(sign[0]))     # (with no language skia crashes)
            except (AttributeError, TypeError, RuntimeError):    # (older bindings)
                pass
            name = face.getFamilyName().lower().replace(" ", "") if face is not None else ""
            if face is None or not face.unicharToGlyph(ord(sign[0])) or "lastresort" in name:      # (that one draws boxes)
                self._others[key] = Run(sign, lacking=True)
            elif "emoji" in name:
                self._others[key] = Run(sign, None, True) if self.emoji.picture(sign) is not None else Run(sign, lacking=True)
            else:
                self._others[key] = Run(sign, next((r.face for r in self._others.values() if r.face == face), face))
        return self._others[key]

    def lay(self, text: str, role: str, size: float) -> tuple[list[tuple[Run, float]], float] | None:
        """([(run, how far from the left end)], width) of a line with something its font lacks; None for any other."""
        runs = self.runs(text, role)
        if runs is None:
            return None
        size, out, x = round(size * 4) / 4, [], 0.0
        column = self.font(role, size).measureText("M") if role == MONO_ROLE else 0.0
        for run in runs:
            wide = WIDE * size if run.picture else self.font(role, size, run.face).measureText(run.text)
            room = max(columns(run.text), 1) * column if column and (run.picture or run.face is not None or run.lacking) else wide
            fit = min(1.0, room / wide) if wide else 1.0
            out.append((run._replace(fit=fit), x + (room - fit * (size if run.picture else wide)) / 2))
            x += room
        return out, x


class ImageStore:
    def __init__(self, skia):
        self.skia = skia
        self._images: dict = {}
        self._stickers: dict = {}                 # finished stickers (SkiaCanvas.sticker, in perspective)
        self.clips = ClipStore(skia)
        self.films = films.FilmStore(skia)

    def stop(self) -> None:
        """Nothing goes on being decoded or drawn for a picture nobody has asked for."""
        self.clips.close()
        self.films.close()

    def get(self, file: str):
        if films.is_film(file):
            return self.films.get(file)
        if "#t=" in file:                                # a moment of a video: never kept here
            return self.clips.get(file)
        if file not in self._images:
            p = FilePath(file).expanduser()
            self._images[file] = self._trimmed(self.skia.Image.open(str(p))) if p.is_file() else None
        return self._images[file]

    def _trimmed(self, img):
        """A cut-out without its transparent margins (so it is as large as its box allows)."""
        if img is None or img.isOpaque():
            return img
        alpha = img.toarray(colorType=self.skia.kRGBA_8888_ColorType)[:, :, 3] > 8
        rows, cols = np.flatnonzero(alpha.any(axis=1)), np.flatnonzero(alpha.any(axis=0))
        if not len(rows) or (len(rows) == img.height() and len(cols) == img.width()):
            return img
        box = self.skia.IRect.MakeLTRB(int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1)
        return img.makeSubset(box) or img

    def size(self, file: str) -> tuple[int, int] | None:
        img = self.get(file)
        return (img.width(), img.height()) if img is not None else None

    def gray(self, file: str, side: int = 1280) -> np.ndarray | None:
        """A small gray copy (rows × columns, 0-255; its long side `side` at most): to find where its words are."""
        img = self.get(file)
        if img is None:
            return None
        k = min(side / max(img.width(), img.height()), 1.0)
        w, h = max(round(img.width() * k), 1), max(round(img.height() * k), 1)
        out = np.zeros((h, w, 4), np.uint8)
        small = self.skia.Surface(out, self.skia.kRGBA_8888_ColorType, self.skia.kPremul_AlphaType)
        small.getCanvas().clear(self.skia.ColorWHITE)
        small.getCanvas().drawImageRect(img, self.skia.Rect.MakeWH(w, h), self.skia.SamplingOptions(self.skia.FilterMode.kLinear, self.skia.MipmapMode.kLinear))
        small.flushAndSubmit()
        return (out[..., :3] @ np.array([0.299, 0.587, 0.114])).astype(np.float32)


KEPT_COMMANDS = 400                       # a longer path is not kept once drawn
PAGE_LEVELS = 4                           # copies of a page (SkiaCanvas.page), each half as large as the one before
KEPT = 4                                  # whole-frame pictures a canvas keeps (SkiaCanvas.kept): about 8 MB each,
#                                           counted in what the graphic may keep in memory (SkiaCanvas.budget)


class SkiaCanvas:
    """margin: extra pixels around the frame that keep what is drawn beyond its edges; pixels: draw on this
    H×W×4 array (opaque RGBA) instead of a surface of its own."""

    def __init__(self, skia, W: int, H: int, fonts: FontBook, images: ImageStore, margin: int = 0,
                 pixels: np.ndarray | None = None):
        self.sk, self.W, self.H, self.fonts, self.images = skia, W, H, fonts, images
        self.margin = margin
        self.pixels = pixels if pixels is not None else np.zeros((H + 2 * margin, W + 2 * margin, 4), np.uint8)
        self.surface = skia.Surface(self.pixels, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
        self.cv = self.surface.getCanvas()
        self._paths: dict = {}
        self._text_paths: dict = {}
        self._tiles: dict = {}
        self._kept: dict = {}
        self.pages: dict = {}
        self.budget: PictureCache | None = None        # the memory its kept pictures are counted in
        self.aside: list | None = None                 # a list: what was asked for `later` goes there, with its matrix
        self.mixed = False                             # something for `later` was drawn in the picture all the same
        self.wordless = False                          # everything is drawn but the words (Scene.words_level)
        self._plain, self._outer = True, []            # no clip, no layer open (and what it was before each save)
        self._sampling = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)

    # ── frame ────────────────────────────────────────────────────────────────
    def begin(self) -> None:
        self.cv.restoreToCount(1)
        self.cv.clear(self.sk.ColorTRANSPARENT)
        self.cv.save()
        self.cv.translate(self.margin, self.margin)
        self.mixed, self._plain, self._outer = False, True, []

    def rgb(self) -> np.ndarray:
        """The picture of an opaque frame."""
        return self.pixels[:, :, :3].copy()

    def rgba(self) -> np.ndarray:
        """Straight (not premultiplied) alpha."""
        img = self.surface.makeImageSnapshot()
        return img.toarray(colorType=self.sk.kRGBA_8888_ColorType, alphaType=self.sk.kUnpremul_AlphaType).copy()

    # ── state ────────────────────────────────────────────────────────────────
    def save(self):
        self.cv.save()
        self._outer.append(self._plain)

    def restore(self):
        self.cv.restore()
        self._plain = self._outer.pop() if self._outer else True

    def translate(self, dx, dy): self.cv.translate(dx, dy)
    def rotate(self, degrees, cx=0.0, cy=0.0): self.cv.rotate(degrees, cx, cy)

    def scale(self, sx, sy=None, cx=0.0, cy=0.0):
        self.cv.translate(cx, cy)
        self.cv.scale(sx, sx if sy is None else sy)
        self.cv.translate(-cx, -cy)

    def push_alpha(self, alpha):
        self._outer.append(self._plain)
        self._plain = False
        self.cv.saveLayerAlpha(None, int(round(255 * max(0.0, min(alpha, 1.0)))))

    def push_blur(self, sigma, alpha=1.0):
        self._outer.append(self._plain)
        self._plain = False
        p = self.sk.Paint(ImageFilter=self.sk.ImageFilters.Blur(max(sigma, 0.0), max(sigma, 0.0)))
        p.setAlphaf(max(0.0, min(alpha, 1.0)))
        self.cv.saveLayer(None, p)

    def kept(self, key, draw):
        m = self.cv.getTotalMatrix()
        key = (key, self.wordless, tuple(m.get9()))
        picture = self._kept.pop(key, None)
        if picture is None:
            surface = self.sk.Surface(self.pixels.shape[1], self.pixels.shape[0])
            mine, self.cv = self.cv, surface.getCanvas()
            self.cv.setMatrix(m)
            state, self.aside = (self.aside, self.mixed, self._plain, self._outer), None
            try:
                draw(self)
            finally:
                self.cv = mine
                self.aside, self.mixed, self._plain, self._outer = state
            picture = surface.makeImageSnapshot()
            while len(self._kept) >= KEPT:                     # the one not used for longest makes room
                del self._kept[next(iter(self._kept))]
                if self.budget is not None:
                    self.budget.give_back(self.pixels.nbytes)
            if self.budget is None or self.budget.take(self.pixels.nbytes):
                self._kept[key] = picture                      # (no memory left for it: drawn again the next time)
        else:
            self._kept[key] = picture
        self.cv.save()
        self.cv.resetMatrix()
        self.cv.drawImage(picture, 0, 0)
        self.cv.restore()

    def page(self, key, w, h, quad, draw):
        import cv2

        check_quad((0.0, 0.0, w, h), quad)
        levels = self.pages.get(key)
        if levels is None:
            k = min(1.0, math.sqrt(PAGE_PIXELS / (w * h)))
            pixels = np.zeros((max(round(h * k), 1), max(round(w * k), 1), 4), np.uint8)
            surface = self.sk.Surface(pixels, self.sk.kRGBA_8888_ColorType, self.sk.kPremul_AlphaType)
            mine, self.cv = self.cv, surface.getCanvas()
            self.cv.scale(pixels.shape[1] / w, pixels.shape[0] / h)
            state, self.aside = (self.aside, self.mixed, self._plain, self._outer), None
            try:
                draw(self)
            finally:
                self.cv = mine
                self.aside, self.mixed, self._plain, self._outer = state
            surface.flushAndSubmit()
            levels = [pixels]
            while len(levels) < PAGE_LEVELS and min(levels[-1].shape[:2]) > 8:
                a = levels[-1]
                levels.append(cv2.resize(a, (max(a.shape[1] // 2, 1), max(a.shape[0] // 2, 1)), interpolation=cv2.INTER_AREA))
            size = sum(a.nbytes for a in levels)
            while self.pages:                                # one at a time: a scene has one place
                old = self.pages.pop(next(iter(self.pages)))
                if self.budget is not None:
                    self.budget.give_back(sum(a.nbytes for a in old))
            if self.budget is not None:
                self.budget.reserve(size)
            self.pages[key] = levels                         # always kept: to draw it in every frame costs far more
        sk, m = self.sk, self.sk.Matrix()
        m.setPolyToPoly([sk.Point(0, 0), sk.Point(w, 0), sk.Point(w, h), sk.Point(0, h)], [sk.Point(*p) for p in quad])
        total = np.array(sk.Matrix.Concat(self.cv.getTotalMatrix(), m).get9(), float).reshape(3, 3)
        H, W = self.pixels.shape[:2]
        back = np.linalg.inv(total)                           # how many pixels of the page a pixel of the frame takes, in its middle
        a, b, c = (back @ (W / 2 + dx, H / 2 + dy, 1.0) for dx, dy in ((0, 0), (1, 0), (0, 1)))
        a, b, c = a[:2] / a[2], b[:2] / b[2], c[:2] / c[2]
        full = levels[0].shape[1] / w
        many = math.log2(max(math.hypot(*(b - a)), math.hypot(*(c - a)) * 0.75, 1e-6) * full)
        at = min(max(many, 0.0), len(levels) - 1.0)
        first, share = int(at), at - int(at)

        def laid(k: int) -> np.ndarray:
            img = levels[k]
            grow = np.diag([w / img.shape[1], h / img.shape[0], 1.0])
            half = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1.0]])      # (OpenCV counts from the middle of a pixel)
            return cv2.warpPerspective(img, np.linalg.inv(half) @ total @ grow @ half, (W, H), flags=cv2.INTER_LINEAR,
                                       borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

        picture = laid(first)
        if share > 0.02 and first + 1 < len(levels):          # between two copies, some of each: nothing jumps while it zooms
            picture = cv2.addWeighted(picture, 1 - share, laid(first + 1), share, 0.0)
        image = sk.Image.fromarray(picture, colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kPremul_AlphaType, copy=False)
        self.cv.save()
        self.cv.resetMatrix()
        self.cv.drawImage(image, 0, 0)
        self.cv.restore()

    def later(self, draw, t):
        if self.aside is not None and self._plain:
            self.aside.append((self.cv.getTotalMatrix(), draw))
        else:
            self.mixed = True
            draw(self, t)

    def perspective(self, box, quad):
        check_quad(box, quad)
        sk, (x, y, w, h), m = self.sk, box, self.sk.Matrix()
        m.setPolyToPoly([sk.Point(x, y), sk.Point(x + w, y), sk.Point(x + w, y + h), sk.Point(x, y + h)],
                        [sk.Point(*p) for p in quad])
        self.cv.concat(m)

    def clip(self, path):
        self.cv.clipPath(self._native(path), True)
        self._plain = False

    # ── drawing ──────────────────────────────────────────────────────────────
    def _native(self, path: Path):
        base = path.native
        if base is None:
            base = self._paths.get(path.cmds) if len(path.cmds) <= KEPT_COMMANDS else None
            if base is None:
                base = self.sk.Path()
                for c in path.cmds:
                    if c[0] == "M":
                        base.moveTo(c[1], c[2])
                    elif c[0] == "L":
                        base.lineTo(c[1], c[2])
                    elif c[0] == "C":
                        base.cubicTo(*c[1:])
                    else:
                        base.close()
                if len(path.cmds) <= KEPT_COMMANDS:          # (a coast that moves is another one in each frame)
                    if len(self._paths) > 4000:
                        self._paths.clear()
                    self._paths[path.cmds] = base
        if path.dx or path.dy:
            base = self.sk.Path(base)
            base.offset(path.dx, path.dy)
        return base

    def _paint(self, color: str, alpha: float = 1.0):
        return self.sk.Paint(AntiAlias=True, Color=self.sk.Color(*_rgba(color, alpha)))

    def _hidden(self, path) -> bool:
        """Outlines of words (the only paths made here) while the words are left out."""
        return self.wordless and path.native is not None

    def fill(self, path, color, alpha=1.0):
        if self._hidden(path):
            return
        self.cv.drawPath(self._native(path), self._paint(color, alpha))
        self._pictures(path, color, alpha)

    def stroke(self, path, color, width, alpha=1.0, cap="round", join="round"):
        if self._hidden(path):
            return
        sk, p = self.sk, self._paint(color, alpha)
        p.setStyle(sk.Paint.kStroke_Style)
        p.setStrokeWidth(width)
        p.setStrokeCap(sk.Paint.kButt_Cap if cap == "butt" else sk.Paint.kRound_Cap)
        p.setStrokeJoin(sk.Paint.kMiter_Join if join == "miter" else sk.Paint.kRound_Join)
        self.cv.drawPath(self._native(path), p)
        self._pictures(path, color, alpha, width)

    def _pictures(self, path, color: str, alpha: float, width: float = 0.0) -> None:
        """The emoji of a text_path: in color where it was asked for (or almost: an ink off its register), and as silhouettes
        when it is stroked or moved away (the depth of thick letters)."""
        if not path.pictures:
            return
        x0, y0, size, items = path.pictures
        level = _rgba(color, alpha)
        for unit, dx, fit in items:
            if width <= 0 and math.hypot(path.dx - x0, path.dy - y0) <= NEAR * size:
                self.fonts.emoji.paint(self.cv, unit, path.dx + dx, path.dy, size * fit, level[3] / 255)
            else:
                self.fonts.emoji.shape(self.cv, unit, path.dx + dx, path.dy, size * fit, self.sk.Color(*level), width)

    def _gradient(self, path, shader, alpha: float, mode=None) -> None:
        p = self.sk.Paint(AntiAlias=True, Dither=True)       # dithered: a dark gradient shows no bands
        p.setShader(shader)
        p.setAlphaf(max(0.0, min(alpha, 1.0)))
        if mode is not None:
            p.setBlendMode(mode)
        self.cv.drawPath(path, p)

    def _stops(self, stops) -> tuple[list, list]:
        return [self.sk.Color(*_rgba(c, a)) for _, c, a in stops], [float(p) for p, _, _ in stops]

    def fill_linear(self, path, start, end, stops, alpha=1.0):
        if self._hidden(path):
            return
        sk = self.sk
        self._gradient(self._native(path), sk.GradientShader.MakeLinear([sk.Point(*start), sk.Point(*end)],
                                                                        *self._stops(stops)), alpha)
        self._pictures(path, stops[len(stops) // 2][1], alpha)

    def fill_radial(self, path, center, radius, stops, alpha=1.0):
        if self._hidden(path):
            return
        sk = self.sk
        self._gradient(self._native(path), sk.GradientShader.MakeRadial(sk.Point(*center), max(radius, 0.01),
                                                                        *self._stops(stops)), alpha)
        self._pictures(path, stops[len(stops) // 2][1], alpha)

    def light(self, x, y, radius, color, alpha=0.3, mode="screen"):
        sk, radius = self.sk, max(radius, 0.01)
        shader = sk.GradientShader.MakeRadial(sk.Point(x, y), radius,
                                              *self._stops([(at, color, level) for at, level in LIGHT_FALLOFF]))
        self._gradient(sk.Path.Circle(x, y, radius), shader, alpha,
                       sk.BlendMode.kPlus if mode == "add" else sk.BlendMode.kScreen)

    def _scale_at(self, path) -> float:
        """How many device pixels one local unit takes where the path is (also under a perspective)."""
        b = path.getBounds()
        x, y = b.centerX(), b.centerY()
        o, u, v = self.cv.getTotalMatrix().mapPoints([self.sk.Point(x, y), self.sk.Point(x + 1, y), self.sk.Point(x, y + 1)])
        return math.sqrt(abs((u.x() - o.x()) * (v.y() - o.y()) - (u.y() - o.y()) * (v.x() - o.x())))

    def halftone(self, path, color, cell, angle, radius, alpha=1.0):
        """The dots are a small picture repeated. Its resolution follows the scale of the canvas in steps
        (HALFTONE_STEPS per octave: a zoom does not make a picture per frame); how far apart the dots are
        and where they fall never depends on it, so they do not shimmer while the scale changes."""
        if self._hidden(path):
            return
        sk, native = self.sk, self._native(path)
        scale = self._scale_at(native)
        level = round(math.log2(scale) * HALFTONE_STEPS) if scale > 1e-6 else 0
        whole = max(int(round(cell)), 2)
        pitch = whole if level == 0 or cell >= 6 else max(cell, 1e-3)      # a tiny cell inside a large drawing: as asked
        size = whole if level == 0 else min(max(int(round(pitch * 2 ** (level / HALFTONE_STEPS))), 2), 256)
        zoom = size / pitch
        r = round(radius, 2) if level == 0 else round(radius * zoom, 1)
        key = (color, size, r, round(alpha, 3))
        tile = self._tiles.get(key)
        if tile is None:
            s = sk.Surface(size, size)
            c = s.getCanvas()
            c.clear(sk.ColorTRANSPARENT)
            c.drawCircle(size / 2, size / 2, radius if level == 0 else r, self._paint(color, alpha))
            if len(self._tiles) >= MAX_TILES:
                self._tiles.pop(next(iter(self._tiles)))              # the oldest
            tile = self._tiles[key] = s.makeImageSnapshot()
        m = sk.Matrix()
        m.setRotate(angle)
        if zoom != 1:
            m.preScale(1 / zoom, 1 / zoom)
        p = sk.Paint(AntiAlias=True)
        p.setShader(tile.makeShader(sk.TileMode.kRepeat, sk.TileMode.kRepeat, sk.SamplingOptions(sk.FilterMode.kLinear), m))
        self.cv.drawPath(native, p)

    def text(self, text, x, y, font, size, color, alpha=1.0):
        if self.wordless:
            return
        paint, laid = self._paint(color, alpha), self.fonts.lay(text, font, size)
        if laid is None:
            self.cv.drawString(text, x, y, self.fonts.font(font, size), paint)
            return
        for run, dx in laid[0]:
            if run.picture:
                self.fonts.emoji.paint(self.cv, run.text, x + dx, y, round(size * 4) / 4 * run.fit, _rgba(color, alpha)[3] / 255)
            else:
                self.cv.drawString(run.text, x + dx, y, self.fonts.font(font, size * run.fit, run.face), paint)

    def text_path(self, text, x, y, font, size) -> Path:
        key = (text, font, round(size * 4) / 4)
        kept = self._text_paths.get(key)
        if kept is None:
            laid = self.fonts.lay(text, font, size)
            base, emoji = self.sk.Path(), []
            for run, dx in laid[0] if laid else [(Run(text), 0.0)]:
                if run.picture:
                    emoji.append((run.text, dx, run.fit))
                    continue
                f = self.fonts.font(font, size * run.fit, run.face)
                glyphs = f.textToGlyphs(run.text)
                for g, pos in zip(glyphs, f.getPos(glyphs)):
                    gp = f.getPath(g)
                    if gp is not None:
                        gp.offset(pos.x() + dx, pos.y())
                        base.addPath(gp)
            if len(self._text_paths) > 300:
                self._text_paths.clear()
            kept = self._text_paths[key] = base, tuple(emoji)
        base, emoji = kept
        return Path(native=base, dx=x, dy=y, pictures=(x, y, key[2], emoji) if emoji else None)

    def measure(self, text, font, size) -> float:
        return self.fonts.measure(text, font, size)

    def _fit(self, img, x, y, w, h):
        k = min(w / img.width(), h / img.height())
        dw, dh = img.width() * k, img.height() * k
        return self.sk.Rect.MakeXYWH(x + (w - dw) / 2, y + (h - dh) / 2, dw, dh)

    def _image(self, file: str):
        img = self.images.get(file)
        if img is None:
            raise UserError(f"Graphic: image not found or not readable: {file}")
        return img

    def image(self, file, x, y, w, h, alpha=1.0):
        img = self._image(file)
        p = self.sk.Paint(AntiAlias=True)
        p.setAlphaf(max(0.0, min(alpha, 1.0)))
        self.cv.drawImageRect(img, self._fit(img, x, y, w, h), self._sampling, p)

    def sticker(self, file, x, y, w, h, border, border_color, outline, outline_color):
        sk, img = self.sk, self._image(file)
        if self.cv.getTotalMatrix().hasPerspective():             # it turns: a new view every frame of the same sticker
            flat = self._flat_sticker(file, w, h, border, border_color, outline, outline_color)
            self.cv.drawImageRect(flat, sk.Rect.MakeXYWH(x, y, w, h), self._sampling, sk.Paint(AntiAlias=True))
            return
        dst = self._fit(img, x + border + outline, y + border + outline, w - 2 * (border + outline), h - 2 * (border + outline))
        if img.isOpaque():                       # no silhouette: a framed photo
            if border > 0:
                frame = sk.Rect.MakeLTRB(dst.left() - border, dst.top() - border, dst.right() + border, dst.bottom() + border)
                self.cv.drawRect(frame, self._paint(border_color))
                if outline > 0:
                    p = self._paint(outline_color)
                    p.setStyle(sk.Paint.kStroke_Style)
                    p.setStrokeWidth(outline)
                    p.setStrokeJoin(sk.Paint.kRound_Join)
                    self.cv.drawRect(frame, p)
        elif border > 0:                         # a cut-out: the border follows its silhouette
            for radius, color in ((border + outline, outline_color), (border, border_color)):
                if radius > 0 and (color != outline_color or outline > 0):
                    p = sk.Paint(AntiAlias=True)
                    p.setImageFilter(sk.ImageFilters.ColorFilter(
                        sk.ColorFilters.Blend(sk.Color(*_rgba(color)), sk.BlendMode.kSrcIn),
                        sk.ImageFilters.Dilate(radius, radius)))
                    self.cv.drawImageRect(img, dst, self._sampling, p)
        self.cv.drawImageRect(img, dst, self._sampling, sk.Paint(AntiAlias=True))


    def _flat_sticker(self, file, w, h, *look):
        """A finished sticker as a picture (its borders grow around a silhouette: the slow part), a few kept."""
        kept, key = self.images._stickers, (file, round(w), round(h), *look)
        if key not in kept:
            surface = self.sk.Surface(max(round(w), 1), max(round(h), 1))
            surface.getCanvas().clear(self.sk.ColorTRANSPARENT)
            whole, self.cv = self.cv, surface.getCanvas()
            try:
                self.sticker(file, 0, 0, w, h, *look)
            finally:
                self.cv = whole
            while len(kept) >= 12:
                kept.pop(next(iter(kept)))
            kept[key] = surface.makeImageSnapshot()
        return kept[key]


def _between(a: np.ndarray, b: np.ndarray, level: float) -> np.ndarray:
    import cv2

    return cv2.addWeighted(b, level, a, 1 - level, 0) if level > 0 else a


class SkiaGraphicRenderer:
    """GraphicRenderer port: stage (with real text measuring), frames and stills of a scene."""

    def __init__(self, cache_mb: float = CACHE_MB, atlas=None):
        """cache_mb: the most pictures of one graphic are kept in memory while it is rendered. atlas: where the map data
        comes from (ports.AtlasSource; default: the one in the package)."""
        self.cache_mb = cache_mb
        self._atlas = atlas or PackagedAtlas()
        self._grounds: WeakKeyDictionary = WeakKeyDictionary()      # the last scene drawn as stills → its pages
        self._skia = None
        self._books: dict = {}
        self._images = None
        self._grain: dict = {}
        self._looks = Looks()

    def ready(self) -> str | None:
        """None when graphics can be drawn; otherwise why not."""
        return None if importlib.util.find_spec("skia") is not None else MISSING

    def _sk(self):
        if self._skia is None:
            if self.ready():
                raise UserError(f"Graphics need Skia: {MISSING}")
            import skia

            self._skia = skia
            self._images = ImageStore(skia)
        return self._skia

    def _book(self, theme: dict) -> FontBook:
        key = repr(sorted((theme.get("fonts") or {}).items(), key=lambda kv: kv[0]))
        if key not in self._books:
            self._books[key] = FontBook(self._sk(), theme.get("fonts") or {})
        return self._books[key]

    def stage(self, W: int, H: int, theme: dict, language: str = "es") -> Stage:
        book = self._book(theme)
        return Stage(W, H, theme, measure=book.measure, language=language, image_size=self._images.size,
                     gray=self._images.gray, clip=self._images.clips.about, photo=photo_size, read=_text_of, atlas=self._atlas.load,
                     films=films.version(), font_file=book.file)

    def footage_problem(self, file: str) -> str | None:
        return self._looks.problem(file)

    def _canvas(self, st: Stage, margin: int = 0, pixels: np.ndarray | None = None) -> SkiaCanvas:
        return SkiaCanvas(self._sk(), st.W, st.H, self._book(st.theme), self._images, margin, pixels)

    def compositor(self, scene: Scene, seconds: float = 0.0, pages: dict | None = None) -> Compositor:
        """What puts together the frames of a layered scene (Scene.layered). seconds: how long it is seen when that is more
        than its own time (it goes on while the next picture comes in). pages: where the ones of canvas.page are kept, to go
        on using them after it."""
        out = Compositor(self._sk(), scene, lambda margin=0, pixels=None: self._canvas(scene.st, margin, pixels),
                         self.cache_mb, self._looks, seconds)
        if pages is not None:
            out.share_pages(pages)
        return out

    def _grain_fields(self, st: Stage) -> list[tuple[np.ndarray, np.ndarray]] | None:
        """A few fields of paper grain (what to add to the picture, what to take away), cached per size and strength."""
        strength = float(st.theme["grain"].get("strength", 0))
        if strength <= 0:
            return None
        key = (st.W, st.H, strength)
        if key not in self._grain:
            fields = []
            for k in range(GRAIN_PHASES):
                rng = np.random.default_rng(1000 + k)
                fine = rng.normal(0, 1, (st.H, st.W)).astype(np.float32)
                small = rng.normal(0, 1, (st.H // 6 + 1, st.W // 6 + 1)).astype(np.float32)
                blot = np.kron(small, np.ones((6, 6), np.float32))[:st.H, :st.W]
                field = np.clip(np.rint((fine * 0.6 + blot * 0.4) * 38 * strength), -255, 255)[:, :, None].repeat(3, axis=2)
                fields.append((np.maximum(field, 0).astype(np.uint8), np.maximum(-field, 0).astype(np.uint8)))
            self._grain = {key: fields}
        return self._grain[key]

    def _states(self, scene: Scene, fps: int, n: int, opaque: bool) -> Iterator[tuple[np.ndarray, float, tuple]]:
        """(picture, t, state key) per frame of a flat scene; each distinct state is drawn once (while the
        pictures fit in cache_mb)."""
        st = scene.st
        cv = self._canvas(st)
        cv.budget = settled = PictureCache(self.cache_mb)
        last_key, last, bare = None, None, None
        for i in range(n):
            t = i / fps
            level = scene.words_level(t) if opaque else 1.0
            key, td = scene.frame_state(t) if level >= 1.0 else resting(scene, t)
            body = last if key == last_key else settled.get(key) if key[0] == "settled" else None
            if body is None:
                cv.begin()
                if opaque and scene.overlay:
                    kit.scenery(cv, st, td)
                scene.paint(cv, td)
                body = cv.rgb() if opaque else cv.rgba()
                if key[0] == "settled":
                    settled.put(key, body, body)
            last_key, last = key, body
            if level < 1.0:                                   # its words are going: the same picture without them comes up
                if bare is None or bare[0] != key:
                    cv.wordless = True
                    cv.begin()
                    scene.paint(cv, td)
                    cv.wordless, bare = False, (key, cv.rgb())
                body = _between(bare[1], body, level)
            yield body, t, key

    @staticmethod
    def _add_grain(body: np.ndarray, field: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
        import cv2

        lighter, darker = field                               # both clipped to 0-255; no pixel has something of each
        return cv2.subtract(cv2.add(body, lighter), darker)

    def frames(self, scene: Scene, fps: int, n: int) -> Iterator[bytes]:
        """n raw RGB frames (rgb24) of the scene on its stage, with paper grain when the theme has it."""
        grain = self._grain_fields(scene.st)
        gfps = float(scene.st.theme["grain"].get("fps", 15))
        layers = None
        if scene.layered():
            layers = self.compositor(scene, n / fps)
            pictures = ((layers.frame(i / fps), i / fps) for i in range(n))
        else:
            pictures = ((body, t) for body, t, _ in self._states(scene, fps, n, opaque=True))
        try:
            for body, t in pictures:
                if grain is not None:
                    body = self._add_grain(body, grain[int(t * gfps + 1e-6) % GRAIN_PHASES])
                yield body.tobytes()
        finally:
            if layers is not None:
                layers.close()
            self._images.stop()

    def overlay_frames(self, scene: Scene, fps: int, n: int) -> Iterator[np.ndarray]:
        """n RGBA pictures (H×W×4, straight alpha) of the scene on a transparent background."""
        try:
            for body, _, _ in self._states(scene, fps, n, opaque=False):
                yield body
        finally:
            self._images.stop()

    def still(self, scene: Scene, t: float) -> np.ndarray:
        """The frame at `t` as an RGB array (H×W×3)."""
        st = scene.st
        try:
            if scene.layered():
                if scene not in self._grounds:                # the stills of a graphic share its page (canvas.page): it takes long
                    self._grounds.clear()
                layers = self.compositor(scene, pages=self._grounds.setdefault(scene, {}))
                try:
                    body = layers.frame(t)
                finally:
                    layers.close()
            else:
                cv = self._canvas(st)
                cv.begin()
                if scene.overlay:
                    kit.scenery(cv, st, t)
                scene.paint(cv, scene.frame_state(t)[1])
                body = cv.rgb()
        finally:
            self._images.stop()
        grain = self._grain_fields(st)
        return body if grain is None else self._add_grain(body, grain[0])

    # ── files ────────────────────────────────────────────────────────────────
    def save_picture(self, picture: np.ndarray, out: FilePath) -> FilePath:
        from PIL import Image

        out = FilePath(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(picture).save(out)
        return out

    def save_sheet(self, pictures: list[np.ndarray], out: FilePath, columns: int, tile_width: int) -> FilePath:
        from PIL import Image

        gap = 6
        tiles = []
        for p in pictures:
            img = Image.fromarray(p)
            tiles.append(img.resize((tile_width, round(img.height * tile_width / img.width)), Image.LANCZOS))
        th = max(t.height for t in tiles)
        rows = -(-len(tiles) // columns)
        sheet = Image.new("RGB", (columns * (tile_width + gap) - gap, rows * (th + gap) - gap), (70, 70, 70))
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % columns) * (tile_width + gap), (i // columns) * (th + gap)))
        out = FilePath(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out)
        return out

    def sample_image(self, out: FilePath) -> FilePath:
        """A made-up gadget on a transparent background (a stand-in product photo for the style proof)."""
        sk = self._sk()
        s = sk.Surface(900, 560)
        c = s.getCanvas()
        c.clear(sk.ColorTRANSPARENT)
        c.rotate(-8, 450, 280)

        def box(x, y, w, h, r, color):
            c.drawRoundRect(sk.Rect.MakeXYWH(x, y, w, h), r, r, sk.Paint(AntiAlias=True, Color=sk.Color(*_rgba(color))))

        box(90, 150, 720, 250, 26, "#1D1F26")
        box(110, 170, 680, 210, 16, "#2C2F3A")
        for k in range(4):
            box(140 + k * 118, 205, 92, 140, 10, "#111318")
            box(152 + k * 118, 220, 68, 20, 4, "#3A3E4C")
        box(630, 205, 130, 140, 10, "#D9C9A3")
        for k in range(9):
            box(70, 172 + k * 23, 26, 12, 3, "#C9A24B")
        out = FilePath(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        s.makeImageSnapshot().save(str(out), sk.kPNG)
        return out
