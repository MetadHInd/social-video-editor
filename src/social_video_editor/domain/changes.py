"""How the full-frame cutaways come in and go: the changes of picture over the voice.

In the plan, on a cutaway (all optional):

    "transition": "crystal"            how it comes in (transitions.CUTAWAY_NAMES)
    "transition_out": "wipe_circle"    how it goes, when the main track comes back after it
    "transition_at": "0.5, 0.3"        the point it opens from, or "x, y, width, height": the area to travel into or
                                       come out of; shares of the frame (default: what the graphic itself says)

Only the picture changes: a change is painted over the beginning of what comes in (or the end of what goes), so
the voice, the length of the video and the moment every graphic starts are the same with any of them. A cutaway
without these keys keeps the plain dissolve of `script.cutaway_fade`, as always.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .cutaways import Cutaway
from .models import PlanError
from .transition_motion import BESIDE, LEAST_SECONDS, WORDS_COME, WORDS_GONE
from .transitions import CUTAWAY_NAMES, DISSOLVES, get_transition, transition_duration

KEYS = ("transition", "transition_out", "transition_at")
SHARE = 1 / 3               # a change takes at most this share of either cutaway


@dataclass(frozen=True)
class Change:
    """One drawn transition: `n` frames of the video from frame `first` on, between the cutaways `before` and
    `after` (their position in the plan; None: the main track)."""

    name: str
    first: int
    n: int
    before: int | None
    after: int | None
    at: tuple[float, ...] | None = None


@dataclass
class Changes:
    drawn: list[Change] = field(default_factory=list)
    soft: dict[int, dict] = field(default_factory=dict)       # cutaway → {"in", "out"}: seconds of its own dissolves
    tails: dict[int, int] = field(default_factory=dict)       # cutaway → frames it goes on living after its end
    hushed: dict[int, float] = field(default_factory=dict)    # cutaway → seconds after its end its words are gone
    beside: set[int] = field(default_factory=set)             # …and the next one comes in next to it, not over it
    waits: dict[int, float] = field(default_factory=dict)     # cutaway → second its own words start to come in
    warnings: list[str] = field(default_factory=list)


def transition_of(cutaway: dict, key: str, index: int) -> str | None:
    """The transition written on a cutaway, checked; None when it says nothing."""
    value = cutaway.get(key)
    if value in (None, ""):
        return None
    name = str(value).strip().lower()
    if name not in CUTAWAY_NAMES:
        raise PlanError(f"Cutaway {index}: {key} '{value}' does not exist or is not for cutaways. "
                        f"Options: {', '.join(CUTAWAY_NAMES)}")
    return name


def place_of(value, where: str) -> tuple[float, ...] | None:
    """`transition_at`: a point (x, y) or an area (x, y, width, height) in shares of the frame."""
    if value in (None, ""):
        return None
    parts = value.replace(";", ",").split(",") if isinstance(value, str) else value
    try:
        at = tuple(float(v) for v in parts)
    except (TypeError, ValueError):
        at = ()
    if len(at) not in (2, 4) or not all(0 <= v <= 1 for v in at) or len(at) == 4 and min(at[2:]) <= 0:
        raise PlanError(f"{where}: transition_at must be \"x, y\" or \"x, y, width, height\", each from 0 to 1 "
                        f"(shares of the frame), not {value!r}")
    return at


def shown(placed: list[Cutaway]) -> list[Cutaway]:
    """The cutaways that cover the frame, in order (a b-roll with no clip yet covers nothing)."""
    return sorted((c for c in placed if not c.overlay and (c.kind != "broll" or c.spec.get("file"))),
                  key=lambda c: (c.start, c.index))


def follows(a: Cutaway, b: Cutaway, fps: int) -> bool:
    """Whether b starts where a ends: nothing of the main track is seen between them."""
    return abs(b.start - a.end) <= 0.5 / fps


def find(placed: list[Cutaway], entries: list[dict], cfg: dict, fps: int, total: float,
         busy: Sequence[tuple[int, int]] = ()) -> Changes:
    """Every change the plan asks for, from where its cutaways ended up. busy: the frames (first, end) in which the
    shots of the main track change with a drawn transition: a cutaway coming from it or giving way to it just then
    dissolves over that change (two drawn at once would not show the same picture under them)."""
    out, row = Changes(), shown(placed)
    fade = float((cfg.get("script") or {}).get("cutaway_fade") or 0)

    def seconds(name: str) -> float:
        own = (cfg.get("transitions") or {}).get(f"{name}_duration")
        return fade if name == "dissolve" and own is None and fade > 0 else transition_duration(name, cfg)

    def crossed(first: float, end: float) -> bool:
        return any(a < end and b > first for a, b in busy)

    for k, c in enumerate(row):
        entry, length = entries[c.index], c.end - c.start
        before = row[k - 1] if k and follows(row[k - 1], c, fps) else None
        after = row[k + 1] if k + 1 < len(row) and follows(c, row[k + 1], fps) else None
        at = place_of(entry.get("transition_at"), f"Cutaway {c.index}")
        name, leaving = transition_of(entry, "transition", c.index), transition_of(entry, "transition_out", c.index)
        if name and c.start > 0.5 / fps:
            room = min(length, before.end - before.start if before else length) * SHARE
            d = min(seconds(name), room)
            n = _drawn(out, name, d, c, fps, c.pip or before is not None and before.pip,
                       before is None and crossed(round(c.start * fps), round((c.start + d) * fps)))
            if n:
                out.drawn.append(Change(name, round(c.start * fps), n, before.index if before else None, c.index, at))
            d = 0.0 if n or name == "cut" else d if name in DISSOLVES else min(seconds("dissolve"), room)
            out.soft.setdefault(c.index, {})["in"] = d
            if before is not None and name != "cut":
                out.tails[before.index] = n or int(d * fps + 0.5) + 1
                if before.kind == "graphic" and (c.kind == "graphic" or n and name == "through"):     # (it goes into a screen: empty)
                    out.hushed[before.index] = WORDS_GONE * n / fps
                    if n and name in BESIDE:
                        out.beside.add(before.index)
            if n and name == "out_of" and c.kind == "graphic":
                out.waits[c.index] = WORDS_COME * n / fps
        if leaving and after is None and c.end < total - 0.5 / fps:
            d = min(seconds(leaving), length * SHARE)
            n = _drawn(out, leaving, d, c, fps, c.pip, crossed(round((c.end - d) * fps), round(c.end * fps)))
            if n:
                out.drawn.append(Change(leaving, round(c.end * fps) - n, n, c.index, None, at))
                if c.kind == "graphic" and leaving == "through":
                    out.hushed[c.index] = (WORDS_GONE - 1) * n / fps
            d = 0.0 if n or leaving == "cut" else d if leaving in DISSOLVES else seconds("dissolve")
            out.soft.setdefault(c.index, {})["out"] = d
    return out


def _drawn(out: Changes, name: str, d: float, c: Cutaway, fps: int, window: bool, crossed: bool) -> int:
    """Frames of a drawn transition, or 0: a dissolve (or a cut) does instead."""
    if not get_transition(name).drawn:
        return 0
    if window or crossed or d < LEAST_SECONDS - 1e-6:
        why = ("the presenter's window is on screen" if window else "the shots under it change with their own transition just then"
               if crossed else f"only {d:.1f} s for it")
        out.warnings.append(f"cutaway {c.index} ({c.label}): no {name} ({why}); a dissolve instead")
        return 0
    return max(round(d * fps), 2)
