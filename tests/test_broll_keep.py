"""What `sve broll` must never lose: the person's own files under a clip's name, the clips somebody still uses,
the records (two runs at once, other capitals, a disk that is not connected), and a phrase's clip."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest
import yaml

from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.files import lock
from social_video_editor.application import broll, report
from social_video_editor.container import build_services
from social_video_editor.domain import footage as fg
from social_video_editor.domain.models import UserError
from test_broll_decide import EdgeVision
from test_broll_unused import OLD, _project, _records
from test_footage import FakeSource, clip, fake_services, stock_clip

CLIP = f"footage/{OLD}"                      # nothing names it: `--clean --yes` deletes it unless something says otherwise
CLEAN = ["broll", "demo", "--clean", "--yes"]


@pytest.fixture
def d(workspace, monkeypatch) -> Path:
    monkeypatch.chdir(workspace.parent)
    return _project(workspace)


def record(d: Path, file: str = CLIP) -> dict | None:
    data = json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))
    return next((r for r in data if r.get("file") == file), None)


def change(d: Path, **values) -> None:
    path = d / "footage" / "credits.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for r in data:
        if r.get("file") == CLIP:
            r.update(values)
    path.write_text(json.dumps(data), encoding="utf-8")


def one_disk_name(folder: Path) -> bool:
    """Whether this disk takes two spellings (capitals) of a name for the same file."""
    (folder / "probe_x").write_text("")
    same = (folder / "PROBE_X").exists()
    (folder / "probe_x").unlink()
    return same


def as_root() -> bool:
    return os.name == "nt" or os.geteuid() == 0          # folder permissions stop nobody there


# ── --clean: only what is certainly the clip that was downloaded ─────────────
def test_the_persons_own_video_under_the_same_name_is_kept(d, capsys):
    (d / CLIP).write_bytes(b"my own video")
    cli.main(CLEAN)
    assert f"Never touched: {CLIP} — it is not the file that was downloaded" in capsys.readouterr().out
    assert (d / CLIP).read_bytes() == b"my own video" and record(d)


def test_a_record_without_a_hash_proves_nothing(d, capsys):
    change(d, sha256=None)
    cli.main(CLEAN)
    assert f"{CLIP} — its record has no hash" in capsys.readouterr().out and (d / CLIP).exists() and record(d)


@pytest.mark.parametrize("what", ["the clip", "its folder"])
def test_a_link_to_a_disk_that_is_not_connected_keeps_its_record(d, workspace, capsys, what):
    if what == "the clip":
        file = CLIP
        (d / CLIP).unlink()
        (d / CLIP).symlink_to(workspace / "unplugged" / "a.mp4")
    else:
        file = "footage/disk/a.mp4"
        (d / "footage" / "disk").symlink_to(workspace / "unplugged")
        _records(d, {"file": file, "used": False, "license": "CC BY 4.0"})
    cli.main(CLEAN)
    assert f"Never touched: {file} — it " in capsys.readouterr().out and record(d, file)
    assert os.path.lexists(d / file) or what == "its folder"


@pytest.mark.parametrize("where", ["version", "Spanish version", "renamed version", "link in a source", "linked folder in a source",
                                   "top-level key", "settings key", "guion.md", "other .md"])
def test_every_place_that_may_name_a_clip_is_looked_at(d, workspace, capsys, where):
    project = yaml.safe_load((d / "project.yaml").read_text(encoding="utf-8"))
    cut = json.dumps({"cutaways": [{"type": "broll", "file": CLIP}]})
    folder = workspace / "takes" / "monday"
    folder.mkdir(parents=True)
    if where.endswith("version"):
        name, plan = {"version": ("v1", "plan_used.json"), "Spanish version": ("v2SinMusica", "plan_usado.json"),
                      "renamed version": ("the good one", "plan_used.json")}[where]
        (d / name).mkdir()
        (d / name / plan).write_text(cut, encoding="utf-8")
    elif where.endswith("source"):
        project["sources"].append({"path": str(workspace / "takes")})
        (folder / "a.mp4").symlink_to(d / CLIP) if where.startswith("link ") else (folder / "all").symlink_to(d / "footage")
    elif where == "top-level key":
        project["thumbnail"] = {"picture": CLIP}
    elif where == "settings key":
        project["settings"]["color"] = {"per_source": {OLD: {"contrast": 1.1}}}
    else:
        (d / "script.md").write_text("Hello.\n", encoding="utf-8")
        (d / ("guion.md" if where == "guion.md" else "old draft.md")).write_text(f'[toma archivo="{CLIP}"]\n', encoding="utf-8")
    (d / "project.yaml").write_text(yaml.safe_dump(project), encoding="utf-8")
    for args in (["broll", "demo", "--clean"], CLEAN):
        cli.main(args)
        out = capsys.readouterr().out
        assert CLIP in out and (not where.endswith("version") or "without it that version could not be rendered again" in out)
    assert (d / CLIP).exists() and record(d)


def test_a_version_whose_plan_cannot_be_read_stops_the_cleaning(d):
    (d / "v1").mkdir()
    (d / "v1" / "plan_used.json").write_text("{half", encoding="utf-8")
    with pytest.raises(UserError, match="Nothing was deleted: v1/plan_used.json cannot be read"):
        cli.main(CLEAN)
    assert (d / CLIP).exists() and (d / "cache" / "footage_search.json").exists()


def test_what_is_not_looked_at_is_said(d, capsys):
    for args in (["broll", "demo", "--clean"], CLEAN):
        cli.main(args)
        assert "Other projects are not looked at" in capsys.readouterr().out


@pytest.mark.parametrize("spelling", ["capitals", "accents"])
def test_a_folder_written_another_way_is_the_same_folder(d, capsys, spelling):
    name = unicodedata.normalize("NFC", "vídeos")
    folder = d / "footage" / name
    folder.mkdir()
    (d / CLIP).rename(folder / OLD)
    change(d, file=f"footage/{name}/{OLD}")
    other = d / ("Footage/VÍDEOS" if spelling == "capitals" else f"footage/{unicodedata.normalize('NFD', name)}")
    if not other.exists():
        pytest.skip("on this disk they are two names")
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    (d / "plan.json").write_text(json.dumps({**plan, "clips_from": str(other)}), encoding="utf-8")
    cli.main(CLEAN)
    assert (folder / OLD).exists() and record(d, f"footage/{name}/{OLD}") and f"{name}/{OLD}" in capsys.readouterr().out


# ── --clean: what it says is what happened ───────────────────────────────────
def test_a_locked_file_is_not_counted_as_deleted(d, monkeypatch, capsys):
    real = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == OLD:
            raise PermissionError(1, "Operation not permitted", str(self))
        real(self, missing_ok=missing_ok)
    monkeypatch.setattr(Path, "unlink", unlink)
    cli.main(CLEAN)
    out = capsys.readouterr().out
    assert "B-roll deleted: 1 clips, 1 cache files" in out               # the one whose file was gone already
    assert f"⚠ Not deleted: {CLIP} — Operation not permitted" in out
    assert (d / CLIP).exists() and record(d) and (d / "cache" / "footage_frames" / OLD.replace(".mp4", ".jpg")).exists()


@pytest.mark.skipif(as_root(), reason="permissions do not apply")
def test_a_read_only_footage_folder_is_told_and_nothing_else_is_touched(d, capsys):
    before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file() and p.name != "footage_search.json"}
    (d / "footage").chmod(0o555)
    try:
        cli.main(CLEAN)
    finally:
        (d / "footage").chmod(0o755)
    out = capsys.readouterr().out
    assert f"⚠ Not deleted: {CLIP} — Permission denied" in out and "⚠ Not deleted: footage/credits.json — it could not be written" in out
    assert "deleted: 0 clips, 1 cache files" in out
    assert {p: p.read_bytes() for p in d.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("name", ["footage/a\0b.mp4", "footage/\ud800.mp4"])
def test_a_name_no_file_can_have_is_skipped(d, capsys, name):
    _records(d, {"file": name, "source": "pexels", "used": False})
    cli.main(CLEAN)
    assert "no file can have that name" in capsys.readouterr().out
    assert not (d / CLIP).exists() and record(d, name)
    cli.main(["broll", "demo", "--dry-run"])


# ── the record ───────────────────────────────────────────────────────────────
def test_an_entry_without_a_file_is_tolerated_and_stays(d, capsys):
    odd = {"source": "pexels", "note": "bought, ask Ana"}
    _records(d, odd, {"file": None, "id": "7"})
    (d / "plan.json").write_text(json.dumps({"shots": [], "cutaways": []}), encoding="utf-8")
    cli.main(["broll", "demo"])                                            # brings the `used` flags up to date
    assert record(d, "footage/pexels_1_phone.mp4")["used"] is False
    cli.main(CLEAN)
    data = json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))
    assert odd in data and {"file": None, "id": "7"} in data and not (d / CLIP).exists()
    assert report._footage(build_services(), build_services().projects.load(d))["unused"] == 0


def test_a_credits_file_with_other_capitals_is_the_record(d):
    folder = d / "footage"
    if not one_disk_name(folder):
        pytest.skip("on this disk they are two files")
    (folder / "credits.json").rename(folder / "Credits.json")
    svc = build_services()
    p = svc.projects.load(d)
    assert CLIP in broll._records(svc, p)
    piece = d / "cache" / "stock_9_new.mp4"
    piece.write_bytes(b"new")
    broll._store(svc, p, broll._records(svc, p), piece, {"license": "CC0"})
    assert record(d) and record(d, "footage/stock_9_new.mp4")


def test_a_record_written_by_another_run_meanwhile_stays(d):
    svc = build_services()
    p = svc.projects.load(d)
    records = broll._records(svc, p)                                       # a long `sve broll` begins…
    (d / "footage" / "other.mp4").write_bytes(b"other")
    _records(d, {"file": "footage/other.mp4", "license": "CC BY 4.0"}, {"file": "footage/never_arrived.mp4"})
    broll._write_records(svc, p, records)                                  # …and writes what it knows
    assert record(d, "footage/other.mp4") and not record(d, "footage/never_arrived.mp4") and record(d)


def test_names_are_compared_as_the_disk_does(tmp_path):
    (tmp_path / unicodedata.normalize("NFD", "stock_é.mp4")).write_bytes(b"x")
    assert broll.free_name(build_services(), tmp_path, unicodedata.normalize("NFC", "STOCK_é.mp4")).endswith("_2.mp4")


def test_credits_say_when_the_license_is_not_known():
    old = {"file": "footage/a.mp4", "source": "pexels", "author": "Ana", "license": None, "url": None}
    assert fg.credits_text([old], "en") == "Video: Ana / Pexels, unknown license\n"
    assert fg.credits_text([old, {"file": "b.mp4"}], "es") == (
        "Video: Ana / Pexels, licencia desconocida\nVideo: autor desconocido, licencia desconocida\n")
    assert fg.credit_line({"kind": "official", "brand": "Acme"}, "en") == "Video: Acme (official channel)"


# ── --query / --pick ─────────────────────────────────────────────────────────
@pytest.fixture
def search(workspace, monkeypatch):
    """(folder of a search already made, its source)"""
    monkeypatch.chdir(workspace)
    source = FakeSource("pexels", "stock", [stock_clip(id="1", title="Phone", duration=1.0), stock_clip(id="2", title="Desk", duration=1.0)],
                        "0x1EC81E")
    fake_services(monkeypatch, {"pexels": source})
    out = workspace / "clips"
    cli.main(["broll", "--query", "a phone", "--out", str(out)])
    return out, source


@requires_ffmpeg
@pytest.mark.parametrize("name", ["Candidates.json", "Credits.json"])
def test_a_file_of_the_person_with_other_capitals_is_not_replaced(search, name):
    out, _ = search
    if name == "Candidates.json":
        (out / "candidates.json").unlink()
    mine = '[{"mine": 1}]'
    (out / name).write_text(mine, encoding="utf-8")
    for args in (["--query", "a phone"], ["--query", "a phone", "--pick", "1"]):
        try:
            cli.main(["broll", *args, "--out", str(out)])
        except UserError as e:
            assert "Use another --out" in str(e) or "use another --out" in str(e)
    assert (out / name).read_text(encoding="utf-8") == mine and name in os.listdir(out)


@requires_ffmpeg
@pytest.mark.parametrize("other", ["2", "1"])
def test_two_picks_at_once_lose_nothing(search, monkeypatch, capsys, other):
    out, source = search
    real = source.download

    def download(*args, **kw):
        monkeypatch.setattr(source, "download", real)
        cli.main(["broll", "--out", str(out), "--pick", other])           # another run, start to end, during this one
        return real(*args, **kw)
    monkeypatch.setattr(source, "download", download)
    cli.main(["broll", "--out", str(out), "--pick", "1"])
    clips = sorted(p.name for p in out.glob("*.mp4"))
    records = json.loads((out / "credits.json").read_text(encoding="utf-8"))
    assert [r["file"] for r in records] == clips and len(clips) == (2 if other == "2" else 1)     # the same one: once
    assert all(r["sha256"] == hashlib.sha256((out / r["file"]).read_bytes()).hexdigest() for r in records)
    assert not (out / "credits_2.txt").exists() and "Phone" not in (out / "credits.txt").read_text(encoding="utf-8")
    assert not list(out.glob("*.lock")) and not list(out.glob(".sve*"))


def test_a_killed_run_does_not_block_the_folder(workspace):
    code = ("import sys, time\nfrom social_video_editor.adapters.files.lock import folder_lock\n"
            "with folder_lock(sys.argv[1]):\n    print('in', flush=True)\n    time.sleep(60)\n")
    other = subprocess.Popen([sys.executable, "-c", code, str(workspace)], stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "PYTHONPATH": str(Path(cli.__file__).parents[1])})
    try:
        assert other.stdout.readline().strip() == "in"
        with pytest.raises(UserError, match="Another sve is writing"), lock.folder_lock(workspace, wait=0.2):
            pass
    finally:
        other.kill()
        other.wait()
        other.stdout.close()
    with lock.folder_lock(workspace, wait=5):
        assert list(workspace.iterdir()) == []


@pytest.mark.skipif(as_root(), reason="permissions do not apply")
def test_an_out_folder_without_permission_is_told(search, workspace):
    closed = workspace / "closed"
    closed.mkdir()
    closed.chmod(0o555)
    try:
        for out in (closed, closed / "new"):
            with pytest.raises(UserError, match="Could not finish: .*closed.*Permission denied. Check the permissions"):
                cli.main(["broll", "--query", "a phone", "--out", str(out)])
    finally:
        closed.chmod(0o755)


@requires_ffmpeg
def test_a_full_disk_while_picking_is_told(search, monkeypatch):
    out, _ = search

    def full(*args, **kw):
        raise OSError(28, "No space left on device", str(args[0]))
    from social_video_editor.adapters.files import projects

    monkeypatch.setattr(projects, "write_json", full)
    with pytest.raises(UserError, match="No space left on device"):
        cli.main(["broll", "--out", str(out), "--pick", "1"])
    monkeypatch.undo()
    assert not list(out.glob("*.mp4")) and not (out / "credits.json").exists()


# ── another author first, but never at the price of the clip ─────────────────
def take(svc, tmp_path, clips, shown, subjects=()):
    p = type("P", (), {"dir": tmp_path, "cache": tmp_path / "cache"})()
    cfg = {**svc.recipes.load("base"), "vision": {"enabled": True}}
    source = FakeSource("stock", "stock", clips, "0x1EC81E")
    found = source.search("q", 9, None)
    got = broll._take(svc, p, source, found, "a phone", 2.0, fg.settings(cfg), broll._Looker(svc, p, cfg, 360, 640), {"notes": []},
                      authors={fg.author_key({**c, "source": "stock"}) for c in shown},
                      **({"subjects": {fg.subject(c) for c in subjects}} if subjects else {}))
    return got and got[0]["id"], [x[0] for x in source.downloads]


@requires_ffmpeg
def test_a_phrase_never_loses_its_clip_to_another_author(workspace, tmp_path):
    svc = build_services()
    svc.visual = EdgeVision([])
    svc.visual.frame_embeddings = super(EdgeVision, svc.visual).frame_embeddings       # judged by name: good, dull
    ana = [stock_clip(id="2", title="dull a", thumb="x"), stock_clip(id="3", title="good b", thumb="x")]     # stills all alike
    others = [stock_clip(id=str(k), title="dull c", thumb="x", author=f"Other {k}") for k in range(4, 9)]
    plain, _ = take(svc, tmp_path, ana + others, [])
    assert plain == "3"
    got, tried = take(svc, tmp_path, ana + others, [clip(author="Ana")])
    assert got == "3" and tried[0] == "4" and len(tried) == len(set(tried)) <= 8       # the others first, then hers


@requires_ffmpeg
def test_a_subject_already_shown_gives_way_only_to_one_as_good(workspace, tmp_path):
    svc = build_services()
    svc.visual = EdgeVision([])
    svc.visual.frame_embeddings = super(EdgeVision, svc.visual).frame_embeddings
    hand = stock_clip(id="1", title="hand with a phone", thumb="x")
    table = stock_clip(id="2", title="phone on a table", thumb="x")
    shown = [clip(title="phone in hand")]
    assert take(svc, tmp_path, [hand, table], [])[0] == "1"
    assert take(svc, tmp_path, [hand, table], [], shown) == ("2", ["2", "1"])
    better = {**hand, "title": "good hand with a phone"}                              # it shows the query much better
    assert take(svc, tmp_path, [better, table], [], [clip(title="good hand with a phone")])[0] == "1"
    assert take(svc, tmp_path, [hand], [], shown)[0] == "1"                          # nothing else: it is used


@pytest.mark.integration
@requires_ffmpeg
def test_after_the_language_model_says_no_the_plain_order_decides(workspace, monkeypatch):
    from fakes_decide import FakeReasoner
    from test_cutaways_render import explainer_project

    monkeypatch.chdir(workspace.parent)
    script = ('How does a message travel?\n[broll file="footage/stock_1_x.mp4" query="a hand"]\nEvery time you send one, it splits again.\n'
              '[broll query="a phone on a table"]\nAnd they travel apart.\n')
    d = explainer_project(workspace, script, {"broll": {"sources": ["stock"], "credit": False, "candidates": 1},
                                              "vision": {"enabled": True}, "decider": {"enabled": "auto"}})
    (d / "footage").mkdir()
    (d / "footage" / "stock_1_x.mp4").write_bytes(b"x")
    (d / "footage" / "credits.json").write_text(json.dumps([{"file": "footage/stock_1_x.mp4", "source": "stock", "id": "1", "author": "Ana"}]))
    clips = [stock_clip(id="2", title="clear one"), *(stock_clip(id=str(k), title="edge", author=f"Other {k}") for k in (3, 4))]
    svc = fake_services(monkeypatch, {"stock": FakeSource("stock", "stock", clips, "0x1EC81E")})
    svc.visual, svc.classifier = EdgeVision([]), None
    svc.reasoner = FakeReasoner(answer=lambda prompt, keys: (["b"], 0.95), log=[])
    cli.main(["plan", "demo"])
    cli.main(["broll", "demo"])
    cuts = json.loads((d / "plan.json").read_text(encoding="utf-8"))["cutaways"]
    assert [c.get("file") for c in cuts] == ["footage/stock_1_x.mp4", "footage/stock_2_clear_one.mp4"]
