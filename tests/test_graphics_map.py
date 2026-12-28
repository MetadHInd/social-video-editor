"""The `map` graphic: what it shows and says, that nothing covers its names, that its way is complete, and its mistakes."""
from __future__ import annotations

import json
import math
import re

import numpy as np
import pytest

from social_video_editor.adapters.files import legacy_es
from social_video_editor.adapters.files.atlas import PackagedAtlas
from social_video_editor.domain import director, geo
from social_video_editor.domain.graphics import Stage, build_theme, make_scene, parse_cue
from social_video_editor.domain.graphics.data_map import FlatMap, Map
from social_video_editor.domain.graphics.keys import misspelled
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.models import PlanError
from social_video_editor.domain.trips import map_for

VERTICAL, LANDSCAPE, SQUARE = (1080, 1920), (1920, 1080), (1080, 1080)
SIZES = [VERTICAL, LANDSCAPE, SQUARE]
FLAT = {"decor": {"style": "flat"}}
ATLAS = PackagedAtlas()
ROUTE = [[-74.08, 4.6], [-74.45, 4.81], [-74.88, 5.45], [-74.6, 5.9], [-75.3, 6.13], [-75.57, 6.27]]
FILES = {"ride.json": json.dumps({"type": "LineString", "coordinates": ROUTE}),
         "two.json": json.dumps({"type": "MultiLineString", "coordinates": [[[0, 0], [1, 0]], [[3, 0], [4, 0]]]})}
TRIP = {"from": "Madrid", "to": "Lima", "title": "Straight over the ocean"}
SHORT = {"from": "Bogotá", "to": "Medellín"}
LIST = {"places": "Madrid; Paris; Rome; Berlin; London", "title": "Five capitals in ten days"}
LAND = {"highlight": "Colombia", "title": "Two seas", "label": "51 million people"}
ROAD = {"route": "ride.json", "from": "Home", "to": "The beach"}
CASES = {"trip": TRIP, "short": SHORT, "list": LIST, "land": LAND, "road": ROAD, "one": {"places": "Cusco", "title": "The capital of the Incas"},
         "pacific": {"from": "Tokyo", "to": "Los Angeles", "title": "Across the Pacific", "kicker": "Trips", "source": "Source: example"},
         "caption": {"from": "Quito", "to": "New York", "caption": "Almost six hours of flight"},
         "stops": {"from": "Madrid", "to": "Bogotá", "via": "Lima; Quito", "title": "Three flights"},
         "pole": {"places": "Ushuaia@-54.8,-68.3; Base@-90,0", "title": "To the south pole"}}


def scene(size=VERTICAL, theme=None, language="en", **spec):
    return make_scene({"template": "map", **spec}, Stage(*size, build_theme(theme), language=language, read=FILES.get, atlas=ATLAS.load))


def probe(s, t, wordless=False):
    cv = ProbeCanvas(s.st.W, s.st.H, s.st.measure)
    if wordless:
        cv.wordless = True
    s.draw(cv, t)
    return cv


def said(s, t):
    return " · ".join(w for w, _ in probe(s, t).text_boxes)


def share(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0) / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


# ── what is read ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("theme", [None, FLAT])
@pytest.mark.parametrize("case", CASES)
def test_at_the_end_all_is_read_and_nothing_covers_a_name(size, theme, case):
    s = scene(size, theme, **CASES[case])
    assert isinstance(s, FlatMap if theme else Map) and not s.warnings()
    view, (x0, y0, x1, y1) = s._at(s.dur), s.st.safe
    names = [(p, s._name_box(view, p)) for p in s.pins if p.name]
    for p, b in names:
        assert p.rows and p.name in said(s, s.dur - 0.05).replace(" · ", " ")
        assert b[0] >= x0 - 1 and b[1] >= y0 - 1 and b[2] <= x1 + 1 and b[3] <= min(y1, s.under) + 1, (p.name, b)
        assert not s.card or share(b, s.card) == 0
        assert not any(share(b, o) > 0 for q, o in names if q is not p)
        assert not any(share(b, s._pin_box(view, q)) > 0.05 for q in s.pins if q is not p)
    boxes = probe(s, s.dur - 0.05).text_boxes
    for i, (wa, a) in enumerate(boxes):
        for wb, b in boxes[i + 1:]:
            assert min(a[2], b[2]) - max(a[0], b[0]) < 6 or min(a[3], b[3]) - max(a[1], b[1]) < 0.3 * min(a[3] - a[1], b[3] - b[1]), (wa, wb)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", ["trip", "short", "pacific", "road"])
def test_the_whole_way_is_in_the_last_picture(size, case):
    s = scene(size, **CASES[case])
    view, (x0, y0, x1, y1) = s._at(s.dur), s.area
    way = np.array([view.one(*s._on_way(k / 40))[:2] for k in range(41)])
    assert way[:, 0].min() > x0 and way[:, 0].max() < x1 and way[:, 1].min() > y0 and way[:, 1].max() < y1


@pytest.mark.parametrize("size", SIZES)
def test_the_marker_is_in_the_picture_all_the_way(size):
    s = scene(size, **TRIP)
    for k in range(60):
        x, y = s.traveler(s.arrives * k / 60)
        assert 0.03 * s.st.W < x < 0.97 * s.st.W and 0.05 * s.st.H < y < 0.95 * s.st.H, k


@pytest.mark.parametrize("case", ["trip", "short", "one", "land", "list"])
def test_the_camera_moves_at_the_cut_never_jumps_and_ends_at_rest_or_almost(case):
    s = scene(**CASES[case])
    spot = s._raised(s.last[0] + 1.0, s.last[1], 0.0)
    at = np.array([s._at(k / 60).one(*spot)[:2] for k in range(int(s.dur * 60))])
    speed = np.diff(at, axis=0)
    assert np.abs(np.diff(speed, axis=0)).max() < 6                          # pixels a frame, from one to the next
    assert np.abs(speed[0]).max() > 0.2 and np.abs(speed[-1]).max() < (0.01 if s.ends else 0.06)     # (what is not a trip goes on, slowly)


# ── the distance ─────────────────────────────────────────────────────────────
def test_what_was_measured_says_that_it_is_a_straight_line():
    text = said(scene(**TRIP), 4.9)
    assert "≈ 9,510 km" in text and "in a straight line" in text
    text = said(scene(language="es", **TRIP), 4.9)
    assert "≈ 9.510 km" in text and "en línea recta" in text
    assert "≈ 5,910 mi" in said(scene(unit="miles", **TRIP), 4.9)


def test_the_counter_goes_with_the_marker():
    s = scene(**TRIP)
    seen = [float(re.search(r"≈ ([\d,]+) km", said(s, t))[1].replace(",", "")) for t in (0.0, 1.0, 1.95, 3.0, s.arrives, 4.9)]
    assert seen == sorted(seen) and seen[0] == 0 and seen[-1] == seen[-2] == 9510
    assert seen[2] == pytest.approx(9510 * s._gone(1.95), rel=0.01)
    a, b = s._on_way(0.0), s._on_way(1.0)
    assert (a[0], a[2]) == pytest.approx(s.pins[0].spot, abs=1e-6) and (b[0], b[2]) == pytest.approx(s.pins[1].spot, abs=1e-6)


def test_a_route_is_measured_along_its_line_and_is_drawn_whole():
    s = scene(**ROAD)
    long = geo.along(ROUTE)[-1]
    assert s.long_km == pytest.approx(long) and long > 1.2 * geo.haversine(ROUTE[0], ROUTE[-1])
    text = said(s, 4.9)
    assert f"≈ {long:.0f} km" in text and "along the route" in text and "straight" not in text and "Home" in text and "The beach" in text
    view = s._at(4.9)
    drawn = np.array([p for line in s._line(view, 0.0, 1.0) for p in line])
    for at in ROUTE:
        x, z = s._spot(at)
        assert np.hypot(*(drawn - view.one(x, s.floor, z)[:2]).T).min() < 0.5


def test_a_route_in_two_pieces_does_not_count_the_gap():
    s = scene(route="two.json")
    assert s.long_km == pytest.approx(2 * 111.195, rel=1e-3) and "2 separate pieces" in s.warnings()[0]
    assert s._on_way(0.49)[0] < s._spot((1, 0))[0] < s._spot((3, 0))[0] < s._on_way(0.51)[0]


def test_a_given_distance_is_shown_as_it_is_written():
    text = said(scene(distance="415", unit="km", label="by road", **SHORT), 4.9)
    assert "415 km" in text and "≈" not in text and "straight" not in text and "by road" in text
    for none in (False, "no"):
        assert "km" not in said(scene(distance=none, **SHORT), 4.9)
    assert "km" not in said(scene(**{"from": "Peru", "to": "Madrid"}), 4.9)          # from where in Peru?


# ── what rises, what lands ───────────────────────────────────────────────────
def test_a_country_rises_out_of_the_board_and_its_figure_counts():
    s = scene(**LAND)
    assert "51" in said(s, 4.9) and "million people" in said(s, 4.9) and "51" not in said(s, 0.0)
    view, edge = s._at(4.9), np.concatenate(s.plate)
    assert view.one(0, s.floor + s.tallest, 0)[1] < view.one(0, s.floor, 0)[1] - 8
    on = view(np.stack([edge[:, 0], np.full(len(edge), s.floor), edge[:, 1]], axis=1))
    assert np.ptp(on[:, 0]) > 0.4 * 1080 or np.ptp(on[:, 1]) > 0.28 * 1920


def test_far_islands_do_not_make_the_country_small():
    s = scene(highlight="United States")
    west, east = (s._at(4.9).one(s._spot(p)[0], 0, s._spot(p)[1])[0] for p in ((-124, 41), (-68, 45)))
    assert east - west > 0.6 * 1080


def test_the_pins_land_when_they_are_said():
    s = scene(times="1, 2, 3, 3.5, 4", **LIST)
    assert [p.lands for p in s.pins] == [1, 2, 3, 3.5, 4]
    assert "Madrid" not in said(s, 0.8) and "Madrid" in said(s, 1.6) and "Paris" not in said(s, 1.6) and "London" in said(s, 4.9)
    s = scene(times="1, 2.5", **TRIP)
    assert (s.leaves, s.arrives) == (1.0, 2.5) and s._gone(1.0) == 0 and s._gone(2.5) == 1 and "Lima" not in said(s, 2.3).split(" · ")


def test_a_trip_goes_through_its_stops_and_touches_the_ground_in_each_one():
    s = scene(via="Lima; Quito", dur=6, **{"from": "Madrid", "to": "Bogotá"})
    assert [p.name for p in s.pins] == ["Madrid", "Bogotá", "Lima", "Quito"] and len(s.ways) == 1
    lima, quito = s.pins[2:]
    assert s.leaves < lima.lands < quito.lands < s.arrives
    for p in (lima, quito):
        x, y, z = s._on_way(s._gone(p.lands))
        assert math.dist((x, z), p.spot) < 0.05 and y - s.floor < 0.05
    assert max(s._air(u) for u in np.linspace(0, 1, 50)) > 0.2
    legs = [geo.haversine(a.at, b.at) for a, b in ((s.pins[0], lima), (lima, quito), (quito, s.pins[1]))]
    assert s.amount.value == pytest.approx(sum(legs), rel=0.01)


@pytest.mark.parametrize("dur", [0.8, 1.6, 2.7])
def test_a_short_graphic_is_drawn_too(dur):
    for spec in CASES.values():
        s = scene(dur=dur, **spec)
        assert s.settle <= dur and all(probe(s, t).shapes for t in (0.0, dur / 2, dur - 0.03))


def test_eight_places_and_zoom():
    s = scene(places="Bogotá; Medellín; Cali; Barranquilla; Cartagena, Colombia; Bucaramanga; Pereira; Santa Marta")
    assert sum(bool(p.rows) for p in s.pins) >= 7
    far, usual, near = (scene(places="Lima", zoom=z).last[2] for z in (0.5, 1, 3))
    assert far > usual > near and scene(zoom=3, **TRIP).last[2] == scene(**TRIP).last[2]


# ── mistakes ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec, message", [
    ({}, "needs a place: 'from' and 'to', 'places', 'route'"),
    ({"from": "Lima"}, "needs both 'from' and 'to'"),
    ({"from": "Lima", "to": "lima"}, "are the same place"),
    ({"from": "Lima", "to": "Córdoba"}, "map', to: there are 4 places called 'Córdoba'.*Córdoba, Spain"),
    ({"places": "Lima", "via": "Quito"}, "'via' has the stops between"),
    ({"from": "Lima", "to": "Quito", "via": "Lima"}, "via: 'Lima' is where the trip already was"),
    ({"from": "Madrid", "to": "Lima", "via": "Quito; Madrid; Cusco"}, "'Madrid' is twice in the trip"),
    ({"from": "Madrid", "to": "Lima", "via": "Quito", "times": "1, 2, 3"}, "the seconds it leaves and arrives"),
    ({"places": "Atlantis"}, "map', places: no place called 'Atlantis'"),
    ({"highlight": "Kyoto Tower"}, "map', highlight: no place called"),
    ({"places": "; ".join(["Lima"] * 9)}, "takes 1 to 8 places, not 9"),
    ({"route": "none.gpx"}, "the route file 'none.gpx' is not there"),
    ({"places": "Lima", "zoom": 90}, "zoom goes from 0.2"),
    ({"from": "Lima", "to": "Quito", "unit": "leagues"}, "can be measured in km or mi, not in 'leagues'"),
    ({"from": "Lima", "to": "Quito", "times": "3, 1"}, "the seconds it leaves and arrives")])
def test_mistakes_say_what_to_write(spec, message):
    with pytest.raises(PlanError, match=message):
        scene(**spec)


def test_its_keys_in_spanish_and_a_misspelled_one():
    keys = [legacy_es.GRAPHIC_KEYS[k] for k in ("desde", "hasta", "lugares", "ruta", "distancia", "unidad", "resaltar", "aumento")]
    assert legacy_es.GRAPHIC_TEMPLATES["mapa"] == "map" and keys == ["from", "to", "places", "route", "distance", "unit", "highlight", "zoom"]
    assert misspelled({"template": "map", "from": "Lima", "to": "Quito", "zoom": 1, "kicker": "x"}) == []
    assert misspelled({"template": "map", "distanse": 1}) == [("distanse", "distance")]
    assert parse_cue('map from="Lima" to="Quito"')["to"] == "Quito"


# ── what the next graphic may use ────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
def test_the_next_picture_can_go_into_the_place_it_came_to(size):
    s = scene(size, **TRIP)
    x0, y0, x1, y1 = s.portal(s.dur)
    fx, fy = s.focus()
    assert 0 <= x0 < x1 <= s.st.W and 0 <= y0 < y1 <= s.st.H and x0 <= fx <= x1 and y0 <= fy <= y1
    assert math.dist(s.traveler(s.arrives - 1e-3), s._at(s.arrives).one(*s._on_way(1.0))[:2]) < 5
    assert math.dist(s.traveler(s.dur), (fx, fy)) < 1


def test_the_plates_go_with_their_words():
    s = scene(**TRIP)
    full, bare = probe(s, 4.9), probe(s, 4.9, wordless=True)
    assert len(full.shapes) > len(bare.shapes) + 2 and not {"Madrid", "Lima"} & {w for w, _ in bare.text_boxes}
    s.figures_stay = True                                                            # the next picture comes in beside it
    assert "≈ 9,510 km" in [w for w, _ in probe(s, 4.9, wordless=True).text_boxes]


# ── the director ─────────────────────────────────────────────────────────────
def words(text):
    return [(w, i * 0.3) for i, w in enumerate(text.split())]


@pytest.mark.parametrize("text, spec", [
    ("Volamos de Bogotá a Medellín en cuarenta minutos.", {"from": "Bogotá", "to": "Medellín"}),
    ("I flew from New York to Los Angeles last week.", {"from": "New York", "to": "Los Angeles"}),
    ("El correo fue desde Río de Janeiro hasta Lima.", {"from": "Río de Janeiro", "to": "Lima"}),
    ("Llegamos a Cusco de noche.", {"places": "Cusco"}), ("Viajé a Japón en marzo.", {"highlight": "Japón"})])
def test_the_director_shows_a_trip_said_word_by_word(text, spec):
    assert map_for(words(text), ATLAS.load) == {"template": "map", **spec}


@pytest.mark.parametrize("text", [
    "No hay vuelos de Madrid a Lima.", "¿Cuánto hay de Madrid a Lima?", "Is it far from Madrid to Lima?", "Si vas de Madrid a Lima, lleva abrigo.",
    "Maybe we went from Madrid to Lima.", "It isn't from Madrid to Lima.", "Dicen que fue de Madrid a Lima.", "We could fly from Madrid to Lima.",
    "Trabajo de Lunes a Viernes.", "from A to B", "de madrid a lima", "Fuimos de Santiago a Lima.", "Un beso de Sofía a Florencia, con amor.",
    "He went from Tokyo to Los Angeles Lakers games.", "Llegó a Casa.", "Vive en Madrid, a Lima lo mandan."])
def test_the_director_shows_no_map_on_any_doubt(text):
    assert map_for(words(text), ATLAS.load) is None


def test_the_atlas_is_not_read_for_a_sentence_without_a_trip():
    def never():
        raise AssertionError("read")
    assert map_for(words("Your phone keeps twenty apps in memory."), never) is None


def test_a_trip_in_the_directors_plan():
    text = "We went from Madrid to Lima in the slowest plane that there was in the airport"
    plan = {"sentences": [{"n": 1, "text": "x", "words": words("This is how we spent the whole month of July."), "source": 0, "start": 0.0, "end": 3.0},
                          {"n": 2, "text": text, "words": [(w, 3 + t) for w, t in words(text)], "source": 0, "start": 3.0, "end": 9.0},
                          {"n": 3, "text": "Bye.", "words": [("Bye.", 9.2)], "source": 0, "start": 9.2, "end": 10.0}]}
    maps = [c for c in director.propose(plan, {}, places=ATLAS.load) if c.get("template") == "map"]
    assert [(c["from"], c["to"], c["type"]) for c in maps] == [("Madrid", "Lima", "graphic")]
    for cfg, places in (({"script": {"auto_map": False}}, ATLAS.load), ({}, None)):
        assert "map" not in [c.get("template") for c in director.propose(plan, cfg, places=places)]


def test_a_distance_said_with_the_trip_goes_on_the_map_and_any_other_figure_wins():
    opts = {**director.DEFAULTS, "places": ATLAS.load}
    far = {"text": "", "words": words("From Madrid to Lima there are 9500 kilometers"), "start": 0}
    assert director.card(far, opts=opts) == {"template": "map", "from": "Madrid", "to": "Lima", "distance": "9500", "unit": "km"}
    price = {"text": "", "words": words("From Madrid to Lima it costs 700 euros"), "start": 0}
    assert director.card(price, opts=opts)["template"] == "number"


# ── drawn ────────────────────────────────────────────────────────────────────
def test_a_page_is_drawn_once_and_laid_where_it_is_asked():
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
    from social_video_editor.domain.graphics.paths import rect

    r, times = SkiaGraphicRenderer(atlas=ATLAS), []
    cv = r._canvas(r.stage(200, 200, build_theme(None)))

    def page(c):
        times.append(1)
        c.fill(rect(0, 0, 400, 400), "#FF0000")
        c.fill(rect(200, 0, 200, 400), "#0000FF")
    for x in (0, 50):                                                                # half as large, then moved to the right
        cv.begin()
        cv.page("k", 400, 400, [(x, 0), (x + 100, 0), (x + 100, 100), (x, 100)], page)
        rgb = cv.rgb()
        assert rgb[50, x + 25].tolist() == [255, 0, 0] and rgb[50, x + 75].tolist() == [0, 0, 255] and rgb[150, x + 25].max() < 60
        edge = rgb[50, x + 45:x + 55].astype(int)
        assert abs(int((edge[:, 0] > 127).sum()) - 5) <= 1                           # the line between them is where it has to be
    assert len(times) == 1


def test_a_country_is_seen_in_its_color_and_its_stills_draw_the_ground_once():
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    r = SkiaGraphicRenderer(atlas=ATLAS)
    s = make_scene({"template": "map", "highlight": "Colombia", "color": "#FF2200", "title": "Colombia"}, r.stage(270, 480, build_theme(None)))
    drawn, s._draw_page = [], (lambda f: lambda cv: (drawn.append(1), f(cv)))(s._draw_page)
    pictures = [r.still(s, t) for t in (0.0, 2.0, 4.9)]
    assert len(drawn) == 1
    view = s._at(4.9)
    x, y = view.one(*[(a, s.floor + s.tallest, b) for a, b in [s._spot((-73.0, 4.0))]][0])[:2]
    red, green, blue = pictures[-1][int(y), int(x)].astype(int)
    assert red > 170 and red > green + 80 and red > blue + 80
    sea = pictures[-1][tuple(int(v) for v in view.one(*[(a, 0.0, b) for a, b in [s._spot((-80.5, 3.0))]][0])[1::-1])].astype(int)
    assert sea[2] > sea[0] + 30


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", ["trip", "short", "pacific", "road"])
def test_no_name_rests_on_the_way(size, case):
    s = scene(size, **CASES[case])
    view = s._at(s.dur)
    way = np.array([view.one(*s._on_way(k / 200))[:2] for k in range(201)])
    for p in s.pins:
        x0, y0, x1, y1 = s._name_box(view, p)
        assert not ((way[:, 0] > x0) & (way[:, 0] < x1) & (way[:, 1] > y0) & (way[:, 1] < y1)).any(), p.name


@pytest.mark.parametrize("style", ["solid", "flat"])
def test_no_footage_goes_behind_a_map(style):
    theme = build_theme({"decor": {"style": "flat"}} if style == "flat" else None)
    st = Stage(1080, 1920, theme, language="es", atlas=PackagedAtlas().load)
    assert not make_scene({"template": "map", "places": "Cusco"}, st).takes_footage()


def test_a_stop_can_say_its_country():
    s = scene(via="Lima, Peru", **{"from": "Madrid", "to": "Bogotá"})
    assert [p.name for p in s.pins] == ["Madrid", "Bogotá", "Lima"] and s.amount and s.note == "in straight legs"
