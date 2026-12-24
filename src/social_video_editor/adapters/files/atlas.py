"""AtlasSource port: the map data that comes with the package (data/atlas/world.npz, made by scripts/build_atlas.py)."""
from __future__ import annotations

import json
import zipfile
import zlib
from importlib.resources import files
from pathlib import Path

from ...domain.atlas import Atlas
from ...domain.models import UserError

FORMAT = 1


class PackagedAtlas:
    """Reads the file the first time a map is asked for (about 0.05 s) and keeps it."""

    def __init__(self, path: Path | None = None):
        self._path, self._atlas = path, None

    def load(self) -> Atlas:
        if self._atlas is None:
            import numpy as np

            path = self._path or files("social_video_editor") / "data" / "atlas" / "world.npz"
            try:
                with path.open("rb") as f, np.load(f, allow_pickle=False) as z:
                    data = {k: z[k] for k in z.files}
                about = json.loads(bytes(data.pop("about")).decode("utf-8"))
                if about.get("format") != FORMAT:
                    raise UserError("The map data is of another version of the engine: install the package again")
                self._atlas = Atlas(data, about)
            except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error) as e:
                raise UserError(f"The map data of the engine is damaged or is not all there ({type(e).__name__}: {e}): "
                                "install the package again") from None
        return self._atlas
