"""Use case: third-party clips without a plan (`sve broll --query "…"`).

search_clips asks the stock sources and draws one sheet with the still, id, length, size, author and
license of each clip, and writes the answers in candidates.json next to it. pick_clips downloads the
chosen ones into the same folder — as they are, or framed to 9:16 or 16:9 around the subject like the
clips of a plan (application/broll.py) — and writes each one down in credits.json (the record of
domain/footage.py) and in credits.txt, the lines for the video's description. A clip whose license is
not accepted, or that comes without one, is never downloaded; one that cannot be recorded is not kept.

The folder may be anyone's (--out): nothing in it is replaced or deleted unless it is provably this
command's (candidates.json keeps a hash of itself and of the sheet and the credits it wrote); anything else gets
another name (sheet_2.jpg) or stops the command before it downloads. Work goes on in a new
folder of its own.

Official channels are left out: their footage is only used in short pieces inside a video, which the
plan of a project decides.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from ..domain import footage
from ..domain.broll_text import say, translate
from ..domain.config import EXPORT_PROFILES
from ..domain.footage import FootageError
from ..domain.models import UserError
from .broll import SEARCH_CACHE, _Looker, _merged, _search, free_name, publish_recorded
from .footage_use import Unreadable, read_entries
from .services import Services

COUNT, MOST = 12, 60                        # clips on a sheet: by default, at most
CANDIDATES = "candidates.json"              # {"made_by", "query", "language", "shape", "candidates", "files", "check"}
MADE_BY = "sve broll --query"
SHEET = "sheet.jpg"
SHAPES = {"vertical": ("portrait", "tiktok"), "landscape": ("landscape", "landscape")}   # orientation, output size
NO_RECORD = "it comes without a license or its page: a clip that cannot be recorded is never downloaded"
WIDER = "its subject is wider than the frame: shown whole over a blurred copy"


def _size(shape: str) -> tuple[int, int]:
    profile = EXPORT_PROFILES[SHAPES[shape][1]]
    return int(profile["width"]), int(profile["height"])


def _refusal(c: dict, s: dict) -> str | None:
    """Why a clip is never downloaded (None: it may be)."""
    if c.get("kind") != footage.STOCK:
        return "not from a listed official channel"
    return footage.rejection(c, s) or (None if footage.recordable(c) else NO_RECORD)


class _Folder:
    """The folder of a search, and what in it is this command's."""

    def __init__(self, svc: Services, path: Path):
        self.svc, self.path = svc, path
        version = svc.projects.rendered_version(path)
        if version is not None:
            raise UserError(f"--out: {path} is a rendered version of a video ({version.name}); its files are never touched. "
                            "Use another folder")
        if svc.projects.exists(path) and not svc.projects.is_folder(path):
            raise UserError(f"--out: {path} is a file, not a folder")
        there = svc.projects.is_there(path / CANDIDATES)      # asked to the disk: "Candidates.json" may be the same file
        data = svc.projects.read_json(path / CANDIDATES) if there else None
        self.search = data if isinstance(data, dict) and data.get("made_by") == MADE_BY else None
        if there and self.search is None:
            raise UserError(f"{path / CANDIDATES} is not a list of clips made by this command, so it is left alone. "
                            "Use another --out")
        self.edited = self.search is not None and self.search.get("check") != _check(self.search)
        files = (self.search or {}).get("files")
        self.files = {k: v for k, v in files.items() if isinstance(v, str)} if isinstance(files, dict) else {}

    def name_for(self, name: str) -> Path:
        """`name`, or name_2… : one that is free, or that holds exactly what this command wrote there."""
        there = {footage.same_letters(n) for n in self.svc.projects.names_in(self.path)}
        stem, ext, n = Path(name).stem, Path(name).suffix, 1
        while True:
            own = name if n == 1 else f"{stem}_{n}{ext}"
            path = self.path / own
            if footage.same_letters(own) not in there or (self.svc.projects.is_plain_file(path, self.path) and self.files.get(own)
                                               and self.files[own] == self.svc.projects.file_hash(path)):
                return path
            n += 1

    def wrote(self, path: Path) -> None:
        self.files[path.name] = self.svc.projects.file_hash(path) or ""

    def save(self, search: dict) -> None:
        search = {**{k: v for k, v in search.items() if k != "check"}, "made_by": MADE_BY, "files": self.files}
        self.search = {**search, "check": _check(search)}
        self.svc.projects.replace_json(self.path / CANDIDATES, self.search)


def _check(search: dict) -> str:
    text = json.dumps({k: v for k, v in search.items() if k != "check"}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _sources(svc: Services, s: dict, asked: list[str]) -> list:
    known = {n: src for n, src in (svc.footage or {}).items() if src.kind == footage.STOCK}
    for name in asked:
        if name not in known:
            hint = (" (official channels are only used from a project's plan, in short pieces: [broll query=\"…\" brand=\"…\"])"
                    if name in (svc.footage or {}) or name in ("official", "oficial") else "")
            raise UserError(f"--source: '{name}' cannot be searched here{hint}. Sources: {', '.join(known) or 'none'}")
    return [known[n] for n in dict.fromkeys(asked or s["sources"]) if n in known]


def search_clips(svc: Services, cfg: dict, query: str, out: Path, cache_dir: Path, shape: str | None = None,
                 sources: list[str] | tuple = (), count: int = COUNT) -> dict:
    """→ {"query", "shape", "candidates", "sheet", "folder", "notes"}. cache_dir: where search answers are
    kept for a day (the stock libraries ask for it)."""
    query = str(query or "").strip()
    if not query:
        raise UserError('--query is empty: say what the clips should show (sve broll --query "a phone on a table")')
    if not 1 <= count <= MOST:
        raise UserError(f"--count must be from 1 to {MOST}, got {count}")
    s, language = footage.settings(cfg), str(cfg.get("language", "es"))
    chosen = _sources(svc, s, list(sources))
    limit = max(count, int(s["search_limit"]))
    _for_search(svc, out)
    cache_path = cache_dir / SEARCH_CACHE
    cache = svc.projects.read_json(cache_path)
    cache = cache if isinstance(cache, dict) else {}
    lists, notes = [], []
    for src in chosen:
        src.max_bytes = footage.max_bytes(s)
        why = src.ready()
        if why:
            notes.append(f"{src.name}: {why}")
            continue
        try:
            found = _merged(_search(svc, cache, src, query, limit, SHAPES[shape][0] if shape else None, language, None,
                                    time.time()))
        except FootageError as e:
            notes.append(f"{src.name}: {e}")
            continue
        usable, refused = [], []
        for c in found:
            why = _refusal(c, s)
            (refused.append(why) if why else usable.append(c))
        if shape and usable:                # the frame's own shape first, big enough: like a plan's clips
            usable, _ = footage.rank(usable, *_size(shape), 0.0, s)
        if not usable:
            notes.append(f"{src.name}: nothing usable among {len(found)} results{f' ({refused[0]})' if refused else ''}")
        lists.append(usable)
    svc.projects.write_json(cache_path, cache)
    candidates = footage.spread(lists, count)
    if not candidates:
        raise UserError("\n".join([f"No clip found for “{query}”:", *(f"  · {n}" for n in notes)] if notes else
                                  [f"No clip found for “{query}”: no source to search (broll.sources)"]))
    by_name = {src.name: src for src in chosen}
    work = svc.projects.temp_folder(out)
    try:
        tiles = [{"still": _still(by_name[c["source"]], c, work), "lines": _facts(c, language)} for c in candidates]
        with svc.projects.locked(out):
            folder = _for_search(svc, out)      # again: another run may have written there meanwhile
            sheet = svc.composer.clip_sheet(tiles, folder.name_for(SHEET))
            folder.wrote(sheet)
            folder.save({"query": query, "language": language, "shape": shape, "candidates": candidates})
    finally:
        svc.projects.remove(work)
    return {"query": query, "shape": shape, "candidates": candidates, "sheet": sheet, "folder": out, "notes": notes}


def _for_search(svc: Services, out: Path) -> _Folder:
    """The folder, when a new search may replace the one in it."""
    folder = _Folder(svc, out)
    if folder.edited:
        raise UserError(f"{out / CANDIDATES} was edited after this command wrote it, so a new search does not replace it. "
                        "Delete it, or use another --out")
    return folder


def _still(src, c: dict, work: Path) -> Path | None:
    try:
        return src.preview(c, work / footage.file_name(c, ".jpg"))
    except (FootageError, OSError):
        return None                         # a dark cell: the clip can still be chosen


def _facts(c: dict, language: str) -> list[str]:
    """What the sheet and the list say of a clip: id and length; size and license; author."""
    size = f"{c['width']}×{c['height']}" if c.get("width") and c.get("height") else say("size unknown", language)
    return [f"{footage.ref(c)} · {float(c.get('duration') or 0):.0f} s", f"{size} · {c.get('license')}",
            footage.short_author(c.get("author"), footage.CREDIT_AUTHOR_CHARS) or say("unknown author", language)]


def pick_clips(svc: Services, cfg: dict, picks: list[str], out: Path, cache_dir: Path, query: str | None = None,
               shape: str | None = None, sources: list[str] | tuple = (), count: int = COUNT) -> dict:
    """Downloads the chosen clips → {"folder", "clips": [{"ref", "status" (fetched | kept | failed), "file",
    "author", "license", "note"}], "fetched"}. shape: None = the one the sheet was asked with."""
    if not picks:
        raise UserError("--pick is empty: write the ids of the sheet (--pick pexels:123,pixabay:45)")
    folder = _Folder(svc, out)
    _entries(svc, out)                      # read before anything is searched or downloaded: it may stop here
    if query and (folder.search is None or folder.search.get("query") != query.strip()):
        search_clips(svc, cfg, query, out, cache_dir, shape, sources, count)
        folder = _Folder(svc, out)
    if folder.search is None:
        raise UserError(f"No search in {out}: run it first (sve broll --query \"…\" --out {out})")
    listed = folder.search.get("candidates")
    if not isinstance(listed, list) or not all(footage.well_formed(c) for c in listed):
        raise UserError(f"{out / CANDIDATES} has entries that are not clips (was it edited?): search again into another "
                        "folder, or undo the change")
    chosen = footage.pick(picks, listed)
    query = str(folder.search.get("query") or "")
    shape = shape or (folder.search.get("shape") if folder.search.get("shape") in SHAPES else None)
    s = footage.settings(cfg)
    for src in (svc.footage or {}).values():
        src.max_bytes = footage.max_bytes(s)
    looker = _Looker(svc, None, cfg, *_size(shape)) if shape else None
    result = {"folder": out, "clips": [], "fetched": 0, "credits": None}
    work = svc.projects.temp_folder(out)
    try:
        for c in chosen:
            entry = {"ref": footage.ref(c), "status": "failed", "file": None, "author": c.get("author"),
                     "license": c.get("license"), "note": None}
            result["clips"].append(entry)
            why = _refusal(c, s)            # candidates.json is a file anyone can edit: checked again
            src = (svc.footage or {}).get(c["source"])
            if why or src is None:
                entry["note"] = why or f"{c['source']}: unknown source ({', '.join(svc.footage or {})})"
                continue
            stem = Path(footage.file_name(c)).stem + (f"_{shape}" if shape else "")
            old = _kept(svc, out, _entries(svc, out), c, stem)
            if old:
                entry.update(status="kept", file=old)
                continue
            try:
                got, fit = _fetch(svc, src, c, work, stem, looker, query)
                file, new = _store(svc, out, got, c, query, stem)
            except (FootageError, UserError, OSError, ValueError, RuntimeError) as e:
                entry["note"] = str(e)
                continue
            entry.update(status="fetched" if new else "kept", file=file, note=WIDER if fit else None)
            result["fetched"] += new
    finally:
        svc.projects.remove(work)
    if all(e["status"] == "failed" for e in result["clips"]):
        raise UserError("\n".join(["No clip was downloaded:", *(f"  · {e['ref']}: {e['note']}" for e in result["clips"])]))
    with svc.projects.locked(out):          # with what another run wrote there meanwhile
        folder = _Folder(svc, out)
        records = sorted((r for r in _entries(svc, out) if footage.has_file(r)), key=lambda r: r["file"])
        credits = folder.name_for(footage.CREDITS_FILE)
        svc.projects.write_text(credits, footage.credits_text(records, str(cfg.get("language", "es"))))
        folder.wrote(credits)
        if folder.search is not None and not folder.edited:        # an edited list stays as its owner left it
            folder.save(folder.search)
    return {**result, "credits": credits}


def _entries(svc: Services, out: Path) -> list[dict]:
    try:
        return read_entries(svc, out)
    except Unreadable:
        raise UserError(f"{out / footage.RECORD} cannot be read; it records where the clips of that folder come from, so it "
                        "is not overwritten. Fix its JSON, or use another --out") from None


def _store(svc: Services, out: Path, got: Path, c: dict, query: str, stem: str) -> tuple[str, bool]:
    """Records a finished clip and moves it into `out` under a name nobody uses → (its name, whether it is new: another
    run may have stored the same one meanwhile)."""
    prefix = f"{footage.FOLDER}/" if out.name == footage.FOLDER else ""    # a project's footage/: its way to name them
    with svc.projects.locked(out):
        before = _entries(svc, out)
        old = _kept(svc, out, before, c, stem)
        if old:
            return old, False
        name = free_name(svc, out, got.name, [Path(r["file"]).name for r in before if footage.has_file(r)])
        rec = footage.record(c, prefix + name, svc.projects.file_hash(got), query, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        after = sorted([*before, rec], key=lambda r: str(r.get("file") or ""))
        publish_recorded(svc, got, out / name, lambda: svc.projects.replace_json(out / footage.RECORD, after),
                         lambda: svc.projects.replace_json(out / footage.RECORD, before))
        return name, True


def _kept(svc: Services, out: Path, entries: list[dict], c: dict, stem: str) -> str | None:
    """The file of this same clip already downloaded and recorded in this shape, unchanged since."""
    for r in filter(footage.has_file, entries):
        name = Path(r["file"]).name
        if (r.get("source"), str(r.get("id"))) == (c["source"], c["id"]) and r.get("sha256") \
                and re.fullmatch(re.escape(stem) + r"(_\d+)?", Path(name).stem) \
                and r["sha256"] == svc.projects.file_hash(out / name):
            return name
    return None


def _fetch(svc: Services, src, c: dict, work: Path, stem: str, looker: _Looker | None, query: str) -> tuple[Path, float | None]:
    """The finished clip, in the work folder → (file, fit). Without a shape it is the source's own file, untouched."""
    if looker is None:
        return src.download(c, work / f"{stem}.mp4"), None
    path = src.download(c, work / f"{stem}.raw.mp4")
    focus, fit = looker.place(path, query)
    info = svc.probe.probe(path)
    return svc.encoder.frame_clip(path, info, looker.W, looker.H, work / f"{stem}.mp4", focus, fit), fit


def search_lines(result: dict, language: str = "en") -> list[str]:
    """What `sve broll --query` prints."""
    found = result["candidates"]
    lines = [say("“{query}”: {n} clips found", language, query=result["query"], n=len(found))]
    for c in found:
        title = f" · “{c['title'][:40]}”" if c.get("title") else ""
        lines.append(f"  {' · '.join(_facts(c, language))}{title}")
    lines += [f"  · {translate(n, language)}" for n in result["notes"]]
    folder = str(result["folder"])
    return [*lines, say("Sheet: {file}", language, file=result["sheet"]),
            say("To download: sve broll --out {folder} --pick {ids}", language,
                folder=f'"{folder}"' if " " in folder else folder, ids=",".join(footage.ref(c) for c in found[:2]))]


def pick_lines(result: dict, language: str = "en") -> list[str]:
    """What `sve broll --pick` prints."""
    lines = [say("Downloaded: {n} clips → {folder}", language, n=result["fetched"], folder=result["folder"])]
    for e in result["clips"]:
        if e["status"] == "failed":
            lines.append("  " + say("{ref}: ⚠ not downloaded: {why}", language, ref=e["ref"], why=translate(e["note"], language)))
        elif e["status"] == "kept":
            lines.append("  " + say("{ref}: already there ({file})", language, ref=e["ref"], file=e["file"]))
        else:
            author = footage.short_author(e["author"], footage.CREDIT_AUTHOR_CHARS) or say("unknown author", language)
            lines.append("  " + say("{ref}: {file} — {author}, {license}", language, ref=e["ref"], file=e["file"],
                                    author=author, license=e["license"]))
            if e["note"]:
                lines.append(f"      · {translate(e['note'], language)}")
    return [*lines, say("Record: {record} · for the video's description: {credits}", language,
                        record=result["folder"] / footage.RECORD, credits=result["credits"])]
