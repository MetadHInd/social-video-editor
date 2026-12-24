"""The words of a graphic that never rests still fade before the next picture: what counts is its last item."""
from types import SimpleNamespace

import pytest

from social_video_editor.application.transitions import last_words, words_of
from social_video_editor.domain.graphics.links import READ, WORDS_FADE, read_until


def scene(settle, dur=6.0, **spec):
    return SimpleNamespace(settle=settle, dur=dur, name="bars", spec=spec)


@pytest.mark.parametrize("times", ["1.2, 3.4", [1.2, 3.4], "3.4", "-, 3.4"])
def test_a_graphic_that_moves_until_the_end_counts_from_its_last_item(times):
    assert read_until(5.9, scene(6.0, times=times), 6.0) == 5.9


def test_its_last_item_is_still_read_when_it_lands_late():
    assert read_until(5.0, scene(6.0, times="1.2, 4.5"), 6.0) == pytest.approx(4.5 + READ + WORDS_FADE)
    assert read_until(5.9, scene(6.0, times="1.2, 5.4"), 6.0) == 6.0


def test_an_item_left_to_the_template_is_counted_too():
    assert read_until(3.0, scene(6.0, times="1.0, -"), 6.0) > 3.0 - 1e-9
    assert read_until(5.95, scene(6.0, times="1.0, -"), 6.0) == 5.95


def test_a_graphic_that_rests_counts_from_there_as_before():
    assert read_until(3.0, scene(4.0, times="1.2, 3.4"), 6.0) == pytest.approx(4.0 + READ + WORDS_FADE)


def test_a_graphic_without_times_is_not_touched():
    assert read_until(3.0, scene(6.0), 6.0) == 3.0


def test_over_a_dissolve_the_words_are_gone_when_it_starts_however_late_the_last_item_lands():
    late = scene(6.0, times="1.2, 5.4")
    late.words_until = late.words_from = None
    words_of(late, 6.0, last_words(180, 8, 0.0) / 30)
    assert late.words_until == 6.0
    words_of(late, 6.1, last_words(180, 18, 0.1) / 30)                    # a drawn change: they are read a little longer
    assert 6.1 < late.words_until <= 6.6
