"""`sve check --video`: the checks of a render on any video file, and the length limits of the platforms.
The media is synthetic (FFmpeg test patterns, tones), and what is asserted is what check.json says."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import requires_ffmpeg
from software_encoder import software_encoder  # noqa: F401 (autouse: software x264)
from social_video_editor import cli
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.application.check import check_file
from social_video_editor.domain import check as ck
from social_video_editor.domain.models import UserError

ALL_SKIPPED = {"stems", "typing", "safe_zone", "beats", "footage", "platform"}


# ── pure: lengths ────────────────────────────────────────────────────────────

def test_over_the_maximum_is_a_warning_unless_strict():
    assert ck.length_findings(63, 30, 60, False, 0.25) == ([], ["duration 63.0 s over the maximum 60 s"])
    assert ck.length_findings(63, 30, 60, True, 0.25) == (["duration 63.0 s over the maximum 60 s"], [])
    assert ck.length_findings(50, 30, 60, True, 0.25)[1] == ["duration 50.0 s vs target 30 s (± 25%)"]
    assert ck.length_findings(500, None, None, True, 0.25) == ([], [])


@pytest.mark.parametrize("platform, total, errors, warnings", [
    ("tiktok", 63, 0, 0), ("tiktok", 601, 0, 1), ("tiktok", 3601, 1, 0),
    ("reels", 180, 0, 0), ("reels", 181, 0, 1), ("reels", 1201, 1, 0),
    ("shorts", 180.05, 0, 0), ("shorts", 181, 1, 0),
    ("youtube", 181, 0, 0), ("youtube", 901, 0, 1), ("youtube", 43201, 1, 0),
])
def test_platform_limits(platform, total, errors, warnings):
    f = ck.platform_findings(total, platform, 1080, 1920)
    assert (len(f["errors"]), len(f["warnings"])) == (errors, warnings)


def test_the_platform_follows_the_picture():
    wide = ck.platform_findings(1000, None, 1920, 1080)              # landscape: YouTube, its advice only a note
    assert wide["platform"] == "youtube" and wide["assumed"] and not wide["warnings"] and len(wide["notes"]) == 1
    assert ck.platform_findings(50000, None, 1920, 1080)["errors"]
    for size in ((1080, 1920), (1080, 1080)):
        assert ck.platform_findings(50000, None, *size)["platform"] is None
        assert "as a Short" in ck.platform_findings(60, "youtube", *size)["notes"][0]
        assert not ck.platform_findings(60, "shorts", *size)["warnings"]
    assert "not as a Short" in ck.platform_findings(60, "shorts", 1920, 1080)["warnings"][0]
    assert all(v["source"].startswith("https://") and v["checked"] for v in ck.PLATFORM_LIMITS.values())
    with pytest.raises(UserError, match="tiktok, reels, shorts, youtube"):
        ck.platform_name("vine")


def test_settings_in_spanish(recipes):
    cfg = recipes.load("base", {"salida": {"plataforma": "reels"}, "duracion": {"estricta": True}})
    assert cfg["output"]["platform"] == "reels" and cfg["duration"]["strict"] is True
    base = recipes.load("base")
    assert base["output"]["platform"] is None and base["duration"]["strict"] is False


# ── pure: the files given ────────────────────────────────────────────────────

def test_boxes_and_scores_are_read_or_explained():
    box = {"text": "a", "x": 1, "y": 2, "w": 3, "h": 4}
    assert ck.parse_boxes({"text_boxes": [box]}, 9.0)[0]["end"] == 9.0
    for bad, why in (([], "no text boxes"), ({"boxes": 1}, "no text boxes"), (["a"], "not an object"),
                     ([{**box, "w": "wide"}], "a number in w"), ([{**box, "h": 0}], "over 0"),
                     ([{**box, "start": 3, "end": 1}], "end after its start")):
        with pytest.raises(UserError, match=why):
            ck.parse_boxes(bad, 9.0)
    # a proof of origin (sections as objects), a summary and bare beats give the same grid
    proof = ck.parse_score({"bpm": 120, "sections": [{"kind": "intro", "start": 0, "end": 2}]})
    summary = ck.parse_score({"music_composed": {"bpm": 120, "sections": [["intro", 0, 2]]}})
    bare = ck.parse_score({"beats": [1.5, 0, 0.5, 1.0]})
    assert ck.composed_beats(proof) == ck.composed_beats(summary) == ck.composed_beats(bare) == [0.0, 0.5, 1.0, 1.5]
    for bad, why in (([1, 2], "not a score"), ({}, "no beats"), ({"beats": ["x"]}, "list of seconds"),
                     ({"bpm": 120, "sections": [["intro", 0]]}, "kind, start and end")):
        with pytest.raises(UserError, match=why):
            ck.parse_score(bad)


# ── on synthetic media ───────────────────────────────────────────────────────

def _ff(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, args)], check=True)


def _video(path, size="270x480", audio="sine=frequency=440:sample_rate=48000,volume=-9dB",
           parts=(("testsrc2", 2), ("smptebars", 2), ("testsrc2", 2))):
    """Pictures one after the other (cuts at 2 and 4 s) with a tone (None = no audio track)."""
    total = sum(d for _, d in parts)
    inputs = [x for src, d in parts
              for x in ("-f", "lavfi", "-i", f"{src}{':' if '=' in src else '='}size={size}:rate=15:duration={d}")]
    chain = "".join(f"[{i}:v]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0,format=yuv420p[v]"
    sound = ["-f", "lavfi", "-i", f"{audio},atrim=duration={total}"] if audio else []
    _ff(*inputs, *sound, "-filter_complex", chain, "-map", "[v]",
        *(["-map", f"{len(parts)}:a", "-c:a", "aac"] if audio else []),
        "-c:v", "libx264", "-preset", "ultrafast", "-t", total, path)
    return path


def _report(folder):
    return json.loads((folder / "check.json").read_text(encoding="utf-8"))


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def svc():
    from social_video_editor.container import build_services

    return build_services()


@requires_ffmpeg
def test_a_bare_file_is_measured_and_the_rest_is_said_to_be_skipped(tmp_path, capsys):
    video = _video(tmp_path / "ad.mp4", audio="sine=frequency=3000:sample_rate=48000,volume=0dB",
                   parts=(("testsrc2", 2), ("color=black", 1), ("smptebars", 3)))
    before = hashlib.sha256(video.read_bytes()).hexdigest(), video.stat().st_mtime_ns
    cli.main(["check", "--video", str(video)])
    out = capsys.readouterr().out
    r = _report(tmp_path / "ad_check")                              # the default place: next to the video
    m = r["metrics"]
    assert (hashlib.sha256(video.read_bytes()).hexdigest(), video.stat().st_mtime_ns) == before
    assert {p.name for p in tmp_path.iterdir() if p.name != "workspace"} == {"ad.mp4", "ad_check"}
    assert r["version"] == "ad.mp4" and "Check ad.mp4: PROBLEMS" in out
    assert any(e.startswith("integrated loudness") for e in r["errors"]) and m["audio"]["integrated_lufs"] < -15
    assert m["audio"]["harsh_ratio"] > 0.9 and any("harsh mix" in w for w in r["warnings"])
    (black,), (frozen,) = m["video"]["black"], [f for f in m["video"]["freeze"] if f[0] > 2.5]
    assert black == pytest.approx([2.0, 3.0], abs=0.15) and frozen == pytest.approx([3.0, 6.0], abs=0.2)
    assert any("black frames" in e for e in r["errors"]) and any("frozen picture" in w for w in r["warnings"])
    assert r["listen"] and all((tmp_path / "ad_check" / p).stat().st_size > 1000 for p in r["listen"])
    # what could not run is listed and printed, not passed
    assert set(m["skipped"]) == ALL_SKIPPED
    assert all(why in out for why in m["skipped"].values())
    assert "text_boxes" not in m and "stems" not in m and "beats" not in m


@requires_ffmpeg
@pytest.mark.parametrize("size, zone, box, where", [
    ("270x480", "portrait", {"x": 120, "y": 250, "w": 140, "h": 30}, "under the buttons"),
    ("270x270", "square", {"x": 20, "y": 215, "w": 100, "h": 30}, "bottom"),
    ("480x270", "landscape", {"x": 4, "y": 100, "w": 100, "h": 30}, "left edge"),
])
def test_text_boxes_against_the_zone_of_the_picture(svc, tmp_path, size, zone, box, where):
    video = _video(tmp_path / "v.mp4", size=size, parts=(("testsrc2", 2),))
    W, H = (int(x) for x in size.split("x"))
    boxes = _write(tmp_path / "b.json", [{"text": "bad", "start": 0, "end": 1, **box},
                                         {"text": "fine", "x": W * .2, "y": H * .3, "w": W * .5, "h": H * .1}])
    r, _ = check_file(svc, video, texts=boxes, out=tmp_path / "o")
    t = r["metrics"]["text_boxes"]
    assert (t["zone"], t["count"], t["outside_safe_zone"]) == (zone, 2, 1)
    assert t["issues"][0]["text"] == "bad" and where in t["issues"][0]["issues"][0]
    assert "safe_zone" not in r["metrics"]["skipped"]
    assert r["metrics"]["duration"]["platform"] == ("youtube" if zone == "landscape" else None)
    assert ("platform" in r["metrics"]["skipped"]) == (zone != "landscape")


@requires_ffmpeg
def test_cuts_against_the_beats_of_a_score(svc, tmp_path):
    video = _video(tmp_path / "v.mp4")                              # cuts at 2 and 4 s, found in the picture
    on = _write(tmp_path / "on.json", {"bpm": 60, "beats": [0, 1, 2, 3, 4, 5]})
    r, notes = check_file(svc, video, score=on, out=tmp_path / "on")
    b = r["metrics"]["beats"]
    assert b["cuts"] == 2 and b["judged"] and b["median_ms"] <= 50 and "2 cuts found by scene detection" in notes
    assert not any("off the beat" in w for w in r["warnings"])
    off = _write(tmp_path / "off.json", {"beats": [0.25, 1.25, 2.25, 3.25, 4.25, 5.25]})
    r, _ = check_file(svc, video, score=off, out=tmp_path / "off")
    assert r["metrics"]["beats"]["median_ms"] == pytest.approx(250, abs=40)
    assert any("cuts off the beat" in w for w in r["warnings"])


@requires_ffmpeg
def test_63_seconds_for_tiktok_has_no_errors(tmp_path):
    video = _video(tmp_path / "long.mp4", size="90x160", parts=(("testsrc2", 63),),
                   audio="sine=frequency=440:sample_rate=48000,volume=7.8dB")
    out = tmp_path / "o"
    cli.main(["verificar", "--video", str(video), "--plataforma", "tiktok", "--salida", str(out)])
    r = _report(out)
    assert r["ok"] and r["errors"] == [], r["errors"]
    assert [w for w in r["warnings"] if "duration" in w] == ["duration 63.0 s over the maximum 60 s"]
    assert r["metrics"]["duration"]["max_sec"] == 3600 and "platform" not in r["metrics"]["skipped"]
    assert not (tmp_path / "long_check").exists()                    # --out wins


@requires_ffmpeg
def test_the_output_of_sve_audio(svc, tmp_path):
    from social_video_editor.application.audio_track import build_audio

    class Silent:                                                    # no Whisper in the tests
        def transcribe(self, *a, **k):
            return []

    video = _video(tmp_path / "in.mp4", audio=None, parts=(("testsrc2", 4), ("smptebars", 4)))
    voice, music = tmp_path / "voice.wav", tmp_path / "music.wav"
    _ff("-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=8", "-af",
        "volume='if(lt(mod(t,2),1.4),0.5,0.0005)':eval=frame", voice)
    _ff("-f", "lavfi", "-i", "sine=frequency=500:sample_rate=48000:duration=8", music)
    svc.transcriber = Silent()
    made = build_audio(svc, video, voice, {"music": str(music), "loudness": -18, "out": tmp_path / "final.mp4",
                                           "workdir": tmp_path / "work"})
    r, notes = check_file(svc, tmp_path / "final.mp4")               # its summary is found next to it
    m = r["metrics"]
    assert any("final.summary.json" in n for n in notes)
    assert m["audio"]["target_lufs"] == -18 and not any("loudness" in e for e in r["errors"])
    assert {"original", "music"} <= set(m["stems"]) and m["music_vs_voice"]["speech_lu"] > 6
    assert "stems" not in m["skipped"] and "music_vs_voice" not in m["skipped"]
    # the same with everything said by hand, from another folder
    moved = tmp_path / "elsewhere" / "ad.mp4"
    moved.parent.mkdir()
    moved.write_bytes((tmp_path / "final.mp4").read_bytes())
    r2, _ = check_file(svc, moved, summary=made["summary_file"])
    assert r2["metrics"]["stems"] == m["stems"]
    r3, _ = check_file(svc, moved, stems=tmp_path / "final_stems")
    assert set(r3["metrics"]["stems"]) == set(m["stems"]) and r3["metrics"]["audio"]["target_lufs"] == -14
    # one stem only: the comparison that needs two is said to be skipped
    (tmp_path / "one").mkdir()
    (tmp_path / "one" / "original.wav").write_bytes((tmp_path / "final_stems" / "original.wav").read_bytes())
    r4, _ = check_file(svc, moved, stems=tmp_path / "one")
    assert "music_vs_voice" in r4["metrics"]["skipped"]


@requires_ffmpeg
def test_no_audio_and_a_summary_of_another_video(svc, tmp_path):
    video = _video(tmp_path / "mute.mp4", audio=None, parts=(("testsrc2", 2),))
    _write(tmp_path / "mute.summary.json", {"video": "mute.mp4", "duration_sec": 40, "text_boxes": []})
    r, _ = check_file(svc, video)
    assert "the video has no audio track" in r["warnings"] and r["listen"] == []
    assert "audio" in r["metrics"]["skipped"] and "audio" not in r["metrics"]
    assert "safe_zone" in r["metrics"]["skipped"] and any("its name and length" in w for w in r["warnings"])
    r, _ = check_file(svc, video, summary=tmp_path / "mute.summary.json")      # asked for: used, with a warning
    assert any("is it its summary?" in w for w in r["warnings"]) and r["metrics"]["duration"]["sec"] == 2.0


@requires_ffmpeg
def test_a_second_check_replaces_only_its_own_snippets(svc, tmp_path):
    video = _video(tmp_path / "v.mp4", parts=(("testsrc2", 2),), audio="anullsrc=r=48000:cl=stereo")
    listen = tmp_path / "o" / "escuchar"
    listen.mkdir(parents=True)
    (listen / "my_voice.wav").write_bytes(b"mine")
    (listen / "01_intro.wav").write_bytes(b"mine too")
    (listen / "05_off_beat.wav").write_bytes(b"stale")
    check_file(svc, video, out=tmp_path / "o")
    assert (listen / "my_voice.wav").read_bytes() == b"mine" and not (listen / "05_off_beat.wav").exists()
    assert (listen / "01_intro.wav").read_bytes() == b"mine too"


@requires_ffmpeg
def test_mistakes_are_explained(svc, tmp_path):
    video = _video(tmp_path / "v.mp4", parts=(("testsrc2", 1),), audio=None)
    text = tmp_path / "notes.txt"
    text.write_text("not a video", encoding="utf-8")
    (tmp_path / "empty").mkdir()
    for kw, why in (({"video": tmp_path / "no.mp4"}, "does not exist"), ({"video": text}, "could not be read"),
                    ({"texts": tmp_path / "no.json"}, "--texts.*does not exist"), ({"score": text}, "not valid JSON"),
                    ({"stems": tmp_path / "empty"}, "none of original.wav"), ({"platform": "vine"}, "Unknown platform"),
                    ({"out": video}, "pass a folder")):
        with pytest.raises(UserError, match=why):
            check_file(svc, **{"video": video, **kw})
    assert not (tmp_path / "v_check").exists()
    for args, why in (([], "Say what to check"), (["demo", "--video", str(video)], "one of the two"),
                      (["--video", str(video), "--version", "v1"], "--version goes with a project"),
                      (["demo", "--texts", "b.json"], "only with --video")):
        with pytest.raises(UserError, match=why):
            cli.main(["check", *args])


@pytest.mark.integration
@requires_ffmpeg
def test_a_project_render_knows_its_platform_and_strict_length(workspace, monkeypatch, tmp_path):
    from test_integration import _synthetic_project

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.chdir(workspace.parent)
    d = _synthetic_project(workspace)
    cli.main(["render", "demo", "--draft", "--profile", "tiktok"])
    (vdir,) = [p for p in d.glob("v1*") if p.is_dir()]
    config = json.loads((vdir / "config_used.json").read_text(encoding="utf-8"))
    assert config["output"]["platform"] == "tiktok"
    for strict in (False, True):
        config["duration"] = {"target": 1, "max": 2, "strict": strict}
        _write(vdir / "config_used.json", config)
        cli.main(["check", "demo", "--out", str(tmp_path / "o")])
        r = _report(tmp_path / "o")
        assert r["metrics"]["duration"]["platform"] == "tiktok"
        assert any("over the maximum 2 s" in e for e in r["errors"]) is strict
        assert any("over the maximum 2 s" in w for w in r["warnings"]) is not strict
    cli.main(["check", "demo", "--platform", "reels", "--out", str(tmp_path / "o")])
    assert _report(tmp_path / "o")["metrics"]["duration"]["max_sec"] == 1200


@requires_ffmpeg
def test_summary_boxes_are_scaled_to_the_copy_checked(svc, tmp_path):
    video = _video(tmp_path / "small.mp4", parts=(("testsrc2", 1),), audio=None)              # 270x480
    boxes = [{"text": "fine", "x": 100, "y": 800, "w": 600, "h": 200, "start": 0, "end": 1},
             {"text": "low", "x": 100, "y": 1500, "w": 600, "h": 200, "start": 0, "end": 1}]
    full = _write(tmp_path / "s.json", {"duration_sec": 1, "resolution": "1080x1920", "text_boxes": boxes})
    t = check_file(svc, video, summary=full)[0]["metrics"]["text_boxes"]
    assert [i["text"] for i in t["issues"]] == ["low"] and "bottom 0.89" in t["issues"][0]["issues"][0]
    for resolution, why in (("1920x1080", "for a 1920x1080 picture and this one is 270x480"),
                            (None, "does not say the size")):
        _write(full, {"duration_sec": 1, "resolution": resolution, "text_boxes": boxes})
        r, _ = check_file(svc, video, summary=full)
        assert "text_boxes" not in r["metrics"] and why in r["metrics"]["skipped"]["safe_zone"]
    r, _ = check_file(svc, video, summary=full, texts=_write(tmp_path / "t.json", boxes[:1]))
    assert r["metrics"]["text_boxes"]["outside_safe_zone"] == 1             # --texts: this video's own pixels


@requires_ffmpeg
def test_a_summary_found_by_itself_must_be_about_this_very_file(svc, tmp_path):
    video = _video(tmp_path / "v.mp4", parts=(("testsrc2", 2),))
    beside = tmp_path / "v.summary.json"
    good = {"video": "v.mp4", "duration_sec": 2.0, "audio": {"target_lufs": -30}}
    now = int(video.stat().st_mtime)
    os.utime(video, (now, now))

    def target(data, age=0.0):
        _write(beside, data)
        os.utime(beside, (now - age, now - age))
        r, notes = check_file(svc, video, out=tmp_path / "o")
        used = any("found next to the video" in n for n in notes)
        assert used is not any("v.summary.json" in w and "ignored" in w for w in r["warnings"])
        assert r["metrics"]["audio"]["target_lufs"] == (-30 if used else -14)
        return used

    assert target(good)
    for key in ("video", "duration_sec"):
        assert not target({k: v for k, v in good.items() if k != key})
    assert not target(good, age=5)                                    # the video was replaced after it
    sha = hashlib.sha256(video.read_bytes()).hexdigest()
    assert target({**good, "video_sha256": sha}, age=5)               # copied in any order: the same file
    assert not target({**good, "video_sha256": "0" * 64})             # replaced, whatever the dates
    assert not target({**good, "stems": ["a.wav"]}) and not target(["x"])
    r, _ = check_file(svc, video, summary=_write(beside, good), out=tmp_path / "o")
    assert r["metrics"]["audio"]["target_lufs"] == -30                # given by hand: used


@requires_ffmpeg
@pytest.mark.parametrize("part, value", [
    ("audio", []), ("audio", {"target_lufs": "loud"}), ("stems", ["a.wav"]), ("stems", {"music": 3}), ("typing", 5),
    ("typing", [[1, 2]]), ("cutaways", "x"), ("cutaways", [{"type": "broll", "third_party": True}]),
    ("text_boxes", [{"text": "a", "x": 1, "w": 2, "h": 3}]), ("text_boxes", ["a"]), ("shot_details", {}),
    ("shot_details", [{"n": 1, "cut_sec": "soon"}]), ("music", "song.mp3"), ("music_composed", {"bpm": "x"}),
    ("resolution", "big"), ("duration_sec", "long")])
def test_a_malformed_summary_is_explained_or_ignored(svc, tmp_path, part, value):
    video = _video(tmp_path / "v.mp4", parts=(("testsrc2", 1),), audio=None)
    path = _write(tmp_path / "v.summary.json", {"video": "v.mp4", "duration_sec": 1.0, part: value})
    with pytest.raises(UserError, match=f"--summary: v.summary.json.*{part}"):
        check_file(svc, video, summary=path)
    r, _ = check_file(svc, video)
    assert any("v.summary.json" in w and "ignored" in w for w in r["warnings"])


@requires_ffmpeg
def test_a_summary_in_spanish_is_translated(svc, tmp_path):
    video = _video(tmp_path / "v.mp4")
    r, _ = check_file(svc, video, summary=_write(tmp_path / "resumen.json", {
        "duracion_seg": 6, "tomas_detalle": [{"n": i, "tipo": "video", "en_video": "0:00–0:01", "corte_seg": c}
                                             for i, c in ((1, 1.0), (2, 3.0), (3, 5.0), (4, 6.0))]}),
                      score=_write(tmp_path / "s.json", {"beats": [1, 3, 5]}))
    assert r["metrics"]["beats"]["cuts"] == 3 and r["metrics"]["beats"]["max_ms"] == 0


@requires_ffmpeg
def test_where_it_cannot_write_is_said_before_the_analysis(svc, tmp_path, monkeypatch):
    video = _video(tmp_path / "v.mp4", parts=(("testsrc2", 1),))
    monkeypatch.setattr(type(svc.inspector), "loudness", lambda *a: pytest.fail("analyzed before looking at --out"))
    plain = tmp_path / "plain"
    plain.write_text("mine", encoding="utf-8")
    for out in (plain, plain / "inside"):
        with pytest.raises(UserError, match="is a file, not a folder.*--out"):
            check_file(svc, video, out=out)
    assert plain.read_text(encoding="utf-8") == "mine"
    if os.name == "posix" and os.geteuid() != 0:
        locked = tmp_path / "locked"
        locked.mkdir()
        shutil.copy(video, locked / "v.mp4")
        locked.chmod(0o555)
        try:
            with pytest.raises(UserError, match="read-only.*--out"):
                check_file(svc, locked / "v.mp4")
        finally:
            locked.chmod(0o755)


@requires_ffmpeg
def test_a_name_that_looks_like_an_option(svc, tmp_path, monkeypatch):
    _video(tmp_path / "-x.mp4", parts=(("testsrc2", 1),))
    monkeypatch.chdir(tmp_path)
    cli.main(["check", "--video", "./-x.mp4"])
    assert _report(tmp_path / "-x_check")["metrics"]["audio"]["integrated_lufs"] is not None


def test_every_moment_has_a_name_the_cleanup_knows():
    from social_video_editor.application import check

    source = Path(check.__file__).read_text(encoding="utf-8")
    assert set(re.findall(r'self\.moment\("(\w+)"', source)) == set(ck.MOMENT_KINDS)


@pytest.mark.parametrize("size, profile, project, expected", [
    ((1920, 1080), None, None, "shorts"), ((1920, 1080), None, "youtube", "shorts"),
    ((1920, 1080), None, "tiktok", "tiktok"), ((1920, 1080), "reels", None, "reels"),
    ((1080, 1920), None, None, None)])
def test_an_automatic_vertical_short_is_for_shorts(monkeypatch, tmp_path, cfg, size, profile, project, expected):
    from social_video_editor.application import render as rn
    from social_video_editor.domain.models import Project

    class Stop(Exception):
        pass

    def edit(svc, project, plan, cfg, no_music):
        raise Stop(cfg["output"]["platform"])

    monkeypatch.setattr(rn, "find_short", lambda plan, name: {"name": name, "from_sentence": 1, "to_sentence": 2})
    monkeypatch.setattr(rn, "short_plan", lambda plan, entry: {"shots": [], "cutaways": []})
    monkeypatch.setattr(rn, "prepare_edit", edit)
    cfg["output"].update(width=size[0], height=size[1], platform=project)
    p = Project(dir=tmp_path, name="demo", recipe="base", sources=[], settings={}, cfg=cfg, file=None)
    with pytest.raises(Stop) as stop:
        rn.render(None, p, {}, profile=profile, short="one")
    assert stop.value.args[0] == expected
