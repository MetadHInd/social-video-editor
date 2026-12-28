"""`sve broll --query "…"`: clips without a project — the sheet to choose from, the download with its record,
the framing — with fake sources and canned answers (no network is ever used); and the language of what
`sve broll` prints."""
from __future__ import annotations

import ast
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cv2
import numpy as np
import pytest

import social_video_editor
from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.footage import http, pexels, pixabay
from social_video_editor.container import build_services
from social_video_editor.domain import footage as fg
from social_video_editor.domain.broll_text import ES, say, translate
from social_video_editor.domain.footage import FootageError
from social_video_editor.domain.models import UserError
from test_footage import FakeSource, clip, fake_services, stock_clip

SRC = Path(social_video_editor.__file__).parent
KEY = "s3cret-key-value"


@pytest.fixture
def here(workspace, monkeypatch):
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("SVE_WORKSPACE", str(workspace))
    return workspace


def two_sources(monkeypatch, pexels_clips=None, pixabay_clips=None):
    a = FakeSource("pexels", "stock", pexels_clips if pexels_clips is not None else [
        stock_clip(id="1", title="Phone", thumb="x", duration=1.0), stock_clip(id="2", title="Desk", author="", duration=1.0)], "0x1EC81E")
    b = FakeSource("pixabay", "stock", pixabay_clips if pixabay_clips is not None else [
        stock_clip(id="1", title="Other phone", author="Luis", license="Pixabay Content License", license_code="pixabay",
                   duration=1.0, size="640x360", width=1280, height=720)], "0x1E1EC8")
    svc = fake_services(monkeypatch, {"official": FakeSource("official", "official", [], "0x0"), "pexels": a, "pixabay": b})
    return a, b, svc


# ── rules ────────────────────────────────────────────────────────────────────
def test_ids_name_their_source_only_when_they_must():
    a, b, c = clip(id="1"), clip(id="1", source="pixabay"), clip(id="7")
    assert fg.spread([[a, c], [b]], 3) == [a, b, c] and fg.spread([[a, c], [b]], 2) == [a, b]
    assert fg.pick(["pixabay:1", "7", "pexels:7"], [a, b, c]) == [b, c]                  # once each
    with pytest.raises(UserError, match="in several sources; write which one: pexels:1, pixabay:1"):
        fg.pick(["1"], [a, b, c])
    with pytest.raises(UserError, match="'9' is not one of the clips found. Choose among: pexels:7"):
        fg.pick(["9"], [c])
    assert fg.query_slug("Un teléfono, ¡en la mesa!") == "un_telefono_en_la_mesa" and fg.query_slug("¿?") == "search"


def test_another_author_settles_close_scores_only():
    a, b, c = clip(id="1", author="Ana"), clip(id="2", author="ANA "), clip(id="3", author="Luis")
    d = clip(id="4", author="")
    shown = {fg.author_key(a), fg.author_key(d)}

    def order(scores, clips=(a, b, c, d)):
        return [x["id"] for x in fg.new_authors_first(list(clips), shown, scores, 0.02)]
    assert order([0.50, 0.50, 0.49, 0.48]) == ["3", "1", "4", "2"]             # close: another author, then the best clip
    assert order([0.50, 0.40, 0.30, 0.20]) == ["1", "2", "3", "4"]             # clearly better: it stays first
    many = [a, *(clip(id=str(k), author=f"Other {k}") for k in range(10, 16))]
    assert order([0.5] * 7, many)[:3] == ["10", "1", "11"]                     # the best one is always first or second
    assert [x["id"] for x in fg.new_authors_first([a, b, c], set(), [1, 1, 1], 1)] == ["1", "2", "3"]
    assert fg.author_key({"source": "official", "kind": "official", "author": "Acme"}) is None    # a brand: always the same


def test_what_a_clip_shows_is_read_from_its_title_or_its_page():
    page = "https://www.example.org/video/person-holding-a-smartphone-1234567/"
    assert fg.subject(clip(title="", page=page)) == {"person", "hand", "phone"}
    assert fg.subject({"title": "", "url": page}) == {"person", "hand", "phone"}                  # a record keeps it in "url"
    assert fg.subject(clip(title="Mujeres y hombres, celular")) == {"mujere", "person", "phone"}
    assert fg.subject(clip()) == frozenset()                                                     # nothing says it
    shown = {fg.subject({"title": "Woman using a mobile phone, hands"})}
    assert fg.repeats_subject(clip(title="", page=page), shown)
    assert not fg.repeats_subject(clip(title="A phone on a table"), shown)
    assert not fg.repeats_subject(clip(), shown | {frozenset()})
    cup = {fg.subject({"title": t}) for t in ("Person holding a cup", "Hands", "A woman")}
    assert not any(fg.repeats_subject(clip(title=t), cup) for t in ("Man holding a book", "Hand", "People"))
    assert fg.repeats_subject(clip(title="Man holding a cup"), cup)


def test_another_subject_settles_close_scores_only():
    hand, table, server = (clip(id=k, author=a, title=t) for k, a, t in (
        ("1", "Ana", "Hand holding a phone"), ("2", "Ana", "Phone on a wooden table"), ("3", "Luis", "Person with phone in hand")))
    shown = {fg.subject({"title": "Hands and smartphone"})}

    def order(scores, authors=frozenset()):
        return [x["id"] for x in fg.new_authors_first([hand, table, server], authors, scores, 0.02, shown)]
    assert order([0.50, 0.49, 0.49]) == ["2", "1", "3"]
    assert order([0.50, 0.40, 0.40]) == ["1", "2", "3"]                        # clearly better: it stays first
    assert order([0.50, 0.49, 0.49], {fg.author_key(hand)}) == ["2", "1", "3"]          # one repeated thing before two


def test_two_clips_never_share_a_file_name():
    ids = ["9/8", "98", "aBc", "abc", "a_b", "ab", "x" * 50, "x" * 40]
    names = {fg.file_name({"source": "s", "id": k, "title": "A phone"}).casefold() for k in ids}
    assert len(names) == len(ids)
    assert fg.file_name({"source": "s", "id": "98", "title": "A phone"}) == "s_98_a_phone.mp4"


# ── search ───────────────────────────────────────────────────────────────────
def test_the_search_draws_a_sheet_and_downloads_nothing(here, monkeypatch, capsys):
    a, b, _ = two_sources(monkeypatch)
    cli.main(["broll", "--query", "a phone on a table", "--vertical", "--language", "en"])
    out = capsys.readouterr().out
    folder = here / "cache" / "broll" / "a_phone_on_a_table"
    assert "“a phone on a table”: 3 clips found" in out
    assert "pexels:1 · 1 s · 1080×1920 · Stock License · Ana · “Phone”" in out and "unknown author" in out
    assert "pixabay:1 · 1 s · 1280×720 · Pixabay Content License · Luis" in out
    assert f"To download: sve broll --out {folder} --pick pexels:1,pixabay:1" in out
    assert a.searches == [("a phone on a table", "portrait", "en", None)] and a.downloads == b.downloads == []
    assert sorted(p.name for p in folder.iterdir()) == ["candidates.json", "sheet.jpg"]          # the stills are gone
    sheet = cv2.imread(str(folder / "sheet.jpg"))
    assert sheet.shape[1] > 1000 and sheet[160, 160].mean() > 110                        # the first still (grey 128)…
    assert sheet[160, 160 + 2 * 310].mean() < 60                                          # …and a dark cell without one
    assert sheet[312:330, 10:310].max() > 200                                             # its id written under it
    cli.main(["tomas", "--consulta", "a phone on a table", "--vertical", "--idioma", "en", "--cuantas", "1"])
    assert "1 clips found" in capsys.readouterr().out and len(a.searches) == 1            # answered from the cache
    cli.main(["broll", "--query", "a phone on a table", "--vertical", "--language", "en", "--count", "40"])
    assert len(a.searches) == 2                                                           # more than were asked for then


def test_only_the_source_asked_for_and_any_shape(here, monkeypatch, capsys):
    a, b, _ = two_sources(monkeypatch)
    cli.main(["broll", "--query", "a phone", "--source", "pixabay", "--out", str(here / "clips")])
    assert a.searches == [] and b.searches == [("a phone", None, "es", None)]
    assert "1 tomas encontradas" in capsys.readouterr().out and (here / "clips" / "sheet.jpg").exists()     # base recipe: es


@pytest.mark.parametrize("args, message", [
    (["broll"], "Say what to fetch"),
    (["broll", "demo", "--count", "3"], "--count only goes with --query"),
    (["broll", "--query", "x", "--clean"], "do not go with --query"),
    (["broll", "--query", "x", "--count", "0"], "--count must be from 1 to 60"),
    (["broll", "--query", "  "], "--query is empty"),
    (["broll", "--query", "x", "--source", "vimeo"], "'vimeo' cannot be searched here. Sources: pexels, pixabay"),
    (["broll", "--query", "x", "--source", "official"], "only used from a project's plan"),
    (["broll", "--pick", "1"], "--pick needs the search it chooses from"),
    (["broll", "--pick", "1", "--out", "nowhere"], "run it first"),
    (["broll", "--query", "x", "--pick", ","], "--pick is empty"),
    (["broll", "--query", "x", "--pick", "1"], "in several sources")])
def test_mistakes_say_what_to_write(here, monkeypatch, args, message):
    a, b, _ = two_sources(monkeypatch)
    with pytest.raises(UserError) as e:
        cli.main(args)
    assert message in str(e.value) and a.downloads == b.downloads == []


def test_nothing_found_says_why_for_each_source(here, monkeypatch):
    a, b, _ = two_sources(monkeypatch, pexels_clips=[], pixabay_clips=[stock_clip(license="CC BY-NC", license_code=None)])
    a.why = "PEXELS_API_KEY is not set (free key: https://stock.example)"
    with pytest.raises(UserError) as e:
        cli.main(["broll", "--query", "a phone"])
    assert "pexels: PEXELS_API_KEY is not set" in str(e.value)
    assert "pixabay: nothing usable among 1 results (license not accepted: CC BY-NC)" in str(e.value)


# ── download ─────────────────────────────────────────────────────────────────
@requires_ffmpeg
def test_pick_downloads_with_record_and_credits(here, monkeypatch, capsys):
    a, b, svc = two_sources(monkeypatch)
    out = here / "clips"
    cli.main(["broll", "--query", "a phone", "--out", str(out)])
    capsys.readouterr()
    cli.main(["broll", "--out", str(out), "--pick", "pixabay:1,2"])
    said = capsys.readouterr().out
    assert "Descargadas: 2 tomas" in said and "pexels:2: pexels_2_desk.mp4 — autor desconocido, Stock License" in said
    assert sorted(p.name for p in out.iterdir()) == ["candidates.json", "credits.json", "credits.txt", "pexels_2_desk.mp4",
                                                     "pixabay_1_other_phone.mp4", "sheet.jpg"]
    recs = json.loads((out / "credits.json").read_text(encoding="utf-8"))
    assert [r["file"] for r in recs] == ["pexels_2_desk.mp4", "pixabay_1_other_phone.mp4"]
    assert set(recs[1]) == {"file", "sha256", "source", "kind", "url", "author", "license", "downloaded_at", "query", "used",
                            "id", "title"}
    assert recs[1]["sha256"] == svc.projects.file_hash(out / recs[1]["file"]) and recs[1]["query"] == "a phone"
    assert (out / "credits.txt").read_text(encoding="utf-8") == (
        "Video: autor desconocido / Pexels, Stock License — https://stock.example/11\n"
        "Video: Luis / Pixabay, Licencia de contenido de Pixabay — https://stock.example/11\n")
    cli.main(["broll", "--out", str(out), "--pick", "2", "--language", "en"])              # again: nothing to do…
    assert "already there (pexels_2_desk.mp4)" in capsys.readouterr().out and len(a.downloads) == 1
    assert "unknown author / Pexels" in (out / "credits.txt").read_text(encoding="utf-8")   # …but the language asked for
    (out / "credits.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(UserError, match="cannot be read"):
        cli.main(["broll", "--out", str(out), "--pick", "pexels:1"])
    assert (out / "credits.json").read_text(encoding="utf-8") == "{broken"


@requires_ffmpeg
@pytest.mark.parametrize("flag, size", [("--vertical", (1080, 1920)), ("--horizontal", (1920, 1080))])
def test_pick_frames_the_clip(here, monkeypatch, capsys, flag, size):
    a, b, svc = two_sources(monkeypatch)
    out = here / "clips"
    cli.main(["broll", "--query", "a phone", flag, "--out", str(out), "--pick", "pexels:1", "--pick", "pixabay:1"])
    shape = "vertical" if flag == "--vertical" else "landscape"
    for name in (f"pexels_1_phone_{shape}.mp4", f"pixabay_1_other_phone_{shape}.mp4"):
        info = svc.probe.probe(out / name)
        assert (info["width"], info["height"]) == size and svc.probe.duration(out / name) == pytest.approx(1.0, abs=0.1)
        assert name in {r["file"] for r in json.loads((out / "credits.json").read_text(encoding="utf-8"))}
    assert not (out / ".work").exists()


@requires_ffmpeg
def test_the_crop_follows_the_subject(tmp_path):
    svc = build_services()
    src = tmp_path / "wide.mp4"
    writer = cv2.VideoWriter(str(src), cv2.VideoWriter_fourcc(*"mp4v"), 25, (640, 360))
    frame = np.full((360, 640, 3), 235, np.uint8)
    frame[60:300, 480:570] = (30, 30, 200)                                 # a red thing on the right
    for _ in range(25):
        writer.write(frame)
    writer.release()
    from social_video_editor.application.broll import _Looker

    cfg = {**svc.recipes.load("base"), "vision": {"enabled": False}}
    focus, fit = _Looker(svc, None, cfg, 270, 480).place(src, "a red thing")
    assert fit is None and focus[0] > 0.8
    out = svc.encoder.frame_clip(src, svc.probe.probe(src), 270, 480, tmp_path / "tall", focus, fit)
    (got,) = svc.video.read_frames(str(out), [0.5])
    assert got.shape[:2] == (480, 270)
    red = (got[240, :, 2].astype(int) - got[240, :, 0] > 90).nonzero()[0]
    assert red.min() > 20 and red.max() < 250 and red.max() - red.min() == pytest.approx(120, abs=8)     # whole, inside


@requires_ffmpeg
def test_no_clip_without_a_license_is_downloaded_even_if_the_file_says_so(here, monkeypatch):
    a, b, _ = two_sources(monkeypatch, pexels_clips=[stock_clip(id="1", license=""), stock_clip(id="2", page=""),
                                                     stock_clip(id="3", duration=1.0)], pixabay_clips=[])
    out = here / "clips"
    cli.main(["broll", "--query", "a phone", "--out", str(out)])
    saved = json.loads((out / "candidates.json").read_text(encoding="utf-8"))
    assert [c["id"] for c in saved["candidates"]] == ["3"]                 # the others cannot be recorded
    for change in ({"license_code": None}, {"license": " "}, {"kind": "official"}):
        edited = {**saved, "candidates": [{**saved["candidates"][0], **change}]}
        (out / "candidates.json").write_text(json.dumps(edited), encoding="utf-8")
        with pytest.raises(UserError, match="No clip was downloaded"):
            cli.main(["broll", "--out", str(out), "--pick", "3"])
    assert a.downloads == [] and not (out / "credits.json").exists()


@requires_ffmpeg
def test_a_clip_is_never_there_without_its_record(here, monkeypatch):
    a, b, svc = two_sources(monkeypatch)
    out = here / "clips"
    cli.main(["broll", "--query", "a phone", "--out", str(out)])
    projects = svc.projects
    record = out / "credits.json"
    real = projects.replace_json, projects.move_new, projects.file_hash

    def clean():
        assert a.downloads and not list(out.rglob("*.mp4")) and not list(out.glob(".sve_*"))       # nor a work folder
        assert not record.exists() or json.loads(record.read_text(encoding="utf-8")) == []
    # the record cannot be written; the command is stopped while hashing, and while the file is moved
    monkeypatch.setattr(projects, "replace_json", lambda path, data: (_ for _ in ()).throw(OSError("no space left")))
    with pytest.raises(UserError, match="No clip was downloaded:\n  · pexels:2: no space left"):
        cli.main(["broll", "--out", str(out), "--pick", "2"])
    clean()
    monkeypatch.setattr(projects, "replace_json", real[0])

    def stop(*args):
        if Path(args[0]).suffix == ".mp4":
            raise KeyboardInterrupt
        return real[2](*args)
    for name in ("file_hash", "move_new"):
        monkeypatch.setattr(projects, name, stop)
        with pytest.raises(KeyboardInterrupt):
            cli.main(["broll", "--out", str(out), "--pick", "2"])
        clean()
        monkeypatch.setattr(projects, name, real[2] if name == "file_hash" else real[1])

    def stop_after(src, dst):                                             # …or just after it arrived: it keeps its record
        real[1](src, dst)
        raise KeyboardInterrupt
    monkeypatch.setattr(projects, "move_new", stop_after)
    with pytest.raises(KeyboardInterrupt):
        cli.main(["broll", "--out", str(out), "--pick", "2"])
    (clip_file,) = out.glob("*.mp4")
    assert [r["file"] for r in json.loads(record.read_text(encoding="utf-8"))] == [clip_file.name]


@requires_ffmpeg
def test_one_failed_download_does_not_stop_the_others(here, monkeypatch, capsys):
    two_sources(monkeypatch, pexels_clips=[stock_clip(id="1", broken=True), stock_clip(id="2", duration=1.0)], pixabay_clips=[])
    cli.main(["broll", "--query", "a phone", "--out", str(here / "clips"), "--pick", "1,2"])
    out = capsys.readouterr().out
    assert "pexels:1: ⚠ no se descargó: falló la descarga (test)" in out and "Descargadas: 1 tomas" in out


# ── a folder with other things in it ─────────────────────────────────────────
@requires_ffmpeg
def test_nothing_of_the_folder_is_replaced_or_deleted(here, monkeypatch, capsys):
    a, b, _ = two_sources(monkeypatch)
    out = here / "clips"
    (out / ".work").mkdir(parents=True)
    mine = {".work/notes.txt": b"notes", "sheet.jpg": b"my sheet", "credits.txt": b"my credits", "Pexels_2_desk.mov": b"my clip"}
    for name, data in mine.items():
        (out / name).write_bytes(data)
    (out / "outside.txt").write_bytes(b"linked")
    (out / "sheet_2.jpg").symlink_to(out / "outside.txt")                # not even through a link
    for _ in range(2):                                                    # the second time, its own files are reused
        cli.main(["broll", "--query", "a phone", "--out", str(out)])
        cli.main(["broll", "--out", str(out), "--pick", "2"])
    said = capsys.readouterr().out
    assert all((out / n).read_bytes() == data for n, data in mine.items()) and (out / "outside.txt").read_bytes() == b"linked"
    names = {".work", "Pexels_2_desk.mov", "candidates.json", "credits.json", "credits.txt", "credits_2.txt", "outside.txt",
             "pexels_2_desk_2.mp4", "sheet.jpg", "sheet_2.jpg", "sheet_3.jpg"}
    assert {p.name for p in out.iterdir()} == names and "credits_2.txt" in said and "sheet_3.jpg" in said
    # a clip and a credits file edited since: kept, the new ones get another name
    (out / "pexels_2_desk_2.mp4").write_bytes(b"edited")
    (out / "credits_2.txt").write_bytes(b"edited")
    cli.main(["broll", "--out", str(out), "--pick", "2"])
    assert (out / "pexels_2_desk_2.mp4").read_bytes() == (out / "credits_2.txt").read_bytes() == b"edited"
    assert {p.name for p in out.iterdir()} == names | {"pexels_2_desk_3.mp4", "credits_3.txt"}


@pytest.mark.parametrize("content", ['{"mine": 1}', "[1, 2]", "{broken"])
def test_a_candidates_file_of_someone_else_stops_everything(here, monkeypatch, content):
    a, b, _ = two_sources(monkeypatch)
    out = here / "clips"
    out.mkdir()
    (out / "candidates.json").write_text(content, encoding="utf-8")
    for args in (["--query", "a phone"], ["--query", "a phone", "--pick", "2"], ["--pick", "2"]):
        with pytest.raises(UserError, match="not a list of clips made by this command"):
            cli.main(["broll", *args, "--out", str(out)])
    assert (out / "candidates.json").read_text(encoding="utf-8") == content and [p.name for p in out.iterdir()] == ["candidates.json"]
    assert a.searches == a.downloads == []


@requires_ffmpeg
def test_an_edited_candidates_file_is_not_replaced_and_its_entries_are_checked(here, monkeypatch):
    a, b, _ = two_sources(monkeypatch)
    out = here / "clips"
    cli.main(["broll", "--query", "a phone", "--out", str(out)])
    saved = json.loads((out / "candidates.json").read_text(encoding="utf-8"))

    def put(entries):
        (out / "candidates.json").write_text(json.dumps({**saved, "candidates": entries}), encoding="utf-8")
    good = saved["candidates"][0]
    for bad in ("text", 7, None, {}, {**good, "width": "wide"}, {**good, "url": 5}, {**good, "id": ["1"]}):
        put([good, bad])
        with pytest.raises(UserError, match="entries that are not clips"):
            cli.main(["broll", "--out", str(out), "--pick", "pexels:1"])
    for url in ("file:///etc/hosts", "ftp://x.example/a.mp4", "/etc/hosts"):
        put([{**good, "url": url}])
        with pytest.raises(UserError, match="its address is not a web one"):
            cli.main(["broll", "--out", str(out), "--pick", "pexels:1"])
    assert a.downloads == b.downloads == []
    put([good])                                                            # shortened by hand: used, never replaced
    text = (out / "candidates.json").read_text(encoding="utf-8")
    cli.main(["broll", "--out", str(out), "--pick", "1"])
    with pytest.raises(UserError, match="was edited"):
        cli.main(["broll", "--query", "another thing", "--out", str(out)])
    assert (out / "candidates.json").read_text(encoding="utf-8") == text


@pytest.mark.parametrize("folder", ["v3", "v3/listen", "v2Draft", "done"])
def test_a_rendered_version_is_never_the_folder(here, monkeypatch, folder):
    a, b, _ = two_sources(monkeypatch)
    d = here / "projects" / "demo"
    (d / folder).mkdir(parents=True)
    (d / "project.yaml").write_text("name: demo\n", encoding="utf-8")
    if folder == "done":                                                   # renamed or moved: its summary tells
        (d / folder / "summary.json").write_text("{}", encoding="utf-8")
    with pytest.raises(UserError, match="is a rendered version of a video"):
        cli.main(["broll", "--query", "a phone", "--out", str(d / folder)])
    (here / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(UserError, match="is a file, not a folder"):
        cli.main(["broll", "--query", "a phone", "--out", str(here / "file.txt")])
    assert a.searches == [] and len(list((d / folder).iterdir())) == (folder == "done")


# ── the network ──────────────────────────────────────────────────────────────
class Site(BaseHTTPRequestHandler):
    seen: list = []
    target = ""

    def do_GET(self):
        Site.seen.append((self.path, self.headers.get("Authorization")))
        if self.path.startswith("/away"):
            self.send_response(302)
            self.send_header("Location", Site.target)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}" if "json" in self.path else b"x" * 3_000_000)

    def log_message(self, *args):
        pass


@pytest.fixture
def site():
    server = HTTPServer(("127.0.0.1", 0), Site)
    Site.seen = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def test_the_key_does_not_follow_a_redirect(site):
    Site.target = f"http://localhost:{site}/json"
    assert http.get_json(f"http://127.0.0.1:{site}/away", headers={"Authorization": KEY}) == {}
    assert Site.seen == [("/away", KEY), ("/json", None)]


def test_only_web_addresses_are_opened(tmp_path, monkeypatch):
    opened = []
    real = http.urllib.request.urlopen
    monkeypatch.setattr(http.urllib.request, "urlopen", lambda request, timeout=0: opened.append(1) or real(request, timeout=timeout))
    secret = tmp_path / "secret.txt"
    secret.write_text("private", encoding="utf-8")
    with pytest.raises(FootageError, match="not a web one"):
        http.fetch(secret.as_uri(), tmp_path / "out" / "a.mp4")
    assert opened == [] and not (tmp_path / "out" / "a.mp4").exists()     # not even looked at


def test_max_megabytes_is_applied(here, monkeypatch, site):
    monkeypatch.setenv("PEXELS_API_KEY", KEY)
    src = pexels.PexelsSource()
    monkeypatch.setattr(src, "search", lambda *a: [stock_clip(id="7", source="pexels", kind="stock", url=f"http://127.0.0.1:{site}/a.mp4")])
    svc = fake_services(monkeypatch, {"pexels": src})
    load = svc.recipes.load
    size = {"max_megabytes": 2}
    monkeypatch.setattr(svc.recipes, "load", lambda name, settings=None: {**load(name, settings), "broll": {
        **load(name, settings)["broll"], **size}})
    with pytest.raises(UserError, match="larger than 2 MB"):
        cli.main(["broll", "--query", "a phone", "--out", str(here / "clips"), "--pick", "7"])
    assert not list((here / "clips").glob("*.mp4"))
    size["max_megabytes"] = 4
    cli.main(["broll", "--query", "a phone", "--out", str(here / "clips"), "--pick", "7"])
    assert (here / "clips" / "pexels_7_phone_on_a_table.mp4").stat().st_size == 3_000_000
    size["max_megabytes"] = "a lot"
    with pytest.raises(UserError, match="max_megabytes must be a number above 0"):
        cli.main(["broll", "--query", "a phone", "--out", str(here / "clips")])


# ── the API keys ─────────────────────────────────────────────────────────────
def test_the_keys_are_never_printed_nor_written(here, monkeypatch, capsys):
    monkeypatch.setenv("PEXELS_API_KEY", KEY)
    monkeypatch.setenv("PIXABAY_API_KEY", KEY)
    fake_services(monkeypatch, {"pexels": pexels.PexelsSource(), "pixabay": pixabay.PixabaySource()})
    seen = []

    def get_json(url, params=None, headers=None, timeout=30):
        seen.append(KEY in json.dumps([params, headers]))
        if "pexels" in url:
            return {"videos": [{"id": 7, "url": "https://stock.example/7", "duration": 4, "user": {"name": "Ana"},
                                "video_files": [{"link": "https://cdn.example/7.mp4", "width": 1080, "height": 1920}]}]}
        return {"hits": [{"id": 8, "pageURL": "https://stock.example/8", "duration": 4, "user": "Luis", "tags": "phone",
                          "videos": {"medium": {"url": "https://cdn.example/8.mp4", "width": 1920, "height": 1080}}}]}

    def fetch(url, dest, **kw):
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"video")
        return Path(dest)
    monkeypatch.setattr(http, "get_json", get_json)
    monkeypatch.setattr(http, "fetch", fetch)
    cli.main(["broll", "--query", "a phone", "--out", str(here / "clips"), "--pick", "7,8"])
    assert seen == [True, True]                                            # the libraries did get their key
    said = capsys.readouterr()
    assert KEY not in said.out + said.err and "Descargadas: 2" in said.out
    files = [p for p in here.rglob("*") if p.is_file()]
    assert len(files) >= 6 and all(KEY.encode() not in p.read_bytes() for p in files)


def test_a_key_that_cannot_travel_is_not_shown_in_the_error(here, monkeypatch, capsys):
    # http.client quotes the header it refuses ("Invalid header value b'…'"): the key would be on screen
    monkeypatch.setenv("PEXELS_API_KEY", KEY + "\n")
    opened = []
    monkeypatch.setattr(http.http.client.HTTPSConnection, "connect", lambda self: opened.append(self.host))
    with pytest.raises(FootageError) as e:
        pexels.PexelsSource().search("a phone", 3, None)
    assert "line break" in str(e.value) and KEY not in str(e.value) and opened == []
    assert e.value.__suppress_context__                                    # nor in a traceback
    fake_services(monkeypatch, {"pexels": pexels.PexelsSource()})
    with pytest.raises(UserError) as e:
        cli.main(["broll", "--query", "a phone"])
    said = capsys.readouterr()
    assert KEY not in str(e.value) + said.out + said.err


# ── a project's clips are recorded one by one, and replace nothing ───────────
@requires_ffmpeg
def test_a_project_records_each_clip_before_the_next(workspace, monkeypatch):
    from test_cutaways_render import explainer_project

    monkeypatch.chdir(workspace.parent)
    d = explainer_project(workspace, 'How does a message travel?\n[broll query="a phone"]\nEvery time you send one, it splits again.\n'
                                     '[broll query="a hand"]\nAnd they travel apart.\n', {"broll": {"sources": ["stock"], "credit": False}})
    stock = FakeSource("stock", "stock", [stock_clip(id="1", title="one"), stock_clip(id="2", title="two")], "0x1EC81E")
    svc = fake_services(monkeypatch, {"stock": stock})
    cli.main(["plan", "demo"])
    (d / "footage").mkdir()
    (d / "footage" / "stock_1_one.mp4").write_bytes(b"mine")               # the user's own, with the name of the clip
    real = svc.projects.move_new
    moved = []

    def stop_at_the_second(src, dst):
        records = json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))
        assert f"footage/{dst.name}" in {r["file"] for r in records} and not dst.exists()        # the record is first
        moved.append(dst.name)
        if len(moved) == 2:
            raise KeyboardInterrupt
        return real(src, dst)
    monkeypatch.setattr(svc.projects, "move_new", stop_at_the_second)
    with pytest.raises(KeyboardInterrupt):
        cli.main(["broll", "demo"])
    assert moved == ["stock_1_one_2.mp4", "stock_2_two.mp4"]
    assert {p.name for p in (d / "footage").iterdir()} == {"credits.json", "stock_1_one.mp4", "stock_1_one_2.mp4"}
    assert (d / "footage" / "stock_1_one.mp4").read_bytes() == b"mine"
    (rec,) = json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))
    assert rec["file"] == "footage/stock_1_one_2.mp4" and rec["sha256"] == svc.projects.file_hash(d / rec["file"])


@requires_ffmpeg
def test_the_best_clip_is_tried_even_when_its_author_was_shown(workspace, monkeypatch):
    from test_cutaways_render import explainer_project
    from test_footage import FakeVision

    monkeypatch.chdir(workspace.parent)
    d = explainer_project(workspace, 'How does a message travel?\n[broll query="a phone"]\nEvery time you send one, it splits again.\n'
                                     '[broll query="a hand"]\nAnd they travel apart.\n',
                          {"broll": {"sources": ["stock"], "credit": False}, "vision": {"enabled": True}})
    dull = [stock_clip(id=str(k), title="dull one", author=f"Other {k}", thumb="x") for k in range(3, 9)]
    stock = FakeSource("stock", "stock", [stock_clip(id="1", title="good one", thumb="x"), stock_clip(id="2", title="good two", thumb="x"),
                                          *dull], "0x1EC81E")
    svc = fake_services(monkeypatch, {"stock": stock})
    # the stills say the same of all (the clips of the others turn out dull): only the first author's are good
    svc.visual = FakeVision({"1": (0.5, 0.5, 0.0), "2": (0.5, 0.5, 0.0), **{c["id"]: (0.5, 0.49, 0.0) for c in dull}})
    cli.main(["plan", "demo"])
    cli.main(["broll", "demo"])
    cuts = json.loads((d / "plan.json").read_text(encoding="utf-8"))["cutaways"]
    assert [c.get("file") for c in cuts] == ["footage/stock_1_good_one.mp4", "footage/stock_2_good_two.mp4"]


# ── the language of the messages ─────────────────────────────────────────────
def test_lines_and_notes_in_the_projects_language():
    assert say("match {score}", "es", score="0.31") == "parecido 0.31" and say("match {score}", "en", score="1") == "match 1"
    note = "pexels: nothing usable among 3 results (license not accepted: CC BY-NC 2.0)"
    assert translate(note, "es") == "pexels: nada que sirva entre 3 resultados (licencia no aceptada: CC BY-NC 2.0)"
    assert translate("stock 10: the server answered 503", "es") == "stock 10: el servidor respondió 503"
    assert translate(note, "en") == note and translate("something new", "es") == "something new"
    fields = [(set(fg.re.findall(r"\{\w+\}", en)), set(fg.re.findall(r"\{\w+\}", es))) for en, es in ES.items()]
    assert all(a == b for a, b in fields)


def _messages(path: Path):
    """The texts a file writes as notes, refusals and source errors, with "7" in the place of its values."""
    def text(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "7" for v in node.values)
        return None
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        found = None
        if isinstance(node, ast.Call) and node.args:
            called = ast.unparse(node.func)
            if called.endswith("FootageError") or called.endswith(('["notes"].append', "['notes'].append")) or called == "notes.append":
                found = text(node.args[0])
        elif isinstance(node, ast.FunctionDef) and node.name in ("rejection", "ready", "_untouchable", "_refusal"):
            yield from filter(None, (text(r.value) for r in ast.walk(node) if isinstance(r, ast.Return) and r.value))
        if found:
            yield found


def test_every_note_has_its_spanish():
    files = [SRC / "application" / f for f in ("broll.py", "broll_query.py", "broll_unused.py")]
    files += [SRC / "domain" / "footage.py", *(SRC / "adapters" / "footage").glob("*.py")]
    notes = {m for f in files for m in _messages(f) if len(fg.words(m.replace("7", ""))) > 1}
    notes = {m.replace("results7", "results") for m in notes}            # (the reason in brackets may be missing)
    assert len(notes) > 25
    assert {m for m in notes if translate(m, "es") == m} == set()


# ── variety and records of a project's clips ─────────────────────────────────
@requires_ffmpeg
def test_a_second_cue_takes_another_author_and_a_replaced_clip_keeps_its_record(workspace, monkeypatch, capsys):
    from test_cutaways_render import explainer_project

    monkeypatch.chdir(workspace.parent)
    d = explainer_project(workspace, 'How does a message travel?\n[broll query="a phone"]\nEvery time you send one, it splits again.\n'
                                     '[broll query="a hand with a phone"]\nAnd they travel apart.\n',
                          {"broll": {"sources": ["stock"], "credit": False}})
    stock = FakeSource("stock", "stock", [stock_clip(id="1", title="one"), stock_clip(id="2", title="same shoot"),
                                          stock_clip(id="3", title="other", author="Luis")], "0x1EC81E")
    fake_services(monkeypatch, {"stock": stock})
    cli.main(["plan", "demo"])
    cli.main(["broll", "demo"])

    def files():
        return [c["file"] for c in json.loads((d / "plan.json").read_text(encoding="utf-8"))["cutaways"]]
    assert files() == ["footage/stock_1_one.mp4", "footage/stock_3_other.mp4"]            # not two clips of one shoot
    stock.clips = [stock_clip(id="8", title="new"), stock_clip(id="9", title="newer")]
    (d / "cache" / "footage_search.json").unlink()
    cli.main(["broll", "demo", "--force"])
    assert files() == ["footage/stock_8_new.mp4", "footage/stock_9_newer.mp4"]
    used = {r["file"]: r["used"] for r in json.loads((d / "footage" / "credits.json").read_text(encoding="utf-8"))}
    assert used == {"footage/stock_1_one.mp4": False, "footage/stock_3_other.mp4": False,
                    "footage/stock_8_new.mp4": True, "footage/stock_9_newer.mp4": True}
    capsys.readouterr()
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert "Se conservan: 2 tomas" in capsys.readouterr().out              # plan_previous.json still names them
    (d / "plan_previous.json").unlink()
    cli.main(["broll", "demo", "--clean", "--yes"])
    assert "Tomas externas borradas: 2 tomas" in capsys.readouterr().out
    assert sorted(p.name for p in (d / "footage").iterdir()) == ["credits.json", "stock_8_new.mp4", "stock_9_newer.mp4"]
