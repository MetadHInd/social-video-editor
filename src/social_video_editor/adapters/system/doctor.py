"""`sve doctor`: what the engine needs on this machine and what is missing.

Every check gives (status, name, detail): "ok", "missing" (required: renders will fail) or
"optional" (a part that is not installed; the hint says how to get it). Nothing is installed,
downloaded or loaded here; heavy libraries are only looked up, not imported.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

from ...domain.decide import settings as decider_settings
from ..files.workspace import subdir, workspace
from . import fonts
from .tools import FFMPEG, FFPROBE, ffmpeg_version, user_cache_dir

# FFmpeg filters and encoders the engine's commands use
REQUIRED_FILTERS = ("xfade", "overlay", "scale", "crop", "pad", "fps", "format", "eq", "lut3d", "colorspace",
                    "vibrance", "colorbalance", "colortemperature", "colorchannelmixer", "cas", "boxblur", "vignette",
                    "tpad", "fade", "ebur128", "alimiter", "acompressor", "sidechaincompress", "afftdn", "deesser",
                    "equalizer", "highpass", "atempo", "amix", "acrossfade", "blackdetect", "freezedetect")
REQUIRED_ENCODERS = ("libx264", "aac")
OPTIONAL_PARTS = (     # (name, module to look for, what it is for, how to get it)
    ("graphics", "skia", "animated graphics (sve graphic, graphic shots)", 'pip install "social-video-editor[graphics]"'),
    ("vision", "sentence_transformers", "product detection and search by text", 'pip install "social-video-editor[vision]"'),
    ("enhance", "spandrel", "enlarging small photos with a model (sve enhance)", 'pip install "social-video-editor[enhance]"'),
    ("music download", "yt_dlp", "sve music", 'pip install "social-video-editor[music]"'),
)
Check = tuple[str, str, str]


def _listing(flag: str) -> str:
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", flag], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout or ""


def listed_names(text: str) -> set[str]:
    """Names in an `ffmpeg -filters` / `-encoders` listing (the second column of each entry)."""
    names = set()
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith(("Filters:", "Encoders:", " ---", " ===")):
            names.add(parts[1])
    return names


def ffmpeg_checks() -> list[Check]:
    if not (shutil.which(FFMPEG) or Path(FFMPEG).is_file()):
        return [("missing", "FFmpeg", "not found: install FFmpeg 7 or newer and put ffmpeg / ffprobe on PATH")]
    version = ffmpeg_version()
    out: list[Check] = [("ok", "FFmpeg", f"{'.'.join(map(str, version)) if version else 'version unknown'} ({FFMPEG})")]
    if not (shutil.which(FFPROBE) or Path(FFPROBE).is_file()):
        out.append(("missing", "ffprobe", "not found next to ffmpeg"))
    if version and version < (7, 0):
        out.append(("missing", "FFmpeg version", "the engine needs FFmpeg 7 or newer"))
    filters, encoders = listed_names(_listing("-filters")), listed_names(_listing("-encoders"))
    lacking = [f for f in REQUIRED_FILTERS if f not in filters]
    out.append(("missing", "FFmpeg filters", f"this build lacks: {', '.join(lacking)}") if lacking else
               ("ok", "FFmpeg filters", f"all {len(REQUIRED_FILTERS)} the engine uses"))
    lacking = [e for e in REQUIRED_ENCODERS if e not in encoders]
    out.append(("missing", "FFmpeg encoders", f"this build lacks: {', '.join(lacking)}") if lacking else
               ("ok", "FFmpeg encoders", ", ".join(REQUIRED_ENCODERS)))
    out.append(("ok", "Rubber Band", "time-stretch for AutoMix") if "rubberband" in filters or shutil.which("rubberband")
               else ("optional", "Rubber Band", "AutoMix beat matching uses it when present (brew / apt install rubberband)"))
    return out


def font_checks() -> list[Check]:
    text, _ = fonts.find_font_file("")
    emoji = fonts.emoji_font()
    return [("ok", "Text font", str(text)) if text else
            ("missing", "Text font", "no bold sans-serif font found (install Inter or DejaVu Sans)"),
            ("ok", "Emoji font", str(emoji)) if emoji else
            ("optional", "Emoji font", "emoji in texts are drawn only with a color emoji font (e.g. Noto Color Emoji)")]


def part_checks(graphics=None, visual=None, upscaler=None, settings: dict | None = None) -> list[Check]:
    settings = settings or {}
    out: list[Check] = []
    for name, module, purpose, hint in OPTIONAL_PARTS:
        if importlib.util.find_spec(module) is None:
            out.append(("optional", name, f"not installed — {purpose}: {hint}"))
            continue
        detail = purpose
        if name == "vision" and visual is not None and not visual.downloaded(settings.get("vision") or {}):
            out.append(("optional", name, "installed; the models (≈1.2 GB) are downloaded the first time: sve products <project>"))
            continue
        if name == "enhance" and upscaler is not None:
            why = upscaler.ready(settings.get("enhance") or {})
            if why:
                out.append(("optional", name, f"installed, not ready — {why}"))
                continue
        out.append(("ok", name, detail))
    out.append(("ok", "speech to text", "faster-whisper") if importlib.util.find_spec("faster_whisper") else
               ("missing", "speech to text", "faster-whisper is not installed (pip install faster-whisper)"))
    return out


def transcription_checks(transcriber=None, settings: dict | None = None) -> list[Check]:
    """Which engine transcription.engine picks here (nothing is loaded; only packages are looked up)."""
    choose = getattr(transcriber, "choose", None)
    if choose is None:
        return []
    t = (settings or {}).get("transcription") or {}
    engine = choose(t)
    wanted = str(t.get("engine") or "faster-whisper")
    others = [f"{e.name}: {why}" for e in transcriber.engines() if e is not engine and (why := e.ready(t))]
    return [("ok", "transcription engine", f"{engine.name} on {engine.device} (transcription.engine: {wanted})"
             + (f"; not available — {'; '.join(others)}" if others and wanted != engine.name else ""))]


def face_check() -> Check:
    """Framing on the presenter's face (framing.face, the explainer recipe)."""
    if importlib.util.find_spec("cv2") is None:
        return "optional", "face framing", "OpenCV is not installed"
    from ..opencv.faces import detector_state

    state = detector_state()
    if state is None:
        return "optional", "face framing", "this OpenCV has no face detector; shots keep the configured focus"
    name, ready = state
    if ready:
        return "ok", "face framing", f"{name} face detector (framing.face)"
    return "optional", "face framing", "the face model (≈230 KB) is downloaded on first use with framing.face: true"


def decider_checks(classifier=None, reasoner=None, settings: dict | None = None) -> list[Check]:
    """The decider's local models (decider.*): the small zero-shot classifier (installed, downloaded) and
    the language model server (running, model pulled). Nothing is downloaded, loaded or started; the
    server is only asked for its list of models (a local request; none with SVE_OFFLINE)."""
    s = decider_settings(settings)
    use = "decider.enabled: auto or true" if str(s["enabled"]).lower() in ("false", "none", "0", "no") else None
    out: list[Check] = []
    for name, part, model in (("decider: classifier", classifier, s["nli_model"]),
                              ("decider: language model", reasoner, s["llm_model"])):
        if part is None:
            continue
        why = part.ready({**s, "llm_start": False})      # a check never starts the server
        can_start = getattr(part, "can_start", None)
        if why and "not running" in why and callable(can_start) and can_start(s):
            out.append(("ok", name, f"{model}: Ollama is not running — the engine starts it when a video needs it "
                                    "and stops it afterwards (decider.llm_start)"))
        elif why:
            out.append(("optional", name, f"{why} — closed questions the rules are unsure of"))
        else:
            out.append(("ok", name, f"{model}" + (f" (used with {use})" if use else "")))
    return out


def footage_checks(sources: dict | None) -> list[Check]:
    """The b-roll sources (`sve broll`): which can be used now and what the others lack (an API key
    in an environment variable, a program). Nothing is contacted."""
    out: list[Check] = []
    for name in sorted(sources or {}):
        why = sources[name].ready()
        out.append(("optional", f"b-roll: {name}", why) if why else ("ok", f"b-roll: {name}", f"{sources[name].kind} footage"))
    return out


def browser_check() -> Check:
    """Chrome, for the scenes of renderer/ (docs/RENDERER.md)."""
    from ..revideo.chrome import find_chrome
    found = find_chrome()
    return ("ok", "Chrome", f"{found} (scenes drawn with Revideo)") if found else (
        "optional", "Chrome", "not found — only for scenes drawn with Revideo: install Chrome, Chromium or Edge, or set $SVE_CHROME")


def montage_checks(subjects=None, montages=None) -> list[Check]:
    """What the `edit` recipe does better with: cut-out subjects, 3D shots and the photos of an iPhone."""
    import importlib.util

    out: list[Check] = []
    if subjects is not None:
        why = subjects.problem()
        out.append(("optional", "Cut-out subjects", why) if why else ("ok", "Cut-out subjects", "Apple Vision"))
    if montages is not None:
        why = montages.problem_3d()
        out.append(("optional", "3D montages", why) if why else ("ok", "3D montages", "Blender"))
    heic = importlib.util.find_spec("pillow_heif") is not None
    out.append(("ok", "HEIC photos", "pillow-heif") if heic else
               ("optional", "HEIC photos", 'not readable: pip install "social-video-editor[heic]"'))
    return out


def workspace_checks(packs: list[str] | None = None) -> list[Check]:
    ws = workspace()
    projects = subdir("projects")
    n = sum(1 for p in projects.iterdir() if p.is_dir()) if projects.is_dir() else 0
    out: list[Check] = [("ok", "Workspace", f"{ws} ({n} projects)")]
    if packs is not None:
        out.append(("ok", "Packs", ", ".join(packs)) if packs else
                   ("optional", "Packs", "none (packs/<name>/pack.yaml gives graphics a channel's look)"))
    cache = user_cache_dir()
    out.append(("ok", "User cache", str(cache)))
    for var, purpose in (("SVE_WORKSPACE", "workspace folder"), ("SVE_JOBS", "shots rendered at once"),
                         ("SVE_HWACCEL", "hardware acceleration")):
        if os.environ.get(var):
            out.append(("ok", f"${var}", f"{os.environ[var]} ({purpose})"))
    return out


def diagnose(svc=None, settings: dict | None = None) -> list[Check]:
    """Every check, in the order they are shown."""
    packs = svc.packs.available() if svc is not None and getattr(svc, "packs", None) is not None else None
    return [*ffmpeg_checks(), *font_checks(),
            *part_checks(getattr(svc, "graphics", None), getattr(svc, "visual", None), getattr(svc, "upscaler", None), settings),
            *transcription_checks(getattr(svc, "transcriber", None), settings),
            face_check(), browser_check(),
            *montage_checks(getattr(svc, "subjects", None), getattr(svc, "montages", None)), *decider_checks(getattr(svc, "classifier", None), getattr(svc, "reasoner", None), settings),
            *footage_checks(getattr(svc, "footage", None)), *workspace_checks(packs)]


def doctor_lines(checks: list[Check]) -> list[str]:
    mark = {"ok": "OK ", "missing": "!! ", "optional": "-- "}
    lines = [f"{mark[status]} {name}: {detail}" for status, name, detail in checks]
    missing = sum(1 for c in checks if c[0] == "missing")
    optional = sum(1 for c in checks if c[0] == "optional")
    lines.append(f"{'Ready' if not missing else f'{missing} problem(s) to fix'}"
                 f"{f' · {optional} optional part(s) not set up' if optional else ''}")
    return lines
