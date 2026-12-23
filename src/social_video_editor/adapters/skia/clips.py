"""Videos inside a graphic (the screen of a `device`): the frame on screen at any second, as a Skia picture.

A template asks for a picture called "clip.mp4#t=1.25" (domain/graphics/sets.moment). FFmpeg decodes the clip once,
from there on, already turned the way it is watched, in SDR and at most MAX_SIDE pixels: one frame at a time comes
through a pipe, so a clip of any length takes the memory of two frames. Which frame is on screen at a second is
read from the times the file itself gives (frame_table), never worked out from an average rate: a recording with a
variable frame rate stays in sync, and the output's own rate does not matter.
"""
from __future__ import annotations

import math
import subprocess
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

import numpy as np

from ...domain.graphics.sets import MOVING
from ..ffmpeg.filters import sdr_chain
from ..ffmpeg.frames import frame_table
from ..ffmpeg.probe import FfprobeMediaProbe
from ..ffmpeg.runner import popen
from ..system.tools import FFMPEG

MAX_SIDE = 1600           # the longer side of the frames read: more than any screen drawn in a 1080p frame shows
AHEAD = 2.0               # seconds: further than this it is faster to jump than to decode everything in between
OPEN = 3                  # clips being decoded at once (two screens and one to spare)


def is_clip(file: str) -> bool:
    return Path(str(file)).suffix.lower() in MOVING


@lru_cache(maxsize=32)
def _facts(file: str, changed: int | None, size: int | None) -> tuple[list[float], float, bool, dict]:
    """(frame_table, media info) of a file: the same clip is opened more than once, to look at it and to show it."""
    times, length, timed = frame_table(file)
    info = {}
    if times:
        try:
            info = FfprobeMediaProbe().probe(file)
        except (subprocess.CalledProcessError, KeyError, ValueError):
            info = {}
    return times, length, timed, info


class Clip:
    """One video. picture(t): the frame on screen at second `t`; before the first and after the last, that one.

    cover: (width, height, focus x, focus y) → its frames fill that size, what is left over is cut around the focus (shares), and
    pixels(k) gives them as RGB arrays instead of pictures."""

    def __init__(self, skia, file: str, cover: tuple[int, int, float, float] | None = None):
        self.sk, self.file = skia, str(Path(file).expanduser())
        path = Path(self.file)
        st = path.stat() if path.is_file() else None
        self.times, self.length, self.timed, info = _facts(self.file, st and st.st_mtime_ns, st and st.st_size)
        w, h = int(info.get("width") or 0), int(info.get("height") or 0)
        w = round(w * float(info.get("pixel_aspect") or 1.0))        # as wide as it is watched: its pixels may not be square
        self.ok = w > 0 and h > 0
        k = min(MAX_SIDE / max(w, h, 1), 1.0)
        self.w, self.h = max(round(w * k), 1), max(round(h * k), 1)
        self.size = (w, h)
        self.info = info
        self._chain, self._format, self._bytes = f"scale={self.w}:{self.h}:flags=bilinear,{sdr_chain(info)}" if self.ok else "", "rgba", 4
        if cover and self.ok:
            cw, ch, fx, fy = cover
            k = max(cw / w, ch / h)
            bw, bh = max(math.ceil(w * k - 1e-6), cw), max(math.ceil(h * k - 1e-6), ch)
            self.w, self.h, self._format, self._bytes = cw, ch, "rgb24", 3
            # (toned before it is cut: a color conversion wants even sizes)
            self._chain = (f"scale={bw + bw % 2}:{bh + bh % 2}:flags=bilinear,{sdr_chain(info)},format=rgb24,"
                           f"crop={cw}:{ch}:{round((bw - cw) * fx)}:{round((bh - ch) * fy)}")
        self._child: subprocess.Popen | None = None
        self._next = 0                                   # number of the next frame the pipe gives
        self._jumped = False                             # the decoder started in the middle
        self._no_jumps = False                           # …which this file does not allow: always from its beginning
        self._shown: tuple[int, object] | None = None    # (number, picture)
        self._last: tuple[int, object] | None = None     # the one before it (pixels)

    def number(self, t: float) -> int:
        """Which frame is on screen at second `t`."""
        return max(bisect_right(self.times, float(t) + 1e-4) - 1, 0)

    def picture(self, t: float):
        k = self.number(t)
        if self._shown is not None and self._shown[0] == k:
            return self._shown[1]
        data = self._read(k)
        if data is None:
            return self._shown[1] if self._shown is not None else None
        image = self.sk.Image.frombytes(data, (self.w, self.h), self.sk.kRGBA_8888_ColorType)
        self._shown = (k, image)
        return image

    def pixels(self, k: int) -> np.ndarray | None:
        """Frame number `k` of a clip opened with `cover`; the last one that can be read when it cannot. The two last ones stay
        at hand."""
        for kept in (self._shown, self._last):
            if kept is not None and kept[0] == k:
                return kept[1]
        data = self._read(k)
        if data is not None:
            self._last, self._shown = self._shown, (k, np.frombuffer(data, np.uint8).reshape(self.h, self.w, 3))
        return self._shown[1] if self._shown is not None else None

    def _read(self, k: int) -> bytes | None:
        """The pixels of a frame; None when the file ended before."""
        if self._child is None or k < self._next or self.times[k] - self.times[min(self._next, len(self.times) - 1)] > AHEAD:
            self._start(k)
        first, data = self._next, self._until(k)
        if data is None and self._jumped and self._next == first:      # nothing after the jump (few key frames): from the beginning
            self._start(k, jump=False)
            data = self._until(k)
            self._no_jumps = self._next > k              # (not when that frame cannot be read either way)
        return data

    def _until(self, k: int) -> bytes | None:
        """Reads up to frame `k` → its pixels, or those of the last one before it that this decoder gave."""
        data = None
        size = self.w * self.h * self._bytes
        while self._next <= k:
            got = self._child.stdout.read(size)
            if len(got) < size:                          # it ended before its last time said: the last one stays
                break
            data, self._next = got, self._next + 1
        return data

    def _start(self, k: int, jump: bool = True) -> None:
        self.close()
        self._jumped = k > 0 and jump and not self._no_jumps
        at = (self.times[k - 1] + self.times[k]) / 2 if k else 0.0        # between two frames: never a near miss
        seek = ["-ss", f"{at:.6f}"] if self._jumped else []
        self._child = popen([FFMPEG, "-nostdin", "-v", "error", *(seek if self.timed else []), "-i", self.file,
                             *([] if self.timed else seek), "-map", "0:v:0", "-an", "-sn", "-vf", f"{self._chain},format={self._format}", "-fps_mode", "passthrough",
                             "-f", "rawvideo", "-pix_fmt", self._format, "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._next = k if self._jumped else 0

    def close(self) -> None:
        if self._child is not None:
            self._child.stdout.close()
            self._child.kill()
            self._child.wait()
            self._child = None

    def __del__(self):
        try:
            self.close()
        except Exception:            # noqa: BLE001  (the interpreter is closing)
            pass


class ClipStore:
    """The clips the graphics of one renderer show, by file."""

    def __init__(self, skia):
        self.sk = skia
        self._clips: dict[str, tuple[tuple, Clip]] = {}

    def _clip(self, file: str) -> Clip | None:
        path = Path(file).expanduser()
        if not is_clip(file) or not path.is_file():
            return None
        st = path.stat()
        mark = (st.st_mtime_ns, st.st_size)
        kept = self._clips.pop(file, None)
        if kept is None or kept[0] != mark:              # (a file replaced since is another clip)
            kept = (mark, Clip(self.sk, file))
        self._clips[file] = kept
        for name in list(self._clips)[:-OPEN]:
            self._clips[name][1].close()
        return kept[1] if kept[1].ok else None

    def about(self, file: str) -> tuple[int, int, float] | None:
        """(width, height, seconds) of a video as it is watched; None when it is not one that can be read."""
        clip = self._clip(file)
        return (*clip.size, clip.length) if clip else None

    def get(self, name: str):
        """The picture called "file#t=seconds"."""
        file, _, at = name.rpartition("#t=")
        clip = self._clip(file)
        return clip.picture(float(at)) if clip else None

    def close(self) -> None:
        """Stops the decoders; a clip shown again starts one."""
        for _, clip in self._clips.values():
            clip.close()
