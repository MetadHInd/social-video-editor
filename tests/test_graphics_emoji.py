"""Emoji, and the signs its font lacks, in the text of a graphic: what is seen, how wide it is and what never comes out."""
from __future__ import annotations

import numpy as np
import pytest

from social_video_editor.adapters.skia import emoji as emojis
from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
from social_video_editor.domain import text_units as tu
from social_video_editor.domain.graphics import make_scene
from social_video_editor.domain.graphics.canvas import RecordingCanvas
from social_video_editor.domain.graphics.theme import build_theme

skia = pytest.importorskip("skia")
WHITE = "#FFFFFF"
FAMILY, WAVE, FLAG = "\U0001F469\u200d\U0001F469\u200d\U0001F467", "\U0001F44B\U0001F3FD", "\U0001F1F2\U0001F1FD"
PLAIN = ["Hello", "¿Qué tal, año?", "a = 1  # niño", "“quotes” — dash…", ""]


@pytest.fixture
def renderer():
    return SkiaGraphicRenderer()


@pytest.fixture
def cv(renderer):
    return renderer._canvas(renderer.stage(600, 200, build_theme()))


@pytest.fixture
def in_color(cv):
    if cv.fonts.emoji.face is None:
        pytest.skip("no color emoji font that skia draws here")
    return cv


@pytest.fixture
def without_emoji(monkeypatch):
    monkeypatch.setattr(emojis.system_fonts, "emoji_font", lambda: None)


def drawn(cv, draw) -> np.ndarray:
    cv.begin()
    draw(cv)
    return cv.rgba().astype(int)


def written(cv, text, x=20, size=60, color=WHITE, alpha=1.0, role="label") -> np.ndarray:
    return drawn(cv, lambda c: c.text(text, x, 120, role, size, color, alpha))


def colored(px) -> int:
    """Pixels that are clearly of some color."""
    return int(((px[..., :3].max(axis=2) - px[..., :3].min(axis=2) > 60) & (px[..., 3] > 128)).sum())


@pytest.mark.parametrize("role", ["label", "display", "mono"])
def test_a_text_its_font_has_is_drawn_and_measured_as_ever(cv, role):
    for text in PLAIN:
        font, paint = cv.fonts.font(role, 41.3), skia.Paint(AntiAlias=True, Color=skia.ColorWHITE)
        if 0 in font.textToGlyphs(text):
            continue
        assert cv.fonts.runs(text, role) is None and cv.measure(text, role, 41.3) == font.measureText(text)
        assert np.array_equal(written(cv, text, size=41.3, role=role), drawn(cv, lambda c: c.cv.drawString(text, 20, 120, font, paint)))
        assert cv.text_path(text, 0, 0, role, 41.3).pictures is None


def test_an_emoji_is_seen_in_color_whatever_the_ink(in_color):
    assert colored(written(in_color, "Hi")) == 0
    assert colored(written(in_color, "Hi 😀")) > 800


@pytest.mark.parametrize("role", ["label", "mono"])
@pytest.mark.parametrize("first", ["A😀", f"{WAVE} ", f"x{FAMILY}", f"{FLAG}{FLAG}", "❤\ufe0f", "1\ufe0f\u20e3-"])
def test_what_follows_an_emoji_starts_where_it_was_measured_to_end(in_color, role, first):
    cv, wide = in_color, in_color.measure(first, role, 48)
    both = written(cv, first + "B", size=48, role=role)
    apart = drawn(cv, lambda c: (c.text(first, 20, 120, role, 48, WHITE), c.text("B", 20 + wide, 120, role, 48, WHITE)))
    assert np.abs(both - apart).max() <= 2
    assert cv.measure(first + "B", role, 48) == pytest.approx(wide + cv.measure("B", role, 48), abs=0.01)
    assert np.flatnonzero(written(cv, first, size=48, role=role)[..., 3].any(axis=0)).max() <= 20 + wide + 2


def test_an_emoji_of_several_characters_is_one_drawing(in_color):
    one = in_color.measure("😀", "label", 60)
    assert in_color.measure(WAVE, "label", 60) == pytest.approx(one)
    assert in_color.measure(FAMILY, "label", 60) == pytest.approx(one)
    if in_color.fonts.emoji._shaped(WAVE, 100) is not None:        # (where skia cannot join them, the hand has no tone)
        assert not np.array_equal(written(in_color, WAVE), written(in_color, WAVE[0]))
    assert in_color.measure(FLAG, "label", 60) in (pytest.approx(one), pytest.approx(in_color.measure("MX", "label", 60)))


def test_an_emoji_takes_whole_columns_of_the_code(in_color):
    column = in_color.measure("M", "mono", 40)
    assert in_color.measure("a😀b", "mono", 40) == pytest.approx(4 * column, abs=0.05)


def test_an_emoji_fades_and_leaves_with_the_words(in_color):
    full, half = written(in_color, "😀"), written(in_color, "😀", alpha=0.5)
    solid = full[..., 3] > 250
    assert solid.sum() > 500 and np.abs(half[solid][:, 3] - 128).max() <= 3
    in_color.wordless = True
    try:
        gone = drawn(in_color, lambda c: (c.text("😀", 20, 120, "label", 60, WHITE), c.fill(c.text_path("😀", 100, 120, "label", 60), WHITE)))
    finally:
        in_color.wordless = False
    assert not gone.any()


def test_an_emoji_in_the_outline_of_a_text(in_color):
    """Filled in its place it is in color; moved away or stroked, it is a silhouette of the ink."""
    path = in_color.text_path("😀", 60, 120, "display", 80)
    face = drawn(in_color, lambda c: c.fill(path, WHITE))
    assert colored(face) > 1500 and np.abs(face - written(in_color, "😀", x=60, size=80, role="display")).max() <= 1
    side = drawn(in_color, lambda c: c.fill(path.moved(30, 30), "#2050FF"))
    seen = side[side[..., 3] > 250][:, :3]
    assert len(seen) > 1500 and np.abs(seen - [0x20, 0x50, 0xFF]).max() <= 2
    edge = drawn(in_color, lambda c: c.stroke(path, "#2050FF", 16))
    grown = [np.flatnonzero(px[..., 3].any(axis=0)) for px in (face, edge)]
    assert 5 <= grown[0][0] - grown[1][0] <= 10 and 5 <= grown[1][-1] - grown[0][-1] <= 10
    after = drawn(in_color, lambda c: (c.fill(path, WHITE), c.stroke(path, "#2050FF", 16)))
    middle = np.s_[90:110, 90:110]                         # an outline that is drawn last does not cover it
    assert np.array_equal(after[middle], face[middle])


@pytest.mark.usefixtures("without_emoji")
def test_with_no_emoji_font_there_is_no_box_and_no_hole(cv):
    if cv.fonts.face("label").unicharToGlyph(0x1F44B):
        pytest.skip("the font of the theme has this emoji")
    for text, left in ((f"Hi {WAVE} you", "Hi you"), (f"Hi {FAMILY}", "Hi"), (f"{WAVE} Hi", "Hi"), (f"Hi{WAVE}!", "Hi!"), (f"A {FLAG}", "A MX"), ("1\ufe0f\u20e3 a", "1 a"), (WAVE, "")):
        assert cv.measure(text, "label", 60) == pytest.approx(cv.measure(left, "label", 60), abs=0.01)
        assert np.abs(written(cv, text) - written(cv, left)).max() <= 2
        assert cv.text_path(text, 0, 0, "label", 60).pictures is None


def test_a_sign_the_font_lacks_comes_from_one_that_has_it(cv):
    own = cv.fonts.face("label")
    lacks = [c for c in "→✓★∑日Ж" if not own.unicharToGlyph(ord(c))]
    found = [c for c in lacks if (runs := cv.fonts.runs(c, "label")) and not runs[0].lacking]
    if not found:
        pytest.skip("this font has them all, or the system has no other")
    box = written(cv, "\U0010FFFF")                        # what a font draws for what it lacks
    for c in found:
        px = written(cv, c)
        assert px.any() and not np.array_equal(px, box)
        assert len(list(cv.text_path(c, 0, 0, "label", 60).native)) > 2 or cv.text_path(c, 0, 0, "label", 60).pictures
        column = cv.measure("M", "mono", 40)
        assert cv.measure(c, "mono", 40) / column == pytest.approx(round(cv.measure(c, "mono", 40) / column), abs=0.01)


def test_what_no_font_has_does_not_stop_the_drawing(cv):
    for c in ("\U0010FFFF", "\ue000", "\u0378", "\t", "\u200d", "\ufe0f", "e\u0301", "\U0001F3FD", "\U0001F1F2"):
        written(cv, f"a{c}b")
        assert cv.measure(f"a{c}b", "label", 60) >= cv.measure("ab", "label", 60) - 0.01


@pytest.mark.parametrize("theme", [{}, {"decor": {"style": "flat"}}])
def test_typing_never_shows_part_of_an_emoji(renderer, theme):
    lines = f'say("{FAMILY}{WAVE}")\n{FLAG}{FAMILY} = "❤\ufe0f"'
    scene = make_scene({"template": "code", "lang": "js", "text": lines, "dur": 4}, renderer.stage(1080, 1080, build_theme(theme)))
    whole, seen = set(tu.units(lines)), set()
    for k in range(80):
        cv = RecordingCanvas(1080, 1080)
        cv.measure = scene.st.measure
        scene.draw(cv, k / 20)
        for call in cv.calls:
            if call[0] == "text" and call[4] == "mono" and not call[1].isascii():
                seen |= set(tu.units(call[1]))
    assert {FAMILY, WAVE, FLAG, "❤\ufe0f"} <= seen <= whole


def test_code_that_wraps_does_not_cut_an_emoji():
    from social_video_editor.domain.graphics.screens import _wrap
    for line in (FAMILY * 9, f"ab {WAVE}" * 6, "x" * 7 + FLAG * 8):
        rows = [line[a:b] for a, b in _wrap(line, 10)]
        assert "".join(rows) == line and [u for r in rows for u in tu.units(r)] == tu.units(line)
        assert len(rows) > 1 and all(tu.columns(r) <= 10 for r in rows)


def test_a_sign_of_another_font_takes_the_columns_that_are_counted_for_it(cv):
    from social_video_editor.domain.text_units import columns
    column = cv.measure("M", "mono", 40)
    for sign in "⬆⤴ℹ①₿日→":
        assert cv.measure(f"a{sign}b", "mono", 40) == pytest.approx((2 + columns(sign)) * column, abs=0.05), sign


def test_a_sign_no_font_has_takes_its_columns_too(cv, monkeypatch):
    """A system without a font for it: what is drawn is a box, and the cursor still goes where the columns say."""
    from social_video_editor.domain.text_units import columns

    class NoOtherFonts:
        """The fonts of the system by their name, and none for a character."""
        def __getattr__(self, name):
            return self if name == "FontMgr" else getattr(skia, name)

        def RefDefault(self):
            return self

        def matchFamilyStyle(self, *asked):
            return skia.FontMgr.RefDefault().matchFamilyStyle(*asked)

        def matchFamilyStyleCharacter(self, *asked):
            return None

    skia = cv.fonts.skia
    if cv.fonts.face("mono").unicharToGlyph(ord("日")):
        pytest.skip("the font of the code has it")
    monkeypatch.setattr(cv.fonts, "skia", NoOtherFonts())
    monkeypatch.setattr(cv.fonts, "_others", {})
    monkeypatch.setattr(cv.fonts, "_lines", {})
    column = cv.measure("M", "mono", 40)
    for text in ("a日b", "日", "日本", "x = '日本'"):
        assert cv.measure(text, "mono", 40) == pytest.approx(columns(text) * column, abs=0.05), text
    assert [dx for _, dx in cv.fonts.lay("a日b", "mono", 40)[0]][-1] == pytest.approx(3 * column, abs=0.05)


def test_signs_are_pictures_when_they_ask_for_it_and_half_a_flag_is_nothing(in_color):
    from social_video_editor.domain.text_units import is_picture, pieces
    for sign in "▶ℹ↗⤴©":
        assert not is_picture(sign) and pieces(f"a{sign}\ufe0fb") == [("a", False), (f"{sign}\ufe0f", True), ("b", False)]
    assert in_color.fonts.emoji.picture("\U0001F1F2") is None
    assert in_color.measure("a \U0001F1F2 b", "label", 40) == pytest.approx(in_color.measure("a b", "label", 40), abs=0.05)


def test_the_contour_of_an_emoji_is_drawn_once(in_color, monkeypatch):
    emoji = in_color.fonts.emoji
    laid = []
    real = emoji._lay
    monkeypatch.setattr(emoji, "_lay", lambda *a: laid.append(1) or real(*a))
    path = in_color.text_path("a😀", 100, 200, "display", 90)
    in_color.stroke(path, "#112233", 14)
    first = len(laid)
    in_color.stroke(path, "#AA2233", 14)
    assert first > 8 and len(laid) == first
