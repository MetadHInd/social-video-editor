"""When the voice says each item of a graphic (domain/anchors.py)."""
from __future__ import annotations

import pytest

from social_video_editor.domain.anchors import item_seconds, items_of


def words(text: str, start: float = 0.0, pace: float = 0.4) -> list[list]:
    return [[w, round(start + i * pace, 3), round(start + i * pace + 0.35, 3)] for i, w in enumerate(text.split())]


def heard(spec: dict, text: str, language: str = "es") -> list[str | None] | None:
    """The word at which each item is said."""
    said = words(text)
    at = item_seconds(spec, said, language)
    return None if at is None else [None if t is None else next(w for w, a, _ in said if a == t).strip(".,") for t in at]


BARS = {"template": "bars", "data": "Al día:20 s; Al año:120 min"}


@pytest.mark.parametrize("spec, text, language, expected", [
    # figures: in words, in another unit, with a half, with their unit after them
    (BARS, "Son veinte segundos al día, pero en un año son dos horas.", "es", ["veinte", "dos"]),
    ({"template": "number", "value": 120, "unit": "min"}, "y en un año se te van dos horas mirando", "es", ["dos"]),
    ({"template": "number", "value": "2.5", "unit": "h"}, "son dos horas y media cada día", "es", ["dos"]),
    ({"template": "number", "value": 80, "unit": "min"}, "that is one hour and twenty minutes", "en", ["one"]),
    ({"template": "bars", "data": "Antes:15, Hoy:40", "unit": "%"}, "antes duraba el quince por ciento y hoy llega al 40% tranquila", "es", ["quince", "40%"]),
    ({"template": "line_chart", "data": "2015:12, 2019:44, 2024:75", "unit": "M"},
     "In twenty fifteen there were twelve million, by twenty nineteen forty-four, and in 2024 seventy five", "en", ["twelve", "forty-four", "seventy"]),
    # labels: plurals, accents, other endings, years in words
    (BARS, "Cada día pierdes un poco y en un año pierdes muchísimo", "es", ["día", "año"]),
    ({"template": "bars", "data": "Battery:1, Screens:2"}, "the batteries go first and then every screen", "en", ["batteries", "screen"]),
    ({"template": "line_chart", "data": "1998:12, 2019:44"}, "in nineteen ninety eight few had one, in twenty nineteen everybody", "en", ["nineteen", "twenty"]),
    ({"template": "line_chart", "data": "1998:12, 2019:44"}, "en mil novecientos noventa y ocho pocos, en dos mil diecinueve todos", "es", ["mil", "dos"]),
    ({"template": "list", "items": "Baja el brillo de la pantalla; Cierra las aplicaciones; Reinicia el celular"},
     "primero bajar el brillo, después cierra aplicaciones que no uses y por último reiniciar el celular", "es", ["bajar", "cierra", "reiniciar"]),
    # rows, stops of a way (one of them twice), words as a value
    ({"template": "versus", "left": "A", "right": "B", "rows": "Batería:20 h|9 h; Precio:$300|$800; Pantalla:Buena|Excelente*"},
     "en batería son veinte horas contra nueve, el precio es de 300 dólares y la pantalla es excelente", "es", ["veinte", "300", "pantalla"]),
    ({"template": "diagram", "nodes": "Teléfono, Router, Internet", "edges": "Teléfono>Router; Router>Internet; Internet>Router"},
     "tu teléfono le habla al router, el router sale a internet y vuelve al router", "es", ["teléfono", "router", "internet", "router"]),
    ({"template": "number", "value": "Nunca"}, "eso no pasa nunca", "es", ["nunca"]),
    ({"template": "pile", "items": "Renta:$800; Comida:$300"}, "pagas ochocientos dólares de renta y trescientos de comida", "es", ["ochocientos", "trescientos"]),
])
def test_each_item_is_found_where_it_is_said(spec, text, language, expected):
    assert heard(spec, text, language) == expected


def test_what_several_items_share_decides_none_of_them():
    twice = {"template": "list", "items": "Batería del celular; Batería del portátil"}
    assert heard(twice, "la batería importa, la del celular dura poco, la del portátil más") == ["celular", "portátil"]
    assert heard(twice, "la batería importa y mucho") is None
    same = {"template": "bars", "data": "Before:15, After:15"}
    assert item_seconds(same, words("before it was fifteen and after that it is still fifteen"), "en") == [0.0, 2.0]
    assert heard(same, "fifteen is what it was and fifteen is what it is", "en") is None


def test_a_small_number_alone_is_not_the_figure():
    assert heard({"template": "number", "value": 2}, "hay dos cosas que debes saber") is None
    assert heard({"template": "number", "value": 2, "unit": "h"}, "hay dos cosas y dos horas") == ["dos"]
    assert item_seconds({"template": "number", "value": 2, "unit": "h"}, words("hay dos cosas y dos horas")) == [1.6]
    assert heard({"template": "number", "value": 20, "unit": "%"}, "tarda veinte minutos en cargar") is None        # it measures something else


def test_the_order_of_the_data_is_kept_and_the_contrary_tells_nothing():
    first = {"template": "bars", "data": "Phone:1, Laptop:2, Tablet:3"}
    assert item_seconds(first, words("a tablet is not a phone nor a laptop, the tablet is a tablet"), "en") is not None
    assert item_seconds(first, words("a tablet is not a phone nor a laptop, the tablet is a tablet"), "en")[0] == 2.0
    assert heard(first, "the tablet then the laptop and then the phone", "en") is None
    assert heard(BARS, "en un año son dos horas y al día veinte segundos") is None


def test_fewer_than_half_tells_nothing_and_the_ones_it_does_not_know_are_open():
    four = {"template": "list", "items": "Charge; Restart; Update; Clean"}
    assert heard(four, "just charge it", "en") is None
    assert heard(four, "charge it, then wait and clean it", "en") == ["charge", None, None, "clean"]


def test_said_before_the_graphic_is_at_its_start_unless_it_is_said_again():
    two = {"template": "bars", "data": "Phone:1, Laptop:2"}
    assert item_seconds(two, words("the phone and here the laptop", start=-0.8), "en") == [0.0, 1.2]
    assert item_seconds(two, words("the phone and here the phone and the laptop", start=-0.8), "en") == [1.2, 2.4]


def test_graphics_without_items_or_without_words_have_nothing_to_say():
    assert item_seconds(BARS, []) is None and item_seconds({"template": "title", "text": "Hello"}, words("hello")) is None
    assert items_of({"template": "diagram", "nodes": "A, B, C", "edges": "-"}) == []
    assert item_seconds({"template": "bars", "data": "A:4, Y:3"}, words("a la casa y a la playa")) is None         # (an article is no label)
