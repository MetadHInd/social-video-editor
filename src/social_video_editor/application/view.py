"""Use case: summary of the plan and the timeline (with the same beat alignment as the render)."""
from __future__ import annotations

import copy
from pathlib import Path

from ..domain.graphics.backing import asked
from ..domain.models import Project, UserError
from ..domain.pieces import Group
from ..domain.timebase import mmss
from ..domain.timeline import absolute_texts
from . import backdrops
from .cutaways import arrange, place_cutaways, project_files
from .graphic import LANDSCAPE, VERTICAL, asks_neighbours, plan_graphic, preview
from .render import prepare_edit
from .services import Services


def load_plan(svc: Services, project: Project) -> dict:
    plan = svc.projects.load_plan(project)
    if plan is None:
        raise UserError("There is no plan.json; run first: sve plan <project>")
    return plan


def view_lines(svc: Services, project: Project) -> list[str]:
    cfg = copy.deepcopy(project.cfg)
    plan, infos, analyses, _, tl = prepare_edit(svc, project, load_plan(svc, project), cfg)
    lines = [f"{project.name} — recipe '{project.recipe}' — {len(tl)} shots — {tl.total:.1f} s"]

    def shot_line(clip) -> str:
        fx = ",".join(e["type"] for e in clip.data.get("effects", []))
        return (f" {clip.index:>2} [{mmss(clip.out_start)}–{mmss(clip.out_end)}] {clip.piece.describe()} "
                f"{clip.piece.transition:<12} {clip.piece.role:<10} {fx}").rstrip()

    fps = int(cfg["output"]["fps"])
    for item in tl.sequence.children():
        if isinstance(item, Group):
            shots = item.shots()
            lines.append(f"    group '{item.label}': {len(shots)} shots, {item.duration(fps, cfg):.2f} s")
        for shot in item.shots():
            lines.append(shot_line(tl[shot.index]))
    for tx in absolute_texts(plan, tl):
        lines.append(f"   text [{mmss(tx['start'])}–{mmss(tx['end'])}] ({tx.get('style', 'simple')}) {tx['text']}")
    placed, warnings = place_cutaways(svc, cfg, plan, tl, int(cfg["output"]["width"]), int(cfg["output"]["height"]),
                                      base=project.dir, infos=infos, analyses=analyses)
    for c in placed:
        lines.append(f"   cutaway [{mmss(c.start)}–{mmss(c.end)}] {c.kind} {c.label}"
                     + (" (over the picture)" if c.overlay else ""))
    lines += [f"   ⚠ {w}" for w in warnings]
    return lines


def preview_shot(svc: Services, project: Project, cfg: dict, number: int, out: Path) -> list[Path]:
    """`sve graphic <project> --shot N`: graphic shot N of the plan alone. One whose template asks for its
    neighbours gets the spec the render gives it, so the plan is put on the timeline first."""
    plan, name = load_plan(svc, project), f"shot{number}"
    spec = project_files(svc, project.dir, plan_graphic(plan, number))
    ask = asked(spec)
    chosen = ask.project if ask is not None else backdrops.setting(cfg) is not None and "backdrop" not in spec      # what is behind it
    if not asks_neighbours(spec) and not chosen:
        return preview(svc, cfg, spec, out, name=name)
    cfg = copy.deepcopy(cfg)
    plan, infos, analyses, _, tl = prepare_edit(svc, project, copy.deepcopy(plan), cfg)
    index = [k.index for k in tl if k.piece.kind == "graphic"][number - 1]
    return [path for W, H in (VERTICAL, LANDSCAPE)
            for path in preview(svc, cfg, arrange(svc, cfg, plan, tl, W, H, infos, analyses, project.dir).shots[index],
                                out, sizes=((W, H),), name=name)]
