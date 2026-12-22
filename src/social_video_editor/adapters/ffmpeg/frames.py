"""Frames of any video by their time, whatever its frame rate (constant or variable).

OpenCV turns a second into a frame number with the average rate, which lands on another frame when the rate
varies (phone clips, screen recordings). Here ffprobe lists the time of every frame, the one on screen at a
second is the last that started by then, and FFmpeg decodes exactly that one.
"""
from __future__ import annotations

import json
import subprocess
from bisect import bisect_right
from pathlib import Path

from ..system.tools import FFMPEG, FFPROBE
from .runner import TEXT, call

LAST_FRAME = 1 / 30              # seconds the last frame lasts when the file does not say
MAX_SIDE = 1080                  # frames are read at most this wide (they go on a sheet)


def _seconds(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def frame_table(video: str | Path) -> tuple[list[float], float, bool]:
    """(the time every frame of the picture appears, in order; when the picture ends), in seconds from the
    start of the file; whether the file itself says the times (a bare stream does not: one frame after another).
    No frames → ([], 0.0, False)."""
    r = call([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
              "packet=pts_time,duration_time,flags:format=start_time", "-print_format", "json", str(video)],
             capture_output=True, **TEXT)
    try:
        data = json.loads(r.stdout or "{}")
    except ValueError:
        return [], 0.0, False
    zero = _seconds((data.get("format") or {}).get("start_time")) or 0.0
    shown, packets = {}, data.get("packets") or []
    for p in packets:
        t = _seconds(p.get("pts_time"))
        if t is not None and "D" not in str(p.get("flags") or ""):          # D: cut away by an edit list
            shown[round(t - zero, 6)] = _seconds(p.get("duration_time")) or 0.0
    if packets and not any("pts_time" in p for p in packets):
        t, times = 0.0, []
        for p in packets:
            times.append(round(t, 6))
            t += _seconds(p.get("duration_time")) or LAST_FRAME
        return times, t, False
    if not shown:
        return [], 0.0, False
    times = sorted(shown)
    last = shown[times[-1]] or (times[-1] - times[-2] if len(times) > 1 else 0.0) or LAST_FRAME
    return times, times[-1] + last, True


class FrameReader:
    """reader(t) → the RGB frame on screen at second t (None: it cannot be decoded); `length`: seconds the
    picture lasts (0 without frames)."""

    def __init__(self, video: str | Path):
        self.video = str(video)
        self.times, self.length, self.timed = frame_table(video)

    def __call__(self, t: float):
        if not self.times:
            return None
        k = max(bisect_right(self.times, float(t) + 1e-4) - 1, 0)
        if k == 0:
            return self._decode([], [])
        seek = ["-ss", f"{(self.times[k - 1] + self.times[k]) / 2:.6f}"]      # between two frames: never a near miss
        found = self._decode(seek, []) if self.timed else None
        return found if found is not None else self._decode([], seek)         # a container that cannot seek

    def _decode(self, before: list[str], after: list[str]):
        import io

        import numpy as np
        from PIL import Image

        r = call([FFMPEG, "-nostdin", "-v", "error", *before, "-i", self.video, *after, "-map", "0:v:0", "-frames:v", "1",
                  "-vf", f"scale='min({MAX_SIDE},iw)':-1", "-c:v", "ppm", "-f", "image2pipe", "-"],
                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if not r.stdout:
            return None
        return np.asarray(Image.open(io.BytesIO(r.stdout)).convert("RGB"))
