"""`sve broll <project> --clean [--yes]` (= `--unused`): clips no plan uses + the search cache; deleted only with --yes."""
from __future__ import annotations

import hashlib
import json

import pytest
import yaml

from social_video_editor import cli
from social_video_editor.application import broll
from social_video_editor.container import build_services
from social_video_editor.domain import footage as fg


def _project(workspace, language: str = "en"):
    d = workspace / "projects" / "demo"
    (d / "footage").mkdir(parents=True)
    (d / "cache" / "footage_frames").mkdir(parents=True)
    (workspace / "talk.mov").write_bytes(b"")
    (d / "project.yaml").write_text(yaml.safe_dump({"name": "demo", "recipe": "explainer",
                                                    "sources": [str(workspace / "talk.mov")],
                                                    "settings": {"language": language}}), encoding="utf-8")
    clips = {"footage/pexels_1_phone.mp4": 2_000_000, "footage/pexels_2_old.mp4": 3_500_000,
             "footage/pixabay_3_flag.mp4": 1_000_000, "footage/wikimedia_4_prev.webm": 500_000}
    for f, size in clips.items():
        (d / f).write_bytes(b"\0" * size)
        (d / "cache" / "footage_frames" / f"{f.split('/')[1].rsplit('.', 1)[0]}.jpg").write_bytes(b"jpg")
    (d / "footage" / "mine.mp4").write_bytes(b"\0" * 10)                       # no record: the user's, never touched
    records = [{"file": "footage/pexels_1_phone.mp4", "source": "pexels", "used": True, "query": "a phone"},
               {"file": "footage/pexels_2_old.mp4", "source": "pexels", "used": False, "query": "an old phone"},
               # marked unused, but the plan names it (the flag is older than a hand edit): kept
               {"file": "footage/pixabay_3_flag.mp4", "source": "pixabay", "used": False, "query": "a flag"},
               # only the previous plan names it: kept as well
               {"file": "footage/wikimedia_4_prev.webm", "source": "wikimedia", "used": False},
               {"file": "footage/pexels_5_gone.mp4", "source": "pexels", "used": False}]       # its file is gone
    for r in records:
        if (d / r["file"]).exists():
            r["sha256"] = hashlib.sha256((d / r["file"]).read_bytes()).hexdigest()
    (d / "footage" / "credits.json").write_text(json.dumps(records), encoding="utf-8")
    plan = {"shots": [], "cutaways": [{"type": "broll", "query": "a phone", "file": "footage/pexels_1_phone.mp4"},
                                      {"type": "broll", "file": str(d / "footage" / "pixabay_3_flag.mp4")}]}
    (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (d / "plan_previous.json").write_text(json.dumps({"cutaways": [{"file": "footage\\wikimedia_4_prev.webm"}]}),
                                          encoding="utf-8")
    (d / "cache" / "footage_search.json").write_text(json.dumps({"k": {"at": 1, "candidates": [1] * 4000}}))
    return d


def test_what_names_a_clip():
    plan = {"cutaways": [{"file": "Footage/A.MP4"}, {"file": "C:\\p\\footage\\c.mp4", "_rejected": ["footage/no.mp4"]}], "n": 3}
    texts = fg.strings_in(plan)
    assert texts == ["cutaways", "file", "Footage/A.MP4", "file", "C:\\p\\footage\\c.mp4", "_rejected", "footage/no.mp4", "n"]
    assert fg.strings_in(plan, ("_rejected",)) == [*texts[:5], "n"]                       # the keys too: a key may be a file
    assert fg.mentions(texts, "footage/a.mp4") and fg.mentions(texts, "footage/c.mp4")        # any case, folder, separator
    assert fg.mentions(["cafe\u0301.mp4"], "footage/caf\u00e9.mp4") and not fg.mentions(["footage/ba.mp4"], "footage/a.mp4")
    assert fg.values_in('[toma archivo="footage/x y.mp4"] [photo file=b.png]\nIt is said.') == ["footage/x y.mp4", "b.png"]
    assert [fg.inside_folder(f) for f in ("footage/a.mp4", "footage/sub/a.mp4", "footage", "footage/", "footage/../plan.json",
                                          "/x/footage/a.mp4", "plan.json", "footage/credits.json", "footage/.")] == [
        True, True, False, False, False, False, False, False, False]
    assert fg.megabytes(2_500_000) == "2.5 MB" and fg.megabytes(4_000) == "4 kB"


def test_unused_lists_without_yes_and_deletes_only_with_it(workspace, monkeypatch, capsys):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    before = sorted(p.relative_to(d).as_posix() for p in d.rglob("*"))
    cli.main(["broll", "demo", "--unused"])
    out = capsys.readouterr().out
    assert "not used by the project: 2 clips, 1 cache files · 3.5 MB" in out
    assert "footage/pexels_2_old.mp4 · 3.5 MB · “an old phone”" in out
    assert "footage/pexels_5_gone.mp4 · 0 kB (file already gone: only its record)" in out
    assert "cache/footage_search.json" in out and "Nothing was deleted" in out
    assert "Kept: 2 clips marked unused that the project still names" in out
    assert sorted(p.relative_to(d).as_posix() for p in d.rglob("*")) == before          # nothing changed

    cli.main(["tomas", "demo", "--sin-usar", "--si"])                                   # Spanish aliases
    out = capsys.readouterr().out
    assert "B-roll deleted: 2 clips, 1 cache files" in out
    left = sorted(p.name for p in (d / "footage").iterdir())
    assert left == ["credits.json", "mine.mp4", "pexels_1_phone.mp4", "pixabay_3_flag.mp4", "wikimedia_4_prev.webm"]
    records = json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))
    assert [r["file"] for r in records] == ["footage/pexels_1_phone.mp4", "footage/pixabay_3_flag.mp4",
                                            "footage/wikimedia_4_prev.webm"]
    assert not (d / "cache" / "footage_search.json").exists()
    assert sorted(p.name for p in (d / "cache" / "footage_frames").iterdir()) == [
        "pexels_1_phone.jpg", "pixabay_3_flag.jpg", "wikimedia_4_prev.jpg"]

    cli.main(["broll", "demo", "--unused", "--yes"])                                    # again: nothing left
    assert "every clip in footage/ is used;" in capsys.readouterr().out


def test_yes_alone_is_refused(workspace, monkeypatch):
    monkeypatch.chdir(workspace.parent)
    _project(workspace)
    with pytest.raises(SystemExit, match="--yes only goes with --unused"):
        cli.main(["broll", "demo", "--yes"])


def _records(d, *more: dict) -> list[dict]:
    path = d / "footage" / "credits.json"
    data = [*json.loads(path.read_text(encoding="utf-8")), *more]
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def test_clean_never_leaves_the_footage_folder_nor_follows_links(workspace, monkeypatch, capsys):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    outside = workspace / "precious.mp4"
    outside.write_bytes(b"precious")
    away = workspace / "away"
    away.mkdir()
    (away / "deep.mp4").write_bytes(b"deep")
    (d / "footage" / "link.mp4").symlink_to(outside)                      # a link to a file elsewhere
    (d / "footage" / "sub").symlink_to(away)                              # a linked folder
    (d / "footage" / "alias.mp4").hardlink_to(d / "footage" / "pexels_1_phone.mp4")    # another name of a clip in use
    bad = ["../../precious.mp4", str(outside), "footage/../plan.json", "footage", "footage/credits.json", "project.yaml",
           "footage/link.mp4", "footage/sub/deep.mp4", "footage/alias.mp4"]
    _records(d, *({"file": f, "source": "pexels", "used": False} for f in bad),
             {"file": "footage/mine.mp4", "used": True})                 # no plan names it, but its record says used
    cli.main(["broll", "demo", "--clean", "--yes"])
    out = capsys.readouterr().out
    assert "B-roll deleted: 2 clips" in out                               # the two honest ones, as always
    for f in ("footage/../plan.json", str(outside), "footage/credits.json"):
        assert f"Never touched: {f} — its record points outside footage/" in out
    assert "footage/link.mp4 — it is a link" in out and "Kept: " in out
    assert "footage/mine.mp4 — its record says it is used" in out
    assert outside.read_bytes() == b"precious" and (away / "deep.mp4").exists() and (d / "footage" / "link.mp4").is_symlink()
    assert all((d / f).exists() for f in ("plan.json", "project.yaml", "footage/credits.json", "footage/mine.mp4",
                                          "footage/alias.mp4", "footage/pexels_1_phone.mp4"))
    assert not (d / "footage" / "pexels_2_old.mp4").exists()
    left = {r["file"] for r in json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))}
    assert set(bad) <= left and "footage/pexels_2_old.mp4" not in left


def test_a_linked_footage_folder_is_not_cleaned(workspace, monkeypatch, capsys):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    (d / "footage").rename(workspace / "elsewhere")
    (d / "footage").symlink_to(workspace / "elsewhere")
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert "footage/pexels_2_old.mp4 — it is a link, or it is inside one" in capsys.readouterr().out
    assert (workspace / "elsewhere" / "pexels_2_old.mp4").exists()


@pytest.mark.parametrize("broken", ["{broken", "[]", '"footage/pexels_1_phone.mp4"', "null"])     # valid JSON, but no plan
def test_a_plan_that_cannot_be_read_stops_the_deletion(workspace, monkeypatch, broken):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    (d / "plan.json").write_text(broken, encoding="utf-8")
    with pytest.raises(SystemExit, match="Nothing was deleted: plan.json cannot be read"):
        cli.main(["broll", "demo", "--clean", "--yes"])
    assert (d / "footage" / "pexels_2_old.mp4").exists() and (d / "cache" / "footage_search.json").exists()


def test_clean_in_spanish_and_the_record_of_a_plan_without_cues_is_brought_up_to_date(workspace, monkeypatch, capsys):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace, "es")
    (d / "plan.json").write_text(json.dumps({"shots": [], "cutaways": []}), encoding="utf-8")
    (d / "plan_previous.json").unlink()
    cli.main(["tomas", "demo", "--limpiar"])
    out = capsys.readouterr().out
    assert "No se toca: footage/pexels_1_phone.mp4 — su registro dice que se usa" in out and "No se borró nada" in out
    cli.main(["tomas", "demo"])                                           # nothing to fetch, but the record is refreshed
    assert "El plan no tiene tomas externas" in capsys.readouterr().out
    cli.main(["tomas", "demo", "--limpiar"])
    out = capsys.readouterr().out
    assert "Tomas externas que el proyecto no usa: 5 tomas" in out and "No se toca" not in out


def _left(d) -> set[str]:
    return {p.name for p in (d / "footage").iterdir()}


OLD = "pexels_2_old.mp4"                    # the clip of _project that nothing names


@pytest.mark.parametrize("where", ["case", "link", "folder link", "note", "source", "source folder", "setting", "script", "script link",
                                   "other plan"])
def test_a_clip_used_in_any_way_is_kept(workspace, monkeypatch, capsys, where):
    """Whatever leads to a clip — another spelling, a link, a source, a setting, the script — keeps it, and
    `sve broll` writes that it is used."""
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    project = yaml.safe_load((d / "project.yaml").read_text(encoding="utf-8"))
    (d / "alias.mp4").symlink_to(d / "footage" / OLD)
    (d / "clips").symlink_to(d / "footage")
    if where in ("case", "link", "folder link", "note"):
        plan["cutaways"].append({"case": {"file": "Footage/Pexels_2_OLD.mp4"}, "link": {"file": "alias.mp4"},
                                 "folder link": {"file": f"clips/{OLD}"}, "note": {"any_key": [str(d / "footage" / ".." / "alias.mp4")]}}[where]
                                | {"type": "photo"})
    elif where == "source":
        project["sources"].append({"path": str(d / "alias.mp4")})
    elif where == "source folder":
        project["sources"].append({"path": str(d / "clips")})
    elif where == "setting":
        project["settings"]["cover"] = {"picture": "alias.mp4"}
    elif where == "script":
        (d / "script.md").write_text(f'Hello.\n[broll file="footage/{OLD}"]\nBye.\n', encoding="utf-8")
    elif where == "script link":
        (d / "script.md").write_text("Hello.\n[broll file=alias.mp4]\nBye.\n", encoding="utf-8")
    elif where == "other plan":
        (d / "plan_backup.json").write_text(json.dumps({"cutaways": [{"file": f"footage/{OLD}"}]}), encoding="utf-8")
    (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (d / "project.yaml").write_text(yaml.safe_dump(project), encoding="utf-8")
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert OLD in _left(d) and OLD in capsys.readouterr().out
    if where != "other plan":
        svc = build_services()
        p = svc.projects.load(d)
        records = {r["file"]: r for r in _records(d)}
        broll._mark_used(svc, p, svc.projects.load_plan(p), records)
        assert records[f"footage/{OLD}"]["used"] is True


def test_a_clip_turned_down_for_a_cue_is_not_used_but_is_kept(workspace, monkeypatch):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    (d / "plan.json").write_text(json.dumps({"cutaways": [{"type": "broll", "query": "q", "_rejected": [f"footage/{OLD}"]}]}))
    svc = build_services()
    p = svc.projects.load(d)
    records = {r["file"]: r for r in _records(d)}
    broll._mark_used(svc, p, svc.projects.load_plan(p), records)
    assert records[f"footage/{OLD}"]["used"] is False                      # …but its record says not to fetch it again
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert OLD in _left(d)


@pytest.mark.parametrize("file", [f"footage/{OLD}", "footage/twin.mp4"])
def test_two_records_of_one_file_must_agree(workspace, monkeypatch, capsys, file):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    if file.endswith("twin.mp4"):                                          # another name of the same file, as "Old.mp4" is on
        (d / file).hardlink_to(d / "footage" / OLD)                       # a disk where capitals do not count
    _records(d, {"file": file, "source": "pexels", "used": True})
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert OLD in _left(d) and f"footage/{OLD} — another record of the same file" in capsys.readouterr().out


@pytest.mark.parametrize("what, message", [("no plan", "there is no plan.json"), ("half a record", "credits.json, the record"),
                                           ("a record of texts", "credits.json, the record"), ("script", "script.md cannot be read")])
def test_in_doubt_nothing_is_cleaned(workspace, monkeypatch, capsys, what, message):
    monkeypatch.chdir(workspace.parent)
    d = _project(workspace)
    record = d / "footage" / "credits.json"
    if what == "no plan":
        (d / "plan.json").unlink()
    elif what == "half a record":
        record.write_text(record.read_text(encoding="utf-8")[:200], encoding="utf-8")
    elif what == "a record of texts":
        record.write_text('["footage/pexels_2_old.mp4"]', encoding="utf-8")
    else:
        (d / "script.md").write_bytes(b"\xff\xfe\x00bad")
    before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
    cli.main(["broll", "demo", "--clean"])
    out = capsys.readouterr().out
    assert "Nothing is cleaned: " in out and message in out
    with pytest.raises(SystemExit, match="Nothing was deleted: ") as e:
        cli.main(["broll", "demo", "--clean", "--yes"])
    assert message in str(e.value)
    if "record" in what:                                                   # nor does `sve broll` write over it
        with pytest.raises(SystemExit, match="not overwritten"):
            cli.main(["broll", "demo"])
    assert {p: p.read_bytes() for p in d.rglob("*") if p.is_file()} == before     # the search cache too
