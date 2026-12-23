"""Where the relative paths of a project's sources are read from."""
from social_video_editor.container import build_services


def test_relative_sources_are_read_from_the_project_then_from_the_current_folder(tmp_path, monkeypatch):
    project, here = tmp_path / "work" / "talk", tmp_path / "here"
    for folder in (project / "voice", tmp_path / "work" / "raw", here):
        folder.mkdir(parents=True)
    for f in (project / "voice" / "a.m4a", tmp_path / "work" / "raw" / "b.m4a", here / "c.m4a", here / "voice.m4a"):
        f.write_bytes(b"x")
    (project / "voice.m4a").write_bytes(b"y")
    (project / "project.yaml").write_text("recipe: base\nsources: [voice/a.m4a, ../raw/b.m4a, c.m4a, voice.m4a]\n", encoding="utf-8")
    monkeypatch.setenv("SVE_WORKSPACE", str(tmp_path))
    monkeypatch.chdir(here)
    paths = [s["path"] for s in build_services().projects.load(project).sources]
    assert paths == [str((project / "voice" / "a.m4a").resolve()), str((tmp_path / "work" / "raw" / "b.m4a").resolve()),
                     "c.m4a", str((project / "voice.m4a").resolve())]
