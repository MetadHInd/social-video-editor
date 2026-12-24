"""Time helpers: frame rounding, mm:ss formatting and the seconds of a sheet of frames."""
from __future__ import annotations

import math

from .models import UserError

DEFAULT_FPS = 30


def frames(sec: float, fps: int = DEFAULT_FPS) -> float:
    """Round to whole frames (avoids drift at the joins)."""
    return round(sec * fps) / fps


def mmss(sec: float) -> str:
    m, s = divmod(max(sec, 0), 60)
    return f"{int(m):02d}:{s:05.2f}"


MAX_FRAMES = 90             # frames of `sve thumbs --video`: a few sheets, still readable
DEFAULT_FRAMES = 24         # about this many when neither --at nor --every is given


def frame_times(duration: float, at: str | list | None = None, every: float | None = None,
                start: float | None = None, end: float | None = None) -> list[float]:
    """The seconds to look at in a video whose picture lasts `duration` seconds: those in `at` ("1,2.5,4"), or one every
    `every` seconds from `start` to `end` (default: about DEFAULT_FRAMES over all of it). UserError for a
    second outside the video or more than MAX_FRAMES frames."""
    if at is not None:
        if every is not None or start is not None or end is not None:
            raise UserError("--at gives the exact seconds: use it without --every, --start and --end")
        times = [_second(x, "--at", duration) for x in (at.replace(";", ",").split(",") if isinstance(at, str) else at)
                 if str(x).strip()]
        if not times:
            raise UserError("--at needs at least one second, e.g. --at 1,2.5,4")
        if len(times) > MAX_FRAMES:
            raise UserError(f"--at asks for {len(times)} frames; at most {MAX_FRAMES} in one go")
        return times
    a = 0.0 if start is None else _second(start, "--start", duration)
    b = duration if end is None else _second(end, "--end", duration)
    if b <= a:
        raise UserError(f"--end ({b:g} s) must be after --start ({a:g} s)")
    if every is None:
        step = (b - a) / DEFAULT_FRAMES
        every = max(math.ceil(step), 1.0) if step > 0.5 else 0.5
    elif not (math.isfinite(every) and every > 0):
        raise UserError(f"--every {every:g}: write a number of seconds above 0")
    n = max(math.ceil((b - a) / every - 1e-6), 1)
    if n > MAX_FRAMES:
        raise UserError(f"--every {every:g} makes {n} frames; at most {MAX_FRAMES}: use --every "
                        f"{math.ceil((b - a) / MAX_FRAMES * 100) / 100:g} or more, or a part (--start, --end)")
    return [round(a + i * every, 3) for i in range(n)]


def _second(value, flag: str, duration: float) -> float:
    try:
        t = float(value)
    except (TypeError, ValueError):
        raise UserError(f"{flag}: {str(value).strip()!r} is not a second; write a number such as 2.5") from None
    if not 0 <= t <= duration + 0.005:                       # a rounded length is still the end of the video
        raise UserError(f"{flag}: {t:g} s is outside the video, whose picture lasts {duration:.2f} s")
    return min(t, duration)
