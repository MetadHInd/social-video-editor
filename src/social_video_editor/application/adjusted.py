"""The settings `sve make` adjusted (the music level under the voice), kept in <project>/review.json:

    "settings"       {section: {key: value}}   what it renders with
    "settings_from"  {section: {key: value}}   what the project said when it was adjusted: that setting and
                                               the ones it was worked out with (BASIS: the track, the other levels)

`sve make` and `sve render` both use them over the project's own. When any of those values changed in the project
since, the adjusted ones of that section are not used: what a person writes later wins, and a level measured with
another track says nothing. Nor is one that names no setting, or has a value of another kind. Nor does `sve render`
use one of a review.json that does not say what the project had (an older version wrote it): nobody knows whether it
still holds, until `sve make` runs again. A project `sve make` never adjusted has none.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import math

from ..domain import review
from ..domain.models import Project
from ..log import log
from .services import Services

BASIS = {"music": ("file", "playlist", "compose", "relative_to_voice", "under_voice_db", "under_pause_db", "intro_db",
                   "volume_with_voice_db", "volume_without_voice_db", "ducking", "ducking_asmr", "ducking_ratio")}


@dataclasses.dataclass
class Adjusted:
    """What a review.json says, told apart ("section.key" in the lists)."""
    held: dict = dataclasses.field(default_factory=dict)            # {section: {key: value}}: they are used
    changed: list[str] = dataclasses.field(default_factory=list)    # the project changed since
    unknown: list[str] = dataclasses.field(default_factory=list)    # it does not say what the project had
    wrong: list[str] = dataclasses.field(default_factory=list)      # no such setting, or not a value for it


def _own(project: Project, section: str, key: str):
    """A setting of the project as review.json can hold it."""
    values = project.cfg.get(section)
    value = values.get(key) if isinstance(values, dict) else None
    return json.loads(json.dumps(value, default=str))


def _fits(project: Project, section: str, key: str, value) -> bool:
    """Whether a value read from review.json may take the place of that setting: it exists, and it is of its kind."""
    values = project.cfg.get(section)
    if not isinstance(values, dict) or key not in values:
        return False
    own = values[key]

    def number(x) -> bool:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)

    if own is None:
        return number(value) or isinstance(value, (str, bool))
    return number(value) if number(own) else type(value) is type(own)


def split(project: Project, saved, older: bool = False) -> Adjusted:
    """The adjusted settings of a review.json: the ones that hold and the ones that do not. older: the ones that do
    not say what the project had hold too."""
    saved = saved if isinstance(saved, dict) else {}
    settings = saved.get("settings") if isinstance(saved.get("settings"), dict) else {}
    before = saved.get("settings_from") if isinstance(saved.get("settings_from"), dict) else {}
    out = Adjusted()
    for section, values in settings.items():
        if not isinstance(values, dict):
            out.wrong.append(str(section))
            continue
        was = before.get(section) if isinstance(before.get(section), dict) else {}
        moved = any(_own(project, section, k) != v for k, v in was.items())
        for key, value in values.items():
            name = f"{section}.{key}"
            if not _fits(project, section, key, value):
                out.wrong.append(name)
            elif moved:
                out.changed.append(name)
            elif key not in was and not older:
                out.unknown.append(name)
            else:
                out.held.setdefault(section, {})[key] = copy.deepcopy(value)
    return out


def load(svc: Services, project: Project, older: bool = False) -> dict:
    """The adjusted settings the project uses, said in the log (and the ones it does not)."""
    got = split(project, svc.projects.read_json(project.dir / review.REVIEW_FILE), older)
    if got.held:
        log(f"Settings adjusted by sve make ({review.REVIEW_FILE}): {told(got.held)}")
    if got.changed:
        log(f"Settings adjusted by sve make, not used (the project changed since): {', '.join(got.changed)}")
    if got.unknown:
        log(f"Settings adjusted by an older sve make, not used: {', '.join(got.unknown)} (run sve make again to use them)")
    if got.wrong:
        log(f"{review.REVIEW_FILE}: not used, no such setting or not a value for it: {', '.join(got.wrong)}")
    return got.held


def record(project: Project, adjust: dict) -> dict:
    """What review.json keeps of the adjusted settings ({} without any)."""
    if not adjust:
        return {}
    return {"settings": adjust, "settings_from": {s: {k: _own(project, s, k) for k in dict.fromkeys([*BASIS.get(s, ()), *values])}
                                                  for s, values in adjust.items()}}


def told(settings: dict) -> str:
    return ", ".join(f"{s}.{k}={v!r}" for s, values in settings.items() for k, v in values.items())


def with_settings(project: Project, adjust: dict) -> Project:
    """The project with adjusted settings over its own."""
    if not adjust:
        return project
    cfg = copy.deepcopy(project.cfg)
    for section, values in adjust.items():
        if isinstance(cfg.get(section), dict):
            cfg[section].update(values)
        else:
            cfg[section] = copy.deepcopy(values)
    return dataclasses.replace(project, cfg=cfg)
