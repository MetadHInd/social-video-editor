"""Easings, the spring and the composition of tweens (domain/graphics/timeline.py)."""
from __future__ import annotations

import math
import random
import tomllib
from pathlib import Path

import pytest

from social_video_editor.domain.graphics import colors
from social_video_editor.domain.graphics.timeline import (EASINGS, SPRINGS, Spring, all_, chain, delay, easing, hold, loop,
                                                          sequence, spring, stagger, tween, wait)

PI, sin, cos, sqrt = math.pi, math.sin, math.cos, math.sqrt


def _bounce(x, n=7.5625, d=2.75):
    if x < 1 / d:
        return n * x * x
    if x < 2 / d:
        return n * (x - 1.505 / d) ** 2 + 0.75
    if x < 2.5 / d:
        return n * (x - 2.25 / d) ** 2 + 0.9375
    return n * (x - 2.625 / d) ** 2 + 0.984375


S, E, E2 = 1.70158, 2.094395, 1.39626
ORIGINAL = {       # the formulas of Motion Canvas, written out one by one
    "linear": lambda x: x,
    "in_sine": lambda x: 1 - cos(x * PI / 2),
    "out_sine": lambda x: sin(x * PI / 2),
    "in_out_sine": lambda x: -(cos(PI * x) - 1) / 2,
    "in_quad": lambda x: x * x,
    "out_quad": lambda x: 1 - (1 - x) ** 2,
    "in_out_quad": lambda x: 2 * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 2 / 2,
    "in_cubic": lambda x: x ** 3,
    "out_cubic": lambda x: 1 - (1 - x) ** 3,
    "in_out_cubic": lambda x: 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2,
    "in_quart": lambda x: x ** 4,
    "out_quart": lambda x: 1 - (1 - x) ** 4,
    "in_out_quart": lambda x: 8 * x ** 4 if x < 0.5 else 1 - (-2 * x + 2) ** 4 / 2,
    "in_quint": lambda x: x ** 5,
    "out_quint": lambda x: 1 - (1 - x) ** 5,
    "in_out_quint": lambda x: 16 * x ** 5 if x < 0.5 else 1 - (-2 * x + 2) ** 5 / 2,
    "in_expo": lambda x: 0 if x == 0 else 2 ** (10 * x - 10),
    "out_expo": lambda x: 1 if x == 1 else 1 - 2 ** (-10 * x),
    "in_out_expo": lambda x: x if x in (0, 1) else 2 ** (20 * x - 10) / 2 if x < 0.5 else (2 - 2 ** (-20 * x + 10)) / 2,
    "in_circ": lambda x: 1 - sqrt(1 - x ** 2),
    "out_circ": lambda x: sqrt(1 - (x - 1) ** 2),
    "in_out_circ": lambda x: (1 - sqrt(1 - (2 * x) ** 2)) / 2 if x < 0.5 else (sqrt(1 - (-2 * x + 2) ** 2) + 1) / 2,
    "in_back": lambda x: (S + 1) * x ** 3 - S * x * x,
    "out_back": lambda x: 1 + (S + 1) * (x - 1) ** 3 + S * (x - 1) ** 2,
    "in_out_back": lambda x: ((2 * x) ** 2 * ((S * 1.525 + 1) * 2 * x - S * 1.525)) / 2 if x < 0.5 else (
        (2 * x - 2) ** 2 * ((S * 1.525 + 1) * (x * 2 - 2) + S * 1.525) + 2) / 2,
    "in_elastic": lambda x: x if x in (0, 1) else -(2 ** (10 * x - 10)) * sin((x * 10 - 10.75) * E),
    "out_elastic": lambda x: x if x in (0, 1) else 2 ** (-10 * x) * sin((x * 10 - 0.75) * E) + 1,
    "in_out_elastic": lambda x: x if x in (0, 1) else -(2 ** (20 * x - 10) * sin((20 * x - 11.125) * E2)) / 2 if x < 0.5
    else 2 ** (-20 * x + 10) * sin((20 * x - 11.125) * E2) / 2 + 1,
    "in_bounce": lambda x: 1 - _bounce(1 - x),
    "out_bounce": _bounce,
    "in_out_bounce": lambda x: (1 - _bounce(1 - 2 * x)) / 2 if x < 0.5 else (1 + _bounce(2 * x - 1)) / 2,
}


def test_every_easing_is_checked():
    assert set(EASINGS) == set(ORIGINAL) and len(EASINGS) == 31


@pytest.mark.parametrize("name", sorted(ORIGINAL))
def test_easing_matches_the_original_formula(name):
    for i in range(11):
        assert EASINGS[name](i / 10) == pytest.approx(ORIGINAL[name](i / 10), abs=1e-6)
    assert EASINGS[name](0.0) == pytest.approx(0, abs=1e-9) and EASINGS[name](1.0) == pytest.approx(1, abs=1e-9)


def test_unknown_easing_says_the_options():
    with pytest.raises(ValueError, match="unknown easing 'bouncy'.*out_bounce"):
        easing("bouncy")


# ── spring ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", sorted(SPRINGS))
def test_spring_settles_on_its_target(name):
    s = SPRINGS[name]
    rest = s.settle()
    assert s.position(0) == 0
    x, v = s.state(rest)
    assert abs(1 - x) < 1e-3 and abs(v) < 1e-3
    assert all(abs(1 - s.position(rest * (1 + k / 10))) < 0.01 for k in range(1, 10))
    tl = spring("x", 50.0, name, start=10.0)
    assert tl.dur == rest and tl.value("x", rest) == 50.0 and tl.value("x", 1e6) == 50.0


@pytest.mark.parametrize("s", [*SPRINGS.values(), Spring(1, 1, 2), Spring(0.1, 2, 5, 3)])
def test_spring_formula_is_the_stepped_physics(s):
    """The original's loop with a tiny step converges to the closed form (swinging, critical and overdamped)."""
    dt, x, v = 1 / 40000, 0.0, s.velocity
    for k in range(1, 40001):
        v += (-s.stiffness * (x - 1) - s.damping * v) / s.mass * dt
        x += v * dt
        if k % 8000 == 0:
            assert s.position(k * dt) == pytest.approx(x, abs=2e-3)
            assert s.state(k * dt)[1] == pytest.approx(v, abs=3e-2)


def test_springs_that_never_stop_are_refused():
    with pytest.raises(ValueError, match="damping"):
        Spring(1, 1, 0)
    with pytest.raises(ValueError, match="more damping"):
        Spring(100, 1, 0.01).settle()
    with pytest.raises(ValueError, match="unknown spring 'boing'.*plop"):
        spring("x", 1, "boing", start=0)


def test_spring_played_in_a_given_time():
    s, tl = SPRINGS["plop"], spring("x", 1.0, "plop", start=0.0, dur=0.5)
    assert tl.dur == 0.5
    assert tl.value("x", 0.1) == pytest.approx(s.position(0.1 / 0.5 * s.settle()))


# ── composition ──────────────────────────────────────────────────────────────
def a(dur=1.0):
    return tween("a", 10.0, dur, start=0.0, ease="linear")


def b(dur=0.5):
    return tween("b", 1.0, dur, start=0.0, ease="linear")


def test_durations():
    assert wait(0.3).dur == 0.3
    assert chain(a(), wait(0.25), b()).dur == 1.75
    assert all_(a(), b()).dur == 1.0
    assert sequence(0.8, a(), b()).dur == 1.3
    assert sequence(0.1, a(), b()).dur == 1.0
    assert delay(2, b()).dur == 2.5
    assert loop(3, b()).dur == 1.5
    assert stagger(0.2, range(4), lambda i: tween(f"n{i}", 1, 0.5, start=0)).dur == pytest.approx(1.1)
    assert chain().dur == all_().dur == loop(0, a()).dur == 0


def test_values_at_the_boundaries():
    tl = chain(a(), wait(0.5), b())
    assert tl.at(-1) == tl.at(0) == {"a": 0.0, "b": 0.0}
    assert tl.at(0.5) == {"a": 5.0, "b": 0.0}
    assert tl.at(1.0) == {"a": 10.0, "b": 0.0}               # over, and the other has not started
    assert tl.at(1.75) == {"a": 10.0, "b": 0.5}
    assert tl.at(2.0) == tl.at(99) == {"a": 10.0, "b": 1.0}
    assert tl.span("b") == (1.5, 2.0) and tl.names == ("a", "b")


def test_a_tween_without_start_goes_on_from_where_it_was():
    tl = chain(a(), tween("a", 20.0, 1.0, ease="linear"), tween("a", 0.0, 1.0, ease="linear"))
    assert [tl.value("a", t) for t in (1, 1.5, 2, 2.5, 3)] == [10, 15, 20, 10, 0]
    with pytest.raises(ValueError, match="'z' has no value to start from"):
        tween("z", 1.0, 1.0).at(0)


def test_overlap_the_last_one_to_start_rules_and_the_other_never_returns():
    tl = all_(a(4.0), delay(1.0, tween("a", 100.0, 1.0, ease="linear")))
    assert tl.value("a", 0.99) == pytest.approx(2.475)
    assert tl.value("a", 1.0) == pytest.approx(2.5)          # picked up where the first one was: no jump
    assert tl.value("a", 1.5) == pytest.approx(51.25)
    assert tl.value("a", 3.0) == tl.value("a", 9.0) == 100.0
    same = all_(tween("x", 1.0, 1.0, start=0.0), tween("x", 5.0, 1.0, start=5.0))
    assert same.value("x", 0.5) == 5.0                       # together: the one written last


def test_loop_and_hold():
    tl = loop(3, b())
    assert [tl.value("b", t) for t in (0.25, 0.5, 0.75, 1.25, 1.5)] == [0.5, 0.0, 0.5, 0.5, 1.0]
    tl = chain(hold("s", 1.0), wait(1), hold("s", 2.0), wait(1))
    assert [tl.value("s", t) for t in (-1, 0, 0.9, 1.0, 5)] == [1, 1, 1, 2, 2] and tl.dur == 2


def test_tuples_and_colors():
    tl = tween("p", (10, (20, "#FFFFFF")), 1.0, start=(0, (0, "#000000")), ease="linear")
    x, (y, gray) = tl.value("p", 0.5)
    assert (x, y) == (5, 10) and gray[1:3] == gray[3:5] == gray[5:7] and "#000000" < gray < "#FFFFFF"
    assert tl.value("p", 0) == (0, (0, "#000000")) and tl.value("p", 1) == (10, (20, "#FFFFFF"))
    over = tween("c", "#FF0000", 1.0, start="#00FF00", ease="out_back")
    assert all(colors.is_color(over.value("c", t / 20)) for t in range(21))


@pytest.mark.parametrize("make, says", [
    (lambda: tween("x", 1, -1, start=0), "0 or more seconds"),
    (lambda: wait(float("nan")), "0 or more seconds"),
    (lambda: tween("x", "red", 1, start=0), "cannot be animated"),
    (lambda: tween("x", (1, 2), 1, start=(1, 2, 3)).at(0), "cannot go from"),
    (lambda: tween("x", "#FFFFFF", 1, start=3).at(0), "cannot go from"),
    (lambda: loop(1.5, a()), "whole number of times")])
def test_mistakes_say_what_is_wrong(make, says):
    with pytest.raises(ValueError, match=says):
        make()


def test_numpy_numbers_are_numbers():
    np = pytest.importorskip("numpy")
    tl = chain(tween("x", np.float32(2), np.float32(0.5), start=np.int64(0), ease="linear"), loop(np.int64(2), wait(np.float64(1))))
    assert tl.dur == 2.5 and tl.value("x", np.float32(0.25)) == 1.0 and type(tl.value("x", 9)) is float
    with pytest.raises(ValueError, match="cannot be animated"):
        tween("x", np.float32("nan"), 1, start=0)


def test_a_time_that_is_not_a_number():
    with pytest.raises(ValueError, match="'a' cannot be read at a time that is not a number"):
        a().at(math.nan)
    assert a().at(math.inf) == {"a": 10.0}


def test_any_order_gives_the_same_frames():
    def build():
        return chain(all_(spring("y", 1.0, "jump", start=0.0), tween("c", "#FF0000", 0.7, start="#0000FF")),
                     loop(2, tween("y", 3.0, 0.4, ease="out_elastic")), tween("y", 0.0, 0.3))
    times = [i / 30 for i in range(-5, int(build().dur * 30) + 10)]
    tl = build()
    forward = {t: tl.at(t) for t in times}
    random.Random(4).shuffle(times)
    tl = build()
    assert {t: tl.at(t) for t in times} == forward
    assert build().at(1.0) == forward[1.0]                   # asked alone, with nothing read before


def test_color_helpers():
    assert colors.mix("#102030", "#405060", 0) == "#102030" and colors.mix("#102030", "#405060", 1) == "#405060"
    for c in ("#FFB000", "#2F7BFF", "#808080", "#000000", "#FFFFFF"):
        assert colors.from_oklab(*colors.to_oklab(c)[:3]) == c
        assert colors.to_oklab(colors.darken(c, 0.3))[0] <= colors.to_oklab(c)[0] <= colors.to_oklab(colors.lighten(c, 0.3))[0]
    assert colors.mix("#FF000000", "#FF0000FF", 0.5) == "#FF000080"
    with pytest.raises(ValueError, match="#RRGGBB"):
        colors.mix("red", "#000000", 0.5)


def test_the_license_of_the_ported_code_travels_with_the_package():
    root = Path(__file__).resolve().parents[1]
    listed = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["license-files"]
    assert set(listed) == {"LICENSE", "THIRD_PARTY_NOTICES.md"}
    notice = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "Copyright (c) 2022 motion-canvas" in notice and "Permission is hereby granted" in notice
