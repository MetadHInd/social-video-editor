"""Which clips of footage/ a project uses: the one rule behind the `used` flag of credits.json
(`sve broll`) and behind what `sve broll --clean --yes` may delete.

A clip is in use when anything the project says leads to it: any text of its plans or of its project file
(keys too), a value of its script or of another .md next to it, or a link inside a source folder. A text leads to a clip when it writes its file name (in any
folder or case) or when, read as a path, it is that same file on disk — by another spelling, through a
link, or as the folder that holds it. When in doubt the answer is yes: a clip kept costs some
megabytes, a clip deleted may be the only copy.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..domain import footage
from ..domain.models import Project
from .backdrops import uses_folder
from .services import Services


class Unreadable(Exception):
    """Something that may name clips is there but cannot be read (its message: the file's name)."""


@dataclass
class Named:
    """What a project names: its texts, and which of them are files or folders on disk."""
    texts: list[str]
    paths: list[Path]


def script_texts(svc: Services, project: Project) -> list[str]:
    """The project's script and every other .md next to it (script.md and guion.md may both be there, or an
    earlier draft): any of them may name clips. Unreadable when one is there but cannot be read."""
    chosen = str((project.cfg.get("script") or {}).get("file") or "script.md")
    others = sorted(n for n in svc.projects.names_in(project.dir) if n.lower().endswith(".md") and not n.startswith("."))
    out = []
    for name in dict.fromkeys([chosen, *others]):
        path = project.dir / Path(name).expanduser()
        if not svc.projects.is_there(path) or svc.projects.is_folder(path):
            continue                        # most recipes have no script
        text = svc.projects.read_text(path)
        if text is None:
            raise Unreadable(name)
        out.append(text)
    return out


def named_by(svc: Services, project: Project, plans: list[dict], skip: tuple[str, ...] = ()) -> Named:
    """Everything these plans (without the keys in `skip`), the project's file and its scripts name."""
    scripts = script_texts(svc, project)
    texts = footage.strings_in(plans, skip) + footage.strings_in(
        [project.sources, project.settings, project.cfg, svc.projects.project_data(project)])
    values = [v for script in scripts for v in footage.values_in(script)]
    # footage behind the graphics, whichever it turns out to be
    cues = [svc.projects.translate_cue({"backdrop": v}) for v in values]                 # (a script that is not planned yet)
    behind = [project.dir / footage.FOLDER] if uses_folder(project.cfg, [*plans, {"cutaways": cues}]) else []
    linked = [p for s in project.sources for p in svc.projects.links_in(Path(str(s["path"])))]
    return Named([*texts, *scripts, svc.projects.read_text(project.file) or "" if project.file else ""],
                 [*svc.projects.named_paths(project, [*texts, *values]), *linked, *behind])


def versions_naming(svc: Services, project: Project) -> dict[str, Named]:
    """{the plan a rendered version was made with ("v3/plan_used.json"): what it names}: without those clips it could not be rendered
    again. Unreadable when one of those plans cannot be read."""
    out = {}
    for name, plan in svc.projects.used_plans(project).items():
        if plan is None:
            raise Unreadable(name)
        texts = footage.strings_in(plan)
        out[name] = Named(texts, svc.projects.named_paths(project, texts))
    return out


def in_use(svc: Services, project: Project, file: str, named: Named) -> bool:
    """Whether a recorded clip ("footage/<name>") is one of the things named."""
    return footage.mentions(named.texts, file) or any(svc.projects.leads_to(project, p, file) for p in named.paths)


def read_plans(svc: Services, project: Project) -> list[dict]:
    """plan.json, plan_previous.json and any other plan*.json kept next to them; Unreadable when one of them is
    not a plan (broken JSON, or JSON that is not one). Their keys may be in Spanish."""
    plans = []
    for name in sorted(n for n in svc.projects.names_in(project.dir)
                       if n.lower().startswith("plan") and n.lower().endswith(".json")):
        data = svc.projects.read_plan(project.dir / name)
        if data is None:
            raise Unreadable(name)
        plans.append(data)
    return plans


def read_entries(svc: Services, folder: Path) -> list[dict]:
    """credits.json of a folder as it is, entries that name no file included (they are kept as they are); []
    when there is none, Unreadable when it is there but is not a list of records (it is never overwritten then)."""
    path = folder / footage.RECORD
    if not svc.projects.is_there(path):
        if svc.projects.is_there(folder) and not svc.projects.is_folder(folder):    # a link to a disk not connected
            raise Unreadable(footage.RECORD)
        return []
    data = svc.projects.read_json(path)
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data) or (data and not any(map(footage.has_file, data))):
        raise Unreadable(footage.RECORD)
    return data
