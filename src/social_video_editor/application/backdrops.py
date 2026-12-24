"""Use case: the real footage under the graphics — which file goes behind each one, and what the project's records say of it.

A graphic names its own (`backdrop`), or the project asks for one behind all of them (`graphics.backdrop: footage`): then
they are shared out among the clips of footage/ and, when there are none, the project's own photos and clips where nobody
talks to the camera. The rules of the picture are in domain/graphics/backing.py; `sve broll` finds the clips asked for with
words (application/broll.py). The render never looks for anything.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from ..domain import footage
from ..domain.backdrop import has_picture
from ..domain.explainer import FACE_MIN_RATIO
from ..domain.graphics.backing import OFF, asked, is_footage, share_out, spoken_words, with_file
from ..domain.graphics.scene import Scene
from ..domain.models import PlanError, UserError
from ..log import log
from .services import Services

CHOSEN = "_backdrop"        # what the engine put behind a graphic, written in the plan a version was made with
TALKING = 0.15              # a recording with speech this share of its length is somebody talking


def setting(cfg: dict):
    """graphics.backdrop as a graphic would write it; None: nothing for the whole project."""
    value = (cfg.get("graphics") or {}).get("backdrop")
    if value is None or value is False or isinstance(value, str) and value.strip().lower() in OFF:
        return None
    ask = asked({"backdrop": value})
    if ask is None or not (ask.project or ask.file):
        raise UserError("graphics.backdrop: write footage (the project's own clips), none, or a file. A clip to look for goes in "
                        "each graphic (backdrop_query)")
    return value


def says_nothing(spec: dict) -> bool:
    """Whether a graphic leaves what is behind it to the project's setting."""
    return spec.get("backdrop") is None and not spec.get("backdrop_query")


def named(where: str, index: int, spec: dict) -> str:
    """How an error calls a graphic of the plan ("shot" or "cutaway", its position)."""
    return f"{where.capitalize()} {index} (graphic {spec.get('template')})"


def find_file(svc: Services, base: Path, spec: dict) -> dict:
    """The spec with the file behind it found in the project folder, like the other files a graphic names."""
    ask = asked(spec)
    if ask is None or not ask.file or Path(ask.file).expanduser().is_absolute():
        return spec
    inside = Path(base) / Path(ask.file).expanduser()
    return with_file(spec, str(inside)) if svc.projects.exists(inside) else spec


def candidates(svc: Services, base: Path | None, infos: Sequence[dict] | None, analyses: Sequence[dict] | None,
               refused: set[str] = frozenset()) -> list[tuple[str, set[str]]]:
    """What may go behind the graphics of a project without anybody naming it → [(file, the words that say what it shows)]: the
    clips of footage/ whose license is on record (footage.free_to_choose); without any, its own photos and the recordings
    where it is known that nobody talks."""
    out, left = [], []
    if base is not None:
        folder = Path(base) / footage.FOLDER
        known = footage_records(svc, base) if svc.projects.exists(folder) else {}
        for name in sorted(svc.projects.names_in(folder)):
            file = f"{footage.FOLDER}/{name}"
            rec = known.get(file)
            if not is_footage(name) or name.startswith("."):
                continue
            if file in refused or not footage.free_to_choose(rec) or not _is_it(svc, folder / name, rec):
                left.append(name)
            else:
                out.append((str(folder / name), set(footage.words(f"{rec.get('query') or ''} {Path(name).stem}"))))
    if out:
        return out
    for i, info in enumerate(infos or []):
        file = str(info.get("path") or "")
        if is_footage(file) and has_picture(info) and not _talks((analyses or [])[i] if i < len(analyses or []) else None, info):
            out.append((file, set(footage.words(Path(file).stem))))
    if left:
        named = ", ".join(left[:3]) + (f" and {len(left) - 3} more" if len(left) > 3 else "")
        log(f"  ⚠ graphics.backdrop: no clip of {footage.FOLDER}/ can be chosen by itself ({named}: turned down, from a brand's channel, or not "
            f"the file its license record is about); " + ("the project's own recordings go behind the graphics" if out else "the graphics keep their place"))
    return out


def footage_records(svc: Services, base: Path) -> dict[str, dict]:
    """footage/credits.json of a project folder as {file (relative to it): record}."""
    data = svc.projects.read_json(Path(base) / footage.FOLDER / footage.RECORD)
    return {str(r["file"]): r for r in (data if isinstance(data, list) else []) if isinstance(r, dict) and r.get("file")}


def _is_it(svc: Services, path: Path, rec: dict) -> bool:
    """Whether a file is still the one its record tells of."""
    return not rec.get("sha256") or rec["sha256"] == svc.projects.file_hash(path)


def _talks(analysis: dict | None, info: dict) -> bool:
    """Whether somebody talks in a recording: a face is seen most of the time, or there is speech. Not known: they do."""
    if info.get("image"):
        return False
    known = analysis or {}
    voice = known.get("voice")
    if not isinstance(voice, dict) or not isinstance(voice.get("segments"), list):
        return True
    if float((known.get("face") or {}).get("ratio") or 0) >= FACE_MIN_RATIO:
        return True
    said = sum(float(b) - float(a) for a, b in voice["segments"])
    return said > TALKING * float(info.get("duration") or known.get("duration") or 0)


def refused_in(plan: dict | None) -> set[str]:
    """The clips turned down for a cue of the plan: they are still in footage/, but not to be shown."""
    return {str(f) for c in (plan or {}).get("cutaways") or [] if isinstance(c, dict) for f in c.get(footage.REFUSED_KEY) or []}


def share(svc: Services, cfg: dict, specs: Sequence[dict], base: Path | None, infos, analyses, takes: Callable[..., bool],
          refused: set[str] = frozenset()) -> list[dict]:
    """The graphics of a video, in the order they are seen, with a file behind each one that asks for footage of the project
    (`backdrop: footage`) and, with graphics.backdrop, behind each one that says nothing. takes: cutaways.footage_rule."""
    whole, out = setting(cfg), list(specs)
    wanting = []
    for i, spec in enumerate(out):
        if whole is not None and says_nothing(spec):
            if not takes(spec, unasked=True):
                continue
            ask = asked({"backdrop": whole})
            if ask.file:
                out[i] = with_file({**spec, "backdrop": whole}, ask.file, auto=True)
                continue
            wanting.append((i, True))
        else:
            ask = asked(spec)
            if ask is not None and ask.project and takes(spec):
                wanting.append((i, False))
    files = candidates(svc, base, infos, analyses, refused) if wanting else []
    if files:
        for (i, auto), k in zip(wanting, share_out([spoken_words(out[i]) for i, _ in wanting], files)):
            plain = {key: v for key, v in out[i].items() if key != "backdrop"}
            out[i] = with_file(plain, files[k][0], auto=auto or None)
    return out


def footage_name(svc: Services, base: Path, records: dict[str, dict], path: Path) -> str:
    """A file as the project calls it (relative to its folder, as in its record), however its path is written: with other
    capitals, through a link, with "..". One that is somewhere else keeps its path."""
    base = Path(base)
    file = path.relative_to(base).as_posix() if path.is_relative_to(base) else str(path)
    if file in records:
        return file
    inside = [*records, *(f"{footage.FOLDER}/{n}" for n in svc.projects.names_in(base / footage.FOLDER))]
    return next((f for f in inside if svc.projects.same_file(path, base / f)), file)


def shown(svc: Services, base: Path, records: dict[str, dict], scene: Scene, where: str, start: float, end: float,
          credits: list[dict]) -> dict | None:
    """What the summary says of the footage behind a graphic: its file, when it is seen and, for third-party footage (a file
    inside footage/), where it comes from; its record goes to `credits`. None: it has none."""
    if scene.footage is None:
        return None
    file = footage_name(svc, base, records, Path(scene.footage.file).expanduser())
    out = {"where": where, "template": scene.name, "file": file, "start": round(start, 2), "end": round(end, 2)}
    if not file.startswith(f"{footage.FOLDER}/"):
        return out                                            # the user's own
    rec = records.get(file)
    recorded = rec is not None and _is_it(svc, Path(base) / file, rec)
    if recorded and rec not in credits:
        credits.append(rec)
    return {**out, "third_party": True, "recorded": recorded,
            **({"source": rec.get("source"), "kind": rec.get("kind", footage.STOCK)} if rec else {})}


def graphics_of(plan: dict) -> list[tuple[str, int, dict]]:
    """Every graphic of a plan → [("shot" or "cutaway", its position, its entry)]."""
    out = [("shot", i, s) for i, s in enumerate(plan.get("shots") or []) if isinstance(s, dict) and s.get("type") == "graphic"]
    return out + [("cutaway", i, c) for i, c in enumerate(plan.get("cutaways") or [])
                  if isinstance(c, dict) and str(c.get("type") or "graphic") == "graphic"]


def asked_in(plan: dict) -> list[dict]:
    """The graphics of a plan that ask for footage of their own → [{"where", "n", "template", "file", "query"}]; what cannot be
    understood is left for the render to say."""
    out = []
    for where, i, entry in graphics_of(plan):
        try:
            ask = asked(entry)
        except PlanError:
            continue
        if ask is not None:
            out.append({"where": where, "n": i, "template": str(entry.get("template") or ""), "file": ask.file, "query": ask.query,
                        "project": ask.project})
    return out


def uses_folder(cfg: dict, plans: Sequence[dict]) -> bool:
    """Whether any clip of footage/ may end up behind a graphic: then none of them is to be deleted."""
    try:
        whole = setting(cfg)
    except (UserError, PlanError):
        return True
    if whole is not None and asked({"backdrop": whole}).project:
        return True
    for plan in plans:
        for _, _, entry in graphics_of(plan):
            try:
                ask = asked(entry)
            except PlanError:                                  # nobody knows what it asks for: it may be any of them
                return True
            if ask is not None and ask.project:
                return True
    return False
