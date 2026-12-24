"""Amounts written by a person: read exactly in both languages, or an error that says how to write them; the totals of a
pile and the number a flip_counter lands on come from them."""
from __future__ import annotations

import pytest

from social_video_editor.adapters.files import legacy_es
from social_video_editor.application.graphic import build_scene
from social_video_editor.domain.graphics import Stage, build_theme, make_scene, parse_cue
from social_video_editor.domain.graphics.amounts import read_amount
from social_video_editor.domain.graphics.spec import format_number, spoken
from social_video_editor.domain.models import PlanError


def scene(template, language="en", **spec):
    return make_scene({"template": template, **spec}, Stage(1080, 1920, build_theme(), language=language))


@pytest.mark.parametrize("text, language, value, decimals", [
    ("$1,200", "en", 1200, 0), ("$1.200", "es", 1200, 0), ("12,50", "es", 12.5, 2), ("12,50", "en", 12.5, 2), ("12.5", "es", 12.5, 1),
    ("1,250,000.5", "en", 1250000.5, 1), ("1.250.000,5", "es", 1250000.5, 1), ("1.250,50", "en", 1250.5, 2), ("12 500 €", "es", 12500, 0),
    ("0,125", "es", 0.125, 3), ("1250.125", "es", 1250.125, 3), ("-$50", "en", -50, 0), ("−$50", "en", -50, 0), ("$-50", "en", -50, 0), ("- 50 kg", "en", -50, 0),
    ("+$5", "en", 5, 0), ("Rs.500", "en", 500, 0), ("5 m²", "en", 5, 0), (1.125, "es", 1.125, 3), (1250, "en", 1250, 0)])
def test_an_amount_is_read_whole(text, language, value, decimals):
    got = read_amount(text, language, "x")
    assert (got.value, got.decimals) == (value, decimals)


@pytest.mark.parametrize("text, language, message", [
    ("$1,200", "es", "can be read in two ways: write 1200 or 1.200 for thousands, or 1,2 for decimals"), ("1.250", "en", "in two ways"),
    ("10-20", "en", "more than one number"), ("1:30", "en", "more than one number"), ("1/2", "en", "more than one number"), ("some", "en", "has no number"),
    ("²", "en", "has no number"), ("1,2,3", "en", "groups of three"), ("1234 567", "en", "groups of three"), ("($50)", "en", "negative amount: write -\\$50"),
    ("A-5", "en", "or as a dash"), ("50-", "en", "a sign that cannot be read"), (".50", "en", "write 0.50"), (float("inf"), "en", "cannot|not a number"),
    (float("nan"), "en", "not a number")])
def test_what_can_be_read_in_two_ways_is_told(text, language, message):
    with pytest.raises(PlanError, match=message):
        read_amount(text, language, "x")


@pytest.mark.parametrize("items, language, total", [
    ("A:$1,200; B:$300", "en", "$1,500"), ("A:12,50; B:2,50", "es", "15,00"), ("A:-$50; B:$20", "en", "-$30"), ("A:$80; B:-$80", "en", "$0"),
    ("A:1.5M; B:2M", "en", "3.5M"), ("A:1 day; B:3 days", "en", "4 days"), ("A:€5; B:5 €", "en", "10 €"), ("A:0.1; B:0.2", "en", "0.3"),
    ([["A", 1.125], ["B", 2]], "es", "3,125"), ({"A": 1.5, "B": "1.5"}, "en", "3.0"), ([{"label": "A", "value": 2.25}, "B:1"], "es", "3,25")])
def test_the_total_of_a_pile_is_their_sum(items, language, total):
    assert scene("pile", language, items=items, total=True).total == total


@pytest.mark.parametrize("items, message", [("A:$800; B:€300", "are not in the same unit"), ("A:2 kg; B:500 g", "are not in the same unit"),
                                            ("A:1.5M; B:300K", "are not in the same unit"), ("A:$800; B:300", "are not in the same unit"),
                                            ("A:$10-20; B:$5", "more than one number")])
def test_what_cannot_be_added_up_is_an_error(items, message):
    with pytest.raises(PlanError, match=message):
        scene("pile", items=items, total=True)
    assert scene("pile", items=items, total="A lot").total == "A lot"           # nothing is added up: anything can be written


def test_a_written_total_its_items_contradict_is_told(capsys):
    assert scene("pile", items="A:$800; B:$320", total="$1,100").warnings() == ["the total says $1,100, but its items add up to $1,120 (total=yes writes the sum)"]
    for spec in ({"total": "$1,120"}, {"total": "$1,120.00"}, {"total": "Too much"}, {"total": True}, {}):
        assert scene("pile", items="A:$800; B:$320", **spec).warnings() == []
    assert scene("pile", items="A:$1.40; B:$1.30", total="$3").warnings() == []      # rounded

    class Graphics:
        def ready(self):
            return ""

        def stage(self, W, H, theme, language):
            return Stage(W, H, theme, language=language)

    class Services:
        graphics, packs = Graphics(), None

    build_scene(Services(), {"language": "en"}, {"template": "pile", "items": "A:$800; B:$320", "total": "$900"}, 1080, 1920)
    assert "add up to $1,120" in "".join(capsys.readouterr())


def test_a_total_of_one_or_zero_asks_for_the_sum_or_for_none():
    assert [scene("pile", items="A:$1; B:$2", total=v).total for v in (1, "yes", 0, "no", "$0")] == ["$3", "$3", "", "", "$0"]


@pytest.mark.parametrize("spec, language, lands", [({"to": "1,250"}, "en", "1,250"), ({"to": "1.250"}, "es", "1.250"), ({"to": "12,5"}, "es", "12,5"),
                                                   ({"to": "-5", "from": 5}, "en", "-5")])
def test_a_flip_counter_lands_on_the_number_written(spec, language, lands):
    assert scene("flip_counter", language, **spec).texts[-1].strip() == lands


def test_what_is_written_with_the_number_is_shown():
    s = scene("flip_counter", to="$1,250", **{"from": "$1,000"})
    assert (s.prefix, s.texts[-1], s.unit) == ("$", "1,250", "")
    assert scene("flip_counter", to="80%").unit == "%" and scene("flip_counter", to="80%", unit="percent").unit == "percent"


@pytest.mark.parametrize("spec, message", [({"to": "1,250"}, "to: '1,250' can be read in two ways"), ({"to": float("inf")}, "to: 'inf' is not a number"),
                                           ({"to": "inf"}, "to: 'inf' has no number"), ({"to": 5, "from": "1-2"}, "from: '1-2' has more than one"),
                                           ({"to": "5 kg", "from": "3 g"}, "to and from are not in the same unit"), ({"to": 5, "step": "0"}, "other than 0")])
def test_mistakes_in_the_numbers_of_a_flip_counter(spec, message):
    with pytest.raises(PlanError, match=message):
        scene("flip_counter", "es", **spec)


@pytest.mark.parametrize("template, spec", [("kinetic_title", {"text": "One two", "highlight": "²"}), ("options", {"items": "One; Two", "highlight": "²"})])
def test_a_figure_that_is_not_a_number_is_told(template, spec):
    with pytest.raises(PlanError, match="highlight '²' is not"):
        scene(template, **spec)


def test_a_language_is_one_of_two():
    assert [spoken(x) for x in ("en-US", "EN", "fr", "es", "ES", "es-MX", "es_419", None)] == ["en"] * 3 + ["es"] * 5
    assert format_number(1250.5, "en-US", 1) == format_number(1250.5, "EN", 1) == "1,250.5" and format_number(1250.5, "es-MX", 1) == "1.250,5"
    stamped = {x: scene("stamps", x, items="A", marks="true").marks[0][1] for x in ("en-US", "EN", "en", "es", "es-MX")}
    assert stamped == {"en-US": "TRUE", "EN": "TRUE", "en": "TRUE", "es": "VERDAD", "es-MX": "VERDAD"}


@pytest.mark.parametrize("key", ["área", "Área", "ÁREA"])
def test_a_key_with_its_accent_and_capitals(key):
    assert legacy_es.plan({"tomas": [{"tipo": "grafico", "plantilla": "Dispositivo", key: "0,0,1,1"}]})["shots"][0]["area"] == "0,0,1,1"
    assert legacy_es.graphic(parse_cue(f"dispositivo {key}=0,0,1,1"))["area"] == "0,0,1,1"
