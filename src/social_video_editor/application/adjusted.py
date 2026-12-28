"""The settings `sve make` adjusted (the music level under the voice), kept in <project>/review.json:

    "settings"       {section: {key: value}}   what it renders with
    "settings_from"  {section: {key: value}}   what the project said when it was adjusted

`sve make` and `sve render` both use them over the project's own. One whose value in the project changed
since is not used: what a person writes later wins. Nor does `sve render` use one of a review.json that does not say what
the project had (an older version wrote it): nobody knows whether it still holds, until `sve make` runs again. A project `sve make` never adjusted has none.
"""
from __future__ import annotations

import copy
import dataclasses

from ..domain import review
from ..domain.models import Project
from ..log import log
from .services import Services


def _own(project: Project, section: str, key: str):
    values = project.cfg.get(section)
    return values.get(key) if isinstance(values, dict) else None


def split(project: Project, saved, older: bool = False) -> tuple[dict, list[str], list[str]]:
    """(the adjusted settings of a review.json that hold, ["section.key"] of the ones the project changed since, …of the ones
    that do not say what the project had). older: these hold too."""
    saved = saved if isinstance(saved, dict) else {}
    settings = saved.get("settings") if isinstance(saved.get("settings"), dict) else {}
    before = saved.get("settings_from") if isinstance(saved.get("settings_from"), dict) else {}
    held: dict = {}
    changed: list[str] = []
    unknown: list[str] = []
    for section, values in settings.items():
        if not isinstance(values, dict):
            continue
        was = before.get(section) if isinstance(before.get(section), dict) else {}
        for key, value in values.items():
            if key in was and _own(project, section, key) != was[key]:
                changed.append(f"{section}.{key}")
            elif key not in was and not older:
                unknown.append(f"{section}.{key}")
            else:
                held.setdefault(section, {})[key] = copy.deepcopy(value)
    return held, changed, unknown


def load(svc: Services, project: Project, older: bool = False) -> dict:
    """The adjusted settings the project uses, said in the log (and the ones it no longer does)."""
    held, changed, unknown = split(project, svc.projects.read_json(project.dir / review.REVIEW_FILE), older)
    if held:
        log(f"Settings adjusted by sve make ({review.REVIEW_FILE}): {told(held)}")
    if changed:
        log(f"Settings adjusted by sve make, not used (the project changed them since): {', '.join(changed)}")
    if unknown:
        log(f"Settings adjusted by an older sve make, not used: {', '.join(unknown)} (run sve make again to use them)")
    return held


def record(project: Project, adjust: dict) -> dict:
    """What review.json keeps of the adjusted settings ({} without any)."""
    if not adjust:
        return {}
    return {"settings": adjust, "settings_from": {s: {k: copy.deepcopy(_own(project, s, k)) for k in values}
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
