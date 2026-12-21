"""Audio for the Whisper workers: any audio or video file → 16 kHz mono float32 samples, decoded by FFmpeg.

The samples come through a pipe (raw f32le), so nothing is written to disk and PyAV is never loaded (its
reader's API changed between versions, and its libraries clash with OpenCV's). A 16 kHz mono WAV, what the
project analysis extracts, is decoded the same way: the samples are the same.
"""
from __future__ import annotations

import subprocess

SAMPLE_RATE = 16000


def ffmpeg_binary() -> str:
    """The engine's FFmpeg (found on PATH or in Homebrew's folders), else the bare name."""
    try:
        from ..system.tools import FFMPEG
    except ImportError:                       # the worker can still run with ffmpeg on PATH
        return "ffmpeg"
    return FFMPEG or "ffmpeg"


def decode_command(src: str, ffmpeg: str | None = None) -> list[str]:
    """The FFmpeg command that writes the first audio track of `src` as 16 kHz mono f32le to stdout."""
    return [ffmpeg or ffmpeg_binary(), "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(src),
            "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"]


def load_audio(src: str):
    """16 kHz mono float32 numpy samples of the first audio track of `src` (any format FFmpeg reads).

    Raises RuntimeError with FFmpeg's message when the file cannot be decoded or has no audio track."""
    import numpy as np

    try:
        r = subprocess.run(decode_command(src), capture_output=True)
    except FileNotFoundError as e:
        raise RuntimeError(f"FFmpeg was not found ({e.filename}): install FFmpeg and put it on PATH") from e
    if r.returncode != 0:
        msg = r.stderr.decode("utf-8", "replace").strip()[-600:]
        raise RuntimeError(f"FFmpeg could not decode the audio of {src}: {msg or 'unknown error'}")
    return np.frombuffer(r.stdout, dtype=np.float32)      # read-only view, no copy: the workers only read it
