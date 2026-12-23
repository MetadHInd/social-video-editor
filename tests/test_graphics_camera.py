"""Depth in the graphics: the canvas' gradients, light, blur and perspective; the camera and its promises (no
empty edges, words inside the safe zone, a caption that stays still); lights and particles without flashes;
the beat of the music; the memory cap; and that with everything off the picture is the flat one of before."""
from __future__ import annotations

import json

import numpy as np
import pytest
import yaml

from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.files.atlas import PackagedAtlas
from social_video_editor.adapters.files import legacy_es
from social_video_editor.application.graphic import SAMPLES, look_signature
from social_video_editor.domain.backdrop import Backdrop
from social_video_editor.domain.config import deep_merge
from social_video_editor.domain.graphics import (ELEMENTS, TEMPLATES, RecordingCanvas, Scene, Stage, atmosphere, build_theme,
                                                 kit, make_scene, motion, template)
from social_video_editor.domain.graphics import camera as cam
from social_video_editor.domain.graphics.paths import circle, rect
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.graphics.scene import vary_cameras
from social_video_editor.domain.models import PlanError
from social_video_editor.domain.music import beat_grid, beats_within

VERTICAL, LANDSCAPE = (1080, 1920), (1920, 1080)
SMALL_V, SMALL_L = (270, 480), (480, 270)
MOVES = [m for m in cam.MOVES if m != "none"]
FLAT = {"decor": {"style": "flat"}}          # the drawings without a place or volume
OFF = {"motion": {"camera": "none", "pulse": 0, "trail": "none"},
       "decor": {"style": "flat", "lights": 0, "particles": 0, "entrance_light": 0}}
BEATS = [[0.1 + 0.5 * i, i % 4 == 0] for i in range(8)]


def stage(size=VERTICAL, theme=None) -> Stage:
    return Stage(*size, build_theme(theme), language="en", atlas=PackagedAtlas().load)


def spec_of(name, **more):
    return {**next(s for s in SAMPLES["en"] if s["template"] == name), **more}


@pytest.fixture
def registry():
    before = dict(TEMPLATES)
    yield TEMPLATES
    TEMPLATES.clear(), TEMPLATES.update(before)


@pytest.fixture
def renderer():
    pytest.importorskip("skia", reason="the graphics extra (skia-python) is not installed or cannot load", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    return SkiaGraphicRenderer()


def pictures(renderer, scene, fps=30, n=None):
    st = scene.st
    return [np.frombuffer(f, np.uint8).reshape(st.H, st.W, 3)
            for f in renderer.frames(scene, fps, n or int(scene.dur * fps))]


# ── the canvas ───────────────────────────────────────────────────────────────
def canvas(renderer, W=100, H=80, bg="#202020"):
    st = renderer.stage(W, H, build_theme())
    cv = renderer._canvas(st)
    cv.begin()
    if bg:
        cv.fill(rect(0, 0, W, H), bg)
    return cv


def test_gradients_run_between_their_stops(renderer):
    cv = canvas(renderer)
    cv.fill_linear(rect(0, 0, 100, 40), (0, 0), (100, 0), [(0, "#FF0000", 1), (1, "#0000FF", 1)])
    cv.fill_radial(rect(0, 40, 100, 40), (50, 60), 20, [(0, "#00FF00", 1), (1, "#00FF00", 0)])
    p = cv.rgb().astype(int)
    assert p[10, 2, 0] > 240 and p[10, 97, 2] > 240 and abs(p[10, 50, 0] - p[10, 50, 2]) < 12
    assert p[60, 50, 1] > 235 and 100 < p[60, 60, 1] < 200 and (p[60, 90] == 0x20).all()      # its last stop is clear


def test_light_only_brightens_and_fades_to_nothing(renderer):
    for mode in ("screen", "add"):
        cv = canvas(renderer)
        cv.light(50, 40, 30, "#FF8000", 0.5, mode)
        p = cv.rgb().astype(int)
        assert (p >= 0x20).all() and p[40, 50, 0] > 120 and (p[40, 90] == 0x20).all()
        assert p[40, 50, 0] > p[40, 65, 0] > p[40, 78, 0]


def test_a_blurred_layer_softens_what_is_inside_only(renderer):
    cv = canvas(renderer, bg="#000000")
    cv.push_blur(4)
    cv.fill(rect(20, 20, 20, 20), "#FFFFFF")
    cv.restore()
    cv.fill(rect(70, 20, 20, 20), "#FFFFFF")
    row = cv.rgb()[30, :, 0].astype(int)
    assert 90 < row[20] < 170 and row[12] > 0                        # the edge is spread over a few pixels
    assert row[68] == 0 and row[72] == 255                           # the next shape is sharp


def test_perspective_maps_the_rectangle_to_the_four_points(renderer):
    box, quad = (0, 0, 100, 80), [(20, 10), (90, 20), (80, 70), (10, 60)]
    cv = canvas(renderer, bg="#000000")
    cv.save()
    cv.perspective(box, quad)
    cv.fill(rect(0, 0, 100, 80), "#FFFFFF")
    cv.restore()
    p = cv.rgb()[:, :, 0]
    assert p[40, 50] == 255 and p[15, 25] == 255 and p[5, 50] == 0 and p[75, 50] == 0 and p[12, 85] == 0
    probe = ProbeCanvas(100, 80)
    probe.perspective(box, quad)
    probe.fill(rect(0, 0, 100, 80), "#FFFFFF")
    assert probe.shapes[0][1] == pytest.approx((10, 10, 90, 70))
    with pytest.raises(ValueError, match="not the corners"):
        cv.perspective(box, [(0, 0)] * 4)
    with pytest.raises(ValueError, match="not the corners"):
        probe.perspective((0, 0, 0, 0), quad)


def dots(renderer, scale=1.0, cell=11.0, radius=2.4, angle=45, alpha=1.0, cv=None, turn=0.0):
    """A field of dots asked for in screen pixels but drawn inside a canvas scaled `scale` times, as an icon does."""
    cv = cv or canvas(renderer, 200, 160, None)
    cv.begin()
    cv.fill(rect(0, 0, 200, 160), "#FFFFFF")
    cv.save()
    cv.rotate(turn)
    cv.scale(scale)
    cv.halftone(rect(0, 0, 200 / scale, 160 / scale), "#000000", cell / scale, angle, radius / scale, alpha)
    cv.restore()
    return cv.rgb()[:, :, 0].astype(int)


def test_halftone_dots_keep_their_size_inside_a_scaled_drawing(renderer):
    plain = dots(renderer)
    for scale in (0.5, 2.5, 3.3, 6, 9):
        inside = dots(renderer, scale)
        assert inside.min() < 40, scale                               # solid dots, not a grey blur
        assert inside.mean() == pytest.approx(plain.mean(), abs=4) and np.abs(inside - plain).mean() < 6, scale


@pytest.mark.parametrize("turn", [0.0, 12.0])
def test_an_unscaled_halftone_is_the_plain_tile(renderer, turn):
    import skia

    cv = canvas(renderer, 200, 160, "#FFFFFF")
    tile = skia.Surface(11, 11)
    tile.getCanvas().clear(skia.ColorTRANSPARENT)
    tile.getCanvas().drawCircle(5.5, 5.5, 2.4, skia.Paint(AntiAlias=True, Color=skia.ColorBLACK))
    m = skia.Matrix()
    m.setRotate(45)
    paint = skia.Paint(AntiAlias=True, Shader=tile.makeImageSnapshot().makeShader(
        skia.TileMode.kRepeat, skia.TileMode.kRepeat, skia.SamplingOptions(skia.FilterMode.kLinear), m))
    cv.cv.save()
    cv.cv.rotate(turn)
    cv.cv.drawRect(skia.Rect.MakeWH(200, 160), paint)
    cv.cv.restore()
    assert (cv.rgb()[:, :, 0] == dots(renderer, turn=turn)).all()


def test_a_zoom_neither_fills_the_tile_cache_nor_makes_the_dots_jump(renderer):
    from social_video_editor.adapters.skia.renderer import MAX_TILES

    cv = canvas(renderer, 200, 160, None)
    zoom = [dots(renderer, s, 11 * s, 2.4 * s, cv=cv) for s in np.linspace(0.95, 2.1, 240)]     # the drawing itself grows
    assert len(cv._tiles) <= 8
    steps = [np.abs(b - a).mean() for a, b in zip(zoom, zoom[1:])]
    assert max(steps) < 3 * np.median(steps)                          # no frame where the pattern changes at once
    for i in range(2 * MAX_TILES):
        cv.halftone(rect(0, 0, 9, 9), "#000000", 11, 45, 2.4, i / (2 * MAX_TILES))
    assert len(cv._tiles) == MAX_TILES


def test_recording_canvas_takes_every_new_call():
    cv = RecordingCanvas(100, 100)
    cv.push_blur(3), cv.restore(), cv.perspective((0, 0, 1, 1), [(0, 0), (1, 0), (1, 1), (0, 1)])
    cv.light(1, 2, 3, "#FFFFFF"), cv.fill_linear(circle(0, 0, 1), (0, 0), (1, 1), [])
    cv.fill_radial(circle(0, 0, 1), (0, 0), 1, [])
    assert [c[0] for c in cv.calls] == ["push_blur", "restore", "perspective", "light", "fill_linear", "fill_radial"]


# ── choosing the move ────────────────────────────────────────────────────────
def test_the_move_comes_from_the_graphic_then_the_theme_then_the_format():
    theme = build_theme()
    names = [f"graphic {i}" for i in range(20)]
    assert {cam.choose({"title": n}, theme, True) for n in names} == {"push", "tilt", "pull", "reveal"}
    assert {cam.choose({"title": n}, theme, False) for n in names} == {"pan", "orbit", "pull", "reveal"}
    assert cam.choose({"title": "x"}, theme, False) == cam.choose({"title": "x"}, theme, False)
    calm = build_theme({"motion": {"camera": {"vertical": "pull", "landscape": ["reveal"]}}})
    assert cam.choose({}, calm, True) == "pull" and cam.choose({}, calm, False) == "reveal"
    assert cam.choose({"camera": "orbit"}, calm, True) == "orbit"
    for off in ("none", False, "no"):
        assert cam.choose({"camera": off}, theme, True) == "none"
    assert cam.choose({}, build_theme({"motion": {"camera": None}}), True) == "none"


@pytest.mark.parametrize("spec, theme, message", [
    ({}, {"motion": {"trail": "smoke"}}, "motion.trail: unknown value 'smoke'"),
    ({}, {"motion": {"parallax": [1, 2]}}, "three numbers"),
    ({}, {"motion": {"parallax": "123"}}, "three numbers"),
    ({}, {"motion": {"parallax": [0.4, 1, float("nan")]}}, "each depth must be a number"),
    ({}, {"motion": {"parallax": [0.4, 1, 50]}}, "each depth must be between 0 and 3"),
    ({}, {"motion": {"pulse": 20}}, "motion.pulse must be between 0 and 4, not 20"),
    ({}, {"motion": {"pulse": float("inf")}}, "motion.pulse must be a number"),
    ({}, {"motion": {"camera_amount": float("nan")}}, "motion.camera_amount must be a number"),
    ({}, {"decor": {"particles": "many"}}, "decor.particles must be a number"),
    ({}, {"decor": {"lights": float("inf")}}, "decor.lights must be a number"),
    ({}, {"decor": {"entrance_light": float("nan")}}, "decor.entrance_light must be a number"),
    ({}, {"decor": {"particles": -3}}, "decor.particles must be 0 or more"),
    ({"camera_amount": "nan"}, None, "camera_amount must be a number"),
    ({}, {"icon_depth": 9}, "icon_depth: the numbers go from 0 to 2"),
    ({"camera": "spin"}, None, r"camera: unknown camera move 'spin'. Options: auto, push \(acercar\), pull \(alejar\)"),
    ({"camera_amount": "a lot"}, None, "camera_amount must be a number"),
    ({"camera_amount": 9}, None, "between 0 and 4"),
    ({}, {"motion": {"camera": "spin"}}, "theme motion.camera: unknown"),
])
def test_a_camera_that_does_not_exist_is_an_error_of_the_plan(spec, theme, message):
    with pytest.raises(PlanError, match=message):
        make_scene({"template": "title", "text": "Hi", **spec}, stage(theme=theme))


def test_wrong_parallax_says_what_it_needs():
    with pytest.raises(PlanError, match="three numbers"):
        make_scene({"template": "title", "text": "Hi"}, stage(theme={"motion": {"parallax": [1]}})).shot()


def test_spanish_camera_keys():
    assert legacy_es.graphic({"plantilla": "barras", "camara": "orbita", "cantidad_camara": 2}) == {
        "template": "bars", "camera": "orbit", "camera_amount": 2}
    assert legacy_es.cue({"template": "cifra", "camara": "ninguna"})["camera"] == "none"
    for said, move in (("órbita", "orbit"), ("Acercar", "push"), (" ORBITA ", "orbit"), ("Revelar", "reveal"), ("push", "push")):
        assert legacy_es.cue({"template": "cifra", "camara": said})["camera"] == move
    for move, name in cam.SPANISH.items():                      # the names the error lists are the ones that work
        assert legacy_es.graphic({"camara": name})["camera"] == move


@pytest.mark.parametrize("part", ["motion", "decor", "colors", "scale"])
def test_an_empty_part_of_a_theme_is_the_default(part):
    assert build_theme({part: None}) == build_theme() == build_theme({}, None)
    assert build_theme({part: None}, {"icon_depth": 1})["icon_depth"] == 1
    with pytest.raises(PlanError, match=f"theme {part} must be a group of keys"):
        build_theme({part: 3})


def test_two_graphics_in_a_row_never_move_the_same_way():
    theme = build_theme()
    specs = [{"template": t, "title": f"{t} {i}", "text": f"{i}", "value": i} for i in range(6)
             for t in ("title", "bars", "callouts", "number", "list")]
    for vertical in (True, False):
        out = vary_cameras(specs, theme, vertical)
        moves = [s["camera"] for s in out if "camera" in s]
        assert len(moves) == 24 and all(a != b for a, b in zip(moves, moves[1:]))       # (the overlays have none)
        assert set(moves) == set(cam.AUTO["vertical" if vertical else "landscape"])
        assert out == vary_cameras(specs, theme, vertical)
    asked = vary_cameras([{"template": "title", "text": "a", "camera": "pan"}] * 2, theme, True)
    assert [s["camera"] for s in asked] == ["pan", "pan"]                       # what is asked for is done
    assert vary_cameras([{"template": "title", "camera": "spin"}], theme, True) == [{"template": "title", "camera": "spin"}]
    alone = build_theme({"motion": {"camera": "pull"}})
    assert [s["camera"] for s in vary_cameras(specs[:2], alone, True)] == ["pull", "pull"]


def test_overlays_never_get_a_camera():
    for name in ("callouts", "bullets", "lower_third", "pip_frame"):
        scene = make_scene(spec_of(name, camera="push"), stage())
        scene.beats = BEATS
        assert not scene.layered() and scene.shot().still and scene.pulse() == 0


# ── the promises of the move ─────────────────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("move", MOVES)
@pytest.mark.parametrize("beats, pulse", [(None, 1), (BEATS, 1), (BEATS, 4)])
def test_asking_for_more_camera_never_gives_less(size, move, beats, pulse):
    W, H = size
    safe = stage(size).safe
    full, roomy = safe, (safe[0] + 90, safe[1] + 60, safe[2] - 90, safe[3] - 200)
    for words in (full, roomy):
        for edges in ((), ("bottom",), ("left", "right", "bottom")):
            reach = [cam.Camera(W, H, move, a, 4, 1, safe, words, edges, beats, pulse, focus=(0.6 * W, 0.3 * H)).reach
                     for a in (0.25, 0.5, 1, 1.5, 2, 3, 4)]
            assert reach == sorted(reach) and reach[0] > 0.1, (words, edges, reach)


def test_the_beat_shares_the_room_instead_of_stopping_the_camera():
    safe = stage(VERTICAL).safe
    edges = ("left", "right", "bottom")
    still_there = cam.Camera(*VERTICAL, "push", 1, 4, 1, safe, safe, edges, BEATS, 4)
    alone = cam.Camera(*VERTICAL, "push", 1, 4, 1, safe, safe, edges)
    assert still_there.reach >= 0.5 * alone.reach > 0 and 0 < still_there.pulse < 4
    assert cam.Camera(*VERTICAL, "push", 1, 4, 1, safe, None, (), BEATS, 1).pulse == 1       # with room, all of it


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("move", MOVES)
def test_the_graphic_is_read_level(size, move):
    camera = cam.Camera(*size, move, 4, 5, 1, seed=300)
    tilts = [np.degrees(np.arctan2(m[3], m[0])) for m in (camera.matrix(cam.SUBJECT, t) for t in np.linspace(camera.arrival, 5, 9))]
    assert np.abs(tilts).max() < 1e-6
    if move == "orbit":
        assert 0.3 < abs(np.degrees(np.arcsin(cam.Camera(*size, move, 1, 5, 1).matrix(cam.SUBJECT, 0)[3]))) < 0.7


def test_the_layers_move_by_their_depth():
    for move in ("pan", "tilt", "push", "pull"):
        c = cam.Camera(1920, 1080, move, dur=4)
        gone = {}
        for layer in (cam.SCENERY, cam.SUBJECT, cam.FOREGROUND):
            (ax, ay), (bx, by) = (cam.apply(c.matrix(layer, t), 1500, 900) for t in (0.0, 4.0))
            gone[layer] = np.hypot(bx - ax, by - ay)
        assert 0 < gone[cam.SCENERY] < gone[cam.SUBJECT] < gone[cam.FOREGROUND], move
    orbit = cam.Camera(1920, 1080, "orbit", dur=4)
    x = {layer: cam.apply(orbit.matrix(layer, 4.0), 960, 540)[0] - 960 for layer in (cam.SCENERY, cam.SUBJECT, cam.FOREGROUND)}
    assert x[cam.SCENERY] * x[cam.FOREGROUND] < 0 and abs(x[cam.SUBJECT]) < 1       # behind and in front cross over


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("move", MOVES)
def test_words_stay_inside_the_safe_zone_during_the_whole_move(size, move):
    st = stage(size)
    x0, y0, x1, y1 = st.safe
    for spec in SAMPLES["en"]:
        scene = make_scene({**spec, **({"image": "p.png"} if spec.get("image") else {}), "camera": move, "camera_amount": 2}, st)
        if scene.overlay:
            continue
        scene.beats = BEATS
        camera = scene.shot()
        for t in np.linspace(scene.settle, scene.dur, 7):
            cv = ProbeCanvas(st.W, st.H, st.measure)
            scene.draw(cv, float(t))
            m = camera.matrix(cam.SUBJECT, float(t))
            for text, (a, b, c, d) in cv.text_boxes:
                if a < x0 - 1 or b < y0 - 1 or c > x1 + 1 or d > y1 + 1:
                    continue                                          # the template itself puts it outside
                for x, y in ((a, b), (c, b), (a, d), (c, d)):
                    px, py = cam.apply(m, x, y)
                    assert x0 - 1.5 <= px <= x1 + 1.5 and y0 - 1.5 <= py <= y1 + 1.5, (scene.name, move, text, t)


class Room(Scene):
    """A place drawn exactly up to the frame, a table on its lower edge and something in front."""

    def layout(self):
        self.block, self.settle = (100, 100), 0.4

    def scenery(self, cv, t):
        cv.fill(rect(0, 0, self.st.W, self.st.H), "#FFFFFF")

    def draw(self, cv, t):
        W, H = self.st.W, self.st.H
        cv.fill(rect(0, H * 0.8, W, H * 0.2), "#0000FF")
        cv.text("Hi", W * 0.45, H * 0.4, "label", H * 0.05, "#000000")


@pytest.mark.parametrize("size", [SMALL_V, SMALL_L])
@pytest.mark.parametrize("move", MOVES)
def test_a_move_never_shows_an_empty_edge(renderer, registry, size, move):
    template("room")(Room)
    W, H = size
    scene = make_scene({"template": "room", "dur": 2, "camera": move, "camera_amount": 3}, renderer.stage(W, H, build_theme()))
    scene.beats = BEATS
    assert scene.layered() and scene.extent()[1] == ("bottom", "left", "right")
    first = None
    for picture in pictures(renderer, scene, 15):
        top = int(H * 0.6)
        for edge in (picture[0], picture[:top, 0], picture[:top, -1]):
            assert edge.min() >= 253                                  # the place reaches every border…
        for edge in (picture[-1], picture[int(H * 0.95):, 0], picture[int(H * 0.95):, -1]):
            assert np.abs(edge.astype(int) - (0, 0, 255)).max() <= 2  # …and the table its own
        first = picture if first is None else first
    assert (first != picture).any()                                   # and it did move


def test_the_camera_arrives_with_the_graphic_and_settles_into_a_drift():
    for move in MOVES:
        c = cam.Camera(1920, 1080, move, dur=4, settle=1.0)
        at = np.array([cam.apply(c.matrix(cam.FOREGROUND, t), 1500, 900) for t in np.arange(0, 4, 1 / 30)])
        speed = np.hypot(*np.diff(at, axis=0).T) * 30                  # pixels per second
        assert speed[:4].mean() > 3 * speed[60:].mean() and speed[60:].min() > 1, move      # …and never stops
        assert np.abs(np.diff(speed)).max() < 0.12 * speed.max(), move                      # nor jerks
    far = [np.ptp([cam.apply(cam.Camera(1920, 1080, "pan", dur=d).matrix(cam.SUBJECT, t), 960, 540)[0] for t in (0, d)])
           for d in (1.5, 4, 9, 60)]
    assert far[0] < far[1] < far[2] and far[3] < 1.6 * far[1]          # a longer shot goes further, up to a point


def test_the_camera_leans_towards_what_the_graphic_is_about():
    bars = {"template": "bars", "data": "One:10, Two:20, Three:30", "camera": "push"}
    for axis, theme in ((0, None), (1, FLAT)):                        # columns one beside another; bars one under another
        st = stage(LANDSCAPE, theme)
        first, last = (make_scene({**bars, "highlight": k}, st) for k in (1, 3))
        assert first.focus()[axis] < last.focus()[axis] and first.shot().pivot[axis] < last.shot().pivot[axis]
    light = atmosphere.entrance_light(st, at=last.focus())
    assert (light.x, light.y) == last.focus()


@pytest.mark.parametrize("move", MOVES)
def test_letters_do_not_shimmer_while_the_camera_drifts(renderer, move):
    """A picture that slides by parts of a pixel is sharper on some frames than on others: the sharpness of
    the words must not jump from one frame to the next."""
    theme = build_theme({**OFF, "motion": {"ambient": False, "pulse": 0}})
    scene = make_scene({"template": "headline", "text": "Memory prices rise for the third quarter in a row", "camera": move,
                        "dur": 6}, renderer.stage(960, 540, theme))
    view = renderer.compositor(scene)
    sharp = []
    for i in range(110, 140):
        gray = view.frame(i / 30).astype(np.float32).mean(axis=2)
        sharp.append(np.abs(np.diff(gray, axis=1)).mean() + np.abs(np.diff(gray, n=2, axis=0)).mean())
    sharp = np.array(sharp)
    assert np.abs(np.diff(sharp)).max() < 0.02 * sharp.mean()


class FullRoom(Room):
    """The same room with words as wide as the safe zone: the table cannot be enlarged to hide its ends."""

    def draw(self, cv, t):
        super().draw(cv, t)
        x0, y0, x1, y1 = self.st.safe
        size = self.st.px(90)
        cv.text("W", x0, y0 + size, "label", size, "#000000")
        cv.text("W", x1 - cv.measure("W", "label", size), y1 - size, "label", size, "#000000")


@pytest.mark.parametrize("size", [SMALL_V, SMALL_L])
@pytest.mark.parametrize("move", MOVES)
def test_a_table_goes_on_past_the_frame_when_the_words_leave_no_room(renderer, registry, size, move):
    template("room")(FullRoom)
    W, H = size
    scene = make_scene({"template": "room", "dur": 3, "camera": move}, renderer.stage(W, H, build_theme({"motion": {"pulse": 0}})))
    shot = scene.shot()
    assert shot.loose and shot.margin(cam.SUBJECT) <= cam.MAX_LOOSE * min(W, H)
    assert shot.matrix(cam.SUBJECT, 0) != shot.matrix(cam.SUBJECT, 3)       # it does move, with everything else
    for picture in pictures(renderer, scene, 10):
        for edge in (picture[-1], picture[int(H * 0.95):, 0], picture[int(H * 0.95):, -1]):
            assert np.abs(edge.astype(int) - (0, 0, 255)).max() <= 2


def test_only_what_is_cut_at_the_frame_is_continued():
    pytest.importorskip("cv2")
    from social_video_editor.adapters.skia.compositor import continue_past

    m, pixels = 20, np.zeros((140, 140, 4), np.uint8)
    pixels[40:100, m:60] = (200, 0, 0, 255)                            # cut exactly at the frame…
    pixels[40:100, m + 6:m + 8] = (0, 200, 0, 255)                     # …with a line near that cut
    yy, xx = np.mgrid[:140, :140]
    ball = (yy - 115) ** 2 + (xx - 24) ** 2 < 14 ** 2                  # crosses the frame and ends by itself
    pixels[ball] = (0, 0, 200, 255)
    before = pixels.copy()
    continue_past(pixels, m, ("left",), near=8)
    assert (pixels[40:100, :m, 3] == 255).all() and (pixels[50, m - 7:m - 5, 1] == 200).any()      # mirrored
    assert (pixels[:, m:] == before[:, m:]).all() and (pixels[101:] == before[101:]).all()


def test_what_crosses_the_frame_at_a_slant_is_not_continued():
    pytest.importorskip("cv2")
    from social_video_editor.adapters.skia.compositor import continue_past

    m, pixels = 60, np.zeros((900, 500, 4), np.uint8)
    yy, xx = np.mgrid[:900, :500]
    pixels[(xx > m - 20 + 0.045 * yy) & (yy > 50) & (yy < 850)] = (255, 255, 255, 255)      # a page tilted 2.6 degrees
    before = pixels.copy()
    continue_past(pixels, m, ("left",), near=40)
    assert (pixels == before).all()


@pytest.mark.parametrize("move", ["push", "orbit"])
def test_a_newspaper_that_lands_tilted_leaves_no_piece_of_it_beside(renderer, move):
    scene = make_scene({"template": "headline", "text": "Memory prices rise for the third quarter in a row", "outlet": "Hardware news", "camera": move},
                       renderer.stage(1080, 1080, build_theme()))
    beside = renderer.still(scene, 0.0)[40:860, 1070:].min(axis=2)              # the table, to the right of the page
    assert (beside > 200).mean() < 0.002


def test_the_caption_is_fixed_while_everything_else_moves(renderer):
    st = renderer.stage(*SMALL_V, build_theme())
    scene = make_scene({"template": "number", "value": "376", "caption": "Said meanwhile", "camera": "push",
                        "camera_amount": 3, "dur": 3}, st)
    scene.beats = BEATS
    x, y, w, h = (int(v) for v in kit.caption(RecordingCanvas(st.W, st.H), Stage(st.W, st.H, st.theme, st.measure), "Said meanwhile"))
    frames = pictures(renderer, scene, 10)
    box = [f[y + 2:y + h - 2, x + 2:x + w - 2] for f in frames]
    assert box[0].std() > 20 and all((b == box[0]).all() for b in box)
    assert (frames[-1][:y] != frames[-4][:y]).any()


def test_a_foreground_is_drawn_in_front_and_moves_more(renderer, registry):
    class Framed(TEMPLATES["title"]):
        def foreground(self, cv, t):
            cv.fill(rect(self.st.W * 0.3, self.st.H * 0.3, self.st.W * 0.05, self.st.H * 0.4), "#FF0000")

    TEMPLATES["title"] = Framed
    st = renderer.stage(*SMALL_L, build_theme({"decor": {"particles": 0}}))
    scene = make_scene({"template": "title", "text": "Hi", "camera": "pan", "camera_amount": 3, "dur": 3}, st)

    def left(picture):
        return int(np.flatnonzero((picture[135] == (255, 0, 0)).all(axis=1))[0])

    moved = abs(left(renderer.still(scene, 2.99)) - left(renderer.still(scene, 0.0)))
    subject = scene.shot()
    own = abs(np.subtract(*(cam.apply(subject.matrix(cam.SUBJECT, t), st.W * 0.3, 135)[0] for t in (2.99, 0.0))))
    assert moved > own * 1.2
    cv = RecordingCanvas(*SMALL_L)
    scene.paint(cv, 1.0)                                              # the flat picture has it too, over the title
    assert [c for c in cv.calls if c[0] in ("fill", "text", "text_path")][-1][2] == "#FF0000"


def test_a_template_that_paints_itself_whole_stays_flat(registry):
    class Whole(TEMPLATES["title"]):
        def paint(self, cv, t):
            cv.fill(rect(0, 0, 10, 10), "#FFFFFF")

    TEMPLATES["title"] = Whole
    assert not make_scene({"template": "title", "text": "Hi"}, stage()).layered()


# ── everything off: the picture of before ────────────────────────────────────
@pytest.mark.parametrize("size", [SMALL_V, SMALL_L])
def test_with_everything_off_the_pixels_are_the_flat_drawing(renderer, size, tmp_path):
    sample = str(renderer.sample_image(tmp_path / "p.png"))
    st = renderer.stage(*size, build_theme({**OFF, "decor": {**OFF["decor"], "style": "flat"}}))
    for spec in SAMPLES["en"]:
        scene = make_scene({**spec, **({"image": sample} if spec.get("image") else {}), "caption": "Hello"}, st)
        if scene.overlay:
            continue
        assert not scene.layered()
        cv = renderer._canvas(st)
        for i, picture in enumerate(pictures(renderer, scene, 3)):
            cv.begin()
            scene.paint(cv, scene.frame_state(i / 3)[1])
            assert (picture == cv.rgb()).all(), (scene.name, i)
        for name in ("light", "fill_radial", "push_blur"):
            flat = RecordingCanvas(*size)
            scene.paint(flat, 1.0)
            assert flat.count(name) == 0


def test_each_part_can_be_switched_off_alone(renderer):
    def look(**theme):
        both = {k: {**OFF[k], **theme.get(k, {})} for k in OFF}
        return renderer.still(make_scene(spec_of("number"), renderer.stage(*SMALL_V, build_theme(both))), 0.3)

    flat = look()
    for on in ({"motion": {"camera": "push"}}, {"decor": {"lights": 2}}, {"decor": {"particles": 16}},
               {"decor": {"entrance_light": 0.3}}):
        assert (look(**on) != flat).any(), on


def test_the_same_graphic_is_drawn_the_same_twice(renderer):
    def run():
        scene = make_scene(spec_of("diagram", dur=2), renderer.stage(*SMALL_V, build_theme({"grain": {"strength": 0.1}})))
        scene.beats = BEATS
        return list(renderer.frames(scene, 15, 30))

    assert run() == run()


# ── lights, particles, trails ────────────────────────────────────────────────
def test_the_light_never_flashes(renderer):
    """Safety: the mean brightness of the frame never jumps, whatever the theme asks for."""
    loud = {"decor": {"lights": 4, "particles": 60, "entrance_light": 5, "glow": True}, "colors": {"accent": "#FFFFFF"}}
    for size in (SMALL_V, SMALL_L):
        for theme in ({}, loud):
            for spec in (spec_of("title"), spec_of("number"), spec_of("bars"), spec_of("list")):
                scene = make_scene({**spec, "dur": 2, "camera": "reveal"}, renderer.stage(*size, build_theme(theme)))
                scene.beats = BEATS
                mean = np.array([p.mean() for p in pictures(renderer, scene, 30)]) / 255
                assert np.abs(np.diff(mean)).max() < 0.20
    light = atmosphere.entrance_light(stage(theme=loud))
    assert light.alpha == atmosphere.MAX_ENTRANCE == 0.35
    assert 2 * light.radius < 1080 and atmosphere.entrance_level(0) == 0     # local
    later = [atmosphere.entrance_level(t) for t in np.linspace(1.5, 30, 200)]
    assert 0.3 < min(later) and max(later) < 0.5                      # it stays on low behind the subject
    steps = [atmosphere.entrance_level(i / 30) for i in range(40)]
    assert max(steps) <= 1 and max(abs(b - a) for a, b in zip(steps, steps[1:])) < 0.35


def test_particles_have_depth_and_near_ones_stay_off_the_words():
    st = stage()
    some = atmosphere.particles(st, 3)
    near, far = [p for p in some if p.near], [p for p in some if not p.near]
    assert len(some) == 16 and near and far and min(p.r for p in near) > 3 * max(p.r for p in far)
    for p in near:
        for t in (0, 3.3, 20):
            x, _, alpha = atmosphere.place(p, st.H, t)
            assert not st.safe[0] + st.px(20) < x < st.safe[2] - st.px(20) and alpha < 0.25
    still = atmosphere.particles(stage(theme={"motion": {"ambient": False}}), 3)
    assert all(atmosphere.place(p, 1920, 0) == atmosphere.place(p, 1920, 9) for p in still)


def test_a_long_shot_does_not_repeat_every_ambient_loop(renderer):
    scene = make_scene(spec_of("number", dur=9, camera="none"), renderer.stage(*SMALL_L, build_theme()))
    period = motion.LOOP_TICKS / motion.ON_TWOS_FPS
    view = renderer.compositor(scene)
    a, b = view.frame(4.0).astype(int), view.frame(4.0 + period).astype(int)
    assert (np.abs(a - b) > 12).any(axis=2).sum() > 20


def test_sparkles_change_places_only_where_the_picture_is_layered():
    st = stage()
    loop = motion.LOOP_TICKS / motion.ON_TWOS_FPS

    def at(t):
        cv = RecordingCanvas(st.W, st.H)
        kit.sparkles(cv, st, (300, 300, 400, 400), t)
        return [c[1].bounds() for c in cv.calls if c[0] == "fill"]

    same = at(1.0)
    assert at(1.0 + loop) == same
    st.varied = True
    assert at(1.0 + loop) != at(1.0) and at(1.0 + motion.LAPS * loop) == at(1.0)
    size = lambda t: sum(b[2] - b[0] for b in at(t))                                       # noqa: E731
    steps = [size(k / 15 + 1e-4) for k in range(motion.LOOP_TICKS * motion.LAPS + 1)]
    assert np.abs(np.diff(steps)).max() < 0.35 * max(steps)            # they go out before they move: no jump


@pytest.mark.parametrize("look, call", [("copies", "push_alpha"), ("blur", "push_blur"), ("none", None)])
def test_a_fast_marker_leaves_a_trail(look, call):
    scene = make_scene(spec_of("diagram"), stage(LANDSCAPE, {"motion": {"trail": look}, "decor": {"style": "flat"}}))
    during, settled = RecordingCanvas(*LANDSCAPE), RecordingCanvas(*LANDSCAPE)
    scene.draw(during, scene.t0 + scene.seg * 0.5)
    scene.draw(settled, scene.dur)
    counts = {c: during.count(c) for c in ("push_alpha", "push_blur")}
    assert counts == {**{"push_alpha": 0, "push_blur": 0}, **({call: 3} if call else {})}
    assert settled.count("push_alpha") == settled.count("push_blur") == 0 and during.count("save") <= during.count("restore")


def test_a_place_of_its_own_has_no_stage_lights_unless_it_asks(renderer, registry):
    template("room")(Room)
    st = renderer.stage(*SMALL_V, build_theme())
    view = renderer.compositor(make_scene({"template": "room"}, st))
    assert not view.far and not view.near and not view._lights and view._entrance is None

    class Lit(Room):
        def on_stage(self):
            return True

    template("room")(Lit)
    view = renderer.compositor(make_scene({"template": "room"}, st))
    assert view.far and view._lights
    assert view.frame(1.0).shape == (480, 270, 3)
    back = Backdrop({"dur": 3}, st)                                   # a voice memo: alive, but no move
    assert back.layered() and back.shot().still and back.pulse() == 0


# ── memory ───────────────────────────────────────────────────────────────────
def test_the_picture_cache_has_a_hard_cap(renderer, monkeypatch):
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    st = renderer.stage(*SMALL_V, build_theme())
    spec = spec_of("number", dur=6)
    small = SkiaGraphicRenderer(cache_mb=4)
    small.stage(*SMALL_V, build_theme())
    view, free = small.compositor(make_scene(spec, st)), renderer.compositor(make_scene(spec, st))
    draws = []
    for v in (view, free):
        n = [0]
        cut = v._cut
        monkeypatch.setattr(v, "_cut", lambda pixels, cut=cut, n=n: (n.__setitem__(0, n[0] + 1), cut(pixels))[1])
        draws.append(n)
    for i in range(180):
        assert (view.frame(i / 30) == free.frame(i / 30)).all()       # the same pictures, drawn more often
        assert view.cache.used <= 4e6
    settled = draws[1][0]
    for i in range(400):
        free.frame(6 + i / 30)
    assert len(view.cache) < len(free.cache) == motion.LOOP_TICKS     # one loop of pictures, however long it lasts
    once = draws[1][0]
    for i in range(200):
        free.frame(20 + i / 30), view.frame(20 + i / 30)
    assert draws[1][0] == once and draws[0][0] > settled + 50         # once around, all from memory; or drawn again


def test_what_a_canvas_keeps_by_itself_counts_in_the_cap(renderer):
    from social_video_editor.adapters.skia.compositor import PictureCache

    cv = canvas(renderer)
    size, drawn = cv.pixels.nbytes, []

    def shot(key):
        cv.begin()
        cv.kept(key, lambda c: (drawn.append(key), c.fill(circle(50, 40, 20), "#FF0000")))
        return cv.rgb()
    cv.budget = PictureCache(2.5 * size / 1e6)
    pictures = [shot(k) for k in "abcabc"]
    assert all((p == pictures[0]).all() for p in pictures) and pictures[0].any()       # without room it is drawn again, the same
    assert cv.budget.used == 2 * size and drawn == list("abc") + ["c"]
    cv.budget.cap = 100 * size
    for k in "cdefg":
        shot(k)
    assert cv.budget.used == 4 * size                                 # four at most, and the oldest gives its memory back


class Kept(Scene):
    """A place with a detailed wall that is kept, one that sways, and a camera of its own."""

    def layout(self):
        self.settle, self.walls, self.places = 0.5, 0, 0

    def scenery(self, cv, t):
        self.places += 1
        cv.kept("wall", self._wall)
        cv.fill(rect(20 + 30 * motion.wave(t), 20, 40, 40), "#FF0000")

    def _wall(self, cv):
        self.walls += 1
        cv.fill(rect(-50, -50, 2000, 2000), "#334455")
        cv.clip(rect(60, 60, 200, 200)), cv.push_blur(6), cv.fill(circle(120, 120, 40), "#FFDD88"), cv.restore()

    def draw(self, cv, t):
        cv.fill(circle(150, 200, 40), "#00FF00")

    def shot(self):
        class Mine:                                                     # no more than the two methods the renderer calls
            def margin(self, layer): return 7
            def matrix(self, layer, t, depth=None): return (1.02, 0.0, -2.0, 0.0, 1.02, -3.0 + t)
        return Mine()

    def layered(self):
        return True


def test_a_scene_may_bring_a_camera_of_two_methods_and_a_kept_place(renderer, registry):
    template("kept")(Kept)
    scene = make_scene({"template": "kept", "dur": 8}, renderer.stage(*SMALL_V, build_theme()))
    view = renderer.compositor(scene)
    frames = [view.frame(i / 15) for i in range(120)]
    assert scene.walls == 1                                             # the wall once…
    assert scene.places <= motion.LOOP_TICKS + 9                        # …and the place once a loop, not once for each of three

    class Plain(Kept):
        def scenery(self, cv, t):
            cv.save(), self._wall(cv), cv.restore()
            cv.fill(rect(20 + 30 * motion.wave(t), 20, 40, 40), "#FF0000")
    template("kept")(Plain)
    view = renderer.compositor(make_scene({"template": "kept", "dur": 8}, renderer.stage(*SMALL_V, build_theme())))
    assert max(abs(view.frame(i / 15).astype(int) - frames[i]).max() for i in (0, 9, 40, 100)) <= 2       # and it looks the same


@pytest.mark.parametrize("under", ["nothing", "a layer"])
def test_what_varies_is_never_lost_in_the_pictures_of_a_loop(renderer, registry, under):
    """Sparkles drawn over the picture of one loop, or — under a transparent layer — inside a picture per loop."""
    class Shiny(Scene):
        def layout(self):
            self.settle = 0.3

        def draw(self, cv, t):
            cv.fill(rect(90, 180, 90, 90), "#3355FF")
            if under == "a layer":
                cv.push_alpha(0.5)
            kit.sparkles(cv, self.st, (90, 180, 90, 90), t, size=20)
            if under == "a layer":
                cv.restore()
    template("shiny")(Shiny)
    off = {**OFF, "decor": {**OFF["decor"], "particles": 1}}
    view = renderer.compositor(make_scene({"template": "shiny", "dur": 9}, renderer.stage(*SMALL_V, build_theme(off))))
    period = motion.LOOP_TICKS / motion.ON_TWOS_FPS
    region = np.s_[140:320, 40:230]
    laps = [[view.frame(1.0 + k / 15 + lap * period)[region].astype(int) for k in range(32)] for lap in range(motion.LAPS + 1)]
    assert all((abs(a - b) > 60).any() for a, b in zip(laps[0][::8], laps[1][::8]))        # other places in the next loop
    assert all(abs(a - b).max() < 30 for a, b in zip(laps[0], laps[motion.LAPS]))          # and back after three
    assert len(view.cache) == motion.LOOP_TICKS * (1 if under == "nothing" else motion.LAPS)


def test_the_grain_is_the_field_added_and_clipped(renderer):
    st = renderer.stage(*SMALL_V, build_theme({"grain": {"strength": 0.5}}))
    body = np.random.default_rng(1).integers(0, 256, (*SMALL_V[::-1], 3), np.uint8)
    for lighter, darker in renderer._grain_fields(st):
        assert lighter.dtype == darker.dtype == np.uint8 and lighter.any() and darker.any()
        assert (renderer._add_grain(body, (lighter, darker)) == np.clip(body.astype(int) + lighter - darker, 0, 255)).all()


def test_a_flat_graphic_respects_the_cap_too(renderer):
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    small = SkiaGraphicRenderer(cache_mb=1)
    theme = build_theme(OFF)
    spec = spec_of("number", dur=5)
    assert list(small.frames(make_scene(spec, small.stage(*SMALL_V, theme)), 15, 75)) == \
        list(renderer.frames(make_scene(spec, renderer.stage(*SMALL_V, theme)), 15, 75))


# ── the music ────────────────────────────────────────────────────────────────
def test_the_picture_beats_with_the_music():
    beats = [[0.5, True], [1.0, False]]
    assert cam.beat_scale(beats, 0.4) == 0 and cam.beat_scale(beats, 0.5) == pytest.approx(0.016)
    assert cam.beat_scale(beats, 0.67) == pytest.approx(0.016 / np.e) and cam.beat_scale(beats, 1.0) == pytest.approx(0.007)
    assert cam.beat_scale([], 1.0) == 0
    still = cam.Camera(1080, 1920, "none", beats=beats)
    assert not still.still and still.matrix(cam.SUBJECT, 0.5)[0] == pytest.approx(1.016, abs=1e-6)
    assert cam.Camera(1080, 1920, "none").still and cam.Camera(1080, 1920, "none", beats=beats, pulse=0).still


def test_a_beat_swells_over_several_frames_and_lets_go():
    level = [cam.beat_scale([[1.0, True]], i / 30) / cam.DOWNBEAT for i in range(60)]
    rising = [v for v in level[:30] if v > 0.02]
    assert len(rising) >= 2 and level[30] == 1 and max(np.diff(level[:31])) < 0.65         # not in a single frame
    assert 0.25 < level[30 + 6] < 0.45 and level[30 + 18] < 0.05


def test_a_chart_that_is_read_beats_half_as_much():
    for name in ("line_chart", "versus", "code", "list"):
        assert make_scene(spec_of(name), stage()).pulse() == 0.5
    assert make_scene(spec_of("number"), stage()).pulse() == 1


def test_the_beats_go_on_when_a_short_song_plays_again():
    """The mix loops from `start` to the end of the song: 0.5–8.0, a lap of 7.5 s."""
    song = {"beats": [0.25 + 0.5 * i for i in range(16)], "drop": 0.25, "duration": 8.0}
    grid = beat_grid(song, 0.5)
    first, again, third = (beats_within(grid, 7.5 * lap, 7.5 * lap + 7.5) for lap in range(3))
    assert len(first) == 15 and first == again == third and any(d for _, d in again)
    across = beats_within(grid, 7.0, 8.5)
    assert [t for t, _ in across] == pytest.approx([0.25, 0.75, 1.25]) and beats_within(grid, 7.5, 8.0)[0][0] == pytest.approx(0.25)


def test_a_song_asked_to_start_before_its_beginning_starts_at_its_beginning():
    song = {"beats": [0.25 + 0.5 * i for i in range(16)], "drop": 0.25, "duration": 8.0}
    assert beat_grid(song, -5.0) == beat_grid(song, 0.0)


def test_beats_of_a_graphic_are_seconds_from_its_start():
    grid = beat_grid({"beats": [0.2 + 0.5 * i for i in range(20)], "drop": 3.2}, 1.0)       # the drop is beat 6: bars at 2, 6, 10…
    assert grid["beats"][0] == pytest.approx(0.2) and grid["downbeats"][:2] == pytest.approx([0.2, 2.2])
    assert beats_within(grid, 2.0, 3.3) == [[0.2, True], [0.7, False], [1.2, False]]
    assert beats_within(grid, 2.2, 2.5) == [[0.0, True]]
    assert beats_within(None, 0, 5) == [] and beat_grid({"beats": []}, 0) == {"beats": [], "downbeats": []}


def test_beats_change_the_pixels_and_the_key_of_the_cached_clip(renderer):
    st = renderer.stage(*SMALL_V, build_theme())
    quiet, loud = make_scene(spec_of("number"), st), make_scene(spec_of("number"), st)
    loud.beats = [[1.0, True]]
    assert look_signature(quiet) != look_signature(loud) and "beats" not in look_signature(quiet)
    assert (renderer.still(quiet, 1.0) != renderer.still(loud, 1.0)).any()


@pytest.mark.integration
@requires_ffmpeg
def test_a_render_passes_the_beats_to_its_graphics(workspace, monkeypatch, renderer):
    """The composed track's beats reach the graphic shots; without music they do not beat."""
    from social_video_editor.application import cutaways, render

    seen, moves = [], []
    for module in (render, cutaways):
        real = module.build_scene

        def spy(*args, real=real, **kw):
            scene = real(*args, **kw)
            seen.append(scene.beats)
            moves.append(scene.spec["camera"])
            return scene
        monkeypatch.setattr(module, "build_scene", spy)
    project = workspace / "projects" / "demo"
    project.mkdir(parents=True)
    (project / "project.yaml").write_text(yaml.safe_dump({
        "name": "demo", "recipe": "base", "sources": [],
        "settings": {"output": {"width": 180, "height": 320}, "music": {"file": "compose", "cuts_on_beat": False},
                     "subtitles": {"auto": False}, "export": {"cover": False}}}), encoding="utf-8")
    (project / "plan.json").write_text(json.dumps({"shots": [
        {"type": "graphic", "template": "title", "text": "Hello", "dur": 2.0},
        {"type": "graphic", "template": "number", "value": 40, "dur": 2.0, "transition": "cut"}], "texts": []}), encoding="utf-8")
    cli.main(["render", "demo"])
    assert len(seen) == 2 and all(len(b) >= 2 and all(0 <= t < 2.0 for t, _ in b) for b in seen)
    assert any(down for b in seen for _, down in b)
    assert moves[0] != moves[1]                                  # and no two graphics in a row move alike
    assert "_beat_grid" not in (project / "v1" / "config_used.json").read_text(encoding="utf-8")
    clips = set((project / "cache" / "segments").glob("graphic_*.mkv"))
    seen.clear()
    cli.main(["render", "demo", "--no-music"])
    assert seen == [[], []]
    assert len(set((project / "cache" / "segments").glob("graphic_*.mkv")) - clips) == 2     # drawn again, without the beat


# ── the marker and the figures of `bars` ─────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("big", [False, True])
def test_the_marker_of_a_full_bar_never_covers_a_text(size, big):
    original = ELEMENTS["marker"]

    def character(cv, st, x, y, t=0.0, scale=1.0, **_):               # a pack's marker, much larger than a dot
        cv.fill(circle(x, y, st.px(34) * scale), "#FF00FF")

    try:
        if big:
            ELEMENTS["marker"] = character
        st = stage(size)
        for n in (1, 2, 4, 6):
            rows = ", ".join(f"Row {i}:{40 if i == n - 1 else 15}" for i in range(n))
            scene = make_scene({"template": "bars", "data": rows, "prefix": "≈", "unit": "%", "title": "A title"}, st)
            assert scene.fits()
            for t in np.arange(scene.settle, scene.settle + 2.2, 1 / 15):
                marks = []
                inside = ELEMENTS["marker"]
                ELEMENTS["marker"] = lambda cv, *a, **k: (inside(cv, *a, **k), marks.append(cv.shapes[-1][1]))
                cv = ProbeCanvas(st.W, st.H, st.measure)
                try:
                    scene.draw(cv, float(t))
                finally:
                    ELEMENTS["marker"] = inside
                (mx0, my0, mx1, my1), = marks
                for text, (x0, y0, x1, y1) in cv.text_boxes:
                    assert mx1 <= x0 or x1 <= mx0 or my1 <= y0 or y1 <= my0, (size, n, text)
    finally:
        ELEMENTS["marker"] = original


@pytest.mark.parametrize("spec", [spec_of("number"), spec_of("line_chart"), spec_of("number", value="7", unit="", label="", sub="")])
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_rays_of_an_impact_start_beside_the_figure(size, spec, monkeypatch):
    st, rays = stage(size, FLAT), []
    real = kit.burst

    def spy(cv, *a, **k):
        n = len(cv.shapes)
        real(cv, *a, **k)
        rays.extend(b for _, b in cv.shapes[n:])

    monkeypatch.setattr(kit, "burst", spy)
    scene, cv = make_scene(spec, st), ProbeCanvas(st.W, st.H, st.measure)
    scene.draw(cv, scene.dur)
    figure = [b for text, b in cv.text_boxes if any(ch.isdigit() for ch in text)][-1]
    assert rays and all(r[2] <= figure[0] + 1 or r[0] >= figure[2] - 1 for r in rays)


@pytest.mark.parametrize("speed", [150, 700, 5000])
def test_the_copies_of_a_trail_overlap_however_fast_it_goes(speed):
    st, places = stage(), []
    real = ELEMENTS["marker"]
    try:
        ELEMENTS["marker"] = lambda cv, st, x, y, t=0.0, **k: (places.append(x), real(cv, st, x, y, t, **k))
        kit.trail(RecordingCanvas(1080, 1920), st, "marker", lambda t: (speed * t, 500.0), 1.0)
        left, _, right, _ = kit.element_box("marker", st)
    finally:
        ELEMENTS["marker"] = real
    xs = sorted(x for x in places if x) + [speed * 1.0]
    if speed == 150:
        assert len(xs) == 1                                            # slow: nothing
    else:
        assert len(xs) == 4 and max(np.diff(xs)) < 0.5 * (left + right) and min(np.diff(xs)) > 0


# ── what the review of the pictures found ────────────────────────────────────
SHOT = {"image": "p.png"}


def screen_stage(size):
    return Stage(*size, build_theme(), language="en", image_size=lambda file: (1600, 1000))


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize("big", [False, True])
def test_the_marker_never_passes_over_the_label_of_an_arrow(size, which, big, monkeypatch):
    if big:                                                       # a pack's marker, twice as large
        monkeypatch.setitem(ELEMENTS, "marker", lambda cv, st, x, y, t=0.0, scale=1.0, **_: cv.fill(circle(x, y, st.px(34) * scale), "#FFFFFF"))
    spec = [s for s in SAMPLES["es"] if s["template"] == "diagram"][which]
    scene = make_scene(spec, stage(size, FLAT))
    left, up, right, down = kit.element_box("marker", scene.st, scale=scene.k * 1.1)
    labels = {e["label"] for e in scene.edges}
    seen = 0
    for t in np.linspace(scene.t0, scene.settle, 60):
        cv = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
        scene.draw(cv, float(t))
        x, y = scene._marker(float(t))
        for text, (a, b, c, d) in cv.text_boxes:
            if text in labels:
                seen += 1
                assert x + right <= a or x - left >= c or y + down <= b or y - up >= d, (text, t)
    assert seen > 60


def test_a_label_with_no_free_place_goes_over_the_marker():
    """Two steps so close that there is no room beside the arrow: the marker passes behind the words."""
    scene = make_scene(spec_of("diagram"), stage(theme=FLAT))
    scene.edges[0]["label_at"], scene.edges[0]["anchor"] = scene.edges[0]["pts"][len(scene.edges[0]["pts"]) // 2], "center"
    order = []
    marker = ELEMENTS["marker"]
    cv = RecordingCanvas(*VERTICAL)
    try:
        ELEMENTS["marker"] = lambda *a, **k: order.append(len(cv.calls))
        scene.draw(cv, scene.t0 + scene.seg * 0.5)
    finally:
        ELEMENTS["marker"] = marker
    said = [i for i, c in enumerate(cv.calls) if c[0] == "text" and scene.edges[0]["label"] in c]
    assert said and order and said[-1] >= order[-1]


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_light_falls_on_something_when_it_is_there(size):
    chart = make_scene(spec_of("line_chart"), stage(size))
    assert chart.shines() == chart.stamp > 0.8                       # when the point lands, not on an empty corner
    level = [atmosphere.entrance_level(t, False, chart.shines()) for t in np.arange(0, 4, 1 / 30)]
    assert max(level[:9]) == 0 and np.argmax(level) == round(chart.stamp * 30) and max(level) > 0.98
    assert max(np.diff(level)) < 0.2
    bars = make_scene(spec_of("bars"), stage(size, FLAT))
    assert bars.focus()[0] == pytest.approx(bars.bar_x + bars.widths[bars.hi])                # the tip of the bar
    page = make_scene({**spec_of("screen"), **SHOT}, screen_stage(size))
    x, y, w, h = page._ring_rect(page.settle)
    assert page.focus() == pytest.approx((x + w / 2, y + h / 2)) and page.ring_t < page.shines() < page.ring_t + 0.5


def test_the_grid_of_a_chart_never_darkens_a_lit_stage():
    """It is a see-through light line: over the light it still reads as a lighter one."""
    scene = make_scene(spec_of("line_chart"), stage(theme=FLAT))
    cv = RecordingCanvas(*VERTICAL)
    scene.draw(cv, 0.2)
    px, _, pw, _ = scene.plot
    grid = [c for c in cv.calls if c[0] == "stroke" and c[1].bounds()[0] == px and c[1].bounds()[2] == px + pw][:len(scene.ticks)]
    assert len(grid) == len(scene.ticks) and all(c[4] <= 0.3 and c[2] == scene.st.theme["colors"]["muted"] for c in grid)


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_a_full_bar_bounces_inside_its_gauge(size):
    scene = make_scene(spec_of("bars"), stage(size, FLAT))
    end = scene.bar_x + scene.track_w
    for t in np.arange(0, 1.5, 1 / 30):
        cv = ProbeCanvas(*size, scene.st.measure)
        scene.draw(cv, float(t))
        fills = [b for name, b in cv.shapes if name == "fill" and abs((b[3] - b[1]) - scene.bar_h) < 1 and abs(b[0] - scene.bar_x) < 1]
        assert fills and max(b[2] for b in fills) <= end + 1, t


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_drops_of_a_battery_are_gone_before_the_narration_box(size):
    spec = next(s for s in SAMPLES["en"] if s.get("action") == "drain")
    scene = make_scene({**spec, "caption": "Down it goes, little by little."}, stage(size))
    cv = ProbeCanvas(*size, scene.st.measure)
    scene.caption(cv, 2.0)
    top = min(b[1] for _, b in cv.shapes)
    for t in np.arange(1.0, 3.5, 1 / 15):
        cv = ProbeCanvas(*size, scene.st.measure)
        scene._drain(cv, float(t))
        assert max(b[3] for _, b in cv.shapes) < top, t


def test_what_a_clip_hides_is_not_at_the_edge_of_the_frame():
    cv = ProbeCanvas(100, 100)
    cv.save(), cv.clip(rect(20, 20, 30, 30)), cv.fill(rect(0, 0, 100, 100), "#FFFFFF"), cv.fill(rect(60, 60, 9, 9), "#FFFFFF")
    cv.restore(), cv.fill(rect(0, 0, 100, 100), "#FFFFFF")
    assert [b for _, b in cv.shapes] == [(20, 20, 50, 50), (0, 0, 100, 100)]
    for size in (VERTICAL, LANDSCAPE):
        for frame in ("browser", "phone", "none"):
            page = make_scene({**spec_of("screen"), **SHOT, "frame": frame}, screen_stage(size))
            assert page.extent()[1] == (), (size, frame)


PAPER = {"colors": {"bg": "#F3EEE2", "paper": "#1B1B1F", "ink": "#F3EEE2", "accent": "#1F5FE0", "trace": "#D5CBB6", "grid": "#E4DCCB"},
         "motion": {"camera": "none"}, "decor": {"particles": 0}}


def test_lights_tint_a_light_stage_instead_of_bleaching_it(renderer):
    unlit = deep_merge(PAPER, {"decor": {"lights": 0, "entrance_light": 1e-4}})       # (layered too)
    lit, plain = (renderer.still(make_scene(spec_of("number"), renderer.stage(*SMALL_L, build_theme(t))), 0.3).astype(int) for t in (PAPER, unlit))
    assert (lit - plain).max() <= 1                                             # nowhere whiter…
    warm = (plain - lit)[..., 0].max(), (plain - lit)[..., 2].max()
    assert warm[0] > 20 and warm[1] < warm[0] / 2                               # …and bluer where the blue light falls
    dark = (renderer.still(make_scene(spec_of("number"), renderer.stage(*SMALL_L, build_theme(t))), 0.3).astype(int)
            for t in (None, {"decor": {"lights": 0, "entrance_light": 1e-4}}))
    assert (next(dark) - next(dark)).max() > 20                                 # on a dark one they add
    st = Stage(*SMALL_L, build_theme(deep_merge(PAPER, {"decor": {"particles": 30}})))
    assert {p.color for p in atmosphere.particles(st, 3) if p.near} == {"#1F5FE0"}              # no dark smudges


def test_the_moving_place_of_a_pack_built_on_a_solid_template_is_not_frozen(renderer):
    from social_video_editor.domain.graphics.scene import TEMPLATES

    class Moving(TEMPLATES["bars"]):
        def scenery(self, cv, t):
            cv.fill(rect(0, 0, self.st.W, self.st.H), "#203040")
            cv.fill(rect(0, 0, self.st.W * min(t, 1.0), self.st.H * 0.05), "#FF0000")

    st = renderer.stage(*SMALL_V, build_theme({**OFF, "motion": {"ambient": False, "pulse": 0}}))
    view = renderer.compositor(Moving({"template": "bars", "data": "A:1, B:2", "camera": "none"}, st))
    early, late = (int(view.frame(t)[3, :, 0].astype(int).sum()) for t in (0.1, 0.9))
    assert late > 2 * early
