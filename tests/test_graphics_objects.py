"""The graphics that show an object in a place (code, screen, list, product_card, headline, title) and the overlays
with a thickness; the keys of a graphic and how code is read. Synthetic data only."""
from __future__ import annotations

import pytest

from social_video_editor.adapters.files import legacy_es
from social_video_editor.application import graphic as app
from social_video_editor.domain.graphics import TEMPLATES, RecordingCanvas, Stage, build_theme, make_scene
from social_video_editor.domain.graphics import kit, props, region, screens, solid_overlays, solid_screens
from social_video_editor.domain.graphics.keys import KEYS, misspelled
from social_video_editor.domain.graphics.screens import code_lines, tokens
from social_video_editor.domain.models import PlanError
from social_video_editor.domain.script import parse_script

VERTICAL, LANDSCAPE = (1080, 1920), (1920, 1080)
PRINTED = {"stroke": {"outline": 6, "halo": 3}, "halftone": {"shadow_offset": 12}, "motion": {"on_twos": True, "boil": True, "print_in": True}}
LIGHT = {"colors": {"bg": "#F3EEE2", "paper": "#1B1B1F", "ink": "#F3EEE2", "accent": "#1F5FE0"}}


def stage(size=VERTICAL, theme=None, image=(1600, 1000)) -> Stage:
    return Stage(*size, build_theme(theme), image_size=lambda f: image if f else None)


def drawn(scene, t) -> RecordingCanvas:
    cv = RecordingCanvas(scene.st.W, scene.st.H)
    scene.paint(cv, t)
    return cv


# ── keys nobody reads ────────────────────────────────────────────────────────
def test_a_misspelled_key_is_named_with_the_right_one(monkeypatch):
    assert misspelled({"template": "code", "lines": "a", "higlight": 1}) == [("higlight", "highlight")]
    assert misspelled({"template": "bars", "data": "A:1", "durr": 3}) == [("durr", "dur")]
    assert misspelled({"template": "bars", "data": "A:1", "wibble": 3}) == [("wibble", None)]
    said = []
    monkeypatch.setattr(app, "log", said.append)
    monkeypatch.setattr(app, "_told", set())
    spec = {"template": "bars", "data": "A:1", "durr": 3}
    app.tell_unknown_keys(spec)                                 # a plan: it says so and draws
    app.tell_unknown_keys(spec)
    assert len(said) == 1 and "'durr'" in said[0] and "Did you mean 'dur'" in said[0]
    with pytest.raises(PlanError, match="Did you mean 'dur'"):  # a cue being typed: an error
        app.tell_unknown_keys(spec, strict=True)


def test_a_cue_typed_with_a_key_of_the_pack_is_drawn(monkeypatch):
    """The pack is loaded before the keys are looked at: its `title` reads one that resembles a key of ours."""
    from types import SimpleNamespace

    from social_video_editor import cli

    class Mine(TEMPLATES["title"]):
        pass

    Mine.__module__, Mine.keys = "somewhere.else", ("texto_grande", "kickers")
    monkeypatch.setitem(TEMPLATES, "title", TEMPLATES["title"])

    def load(name):
        TEMPLATES["title"] = Mine
        return {"theme": {}}

    drawn_ones = []
    monkeypatch.setattr(app, "preview", lambda svc, cfg, spec, out, name: drawn_ones.append(spec) or [])
    svc = SimpleNamespace(packs=SimpleNamespace(load=load), recipes=SimpleNamespace(load=lambda name: {}))
    args = SimpleNamespace(project=None, pack="mine", out="x", proof=False, cue='title text="Hi" kickers="a"', shot=None, video=False)
    cli.cmd_graphic(svc, args)
    assert drawn_ones and drawn_ones[0]["kickers"] == "a"


def test_what_a_plan_may_carry_is_not_reported():
    shot = {"template": "title", "text": "Hi", "type": "graphic", "transition": "cut", "role": "hook", "note": "x", "_auto": "support",
            "at_sentence": 2, "until_sentence": 3, "camera": "none", "camera_amount": 0.5, "dur": 2}
    assert misspelled(shot) == []
    for name in KEYS:
        assert misspelled({"template": name, **dict.fromkeys(KEYS[name].split(), "x")}) == []


def test_every_template_of_the_engine_has_its_keys():
    """What a template reads of its spec is known: else a plan that uses it is told that it does nothing."""
    import inspect
    import re
    import sys

    ours = {name: cls for name, cls in TEMPLATES.items() if cls.__module__.startswith("social_video_editor")}
    assert set(ours) - set(KEYS) <= {"subtitles"}, "templates without a row in keys.py"
    for name, cls in ours.items():
        reads = set()
        for kind in (*cls.__mro__, *(cls.flat.__mro__ if cls.flat else ())):
            if kind.__module__.startswith("social_video_editor.domain.graphics") and kind.__name__ not in ("Scene", "ABC"):
                reads |= set(re.findall(r"(?:spec|sp|self\.spec)(?:\.get\(|\[)\"(\w+)\"", inspect.getsource(kind)))
        assert sys.modules[cls.__module__] and [k for k, _ in misspelled({"template": name, **dict.fromkeys(reads, "x")})] == [], name


def test_the_keys_of_a_template_from_a_pack_are_its_own(monkeypatch):
    mine = type("Mine", (TEMPLATES["title"],), {"__module__": "somewhere.else"})
    monkeypatch.setitem(TEMPLATES, "title", mine)
    assert misspelled({"template": "title", "text": "Hi", "sparkle": 1}) == []
    assert misspelled({"template": "title", "txt": "Hi"}) == [("txt", "text")]


def test_the_duration_by_either_name():
    spec = legacy_es.graphic({"template": "codigo", "lineas": "ls", "duracion": "6"})
    assert make_scene(spec, stage()).dur == 6
    assert make_scene({**spec, "dur": 3}, stage()).dur == 3                       # dur goes first
    script = parse_script('Hello there.\n[codigo lineas="ls" duracion=5]\nAnd this is it.', legacy_es.cue, set(TEMPLATES))
    assert script.cues[0].seconds == 5


# ── reading code ─────────────────────────────────────────────────────────────
def test_lines_apart_with_semicolons_keep_their_indentation():
    assert code_lines("def f(x):;    return x;print(f(2))") == ["def f(x):", "    return x", "print(f(2))"]
    assert code_lines("def f(x):;     return x; print(f(2))") == ["def f(x):", "    return x", "print(f(2))"]
    assert code_lines(" ls -la; cd src ;") == ["ls -la", "cd src"]


def test_a_web_address_is_not_a_comment():
    def comments(*a):
        return [txt for txt, kind in tokens(*a) if kind == "comment"]

    assert comments("curl http://example.com/a#b", True) == []
    assert comments('open("x") // and why', False) == ["// and why"]
    assert comments("fetch(http://example.com) // why", False) == ["// why"]
    assert comments("half = 7 // 2  # rounds down", False, False) == ["# rounds down"]


# ── the look ─────────────────────────────────────────────────────────────────
def test_the_flat_look_is_one_theme_key_away():
    spec = {"template": "code", "lines": "ls"}
    assert type(make_scene(spec, stage())) is solid_screens.Code
    for word in ("flat", "Plano"):
        assert type(make_scene(spec, stage(theme={"decor": {"style": word}}))) is screens.Code
    with pytest.raises(PlanError, match="solid, flat"):
        make_scene(spec, stage(theme={"decor": {"style": "cubist"}}))


def test_a_place_is_drawn_once_and_a_pack_can_bring_its_own(monkeypatch):
    from social_video_editor.domain.graphics import ELEMENTS

    scene = make_scene({"template": "code", "lines": "ls"}, stage())
    assert scene.still_place
    a, b = RecordingCanvas(*VERTICAL), RecordingCanvas(*VERTICAL)
    scene.scenery(a, 0.0)
    scene.scenery(b, 2.0)
    assert a.calls and a.calls == b.calls
    seen = []
    monkeypatch.setitem(ELEMENTS, "studio", lambda cv, st, x, y, t=0.0, **kw: seen.append(kw["kind"]))
    scene.scenery(RecordingCanvas(*VERTICAL), 0.0)
    assert seen == ["desk"]


def test_words_on_a_color_are_read():
    for theme in (None, LIGHT, PRINTED, {"colors": {"accent": "#101010"}}, {"colors": {"accent": "#FFFFFF"}}):
        st = stage(theme=theme)
        for color in (*props.many(st), st.theme["colors"]["accent"]):
            assert props.contrast(props.on(st, color), color) > 3, (theme, color)
        p = props.tone(st)
        assert props.contrast(p.on_screen, p.screen) > 7
        assert props.contrast(p.text, p.wall_lit) > 4


# ── code ─────────────────────────────────────────────────────────────────────
CODE = {"template": "code", "title": "Install it", "lines": "brew install ffmpeg; pip install social-video-editor; sve doctor",
        "output": "ok; done", "highlight": 3}


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_first_line_is_already_there_and_the_rest_is_typed(size):
    scene = make_scene(CODE, stage(size))
    first = "".join(drawn(scene, 0.0).texts())
    assert "ffmpeg" in first and "pip" not in first
    assert "doctor" in "".join(drawn(scene, scene.typed).texts())
    assert scene.typed < scene.out_t[0] < scene.mark_t < scene.done_t < scene.settle <= scene.dur


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("dur", [1.5, 12])
def test_code_is_done_in_time_however_long_it_lasts(size, dur):
    for lines in ("ls", CODE["lines"], "; ".join(f"step number {i}" for i in range(9))):
        scene = make_scene({**CODE, "lines": lines, "highlight": 1, "dur": dur}, stage(size))
        assert scene.fits() and scene.done_t < 0.95 * dur, (lines, scene.done_t)
        assert scene.done_t >= 0.3 * dur                          # nor over at once


def marks_of(monkeypatch, **spec):
    marks = []
    monkeypatch.setattr(solid_screens, "coin", lambda cv, st, x, y, r, color, mark, p=1.0: marks.append(mark))
    scene = make_scene({**CODE, **spec}, stage())
    drawn(scene, scene.settle)
    return marks


@pytest.mark.parametrize("output, mark", [
    ("all good", "check"), ("12 passed, 0 failed", "check"), ("No errors found", "check"), ("Compiled without errors", "check"), ("sin errores", "check"),
    ("Error: disk not found", "cross"), ("hubo 3 errores", "cross"), ("no se encontró el archivo", "cross"), ("3 passed, 1 failed", "cross"),
    ("", None), ("Never run this", None), ("not ready yet", None), ("8", None)])
def test_a_verdict_only_when_the_output_leaves_no_doubt(monkeypatch, output, mark):
    assert marks_of(monkeypatch, output=output) == ([mark] if mark else [])


def test_the_verdict_can_be_said(monkeypatch):
    from social_video_editor.adapters.files.legacy_es import graphic

    assert marks_of(monkeypatch, output="Never run this", result="error") == ["cross"]
    assert marks_of(monkeypatch, output="all good", result="none") == [] == marks_of(monkeypatch, output="all good", result=False)
    assert marks_of(monkeypatch, output="Error", **{k: v for k, v in graphic({"plantilla": "codigo", "resultado": "bien"}).items() if k == "result"}) == ["check"]
    with pytest.raises(PlanError, match="result 'maybe' is not one of ok, error, none"):
        make_scene({**CODE, "result": "maybe"}, stage())


def test_who_watches_is_not_happy_about_an_error(monkeypatch):
    moods = []
    monkeypatch.setattr(props, "standee", lambda cv, st, name, x, foot, size, color=None, t=0.0, active=0.0, hop=0.0, **_: moods.append((active, hop)))
    for output in ("Error: no disk", "all good"):
        scene = make_scene({**CODE, "output": output}, stage())
        drawn(scene, scene.done_t + 0.2)
    assert moods[0] == (-1.0, 0.0) and moods[1][0] >= 0 and moods[1][1] > 0


# ── screen ───────────────────────────────────────────────────────────────────
def page(words, size=(300, 480)):
    """A white page (gray) with words as dark striped boxes: (x0, y0, x1, y1) in pixels."""
    np = pytest.importorskip("numpy")
    a = np.full(size, 250.0)
    for x0, y0, x1, y1 in words:
        a[y0:y1, x0:x1:2] = 20                                    # letters: strokes with gaps between them
    return a


WORDS = [(20, 40, 140, 60), (20, 100, 160, 120), (20, 160, 150, 180), (420, 100, 450, 120)]


@pytest.mark.parametrize("fx", [0.1, 0.3, 0.5, 0.93])
@pytest.mark.parametrize("fy", [0.1, 0.37, 0.55, 0.9])
@pytest.mark.parametrize("zoom", [1.5, 2.2, 4])
def test_what_comes_out_never_cuts_a_word(fx, fy, zoom):
    x, y, w, h = region.clean(page(WORDS), fx, fy, 1 / zoom, 1 / zoom)
    assert 0 <= x and 0 <= y and x + w <= 1.0001 and y + h <= 1.0001 and w > 0.05 and h > 0.05
    x0, y0, x1, y1 = x * 480, y * 300, (x + w) * 480, (y + h) * 300
    for a, b, c, d in WORDS:
        seen = min(x1, c) - max(x0, a), min(y1, d) - max(y0, b)
        if min(seen) > 1.5:                                       # it is in: whole
            assert x0 <= a + 1 and x1 >= c - 1 and y0 <= b + 1 and y1 >= d - 1, (a, b, c, d)


def text_page(size, pitch, tall, x0=0, x1=None, cards=False):
    """A page (gray) full of made-up text, and its words: lines of `tall` pixels every `pitch`, words of several
    widths. cards: two lines and a switch in each."""
    np = pytest.importorskip("numpy")
    h, w = size
    x1 = x1 or w
    a, words, seed = np.full(size, 250.0), [], 7

    def line(x, y, end, t):
        nonlocal seed
        while True:
            seed = (seed * 137 + 41) % 1009
            n = 2 + seed % 8
            if x + n * t * 0.6 > end:
                return
            words.append((x, y, int(x + n * t * 0.6), y + t))
            for k in range(n):                                    # letters: a stem and a bar
                at = int(x + k * t * 0.6)
                a[y:y + t, at:at + max(t // 5, 1)] = 30
                a[y + t // 2, at:at + int(t * 0.45)] = 30
            x = int(x + n * t * 0.6 + 0.4 * t)

    if not cards:
        for y in range(4, h - tall, pitch):
            line(x0, y, x1, tall)
        return a, words
    for y in range(8, h - pitch, pitch):
        a[y, x0:x1] = a[y + pitch - 8, x0:x1] = a[y:y + pitch - 8, x0] = a[y:y + pitch - 8, x1 - 1] = 215
        line(x0 + 20, y + pitch // 5, x0 + 180, tall)
        line(x0 + 20, y + pitch // 5 + int(1.7 * tall), x0 + 200, max(int(0.7 * tall), 5))
        a[y + pitch // 4:y + pitch // 4 + tall, x1 - 60:x1 - 24] = 90
        words.append((x1 - 60, y + pitch // 4, x1 - 24, y + pitch // 4 + tall))
    return a, words


@pytest.mark.parametrize("gray, words", [text_page((720, 1280), 13, 7), text_page((720, 1280), 26, 14, 150, 1130), text_page((900, 520), 90, 14, 30, 490, True),
                                         text_page((720, 1280), 70, 12, 60, 1220, True)], ids=["dense", "running", "cards", "wide cards"])
def test_running_text_and_cards_come_out_whole(gray, words):
    h, w = gray.shape
    for fx in (0.05, 0.3, 0.5, 0.8, 0.95):
        for fy in (0.05, 0.4, 0.7, 0.95):
            for zoom in (2.2, 4):
                x, y, bw, bh = region.clean(gray, fx, fy, 1 / zoom, 0.45 / zoom, (860, 420), 34)
                assert 0 <= x and 0 <= y and x + bw <= 1.0001 and y + bh <= 1.0001
                x0, y0, x1, y1 = x * w, y * h, (x + bw) * w, (y + bh) * h
                seen = [q for q in words if min(x1, q[2]) - max(x0, q[0]) > 1.5 and min(y1, q[3]) - max(y0, q[1]) > 1.5]
                assert seen and all(x0 <= a + 1 and x1 >= c - 1 and y0 <= b + 1 and y1 >= d - 1 for a, b, c, d in seen), (fx, fy, zoom)


def test_a_row_comes_out_with_its_switch_and_the_marker_presses_it():
    from dataclasses import replace

    gray, _ = text_page((900, 520), 90, 14, 30, 490, True)
    box = region.clean(gray, 0.3, 0.37, 0.45, 0.2, (860, 420), 34)
    assert box[0] * 520 <= 30 and (box[0] + box[2]) * 520 >= 490                  # the whole card, side to side
    x, y = region.control(gray, box, 0.37)
    assert 490 - 60 <= x * 520 <= 490 - 24 and abs(y - 0.37) < 0.05
    small = region.clean(gray, 0.3, 0.37, 0.45, 0.2, (300, 200), 34)              # it would not be read: its words alone
    assert (small[0] + small[2]) * 520 < 490 - 60 and region.control(gray, small, 0.37) is None
    st = stage(image=(1040, 1800))
    scene = make_scene({**SCREEN, "focus_x": 0.3, "focus_y": 0.37}, replace(st, gray=lambda f: gray))
    at = scene._on_plate(scene.control)
    px, py, pw, ph = scene.plate
    assert px < at[0] < px + pw and py < at[1] < py + ph
    seen = []
    old = kit.ELEMENTS["marker"]
    try:
        kit.ELEMENTS["marker"] = lambda cv, st, x, y, t=0.0, **_: seen.append((x, y))
        drawn(scene, scene.tap_t)
    finally:
        kit.ELEMENTS["marker"] = old
    assert abs(seen[-1][0] - at[0]) < 12 and abs(seen[-1][1] - at[1]) < 12


def test_a_point_with_nothing_to_see_shows_the_nearest_thing():
    x, y, w, h = region.clean(page(WORDS), 0.6, 0.37, 0.3, 0.2)
    assert any(x * 480 <= a and (x + w) * 480 >= c and y * 300 <= b and (y + h) * 300 >= d for a, b, c, d in WORDS)
    assert region.clean(None, 0.5, 0.5, 0.4, 0.4) == pytest.approx((0.3, 0.3, 0.4, 0.4))


SCREEN = {"template": "screen", "title": "Turn this off", "image": "shot.png", "focus_x": 0.3, "focus_y": 0.4, "label": "Refresh", "source": "Sample"}


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("image", [(1920, 1080), (1000, 1000), (900, 1950)])
@pytest.mark.parametrize("extra", [{}, {"title": ""}, {"frame": "none"}, {"frame": "phone"}, {"zoom": 1}, {"zoom": 8}, {"focus_y": 1, "focus_x": 0}])
def test_the_part_comes_out_large_inside_the_safe_zone_and_beside_the_title(size, image, extra):
    scene = make_scene({**SCREEN, **extra}, stage(size, image=image))
    x, y, w, h = scene.plate
    x0, y0, x1, y1 = scene.st.safe
    assert x0 <= x and x + w <= x1 and y0 <= y and y + h <= y1 + 1
    was = scene._ring_rect(0.0)
    assert w / h == pytest.approx(was[2] / was[3], rel=0.12)       # not deformed
    if extra != {"zoom": 1}:
        assert w > 1.2 * was[2]
    cv = drawn(scene, scene.settle)
    if scene.head.rows:                                           # the title stays clear of it
        assert y >= scene.head.bottom or x >= scene.head.x + max(scene.st.measure(r, "display", scene.head.size) for r in scene.head.rows)
    if scene.loupe == "below":
        fx, fy, fw, fh = scene.frame_box
        assert y >= fy + fh                                       # nor does it hide the screen it came from
    assert "Refresh" in cv.texts()


def test_a_screen_goes_step_by_step_at_any_length():
    for dur in (1.5, 4.5, 12):
        s = make_scene({**SCREEN, "dur": dur}, stage())
        assert 0 < s.ring_t < s.zoom_t < s.out_t < s.label_t < s.settle < dur


# ── list ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("n", [1, 3, 6])
@pytest.mark.parametrize("title", ["", "To look after the battery"])
@pytest.mark.parametrize("dur", [1.5, 4.5, 12])
def test_the_points_of_a_list_have_a_place_each_and_arrive_in_time(size, n, title, dur):
    scene = make_scene({"template": "list", "items": ["Turn on power saving", "Do not let it reach zero", "The camera"][:n] * (n // 3 or 1), "title": title, "dur": dur},
                       stage(size))
    assert scene.fits() and scene.hero > 0
    x0, y0, x1, y1 = scene.st.safe
    low = scene.head.bottom if size == VERTICAL else y0
    for x, y, w, h in scene.plates:
        assert x >= x0 and x + w <= x1 and y >= low and y + h <= y1 + 1
        assert size == LANDSCAPE or y + h <= scene.foot[1] - 0.8 * scene.hero                  # over whoever throws them
        low = y + h
    assert scene._lands(n - 1) < 0.9 * dur
    said = " ".join(drawn(scene, 0.98 * dur).texts())
    assert all(it.split()[0] in said for it in scene.items)


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_a_point_on_its_way_never_passes_over_the_words_of_another(size):
    from social_video_editor.domain.graphics.probe import ProbeCanvas

    scene = make_scene({"template": "list", "items": "One is here; Two goes under; Three is last; Four ends", "title": "Battery"}, stage(size))
    for i, start in enumerate(scene.starts[1:], 1):
        for f in range(16):
            t = max(start + scene.fly * f / 15, 0)
            cv = ProbeCanvas(*size, scene.st.measure)
            scene._point(cv, t, i, False)
            left, top, right, bottom = (fn(b[k] for name, b in cv.shapes) for k, fn in enumerate((min, min, max, max)))
            for j in range(i):
                x, y, w, h = scene.plates[j]
                assert not (left < x + w * 0.7 and right > x + 2 * scene.badge_r and top < y + h * 0.7 and bottom > y + h * 0.3), (i, j, t)


def test_who_hands_out_the_points():
    def who(**spec):
        return make_scene({"template": "list", "items": "Close it; Open it", **spec}, stage()).icon

    assert who() == "clipboard" and who(title="Your battery") == "battery" and who(items="Close it; Your phone") == "phone"
    assert who(icon="wifi") == "router" and who(icon="-") == ""
    with pytest.raises(PlanError, match="no illustration called 'unicorn'"):
        who(icon="unicorn")


def test_what_is_not_to_be_done_has_no_checks_and_no_illustration_can_be_asked():
    def icon(**spec):
        return make_scene({"template": "list", "items": "Run it twice; Close it", **spec}, stage()).icon

    assert icon(marks="-") == "warning" and icon(marks="+,-") == "clipboard"
    assert icon(icon="none") == icon(icon="ninguno") == icon(icon="-") == ""
    assert make_scene({"template": "title", "text": "Hello there", "icon": "none"}, stage()).icon == ""


LONG = "Data sheet of the Sample Drive Pro published by its maker on its own page in March of the year two thousand and twenty-six"


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("spec", [
    {"template": "title", "text": "Hello there", "kicker": LONG}, {"template": "title", "text": "Hello there", "kicker": LONG, "icon": "phone"},
    {"template": "screen", "image": "a.png", "source": LONG}, {"template": "screen", "image": "a.png", "source": LONG, "label": "Here", "title": "Look"},
    {"template": "product_card", "name": "Drive", "specs": "Size:2 TB; Read:9 GB/s", "source": LONG}])
def test_where_it_is_from_is_never_cut(size, spec):
    scene = make_scene(spec, stage(size))
    said = " ".join(drawn(scene, scene.dur - 0.05).texts())
    assert "…" not in said and all(w in said for w in LONG.split())
    assert make_scene({**spec, **{k: "Short one" for k in ("source", "kicker") if k in spec}}, stage(size)).fits()


# ── product card ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("image", ["", "p.png"])
@pytest.mark.parametrize("facts", [0, 1, 3, 4])
def test_a_product_and_its_facts_have_their_places(size, image, facts):
    spec = {"template": "product_card", "name": "Sample Drive Pro", "image": image, "specs": [[f"Fact {i}", f"{i}4,900 MB/s"] for i in range(facts)], "source": "Data sheet"}
    for shape in ((1600, 500), (600, 1500)):
        scene = make_scene(spec, stage(size, image=shape))
        assert scene.fits() and scene.settle < scene.dur
        x0, y0, x1, y1 = scene.st.safe
        w, h = scene.shown
        assert scene.center[1] - h / 2 >= scene.head.bottom and w / h == pytest.approx(shape[0] / shape[1] if image else 1.0)
        for i, (x, y, pw, ph) in enumerate(scene.plates):
            assert x >= x0 and x + pw <= x1 and y >= y0 and y + ph <= y1
            assert all(x >= a + c or x + pw <= a or y >= b + d or y + ph <= b for a, b, c, d in scene.plates[:i])      # none on another
            assert size == LANDSCAPE or y >= scene.stand_y                          # nor on the product
        assert " ".join(drawn(scene, scene.dur - 0.05).texts()).count("4,900 MB/s") == facts


def test_the_product_turns_and_a_fact_lights_its_spot():
    scene = make_scene({"template": "product_card", "name": "Drive", "image": "p.png", "specs": "Read:9 MB/s; Size:2 TB"}, stage())
    angles = [scene._yaw(t / 10) for t in range(40)]
    assert angles[0] < angles[8] - 0.5 and max(angles[10:]) - min(angles[10:]) > 0.3         # it comes in turning and goes on
    before, after = drawn(scene, scene.starts[1] - 0.02), drawn(scene, scene.starts[1] + 0.3)
    assert "9 MB/s" in before.texts() and "2 TB" not in before.texts() and "2 TB" in after.texts()
    assert make_scene({"template": "product_card", "name": "My phone"}, stage()).icon == "phone"
    assert make_scene({"template": "product_card", "name": "Zorblax", "icon": "disk"}, stage()).icon == "disk"


# ── headline ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("text, words", [
    ("It works", ""), ("Memory prices rise for the third quarter in a row", "third quarter in a row"), ("Electroencefalografista premiado", "premiado"),
    ("The phone company that sold more devices than anybody else in the last ten years says it will stop making them before the end of the summer", "stop making them")])
@pytest.mark.parametrize("dur", [1.5, 4, 12])
def test_a_headline_is_printed_large_and_marked_in_time(size, text, words, dur):
    scene = make_scene({"template": "headline", "text": text, "highlight": words, "outlet": "The Paper", "date": "2026", "dur": dur}, stage(size))
    assert scene.fits() and scene.size > 40
    x0, _, x1, y1 = scene.st.safe
    widest = max(scene.st.measure(r, "display", scene.size) for r in scene.rows)
    assert scene.text_x >= x0 - 1 and scene.text_x + widest <= x1 + 1 and scene.under <= y1
    px, py, pw, ph = scene._picture()
    assert ph <= 130 or px >= scene.text_x + widest or py >= scene.text_y + len(scene.rows) * scene.lh          # clear of the words
    assert scene.mark_start + scene.mark_dur < 0.75 * dur
    if words:
        assert all(s[3] == 0 for s in scene._strokes(0.0)) and all(s[3] == 1 for s in scene._strokes(scene.mark_start + scene.mark_dur))
        half = [s[3] for s in scene._strokes(scene.mark_start + scene.mark_dur / 2)]
        assert half == sorted(half, reverse=True)                                       # one row after another


def test_what_the_marker_covers_is_still_read():
    """A dark accent on light paper: the words under it change to the ink that is read on it."""
    theme = {"colors": {"accent": "#101040"}}
    scene = make_scene({"template": "headline", "text": "It was true", "highlight": "true"}, stage(theme=theme))
    colors = {c[6] for c in drawn(scene, scene.settle).calls if c[0] == "text" and "true" in str(c[1])}
    assert len(colors) == 2 and max(props.contrast(c, "#101040") for c in colors) > 7


# ── title ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("icon", ["", "phone", "disk"])
@pytest.mark.parametrize("text", ["It works", "How does a message travel?", "Electroencefalografista", "Is your phone|listening?",
                                  "The phone that listens to you even when you believe that it is asleep on the table"])
def test_a_title_and_what_falls_on_it_have_room(size, icon, text):
    for dur in (1.5, 3, 12):
        scene = make_scene({"template": "title", "text": text, "icon": icon, "kicker": "Chapter 1", "dur": dur}, stage(size))
        x0, y0, x1, y1 = scene.st.safe
        assert scene.fits() and scene.size > 40 and scene.settle < dur
        assert scene.cx - scene.widest / 2 >= x0 - 1 and scene.cx + scene.widest / 2 <= x1 + 1 and scene.floor <= y1
        assert scene.stand[1] - (scene.actor or scene.ball) >= y0 + 60                    # under its kicker
        assert max(scene.hits) < 0.5 * dur and min(scene.hits) >= scene.lands             # the knock runs from word to word
        assert " ".join(w for w, *_ in scene.words) == text.replace("|", " ")
        if scene.side:
            assert scene.stand[0] + scene.actor / 2 <= scene.cx - scene.widest / 2
        assert {w for w, *_ in scene.words} <= set(" ".join(drawn(scene, 0.0).texts()).split())  # read from the first frame


def test_a_pack_marker_is_what_jumps_on_a_title_without_an_illustration(monkeypatch):
    seen = []
    monkeypatch.setitem(kit.ELEMENTS, "marker", lambda cv, st, x, y, t=0.0, **o: seen.append(o["scale"]))
    drawn(make_scene({"template": "title", "text": "It works"}, stage()), 1.0)
    assert len(seen) == 1 and seen[0] > 2
    seen.clear()
    drawn(make_scene({"template": "title", "text": "It works", "icon": "phone"}, stage()), 1.5)
    assert len(seen) == 1 and seen[0] < 2                              # it leads the line under the words


# ── over the picture ─────────────────────────────────────────────────────────
def crosses(a, b) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def face(size):
    W, H = size
    x0, y0, x1, y1 = solid_overlays.FACE[H >= W]
    return x0 * W, y0 * H, x1 * W, y1 * H


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("link", [False, True])
@pytest.mark.parametrize("items", ["Phone", "Phone; Router; Internet; 240 ms", "A long label here; Memory; Extraordinarily long; Cloud", "1; Two; Phone; Router; Internet; 240 ms"])
def test_notes_keep_clear_of_the_face_and_of_each_other(size, link, items):
    if link and items.count(";") > 3:
        return
    scene = make_scene({"template": "callouts", "items": items, "link": link}, stage(size))
    boxes = [scene.box(i) for i in range(len(scene.items))]
    x0, y0, x1, y1 = scene.st.safe
    for i, box in enumerate(boxes):
        assert box[0] >= x0 - 1 and box[1] >= y0 and box[2] <= x1 + 1 and box[3] <= y1
        assert not crosses(box, face(size)) and not any(crosses(box, other) for other in boxes[:i])


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_plates_of_words_keep_clear_of_the_face_and_say_every_word(size):
    items = ["One longer sentence that takes two or three lines", "Another one that is also long enough to wrap", "Short", "And the fourth of them is long as well"]
    scene = make_scene({"template": "bullets", "items": "; ".join(items), "dur": 6}, stage(size))
    for x, y, w, h in ((scene.x, y, w, h) for y, w, h in zip(scene.ys, scene.widths, scene.heights)):
        assert not crosses((x, y, x + w, y + h), face(size)) and y + h <= scene.st.safe[3] + 1
    assert " ".join(drawn(scene, 5).texts()) == " ".join(items)
    text = "The official channel of the maker of the devices that appear in this video"
    third = make_scene({"template": "lower_third", "text": text, "kicker": "Video"}, stage(size))
    assert len(third.rows) <= 2 and " ".join(third.rows) == text
    assert not crosses((third.x, third.y, third.x + third.w, third.y + third.h), face(size))


@pytest.mark.parametrize("spec", [{"template": "callouts", "items": "Phone; 240 ms; Word", "times": "0, 0.3, 0.6"},
                                  {"template": "bullets", "items": "First; Second", "times": "0, 0.5"}, {"template": "lower_third", "text": "Official channel"}])
def test_what_goes_over_the_picture_is_empty_before_and_after(spec):
    for theme in (None, {"decor": {"style": "flat"}}):
        scene = make_scene({**spec, "dur": 3}, stage(theme=theme))
        assert scene.overlay and not scene.layered() and scene.exit_at == pytest.approx(2.8)
        assert drawn(scene, 0.0).texts() == [] == drawn(scene, 3.0).texts()
        assert drawn(scene, 1.5).texts()


def test_over_the_picture_nothing_is_painted_far_from_the_notes():
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    r = SkiaGraphicRenderer()
    scene = make_scene({"template": "callouts", "items": "Phone; 240 ms", "dur": 2}, r.stage(540, 960, build_theme()))
    alpha = list(r.overlay_frames(scene, 10, 15))[-1][:, :, 3]
    boxes, far = [scene.box(i) for i in range(2)], 40
    for y in range(0, 960, 6):
        for x in range(0, 540, 6):
            if not any(b[0] - far < x < b[2] + far and b[1] - far < y < b[3] + far for b in boxes):
                assert alpha[y, x] == 0
    assert alpha.max() == 255


# ── how it reads and how it is staged ────────────────────────────────────────
FOUR = "Capacity:2 TB; Read:14,900 MB/s; Warranty:5 years; Cores:Eight cores at 4.2 GHz"


def across(way, other) -> bool:
    """Whether a line of square turns crosses another."""
    for (a, b), (c, d) in ((s, o) for s in zip(way, way[1:]) for o in zip(other, other[1:])):
        if (a[0] == b[0]) == (c[0] == d[0]):
            continue
        (a, b), (c, d) = ((a, b), (c, d)) if a[0] == b[0] else ((c, d), (a, b))                 # the first one goes down
        if min(c[0], d[0]) < a[0] < max(c[0], d[0]) and min(a[1], b[1]) < c[1] < max(a[1], b[1]):
            return True
    return False


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("image", ["", "p.png"])
@pytest.mark.parametrize("n", [2, 3, 4])
def test_the_lines_of_the_facts_never_cross_nor_go_over_a_plate(size, image, n):
    for shape in ((1600, 500), (900, 900), (600, 1500)):
        scene = make_scene({"template": "product_card", "name": "Drive", "image": image, "specs": "; ".join(FOUR.split("; ")[:n])}, stage(size, image=shape))
        for t in (scene.starts[-1], scene.dur * 0.8, scene.dur):
            ways = [scene._way(i, t) for i in range(n)]
            assert not any(across(ways[i], ways[j]) for i in range(n) for j in range(i))
            for i, way in enumerate(ways):
                for (ax, ay), (bx, by) in zip(way, way[1:]):
                    for x, y, w, h in scene.plates[:i] + scene.plates[i + 1:]:
                        assert max(ax, bx) <= x or min(ax, bx) >= x + w or max(ay, by) <= y or min(ay, by) >= y + h


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_a_long_value_is_said_whole(size):
    value = "Eight cores at 4.2 GHz and sixteen threads"
    scene = make_scene({"template": "product_card", "name": "Drive", "specs": [["A", "1"], ["B", "2"], ["C", "3"], ["Cores", value]]}, stage(size))
    texts = drawn(scene, scene.dur - 0.05).texts()
    assert all(w in " ".join(texts) for w in value.split()) and not any("…" in s for s in texts)


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_marked_line_is_painted_from_side_to_side(size):
    scene = make_scene({"template": "code", "lines": "one; two; three", "highlight": 2}, stage(size))
    assert 0.1 < scene.wipe <= 0.2

    def widths(t):
        return [c[1].bounds()[2] - c[1].bounds()[0] for c in drawn(scene, t).calls if c[0] == "clip" and c[1].bounds()[0] == scene.win[0]]

    seen = [min(widths(scene.mark_t + k * scene.wipe)) for k in (0.25, 0.5, 0.75)]
    assert seen == sorted(seen) and seen[0] < 0.3 * scene.win[2] and seen[2] > 0.7 * scene.win[2]
    assert scene.done_t < 0.95 * scene.dur


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_words_over_the_picture_are_large_and_clear_of_their_line(size):
    scene = make_scene({"template": "callouts", "items": "Faster charging; Your privacy; It keeps going for longer; 240 ms", "icons": "-,-,-,-"}, stage(size))
    cv = drawn(scene, scene.dur * 0.7)
    words = [c for c in cv.calls if c[0] in ("text", "text_path")]
    assert all(c[5] >= scene.st.px(34) for c in words) and {"Faster", "charging"} <= set(cv.texts())
    for i, rows in enumerate(scene.said_rows[:3]):                                           # the line goes under the tails of the letters
        low = max(c[3] for c in words if c[1] in rows)
        size_ = next(c[5] for c in words if c[1] == rows[-1])
        lines = [c for c in cv.calls if c[0] == "stroke" and c[1].bounds()[1] > low and c[1].bounds()[1] < low + size_]
        assert lines and all(c[1].bounds()[1] >= low + 0.24 * size_ for c in lines), i


@pytest.mark.parametrize("n", [3, 6])
def test_who_hands_out_the_points_is_never_tiny(n):
    scene = make_scene({"template": "list", "title": "Before you sell your old phone", "items": "; ".join(["Copy your photos"] * n)}, stage())
    assert scene.hero >= 0.16 * scene.st.H
    said = make_scene({"template": "list", "items": "; ".join(["Copy your photos"] * n), "caption": "Three things"}, stage())
    assert scene.foot[1] > scene.st.safe[3] > said.foot[1]                  # with nothing said under it, the floor is free


def test_points_alone_are_wide_and_in_the_middle():
    spec = {"template": "list", "title": "To look after it", "items": "Close it; Open it"}
    alone, led = make_scene({**spec, "icon": "none"}, stage(LANDSCAPE)), make_scene({**spec, "icon": "phone"}, stage(LANDSCAPE))
    x, _, w, _ = alone.plates[0]
    assert x + w / 2 == pytest.approx(alone.st.center[0], abs=10) and w > 1.2 * led.plates[0][2]


@pytest.mark.parametrize("theme", [None, LIGHT, PRINTED])
def test_a_newspaper_is_light_paper_with_dark_ink(theme):
    scene = make_scene({"template": "headline", "text": "Memory prices rise again this year"}, stage(theme=theme))
    assert props.lightness(scene.paper) > 0.8 and props.contrast(scene.paper, scene.words_ink) > 10
    assert scene.words_ink in {c[6] for c in drawn(scene, 0.0).calls if c[0] == "text" and "Memory" in c[1]}


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_name_of_a_newspaper(size):
    def paper(language="en", **spec):
        st = stage(size)
        st.language = language
        return make_scene({"template": "headline", "text": "Memory prices rise again this year", **spec}, st)

    assert paper().name_rows == ["News"] and paper("es").name_rows == ["Noticias"]
    long = paper(outlet="The International Journal of Consumer Hardware and Memory Prices")
    assert len(long.name_rows) == 2 and " ".join(long.name_rows) == long.outlet and long.name_size > paper(outlet=long.outlet + " x" * 40).name_size
    few, many = paper(text="It works"), paper()
    assert few.size > 1.2 * many.size and few._picture()[2] > 1.2 * many._picture()[2]


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_nothing_that_has_to_be_read_is_tiny(size):
    def sizes(scene, t):
        return {c[1]: c[5] / scene.st.px(1) + 1e-6 for c in drawn(scene, t).calls if c[0] in ("text", "text_path")}

    third = make_scene({"template": "lower_third", "kicker": "Video", "text": "The official channel of the maker of the devices"}, stage(size))
    seen = sizes(third, 1.5)
    assert seen["Video"] >= 30 and all(v >= 34 for k, v in seen.items() if k != "Video")
    code = make_scene({"template": "code", "lines": "one", "file": "setup.sh"}, stage(size))
    assert sizes(code, 1.0)["setup.sh"] >= 30
    for spec in ({"template": "screen", "image": "a.png"}, {"template": "product_card", "name": "Drive", "specs": "Size:2 TB"}):
        scene = make_scene({**spec, "source": "Data sheet"}, stage(size))
        assert sizes(scene, scene.dur - 0.05)["Data sheet"] >= 30


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_marker_of_the_plates_stays_beside_them(size, monkeypatch):
    seen = []
    monkeypatch.setitem(kit.ELEMENTS, "marker", lambda cv, st, x, y, t=0.0, **o: (seen.append((x, y)), cv.fill(kit.circle(x, y, 20 * o["scale"]), "#FFFFFF")))
    scene = make_scene({"template": "bullets", "items": "It leaves your phone; It crosses the whole ocean; Back", "dur": 5}, stage(size))
    seen.clear()
    for k in range(100):
        t, before = k / 20, len(seen)
        drawn(scene, t)
        for x, y in seen[before:]:
            assert all(x - 20 > scene.x + w or not b - 20 < y < b + h + 20 or t < start for b, h, w, start in zip(scene.ys, scene.heights, scene.widths, scene.times))
    assert seen


def test_each_template_has_its_place_and_its_colors():
    kinds = {name: TEMPLATES[name].kind for name in ("list", "product_card", "title", "code")}
    assert kinds == {"list": "stage", "product_card": "curtain", "title": "rays", "code": "desk"}

    def lamps(kind):
        cv = RecordingCanvas(1080, 1920)
        props.studio(cv, stage(), 540, 1100, 0.0, kind=kind)
        return sum(1 for c in cv.calls if c[0] == "fill" and c[1].bounds()[3] < 300 and c[1].bounds()[2] - c[1].bounds()[0] < 60)

    assert lamps("stage") > 4 and not lamps("curtain") and not lamps("rays")
    card = make_scene({"template": "product_card", "name": "Drive", "specs": FOUR}, stage())
    points = make_scene({"template": "list", "items": "One; Two; Three", "marks": "1"}, stage())
    assert len(set(card.tints)) >= 3 and card.tints[0] == card.color and len(set(make_scene({"template": "list", "items": "One; Two; Three"}, stage()).tints)) >= 3
    assert points.color == points.tints[0]


def test_a_title_takes_its_illustration_from_its_words():
    def icon(text, **spec):
        return make_scene({"template": "title", "text": text, **spec}, stage()).icon

    assert icon("Your phone never sleeps") == "phone" and icon("It never sleeps") == "" == icon("Your phone never sleeps", icon="none")
    assert icon("Your phone never sleeps", icon="disk") == "disk"


def test_who_watches_the_code_is_whole_in_the_frame(monkeypatch):
    at = []
    monkeypatch.setattr(solid_screens.props, "standee", lambda cv, st, name, x, y, h, *a, **k: at.append((x, h)))
    drawn(make_scene({"template": "code", "lines": "one"}, stage()), 1.0)
    assert at and all(x + 0.75 * h <= 1080 for x, h in at)


def test_the_side_of_the_letters_is_soft_on_a_light_wall():
    def side(theme):
        cv, st = RecordingCanvas(1080, 1920), stage(theme=theme)
        props.letters(cv, st, "Hi", 100, 300, "display", 90, props.tone(st).text, 9)
        return props.contrast(next(c[2] for c in cv.calls if c[0] == "fill"), props.tone(st).wall_lit)

    assert side(LIGHT) < 5 < props.contrast(props.tone(stage(theme=LIGHT)).text, props.tone(stage(theme=LIGHT)).wall_lit)
