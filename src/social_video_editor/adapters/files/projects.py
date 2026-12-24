"""Projects on disk: project.yaml (or legacy proyecto.yaml), plan.json, version folders, outputs."""
from __future__ import annotations

import hashlib
import itertools
import os
import shutil
import tempfile
import time
from pathlib import Path

from ...domain.config import labels
from ...domain.models import Project, UserError
from ...log import log
from . import legacy_es
from .atomic import publish, temp_name
from .jsonio import read_json, read_yaml, write_json, write_yaml
from .lock import folder_lock
from .recipes import YamlRecipeRepository
from .workspace import subdir, subdirs, workspace

RENAME_ATTEMPTS = 3          # mark_failed: tries of the rename, RENAME_RETRY_SECONDS apart
RENAME_RETRY_SECONDS = 0.3
MUSIC_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")


class YamlProjectRepository:
    def __init__(self, recipes: YamlRecipeRepository):
        self.recipes = recipes

    # ── projects ─────────────────────────────────────────────────────────────
    def resolve(self, name_or_path: str) -> Path:
        """A path, or the name of a project inside <workspace>/projects (or legacy proyectos/)."""
        p = Path(name_or_path)
        if not p.exists():
            for d in subdirs("projects"):
                if (d / name_or_path).exists():
                    return d / name_or_path
        return p

    def project_file(self, folder: Path) -> Path | None:
        for name in ("project.yaml", legacy_es.FILES["project.yaml"]):
            if (folder / name).exists():
                return folder / name
        return None

    def load(self, folder: str | Path) -> Project:
        d = Path(folder).expanduser().resolve()
        f = self.project_file(d)
        if f is None:
            raise UserError(f"Missing {d / 'project.yaml'}. Create one with: sve new {d.name}")
        data = legacy_es.project(read_yaml(f))
        recipe = legacy_es.recipe_name(data.get("recipe", "base"))
        settings = data.get("settings") or {}
        sources = []
        for s in data.get("sources", []):
            s = {"path": s} if isinstance(s, str) else dict(s)
            path = Path(s["path"]).expanduser()
            beside = d / path                       # a relative path is read from the project's folder, then from here
            s["path"] = str(beside.resolve() if not path.is_absolute() and beside.exists() else path)
            if not Path(s["path"]).exists():
                raise UserError(f"Source not found: {s['path']}")
            sources.append(s)
        project = Project(dir=d, name=data.get("name", d.name), recipe=recipe, sources=sources,
                          settings=settings, cfg=self.recipes.load(recipe, settings), file=f)
        project.cache.mkdir(exist_ok=True)
        return project

    def create(self, name: str, recipe: str, sources: list[str]) -> Path:
        d = subdir("projects") / name
        d.mkdir(parents=True, exist_ok=True)
        data = {"name": name, "recipe": legacy_es.recipe_name(recipe),
                "sources": [{"path": str(Path(f).expanduser().resolve())} for f in sources], "settings": {}}
        write_yaml(d / "project.yaml", data)
        return d / "project.yaml"

    # ── plan ─────────────────────────────────────────────────────────────────
    def load_plan(self, project: Project) -> dict | None:
        if not project.plan_path.exists():
            return None
        return legacy_es.plan(read_json(project.plan_path))

    def save_plan(self, project: Project, plan: dict) -> Path:
        """Writes plan.json; an existing one is kept as plan_previous.json."""
        if project.plan_path.exists():
            shutil.copy(project.plan_path, project.dir / "plan_previous.json")
        write_json(project.plan_path, plan)
        return project.plan_path

    # ── version folders ──────────────────────────────────────────────────────
    def new_version(self, project: Project) -> Path:
        n = 1
        while (project.dir / f"v{n}").exists():
            n += 1
        d = project.dir / f"v{n}"
        d.mkdir()
        return d

    def variant_folder(self, project: Project, suffix: str) -> Path:
        """Variant of the latest version with the same number: v3 → v3SinMusica / v3NoMusic, v3Youtube…

        If it already exists a counter is added (v3SinMusica_2) so nothing is overwritten.
        """
        base = self.last_version(project)
        n = int(base.name[1:]) if base else 1
        d = project.dir / f"v{n}{suffix}"
        k = 2
        while d.exists():
            d = project.dir / f"v{n}{suffix}_{k}"
            k += 1
        d.mkdir()
        return d

    def last_version(self, project: Project) -> Path | None:
        """Latest main version (v1, v2…); variants do not count."""
        vs = sorted((p for p in project.dir.glob("v*") if p.is_dir() and p.name[1:].isdigit()),
                    key=lambda p: int(p.name[1:]))
        return vs[-1] if vs else None

    def versions(self, project: Project) -> list[Path]:
        """Every version folder (v1, v2, v2SinMusica, v3_failed…) sorted by number, then name."""
        def key(p: Path):
            digits = "".join(itertools.takewhile(str.isdigit, p.name[1:]))
            return (int(digits), p.name) if digits else (-1, p.name)
        return sorted((p for p in project.dir.glob("v*") if p.is_dir() and p.name[1:2].isdigit()), key=key)

    def latest_rendered(self, folder: str | Path) -> Path | None:
        """The most recently rendered version folder, draft and variants included (v3Borrador, v2NoMusic…).

        Failed renders (v3_failed / v3_fallida) are skipped; a folder with a video beats one without.
        Order: the version number, then when its summary (or its video) was written: a draft rendered
        after v3 is v3Borrador (same number), and a later final render is v4."""
        failed = tuple(lb["failed"] for lb in (labels("es"), labels("en")))

        def has_video(p: Path) -> bool:
            return any(not v.name.startswith("_") for v in p.glob("*.mp4"))

        def written(p: Path) -> float:
            for f in (p / "summary.json", p / legacy_es.FILES["summary.json"], *sorted(p.glob("*.mp4"))):
                if f.exists():
                    return f.stat().st_mtime
            return p.stat().st_mtime

        def number(p: Path) -> int:
            return int("".join(itertools.takewhile(str.isdigit, p.name[1:])))

        vs = [p for p in Path(folder).glob("v*") if p.is_dir() and p.name[1:2].isdigit()
              and not any(f in p.name for f in failed)]
        if not vs:
            return None
        return max(vs, key=lambda p: (has_video(p), number(p), written(p), p.name))

    def load_version(self, folder: str | Path, version: str | None = None) -> dict:
        """A rendered version, read only: {"dir", "name", "video", "summary", "plan", "config", "stems"}.

        version=None → the latest rendered version, draft or variant included (`latest_rendered`). Legacy Spanish files (resumen.json, plan_usado.json,
        config_usada.json) are translated; the config is completed with the base recipe defaults.
        Missing files give empty dicts; "stems" maps original/music/sfx to the wavs that exist.
        """
        d = Path(folder)
        vdir = d / version if version else (self.latest_rendered(d) or d / "v1")
        if not vdir.is_dir():
            raise UserError(f"Version folder not found: {vdir}")

        def read(name: str) -> dict:
            for n in (name, legacy_es.FILES.get(name)):
                if n and (vdir / n).exists():
                    return read_json(vdir / n) or {}
            return {}

        summary = legacy_es.summary(read("summary.json"))
        config = self.recipes.load("base", read("config_used.json"))
        video = vdir / summary["video"] if summary.get("video") else None
        if video is None or not video.exists():
            mp4 = sorted(p for p in vdir.glob("*.mp4") if not p.name.startswith("_"))
            video = mp4[0] if mp4 else None
        stems = {k: vdir / "stems" / f"{k}.wav" for k in ("original", "music", "sfx")
                 if (vdir / "stems" / f"{k}.wav").exists()}
        return {"dir": vdir, "name": vdir.name, "video": video, "summary": summary,
                "plan": legacy_es.plan(read("plan_used.json")), "config": config, "stems": stems}

    def mark_failed(self, folder: Path, suffix: str) -> Path:
        """Renames a version folder whose render failed (v3 → v3_failed, or v3_failed_2… when taken).

        Runs inside an exception handler, so it never raises: on Windows a file still open (antivirus,
        a player, an FFmpeg that is exiting) blocks the rename for a moment, so it is retried; if it
        still fails the folder keeps its name and that folder is returned."""
        folder = Path(folder)
        failed = folder.with_name(folder.name + suffix)
        k = 2
        while failed.exists():
            failed = folder.with_name(f"{folder.name}{suffix}_{k}")
            k += 1
        for attempt in range(RENAME_ATTEMPTS):
            try:
                os.replace(folder, failed)
                return failed
            except PermissionError as e:
                if attempt + 1 < RENAME_ATTEMPTS:
                    time.sleep(RENAME_RETRY_SECONDS)
                    continue
                log(f"Warning: could not rename {folder.name} to {failed.name} ({e}); it keeps its name.")
            except OSError as e:
                log(f"Warning: could not rename {folder.name} to {failed.name} ({e}); it keeps its name.")
                break
        return folder

    # ── outputs ──────────────────────────────────────────────────────────────
    def write_json(self, path: Path, data) -> None:
        write_json(path, data)

    def read_json(self, path: Path):
        """A JSON output (products.json, check.json…) or None if it is missing or unreadable."""
        try:
            return read_json(path) if Path(path).is_file() else None
        except (OSError, ValueError):
            return None

    def read_plan(self, path: Path) -> dict | None:
        """A plan file by the names of today (its keys may be in Spanish); None when it cannot be read as a plan."""
        data = self.read_json(path)
        if not isinstance(data, dict):
            return None
        data = legacy_es.plan(data)
        lists = [data.get(k) for k in ("shots", "cutaways")]
        return data if all(x is None or isinstance(x, list) for x in lists) else None

    def load_summary(self, folder: Path) -> dict | None:
        """summary.json of a version folder (legacy resumen.json is translated)."""
        for name in ("summary.json", legacy_es.FILES["summary.json"]):
            data = self.read_json(Path(folder) / name)
            if isinstance(data, dict):
                return legacy_es.summary(data)
        return None

    def translate_summary(self, data):
        """A summary read from any file, legacy Spanish keys → English (not a dict: as it is)."""
        return legacy_es.summary(data) if isinstance(data, dict) else data

    def folder_problem(self, folder: Path) -> str | None:
        """Why nothing can be written in `folder` (which may not exist yet), or None. Creates nothing."""
        folder = Path(folder)
        if folder.exists() and not folder.is_dir():
            return f"{folder} is a file, not a folder"
        there = next(p for p in (folder, *folder.absolute().parents) if p.exists())
        if not there.is_dir():
            return f"{there} is a file, not a folder"
        return None if os.access(there, os.W_OK | os.X_OK) else f"{there} is read-only"

    def write_text(self, path: Path, text: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")

    def read_text(self, path: Path) -> str | None:
        """A text file (UTF-8, a BOM is dropped) or None if it is missing or unreadable."""
        try:
            return Path(path).read_text(encoding="utf-8-sig") if Path(path).is_file() else None
        except (OSError, UnicodeDecodeError):
            return None

    def exists(self, path: Path) -> bool:
        return Path(path).exists()

    def is_there(self, path: Path) -> bool:
        """Whether the disk has something under that name, a link whose target is missing included. The disk is
        asked, so capitals and the form of the accents count only where they do for it."""
        return os.path.lexists(path)

    def is_gone(self, path: Path, folder: Path) -> bool:
        """Whether it is certain that `folder` no longer has this file. Not certain: something is there under
        its name, or a link is on the way (what it leads to may be on a disk that is not connected)."""
        path, folder = Path(path), Path(folder)
        try:
            steps = [folder, *(folder.joinpath(*path.relative_to(folder).parts[:n + 1])
                               for n in range(len(path.relative_to(folder).parts) - 1))]
            if not folder.is_dir() or any(p.is_symlink() for p in steps):
                return False
            path.lstat()
        except FileNotFoundError:
            return True
        except (OSError, ValueError):
            return False
        return False

    def delete_file(self, path: Path) -> None:
        """Deletes one file; OSError when it cannot be (it is locked, open on Windows, in a read-only folder…)."""
        Path(path).unlink(missing_ok=True)

    def locked(self, folder: Path):
        """`with`: no other process changes the records of `folder` meanwhile (adapters/files/lock.py)."""
        return folder_lock(Path(folder))

    def file_size(self, path: Path) -> int:
        """Bytes of a file, or of everything inside a folder; 0 when it does not exist."""
        path = Path(path)
        if path.is_dir():
            return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
        return path.stat().st_size if path.is_file() else 0

    def is_plain_file(self, path: Path, folder: Path) -> bool:
        """A regular file really inside `folder`: neither it, nor `folder`, nor anything between them is a link."""
        path, folder = Path(path), Path(folder)
        try:
            steps = [folder, *(folder.joinpath(*path.relative_to(folder).parts[:n + 1])
                               for n in range(len(path.relative_to(folder).parts)))]
            return ".." not in path.parts and path.is_file() and not any(p.is_symlink() for p in steps) \
                and path.resolve().is_relative_to(folder.resolve())
        except (OSError, ValueError):
            return False

    def named_paths(self, project: Project, names: list[str]) -> list[Path]:
        """What of `names` (any texts) exists on disk, as real paths: absolute, or relative to the project,
        the current folder or the workspace; links followed."""
        bases = list(dict.fromkeys([Path(project.dir), Path.cwd(), workspace()]))
        found: dict[Path, None] = {}
        for name in dict.fromkeys(t for n in names for t in (n, n.replace("\\", "/"))):
            if not name.strip() or len(name) > 1024 or "\n" in name or "\0" in name:
                continue
            try:
                p = Path(name).expanduser()
                for q in [p] if p.is_absolute() else [b / p for b in bases]:
                    if q.exists():
                        found[q.resolve()] = None
            except (OSError, RuntimeError, ValueError):     # a sentence, "~nobody"…: not a path
                continue
        return list(found)

    def leads_to(self, project: Project, named: Path, file: str) -> bool:
        """Whether a path the project names is a file of it (relative to the project), or the folder that
        holds it (footage/, a folder inside it, or the project's own folder)."""
        target = Path(project.dir) / file
        if self.same_file(named, target):
            return True
        try:
            if not named.is_dir():
                return False
            inside: list[Path] = []         # the folders from the file up to the project's
            for folder in target.resolve().parents:
                inside.append(folder)
                if self.same_file(folder, project.dir):
                    break
            else:
                inside = inside[:1]         # it is somewhere else: only the folder that holds it
            return any(self.same_file(named, folder) for folder in inside)     # asked to the disk: capitals, accents
        except (OSError, RuntimeError, ValueError):
            return True                     # cannot tell: it does

    def links_in(self, folder: Path) -> list[Path]:
        """What the links inside a folder, at any depth, lead to (what exists of it), as real paths."""
        found: dict[Path, None] = {}
        for base, dirs, files in os.walk(folder):
            for p in (Path(base) / n for n in (*dirs, *files)):
                try:
                    if p.is_symlink() and p.exists():
                        found[p.resolve()] = None
                except (OSError, RuntimeError):
                    continue
        return list(found)

    def project_data(self, project: Project) -> dict:
        """The project's file as it is written: any key, known to the engine or not."""
        data = read_yaml(project.file) if project.file else {}
        return data if isinstance(data, dict) else {}

    def used_plans(self, project: Project) -> dict[str, dict | None]:
        """The plan each rendered version was made with: {"v3/plan_used.json": plan, or None when it cannot be
        read}. Any folder of the project that has one counts, whatever its name (v3NoMusic, a renamed one)."""
        names = ("plan_used.json", legacy_es.FILES["plan_used.json"])
        paths = [Path(project.dir) / d / n for d in sorted(self.names_in(project.dir)) for n in names]
        found = {p: self.read_json(p) for p in paths if self.is_there(p)}
        return {f"{p.parent.name}/{p.name}": data if isinstance(data, dict) else None for p, data in found.items()}

    def replace_json(self, path: Path, data) -> None:
        """Writes a JSON whole or not at all: an interruption never leaves half of a record. Through a link,
        the file it leads to is the one replaced."""
        path = Path(os.path.realpath(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = temp_name(path)
        try:
            write_json(tmp, data)
            publish(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    def temp_folder(self, parent: Path) -> Path:
        """A new, empty folder inside `parent` that nobody else has (to be removed with `remove`)."""
        Path(parent).mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=".sve_", dir=parent))

    def make_folder(self, path: Path) -> None:
        Path(path).mkdir(parents=True, exist_ok=True)

    def is_folder(self, path: Path) -> bool:
        return Path(path).is_dir()

    def names_in(self, folder: Path) -> set[str]:
        """The name of everything directly inside `folder` (broken links too); empty when it is missing."""
        return {p.name for p in Path(folder).iterdir()} if Path(folder).is_dir() else set()

    def move_new(self, src: Path, dst: Path) -> Path:
        """Moves a file to a name nobody uses; FileExistsError instead of replacing anything."""
        src, dst = Path(src), Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, dst)               # fails when dst exists, in one step
        except FileExistsError:
            raise
        except OSError:                     # a disk without hard links
            if os.path.lexists(dst):
                raise FileExistsError(f"{dst} already exists") from None
            os.rename(src, dst)
            return dst
        src.unlink()
        return dst

    def rendered_version(self, folder: Path) -> Path | None:
        """The version folder of a project (v3, v3Draft…) that `folder` is or is inside of; None otherwise."""
        marks = [n for name in ("summary.json", "plan_used.json", "config_used.json")
                 for n in (name, legacy_es.FILES.get(name)) if n]
        for d in (Path(folder), *Path(folder).parents):
            version = d.name[:1] == "v" and d.name[1:2].isdigit()
            if any((d / m).exists() for m in marks) or (version and self.project_file(d.parent) is not None):
                return d
        return None

    def same_file(self, a: Path, b: Path) -> bool:
        try:
            return os.path.samefile(a, b)
        except (OSError, ValueError):       # missing, or a name no file can have
            return False

    def file_hash(self, path: Path) -> str | None:
        """SHA-256 of a file's content, None if it is not a file."""
        path = Path(path)
        if not path.is_file():
            return None
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        return digest.hexdigest()

    # ── script ───────────────────────────────────────────────────────────────
    def read_script(self, project: Project) -> tuple[str, str]:
        """(file name, text) of the narration script: settings script.file (default script.md, or the
        legacy guion.md), relative to the project folder."""
        name = str((project.cfg.get("script") or {}).get("file") or "script.md")
        tried = [name] + ([legacy_es.FILES["script.md"]] if name == "script.md" else [])
        for n in tried:
            p = Path(n).expanduser()
            p = p if p.is_absolute() else project.dir / p
            if p.is_file():
                return p.name, p.read_text(encoding="utf-8-sig")
        raise UserError(f"Missing the script: {project.dir / name}. Write what is said, one or more sentences per "
                        "line, and cues such as [bars data=\"A:1, B:2\"] between them (docs/PLAN_FORMAT.md).")

    def translate_cue(self, spec: dict) -> dict:
        return legacy_es.cue(spec)

    def remove(self, path: Path) -> None:
        """Deletes a temporary file or folder. A file another program keeps open (Windows) is left in
        place with a warning: a leftover temporary file must not fail a finished render."""
        path = Path(path)
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            return
        try:
            path.unlink(missing_ok=True)
        except PermissionError as e:
            log(f"Warning: could not delete {path.name} ({e}); delete it later by hand.")

    def clear_files(self, folder: Path, pattern: str) -> None:
        folder = Path(folder)
        if folder.is_dir():
            for p in folder.glob(pattern):
                if p.is_file():
                    try:
                        p.unlink()
                    except PermissionError as e:       # open in another program (Windows)
                        log(f"Warning: could not delete {p.name} ({e}); it is left in place.")

    def list_files(self, folder: Path) -> list[Path]:
        folder = Path(folder)
        return sorted(p for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []

    # ── music ────────────────────────────────────────────────────────────────
    def music_dir(self) -> Path:
        return subdir("music")

    def find_music(self, music_cfg: dict, project_dir: Path) -> Path | None:
        """music.file (relative to the project or the workspace); none/false = no music;
        otherwise the first track of music.folder (default <workspace>/music)."""
        f = music_cfg.get("file")
        if f in (False, "none"):
            return None
        if f:
            p = Path(f).expanduser()
            if not p.is_absolute():
                p = (project_dir / p) if (project_dir / p).exists() else workspace() / p
            if not p.exists():
                raise UserError(f"Music not found: {p}")
            return p
        folder = workspace() / music_cfg["folder"] if music_cfg.get("folder") else self.music_dir()
        tracks = sorted(p for p in folder.glob("*") if p.suffix.lower() in MUSIC_EXT) if folder.exists() else []
        return tracks[0] if tracks else None

    def find_playlist(self, music_cfg: dict, project_dir: Path) -> list[Path]:
        """music.playlist: a list of tracks and/or folders (a folder = its audio files sorted by
        name), or one folder. Relative entries are looked up in the project folder, then in the
        workspace music folder, then in the workspace. [] when there is no playlist."""
        entries = music_cfg.get("playlist")
        if not entries or music_cfg.get("file") in (False, "none"):
            return []
        if isinstance(entries, (str, Path)):
            entries = [entries]
        out: list[Path] = []
        for e in entries:
            p = Path(str(e)).expanduser()
            if not p.is_absolute():
                for base in (project_dir, self.music_dir(), workspace()):
                    if (base / p).exists():
                        p = base / p
                        break
                else:
                    raise UserError(f"Playlist entry not found: {e}")
            if p.is_dir():
                out += sorted((f for f in p.iterdir() if f.is_file() and f.suffix.lower() in MUSIC_EXT),
                              key=lambda f: f.name.lower())
            elif p.exists():
                out.append(p)
            else:
                raise UserError(f"Playlist entry not found: {p}")
        if not out:
            raise UserError("music.playlist has no audio files")
        return out
