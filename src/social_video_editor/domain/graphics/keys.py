"""The keys of a graphic nobody reads: a misspelled one used to be ignored without a word.

`misspelled(spec)` compares the keys of a graphic with those its template knows and those any shot, cutaway or cue
may carry. What it cannot know (the keys of a template from a pack) it only reports when it looks like a slip.
"""
from __future__ import annotations

import difflib

from .scene import TEMPLATES

# what any graphic, or the shot / cutaway / cue that holds it, may say
SHARED = frozenset("""template dur duration caption color camera camera_amount
    type source start end speed role transition effects beats continuous search from_shot from_shots background_from text tilt columns
    focus_x focus_y volume_db mute freeze note score peak voice group motion motion_amount auto_tone subdivision
    transition_out transition_at item_times said_at
    at_sentence until_sentence from_word fit said query_local query_lang fallback seconds file query backdrop backdrop_query pip brand framing clip_start
    around before heard
    times fps sound sounds sfx id name_id layer z""".split())
KEYS = {
    "title": "text kicker icon", "bars": "data unit prefix title source highlight icon max times",
    "number": "value label unit prefix sub source icon from count times", "product_card": "name image specs price source icon",
    "headline": "text outlet date highlight icon", "list": "items title marks icon times", "diagram": "nodes icons edges title layout source times",
    "line_chart": "data data2 series unit prefix title source highlight min max times", "versus": "left right rows icons title source times",
    "code": "lines text lang prompt output highlight result file title becomes becomes_at", "screen": "image focus_x focus_y zoom frame url label title source",
    "lower_third": "text kicker", "callouts": "items times icons link", "bullets": "items times", "pip_frame": "rect label",
    "map": "from to via places route distance unit highlight zoom title label source kicker times",
    "scene": "subject action target text kicker icon icons",
    "device": "image device clip_start area area_at taps image2 device2 clip_start2 label title kicker source",
    "stamps": "items marks icons times title kicker source",
    "flip_counter": "to from step prefix unit label times icon title kicker source",
    "options": "items highlight at icons title kicker source", "pile": "items total label look icons times title kicker source",
    "morph": "items icons times title kicker source", "sketch": "subject icon items icons times title kicker source",
    "radar": "items hub hub_icon icons times title kicker source", "kinetic_title": "text highlight times kicker source",
}


def misspelled(spec: dict) -> list[tuple[str, str | None]]:
    """(key, the one it was probably meant to be) for every key of a graphic that nothing reads. The second is None
    when no key looks like it."""
    name = str(spec.get("template") or "").lower()
    cls = TEMPLATES.get(name)
    own = set(KEYS.get(name, "").split()) | set(getattr(cls, "keys", ()) or ())
    known = own | SHARED
    ours = name in KEYS and cls is not None and cls.__module__.startswith(__package__)       # else: a pack's, with keys of its own
    out = []
    for key in spec:
        key = str(key)
        if key.startswith("_") or key in known:
            continue
        near = difflib.get_close_matches(key, sorted(own) + ["dur", "duration", "caption", "color", "camera", "times"], 1, 0.72)
        if near or ours:
            out.append((key, near[0] if near else None))
    return out


def complaint(spec: dict, key: str, meant: str | None) -> str:
    name = str(spec.get("template") or "").lower()
    if meant:
        return f"Graphic '{name}': unknown key '{key}'. Did you mean '{meant}'?"
    options = ", ".join(sorted({*KEYS.get(name, "").split(), "dur", "caption", "color", "camera"}))
    return f"Graphic '{name}': unknown key '{key}', it does nothing. Options: {options}"
