"""`through` and `out_of` when the screen and the frame have clearly different shapes (a phone in a wide frame, a laptop in
a vertical one): the next picture stays inside the screen until its edges have left the frame."""
from __future__ import annotations

import math

import numpy as np
import pytest
from conftest import requires_ffmpeg
from test_transitions_drawn import flat, project, rendered, title

from social_video_editor.adapters.opencv.transition_painter import Painter
from social_video_editor.application import transitions as use
from social_video_editor.domain import transition_motion as tm
from social_video_editor.domain.graphics import build_theme, make_scene
from social_video_editor.domain.graphics.links import OnFrame
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.timeline import compute_timeline

N = 24
# frame, corners of the screen: from its top left one on
UPRIGHT = {"phone in landscape": ((640, 360), tm.upright((300, 60, 400, 280))),
           "laptop in vertical": ((360, 640), tm.upright((40, 300, 300, 460))),
           "phone in a square": ((400, 400), tm.upright((60, 60, 190, 340))),
           "laptop in a square": ((400, 400), tm.upright((40, 120, 350, 300)))}
TURNED = {"turned phone in landscape": ((640, 360), ((300, 66), (392, 52), (404, 292), (308, 276))),
          "turned laptop in vertical": ((360, 640), ((40, 300), (296, 316), (300, 470), (48, 448)))}
SAME = {"phone in vertical": ((360, 640), (80, 160, 240, 506)), "laptop in landscape": ((640, 360), (120, 60, 440, 260)),
        "tablet in vertical": ((360, 640), (60, 160, 270, 440)), "square in a square": ((400, 400), (80, 100, 330, 330))}


def box(quad):
    xs, ys = [x for x, _ in quad], [y for _, y in quad]
    return min(xs), min(ys), max(xs), max(ys)


def marks(quad, turned=True):
    return tm.Marks(area=box(quad), track=(quad, quad) if turned else ())


def out_by(quad, W, H):
    """How many pixels each one is out of the quad (negative: inside it)."""
    xs, ys = np.arange(W)[None, :] + 0.5, np.arange(H)[:, None] + 0.5
    return np.maximum.reduce([a * xs + b * ys + c for a, b, c in tm.sides(quad)])


def on_screen(quad, d):
    return tuple((x * d.zoom + d.dx, y * d.zoom + d.dy) for x, y in quad)


# ── what is seen ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", ["through", "out_of"])
@pytest.mark.parametrize("case", [*UPRIGHT, *TURNED])
def test_the_next_picture_never_leaves_the_screen_while_its_edges_are_seen(case, name):
    (W, H), quad = {**UPRIGHT, **TURNED}[case]
    painter = Painter(name, W, H, marks(quad, case in TURNED), N)
    still, dark, light = flat(W, H, 90), flat(W, H, 30), flat(W, H, 200)        # the picture with the screen; two to be seen in it
    seen = 0
    for k in range(1, N - 1):
        p = tm.progress(k, N)
        if name == "through":
            a, b = (painter.frame(still, inner, p).y.astype(int).copy() for inner in (dark, light))
            d = tm.dive(p, W, H, box(quad), corners=quad)
        else:
            a, b = (painter.frame(inner, still, p).y.astype(int).copy() for inner in (dark, light))
            d = tm.dive(1 - p, W, H, box(quad), corners=quad)
        apart, far = np.abs(a - b), out_by(on_screen(quad, d), W, H)
        assert not apart[far > 2.5].any(), (k, "it is seen out of the screen")
        if d.level == 1:
            assert (apart[far < -(d.corner + 3)] == 170).all(), (k, "it does not fill the screen")
            seen += int((far > 2.5).any())
    assert seen >= 8                                                            # there was something of the other one to compare with


@pytest.mark.parametrize("case", [*UPRIGHT, *TURNED])
def test_it_ends_exactly_on_the_next_picture_and_is_almost_there_before(case):
    (W, H), quad = {**UPRIGHT, **TURNED}[case]
    rng = np.random.default_rng(3)
    old, new = flat(W, H, 90), flat(W, H, 90)
    old.y[:], new.y[:] = rng.integers(20, 230, (H, W)), rng.integers(20, 230, (H, W))
    painter = Painter("through", W, H, marks(quad), N)
    for p, whole in ((0, old), (1, new)):
        frame = painter.frame(old, new, p)
        assert np.array_equal(frame.y, whole.y) and np.array_equal(frame.uv, whole.uv)
    assert (painter.frame(old, new, tm.progress(N - 2, N)).y == new.y).mean() > 0.75       # in its own place, to the pixel
    end = tm.dive(1.0, W, H, box(quad), corners=quad)
    assert end.sheet == pytest.approx((0, 0, W, H), abs=1e-6)
    assert out_by(end.window, W, H).max() < 1                                   # and the edges of the screen are out of the frame
    start = tm.dive(0.0, W, H, box(quad), corners=quad)
    assert (start.zoom, start.level, start.lit, start.empty) == (1, 0, 1, 0)


@pytest.mark.parametrize("case", [*UPRIGHT, *TURNED])
def test_the_picture_covers_what_is_seen_of_the_screen_and_the_travel_is_even(case):
    (W, H), quad = {**UPRIGHT, **TURNED}[case]
    steps = [tm.dive(k / 200, W, H, box(quad), corners=quad) for k in range(201)]
    for d in steps:
        a, b, c, e = max(d.opening[0], 0), max(d.opening[1], 0), min(d.opening[2], W), min(d.opening[3], H)
        assert d.sheet[0] <= a + 1e-6 and d.sheet[1] <= b + 1e-6 and d.sheet[2] >= c - 1e-6 and d.sheet[3] >= e - 1e-6
    size = [d.sheet[2] - d.sheet[0] for d in steps]
    assert all(b >= a - 1e-6 for a, b in zip(size, size[1:])) and size[-1] == pytest.approx(W)
    grows = [math.log(b.zoom / a.zoom) for a, b in zip(steps, steps[1:])]
    assert min(grows) >= 0 and max(grows) <= 1.32 * sum(grows) / len(grows)     # never in a rush: about its mean speed


@pytest.mark.parametrize("case", [*UPRIGHT, *TURNED])
def test_the_screen_it_lands_on_is_blank_under_the_picture_that_goes(case):
    (W, H), quad = {**UPRIGHT, **TURNED}[case]
    landing = flat(W, H, 60)
    landing.y[:, ::8] = landing.y[:, 1::8] = 220                                # strokes, as of a text
    painter = Painter("out_of", W, H, marks(quad), N)
    for p in (0.5, 0.6, 0.65, 0.7, 0.79):
        d = tm.dive(1 - p, W, H, box(quad), corners=quad)
        inner = out_by(on_screen(quad, d), W, H) < -(d.corner + 3)
        assert painter.frame(flat(W, H, 90), landing, p).y[inner].astype(int).std() < 3, p


def test_a_screen_that_comes_as_close_as_the_frame_is_still_a_travel():
    W, H = 640, 360
    quad = tm.upright((-20, -200, 700, 700))
    for k in range(25):
        d = tm.dive(k / 24, W, H, (100, 10, 250, 350), corners=quad)
        assert d.zoom >= 1 and math.isfinite(d.dx + d.dy + sum(d.sheet))


def test_the_round_corners_of_the_screen_stay_while_it_is_blank():
    (W, H), quad = UPRIGHT["phone in landscape"]
    old = flat(W, H, 60)
    old.y[60:68, 300:308] = 200                                                 # what the frame of the phone shows at a corner
    old.y[90:260, 310:390] = 120                                                # its screen
    frame = Painter("through", W, H, marks(quad), N).frame(old, flat(W, H, 120), 0.2)
    d = tm.dive(0.2, W, H, box(quad))
    x, y = (int(v) + 1 for v in on_screen(quad, d)[0])
    assert frame.y[y, x] > 150


# ── same shapes: as it was ───────────────────────────────────────────────────
@pytest.mark.parametrize("case", SAME)
def test_an_area_shaped_like_the_frame_travels_as_before(case):
    (W, H), area = SAME[case]
    assert not tm.apart(area, W, H)
    for p in (0.1, 0.5, 0.9):
        for leaving in (False, True):
            d = tm.dive(p, W, H, area, leaving)
            assert d.window is None and d == tm.dive(p, W, H, area, leaving, tm.upright(area))
    grown = tm.dive(0.95, W, H, area)
    assert (grown.opening[2] - grown.opening[0]) / (grown.opening[3] - grown.opening[1]) == pytest.approx(W / H)
    assert tm.words_wait("through", area, W, H) is None
    assert tm.words_wait("out_of", area, W, H) == (tm.WORDS_COME if H >= W else None)


def test_both_shapes_are_told_apart_both_ways():
    assert tm.apart((0, 0, 100, 200), 1920, 1080) and tm.apart((0, 0, 200, 100), 1080, 1920)
    assert tm.apart((0, 0, 100, 200), 1080, 1080) and tm.apart((0, 0, 200, 100), 1080, 1080)
    assert not tm.apart((0, 0, 300, 600), 1080, 1920) and not tm.apart((0, 0, 600, 400), 1920, 1080)


# ── too narrow ───────────────────────────────────────────────────────────────
def test_a_screen_too_narrow_to_go_into_opens_a_circle_from_it_and_says_so(capsys):
    W, H = 640, 360
    narrow = tm.Marks(area=(500, 60, 540, 200))
    for name in ("through", "out_of"):
        assert tm.drawable(name, narrow, W, H) == "wipe_circle"
        frame = Painter(name, W, H, narrow, N).frame(flat(W, H, 40), flat(W, H, 200), 0.3).y.astype(int)
        ys, xs = np.nonzero(frame > 150)
        assert abs(xs.mean() - 520) < 12 and abs(ys.mean() - 130) < 12
    assert tm.drawable("through", tm.Marks(area=(500, 60, 554, 200)), W, H) == "through"
    assert tm.drawable("through", tm.Marks(area=(500, 60, 510, 200)), W, H) == "glide"       # hardly there: as always

    class Files:
        def __getattr__(self, name):
            return lambda *a, **k: True

    joiner = use.Joiner.__new__(use.Joiner)
    joiner.svc = type("S", (), {"transitions": object(), "cache": Files()})()
    joiner.W, joiner.H, joiner.fps, joiner.cache = W, H, 30, None
    joiner._draw("through", {}, {}, 24, narrow, "shots 1–2")
    said = capsys.readouterr()
    assert "through (as wipe_circle: its screen is too narrow to go into)" in said.out + said.err


# ── where the screen is ──────────────────────────────────────────────────────
def test_the_probe_knows_the_corners_of_what_is_seen_of_a_picture():
    from social_video_editor.domain.graphics.paths import rect

    quad = ((100, 50), (180, 60), (170, 200), (110, 190))
    cv = ProbeCanvas(400, 300)
    cv.image("a.png", 10, 20, 30, 40)
    cv.save()
    cv.perspective((0, 0, 100, 200), quad)
    cv.image("b.png", 0, 0, 100, 200)
    cv.save()
    cv.clip(rect(0, 0, 100, 200))
    cv.image("c.png", -50, -10, 200, 400)                                       # larger than the screen that shows it
    cv.restore()
    cv.clip(rect(0, 0, 60, 100))
    cv.image("d.png", 30, 50, 100, 200)                                         # only a corner of it is seen: no four corners
    cv.restore()
    corners = [q for _, q, _ in cv.pictures]
    assert corners[0] == ((10, 20), (40, 20), (40, 60), (10, 60)) and corners[3] is None
    for q in corners[1:3]:
        assert np.allclose(q, quad)
    assert [b for b, _, _ in cv.pictures] == [b for name, b in cv.shapes if name == "image"]


def stage(W, H):
    pytest.importorskip("skia", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
    return SkiaGraphicRenderer().stage(W, H, build_theme())


def phone(tmp_path):
    cv2 = pytest.importorskip("cv2")
    file = tmp_path / "phone.png"
    cv2.imwrite(str(file), np.full((1300, 600, 3), 200, np.uint8))
    return str(file)


def test_a_phone_that_has_turned_gives_the_corners_of_its_screen(tmp_path):
    W, H = 640, 360
    scene = make_scene({"template": "device", "title": "Look", "image": phone(tmp_path), "dur": 3.0}, stage(W, H))
    quad, area = scene.portal_corners(2.0), scene.portal(2.0)
    assert box(quad) == pytest.approx(area) and tm.apart(area, W, H)
    assert abs(quad[0][0] - quad[3][0]) + abs(quad[0][1] - quad[1][1]) > 1      # it is not upright
    track = use.track_of(scene, OnFrame(scene), 2.0, 24, 30, OnFrame(scene).box(area, 2.0), W, H, False)
    assert len(track) == 24 and len(set(track)) > 1
    scene.portal = lambda t: (0.0, 0.0, 60.0, 60.0)                             # a pack that points at another place
    assert scene.portal_corners(2.0) is None


def test_the_window_goes_after_a_screen_that_moves_and_one_that_flies_in_stays_at_its_place():
    (W, H), quad = UPRIGHT["phone in landscape"]
    moved = tuple((x + 20, y - 8) for x, y in quad)
    m = tm.Marks(area=box(quad), track=(quad, moved))
    assert tm.corners_at(m, 0.5) == tuple((x + 10, y - 4) for x, y in quad)
    painter = Painter("through", W, H, m, N)
    for p in (0.45, 0.7, 0.9):
        now = tm.corners_at(m, p)
        d = tm.dive(p, W, H, box(quad), corners=now)
        a, b = (painter.frame(flat(W, H, 90), flat(W, H, v), p).y.astype(int).copy() for v in (30, 200))
        far = out_by(on_screen(now, d), W, H)
        assert not np.abs(a - b)[far > 2.5].any() and (np.abs(a - b)[far < -(d.corner + 3)] == 170).all()
    back = Painter("out_of", W, H, m, N)
    d = tm.dive(0.7, W, H, box(quad), corners=tm.corners_at(m, 0.3))            # `out_of` runs the way backwards, not the time
    a, b = (back.frame(flat(W, H, v), flat(W, H, 90), 0.3).y.astype(int).copy() for v in (30, 200))
    assert not np.abs(a - b)[out_by(on_screen(tm.corners_at(m, 0.3), d), W, H) > 2.5].any()
    far_away = tuple((x + 200, y) for x, y in quad)
    tiny = tuple((x / 4, y / 4) for x, y in quad)
    assert tm.steady([quad, moved], box(quad), W, H) == (quad, moved)
    for bad in (None, far_away, tiny):
        assert tm.steady([bad, bad, moved, quad], box(quad), W, H, back=True) == (moved, moved, moved, quad)
        assert tm.steady([quad, moved, bad, quad], box(quad), W, H) == (quad, moved, moved, moved)
        assert tm.steady([bad, quad], box(quad), W, H) == ()


# ── the words of the graphic that comes in ───────────────────────────────────
@pytest.mark.parametrize("size,area", [((640, 360), (300, 60, 400, 280)), ((360, 640), (40, 300, 300, 460)),
                                       ((400, 400), (60, 60, 190, 340)), ((640, 360), (500, 60, 540, 200))])
def test_its_words_wait_until_the_screen_has_almost_left(size, area):
    for name in ("through", "out_of"):
        assert tm.words_wait(name, area, *size) == tm.WORDS_LAND >= 0.8
    assert tm.words_wait("wipe_circle", area, *size) is None and tm.words_wait("through", None, *size) is None


def test_a_shot_asks_the_one_before_it_for_the_shape_of_its_screen():
    W, H = 640, 360
    st = stage(W, H)
    shots = [{"type": "graphic", "template": "title", "text": t, "dur": 3.0, "transition": n} for t, n in (("A", "cut"), ("B", "through"))]
    tl = compute_timeline({"shots": shots}, {"transitions": {}, "output": {"fps": 30}})
    asked = []

    def words(area, **more):
        before, scene = (make_scene({"template": "title", "text": t, "dur": 3.0}, st) for t in "AB")
        before.portal = lambda t: asked.append(t) or area
        tl[1].piece.data.update({"transition_at": None, **more})
        use.shot_words(scene, tl, 1, W, H, lambda i: before if i == 0 else None)
        return scene.words_from
    overlap = tl[1].overlap
    assert words((300, 60, 400, 280)) == pytest.approx(tm.WORDS_LAND * overlap)
    assert asked == [pytest.approx(3.0 - overlap)]                              # where it is when the change starts
    assert words((120, 60, 440, 260)) is None and words(None) is None
    assert words(None, transition_at="0.4, 0.2, 0.15, 0.6") == pytest.approx(tm.WORDS_LAND * overlap)


@pytest.mark.integration
@requires_ffmpeg
@pytest.mark.parametrize("size", [(320, 180), (180, 320)])
def test_a_whole_video_goes_in_and_out_of_a_phone(workspace, tmp_path, monkeypatch, size):
    W, H = size
    pytest.importorskip("skia", exc_type=ImportError)
    device = {"type": "graphic", "template": "device", "title": "Phone", "image": phone(tmp_path)}
    seen = {}

    def keep(name):
        real = getattr(use.Joiner, name)

        def spy(self, *a, **k):
            scenes = a[1] if name == "between_shots" else a[3]
            seen[name] = {i: s.words_from for i, s in scenes.items()}
            return real(self, *a, **k)
        monkeypatch.setattr(use.Joiner, name, spy)
    keep("between_shots"), keep("between_cutaways")
    marks_of, given = use.Joiner._marks, []
    monkeypatch.setattr(use.Joiner, "_marks", lambda self, *a: given.append(marks_of(self, *a)) or given[-1])
    shots = [{**device, "dur": 2.0, "transition": "cut"}, title("Inside", "through", 3.0), {**device, "dur": 6.0, "transition": "out_of"}]
    cuts = [{**device, "start": 3.4, "end": 5.8}, {**title("Again"), "start": 5.8, "end": 8.2, "transition": "through"}]
    del cuts[1]["dur"]
    _, summary = rendered(project(workspace, "phone", shots, W, H, 25, cuts))
    assert summary["duration_sec"] == pytest.approx(11.0 - 1.6, abs=0.05)
    wide, late = W > H, tm.WORDS_LAND * 0.8
    assert seen["between_shots"][1] == (pytest.approx(late) if wide else None)
    assert seen["between_shots"][2] == pytest.approx(late if wide else tm.WORDS_COME * 0.8)
    assert seen["between_cutaways"][1] == (pytest.approx(late) if wide else None)
    assert [bool(m.track) for m in given] == [wide] * 3


def test_a_picture_behind_a_shape_that_is_not_a_box_has_no_corners():
    from social_video_editor.domain.graphics.paths import poly, rect, round_rect

    def corners(shape):
        cv = ProbeCanvas(400, 400, lambda *a: 10.0)
        cv.save()
        cv.clip(shape)
        cv.image("a.png", 0, 0, 400, 400)
        return cv.pictures[0][1:]
    assert corners(rect(100, 100, 200, 100)) == (((100, 100), (300, 100), (300, 200), (100, 200)), True)
    assert corners(round_rect(100, 100, 200, 100, 20))[1] is False
    assert corners(poly([(100, 200), (200, 100), (300, 200)])) == (None, True)
