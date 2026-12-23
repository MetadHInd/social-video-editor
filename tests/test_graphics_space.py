"""Camera, solids and the order they are painted in (domain/graphics/space.py)."""
from __future__ import annotations

import math
import random
from dataclasses import replace

import numpy as np
import pytest

from social_video_editor.domain.graphics import RecordingCanvas, Stage, build_theme, colors, paths
from social_video_editor.domain.graphics import space as sp
from social_video_editor.domain.graphics import timeline
from social_video_editor.domain.graphics.space import (Camera, Light, Look, box, corners, cylinder, draw, extrude, flatten,
                                                       ground, ground_grid, paint_order, shade, shadow_path, slab)

BLUE, RED = "#2F7BFF", "#FF3040"
FRAMES = {"vertical": (60.0, 150.0, 950.0, 1480.0), "landscape": (150.0, 110.0, 1770.0, 885.0)}


def near(p, q, tol=1e-6):
    assert len(p) == len(q) and all(math.isclose(a, b, abs_tol=tol) for a, b in zip(p, q)), (p, q)


# ── camera ───────────────────────────────────────────────────────────────────
def test_projection_known_values():
    cam = Camera(distance=10, fov=90, size=200, center=(500, 300))     # focal: 100 px
    near(cam.project((0, 0, 0)), (500, 300, 10))
    near(cam.project((1, 2, 0)), (510, 280, 10))                       # up in the world is up on the screen
    near(cam.project((1, 0, 5)), (520, 300, 5))                        # twice as near, twice as large
    near(Camera(yaw=90, distance=10, fov=90, size=200).project((0, 0, 1)), (-10, 0, 10))
    near(Camera(pitch=90, distance=10, fov=90, size=200).project((0, 0, 1)), (0, 10, 10))
    flat = Camera(distance=10, fov=90, size=200, ortho=True)
    near(flat.project((1, 1, 5)), (10, -10, 5))                        # no perspective


def test_isometric_shows_the_three_axes_alike():
    cam = Camera.isometric()
    o = cam.project((0, 0, 0))[:2]
    lengths = [math.dist(o, cam.project(p)[:2]) for p in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    near(lengths, [lengths[0]] * 3)


def test_camera_by_position():
    cam = Camera.at((3, 4, 5), (1, 1, 1), fov=40)
    near(cam.eye, (3, 4, 5))
    near(cam.project((1, 1, 1)), (0, 0, math.sqrt(29)))
    for bad in ({"distance": 0}, {"fov": 180}, {"size": -1}):
        with pytest.raises(ValueError):
            Camera(**bad)


@pytest.mark.parametrize("frame", FRAMES.values(), ids=FRAMES)
@pytest.mark.parametrize("cam", [Camera(), Camera(-35, 20, fov=60), Camera(120, 70), Camera.isometric()], ids=str)
def test_fit_fills_the_box_without_leaving_it(cam, frame):
    solids = [box(5, 0, 2, 1, 7, 1, BLUE), cylinder(-3, 0, -4, 2, 1, RED), slab(20, 0, 0, 1, 2, 0.1, 0.1, BLUE)]
    spots = [cam.fit(corners(solids), frame).project(p) for p in corners(solids)]
    xs, ys = [p[0] for p in spots], [p[1] for p in spots]
    x0, y0, x1, y1 = frame
    assert min(xs) >= x0 - 1e-3 and max(xs) <= x1 + 1e-3 and min(ys) >= y0 - 1e-3 and max(ys) <= y1 + 1e-3
    assert all(p[2] > 0 for p in spots)
    assert max((max(xs) - min(xs)) / (x1 - x0), (max(ys) - min(ys)) / (y1 - y0)) > 0.999
    near(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), ((x0 + x1) / 2, (y0 + y1) / 2), 1e-3)


def test_fit_of_nothing_and_of_one_point():
    with pytest.raises(ValueError, match="nothing to fit"):
        Camera().fit([], (0, 0, 10, 10))
    near(Camera().fit([(4, 5, 6)], (0, 0, 100, 60)).project((4, 5, 6))[:2], (50, 30))


# ── solids ───────────────────────────────────────────────────────────────────
def fills(cv):
    return [c for c in cv.calls if c[0] == "fill"]


def painted(solids, cam, **look):
    cv = RecordingCanvas(1000, 1000)
    draw(cv, solids, cam, look=Look(shadow=None, **look))
    return cv


@pytest.mark.parametrize("cam, faces", [(Camera(), 1), (Camera(yaw=30), 2), (Camera(30, 20), 3), (Camera(200, -20), 3),
                                        (Camera(pitch=90), 1), (Camera(ortho=True), 1), (Camera.isometric(), 3)], ids=str)
def test_hidden_faces_are_not_drawn(cam, faces):
    s = box(0, -0.5, 0, 1, 1, 1, BLUE)
    n = len(fills(painted([s], cam)))
    assert n == (1 if faces == 1 else faces + 1)                       # + the shape under them that closes the seams
    assert sum(s.face(f, cam).visible for f in sp.FACES) == faces


def test_faces_get_different_light_and_top_is_lighter_than_the_dark_side():
    drawn = {c[2] for c in fills(painted([box(0, 0, 0, 1, 1, 1, BLUE)], Camera(30, 20)))[1:]}      # the first: under them
    assert len(drawn) == 3
    tones = [colors.to_oklab(shade(BLUE, t / 10))[0] for t in range(11)]
    assert tones == sorted(tones) and shade(BLUE, sp.BASE_TONE) != shade(BLUE, 0.2)


def test_face_corners_read_like_a_page():
    s = slab(0, 0, 0, 2, 4, 0.2, 0.3, BLUE)
    f = s.face("front", Camera(distance=20))
    tl, tr, br, bl = f.corners
    assert tl[0] < tr[0] and tl[1] < bl[1] and br == pytest.approx((tr[0], bl[1]))
    assert f.aspect == pytest.approx(0.5) and f.at(0.5, 0.5) == pytest.approx((0, f.at(0, 0.5)[1]))
    back = s.face("back", Camera(180, distance=20))                    # behind it, its back also reads left to right
    assert back.visible and back.corners[0][0] < back.corners[1][0]
    page = f.place(paths.rect(0, 0, 50, 100), 50, 100).bounds()
    assert page == pytest.approx((tl[0], tl[1], br[0], br[1]))
    with pytest.raises(ValueError, match="unknown face 'side'"):
        s.face("side", Camera())


def test_turned_and_moved():
    s = box(0, 0, 0, 2, 2, 2, BLUE)
    near(s.turned(yaw=90).point(0, 0, 1), (1, 1, 0))                   # its front looks to the right
    near(s.turned(pitch=90).point(0, 1, 0), (0, 1, 1))                 # its top comes forward
    near(s.turned(roll=90).point(0, 1, 0), (-1, 1, 0))
    near(s.turned(yaw=180, about=(5, 0, 0)).moved(0, 1, 0).center, (10, 2, 0))


# ── extrusions ───────────────────────────────────────────────────────────────
SQUARE_RING = paths.Path(paths.rect(0, 0, 90, 90).cmds + paths.poly([(30, 30), (30, 60), (60, 60), (60, 30)]).cmds)


def area(o):
    return sum(sp._area([o.points[i] for i in ring]) for ring in o.loops)


def test_holes_stay_open_and_overlaps_become_one_shape():
    ring = extrude(SQUARE_RING, 1, BLUE, height=9).outline
    assert len(ring.loops) == 2 and area(ring) == pytest.approx(81 - 9, rel=1e-4) and not ring.convex
    cross = paths.Path(paths.rect(0, 40, 120, 40).cmds + paths.rect(40, 0, 40, 120).cmds)
    plus = extrude(cross, 1, BLUE, height=12).outline
    assert len(plus.loops) == 1 and area(plus) == pytest.approx(144 - 4 * 16, rel=1e-4)
    side_by_side = paths.Path(paths.rect(0, 0, 50, 50).cmds + paths.rect(50, 0, 50, 50).cmds)
    assert area(extrude(side_by_side, 1, BLUE, height=1).outline) == pytest.approx(2, rel=1e-4)
    assert len(side_by_side.cmds) == 10 and len(extrude(side_by_side, 1, BLUE).outline.loops) == 1


def test_extrusion_stands_where_it_is_told_whatever_the_direction_it_was_drawn():
    pts = [(10, 10), (40, 10), (40, 70), (10, 70)]
    for order in (pts, pts[::-1]):
        s = extrude(order, 2, BLUE, at=(5, 1, 0), height=3)
        near(s.size, (1.5, 3, 2))
        near((min(p[1] for p in s.corners()), max(p[1] for p in s.corners())), (1, 4))
        assert area(s.outline) == pytest.approx(4.5) and s.outline.convex
    for bad in ([(0, 0), (1, 1)], []):
        with pytest.raises(ValueError):
            extrude(bad, 1, BLUE) if bad else extrude(paths.Path(), 1, BLUE)


def test_the_line_around_overlapping_loops_skips_what_is_inside():
    a, b = [(0, 0), (4, 0), (4, 4), (0, 4)], [(2, 2), (6, 2), (6, 6), (2, 6)]
    hidden = [(1, 1), (1.5, 1), (1.5, 1.5), (1, 1.5)]
    assert sum(paths.length(line) for line in sp._outer([a, b, hidden])) == pytest.approx(24)
    assert sum(paths.length(line) for line in sp._outer([a, hidden[::-1]])) == pytest.approx(18)      # a hole


def test_flatten_follows_the_curve():
    (contour,) = flatten(paths.circle(50, 50, 40).moved(7, 0))
    assert all(math.dist(p, (57, 50)) == pytest.approx(40, abs=0.08) for p in contour) and len(contour) >= 24
    word = RecordingCanvas(10, 10).text_path("a b", 0, 0, "display", 100)
    assert len(flatten(word)) == 2                                     # works without a drawing library too


def test_letters_of_the_real_canvas_keep_their_holes():
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    cv = SkiaGraphicRenderer()._canvas(Stage(500, 500, build_theme()))
    for text, loops in (("8", 3), ("a", 2), ("l", 1), ("8a", 5)):
        assert len(extrude(cv.text_path(text, 0, 0, "display", 200), 0.3, BLUE, height=1).outline.loops) == loops, text
    # seen from the front, the ground color shows through the two holes of the 8 and not between its faces
    cv.fill(paths.rect(0, 0, 500, 500), "#00FF00")
    s = extrude(cv.text_path("8", 0, 0, "display", 200), 0.3, BLUE, height=1, cap=RED)
    draw(cv, [s], Camera(fov=10).fit(corners([s]), (100, 50, 400, 450)), look=Look(shadow=None))
    column = [tuple(int(v) for v in p) for p in cv.rgb()[:, 250]]
    runs = [c for i, c in enumerate(column) if c != column[i - 1] and c == (0, 255, 0)]
    assert len(runs) == 3                                              # hole, hole, below


# ── order ────────────────────────────────────────────────────────────────────
def names(solids, cam):
    return [s.name for s in paint_order(solids, cam)]


def test_tall_beside_short_from_every_side():
    """The case where sorting by the distance of the centers fails."""
    tall, short = box(0, 0, 0, 1, 12, 1, BLUE, name="tall"), box(0, 0, 1.2, 1, 0.5, 1, RED, name="short")
    cam = Camera(0, 50, distance=9)
    assert math.dist(cam.eye, tall.center) < math.dist(cam.eye, short.center)
    assert names([tall, short], cam) == names([short, tall], cam) == ["tall", "short"]
    assert names([tall, short], Camera(180, 50, distance=9)) == ["short", "tall"]


def test_a_stack_from_above_and_from_below():
    coins = [cylinder(0, i * 0.2, 0, 1, 0.2, BLUE, name=str(i)) for i in range(5)]
    mixed = [coins[i] for i in (3, 0, 4, 2, 1)]
    assert names(mixed, Camera(20, 30)) == list("01234")
    assert names(mixed, Camera(20, -30)) == list("43210")


def _ray(cam, x, y):
    """(origin, direction) of what is seen at a pixel."""
    r, u, b = cam.axes
    k = cam.distance / cam.focal
    p = sp._add(sp._add(cam.target, r, (x - cam.center[0]) * k), u, -(y - cam.center[1]) * k)
    return (sp._add(p, b, 1000), sp._sub((0, 0, 0), b)) if cam.ortho else (cam.eye, sp._unit(sp._sub(p, cam.eye)))


def _hits(s, origin, d):
    """Where a ray enters a solid: (distance, wall normal or None for a cap), by brute force."""
    u, v, w = s.frame
    o = sp._sub(origin, s.center)
    (ou, ov, ow), (du, dv, dw) = [[sp._dot(q, a) for a in (u, v, w)] for q in (o, d)]
    pts, out, h = s.outline.points, [], s.depth / 2
    edges = [(pts[a], pts[b]) for a, b, *_ in s.outline.walls]
    for wall, (p, q) in zip(s.outline.walls, edges):
        eu, ev = q[0] - p[0], q[1] - p[1]
        det = du * ev - dv * eu
        if abs(det) > 1e-12:
            t = ((p[0] - ou) * ev - (p[1] - ov) * eu) / det
            r = ((p[0] - ou) * dv - (p[1] - ov) * du) / det
            if 0 <= r <= 1 and t > 0 and abs(ow + t * dw) <= h:
                out.append((t, wall[2:4]))
    if abs(dw) > 1e-12:
        for end in (-h, h):
            t = (end - ow) / dw
            if t > 0 and sp._inside(ou + t * du, ov + t * dv, edges):
                out.append((t, None))
    return min(out, default=None, key=lambda x: x[0])


CAMERAS = [Camera(yaw, pitch, fov=fov) for yaw in (0, 37, 90, 160, 251, 315) for pitch, fov in ((8, 50), (35, 30), (75, 60))]
CAMERAS += [Camera.isometric(), Camera(200, 20, ortho=True), Camera(15, -25)]


@pytest.mark.parametrize("seed", range(6))
def test_order_is_what_a_ray_sees(seed):
    """Many separate solids of all kinds: at every pixel tried, the last one painted is the nearest."""
    rnd = random.Random(seed)
    solids = []
    ell = [(0, 0), (30, 0), (30, 70), (100, 70), (100, 100), (0, 100)]
    for i in range(16):
        x, z = i % 4 * 1.5, i // 4 * 1.5
        h, turn = rnd.choice((0.2, 0.8, 3, 5)), rnd.uniform(0, 360)
        s = rnd.choice((lambda: box(x, 0, z, 1.0, h, 1.0, BLUE), lambda: cylinder(x, 0, z, 0.7, h, BLUE),
                        lambda: slab(x, 0, z, 1.0, h, 0.2, 0.1, BLUE), lambda: extrude(ell, 0.4, BLUE, at=(x, 0, z), height=1)))()
        solids.append(s.turned(yaw=turn))
        if rnd.random() < 0.4:                                         # and something resting on top
            solids.append(cylinder(x, h if s.size[1] == h else 1.0, z, 0.3, 0.4, RED))
    rnd.shuffle(solids)
    tried = 0
    for cam in CAMERAS:
        cam = cam.fit(corners(solids), (0, 0, 600, 600))
        order = paint_order(solids, cam)
        assert len(order) == len(solids)
        for _ in range(120):
            ray = _ray(cam, rnd.uniform(0, 600), rnd.uniform(0, 600))
            hits = [(hit[0], i) for i, s in enumerate(order) if (hit := _hits(s, *ray))]
            if len(hits) > 1:
                tried += 1
                first, second = sorted(hits)[:2]
                assert first[1] == max(i for _, i in hits) or second[0] - first[0] < 1e-3
    assert tried > 150


@pytest.mark.parametrize("shape", [SQUARE_RING, [(0, 0), (100, 0), (100, 30), (30, 30), (30, 70), (100, 70), (100, 100), (0, 100)],
                                   paths.Path(paths.circle(50, 50, 50).cmds + paths.circle(50, 130, 40).cmds)],
                         ids=("ring", "C", "two circles"))
def test_walls_inside_one_solid_are_what_a_ray_sees(shape):
    rnd, tried = random.Random(1), 0
    s = extrude(shape, 1.2, BLUE, height=2).turned(yaw=20, pitch=10)
    for cam in CAMERAS:
        cam = cam.fit(corners([s]), (0, 0, 600, 600))
        walls, cap = sp._facing(s, s.outline, None if cam.ortho else cam.eye, cam.axes[2])
        u, v, w = s.frame
        quads = []
        for a, b, *_ in walls:
            ends = [sp._add(sp._add(s.center, u, s.outline.points[i][0]), v, s.outline.points[i][1]) for i in (a, b)]
            h = s.depth / 2
            quads.append([cam.project(p)[:2] for p in (sp._add(ends[0], w, -h), sp._add(ends[1], w, -h),
                                                       sp._add(ends[1], w, h), sp._add(ends[0], w, h))])
        for _ in range(80):
            x, y = rnd.uniform(0, 600), rnd.uniform(0, 600)
            hit = _hits(s, *_ray(cam, x, y))
            if hit and hit[1]:                                         # a wall is what is seen there
                over = [wall for wall, q in zip(walls, quads) if sp._inside(x, y, list(zip(q, (*q[1:], q[0]))))]
                near(over[-1][2:4], hit[1], 1e-4)
                tried += 1
    assert tried > 200


def test_solids_in_a_ring_are_all_painted():
    """Three planks, each over the next: no order is right, but nothing is lost and it is always the same."""
    plank = box(0, 0, 0.8, 3, 0.2, 0.4, BLUE).turned(roll=8)
    ring = [plank.turned(yaw=120 * i, about=(0, 0, 0)) for i in range(3)]
    cam = Camera(0, 80)
    order = paint_order(ring, cam)
    assert len(order) == 3 and [id(s) for s in order] == [id(s) for s in paint_order(ring, cam)]


# ── drawing ──────────────────────────────────────────────────────────────────
def scene():
    return [box(0, 0, 0, 1, 3, 1, BLUE), cylinder(2, 0, 0, 0.6, 0.3, "#FFB000"), extrude(SQUARE_RING, 0.4, RED, at=(4, 0, 1), height=1)]


def test_ink_halftone_and_shadow_follow_the_look():
    cam = Camera(40, 25).fit(corners(scene()), FRAMES["vertical"])
    flat = painted(scene(), cam)
    assert flat.count("stroke") == flat.count("halftone") == 0
    printed = Look.of(Stage(1080, 1920, build_theme({"stroke": {"outline": 6}, "halftone": {"shadow_offset": 9}})))
    assert printed.outline == 6 and printed.edge == 3 and printed.dots
    cv = RecordingCanvas(1080, 1920)
    draw(cv, scene(), cam, look=printed)
    widths = [c[3] for c in cv.calls if c[0] == "stroke"]
    assert set(widths) == {6, 3} and widths.count(6) >= 3             # the silhouettes, and thinner edges inside
    assert cv.calls[0][0] == "halftone" and cv.count("halftone") > 1   # the shadow first, then the dark faces
    assert Look.of(Stage(1080, 1920, build_theme())).outline == 0


def test_shadow_falls_away_from_the_light():
    cam = Camera(0, 90, ortho=True, size=100)                          # from above: right is +x, down is +z
    pole = [box(0, 0, 0, 1, 4, 1, BLUE)]
    x0, y0, x1, y1 = shadow_path(pole, cam, Light((-1, 1, 0))).bounds()
    k = cam.focal / cam.distance
    near((x0 / k, y0 / k, x1 / k, y1 / k), (-0.5, -0.5, 4.5, 0.5))
    assert not shadow_path(pole, cam, Light((0, -1, 0))).cmds          # light from below
    assert not shadow_path(pole, Camera(0, -30)).cmds                  # the ground is seen from below


def test_content_on_a_face_is_drawn_before_what_is_in_front():
    solids = [slab(0, 0, 0, 1, 2, 0.1, 0.1, BLUE, name="phone"), box(0, 0, 1, 0.5, 0.5, 0.5, RED, name="cube")]
    cv = RecordingCanvas(100, 100)
    draw(cv, solids, Camera(10, 10), after=lambda s: cv.text(s.name, 0, 0, "label", 10, "#FFFFFF"))
    assert cv.texts() == ["phone", "cube"] and cv.calls[-1][0] == "text"
    after_phone = cv.calls[[c[:2] for c in cv.calls].index(("text", "phone")) + 1:]
    assert any(c[0] == "fill" for c in after_phone)


def test_what_is_behind_the_camera_is_cut():
    cam = Camera(0, 10, distance=5)
    for path in (ground(cam, -50, -50, 50, 50), ground_grid(cam, -50, -50, 50, 50, 10)):
        assert path.cmds and all(math.isfinite(v) for c in path.cmds for v in c[1:])
    behind, across = box(0, 0, 60, 1, 1, 1, BLUE), box(2, -1, 0, 1, 1, 40, RED)
    assert [s.color for s in paint_order([behind, across], cam)] == [RED]
    assert fills(painted([across], cam))
    cam_of_grid = Camera(0, 90, ortho=True)
    assert sum(c[0] == "M" for c in ground_grid(cam_of_grid, 0, 0, 3, 2, 1).cmds) == 4 + 3


def test_drawing_is_deterministic():
    def calls(solids):
        cv = RecordingCanvas(1080, 1920)
        draw(cv, solids, Camera(33, 21).fit(corners(solids), FRAMES["vertical"]), look=Look(outline=5, edge=2, dots=(11, 45, 2)))
        return cv.calls
    solids = scene()
    first = calls(solids)
    sp._outline.cache_clear()
    sp._rounded.cache_clear()
    assert calls(scene()) == first == calls(solids)


def test_wrong_numbers_and_colors_say_so_when_the_solid_is_made():
    nan, inf = math.nan, math.inf
    for make in (lambda: box(0, 0, 0, 1, nan, 1, BLUE), lambda: cylinder(0, 0, 0, inf, 1, BLUE), lambda: box(nan, 0, 0, 1, 1, 1, BLUE),
                 lambda: extrude(SQUARE_RING, nan, BLUE), lambda: slab(0, 0, 0, 1, 1, 1, nan, BLUE),
                 lambda: box(0, 0, 0, 1, 1, 1, BLUE).turned(yaw=nan), lambda: box(0, 0, 0, 1, 1, 1, BLUE).moved(inf),
                 lambda: Camera(yaw=nan), lambda: Camera(target=(0, inf, 0)), lambda: Camera(distance=nan), lambda: Light((nan, 1, 0)).direction,
                 lambda: Camera().fit([(0, 0, 0), (inf, 1, 1)], (0, 0, 10, 10)), lambda: Camera().fit([(0, nan, 0)], (0, 0, 10, 10)),
                 lambda: Camera().fit([(0, 0, 0)], (0, 0, 10, nan)), lambda: ground(Camera(), 0, 0, inf, 1)):
        with pytest.raises(ValueError, match="finite numbers|greater than 0"):
            make()
    for color, cap in (("blue", None), (BLUE, "#FFF"), (None, None)):
        with pytest.raises(ValueError, match="not a color for a solid.*#RRGGBB"):
            cylinder(0, 0, 0, 1, 1, color, cap=cap)


@pytest.mark.parametrize("size", [0, -0.3])
def test_a_size_of_nothing_draws_nothing(size):
    """A spring that shrinks something goes under 0 on the way: the render goes on."""
    gone = [box(0, 0, 0, 1, size, 1, BLUE), cylinder(0, 0, 0, size, 1, BLUE), slab(0, 0, 0, 1, 2, size, 0.1, BLUE),
            extrude(SQUARE_RING, 1, BLUE, height=size), extrude(SQUARE_RING, size, BLUE)]
    cam, seen = Camera(30, 20), []
    cv = RecordingCanvas(100, 100)
    draw(cv, gone, cam, look=Look(outline=5, edge=2), after=seen.append)
    assert not cv.calls and not seen and not paint_order(gone, cam) and not shadow_path(gone, cam).cmds
    assert all(not s.face("front", cam).visible and math.isfinite(s.face("front", cam).aspect) for s in gone)
    assert all(math.isfinite(v) for p in corners(gone) for v in p)
    spring = [tl.value("h", t / 60) for tl in [timeline.spring("h", 0.05, "plop", start=3.0)] for t in range(250)]
    assert min(spring) < 0
    for h in spring:
        draw(cv, [box(0, 0, 0, 1, h, 1, BLUE).turned(yaw=h)], cam)


def test_a_solid_under_the_ground_casts_no_shadow():
    cam = Camera(30, 30)
    assert not shadow_path([box(0, -3, 0, 1, 2, 1, BLUE), box(0, -2, 0, 1, 2, 1, BLUE)], cam).cmds
    assert shadow_path([box(0, -1, 0, 1, 2, 1, BLUE)], cam).cmds


def test_sides_of_a_circle_follow_its_size_and_stay_during_a_shot():
    frame = (0, 0, 1000, 1000)
    coin = cylinder(0, 0, 0, 1, 0.2, BLUE)

    def sides(cam, s=coin):
        return len(sp._seen(s.outline, cam).points)
    big, small = Camera(0, 60).fit(corners([coin]), frame), Camera(0, 60).fit([(20, 0, 0), (-20, 0, 0)], frame)
    assert sides(small) == 32 < sides(big) <= 256
    pixels = big.detail
    assert pixels * (1 - math.cos(math.pi / sides(big))) < sp.ROUND_ERROR + 1e-9
    assert {sides(replace(big.turned(yaw=d), distance=big.distance * k)) for d in range(0, 360, 30) for k in (0.5, 1, 3)} == {sides(big)}
    assert sides(Camera(0, 60, size=1e7)) == 256                       # never more than that
    plate = slab(0, 0, 0, 2, 4, 0.1, 0.2, BLUE)
    assert sides(big, plate) - 4 < sides(big)                          # a small corner needs fewer pieces


def test_dots_fade_in():
    def alpha(yaw):
        cv = painted([box(0, 0, 0, 1, 1, 1, BLUE).turned(yaw=yaw)], Camera(), dots=(11, 45, 2.0))
        dots = [c[6] for c in cv.calls if c[0] == "halftone"]
        return cv.count("fill"), max(dots, default=0.0)
    alphas = [alpha(d / 2) for d in range(360)]
    values = [a for _, a in alphas]
    assert min(values) == 0 and 0.7 * Look().dots_alpha < max(values) <= Look().dots_alpha
    steps = [abs(a - b) for (n, a), (m, b) in zip(alphas, alphas[1:]) if n == m]          # the same faces are seen
    assert len(steps) > 300 and max(steps) < 0.1 * max(values)


# ── pixels ───────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def canvas():
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    return SkiaGraphicRenderer()._canvas(Stage(600, 600, build_theme()))


def picture(cv, solids, cam, look=Look(shadow=None), background="#E9E4D4"):
    cv.begin()
    cv.fill(paths.rect(0, 0, 600, 600), background)
    draw(cv, solids, cam, look=look)
    return cv.rgb().astype(int)


def spike(cv, frames, look=Look(shadow=None)):
    """The largest change from one picture to the next, compared with the usual one around it (a steady
    movement: 1), and the usual change, in pixels that go from black to white."""
    np = pytest.importorskip("numpy")
    pictures = [picture(cv, solids, cam, look) for solids, cam in frames]
    change = [abs(a - b).sum() / 765 for a, b in zip(pictures, pictures[1:])]
    usual = [float(np.median(change[max(0, i - 4):i + 5])) for i in range(len(change))]
    return max(c / (u + 1) for c, u in zip(change, usual)), float(np.median(change))


INKED = Look(shadow=None, outline=5, edge=2.5)
BARS = [box(i, 0, 0, 1, h, 1, c) for i, (h, c) in enumerate(zip((2, 3.2, 1.4, 2.6), (BLUE, RED, "#FFD23F", "#00A95C")))]
LETTERS = [extrude(SQUARE_RING, 0.6, c, at=(i, 0, 0), height=1) for i, c in enumerate((BLUE, RED, "#FFD23F"))]


@pytest.mark.parametrize("look", [INKED, Look(shadow=None)], ids=("ink", "flat"))
@pytest.mark.parametrize("solids", [BARS, LETTERS, [cylinder(0, i * 0.3, 0, 1, 0.3, c) for i, c in enumerate((BLUE, RED, "#FFD23F"))]],
                         ids=("bars", "rings", "coins"))
def test_touching_solids_do_not_jump_when_the_camera_crosses_between_them(canvas, solids, look):
    """The order of two solids flips there; the picture may not."""
    ways = ({"yaw": 0.1}, 12) if solids[1].center[0] else ({"pitch": 0.1}, 3)
    start = Camera(-8, 12) if solids[1].center[0] else Camera(20, -6)
    base = start.fit(corners(solids), (60, 60, 540, 540))
    frames = [(solids, base.turned(**{k: v * i for k, v in ways[0].items()})) for i in range(140)]
    orders = {tuple(map(id, paint_order(solids, cam, margin=5))) for _, cam in frames}
    assert len(orders) > 1
    # the drawing library moves a level line by quarters of a pixel (up to 2.5); an ink line that changes sides is over 4
    assert spike(canvas, frames, look)[0] < 3


def test_no_line_is_drawn_over_the_cap(canvas):
    """The far edge of a hole's wall, when the wall is hardly seen, ends where the hole does."""
    ring = [extrude(SQUARE_RING, 0.6, RED, height=1)]
    cam = Camera(-1, 12).fit(corners(ring), (60, 60, 540, 540))
    seen = picture(canvas, ring, cam, INKED)
    x0, x1, y = (int(v) for v in (*(ring[0].face("front", cam).at(u, 0)[0] for u in (0.2, 0.8)), ring[0].face("front", cam).at(0.5, 0.25)[1]))
    assert (seen[y, x0:x1] == seen[y, x0]).all()                       # above the hole there is only the face


def test_the_line_between_touching_solids_is_the_same_in_either_order(canvas, monkeypatch):
    pair = BARS[:2]
    cam = replace(Camera(0, 15).fit(corners(pair), (60, 60, 540, 540)), target=(0.5, 1.5, 0))       # right on the plane they share
    monkeypatch.setattr(sp, "_sorted", lambda sketches, *a: sketches)
    one, other = picture(canvas, pair, cam, INKED), picture(canvas, pair[::-1], cam, INKED)
    assert abs(one - other).max() < 70 and (abs(one - other).max(axis=2) > 25).sum() < 400
    assert (one[:, 200:400].max(axis=2) < 40).any()


def test_a_big_coin_and_a_turning_box_move_without_jumps(canvas):
    coin = [cylinder(0, 0, 0, 2, 0.4, "#FFB000")]
    cam = Camera(0, 50).fit(corners(coin), (20, 20, 580, 580))
    worst, usual = spike(canvas, [(coin, cam.turned(yaw=0.5 * i)) for i in range(60)], INKED)
    assert worst < 1.5 and usual < 200                                 # with 32 sides the corners are seen to travel: 286
    cube = box(0, 0, 0, 1, 1, 1, BLUE)
    cam = Camera(0, 25).fit(corners([cube.turned(yaw=45)]), (80, 80, 520, 520))
    dotted = replace(INKED, dots=(11, 45, 2.4))
    assert spike(canvas, [([cube.turned(yaw=0.5 * i)], cam) for i in range(181)], dotted)[0] < 1.5


def test_a_pile_of_one_color_has_no_dark_hairlines(canvas):
    pile = [cylinder(0, i * 0.3, 0, 1, 0.3, "#FFB000") for i in range(5)]
    cam = Camera(0, 20).fit(corners(pile), (100, 100, 500, 500))
    whole = picture(canvas, [cylinder(0, 0, 0, 1, 1.5, "#FFB000")], cam, background="#000000")
    stacked = picture(canvas, pile, cam, background="#000000")
    assert abs(whole - stacked)[145:455, 300].max() <= 8              # it was 19 on a dark background


def test_a_character_the_font_lacks_is_an_error(canvas):
    assert flatten(sp.lettering(canvas, "Año 8", "display", 100))
    assert sp.lettering(RecordingCanvas(9, 9), "\U000F0000", "display", 100)          # no font to ask
    with pytest.raises(ValueError, match="'display' has no '\U0001F9FF'"):
        sp.lettering(canvas, "ok \U0001F9FF", "display", 100)


def test_a_halo_goes_round_the_solids_it_names_only(canvas):
    pair = [box(-2, 0, 0, 1, 1, 1, BLUE, name="a"), box(2, 0, 0, 1, 1, 1, BLUE, name="b")]
    cam = Camera(20, 20).fit(corners(pair), (120, 120, 480, 480))

    def shot(**more):
        canvas.begin()
        canvas.fill(paths.rect(0, 0, 600, 600), "#000000")
        draw(canvas, pair, cam, look=INKED, **more)
        return canvas.rgb().astype(int)
    changed = abs(shot(halo={"a": ("#FFFFFF", 6)}) - shot()).sum(axis=2) > 60
    assert changed[:, :300].sum() > 200 and not changed[:, 300:].any()


@pytest.mark.parametrize("size, move", [((270, 480), "push"), ((270, 480), "reveal"), ((480, 270), "pan"), ((480, 270), "orbit")])
def test_a_solid_scene_moves_smoothly_under_the_camera_of_the_graphic(size, move):
    """Two cameras at once: the one that turns around the towers and the one over the finished picture."""
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
    from social_video_editor.domain.graphics import Scene, make_scene
    from social_video_editor.domain.graphics.scene import TEMPLATES

    class Towers(Scene):
        def layout(self):
            self.settle = 1.0
            self.cam = Camera(30, 22).fit(corners(self.solids(1.0)), self.st.safe)

        def solids(self, p):
            return [box(i * 1.3, 0, 0, 1, max(h * p, 0.02), 1, BLUE) for i, h in enumerate((1.2, 3.4, 2.1))]

        def draw(self, cv, t):
            p = min(t, 1.0)
            draw(cv, self.solids(1 - (1 - p) ** 3), self.cam.turned(yaw=-14 * (1 - p) ** 3), look=INKED)

    renderer = SkiaGraphicRenderer()
    TEMPLATES["towers"] = Towers
    try:
        scene = make_scene({"template": "towers", "dur": 3, "camera": move}, renderer.stage(*size, build_theme({"motion": {"ambient": False}})))
        frames = [np.frombuffer(f, np.uint8).reshape(size[1], size[0], 3).astype(int) for f in renderer.frames(scene, 30, 90)]
    finally:
        del TEMPLATES["towers"]
    change = [abs(a - b).mean() for a, b in zip(frames, frames[1:])]
    late = change[45:]
    assert max(change) > 4 * np.median(late) > 0                     # they come in, then drift: never stopped…
    assert max(late) < 3 * np.median(late) + 0.05                    # …and never a jump


# ── the picture of what never changes ────────────────────────────────────────
def test_a_kept_picture_is_drawn_once_and_looks_the_same(canvas):
    calls = []

    def place(cv):
        calls.append(1)
        cv.fill(paths.rect(40, 40, 300, 200), BLUE)
        cv.fill(paths.circle(300, 300, 90), RED, 0.5)

    def shot(paint, dx=0):
        canvas.begin()
        canvas.fill(paths.rect(0, 0, 600, 600), "#E9E4D4")
        canvas.save()
        canvas.translate(dx, 0)
        paint(canvas)
        canvas.restore()
        return canvas.rgb().astype(int)
    plain = shot(place)
    calls.clear()
    for _ in range(3):
        assert abs(shot(lambda cv: cv.kept("place", place)) - plain).max() <= 2
    assert len(calls) == 1
    moved = shot(lambda cv: cv.kept("place", place), 50)                # another matrix: drawn again, in its place
    assert len(calls) == 2 and abs(moved - shot(place, 50)).max() <= 2
    recorder = RecordingCanvas(600, 600)
    recorder.kept("place", place)
    assert len(recorder.calls) == 2
