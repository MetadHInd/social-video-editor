"""Use case: the transitions the engine draws (domain/transitions.DRAWN), between the shots of the main track and
between the full-frame cutaways over it. Each one is a short silent clip of its own (cached, like any segment) laid
over the two pictures it joins; the sound, the lengths and every start stay as they were.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..domain import changes as ch
from ..domain import pip as pip_window
from ..domain import transition_motion as tm
from ..domain.cutaways import Cutaway
from ..domain.graphics.links import OnFrame, color_of, read_until
from ..domain.graphics.scene import Scene
from ..domain.models import PlanError
from ..domain.timeline import Clip, Timeline
from ..domain.transitions import get_transition
from ..log import log
from .services import Services

VERSION = 3                 # change it when a transition is drawn differently: the cached ones are drawn again
WORDS_VERSION = 2           # …and this one when what goes with the words of a graphic does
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


def words_of(scene: Scene, until: float | None, end: float, beside: bool = False, since: float | None = None,
             upright: bool = True) -> dict:
    """Tells a graphic when its words go (until: they are gone at that second, or later when they would not have been
    read; end: the last second it is seen) and when they come in (since: it comes out of the picture before it, in a
    frame that is not wide) → what that adds to the key of its cached clip."""
    if until is not None:
        scene.words_until, scene.figures_stay = read_until(until, scene, end), beside
    if since is not None and upright and scene.portal(since) is not None:
        scene.words_from = since
    if scene.words_until is None and scene.words_from is None:
        return {}
    return {"words": [scene.words_until, scene.words_from, scene.figures_stay, WORDS_VERSION]}


def shot_words(scene: Scene, tl: Timeline, index: int, upright: bool) -> dict:
    """The same (words_of) for a graphic shot of the main track, from the drawn transitions on both sides of it."""
    clip, after = tl[index], tl[index + 1] if index + 1 < len(tl) else None
    until, beside, since = None, False, None
    if after is not None and visible(after) and (after.piece.kind == "graphic" or after.piece.transition == "through"):
        until, beside = clip.dur - after.overlap * (1 - tm.WORDS_GONE), after.piece.transition in tm.BESIDE
    if index and visible(clip) and clip.piece.transition == "out_of":
        since = clip.overlap * tm.WORDS_COME
    return words_of(scene, until, clip.dur, beside, since, upright)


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

    def _marks(self, name: str, at: tuple[float, ...] | None, old: tuple[Scene | None, float], new: tuple[Scene | None, float],
               face: tuple[float, float] | None) -> tm.Marks:
        """at: `transition_at` of the plan, which wins. old, new: the graphic on each side and the second of it that is
        on screen where the change touches it."""
        W, H, (leaves, t0), (comes, t1) = self.W, self.H, old, new
        point = (at[0] * W, at[1] * H) if at else None
        area = (point[0], point[1], (at[0] + at[2]) * W, (at[1] + at[3]) * H) if at and len(at) == 4 else None
        if area:
            point = ((area[0] + area[2]) / 2, (area[1] + area[3]) / 2)
        if name in ("wipe_circle", "crystal"):
            if point is None and leaves is not None:
                point = self._on_frame(leaves).point(leaves.focus(), t0)
            return tm.Marks(point=point or face)
        if name in ("through", "out_of"):
            scene, t = (leaves, t0) if name == "through" else (comes, t1)
            if area is None and scene is not None:
                area = self._on_frame(scene).box(scene.portal(t), t)
            return tm.Marks(area=area)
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
        log(f"  transition {name}{f' (as {real}: nothing to go into or after)' if real != name else ''}: {label} ({n / self.fps:.2f} s)")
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
