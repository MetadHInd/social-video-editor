"""transcription.context / replace / vad_pad_ms: the replacements on their own, and their effect in projects
(cached analyses, script matching), `sve transcribe` and `sve audio`. No model: the transcribers are fakes."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.files import legacy_es
from social_video_editor.adapters.files.recipes import YamlRecipeRepository
from social_video_editor.adapters.whisper.worker import vad_parameters
from social_video_editor.application import analyze
from social_video_editor.application.transcribe import transcription_settings
from social_video_editor.domain import heard_words as hw
from social_video_editor.domain import script_align
from social_video_editor.domain.models import UserError

from test_analyze_parallel import Transcriber, clips, make_project, services  # noqa: F401  (clips: a fixture)
from test_audio_track import media as voice_media, svc as audio_svc  # noqa: F401  (fixtures)
from test_transcribe import FakeTranscriber, media, svc, words_of  # noqa: F401  (media, svc: fixtures)


def said(text, replace):
    return " ".join(w["word"] for w in hw.apply(words_of(text), replace))


@pytest.mark.parametrize("text, replace, expected", [
    ("we use ACMI today.", {"acmi": "AcmeFlow"}, "we use AcmeFlow today."),
    ("¿Acmí? «acmi», acmi!", {"ACMI": "AcmeFlow"}, "¿AcmeFlow? «AcmeFlow», AcmeFlow!"),
    ("acmity acmi's preacmi acmi-style", {"acmi": "X"}, "acmity acmi's preacmi acmi-style"),
    ("call -acmi acmi -style", {"acmi": "X"}, "call -acmi acmi -style"),       # words Whisper cut at a hyphen
    ("the acme flow, works", {"acme flow": "AcmeFlow"}, "the AcmeFlow, works"),
    ("the acme-flow works", {"acme flow": "AcmeFlow"}, "the AcmeFlow works"),
    ("the acme. Flow works", {"acme flow": "AcmeFlow"}, "the acme. Flow works"),   # two sentences
    ("acmeflow is here", {"acmeflow": "Acme Flow Pro"}, "Acme Flow Pro is here"),
    ("acme flow acme", {"acme": "A", "acme flow": "B"}, "B A"),                    # the longest first
    ("a b", {"a": "b", "b": "a"}, "b a"),                                          # never replaced again
    ("este ano y este año", {"ano": "mes"}, "este mes y este año"),                # ñ is another letter
    ("I write C++ and c", {"c++": "Rust"}, "I write Rust and c"),
    ("ends in acmi.", {"acmi": "Acme Inc."}, "ends in Acme Inc."),
])
def test_replacements(text, replace, expected):
    assert said(text, replace) == expected


def test_times_are_kept_split_or_merged():
    words = [{"word": "acme", "start": 1.0, "end": 1.4, "prob": 0.9}, {"word": "flow", "start": 1.5, "end": 2.0, "prob": 0.5}]
    assert hw.apply(words, {"acme flow": "Zen Trix"}) == [{**words[0], "word": "Zen"}, {**words[1], "word": "Trix"}]
    assert hw.apply(words, {"acme flow": "AcmeFlow"}) == [{"word": "AcmeFlow", "start": 1.0, "end": 2.0, "prob": 0.5}]
    three = hw.apply(words, {"flow": "ab cd e"})
    assert [(w["word"], w["start"], w["end"]) for w in three[1:]] == [("ab", 1.5, 1.7), ("cd", 1.7, 1.9), ("e", 1.9, 2.0)]
    assert words[0]["word"] == "acme"                                              # the input is not changed


@pytest.mark.parametrize("t, message", [
    ({"replace": ["a"]}, "not a list of pairs"), ({"replace": {"a": ""}}, "empty side"),
    ({"replace": {"...": "a"}}, "empty side"), ({"replace": {True: "a"}}, "between quotes"),
    ({"context": 5}, "is not text"), ({"vad_pad_ms": "much"}, "milliseconds"), ({"vad_pad_ms": -1}, "from 0 to 3000"),
    ({"vad_pad_ms": True}, "milliseconds"),
])
def test_mistakes_say_what_to_fix(t, message):
    with pytest.raises(UserError, match=message):
        hw.checked(t)


def test_replace_flag():
    assert hw.parse_pairs(["acmi flow=AcmeFlow", "x = y"]) == {"acmi flow": "AcmeFlow", "x": "y"}
    for bad in ("acmi", "=x", "x="):
        with pytest.raises(UserError, match="HEARD=WRITTEN"):
            hw.parse_pairs([bad])


def test_recipe_keys_and_spanish_aliases():
    es = {"transcripcion": {"contexto": "AcmeFlow", "reemplazar": {"modelo": "Acme"}, "margen_voz_ms": 700}}
    assert legacy_es.config(es)["transcription"] == {"context": "AcmeFlow", "replace": {"modelo": "Acme"}, "vad_pad_ms": 700}
    t = YamlRecipeRepository().load("base", {"transcription": {"replace": {"es": "is"}}})["transcription"]
    assert t["replace"] == {"es": "is"}                   # not taken for a value per language
    assert YamlRecipeRepository().load("base")["transcription"]["replace"] == {}


def test_the_voice_filter_takes_the_padding():
    from faster_whisper.vad import VadOptions

    assert vad_parameters({}) is None and vad_parameters({"vad_pad_ms": None}) is None
    assert VadOptions(**vad_parameters({"vad_pad_ms": 0})).speech_pad_ms == 0
    assert VadOptions(**vad_parameters({"vad_pad_ms": 900})).speech_pad_ms == 900


# ── projects: the cached transcription follows the settings ──────────────────

@pytest.mark.parametrize("jobs", [1, 3])
def test_context_and_padding_transcribe_a_cached_source_again(tmp_path, clips, jobs):  # noqa: F811
    project = make_project(tmp_path, "p", clips[:4], {"analysis": {"jobs": jobs}})         # clip 3 has no sound
    analyze.prepare_sources(services(), project)
    for change in ({"context": "AcmeFlow"}, {"vad_pad_ms": 800}, {"context": "Zentrixa"}):
        project.cfg["transcription"].update(change)
        fake = services()
        fake.video.samples = None                                                         # only the words are redone
        analyze.prepare_sources(fake, project)
        assert len(fake.transcriber.calls) == 3
        assert all(s[k] == v for s in fake.transcriber.settings for k, v in change.items())
        fake = services()
        analyze.prepare_sources(fake, project)
        assert fake.transcriber.calls == []


def test_replacements_are_made_again_without_transcribing(tmp_path, clips):  # noqa: F811
    project = make_project(tmp_path, "p", clips[:1])
    _, (before,) = analyze.prepare_sources(services(), project)                            # "wav of clip_0.mov"
    fake = services()
    project.cfg["transcription"]["replace"] = {"WAV OF": "sound"}
    _, (a,) = analyze.prepare_sources(fake, project)
    assert [w["word"] for w in a["words"]] == ["sound", "clip_0.mov"] and a["words"][0]["end"] == 0.9
    assert script_align.align(["Sound clip_0.mov"], script_align.transcript([a]))[0]        # the script is found
    project.cfg["transcription"]["replace"] = {"wav": "audio file"}
    _, (a,) = analyze.prepare_sources(fake, project)
    assert [w["word"] for w in a["words"]] == ["audio", "file", "of", "clip_0.mov"]
    project.cfg["transcription"]["replace"] = {}
    _, (a,) = analyze.prepare_sources(fake, project)
    assert a == before and fake.transcriber.calls == []


def test_a_new_transcription_without_words_keeps_the_old_ones(tmp_path, clips, capsys):  # noqa: F811
    project = make_project(tmp_path, "p", clips[:1])
    _, (before,) = analyze.prepare_sources(services(), project)
    project.cfg["transcription"]["context"] = "AcmeFlow"
    fake = services()
    fake.transcriber.transcribe_info = lambda *a: ([], None)
    _, (a,) = analyze.prepare_sources(fake, project)
    assert a["words"] == before["words"] and "keeping the previous one" in capsys.readouterr().out
    fake = services()
    analyze.prepare_sources(fake, project)
    assert len(fake.transcriber.calls) == 1                                                 # tried again


def test_an_older_cache_is_kept_and_its_context_recorded(tmp_path, clips, capsys):  # noqa: F811
    project = make_project(tmp_path, "p", clips[:1], {"transcription": {"context": "Zentrixa"}})
    analyze.prepare_sources(services(), project)
    path = next(project.cache.glob("*_analysis.json"))
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["heard_with"]
    path.write_text(json.dumps(old), encoding="utf-8")
    capsys.readouterr()
    for context, calls, noted in (("Zentrixa", 0, True), ("Zentrixa", 0, False), ("AcmeFlow", 1, False)):
        project.cfg["transcription"]["context"] = context
        fake = services()
        analyze.prepare_sources(fake, project)
        assert len(fake.transcriber.calls) == calls
        assert json.loads(path.read_text(encoding="utf-8"))["heard_with"]["context"] == context
        assert ("does not say which transcription.context" in capsys.readouterr().out) is noted


# ── sve transcribe and sve audio ─────────────────────────────────────────────

def test_settings_of_a_run_are_added_to_the_recipes():
    base = {"model": "small", "context": "old", "replace": {"a": "b"}, "vad_pad_ms": None}
    fake = SimpleNamespace(recipes=SimpleNamespace(load=lambda name: {"transcription": base}))
    t = transcription_settings(fake, None, None, 3.0, {"context": "new", "replace": {"c": "d"}, "vad_pad_ms": 600})
    assert t["context"] == "new" and t["replace"] == {"a": "b", "c": "d"} and t["vad_pad_ms"] == 600
    assert transcription_settings(fake, None, None, 3.0)["context"] == "old"


@pytest.mark.integration
@requires_ffmpeg
def test_transcribe_command_replaces_words_in_the_json_and_the_srt(svc, media, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cli, "build_services", lambda: svc)
    svc.transcriber = FakeTranscriber(words_of("I use acmi flow. Zen trixa too."))
    cli.main(["transcribe", str(media["ogg"]), "--srt", "--contexto", "AcmeFlow", "--reemplazar", "acmi flow=AcmeFlow",
              "--replace", "zen trixa=Zentrixa", "--margen-voz-ms", "900"])
    settings = svc.transcriber.calls[0][1]
    assert settings["context"] == "AcmeFlow" and settings["vad_pad_ms"] == 900
    words = json.loads((tmp_path / "note_words.json").read_text(encoding="utf-8"))
    assert [w["word"] for w in words] == ["I", "use", "AcmeFlow.", "Zentrixa", "too."]
    srt = (tmp_path / "note.srt").read_text(encoding="utf-8")
    assert "I use AcmeFlow." in srt and "Zentrixa too." in srt


@pytest.mark.integration
@requires_ffmpeg
def test_audio_command_follows_the_script_with_the_replaced_words(voice_media, audio_svc, tmp_path, monkeypatch):  # noqa: F811
    from test_audio_track import FakeTranscriber as Voice

    video, voice = voice_media
    monkeypatch.setenv("SVE_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(cli, "build_services", lambda: audio_svc)
    audio_svc.transcriber = Voice(["qqq www eee.", "rrr ttt yyy.", "uuu iii ooo?"])
    heard = {}
    plain = audio_svc.transcriber.transcribe
    audio_svc.transcriber.transcribe = lambda wav, t, work: (heard.update(t), plain(wav, t, work))[1]
    script = tmp_path / "script.md"
    script.write_text("# Scene\nAcmeFlow is ready today.\n# Conflict\nBut nobody came along.\n# Question\nWhat about tomorrow?\n",
                      encoding="utf-8")
    cli.main(["audio", str(video), "--voice", str(voice), "--music", "compose", "--script", str(script), "--context",
              "AcmeFlow", "--vad-pad-ms", "700", "--replace", "qqq www eee=AcmeFlow is ready today", "--replace",
              "rrr ttt yyy=But nobody came along", "--replace", "uuu iii ooo=What about tomorrow"])
    s = json.loads(Path(tmp_path / "clip_audio.summary.json").read_text(encoding="utf-8"))
    assert [k for k, _, _ in s["music_composed"]["sections"]] == ["intro", "suspense", "chorus"]
    assert heard["context"] == "AcmeFlow" and heard["vad_pad_ms"] == 700


def test_split_words_always_last_something():
    def split(end, text):
        out = hw.apply([{"word": "x", "start": 1.0, "end": end, "prob": 1.0}], {"x": text})
        assert out[0]["start"] == 1.0 and out[-1]["end"] == pytest.approx(end)
        assert all(a["end"] == b["start"] for a, b in zip(out, out[1:]))
        return [w["end"] - w["start"] for w in out]

    assert min(split(1.3, "a extraordinarily b long")) >= hw.MIN_WORD - 0.0011
    assert min(split(1.06, "a extraordinarily b")) == pytest.approx(0.02, abs=0.0011)      # too short: equal parts
    assert min(split(1.001, "a b c d e")) > 0
    assert split(1.0, "a b") == [0, 0]


def test_the_later_layer_wins_whatever_the_case(tmp_path, monkeypatch):
    monkeypatch.setenv("SVE_WORKSPACE", str(tmp_path))
    (tmp_path / "recipes").mkdir()
    (tmp_path / "recipes" / "mine.yaml").write_text(
        "transcription: {replace: {acmi: Recipe, ACMÍ: Recipe2, other: Kept}}\n", encoding="utf-8")
    t = YamlRecipeRepository().load("mine", {"transcription": {"replace": {"acmi": "Project"}}})["transcription"]
    assert said("Acmi acmí other", t["replace"]) == "Project Project Kept"
    fake = SimpleNamespace(recipes=None)
    run = transcription_settings(fake, None, None, 1.0, {"replace": {"Acmí": "Run"}}, t)
    assert said("ACMI other", run["replace"]) == "Run Kept"


@pytest.mark.parametrize("jobs", [1, 3])
def test_reading_a_project_with_old_spanish_caches_writes_nothing(tmp_path, clips, capsys, jobs):  # noqa: F811
    project = make_project(tmp_path, "old", clips[:2], {"analysis": {"jobs": jobs}, "transcription": {"context": "Zentrixa"}})
    for clip in clips[:2]:
        stem = clip.stem
        old = {"ruta": str(clip), "duracion": 10.0, "ancho": 1080, "alto": 1920, "audio": True}
        (project.cache / f"{stem}_info.json").write_text(json.dumps(old), encoding="utf-8")
        (project.cache / f"{stem}_media.json").write_text(json.dumps(          # its folder was moved since then
            {"id": stem, "path": str(clip), "duration": 10.0, "width": 1080, "height": 1920, "has_audio": True,
             "size": clip.stat().st_size, "proxy": f"/before/{stem}_proxy.mp4", "wav": None}), encoding="utf-8")
        (project.cache / f"{stem}_analisis.json").write_text(json.dumps(
            {"id": stem, "duracion": 10.0, "muestras": [], "escenas": [], "audio": None,
             "palabras": [{"p": "hola", "ini": 0.0, "fin": 0.4, "prob": 1.0}], "voz": {"tramos": [], "proporcion": 0}}),
            encoding="utf-8")
        for name in (f"{stem}_proxy.mp4", f"{stem}_16k.wav"):
            (project.cache / name).write_text("x")
    state = lambda: {str(p): p.stat().st_mtime_ns for p in [project.cache.parent, *project.cache.parent.rglob("*")]}
    before = state()
    for context in ("Zentrixa", "AcmeFlow"):                           # also after an explicit change
        project.cfg["transcription"]["context"] = context
        fake = services()
        _, analyses = analyze.prepare_sources(fake, project)
        assert [[w["word"] for w in a["words"]] for a in analyses] == [["hola"], ["hola"]]
        assert fake.transcriber.calls == [] and state() == before
        out = capsys.readouterr().out
        assert "words are kept" in out and "--force" in out
    # saved for another reason: then the context is recorded, and a later change is noticed
    project.cfg["transcription"]["replace"] = {"hola": "AcmeFlow"}
    analyze.prepare_sources(services(), project)
    saved = json.loads((project.cache / f"{clips[0].stem}_analysis.json").read_text(encoding="utf-8"))
    assert saved["heard_with"]["context"] == "AcmeFlow" and saved["words"][0]["word"] == "AcmeFlow"
    project.cfg["transcription"]["context"] = "Other"
    fake = services()
    analyze.prepare_sources(fake, project)
    assert len(fake.transcriber.calls) == 2


def test_reading_a_current_project_again_writes_nothing(tmp_path, clips):  # noqa: F811
    project = make_project(tmp_path, "p", clips[:2])
    analyze.prepare_sources(services(), project)
    state = lambda: {p.name: p.stat().st_mtime_ns for p in project.cache.iterdir()}
    before = state()
    analyze.prepare_sources(services(), project)
    assert state() == before
