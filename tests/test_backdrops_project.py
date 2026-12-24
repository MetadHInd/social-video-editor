"""Real footage under the graphics of a project: found by `sve broll`, drawn by the render, credited, checked and reported; the whole
project's setting, what may go behind a graphic and what is never deleted. Synthetic media, fake sources, no network."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image

from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.files import legacy_es
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.application import backdrops as bd
from social_video_editor.application.analyze import analyze_source, prepare_source
from social_video_editor.application.broll import fetch_broll
from social_video_editor.application.cutaways import arrange, files_signature, footage_rule, project_files
from social_video_editor.application.graphic import build_scene, cue_spec
from social_video_editor.container import build_services
from social_video_editor.domain import footage as fg
from social_video_editor.domain.graphics import TEMPLATES
from social_video_editor.domain.graphics.keys import misspelled
from social_video_editor.domain.models import PlanError, UserError
from social_video_editor.domain.timeline import compute_timeline
from software_encoder import software_encoder  # noqa: F401 (autouse: software x264)
from test_cutaways_render import frame
from test_footage import FakeSource, fake_services, stock_clip

BARS = {"type": "graphic", "template": "bars", "data": "Before:15, Now:40", "title": "Time", "dur": 2.0}
NUMBER = {"type": "graphic", "template": "number", "value": "240", "unit": "ms", "label": "A message", "dur": 2.0}


def clip_file(path, color="0x20C040", seconds=2.5):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=180x320:d={seconds}:r=30",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def project(workspace, shots, settings=None, cutaways=None):
    d = workspace / "projects" / "demo"
    talk = clip_file(workspace / "talk.mp4", "0x808080", 2.0)
    d.mkdir(parents=True)
    (d / "project.yaml").write_text(yaml.safe_dump({"name": "demo", "recipe": "talk", "sources": [{"path": str(talk)}], "settings": {
        "language": "en", "output": {"width": 180, "height": 320}, "framing": {"face": False}, **(settings or {})}}), encoding="utf-8")
    (d / "plan.json").write_text(json.dumps({"shots": shots, "texts": [], **({"cutaways": cutaways} if cutaways else {})}), encoding="utf-8")
    return d


def plan_of(d):
    return json.loads((d / "plan.json").read_text(encoding="utf-8"))


@pytest.mark.integration
@requires_ffmpeg
def test_from_the_words_of_a_graphic_to_the_video_with_its_credits(workspace, monkeypatch, capsys):
    monkeypatch.chdir(workspace.parent)
    d = project(workspace, [{**BARS, "backdrop_query": "a phone on a table"}, {**NUMBER, "transition": "cut"}])
    stock = FakeSource("stock", "stock", [stock_clip()], "0x20E040")
    fake_services(monkeypatch, {"stock": stock})
    cfg = yaml.safe_load((d / "project.yaml").read_text())
    cfg["settings"]["broll"] = {"sources": ["stock"]}
    (d / "project.yaml").write_text(yaml.safe_dump(cfg))

    cli.main(["report", "demo"])
    said = capsys.readouterr().out
    assert "BACKDROPS real footage under 1 graphics · ⚠ 1 to fetch (sve broll <project>)" in said and "bars 0.0–2.0 s: ⚠ “a phone on a table”" in said
    cli.main(["render", "demo", "--draft"])                                # without its clip: the normal place, and what to run
    told = capsys.readouterr()
    assert "no clip yet for its backdrop “a phone on a table”" in told.out + told.err and "run `sve broll <project>`" in told.out + told.err
    assert stock.searches == []                                            # the render never looks for anything

    cli.main(["broll", "demo"])
    assert "[backdrop of shot 1] “a phone on a table”: footage/stock_11_phone_on_a_table.mp4" in capsys.readouterr().out
    first = plan_of(d)["shots"][0]
    assert first["backdrop"]["footage"] == "footage/stock_11_phone_on_a_table.mp4" and first["backdrop"]["broll"] == "a phone on a table"
    assert "backdrop_query" not in first and "backdrop" not in plan_of(d)["shots"][1] and not plan_of(d).get("cutaways")
    (rec,) = json.loads((d / "footage" / "credits.json").read_text())
    assert rec["used"] is True and rec["license"] == "Stock License"
    (seen,) = rec["behind"]
    assert seen["graphic"] == "shot 1" and seen["start"] == 0 and seen["end"] == pytest.approx(2.0, abs=0.05)
    downloads = len(stock.downloads)
    cli.main(["broll", "demo"])
    assert len(stock.downloads) == downloads                               # it keeps the one it has

    capsys.readouterr()
    cli.main(["render", "demo", "--draft"])
    before, after = sorted((p for p in d.glob("v1*") if p.is_dir()), key=lambda p: p.stat().st_mtime)
    a, b = (frame(next(v.glob("*.mp4")), 1.5).astype(int) for v in (before, after))
    wall = (slice(8, 60), slice(None))
    assert np.abs(a[wall] - b[wall]).mean() > 6                            # the footage is in the wall of the first graphic
    c, e = (frame(next(v.glob("*.mp4")), 3.5).astype(int) for v in (before, after))
    assert np.abs(c - e).mean() < 1.5                                      # …and not in the other one
    summary = json.loads((after / "summary.json").read_text())
    (shown,) = summary["backdrops"]
    assert (shown["where"], shown["template"], shown["file"], shown["third_party"], shown["recorded"], shown["source"]) == (
        "shot 1", "bars", "footage/stock_11_phone_on_a_table.mp4", True, True, "stock")
    assert (after / "credits.txt").read_text(encoding="utf-8") == (
        "Video: Ana / Stock, Stock License — https://stock.example/11 (under the graphics 0:00–0:02)\n")
    capsys.readouterr()
    cli.main(["check", "demo", "--version", after.name])
    checked = json.loads((after / "check.json").read_text())
    assert checked["metrics"]["footage"]["clips"] == 1 and checked["metrics"]["footage"]["issues"] == []
    capsys.readouterr()
    cli.main(["report", "demo"])
    assert "bars 0.0–2.0 s: stock_11_phone_on_a_table.mp4" in capsys.readouterr().out


@pytest.mark.integration
@requires_ffmpeg
def test_the_whole_project_over_its_own_footage(workspace, monkeypatch, capsys):
    monkeypatch.chdir(workspace.parent)
    d = project(workspace, [dict(BARS), {**NUMBER, "backdrop": "none"}, dict(NUMBER)], {"graphics": {"backdrop": "footage"}})
    clip_file(d / "footage" / "green.mp4")
    clip_file(d / "footage" / "message.mp4", "0xC04020")
    write_records(d, record_of(d, "green.mp4"), record_of(d, "message.mp4"))
    cli.main(["render", "demo", "--draft"])
    v = next(p for p in d.glob("v1*") if p.is_dir())
    summary = json.loads((v / "summary.json").read_text())
    assert [(b["where"], b["file"]) for b in summary["backdrops"]] == [("shot 1", "footage/green.mp4"), ("shot 3", "footage/message.mp4")]
    assert "backdrop" not in plan_of(d)["shots"][0] and "_backdrop" not in plan_of(d)["shots"][0]       # the plan stays as it was written
    used = json.loads((v / "plan_used.json").read_text())["shots"]
    assert used[0]["_backdrop"].endswith("green.mp4") and "_backdrop" not in used[1]
    capsys.readouterr()
    cli.main(["report", "demo"])
    assert "under every other one (graphics.backdrop: footage)" in capsys.readouterr().out


# ── what goes behind ─────────────────────────────────────────────────────────
def record_of(d, name, **over):
    """The record `sve broll` writes for a clip of footage/."""
    file = d / "footage" / name
    return {"file": f"footage/{name}", "sha256": hashlib.sha256(file.read_bytes()).hexdigest(), "source": "stock", "kind": "stock",
            "url": "https://stock.example/1", "author": "Ana", "license": "Stock License", "query": "", "used": True, **over}


def write_records(d, *records):
    (d / "footage" / "credits.json").write_text(json.dumps(list(records)), encoding="utf-8")


def analyzed(svc, workspace, cfg, name, said, sound=True):
    """(info, analysis) of a recording of 6 s as `sve` makes them: the only thing that is not real is who hears the words."""
    file = workspace / name
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x406080:s=128x72:d=6:r=10",
                    *(["-f", "lavfi", "-i", "sine=f=300:d=6"] if sound else []), "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-shortest", str(file)], check=True)
    words = [{"w": f"word{k}", "start": a, "end": a + 0.4, "p": 0.9} for k, a in enumerate(np.arange(0, said, 0.45).tolist())]
    svc.transcriber = type("Heard", (), {"transcribe": lambda self, wav, settings, cache: words})()
    cache = workspace / "cache_of_analysis"
    cache.mkdir(exist_ok=True)
    info = prepare_source(svc, {"path": str(file)}, cache, cfg)
    return info, analyze_source(svc, info, cache, cfg)


@pytest.mark.integration
@requires_ffmpeg
def test_nobody_who_talks_goes_behind_a_graphic(workspace, cfg):
    svc, d = build_services(), workspace / "projects" / "demo"
    Image.new("RGB", (40, 40)).save(workspace / "beach_party.jpg")
    made = [analyzed(svc, workspace, cfg, "me.mp4", 5.0), analyzed(svc, workspace, cfg, "city.mp4", 0.0),
            analyzed(svc, workspace, cfg, "mute.mp4", 0.0, sound=False)]
    photo = prepare_source(svc, {"path": str(workspace / "beach_party.jpg")}, workspace, cfg)
    made.append((photo, analyze_source(svc, photo, workspace, cfg)))
    infos, analyses = [i for i, _ in made], [a for _, a in made]
    assert set(analyses[0]["voice"]) == {"segments", "ratio"} and "face" not in analyses[0]          # what the engine keeps

    def chosen(*known):
        return [Path(f).name for f, _ in bd.candidates(svc, d, infos, list(known))]
    assert chosen(*analyses) == ["city.mp4", "mute.mp4", "beach_party.jpg"]
    assert bd.candidates(svc, d, infos, analyses)[2][1] == {"beach", "party"}
    seen = {**analyses[1], "face": {"ratio": 0.9}}                                        # silent, but somebody looks at the camera
    unseen = {**analyses[0], "face": {"ratio": 0.0}}                                      # nobody is seen, but somebody talks
    assert chosen(unseen, seen, *analyses[2:]) == ["mute.mp4", "beach_party.jpg"]
    assert bd.candidates(svc, d, infos[:3], None) == [] and chosen(None, {}, {"voice": [[0, 1]]}, analyses[3]) == ["beach_party.jpg"]   # not known: no


def test_only_stock_with_its_license_is_chosen_without_asking(workspace):
    svc, d = build_services(), workspace / "projects" / "demo"
    (d / "footage").mkdir(parents=True)
    for name in ("a.mp4", "b.mov", "brand.mp4", "bare.mp4", "changed.mp4", "down.mp4", "mine.mp4", "notes.txt", ".hidden.mp4"):
        (d / "footage" / name).write_bytes(name.encode())
    write_records(d, record_of(d, "a.mp4", query="a city at night"), record_of(d, "b.mov"), record_of(d, "brand.mp4", kind="official"),
                  record_of(d, "bare.mp4", license=""), record_of(d, "changed.mp4", sha256="0" * 64), record_of(d, "down.mp4", turned_down=True),
                  record_of(d, "notes.txt"))
    found = bd.candidates(svc, d, None, None, refused={"footage/b.mov"})
    assert [Path(f).name for f, _ in found] == ["a.mp4"] and {"city", "night"} <= found[0][1]


def test_it_says_so_when_no_clip_may_be_chosen_and_the_recordings_go_instead(workspace, capsys):
    svc, d = build_services(), workspace / "projects" / "demo"
    (d / "footage").mkdir(parents=True)
    (d / "footage" / "mine.mp4").write_bytes(b"no record")
    infos = [{"path": str(d / "beach.jpg"), "width": 100, "height": 100, "kind": "photo"}]
    bd.candidates(svc, d, infos, None)
    said = capsys.readouterr().out
    assert "mine.mp4" in said and "no clip of footage/ can be chosen" in said
    (d / "footage" / "mine.mp4").unlink()
    bd.candidates(svc, d, infos, None)
    assert "no clip of" not in capsys.readouterr().out


@requires_ffmpeg
def test_a_clip_turned_down_stays_turned_down_without_its_cue(workspace, monkeypatch):
    d = project(workspace, [{**BARS, "backdrop": "footage"}], cutaways=[
        {"type": "broll", "query": "a phone", "start": 0.2, "seconds": 1.0, "file": "footage/no.mp4", "_rejected": ["footage/no.mp4"], "at_sentence": 1}])
    clip_file(d / "footage" / "no.mp4")
    clip_file(d / "footage" / "yes.mp4", "0xC04020")
    write_records(d, record_of(d, "no.mp4", id="1"), record_of(d, "yes.mp4", id="2"))
    svc = fake_services(monkeypatch, {"stock": FakeSource("stock", "stock", [], "0x000000")})
    p = svc.projects.load(d)
    plan = plan_of(d)
    plan["cutaways"][0].pop("file")                                          # what `sve make` leaves: look for another one
    (d / "plan.json").write_text(json.dumps(plan))
    fetch_broll(svc, p)
    for left in ([], [{**NUMBER, "start": 0.2, "seconds": 1.0}]):            # its cue is gone, or a card took its place
        (d / "plan.json").write_text(json.dumps({**plan, "cutaways": left}))
        fetch_broll(svc, p)
        assert [Path(f).name for f, _ in bd.candidates(svc, d, None, None)] == ["yes.mp4"]
        behind = {r["file"]: bool(r.get("behind")) for r in json.loads((d / "footage" / "credits.json").read_text())}
        assert behind == {"footage/no.mp4": False, "footage/yes.mp4": True}


@requires_ffmpeg
def test_the_credit_of_a_clip_does_not_depend_on_how_its_path_is_written(workspace, cfg):
    d = workspace / "projects" / "demo"
    clip_file(d / "footage" / "a.mp4")
    clip_file(workspace / "own.mp4")
    write_records(d, record_of(d, "a.mp4"))
    (d / "by_link.mp4").symlink_to(d / "footage" / "a.mp4")
    (workspace / "elsewhere").symlink_to(d)
    svc = build_services()
    paths = [d / "footage" / "a.mp4", d / "by_link.mp4", workspace / "elsewhere" / "footage" / "a.mp4", d / "footage" / ".." / "footage" / "a.mp4"]
    if (d / "FOOTAGE").exists():                                             # (a disk that ignores capitals)
        paths.append(d / "Footage" / "A.mp4")
    records = bd.footage_records(svc, d)
    for path in paths:
        scene = build_scene(svc, cfg, {**BARS, "backdrop": str(path)}, 180, 320)
        credits: list = []
        out = bd.shown(svc, d, records, scene, "shot 1", 0, 2, credits)
        assert (out["file"], out.get("recorded"), [c["file"] for c in credits]) == ("footage/a.mp4", True, ["footage/a.mp4"]), path
    own = bd.shown(svc, d, records, build_scene(svc, cfg, {**BARS, "backdrop": str(workspace / "own.mp4")}, 180, 320), "shot 1", 0, 2, [])
    assert "third_party" not in own


def test_the_setting_leaves_alone_what_says_something_or_has_no_place(workspace, cfg):
    d = workspace / "projects" / "demo"
    (d / "footage").mkdir(parents=True)
    (d / "footage" / "a.mp4").write_bytes(b"x")
    write_records(d, record_of(d, "a.mp4"))
    svc, a = build_services(), str(d / "footage" / "a.mp4")
    specs = [BARS, {**BARS, "backdrop": "none"}, HEADLINE, {"template": "lower_third", "text": "Ana"},
             {**NUMBER, "backdrop": {"footage": "mine.mp4"}}, {"template": "title", "text": "Hello", "backdrop": "footage"}]
    on = {**cfg, "graphics": {"backdrop": "footage"}}
    rule = footage_rule(svc, cfg, 180, 320, base=d)
    out = bd.share(svc, on, specs, d, None, None, rule)
    assert out[0]["backdrop"] == {"footage": a, "auto": True} and out[1:5] == specs[1:5] and out[5]["backdrop"] == {"footage": a}
    off = bd.share(svc, cfg, specs, d, None, None, rule)
    assert off[:5] == specs[:5] and off[5]["backdrop"] == {"footage": a}
    fixed = bd.share(svc, {**cfg, "graphics": {"backdrop": "wall.jpg"}}, specs, d, None, None, rule)
    assert fixed[0]["backdrop"] == {"footage": "wall.jpg", "auto": True}
    for wrong in ({"broll": "city"}, 7):
        with pytest.raises((UserError, PlanError), match="backdrop"):
            bd.setting({"graphics": {"backdrop": wrong}})


def test_the_file_is_found_in_the_project_and_replacing_it_draws_it_again(workspace):
    d = workspace / "projects" / "demo"
    (d / "footage").mkdir(parents=True)
    file = d / "footage" / "a.mp4"
    file.write_bytes(b"one")
    svc = build_services()
    spec = project_files(svc, d, {"template": "bars", "backdrop": "footage/a.mp4"})
    assert spec["backdrop"] == {"footage": str(file)}
    before = files_signature(svc, spec)
    file.write_bytes(b"another")
    assert before["backdrop"] != files_signature(svc, spec)["backdrop"]
    assert files_signature(svc, {"template": "bars"}) == {}                                  # the others keep their cached clip


def test_no_clip_is_deleted_while_any_may_go_behind_a_graphic(workspace, monkeypatch, capsys):
    from test_broll_unused import _project

    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    plan = plan_of(d)
    plan["shots"] = [{**BARS, "backdrop": "footage"}]
    (d / "plan.json").write_text(json.dumps(plan))
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert (d / "footage" / "pexels_2_old.mp4").exists()
    for spanish in ({"tomas": [{"tipo": "grafico", "plantilla": "barras", "datos": "A:1, B:2", "fondo": "tomas"}]},
                    {"shots": [], "tomas_encima": [{"tipo": "grafico", "plantilla": "barras", "datos": "A:1, B:2", "fondo": "Tomas"}]},
                    {"shots": [{**BARS, "backdrop": 7}]}):                                       # the last one: nobody knows what it asks for
        (d / "plan.json").write_text(json.dumps(spanish))
        cli.main(["broll", "demo", "--clean", "--yes"])
        assert (d / "footage" / "pexels_2_old.mp4").exists(), spanish
    plan["shots"] = [BARS]
    (d / "plan.json").write_text(json.dumps(plan))
    (d / "guion.md").write_text('[barras datos="A:1, B:2" fondo="tomas"]\nHello.')              # a script that is not planned yet
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert (d / "footage" / "pexels_2_old.mp4").exists()
    (d / "guion.md").unlink()
    (d / "plan_old.json").write_text(json.dumps({"tomas": 3}))                                  # a plan, but not one that can be read
    with pytest.raises(UserError, match="plan_old.json cannot be read"):
        cli.main(["broll", "demo", "--clean", "--yes"])
    (d / "plan_old.json").unlink()
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert not (d / "footage" / "pexels_2_old.mp4").exists()


@requires_ffmpeg
def test_a_graphic_without_its_clip_is_not_changed_for_a_card(workspace, monkeypatch):
    d = project(workspace, [dict(BARS)], cutaways=[{**NUMBER, "start": 0.2, "seconds": 1.5, "backdrop": {"broll": "nothing like it"}}])
    svc = fake_services(monkeypatch, {"stock": FakeSource("stock", "stock", [], "0x000000")})
    p = svc.projects.load(d)
    p.cfg["broll"] = {**(p.cfg.get("broll") or {}), "sources": ["stock"]}
    out = fetch_broll(svc, p)
    assert [(e["n"], e["status"]) for e in out["cues"]] == [("backdrop of cutaway 0", "missing")] and out["missing"] == 1
    assert plan_of(d)["cutaways"][0]["backdrop"] == {"broll": "nothing like it"}


# ── who does not take it ─────────────────────────────────────────────────────
class OwnRoom(TEMPLATES["title"]):
    """A pack's title in a room it draws itself."""
    name = "own_room"

    def on_stage(self):
        return False


@pytest.fixture
def own_room(monkeypatch):
    monkeypatch.setitem(TEMPLATES, "own_room", OwnRoom)
    return {"type": "graphic", "template": "own_room", "text": "Hello there", "dur": 2.0}


DIAGRAM = {"type": "graphic", "template": "diagram", "nodes": "Phone, Router", "edges": "Phone>Router", "dur": 2.0}
HEADLINE = {"type": "graphic", "template": "headline", "text": "Prices rise again", "outlet": "News", "dur": 2.0}


@requires_ffmpeg
def test_what_cannot_be_seen_is_not_looked_for_nor_put_nor_credited(workspace, monkeypatch, capsys, own_room):
    monkeypatch.chdir(workspace.parent)
    d = project(workspace, [{**own_room, "backdrop_query": "a phone on a table"}, {**HEADLINE, "backdrop": "footage"}, dict(own_room), dict(BARS), dict(DIAGRAM)],
                {"graphics": {"backdrop": "footage"}, "broll": {"sources": ["stock"]}},
                cutaways=[{"type": "graphic", "template": "lower_third", "text": "Ana", "start": 0.2, "seconds": 1.0, "backdrop_query": "a street"}])
    clip_file(d / "footage" / "a.mp4")
    write_records(d, record_of(d, "a.mp4"))
    stock = FakeSource("stock", "stock", [stock_clip()], "0x20E040")
    svc = fake_services(monkeypatch, {"stock": stock})
    cli.main(["broll", "demo"])
    out = capsys.readouterr().out
    assert stock.searches == [] and stock.downloads == [] and "[backdrop of shot 1] “a phone on a table”: not looked for" in out
    assert "has no place that footage can take" in out and "[backdrop of cutaway 0]" in out
    (rec,) = json.loads((d / "footage" / "credits.json").read_text())
    assert [b["graphic"] for b in rec["behind"]] == ["shot 4"]               # only the bars: a diagram has it only when it is written there

    p = svc.projects.load(d)
    plan = plan_of(d)
    tl = compute_timeline(plan, p.cfg)
    done = arrange(svc, p.cfg, plan, tl, 180, 320, None, None, d)
    assert [i for i, s in enumerate(plan["shots"]) if "_backdrop" in s] == [3] and done.shots[3]["backdrop"]["footage"].endswith("a.mp4")
    assert "_backdrop" not in plan["cutaways"][0]
    asked_for = share_one(svc, p.cfg, d, {**DIAGRAM, "backdrop": "footage"})
    assert asked_for["backdrop"]["footage"].endswith("a.mp4")                # …and there it does
    off = {**p.cfg, "graphics": {**p.cfg["graphics"], "theme": {"backdrop": {"footage": False}}}}
    assert "backdrop" not in share_one(svc, off, d, dict(BARS))

    cli.main(["report", "demo"])
    line = next(x for x in capsys.readouterr().out.splitlines() if "do not take it" in x)
    assert "5 graphics do not take it: own_room ×2, headline, lower_third, diagram" in line


def share_one(svc, cfg, d, spec):
    return bd.share(svc, cfg, [spec], d, None, None, footage_rule(svc, cfg, 180, 320, base=d))[0]


@requires_ffmpeg
@pytest.mark.parametrize("backdrop, says", [
    ("broken.mp4", "broken.mp4"), ("broken.jpg", "broken.jpg"), ("nowhere.mp4", "not found"), ({"footage": "ok.mp4", "sart": 2}, "unknown key 'sart'"),
    ("empty.mp4", "empty.mp4")])
def test_a_wrong_backdrop_is_told_before_anything_is_drawn(workspace, monkeypatch, backdrop, says):
    monkeypatch.chdir(workspace.parent)
    d = project(workspace, [dict(NUMBER), {**BARS, "backdrop": backdrop}], cutaways=[{**NUMBER, "start": 0.2, "seconds": 1.0}])
    ok = clip_file(d / "ok.mp4").read_bytes()
    (d / "broken.mp4").write_bytes(b"not a video")
    (d / "broken.jpg").write_bytes(b"not a photo")
    at = ok.index(b"mdat") + 4
    (d / "empty.mp4").write_bytes(ok[:at] + bytes(int.from_bytes(ok[at - 8:at - 4], "big") - 8) + ok[at + int.from_bytes(ok[at - 8:at - 4], "big") - 8:])     # its table is whole, its pictures are not
    drawn = []
    svc = build_services()
    monkeypatch.setattr(type(svc.encoder), "encode_frames", lambda *a, **k: drawn.append(1))
    with pytest.raises(PlanError, match=r"Shot 1 \(graphic bars\): backdrop.*" + re.escape(says)):
        cli.main(["render", "demo", "--draft"])
    assert drawn == []
    (d / "plan.json").write_text(json.dumps({"shots": [dict(NUMBER)], "cutaways": [{**BARS, "start": 0.2, "seconds": 1.0, "backdrop": backdrop}]}))
    with pytest.raises(PlanError, match=r"Cutaway 0 \(graphic bars\): backdrop.*" + re.escape(says)):
        cli.main(["render", "demo", "--draft"])
    assert drawn == []


# ── words of the user ────────────────────────────────────────────────────────
def test_the_cue_and_its_spanish_names():
    spec = cue_spec('bars data="A:1, B:2" backdrop="city.mp4"')
    assert spec["backdrop"] == "city.mp4" and misspelled(spec) == []
    assert misspelled(cue_spec('bars data="A:1" backdrop_query="city at night"')) == []
    cue = legacy_es.legacy_es_graphic if hasattr(legacy_es, "legacy_es_graphic") else lambda s: legacy_es.translate(s, legacy_es.CUTAWAY)
    assert cue({"plantilla": "barras", "consulta_fondo": "ciudad de noche"}) == {"template": "bars", "backdrop_query": "ciudad de noche"}
    assert cue({"fondo": "tomas"})["backdrop"] == "footage" and cue({"fondo": "Ninguno"})["backdrop"] == "none"
    assert cue({"fondo": "mi ciudad.mp4"})["backdrop"] == "mi ciudad.mp4"
    assert cue({"fondo": {"archivo": "a.mp4", "desde": 2, "enfoque_x": 0.3}})["backdrop"] == {"footage": "a.mp4", "start": 2, "focus_x": 0.3}
    made = legacy_es.translate({"tomas": [{"type": "grafico", "fondo": {"consulta": "ciudad"}}]}, legacy_es.PLAN)
    assert made["shots"][0]["backdrop"] == {"broll": "ciudad"}
    assert legacy_es.translate({"graficos": {"fondo": "tomas"}}, legacy_es.CONFIG) == {"graphics": {"backdrop": "footage"}}


def test_only_the_quote_of_a_brand_has_a_time_limit_under_a_graphic():
    s = fg.settings(None)
    use = {"file": "footage/a.mp4", "start": 0, "end": 30, "recorded": True, "behind": True}
    assert fg.issues([{**use, "kind": "stock"}], 60, s) == []
    assert "third_party_too_long" in [c for c, _ in fg.issues([{**use, "kind": "official"}], 60, s)]
    assert [c for c, _ in fg.issues([{**use, "kind": "stock", "recorded": False}], 60, s)] == ["footage_without_record"]
