"""Use case: graphics that follow the voice. The spec each graphic is drawn with gets the second its items are said
(`times`: domain/anchors.py) and, when its template asks for it (Scene.hears), the words that are heard while it is seen
(`heard`). Nothing of this is written in plan.json: with another take, or a pause made shorter, it is worked out again.
"""
from __future__ import annotations

from ..domain.anchors import item_seconds, items_of
from ..domain.cutaways import Cutaway, sentence_spans
from ..domain.explainer import script_settings, subtitle_analyses
from ..domain.graphics.lands import lands
from ..domain.graphics.scene import TEMPLATES
from ..domain.models import PlanError
from ..domain.text_layout import spoken_words
from ..domain.timeline import Timeline


def anchored(cfg: dict) -> bool:
    """script.anchor_graphics; unless it says something, only the explainer recipe does it."""
    asked = script_settings(cfg).get("anchor_graphics")
    return bool(cfg.get("explainer")) if asked is None else str(asked).strip().lower() not in ("false", "no", "off", "0", "")


def hears(spec: dict) -> bool:
    cls = TEMPLATES.get(str(spec.get("template") or "").lower())
    return cls is not None and bool(getattr(cls, "hears", False))


def told(spec: dict, start: float, end: float, words: list[dict], cfg: dict, since: float | None = None) -> dict:
    """The spec of a graphic seen from `start` to `end` with what the voice says in it; the same object when that is nothing.
    words: all those of the video (text_layout.spoken_words). since: from when what is said is about it, when that is
    before it is seen. What the user wrote wins."""
    new = {}
    if spec.get("times") is None and anchored(cfg):
        first = start if since is None else min(since, start)            # (a word it comes in on is heard in it)
        times = item_seconds(spec, [[w["word"], w["start"] - start, w["end"] - start] for w in words
                                    if (w["start"] >= first - 0.02 or w["end"] > first + 0.02) and w["start"] < end], str(cfg.get("language") or "es"))
        if times:
            new["times"] = times
    if hears(spec) and spec.get("heard") is None:
        new["heard"] = [[w["word"], round(max(w["start"] - start, 0.0), 3), round(min(w["end"], end) - start, 3)] for w in words
                        if w["end"] > start + 0.02 and w["start"] < end]
    return {**spec, **new} if new else spec


def voice_words(cfg: dict, plan: dict, tl: Timeline, analyses: list[dict] | None) -> list[dict]:
    """What is said in the video, in its own seconds: the script's words where there is a script, else what was heard."""
    script = {**script_settings(cfg), "subtitles": "script"}
    known = [a or {} for a in analyses or []]
    return spoken_words(subtitle_analyses(plan, known, {**cfg, "script": script}), tl)


def follow_voice(cfg: dict, plan: dict, tl: Timeline, placed: list[Cutaway], analyses: list[dict] | None,
                 shots: dict[int, dict], specs: dict[int, dict]) -> tuple[dict[int, dict], dict[int, dict]]:
    """(shots, specs) of `cutaways.graphic_specs`, each with what the voice says while it is on screen."""
    if not analyses or not (anchored(cfg) or any(map(hears, [*shots.values(), *specs.values()]))):
        return shots, specs
    words = voice_words(cfg, plan, tl, analyses)
    spans = sentence_spans(plan, tl)
    clips = {k.index: k for k in tl}
    cuts = {c.index: c for c in placed}
    return ({i: told(spec, clips[i].out_start, clips[i].out_end, words, cfg) if i in clips else spec for i, spec in shots.items()},
            {i: told(spec, cuts[i].start, cuts[i].end, words, cfg, spans.get(cuts[i].sentences[0], (None,))[0] if cuts[i].sentences else None)
             for i, spec in specs.items()})


# ── for the report: nothing is drawn ─────────────────────────────────────────
LONG, STILL = 4.0, 2.5      # a graphic at least this long with nothing new for longer than this is worth a look


def quiet_stretch(spec: dict, length: float) -> tuple[float, float] | None:
    """The longest part of a graphic, in its own seconds, in which none of its items comes in, when it is too long."""
    n = len(items_of(spec))
    try:
        at = lands(spec, n, length, str(spec.get("template"))) if n and length >= LONG else None
    except PlanError:                                    # wrong times: said when it is drawn
        return None
    if not at:
        return None
    marks = [0.0, *at, length]
    a, b = max(zip(marks, marks[1:], strict=False), key=lambda ab: ab[1] - ab[0])
    return (a, b) if b - a > STILL else None


def voice_report(cfg: dict, plan: dict, tl: Timeline, placed: list[Cutaway]) -> dict | None:
    """Which graphics follow the voice, and the ones with a long part where nothing new comes in: {"follow": […], "own_pace":
    […], "still": […]}, from the words of the script in the plan. None when there is none, or no graphic could."""
    sources = [s["source"] for s in plan.get("sentences") or [] if isinstance(s, dict) and isinstance(s.get("source"), int)]
    graphics = [c for c in placed if c.kind == "graphic" and items_of(c.spec)]
    if not graphics or not sources or not anchored(cfg):
        return None
    specs = follow_voice(cfg, plan, tl, graphics, [{}] * (max(sources) + 1), {}, {c.index: c.spec for c in graphics})[1]
    out: dict = {"follow": [], "own_pace": [], "still": []}
    for c in graphics:
        spec = specs.get(c.index, c.spec)
        out["follow" if spec.get("times") is not None else "own_pace"].append({"n": c.index, "what": c.label, "start": c.start})
        quiet = quiet_stretch(spec, c.end - c.start)
        if quiet:
            out["still"].append({"n": c.index, "what": c.label, "start": c.start, "from": round(quiet[0], 1), "to": round(quiet[1], 1)})
    return out
