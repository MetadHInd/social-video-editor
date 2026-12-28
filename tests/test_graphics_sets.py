"""The full-frame templates with volume that share domain/graphics/sets: what each one shows and when, that its words are
read (inside the safe zone, never on each other) with few and many things, and how its mistakes are told."""
from __future__ import annotations

import pytest

from social_video_editor.adapters.files import legacy_es
from social_video_editor.domain.graphics import Stage, build_theme, make_scene, parse_cue
from social_video_editor.domain.graphics import colors, sets
from social_video_editor.domain.graphics.canvas import RecordingCanvas
from social_video_editor.domain.graphics.paths import rect, round_rect
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.models import PlanError

VERTICAL, LANDSCAPE = (1080, 1920), (1920, 1080)
SQUARE = (1080, 1080)
SIZES = [VERTICAL, LANDSCAPE, SQUARE]
PRINTED = {"stroke": {"outline": 6, "halo": 3}, "halftone": {"shadow_offset": 12}, "motion": {"on_twos": True}, "poster": {"extrude": 6, "outline": 10}}
LONG = "An uncommonly long title that explains everything from its beginning to its very end"
LONG_NAME = "A name that is rather longer than names are"


def scene(template, size=VERTICAL, theme=None, language="en", **spec):
    return make_scene({"template": template, **spec}, Stage(*size, build_theme(theme), language=language))


def probe(s, t):
    cv = ProbeCanvas(s.st.W, s.st.H, s.st.measure)
    s.draw(cv, t)
    return cv


def words(s, t):
    return [x for x, _ in probe(s, t).text_boxes]


def covered(s, t):
    """How much of the frame the box around everything drawn takes."""
    cv = probe(s, t)
    boxes = [b for _, b in cv.shapes + cv.text_boxes]
    x0, y0 = max(min(b[0] for b in boxes), 0), max(min(b[1] for b in boxes), 0)
    x1, y1 = min(max(b[2] for b in boxes), s.st.W), min(max(b[3] for b in boxes), s.st.H)
    return (x1 - x0) * (y1 - y0) / (s.st.W * s.st.H)


def readable(s, times, margin=40):
    """At each second: every text is inside the safe zone and no two of them share a place."""
    x0, y0, x1, y1 = s.st.safe
    for t in times:
        boxes = probe(s, t).text_boxes
        for word, b in boxes:
            assert b[0] > x0 - margin and b[2] < x1 + margin and b[1] > y0 - margin and b[3] < y1 + margin, (t, word, b)
        for i, (wa, a) in enumerate(boxes):
            for wb, b in boxes[i + 1:]:
                w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
                assert w < 6 or h < 0.3 * min(a[3] - a[1], b[3] - b[1]), (t, wa, wb, a, b)


# ── what they share ──────────────────────────────────────────────────────────
def test_times_are_in_order_and_leave_room_to_see_the_last_one():
    assert sets.times({"times": "1, 2.5"}, 3, 6, "x", step=0.7) == [1.0, 2.5, 3.2]
    assert sets.times({"times": 1.2}, 1, 6, "x") == [1.2]
    assert sets.times({"times": "3, 1"}, 2, 6, "x") == [3.0, 3.0]
    short = sets.times({}, 9, 1.5, "x")
    assert short == sorted(short) and short[-1] <= 1.5 - 0.6 + 1e-9
    with pytest.raises(PlanError, match="Graphic 'x': times must be seconds, not 'soon'"):
        sets.times({"times": "soon"}, 2, 6, "x")


def test_a_thing_is_named_by_its_label_or_its_number():
    assert sets.which("two", ["One", "Two"], "x") == 1 and sets.which("1", ["One", "Two"], "x") == 0 and sets.which(None, ["One"], "x") is None
    for wrong in ("3", "0", "1.5", "Three"):
        with pytest.raises(PlanError, match="is not one of its labels or a number from 1 to 2"):
            sets.which(wrong, ["One", "Two"], "x")


def test_an_illustration_can_be_chosen_left_out_or_found():
    assert sets.icons_for({"icons": "battery, -"}, ["A", "Phone", "Phone"], "x") == ["battery", None, "phone"]
    with pytest.raises(PlanError, match="no illustration called 'zebra'"):
        sets.icons_for({"icons": "zebra"}, ["A"], "x")


def test_the_place_is_drawn_once_and_a_pack_can_replace_it():
    from social_video_editor.domain.graphics import scene as registry
    s = scene("stamps", items="A", marks="check")
    assert s.still_place and s.on_stage()
    was = registry.ELEMENTS["place"]
    seen = []
    try:
        registry.ELEMENTS["place"] = lambda cv, st, x, y, t=0.0, **o: seen.append((x, y, o["kind"]))
        s.scenery(ProbeCanvas(*VERTICAL), 0.0)
    finally:
        registry.ELEMENTS["place"] = was
    assert seen and seen[0][2] == s.kind


def test_a_pack_that_draws_a_place_that_moves_is_not_frozen():
    from social_video_editor.domain.graphics import TEMPLATES

    class Moving(TEMPLATES["stamps"]):
        def scenery(self, cv, t):
            cv.fill(rect(0, 0, 100 + 100 * t, 100), "#FF0000")

    class Still(TEMPLATES["stamps"]):
        still_place = True

        def scenery(self, cv, t):
            cv.fill(rect(0, 0, 100, 100), "#FF0000")

    class Deeper(Moving):
        """Nothing of its own: it is as the one it comes from."""

    class Redrawn(TEMPLATES["stamps"]):
        def draw(self, cv, t):
            super().draw(cv, t)

    assert [x.still_place for x in (Moving, Still, Deeper, Redrawn)] == [False, True, False, True]


@pytest.mark.parametrize("name, spec", [("stamps", {"items": "A; B", "marks": "check"}), ("radar", {"items": "A; B"}), ("kinetic_title", {"text": "One two"})])
def test_a_theme_without_lights_gets_a_flat_place(name, spec):
    drawn = []
    for theme in (None, {"decor": {"lights": 0}}):
        cv = ProbeCanvas(*VERTICAL)
        scene(name, VERTICAL, theme, **spec).paint(cv, 1.0)
        drawn.append(cv.count("light") + cv.count("fill_radial"))
    assert drawn[0] > 0 and drawn[1] == 0


# ── stamps ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("n", [1, 2, 4, 7, 9])
@pytest.mark.parametrize("theme", [None, PRINTED])
def test_stamps_are_read_with_few_and_many_cards(size, n, theme):
    for title in ({}, {"title": LONG, "kicker": "New", "source": "Source: sample"}):
        s = scene("stamps", size, theme, items="; ".join([LONG_NAME, "B", "C", "D", "E", "F", "G", "H", "I"][:n]), marks=";".join(["myth", "true", "-"] * 3) if n == 9 else "myth", **title)
        readable(s, (0.4, s.settle, s.dur - 0.05))
        assert covered(s, 0.0) > 0.3


def test_each_stamp_comes_down_at_its_time_in_the_language_of_the_project():
    s = scene("stamps", items="Heat; Cold", marks="myth, true", times="1, 2.5")
    assert not {"MYTH", "TRUE"} & set(words(s, 0.9))
    assert "MYTH" in words(s, 1.1) and "TRUE" not in words(s, 1.1) and "TRUE" in words(s, 2.6)
    assert [x for x in s.sounds() if x[0] == "pop"] == [("pop", 1.0), ("pop", 2.5)]
    assert "VERDAD" in words(scene("stamps", language="es", items="Calor", marks="Verdad"), 4)
    assert "ON SALE" in words(scene("stamps", items="Heat", marks="on sale"), 4)


def test_a_card_only_gets_the_stamp_written_for_it():
    s = scene("stamps", items="A; B; C; D", marks="myth, , true, -")
    assert [m and m[1] for m in s.marks] == ["MYTH", None, "TRUE", None]              # a blank does not move the others
    assert words(s, 4.9).count("MYTH") == words(s, 4.9).count("TRUE") == 1
    assert len([x for x in s.sounds() if x[0] == "pop"]) == 2 and s.at[2] - s.at[0] < 0.9      # and it takes no time
    timed = scene("stamps", items="A; B; C", marks=["yes", "", "no"], times="1, 2, 3")
    assert (timed.at[0], timed.at[2]) == (1.0, 3.0) and timed.sounds()[1:] == [("pop", 1.0), ("pop", 3.0)]
    assert scene("stamps", items="A; B", marks="check").marks == [(True, "")] * 2
    assert scene("stamps", items="A; B", marks="-").settle <= 1


@pytest.mark.parametrize("word, good, es, en", [("verdadero", True, "VERDADERO", "TRUE"), ("Falsa", False, "FALSA", "FALSE"),
                                                ("correcto", True, "CORRECTO", "CORRECT"), ("incorrecto", False, "INCORRECTO", "INCORRECT")])
def test_the_words_of_true_and_false(word, good, es, en):
    assert [scene("stamps", language=x, items="A", marks=word).marks[0] for x in ("es", "en")] == [(good, es), (good, en)]


@pytest.mark.parametrize("size", SIZES)
def test_what_is_stamped_is_only_seen_when_the_stamp_goes_up(size):
    s = scene("stamps", size, items="Heat; Cold", marks="myth", times="1, 3")
    x, y, w, h, tilt, _ = s._imprint(0)
    assert "MYTH" not in words(s, 1.05) and s._raised(0, 1.05) == 0
    assert 0 < s._raised(0, 1.09) < s._raised(0, 1.2)
    clips = [c[1].bounds()[1] for c in probe(s, 1.09).calls if c[0] == "clip"]
    assert any(y0 == pytest.approx(h * 0.56 - s._raised(0, 1.09)) and y0 > 0.2 * h for y0 in clips)        # it goes up: what is under it is still covered
    assert "MYTH" in words(s, 1.5)
    for t in (0.8, 1.3):                                                     # and the handle stays off the title
        assert y - s._raised(0, t) - h * 0.56 - min(h * 1.15, w * 0.62) > -max(s.z(30), h)


def test_stamps_in_a_second_and_a_half_all_come_down():
    s = scene("stamps", items="A;B;C;D;E;F", marks="myth", dur=1.5)
    assert words(s, 1.45).count("MYTH") == 6


@pytest.mark.parametrize("spec, message", [({}, "needs 'items'"), ({"items": ";".join("ABCDEFGHIJ")}, "takes 1 to 9 items, not 10"),
                                           ({"items": "A; B"}, "needs 'marks': one for all"), ({"items": "A; B; C", "marks": "myth, true"}, "3 items and 2 marks")])
def test_mistakes_of_stamps(spec, message):
    with pytest.raises(PlanError, match=message):
        scene("stamps", **spec)


def test_stamps_in_spanish():
    spec = legacy_es.graphic(parse_cue('Sellos título="x" elementos="A; B" marcas="mito, verdad" íconos="-, celular" tiempos="1, 2"'))
    assert spec == {"template": "stamps", "title": "x", "items": "A; B", "marks": "mito, verdad", "icons": "-, celular", "times": "1, 2"}


# ── flip_counter ─────────────────────────────────────────────────────────────
def shown(s, t):
    """The number on the leaves once none is in the air."""
    return "".join(b for _, b, _ in s._cells(t)).strip()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("spec", [{"to": 3}, {"to": 7, "from": 30, "step": 1, "unit": "days", "label": LONG_NAME, "title": LONG, "kicker": "New"},
                                  {"to": "1250000", "prefix": "$", "unit": "dollars", "label": LONG_NAME, "title": "Hi", "source": "Source: sample"},
                                  {"to": 12, "dur": 1.5, "label": "Hours"}, {"to": 12.5, "dur": 12, "unit": "km"}])
def test_the_words_of_a_flip_counter_are_read_and_it_fills_the_frame(size, theme, spec):
    s = scene("flip_counter", size, theme, **spec)
    x0, y0, x1, y1 = s.st.safe
    cv = probe(s, s.settle)
    for word, b in cv.text_boxes:
        if len(word) > 1:                                 # (single figures are cut by their leaves, and stretched)
            assert b[0] > x0 - 40 and b[2] < x1 + 40 and b[1] > y0 - 40 and b[3] < y1 + 60, (word, b)
    long = [(w, b) for w, b in cv.text_boxes if len(w) > 1]
    for i, (_, a) in enumerate(long):
        for _, b in long[i + 1:]:
            assert min(a[2], b[2]) - max(a[0], b[0]) < 6 or min(a[3], b[3]) - max(a[1], b[1]) < 0.3 * (a[3] - a[1])
    assert covered(s, 0.0) > 0.12


def test_it_turns_leaf_by_leaf_from_one_number_to_the_other():
    s = scene("flip_counter", **{"from": 12, "to": 9, "step": 1}, times=2)
    assert s.texts == ["12", "11", "10", "09"] and s.lands == 2.0
    assert shown(s, 0.0) == "12" and shown(s, 0.7) == "11" and shown(s, 1.99) == "10" and shown(s, 2.4) == "09"
    before, after, fell = s._cells(2.1)[1]
    assert (before, after) == ("0", "9") and 0 < fell < 1
    assert s.sounds()[-1] == ("pop", 2.0)
    assert ("keystroke", round(s.changes[1], 3)) in s.sounds()


def test_a_long_count_skips_evenly_and_lands_on_its_number():
    s = scene("flip_counter", to="1250", step=1)
    assert len(s.texts) <= 17 and s.texts[-1] == "1,250" and s.texts[0].strip() == "0"
    assert scene("flip_counter", to="1250", language="es").texts[-1] == "1.250"
    assert scene("flip_counter", to="2.50", **{"from": 1}).texts[-1] == "2.50"
    assert scene("flip_counter", to=5, **{"from": 5}).sounds() == [("whoosh", 0.0)]


@pytest.mark.parametrize("spec, message", [({}, "needs 'to'"), ({"to": "many"}, "to: .many. has no number"), ({"to": 5, "step": 0}, "step must be a number other than 0"),
                                           ({"to": 12345678901234}, "up to 13 characters")])
def test_mistakes_of_flip_counter(spec, message):
    with pytest.raises(PlanError, match=message):
        scene("flip_counter", **spec)


def test_flip_counter_in_spanish():
    assert legacy_es.graphic(parse_cue('contador desde=30 hasta=7 paso=1 unidad=días')) == {
        "template": "flip_counter", "from": "30", "to": "7", "step": "1", "unit": "días"}


# ── options ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("n", [2, 3, 4, 5, 8])
def test_options_are_read_before_and_after_the_choice(size, theme, n):
    items = "; ".join([LONG_NAME, "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"][:n])
    for extra in ({}, {"title": LONG, "kicker": "New", "highlight": n}, {"title": "Hi", "highlight": 1, "dur": 1.5}):
        s = scene("options", size, theme, items=items, **extra)
        readable(s, (0.3, s.at, s.settle, s.dur - 0.05), margin=60)
        assert covered(s, 0.0) > 0.4


@pytest.mark.parametrize("size", SIZES)
def test_the_cut_of_two_moves_away_from_the_chosen_one_when_it_is_said(size):
    first, second = (scene("options", size, items="A; B", highlight=k, at=2) for k in (1, 2))
    assert first._cut(1.99) == pytest.approx(second._cut(1.99))
    assert first._cut(3) > first._cut(1.99) + 0.05 * first.long and second._cut(3) < second._cut(1.99) - 0.05 * first.long
    assert ("pop", 2.0) in first.sounds()
    assert len(scene("options", items="A; B").sounds()) == 1          # nobody wins


def test_the_chosen_tile_grows_and_the_others_shrink():
    s = scene("options", items="A; B; C; D", highlight="c", at=1.5)

    def height(i, t):
        cv = ProbeCanvas(*VERTICAL, s.st.measure)
        s._tile(cv, i, t)
        return max(b[3] for _, b in cv.shapes) - min(b[1] for _, b in cv.shapes)
    assert height(2, 3) > height(2, 1.4) and height(0, 3) < height(0, 1.4)


@pytest.mark.parametrize("spec, message", [({}, "needs 'items'"), ({"items": "One"}, "takes 2 to 8 items, not 1"),
                                           ({"items": "A;B", "highlight": 3}, "highlight '3' is not one of its labels"),
                                           ({"items": "A;B", "at": "later"}, "'at' must be a number of seconds")])
def test_mistakes_of_options(spec, message):
    with pytest.raises(PlanError, match=message):
        scene("options", **spec)


def test_a_choice_may_be_said_from_the_first_instant():
    assert scene("options", items="A;B", highlight=1, at=0).at == 0.0


def test_options_in_spanish():
    assert legacy_es.graphic(parse_cue('opciones elementos="A; B" resaltar=2 segundo=1.5')) == {
        "template": "options", "items": "A; B", "highlight": "2", "at": "1.5"}


LIGHT = {"colors": {"bg": "#F4EFE6", "stage": "#F4EFE6"}}


@pytest.mark.parametrize("theme", [None, PRINTED, LIGHT, {"colors": {"bg": "#808080"}}])
def test_the_names_that_did_not_win_are_still_read_on_their_tiles(theme):
    s = scene("options", VERTICAL, theme, items="A; B; C; D; E; F", highlight=1)
    for i in range(1, 6):
        tile = colors.mix(colors.mix(s.tones[i % len(s.tones)], s.st.theme["colors"]["bg"], 0.66), s.st.theme["colors"]["bg"], 0.42)
        assert colors.contrast(s._dimmed(i), tile) >= 4.5
        letters = {c[6] for c in probe(s, s.dur - 0.05).calls if c[0] == "text" and c[1] == "ABCDEF"[i]}
        assert s._dimmed(i) in letters
    assert colors.contrast("#000000", "#FFFFFF") == pytest.approx(21) and colors.contrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("theme", [None, PRINTED])
def test_eight_names_in_portrait_are_large_enough(theme):
    s = scene("options", VERTICAL, theme, title="Which one uses the most battery?", highlight=5,
              items="Screen brightness; Music; Maps; Mail; Synchronization; Camera; Games; Notifications")
    assert min(size for _, size in s.names) >= 34


def test_two_in_landscape_are_large_and_the_word_between_them_too():
    s = scene("options", LANDSCAPE, title="Where do you keep your photos?", items="On the phone; In the cloud", highlight=2)
    assert s.art > 0.45 * 1080 * 0.9 and s._or_y() * 1080 > s.room[1]
    discs = [c[1].bounds() for c in probe(s, 0.9).calls if c[0] == "fill" and c[2] == s.color]
    assert any(200 < b[2] - b[0] < 230 and abs((b[2] - b[0]) - (b[3] - b[1])) < 2 for b in discs)


# ── pile ─────────────────────────────────────────────────────────────────────
def names_seen(s, t):
    """(what is written, its box) on the things of the pile that have landed, in the order they are drawn."""
    return [(w, b) for w, b in probe(s, t).text_boxes if any(w in pair for pair in s.items)]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("n", [1, 2, 5, 8])
def test_a_pile_leaves_every_name_in_sight(size, theme, n):
    names = [LONG_NAME, "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"][:n]
    for extra in ({}, {"title": LONG, "kicker": "New", "source": "Source: sample", "total": True}, {"total": "A lot", "dur": 1.5}):
        s = scene("pile", size, theme, items="; ".join(f"{x}:${i + 1}00" for i, x in enumerate(names)), **extra)
        readable(s, (s.dur - 0.05,))
        assert covered(s, 0.0) > 0.25
        for i in range(n - 1):                             # the paper on it starts under its name
            top = s.rest[i + 1][1] - s.h / 2
            assert s.rest[i][1] - s.h / 2 + s.band_h * 0.53 + s.names[i][1] * len(s.names[i][0]) * 0.56 < top + 0.12 * s.strip


def test_the_total_counts_up_as_they_land():
    s = scene("pile", items="Rent:$800; Food:$320.50", total=True, times="1, 2")
    assert "$0.00" in words(s, 0.9) and "$800.00" in words(s, 1.5) and "$1,120.50" in words(s, 2.1)
    assert [x for x in s.sounds() if x[0] == "pop"] == [("pop", 1.0), ("pop", 2.0)]
    told = scene("pile", items="Rent; Food", total="Too much", times="1, 2")
    assert "Too much" not in words(told, 1.9) and "Too much" in words(told, 2.5)


def test_things_fall_from_above_and_stay():
    s = scene("pile", items="A:$1; B:$2", times="1, 2")
    assert not [w for w, _ in names_seen(s, 1.3) if w == "B"]
    high, rest = (next(b for w, b in names_seen(s, t) if w == "B") for t in (1.93, 3.0))
    assert high[1] < rest[1] - 5
    assert s.kinds == "receipt" and scene("pile", items="A; B").kinds == "card"


@pytest.mark.parametrize("spec, message", [({}, "needs 'items'"), ({"items": ";".join("ABCDEFGHI")}, "takes 1 to 8 items, not 9"),
                                           ({"items": "A;B", "total": True}, "each item needs one"), ({"items": "A", "look": "box"}, "is not one of receipt, card")])
def test_mistakes_of_pile(spec, message):
    with pytest.raises(PlanError, match=message):
        scene("pile", **spec)


def test_pile_in_spanish():
    assert legacy_es.graphic(parse_cue('Montón elementos="A:$1; B:$2" total=si aspecto=Tarjeta')) == {
        "template": "pile", "items": "A:$1; B:$2", "total": "si", "look": "card"}
    assert legacy_es.graphic({"plantilla": "monton"})["template"] == "pile"


# ── radar ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("n", range(1, 9))
def test_every_node_of_a_radar_is_read(size, theme, n):
    items = "; ".join(["Phone", "A long name", "TV", "Speaker", "Camera", "Center", "Watch", "Last"][:n])
    for extra in ({}, {"title": LONG, "kicker": "New", "hub": LONG_NAME, "source": "Source: sample"}, {"hub": "Router", "title": "Hi", "dur": 1.5}):
        s = scene("radar", size, theme, items=items, **extra)
        readable(s, (0.3, s.dur - 0.05), margin=60)
        assert covered(s, 0.0) > 0.3
        for i, (x, y) in enumerate(s.places):              # what stands before a node does not cover its name
            foot = y + s.tile * 0.2
            rows, letters = s.names[i]
            half = max(s.st.measure(r, "label", letters) for r in rows) / 2
            for k, (u, v) in enumerate(s.places):
                if v > y + 1 and abs(u - x) < (s.tile * 0.42 + half) * 0.9:
                    assert v - s.tile > foot, (n, i, k)


@pytest.mark.parametrize("size", [*SIZES, (1080, 1350), (1400, 1080)])
@pytest.mark.parametrize("n", range(1, 9))
def test_nothing_of_a_radar_is_on_a_name(size, n):
    items = "; ".join(["Phone", "A long name", "Television", "Speaker", "Camera", "Refrigerator", "Thermostat", "Watch"][:n])
    for extra in ({}, {"title": "One signal, the whole house", "hub": "Main router", "source": "Source: sample"}):
        s = scene("radar", size, None, items=items, **extra)
        assert not s._covered() and s.tile > 0.066 * min(size)
        cv = probe(s, s.dur - 0.05)
        names = [b for w, b in cv.text_boxes if w in " ".join(s.items)]
        wall = {w for w, _ in cv.text_boxes}
        assert set(items.replace(";", "").split()) <= set(" ".join(wall).split())
        for i in range(n):                                      # the checks are not under them either
            (x, y), (dx, dy) = s.places[i], s.checks[i]
            u, v, r = x + dx * s.tile * 0.88, y + (dy * 0.88 - 0.64) * s.tile, s.tile * 0.15
            for a, b, c, d in names:
                assert min(c, u + r) <= max(a, u - r) or min(d, v + r) <= max(b, v - r), (n, i)


def test_the_first_waves_are_gone_before_the_nodes_that_do_not_light():
    s = scene("radar", items="Phone; Laptop; TV; Speaker; Camera", times="1, 2, 3, 4, 4.4", hub="Router")
    drawn = []
    s._ring = lambda cv, path, q, alpha: drawn.append((q, alpha))
    for t in [0.02 * k for k in range(1, 26)]:                   # (the wave of the first node starts at 0.5)
        drawn.clear()
        s._floor(ProbeCanvas(*VERTICAL), t)
        for q, alpha in drawn:
            assert alpha <= 0 or q < s.near, (t, q, alpha)
        assert t > 0.35 or any(alpha > 0.2 for _, alpha in drawn)      # and there is one from the first instant


def test_the_arcs_of_the_hub_are_cut_where_a_name_is():
    from social_video_editor.domain.graphics.radar import _outside
    line = [(float(k), 0.0) for k in range(11)]
    assert _outside(line, [(3.5, -1, 6.5, 1)]) == [line[:4], line[7:]] and _outside(line, [(-1, -1, 20, 1)]) == []


def test_a_node_lights_up_when_the_wave_reaches_it():
    s = scene("radar", items="Phone; Laptop", times="1, 2.5", hub="Router")
    waves = s._waves(0.0)
    assert any(w + 0.5 * s._far(1) == pytest.approx(2.5) for w in waves)

    def checks(t):
        green = [c for c in probe(s, t).calls if c[0] == "fill" and "#12A150" in map(str, c[1:])]
        return len(green)
    assert checks(0.9) == 0 and checks(1.8) == 1 and checks(3.4) == 2
    assert [x for x in s.sounds() if x[0] == "pop"] == [("pop", 1.0), ("pop", 2.5)]


def test_mistakes_of_radar_and_its_spanish_keys():
    with pytest.raises(PlanError, match="needs 'items'"):
        scene("radar")
    with pytest.raises(PlanError, match="no illustration called 'zebra'"):
        scene("radar", items="A", hub_icon="zebra")
    assert legacy_es.graphic(parse_cue('Radar centro="Casa" elementos="A; B" icono_centro=nube')) == {
        "template": "radar", "hub": "Casa", "items": "A; B", "hub_icon": "nube"}


# ── kinetic_title ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("spec", [{"text": "Stop"}, {"text": "Your phone does not need more memory", "highlight": "memory"},
                                  {"text": "Extraordinarily uncharacteristic telecommunications", "highlight": 1, "kicker": "New", "source": "Source: sample"},
                                  {"text": "a b c d e f g h i j k l m n", "dur": 1.5}, {"text": "One two | three four five", "highlight": "four five", "dur": 12}])
def test_the_words_of_a_kinetic_title_are_large_and_apart(size, theme, spec):
    s = scene("kinetic_title", size, theme, **spec)
    x0, y0, x1, y1 = s.st.safe
    boxes = [(x - w / 2, y - z * 0.4, x + w / 2, y + z * 0.4) for x, y, z, w in s.places]
    for i, a in enumerate(boxes):
        assert a[0] > x0 - 2 and a[2] < x1 + 2 and a[1] > y0 - 2 and a[3] < y1 + 2
        for b in boxes[i + 1:]:
            assert min(a[2], b[2]) <= max(a[0], b[0]) or min(a[3], b[3]) <= max(a[1], b[1])
    widest = max(sum(1 for _ in s.words[a:b]) and s._width(a, b) * s.places[a][2] for a, b in zip(s.cuts, s.cuts[1:]))
    assert widest > 0.55 * (x1 - x0) or len(s.words) == 1
    assert covered(s, 0.0) > 0.05 * min(len(s.words), 3) and covered(s, s.settle) > 0.05 * min(len(s.words), 3)
    if len(s.words) < 8:
        readable(s, (s.settle,), margin=60)


@pytest.mark.parametrize("size", SIZES)
def test_the_words_of_a_kinetic_title_never_leave_the_frame_once_in(size):
    s = scene("kinetic_title", size, text="Your phone does not need more memory", highlight="memory")
    for i, at in enumerate(s.at):
        if i in s.chosen:
            continue
        for k in range(1, 20):                                  # the spring goes past its place and comes back
            x, _, _, scale, _ = s._pose(i, at + k / 30)
            half = s.places[i][3] / 2 * scale
            if k > 3:
                assert x - half > 0 and x + half < size[0]


def test_the_chosen_words_get_a_row_and_each_word_comes_at_its_time():
    s = scene("kinetic_title", text="It is not more memory you need", highlight="more memory", times="0, 0.4, 0.8, 1.2, 1.6, 2, 2.4", dur=4)
    assert s.chosen == (3, 4) and {3, 5} <= set(s.cuts)
    there = [s._pose(1, t)[3] for t in (0.32, 0.45, 1.2)]
    assert there[0] < there[1] and there[2] == pytest.approx(1.0, abs=0.06)
    assert ("pop", 1.2) in s.sounds()


@pytest.mark.parametrize("spec, message", [({}, "needs 'text'"), ({"text": " | "}, "needs 'text'"), ({"text": "a " * 15}, "up to 14 words, not 15"),
                                           ({"text": "One two", "highlight": "three"}, "highlight 'three' is not in its text")])
def test_mistakes_of_kinetic_title(spec, message):
    with pytest.raises(PlanError, match=message):
        scene("kinetic_title", **spec)


def test_kinetic_title_in_spanish():
    assert legacy_es.graphic(parse_cue('título_cinético texto="Hola mundo" resaltar=mundo'))["template"] == "kinetic_title"


# ── how they look ────────────────────────────────────────────────────────────
def test_what_is_thrown_on_a_pile_never_passes_behind_its_title():
    s = scene("pile", title="Where the money goes", items="Rent; Food; Phone; Movies", amounts="$800; $320; $45; $30")
    for t in [k / 60 for k in range(int(s.at[-1] * 60) + 20)]:
        boxes = probe(s, t).text_boxes
        title = [b for w, b in boxes if w in s.rows]
        under = max(b[3] for b in title)
        for w, b in boxes:
            assert w in s.rows or b[1] > under, (t, w)
        papers = [c[1].bounds() for c in probe(s, t).calls if c[0] == "clip" and c[1].bounds()]
        assert papers


def test_the_loose_leaves_of_a_counter_have_no_figures():
    s = scene("flip_counter", to=1250, unit="days", title="So far")
    assert s.spots
    board = (s.cx - s.board_w * 0.6, s.cy - s.board_h * 0.6, s.cx + s.board_w * 0.6, s.cy + s.board_h * 0.6)
    for w, (a, b, c, d) in probe(s, s.dur - 0.05).text_boxes:
        assert not w.strip().isdigit() or (a > board[0] and b > board[1] and c < board[2] and d < board[3]), w


def test_a_figure_alone_in_landscape_is_centered_with_its_label():
    s = scene("flip_counter", LANDSCAPE, to=5, label="left")
    label = next(b for w, b in probe(s, s.dur - 0.05).text_boxes if w == "left")
    left, right = label[0], s.cx + s.board_w / 2
    assert abs((left + right) / 2 - 960) < 40 and s.label_size >= 110


def test_the_words_of_a_title_never_touch_each_other_on_a_row():
    text = "Your phone does not need extraordinarily expensive memory because the battery is the problem"
    s = scene("kinetic_title", LANDSCAPE, text=text, highlight="battery")
    for t in [k / 60 for k in range(int(s.dur * 60))]:
        for a, b in zip(s.cuts, s.cuts[1:]):
            row = [(i, s._pose(i, t)) for i in range(a, b) if not s._on_slab(i) and t >= s.at[i] - 0.1]
            for (i, p), (j, q) in zip(row, row[1:]):
                size = s.places[i][2]
                free = (q[0] - s.places[j][3] * q[3] / 2) - (p[0] + s.places[i][3] * p[3] / 2)
                assert free > 0.185 * size or abs(p[1] - q[1]) > 0.5 * size, (t, s.words[i], s.words[j], free / size)


def test_the_thickness_of_a_title_has_no_steps():
    s = scene("kinetic_title", text="Your phone")
    cv = probe(s, s.dur - 0.05)
    side = colors.mix(s.color, s.st.theme["colors"]["bg"], 0.25)
    deep = [c[1].dx for c in cv.calls if c[0] == "fill" and c[2] == side and c[1].native[1] == "Your"]
    steps = [a - b for a, b in zip(deep, deep[1:])]
    assert len(steps) > 15 and max(steps) * 2 ** 0.5 < 2.01


def test_the_floor_is_lighter_where_nothing_is_written_on_it():
    seen = {}
    for caption in ("", "Two of four"):
        s = scene("stamps", items="A; B", marks="myth", **({"caption": caption} if caption else {}))
        cv = ProbeCanvas(*VERTICAL)
        s.scenery(cv, 0.0)
        seen[caption] = [c for c in cv.calls if c[0] == "fill_linear"]
    assert seen[""] != seen["Two of four"]


def test_the_tiles_in_the_air_do_not_repeat_a_drawing():
    from social_video_editor.domain.graphics import sets
    s = scene("stamps", items="A; B", marks="myth")
    counts = []
    for n in (4, 9):
        cv = ProbeCanvas(*VERTICAL)
        sets.floaters(cv, s.st, [(100.0 * k + 60, 300, 80) for k in range(n)], 5.0)
        counts.append(len(cv.calls))
    assert counts[0] == counts[1]


# ── morph and sketch ─────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("n", [2, 3, 4])
def test_what_a_thing_turns_into_is_read_and_not_told_before(size, n):
    names = ["Phone", "Camera", "Flashlight", "Wallet"][:n]
    for extra in ({}, {"title": LONG, "kicker": "New", "source": "Source: sample"}):
        s = scene("morph", size, items="; ".join(names), dur=6.0, **extra)
        readable(s, [0.0, 0.5, s.dur - 0.05])
        assert covered(s, 1.0) > 0.35
        assert names[0] in words(s, 0.0) and not set(names[1:]) & set(words(s, 0.3))
        assert names[-1] in words(s, s.dur - 0.05) and s.start[-1] + s.long < s.dur


def test_a_morph_starts_just_before_the_thing_is_said_and_one_change_waits_for_the_other():
    s = scene("morph", items="Phone; Camera; Flashlight", times="0, 2, 4", dur=6.0)
    assert s.start[1:] == pytest.approx([1.7, 3.7]) and [x for x in s.sounds() if x[0] == "pop"]
    close = scene("morph", items="Phone; Camera; Flashlight", times="0, 2, 2.2", dur=6.0)
    assert close.start[2] >= close.start[1] + close.long
    short = scene("morph", items="Phone; Camera; Flashlight; Wallet", dur=2.0)
    assert short.start == sorted(short.start) and short.start[-1] + short.long < 2.0


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("n", range(1, 7))
def test_the_parts_of_a_sketch_are_read_and_no_line_crosses_a_name(size, n):
    names = ["Antenna", LONG_NAME, "Lights", "Cable", "Battery", "Camera"][:n]
    for extra in ({}, {"title": LONG, "kicker": "New", "source": "Source: sample"}):
        s = scene("sketch", size, subject="Router", items="; ".join(names), dur=7.0, **extra)
        readable(s, [0.0, 1.0, s.dur - 0.05])
        assert set(" ".join(names).split()) <= set(" ".join(words(s, s.dur - 0.05)).split())
        for i, wire in enumerate(s.wires):
            for k, (cx, cy) in enumerate(s.cells):
                inside = [p for p in wire if abs(p[0] - cx) < s.cw / 2 - 1 and abs(p[1] - cy) < s.ch / 2 - 1]
                assert not inside, (n, i, k)


@pytest.mark.parametrize("size", [SQUARE, (1080, 1350)])
@pytest.mark.parametrize("n", range(2, 7))
def test_the_names_of_a_sketch_are_as_large_in_a_square_as_in_the_other_shapes(size, n):
    for names in (["Camera", "Battery", "Chip", "Screen", "Speaker", "Memory"], ["Rear camera", "Rechargeable battery", "Main processor", "Curved glass", "Loudspeaker", "Internal memory"]):
        for extra in ({}, {"title": "What is inside a phone"}):
            def least(frame):
                s = scene("sketch", frame, subject="Phone", items="; ".join(names[:n]), dur=7.0, **extra)
                return min(size for _, size in s.names)
            assert least(size) > 0.75 * min(least(VERTICAL), least(LANDSCAPE)), (names[:n], extra)


@pytest.mark.parametrize("size", [SQUARE, (1080, 1350), (1080, 1440)])
@pytest.mark.parametrize("n", range(2, 7))
def test_the_lines_of_a_square_sketch_go_past_the_name_of_the_thing(n, size):
    for subject, icon in (("Phone", "phone"), ("Laptop", "laptop"), ("My telephone", "phone")):
        for extra in ({}, {"title": "What is inside"}):
            s = scene("sketch", size, subject=subject, icon=icon, items="; ".join(["Camera", "Battery", "Chip", "Lights", "Cable", "Memory"][:n]), dur=7.0, **extra)
            rows, high = s.label
            right = s.main[0] + max(s.st.measure(r, "label", high) for r in rows) / 2 + high * 0.45
            under = s.main[1] + s.main[2] * 0.5
            assert all(x > right for wire in s.wires for x, y in wire if y > under), (subject, extra)
            assert all(x <= s.cells[i][0] - s.cw / 2 + 1 for i, wire in enumerate(s.wires) for x, _ in wire)


def test_a_part_of_a_sketch_is_not_shown_before_it_is_said():
    s = scene("sketch", subject="Router", items="Antenna; Cable", times="2, 3.5", dur=6.0)
    assert "Router" in words(s, 0.0) and "Antenna" not in words(s, 1.7) and "Antenna" in words(s, 2.4) and "Cable" not in words(s, 3.2)
    assert s.first <= 2.0 and [x for x in s.sounds() if x[0] == "pop"] == [("pop", 2.0), ("pop", 3.5)]


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("name", ["morph", "sketch"])
def test_every_layer_that_is_opened_is_closed_at_any_time(name, size):
    """One left open moves all that is drawn after it: the title fell on the board while the pencil faded out."""
    spec = {"morph": {"items": "Phone; Camera"}, "sketch": {"subject": "Phone", "items": "Battery; Camera; Chip; Cable"}}[name]
    s = scene(name, size, dur=6.0, **spec)
    for i in range(61):
        cv = RecordingCanvas(*size)
        s.draw(cv, i / 10)
        calls = [c[0] for c in cv.calls]
        assert sum(calls.count(k) for k in ("save", "push_alpha", "push_blur")) == calls.count("restore"), i / 10


def test_mistakes_of_morph_and_sketch_and_their_spanish_keys():
    with pytest.raises(PlanError, match="there is no illustration for 'Zzyzx'"):
        scene("morph", items="Phone; Zzyzx")
    with pytest.raises(PlanError):
        scene("morph", items="Phone")
    with pytest.raises(PlanError, match="needs 'subject'"):
        scene("sketch", items="Antenna")
    with pytest.raises(PlanError, match="there is no illustration for 'Zzyzx'"):
        scene("sketch", subject="Zzyzx", items="Antenna")
    assert legacy_es.graphic(parse_cue('Transformar elementos="Celular; Mapa"')) == {"template": "morph", "items": "Celular; Mapa"}
    assert legacy_es.graphic(parse_cue('Trazo sujeto="Router" elementos="Chip"')) == {"template": "sketch", "subject": "Router", "items": "Chip"}


def test_the_pieces_of_two_drawings_are_matched_in_the_order_they_are_painted():
    from social_video_editor.domain.graphics import outlines
    from social_video_editor.domain.graphics.icons import icon_ink
    st = Stage(*VERTICAL, build_theme(None))
    a, b = (outlines.parts(st, name, 400, icon_ink(st, name, None)[0], active=0.0) for name in ("phone", "camera"))
    pairs = outlines.pairs(a, b)
    assert [x for x, _ in pairs if x] == a and [y for _, y in pairs if y] == b
    both = [(x, y) for x, y in pairs if x and y]
    assert both and all(bool(x.width) == bool(y.width) for x, y in both)      # a filled piece never becomes a line
    assert all(outlines.svg(x.path, 4).startswith("M") for x in a)
    flat_sides = outlines.svg(rect(0, 0, 10, 10)), outlines.svg(round_rect(0, 0, 10, 40, 5), 2)
    assert flat_sides[1].count("L") == 2 and flat_sides[0].count("L") >= 3      # (sides of no length are not sent)
    assert outlines.contours(a) and all(len(line) >= 2 for line in outlines.contours(a))


@pytest.mark.parametrize("times, dur", [("0, 1.4, 2, 2.7", 3.6), ("0, 1.8, 2.4, 3.3", 4.0), ("0, 4, 4.5, 5", 6.0)])
def test_things_said_in_a_row_change_when_they_are_said(times, dur):
    s = scene("morph", items="Phone; Camera; Flashlight; Wallet", times=times, dur=dur)
    for start, said in zip(s.start[1:], [float(x) for x in times.split(",")][1:]):
        assert -0.2 <= start + s.long / 2 - said <= 0.2                        # the plate turns over just as it is named


def test_the_thing_that_changes_is_the_large_one_in_a_square_too():
    s = scene("morph", SQUARE, items="Phone; Camera; Flashlight", title="Everything your phone already is", kicker="Look", source="An example")
    assert s.art > 1.8 * s.plate_h
