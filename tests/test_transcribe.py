"""`sve transcribe` and robust transcription: any audio decoded by FFmpeg, a time limit for the worker, the
"downloading" notice, a fallback to a model already downloaded, words.json and a valid .srt.

Everything but the last test runs without a Whisper model: workers are small fake modules and the
transcriber of the use case is a test double. The last test transcribes for real when the small model is
already in this machine's Hugging Face cache (nothing is downloaded: the tests run with SVE_OFFLINE)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest

from social_video_editor import cli
from social_video_editor.adapters.clip.detector import hub_cache
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.adapters.whisper import transcriber as tr
from social_video_editor.adapters.whisper.decode import SAMPLE_RATE, decode_command, load_audio
from social_video_editor.application.transcribe import output_paths, transcribe_file
from social_video_editor.container import build_services
from social_video_editor.domain.models import UserError
from social_video_editor.domain.text_layout import phrase_groups, srt_text

from conftest import requires_ffmpeg

REAL_HUB = hub_cache()            # read before the fixtures point the caches into tmp_path
SRT_TIME = re.compile(r"^(\d\d):(\d\d):(\d\d),(\d\d\d) --> (\d\d):(\d\d):(\d\d),(\d\d\d)$")


# ── pure parts: time limit, fallback model, cache check ──────────────────────

def test_timeout_grows_with_the_audio_and_the_download():
    assert tr.timeout_for(60, cached=True) == 120 + 4 * 60
    assert tr.timeout_for(60, cached=False) == 120 + 4 * 60 + 900
    assert tr.timeout_for(None, cached=True) == 120 + 4 * tr.UNKNOWN_DURATION      # not measured
    assert tr.timeout_for(0, cached=True) == tr.timeout_for(None, cached=True)


@pytest.mark.parametrize("raw, expected", [("5", 5.0), ("0.5", 0.5), ("", None), ("x", None), ("0", None),
                                           ("-3", None)])
def test_timeout_override(raw, expected):
    assert tr.timeout_override({tr.TIMEOUT_ENV: raw}) == expected
    assert tr.timeout_override({}) is None


@pytest.mark.parametrize("wanted, cached, expected", [
    ("medium", ["tiny", "small"], "small"),            # not downloaded: the closest one not bigger
    ("medium", ["tiny", "large-v3"], "tiny"),
    ("small", ["medium", "large-v3"], "medium"),       # nothing smaller here: the smallest bigger one
    ("medium", ["large-v3-turbo", "large-v3"], "large-v3-turbo"),
    ("small", ["tiny", "small"], "tiny"),              # downloaded and failed: only a smaller one helps
    ("small", ["small", "medium"], None),
    ("tiny", ["tiny", "small"], None),
    ("small", ["small"], None),
    ("large-v3", [], None),
    (None, ["tiny"], "tiny"),                          # missing = small
    ("/models/mine", ["base", "small"], "small"),      # a folder: any downloaded size
])
def test_fallback_model(wanted, cached, expected):
    assert tr.fallback_model(wanted, cached) == expected


def test_faster_whisper_cache_check(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    snap = tmp_path / "hub" / "models--Systran--faster-whisper-medium" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}", encoding="utf-8")
    assert not tr.faster_whisper_cached("medium")          # a download that stopped before model.bin
    (snap / "model.bin").write_bytes(b"x")
    assert tr.faster_whisper_cached("medium")
    assert not tr.faster_whisper_cached("small")
    turbo = tmp_path / "hub" / "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo" / "snapshots" / "x"
    turbo.mkdir(parents=True)
    (turbo / "model.bin").write_bytes(b"x")
    assert tr.faster_whisper_cached("large-v3-turbo") and tr.faster_whisper_cached("turbo")
    assert tr.faster_whisper_cached(str(tmp_path))         # a local model folder
    assert tr.cached_models(tr.faster_whisper_cached) == ["medium", "large-v3-turbo"]


# ── run_worker with fake workers ─────────────────────────────────────────────

WORKER = """\
import json, os, sys, time
cfg = json.load(open(sys.argv[2], encoding="utf-8"))
model = cfg.get("model")
if model in cfg.get("sleep_for", []):
    time.sleep(30)
if model in cfg.get("fail_for", []):
    sys.exit("model " + model + " is broken")
words = [{"word": model, "start": 0.0, "end": 0.5, "prob": 1.0},
         {"word": os.environ.get("HF_HUB_DOWNLOAD_TIMEOUT", ""), "start": 0.5, "end": 0.6, "prob": 1.0},
         {"word": os.environ.get("HF_HUB_OFFLINE", ""), "start": 0.6, "end": 0.7, "prob": 1.0}]
json.dump(words, open(sys.argv[3], "w", encoding="utf-8"))
"""


@pytest.fixture
def fake_worker(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "fake_sve_transcribe_worker.py").write_text(WORKER, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(mods))
    monkeypatch.delenv("HF_HUB_DOWNLOAD_TIMEOUT", raising=False)
    work = tmp_path / "work"
    work.mkdir()
    return "fake_sve_transcribe_worker", work


def test_a_run_that_takes_too_long_is_stopped(fake_worker, capsys):
    module, work = fake_worker
    t0 = time.monotonic()
    words = tr.run_worker(module, "a.wav", {"model": "small", "sleep_for": ["small"], "duration": 5}, work,
                          is_cached=lambda m: m == "small", timeout=1.0)
    assert words is None and time.monotonic() - t0 < 15
    out = capsys.readouterr().out
    assert "took more than 1 s and was stopped" in out and tr.TIMEOUT_ENV in out


def test_the_time_limit_can_be_forced_from_the_environment(fake_worker, monkeypatch, capsys):
    module, work = fake_worker
    monkeypatch.setenv(tr.TIMEOUT_ENV, "1")
    words = tr.run_worker(module, "a.wav", {"model": "small", "sleep_for": ["small"], "duration": 5}, work,
                          is_cached=lambda m: m == "small")
    assert words is None and "took more than 1 s" in capsys.readouterr().out


def test_a_timeout_falls_back_to_a_smaller_downloaded_model(fake_worker, capsys):
    module, work = fake_worker
    used = {}
    words = tr.run_worker(module, "a.wav", {"model": "small", "sleep_for": ["small"], "duration": 5}, work,
                          is_cached=lambda m: m in ("tiny", "small"), timeout=2.0, used=used)
    assert words[0]["word"] == "tiny" and used["model"] == "tiny"
    out = capsys.readouterr().out
    assert "was stopped" in out and "transcribing with the tiny model instead" in out


def test_offline_a_model_that_is_not_downloaded_is_not_started(fake_worker, capsys):
    module, work = fake_worker                  # SVE_OFFLINE (conftest): nothing may be downloaded
    used = {}
    words = tr.run_worker(module, "a.wav", {"model": "medium", "fail_for": ["medium"], "duration": 5}, work,
                          is_cached=lambda m: m in ("tiny", "small"), used=used)
    assert [w["word"] for w in words] == ["small", "30", "1"] and used["model"] == "small"   # hub offline too
    out = capsys.readouterr().out
    assert "model medium is not downloaded and SVE_OFFLINE (or HF_HUB_OFFLINE) is set; using small" in out
    assert "is broken" not in out and "downloading" not in out          # never started
    assert tr.run_worker(module, "a.wav", {"model": "medium", "duration": 5}, work, is_cached=lambda m: False) is None
    assert "no other model is downloaded" in capsys.readouterr().out


def test_online_a_failed_download_falls_back_to_the_closest_model(fake_worker, monkeypatch, capsys):
    module, work = fake_worker
    monkeypatch.delenv("SVE_OFFLINE", raising=False)
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    used = {}
    words = tr.run_worker(module, "a.wav", {"model": "medium", "fail_for": ["medium"], "duration": 5}, work,
                          is_cached=lambda m: m in ("tiny", "large-v3"), used=used)
    assert words[0]["word"] == "tiny" and used["model"] == "tiny"
    out = capsys.readouterr().out
    assert "downloading Whisper model medium" in out and "model medium is broken" in out
    assert "transcribing with the tiny model instead" in out


def test_all_attempts_share_one_total_time_limit(fake_worker, monkeypatch, capsys):
    module, work = fake_worker
    limits, clock = [], [1000.0]

    def run_once(module, src, settings, workdir, engine, timeout, no_downloads=False):
        limits.append((settings["model"], timeout))
        clock[0] += timeout                         # every attempt uses its whole time and fails
        return None

    first = tr.timeout_for(60, True)
    with monkeypatch.context() as m:
        m.setattr(tr, "_run_once", run_once)
        m.setattr(tr.time, "monotonic", lambda: clock[0])
        used = {}
        assert tr.run_worker(module, "a.wav", {"model": "small", "duration": 60}, work,
                             is_cached=lambda m: m in ("tiny", "small"), used=used) is None
        assert limits == [("small", first), ("tiny", first)] and used["deadline"] == 1000.0 + 2 * first
        limits.clear()
        tr.run_worker(module, "a.wav", {"model": "small", "duration": 60}, work,
                      is_cached=lambda m: m in ("tiny", "small"),
                      deadline=clock[0] + first + 30)        # a shared deadline: the fallback gets what is left
        assert limits == [("small", first), ("tiny", 30)]
    used = {}
    assert tr.run_worker(module, "a.wav", {"model": "small", "duration": 5}, work, is_cached=lambda m: True,
                         deadline=time.monotonic() - 1, used=used) is None
    assert "no time left" in capsys.readouterr().out and used["deadline"] < time.monotonic()


def test_the_engine_fallback_does_not_repeat_the_model_fallback(monkeypatch):
    calls = []

    class Engine:
        takes_options = True

        def __init__(self, name, words):
            self.name, self.words, self.device = name, words, "test"
            self.last_model, self.last_deadline = None, None

        def ready(self, settings=None):
            return None

        def run(self, wav, settings, workdir, model_fallback=True, deadline=None):
            calls.append((self.name, model_fallback, deadline))
            self.last_deadline = 123.0
            return self.words

    cpu, gpu = Engine("faster-whisper", [{"word": "x", "start": 0, "end": 1, "prob": 1}]), Engine("mlx", None)
    words, info = tr.EngineTranscriber(cpu, [gpu]).transcribe_info("a.wav", {"engine": "mlx"}, None)
    assert words and info["engine"] == "faster-whisper"
    assert calls == [("mlx", True, None), ("faster-whisper", False, 123.0)]


def test_a_download_is_announced_with_its_size(fake_worker, monkeypatch, capsys):
    module, work = fake_worker
    monkeypatch.delenv("SVE_OFFLINE", raising=False)
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    words = tr.run_worker(module, "a.wav", {"model": "medium", "duration": 5}, work, is_cached=lambda m: False)
    assert [w["word"] for w in words] == ["medium", "30", ""]      # download timeout set, downloads on
    assert "downloading Whisper model medium (~1.5 GB) once…" in capsys.readouterr().out


def test_without_another_model_a_failure_is_none(fake_worker, capsys):
    module, work = fake_worker
    used = {}
    assert tr.run_worker(module, "a.wav", {"model": "small", "fail_for": ["small"], "duration": 5}, work,
                         is_cached=lambda m: m == "small", used=used) is None
    assert used["model"] == "small" and "transcribing with" not in capsys.readouterr().out


@pytest.mark.parametrize("body, message", [
    ("open(sys.argv[3], 'w').write('{not json')", "wrote no words"),
    ("json.dump({'word': 'x'}, open(sys.argv[3], 'w'))", "wrote no words"),        # not a list
    ("pass", "wrote no words"),                                                   # no file at all
])
def test_a_worker_that_succeeds_without_a_word_list_is_none(tmp_path, monkeypatch, capsys, body, message):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "bad_sve_worker.py").write_text(f"import json, sys\n{body}\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(mods))
    assert tr.run_worker("bad_sve_worker", "a.wav", {"model": "small", "duration": 5}, tmp_path,
                         is_cached=lambda m: m == "small") is None
    assert message in capsys.readouterr().out


# ── phrases and .srt ─────────────────────────────────────────────────────────

def parse_srt(text: str) -> list[tuple[int, float, float, str]]:
    """(index, start, end, text) of every cue; asserts the .srt layout."""
    cues = []
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        m = SRT_TIME.match(lines[1])
        assert m and len(lines) >= 3, block
        h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, m.groups())
        cues.append((int(lines[0]), h1 * 3600 + m1 * 60 + s1 + ms1 / 1000, h2 * 3600 + m2 * 60 + s2 + ms2 / 1000,
                     " ".join(lines[2:])))
    return cues


def assert_valid_srt(text: str) -> list[tuple[int, float, float, str]]:
    cues = parse_srt(text)
    assert [c[0] for c in cues] == list(range(1, len(cues) + 1))            # consecutive indexes
    for (_, a, b, _), nxt in zip(cues, cues[1:] + [None]):
        assert a <= b
        if nxt is not None:
            assert b <= nxt[1] and a <= nxt[1]                                # times grow
    return cues


def words_of(text: str, step: float = 0.3) -> list[dict]:
    return [{"word": w, "start": round(i * step, 3), "end": round(i * step + step * 0.8, 3), "prob": 0.9}
            for i, w in enumerate(text.split())]


def test_phrases_stop_at_eight_words_or_at_the_end_of_a_sentence():
    words = words_of("one two three four five six seven eight nine ten. ¿Eleven twelve? Thirteen «fourteen.» fifteen")
    groups = phrase_groups(words, 8)
    texts = [" ".join(w["word"] for w in g["words"]) for g in groups]
    assert texts == ["one two three four five six seven eight", "nine ten.", "¿Eleven twelve?",
                     "Thirteen «fourteen.»", "fifteen"]
    assert all(len(g["words"]) <= 8 for g in groups)


def test_phrase_groups_never_overlap_and_srt_is_valid():
    words = words_of("a b c. d e f g h i j k l m n o p q.")
    words[3]["start"] = words[2]["end"] - 0.1               # a word that starts before the last one ends
    cues = assert_valid_srt(srt_text(phrase_groups(words), []))
    assert [c[3] for c in cues] == ["a b c.", "d e f g h i j k", "l m n o p q."]
    assert phrase_groups([]) == [] and phrase_groups([{"word": " ", "start": 0, "end": 1}]) == []


def test_output_paths(tmp_path):
    src = tmp_path / "note.ogg"
    assert output_paths(src, None, False) == (tmp_path / "note_words.json", None)
    assert output_paths(src, None, True) == (tmp_path / "note_words.json", tmp_path / "note.srt")
    assert output_paths(src, tmp_path / "o" / "w.json", True) == (tmp_path / "o" / "w.json", tmp_path / "o" / "w.srt")


# ── decoding any audio with FFmpeg ───────────────────────────────────────────

def test_decode_command_pipes_16k_mono_float():
    cmd = decode_command("in.opus", ffmpeg="ffmpeg")
    assert cmd[:2] == ["ffmpeg", "-nostdin"] and cmd[-1] == "-"
    joined = " ".join(cmd)
    assert "-i in.opus" in joined and "-map 0:a:0" in joined and "-ac 1" in joined
    assert f"-ar {SAMPLE_RATE}" in joined and "-f f32le" in joined


def ffmpeg(*args):
    subprocess.run([FFMPEG, "-nostdin", "-y", "-loglevel", "error", *args], check=True)


@pytest.fixture
def media(tmp_path):
    """A 2 s tone as an Opus voice note (48 kHz), a 48 kHz stereo WAV, a 16 kHz mono WAV, a silent video."""
    tone = ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2"]
    files = {"ogg": tmp_path / "note.ogg", "wav48": tmp_path / "rec48.wav", "wav16": tmp_path / "rec16.wav",
             "mute": tmp_path / "mute.mp4"}
    ffmpeg(*tone, "-c:a", "libopus", "-b:a", "32k", str(files["ogg"]))
    ffmpeg(*tone, "-ac", "2", "-ar", "48000", str(files["wav48"]))
    ffmpeg(*tone, "-ac", "1", "-ar", "16000", str(files["wav16"]))
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=64x64:rate=10:duration=1", "-pix_fmt", "yuv420p", str(files["mute"]))
    files["video"] = tmp_path / "clip.mp4"                     # a video WITH a sound track
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=64x64:rate=10:duration=2", *tone, "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-shortest", str(files["video"]))
    odd = tmp_path / "my notes ñandú" / "voice note é 1.ogg"   # spaces and non-ASCII characters
    odd.parent.mkdir()
    shutil.copy(files["ogg"], odd)
    files["odd"] = odd
    return files


@pytest.mark.integration
@requires_ffmpeg
def test_any_audio_is_decoded_to_16k_mono(media):
    for key in ("ogg", "wav48", "wav16", "video", "odd"):
        audio = load_audio(str(media[key]))
        assert audio.dtype == np.float32 and audio.ndim == 1
        assert abs(len(audio) - 2 * SAMPLE_RATE) < SAMPLE_RATE * 0.05, key
        assert 0.05 < float(np.abs(audio).max()) <= 1.0, key      # lavfi sine: amplitude 1/8


@pytest.mark.integration
@requires_ffmpeg
def test_a_16k_wav_decodes_to_the_same_samples_as_before(media):
    """The project analysis passes a 16 kHz mono WAV: FFmpeg gives the samples soundfile used to read."""
    sf = pytest.importorskip("soundfile")
    before, sr = sf.read(str(media["wav16"]), dtype="float32")
    assert sr == 16000
    assert np.allclose(load_audio(str(media["wav16"])), before, atol=1e-4)


@pytest.mark.integration
@requires_ffmpeg
def test_a_file_without_audio_cannot_be_decoded(media):
    with pytest.raises(RuntimeError, match="could not decode the audio"):
        load_audio(str(media["mute"]))


# ── the use case and the command, with a fake transcriber ────────────────────

SPOKEN = words_of("hello this is a short voice note for a test. does it work? yes it works well.")


class FakeTranscriber:
    def __init__(self, words=SPOKEN):
        self.words, self.calls = words, []

    def transcribe_info(self, wav, settings, workdir):
        assert Path(workdir).is_dir()
        self.calls.append((wav, dict(settings)))
        return list(self.words), {"engine": "fake", "model": settings["model"], "device": "test"}


@pytest.fixture
def svc():
    s = build_services()
    s.transcriber = FakeTranscriber()
    return s


@pytest.mark.integration
@requires_ffmpeg
def test_transcribe_writes_words_and_srt_next_to_the_audio(svc, media, tmp_path):
    r = transcribe_file(svc, media["ogg"], tmp_path / "work", model="base", language="es", srt=True)
    wav, settings = svc.transcriber.calls[0]
    assert wav == str(media["ogg"]) and settings["model"] == "base" and settings["language"] == "es"
    assert settings["duration"] == pytest.approx(2.0, abs=0.1)              # measured once, for the time limit
    assert r["words_file"] == tmp_path / "note_words.json" and r["srt_file"] == tmp_path / "note.srt"
    assert json.loads(r["words_file"].read_text(encoding="utf-8")) == SPOKEN
    cues = assert_valid_srt(r["srt_file"].read_text(encoding="utf-8"))
    assert [c[3] for c in cues] == ["hello this is a short voice note for", "a test.", "does it work?",
                                    "yes it works well."]
    assert cues[0][1] == 0.0 and cues[-1][2] == pytest.approx(SPOKEN[-1]["end"], abs=0.001)


@pytest.mark.integration
@requires_ffmpeg
def test_transcribe_cli_with_spanish_flags_and_an_out_file(svc, media, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_services", lambda: svc)
    out = tmp_path / "out" / "words.json"
    cli.main(["transcribir", str(media["wav48"]), "--modelo", "tiny", "--idioma", "en", "--salida", str(out), "--srt"])
    assert svc.transcriber.calls[0][1]["model"] == "tiny" and svc.transcriber.calls[0][1]["language"] == "en"
    assert json.loads(out.read_text(encoding="utf-8")) == SPOKEN
    assert_valid_srt((tmp_path / "out" / "words.srt").read_text(encoding="utf-8"))
    printed = capsys.readouterr().out
    assert f"{len(SPOKEN)} words" in printed and str(out) in printed
    assert not (tmp_path / "rec48_words.json").exists()


@pytest.mark.integration
@requires_ffmpeg
def test_a_video_with_sound_is_transcribed(svc, media, tmp_path):
    r = transcribe_file(svc, media["video"], tmp_path / "work", srt=True)
    assert svc.transcriber.calls[0][0] == str(media["video"])
    assert r["words_file"] == tmp_path / "clip_words.json" and (tmp_path / "clip.srt").is_file()
    assert json.loads(r["words_file"].read_text(encoding="utf-8")) == SPOKEN


@pytest.mark.integration
@requires_ffmpeg
def test_a_path_with_spaces_and_accents(svc, media, tmp_path):
    odd = media["odd"]
    r = transcribe_file(svc, odd, tmp_path / "work dir ñ", srt=True)
    assert r["words_file"] == odd.with_name("voice note é 1_words.json")
    assert r["srt_file"] == odd.with_name("voice note é 1.srt")
    assert json.loads(r["words_file"].read_text(encoding="utf-8")) == SPOKEN
    assert_valid_srt(r["srt_file"].read_text(encoding="utf-8"))


@pytest.mark.integration
@requires_ffmpeg
def test_defaults_come_from_the_base_recipe(svc, media, tmp_path):
    transcribe_file(svc, media["wav48"], tmp_path / "work")
    settings = svc.transcriber.calls[0][1]
    assert settings["model"] == "small" and settings["language"] == "es"
    assert (tmp_path / "rec48_words.json").is_file() and not (tmp_path / "rec48.srt").exists()


@pytest.mark.integration
@requires_ffmpeg
@pytest.mark.parametrize("make, message", [
    (lambda tmp, media: tmp / "missing.ogg", "does not exist: check the path"),
    (lambda tmp, media: media["mute"], "has no audio track"),
    (lambda tmp, media: _text_file(tmp / "notes.wav"), "could not be read as audio or video"),
])
def test_user_errors_say_what_to_fix(svc, media, tmp_path, make, message):
    with pytest.raises(UserError, match=message):
        transcribe_file(svc, make(tmp_path, media), tmp_path / "work")
    assert svc.transcriber.calls == []


@pytest.mark.integration
@requires_ffmpeg
def test_no_words_is_a_user_error_and_writes_nothing(svc, media, tmp_path):
    svc.transcriber = FakeTranscriber(words=[])
    with pytest.raises(UserError, match="No words were transcribed"):
        transcribe_file(svc, media["ogg"], tmp_path / "work", srt=True)
    assert not (tmp_path / "note_words.json").exists() and not (tmp_path / "note.srt").exists()


def _text_file(path: Path) -> Path:
    path.write_text("not audio", encoding="utf-8")
    return path


# ── for real, when the small model is already downloaded ─────────────────────

@pytest.mark.integration
@requires_ffmpeg
def test_a_voice_note_is_transcribed_for_real(tmp_path, monkeypatch, capsys):
    snapshots = REAL_HUB / "models--Systran--faster-whisper-small" / "snapshots"
    if not (snapshots.is_dir() and any((s / "model.bin").exists() for s in snapshots.iterdir())):
        pytest.skip("the faster-whisper small model is not downloaded")
    pytest.importorskip("faster_whisper")
    if shutil.which("say") is None:
        pytest.skip("no speech synthesizer (macOS say) to make a recording")
    monkeypatch.setenv("HF_HUB_CACHE", str(REAL_HUB))         # SVE_OFFLINE stays on: nothing is downloaded
    speech = tmp_path / "speech.aiff"
    subprocess.run(["say", "-o", str(speech), "Hello, this is a short voice note. Does it work? Yes, it works."],
                   check=True)
    note = tmp_path / "voice_note.ogg"
    ffmpeg("-i", str(speech), "-ar", "48000", "-c:a", "libopus", str(note))
    cli.main(["transcribe", str(note), "--model", "small", "--language", "en", "--srt"])
    words = json.loads((tmp_path / "voice_note_words.json").read_text(encoding="utf-8"))
    assert len(words) >= 5 and all(set(w) == {"word", "start", "end", "prob"} for w in words)
    assert all(a["start"] <= b["start"] for a, b in zip(words, words[1:]))
    assert "work" in " ".join(w["word"].lower() for w in words)
    assert_valid_srt((tmp_path / "voice_note.srt").read_text(encoding="utf-8"))
    # the vocabulary, the wider voice filter and the replacements reach the real worker
    cli.main(["transcribe", str(note), "--model", "small", "--language", "en", "--context", "A voice note.",
              "--vad-pad-ms", "900", "--replace", "voice note=AcmeFlow", "--out", str(tmp_path / "again.json")])
    again = [w["word"].strip(".,") for w in json.loads((tmp_path / "again.json").read_text(encoding="utf-8"))]
    assert "AcmeFlow" in again and "voice" not in again
