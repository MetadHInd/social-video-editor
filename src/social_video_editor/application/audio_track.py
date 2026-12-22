"""Use case: the whole audio of a finished video, from a voice recording (`sve audio`).

1. Voice: cleaned over the whole recording (RNNoise; FFmpeg's FFT denoiser without its model), optionally
   given presence (audio.voice_presence: leveler + EQ + compressor + soft limiter), transcribed, and its
   pauses between sentences lowered without touching the words; then placed at its offset on the video's
   timeline.
2. Music (optional): composed by the engine for this voice (sections from a file, from a script's arc
   headings aligned to the transcription, or from the transcription's sentences alone) with its proof of
   origin next to the output, or a track given as it is (looped when shorter than the video).
3. The music measured against the voice (music.under_voice_db / under_pause_db / intro_db, overridable).
4. Sound effects at given seconds.
5. Everything mixed as it is under the video's picture (copied, never re-encoded) and mastered to the target
   loudness / true peak (audio.loudness, audio.true_peak).
6. `<output>.summary.json`, shaped like a render's summary.json (`video`, `duration_sec`, `resolution`,
   `music` {file, start_sec}, `music_composed`, `audio`, `music_levels`, `stems` {original, music, sfx}),
   so `sve check` can read it; the stems are `<output stem>_stems/original.wav` (the voice), `music.wav`
   and `sfx.wav`, pre-master.

The settings are a recipe's (`options["recipe"]`, default base). The video's own sound, if it has any, is
replaced. Temporary files go to `options["workdir"]`.
"""
from __future__ import annotations

from pathlib import Path

from .. import __version__
from ..domain import audio_track as at
from ..domain import compose as dc
from ..domain import voice_levels as vl
from ..domain.models import UserError
from ..domain.script import split_sentences
from ..log import log
from .music import ORIGIN_SUFFIX, preset_for, synth_settings
from .services import Services
from .transcribe import media_info, transcription_settings

DEFAULTS = {"offset": 0.0, "music": None, "preset": None, "bpm": None, "seed": None, "script": None,
            "sections": None, "accents": None, "sfx": None, "voice_presence": None, "loudness": None, "out": None,
            "recipe": None, "under_voice_db": None, "under_pause_db": None, "intro_db": None, "workdir": None}
LEVEL_FLAGS = {"under_voice_db": "--music-under-voice-db", "under_pause_db": "--music-under-pause-db",
               "intro_db": "--music-intro-db"}       # music.* keys a run may override
LEVEL_RANGE = (0.0, 40.0)
BPM_RANGE = (40.0, 220.0)
LOUDNESS_RANGE = (-30.0, -5.0)
STEMS = "_stems"             # <output stem>_stems/ next to the output: original.wav (the voice), music.wav, sfx.wav
MUSIC_TRACK = "_music.flac"  # <output stem>_music.flac next to the output (a composed track) + its proof


def output_path(video: Path, out: str | Path | None) -> Path:
    """`out`, or <video stem>_audio.mp4 next to the video."""
    return Path(out).expanduser() if out else video.with_name(f"{video.stem}_audio.mp4")


def music_mode(value) -> tuple[str, Path | None]:
    """--music → ("none", None) for nothing / "none", ("compose", None) for "compose", else ("file", path).
    Only those two English words are special: any other text is a file name."""
    text = "" if value is None else str(value).strip()
    if text.lower() in ("", "none"):
        return "none", None
    if text.lower() == "compose":
        return "compose", None
    return "file", Path(text).expanduser()


def video_info(svc: Services, video: Path) -> dict:
    if not svc.projects.exists(video):
        raise UserError(f"{video} does not exist: pass the finished video (sve audio <video> --voice <audio>)")
    try:
        info = svc.probe.probe(video)
    except Exception as e:                     # ffprobe could not read it
        raise UserError(f"{video.name} could not be read as a video: pass an .mp4 / .mov file") from e
    if not info.get("width") or not info.get("height"):
        raise UserError(f"{video.name} has no video track: sve audio adds the sound to a finished video "
                        "(to clean or transcribe a recording alone, use sve transcribe)")
    if not float(info.get("duration") or 0) > 0:
        raise UserError(f"{video.name} has no length that can be measured: export it again and retry")
    return info


def voice_info(svc: Services, voice: Path) -> dict:
    try:
        return media_info(svc, voice)
    except UserError as e:
        raise UserError(f"--voice: {e}") from None


def load_json(svc: Services, path, flag: str, hint: str):
    p = Path(path).expanduser()
    if not svc.projects.exists(p):
        raise UserError(f"{flag}: {p} does not exist; write {hint}")
    data = svc.projects.read_json(p)
    if data is None:
        raise UserError(f"{flag}: {p.name} is not valid JSON; write {hint}")
    return data


def in_range(value, low: float, high: float, flag: str, what: str) -> float | None:
    """A number given on the command line, checked (None stays None)."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise UserError(f"{flag} {value!r}: write {what} between {low:g} and {high:g}") from None
    if not low <= v <= high:
        raise UserError(f"{flag} {v:g} is out of range: write {what} between {low:g} and {high:g}")
    return v


def _transcribe(svc: Services, wav: Path, duration: float | None, workdir: Path) -> list[dict]:
    settings = transcription_settings(svc, None, None, duration)
    log(f"Voice: transcribing (model {settings['model']}, language {settings['language']})…")
    try:
        with_info = getattr(svc.transcriber, "transcribe_info", None)
        words = with_info(str(wav), settings, workdir)[0] if with_info else svc.transcriber.transcribe(
            str(wav), settings, workdir)
    except Exception as e:                     # an engine that fails: the rest works without words
        log(f"Warning: the voice could not be transcribed ({e}); breaths and music follow the voice's level only")
        return []
    if not words:
        log("Warning: no words were transcribed; breaths and music follow the voice's level only")
    return list(words or [])


def _sentences(cfg: dict, words: list[dict], script: str | None) -> tuple[list[dict], dict, str]:
    """(sentences in voice seconds, arc marks, where they came from) for compose.arc_sections."""
    if script is None:
        return at.transcript_sentences(words), {}, "transcript"
    from ..domain import script_align

    written = at.script_sentences(script, split_sentences)
    matches = script_align.align(written, script_align.transcript([{"words": words}]), cfg) if words else []
    found = at.aligned_sentences(written, matches)
    marks = dc.arc_marks(script, split_sentences)
    log(f"Music: {len(found)} of {len(written)} script sentences found in the voice, {len(marks)} arc headings")
    return found, marks, "script"


def _check(svc: Services, o: dict, cfg: dict, total: float) -> dict:
    """Everything the person wrote, checked before any work → the parsed options."""
    mode, music_file = music_mode(o["music"])
    for flag, key in (("--sections", "sections"), ("--script", "script"), ("--accents", "accents"),
                      ("--preset", "preset"), ("--bpm", "bpm"), ("--seed", "seed")):
        if o[key] not in (None, "", []) and mode != "compose":
            raise UserError(f"{flag} only goes with --music compose (the engine composes the music to them)")
    for key, flag in LEVEL_FLAGS.items():
        if o[key] is not None and mode == "none":
            raise UserError(f"{flag} only goes with --music (compose or a file)")
    if o["sections"] and o["script"]:
        raise UserError("--sections and --script both say where the music changes: pass only one of them")
    p = {"mode": mode, "music_file": music_file,
         "bpm": in_range(o["bpm"], *BPM_RANGE, "--bpm", "a tempo in BPM"),
         "loudness": in_range(o["loudness"], *LOUDNESS_RANGE, "--loudness", "an integrated loudness in LUFS"),
         "levels": {k: v for k, flag in LEVEL_FLAGS.items()
                    if (v := in_range(o[k], *LEVEL_RANGE, flag, "a number of dB")) is not None},
         "sections": None, "events": [], "script": None, "preset": (None, None)}
    if p["loudness"] is None:
        p["loudness"] = float(cfg["audio"]["loudness"])
    if o["sections"]:
        p["sections"] = at.parse_sections(load_json(svc, o["sections"], "--sections", at.SECTIONS_HINT), total,
                                          Path(o["sections"]).name)
    if o["sfx"]:
        p["events"] = at.parse_effects(load_json(svc, o["sfx"], "--sfx", at.EFFECTS_HINT), total,
                                       float((cfg.get("sfx") or {}).get("volume_db", -12)), Path(o["sfx"]).name)
    p["accents"] = (sorted(float(x) for x in o["accents"]) if isinstance(o["accents"], (list, tuple))
                    else at.parse_accents(o["accents"], total))
    if o["script"]:
        p["script"] = svc.projects.read_text(Path(o["script"]).expanduser())
        if p["script"] is None:
            raise UserError(f"--script: {o['script']} does not exist or is not a UTF-8 text file")
    if mode == "compose":
        p["preset"] = preset_for(svc, cfg, o["preset"])
    if mode == "file":
        if not svc.projects.exists(music_file):
            raise UserError(f"--music: {music_file} does not exist; pass an audio file, compose or none")
        try:
            has_audio = svc.probe.probe(music_file).get("has_audio")
        except Exception as e:
            raise UserError(f"--music: {music_file.name} could not be read as audio") from e
        if not has_audio:
            raise UserError(f"--music: {music_file.name} has no audio track")
    return p


def _compose(svc: Services, cfg: dict, p: dict, words: list[dict], offset: float, total: float, seed_value,
             fallback_seed: str, out: Path) -> tuple[Path, dict]:
    """The track composed for this voice → (file next to the output, summary["music_composed"])."""
    name, preset = p["preset"]
    c = dc.settings(cfg["music"])
    seed = dc.seed_of(seed_value if seed_value is not None else c.get("seed"), fallback_seed)
    if p["sections"] is not None:
        secs, context = p["sections"], {"sections": "file"}
    else:
        found, marks, source = _sentences(cfg, words, p["script"])
        placed = at.shifted(found, offset, total)
        secs = dc.arc_sections(total, placed, [], marks, [], silences=bool(c.get("silences", True)))
        context = {"sections": source, "sentences": len(placed), "marks": len(marks)}
    try:
        score = dc.compose(preset, seed, secs, total, p["bpm"] or c.get("bpm"), name, p["accents"])
    except ValueError as e:
        raise UserError(str(e)) from e
    track = out.with_name(out.stem + MUSIC_TRACK)
    audio = svc.synth.render(score, track, synth_settings(preset, c))
    proof = track.with_name(track.stem + ORIGIN_SUFFIX)
    svc.projects.write_json(proof, dc.origin(score, __version__, audio, preset, cfg.get("language", "en"), context))
    for line in dc.section_lines(score):
        log(line)
    return track, {"file": track.name, "origin": proof.name, "preset": score["preset"], "seed": score["seed"],
                   "bpm": score["bpm"], "key": f"{score['key']} {score['mode']}",
                   "sections": [[s["kind"], s["start"], s["end"]] for s in score["sections"]],
                   "accents": p["accents"], "beats": score["beats"], "downbeats": score["downbeats"],
                   "gates": score["gates"]}


def build_audio(svc: Services, video, voice, options: dict | None = None) -> dict:
    """The audio of `video` made from `voice` (module docstring) → the summary written next to the output,
    plus "out", "summary_file" and "lines" (what the CLI prints)."""
    o = {**DEFAULTS, **(options or {})}
    video, voice = Path(video).expanduser(), Path(voice).expanduser()
    cfg = svc.recipes.load(o["recipe"] or "base")
    a = cfg["audio"]
    vinfo = video_info(svc, video)
    total = float(vinfo["duration"])
    voinfo = voice_info(svc, voice)
    offset = float(o["offset"] or 0)
    if not 0 <= offset < total:
        raise UserError(f"--offset {offset:g}: the voice must start inside the video (0 to {total:.1f} s)")
    out = output_path(video, o["out"])
    if out.resolve() == video.resolve():
        raise UserError("--out is the input video: write the result to another file")
    if not o["workdir"]:
        raise UserError("build_audio needs a work folder (options['workdir'])")
    work = Path(o["workdir"])
    p = _check(svc, o, cfg, total)
    presence = bool(a.get("voice_presence")) if o["voice_presence"] is None else bool(o["voice_presence"])
    if vinfo.get("has_audio"):
        log(f"Note: the sound of {video.name} is replaced by the new audio")

    stems = out.with_name(out.stem + STEMS)
    tag = out.stem
    clean = svc.cache.file(work, f"{tag}_voice_clean.wav")
    lowered = svc.cache.file(work, f"{tag}_voice_breaths.wav")
    premix = svc.cache.file(work, f"{tag}_premix.mov")
    whisper_dir, music_dir = svc.cache.folder(work, f"{tag}_whisper"), svc.cache.folder(work, f"{tag}_music")
    try:
        # 1. the voice
        log(f"Voice: cleaning {voice.name} ({float(voinfo.get('duration') or 0):.1f} s)"
            + (" with presence" if presence else "") + "…")
        svc.encoder.clean_voice(voinfo, clean, float(a.get("clean_mix", 1.0)), int(a.get("highpass", 80) or 0),
                                {"presence": True} if presence else None)
        words = _transcribe(svc, clean, voinfo.get("duration"), whisper_dir)
        breath = vl.breath_settings(a.get("breaths") or True)
        spans = (vl.polish_settings({"breaths": breath}, words) or {}).get("words") or []
        breaths = svc.encoder.lower_breaths(clean, lowered, breath, spans)
        voice_stem = svc.encoder.place_audio(lowered, stems / "original.wav", offset, total)
        if float(voinfo.get("duration") or 0) + offset > total + 0.05:
            log(f"Note: the voice runs past the end of the video; it is cut at {total:.1f} s")

        # 2–3. the music, measured against the voice
        music, composed, levels, bed = None, None, None, None
        if p["mode"] != "none":
            m = {**cfg["music"], **p["levels"], "_start": 0.0}
            if p["mode"] == "compose":
                source, composed = _compose(svc, cfg, p, words, offset, total, o["seed"], video.stem, out)
                m["fade_in"] = min(float(m.get("fade_in", 0.25) or 0.0), 0.02)    # keep the composed entry hit
            else:
                source = p["music_file"]
            music = {"file": source.name, "start_sec": 0.0}
            bed = stems / "music.wav"
            levels = svc.encoder.music_under_voice(voice_stem, source, {**cfg, "music": m}, total, bed, music_dir)

        # 4. sound effects
        fx = svc.sfx.mix_track(p["events"], total, stems / "sfx.wav") if p["events"] else None

        # 5. mix + master
        svc.encoder.mix_audio(video, [voice_stem, *([bed] if bed else []), *([fx] if fx else [])], total, premix)
        log(f"Mastering to {p['loudness']:g} LUFS / {float(a['true_peak']):g} dBTP…")
        master = svc.encoder.master_audio(premix, out, {**cfg, "audio": {**a, "loudness": p["loudness"]}})
    finally:
        for f in (clean, lowered, premix):
            svc.cache.discard(f)
        for d in (whisper_dir, music_dir):
            svc.cache.discard_dir(d)

    # 6. summary
    gain = None
    if master.get("after_lufs") is not None and master.get("before_lufs") is not None:
        gain = round(float(master["after_lufs"]) - float(master["before_lufs"]), 2)
    summary = {
        "video": out.name, "video_sha256": svc.projects.file_hash(out), "duration_sec": round(total, 2), "resolution": f"{vinfo['width']}x{vinfo['height']}",
        "source_video": video.name, "voice": voice.name, "offset_sec": round(offset, 3),
        "recipe": o["recipe"] or "base", "music": music,
        "audio": {**master, "master_gain_db": gain, "target_lufs": p["loudness"],
                  "true_peak_target": float(a["true_peak"])},
        "voice_presence": presence, "words": len(words), "breaths": breaths,
        "music_levels": levels, "sound_effects": len(p["events"]), "sfx": [list(e) for e in p["events"]],
        "stems": {k: Path(stems.name, f.name).as_posix()
                  for k, f in (("original", voice_stem), ("music", bed), ("sfx", fx)) if f is not None},
    }
    if composed:
        summary["music_composed"] = composed
    summary_file = out.with_suffix(".summary.json")
    svc.projects.write_json(summary_file, summary)
    return {**summary, "out": out, "summary_file": summary_file, "lines": audio_lines(summary, out, summary_file)}


def audio_lines(s: dict, out: Path, summary_file: Path) -> list[str]:
    """What `sve audio` prints."""
    au = s["audio"]
    lines = [f"Audio: {out}",
             f"  {au.get('after_lufs')} LUFS (target {au['target_lufs']:g}), true peak {au.get('true_peak_dbtp')} dBTP"
             + ("" if au.get("converged") else f" — {au.get('warning', 'not converged')}")]
    b = s.get("breaths") or {}
    lines.append(f"  Voice: {s['words']} words, {b.get('pauses', 0)} pauses lowered"
                 + (", presence" if s.get("voice_presence") else ""))
    lv, mu, comp = s.get("music_levels"), s.get("music"), s.get("music_composed")
    if mu:
        what = f"composed ({comp['preset']}, seed {comp['seed']}, {comp['bpm']:g} BPM)" if comp else mu["file"]
        if lv and "voice_lufs" in lv:
            lines.append(f"  Music: {what} — voice {lv['voice_lufs']} LUFS, music {lv['under_voice_db']:g} dB under "
                         f"it while it speaks, {lv['under_pause_db']:g} dB in pauses")
        else:
            lines.append(f"  Music: {what} — no voice measured: fixed level {(lv or {}).get('fixed_db')} dB")
    if s.get("sound_effects"):
        lines.append(f"  Sound effects: {s['sound_effects']}")
    lines.append(f"Summary: {summary_file}")
    return lines
