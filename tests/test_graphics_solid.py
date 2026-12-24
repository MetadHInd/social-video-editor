"""The solid look of the data graphics (theme decor.style): things with volume in a lit place, and figures that stay true
once they are projected."""
import math

import numpy as np
import pytest

from social_video_editor.domain.graphics import kit, sets, solids
from social_video_editor.domain.graphics import RecordingCanvas, build_theme, make_scene
from social_video_editor.domain.graphics.scene import ELEMENTS, TEMPLATES, Stage, style_of, template
from social_video_editor.domain.graphics.paths import circle
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.models import PlanError

VERTICAL, LANDSCAPE = (1080, 1920), (1920, 1080)
SIZES = (VERTICAL, LANDSCAPE)
PRINTED = {"colors": {"bg": "#2B3047", "paper": "#F2EBDD", "accent": "#00A95C"}, "stroke": {"outline": 6, "halo": 3},
           "halftone": {"shadow_offset": 12}, "motion": {"on_twos": True, "boil": 0.7}}
LIGHT = {"colors": {"bg": "#F2F2EE", "paper": "#15171C", "ink": "#F7F7F2"}}


def stage(size=VERTICAL, theme=None) -> Stage:
    return Stage(*size, build_theme(theme), language="en")


def drawn(scene, t) -> RecordingCanvas:
    cv = RecordingCanvas(scene.st.W, scene.st.H)
    scene.paint(cv, t)
    return cv


def words_at(scene, t) -> list:
    """(text, box) of what is written at `t`."""
    cv = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
    scene.draw(cv, t)
    return list(cv.text_boxes)


def inside(box, safe, slack=2.0) -> bool:
    return box[0] >= safe[0] - slack and box[1] >= safe[1] - slack and box[2] <= safe[2] + slack and box[3] <= safe[3] + slack


def apart(words, slack=3.0) -> None:
    """No text over another one."""
    for i, (one, a) in enumerate(words):
        for other, b in words[i + 1:]:
            w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            assert w <= slack or h <= 0.3 * min(a[3] - a[1], b[3] - b[1]), (one, other, a, b)


def faces_of(monkeypatch, scene, t) -> list:
    """The front faces (x, y, w, h, color) of the solids drawn at `t`: what is compared on the screen."""
    seen, block = [], solids.block
    with monkeypatch.context() as m:
        m.setattr(solids, "block", lambda cv, st, x, y, w, h, depth, color, *a, **k: seen.append((x, y, w, h, color)) or block(cv, st, x, y, w, h, depth, color, *a, **k))
        drawn(scene, t)
    return seen


# ── words ────────────────────────────────────────────────────────────────────
def test_the_titles_are_the_ones_of_the_other_templates_over_a_place(monkeypatch):
    seen, heading = [], sets.heading
    monkeypatch.setattr(sets, "heading", lambda cv, st, rows, *a, **k: seen.append(" ".join(rows)) or heading(cv, st, rows, *a, **k))
    for spec in (CHAIN, ROWS, LINE, BARS, {"template": "number", "value": 5, "label": "Phones"}):
        seen.clear()
        scene = make_scene(spec, stage())
        drawn(scene, scene.dur)
        assert seen == [spec.get("title") or spec["label"]]
        assert scene.head.size > 70


def test_the_title_is_read_on_a_light_theme_whichever_way_it_writes_its_ink():
    from social_video_editor.domain.graphics.colors import to_oklab

    for colors in (LIGHT["colors"], {"bg": "#F4EFE6", "stage": "#F4EFE6"}):
        st, fills, strokes = stage(theme={"colors": colors}), [], []
        cv = RecordingCanvas(st.W, st.H)
        cv.fill = lambda path, color, alpha=1.0: fills.append(color)
        cv.stroke = lambda path, color, width, *a, **k: strokes.append(color)
        sets.heading(cv, st, ["Title"], 100, 200, 90, squiggle=False)
        assert to_oklab(fills[-1])[0] - to_oklab(strokes[-1])[0] > 0.5


@pytest.mark.parametrize("size", [VERTICAL, (1080, 1350), (1080, 1080)])
def test_nothing_that_is_read_is_smaller_than_34_px(size):
    for spec in (CHAIN, FLOW, EIGHT, ROWS, LINE, CROSSED, CROWDED, MONTHS, BARS, SIGNS, LYING, EIGHT_BARS, {**BARS, "source": "Source: sample"},
                 {"template": "number", "value": 5, "label": "Phones", "sub": "of every ten people that were asked", "source": "Source: sample"}):
        small = []
        try:
            scene = make_scene(spec, stage(size))
        except PlanError:                                                   # (what does not fit says so)
            continue
        cv = RecordingCanvas(*size)
        cv.text = lambda text, x, y, font, s, *a, **k: small.append((text, s)) if s < 33.9 else None
        path = cv.text_path
        cv.text_path = lambda text, x, y, font, s: (small.append((text, s)) if s < 33.9 else None) or path(text, x, y, font, s)
        scene.draw(cv, scene.dur)
        assert not small, (spec["template"], small)


# ── the style ────────────────────────────────────────────────────────────────
def test_the_style_is_a_theme_key_and_solid_by_default():
    assert style_of(build_theme()) == "solid"
    for name, style in (("flat", "flat"), ("Plano", "flat"), ("sólido", "solid"), ("solido", "solid")):
        assert style_of(build_theme({"decor": {"style": name}})) == style
    with pytest.raises(PlanError, match="unknown style 'shiny'. Options: solid, flat"):
        make_scene({"template": "number", "value": "3"}, stage(theme={"decor": {"style": "shiny"}}))


def test_a_pack_that_replaces_a_template_is_never_swapped_for_the_flat_one():
    kind = TEMPLATES["diagram"]
    try:
        class Own(kind.flat):
            """A pack's own, built on the drawing that has always been there."""

        template("diagram")(Own)
        for style in ("solid", "flat"):
            scene = make_scene({"template": "diagram", "nodes": "A, B", "edges": "A>B"}, stage(theme={"decor": {"style": style}}))
            assert type(scene) is Own
    finally:
        TEMPLATES["diagram"] = kind


@pytest.mark.parametrize("name", ["diagram", "versus", "line_chart", "bars", "number"])
def test_a_pack_built_on_a_solid_template_keeps_its_class_and_its_moving_place(name):
    solid = TEMPLATES[name]
    spec = {"template": name, "nodes": "A, B", "left": "A", "right": "B", "rows": "Size:1|2", "data": "A:1, B:2", "value": "3"}
    try:
        class Same(solid):
            """The same place."""

        class Moving(solid):
            """A place of its own, that moves."""

            def scenery(self, cv, t):
                cv.fill(circle(100 + 50 * t, 100, 40), "#FF0000")

        class Settled(Moving):
            """…and one built on it that says that it does not."""

            still_place = True

        for kind, still in ((Same, True), (Moving, False), (Settled, True)):
            template(name)(kind)
            for style in ("solid", "flat"):
                scene = make_scene(spec, stage(theme={"decor": {"style": style}}))
                assert type(scene) is kind and scene.still_place == still
    finally:
        TEMPLATES[name] = solid


# ── diagram ──────────────────────────────────────────────────────────────────
CHAIN = {"template": "diagram", "title": "How a message travels", "nodes": "Phone, Router, Internet",
         "edges": "Phone>Router:asks; Router>Internet:forwards; Internet>Router:answers"}
FLOW = {"template": "diagram", "nodes": "Phone, Cache, Server, Cloud", "dur": 6,
        "edges": "Phone>Cache:saves; Cache>Server:new; Cache>Cloud:copy; Server>Phone:done"}
EIGHT = {"template": "diagram", "title": "Orders", "nodes": "Phone, Shop, Bank, Warehouse, Parcel, Truck, Route, House", "dur": 9,
         "edges": "Phone>Shop:order; Shop>Bank; Bank>Warehouse; Warehouse>Parcel; Parcel>Truck; Truck>Route; Route>House:done"}
LONG = {"template": "diagram", "title": "A very long title that goes on and on about how a message really travels",
        "nodes": "The phone in your own pocket right now, An extraordinarily long name for one little box, Z", "edges": ""}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [CHAIN, FLOW, EIGHT, {**CHAIN, "dur": 1.5}, {**CHAIN, "dur": 12}, {**CHAIN, "edges": ""}, LONG,
                                  {"template": "diagram", "nodes": "A, B", "edges": "A>B"}])
def test_diagram_reads_everything_at_the_end_and_covers_nothing(spec, size):
    scene = make_scene(spec, stage(size))
    assert type(scene) is TEMPLATES["diagram"] and scene.fits()
    boxes = [b for pair in scene.boxes for b in pair]
    for i, a in enumerate(boxes):                                     # no thing or name over another
        for k, b in enumerate(boxes):
            if k // 2 > i // 2:
                assert min(a[2], b[2]) <= max(a[0], b[0]) or min(a[3], b[3]) <= max(a[1], b[1])
    said = " ".join(text for text, _ in words_at(scene, scene.dur))
    for line in scene.lines():
        assert line.split()[0] in said, line


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [CHAIN, FLOW, EIGHT])
def test_diagram_words_stay_in_the_safe_zone_while_the_camera_moves(spec, size):
    scene = make_scene(spec, stage(size))
    for t in np.linspace(0, scene.dur, 40):
        for text, box in words_at(scene, float(t)):
            assert inside(box, scene.st.safe), (text, t, box)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [CHAIN, FLOW, EIGHT])
def test_an_arrow_points_at_the_thing_it_goes_to(spec, size):
    """On the screen, at the end and halfway: the cable starts nearer its first thing and its tip looks at the second."""
    scene = make_scene(spec, stage(size))
    for t in (scene.dur, scene.leaves[1]):
        view = scene._at(t)
        for e in scene.edges:
            a, b = (view.one(x, 0.0, z)[:2] for x, z in (scene.spots[e["from"]], scene.spots[e["to"]]))
            way = [view.one(x, 0.0, z)[:2] for x, z in e["way"]]
            assert math.dist(way[0], a) < math.dist(way[0], b) and math.dist(way[-1], b) < math.dist(way[-1], a)
            tip, aim = np.subtract(way[-1], way[-4]), np.subtract(b, way[-1])
            assert np.dot(tip, aim) > 0, (scene.names[e["from"]], scene.names[e["to"]])
    k = 1                                                             # what travels goes along it, the same way
    first, last = (scene._packet(t)[0] for t in (scene.leaves[k] + 0.01, scene.arrives[k] - 0.01))
    target = scene.spots[scene.edges[k]["to"]]
    assert math.dist(last, target) < math.dist(first, target)


def test_diagram_the_marker_of_a_pack_travels_and_covers_no_label(monkeypatch):
    seen = []
    monkeypatch.setitem(ELEMENTS, "marker", lambda cv, st, x, y, t=0.0, scale=1.0, **_: seen.append((x, y)))
    scene = make_scene(CHAIN, stage(theme={"motion": {"trail": "none"}}))
    seen.clear()
    for t in np.linspace(0, scene.dur, 50):
        before = len(seen)
        words = words_at(scene, float(t))
        assert len(seen) == before + 1
        x, y = seen[-1]
        for text, (a, b, c, d) in words:
            assert not (a < x < c and b < y < d), (text, t)
    assert max(p[0] for p in seen) - min(p[0] for p in seen) > 120


MESSAGE = {"template": "diagram", "title": "How a message travels", "caption": "And it comes back the same way.", "nodes": "Phone, Router, Internet",
           "edges": "Phone>Router:sends; Router>Internet:forwards; Internet>Router:answers"}
ORDER = {"template": "diagram", "title": "What the order goes through", "nodes": "Phone, Server, Money, Email, Truck, House", "dur": 8,
         "edges": "Phone>Server:order; Server>Money:charges; Server>Email:confirms; Money>Truck:releases; Truck>House:delivers; House>Phone:rates"}
VIDEO = {"template": "diagram", "title": "How a video reaches you", "nodes": "Camera, Phone, Router, Internet, Server, Cloud, Laptop, House", "dur": 10,
         "edges": "Camera>Phone:copies; Phone>Router:sends; Router>Internet:uploads; Internet>Server:arrives; Server>Cloud:saves; Cloud>Laptop:streams; Laptop>House:plays"}
STEPS = [MESSAGE, ORDER, VIDEO]


def _whole(scene, t) -> dict:
    """{text: box} of what is written at `t` and not half faded."""
    cv = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
    write, seen = cv._text, {}
    cv._text = lambda text, x, y, font, size, alpha=1.0: seen.update({text: cv._box(x, y - 0.76 * size, x + cv.measure(text, font, size), y + 0.2 * size)}
                                                                     if alpha * cv._alpha > 0.97 else {}) or write(text, x, y, font, size, alpha)
    scene.draw(cv, t)
    return seen


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [*STEPS, FLOW, CHAIN, EIGHT])
def test_what_a_cable_says_is_beside_its_own_and_touches_nothing(spec, size):
    scene = make_scene(spec, stage(size))
    assert not scene.warnings()
    boxes = [b for pair in scene.boxes for b in pair]
    places = [scene._label_box(scene.wide, e) if e["label"] else None for e in scene.edges]

    def away(box, way) -> float:
        return min(math.hypot(max(box[0] - x, x - box[2], 0), max(box[1] - y, y - box[3], 0)) for x, y in way)

    for k, box in enumerate(places):
        if box is None:
            continue
        for other in boxes + [b for q, b in enumerate(places) if b and q != k]:
            assert min(box[2], other[2]) <= max(box[0], other[0]) or min(box[3], other[3]) <= max(box[1], other[1]), scene.edges[k]["label"]
        own = away(box, scene.edges[k]["pts"])
        assert own > 0
        for q, e in enumerate(scene.edges):
            assert q == k or away(box, e["pts"]) > own, (scene.edges[k]["label"], e["label"])


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", STEPS)
def test_the_two_ends_of_the_cable_in_use_are_read_during_the_whole_step(spec, size):
    scene = make_scene(spec, stage(size))
    assert scene.follows
    for k, e in enumerate(scene.edges):
        for t in np.linspace(scene.leaves[k], scene.arrives[k] + 0.3, 9):
            seen = _whole(scene, float(t))
            assert scene.names[e["from"]] in seen and scene.names[e["to"]] in seen, (k, t, sorted(seen))


@pytest.mark.parametrize("size", SIZES)
def test_the_camera_rests_when_something_arrives(size):
    """What is seen in the middle of the frame hardly moves in the 0.3 s after each arrival, and much more between steps."""
    for spec in STEPS:
        scene = make_scene(spec, stage(size))

        def moved(a, b) -> float:
            one, two = (scene._at(t).one(*[(p + q) / 2 if i != 1 else 0.0 for i, (p, q) in enumerate(((x, u), (0, 0), (z, v)))]) for t in (a, b))
            return math.dist(one[:2], two[:2])

        rests = []
        for k, a in enumerate(scene.arrives):
            (x, z), (u, v) = scene.spots[scene.edges[k]["from"]], scene.spots[scene.edges[k]["to"]]
            rests.append(moved(a, a + 0.3))
        assert max(rests) < 0.02 * max(size), rests


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", STEPS)
def test_nothing_of_the_step_in_course_goes_behind_the_title_or_the_caption(spec, size):
    scene = make_scene(spec, stage(size))
    for t in np.linspace(0, scene.dur, 60):
        view = scene._at(float(t))
        k = max((i for i, s in enumerate(scene.leaves) if t >= s), default=0)
        busy = t <= scene.arrives[k] + 0.3
        for i in range(len(scene.names)):
            for box in (scene._boxes(view, scene.spots, i)[0], scene._name_box(view, i)):
                under = box[1] < scene.top - 1 or box[3] > scene.under + 1
                assert not (under and busy and i in (scene.edges[k]["from"], scene.edges[k]["to"])), (t, scene.names[i], box)
                deep = max(scene.top - box[1], box[3] - scene.under if scene.under < scene.st.H else 0.0)
                assert deep < scene.st.px(46) or scene._seen(box) < 0.05       # the others are gone before they get there


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", STEPS)
def test_the_last_arrow_ends_whole_at_the_edge_of_its_plinth(spec, size):
    from social_video_editor.domain.graphics import data_diagram

    scene = make_scene(spec, stage(size))
    for e in scene.edges:                                             # (0.32: the length of the point of the arrow)
        assert math.dist(e["way"][-1], scene.spots[e["to"]]) < data_diagram.PLINTH + 0.6
    e, view = scene.edges[-1], scene._at(scene.dur)
    x, y, k = view.one(e["way"][-1][0], 0.0, e["way"][-1][1])
    (px, pz), _ = scene._packet(scene.dur)
    assert math.dist((px, pz), scene.spots[e["to"]]) < data_diagram.PLINTH       # what travels is on the plinth, off the point
    assert math.dist(view.one(px, 0.05, pz)[:2], (x, y)) > 0.12 * k
    fills = []
    cv = RecordingCanvas(*size)
    cv.fill = lambda path, color, alpha=1.0: fills.append((color, alpha))
    scene._draw_cable(cv, view, len(scene.edges) - 1, scene.dur)
    assert fills[-1] == (scene.fills[e["to"]][0], 1.0)


@pytest.mark.parametrize("theme", [None, LIGHT, PRINTED])
def test_what_a_cable_says_is_read_on_its_color(theme):
    from social_video_editor.domain.graphics.colors import contrast

    scene = make_scene(ORDER, stage(theme=theme))
    assert len(set(scene.fills)) > 2
    for (fill, _), color in zip(scene.fills, scene.over):
        assert contrast(fill, color) >= 3.4, (fill, color)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("style", ["solid", "flat"])
def test_a_chain_without_edges_joins_its_things_in_order(style, size):
    spec, st = {"template": "diagram", "nodes": "Phone, Router, Server, Internet", "dur": 5}, stage(size, {"decor": {"style": style}})
    joined, written = make_scene(spec, st), make_scene({**spec, "edges": "Phone>Router; Router>Server; Server>Internet"}, st)
    assert len(joined.edges) == 3 and [e["pts"] for e in joined.edges] == [e["pts"] for e in written.edges]
    assert not make_scene({**spec, "edges": "-"}, st).edges
    assert not make_scene({**spec, "layout": "flow"}, st).edges       # (nobody said where the branches are)
    assert not make_scene({**spec, "dur": 0.6 if style == "solid" else 1.5}, st).edges             # (no time to go along them)


@pytest.mark.parametrize("size", SIZES)
def test_many_things_are_read_in_order(size):
    loose = make_scene({**VIDEO, "edges": "-"}, stage(size))          # with nothing between them, as a text
    at = [b[0] for b in loose.boxes]
    rows = 4 if size == VERTICAL else 2
    row = [int(q * rows / 8) for q in range(8)]
    for i in range(7):
        if row[i] == row[i + 1]:
            assert at[i + 1][0] > at[i][2]
        else:
            assert at[i + 1][1] > at[i][3] and at[i + 1][0] < at[i][0]
    path = make_scene({**VIDEO, "edges": ""}, stage(size))            # joined, each one is next to the one before
    for i in range(6):
        a, b = path.spots[i], path.spots[i + 1]
        assert math.dist(a, b) <= min(math.dist(a, c) for c in path.spots[i + 2:]) + 1.0


@pytest.mark.parametrize("size", [(1080, 1350), (1080, 1080)])
def test_what_does_not_fit_in_a_low_frame_is_said_and_covers_nothing(size):
    scene = make_scene(VIDEO, stage(size))
    boxes = [b for pair in scene.boxes for b in pair]
    assert scene.fits() and scene.warnings() and "left out" in scene.warnings()[0]
    said = " ".join(text for text, _ in words_at(scene, scene.dur))
    for e in scene.edges:
        assert (e["label"] in said) == e["told"] and (e["told"] or repr(e["label"]) in scene.warnings()[0])
        if e["told"]:
            a = scene._label_box(scene.wide, e)
            for b in boxes:
                assert max(min(a[2], b[2]) - max(a[0], b[0]), 0) * max(min(a[3], b[3]) - max(a[1], b[1]), 0) < 0.05 * (a[2] - a[0]) * (a[3] - a[1])
    long = ", ".join(f"Extraordinarily long name number {k}" for k in range(8))
    with pytest.raises(PlanError, match="do not fit in a frame of"):
        make_scene({"template": "diagram", "title": "Too many", "nodes": long, "edges": "-"}, stage((1080, 1080)))


# ── versus ───────────────────────────────────────────────────────────────────
PAIR = {"template": "versus", "left": "Phone", "right": "Laptop"}
ROWS = {**PAIR, "title": "Which one lasts longer?", "rows": "Battery:20 h|9 h; Weight:0.2 kg|1.5 kg; Screen:6|15; Look:Nice|Great*",
        "source": "Source: sample"}
HARD = {"template": "versus", "title": "A comparison with a title that is much longer than usual", "left": "The first of the two long names",
        "right": "Another extraordinarily long name", "source": "Source: sample",
        "rows": "Something rather long to compare:1234567|890000; Price:$120|45 kg; Balance:-3|4; Look:a long text here|short*; Speed:0|8"}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED, LIGHT])
@pytest.mark.parametrize("spec", [ROWS, HARD, {**ROWS, "dur": 1.5}, {**ROWS, "dur": 12}, {**PAIR, "rows": "Price:$120|$45"},
                                  {**PAIR, "rows": "Trip:0 min|2 hours", "title": "How long?"}, {**PAIR, "rows": "Look:Nice|Great"}])
def test_versus_reads_well_with_any_figures(spec, theme, size):
    scene = make_scene(spec, stage(size, theme))
    assert type(scene) is TEMPLATES["versus"] and scene.settle <= scene.dur
    for t in (0.0, 0.3, scene.crown, scene.dur):
        words = words_at(scene, t)
        for text, box in words:
            assert inside(box, scene.st.safe, 4 if t else 200), (text, t, box)      # (at the cut the two things are coming in)
        apart(words)
    said = " ".join(text for text, _ in words_at(scene, scene.dur))
    for line in scene.lines():
        assert line.split()[0] in said, line


@pytest.mark.parametrize("size", SIZES)
def test_versus_bars_are_as_long_as_their_figures(size, monkeypatch):
    scene = make_scene({**PAIR, "rows": "Battery:20 h|5 h; Trip:30 min|2 hours; Speed:0|40"}, stage(size))
    faces = faces_of(monkeypatch, scene, scene.dur)
    bars = [[f for f in faces if abs(f[3] - scene.bar_h) < 0.01 and abs(f[1] - faces_y) < 0.01] for faces_y in sorted({f[1] for f in faces if abs(f[3] - scene.bar_h) < 0.01})]
    (a, b), (c, d), (only,) = bars                                    # zero draws nothing
    assert a[2] / b[2] == pytest.approx(4) and d[2] / c[2] == pytest.approx(4) and only[0] > scene.cx
    for left, right in ((a, b), (c, d)):                              # both from the middle, outwards
        assert left[0] + left[2] == pytest.approx(scene.cx - scene.gap_mid) and right[0] == pytest.approx(scene.cx + scene.gap_mid)


@pytest.mark.parametrize("size", SIZES)
def test_versus_with_one_row_raises_the_podiums_to_their_figures(size, monkeypatch):
    scene = make_scene({**PAIR, "rows": "Price:$120|$45"}, stage(size))
    faces = faces_of(monkeypatch, scene, scene.dur)
    pods = [f for f in faces if abs(f[2] - scene.pod_w) < 0.01]
    assert len(pods) == 2 and pods[0][3] / pods[1][3] == pytest.approx(120 / 45)
    assert pods[0][1] + pods[0][3] == pytest.approx(pods[1][1] + pods[1][3])          # the same floor
    assert scene.champion == 1                                                         # the cheaper one


FIVE = {**PAIR, "title": "The complete comparison", "left": "Electric car", "right": "Petrol car", "source": "Source: sample",
        "rows": "Range:420 km|780 km; Price:38000|24000; Charge:35 min|4 min; Seats:5|5; Noise:52|71"}
WORDY = {**PAIR, "title": "Which one lasts longer?", "rows": "Time that it takes to charge it:2 h|90 min; Average weight of it all:0.2 kg|1.5 kg; Look:Nice|Great*"}


@pytest.mark.parametrize("size", [*SIZES, (1080, 1350), (1080, 1080)])
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("spec", [ROWS, FIVE, WORDY, HARD])
def test_versus_no_bar_covers_the_words_of_its_row(spec, theme, size, monkeypatch):
    scene = make_scene(spec, stage(size, theme))
    if type(scene) is not TEMPLATES["versus"]:                             # five rows in a square: the flat one
        assert size == (1080, 1080)
        return
    seen, slot = [], solids.slot
    monkeypatch.setattr(solids, "slot", lambda cv, st, x, y, w, h, depth: seen.append((x, y - solids.lift(st, depth).y, x + w, y + h)) or slot(cv, st, x, y, w, h, depth))
    cv = RecordingCanvas(*size)
    said, words = [], scene._words
    monkeypatch.setattr(scene, "_words", lambda cv, rows, x, y, s, color: said.append((rows, y - 0.52 * len(rows) * s, y + 0.44 * len(rows) * s)) or words(cv, rows, x, y, s, color))
    scene.draw(cv, scene.dur)
    assert len(said) == len(scene.rows) and len(seen) == 2 * sum(scene.bars)
    for rows, top, low in said:
        assert not any(b[1] < low and b[3] > top for b in seen), rows


@pytest.mark.parametrize("size", [(1080, 1080), (1080, 1350), (1200, 1080)])
@pytest.mark.parametrize("spec", [ROWS, FIVE, WORDY])
def test_versus_the_figures_are_read_in_a_frame_that_is_almost_square(spec, size):
    scene = make_scene(spec, stage(size))
    cv, sizes = RecordingCanvas(*size), {}
    path, text = cv.text_path, cv.text
    cv.text_path = lambda said, x, y, font, s: sizes.setdefault(said, s) and path(said, x, y, font, s)
    cv.text = lambda said, x, y, font, s, *a, **k: sizes.setdefault(said, s) and text(said, x, y, font, s, *a, **k)
    scene.draw(cv, scene.dur)
    figures = [s for said, s in sizes.items() if any(ch.isdigit() for ch in said)]
    assert len(figures) >= 4 and min(figures) >= 26


@pytest.mark.parametrize("size", SIZES)
def test_versus_a_name_of_two_rows_stays_on_its_podium_and_the_score_has_its_own_place(size, monkeypatch):
    scene = make_scene({**PAIR, "left": "The electric family car", "right": "Laptop", "rows": "Battery:20 h|9 h; Weight:0.2 kg|1.5 kg; Seats:5|4"}, stage(size))
    assert len(scene.names[0][0]) == 2 and scene.champion == 0
    seen, plate = {}, solids.plate
    monkeypatch.setattr(solids, "plate", lambda cv, st, rows, x, y, s, *a, **k: seen.update({rows[0]: (x, y, *solids.plate_size(st, rows, s))}) or plate(cv, st, rows, x, y, s, *a, **k))
    words = words_at(scene, scene.dur)
    x, y, w, h = seen[scene.names[0][0][0]]
    top = scene.floor - scene._height(0, scene.dur)
    assert top < y - h / 2 and y + h / 2 < scene.floor
    (score,) = [box for text, box in words if text == "2–0"]
    assert not (score[0] < x + w / 2 and score[2] > x - w / 2 and score[1] < y + h / 2 and score[3] > y - h / 2)
    for side in (0, 1):                                                    # nor over a thing
        cx, foot = scene.side_x[side], scene.floor - scene._height(side, scene.dur)
        assert not (score[0] < cx + 0.4 * scene.size and score[2] > cx - 0.4 * scene.size and score[1] < foot and score[3] > foot - scene.size)


def test_versus_marks_no_winner_when_nobody_can_say(monkeypatch):
    checks = []
    monkeypatch.setitem(ELEMENTS, "check", lambda *a, **k: checks.append(1))
    for rows, n in (("Hours:20|18; Price:$120|45 kg", 0), ("Price:$120|$45; Hours:20|18", 1), ("Look:Nice|Great*", 1)):
        checks.clear()
        scene = make_scene({**PAIR, "rows": rows}, stage())
        checks.clear()
        drawn(scene, scene.dur)
        assert len(checks) == n, rows


# ── line_chart ───────────────────────────────────────────────────────────────
LINE = {"template": "line_chart", "title": "Phones sold each year", "data": "2015:12, 2017:22, 2018:30, 2021:44, 2023:41, 2024:75",
        "unit": "M", "source": "Source: sample"}
TWO = {"template": "line_chart", "title": "Phones and laptops", "data": "2015:12, 2018:30, 2021:44, 2024:75", "highlight": "2018",
       "data2": "2015:5, 2018:39, 2021:20, 2024:31", "series": "Phones, Laptops"}
BELOW = {"template": "line_chart", "data": "Jan:-3, Feb:4, Mar:9, Apr:-6, May:2.5", "unit": "k"}
MONTHS = {"template": "line_chart", "title": "A year with a very long title that needs more than one line to be read", "prefix": "$",
          "data": ", ".join(f"{m}:{v}00000" for m, v in zip("January February March April May June July August September October November December".split(),
                                                            (12, 11, 9, 10, 15, 17, 21, 20, 18, 17, 19, 25)))}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED, LIGHT])
@pytest.mark.parametrize("spec", [LINE, TWO, BELOW, MONTHS, {**LINE, "dur": 1.5}, {**LINE, "dur": 12}, {"template": "line_chart", "data": "2019:3, 2024:900"},
                                  {"template": "line_chart", "data": "A:0, B:0"}, {"template": "line_chart", "data": "A:-5, B:-12, C:-3"}])
def test_line_chart_reads_well_with_any_figures(spec, theme, size):
    scene = make_scene(spec, stage(size, theme))
    assert type(scene) is TEMPLATES["line_chart"] and scene.settle <= scene.dur
    for t in (0.0, scene.stamp * 0.5, scene.stamp + 0.3, scene.dur):
        words = words_at(scene, t)
        for text, box in words:
            assert inside(box, scene.st.safe, 5), (text, t, box)
        apart(words)
    said = " ".join(text for text, _ in words_at(scene, scene.dur))
    for line in scene.lines():
        assert line.split()[0] in said, line


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [LINE, TWO, BELOW])
def test_line_chart_points_are_at_the_height_of_the_axis(spec, size):
    scene = make_scene(spec, stage(size))
    a, b = scene.ticks[0], scene.ticks[-1]
    ya, yb = scene._y(a), scene._y(b)
    for pts, values in zip(scene.pts, scene.series):
        for (_, y), v in zip(pts, values):
            assert (y - ya) / (yb - ya) == pytest.approx((v - a) / (b - a))
    assert a <= 0 <= b and scene.base == pytest.approx(scene._y(0))       # the ground is measured from zero
    assert np.allclose(scene._built(0, scene.dur), scene.pts[0])          # and the finished edge goes through the points


def test_line_chart_draws_nothing_where_the_line_has_not_arrived():
    scene = make_scene(TWO, stage())
    low, high = min(y for _, y in scene.pts[0]), max(y for _, y in scene.pts[0])
    for t in np.linspace(0, scene.stamp, 50):
        tip = scene._built(0, float(t))[-1]
        assert low <= tip[1] <= high                                       # never past a point, not even for a moment
        cv = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
        scene._ground(cv, float(t))
        scene._second(cv, float(t))
        assert all(box[2] <= tip[0] + 140 for _, box in cv.shapes)         # (the depth of the ground goes to the right)
        reached = {i for i, at in enumerate(scene.pops[0]) if at <= t}
        assert all(scene.pts[0][i][0] <= tip[0] + 0.01 for i in reached)
        dots = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
        scene._dots(dots, float(t))
        assert bool(dots.shapes) == bool(reached)
        for text, box in dots.text_boxes:
            assert any(abs((box[0] + box[2]) / 2 - scene.pts[0][i][0]) < 130 for i in reached), text


@pytest.mark.parametrize("size", SIZES)
def test_line_chart_stands_exactly_on_its_step_while_the_camera_moves(size):
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    renderer = SkiaGraphicRenderer()
    scene = make_scene({**LINE, "camera": "push"}, renderer.stage(size[0] // 4, size[1] // 4, build_theme({"decor": {"particles": 0, "lights": 0}})))
    view = renderer.compositor(scene)
    assert view.margin > 0
    from social_video_editor.domain.graphics.camera import SUBJECT

    x = scene.plot[0] - 2
    for t in (0.0, scene.dur - 0.05):                                      # the line of the axis for 60, drawn in the place
        a, b, c, d, e, f = view.camera.matrix(SUBJECT, t)
        y = scene._y(scene.ticks[-2])
        px, py = a * (x + 12) + b * y + c, d * (x + 12) + e * y + f
        column = view._backdrop(t)[int(py) - 6:int(py) + 7, int(px)].astype(int).sum(axis=1)
        assert abs(int(np.argmax(column)) - 6) <= 1


CROSSED = {"template": "line_chart", "title": "Phones and laptops", "data": "2015:12, 2018:30, 2021:44, 2024:75",
           "data2": "2015:40, 2018:38, 2021:46, 2024:33", "series": "Phones, Laptops", "unit": "M"}
CROWDED = {"template": "line_chart", "title": "Users every month", "data": "Jan:1200000, Feb:1210000, Mar:1190000, Apr:1230000, "
           "May:1250000, Jun:1240000, Jul:1260000, Aug:1255000"}


def _to_line(p, pts) -> float:
    return min(math.hypot(p[0] - a[0] - (b[0] - a[0]) * f, p[1] - a[1] - (b[1] - a[1]) * f)
               for a, b in zip(pts, pts[1:]) for f in np.linspace(0, 1, 60))


@pytest.mark.parametrize("size", [*SIZES, (1080, 1080)])
@pytest.mark.parametrize("spec", [CROSSED, TWO])
def test_the_figures_of_two_lines_are_beside_their_own_and_in_its_color(spec, size, monkeypatch):
    scene = make_scene(spec, stage(size))
    assert {k for k, _ in scene.small} == {0, 1} and len(scene.small) >= len(scene.labels)
    for (k, i), (text, cx, low, plate) in scene.small.items():
        w, h = scene.st.measure(text, "label", scene.small_size), scene.small_size
        assert plate and _to_line((cx, low - 0.6 * h), scene.pts[k]) < _to_line((cx, low - 0.6 * h), scene.pts[1 - k]), text
        for pts in scene.pts:                                              # and on neither of the two
            for a, b in zip(pts, pts[1:]):
                for f in np.linspace(0, 1, 60):
                    x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
                    assert not (cx - w / 2 < x < cx + w / 2 and low - h < y < low), text
    fills = []
    monkeypatch.setattr(RecordingCanvas, "fill", lambda self, path, color, alpha=1.0: fills.append((path.bounds(), color)))
    scene._dots(RecordingCanvas(*size), scene.dur)
    for (k, _), (_, cx, low, _) in scene.small.items():
        assert any(color == scene.inks[k] and abs((b[0] + b[2]) / 2 - cx) < 1 and abs(b[3] - low) < 1 for b, color in fills)


@pytest.mark.parametrize("size", [*SIZES, (1080, 1080)])
@pytest.mark.parametrize("spec", [CROWDED, MONTHS, LINE, CROSSED])
def test_a_figure_stays_by_its_point_and_off_the_pole(spec, size):
    scene = make_scene(spec, stage(size))
    xs = [x for x, _ in scene.pts[0]]
    hx, hy = scene.pts[0][scene.hi]
    for (k, i), (text, cx, low, _) in scene.small.items():
        step = min(abs(xs[j] - xs[i]) for j in (i - 1, i + 1) if 0 <= j < len(xs))
        assert abs(cx - xs[i]) <= step / 2 + 0.01, text
        half, top = scene.st.measure(text, "label", scene.small_size) / 2, low - scene.small_size
        assert not (cx - half < hx < cx + half and top < hy and low > scene.plate[3]), text
    s = scene.series[0]
    for i in {0, s.index(max(s)), s.index(min(s))} - {scene.hi}:            # these are never the ones left out
        assert (0, i) in scene.small, scene.labels[i]


def test_long_figures_are_said_in_fewer_letters_only_when_they_say_the_same():
    said = [text for text, *_ in make_scene(CROWDED, stage()).small.values()]
    assert {"1.2M", "1.21M", "1.19M", "1.26M"} <= set(said)
    assert solids.exactly_short([1200000, 1243567], "en") is None
    assert solids.exactly_short([1240000, 900], "es") == ["1,24M", "900"]
    assert solids.exactly_short([3e18, 2.5e17], "en") == ["3E18", "2.5E17"] and solids.exactly_short([-2500, 0], "en") == ["-2.5K", "0"]


@pytest.mark.parametrize("size", SIZES)
def test_line_chart_with_huge_figures_stays_in_the_frame(size):
    scene = make_scene({"template": "line_chart", "title": "Stars", "data": "A:1e18, B:3e18, C:2e18"}, stage(size))
    assert scene.fits() and scene.plot[2] > 0.6 * scene.st.safe_w
    for text, box in words_at(scene, scene.dur):
        assert inside(box, scene.st.safe, 5), text


@pytest.mark.parametrize("style", ["solid", "flat"])
def test_the_axis_of_a_line_chart_grows_to_hold_every_value(style):
    scene = make_scene({"template": "line_chart", "data": "A:12, B:30, C:95", "min": 20, "max": 80}, stage(theme={"decor": {"style": style}}))
    assert scene.lo <= 12 and scene.top >= 95
    px, py, pw, ph = scene.plot
    assert all(py - 0.01 <= y <= py + ph + 0.01 for _, y in scene.pts[0])
    assert make_scene({"template": "line_chart", "data": "A:52, B:60, C:75", "min": 50}, stage(theme={"decor": {"style": style}})).lo == 50


@pytest.mark.parametrize("name", ["line_chart", "bars"])
def test_charts_take_one_measure(name):
    for style in ("solid", "flat"):
        st = stage(theme={"decor": {"style": style}})
        scene = make_scene({"template": name, "data": "Bus:35 min, Train:2 hours"}, st)
        assert (scene.series[0] if name == "line_chart" else scene.values) == [35, 120] and scene.unit == "min"
        assert make_scene({"template": name, "data": "Before:15, Now:40 %"}, st).unit == ""
        with pytest.raises(PlanError, match="do not measure the same"):
            make_scene({"template": name, "data": "Bus:35 min, Train:40 kg"}, st)


# ── bars ─────────────────────────────────────────────────────────────────────
BARS = {"template": "bars", "title": "Battery left at night", "data": "Before:15, 2026:40, Later:25", "unit": "%", "highlight": "2026"}
SIGNS = {"template": "bars", "title": "Profit by quarter", "data": "Q1:-12, Q2:8, Q3:0, Q4:20", "unit": "k"}
LYING = {"template": "bars", "title": "Change since last year", "unit": "%",
         "data": "Electricity and gas:-12.5, Food:8, Rent of the house:14, Transport and fuel:-4, Clothes:0, Going out:20"}
EIGHT_BARS = {"template": "bars", "data": "Monday morning:3, Tuesday:9, Wednesday:4, Thursday:8, Friday:12, Saturday:7, Sunday:1, Other:2"}


@pytest.mark.parametrize("size", [*SIZES, (1080, 1080)])
@pytest.mark.parametrize("theme", [None, PRINTED, LIGHT])
@pytest.mark.parametrize("spec", [BARS, SIGNS, LYING, EIGHT_BARS, {**BARS, "dur": 1.5}, {**BARS, "dur": 12}, {**BARS, "icon": "phone"},
                                  {"template": "bars", "data": "Done:72.5"}, {"template": "bars", "data": "A:0, B:0"},
                                  {"template": "bars", "data": "Low:-5, Lower:-12"},
                                  {"template": "bars", "data": "Rome:2800000, Tokyo:37400000, Oslo:709000", "source": "Source: sample"}])
def test_bars_read_well_with_any_figures(spec, theme, size):
    scene = make_scene(spec, stage(size, theme))
    assert type(scene) is TEMPLATES["bars"] and scene.settle <= scene.dur
    for t in np.arange(0.0, scene.dur, 0.2 if scene.dur < 5 else 1.0):
        words = words_at(scene, float(t))
        apart(words)
        assert all(inside(b, scene.st.safe) for _, b in words)
    said = " ".join(text for text, _ in words_at(scene, scene.dur))
    assert all(scene._text(v) in said for v in scene.values)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [BARS, SIGNS, LYING, EIGHT_BARS])
@pytest.mark.parametrize("t", [0.9, 99.0])
def test_bars_are_as_long_as_their_figures_from_one_zero(spec, size, t, monkeypatch):
    """At the end, and also while they grow: what a bar measures is what its figure says."""
    scene = make_scene(spec, stage(size))
    faces = faces_of(monkeypatch, scene, min(t, scene.dur))
    long, zeros = [], []
    for x, y, w, h, _ in faces:
        up, down = scene.zero - y, y + h - scene.zero
        right, left = x + w - scene.zero, scene.zero - x
        one, other = (up, down) if scene.stand else (right, left)
        assert min(abs(one), abs(other)) < 0.01                     # it starts at zero…
        long.append(one if abs(other) < 0.01 else -other)
        zeros.append(w if scene.stand else h)
    shown = [v * scene._grown(i, min(t, scene.dur)) for i, v in enumerate(scene.values)]
    shown = sorted(v for v in shown if abs(v) * scene.scale > 0.5)
    assert np.allclose(sorted(long), [v * scene.scale for v in shown]) and np.allclose(zeros, zeros[0])     # …on one scale


@pytest.mark.parametrize("size", SIZES)
def test_flat_bars_below_zero_go_to_the_other_side_too(size):
    scene = make_scene({**SIGNS, "highlight": "Q4"}, stage(size, {"decor": {"style": "flat"}}))
    cv = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
    scene.draw(cv, scene.dur)
    ends = {round(b[0]) for _, b in cv.shapes} | {round(b[2]) for _, b in cv.shapes}
    unit = scene.track_w / (scene.top - scene.low)
    for v in (-12, 8, 20):
        assert any(abs(e - (scene.zero_x + v * unit)) < 3 for e in ends), v
    assert scene.zero_x == pytest.approx(scene.bar_x + 12 * unit)


@pytest.mark.parametrize("size", SIZES)
def test_the_line_of_the_main_bar_stops_at_the_words(size, monkeypatch):
    rails = []
    monkeypatch.setattr(kit, "rail", lambda cv, st, line, *a, **k: rails.append(line))
    for spec in (BARS, SIGNS, LYING, {**EIGHT_BARS, "highlight": "Other"}):
        scene = make_scene(spec, stage(size))
        rails.clear()
        words = words_at(scene, scene.dur)
        assert rails
        for a, b in rails:
            for text, box in words:
                assert not (min(a[0], b[0]) < box[2] and max(a[0], b[0]) > box[0] and min(a[1], b[1]) < box[3] and max(a[1], b[1]) > box[1]), (text, box, a, b)


THINGS = {"template": "bars", "title": "Hours a day", "data": "House:2.0, Laptop:6.0, Phone:4.5", "unit": "h"}
APPS = {"template": "bars", "title": "Battery used by each app", "unit": "%", "source": "Source: sample",
        "data": "Social networks and chat:48, Maps and navigation:31, Video in high quality:85"}
WEEK = {"template": "bars", "title": "Hours of use in a week", "data": "Mon:3, Tue:0.2, Wed:8, Thu:5, Fri:12, Sat:140, Sun:9, Avg:25", "unit": "h"}


@pytest.mark.parametrize("spec", [BARS, THINGS, APPS, WEEK, {**BARS, "icon": "phone"}, {"template": "bars", "data": "A:12, B:20, C:9"}])
def test_in_landscape_the_tallest_column_takes_four_tenths_of_the_frame(spec, monkeypatch):
    scene = make_scene(spec, stage(LANDSCAPE))
    assert scene.stand
    tallest = max(h for _, _, _, h, _ in faces_of(monkeypatch, scene, scene.dur))
    assert tallest >= 0.4 * scene.st.H - 1 and scene.bar <= 0.1 * scene.st.W and scene.depth <= 0.4 * scene.bar
    if any(scene.icons):                                                   # and what stands on them is not the point
        assert scene.thing < 0.25 * tallest


@pytest.mark.parametrize("size", SIZES)
def test_the_line_of_the_main_bar_goes_behind_the_things_on_the_bars(size, monkeypatch):
    done = []
    scene = make_scene(THINGS, stage(size))
    level, standee = scene._level, solids.standee
    monkeypatch.setattr(scene, "_level", lambda *a: done.append("line") or level(*a))
    monkeypatch.setattr(solids, "standee", lambda *a, **k: done.append("thing") or standee(*a, **k))
    drawn(scene, scene.dur)
    assert done == ["line", "thing", "thing", "thing"]


def test_bars_the_thing_that_is_measured():
    assert make_scene(BARS, stage(LANDSCAPE)).beside == "battery"                       # from the title
    assert make_scene({**BARS, "icon": "phone"}, stage(LANDSCAPE)).beside == "phone"
    assert make_scene({**BARS, "icon": "phone"}, stage()).icons == [None, "phone", None]
    assert make_scene({**BARS, "icon": "-"}, stage()).icons == [None] * 3
    with pytest.raises(PlanError, match="no illustration called 'unicornio'"):
        make_scene({**BARS, "icon": "unicornio"}, stage())


# ── the place ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", ["diagram", "versus", "line_chart", "bars", "number"])
def test_the_camera_never_runs_out_of_the_place(name, size):
    spec = {"diagram": CHAIN, "versus": ROWS, "line_chart": LINE, "bars": BARS, "number": NUMBER}[name]
    for move in ("push", "pull", "pan", "tilt", "orbit", "reveal"):
        for amount in (1, 4):
            scene = make_scene({**spec, "camera": move, "camera_amount": amount}, stage(size))
            cv = ProbeCanvas(scene.st.W, scene.st.H, scene.st.measure)
            scene.scenery(cv, 0.0)
            margin = scene.shot().margin("draw")
            x0, y0 = min(b[0] for _, b in cv.shapes), min(b[1] for _, b in cv.shapes)
            x1, y1 = max(b[2] for _, b in cv.shapes), max(b[3] for _, b in cv.shapes)
            assert max(x0, y0) <= -margin and x1 >= scene.st.W + margin and y1 >= scene.st.H + margin, (move, amount, margin)


# ── number ───────────────────────────────────────────────────────────────────
NUMBER = {"template": "number", "value": "240", "unit": "ms", "label": "A message takes", "sub": "to go around the world", "icon": "phone"}
WORDY = {"template": "number", "value": "up to 40,000 people", "label": "In one night", "icon": "people"}
HUGE = {"template": "number", "value": "37400000000", "unit": "bytes", "label": "Data",
        "sub": "sent every single second around the whole world, and it keeps growing", "source": "Source: sample"}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED, LIGHT])
@pytest.mark.parametrize("spec", [NUMBER, WORDY, HUGE, {**NUMBER, "dur": 1.5}, {**NUMBER, "dur": 12}, {"template": "number", "value": "7"},
                                  {"template": "number", "value": "-3.75", "unit": "%", "from": "12"}, {"template": "number", "value": "0"},
                                  {**NUMBER, "value": "120", "unit": "kilometres per hour"}, {**NUMBER, "count": "false"}])
def test_number_reads_well_with_any_value(spec, theme, size):
    scene = make_scene(spec, stage(size, theme))
    assert type(scene) is TEMPLATES["number"] and scene.settle <= scene.dur
    for t in np.arange(0.0, scene.dur, 0.1 if scene.dur < 5 else 1.0):
        words = []
        for text, (x0, y0, x1, y1) in words_at(scene, float(t)):           # (digits have nothing under their line)
            size = scene.size if y1 - y0 > 0.9 * scene.size else scene.unit_size if text == scene.one_unit else 0.0
            words.append((text, (x0, y0, x1, y1 - 0.24 * size * (scene.sinks == 0))))
        assert all(inside(b, scene.st.safe) for _, b in words), t
        apart(list(dict.fromkeys(words)), slack=0.2 * scene.size if len(scene.rows) > 1 else 3.0)
    said = " ".join(text for text, _ in words_at(scene, scene.dur))
    assert all(word in said for word in scene._text(1.0).split()) and all(word in said for word in str(spec.get("unit", "")).split())


def test_the_figure_counts_while_it_comes_down_and_never_goes_under_its_step():
    for size in SIZES:
        scene = make_scene(NUMBER, stage(size))
        ups = [scene._fall(t) for t in np.arange(0, scene.dur, 1 / 30)]
        assert ups[0] > scene.st.px(60) and all(a >= b >= 0 for a, b in zip(ups, ups[1:])) and scene._fall(scene.impact) == 0
        assert not any("240" == text for text, _ in words_at(scene, 0.0)) and any("240" == text for text, _ in words_at(scene, scene.impact))
        assert scene.sounds()[1] == ("pop", scene.impact)


def test_a_figure_of_many_digits_is_said_in_millions_only_when_none_is_lost():
    spent = {"template": "number", "label": "Spent in a year", "value": "1284500000", "prefix": "$"}
    scene = make_scene(spent, stage())
    assert (scene.rows, scene.word) == (["$1,284.5"], "million") and scene._text(1.0) == "$1,284.5"
    exact = make_scene({**spent, "value": "1284567891"}, stage())
    assert exact.word == "" and exact._text(1.0) == "$1,284,567,891" and scene.size > 1.4 * exact.size
    said = make_scene(spent, Stage(*VERTICAL, build_theme(), language="es"))
    assert (said.rows, said.word) == (["$1.284,5"], "millones")
    assert make_scene({**spent, "value": "37"}, stage()).word == "" == make_scene(spent, stage(LANDSCAPE)).word


def test_a_figure_alone_is_not_at_the_bottom_of_a_vertical_frame():
    for value in ("1284500000", "1284567891", "1250"):
        scene = make_scene({"template": "number", "label": "People", "value": value}, stage())
        assert scene.mid_y < 0.5 * scene.st.H
