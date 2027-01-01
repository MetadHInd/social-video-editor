"""The settings `sve make` adjusted (review.json) are used by `sve render` too, and what a person writes later wins."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from social_video_editor import cli
from social_video_editor.application import adjusted
from social_video_editor.container import build_services


@pytest.fixture
def demo(workspace, monkeypatch):
    monkeypatch.chdir(workspace.parent)
    source = workspace / "a.mp4"
    source.write_bytes(b"x")
    d = workspace / "projects" / "demo"
    d.mkdir(parents=True)
    write(d, 7)
    (d / "plan.json").write_text(json.dumps({"shots": []}), encoding="utf-8")
    return d


def write(d: Path, under: float) -> None:
    (d / "project.yaml").write_text(yaml.safe_dump(
        {"name": "demo", "recipe": "talk", "sources": [{"path": str(d.parent.parent / "a.mp4")}],
         "settings": {"language": "en", "music": {"relative_to_voice": True, "under_voice_db": under}}}), encoding="utf-8")


def rendered_with(monkeypatch, *flags) -> dict:
    seen = {}
    monkeypatch.setattr(cli, "render", lambda svc, project, plan, **k: seen.update(project.cfg))
    cli.main(["render", "demo", *flags])
    return seen


def test_render_uses_what_make_adjusted_and_says_so(demo, monkeypatch, capsys):
    project = build_services().projects.load(demo)
    plain = rendered_with(monkeypatch)
    assert plain == project.cfg and "adjusted" not in "".join(capsys.readouterr())       # make never ran: nothing changes
    (demo / "review.json").write_text(json.dumps(adjusted.record(project, {"music": {"under_voice_db": 13.5}})), encoding="utf-8")
    cfg = rendered_with(monkeypatch)
    assert cfg["music"]["under_voice_db"] == 13.5 and cfg["music"]["relative_to_voice"] is True
    assert {**cfg, "music": 0} == {**plain, "music": 0}
    assert "music.under_voice_db=13.5" in "".join(capsys.readouterr())


def test_what_a_person_writes_after_make_wins(demo, monkeypatch, capsys):
    project = build_services().projects.load(demo)
    (demo / "review.json").write_text(json.dumps(adjusted.record(project, {"music": {"under_voice_db": 13.5}})), encoding="utf-8")
    write(demo, 10)
    assert rendered_with(monkeypatch)["music"]["under_voice_db"] == 10
    assert "not used" in "".join(capsys.readouterr())
    cli.main(["report", "demo"])
    assert "adjusted settings" not in capsys.readouterr().out
    write(demo, 7)
    cli.main(["report", "demo"])
    assert "music.under_voice_db=13.5" in capsys.readouterr().out


def test_a_review_of_before_and_a_broken_one(demo):
    project = build_services().projects.load(demo)
    old = {"settings": {"music": {"under_voice_db": 13.5}}}
    assert adjusted.split(project, old) == adjusted.Adjusted(unknown=["music.under_voice_db"])
    assert adjusted.split(project, old, older=True) == adjusted.Adjusted(held=old["settings"])
    for saved in (None, [], {"settings": 3}, {"fixed": []}):
        assert adjusted.split(project, saved) == adjusted.Adjusted()
    assert adjusted.record(project, {}) == {}


def test_make_leaves_the_music_level_where_render_reads_it(demo, monkeypatch):
    from social_video_editor.application import check, make
    from social_video_editor.domain import review

    levels = []

    def fake_render(svc, project, plan, draft=False, **_):
        levels.append(project.cfg["music"]["under_voice_db"])
        (folder := demo / f"v{len(levels)}").mkdir()
        return folder / "demo.mp4"

    def fake_check(svc, where, version):
        said = 2.0 if levels[-1] < 10 else 8.0                        # the music too close to the voice until it is lowered
        return {"version": version, "ok": True, "errors": [], "warnings": [],
                "metrics": {"music_vs_voice": {"speech_lu": said}, "thresholds": {"music_min_under_voice_lu": 6.0}}}, None

    monkeypatch.setattr(make, "render", fake_render)
    monkeypatch.setattr(check, "check_version", fake_check)
    monkeypatch.setattr(make, "_settle_plan", lambda *a: ([], {"cues": []}))
    monkeypatch.setattr(make, "layout", lambda *a: review.Layout([], {}, {}, 0.0))
    monkeypatch.setattr(make, "_reframe", lambda *a: None)
    svc = build_services()
    result = make.make(svc, svc.projects.load(demo))
    assert levels == [7, 12.0] and result["settings"] == {"music": {"under_voice_db": 12.0}}
    saved = json.loads((demo / "review.json").read_text(encoding="utf-8"))
    assert saved["settings_from"]["music"]["under_voice_db"] == 7 and saved["settings_from"]["music"]["file"] == "none"
    assert rendered_with(monkeypatch)["music"]["under_voice_db"] == 12.0
    write(demo, 11)
    make.make(svc, svc.projects.load(demo))
    assert levels[2:] == [11] and "settings" not in json.loads((demo / "review.json").read_text(encoding="utf-8"))


def test_render_does_not_guess_whether_an_older_review_still_holds(demo, monkeypatch, capsys):
    (demo / "review.json").write_text(json.dumps({"settings": {"music": {"under_voice_db": 13.5}}}), encoding="utf-8")
    assert rendered_with(monkeypatch)["music"]["under_voice_db"] == 7
    assert "run sve make again" in "".join(capsys.readouterr())


@pytest.mark.parametrize("settings, name", [
    ({"music": {"under_voice": 13.5}}, "music.under_voice"), ({"music": {"under_voice_db": "loud"}}, "music.under_voice_db"),
    ({"music": {"under_voice_db": True}}, "music.under_voice_db"), ({"music": {"under_voice_db": None}}, "music.under_voice_db"),
    ({"music": {"under_voice_db": float("nan")}}, "music.under_voice_db"), ({"music": {"relative_to_voice": 1}}, "music.relative_to_voice"),
    ({"musik": {"under_voice_db": 9}}, "musik.under_voice_db"), ({"music": 3}, "music"),
])
def test_what_is_no_setting_is_not_used_and_the_log_says_it(demo, monkeypatch, capsys, settings, name):
    plain = rendered_with(monkeypatch)
    project = build_services().projects.load(demo)
    before = {s: {k: project.cfg.get(s, {}).get(k) for k in v} for s, v in settings.items() if isinstance(v, dict)}
    (demo / "review.json").write_text(json.dumps({"settings": settings, "settings_from": before}), encoding="utf-8")
    capsys.readouterr()
    assert rendered_with(monkeypatch) == plain
    said = "".join(capsys.readouterr())
    assert f"not a value for it: {name}" in said and "Settings adjusted by sve make" not in said


@pytest.mark.parametrize("key, value", [("file", "other.mp3"), ("playlist", "songs"), ("under_pause_db", 5), ("relative_to_voice", False)])
def test_a_level_measured_with_another_track_no_longer_holds(demo, monkeypatch, capsys, key, value):
    project = build_services().projects.load(demo)
    (demo / "review.json").write_text(json.dumps(adjusted.record(project, {"music": {"under_voice_db": 13.5}})), encoding="utf-8")
    assert rendered_with(monkeypatch)["music"]["under_voice_db"] == 13.5
    data = yaml.safe_load((demo / "project.yaml").read_text(encoding="utf-8"))
    data["settings"]["music"][key] = value
    (demo / "project.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    capsys.readouterr()
    assert rendered_with(monkeypatch)["music"]["under_voice_db"] == 7
    assert "the project changed since" in "".join(capsys.readouterr())


def test_something_else_in_the_project_does_not_undo_it(demo, monkeypatch):
    project = build_services().projects.load(demo)
    (demo / "review.json").write_text(json.dumps(adjusted.record(project, {"music": {"under_voice_db": 13.5}})), encoding="utf-8")
    data = yaml.safe_load((demo / "project.yaml").read_text(encoding="utf-8"))
    data["settings"]["subtitles"] = {"max_words": 2}
    (demo / "project.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    assert rendered_with(monkeypatch)["music"]["under_voice_db"] == 13.5
