"""How the drawn transitions look: one text at a time, plates that go with their words, a tail that is behind its dot,
a blur without echoes, and nothing that leaves before it was read."""
from __future__ import annotations

import numpy as np
import pytest
from test_transitions_drawn import SHAPES, flat, marks

from social_video_editor.adapters.opencv.transition_painter import Painter
from social_video_editor.application.transitions import words_of, words_since
from social_video_editor.domain import changes, director
from social_video_editor.domain import transition_motion as tm
from social_video_editor.domain.cutaways import LANDS, READ_SECONDS, TOGETHER, Cutaway, resolve
from social_video_editor.domain.graphics import build_theme, make_scene
from social_video_editor.domain.graphics.keys import misspelled
from social_video_editor.domain.graphics.links import READ, WORDS_FADE
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.timeline import compute_timeline

N = 24
CFG = {"script": {"cutaway_fade": 0.2}, "transitions": {}, "output": {"fps": 30}}


def stage(W=360, H=640):
    pytest.importorskip("skia", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
    r = SkiaGraphicRenderer()
    return r, r.stage(W, H, build_theme())


def written(W, H, base=60, ink=220, step=8):
    """A picture full of thin strokes, like text."""
    pic = flat(W, H, base)
    pic.y[:, ::step] = ink
    pic.y[:, 1::step] = ink
    return pic


# ── through, out_of ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("shape", SHAPES)
def test_the_screen_is_empty_before_the_next_picture_is_on_it(shape):
    W, H = SHAPES[shape]
    m = marks(W, H)
    painter = Painter("through", W, H, m, N)
    old = written(W, H)
    x0, y0, x1, y1 = tm.usable_area(m.area, W, H)

    def inside(new, p):
        d = tm.dive(p, W, H, (x0, y0, x1, y1))
        a, b, c, e = (v * d.zoom + s for v, s in zip((x0, y0, x1, y1), (d.dx, d.dy, d.dx, d.dy)))
        return painter.frame(old, new, p).y[max(int(b) + 4, 0):int(e) - 4, max(int(a) + 4, 0):int(c) - 4].astype(int)
    for p in (0.05, 0.12, 0.2):                                                 # nothing of the next one yet…
        assert np.abs(inside(flat(W, H, 40), p) - inside(flat(W, H, 200), p)).max() <= 1
    assert inside(flat(W, H, 200), 0.05).std() > 30
    for p in (0.2, 0.3, 0.4):                                                   # …and by then nothing of this one
        assert inside(flat(W, H, 200), p).std() < 3
    assert inside(flat(W, H, 200), 0.45).mean() > 180


@pytest.mark.parametrize("size", [(360, 640), (640, 360)])
def test_a_screenshot_is_entered_by_its_window_in_every_format(size, tmp_path):
    cv2 = pytest.importorskip("cv2")
    cv2.imwrite(str(tmp_path / "shot.png"), np.full((700, 1200, 3), 230, np.uint8))
    _, st = stage(*size)
    scene = make_scene({"template": "screen", "image": str(tmp_path / "shot.png"), "focus_x": 0.3, "focus_y": 0.7, "zoom": 2.5,
                        "label": "Here", "dur": 3.0}, st)
    x, y, w, h = scene.view
    assert scene.portal(2.9) == pytest.approx((x, y, x + w, y + h))
    assert tm.usable_area(scene.portal(2.9), *size) is not None


def test_a_sheet_as_narrow_as_the_frame_has_an_edge_and_a_shadow_and_a_wide_one_stays_as_it_was():
    for shape, raised in (("vertical", True), ("square", True), ("landscape", False)):
        W, H = SHAPES[shape]
        shaped = tm.Marks(area=(0.2 * W, 0.3 * H, 0.7 * W, 0.67 * H))               # an area like the frame: the sheet grows out of it
        frame = Painter("out_of", W, H, shaped, N).frame(flat(W, H, 120), flat(W, H, 120), 0.45).y.astype(int)
        old = frame[:, W // 2]                                                  # the pictures are the same gray: what is seen is the edge
        assert (old.max() - 120 > 15) == raised, shape
        assert (frame.max(axis=1) - 120 > 15).sum() < H * 0.7 or not raised
    assert tm.dive(0.1, 320, 180, (60, 60, 200, 120), leaving=True).empty == 0


def test_the_words_of_what_was_behind_come_in_late():
    placed = [Cutaway(k, "graphic", {"template": "title"}, 2.0 + 3 * k, 5.0 + 3 * k, False) for k in range(2)]
    seconds = changes.find(placed, [{}, {"transition": "out_of"}], CFG, 30, 12.0).drawn[0].n / 30
    _, st = stage()
    scene = make_scene({"template": "title", "text": "Behind", "dur": 3.0}, st)
    scene.portal = lambda t: (10.0, 10.0, 200.0, 300.0)
    since, least = wait = words_since("out_of", seconds, None, (None, 0.0), scene, 360, 640)
    assert since == least == pytest.approx(tm.WORDS_COME * seconds) and tm.WORDS_COME >= 0.6
    assert words_of(scene, None, 3.0) == {} and words_of(scene, None, 3.0, wait=wait)
    assert scene.words_level(since) == 0 and scene.words_level(since + WORDS_FADE) == 1
    scene.portal = lambda t: (120.0, 60.0, 440.0, 260.0)
    assert words_since("out_of", seconds, None, (None, 0.0), scene, 640, 360) is None       # shaped like a wide frame: as it was


# ── follow, glide ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("side", tm.SIDES)
@pytest.mark.parametrize("p", [0.15, 0.3, 0.5, 0.7, 0.85])
def test_the_tail_is_behind_the_dot(side, p):
    W, H = 1080, 1920
    way = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}[side]
    points = tm.tail(p, W, H, side, (W / 2, H / 2), (W / 2, H / 2), 0.3 / 26, 7)
    along = [x * way[0] + y * way[1] for x, y in points]
    assert all(a > b - 1e-6 for a, b in zip(along, along[1:])) and along[0] > along[-1]


def test_the_dot_has_a_thin_dark_edge():
    W, H = 360, 640
    m = tm.Marks(leave=(180, 320), land=(180, 320))
    out = Painter("follow", W, H, m, N).frame(flat(W, H, 200), flat(W, H, 200), 0.5).y
    dark = (out < 90).sum()
    assert 8 <= dark <= 0.01 * W * H


@pytest.mark.parametrize("size", [(1080, 1920), (1920, 1080)])
def test_it_leaves_by_the_right_unless_it_starts_clearly_at_another_edge(size):
    W, H = size
    for point in (None, (0.5, 0.5), (0.3, 0.75), (0.25, 0.2), (0.95, 0.05), (0.8, 0.5)):
        assert tm.side_of(point and (point[0] * W, point[1] * H), W, H) == "right", point
    assert [tm.side_of((x * W, y * H), W, H) for x, y in ((0.05, 0.5), (0.5, 0.04), (0.5, 0.97))] == ["left", "top", "bottom"]


@pytest.mark.parametrize("name", ["glide", "follow"])
def test_the_blur_leaves_one_soft_stroke_and_no_echo(name):
    W, H = 640, 360
    old = flat(W, H, 40)
    for x in range(40, W, 80):
        old.y[:, x:x + 2] = 240
    frame = Painter(name, W, H, tm.Marks(leave=(400, 180), land=(400, 180)), 21).frame(old, flat(W, H, 40), 0.4).y[300].astype(int)
    peaks = [k for k in range(8, W - 8) if frame[k] == frame[k - 6:k + 7].max() and frame[k] > 60]
    assert peaks
    k = peaks[len(peaks) // 2]
    top = (frame[k - 8:k + 9] > 40 + 0.9 * (frame[k] - 40)).sum()
    assert top <= 7                                                             # a bell: a box is flat, as wide as its reach


# ── plates and words ─────────────────────────────────────────────────────────
def probed(spec, wordless, beside=False):
    """What the graphic draws at its end: (texts and their boxes, shapes and theirs)."""
    _, st = stage()
    scene = make_scene({**spec, "dur": 3.0}, st)
    scene.figures_stay = beside
    cv = ProbeCanvas(st.W, st.H, st.measure)
    cv.wordless = wordless
    scene.draw(cv, 2.9)
    return cv.text_boxes, [box for name, box in cv.shapes if name == "fill"]


def plates(text, shapes, most):
    """The shapes a text is written on: they hold it and are not much larger."""
    x0, y0, x1, y1 = text
    return [b for b in shapes if b[0] <= x0 + 2 and b[1] <= y0 + 6 and b[2] >= x1 - 2 and b[3] >= y1 - 6
            and (b[2] - b[0]) * (b[3] - b[1]) < most * (x1 - x0) * (y1 - y0)]


@pytest.mark.parametrize("spec,word", [
    ({"template": "flip_counter", "from": 3, "to": 7, "unit": "gigabytes"}, "gigabytes"),
    ({"template": "radar", "hub": "One backup", "items": "Phone; Laptop; Camera"}, "One backup"),
    ({"template": "stamps", "items": "One; Two", "marks": "myth, true"}, "MITO"),
    ({"template": "options", "items": "One; Two"}, "o"),
    ({"template": "kinetic_title", "text": "Nobody told you", "highlight": "Nobody"}, "Nobody"),
    ({"template": "title", "text": "One", "kicker": "Chapter 1"}, "Chapter 1"),
    ({"template": "list", "items": "Lower the light; Save power"}, "Save power"),
    ({"template": "diagram", "nodes": "Phone, Router", "edges": "Phone>Router:sends"}, "sends"),
    ({"template": "line_chart", "data": "2015:12, 2018:30, 2021:75"}, "75"),
    ({"template": "versus", "left": "Phone", "right": "Laptop", "rows": "Hours:20|9; Weight:2|5"}, "Phone")])
def test_a_plate_goes_with_its_words(spec, word):
    texts, shapes = probed(spec, False)
    box = next(b for t, b in texts if t.lower() == word.lower())
    most = {"options": 25, "list": 10}.get(spec["template"], 4)
    assert plates(box, shapes, most)
    assert not plates(box, probed(spec, True)[1], most)


def test_a_letter_that_is_the_picture_of_a_tile_stays():
    class Seen(ProbeCanvas):
        def text(self, *a, **k):
            if not self.wordless:
                super().text(*a, **k)
    _, st = stage()
    scene = make_scene({"template": "radar", "hub": "Zed", "items": "Qux; Wob; Vim", "dur": 3.0}, st)
    cv = Seen(st.W, st.H, st.measure)
    cv.wordless = True
    scene.draw(cv, 2.9)
    assert {"Z", "Q", "W", "V"} <= {t for t, _ in cv.text_boxes} and cv.wordless


@pytest.mark.parametrize("spec", [{"template": "stamps", "items": "Aaa; Bbb", "marks": "myth, true"}, {"template": "options", "items": "Aaa; Bbb; Ccc"},
                                  {"template": "pile", "items": "Aaa:$1; Bbb:$2"}])
def test_so_do_the_number_or_the_letter_a_card_has_for_a_picture(spec):
    class Kept(ProbeCanvas):
        def text(self, text, *a, **k):
            if not self.wordless:
                super().text(text, *a, **k)
    _, st = stage()
    cv = Kept(st.W, st.H, st.measure)
    cv.wordless = True
    make_scene({**spec, "dur": 3.0}, st).draw(cv, 2.9)
    assert {t for t, _ in cv.text_boxes} == ({"A", "B", "C"} if spec["template"] == "options" else {"1", "2"})


def last_frame(spec, beside, W=360, H=640):
    """The graphic at its end, its words gone."""
    r, st = stage(W, H)
    scene = make_scene({**spec, "dur": 3.0}, st)
    scene.words_until, scene.figures_stay = 2.6, beside
    return np.frombuffer(bytes(list(r.frames(scene, 10, 29))[28]), np.uint8).reshape(H, W, 3).astype(int)


def near(f, color, far=40):
    rgb = [int(color[k:k + 2], 16) for k in (1, 3, 5)]
    return (np.abs(f - rgb).max(axis=2) < far).sum()


@pytest.mark.integration
def test_the_figures_of_a_counter_stay_when_the_next_one_comes_beside_it():
    spec = {"template": "flip_counter", "from": 3, "to": 7, "unit": "days"}
    ink = [near(last_frame(spec, b), "#0B0B10", 30) for b in (True, False)]
    assert ink[0] > ink[1] * 1.3


@pytest.mark.integration
def test_the_color_of_a_title_slab_does_not_light_up_the_frame_at_once():
    r, st = stage(640, 360)
    scene = make_scene({"template": "kinetic_title", "text": "Told you nobody", "highlight": "nobody", "times": "0.3, 0.6, 1.2", "dur": 2.6}, st)
    mean = np.array([np.frombuffer(bytes(f), np.uint8).mean() for f in r.frames(scene, 30, 60)])
    assert np.abs(np.diff(mean)).max() < 6                                      # (it was 13 in one frame)


# ── what lands is read ───────────────────────────────────────────────────────
def test_the_last_thing_that_lands_is_read_before_the_words_go():
    r, st = stage()
    scene = make_scene({"template": "stamps", "items": "One; Two", "marks": "myth, true", "times": "0.5, 1.5", "dur": 4.0}, st)
    words_of(scene, 1.6, 4.0)
    assert scene.words_until - WORDS_FADE - scene.settle >= READ - 1e-6 >= 0.8 - 1e-6
    words_of(scene, 1.6, 2.2)
    assert scene.words_until <= 2.2                                             # never after it is gone


def test_a_cutaway_that_waits_for_the_voice_stays_until_it_is_read():
    plan = {"shots": [{"type": "video", "source": 0, "start": 0.0, "end": 12.0, "sentence": 0}],
            "cutaways": [{"type": "graphic", "template": "stamps", "start": 2.0, "item_times": [[0, 3.0], [0, 5.0]]}]}
    tl = compute_timeline(plan, CFG)
    before = resolve(plan, tl, 30, lambda c: 0.8)[0][0]
    after = resolve({**plan, TOGETHER: True}, tl, 30, lambda c: 0.8)[0][0]
    assert after.end >= 5.0 + LANDS + READ_SECONDS - 0.05 > before.end          # a plan written before keeps its lengths


def test_the_director_waits_for_the_last_item_too():
    source, second = director._read_until({"_times": [3.0, 5.0]}, {"source": 1})
    assert (source, second) == (1, 5.0 + LANDS + READ_SECONDS)
    assert director._read_until({"template": "title"}, {"source": 1})[1] == 0.0


def test_the_keys_of_a_change_are_known_to_every_graphic():
    keys = {"transition": "through", "transition_out": "out_of", "transition_at": "0.5, 0.5", "said_at": [0, 1.0], "item_times": [[0, 1.0]]}
    assert misspelled({"template": "bars", "data": "One:1, Two:2", **keys}) == []
    assert [k for k, _ in misspelled({"template": "bars", "data": "One:1, Two:2", "transicion_a": 1})] == ["transicion_a"]
