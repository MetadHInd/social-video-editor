"""Transcriber: word-level transcription with faster-whisper in a subprocess, and the engine choice.

OpenCV and PyAV ship libraries that clash when loaded in the same process, so Whisper runs apart.

`transcription.engine` picks who runs Whisper (the words, times and filters are the same contract):
  * faster-whisper — CTranslate2 on the CPU (int8, 5-beam search): the engine of every earlier version;
  * mlx            — the same model size on the Apple GPU (adapters/mlx_whisper), optional;
  * auto           — mlx when it is installed and this is a Mac with Apple Silicon, else faster-whisper.
The default is faster-whisper: measured on an M1 Pro (scripts/bench.py --scenario analyze and the
CHANGELOG), mlx-whisper was not 2× faster and its greedy decoding changed ~9 % of the words of a real
recording, so it stays opt-in. An engine that fails falls back to faster-whisper (logged), so a broken optional part never costs a video
its subtitles.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from ...log import log

PACKAGE_ROOT = Path(__file__).resolve().parents[3]       # folder that contains social_video_editor/
NAME = "faster-whisper"
ENGINES = ("auto", "faster-whisper", "mlx")
ALIASES = {"faster_whisper": NAME, "fasterwhisper": NAME, "cpu": NAME, "ctranslate2": NAME,
           "mlx-whisper": "mlx", "mlx_whisper": "mlx", "apple": "mlx", "gpu": "mlx"}


# Approximate download size of each model (shown once, before the first download).
MODEL_SIZES = {"tiny": "75 MB", "base": "145 MB", "small": "480 MB", "medium": "1.5 GB", "large-v1": "3 GB",
               "large-v2": "3 GB", "large-v3": "3 GB", "large": "3 GB", "large-v3-turbo": "1.6 GB",
               "turbo": "1.6 GB"}
# The sizes from the smallest / least accurate to the largest: the order a fallback model is chosen in.
MODEL_ORDER = ("tiny", "base", "small", "medium", "large-v3-turbo", "large-v1", "large-v2", "large-v3")
# faster-whisper's own names → Hugging Face repos (faster_whisper.utils._MODELS, without importing it)
FASTER_WHISPER_REPOS = {size: f"Systran/faster-whisper-{size}"
                        for size in ("tiny", "base", "small", "medium", "large-v1", "large-v2", "large-v3")}
FASTER_WHISPER_REPOS.update({"large": "Systran/faster-whisper-large-v3",
                             "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
                             "turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo"})
BASE_TIMEOUT = 120.0              # seconds: start the subprocess, load the model
PER_AUDIO_SECOND = 4.0            # × the audio's length: far slower than any CPU transcribes
DOWNLOAD_TIMEOUT = 900.0          # extra when the model has to be downloaded first
UNKNOWN_DURATION = 1800.0         # the audio's length could not be measured: assume this many seconds
TIMEOUT_ENV = "SVE_TRANSCRIBE_TIMEOUT"     # seconds; overrides the computed limit (tests, slow machines)


def faster_whisper_cached(model: str | None) -> bool:
    """Cheap check (nothing imported, no network): the model is a local folder or its model.bin is complete
    in the Hugging Face cache (a download in progress is a blob without its snapshot link)."""
    model = str(model or "small")
    if Path(model).expanduser().is_dir():
        return True
    from ..clip.detector import hub_cache

    repo = FASTER_WHISPER_REPOS.get(model, model)
    snapshots = hub_cache() / ("models--" + repo.replace("/", "--")) / "snapshots"
    return snapshots.is_dir() and any((s / "model.bin").exists() for s in snapshots.iterdir())


def timeout_for(duration: float | None, cached: bool) -> float:
    """Seconds a transcription may take: 120 + 4 × the audio's length, + 900 when the model is downloaded."""
    seconds = duration if duration and duration > 0 else UNKNOWN_DURATION
    return BASE_TIMEOUT + PER_AUDIO_SECOND * float(seconds) + (0.0 if cached else DOWNLOAD_TIMEOUT)


def timeout_override(environ=None) -> float | None:
    """$SVE_TRANSCRIBE_TIMEOUT as seconds (> 0), else None (an invalid value is ignored)."""
    raw = (os.environ if environ is None else environ).get(TIMEOUT_ENV, "").strip()
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def fallback_model(wanted: str | None, cached: list[str]) -> str | None:
    """The model to retry with after `wanted` failed or ran out of time, among the `cached` ones.

    When `wanted` itself was downloaded, the trouble was not the download, so only a smaller (faster) model
    is worth a try: the largest of those. When it was not, the closest one already here: the largest that is
    not bigger than `wanted`, else the smallest of the bigger ones (a model folder or an unknown name: the
    largest one here). None when there is nothing to retry with."""
    wanted = str(wanted or "small")
    rank = {m: i for i, m in enumerate(MODEL_ORDER)}
    others = [m for m in cached if m != wanted and m in rank]
    if not others:
        return None
    if wanted not in rank:
        return max(others, key=rank.__getitem__)
    smaller = [m for m in others if rank[m] < rank[wanted]]
    if wanted in cached:
        return max(smaller, key=rank.__getitem__) if smaller else None
    if smaller:
        return max(smaller, key=rank.__getitem__)
    return min(others, key=rank.__getitem__)


def cached_models(is_cached: Callable[[str], bool]) -> list[str]:
    """The model sizes already downloaded (in MODEL_ORDER)."""
    return [m for m in MODEL_ORDER if is_cached(m)]


def audio_duration(path: str) -> float | None:
    """Length of an audio/video file in seconds (ffprobe), None when it cannot be measured."""
    from ..system.tools import FFPROBE

    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of",
                            "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        return float(r.stdout.strip()) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _run_once(module: str, src: str, settings: dict, workdir: Path, engine: str,
              timeout: float, no_downloads: bool = False) -> list[dict] | None:
    """One subprocess run → its words, or None when it failed or ran out of time (logged).
    no_downloads: the hub is told not to download (SVE_OFFLINE reaches Hugging Face as HF_HUB_OFFLINE)."""
    stem = Path(src).stem
    cfg_p, out_p = workdir / f"_whisper_{stem}.json", workdir / (stem + "_words.json")
    cfg_p.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    out_p.unlink(missing_ok=True)          # never read the words of an earlier run
    # the subprocess finds the package even when it is not installed
    # (UTF-8 both ways, so error messages survive the Windows code page)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8",
           "PYTHONPATH": os.pathsep.join(x for x in (str(PACKAGE_ROOT), os.environ.get("PYTHONPATH")) if x)}
    env.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "30")      # a stalled download fails instead of waiting
    if no_downloads:
        env["HF_HUB_OFFLINE"] = "1"
    try:
        r = subprocess.run([sys.executable, "-m", module, src, str(cfg_p), str(out_p)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        log(f"Warning: transcription ({engine}, model {settings.get('model') or 'small'}) took more than "
            f"{timeout:.0f} s and was stopped ({TIMEOUT_ENV} sets another limit)")
        return None
    except OSError as e:
        log(f"Warning: transcription ({engine}) could not start: {e}")
        return None
    if r.returncode != 0:
        log(f"Warning: transcription ({engine}) failed.\n" + r.stderr[-800:])
        return None
    try:
        words = json.loads(out_p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log(f"Warning: transcription ({engine}) wrote no words: {e}")
        return None
    if not isinstance(words, list):
        log(f"Warning: transcription ({engine}) wrote no words: {out_p.name} is not a list of words")
        return None
    return words


MIN_ATTEMPT = 1.0                 # seconds: less time than this left in the budget → no further attempt


def run_worker(module: str, wav: str, settings: dict, workdir: Path, engine: str = NAME,
               is_cached: Callable[[str], bool] | None = None, timeout: float | None = None,
               used: dict | None = None, model_fallback: bool = True,
               deadline: float | None = None) -> list[dict] | None:
    """Run `python -m <module> <audio> <config> <out>`; its words, or None when it failed (logged).

    `wav` is any file FFmpeg reads. Each run is stopped after `timeout` seconds (default: timeout_for the
    audio's length — settings["duration"] when given, else measured — and whether the model is downloaded;
    $SVE_TRANSCRIBE_TIMEOUT overrides both), and all the runs together never go past `deadline`
    (time.monotonic(); default: twice the first run's limit from now). A model that is not downloaded is
    announced with its size before the download starts; with SVE_OFFLINE / HF_HUB_OFFLINE nothing is
    downloaded and such a model is not even started. When the run fails or runs out of time (or the model
    cannot be had) and another model is already downloaded, it is retried once with that one
    (fallback_model; logged) unless `model_fallback` is False. `used` receives {"model": the model whose
    words were returned (or tried last), "deadline"}. The config and output files are named after the
    audio, so sources can be transcribed side by side."""
    from ..nli.classifier import offline

    is_cached = is_cached or faster_whisper_cached
    model = str(settings.get("model") or "small")
    duration = settings.get("duration")
    if duration is None:
        duration = audio_duration(wav)
    forced = timeout if timeout is not None else timeout_override()
    no_downloads = offline()
    cached = is_cached(model)
    first_limit = forced or timeout_for(duration, cached or no_downloads)
    if deadline is None:
        deadline = time.monotonic() + 2 * first_limit
    if used is not None:
        used.update(model=model, deadline=deadline)

    def attempt(m: str, limit: float, note: str = "") -> list[dict] | None:
        left = deadline - time.monotonic()
        if left < MIN_ATTEMPT:
            log(f"Warning: no time left to transcribe with the {m} model (the transcription's total limit "
                "is spent)")
            return None
        if note:
            log(note)
        if used is not None:
            used["model"] = m
        return _run_once(module, wav, {**settings, "model": m}, workdir, engine, min(limit, left), no_downloads)

    other = fallback_model(model, cached_models(is_cached)) if model_fallback else None
    if not cached and no_downloads:
        log(f"Warning: model {model} is not downloaded and SVE_OFFLINE (or HF_HUB_OFFLINE) is set; "
            + (f"using {other}" if other else "no other model is downloaded"))
        return attempt(other, forced or timeout_for(duration, True)) if other else None
    if not cached:
        log(f"downloading Whisper model {model} (~{MODEL_SIZES.get(model, 'unknown size')}) once…")
    words = attempt(model, first_limit)
    if words is None and other is not None:
        words = attempt(other, forced or timeout_for(duration, True),
                        f"Warning: transcribing with the {other} model instead (already downloaded)")
    return words


class WhisperTranscriber:
    """faster-whisper (CTranslate2) on the CPU: the default engine."""
    name = NAME
    device = "CPU (int8)"

    def ready(self, settings: dict | None = None) -> str | None:
        return None if importlib.util.find_spec("faster_whisper") else "faster-whisper is not installed"

    takes_options = True          # run() accepts model_fallback / deadline (EngineTranscriber's fallback)

    def run(self, wav: str, settings: dict, workdir: Path, model_fallback: bool = True,
            deadline: float | None = None) -> list[dict] | None:
        """Words, or None when the engine failed; `last_model` names the model that ran (a fallback),
        `last_deadline` when the time for this transcription ends (run_worker)."""
        used: dict = {}
        words = run_worker("social_video_editor.adapters.whisper.worker", wav, settings, workdir, NAME,
                           is_cached=faster_whisper_cached, used=used, model_fallback=model_fallback,
                           deadline=deadline)
        self.last_model, self.last_deadline = used.get("model"), used.get("deadline")
        return words

    def transcribe(self, wav: str, settings: dict, workdir: Path) -> list[dict]:
        """settings: {"model", "language", "context", "vad_pad_ms", "min_probability"} → [{"word", "start", "end", "prob"}]"""
        words = self.run(wav, settings, workdir)
        if words is None:
            log("Warning: transcription failed; continuing without automatic subtitles.")
        return words or []


def engine_setting(settings: dict | None) -> str:
    """transcription.engine, normalized: auto | faster-whisper | mlx (missing = faster-whisper, the
    default; an unknown name is warned about and also means faster-whisper)."""
    raw = str((settings or {}).get("engine") or NAME).strip().lower()
    raw = ALIASES.get(raw, raw)
    if raw not in ENGINES:
        log(f"Warning: unknown transcription.engine {raw!r} (auto, faster-whisper or mlx); using {NAME}")
        return NAME
    return raw


class EngineTranscriber:
    """The Transcriber the engine uses: picks faster-whisper or an accelerated engine per
    `transcription.engine` and falls back to faster-whisper when the chosen one fails."""

    def __init__(self, default=None, accelerated: list | None = None):
        self.default = default or WhisperTranscriber()
        self.accelerated = list(accelerated or [])

    def engines(self) -> list:
        return [self.default, *self.accelerated]

    def choose(self, settings: dict | None):
        """The engine `settings` asks for: an explicit one that is not ready → faster-whisper (logged)."""
        wanted = engine_setting(settings)
        if wanted == self.default.name:
            return self.default
        for e in self.accelerated:
            if wanted in ("auto", e.name):
                why = e.ready(settings)
                if why is None:
                    return e
                if wanted == e.name:
                    log(f"Warning: transcription.engine: {e.name} cannot run here ({why}); using {self.default.name}")
        return self.default

    def transcribe_info(self, wav: str, settings: dict, workdir: Path) -> tuple[list[dict], dict]:
        """(words, {"engine", "model", "device"}) — "engine" names who actually transcribed."""
        engine = self.choose(settings)
        words = engine.run(wav, settings, workdir)
        if words is None and engine is not self.default:
            log(f"Warning: transcription with {engine.name} failed; transcribing with {self.default.name}")
            deadline = getattr(engine, "last_deadline", None)
            engine = self.default
            if getattr(engine, "takes_options", False):
                # the model fallback already ran in the first engine, and the same total time limit holds
                words = engine.run(wav, settings, workdir, model_fallback=False, deadline=deadline)
            else:
                words = engine.run(wav, settings, workdir)
        if words is None:
            log("Warning: transcription failed; continuing without automatic subtitles.")
        model = getattr(engine, "last_model", None) or settings.get("model") or "small"
        return words or [], {"engine": engine.name, "model": str(model), "device": engine.device}

    def transcribe(self, wav: str, settings: dict, workdir: Path) -> list[dict]:
        return self.transcribe_info(wav, settings, workdir)[0]
