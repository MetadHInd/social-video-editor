"""Use case: transcribe one audio or video file, without a project (`sve transcribe`).

Any file FFmpeg reads (a voice note in .opus/.ogg/.m4a, a 48 kHz WAV, a video) → its words with their times
in `<stem>_words.json` ([{"word", "start", "end", "prob"}]) and, with `srt=True`, subtitles in `<stem>.srt`
(phrases of at most 8 words, or up to the end of a sentence), next to the file unless `out` says otherwise.
The transcription settings are the base recipe's (`transcription:`), with the model, language, context,
replacements and vad_pad_ms given here.
"""
from __future__ import annotations

from pathlib import Path

from ..domain import heard_words as hw
from ..domain.models import UserError
from ..domain.text_layout import phrase_groups, srt_text
from ..log import log
from .services import Services

SRT_MAX_WORDS = 8
MEDIA_HINT = "an audio or video file: .wav, .m4a, .opus, .ogg, .mp3, .mp4, .mov…"


def output_paths(src: Path, out: str | Path | None, srt: bool) -> tuple[Path, Path | None]:
    """(words.json, .srt or None): next to the source (<stem>_words.json, <stem>.srt), or `out` and the
    .srt beside it with the same name."""
    words_p = Path(out).expanduser() if out else src.with_name(f"{src.stem}_words.json")
    if not srt:
        return words_p, None
    return words_p, (words_p.with_suffix(".srt") if out else src.with_name(f"{src.stem}.srt"))


def media_info(svc: Services, src: Path) -> dict:
    """The probe of a file to transcribe; UserError when it is missing, unreadable or has no sound."""
    if not svc.projects.exists(src):
        raise UserError(f"{src} does not exist: check the path ({MEDIA_HINT})")
    try:
        info = svc.probe.probe(src)
    except Exception as e:                     # ffprobe could not read it (UserError is not an Exception)
        raise UserError(f"{src.name} could not be read as audio or video: pass {MEDIA_HINT}") from e
    if not info.get("has_audio"):
        raise UserError(f"{src.name} has no audio track: pass a recording with sound (a voice note, a WAV, "
                        "a video with audio)")
    return info


def transcription_settings(svc: Services, model: str | None, language: str | None, duration: float | None,
                           over: dict | None = None, base: dict | None = None) -> dict:
    """The base recipe's transcription settings (or `base`) with the model / language asked for and the audio's
    length. `over`: context, vad_pad_ms and replace given for this run (None = the recipe's; the replacements
    are added to the recipe's)."""
    base = dict((svc.recipes.load("base") or {}).get("transcription") or {}) if base is None else dict(base)
    over = {k: v for k, v in (over or {}).items() if v is not None}
    pairs = hw.merge(hw.replacements(base), hw.replacements(over))
    base = hw.checked({**base, **over, "replace": pairs})
    return {**base, "model": model or base.get("model") or "small",
            "language": language or base.get("language") or "es", "duration": duration}


def hear(svc: Services, src: str, settings: dict, workdir: Path) -> tuple[list[dict], dict | None]:
    """(the words with settings["replace"] made, {"engine", "model", …} or None when it is not said)."""
    with_info = getattr(svc.transcriber, "transcribe_info", None)
    if with_info is not None:
        words, used = with_info(src, settings, workdir)
    else:
        words, used = svc.transcriber.transcribe(src, settings, workdir), None
    return hw.apply(words or [], settings.get("replace") or {}), used


def transcribe_file(svc: Services, path: str | Path, workdir: Path, model: str | None = None,
                    language: str | None = None, out: str | Path | None = None, srt: bool = False,
                    over: dict | None = None) -> dict:
    """Transcribes `path` and writes its words (and .srt) → {"words": [...], "words_file", "srt_file" (or
    None), "model", "engine", "duration"}. `workdir`: a folder for the transcriber's temporary files. `over`:
    see transcription_settings."""
    src = Path(path).expanduser()
    info = media_info(svc, src)
    settings = transcription_settings(svc, model, language, info.get("duration"), over)
    svc.cache.file(workdir, f"_whisper_{src.stem}.json")            # creates the work folder
    log(f"Transcribing {src.name} ({float(info.get('duration') or 0):.1f} s, model {settings['model']}, "
        f"language {settings['language']})…")
    words, used = hear(svc, str(src), settings, workdir)
    used = used or {"model": settings["model"], "engine": None}
    if not words:
        raise UserError(f"No words were transcribed from {src.name}: if it has speech, read the warnings above "
                        "(a model that could not be downloaded, a time limit) or try another --language / --model")
    words_p, srt_p = output_paths(src, out, srt)
    svc.projects.write_json(words_p, words)
    if srt_p is not None:
        svc.projects.write_text(srt_p, srt_text(phrase_groups(words, SRT_MAX_WORDS), []))
    return {"words": words, "words_file": words_p, "srt_file": srt_p, "model": used.get("model"),
            "engine": used.get("engine"), "duration": info.get("duration")}


def transcribe_lines(result: dict) -> list[str]:
    """What `sve transcribe` prints: a summary, the transcript and where the files are."""
    words = result["words"]
    who = " · ".join(str(x) for x in (result.get("engine"), result.get("model")) if x)
    lines = [f"{len(words)} words · {float(result.get('duration') or 0):.1f} s" + (f" · {who}" if who else ""),
             " ".join(w["word"] for w in words), f"Words: {result['words_file']}"]
    if result.get("srt_file"):
        lines.append(f"Subtitles: {result['srt_file']}")
    return lines
