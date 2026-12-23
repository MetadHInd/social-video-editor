"""The drawn transitions as short silent clips (TransitionRenderer port): FFmpeg reads the end of one picture and
the start of the next, the painter mixes them (adapters/opencv/transition_painter.py) and FFmpeg writes the piece,
which is laid over the video where the change happens. Two frames are in memory at a time, however long it is.
"""
from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

from ...domain.transition_motion import Marks, progress
from ..files.atomic import temp_name
from ..opencv.transition_painter import Painter, Planes
from ..system.tools import FFMPEG
from . import filters
from .encoder import FfmpegEncoder
from .runner import StderrDrain, popen

QUALITY = "10"              # nearly lossless: the piece is encoded once more in the video
# The shots are tagged BT.709 and the graphics carry no tag (they are BT.601, FFmpeg's default): both are read as BT.709,
# the matrix of the finished video, and the piece says so. Mixed as they come, the colors would step at its two ends.
READ = "scale=out_color_matrix=bt709:out_range=tv,format=nv12"
TAGS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
THREADS = "4"               # per picture read: they are read at the pace of the drawing


class FfmpegTransitionRenderer:
    def render(self, name: str, before: dict, after: dict, n: int, W: int, H: int, fps: int, marks: Marks, out: Path) -> Path:
        """See the port."""
        painter = Painter(name, W, H, marks, n)

        def frames() -> Iterator[memoryview]:
            old, new = _Pictures(before, n, W, H, fps), _Pictures(after, n, W, H, fps)
            try:
                for k in range(n):
                    a, b = old.next(), new.next()
                    picture = painter.frame(a, b, progress(k, n))
                    for plane in (picture.y, picture.uv):
                        yield memoryview(plane).cast("B")
            finally:
                old.close()
                new.close()

        tmp = temp_name(out)
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "nv12", "-s", f"{W}x{H}",
               "-r", str(fps), "-i", "-", "-vf", f"format=yuv420p,{TAGS}", "-frames:v", str(n), "-an", "-c:v", "libx264", "-preset", "ultrafast",
               "-crf", QUALITY, "-pix_fmt", "yuv420p", "-fflags", "+bitexact", str(tmp)]
        return FfmpegEncoder._pipe(cmd, frames(), tmp, out)


def _command(source: dict, n: int, fps: int) -> list[str]:
    """FFmpeg reading the n frames of a source from its frame "first" on, as they are in the video. Half a frame early:
    a container rounds its times."""
    if source.get("file"):
        first = int(source.get("first") or 0)
        seek = ["-ss", f"{(first - 0.5) / fps:.6f}"] if first > 0 else []
        graph = ["-vf", f"setpts=PTS-STARTPTS,fps={fps},trim=end_frame={n},{READ}"]
        inputs = ["-threads", THREADS, *seek, "-i", str(source["file"])]
    else:                                       # a stretch of the joined shots: the same joins as in the video
        segments, files = [dict(s) for s in source["segments"]], source["files"]
        inputs = [x for f in files for x in ("-threads", THREADS, "-i", str(f))]
        joined, v, a = filters.join(segments, fps)
        first = int(source.get("first") or 0)
        graph = ["-filter_complex", f"{joined};{v}trim=start_frame={first}:end_frame={first + n},{READ}[picture];{a}anullsink",
                 "-map", "[picture]"]
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", *inputs, *graph, "-an", "-sn", "-fps_mode", "passthrough",
            "-f", "rawvideo", "-pix_fmt", "nv12", "-"]


def _ending(source: dict) -> list[str]:
    """FFmpeg reading the last second of a file: its last frame is the one held when it ends before its "first"."""
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-sseof", "-1", "-i", str(source["file"]),
            "-vf", f"setpts=PTS-STARTPTS,{READ}", "-an", "-sn", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "nv12", "-"]


class _Pictures:
    """The frames of a source, one after another; the last one again when it has no more, also when it ends before the
    first one asked for (a photo or a clip as long as its cutaway, held while the next one comes in)."""

    def __init__(self, source: dict, n: int, W: int, H: int, fps: int):
        self.W, self.H, self.source = W, H, source
        self._raw, self._spare = bytearray(W * H * 3 // 2), bytearray(W * H * 3 // 2)
        self._seen = self._over = False
        self._open(_command(source, n, fps))

    def _open(self, cmd: list[str]) -> None:
        self._p = popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._drain = StderrDrain(self._p.stderr)

    def _read(self) -> bool:
        """The next frame into self._raw; whether there was one."""
        view, got = memoryview(self._spare), 0
        while got < len(view) and (k := self._p.stdout.readinto(view[got:])):
            got += k
        if got < len(view):
            return False
        self._raw, self._spare, self._seen = self._spare, self._raw, True
        return True

    def next(self) -> Planes:
        if not self._over and not self._read():
            self._over = True
            if not self._seen and self.source.get("file") and int(self.source.get("first") or 0) > 0:
                self.close()
                self._open(_ending(self.source))
                while self._read():
                    pass
            if not self._seen:
                raise RuntimeError(f"No picture to draw a transition from in {self.source.get('file') or 'the shots'}: "
                                   f"{self._drain.text(5)[-400:].strip()}")
        return Planes.of(self._raw, self.W, self.H)

    def close(self) -> None:
        if self._p.poll() is None:
            self._p.kill()
        self._p.stdout.close()
        self._p.wait()
        self._drain.text(5)
        self._p.stderr.close()
