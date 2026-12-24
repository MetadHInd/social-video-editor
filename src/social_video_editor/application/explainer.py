"""Use case: the explainer plan — a script (script.md) and the presenter's recording become the
main track and its cutaways (domain/script.py, script_align.py, explainer.py, cutaways.py)."""
from __future__ import annotations

from collections import Counter

from ..domain import director, director_flow, explainer, script_align, shorts, support
from ..domain.backdrop import has_picture
from ..domain.graphics import TEMPLATES
from ..domain.models import PlanError, Project
from ..domain.script import GRAPHIC, parse_script
from ..domain.suggest_solid import is_recording
from ..domain.timebase import mmss
from ..domain.timeline import compute_timeline
from ..log import log
from .cutaways import TOGETHER, place_cutaways, project_files
from .decide import run_decided
from .graphic import build_scene, graphics_theme, tell_unknown_keys
from .services import Services
from .transitions import busy

MAX_LOG_LINES = 12
SCREEN_FOLDERS = ("", "photos", "fotos", "screens", "screenshots", "capturas", "pantallas", "images", "imagenes")
MAX_SCREENS = 200           # pictures looked at for screenshots the script may name


def script_plan(svc: Services, project: Project, analyses: list[dict], infos: list[dict] | None = None) -> dict:
    """plan.json from the script: every sentence found in the recording (the chosen take), joined into
    shots in script order, and one cutaway per cue. Pauses are shortened afterwards (application/plan.py).
    infos: the sources' media infos (a source without a picture — a voice memo — is written in the plan's
    "pictureless": the director then covers all of it)."""
    cfg = project.cfg
    name, text = svc.projects.read_script(project)
    theme = graphics_theme(svc, cfg)                     # also registers the pack's own templates
    script = parse_script(text, svc.projects.translate_cue, set(TEMPLATES))
    _check_graphics(svc, cfg, script, theme, project.dir)
    words = script_align.transcript(analyses)
    if not words:
        raise PlanError("The recording has no transcribed speech: the script cannot be matched to it "
                        "(is there a voice in the sources? check transcription.language)")
    matches = script_align.align([s.text for s in script.sentences], words, cfg,
                                 [(an or {}).get("audio") for an in analyses])
    plan = explainer.build_plan(script, matches, cfg, name)
    blind = [k for k, info in enumerate(infos or []) if not has_picture(info)]
    if blind:
        plan["pictureless"] = blind
    cues = len(plan["cutaways"])
    overlay = {name for name, t in TEMPLATES.items() if getattr(t, "overlay", False)}
    d = director.settings(cfg)
    auto_broll = bool(d["auto_broll"])
    notes_on = bool(explainer.script_settings(cfg).get("support"))
    screens: list[str] = []
    if d["auto_screen"]:
        plan["cutaways"] = director.screen_cues(plan["cutaways"], _sizes(svc, project, plan["cutaways"]))
        screens = _screenshots(svc, project, bool(d["auto_templates"])) if auto_broll else []

    def propose(decide) -> tuple[list[dict], list[dict]]:
        """The director's footage (where the presenter would stay alone too long), then notes around the
        presenter where nothing else is on screen; the plan is not changed (this may run more than once)."""
        cuts = director.propose(plan, cfg, overlay, decide=decide, screens=screens,
                                places=svc.atlas.load if svc.atlas else None) if auto_broll else []
        merged = {**plan, "cutaways": sorted(plan["cutaways"] + cuts, key=lambda c: c.get("at_sentence", 0))}
        notes = support.propose(merged, cfg.get("language", "es"), decide=decide, settings=cfg) if notes_on else []
        return cuts, notes

    if auto_broll or notes_on:
        cuts, notes = run_decided(svc, project, propose)
        if auto_broll:
            plan["cutaways"] = sorted(plan["cutaways"] + cuts, key=lambda c: c.get("at_sentence", 0))
            plan["note"] += f", {len(cuts)} b-roll proposed (sve broll fetches them)"
        if notes_on:
            plan["cutaways"] = sorted(plan["cutaways"] + notes, key=lambda c: c.get("at_sentence", 0))
            plan["note"] += f", {len(notes)} proposed overlays"
    auto = Counter(c.get("_auto") for c in plan["cutaways"] if c.get("_auto"))
    log(f"Script {name}: {len(script.sentences)} sentences, {sum(m is not None for m in matches)} found, {cues} cues"
        + (f", {auto['director']} b-roll proposed" if auto.get("director") else "")
        + (f", {auto['support']} overlays proposed" if auto.get("support") else ""))
    for line in director_lines(plan):
        log(line)
    if shorts.auto_on(cfg):                 # script.shorts: auto → stretches that stand on their own
        proposed = shorts.propose(plan["sentences"], plan["cutaways"], cfg, plan.get("shorts"))
        if proposed or plan.get("shorts"):
            plan["shorts"] = plan.get("shorts", []) + proposed
    for line in shorts.lines(plan):
        log(f"  short {line.strip()}")
    lines = []
    for s, m in zip(script.sentences, matches):
        if m is None:
            lines.append(f"  ⚠ sentence {s.index} (line {s.line}) not found in the recording: {s.text}")
        elif m["takes"] > 1:
            lines.append(f"  sentence {s.index}: {m['takes']} takes, using the one at {mmss(m['start'])} "
                         f"(match {m['score']:.0%})")
        elif m["score"] < 0.8:
            lines.append(f"  sentence {s.index}: match {m['score']:.0%} at {mmss(m['start'])}: {s.text}")
    for line in lines[:MAX_LOG_LINES]:
        log(line)
    if len(lines) > MAX_LOG_LINES:
        log(f"  … +{len(lines) - MAX_LOG_LINES} more (sve report)")
    return plan


def director_lines(plan: dict) -> list[str]:
    """What the director chose, in a line or two: the graphics it draws by itself (by kind), the footage
    it asks for, the photo cues shown as screenshots and whether the recording is a voice memo."""
    mine = [c for c in plan.get("cutaways") or [] if c.get("_auto") == "director"]
    drawn = Counter(str(c.get("template")) for c in mine if c.get("type") == "graphic")
    footage = sum(c.get("type") == "broll" for c in mine)
    lines = []
    if drawn or footage:
        kinds = ", ".join(f"{n} {t}" for t, n in drawn.most_common())
        lines.append("  director: " + ", ".join(x for x in (kinds, f"{footage} b-roll" if footage else "") if x))
    screens = sum(c.get("_auto") == "screen" for c in plan.get("cutaways") or [])
    if screens:
        lines.append(f"  director: {screens} photo cue(s) shown as a screenshot (screen)")
    if plan.get("pictureless"):
        lines.append("  director: a voice memo (no picture): every sentence gets something on screen")
    return lines


def _sizes(svc: Services, project: Project, cutaways: list[dict]) -> dict:
    """Width and height of the pictures of the photo cues (to tell a phone screenshot by its shape)."""
    out = {}
    for c in cutaways:
        name = str(c.get("file") or "")
        if c.get("type") != "photo" or not name:
            continue
        path = project.dir / name
        if not svc.projects.exists(path):
            continue
        try:
            info = svc.probe.probe(path)
        except Exception:                   # an unreadable picture: its shape is not known
            continue
        if info.get("width") and info.get("height"):
            out[name] = (int(info["width"]), int(info["height"]))
    return out


def _screenshots(svc: Services, project: Project, recordings: bool = False) -> list[str]:
    """The project's screenshots the script may name (director.screen_for), relative to the project:
    pictures in its folder or in SCREEN_FOLDERS whose name says they are one. recordings: videos whose name says
    they were recorded from a screen too."""
    out: list[str] = []
    for sub in SCREEN_FOLDERS:
        for path in svc.projects.list_files(project.dir / sub if sub else project.dir):
            name = f"{sub}/{path.name}" if sub else path.name
            if (director.is_screenshot(name) or recordings and is_recording(name)) and name not in out:
                out.append(name)
            if len(out) >= MAX_SCREENS:
                return out
    return out


def _check_graphics(svc: Services, cfg: dict, script, theme: dict, base=None) -> None:
    """Builds every graphic cue once, so a bad cue is reported now with its script line (not at render)."""
    if svc.graphics is None or svc.graphics.ready():
        return
    W, H = int(cfg["output"]["width"]), int(cfg["output"]["height"])
    for cue in script.cues:
        if cue.kind != GRAPHIC:
            continue
        tell_unknown_keys(cue.spec, f"Script line {cue.line}: ")
        try:
            build_scene(svc, cfg, project_files(svc, base, cue.spec), W, H, theme)
        except PlanError as e:
            raise PlanError(f"Script line {cue.line}: {e}") from None


def frame_plan(svc: Services, project: Project, plan: dict, infos: list[dict], analyses: list[dict]) -> None:
    """After the pauses are shortened: the transitions of the cutaways (their place is known now), punch-ins at the
    visible jump cuts and framing on the face."""
    cfg = project.cfg
    flow = bool(director.settings(cfg)["auto_transitions"]) and bool(plan.get("cutaways"))
    plan.pop(TOGETHER, None)
    if flow:
        plan[TOGETHER] = True
    else:
        director_flow.clear(plan.get("cutaways") or [])
    tl = compute_timeline(plan, cfg)
    W, H = int(cfg["output"]["width"]), int(cfg["output"]["height"])
    placed, warnings = place_cutaways(svc, cfg, plan, tl, W, H, base=project.dir, infos=infos, analyses=analyses)
    fps = int(cfg["output"]["fps"])
    if flow and (chosen := director_flow.choose(plan["cutaways"], placed, plan.get("sentences") or [], fps, tl.total, busy(tl, fps))):
        log(f"  director: {chosen} transition(s) that say how one picture leads to the next; the others dissolve")
    counts = explainer.frame_shots(plan, tl, placed, cfg, infos, analyses)
    windows = sum(c.pip for c in placed)
    log(f"Explainer: {len(tl)} shots, {tl.total:.1f} s, {len(placed)} cutaways"
        + (f" ({windows} with the presenter's window)" if windows else "") + f", {counts['punch_ins']} punch-ins"
        + (f", {counts['framed']} shots framed on the face" if counts["framed"] else ""))
    for w in warnings:
        log(f"  ⚠ {w}")
