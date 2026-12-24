"""Transition catalog (how a shot ENTERS).

Each transition has a default duration, says whether that duration is fixed (ignores
`transitions.duration` from the recipe) and which sound effect accompanies it.
`transitions.<name>_duration` (e.g. `fade_duration: 1.0`) overrides the duration of one transition,
fixed or not. The soft_* variants (no sound, 0.8 s) are meant for photo slideshows.
How it is drawn (FFmpeg xfade name) lives in the FFmpeg adapter.
To add a new one: add it here and in adapters/ffmpeg/filters.py:XFADE.

The `drawn` ones connect a picture with the next one and are painted by the engine itself: where things go is
in transition_motion.py, the pixels in adapters/opencv/transition_painter.py. They also join the full-frame
cutaways (changes.py), which take these and the soft dissolves (CUTAWAY_NAMES).
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import UserError
from .timebase import DEFAULT_FPS, frames


@dataclass(frozen=True)
class Transition:
    name: str
    duration: float          # default duration in seconds (0 = hard cut)
    fixed: bool = False      # True = always its own duration
    sound: str | None = None  # sound effect played with it
    drawn: bool = False      # painted by the engine from the two pictures (transition_motion.py), not by an FFmpeg filter

    @property
    def is_cut(self) -> bool:
        return self.duration <= 0


TRANSITIONS: dict[str, Transition] = {t.name: t for t in (
    Transition("cut", 0.0),
    Transition("fade", 0.35, fixed=True),
    Transition("soft_cut", 0.12, fixed=True),     # near-invisible crossfade: shortened pauses in speech
    Transition("dissolve", 0.2, fixed=True),      # short crossfade: the explainer's cuts between sentences
    Transition("fade_black", 0.4, fixed=True),
    Transition("flash", 0.18, sound="flash"),
    Transition("zoom", 0.25, sound="whoosh"),
    Transition("whip", 0.22, sound="whoosh"),
    Transition("slide_up", 0.22, sound="whoosh"),
    Transition("slide_left", 0.22, sound="whoosh"),
    Transition("circle", 0.35, fixed=True, sound="whoosh"),
    Transition("pixel", 0.3, fixed=True),
    Transition("blur", 0.3, fixed=True),
    Transition("radial", 0.3, fixed=True, sound="whoosh"),
    Transition("curtain", 0.3, fixed=True, sound="whoosh"),
    Transition("soft_slide", 0.8, fixed=True),
    Transition("soft_zoom", 0.8, fixed=True),
    Transition("wipe_circle", 0.7, fixed=True, sound="whoosh", drawn=True),   # a circle opens from a point
    Transition("crystal", 0.9, fixed=True, sound="flash", drawn=True),        # it breaks into facets that slide away
    Transition("through", 0.8, fixed=True, sound="whoosh", drawn=True),       # into a screen or area of the picture
    Transition("out_of", 0.8, fixed=True, sound="whoosh", drawn=True),        # back out of it
    Transition("follow", 0.9, fixed=True, sound="whoosh", drawn=True),        # the camera goes after a dot that leaves
    Transition("glide", 0.7, fixed=True, sound="whoosh", drawn=True),         # the camera slides to what is next to it
)}
DRAWN = tuple(t.name for t in TRANSITIONS.values() if t.drawn)
DISSOLVES = ("dissolve", "fade", "soft_cut")
CUTAWAY_NAMES = ("cut", *DISSOLVES, *DRAWN)      # how a full-frame cutaway may come in or go


def get_transition(name: str) -> Transition:
    if name not in TRANSITIONS:
        raise UserError(f"Unknown transition '{name}'. Options: {', '.join(TRANSITIONS)}")
    return TRANSITIONS[name]


def entry_overlap(name: str, dur: float, prev_dur: float | None, cfg: dict, fps: int = DEFAULT_FPS) -> float:
    """Seconds a shot entering with transition `name` overlaps the previous shot (whole frames).

    At most half of either shot; 0 for the first shot (prev_dur None) and for hard cuts.
    """
    if prev_dur is None:
        return 0.0
    return frames(min(transition_duration(name, cfg), dur / 2, prev_dur / 2), fps)


def transition_duration(name: str, cfg: dict) -> float:
    t = get_transition(name)
    if t.is_cut:
        return 0.0
    tc = cfg.get("transitions", {}) or {}
    own = tc.get(f"{name}_duration")
    if own is not None:                   # e.g. transitions.fade_duration: 1.0
        return max(float(own), 0.0)
    if t.fixed:
        return t.duration
    return float(tc.get("duration", t.duration))
