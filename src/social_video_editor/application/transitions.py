"""Use case: the transitions the engine draws (domain/transitions.DRAWN), between the shots of the main track and
between the full-frame cutaways over it. Each one is a short silent clip of its own (cached, like any segment) laid
over the two pictures it joins; the sound, the lengths and every start stay as they were.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from ..domain import changes as ch
from ..domain import pip as pip_window
from ..domain import transition_motion as tm
from ..domain.cutaways import Cutaway
from ..domain.graphics.links import READ, WORDS_FADE, OnFrame, color_of, read_until, square_corners
from ..domain.graphics.scene import Scene
from ..domain.models import PlanError
from ..domain.timeline import Clip, Timeline
from ..domain.transitions import get_transition
from ..log import log
from .services import Services

VERSION = 5                 # change it when a transition is drawn differently: the cached ones are drawn again
WORDS_VERSION = 2           # …and this one when what goes with the words of a graphic does
Side = tuple[Scene | None, float]            # a graphic beside a change, and the second of it that is on screen just then
STEP = 0.2                  # seconds between the places of a moving screen that are looked up…
EVEN = 0.25                 # …and pixels it may be off half way between two of them before that one is looked up too
EASED = 0.12                # seconds a sound comes before the change it goes with (a whoosh peaks late)


def visible(clip: Clip) -> bool:
    """Whether a shot of the main track enters with a drawn transition long enough to be seen for what it is (a
    shorter one stays the plain dissolve that is under it)."""
    return get_transition(clip.piece.transition).drawn and clip.overlap >= tm.LEAST_SECONDS - 1e-6


def busy(tl: Timeline, fps: int) -> list[tuple[int, int]]:
    """The frames (first, end) of the video in which its shots change with a drawn transition."""
    starts = [(round(c.out_start * fps), round(c.overlap * fps)) for c in tl.clips[1:] if visible(c)]
    return [(first, first + n) for first, n in starts]


def last_words(n: int, tail: int, hushed: float | None) -> int:
    """The last frame a graphic of n frames may still show its words in, when its last item landed late: a drawn change
    keeps both pictures apart, so they may last into its tail; over a dissolve (hushed 0) two titles would cross."""
    return n + tail if hushed else n


def words_of(scene: Scene, until: float | None, end: float, beside: bool = False, wait: Wait | None = None,
             rest: float | None = None) -> dict:
    """Tells a graphic when its words go (until: they are gone at that second, or later when they would not have been
    read; end: the last second it is seen) and when they come in (wait: `words_since`): so
    late, or earlier when they would not be whole for READ seconds before they go (rest: the second something else starts to
    come over a graphic whose words stay; default: `end`) → what that adds to the key of its cached clip."""
    if until is not None:
        scene.words_until, scene.figures_stay = read_until(until, scene, end), beside
    if wait is not None:
        until_whole = scene.words_until - WORDS_FADE if scene.words_until is not None else end if rest is None else rest
        since = min(wait.since, max(until_whole - READ - WORDS_FADE, wait.least))
        scene.words_from = since if since > -WORDS_FADE + 1e-6 else None
    if scene.words_until is None and scene.words_from is None:
        return {}
    return {"words": [scene.words_until, scene.words_from, scene.figures_stay, WORDS_VERSION]}


def screen_of(name: str, at: tuple[float, ...] | None, old: Side, new: Side, W: int, H: int,
              on_frame: Callable[[Scene], OnFrame] = OnFrame) -> tm.Box | None:
    """What `through` goes into and `out_of` comes out of, in pixels. at: `transition_at` of the plan, which wins. old,
    new: the graphic on each side and the second of it that is on screen where the change touches it."""
    if at and len(at) == 4:
        return at[0] * W, at[1] * H, (at[0] + at[2]) * W, (at[1] + at[3]) * H
    scene, t = old if name == "through" else new
    return None if scene is None else on_frame(scene).box(scene.portal(t), t)


class Wait(NamedTuple):
    """When the words of a graphic that comes in may start to be seen."""

    since: float                # the second they had better
    least: float                # the one they never come before, however little time there is (-WORDS_FADE: they are there at once)


def track_of(scene: Scene, place: OnFrame, start: float, n: int, fps: float, area: tm.Box, W: int, H: int,
             back: bool) -> tuple[tuple[tm.Point, ...], ...]:
    """The corners of that screen in each of the n frames of the change, from the second `start` of the graphic on: it goes
    on moving while the camera is so close to it. They are looked up every STEP seconds, and in between where it does not
    move evenly (a device that lands). back: `area` is where it is at the end, not at the start (steady)."""
    known: dict[int, tuple[tm.Point, ...] | None] = {}

    def look(k: int) -> tuple[tm.Point, ...] | None:
        if k not in known:
            t = start + k / fps
            corners = tm.four_corners(scene.portal_corners(t))
            if corners is None:
                box = place.box(scene.portal(t), t)
                known[k] = tm.four_corners(tm.upright(box)) if box else None
            else:
                known[k] = tm.four_corners(place.corners(corners, t))
        return known[k]

    def fill(a: int, b: int) -> None:
        if b - a < 2:
            return
        m = (a + b) // 2
        q, r, real = look(a), look(b), look(m)
        if None not in (q, r, real):
            def between(k: int) -> tuple[tm.Point, ...]:
                w = (k - a) / (b - a)
                return tuple((x + (u - x) * w, y + (v - y) * w) for (x, y), (u, v) in zip(q, r))
            if max(abs(u - v) for c, e in zip(between(m), real) for u, v in zip(c, e)) <= EVEN:
                known.update({k: between(k) for k in range(a + 1, b) if k not in known})
                return
        fill(a, m)
        fill(m, b)

    step, last = max(round(STEP * fps), 1), max(n - 1, 0)
    stops = [*range(0, last, step), last]
    look(last)
    for a, b in zip(stops, stops[1:]):
        fill(a, b)
    return tm.steady([known[k] for k in range(last + 1)], area, W, H, back)


def words_since(name: str, seconds: float, at: tuple[float, ...] | None, old: Side, scene: Scene, W: int, H: int) -> Wait | None:
    """When the words of a graphic start to come in, when it comes in with a drawn transition of `seconds`; None: they are
    there from the start."""
    if name not in ("through", "out_of"):
        return None
    share = tm.words_wait(name, screen_of(name, at, old, (scene, seconds), W, H), W, H)
    if share is None:
        return None
    anyway = tm.words_anyway(name, W, H)
    return Wait(seconds * share, -WORDS_FADE if anyway is None else seconds * anyway)


def shot_words(scene: Scene, tl: Timeline, index: int, W: int, H: int, build: Callable[[int], Scene | None]) -> dict:
    """The same (words_of) for a graphic shot of the main track, from the drawn transitions on both sides of it.
    build(index): the graphic of another shot, None when it is not one."""
    clip, after = tl[index], tl[index + 1] if index + 1 < len(tl) else None
    until, beside, wait = None, False, None
    if after is not None and visible(after) and (after.piece.kind == "graphic" or after.piece.transition == "through"):
        until, beside = clip.dur - after.overlap * (1 - tm.WORDS_GONE), after.piece.transition in tm.BESIDE
    if index and visible(clip):
        name, old = clip.piece.transition, tl[index - 1]
        before = build(index - 1) if name == "through" else None
        at = ch.place_of(clip.data.get("transition_at"), f"Shot {index}")
        wait = words_since(name, clip.overlap, at, (before, old.dur - clip.overlap), scene, W, H)
    return words_of(scene, until, clip.dur, beside, wait, clip.dur - (after.overlap if after is not None else 0.0))


class Joiner:
    """Draws the changes of one render. scenes: the graphic of each shot / cutaway that has one, once built."""

    def __init__(self, svc: Services, cfg: dict, tl: Timeline, W: int, H: int, cache: Path, infos: list[dict] | None = None,
                 analyses: list[dict] | None = None):
        self.svc, self.cfg, self.tl, self.W, self.H, self.cache = svc, cfg, tl, W, H, cache
        self.infos, self.analyses = infos, analyses
        self.fps = int(cfg["output"]["fps"])
        self._places: dict[int, OnFrame] = {}

    # ── the shots of the main track ──────────────────────────────────────────
    def between_shots(self, segments: list[Path], scenes: dict[int, Scene]) -> list[dict]:
        """The drawn transitions of the shots, for compose's list of pictures laid over the video. They go under
        every cutaway."""
        out = []
        for clip in self.tl.clips[1:]:
            name = clip.piece.transition
            if not visible(clip):
                continue
            old, n = self.tl[clip.index - 1], round(clip.overlap * self.fps)
            leaving = round(old.dur * self.fps) - n
            at = ch.place_of(clip.data.get("transition_at"), f"Shot {clip.index}")
            marks = self._marks(name, at, (scenes.get(old.index), leaving / self.fps), (scenes.get(clip.index), n / self.fps),
                                self._face(old))
            file = self._draw(name, {"file": segments[old.index], "first": leaving}, {"file": segments[clip.index], "first": 0},
                              n, marks, f"shots {old.index + 1}–{clip.index + 1}")
            first = round(clip.out_start * self.fps)
            out.append({"file": file, "start": first / self.fps, "end": (first + n) / self.fps, "alpha": False})
        return out

    # ── the cutaways ─────────────────────────────────────────────────────────
    def between_cutaways(self, found: ch.Changes, placed: list[Cutaway], files: dict[int, Path], scenes: dict[int, Scene],
                         segments: list[Path] | None) -> list[dict]:
        """The drawn changes of the cutaways, for compose's list."""
        by, out = {c.index: c for c in placed}, []
        for c in found.drawn:
            if any(i is not None and i not in files for i in (c.before, c.after)):
                continue                                         # one of them was left out of the video
            old, new = by.get(c.before), by.get(c.after)
            if (old is None or new is None) and not segments:
                continue
            start = c.first / self.fps
            leaving = round((start - old.start) * self.fps) if old else 0
            before = {"file": files[c.before], "first": leaving} if old else self._main(c.first, c.n, segments)
            after = {"file": files[c.after], "first": 0} if new else self._main(c.first, c.n, segments)
            marks = self._marks(c.name, c.at, (scenes.get(c.before), leaving / self.fps), (scenes.get(c.after), c.n / self.fps),
                                None if old else self._face(self._clip_at(start)))
            label = " → ".join(x.label if x else "main track" for x in (old, new))
            file = self._draw(c.name, before, after, c.n, marks, label)
            out.append({"file": file, "start": start, "end": (c.first + c.n) / self.fps, "alpha": False})
        return out

    def _clip_at(self, t: float) -> Clip:
        return next((c for c in self.tl if c.out_start <= t < c.out_end), self.tl[len(self.tl) - 1])

    def _main(self, first: int, n: int, segments: list[Path]) -> dict:
        """The n frames of the main track from frame `first` on: read from its shot, or from the shots that meet there,
        joined the same way as in the video."""
        a, b = first / self.fps, (first + n) / self.fps
        near = [c for c in self.tl if c.out_end > a + 1e-6 and c.out_start < b - 1e-6]
        near = near or [self.tl[len(self.tl) - 1]]
        skip = first - round(near[0].out_start * self.fps)
        if len(near) == 1:
            return {"file": segments[near[0].index], "first": skip}
        joined = [{"dur": c.dur, "overlap": c.overlap if k else 0.0, "transition": c.piece.transition if k else "cut"}
                  for k, c in enumerate(near)]
        return {"segments": joined, "files": [segments[c.index] for c in near], "first": skip}

    # ── what a transition starts from ────────────────────────────────────────
    def _on_frame(self, scene: Scene) -> OnFrame:
        if id(scene) not in self._places:
            self._places[id(scene)] = OnFrame(scene)
        return self._places[id(scene)]

    def _marks(self, name: str, at: tuple[float, ...] | None, old: Side, new: Side, face: tuple[float, float] | None) -> tm.Marks:
        """at, old, new: as in screen_of; the change lasts as long as the next picture has been on screen (new)."""
        W, H, (leaves, t0), (comes, t1) = self.W, self.H, old, new
        point = (at[0] * W, at[1] * H) if at else None
        if at and len(at) == 4:
            point = (at[0] + at[2] / 2) * W, (at[1] + at[3] / 2) * H
        if name in ("wipe_circle", "crystal"):
            if point is None and leaves is not None:
                point = self._on_frame(leaves).point(leaves.focus(), t0)
            return tm.Marks(point=point or face)
        if name in ("through", "out_of"):
            area, track = screen_of(name, at, old, new, W, H, self._on_frame), ()
            scene, first = (leaves, t0) if name == "through" else (comes, 0.0)
            seen, square = tm.usable_area(area, W, H), False
            if seen and scene is not None and not (at and len(at) == 4) and tm.apart(seen, W, H):       # (only then is it so close)
                track = track_of(scene, self._on_frame(scene), first, round(t1 * self.fps), self.fps, area, W, H, name == "out_of")
                square = square_corners(scene, t0 if name == "through" else t1)
            return tm.Marks(area=area, track=track, square=square)
        if name == "follow":
            leave = point or (self._on_frame(leaves).point(leaves.traveler(t0), t0) if leaves is not None else None)
            land = self._on_frame(comes).point(comes.traveler(t1), t1) if comes is not None else None
            return tm.Marks(leave=leave, land=land, **({"color": color_of(leaves)} if leaves is not None else {}))
        return tm.Marks()

    def _face(self, clip: Clip) -> tuple[float, float] | None:
        """The middle of the presenter's face in a shot, as it is framed."""
        window = clip.piece.source_window()
        if window is None or not self.infos or not self.analyses or window[0] >= len(self.analyses):
            return None
        info, face = self.infos[window[0]], (self.analyses[window[0]] or {}).get("face")
        if not face or not info.get("width"):
            return None
        framing = self.cfg.get("framing") or {}
        focus = tuple(float(clip.data.get(k, framing.get(k, 0.5))) for k in ("focus_x", "focus_y"))
        seen = pip_window.face_in_frame(face, info["width"], info["height"], self.W, self.H, focus,
                                        str(framing.get("mode", "auto")))
        return (seen["x"] * self.W, seen["y"] * self.H) if seen else None

    def _draw(self, name: str, before: dict, after: dict, n: int, marks: tm.Marks, label: str) -> Path:
        if self.svc.transitions is None:
            raise PlanError(f"The transition {name} cannot be drawn here")
        real = tm.drawable(name, marks, self.W, self.H)
        why = "its screen is too narrow to go into" if real == tm.NARROW else "nothing to go into or after"
        log(f"  transition {name}{f' (as {real}: {why})' if real != name else ''}: {label} ({n / self.fps:.2f} s)")
        key = json.dumps({"name": real, "before": before, "after": after, "n": n, "W": self.W, "H": self.H, "fps": self.fps,
                          "marks": [repr(marks)], "v": VERSION}, sort_keys=True, default=str)
        path = self.svc.cache.file(self.cache, f"segments/change_{hashlib.sha1(key.encode()).hexdigest()[:14]}.mkv")
        if self.svc.cache.has(path):
            return path
        return self.svc.transitions.render(real, before, after, n, self.W, self.H, self.fps, marks, path)


def sounds_of(found: ch.Changes, cfg: dict, gain: float, already: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """The sound of each drawn change of the cutaways; none where the graphic that comes in brings the same one."""
    if not (cfg["sfx"].get("enabled", True) and cfg["sfx"].get("whoosh_on_transitions", True)):
        return []
    fps, out = int(cfg["output"]["fps"]), []
    for c in found.drawn:
        name, t = get_transition(c.name).sound, c.first / fps
        if name and not any(s == name and abs(at - t) < 0.25 for s, at, _ in already):
            out.append((name, max(t - (EASED if name == "whoosh" else 0), 0.0), gain))
    return out
