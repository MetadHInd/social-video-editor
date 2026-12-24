"""`sve audio`: the whole audio of a finished video from a voice recording (application/audio_track.py).

The pure parts (sections, effects, accents, sentences from a transcription or a script, the presence chain)
are tested on their own; the use case runs end to end on synthetic media (a silent test pattern and a
"voice" of tone bursts with pauses) with a fake transcriber, and its EFFECT is measured: the loudness and
true peak of the result, the video stream copied as it is, the music under the voice in the stems, the
music silent in a `silence` section, and the summary written next to the output."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.ffmpeg import voice
from social_video_editor.adapters.ffmpeg.loudness import ebur128
from social_video_editor.adapters.files import legacy_es
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.application.audio_track import build_audio, music_mode
from social_video_editor.domain import audio_track as at
from social_video_editor.domain import compose as dc
from social_video_editor.domain import script_align
from social_video_editor.domain.models import UserError
from social_video_editor.domain.script import split_sentences

# ── pure parts ───────────────────────────────────────────────────────────────


def test_sections_from_json_cover_the_video_and_gaps_are_silent():
    secs = at.parse_sections([{"kind": "chorus", "start": 6, "end": 12}, {"kind": "Intro", "start": 1, "end": 6},
                              {"kind": "outro", "start": 14, "end": 40}], 20.0)
    assert [(s["kind"], s["start"], s["end"]) for s in secs] == [
        ("silence", 0.0, 1.0), ("intro", 1.0, 6.0), ("chorus", 6.0, 12.0), ("silence", 12.0, 14.0),
        ("outro", 14.0, 20.0)]
    # a section after the end of the video is dropped; the music can stop before the end
    secs = at.parse_sections([{"kind": "intro", "start": 0, "end": 8}, {"kind": "outro", "start": 25, "end": 30}], 20)
    assert [(s["kind"], s["end"]) for s in secs] == [("intro", 8.0), ("silence", 20.0)]
    # the composer takes them as they are: the silence stays silent
    _, preset = dc.resolve_preset("upbeat")
    score = dc.compose(preset, 1, at.parse_sections([{"kind": "intro", "start": 0, "end": 5},
                                                     {"kind": "silence", "start": 5, "end": 8},
                                                     {"kind": "chorus", "start": 8, "end": 12}], 12), 12.0)
    assert not [e for e in score["events"] if 5.0 <= e["t"] < 7.95]   # (a hit may lead by a few ms)


@pytest.mark.parametrize("data, message", [
    ({"kind": "intro"}, "must be a list"),
    ([], "must be a list"),
    (["intro"], "not an object"),
    ([{"kind": "drop", "start": 0, "end": 4}], "intro, verse, chorus, break, suspense, outro, silence"),
    ([{"kind": "intro", "start": "0", "end": 4}], "numbers"),
    ([{"kind": "intro", "start": 5, "end": 4}], "end after it starts"),
    ([{"kind": "intro", "start": 0, "end": 6}, {"kind": "chorus", "start": 5, "end": 9}], "overlap"),
    ([{"kind": "intro", "start": 30, "end": 40}], "after the end of the video"),
])
def test_bad_sections_say_what_to_fix(data, message):
    with pytest.raises(UserError, match=message):
        at.parse_sections(data, 20.0)


def test_effects_json_is_checked():
    assert at.parse_effects([["whoosh", 1.2, -11], ["Pop", 4]], 10.0, default_gain_db=-12) == [
        ("whoosh", 1.2, -11.0), ("pop", 4.0, -12.0)]
    for data, message in (({"whoosh": 1}, "must be a list"), ([["boom", 1.0]], "whoosh, pop, flash, keystroke"),
                          ([["pop", 12.0]], "inside the video"), ([["pop", "x"]], "inside the video"),
                          ([["pop", -1]], "inside the video"), ([["pop"]], "name, second"),
                          ([["pop", 1.0, "loud"]], "number of dB")):
        with pytest.raises(UserError, match=message):
            at.parse_effects(data, 10.0)


def test_accents():
    assert at.parse_accents("7.2, 3,", 20) == [3.0, 7.2] and at.parse_accents(None, 20) == []
    with pytest.raises(UserError, match="not a second"):
        at.parse_accents("7.2,a", 20)
    with pytest.raises(UserError, match="outside the video"):
        at.parse_accents("25", 20)


def _words(text: str, start: float, step: float = 0.4) -> list[dict]:
    return [{"word": w, "start": round(start + i * step, 3), "end": round(start + i * step + 0.3, 3), "prob": 0.9}
            for i, w in enumerate(text.split())]


def test_sentences_from_the_transcription():
    words = _words("Your cargo is ready.", 0.5) + _words("But nobody comes", 3.0) + _words("Now it does!", 6.0)
    sents = at.transcript_sentences(words)
    assert [(s["n"], s["start"], s["text"]) for s in sents] == [
        (0, 0.5, "Your cargo is ready."), (1, 3.0, "But nobody comes"), (2, 6.0, "Now it does!")]   # a long pause
    assert at.shifted(sents, 10.0, 15.0) == [{**sents[0], "start": 10.5, "end": 12.0},
                                             {**sents[1], "start": 13.0, "end": 14.1}]


def test_sections_from_a_script_follow_its_arc_headings():
    script = ("# Scene\nYour cargo is ready to go.\n# Conflict\nBut the truck never comes.\n"
              "[bars data=\"A:1\"]\n# Question\nWhat if it came in two minutes?\nIt can, every day.\n"
              "# Solution\nBook it now and relax.\n")
    written = at.script_sentences(script, split_sentences)
    assert written[1] == "But the truck never comes." and len(written) == 5
    words = (_words("um your cargo is ready to go", 0.2) + _words("but the truck never comes", 4.0)
             + _words("what if it came in two minutes", 7.0) + _words("it can every day", 10.5)
             + _words("book it now and relax", 14.0))
    found = at.aligned_sentences(written, script_align.align(written, script_align.transcript([{"words": words}])))
    assert [s["n"] for s in found] == [0, 1, 2, 3, 4]
    assert found[1]["start"] == pytest.approx(4.0) and found[2]["start"] == pytest.approx(7.0)
    marks = dc.arc_marks(script, split_sentences)
    secs = dc.arc_sections(20.0, at.shifted(found, 0.0, 20.0), [], marks, [])
    kinds = [(s["kind"], s["start"]) for s in secs]
    assert kinds == [("intro", 0.0), ("silence", 4.0), ("chorus", 7.0), ("outro", 14.0)]


def test_presence_chain():
    chain = voice.presence_chain()
    parts = chain.split(",")
    assert parts[0] == voice.PRESENCE_LEVELER and parts[0].startswith("dynaudnorm")    # leveled BEFORE compressing
    assert parts[1:4] == ["equalizer=f=220:t=q:w=1:g=-3", "equalizer=f=3000:t=q:w=1.1:g=4",
                          "equalizer=f=5500:t=q:w=1:g=2"]
    assert "acompressor=threshold=-24dB:ratio=4:attack=5:release=110:makeup=1.995" in chain     # +6 dB
    assert chain.endswith("alimiter=limit=0.8913:attack=5:release=50:level=0")
    assert voice.clean_chain(None, presence=True).endswith(chain)
    assert "acompressor" not in voice.clean_chain(None)
    assert legacy_es.config({"audio": {"voz_presencia": True}}) == {"audio": {"voice_presence": True}}


def _crest_db(path: Path) -> float:
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(np.float64)[48000:]           # past the leveler's start
    return float(20 * np.log10(np.abs(x).max() / (np.sqrt(np.mean(x ** 2)) + 1e-12)))


@requires_ffmpeg
def test_a_quiet_voice_note_is_compressed_too(tmp_path):
    # a "voice" at about −30 dBFS whose level jumps 12 dB every half second: without the leveler it never
    # reaches the compressor's −24 dB threshold (the jumps stay 12 dB); leveled first, it is compressed
    src, out, unleveled = tmp_path / "quiet.wav", tmp_path / "p.wav", tmp_path / "u.wav"
    _ff("-f", "lavfi", "-i", "sine=frequency=300:duration=6:sample_rate=48000",
        "-af", "volume='0.03*if(lt(mod(t,1),0.5),1,0.25)':eval=frame", src)
    _ff("-i", src, "-af", voice.presence_chain(), out)
    _ff("-i", src, "-af", voice.presence_chain().split(",", 1)[1], unleveled)
    before, after = ebur128(src), ebur128(out)
    assert after["integrated"] > before["integrated"] + 10 and after["true_peak"] <= -0.5
    jump = lambda f: _rms_db(f, 2.1, 2.4) - _rms_db(f, 2.6, 2.9)            # loud half − quiet half
    assert jump(src) == pytest.approx(12, abs=0.5) and jump(unleveled) == pytest.approx(12, abs=0.5)
    assert jump(out) < jump(src) - 1.0


def test_music_mode():
    assert music_mode(None) == ("none", None) and music_mode("None") == ("none", None)
    assert music_mode("compose") == ("compose", None)
    assert music_mode("song.mp3") == ("file", Path("song.mp3"))
    for name in ("no", "off", "sin", "ninguna"):                     # only the English literals are special
        assert music_mode(name) == ("file", Path(name))


def test_cli_spanish_flags(monkeypatch):
    a = cli.parser().parse_args(["audio", "v.mp4", "--voz", "x.opus", "--desfase", "1.5", "--musica", "compose",
                                 "--estilo", "calm", "--semilla", "3", "--secciones", "s.json", "--acentos", "2,4",
                                 "--efectos", "e.json", "--voz-presencia", "--volumen", "-13", "--salida", "o.mp4",
                                 "--musica-bajo-voz", "14", "--musica-bajo-pausa", "6", "--musica-intro", "3",
                                 "--receta", "explainer"])
    assert (a.voice, a.offset, a.music, a.preset, a.seed, a.sections, a.accents, a.sfx, a.voice_presence,
            a.loudness, a.out) == ("x.opus", 1.5, "compose", "calm", 3, "s.json", "2,4", "e.json", True, -13.0,
                                   "o.mp4")
    assert (a.music_under_voice_db, a.music_under_pause_db, a.music_intro_db, a.recipe) == (14, 6, 3, "explainer")
    assert a.f is cli.cmd_audio
    # the Spanish values of --musica are translated here; the use case only knows none / compose
    seen = {}
    monkeypatch.setattr("social_video_editor.application.audio_track.build_audio",
                        lambda svc, v, vo, o: seen.update(o) or {"lines": []})
    for value, expected in (("componer", "compose"), ("ninguna", "none"), ("no", "no")):
        cli.cmd_audio(None, cli.parser().parse_args(["audio", "v.mp4", "--voz", "x", "--musica", value]))
        assert seen["music"] == expected


# ── end to end on synthetic media ───────────────────────────────────────────

SPEECH = [(1.0, 4.0), (6.0, 9.0), (11.0, 15.0)]        # voice seconds where the "voice" speaks
OFFSET = 1.0                                           # the voice starts at second 1 of the video
TOTAL = 20.0


class FakeTranscriber:
    """Words inside every burst (the real model is not needed for the logic): one "la" every 0.5 s, or the
    given texts, one sentence per burst. Like the Whisper worker, it leaves a file in its work folder."""

    def __init__(self, texts: list[str] | None = None):
        self.calls, self.texts = [], texts

    def transcribe(self, wav, settings, workdir):
        self.calls.append(wav)
        (Path(workdir) / "_worker_output.json").write_text("[]", encoding="utf-8")
        words = []
        for k, (a, b) in enumerate(SPEECH):
            said = self.texts[k].split() if self.texts else None
            n = len(said) if said else int((b - a - 0.4) / 0.5) + 1
            step = (b - a) / n
            for i in range(n):
                t = a + i * step
                words.append({"word": said[i] if said else "la", "start": round(t, 2),
                              "end": round(t + min(0.4, step * 0.8), 2), "prob": 0.9})
            if not said:
                words[-1]["word"] = "la."
        return words


def _ff(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, args)], check=True)


@pytest.fixture
def media(tmp_path):
    video = tmp_path / "clip.mp4"
    _ff("-f", "lavfi", "-i", f"testsrc=s=180x320:r=30:d={TOTAL}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
        video)
    voice_wav = tmp_path / "voice.wav"
    bursts = ";".join(f"[{i + 1}]volume=0.3,tremolo=f=4:d=0.6,adelay={int(a * 1000)}|{int(a * 1000)}[b{i}]"
                      for i, (a, _) in enumerate(SPEECH))
    inputs = [x for a, b in SPEECH for x in ("-f", "lavfi", "-i", f"sine=frequency=220:duration={b - a}:sample_rate=48000")]
    _ff("-f", "lavfi", "-i", "anoisesrc=d=16:c=pink:r=48000:a=0.004", *inputs, "-filter_complex",
        bursts + ";[0]" + "".join(f"[b{i}]" for i in range(len(SPEECH))) + f"amix=inputs={len(SPEECH) + 1}:normalize=0",
        "-ac", "1", voice_wav)
    return video, voice_wav


@pytest.fixture
def svc():
    from social_video_editor.container import build_services

    s = build_services()
    s.transcriber = FakeTranscriber()
    return s


def _video_md5(path: Path) -> str:
    return subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-map", "0:v", "-c", "copy", "-f", "md5", "-"],
                          capture_output=True, text=True, check=True).stdout.strip()


def _momentary(path: Path) -> dict[float, float]:
    m = ebur128(path, series=True)
    return dict(zip((round(t, 1) for t in m["t"]), m["momentary"]))


def _rms_db(path: Path, a: float, b: float) -> float:
    raw = subprocess.run([FFMPEG, "-v", "error", "-ss", str(a), "-t", str(b - a), "-i", str(path), "-ac", "1",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    return float(20 * np.log10(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12))


def _speech_gaps(voice_stem: Path, music_stem: Path) -> list[float]:
    """voice − music momentary loudness (LU) inside every burst, on the video's timeline."""
    vm, mm = _momentary(voice_stem), _momentary(music_stem)
    return [vm[t] - mm[t] for a, b in SPEECH for t in np.round(np.arange(a + OFFSET + 0.6, b + OFFSET - 0.2, 0.1), 1)
            if t in vm and t in mm and mm[t] > -70]


@requires_ffmpeg
def test_composed_music_under_the_voice_mastered_with_the_video_copied(media, svc, tmp_path):
    video, voice_wav = media
    sections = tmp_path / "sections.json"
    sections.write_text(json.dumps([{"kind": "intro", "start": 0, "end": 5}, {"kind": "silence", "start": 5, "end": 7},
                                    {"kind": "chorus", "start": 7, "end": 14}, {"kind": "outro", "start": 14, "end": 20}]),
                        encoding="utf-8")
    effects = tmp_path / "effects.json"
    effects.write_text(json.dumps([["whoosh", 0.5, -11], ["pop", 6.0]]), encoding="utf-8")
    r = build_audio(svc, video, voice_wav, {"offset": OFFSET, "music": "compose", "preset": "upbeat", "seed": 5,
                                            "sections": str(sections), "sfx": str(effects), "voice_presence": True,
                                            "workdir": tmp_path / "work"})
    out = tmp_path / "clip_audio.mp4"
    assert r["out"] == out and out.is_file() and svc.transcriber.calls
    # mastered to -14 LUFS, true peak under -1 dBTP; the picture is the input's stream, untouched
    m = ebur128(out)
    assert m["integrated"] == pytest.approx(-14.0, abs=0.5) and m["true_peak"] <= -1.0
    assert _video_md5(out) == _video_md5(video)
    # the summary, next to the output, is shaped like a render's (what `sve check` reads)
    s = json.loads((tmp_path / "clip_audio.summary.json").read_text(encoding="utf-8"))
    assert s["video"] == "clip_audio.mp4" and s["duration_sec"] == pytest.approx(TOTAL, abs=0.1)
    assert s["resolution"] == "180x320" and s["audio"]["converged"] and s["voice_presence"]
    assert s["audio"]["master_gain_db"] == pytest.approx(s["audio"]["after_lufs"] - s["audio"]["before_lufs"], abs=0.02)
    assert s["music"] == {"file": "clip_audio_music.flac", "start_sec": 0.0}
    mc = s["music_composed"]
    assert mc["seed"] == 5 and mc["beats"] and mc["downbeats"] and mc["gates"] and mc["bpm"] > 0
    assert [k for k, _, _ in mc["sections"]] == ["intro", "silence", "chorus", "outro"]
    assert s["music_levels"]["under_voice_db"] == 10 and s["sound_effects"] == 2
    assert s["stems"] == {"original": "clip_audio_stems/original.wav", "music": "clip_audio_stems/music.wav",
                          "sfx": "clip_audio_stems/sfx.wav"}
    stems = {k: tmp_path / v for k, v in s["stems"].items()}
    assert all(p.is_file() for p in stems.values())
    assert sorted(f.name for f in (tmp_path / "clip_audio_stems").iterdir()) == ["music.wav", "original.wav", "sfx.wav"]
    assert (tmp_path / "clip_audio_music.flac").is_file()
    origin = json.loads((tmp_path / "clip_audio_music.origin.json").read_text(encoding="utf-8"))
    assert origin["seed"] == 5 and origin["context"] == {"sections": "file"}
    assert list((tmp_path / "work").iterdir()) == []      # temporary files and work folders (Whisper's too) removed
    # the music sits at least 8 dB under the voice where it speaks (momentary loudness of the stems)
    gaps = _speech_gaps(stems["original"], stems["music"])
    assert len(gaps) > 30 and float(np.median(gaps)) >= 8.0
    # the silence section leaves the music silent there
    assert _rms_db(stems["music"], 5.15, 6.9) < -70
    assert _rms_db(stems["music"], 8.0, 10.0) > -50


@requires_ffmpeg
def test_voice_only_from_the_command_line(media, svc, tmp_path, monkeypatch, capsys):
    video, voice_wav = media
    effects = tmp_path / "fx.json"
    effects.write_text(json.dumps([["flash", 2.0, -10]]), encoding="utf-8")
    monkeypatch.setattr(cli, "build_services", lambda: svc)
    out = tmp_path / "out" / "final.mp4"
    out.parent.mkdir()
    cli.main(["audio", str(video), "--voz", str(voice_wav), "--efectos", str(effects), "--salida", str(out),
              "--musica", "ninguna"])
    assert "LUFS" in capsys.readouterr().out
    m = ebur128(out)
    assert m["integrated"] == pytest.approx(-14.0, abs=0.5) and m["true_peak"] <= -1.0
    s = json.loads(out.with_suffix(".summary.json").read_text(encoding="utf-8"))
    assert s["music"] is None and s["music_levels"] is None and "music_composed" not in s
    assert s["stems"] == {"original": "final_stems/original.wav", "sfx": "final_stems/sfx.wav"}
    assert not s["voice_presence"]
    assert _video_md5(out) == _video_md5(video)


@requires_ffmpeg
def test_a_short_music_file_is_looped_with_the_levels_and_recipe_asked_for(media, svc, tmp_path):
    video, voice_wav = media
    song = tmp_path / "song.wav"                       # 3 s of a chord: far shorter than the 20 s video
    _ff("-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000", "-f", "lavfi", "-i",
        "sine=frequency=660:duration=3:sample_rate=48000", "-filter_complex", "[0][1]amix=inputs=2", "-ac", "2", song)
    build_audio(svc, video, voice_wav, {"offset": OFFSET, "music": str(song), "under_voice_db": 14,
                                        "under_pause_db": 6, "intro_db": 3, "recipe": "explainer",
                                        "workdir": tmp_path / "work"})
    s = json.loads((tmp_path / "clip_audio.summary.json").read_text(encoding="utf-8"))
    assert s["music"] == {"file": "song.wav", "start_sec": 0.0} and "music_composed" not in s
    assert s["recipe"] == "explainer"
    lv = s["music_levels"]
    assert (lv["under_voice_db"], lv["under_pause_db"], lv["intro_db"]) == (14, 6, 3)
    music = tmp_path / s["stems"]["music"]
    for a in (4.0, 10.0, 17.0):                         # still playing long after its 3 s: looped
        assert _rms_db(music, a, a + 0.8) > -60
    assert float(np.median(_speech_gaps(tmp_path / s["stems"]["original"], music))) >= 12.0
    assert not (tmp_path / "clip_audio_music.flac").exists()


@requires_ffmpeg
def test_a_script_shapes_the_composed_music(media, tmp_path):
    from social_video_editor.container import build_services

    video, voice_wav = media
    svc = build_services()
    svc.transcriber = FakeTranscriber(["your cargo is ready to go.", "but the truck never comes.",
                                       "what if it came in two minutes?"])
    script = tmp_path / "script.md"
    script.write_text("# Scene\nYour cargo is ready to go.\n# Conflict\nBut the truck never comes.\n"
                      "# Question\nWhat if it came in two minutes?\n", encoding="utf-8")
    build_audio(svc, video, voice_wav, {"offset": OFFSET, "music": "compose", "seed": 1, "script": str(script),
                                        "workdir": tmp_path / "work"})
    s = json.loads((tmp_path / "clip_audio.summary.json").read_text(encoding="utf-8"))
    secs = s["music_composed"]["sections"]
    assert [k for k, _, _ in secs] == ["intro", "silence", "chorus"]
    assert secs[1][1] == pytest.approx(SPEECH[1][0] + OFFSET, abs=0.01)     # cut dead on the conflict's first word
    assert secs[2][1] == pytest.approx(SPEECH[2][0] + OFFSET, abs=0.01)     # the chorus on the question
    origin = json.loads((tmp_path / "clip_audio_music.origin.json").read_text(encoding="utf-8"))
    assert origin["context"] == {"sections": "script", "sentences": 3, "marks": 3}


@requires_ffmpeg
def test_the_videos_own_sound_is_replaced(media, svc, tmp_path):
    _, voice_wav = media
    video = tmp_path / "with_sound.mp4"                # a loud 1 kHz tone all along
    _ff("-f", "lavfi", "-i", f"testsrc=s=180x320:r=30:d={TOTAL}", "-f", "lavfi", "-i",
        f"sine=frequency=1000:duration={TOTAL}:sample_rate=48000", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", video)
    out = tmp_path / "replaced.mp4"
    build_audio(svc, video, voice_wav, {"offset": OFFSET, "out": str(out), "workdir": tmp_path / "work"})
    streams = subprocess.run([FFMPEG, "-i", str(out)], capture_output=True, text=True).stderr
    assert streams.count("Audio:") == 1
    assert _rms_db(out, 0.1, 0.9) < -50                 # before the voice starts: no tone left
    assert _rms_db(out, 16.5, 19.5) < -50               # after it ends too
    assert _video_md5(out) == _video_md5(video)


@requires_ffmpeg
def test_mistakes_are_explained(media, svc, tmp_path):
    video, voice_wav = media
    work = {"workdir": tmp_path / "work"}
    audio_only = tmp_path / "sound.wav"
    _ff("-f", "lavfi", "-i", "sine=duration=1", audio_only)
    bad = tmp_path / "bad.json"
    bad.write_text("[{kind: intro", encoding="utf-8")
    cases = [
        ((audio_only, voice_wav, work), "has no video track"),
        ((video, tmp_path / "missing.wav", work), "--voice: .*does not exist"),
        ((video, video, work), "--voice: clip.mp4 has no audio track"),
        ((video, voice_wav, {**work, "music": "compose", "sections": str(bad)}), "--sections: bad.json is not valid JSON"),
        ((video, voice_wav, {**work, "sfx": str(bad)}), "--sfx: bad.json is not valid JSON"),
        ((video, voice_wav, {**work, "music": "compose", "preset": "polka"}), "Unknown music preset 'polka'"),
        ((video, voice_wav, {**work, "sections": str(bad)}), "only goes with --music compose"),
        ((video, voice_wav, {**work, "music": str(tmp_path / "nope.mp3")}), "--music: .*does not exist"),
        ((video, voice_wav, {**work, "music": "no"}), "--music: no does not exist"),
        ((video, voice_wav, {**work, "offset": 25}), "inside the video"),
        ((video, voice_wav, {**work, "music": "compose", "bpm": 0}), "--bpm 0 is out of range"),
        ((video, voice_wav, {**work, "music": "compose", "bpm": 300}), "--bpm 300 is out of range"),
        ((video, voice_wav, {**work, "loudness": -2}), "--loudness -2 is out of range"),
        ((video, voice_wav, {**work, "loudness": -45}), "--loudness -45 is out of range"),
        ((video, voice_wav, {**work, "under_voice_db": 14}), "--music-under-voice-db only goes with --music"),
        ((video, voice_wav, {**work, "music": "compose", "intro_db": -3}), "--music-intro-db -3 is out of range"),
        ((video, voice_wav, {**work, "recipe": "no_such_recipe"}), "no_such_recipe"),
    ]
    for (v, vo, opts), message in cases:
        with pytest.raises(UserError, match=message):
            build_audio(svc, v, vo, opts)
    assert not svc.transcriber.calls                                  # nothing was done before the checks
