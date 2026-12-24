"""`code` with `becomes`: a piece of code that turns into another one."""
from __future__ import annotations

import math

import pytest
from test_graphics_objects import LANDSCAPE, VERTICAL, drawn, stage

from social_video_editor.adapters.files import legacy_es
from social_video_editor.domain.graphics import code_change, make_scene
from social_video_editor.domain.graphics import screens
from social_video_editor.domain.graphics.links import wordless
from social_video_editor.domain.graphics.screens import tokens
from social_video_editor.domain.models import PlanError

BEFORE = "def total(cart):\n    s = 0\n    for item in cart:\n        s = s + item.price\n    return s"
AFTER = "def total(cart):\n    return sum(item.price for item in cart)"
SPEC = {"template": "code", "lang": "python", "text": BEFORE, "becomes": AFTER, "dur": 6}
FLAT = {"decor": {"style": "flat"}}


def change(before, after):
    pages = [code_change.listing(lines, lambda line: [(0, len(line))]) for lines in (before, after)]
    return code_change.pieces(*pages, lambda line: tokens(line, False), lambda line: 0)


def told(cv):
    return "".join(c[1] for c in cv.calls if c[0] == "text" and c[4] == "mono").replace(" ", "")


def test_each_word_stays_leaves_or_comes_and_none_is_lost():
    found = change(["a = 1", "print(a)"], ["b = 1", "print(a, b)"])
    was, now = [p.text for p in found if p.was], [p.text for p in found if p.now]
    assert sorted(was) == sorted("a = 1 print ( a )".split()) and sorted(now) == sorted("b = 1 print ( a , b )".split())
    assert {p.text for p in found if p.was and p.now} >= {"=", "1", "print", "(", ")"}
    assert next(p for p in found if p.text == ")").now == (1, "print(a, b")


def test_a_lone_sign_does_not_cross_the_screen():
    found = change(["one(", "two"], ["three", "four", "five("])
    assert not [p for p in found if p.was and p.now]


def test_what_is_new_is_marked_in_one_go():
    assert code_change.news(change(["x"], ["x = sum(y) + 1", "z"])) == [(0, "x ", "= sum(y) + 1"), (1, "", "z")]


@pytest.mark.parametrize("look", [None, FLAT])
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("dur", [3, 6, 12])
def test_the_code_is_typed_and_turns_into_the_other(size, look, dur):
    scene = make_scene({**SPEC, "dur": dur}, stage(size, look))
    assert scene.fits() and scene.typed <= scene.change_t < scene.changed < dur - 0.3
    typed = told(drawn(scene, scene.change_t - 0.01))
    assert "s=s+item.price" in typed and "returns" in typed and "sum" not in typed
    done = told(drawn(scene, scene.changed + 0.01))
    assert "returnsum(item.priceforitemincart)" in done and "s=s+" not in done
    for k in range(21):                                                # in between, what travels is always there
        assert "foritemincart" in told(drawn(scene, scene.change_t + (scene.changed - scene.change_t) * k / 20))


@pytest.mark.parametrize("look", [None, FLAT])
def test_the_words_travel_without_a_jump(look):
    scene = make_scene(SPEC, stage(VERTICAL, look))

    def place(t):
        return [(c[2], c[3]) for c in drawn(scene, t).calls if c[0] == "text" and c[4] == "mono" and "for" in c[1]][0]
    spots = [place(scene.change_t - 0.02 + k / 30) for k in range(int((scene.changed - scene.change_t) * 30) + 3)]
    steps = [abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(spots, spots[1:])]
    assert max(steps) < 0.25 * (abs(spots[0][0] - spots[-1][0]) + abs(spots[0][1] - spots[-1][1]) + 1) and steps[0] < 2 and steps[-1] < 2


@pytest.mark.parametrize("at", [1.0, 3.0, 4.0])
def test_it_changes_when_it_is_said_and_the_output_and_the_mark_belong_to_the_new_code(at):
    scene = make_scene({**SPEC, "becomes_at": at, "output": "59.90", "highlight": "sum"}, stage())
    assert scene.change_t == pytest.approx(at, abs=0.35) and scene.typed <= scene.change_t
    assert scene.hi == 1 and scene.changed < scene.out_t[0] < scene.mark_t < scene.dur
    assert ("whoosh", scene.change_t) in scene.sounds()
    assert BEFORE.split("\n")[1] in scene.lines() and AFTER.split("\n")[1] in scene.lines()


def test_a_decimal_comma_is_a_decimal():
    assert make_scene({**SPEC, "becomes_at": "2,5"}, stage()).change_at == 2.5


def test_a_code_that_does_not_change_is_as_it_was():
    scene = make_scene({k: v for k, v in SPEC.items() if k != "becomes"}, stage())
    assert not scene.becomes and scene.first is scene.last and len(scene.line_t) == len(scene.code) == 5
    assert scene.lines() == [line for line in BEFORE.split("\n")]


@pytest.mark.parametrize("extra, message", [
    ({"lang": "bash"}, "say the language"), ({"becomes": BEFORE}, "says the same"), ({"becomes": "; ".join("x" * 13)}, "in 'becomes'"),
    ({"becomes_at": "soon"}, "must be a second"), ({"becomes_at": float("nan")}, "must be a second"), ({"becomes": "  "}, "has no code"), ({"becomes": "", "becomes_at": 2}, "needs 'becomes'")])
def test_mistakes_are_explained(extra, message):
    with pytest.raises(PlanError, match=message):
        make_scene({**SPEC, **extra}, stage())


def test_in_spanish():
    assert legacy_es.GRAPHIC_KEYS["cambia_a"] == "becomes" and legacy_es.GRAPHIC_KEYS["cambia_en"] == "becomes_at"


def test_a_lone_number_does_not_cross_the_screen():
    found = change(["x = 1", "go()"], ["y", "z", "compute(1)"])
    assert not [p for p in found if p.text == "1" and p.was and p.now]


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("before, after", [(BEFORE, None), (BEFORE, AFTER), (AFTER, BEFORE)])
def test_a_template_that_lays_the_code_out_by_itself_goes_on_working(size, before, after):
    """Packs do it: they inherit `Code`, wrap the lines for a window of their own and time the typing."""
    class Own(screens.Code):
        def layout(self):
            super().layout()
            self.cols = 14
            self.wrapped = [screens._wrap(line, self.cols) for line in self.code]
            self.first_row, self.code_rows = [], 0
            for rows in self.wrapped:
                self.first_row.append(self.code_rows)
                self.code_rows += len(rows)
            self.line_t = [0.1 * i for i in range(len(self.code))]
            self.typed, self.cps = 2.0, 40.0

    scene = Own({"template": "code", "lang": "python", "text": before, "dur": 6, **({"becomes": after} if after else {})}, stage(size))
    for k in range(13):
        drawn(scene, k * 0.49)
    rows = [c[1] for c in drawn(scene, 5.9).calls if c[0] == "text" and c[4] == "mono" and not c[1].isdigit()]
    assert "".join(rows).replace(" ", "") == (after or before).replace("\n", "").replace(" ", "").replace("=0", "=")      # (the 0 went with the line numbers)
    assert len({c[3] for c in drawn(scene, 5.9).calls if c[0] == "text" and c[1].strip() and c[1] in rows}) == scene.code_rows


@pytest.mark.parametrize("dur, lines", [(2, 5), (3, 12)])
@pytest.mark.parametrize("look", [None, FLAT])
def test_the_new_code_is_seen_in_a_short_graphic(dur, lines, look):
    text = "\n".join(f"step_{i}(x)" for i in range(lines))
    scene = make_scene({"template": "code", "lang": "python", "text": text, "becomes": "run(steps)", "dur": dur}, stage(VERTICAL, look))
    assert scene.changed <= dur - 0.4


@pytest.mark.parametrize("look", [None, FLAT])
def test_no_plates_are_left_when_the_words_go(look):
    scene = make_scene({**SPEC, "dur": 3, "becomes_at": 3}, stage(VERTICAL, look))
    t = (scene.changed + scene.dur) / 2
    seen = []
    cv = drawn(scene, t)
    cv.wordless = True
    assert wordless(cv)
    before = len(cv.calls)
    scene._news(cv, t, 0.0, lambda row: seen.append(row) or 0.0)
    assert len(cv.calls) == before and not seen and math.isfinite(scene.changed)
