"""Use case: the plan of the `edit` recipe (domain/edit.py): what the photos, the clips and the song are like."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..domain import edit as de
from ..domain.models import Project, UserError
from ..domain.montage import caption_of
from ..domain.subjects import MIN_SCORE
from ..log import log
from .analyze import transcribe, transcription_settings
from .montage import photo_record
from .music import effective_analysis, music_analysis
from .services import Services

JOBS = 4
SUNG = {"vad": False, "language": None, "engine": "faster-whisper", "min_probability": 0.2}      # a song: any language, no speech filter


def edit_plan(svc: Services, project: Project, infos: list[dict], analyses: list[dict]) -> dict:
    """plan.json of an edit; the song's start is left in the plan ("music_start") for the render."""
    cfg, s = project.cfg, de.settings(project.cfg)
    music = svc.projects.find_music(cfg["music"], project.dir)
    if not music:
        raise UserError("The edit recipe is cut to a song: set settings.music.file")
    stills = [i for i in infos if i.get("image")]
    log(f"Edit: looking at {len(stills)} photos")
    with ThreadPoolExecutor(JOBS, thread_name_prefix="sve-edit") as pool:
        photos = list(pool.map(lambda i: _photo(svc, project, i, s), stills))
    if missing := [f for k, f in enumerate(s["favorites"]) if not any((p.get("favorite") or {}).get("order") == k for p in photos)]:
        raise UserError("edit.favorites: these photos are not in the sources: "
                        + ", ".join(str(f.get("photo") if isinstance(f, dict) else f) for f in missing))
    clips = [_clip(k, i, a) for k, (i, a) in enumerate(zip(infos, analyses)) if not i.get("image")]
    problem = svc.montages.problem_3d()
    if problem and s["use_3d"]:
        log(f"Edit: no 3D shots ({problem})")
        s["use_3d"] = False
    plan = de.build_edit(photos, clips, _song(svc, project, music, s), s, MIN_SCORE)
    parts: dict[str, int] = {}
    for p in photos:
        parts[p["mood"]] = parts.get(p["mood"], 0) + 1
    log(f"Edit: {len(plan['shots'])} shots, {plan['length']:.1f} s; {plan['photos_shown']} of {len(photos)} photos shown ("
        + ", ".join(f"{n} {m}" for m, n in parts.items()) + ")")
    return plan


def _photo(svc: Services, project: Project, info: dict, s: dict) -> dict:
    record = photo_record(svc, project.cache / "montage", Path(info["path"]))
    light, warmth = _tone(svc, record["small"])
    loved = de.favorite_of(str(info["path"]), s["favorites"])
    language = project.cfg.get("language") or "es"
    taken = info.get("taken") if info.get("taken_from") != "mtime" else None
    if loved:
        return {"path": str(info["path"]), "taken": None, "score": record["score"], "tall": _tall(record), "favorite": loved,
                "mood": loved.get("mood") or de.mood_of(light, warmth, info.get("taken") if info.get("taken_from") != "mtime" else None),
                "place": (place := loved.get("place") or _place(svc, info.get("gps"), s, language)), "caption": caption_of(place, taken, language)}
    return {"path": str(info["path"]), "taken": info.get("taken"), "score": record["score"], "tall": _tall(record),
            "mood": de.mood_of(light, warmth, info.get("taken") if info.get("taken_from") != "mtime" else None),
            "place": (place := _place(svc, info.get("gps"), s, language)), "caption": caption_of(place, taken, language)}


def _tall(record: dict) -> float:
    """Height over width of the subject: what stands tall fills a vertical frame."""
    if not record.get("box"):
        return 0.0
    x0, y0, x1, y1 = record["box"]
    return round((y1 - y0) * record["h"] / max((x1 - x0) * record["w"], 1e-6), 3)


def _tone(svc: Services, path: str) -> tuple[float, float]:
    frames = svc.video.read_frames(path, [0.0])
    if not frames:
        return 0.5, 0.0
    b, _, r = (float(x) / 255 for x in frames[0][::8, ::8].reshape(-1, 3).mean(axis=0))
    return float(frames[0][::8, ::8].mean()) / 255, r - b


def _place(svc: Services, gps: list[float] | None, s: dict, language: str) -> str | None:
    """The name of where a photo was taken: one of edit.places, else a city of the atlas close by."""
    from ..domain.geo import haversine

    if not gps or not s["places"]:
        return None
    own = s["places"] if isinstance(s["places"], list) else []
    near = [(haversine((gps[1], gps[0]), (float(p["lon"]), float(p["lat"]))), str(p["name"])) for p in own]
    if near and min(near)[0] <= float(s["place_km"]):
        return min(near)[1]
    if svc.atlas is None:
        return None
    return svc.atlas.load().city_near((gps[1], gps[0]), float(s["place_km"]), language)


def _clip(source: int, info: dict, analysis: dict) -> dict:
    samples = analysis.get("samples") or []
    light = sum(float(x["brightness"]) for x in samples) / len(samples) if samples else 0.5
    taken = info.get("taken")
    return {"source": source, "duration": float(info["duration"]), "best": de.best_moments(samples),
            "mood": de.mood_of(light, 0.2, taken)}


def _song(svc: Services, project: Project, music: Path, s: dict) -> dict:
    am = effective_analysis(music_analysis(svc, music, project.cache), project.cfg["music"])
    wav = project.cache / f"edit_{music.stem.replace(' ', '_')}_16k.wav"
    if not svc.projects.exists(wav):
        svc.encoder.extract_wav({"path": str(music), "audio_index": 0}, wav)
    words = s["words"]
    if words == "auto":
        note = project.cache / f"{wav.stem}_sung.json"
        sung = svc.projects.read_json(note) if svc.projects.exists(note) else None
        if not isinstance(sung, list):
            sung, _ = transcribe(svc, str(wav), {**transcription_settings(project.cfg, None, am.get("duration")), **SUNG}, project.cache, music.name)
            svc.projects.write_json(note, sung)
        words = de.title_words(music.stem, sung)
        log(f"Edit: words of the title sung {len(words)} times")
    return {"interval": am.get("interval", 0.5), "beats": am.get("beats") or [], "drop": am.get("drop", 0.0),
            "duration": am["duration"], "levels": svc.audio.levels(str(wav)), "words": words or []}
