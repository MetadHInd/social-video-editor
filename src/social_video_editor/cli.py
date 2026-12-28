"""Command line (sve / social-video-editor / python -m social_video_editor).

  sve new <name> --recipe unboxing --sources a.mov b.mov
  sve analyze <project> [--force]
  sve thumbs  <project> [--source 0 --start 60 --end 90 --every 1]
  sve thumbs  --video FILE [--at 1,2.5,4 | --every 2 [--start S] [--end S]] [--out DIR]   (no project: frames of any video)
  sve plan    <project> [--force]
  sve render  <project> [--draft] [--profile youtube|landscape|horizontal] [--no-music]
  sve render  <project> --short NAME | --shorts   (a short of the script: [short NAME] … [/short]; vertical)
  sve build   <project> [--draft]          (analyze + thumbs + plan if missing + render)
  sve view    <project>                    (plan and timeline summary)
  sve report  <project> [--json] [--full]  (one-screen project report, what to do first; reads only files on disk)
  sve recipes
  sve music "artist song"                  (downloads to music/ with yt-dlp and analyzes the beat)
  sve music --compose [--preset P] [--seconds N] [--seed S] [--out FILE] [--pack NAME] [--project P]
            [--script script.md | --sections sections.json] [--accents 7.2,24.3]
                                           (an original track composed by the engine + its proof of origin)
  sve check   <project> [--version v3] [--platform P] [--out DIR]   (automatic review → vN/check.json + listen/)
  sve check   --video X.mp4 [--summary X.summary.json] [--texts boxes.json] [--score score.json] [--stems DIR]
              [--platform tiktok|reels|shorts|youtube] [--out DIR]
                                           (any finished video, no project → X_check/check.json + listen/)
  sve products <project>                   (products recognized by the vision model → cache/products.json)
  sve enhance <project> [--force]          (photo sources: upscale small ones / reduce big ones → cache/photos/)
  sve graphic [<project>] --proof | --shot N | --cue '…'   (preview animated graphics; --pack NAME, --video)
  sve broll   <project> [--dry-run] [--force]   (fetches a clip for every [broll query="…"] cue → footage/ + credits.json)
  sve broll   <project> --clean [--yes]         (clips no plan uses + the search cache, with sizes; --yes deletes them)
  sve broll   --query "…" [--source pexels] [--count 12] [--vertical | --landscape] [--out DIR]
                                           (no project: a sheet of the clips found, with their ids)
  sve broll   --query "…" --pick id1,id2 [--vertical | --landscape] [--out DIR]
                                           (downloads those, framed → the clips + credits.json + credits.txt)
  sve make    <project> [--final] [--force] [--short NAME | --shorts]   (everything: plan if missing,
              footage, render, review and its remedies — every recipe)
  sve transcribe <audio|video> [--model small] [--language es] [--out words.json] [--srt]
            [--context "names"] [--replace HEARD=WRITTEN]… [--vad-pad-ms MS]
                                           (no project: words with times → <stem>_words.json [+ <stem>.srt])
  sve audio <video> --voice <audio> [--offset 0] [--music compose|FILE|none] [--preset P] [--bpm N] [--seed S]
            [--script script.md | --sections sections.json] [--accents 7.2,24.3] [--sfx effects.json]
            [--voice-presence] [--loudness -14] [--music-under-voice-db 10] [--music-under-pause-db 4]
            [--music-intro-db 4] [--recipe NAME] [--out FILE] [--context … --replace … --vad-pad-ms …]
                                           (no project: the whole audio of a finished video — clean voice, music
                                           measured against it, effects, mastered → <stem>_audio.mp4 + .summary.json)
  sve doctor                               (checks FFmpeg, fonts, models and optional parts)

Spanish aliases are accepted: nuevo, analizar, vistazo, planear, montar, ver, informe, recetas, musica, verificar,
productos, mejorar, grafico, tomas, hacer, transcribir and --borrador, --perfil, --sin-musica, --forzar, --receta,
--fuentes, --fuente, --desde, --hasta, --cada, --simular, --sin-usar, --limpiar, --si, --consulta,
--cuantas, --elegir, --horizontal, --completo, --corto, --cortos, --modelo,
--idioma, --voz, --desfase, --musica, --estilo, --semilla, --guion, --secciones, --acentos, --efectos, --voz-presencia,
--volumen, --musica-bajo-voz, --musica-bajo-pausa, --musica-intro, --contexto, --reemplazar, --margen-voz-ms, --en,
--resumen, --textos, --partitura, --pistas, --plataforma (and the values ninguna, componer of --musica).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .adapters.files.legacy_es import graphic as legacy_es_graphic
from .adapters.files.legacy_es import profile_name
from .adapters.system.console import configure_console
from .adapters.system.tools import configure_numba_cache
from .application.analyze import prepare_sources
from .application.music import download_music
from .application.plan import make_plan
from .application.products import find_products, product_lines
from .application.project import new_project, recipe_lines
from .application.render import render
from .application.report import build_report, report_json, report_lines
from .application.thumbs import contact_sheets
from .application.view import load_plan, preview_shot, view_lines
from .container import build_services
from .domain.config import EXPORT_PROFILES, PROFILE_ALIASES, canonical_profile
from .domain.music import tempo_lines
from .log import log

PROFILE_CHOICES = [*EXPORT_PROFILES, *PROFILE_ALIASES, "cuadrado"]


def _project(svc, name: str):
    return svc.projects.load(svc.projects.resolve(name))


def cmd_new(svc, a):
    log(f"Project created: {new_project(svc, a.name, a.recipe, a.sources)}")


def cmd_analyze(svc, a):
    prepare_sources(svc, _project(svc, a.project), force=a.force)


def cmd_thumbs(svc, a):
    from .domain.models import UserError

    if getattr(a, "video", None):
        from .adapters.files.workspace import workspace
        from .application.thumbs import video_sheets

        if a.project or a.source is not None:
            raise UserError("--video looks at one file: use it without a project and without --source")
        out = Path(a.out).expanduser() if a.out else workspace() / "cache" / "thumbs"
        for path in video_sheets(svc, a.video, out, a.at, a.every, a.start, a.end):
            print(path)
        return
    if not a.project:
        raise UserError("Say what to look at: sve thumbs <project>, or sve thumbs --video FILE")
    if getattr(a, "at", None) is not None or getattr(a, "out", None):
        raise UserError("--at and --out only go with --video (for a project: --source, --start, --end, --every)")
    for path in contact_sheets(svc, _project(svc, a.project), a.source, a.start, a.end, a.every):
        print(path)


def cmd_plan(svc, a):
    make_plan(svc, _project(svc, a.project), force=a.force)


def cmd_render(svc, a):
    from .application import adjusted

    p = _project(svc, a.project)
    p = adjusted.with_settings(p, adjusted.load(svc, p))
    profile = canonical_profile(profile_name(a.profile))
    if getattr(a, "short", None) or getattr(a, "shorts", False):
        from .application.render import render_shorts

        render_shorts(svc, p, load_plan(svc, p), None if a.shorts else a.short, draft=a.draft, profile=profile,
                      no_music=a.no_music)
        return
    render(svc, p, load_plan(svc, p), draft=a.draft, profile=profile, no_music=a.no_music)


def cmd_build(svc, a):
    a.force = False
    a.source = a.start = a.end = a.every = None
    cmd_thumbs(svc, a)
    cmd_plan(svc, a)
    cmd_render(svc, a)


def cmd_view(svc, a):
    print("\n".join(view_lines(svc, _project(svc, a.project))))


def cmd_report(svc, a):
    r = build_report(svc, _project(svc, a.project))
    print(json.dumps(report_json(r), ensure_ascii=False) if a.json else "\n".join(report_lines(r, full=a.full)))


def cmd_recipes(svc, a):
    print("\n".join(recipe_lines(svc)))


def cmd_music(svc, a):
    from .domain.models import UserError

    if a.compose:
        cmd_compose(svc, a)
        return
    if a.script or a.sections or a.accents:
        raise UserError("--script, --sections and --accents only go with --compose (the engine composes to them)")
    if not a.query:
        raise UserError('Say what to download (sve music "artist song"), or compose a track: sve music --compose')
    path, am = download_music(svc, a.query)
    print(f"Downloaded: {path.name} — {am['duration']:.0f} s, {am['tempo']} BPM, drop at {am['drop']:.1f} s")
    print("\n".join(tempo_lines(am)))
    print(f"To use it: in project.yaml → settings → music → file: \"{path.parent.name}/{path.name}\"")


def cmd_compose(svc, a):
    """sve music --compose: a standalone track, or (--project) the one composed for a project's plan."""
    from .application import music as am
    from .domain import compose as dc
    from .domain.models import UserError

    given = [flag for flag, v in (("--script", a.script), ("--sections", a.sections), ("--accents", a.accents)) if v]
    if a.project:
        if given:
            raise UserError(f"{given[0]} is for a track without a project: with --project the music already follows "
                            "the plan's sentences, its script's headings and its graphics")
        from .domain.timeline import compute_timeline

        project = _project(svc, a.project)
        cfg = project.cfg
        if a.pack:
            cfg = {**cfg, "graphics": {**(cfg.get("graphics") or {}), "pack": a.pack}}
        cfg = {**cfg, "music": {**cfg["music"], "compose": {**dc.settings(cfg["music"]),
                                **{k: v for k, v in (("seed", a.seed), ("bpm", a.bpm)) if v is not None}}}}
        plan = load_plan(svc, project)
        path, score, _ = am.compose_for_video(svc, project, plan, cfg, compute_timeline(plan, cfg), a.preset)
        if a.out and Path(a.out).suffix.lower() not in (".flac", ".wav"):
            print(f"Listening copy: {svc.synth.encode(path, Path(a.out))}")
        print("\n".join(dc.section_lines(score)))
        print(f"Track: {path}\nProof of origin: {path.with_name(path.stem + am.ORIGIN_SUFFIX)}")
        return
    cfg = svc.recipes.load("base")
    if a.pack:
        cfg = {**cfg, "graphics": {**(cfg.get("graphics") or {}), "pack": a.pack}}
    name, preset = am.preset_for(svc, cfg, a.preset)
    bpm = am.in_range(a.bpm, *am.BPM_RANGE, "--bpm", "a tempo in BPM")
    seconds = am.track_seconds(svc, a.seconds, a.script, a.sections)
    arc = am.arc_inputs(svc, a.script, a.sections, a.accents, seconds, "the track")
    tag = f"_{dc.cache_key(arc, 0, arc['sections'] or [], seconds, None, arc['accents'])[:8]}" if given else ""
    out = Path(a.out) if a.out else (svc.projects.music_dir() / "composed"
                                     / f"{name}_{a.seed or 'auto'}_{seconds:g}s{tag}.flac")
    path, proof = am.compose_track(svc, out, seconds, name, a.seed, bpm, cfg, arc)
    if a.script:
        print(f"Script: no voice to follow, so its sentences are spread over {seconds:g} s; once it is recorded, "
              "sve audio … --music compose --script follows the real times")
    print("\n".join(dc.section_lines(proof["score"])))
    print(f"Track: {path} — {proof['audio']['lufs']} LUFS, peak {proof['audio']['peak_db']} dBFS")
    print(f"Proof of origin: {path.with_name(path.stem + am.ORIGIN_SUFFIX)}")
    print(f'To use the engine\'s music in a video: settings → music → file: compose (compose: {{preset: {name}}})')


def cmd_check(svc, a):
    from .application.check import check_file, check_version
    from .domain.check import report_lines
    from .domain.models import UserError

    if bool(a.project) == bool(a.video):
        raise UserError("Say what to check: a project (sve check <project>) or a file (sve check --video X.mp4), "
                        "one of the two")
    if a.video:
        if a.version:
            raise UserError("--version goes with a project, not with --video")
        result, notes = check_file(svc, a.video, texts=a.texts, summary=a.summary, score=a.score, stems=a.stems,
                                   platform=a.platform, out=a.out)
        print("\n".join(report_lines(result, notes)))
        return
    extra = [f for f, v in (("--summary", a.summary), ("--texts", a.texts), ("--score", a.score),
                            ("--stems", a.stems)) if v]
    if extra:
        raise UserError(f"{', '.join(extra)}: only with --video (a project's render already has them)")
    result, notes = check_version(svc, a.project, a.version, a.out, **({"platform": a.platform} if a.platform else {}))
    if not a.version:
        print(f"Checking the latest rendered version: {result['version']} (another one: --version vN)")
    print("\n".join(report_lines(result, notes)))


def cmd_products(svc, a):
    print("\n".join(product_lines(find_products(svc, _project(svc, a.project)))))


def cmd_enhance(svc, a):
    from .application.enhance import enhance_photos

    enhance_photos(svc, _project(svc, a.project), force=a.force)


def cmd_graphic(svc, a):
    from .adapters.files.workspace import workspace
    from .application import graphic
    from .application.cutaways import project_files
    from .domain.models import UserError

    if a.project:
        project = _project(svc, a.project)
        cfg, base = project.cfg, project.cache / "graphics"
    else:
        project, cfg, base = None, svc.recipes.load("base"), workspace() / "cache" / "graphics"
    if a.pack:
        cfg = {**cfg, "graphics": {**(cfg.get("graphics") or {}), "pack": a.pack}}
    out = Path(a.out) if a.out else base
    if a.proof:
        paths = graphic.proof(svc, cfg, out / "proof", video=a.video)
    elif a.cue:
        spec = legacy_es_graphic(graphic.cue_spec(a.cue))
        graphic.graphics_theme(svc, cfg)        # loads the pack: its templates may have keys of their own
        graphic.tell_unknown_keys(spec, strict=True)
        paths = graphic.preview(svc, cfg, project_files(svc, project and project.dir, spec), out, name="cue")
    elif a.shot is not None:
        if project is None:
            raise UserError("--shot needs a project (sve graphic <project> --shot N)")
        paths = preview_shot(svc, project, cfg, a.shot, out)
    else:
        raise UserError("Say what to draw: --proof, --shot N or --cue 'bars data=\"A:1, B:2\"'")
    for p in paths:
        print(p)


def cmd_broll(svc, a):
    from .domain.models import UserError

    try:
        lines = _broll_query(svc, a) if a.query or a.pick else _broll(svc, a)
    except OSError as e:                    # the disk says no: no permission, no space, a read-only folder…
        where = f"{e.filename}: " if e.filename else ""
        raise UserError(f"Could not finish: {where}{e.strerror or e}. Check the permissions of that folder and the free space "
                        "of its disk") from e
    print("\n".join(lines))


def _broll(svc, a) -> list[str]:
    from .domain.models import UserError

    for flag, given in (("--source", a.source), ("--count", a.count is not None), ("--out", a.out),
                        ("--vertical", a.vertical), ("--landscape", a.landscape), ("--language", a.language)):
        if given:
            raise UserError(f'{flag} only goes with --query (sve broll --query "a phone on a table" …)')
    if not a.project:
        raise UserError('Say what to fetch: sve broll <project>, or without a project sve broll --query "a phone on a table"')
    if a.yes and not a.unused:
        raise UserError("--yes only goes with --unused / --clean (sve broll <project> --clean --yes)")
    project = _project(svc, a.project)
    language = str(project.cfg.get("language", "es"))
    if a.unused:
        from .application.broll_unused import unused_footage, unused_lines

        return unused_lines(unused_footage(svc, project, delete=a.yes), language=language)
    from .application.broll import broll_lines, fetch_broll

    return broll_lines(fetch_broll(svc, project, dry_run=a.dry_run, force=a.force), language)


def _broll_query(svc, a) -> list[str]:
    """sve broll --query "…": clips without a plan (a sheet to choose from, then --pick)."""
    from .adapters.files.workspace import workspace
    from .application import broll_query as bq
    from .domain.footage import query_slug
    from .domain.models import UserError

    if a.unused or a.yes or a.dry_run or a.force:
        raise UserError("--clean, --yes, --dry-run and --force are for the clips of a project (sve broll <project> …); "
                        "they do not go with --query")
    if a.pick and not a.query and not a.out:
        raise UserError("--pick needs the search it chooses from: the same --query, or the --out folder of its sheet")
    cfg = _project(svc, a.project).cfg if a.project else svc.recipes.load("base")
    if a.language:
        cfg = {**cfg, "language": a.language}
    language = str(cfg.get("language", "es"))
    root = workspace() / "cache" / "broll"
    out = Path(a.out).expanduser().resolve() if a.out else root / query_slug(a.query)
    shape = "vertical" if a.vertical else "landscape" if a.landscape else None
    count = bq.COUNT if a.count is None else a.count
    sources = [x.strip().lower() for part in a.source or [] for x in part.split(",") if x.strip()]
    if not a.pick:
        return bq.search_lines(bq.search_clips(svc, cfg, a.query, out, root, shape, sources, count), language)
    picks = [x.strip() for part in a.pick for x in part.split(",") if x.strip()]
    return bq.pick_lines(bq.pick_clips(svc, cfg, picks, out, root, a.query, shape, sources, count), language)


def cmd_make(svc, a):
    from .application.make import make, make_lines

    print("\n".join(make_lines(make(svc, _project(svc, a.project), final=a.final, force=a.force,
                                    shorts=a.short, all_shorts=a.shorts))))


def _listen_flags(s):
    """--context, --replace and --vad-pad-ms (transcription settings for one run)."""
    s.add_argument("--context", "--contexto", help="names and words to expect in the voice, e.g. \"AcmeFlow, Zentrixa\"")
    s.add_argument("--replace", "--reemplazar", action="append", metavar="HEARD=WRITTEN",
                   help="write WRITTEN wherever HEARD was transcribed (whole words, any case or accents); repeatable")
    s.add_argument("--vad-pad-ms", "--margen-voz-ms", type=float, dest="vad_pad_ms",
                   help="ms of sound kept around speech, 0-3000 (default 400); try other values, also 0, "
                   "when a first or last word is lost")


def _listen(a) -> dict:
    from .domain.heard_words import parse_pairs

    return {"context": a.context, "replace": parse_pairs(a.replace) or None, "vad_pad_ms": a.vad_pad_ms}


def cmd_transcribe(svc, a):
    from .adapters.files.workspace import workspace
    from .application.transcribe import transcribe_file, transcribe_lines

    result = transcribe_file(svc, a.file, workspace() / "cache" / "transcribe", model=a.model,
                             language=a.language, out=a.out, srt=a.srt, over=_listen(a))
    print("\n".join(transcribe_lines(result)))


def cmd_audio(svc, a):
    from .adapters.files.workspace import workspace
    from .application.audio_track import build_audio

    from .adapters.files.legacy_es import MUSIC_ARG

    music = MUSIC_ARG.get(a.music.strip().lower(), a.music) if a.music else a.music    # ninguna, componer
    result = build_audio(svc, a.video, a.voice, {
        "offset": a.offset, "music": music, "preset": a.preset, "bpm": a.bpm, "seed": a.seed, "script": a.script,
        "sections": a.sections, "accents": a.accents, "sfx": a.sfx, "voice_presence": a.voice_presence or None,
        "loudness": a.loudness, "out": a.out, "recipe": a.recipe, "under_voice_db": a.music_under_voice_db,
        "under_pause_db": a.music_under_pause_db, "intro_db": a.music_intro_db, **_listen(a),
        "workdir": workspace() / "cache" / "audio"})
    print("\n".join(result["lines"]))


def cmd_doctor(svc, a):
    from .adapters.system.doctor import diagnose, doctor_lines

    checks = diagnose(svc, svc.recipes.load("base"))
    print("\n".join(doctor_lines(checks)))
    if any(status == "missing" for status, _, _ in checks):
        raise SystemExit(1)


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="sve", description="Vertical video editing engine for social media")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("new", aliases=["nuevo"], help="create a project")
    s.add_argument("name")
    s.add_argument("--recipe", "--receta", default="base")
    s.add_argument("--sources", "--fuentes", nargs="+", required=True)
    s.set_defaults(f=cmd_new)
    for name, alias, fn, help_ in (("analyze", "analizar", cmd_analyze, "analyze the sources"),
                                   ("plan", "planear", cmd_plan, "propose plan.json")):
        s = sub.add_parser(name, aliases=[alias], help=help_)
        s.add_argument("project")
        s.add_argument("--force", "--forzar", action="store_true")
        s.set_defaults(f=fn)
    s = sub.add_parser("thumbs", aliases=["vistazo"], help="contact sheets + transcript, or the frames of any video")
    s.add_argument("project", nargs="?")
    s.add_argument("--video", help="look at this video file instead of a project (the second is written on each frame)")
    s.add_argument("--at", "--en", help="with --video: the exact seconds, e.g. 1,2.5,4")
    s.add_argument("--out", "--salida", help="with --video: folder for the sheets (default: cache/thumbs)")
    s.add_argument("--source", "--fuente", type=int)
    s.add_argument("--start", "--desde", type=float)
    s.add_argument("--end", "--hasta", type=float)
    s.add_argument("--every", "--cada", type=float)
    s.set_defaults(f=cmd_thumbs)
    for name, alias, fn, help_ in (("render", None, cmd_render, "render the video"),
                                   ("build", "montar", cmd_build, "thumbs + plan if missing + render")):
        s = sub.add_parser(name, aliases=[alias] if alias else [], help=help_)
        s.add_argument("project")
        s.add_argument("--draft", "--borrador", action="store_true")
        s.add_argument("--profile", "--perfil", choices=PROFILE_CHOICES)
        s.add_argument("--no-music", "--sin-musica", action="store_true", dest="no_music")
        if name == "render":
            s.add_argument("--short", "--corto", action="append", metavar="NAME",
                           help="render only this short of the plan ([short NAME] … [/short]); repeatable")
            s.add_argument("--shorts", "--cortos", action="store_true", help="render every short of the plan")
        s.set_defaults(f=fn)
    s = sub.add_parser("view", aliases=["ver"], help="plan and timeline summary")
    s.add_argument("project")
    s.set_defaults(f=cmd_view)
    s = sub.add_parser("report", aliases=["informe"], help="one-screen project report (for people and AI agents)")
    s.add_argument("project")
    s.add_argument("--json", action="store_true", help="machine-readable output")
    s.add_argument("--full", "--completo", action="store_true", help="every line of every section (not collapsed)")
    s.set_defaults(f=cmd_report)
    sub.add_parser("recipes", aliases=["recetas"], help="list recipes").set_defaults(f=cmd_recipes)
    s = sub.add_parser("music", aliases=["musica"], help="download a song with yt-dlp, or compose an original one")
    s.add_argument("query", nargs="?")
    s.add_argument("--compose", "--componer", action="store_true",
                   help="compose an original instrumental track (no samples; a proof of origin next to it)")
    s.add_argument("--preset", "--estilo", help="style: upbeat, calm, tense, warm, trap (or a pack's)")
    s.add_argument("--seconds", "--segundos", type=float, help="length of a standalone track (default: the sections' or the script's, else 60)")
    s.add_argument("--seed", "--semilla", type=int, help="same seed + preset + length = the same track")
    s.add_argument("--bpm", type=float, help="tempo (default: the preset's)")
    s.add_argument("--out", "--salida", help="file to write (.flac, .wav, .m4a, .mp3; default music/composed/)")
    s.add_argument("--pack", "--paquete", help="use this pack's music presets (packs/<name>/pack.yaml music:)")
    s.add_argument("--script", "--guion", help="with --compose: a script whose arc headings (# Conflict, # Question…) "
                   "shape the music; its sentences are spread over the track")
    s.add_argument("--sections", "--secciones", help='with --compose: JSON [{"kind": "intro", "start": 0, "end": 6}, …]; '
                   "kinds: intro, verse, chorus, break, silence, outro")
    s.add_argument("--accents", "--acentos", help="with --compose: seconds for a soft cymbal + low thump (e.g. 7.2,24.3)")
    s.add_argument("--project", "--proyecto", help="compose for this project's plan (its sentences and graphics)")
    s.set_defaults(f=cmd_music)
    s = sub.add_parser("check", aliases=["verificar"], help="automatic review of a render or any video (check.json + listen/)")
    s.add_argument("project", nargs="?")
    s.add_argument("--video", help="check this video file instead of a project (it is only read)")
    s.add_argument("--summary", "--resumen", help="with --video: what is known about it (the .summary.json of sve "
                   "audio or a render's; found by itself next to the video as <stem>.summary.json)")
    s.add_argument("--texts", "--textos", help="with --video: JSON list of its text boxes {text, x, y, w, h, start, "
                   "end} in pixels and seconds, for the safe zone")
    s.add_argument("--score", "--partitura", help="with --video: JSON with the beats of its music; the cuts are "
                   "checked against them")
    s.add_argument("--stems", "--pistas", help="with --video: folder with original.wav, music.wav and/or sfx.wav")
    s.add_argument("--platform", "--plataforma", choices=("tiktok", "reels", "shorts", "youtube"),
                   help="where it will be published: its length limits")
    s.add_argument("--version", dest="version", help="version folder (default: the latest rendered one, draft included)")
    s.add_argument("--out", "--salida", dest="out", help="folder for check.json and snippets (default: the "
                   "version folder, or <video stem>_check/ next to the video)")
    s.set_defaults(f=cmd_check)
    s = sub.add_parser("products", aliases=["productos"], help="products recognized by the vision model")
    s.add_argument("project")
    s.set_defaults(f=cmd_products)
    s = sub.add_parser("enhance", aliases=["mejorar"], help="upscale small photos / reduce big ones (cache/photos/)")
    s.add_argument("project")
    s.add_argument("--force", "--forzar", action="store_true", help="redo photos already enhanced")
    s.set_defaults(f=cmd_enhance)
    s = sub.add_parser("graphic", aliases=["grafico"], help="preview animated graphics (style proof, a plan shot, a cue)")
    s.add_argument("project", nargs="?")
    s.add_argument("--proof", "--prueba", action="store_true", help="every template on one sheet, vertical and landscape")
    s.add_argument("--shot", "--toma", type=int, help="graphic shot N of the plan (1 = the first graphic)")
    s.add_argument("--cue", "--marca", help="a graphic written as a cue: 'bars data=\"A:15, B:40\" unit=\"%%\"'")
    s.add_argument("--pack", "--paquete", help="draw with this pack (packs/<name>/)")
    s.add_argument("--video", action="store_true", help="with --proof: also a clip of every template in a row")
    s.add_argument("--out", "--salida", help="folder for the pictures (default: cache/graphics)")
    s.set_defaults(f=cmd_graphic)
    s = sub.add_parser("broll", aliases=["tomas"], help="fetch third-party clips, with a record: for the plan's broll cutaways, or for a --query")
    s.add_argument("project", nargs="?")
    s.add_argument("--dry-run", "--simular", action="store_true", dest="dry_run",
                   help="list what would be fetched; download nothing, change nothing")
    s.add_argument("--force", "--forzar", action="store_true", help="fetch again the cutaways that already have a clip")
    s.add_argument("--unused", "--clean", "--sin-usar", "--limpiar", action="store_true",
                   help="list the clips no plan uses and the search cache, with their size (deletes nothing)")
    s.add_argument("--yes", "--si", action="store_true", help="with --clean: delete them")
    s.add_argument("--query", "--consulta", help="no plan: search clips of this and make a sheet to choose from")
    s.add_argument("--source", "--fuente", action="append", metavar="NAME",
                   help="with --query: only these sources (pexels, pixabay, wikimedia; repeatable or with commas)")
    s.add_argument("--count", "--cuantas", type=int, help="with --query: clips on the sheet (default 12)")
    s.add_argument("--pick", "--elegir", action="append", metavar="IDS",
                   help="download these clips of the sheet (pexels:123,pixabay:45) with credits.json and credits.txt")
    shape = s.add_mutually_exclusive_group()
    shape.add_argument("--vertical", action="store_true", help="with --query: 9:16, framed around the subject")
    shape.add_argument("--landscape", "--horizontal", action="store_true", help="with --query: 16:9, framed around the subject")
    s.add_argument("--language", "--idioma", choices=("es", "en"),
                   help="with --query: language of the search and of credits.txt (default: the project's or base recipe's)")
    s.add_argument("--out", "--salida", help="with --query: folder of the sheet and the clips (default: cache/broll/<query>/)")
    s.set_defaults(f=cmd_broll)
    s = sub.add_parser("make", aliases=["hacer"], help="the whole video: plan if missing, footage, render, review")
    s.add_argument("project")
    s.add_argument("--final", action="store_true", help="render in final quality (default: a draft)")
    s.add_argument("--force", "--forzar", action="store_true", help="make the plan again")
    s.add_argument("--short", "--corto", action="append", metavar="NAME",
                   help="also render this short of the plan once the video is settled; repeatable")
    s.add_argument("--shorts", "--cortos", action="store_true", help="also render every short of the plan")
    s.set_defaults(f=cmd_make)
    s = sub.add_parser("transcribe", aliases=["transcribir"],
                       help="transcribe an audio or video file (no project): words with times, optional .srt")
    s.add_argument("file", help="any audio or video file (.wav, .m4a, .opus, .ogg, .mp3, .mp4…)")
    s.add_argument("--model", "--modelo", help="Whisper model: tiny, base, small, medium, large-v3 (default: the "
                   "base recipe's, small)")
    s.add_argument("--language", "--idioma", help="language spoken (es, en…; default: the base recipe's)")
    s.add_argument("--out", "--salida", help="words file to write (default: <stem>_words.json next to the file)")
    s.add_argument("--srt", action="store_true", help="also write subtitles (.srt) next to the words file")
    _listen_flags(s)
    s.set_defaults(f=cmd_transcribe)
    s = sub.add_parser("audio", help="the whole audio of a finished video from a voice recording (no project)")
    s.add_argument("video", help="the finished video (its picture is copied as it is; its own sound is replaced)")
    s.add_argument("--voice", "--voz", required=True, help="the voice recording (.wav, .m4a, .opus, .ogg, .mp3…)")
    s.add_argument("--offset", "--desfase", type=float, default=0.0, help="second of the video where the voice starts")
    s.add_argument("--music", "--musica", help="compose (the engine composes it for this voice), an audio file, or "
                   "none (default: none)")
    s.add_argument("--preset", "--estilo", help="with --music compose: upbeat, calm, tense, warm, trap")
    s.add_argument("--bpm", type=float, help="with --music compose: tempo (default: the preset's)")
    s.add_argument("--seed", "--semilla", type=int, help="with --music compose: same seed = the same track")
    s.add_argument("--script", "--guion", help="with --music compose: the script read in the voice; its arc headings "
                   "(# Conflict, # Question…) shape the music")
    s.add_argument("--sections", "--secciones", help='with --music compose: JSON [{"kind": "intro", "start": 0, '
                   '"end": 6}, …]; kinds: intro, verse, chorus, break, silence, outro')
    s.add_argument("--accents", "--acentos", help="with --music compose: seconds for a soft cymbal + low thump "
                   "(e.g. 7.2,24.3)")
    s.add_argument("--sfx", "--efectos", help='JSON [["whoosh", 1.2, -11], …]; names: whoosh, pop, flash, keystroke, '
                   "shutter")
    s.add_argument("--voice-presence", "--voz-presencia", action="store_true", dest="voice_presence",
                   help="EQ + compressor so the voice cuts through the music (recipe audio.voice_presence)")
    s.add_argument("--loudness", "--volumen", type=float, help="integrated LUFS of the result, -30 to -5 (default: "
                   "the recipe's audio.loudness, -14)")
    s.add_argument("--music-under-voice-db", "--musica-bajo-voz", type=float, dest="music_under_voice_db",
                   help="music this many dB under the voice while it speaks (recipe music.under_voice_db, 7)")
    s.add_argument("--music-under-pause-db", "--musica-bajo-pausa", type=float, dest="music_under_pause_db",
                   help="… and this many in its pauses (music.under_pause_db, 2)")
    s.add_argument("--music-intro-db", "--musica-intro", type=float, dest="music_intro_db",
                   help="before the first word, this many dB louder than in pauses (music.intro_db, 4)")
    s.add_argument("--recipe", "--receta", help="take the settings (audio, music, sfx) from this recipe instead of base")
    s.add_argument("--out", "--salida", help="video to write (default: <video stem>_audio.mp4 next to the video)")
    _listen_flags(s)
    s.set_defaults(f=cmd_audio)
    sub.add_parser("doctor", help="check FFmpeg, fonts, models and optional parts").set_defaults(f=cmd_doctor)
    return ap


def main(argv=None):
    # before anything prints or librosa/numba load: safe console encoding (Windows code pages) and a
    # writable numba cache
    configure_console()
    configure_numba_cache()
    a = parser().parse_args(argv)
    a.f(build_services(), a)
