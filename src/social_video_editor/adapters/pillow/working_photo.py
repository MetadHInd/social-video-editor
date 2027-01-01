"""Working copies of photos: upright, sRGB, small enough to draw many of them (the original is only read).

Phones save Display P3 pictures: without converting them their colors come out dull next to sRGB video."""
from __future__ import annotations

import io
from pathlib import Path


def working_photo(src: Path, out: Path, side: int = 2200) -> tuple[int, int]:
    """Writes `src` to `out` as JPEG with its long side at most `side`; → its size."""
    from PIL import Image, ImageCms, ImageOps

    from ..ffmpeg.probe import _heif_support

    if Path(src).suffix.lower() in (".heic", ".heif"):
        _heif_support()
    with Image.open(src) as im:
        profile = im.info.get("icc_profile")
        im.draft("RGB", (side, side))
        im = ImageOps.exif_transpose(im)
        im.thumbnail((side, side), Image.LANCZOS, reducing_gap=3.0)
        im = im.convert("RGB")
        if profile:
            try:
                im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                               ImageCms.createProfile("sRGB"), outputMode="RGB")
            except ImageCms.PyCMSError:
                pass                                   # a broken profile: the picture as it is
        tmp = Path(out).with_suffix(".tmp.jpg")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        im.save(tmp, "JPEG", quality=92, subsampling=0)
        tmp.replace(out)
        return im.size
