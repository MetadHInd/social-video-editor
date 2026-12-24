"""Reading and writing YAML / JSON (UTF-8, human readable)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import yaml

from .atomic import publish, temp_name


def write_whole(path: str | Path, text: str) -> None:
    """Writes a text file all at once: an interrupted write leaves the previous file as it was. A link stays
    a link (the file it points to is replaced) and an existing file keeps its permissions."""
    path = Path(path)
    if path.is_symlink():
        path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    if exists and not os.access(path, os.W_OK):
        raise PermissionError(f"{path} is read-only")          # a replace would silently get around it
    if exists and not os.access(path.parent, os.W_OK):         # no room for a temporary file: in place
        path.write_text(text, encoding="utf-8")
        return
    tmp = temp_name(path)
    try:
        tmp.write_text(text, encoding="utf-8")
        if exists:
            shutil.copymode(path, tmp)
        publish(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path: str | Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, data) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:              # half a letter ("\ud800") that a file brought: written as it came
        text = json.dumps(data, indent=2)
    write_whole(path, text)


def read_yaml(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def write_yaml(path: str | Path, data) -> None:
    write_whole(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
