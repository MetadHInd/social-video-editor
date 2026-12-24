"""The films the graphics show (domain/graphics/films): their pictures, as Skia images, read in order from a Chrome that is
drawing while they are needed."""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from ...domain.graphics.films import MARK
from . import bridge

OPEN = 2                  # Chromes drawing at once
JUMP = 45                 # frames: further ahead than this, the ones in between are not asked for


def is_film(name: str) -> bool:
    return name.startswith(MARK)


@lru_cache(maxsize=1)
def _version() -> str:
    return hashlib.sha256(bridge.page()).hexdigest()[:12]


def version() -> str:
    """What draws the films here (it changes with the scenes); "" when nothing can."""
    return "" if bridge.ready() else _version()


class Reel:
    """One film. picture(t): the frame at second `t`."""

    def __init__(self, skia, said: str):
        self.sk, job = skia, json.loads(said)
        self.count, self.fps = job.pop("frames"), job["fps"]
        self.job, self._frames = job, None
        self._next = 0                                   # number of the next frame Chrome gives
        self._shown: tuple[int, object] | None = None

    def picture(self, t: float):
        k = min(int(t * self.fps + 1e-3), self.count - 1)
        if self._shown is None or self._shown[0] != k:
            if self._frames is None or k < self._next or k - self._next > JUMP:
                self.close()
                self._frames, self._next = bridge.draw(bridge.Job(**self.job, frames=range(k, self.count), background=None)), k
            while self._next <= k:
                data, self._next = next(self._frames), self._next + 1
            self._shown = k, self.sk.Image.frombytes(data, (self.job["width"], self.job["height"]), self.sk.kRGBA_8888_ColorType,
                                                     self.sk.kUnpremul_AlphaType)
        return self._shown[1]

    def close(self) -> None:
        if self._frames is not None:
            self._frames.close()
            self._frames = None


class FilmStore:
    def __init__(self, skia):
        self.sk = skia
        self._reels: dict[str, Reel] = {}

    def get(self, name: str):
        """The picture called "film:{…}#t=seconds"."""
        said, _, at = name.removeprefix(MARK).rpartition("#t=")
        reel = self._reels.pop(said, None) or Reel(self.sk, said)
        self._reels[said] = reel
        for old in list(self._reels)[:-OPEN]:
            self._reels.pop(old).close()
        return reel.picture(float(at))

    def close(self) -> None:
        """Closes every Chrome; a film shown again starts one."""
        for reel in self._reels.values():
            reel.close()
