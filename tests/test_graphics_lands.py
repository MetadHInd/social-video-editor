"""`times` in the data graphics (domain/graphics/lands.py): each item is read at its second, in both drawings."""
from __future__ import annotations

import pytest

from social_video_editor.domain.graphics import RecordingCanvas, build_theme, lands, make_scene, sets
from social_video_editor.domain.graphics.keys import misspelled
from social_video_editor.domain.graphics.overlays import item_times
from social_video_editor.domain.graphics.scene import Stage
from social_video_editor.domain.models import PlanError

SIZES = ((1080, 1920), (1920, 1080))
BARS = {"template": "bars", "title": "Hours", "data": "Phone:1540, Tablet:4060, Laptop:2570", "highlight": "Tablet", "dur": 6}
LINE = {"template": "line_chart", "title": "Sold", "data": "2019:12, 2021:30, 2024:75", "dur": 6}
LIST = {"template": "list", "title": "Tips", "items": "Charge; Restart; Update", "dur": 6}
VERSUS = {"template": "versus", "left": "Phone", "right": "Laptop", "rows": "Battery:2050|940; Weight:310|1560; Price:3070|8090", "dur": 6}
NUMBER = {"template": "number", "value": 120, "label": "A year", "dur": 5}
DIAGRAM = {"template": "diagram", "nodes": "Phone, Router, Internet", "edges": "Phone>Router; Router>Internet", "dur": 7}
READ = [(BARS, ["1,540", "4,060", "2,570"]), (LINE, ["12", "30", "75"]), (LIST, ["Charge", "Restart", "Update"]), (VERSUS, ["2,050", "1,560", "8,090"])]


def scene(spec, size=SIZES[0], style="solid"):
    return make_scene(spec, Stage(*size, build_theme({"decor": {"style": style}}), language="en"))


def written(s, t) -> dict[str, float]:
    """What is written at `t`, and how opaque it is (letters drawn as shapes: 1)."""
    cv, out = RecordingCanvas(s.st.W, s.st.H), {}
    s.draw(cv, t)
    for name, *args in cv.calls:
        if name == "text":
            out[args[0]] = max(args[6], out.get(args[0], 0.0))
        elif name == "text_path":
            out[args[0]] = 1.0
    return out


def read_at(s, text) -> float:
    """The first second from which `text` is read."""
    return next(i / 100 for i in range(int(s.dur * 100)) if written(s, i / 100).get(text, 0.0) > 0.9)


@pytest.mark.parametrize("style", ["solid", "flat"])
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec, texts", READ, ids=lambda v: v["template"] if isinstance(v, dict) else "")
def test_each_item_is_read_at_its_time(spec, texts, size, style):
    times = [1.0, 2.6, 4.4]
    s = scene({**spec, "times": times}, size, style)
    for text, at in zip(texts, times, strict=True):
        assert text not in written(s, at - lands.LEAD - 0.02)               # nothing of it before its entrance
        assert written(s, at)[text] > 0.9
        if spec is not LIST and text != "75":                                # (they come in whole: a plate that flies or grows)
            assert read_at(s, text) == pytest.approx(at, abs=0.1)
    assert s.settle > times[-1]                                             # (a settled picture is a loop: nothing may come after)


@pytest.mark.parametrize("style", ["solid", "flat"])
@pytest.mark.parametrize("more", [{}, {"icon": "phone"}, {"count": False}, {"value": "Never"}])
def test_the_figure_lands_at_its_time_and_the_rest_waits_for_it(style, more):
    spec = {**NUMBER, **more, "times": 2.5}
    s, text = scene(spec, style=style), str(spec["value"])
    early = written(s, 2.5 - lands.LEAD - 0.02)
    assert not any(any(ch.isdigit() for ch in w) or w == text for w in early) and any("A year" in w for w in early)
    assert read_at(s, text) == pytest.approx(2.5, abs=0.1) or not s.counts
    assert text in written(s, 2.5) and s.sounds()[-1] == ("pop", 2.5)


@pytest.mark.parametrize("style", ["solid", "flat"])
@pytest.mark.parametrize("size", SIZES)
def test_the_marker_is_at_each_thing_when_it_is_said(size, style):
    s = scene({**DIAGRAM, "times": "0.5, 2, 5.2"}, size, style)
    assert [round(t, 3) for name, t in s.sounds() if name == "pop"] == [2.0, 5.2]
    ends = [e["way"][-1] if "way" in e else e["pts"][-1] for e in s.edges]
    where = (lambda t: s._packet(t)[0]) if style == "solid" else s._marker
    for at, end, start in zip((2.0, 5.2), ends, (1.2, 3.0), strict=True):
        assert where(at) == pytest.approx(end, abs=0.02 if style == "solid" else 1.0)
        assert where(start) != pytest.approx(end, abs=0.1)


@pytest.mark.parametrize("style", ["solid", "flat"])
def test_a_long_wait_does_not_stop_the_diagram_and_steps_said_together_are_drawn(style):
    for times in ("0, 0, 0", "0, 1, 6", "3, 3.1, 3.2", "6.9, 7, 8"):
        s = scene({**DIAGRAM, "times": times}, style=style)
        for i in range(0, 70):
            s.draw(RecordingCanvas(1080, 1920), i / 10)
        arrives = [t for name, t in s.sounds() if name == "pop"]
        assert arrives == sorted(arrives) and arrives[-1] <= s.dur - lands.REST + 1e-6


@pytest.mark.parametrize("style", ["solid", "flat"])
def test_the_sounds_of_the_items_are_at_their_times(style):
    pops = {"bars": [3.0], "line_chart": [4.4], "list": [1.0, 3.0, 4.4], "versus": [1.0, 3.0, 4.4]}
    for spec, _ in READ:
        s = scene({**spec, "times": "1, 3, 4.4"}, style=style)
        heard = [round(t, 3) for name, t in s.sounds() if name == "pop"]
        assert [t for t in heard if t >= 1] == pops[spec["template"]]


def test_without_times_nothing_changes_and_an_open_list_is_the_same():
    for spec, _ in [*READ, (DIAGRAM, []), (NUMBER, [])]:
        for style in ("solid", "flat"):
            plain, open_ = scene(spec, style=style), scene({**spec, "times": "-, -" if spec is not NUMBER else "-"}, style=style)
            for t in (0.0, 0.4, 1.3, 5.0):
                assert written(plain, t) == written(open_, t)
            assert plain.sounds() == open_.sounds() and plain.settle == open_.settle


def test_what_has_no_time_goes_in_order_between_its_neighbours():
    def at(times, n=4, dur=10.0, **k):
        return lands.lands({"times": times}, n, dur, "bars", **k)

    assert at("2, -, -, 5") == [2.0, 3.0, 4.0, 5.0]
    assert at([None, 2, None, 4]) == [1.0, 2.0, 3.0, 4.0]
    assert at("1.5") == at([1.5]) == at(1.5) == pytest.approx([1.5, 2.4, 3.3, 4.2])
    assert at("9, -") == pytest.approx([9.0, 9.2 - 0.0667, 9.2667, 9.4], abs=0.01)             # (nearer, to be in time)
    assert at("3, 1, 2, 5") == [3.0, 3.0, 3.0, 5.0]                                              # they never go back
    assert at("1, 2, 3, 99")[-1] == 9.4 and at("-1, 2, 3, 4")[0] == 0.0                         # nor past the end
    assert at("1, 1, 1, 1", gap=0.25) == [1.0, 1.25, 1.5, 1.75]
    assert at("-, -") is None and at(None) is None and at("") is None


@pytest.mark.parametrize("times, says", [([1, float("nan")], "times must be seconds, not nan"), ([float("inf")], "times must be seconds, not inf"),
                                         (float("nan"), "times must be seconds, not nan"), ("1, nan", "times must be seconds, not 'nan'"),
                                         ("1, soon", "times must be seconds, not 'soon'"), ("1, 2, 3, 4", "4 times for 3")])
def test_wrong_times_say_what_to_fix(times, says):
    for spec in (BARS, LINE, LIST, VERSUS, DIAGRAM):
        with pytest.raises(PlanError, match=says):
            scene({**spec, "times": times})


def test_the_templates_that_had_times_take_an_open_one_too():
    assert sets.times({"times": "1, -, 3"}, 4, 9, "stamps", step=0.7) == pytest.approx([1.0, 2.0, 3.0, 3.7])
    assert sets.times({"times": "-, 2"}, 2, 9, "stamps") == [1.0, 2.0]
    assert item_times({"times": [0.4, None, 2.0]}, 3, 6, "callouts") == pytest.approx([0.4, 1.2, 2.0])


def test_times_is_a_key_of_all_of_them():
    for spec in (BARS, LINE, LIST, VERSUS, NUMBER, DIAGRAM):
        assert misspelled({**spec, "times": "1", "heard": []}) == []
