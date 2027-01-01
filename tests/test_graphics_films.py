"""Scenes of renderer/ shown inside a graphic (domain/graphics/films, adapters/revideo/films)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from social_video_editor.adapters.revideo import bridge, films
from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
from social_video_editor.application.graphic import look_signature
from social_video_editor.domain.graphics import colors, make_scene
from social_video_editor.domain.graphics.films import Film
from social_video_editor.domain.graphics.scene import Scene
from social_video_editor.domain.graphics.theme import build_theme
from social_video_editor.domain.models import PlanError

pytest.importorskip("skia")
requires_chrome = pytest.mark.skipif(bridge.ready() is not None, reason="Chrome is not installed")
DATA = {"steps": ["a = 1\nb = 2", "b = 2\nprint(b)"], "hold": 0.2, "change": 0.4, "size": 24}


class Shown(Scene):
    """A graphic that only shows a film."""
    name, default_dur = "shown", 1.0

    def layout(self) -> None:
        self.film = Film("code", 320, 180, self.dur, DATA)
        self.block = (320, 180)

    def draw(self, cv, t: float) -> None:
        cv.image(self.film.at(t), 40, 40, 320, 180)


@pytest.fixture
def renderer():
    return SkiaGraphicRenderer()


@pytest.fixture
def opened(monkeypatch):
    """The jobs that were asked of Chrome."""
    jobs, real = [], bridge.draw
    monkeypatch.setattr(bridge, "draw", lambda job: jobs.append(job) or real(job))
    return jobs


def scene_of(renderer) -> Shown:
    return Shown({}, renderer.stage(400, 260, build_theme({"decor": {"style": "flat"}, "motion": {"ambient": False, "camera": "none"}})))


@requires_chrome
def test_a_film_is_seen_over_the_place_of_the_graphic(renderer, opened):
    scene = scene_of(renderer)
    empty = Shown({}, scene.st)
    empty.draw = lambda cv, t: None
    with_film, without = renderer.still(scene, 0.1).astype(int), renderer.still(empty, 0.1).astype(int)
    changed = np.abs(with_film - without).max(axis=2) > 8
    assert 20 < changed[40:220, 40:360].sum() < 0.3 * 320 * 180            # the letters; behind them its place is seen
    assert not changed[:36].any() and not changed[:, :36].any()
    assert [len(j.frames) for j in opened] == [27]


@requires_chrome
def test_the_frames_of_a_video_come_from_one_chrome_and_are_always_the_same(renderer, opened):
    first = list(renderer.frames(scene_of(renderer), 30, 30))
    assert len(opened) == 1 and len(set(first)) > 6
    assert first == list(renderer.frames(scene_of(renderer), 30, 30)) == list(SkiaGraphicRenderer().frames(scene_of(renderer), 30, 30))


@requires_chrome
@pytest.mark.parametrize("ask", ["frames", "overlay_frames"])
def test_no_chrome_stays_open_when_the_video_ends_or_is_dropped(renderer, monkeypatch, ask):
    from social_video_editor.adapters.revideo import chrome
    browsers, real = [], chrome.open_page
    monkeypatch.setattr(chrome, "open_page", lambda *a: browsers.append(real(*a)) or browsers[-1])
    scene = scene_of(renderer)
    assert len(list(getattr(renderer, ask)(scene, 30, 10))) == 10
    half = getattr(renderer, ask)(scene, 30, 30)
    next(half)
    half.close()
    assert len(browsers) == 2 and all(b.poll() is not None for b in browsers)


@requires_chrome
def test_going_back_and_past_its_end(renderer):
    store = films.FilmStore(renderer._sk())
    film = Film("code", 320, 180, 1.0, DATA)
    try:
        late = store.get(film.at(0.9)).tobytes()
        early = store.get(film.at(0.0)).tobytes()
        assert early != late and store.get(film.at(7)).tobytes() == late and store.get(film.at(0.0)).tobytes() == early
    finally:
        store.close()


def test_a_film_that_cannot_be_drawn_is_an_error_of_the_plan():
    for bad in ({"width": 0}, {"height": 9000}, {"seconds": 0}, {"seconds": float("nan")}, {"data": {"x": float("nan")}}, {"data": {"x": object()}}):
        with pytest.raises(PlanError):
            Film(**{"scene": "code", "width": 10, "height": 10, "seconds": 1, **bad})


def test_the_same_film_has_the_same_name():
    a, b = Film("code", 10, 10, 1, {"a": 1, "b": "ñ #t=3"}), Film("code", 10, 10, 1, {"b": "ñ #t=3", "a": 1})
    assert a.at(0.5) == b.at(0.5) != a.at(0.6) and a.at(-1) == a.at(0)


def test_the_stage_says_whether_there_are_films_and_the_cached_clip_knows(renderer, monkeypatch):
    monkeypatch.setattr(bridge, "ready", lambda: "no Chrome")
    assert renderer.stage(400, 260, build_theme()).films == ""
    monkeypatch.setattr(bridge, "ready", lambda: None)
    scene = scene_of(renderer)
    assert len(scene.st.films) == 12 and look_signature(scene)["film"] == scene.st.films
    scene.film = None
    assert "film" not in look_signature(scene)


MORPH = {"template": "morph", "items": "Phone; Camera", "times": "0, 0.9", "dur": 2.4}


@pytest.fixture
def small(renderer):
    return renderer.stage(360, 640, build_theme({"motion": {"ambient": False, "camera": "none"}}))


@requires_chrome
def test_a_thing_that_turns_into_another_goes_through_shapes_that_are_neither(renderer, small, opened):
    scene = make_scene(MORPH, small)
    middle = renderer.still(scene, scene.start[1] + scene.long / 2)
    assert [j.scene for j in opened] == ["morph"] and scene.film is scene.films[0]
    assert np.array_equal(middle, renderer.still(scene, scene.start[1] + scene.long / 2))


def off_tint(color: str, ink: str) -> float:
    """How far a color is (OKLab) from the ink and from all that lies between it and white."""
    c, a, white = (np.array(colors.to_oklab(x)[:3]) for x in (color, ink, "#FFFFFF"))
    p = np.clip((c - a) @ (white - a) / max((white - a) @ (white - a), 1e-9), 0, 1)
    return float(np.linalg.norm(a + (white - a) * p - c))


def chroma(color: str) -> float:
    return float(np.hypot(*colors.to_oklab(color)[1:3]))


@requires_chrome
@pytest.mark.parametrize("was, now", [("#C6F432", "#FF4FA3"), ("#C6F432", "#2B6CF6"), ("#C6F432", "#2A2B31"), ("#F4F4F0", "#D2A544"), ("#2A2B31", "#FFFFFF")])
def test_no_piece_of_a_morph_goes_through_a_muddy_color(renderer, small, was, now):
    from social_video_editor.domain.graphics.outlines import Part
    from social_video_editor.domain.graphics.paths import rect
    scene = make_scene(MORPH, small)
    move = scene._travel(Part(rect(-40, -40, 80, 80), was), Part(rect(-30, -30, 60, 60), now), 1.0)
    film, store = Film("morph", 100, 100, 0.8, {"moves": [move]}), films.FilmStore(renderer._sk())
    try:
        frames = [store.get(film.at((k + 0.5) / 30)).toarray(colorType=renderer._sk().kRGBA_8888_ColorType)[50, 50] for k in range(24)]
    finally:
        store.close()
    seen = ["#" + "".join(f"{v:02X}" for v in px[:3]) for px in frames]
    assert (seen[0], seen[-1]) == (was, now) and all(px[3] == 255 for px in frames)
    assert max(min(off_tint(c, was), off_tint(c, now)) for c in seen) < 0.03, seen
    lively = [chroma(c) for c in (was, now) if chroma(c) > 0.1]
    if len(lively) == 2:
        assert min(map(chroma, seen)) > 0.35 * min(lively), seen


def test_the_light_of_a_morph_keeps_its_color_while_it_changes(small):
    scene = make_scene(MORPH, small)
    a, b = scene.tones[:2]
    tones = [scene._tone(1, k / 20) for k in range(21)]
    assert (tones[0], tones[-1]) == (a, b)
    assert min(map(chroma, tones)) > 0.5 * min(chroma(a), chroma(b)) > 0.05          # (a screen has no cyan as lively as its blue)


def test_without_chrome_a_morph_is_drawn_at_the_same_seconds(renderer, small, opened, monkeypatch):
    before = make_scene(MORPH, small).start
    monkeypatch.setattr(films.bridge, "ready", lambda: "no Chrome")
    st = renderer.stage(360, 640, small.theme)
    scene = make_scene(MORPH, st)
    assert st.films == "" and scene.films == [] and scene.start == before
    a, b, c = (renderer.still(scene, t).astype(int) for t in (0.5, scene.start[1] + scene.long * 0.4, 2.2))
    assert np.abs(a - b).max() > 100 and np.abs(b - c).max() > 100 and opened == []


@requires_chrome
def test_a_film_is_drawn_with_the_letters_it_brings(renderer):
    path = renderer.stage(400, 260, build_theme({})).font_file("mono")
    if path is None:
        pytest.skip("no file for these letters here")
    store = films.FilmStore(pytest.importorskip("skia"))
    try:
        assert store.get(Film("code", 320, 180, 0.2, DATA, {"Mono": path}).at(0.0)).width() == 320
    finally:
        store.close()


def test_a_scene_can_be_written_with_the_letters_of_the_theme(renderer, tmp_path):
    st = renderer.stage(400, 260, build_theme({}))
    path = st.font_file("display")
    assert path is None or Path(path).is_file()
    if path:
        own = tmp_path / "own.ttf"
        own.write_bytes(Path(path).read_bytes())
        assert renderer.stage(400, 260, build_theme({"fonts": {"display": str(own)}})).font_file("display") == str(own)
        assert Film("code", 320, 180, 1.0, DATA, {"Own": str(own)}).at(0) != Film("code", 320, 180, 1.0, DATA).at(0)
