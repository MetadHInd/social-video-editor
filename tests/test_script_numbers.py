"""Numbers are matched by value between the script and the transcription (domain/numbers.py,
script_align.py): the script spells them out, the transcription writes digits, or the other way round."""
from __future__ import annotations

import pytest

from social_video_editor.domain import director
from social_video_editor.domain import script_align as sa
from social_video_editor.domain.numbers import fold, same_number
from test_script import said


def folded(text: str) -> list[str]:
    return [t for t, _, _ in fold(text.split())]


def heard(*words: str, start: float = 0.0) -> list[dict]:
    return [{"word": w, "start": round(start + 0.4 * i, 2), "end": round(start + 0.4 * i + 0.3, 2), "prob": 1}
            for i, w in enumerate(words)]


def test_a_number_however_written_is_one_token_of_its_value():
    assert folded("va a ciento sesenta y un megas.") == ["va", "a", "#161", "megas"]
    assert folded("va a 161 megas.") == ["va", "a", "#161", "megas"]
    assert folded("a 161Mbps") == ["a", "#161", "mbps"]
    assert folded("a cincuenta y cuatro.") == folded("a 54.") == ["a", "#54"]
    assert folded("one hundred and sixty-one dollars") == folded("161 dollars") == ["#161", "dollars"]
    assert folded("diecisiete mil apps") == folded("17 mil apps") == folded("17.000 apps") == folded("17,000 apps")
    assert folded("2,5 GB") == folded("2.5 GB") == ["#2.5", "gb"]
    assert folded("54%") == folded("cincuenta y cuatro %") == ["#54"]
    assert folded("dos mil quince") == folded("2015") == ["#2015"]


def test_ranges_conjunctions_and_articles_stay_apart():
    assert folded("de siete a nueve") == folded("de 7 a 9") == ["de", "#7", "a", "#9"]
    assert folded("dos y tres") == ["#2", "y", "#3"]                     # "y" between two numbers: two numbers
    assert folded("un segundo") == ["un", "segundo"]                       # an article stays a word…
    assert same_number("un", "#1") and same_number("#1", "one") and same_number("cero", "#0")   # …that can stand for 1
    assert not same_number("un", "#2") and not same_number("#54", "#45")


def test_a_spelled_sentence_is_found_in_a_transcription_with_digits():
    rec = heard("De", "7", "a", "9", "de", "la", "noche,", "a", "54.")
    m = sa.align(["De siete a nueve de la noche, a cincuenta y cuatro."], sa.transcript([{"words": rec}]), {})[0]
    assert m is not None and m["score"] == 1.0
    words = m["words"]
    assert [w for w, _, _ in words] == "De siete a nueve de la noche, a cincuenta y cuatro.".split()
    last = rec[-1]                                                        # "54." said once: its three words share it
    assert words[-3][1] == last["start"] and words[-1][2] == last["end"]
    assert words[-3][2] <= words[-2][1] <= words[-1][1]


def test_a_sentence_with_digits_is_found_in_a_transcription_in_words():
    rec = heard("It", "costs", "one", "hundred", "and", "sixty-one", "dollars", "now.")
    m = sa.align(["It costs 161 dollars now."], sa.transcript([{"words": rec}]), {})[0]
    assert m is not None and m["score"] == 1.0
    assert m["words"][2] == ["161", rec[2]["start"], rec[5]["end"]]          # the digit spans the four words heard
    assert m["start"] <= rec[0]["start"] and m["end"] >= rec[-1]["end"]


def test_an_article_matches_the_digit_one_and_long_numbers_both_ways():
    rec = heard("Lo", "bajabas", "en", "1", "segundo.")
    assert sa.align(["Lo bajabas en un segundo."], sa.transcript([{"words": rec}]), {})[0]["score"] == 1.0
    rec = heard("Revisaron", "diecisiete", "mil", "apps", "ayer.")
    assert sa.align(["Revisaron 17.000 apps ayer."], sa.transcript([{"words": rec}]), {})[0]["score"] == 1.0


def test_a_different_number_does_not_match():
    rec = heard("A", "45.")
    assert sa.align(["A cincuenta y cuatro."], sa.transcript([{"words": rec}]), {}) == [None]
    rec = heard("It", "lasts", "17001", "hours", "today.")
    got = sa.align(["It lasts 17000 hours today."], sa.transcript([{"words": rec}]), {})[0]
    assert got["score"] < 1.0                                             # close digits are not the same number
    assert sa.transcript([{"words": said("dos y tres")}])[0].token == "#2"


def test_the_director_reads_figures_as_before():
    assert director.spelled("ciento sesenta y uno".split(), 0) == (161, 4)
    assert director.spelled("treinta y dos sillas".split(), 0) == (32, 3)
    assert director.spelled("2 mil 500 sillas".split(), 0) == (2500, 3)
    assert director.spelled("2 mil, 500 sillas".split(), 0) == (2000, 2)          # a comma: another number
    assert director.spelled("2 mil 20 veces".split(), 0) == (2000, 2)
    assert director.figure([(w, i * 0.4) for i, w in enumerate("Son diecisiete mil apps".split())])["value"] == "17000"


@pytest.mark.parametrize("text, value, end", [
    ("2 mil 500 millones", 2.5e9, 4), ("3 mil 200 millones", 3.2e9, 4), ("mil 200 millones", 1.2e9, 3),
    ("dos mil quinientos millones", 2.5e9, 4), ("mil doscientos millones", 1.2e9, 3), ("2.500 millones", 2.5e9, 2),
    ("17 mil millones", 17e9, 3), ("cien mil millones", 1e11, 3), ("mil millones", 1e9, 2), ("2,5 mil millones", 2.5e9, 3),
    ("ciento veinte mil millones", 1.2e11, 4), ("3 millones 200 mil", 3.2e6, 4), ("tres millones doscientos mil", 3.2e6, 4),
    ("3 millones 20 mil", 3.02e6, 4), ("mil 200 millones 500 mil", 1.2005e9, 5), ("2 mil 500", 2500, 3), ("mil 500", 1500, 2),
    ("100 mil 500", 100500, 3), ("dos mil quinientos", 2500, 3), ("1.5 millones", 1.5e6, 2),
    ("2 mil, 500 millones", 2000, 2), ("17 mil, pero 3 millones", 17000, 2), ("2 minutos 500 personas", 2, 1),
    ("2 mil 20 veces", 2000, 2), ("2 millones 500 personas", 2e6, 2), ("20 mil 30 mil", 20000, 2), ("veinte mil treinta mil", 20000, 2),
    ("900 mil 2 millones", 900000, 2), ("2 millones 3 millones", 2e6, 2),
    ("2 thousand 500 million", 2.5e9, 4), ("17 thousand million", 17e9, 3), ("two thousand five hundred million", 2.5e9, 5),
    ("2 billion 500 million", 2.5e9, 4), ("two billion five hundred million", 2.5e9, 5), ("3 million 200 thousand", 3.2e6, 4),
    ("one hundred thousand", 1e5, 3), ("five hundred million", 5e8, 3), ("2 thousand 500 people", 2000, 2),
    ("2 million 500 people", 2e6, 2), ("1.5 billion", 1.5e9, 2),
])
def test_a_larger_scale_multiplies_all_that_was_said_before(text, value, end):
    assert director.spelled(text.split(), 0) == (value, end)


def test_thousands_of_millions_are_one_number_however_they_are_written():
    assert folded("2 mil 500 millones") == folded("2.500 millones") == folded("dos mil quinientos millones") == ["#2500000000"]
    assert folded("17 mil millones") == folded("17.000 millones") == folded("seventeen thousand million")
