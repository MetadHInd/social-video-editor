"""When each item of a graphic can be read: the seconds in its `times`.

`times` has one entry for each item, in the order of the data. "-" (or None) leaves that one to the template, which puts
it in order between its neighbours. An item is read AT its time: it starts to come in up to LEAD seconds before. None
goes back, and none is later than REST seconds before the end. Without `times` nothing here applies, and each template
keeps its own pace.
"""
from __future__ import annotations

import math

from ..models import PlanError
from . import motion
from .spec import number, split_list

LEAD = 0.35            # seconds an item takes to come in: they end at its time
REST = 0.6             # seconds the last one is on screen, at least
STEP = 0.9             # seconds between items nobody gave a time to, when there is room
DRAWN, ARRIVES, SEEN = 0.25, 0.1, 0.15   # a line that is drawn: it takes DRAWN to go to a point and gets there ARRIVES
#                                          before its time; what the point says starts to print SEEN before
OPEN = ("", "-", "–", "none")            # an entry that says: the template decides


def entries(value) -> list:
    """What is written in `times`, one by one; None for the ones left to the template."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [value]
    given = list(value) if isinstance(value, (list, tuple)) else split_list(value)
    return [None if v is None or str(v).strip().lower() in OPEN else v for v in given]


def seconds_of(value, name: str, key: str = "times") -> list[float | None]:
    """The seconds written in `times`; None for the ones left to the template."""
    out: list[float | None] = []
    for v in entries(value):
        at = None if v is None else number(v)
        if v is not None and (at is None or not math.isfinite(at)):
            raise PlanError(f"Graphic '{name}': {key} must be seconds, not {v!r} (\"-\" = the graphic decides)")
        out.append(at)
    return out


def between(known: list[float | None], last: float, step: float = STEP) -> list[float]:
    """The times that are missing, evenly between the ones before and after them; after the last known one, every
    `step` seconds or as near as it takes to end by `last`."""
    n, out = len(known), list(known)
    told = [i for i, v in enumerate(known) if v is not None]
    for a, b in zip([-1, *told], [*told, n], strict=False):
        gaps = b - a
        if gaps < 2:
            continue
        low = out[a] if a >= 0 else 0.0
        pace = (out[b] - low) / gaps if b < n else min(step, max(last - low, 0.0) / max(gaps - 1, 1))
        for i in range(a + 1, b):
            out[i] = low + (i - a) * pace
    return out


def lands(spec: dict, n: int, dur: float, name: str, what: str = "items", gap: float = 0.0) -> list[float] | None:
    """When each of the n items is read, `gap` seconds apart at least; None when `times` says nothing."""
    given = seconds_of(spec.get("times"), name)
    if all(v is None for v in given):
        return None
    if len(given) > n:
        raise PlanError(f"Graphic '{name}': {len(given)} times for {n} {what}: write one for each, in their order (\"-\" = the graphic decides)")
    given += [None] * (n - len(given))
    last, top = max(dur - REST, 0.0), 0.0
    for i, v in enumerate(given):                                         # in order, and in time to be seen
        if v is not None:
            top = given[i] = min(max(v, top, 0.0), last)
    out = between(given, last)
    gap = min(gap, last / max(n - 1, 1))
    for i in range(1, n):
        out[i] = max(out[i], out[i - 1] + gap)
    for i in range(n):
        out[i] = min(out[i], last - (n - 1 - i) * gap)
    return out


def reached(told: list[float], t: float) -> float:
    """How many stretches of a line are drawn at `t`, when each point has its time: it waits at each one, and goes to
    the next just before that one is said."""
    done = 0.0
    for before, at in zip(told, told[1:], strict=False):
        end = at - ARRIVES
        start = max(before - ARRIVES, end - DRAWN)
        if t <= start:
            break
        done += motion.ease_in_out(motion.progress(t, start, end - start))
    return done


__all__ = ["ARRIVES", "DRAWN", "LEAD", "OPEN", "REST", "SEEN", "between", "entries", "lands", "reached", "seconds_of"]
