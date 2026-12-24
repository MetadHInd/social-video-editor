"""Scenes of renderer/ shown inside a graphic (domain/graphics/films, adapters/revideo/films)."""
from __future__ import annotations

import numpy as np
import pytest

from social_video_editor.adapters.revideo import bridge, films
from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
from social_video_editor.application.graphic import look_signature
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
