"""Use case: cutaways — the plan's pictures over the main track (domain/cutaways.py), rendered as
silent pieces the size of the video and laid over it when the video is composed. The sound of the
main track is never touched: the presenter keeps talking under a graphic or a photo.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..domain import changes, color_math, footage
from ..domain import pip as pip_window
from ..domain.backdrop import has_picture
from ..domain.cutaways import DEFAULT_ENTRANCE, PHOTO_ENTRANCE, TOGETHER, Cutaway, kind_of, resolve, soften, spec_of
from ..domain.explainer import FACE_MIN_RATIO, script_settings
from ..domain.graphics.backing import asked, without
from ..domain.graphics.scene import Scene, vary_cameras
from ..domain.models import PlanError, Project
from ..domain.music import beats_within
from ..domain.photos import ALL_MOTIONS, auto_tone_setting, photo_crf, photo_settings
from ..domain.selection import has_voice
from ..domain.timeline import Timeline
from ..log import log
from .backdrops import CHOSEN, find_file, footage_records, named, refused_in, share, shown
from .graphic import asks_neighbours, build_scene, graphics_theme, look_signature, takes_footage, with_neighbours
from .services import Services
from .transitions import Joiner, busy, last_words, sounds_of, words_of, words_since
from .voice import follow_voice

CUTAWAY_VERSION = 2
BESIDE = 0.05               # what is next to a graphic is what is on screen this long (s) before and after it
PHOTO_MOTION = "zoom_in"
CLIP_MIN_SPEED = 0.5        # a clip shorter than its time on screen is slowed down, at most to this
CLIP_KEYS = ("focus_x", "focus_y", "zoom", "color", "fit")     # shot keys a clip cutaway may carry
FILE_KEYS = ("image", "image2", "route")      # graphic keys that name a file: relative to the project folder, like a photo's


@dataclass
class RenderedCutaways:
    files: list[dict] = field(default_factory=list)       # for compose: clips {"file", "start", "end", "alpha"} and
    #                                                         presenter windows {"pip", "start", "end", "crop", "rect"}
    sounds: list[tuple[str, float, float]] = field(default_factory=list)   # (name, second, gain dB)
    details: list[dict] = field(default_factory=list)     # for summary.json
    warnings: list[str] = field(default_factory=list)
    credits: list[dict] = field(default_factory=list)     # footage/credits.json records of the clips shown
    backdrops: list[dict] = field(default_factory=list)   # the footage behind the graphics (backdrops.shown)
    scenes: dict[int, Scene] = field(default_factory=dict)     # cutaway → the graphic it drew (the drawn transitions ask it)


def project_files(svc: Services, base: Path | None, spec: dict) -> dict:
    """A graphic's spec with the files it names (`image` of `screen` / `product_card`…) found in the
    project folder: a relative name that exists there becomes that path, like a photo's `file`. Anything
    else (absolute, `@sample`, not there) is left as written."""
    if base is None:
        return spec
    out = spec
    for key in FILE_KEYS:
        name = str(spec.get(key) or "").strip()
        if not name or name.startswith("@"):
            continue
        path = Path(name).expanduser()
        if path.is_absolute():
            continue
        inside = Path(base) / path
        if svc.projects.exists(inside):
            out = {**out, key: str(inside)}
    return find_file(svc, base, out)


def files_signature(svc: Services, spec: dict) -> dict:
    """What the files a graphic names look like now (size, date), so a replaced picture is drawn again."""
    behind = asked(spec)
    named = {**{k: spec.get(k) for k in FILE_KEYS}, "backdrop": behind.file if behind is not None else None}
    return {k: svc.probe.fingerprint(name) for k, name in named.items()
            if name and not str(name).startswith("@") and svc.projects.exists(Path(str(name)).expanduser())}


def footage_rule(svc: Services, cfg: dict, W: int, H: int, theme: dict | None = None, base: Path | None = None) -> Callable[..., bool]:
    """takes(plan graphic, unasked=False) → whether footage behind it would be seen (graphic.takes_footage). Each one is laid
    out once."""
    known: dict[str, bool] = {}
    themes = [theme]

    def takes(entry: dict, unasked: bool = False) -> bool:
        spec = project_files(svc, base, without({k: v for k, v in entry.items() if not str(k).startswith("_")}))
        key = json.dumps([spec, unasked], sort_keys=True, default=str)
        if key not in known:
            if themes[0] is None:
                themes[0] = graphics_theme(svc, cfg)
            known[key] = takes_footage(svc, cfg, spec, W, H, themes[0], unasked)
        return known[key]
    return takes


def entrance_of(svc: Services, cfg: dict, W: int, H: int, theme: dict | None = None,
                base: Path | None = None, told: dict[int, dict] | None = None) -> Callable[[dict], float]:
    """entrance(plan cutaway) → seconds it takes to come in: a graphic's `settle` (measured by laying
    it out; an estimate when graphics cannot be drawn here), a short moment for photos and clips.
    base: the project folder (files a graphic names are relative to it). told: id(plan cutaway) → its spec with
    the neighbours it turned out to have; one that is not there is measured as if nothing were known."""
    ready = svc.graphics is not None and not svc.graphics.ready()
    known: dict[str, float] = {}
    themes = [theme]

    def entrance(cutaway: dict) -> float:
        if kind_of(cutaway) != "graphic":
            return PHOTO_ENTRANCE
        if not ready:
            return DEFAULT_ENTRANCE
        spec = project_files(svc, base, without({k: v for k, v in spec_of(cutaway).items() if k not in ("dur", "duration")}))
        real = (told or {}).get(id(cutaway)) or {}
        spec = with_neighbours(spec, tuple(real.get("around") or (None, None)), real.get("before"))
        key = json.dumps(spec, sort_keys=True, default=str)
        if key not in known:
            if themes[0] is None:
                themes[0] = graphics_theme(svc, cfg)
            scene = build_scene(svc, cfg, spec, W, H, themes[0])
            known[key] = float(scene.settle if scene.entrance is None else scene.entrance)
        return known[key]
    return entrance


def place_cutaways(svc: Services, cfg: dict, plan: dict, tl: Timeline, W: int, H: int,
                   theme: dict | None = None, base: Path | None = None, infos: list[dict] | None = None,
                   analyses: list[dict] | None = None) -> tuple[list[Cutaway], list[str]]:
    """The plan's cutaways on the timeline → (cutaways, warnings). base: the project folder.
    infos, analyses: with them, a graphic that asks for its neighbours is measured with the real ones
    (they are only known once everything has a place, so it is placed, told and placed again)."""
    entries = plan.get("cutaways")
    if not entries:
        return [], []
    fps, pip = int(cfg["output"]["fps"]), pip_window.settings(cfg)
    placed = resolve(plan, tl, fps, entrance_of(svc, cfg, W, H, theme, base), pip)
    if infos is None or not any(c.kind == "graphic" and asks_neighbours(c.spec) for c in placed[0]):
        return placed
    specs = graphic_specs(svc, cfg, tl, placed[0], W, H, infos, analyses, theme, base, bool(plan.get(TOGETHER)), refused_in(plan))[1]
    told = {id(entries[i]): spec for i, spec in specs.items()}
    return resolve(plan, tl, fps, entrance_of(svc, cfg, W, H, theme, base, told), pip)


@dataclass
class Arranged:
    """Everything the render draws, decided before drawing: the cutaways in their place and the final spec
    of every graphic (camera, neighbours, what the voice says in it), by index of its shot or of its cutaway."""
    cutaways: list[Cutaway]
    warnings: list[str]
    shots: dict[int, dict]
    specs: dict[int, dict]


def arrange(svc: Services, cfg: dict, plan: dict, tl: Timeline, W: int, H: int, infos: list[dict] | None,
            analyses: list[dict] | None, base: Path | None = None) -> Arranged:
    placed, warnings = place_cutaways(svc, cfg, plan, tl, W, H, base=base, infos=infos, analyses=analyses)
    specs = graphic_specs(svc, cfg, tl, placed, W, H, infos, analyses, base=base, together=bool(plan.get(TOGETHER)), refused=refused_in(plan))
    out = Arranged(placed, warnings, *follow_voice(cfg, plan, tl, placed, analyses, *specs))
    for entries, drawn in ((plan.get("shots") or [], out.shots), (plan.get("cutaways") or [], out.specs)):
        for i, spec in drawn.items():                    # (the plan a version is kept with says what was behind each graphic)
            ask = asked(spec)
            told = asked(entries[i]) if ask is not None and i < len(entries) else None
            if ask is not None and ask.file and (told is None or not told.file):
                entries[i][CHOSEN] = ask.file
    return out


def graphic_specs(svc: Services, cfg: dict, tl: Timeline, placed: list[Cutaway], W: int, H: int,
                  infos: list[dict] | None, analyses: list[dict] | None, theme: dict | None = None,
                  base: Path | None = None, together: bool = False,
                  refused: set[str] = frozenset()) -> tuple[dict[int, dict], dict[int, dict]]:
    """The spec each graphic is drawn with → ({shot index: spec}, {cutaway index: spec}): its files found, its
    length on screen, its camera (no two in a row alike in the same layer; together: in the whole video, shots and
    cutaways in the order they are seen) and, when its template asks, what
    is on screen around it and what the last full-frame graphic that started before it left said, whatever
    the layer either of them is in."""
    fps = int(cfg["output"]["fps"])
    shots = [k for k in tl if k.piece.kind == "graphic"]
    full = sorted((c for c in placed if c.kind == "graphic" and not c.overlay), key=lambda c: (c.start, c.index))
    over = [c for c in placed if c.kind == "graphic" and c.overlay]
    if not (shots or full or over):
        return {}, {}
    theme = theme or graphics_theme(svc, cfg)
    row = [(k.out_start, 0, k.index, {**k.piece.spec(), "dur": k.dur}, (k.out_start - BESIDE, k.out_end + BESIDE)) for k in shots]
    row += [(c.start, 1, c.index, {**c.spec, "dur": _frames(c, fps) / fps}, _beside(c)) for c in full]
    row.sort(key=lambda r: r[:3])
    for layers in ((0, 1),) if together else ((0,), (1,)):
        mine = [i for i, r in enumerate(row) if r[1] in layers]
        for i, spec in zip(mine, vary_cameras([row[i][3] for i in mine], theme, H > W)):
            row[i] = (*row[i][:3], spec, row[i][4])
    row += [(c.start, 2, c.index, {**c.spec, "dur": _frames(c, fps) / fps}, _beside(c)) for c in over]
    row.sort(key=lambda r: r[:3])
    takes = footage_rule(svc, cfg, W, H, theme, base)
    for _, layer, index, spec, _ in row:
        try:
            asked(spec)
        except PlanError as e:
            raise PlanError(f"{named('cutaway' if layer else 'shot', index, spec)}: {e}") from None
    behind = share(svc, cfg, [r[3] for r in row], base, infos, analyses, takes, refused)
    row = [(*r[:3], spec, r[4]) for r, spec in zip(row, behind)]
    chained = any(asks_neighbours(r[3]) for r in row) and svc.graphics is not None and not svc.graphics.ready()
    out: tuple[dict[int, dict], dict[int, dict]] = ({}, {})
    left: dict = {}
    for _start, layer, index, spec, (first, last) in row:
        spec = project_files(svc, base, spec)
        _check_backdrop(svc, spec, takes, named("cutaway" if layer else "shot", index, spec))
        if asks_neighbours(spec):
            spec = with_neighbours(spec, (seen_at(first, tl, placed, infos, analyses),
                                          seen_at(last, tl, placed, infos, analyses)), left)
        out[min(layer, 1)][index] = spec
        if chained and layer < 2:
            try:
                left = build_scene(svc, cfg, without(spec), W, H, theme).leaves() or left
            except PlanError:                              # said when it is drawn, with the shot or cutaway it is
                continue
    return out


def _check_backdrop(svc: Services, spec: dict, takes: Callable[..., bool], name: str) -> None:
    """PlanError when the file behind a graphic cannot be read: before anything is drawn, not in the middle of a render."""
    ask = asked(spec)
    if ask is None or not ask.file or svc.graphics is None or svc.graphics.ready() or not takes(spec):
        return
    why = svc.graphics.footage_problem(ask.file)
    if why:
        raise PlanError(f"{name}: backdrop: {why}")


def _frames(c: Cutaway, fps: int) -> int:
    return int(round((c.end - c.start) * fps))


def _beside(c: Cutaway) -> tuple[float, float]:
    """The two moments that tell what is next to a cutaway: just outside it; for an overlay, just inside: the
    picture it is laid on when it comes in and when it goes; for one with the presenter's window, itself."""
    if c.overlay or c.pip:
        return c.start + BESIDE, c.end - BESIDE
    return c.start - BESIDE, c.end + BESIDE


def render_cutaways(svc: Services, project: Project, cfg: dict, plan: dict, tl: Timeline, W: int, H: int,
                    draft: bool, infos: list[dict] | None = None, analyses: list[dict] | None = None,
                    beat_grid: dict | None = None, arranged: Arranged | None = None, joiner: Joiner | None = None,
                    segments: list[Path] | None = None) -> RenderedCutaways:
    """Renders every cutaway to a cached silent segment (cache/segments/cut_*).
    beat_grid: the beats of the music in video time ({"beats", "downbeats"}): full-frame graphics beat with it.
    arranged: what `arrange` decided, when the caller already has it.
    joiner, segments: what draws the transitions written on them, and the rendered shots under them.

    Full-frame cutaways go first, each followed by the presenter's window when it has one (the window
    and its paper frame), then the overlays: that is the order they are laid over the video."""
    out = RenderedCutaways()
    if not plan.get("cutaways"):
        return out
    fps = int(cfg["output"]["fps"])
    theme = graphics_theme(svc, cfg) if any(kind_of(c, i) == "graphic" for i, c in enumerate(plan["cutaways"])) else None
    arranged = arranged or arrange(svc, cfg, plan, tl, W, H, infos, analyses, project.dir)
    placed, out.warnings = sorted(arranged.cutaways, key=lambda c: (c.overlay, c.start, c.index)), list(arranged.warnings)
    sound_on = cfg["sfx"].get("enabled", True)
    base = float(cfg["sfx"].get("volume_db", -12))
    found = changes.find(placed, plan["cutaways"], cfg, fps, tl.total, busy(tl, fps))
    out.warnings += found.warnings
    records = None                                         # footage/credits.json, read for the first clip
    paths: dict[int, Path] = {}
    leaving = {d.before: d.n for d in found.drawn if None not in (d.before, d.after)}     # seen on, while the next one comes in
    by = {c.index: c for c in placed}
    lasted = {d.after: d.first / fps - by[d.before].start for d in found.drawn if None not in (d.before, d.after)}
    for c in placed:
        n, tail = _frames(c, fps), leaving.get(c.index, 0)
        dur = n / fps
        window = _window(cfg, tl, c, W, H, infos, analyses) if c.pip else None
        extra: dict = {}
        framed = bool(window) and svc.graphics is not None and not svc.graphics.ready()    # its paper frame is a graphic
        log(f"  cutaway {c.index + 1}/{len(plan['cutaways'])}: {c.kind} {c.label} "
            f"{c.start:.2f}–{c.end:.2f} s{' (over the picture)' if c.overlay else ''}"
            f"{' + presenter window' if window else ''}")
        try:
            if c.kind == "graphic":
                shaped = theme if not window else {**theme, "safe": {"vertical": window["safe"], "landscape": window["safe"]}}
                path = _graphic(svc, project, cfg, c, arranged.specs[c.index], n, W, H, fps, shaped, draft, out, sound_on,
                                base, beat_grid, found.tails.get(c.index, 0), found, lasted.get(c.index, 0.0))
            elif c.kind == "photo":
                path = _photo(svc, project, cfg, c, dur + tail / fps, W, H, fps, draft)
            else:
                if not c.spec.get("file"):
                    out.warnings.append(f"cutaway {c.index} ({c.label}): no clip for it yet (run `sve broll "
                                        f"{project.name}`); the presenter stays on screen")
                    continue
                path, short = _clip(svc, project, cfg, c, n, W, H, fps, draft, tail)
                if short:
                    out.warnings.append(f"cutaway {c.index} ({c.label}): the clip is shorter than its {dur:.1f} s "
                                        "on screen; the presenter comes back before it ends")
                if records is None:
                    records = footage_records(svc, project.dir)
                extra = _footage_detail(svc, project, records, str(c.spec["file"]), out)
        except PlanError as e:
            raise PlanError(f"Cutaway {c.index} ({c.kind} {c.label}): {e}") from None
        out.files.append({"file": path, "start": c.start, "end": c.end, "alpha": c.overlay,
                          **({"soft": found.soft[c.index]} if c.index in found.soft else {})})
        paths[c.index] = path
        if window:
            out.files.append({"pip": True, "start": c.start, "end": c.end, "crop": window["crop"], "rect": window["rect"]})
        if framed:
            frame = Cutaway(c.index, "graphic", {"template": "pip_frame", "rect": list(window["frame"])}, c.start, c.end, True)
            if theme is None:
                theme = graphics_theme(svc, cfg)
            out.files.append({"file": _graphic(svc, project, cfg, frame, {**frame.spec, "dur": dur}, n, W, H, fps, theme,
                                               draft, out, False, base),
                              "start": c.start, "end": c.end, "alpha": True})
        out.details.append({"n": c.index, "type": c.kind, "what": c.label, "start": c.start, "end": c.end,
                            "overlay": c.overlay, **({"sentences": list(c.sentences)} if c.sentences else {}),
                            **{k: v for k in changes.KEYS[:2] if (v := plan["cutaways"][c.index].get(k))},
                            **({"pip": True} if window else {}), **({"auto": c.auto} if c.auto else {}), **extra})
    out.details.sort(key=lambda d: (d["start"], d["n"]))
    soften(out.files, float(script_settings(cfg).get("cutaway_fade") or 0), fps, tl.total)
    if found.drawn and joiner is not None:
        over = next((k for k, f in enumerate(out.files) if f.get("alpha")), len(out.files))      # under the overlays
        out.files[over:over] = joiner.between_cutaways(found, placed, paths, out.scenes, segments)
        out.sounds += sounds_of(found, cfg, base, out.sounds)
    for w in out.warnings:
        log(f"  ⚠ {w}")
    return out


def shown_by(piece, infos: list[dict] | None, analyses: list[dict] | None) -> str:
    """What a shot of the main track shows: "presenter" (a recording where somebody's face was found most of
    the time or, when faces were not looked for, where most of the shot is speech), "graphic", "photo" or "clip"."""
    if piece.source_window() is None:
        return "graphic" if piece.kind == "graphic" else "photo"         # a photo, a polaroid, a collage
    source, start, end = piece.source_window()[:3]
    if not infos or not analyses or not source < min(len(infos), len(analyses)) or not has_picture(infos[source]):
        return "clip"
    known = analyses[source] or {}
    if "face" in known:
        return "presenter" if float((known["face"] or {}).get("ratio", 0)) >= FACE_MIN_RATIO else "clip"
    return "presenter" if known.get("voice") and has_voice(known, start, end) else "clip"


def seen_at(t: float, tl: Timeline, placed: list[Cutaway], infos: list[dict] | None,
            analyses: list[dict] | None) -> str | None:
    """What is on screen at second `t`: the full-frame cutaway over the video, or else the shot of the main
    track. None: outside the video. Wherever the presenter's face is part of the picture the answer is
    "presenter": also in their window over a cutaway and in an instant photo or a collage of their shots.
    A b-roll with no clip yet covers nothing (it is left out of the render)."""
    if t < 0 or t >= tl.total:
        return None
    over = next((c for c in placed if not c.overlay and c.start <= t < c.end
                 and (c.kind != "broll" or c.spec.get("file"))), None)
    if over is not None:
        return "presenter" if over.pip else "clip" if over.kind == "broll" else over.kind
    clip = next((k for k in tl if k.out_start <= t < k.out_end), None)
    if clip is None:
        return None
    pieces = [clip.piece, *(tl[i].piece for i in clip.piece.dependencies())]
    shown = [shown_by(p, infos, analyses) for p in pieces]
    return "presenter" if "presenter" in shown else shown[0]


def _window(cfg: dict, tl: Timeline, c: Cutaway, W: int, H: int, infos: list[dict] | None,
            analyses: list[dict] | None) -> dict | None:
    """The presenter's window for a cutaway (domain/pip.layout), cropped around the face of the shot
    that is playing when the cutaway starts. None when graphics cannot draw its frame."""
    face = None
    clip = next((k for k in tl if k.out_start <= c.start < k.out_end and k.piece.source_window() is not None), None)
    if clip is not None and infos and analyses and clip.piece.source < len(analyses):
        info, framing = infos[clip.piece.source], cfg.get("framing") or {}
        focus = (float(clip.data.get("focus_x", framing.get("focus_x", 0.5))),
                 float(clip.data.get("focus_y", framing.get("focus_y", 0.5))))
        face = pip_window.face_in_frame((analyses[clip.piece.source] or {}).get("face"), info["width"], info["height"],
                                        W, H, focus, str(framing.get("mode", "auto")))
    return pip_window.layout(W, H, cfg, face)


def _path(svc: Services, project: Project, signature: dict, suffix: str = ".mkv") -> Path:
    key = json.dumps(signature, sort_keys=True, default=str)
    return svc.cache.file(project.cache, f"segments/cut_{hashlib.sha1(key.encode()).hexdigest()[:14]}{suffix}")


def _covered(found: changes.Changes, c: Cutaway, seconds: float, fps: int) -> float:
    """The second of a cutaway at which what follows starts to come over it."""
    leaving = next((d for d in found.drawn if d.before == c.index), None)
    if leaving is not None:
        return min(leaving.first / fps - c.start, seconds)
    return seconds - float((found.soft.get(c.index) or {}).get("out") or 0)


def _graphic(svc: Services, project: Project, cfg: dict, c: Cutaway, spec: dict, n: int, W: int, H: int, fps: int,
             theme: dict, draft: bool, out: RenderedCutaways, sound_on: bool, base: float,
             beat_grid: dict | None = None, tail: int = 0, found: changes.Changes | None = None, before: float = 0.0) -> Path:
    """spec: what is drawn (graphic_specs), not the plan's own c.spec. tail: frames drawn after its end, seen while the
    next one comes in; found: the changes of the plan, which say when its words go and come; before: how long the cutaway
    it takes over from has been on screen."""
    scene = build_scene(svc, cfg, spec, W, H, theme, beats_within(beat_grid, c.start, c.end))
    if scene.footage is not None:
        out.backdrops.append(shown(svc, project.dir, footage_records(svc, project.dir), scene, f"cutaway {c.index}", c.start, c.end, out.credits))
    out.scenes[c.index] = scene
    hushed = found.hushed.get(c.index) if found else None
    wait, change = None, next((d for d in found.drawn if d.after == c.index), None) if found else None
    if change is not None:                                  # (the one before it is drawn by now)
        wait = words_since(change.name, change.n / fps, change.at, (out.scenes.get(change.before), before), scene, W, H)
    words = words_of(scene, None if hushed is None else n / fps + hushed, last_words(n, tail, hushed) / fps, c.index in found.beside,
                     wait, _covered(found, c, n / fps, fps)) if found else {}
    if sound_on:
        out.sounds += [(name, c.start + at, base - 2) for name, at in scene.sounds() if at < n / fps]
    path = _path(svc, project, {"spec": spec, "theme": theme, **look_signature(scene), "W": W, "H": H, "fps": fps, "overlay": c.overlay,
                                **({"tail": tail} if tail else {}), **words,
                                **({"files": files_signature(svc, spec)} if files_signature(svc, spec) else {}),
                                "language": cfg.get("language"), "draft": draft, "v": CUTAWAY_VERSION},
                 ".mov" if c.overlay else ".mkv")
    if svc.cache.has(path):
        return path
    if c.overlay:           # transparent: only the graphic covers the picture
        frames = (f.tobytes() for f in svc.graphics.overlay_frames(scene, fps, n))
        return svc.encoder.encode_overlay(frames, n, W, H, fps, path)
    n += tail
    return svc.encoder.encode_frames(svc.graphics.frames(scene, fps, n), n, W, H, fps, path, draft=draft)


def _footage_detail(svc: Services, project: Project, records: dict[str, dict], file: str, out: RenderedCutaways) -> dict:
    """What the summary says about a clip cutaway: its file and, when it is third-party footage (a file
    inside <project>/footage/), where it comes from and whether its record still matches the file."""
    path = Path(file).expanduser()
    if path.is_absolute() or path.parts[:1] != (footage.FOLDER,):
        return {"file": file}                              # the user's own clip
    rec = records.get(path.as_posix())
    recorded = rec is not None and (not rec.get("sha256") or rec["sha256"] == svc.projects.file_hash(project.dir / path))
    if recorded and rec not in out.credits:
        out.credits.append(rec)
    return {"file": file, "third_party": True, "recorded": recorded,
            **({"source": rec.get("source"), "kind": rec.get("kind", footage.STOCK)} if rec else {})}


def _clip(svc: Services, project: Project, cfg: dict, c: Cutaway, n: int, W: int, H: int, fps: int,
          draft: bool, tail: int = 0) -> tuple[Path, bool]:
    """A video clip as a silent piece of the frame's size, from `clip_start` (seconds of the clip).
    A clip too short for its time on screen is slowed down (to CLIP_MIN_SPEED at most).
    tail: frames wanted after its end, as many as the clip has (its last one is held for the rest).
    → (segment, whether it still ends early)."""
    name = str(c.spec.get("file") or "")
    clip = Path(name).expanduser()
    if not clip.is_absolute():
        clip = project.dir / clip
    if not svc.projects.exists(clip):
        raise PlanError(f"clip not found: {clip} (file= is relative to the project folder; `sve broll "
                        f"{project.name}` fetches it again)")
    info = svc.probe.probe(clip)
    length = float(info.get("duration") or 0)
    if length <= 0 or not info.get("width"):
        raise PlanError(f"not a readable video: {clip}")
    dur = n / fps
    start = min(max(float(c.spec.get("clip_start") or 0), 0.0), max(length - 0.1, 0.0))
    speed = float(c.spec.get("speed") or 1.0)
    if speed <= 0:
        raise PlanError("speed must be above 0")
    if length - start < dur * speed - 0.02:               # not enough clip left: play it slower, then start earlier
        speed = max((length - start) / dur, min(speed, CLIP_MIN_SPEED))
        if length - start < dur * speed - 0.02:
            start = max(length - dur * speed, 0.0)
    short = length - start < dur * speed - 0.05
    dur += min(tail, max(int((length - start - dur * speed) / speed * fps), 0)) / fps
    b = footage.settings(cfg)
    mode = "blur" if c.spec.get("fit") else str(c.spec.get("framing") or b["framing"])    # fit: shown whole over a blurred copy
    framing = {**(cfg.get("framing") or {}), "mode": mode}
    if framing["mode"] not in ("crop", "blur", "auto"):
        raise PlanError(f"unknown framing '{framing['mode']}'. Options: crop, blur, auto")
    shot = {**{k: c.spec[k] for k in CLIP_KEYS if k in c.spec}, "start": round(start, 3),
            "end": round(min(start + dur * speed, length), 3), "speed": round(speed, 4), "dur": dur, "index": c.index,
            "mute": True, "effects": []}
    clip_cfg = {**cfg, "framing": framing}
    path = _path(svc, project, {"shot": shot, "clip": svc.probe.fingerprint(clip), "W": W, "H": H, "fps": fps,
                                "cfg": {k: clip_cfg.get(k) for k in ("color", "framing")}, "draft": draft,
                                "v": CUTAWAY_VERSION})
    if svc.cache.has(path):
        return path, short
    times = np.linspace(shot["start"] + 0.05, max(shot["end"] - 0.05, shot["start"] + 0.06), 6)
    stats = color_math.measure(svc.video.read_frames(str(clip), times))
    return svc.encoder.encode_shot(shot, info, clip_cfg, stats, False, W, H, draft, path), short


def _photo(svc: Services, project: Project, cfg: dict, c: Cutaway, dur: float, W: int, H: int, fps: int,
           draft: bool) -> Path:
    name = str(c.spec.get("file") or "")
    image = Path(name).expanduser()
    if not image.is_absolute():
        image = project.dir / image
    if svc.photos is None or not name or not svc.photos.is_image(image) or not svc.projects.exists(image):
        raise PlanError(f"not a readable photo: {image} (file= is relative to the project folder)")
    motion = str(c.spec.get("motion") or PHOTO_MOTION)
    if motion not in ALL_MOTIONS:
        raise PlanError(f"unknown motion '{motion}'. Options: {', '.join(ALL_MOTIONS)}")
    shot = {**{k: c.spec[k] for k in ("focus_x", "focus_y", "framing", "color", "auto_tone") if k in c.spec},
            "dur": dur, "motion": motion,
            "motion_amount": float(c.spec.get("motion_amount", photo_settings(cfg)["motion_amount"]))}
    path = _path(svc, project, {
        "shot": shot, "image": svc.probe.fingerprint(image), "W": W, "H": H, "fps": fps,
        "cfg": {"color": {k: cfg.get("color", {}).get(k) for k in ("warmth", "vignette")},
                "framing": cfg.get("framing"), "auto_tone": auto_tone_setting(cfg, shot), "crf": photo_crf(cfg)},
        "draft": draft, "v": CUTAWAY_VERSION})
    if svc.cache.has(path):
        return path
    return svc.photos.encode_photo(image, shot, cfg, W, H, fps, path, draft=draft)
