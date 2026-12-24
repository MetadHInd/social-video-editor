"""JSON and YAML files are written all at once (adapters/files/jsonio.py)."""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from social_video_editor.adapters.files.jsonio import read_json, read_yaml, write_json, write_yaml


@pytest.mark.parametrize("write, read", [(write_json, read_json), (write_yaml, read_yaml)])
def test_an_interrupted_write_keeps_the_previous_file(tmp_path, monkeypatch, write, read):
    path = tmp_path / "d" / "a.json"
    write(path, {"words": ["good"]})
    plain = Path.write_text

    def cut(self, text, *args, **kw):
        plain(self, text[:5], *args, **kw)
        raise KeyboardInterrupt

    monkeypatch.setattr(Path, "write_text", cut)
    with pytest.raises(KeyboardInterrupt):
        write(path, {"words": ["new"] * 50})
    monkeypatch.undo()
    assert read(path) == {"words": ["good"]} and [p.name for p in path.parent.iterdir()] == ["a.json"]
    write(path, {"words": ["new"]})
    assert read(path) == {"words": ["new"]} and [p.name for p in path.parent.iterdir()] == ["a.json"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions and links")
def test_permissions_and_links_are_kept(tmp_path):
    real, link = tmp_path / "data" / "real.json", tmp_path / "link.json"
    write_json(real, 1)
    plain = tmp_path / "plain"
    plain.write_text("")
    assert real.stat().st_mode == plain.stat().st_mode              # a new file: the usual permissions
    real.chmod(0o640)
    link.symlink_to(real)
    write_json(link, 2)
    assert link.is_symlink() and read_json(real) == 2 and stat.S_IMODE(real.stat().st_mode) == 0o640
    if os.geteuid():
        real.chmod(0o440)
        with pytest.raises(PermissionError):
            write_json(real, 3)
        assert read_json(real) == 2
