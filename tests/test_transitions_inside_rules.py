"""Going in through a screen of another shape than the frame, where it is hard: short graphics whose words must still be
read, templates that answer badly, screens that are still landing, turned the other way round or partly out of the frame."""
from __future__ import annotations

import numpy as np
import pytest
from conftest import requires_ffmpeg
from test_transitions_drawn import flat, project, rendered, title
from test_transitions_inside import N, box, on_screen, out_by, phone, stage

from social_video_editor.adapters.opencv.transition_painter import Painter
from social_video_editor.application import transitions as use
from social_video_editor.domain import transition_motion as tm
from social_video_editor.domain.graphics import make_scene
from social_video_editor.domain.graphics.links import READ, OnFrame
from social_video_editor.domain.timeline import compute_timeline

PHONE = (300.0, 60.0, 400.0, 280.0)                     # a portrait screen in a frame of 640×360
LAPTOP = (40.0, 300.0, 300.0, 460.0)                    # a wide one in 360×640


def whole(scene, dur):
    """Seconds its words are whole on screen."""
    return sum(scene.words_level(k / 100) > 0.999 for k in range(round(dur * 100))) / 100


def joiner(W, H, fps=30):
    j = use.Joiner.__new__(use.Joiner)
    j.W, j.H, j.fps, j._places = W, H, fps, {}
    return j


def shown(W, H, area=None, corners=None):
    """A graphic that says those are its portal and the corners of it."""
    scene = make_scene({"template": "title", "text": "A", "dur": 3.0}, stage(W, H))
    scene.portal = (lambda t: area) if area is not None else (lambda t: None)
    scene.portal_corners = corners if callable(corners) else lambda t: corners
    scene.layered = lambda: False                       # (no camera: the places are those of the frame)
    return scene


def leak(marks, W, H, quad, name="through"):
    """The pixels of the next picture seen out of `quad` (more than a soft edge), the most in any frame."""
    painter, most = Painter(name, W, H, marks, N), 0
    if painter.name != name:
        return 0
    for k in range(1, N - 1):
        p = tm.progress(k, N)
        still = flat(W, H, 90)
        a, b = (painter.frame(*((still, flat(W, H, v)) if name == "through" else (flat(W, H, v), still)), p).y.astype(int).copy()
                for v in (30, 200))
        d = tm.dive(p if name == "through" else 1 - p, W, H, tm.usable_area(marks.area, W, H),
                    corners=tm.corners_at(marks, p))
        most = max(most, int((np.abs(a - b)[out_by(on_screen(quad, d), W, H) > 2.5] > 0).sum()))
    return most


# ── the words are read ───────────────────────────────────────────────────────
def chain(name, second, W, H, area, after="through"):
    """device → second → title; what its words do, and what they would do if they did not wait."""
    d = second["dur"]
    shots = [title("Phone", dur=3.0), {**second, "transition": name}, *([title("Next", after, 3.0)] if after else [])]
    tl = compute_timeline({"shots": shots}, {"transitions": {}, "output": {"fps": 30}})
    door, st = shown(W, H, area), stage(W, H)
    scene, plain = (make_scene({k: v for k, v in second.items() if k != "type"}, st) for _ in "ab")
    if name == "out_of":
        scene.portal = lambda t: area
    use.shot_words(scene, tl, 1, W, H, lambda i: door if i == 0 else None)
    plain.words_until = scene.words_until
    if name == "out_of" and H >= W:
        plain.words_from = tl[1].overlap * tm.WORDS_COME
    left = d - (tl[2].overlap if after and after != "through" else 0)
    return scene, whole(scene, left), whole(plain, left)


@pytest.mark.parametrize("dur", [1.0, 1.2, 1.5, 1.8, 2.2, 3.5])
@pytest.mark.parametrize("name,W,H,area", [("through", 640, 360, PHONE), ("out_of", 640, 360, PHONE), ("through", 360, 640, LAPTOP),
                                           ("out_of", 360, 640, LAPTOP)])
def test_the_words_of_a_short_graphic_are_read_as_long_as_they_were_or_as_the_rule_says(name, W, H, area, dur):
    scene, now, before = chain(name, title("Short", dur=dur), W, H, area)
    assert now >= min(READ, before) - 0.02
    if dur >= 3:
        assert scene.words_from == pytest.approx(0.8 * tm.WORDS_LAND)           # there is room: they wait for the edges


@pytest.mark.parametrize("dur,least", [(1.0, 0.73), (1.5, READ - 0.02), (2.0, READ - 0.02)])
def test_items_that_wait_for_the_voice_are_read_too(dur, least):
    bars = {"type": "graphic", "template": "bars", "data": "A:10, B:20, C:30", "times": "0.2, 0.5, 0.8", "dur": dur}
    _, now, before = chain("through", bars, 640, 360, PHONE)
    assert now >= min(least, before) - 0.02 and before >= 0.73


@pytest.mark.parametrize("after", [None, "soft_slide", "through"])
@pytest.mark.parametrize("dur", [1.0, 1.4, 1.8])
def test_so_are_those_of_the_last_graphic_and_of_one_before_a_plain_change(after, dur):
    _, now, before = chain("through", title("Last", dur=dur), 640, 360, PHONE, after)
    assert now >= min(READ, before) - 0.02


@pytest.mark.integration
@requires_ffmpeg
def test_the_words_of_a_short_cutaway_are_read(workspace, tmp_path, monkeypatch):
    pytest.importorskip("skia", exc_type=ImportError)
    kept = {}
    real = use.Joiner.between_cutaways
    monkeypatch.setattr(use.Joiner, "between_cutaways", lambda self, *a, **k: kept.update(a[3]) or real(self, *a, **k))
    device = {"type": "graphic", "template": "device", "title": "Phone", "image": phone(tmp_path)}
    spans = [(1.0, 3.4), (3.4, 4.4), (4.4, 5.9), (7.0, 9.4), (9.4, 10.4)]        # the last one gives way to the main track
    cuts = [{**(device if k in (0, 3) else title(f"T{k}")), "start": a, "end": b, **({} if k in (0, 3) else {"transition": "through"})}
            for k, (a, b) in enumerate(spans)]
    cuts[2]["type"], cuts[4]["transition_out"] = "graphic", "wipe_circle"
    for c in cuts:
        c.pop("dur", None)
    rendered(project(workspace, "short", [title("Under", dur=12.0)], 320, 180, 25, cuts))
    way = {1: 1.0, 2: 1.5, 4: 1.0 - 1 / 3}                                      # seconds before something else comes over it
    for k, seconds in way.items():
        plain = make_scene({**kept[k].spec}, kept[k].st)
        plain.words_until = kept[k].words_until
        assert whole(kept[k], seconds) >= min(READ, whole(plain, seconds)) - 0.05, k


# ── what a template answers ──────────────────────────────────────────────────
@pytest.mark.parametrize("area", [(300.0, 60.0, 300.0, 280.0), (300.0, 60.0, 400.0, 60.0), (300.0, 60.0, 300.0, 60.0),
                                  (float("nan"), 60.0, 400.0, 280.0)])
@pytest.mark.parametrize("name", ["through", "out_of"])
def test_a_portal_without_width_or_height_is_no_place_to_go_into(area, name):
    W, H = 640, 360
    scene = shown(W, H, area)
    marks = joiner(W, H)._marks(name, None, (scene, 2.0), (scene, 0.8), None)
    assert tm.drawable(name, marks, W, H) == "glide"
    use.words_since(name, 0.8, None, (scene, 2.0), scene, W, H)


TILTED = ((305.0, 60.0), (400.0, 72.0), (392.0, 280.0), (300.0, 268.0))
NAN = float("nan")


@pytest.mark.parametrize("bad", [(*TILTED[:3], (NAN, 268.0)), (*TILTED[:3], (300.0, float("inf"))), [v for c in TILTED for v in c],
                                 [(*c, 1.0) for c in TILTED], "abcd", ("12", "34", "56", "78"), (None,) * 4, 7, TILTED[:3], [], {},
                                 np.zeros((4, 2)), np.zeros(0)])
def test_corners_that_are_not_four_points_count_as_none(bad):
    W, H = 640, 360
    marks = joiner(W, H)._marks("through", None, (shown(W, H, PHONE, bad), 2.0), (None, 0.8), None)
    assert all(q == tm.upright(PHONE) for q in marks.track)
    assert np.isfinite(tm.dive(0.5, W, H, PHONE, corners=tm.corners_at(marks, 0.5)).sheet).all()


@pytest.mark.parametrize("given", [np.array(TILTED), [list(c) for c in TILTED], [np.array(c, np.float32) for c in TILTED]])
def test_corners_in_an_array_or_in_lists_are_as_good(given):
    W, H = 640, 360
    marks = joiner(W, H)._marks("through", None, (shown(W, H, box(TILTED), given), 2.0), (None, 0.8), None)
    assert np.allclose(marks.track, [TILTED] * len(marks.track)) and "array" not in repr(marks) and "np." not in repr(marks)


def test_an_error_of_the_template_is_told_like_one_of_its_portal():
    def broken(t):
        raise RuntimeError("the screen is not there yet")
    W, H = 640, 360
    for scene in (shown(W, H, PHONE, broken), shown(W, H, PHONE)):
        if scene.portal_corners is not broken:
            scene.portal = broken
        with pytest.raises(RuntimeError, match="not there yet"):
            joiner(W, H)._marks("through", None, (scene, 2.0), (None, 0.8), None)


# ── the window is on the screen, however it stands ───────────────────────────
@pytest.mark.parametrize("order", [(0, 1, 2, 3), (0, 3, 2, 1), (1, 0, 3, 2), (2, 3, 0, 1), (0, 2, 1, 3)])
def test_corners_in_any_order_give_the_same_window(order):
    W, H = 640, 360
    given = tuple(TILTED[k] for k in order)
    marks = joiner(W, H)._marks("through", None, (shown(W, H, box(TILTED), given), 2.0), (None, 0.8), None)
    assert leak(marks, W, H, TILTED) == 0


@pytest.mark.parametrize("name", ["through", "out_of"])
@pytest.mark.parametrize("dx,dy", [(0, 0), (190, 0), (-200, 60), (60, 130)])
def test_a_turned_screen_partly_out_of_the_frame_keeps_the_picture_inside(name, dx, dy):
    W, H = 360, 360
    a, w, h = np.radians(9), 93, 127                                            # 560 × 760 in 1080 × 1080
    quad = tuple((180 + dx + x * np.cos(a) - y * np.sin(a), 180 + dy + x * np.sin(a) + y * np.cos(a))
                 for x, y in ((-w, -h), (w, -h), (w, h), (-w, h)))
    quad = tuple((float(x), float(y)) for x, y in quad)
    scene = shown(W, H, box(quad), quad)
    marks = joiner(W, H)._marks(name, None, (scene, 2.0), (scene, 0.8), None)
    if tm.apart(tm.usable_area(box(quad), W, H), W, H):
        assert leak(marks, W, H, quad, name) == 0


@pytest.mark.parametrize("quad", [tm.upright((560.0, 40.0, 700.0, 320.0)), ((-40.0, 60.0), (70.0, 40.0), (90.0, 300.0), (-20.0, 330.0)),
                                  tm.upright((250.0, 120.0, 350.0, 420.0))])
def test_the_camera_never_looks_past_the_edge_of_the_picture(quad):
    W, H = 640, 360
    area = tm.usable_area(box(quad), W, H)
    assert tm.apart(area, W, H)
    for k in range(1, 40):
        d = tm.dive(k / 40, W, H, area, corners=quad)
        assert d.dx <= 1e-6 and d.dy <= 1e-6 and W * d.zoom + d.dx >= W - 1e-6 and H * d.zoom + d.dy >= H - 1e-6
    end = tm.dive(1.0, W, H, area, corners=quad)
    assert out_by(end.window, W, H).max() < 1 and end.sheet == pytest.approx((0, 0, W, H), abs=1e-6)


def places(scene, W, H, n):
    return [OnFrame(scene).corners(scene.portal_corners(k / 30), k / 30) for k in range(n)]


@pytest.mark.parametrize("kind,W,H", [("phone", 1280, 720), ("laptop", 720, 1280), ("laptop", 720, 720), ("phone", 720, 720)])
def test_the_window_stays_on_a_device_that_is_still_landing(kind, W, H, tmp_path):
    cv2 = pytest.importorskip("cv2")
    file = tmp_path / "shot.png"
    cv2.imwrite(str(file), np.full((1300, 600, 3) if kind == "phone" else (800, 1280, 3), 200, np.uint8))
    scene = make_scene({"template": "device", "title": "Look", "image": str(file), "device": kind, "dur": 4.0}, stage(W, H))
    marks = joiner(W, H)._marks("out_of", None, (None, 3.0), (scene, 0.8), None)
    assert marks.track
    area = tm.usable_area(marks.area, W, H)
    for k, real in enumerate(places(scene, W, H, 24)[1:-1], 1):
        p = tm.progress(k, 24)
        d = tm.dive(1 - p, W, H, area, corners=tm.corners_at(marks, p))
        off = out_by(on_screen(real, d), W, H)
        over = (out_by(d.window, W, H) < 0) & (off > 0)
        assert off[over].max(initial=0) <= 4 and over.mean() < 0.005, (k, off[over].max(), over.mean())


def test_the_corners_of_what_comes_out_are_followed_back_from_the_end():
    W, H = 640, 360
    land = tm.upright(PHONE)

    def corners(t):                                     # it lands from far away in the first 0.3 s
        far = max(0.3 - t, 0) * 1500
        return tuple((x + far, y) for x, y in land)
    scene = shown(W, H, PHONE, corners)
    marks = joiner(W, H)._marks("out_of", None, (None, 2.0), (scene, 0.8), None)
    assert len(marks.track) > 1 and marks.track[-1] == land


# ── its corners ──────────────────────────────────────────────────────────────
def test_a_window_with_square_corners_is_filled_up_to_them(tmp_path):
    W, H = 640, 360
    scene = make_scene({"template": "screen", "image": phone(tmp_path), "dur": 3.0, "frame": "browser"}, stage(W, H))
    marks = joiner(W, H)._marks("through", None, (scene, 2.0), (None, 0.8), None)
    assert tm.apart(marks.area, W, H) and marks.square
    quad = tm.corners_at(marks, 0.42)
    d = tm.dive(0.42, W, H, tm.usable_area(marks.area, W, H), corners=quad, square=True)
    painter = Painter("through", W, H, marks, N)
    a, b = (painter.frame(flat(W, H, 90), flat(W, H, v), 0.42).y.astype(int).copy() for v in (30, 200))
    assert (np.abs(a - b)[out_by(on_screen(quad, d), W, H) < -3] >= 160).all()


def test_the_glass_of_a_phone_and_an_area_of_the_plan_keep_round_corners(tmp_path):
    W, H = 640, 360
    scene = make_scene({"template": "device", "title": "Look", "image": phone(tmp_path), "dur": 3.0}, stage(W, H))
    assert not joiner(W, H)._marks("through", None, (scene, 2.0), (None, 0.8), None).square
    assert not joiner(W, H)._marks("through", (0.4, 0.2, 0.15, 0.6), (scene, 2.0), (None, 0.8), None).square
