"""Sentences against the graphic they are said over: which word brings each item, or none (domain/anchors.py).

A figure at the wrong word is worse than none, so half of these have to come back empty."""
from __future__ import annotations

import random

import pytest

from social_video_editor.domain.anchors import item_seconds, items_of


def bars(data: str, unit: str = "") -> dict:
    return {"template": "bars", "data": data, "unit": unit}


def line(data: str, unit: str = "") -> dict:
    return {"template": "line_chart", "data": data, "unit": unit}


def number(value, unit: str = "") -> dict:
    return {"template": "number", "value": value, "unit": unit}


def points(items: str) -> dict:
    return {"template": "list", "items": items}


def at(spec: dict, text: str, language: str) -> list[int | None] | None:
    """The position of the word that brings each item: the words come every 0.4 s."""
    said = [[w, round(i * 0.4, 3), round(i * 0.4 + 0.35, 3)] for i, w in enumerate(text.split())]
    got = item_seconds(spec, said, language)
    return None if got is None else [None if t is None else round(t / 0.4) for t in got]


SPANISH = [
    (bars("Al día:2 min, Al año (≈2 horas):120 min"), "cierras una app y ahorras 2 minutos; al año, 2 horas", [5, 9]),
    (points("Se congela; Gasta batería"), "ciérrala solo si se congela o gasta mucha batería", [4, 6]),
    (number(-15, "%"), "las ventas bajaron un quince por ciento", [4]),
    (number(-5, "%"), "el cambio fue de menos cinco por ciento", [5]),
    (number(2.5, "%"), "sube dos punto cinco por ciento cada mes", [1]),
    (number(80, "min"), "tarda una hora y veinte en cargar", [1]),
    (number(150, "min"), "aguanta 2 h 30 min sin parar", [1]),
    (bars("Celular:12 GB, Portátil:32 GB"), "a las 12 empieza todo: el celular usa doce gigas y el portátil treinta y dos gigas", [8, 13]),
    (number("$800"), "te cuesta ochocientos dólares al mes", [2]),
    (number(300, "Mbps"), "contrataste 300 megas y no llegan", [1]),
    (bars("Marca:3, Marco:8"), "la marca cuesta tres y el marco ocho", [3, 7]),
    (line("2020:19, 2021:20, 2022:21"), "en dos mil veinte diecinueve, en dos mil veintiuno veinte y en dos mil veintidós veintiuno", [4, 9, 15]),
    (bars("Antes:15, Hoy:40", "%"), "pasó de 15 a 40 por ciento", [2, 4]),
    (number("1.200", "km"), "son mil doscientos kilómetros de cable", [1]),
    (number(1.5, "millones"), "ya hay un millón y medio de cuentas", [2]),
    # nothing of the graphic is said
    (number(20, "min"), "cada 20 segundos miras el celular", None),
    (number(16, "GB"), "solo pesa 16 MB", None),
    (number(50, "km"), "a 50 metros", None),
    (number(-15, "%"), "subió quince por ciento", None),
    (bars("Carga:30 min, Uso:20 h"), "en 30 segundos te explico: usas el celular 20 minutos", None),
    (bars("Banco:1, Banca:2"), "la banca primero y el banco después", None),
    (bars("Marca:1, Marco:2"), "el marco primero y la marca después", None),
    (bars("Alumno:1, Alumna:2"), "una alumna y un alumno", None),
    (bars("Usuario:1, Usuaria:2"), "cada usuaria y cada usuario", None),
    (bars("Puerta:1, Puerto:2"), "el puerto está detrás de la puerta", None),
    (number(20, "%"), "hay 20 personas en la sala", None),
    (number("$800"), "había 800 personas", None),
    (bars("Teléfonos:20 %, Portátiles:50 %"), "le pregunté a 20 personas y a 50 empresas", None),
    (number(5, "%"), "sube dos punto cinco por ciento", None),
    (number(1, "h"), "tarda una hora y veinte", None),
]
ENGLISH = [
    (bars("Phone:20 h, Laptop:9 h"), "the phone lasts twenty hours and the laptop nine hours", [3, 8]),
    (number(2.5, "%"), "it grows two point five percent a year", [2]),
    (number(150, "min"), "it runs for two and a half hours", [3]),
    (number(90, "min"), "it takes an hour and thirty, or one hour and thirty minutes", [7]),
    (number(-8, "%"), "sales fell by eight percent", [3]),
    (bars("Phone:12 GB, Laptop:32 GB"), "the phone has twelve gigs and the laptop thirty two gigs", [3, 8]),
    (line("2020:19, 2021:20, 2022:21"), "in twenty twenty nineteen, in twenty twenty-one twenty and in twenty twenty-two twenty-one", [3, 7, 12]),
    (line("1998:12, 2019:44"), "in nineteen ninety eight there were twelve and in twenty nineteen forty four", [6, 11]),
    (number("$800"), "you pay $800 for it", [2]),
    (number(2, "h"), "that is two hours a day", [2]),
    (number(50, "%"), "it drops to 50% overnight", [3]),
    (points("Charge it; Update it; Restart it"), "charge it, update it and then restart it", [0, 2, 6]),
    (bars("Computer:1, Computing:2"), "the computer first and computing later", [1, 4]),
    (number(120, "min"), "in a year that is two hours", [5]),
    (number(3, "M"), "three million people have one", [0]),
    # nothing of the graphic is said
    (number(90, "%"), "I asked 90 people", None),
    (number(20, "min"), "every 20 seconds you look at it", None),
    (number(2, "%"), "it grows two point five percent", None),
    (number(5, "%"), "it grows two point five percent", None),
    (bars("Computer:1, Computing:2"), "computing came before the computer", None),
    (number(2, "h"), "it takes 2 h 30 min", None),
    (number(30, "min"), "it takes 2 h 30 min", None),
    (number(5, "%"), "it went to minus five percent", None),
    (number(50, "km"), "it runs at 50 kilometers per hour", None),
    (number(1, "h"), "one hour and twenty minutes later", None),
    (number(16, "GB"), "it weighs 16 MB", None),
    (number("$20"), "twenty friends came along", None),
    (bars("Phones:20 %, Laptops:50 %"), "we asked 20 people and 50 companies", None),
    (number(20, "h"), "it has been twenty twenty all over again", None),
    (number(30, "min"), "between 20 and 30 minutes", None),
]


def test_the_table_is_what_it_says():
    assert len(SPANISH) == len(ENGLISH) == 30
    assert all(sum(e is None for _, _, e in table) == 15 for table in (SPANISH, ENGLISH))


@pytest.mark.parametrize("spec, text, language, expected",
                         [(s, t, "es", e) for s, t, e in SPANISH] + [(s, t, "en", e) for s, t, e in ENGLISH])
def test_sentence(spec, text, language, expected):
    assert at(spec, text, language) == expected


@pytest.mark.parametrize("spec, text", [
    (number(2, "h"), "dos horas menos cuarto"), (number(1, "h"), "una hora con veinte minutos"), (number(1, "h"), "una hora y pico"),
    (number(10, "min"), "cinco o diez minutos"), (number(3, "h"), "a las 3 horas"), (number(2, "h"), "dos horas y tres cuartos"),
    (number(20, "h"), "aguanta veinticuatro horas"), (number(3, "GB"), "tres gigas y media"), (number(20, "%"), "veinte veces más")])
def test_what_may_be_more_or_less_than_the_figure_is_not_it(spec, text):
    assert at(spec, text, "es") is None


def test_the_same_figure_twice_is_the_one_next_to_its_label():
    phone = bars("Phone:20 h, Laptop:9 h")
    assert at(phone, "the phone is good for a long 20 h trip, the phone 20 h, the laptop 9 h", "en") == [12, 16]
    small = bars("Phone:2, Laptop:5")
    assert at(small, "the phone gets a 2, the laptop a 5", "en") == [4, 8]


def test_a_figure_too_large_to_read_is_not_an_error():
    assert item_seconds(line("2020:1e400, 2021:20"), [["twenty", 0.0, 0.3], ["2020", 0.4, 0.7]], "en") in (None, [0.4, None])


VOICE = ("a an the one two five nine nineteen twenty twenty-one thirty hundred thousand million point minus half and y media punto menos con "
         "un una dos cinco veinte veintiuno treinta cien mil millón % 5% -5% $20 20€ 2h30 16GB 2.5 1,200 1.200 2020 1e400 3-5 1:30 horas "
         "minutos segundos hours minutes percent por ciento per cent gigas megas personas people day día al año phone laptop marca marco "
         "banco banca , . ? … - « entre between a las").split()
DATA = ["Phone:20 h, Laptop:9 h", "Marca:-5 %, Marco:20 %", "2020:19, 2021:20, 2022:21", "Al día:2 min; Al año (≈2 horas):120 min",
        "Banco:$1.200; Banca:$800", "Day:1e400, Year:2.5", "Phone:<5 GB, Laptop:4.5/5", "A:2 h 30 min, B:NaN 3"]


def test_whatever_is_said_the_times_go_forward_and_nothing_breaks():
    rng = random.Random(5)
    for turn in range(4000):
        said, t = [], rng.uniform(-1.5, 0.2)
        for _ in range(rng.randint(0, 14)):
            said.append([rng.choice(VOICE) + rng.choice(["", "", "", ",", "."]), t, t + 0.3])
            t += rng.uniform(0.05, 0.6)
        spec = {"template": rng.choice(["bars", "line_chart", "pile"]), "data": (d := rng.choice(DATA)), "items": d}
        if turn % 5 == 0:
            spec = {"template": "versus", "left": "A", "right": "B", "rows": "Battery:20 h|9 h; Price:$1.200|-5 %; Screen:Good|Better"}
        got = item_seconds(spec, said, rng.choice(["es", "en", ""]))
        if got is None:
            continue
        known = [x for x in got if x is not None]
        assert len(got) == len(items_of(spec)) and 2 * len(known) >= len(got)
        assert known == sorted(known) and all(0 <= x <= max(t, 0) for x in known), (spec, said, got)


@pytest.mark.parametrize("spec, text, language, expected", [
    (number(30, "min"), "gastas media hora al día", "es", [1]),
    (number(0.5, "h"), "media hora", "es", [0]),
    (number(500, "ms"), "tarda medio segundo en abrir", "es", [1]),
    (number(15, "min"), "vuelve un cuarto de hora después", "es", [1]),
    (number(45, "min"), "carga en tres cuartos de hora", "es", [2]),
    (number(90, "min"), "hora y media de video", "es", [0]),
    (number("$500000"), "pagó medio millón de dólares", "es", [1]),
    (bars("Hoy:20 min, Antes:30 min"), "hoy son veinte minutos y media hora era antes", "es", [2, 5]),
    (number(30, "min"), "it takes half an hour a day", "en", [2]),
    (number(30, "min"), "and a half hour later", "en", [2]),
    (number(15, "min"), "in a quarter of an hour", "en", [2]),
    (number(90, "min"), "it lasts an hour and a half", "en", [3]),
    (number(500000), "half a million phones", "en", [0]),
    # half of nothing that is measured, or it is not clear
    (number(12, "h"), "al medio día comes", "es", None),
    (number(0.5, "h"), "en medio de la hora", "es", None),
    (number(30, "min"), "social media minutes add up", "en", None),
    (number(30, "min"), "entre media hora y una hora", "es", None),
    (number(30, "min"), "media hora o una hora", "es", None),
    (number(1, "h"), "tarda hora y media", "es", None),
    (number(3, "h"), "the last quarter of the year", "en", None),
])
def test_half_an_hour_and_the_like(spec, text, language, expected):
    assert at(spec, text, language) == expected


def test_the_places_of_a_map_come_when_they_are_said_and_a_trip_keeps_its_pace():
    places = {"template": "map", "places": "Dublín; Virginia; Singapur"}
    assert at(places, "están en Dublín en Virginia y en Singapur", "es") == [2, 4, 7]
    assert at({"template": "map", "from": "Lima", "to": "Quito"}, "vuela de Lima a Quito", "es") is None


@pytest.mark.parametrize("spec, text, language, expected", [
    (number(36, "h"), "lee cada día y media hora después descansa treinta y seis horas", "es", [8]),
    (number(90, "min"), "paga por hora y media comisión", "es", None),
    (number(90, "min"), "cada hora y media docena de veces", "es", None),
    (number(90, "min"), "an hour and a half million people", "en", None),
    (number(1.5, "s"), "quedó segundo y medio equipo lloró", "es", None),
    (number(150, "min"), "trabajas dos horas y media día tras día", "es", [1]),
    (number(120, "min"), "trabajas dos horas y media día tras día", "es", None),
    (number(15, "min"), "dura cinco cuartos de hora", "es", None),
    (number(75, "min"), "dura cinco cuartos de hora", "es", [1]),
    (number(15, "min"), "tarda una hora y tres cuartos de hora", "es", None),
    (number(105, "min"), "tarda una hora y tres cuartos de hora", "es", [1]),
    (number(30, "min"), "una hora menos media hora", "es", None),
    (number(30, "min"), "la temperatura media hora a hora", "es", None),
    (number(30, "min"), "media hora y pico", "es", None),
    (number(30, "min"), "tarda media hora o más", "es", [1]),
    (number(500, "GB"), "tiene medio tera de disco", "es", [1]),
])
def test_a_half_that_belongs_to_something_else(spec, text, language, expected):
    assert at(spec, text, language) == expected


@pytest.mark.parametrize("places, text, expected", [
    ("Como; Roma", "como en Roma", [None, 2]), ("Como; Roma", "de Como a Roma", [1, 3]), ("La Paz; Lima", "queremos la paz del mundo en Lima", [None, 6]),
    ("Cusco, Peru", "en Perú está Cusco", None), ("Cusco, Peru", "Cusco está en Perú", None)])
def test_a_place_is_a_name_and_not_a_word_like_it(places, text, expected):
    assert at({"template": "map", "places": places}, text, "es") == expected
