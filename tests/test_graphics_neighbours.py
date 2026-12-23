"""What a template may ask about its neighbours (`around`, `before`), and `entrance` for a scene that never
settles. Synthetic timeline pieces and a graphics fake that draws nothing."""
from __future__ import annotations

from types import SimpleNamespace as Fake

import pytest

from social_video_editor.adapters.files.cache import JsonCacheStore
from social_video_editor.application import view
from social_video_editor.application.cutaways import (arrange, entrance_of, graphic_specs, place_cutaways, render_cutaways,
                                                      seen_at, shown_by)
from social_video_editor.application.graphic import build_scene, with_neighbours
from social_video_editor.application.render import ShotRenderer
from social_video_editor.domain.cutaways import Cutaway
from social_video_editor.domain.graphics import TEMPLATES, Stage, build_theme, make_scene, template
from social_video_editor.domain.graphics.scene import Scene
from social_video_editor.domain.pieces import Sequence
from social_video_editor.domain.timeline import compute_timeline

FACE, NO_FACE = {"face": {"ratio": 0.9}}, {"face": None}
VIDEO = {"width": 1080, "height": 1920, "has_audio": True}


@pytest.fixture
def curious():
    before = dict(TEMPLATES)

    @template("curious")
    class Curious(Scene):
        neighbours = True

        def layout(self):
            self.settle = self.dur
            self.entrance = 2.0 if self.spec["around"][0] == "presenter" else 0.6

        def draw(self, cv, t): ...

        def leaves(self):
            return {"place": self.spec.get("place", "room")}

    yield Curious
    TEMPLATES.clear(), TEMPLATES.update(before)


class Graphics:
    """Lays graphics out as the renderer does and draws nothing."""

    def ready(self):
        return None

    def stage(self, W, H, theme, language):
        return Stage(W, H, theme)

    def frames(self, scene, fps, n):
        return iter(())

    overlay_frames = frames


class Encoder:
    def encode_frames(self, frames, n, W, H, fps, path, *a, **k):
        return path

    encode_overlay = encode_frames


@pytest.fixture
def svc():
    return Fake(graphics=Graphics(), encoder=Encoder(), packs=None, cache=JsonCacheStore(),
                projects=Fake(exists=lambda p: False, read_json=lambda p: None), probe=None)


def clip(source=0, start=0.0, end=4.0):
    return Fake(kind="clip", source_window=lambda: (source, start, end, 1.0), dependencies=set)


def drawn(kind, *seen):
    return Fake(kind=kind, source_window=lambda: None, dependencies=lambda: set(seen))


class Line(list):
    total = property(lambda self: self[-1].out_end)


def line(*pieces, each=4.0):
    return Line(Fake(piece=p, out_start=i * each, out_end=(i + 1) * each) for i, p in enumerate(pieces))


def timeline(cfg, *shots):
    return compute_timeline(Sequence.from_plan({"shots": list(shots)}), cfg)


def video(seconds, source=0):
    return {"source": source, "start": 0.0, "end": float(seconds), "transition": "cut"}


def graphic(**keys):
    return {"type": "graphic", "template": "curious", "transition": "cut", "dur": 3.0, **keys}


def test_only_a_template_that_asks_is_told(curious):
    spec = {"template": "title", "text": "Hello"}
    assert with_neighbours(spec, ("presenter", None), {"place": "street"}) is spec
    told = with_neighbours({"template": "curious"}, ("presenter", None), {"place": "street"})
    assert told["around"] == ["presenter", ""] and told["before"] == {"place": "street"}
    assert "before" not in with_neighbours({"template": "curious"}, (None, None), {})


def test_what_the_plan_says_wins(curious):
    told = with_neighbours({"template": "curious", "around": ["clip", "clip"]}, ("presenter", "presenter"))
    assert told["around"] == ["clip", "clip"]


def test_a_shot_shows_the_presenter_when_a_face_was_found():
    infos = [VIDEO, VIDEO]
    assert shown_by(clip(0), infos, [FACE, NO_FACE]) == "presenter"
    assert shown_by(clip(1), infos, [FACE, NO_FACE]) == "clip"
    assert shown_by(clip(0), infos, None) == "clip"
    assert shown_by(drawn("graphic"), infos, None) == "graphic"
    assert shown_by(drawn("collage"), infos, None) == "photo"


def test_without_a_search_for_faces_speech_decides_and_sound_alone_is_nobody():
    talks, quiet = {"voice": {"segments": [[0, 4]]}}, {"voice": {"segments": []}}
    assert shown_by(clip(), [VIDEO], [talks]) == "presenter"
    assert shown_by(clip(), [VIDEO], [quiet]) == "clip"
    assert shown_by(clip(), [{"has_audio": True}], [talks]) == "clip"


def test_what_is_seen_around_a_cutaway():
    tl, infos, faces = line(clip()), [VIDEO], [FACE]
    placed = [Cutaway(0, "graphic", {}, 0.0, 1.5), Cutaway(1, "broll", {"file": "a.mp4"}, 1.5, 2.5),
              Cutaway(2, "graphic", {}, 2.5, 3.0, overlay=True)]
    seen = [seen_at(t, tl, placed, infos, faces) for t in (-0.05, 1.0, 2.0, 2.7, 4.0)]
    assert seen == [None, "graphic", "clip", "presenter", None]                  # an overlay hides nobody


def test_a_broll_without_a_clip_yet_hides_nobody():
    placed = [Cutaway(0, "graphic", {}, 0.0, 1.5), Cutaway(1, "broll", {"query": "a street"}, 1.5, 2.5)]
    assert seen_at(1.55, line(clip()), placed, [VIDEO], [FACE]) == "presenter"


def test_the_face_counts_in_a_window_and_in_a_photo_of_the_shot():
    tl = line(clip(), drawn("polaroid", 0), drawn("graphic"))
    assert seen_at(5.0, tl, [], [VIDEO], [FACE]) == "presenter"
    assert seen_at(5.0, tl, [], [VIDEO], [NO_FACE]) == "photo"
    assert seen_at(9.0, tl, [Cutaway(0, "photo", {}, 8.0, 10.0, pip=True)], [VIDEO], [FACE]) == "presenter"


def test_an_overlay_is_told_what_came_before_it_not_after(curious, svc, cfg):
    tl = timeline(cfg, video(30))
    placed = [Cutaway(0, "graphic", {"template": "curious"}, 1.0, 3.0, overlay=True),
              Cutaway(1, "graphic", {"template": "curious", "place": "street"}, 5.0, 8.0),
              Cutaway(2, "graphic", {"template": "curious"}, 6.0, 7.0, overlay=True),
              Cutaway(3, "graphic", {"template": "curious", "place": "roof"}, 20.0, 23.0),
              Cutaway(4, "graphic", {"template": "curious"}, 8.0, 9.0, overlay=True)]
    specs = graphic_specs(svc, cfg, tl, placed, 1080, 1920, [VIDEO], [FACE])[1]
    assert "before" not in specs[0] and "before" not in specs[1]
    assert specs[2]["before"] == {"place": "street"} == specs[3]["before"]
    assert specs[0]["around"] == ["presenter", "presenter"] and specs[2]["around"] == ["graphic", "graphic"]
    assert specs[4]["around"] == ["presenter", "presenter"]          # what it is laid on, not the graphic that just left


def test_shots_and_cutaways_know_of_each_other(curious, svc, cfg):
    tl = timeline(cfg, graphic(place="street"), video(6), graphic())
    placed = [Cutaway(0, "graphic", {"template": "curious", "place": "roof"}, 3.0, 5.0),
              Cutaway(1, "photo", {"file": "a.jpg"}, 7.0, 9.0)]
    shots, cuts = graphic_specs(svc, cfg, tl, placed, 1080, 1920, [VIDEO], [FACE])
    assert shots[0]["around"] == ["", "graphic"] and "before" not in shots[0]
    assert cuts[0]["around"] == ["graphic", "presenter"] and cuts[0]["before"] == {"place": "street"}
    assert shots[2]["around"] == ["photo", ""] and shots[2]["before"] == {"place": "roof"}


def test_a_graphic_that_leaves_nothing_said_does_not_erase_what_was(curious, svc, cfg):
    tl = timeline(cfg, graphic(place="street"), graphic(template="title", text="Hello"), graphic())
    shots, _ = graphic_specs(svc, cfg, tl, [], 1080, 1920, [], [])
    assert shots[2]["before"] == {"place": "street"} and "around" not in shots[1]


def test_a_cutaway_is_measured_with_its_real_neighbours(curious, svc, cfg):
    tl, plan = timeline(cfg, video(12)), {"cutaways": [{"type": "graphic", "template": "curious", "start": 2.0, "seconds": 1.0}]}
    unknown = place_cutaways(svc, cfg, plan, tl, 1080, 1920)[0][0]
    real = place_cutaways(svc, cfg, plan, tl, 1080, 1920, infos=[VIDEO], analyses=[FACE])[0][0]
    assert (real.end - real.start) - (unknown.end - unknown.start) == pytest.approx(1.4, abs=0.05)


def test_a_scene_always_finds_what_is_around_it(curious, svc):
    for spec, around in (({}, ["", ""]), ({"around": "clip, photo"}, ["clip", "photo"]), ({"around": ["Clip"]}, ["clip", ""])):
        assert build_scene(svc, {}, {"template": "curious", **spec}, 1080, 1920).spec["around"] == around
    assert entrance_of(svc, {}, 1080, 1920)({"type": "graphic", "template": "curious"}) == 0.6


def _built(monkeypatch, module):
    """The specs `module` builds its scenes with, in order."""
    from social_video_editor.application import cutaways, render

    seen, build = [], build_scene
    target = {"cutaways": cutaways, "render": render}[module]
    monkeypatch.setattr(target, "build_scene", lambda svc, cfg, spec, *a: seen.append(spec) or build(svc, cfg, spec, *a))
    return seen


def test_the_shots_are_drawn_with_what_they_are_told(curious, svc, cfg, tmp_path, monkeypatch):
    def segment(place):
        tl = timeline(cfg, graphic(place=place), video(4), graphic())
        shots = ShotRenderer(svc, cfg, [VIDEO], [FACE], tl, 1080, 1920, False, tmp_path)
        shots.visit_graphic(tl[0].piece)
        return shots.visit_graphic(tl[2].piece)

    seen = _built(monkeypatch, "render")
    street, roof = segment("street"), segment("roof")
    assert seen[1]["around"] == ["presenter", ""] and seen[1]["before"] == {"place": "street"}
    assert street != roof and street == segment("street")                        # `before` is part of the clip's key


def test_the_cutaways_are_drawn_with_what_they_are_told(curious, svc, cfg, tmp_path, monkeypatch):
    project = Fake(dir=tmp_path, cache=tmp_path, name="demo")

    def files(place):
        plan = {"cutaways": [{"type": "graphic", "template": "curious", "place": place, "start": 1.0, "end": 4.0},
                             {"type": "graphic", "template": "curious", "start": 4.0, "end": 7.0}]}
        return [f["file"] for f in render_cutaways(svc, project, cfg, plan, timeline(cfg, video(12)), 1080, 1920, False,
                                                   [VIDEO], [FACE]).files]

    street = files("street")
    seen = _built(monkeypatch, "cutaways")
    roof = files("roof")
    assert seen[-1]["around"] == ["graphic", "presenter"] and seen[-1]["before"] == {"place": "roof"}
    assert street[1] != roof[1] and street == files("street")


def test_the_preview_of_a_shot_is_the_one_the_render_draws(curious, svc, cfg, tmp_path, monkeypatch):
    plan = {"shots": [graphic(place="street"), video(4), graphic()]}
    tl, drawn_specs = timeline(cfg, *plan["shots"]), []
    monkeypatch.setattr(view, "load_plan", lambda svc, project: plan)
    monkeypatch.setattr(view, "prepare_edit", lambda svc, project, plan, cfg: (plan, [VIDEO], [FACE], None, tl))
    monkeypatch.setattr(view, "preview", lambda svc, cfg, spec, out, sizes, name: drawn_specs.append((sizes, spec)) or [name])
    project = Fake(dir=tmp_path, cache=tmp_path, name="demo")
    assert view.preview_shot(svc, project, cfg, 2, tmp_path) == ["shot2", "shot2"]
    for ((W, H),), spec in drawn_specs:
        assert spec == arrange(svc, cfg, plan, tl, W, H, [VIDEO], [FACE], tmp_path).shots[2]
        assert spec["around"] == ["presenter", ""] and spec["before"] == {"place": "street"}


def test_a_scene_that_never_settles_says_when_it_can_be_read(curious):
    theme = build_theme()
    entrance = entrance_of(Fake(graphics=Graphics()), {"language": "en"}, 1080, 1920, theme)
    assert entrance({"template": "curious"}) == 0.6
    scene = make_scene({"template": "curious", "place": "street", "around": ["", ""]}, Stage(1080, 1920, theme))
    assert scene.settle == scene.dur and scene.leaves() == {"place": "street"}
