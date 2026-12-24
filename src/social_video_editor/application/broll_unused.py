"""Use case: the third-party clips a project does not use any more (`sve broll <project> --clean [--yes]`;
`--unused` is the same).

`sve broll` keeps every clip it downloaded in footage/ (one that was turned down later, or replaced
with --force, stays there with `"used": false` in credits.json), and its search answers in the project
cache. This lists them with their size; only with `yes` are they deleted: the clip, its record in
credits.json, the frame the decider looked at, and the search cache.

What is deleted is only what is certainly the clip `sve broll` downloaded and nobody uses: a regular file
inside footage/ whose records all say it is unused and whose content is the one recorded (sha256). Never: a
clip the project or one of its rendered versions names (footage_use.py), whatever its record says; a file that
changed, or whose record has no hash to tell; a link or what is behind one, there or not; a path that leaves
footage/. Without a plan, or when a plan, a script or credits.json cannot be read, nothing is deleted at all.
"""
from __future__ import annotations

from pathlib import Path

from ..domain import footage
from ..domain.broll_text import say, translate
from ..domain.models import Project, UserError
from ..log import log
from .footage_use import Named, Unreadable, in_use, named_by, read_entries, read_plans, versions_naming
from .services import Services

STALE = "its record says it is used, though nothing in the project names it (sve broll <project> brings the record up to date)"
NO_PLAN = "there is no plan.json, so there is no telling which clips are used (sve plan <project> makes one)"
NO_HASH = "its record has no hash, so there is no telling it is still the clip that was downloaded (delete it by hand)"
RECORD_LEFT = "it could not be written ({why}); the records of the deleted clips are still in it"


def _untouchable(svc: Services, project: Project, record: dict, records: list[dict], versions: dict[str, Named]) -> str | None:
    """Why a clip nothing in the project names is left alone all the same (None: it may be deleted)."""
    file = str(record["file"])
    folder, path = project.dir / footage.FOLDER, project.dir / file
    if record.get("used") is not False:
        return STALE
    if not footage.inside_folder(file):
        return "its record points outside footage/"
    there = svc.projects.is_there(path)
    if there and not svc.projects.is_plain_file(path, folder):
        return "it is a link, or it is inside one"
    if not there and not svc.projects.is_gone(path, folder):
        return "it cannot be reached now (is it on a disk that is not connected?)"
    if any(r.get("used") is not False and (r["file"] == file or svc.projects.same_file(path, project.dir / r["file"]))
           for r in records):
        return "another record of the same file does not say it is unused"
    shown = [v for v, named in versions.items() if in_use(svc, project, file, named)]
    if shown:
        return f"the rendered version {shown[0].split('/')[0]} shows it: without it that version could not be rendered again"
    if not there:
        return None
    if not record.get("sha256"):
        return NO_HASH
    try:
        same = svc.projects.file_hash(path) == record["sha256"]
    except OSError as e:
        return f"it cannot be read ({e.strerror or e})"
    return None if same else "it is not the file that was downloaded: it was changed or replaced"


def unused_footage(svc: Services, project: Project, delete: bool = False) -> dict:
    """→ {"clips": [{"file", "bytes", "exists", "source", "query"}] (with delete: the ones that are gone now),
    "kept": [file…] (marked unused but the project names them), "skipped": [{"file", "why"}] (never deleted),
    "failed": [{"file", "why"}] (they should have been deleted and are still there), "cache": [{"file", "bytes"}],
    "bytes", "deleted", "blocked": why nothing can be cleaned, or None}."""
    folder = project.dir / footage.FOLDER
    if not delete or not svc.projects.is_folder(folder):
        return _unused(svc, project, delete)
    with svc.projects.locked(folder):       # the record is read, judged and written without anyone in between
        return _unused(svc, project, delete)


def _unused(svc: Services, project: Project, delete: bool) -> dict:
    out = {"clips": [], "kept": [], "skipped": [], "failed": [], "cache": [], "bytes": 0, "deleted": False, "blocked": None}
    try:
        entries = read_entries(svc, project.dir / footage.FOLDER)
    except Unreadable as e:
        return _blocked(out, f"{footage.FOLDER}/{e}, the record of where the clips come from, cannot be read (fix its JSON first)",
                        delete)
    if not svc.projects.exists(project.plan_path):
        return _blocked(out, NO_PLAN, delete)
    try:
        named, versions = named_by(svc, project, read_plans(svc, project)), versions_naming(svc, project)
    except Unreadable as e:
        return _blocked(out, f"{e} cannot be read, so there is no telling which clips it uses (fix it first)", delete)
    records = [r for r in entries if footage.has_file(r)]
    for r in sorted(records, key=lambda r: r["file"]):
        file = r["file"]
        if not footage.possible_name(file):
            out["skipped"].append({"file": ascii(file), "why": "no file can have that name (fix its record)"})
            continue
        if in_use(svc, project, file, named):
            if r.get("used") is False:
                out["kept"].append(file)
            continue
        why = _untouchable(svc, project, r, records, versions)
        if why:
            out["skipped"].append({"file": file, "why": why})
        elif all(c["file"] != file for c in out["clips"]):
            out["clips"].append({"file": file, "bytes": svc.projects.file_size(project.dir / file),
                                 "exists": svc.projects.exists(project.dir / file), "source": r.get("source"),
                                 "query": r.get("query")})
    search = f"{project.cache.name}/{footage.SEARCH_CACHE}"
    if svc.projects.exists(project.dir / search):
        out["cache"].append({"file": search, "bytes": svc.projects.file_size(project.dir / search)})
    if delete and (out["clips"] or out["cache"]):
        _delete(svc, project, out, entries)
    out["bytes"] = sum(c["bytes"] for c in out["clips"] + out["cache"])
    if out["deleted"]:
        log(f"B-roll: deleted {len(out['clips'])} unused clips and {len(out['cache'])} cache files ({footage.megabytes(out['bytes'])})")
    return out


def _delete(svc: Services, project: Project, out: dict, entries: list[dict]) -> None:
    """Deletes what `out` lists, and leaves in it only what is really gone (the rest goes to "failed")."""
    def gone(x: dict) -> bool:
        try:
            svc.projects.delete_file(project.dir / x["file"])
            return True
        except OSError as e:                # locked, open in another program, a read-only folder
            out["failed"].append({"file": x["file"], "why": str(e.strerror or e)})
            return False

    clips = [c for c in out["clips"] if gone(c)]
    files = {c["file"] for c in clips}
    if files:
        try:
            svc.projects.replace_json(project.dir / footage.FOLDER / footage.RECORD, [r for r in entries if r.get("file") not in files])
        except OSError as e:
            out["failed"].append({"file": f"{footage.FOLDER}/{footage.RECORD}", "why": RECORD_LEFT.format(why=e.strerror or e)})
            clips = [c for c in clips if c["exists"]]          # of the others there was only the record
    for c in clips:
        svc.projects.remove(project.cache / footage.FRAMES / f"{Path(c['file']).stem}.jpg")
    out.update(clips=clips, cache=[c for c in out["cache"] if gone(c)], deleted=True)


def _blocked(out: dict, why: str, delete: bool) -> dict:
    if delete:
        raise UserError(f"Nothing was deleted: {why}")
    return {**out, "blocked": why}


def unused_lines(result: dict, shown: int = 20, language: str = "en") -> list[str]:
    """What `sve broll --clean` prints, in `language` (the project's)."""
    def tell(template: str, **values) -> str:
        return say(template, language, **values)

    if result["blocked"]:
        return [tell("Nothing is cleaned: {why}", why=translate(result["blocked"], language))]
    clips, cache = result["clips"], result["cache"]
    lines = []
    if clips or cache:
        lines.append(tell("B-roll deleted: {clips} clips, {cache} cache files · {size}" if result["deleted"] else
                          "B-roll not used by the project: {clips} clips, {cache} cache files · {size}",
                          clips=len(clips), cache=len(cache), size=footage.megabytes(result["bytes"])))
        for c in clips[:shown]:
            missing = "" if c["exists"] else " " + tell("(file already gone: only its record)")
            query = f" · “{c['query']}”" if c.get("query") else ""
            lines.append(f"  {c['file']} · {footage.megabytes(c['bytes'])}{query}{missing}")
        if len(clips) > shown:
            lines.append("  " + tell("… {n} more", n=len(clips) - shown))
        if clips:
            lines.append("  " + tell("Other projects are not looked at: one that names these clips by their path would miss them"))
        lines += [f"  {c['file']} · {footage.megabytes(c['bytes'])} {tell('(search answers, cached a day)')}" for c in cache]
        if not result["deleted"]:
            lines.append(tell("Nothing was deleted. To delete them: sve broll <project> --clean --yes"))
    elif not result["skipped"] and not result["failed"]:
        lines.append(tell("B-roll: every clip in footage/ is used; no search cache to clean."))
    lines += [tell("⚠ Not deleted: {file} — {why}", file=x["file"], why=translate(x["why"], language)) for x in result["failed"]]
    if result["kept"]:
        lines.append(tell("Kept: {n} clips marked unused that the project still names ({files})", n=len(result["kept"]),
                          files=", ".join(result["kept"][:3]) + (" …" if len(result["kept"]) > 3 else "")))
    lines += [tell("Never touched: {file} — {why}", file=x["file"], why=translate(x["why"], language))
              for x in result["skipped"][:shown]]
    if len(result["skipped"]) > shown:
        lines.append(tell("… {n} more", n=len(result["skipped"]) - shown))
    return lines
