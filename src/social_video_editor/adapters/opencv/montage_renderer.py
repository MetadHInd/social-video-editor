"""MontageRenderer: the flat styles painted with OpenCV (montage_painter.py), the 3D ones filmed by Blender
(adapters/blender/films.py); both get the same finish."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ...domain.models import UserError
from ...domain.montage import FLICKER_FONTS, MONTAGE_VERSION, NEON, STYLES_3D, beat_pulse, look_of
from ...domain.subjects import MIN_SCORE
from ..pillow.working_photo import working_photo
from ..system.fonts import find_font_file, font_file_exact, split_face
from .montage_painter import Finish, MontagePainter

__all__ = ["MONTAGE_VERSION", "MontageFrames"]
HAND_FONTS = ("Bradley Hand Bold", "Bradley Hand", "Noteworthy", "Caveat")
OCCLUDE_SCORE = 0.3        # a word may pass behind a subject whose mask is at least this good


def montage_fonts() -> list[tuple[str, int]]:
    """The typefaces of the words that are installed here (the first one is the usual one)."""
    found = []
    for name in FLICKER_FONTS:
        base, face = split_face(name)
        path = font_file_exact(base)
        if path is not None:
            found.append((str(path), face))
    if not found:
        path, face = find_font_file("")
        if path is None:
            raise UserError("No font found for the words of a montage (install Inter or DejaVu Sans)")
        found = [(str(path), face)]
    return found


def hand_font() -> tuple[str, int] | None:
    """The handwriting of the prints, when there is one installed."""
    return next(((str(path), 0) for name in HAND_FONTS if (path := font_file_exact(name)) is not None), None)


class MontageFrames:
    def __init__(self, films):
        self.films = films

    def problem_3d(self) -> str | None:
        return self.films.problem()

    def working_photo(self, src: Path, out: Path, side: int) -> tuple[int, int]:
        return working_photo(Path(src), Path(out), side)

    def save_mask(self, mask, out: Path) -> None:
        from PIL import Image

        Image.fromarray((np.clip(mask, 0, 1) * 255 + 0.5).astype(np.uint8), "L").save(out, "PNG", compress_level=3)

    def frames(self, shot, photos, subject, W, H, fps, n, beats, work):
        times, strong = [b for b, _ in beats], [b for b, down in beats if down]
        if shot["style"] in STYLES_3D:
            yield from self._filmed(shot, photos, W, H, fps, n, times, strong, work)
            return
        low = MIN_SCORE if shot["style"] == "depth" else OCCLUDE_SCORE
        painter = MontagePainter(shot, Pictures(photos, low), _picture(subject, 0.0) if subject else None, W, H,
                                 montage_fonts(), times, strong, n / fps, hand_font())
        yield from painter.frames(n, fps)

    def _filmed(self, shot, photos, W, H, fps, n, times, strong, work):
        look = look_of(shot["look"])
        finish = Finish(W, H, look)
        plain = [p for p, face in montage_fonts() if face == 0 and Path(p).suffix.lower() in (".ttf", ".otf")]
        spec = {"style": shot["style"], "W": W, "H": H, "fps": fps, "frames": n, "words": shot["words"], "beats": times,
                "photos": [{"path": p["small"], "w": p["w"], "h": p["h"]} for p in photos], "font": plain[0] if plain else None,
                "ink": look["ink"], "accent": look["accent"], "colors": NEON}
        for k, frame in enumerate(self.films.frames(spec, Path(work))):
            yield np.ascontiguousarray(finish(frame, k, 0.8 * beat_pulse(k / fps, strong, 0.14))).tobytes()


class Pictures:
    """The photos of a shot, read when they are drawn (only the last few are kept by the painter)."""

    def __init__(self, records: list[dict], low: float):
        self.records, self.low = records, low

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, i: int) -> dict:
        return _picture(self.records[i], self.low)


def _picture(record: dict, low: float) -> dict:
    from PIL import Image

    with Image.open(record["path"]) as im:
        rgb = np.asarray(im.convert("RGB"))
    mask = None
    if record["mask"] and record["score"] >= low:
        with Image.open(record["mask"]) as im:
            mask = np.asarray(im, np.float32) / 255
    return {"rgb": rgb, "focus": tuple(record["focus"]), "mask": mask}
