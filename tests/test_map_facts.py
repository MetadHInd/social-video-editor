"""What a `map` says has to be true: names of the table, distances, trips that did not happen, and what is seen of it."""
from __future__ import annotations

import json
import time
import zipfile

import numpy as np
import pytest

from social_video_editor.adapters.files.atlas import PackagedAtlas
from social_video_editor.domain import director, geo
from social_video_editor.domain.graphics import Stage, build_theme, make_scene
from social_video_editor.domain.graphics.colors import contrast, to_oklab
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.models import PlanError, UserError
from social_video_editor.domain.trips import map_for

VERTICAL, LANDSCAPE, SQUARE = (1080, 1920), (1920, 1080), (1080, 1080)
SIZES = [VERTICAL, LANDSCAPE, SQUARE]
ATLAS = PackagedAtlas()
FILES: dict[str, str] = {}
DARK_PAPER = {"colors": {"bg": "#A9C6F5", "ink": "#F4EFE2", "paper": "#1C1B20", "accent": "#1F5FE0", "accent2": "#D9A441", "muted": "#8A8A8A",
                         "ghost_a": "#C9DCF7", "ghost_b": "#E8E2D0"}}


def scene(size=VERTICAL, theme=None, language="es", **spec):
    return make_scene({"template": "map", **spec}, Stage(*size, build_theme(theme), language=language, read=FILES.get, atlas=ATLAS.load))


def probe(s, t):
    cv = ProbeCanvas(s.st.W, s.st.H, s.st.measure)
    s.draw(cv, t)
    return cv


def said(s, t):
    return " · ".join(w for w, _ in probe(s, t).text_boxes)


def words(text):
    return [(w, i * 0.3) for i, w in enumerate(text.split())]


def card(text):
    return director.card({"text": text, "words": words(text), "start": 0}, opts={**director.DEFAULTS, "places": ATLAS.load})


# ── the names of the table ───────────────────────────────────────────────────
@pytest.mark.parametrize("text, code, es, en", [
    ("Hail", "SAU", "Hail", "Hail"), ("Mazatlán", "MEX", "Mazatlán", "Mazatlán"), ("Cuttack", "IND", "Cuttack", "Cuttack"),
    ("Maradi, Niger, city", "NER", "Maradi", "Maradi"), ("Niamey, Niger, city", "NER", "Niamey", "Niamey"),
    ("Puerto Plata", "DOM", "Puerto Plata", "Puerto Plata"), ("Tampico", "MEX", "Tampico", "Tampico"),
    ("Juárez", "MEX", "Ciudad Juárez", "Ciudad Juárez"), ("Florence", "ITA", "Florencia", "Florence"), ("Mansoura", "EGY", "Mansura", "Mansoura"),
    ("Jubail", "SAU", "Jubail", "Jubail"), ("Jingmen", "CHN", "Jingmen", "Jingmen"), ("Tianmen", "CHN", "Tianmen", "Tianmen"),
    ("Bhuj", "IND", "Bhuj", "Bhuj"), ("Natal", "BRA", "Natal", "Natal"), ("Bandar Lampung", "IDN", "Bandar Lampung", "Bandar Lampung"),
    ("New York City", "USA", "Nueva York", "New York"), ("Hovedstaden", "DNK", "Región Capital", "Capital Region"),
    ("Sikasso, Mali, region", "MLI", "Sikasso", "Sikasso"), ("Prizren, Kosovo, region", "KOS", "Prizren", "Prizren"),
    ("Bocas del Toro, Panama, region", "PAN", "Bocas del Toro", "Bocas del Toro"), ("Spratly Islands", "PGA", "Islas Spratly", "Spratly Islands")])
def test_each_name_is_of_its_place(text, code, es, en):
    p = ATLAS.load().find(text, "en", "here")
    assert (ATLAS.load().country_a3[p.country], p.es, p.en) == (code, es, en)


def test_no_city_is_called_like_a_country_nor_like_another_that_is_far_away():
    a = ATLAS.load()
    lands = {geo.plain(n) for names in (a.country_es, a.country_en) for n in names}
    local = {}
    for i, n in enumerate(a._city_name):
        local.setdefault(geo.plain(n), []).append(i)
    exonyms = {"Florencia", "Trípoli", "Tripoli", "Cantón"}
    for i, own in enumerate(a._city_name):
        for said_ in {a.city_es[i], a.city_en[i]}:
            assert "governorate" not in said_.lower() and "county" not in said_.lower()
            if geo.plain(said_) == geo.plain(own) or said_ in exonyms:
                continue
            assert a._data["city_capital"][i] or own == "Macau" or geo.plain(said_) not in lands, (own, said_)
            assert all(geo.haversine(a.city_at[i], a.city_at[j]) < 50 for j in local.get(geo.plain(said_), []) if j != i), (own, said_)


@pytest.mark.parametrize("wreck", ["cut", "text", "key", "about"])
def test_map_data_that_is_damaged_says_what_to_do(tmp_path, wreck):
    from importlib.resources import files
    good = (files("social_video_editor") / "data" / "atlas" / "world.npz").read_bytes()
    path = tmp_path / "world.npz"
    path.write_bytes(good[:len(good) // 2] if wreck == "cut" else b"PK\x03\x04 nothing" if wreck == "text" else good)
    if wreck in ("key", "about"):
        with zipfile.ZipFile(path) as z:
            kept = {n: z.read(n) for n in z.namelist() if n != ("levels.npy" if wreck == "key" else "about.npy")}
        with zipfile.ZipFile(path, "w") as z:
            for n, b in kept.items():
                z.writestr(n, b)
    with pytest.raises(UserError, match="install the package again"):
        PackagedAtlas(path).load()
    path.write_bytes(b"")
    with pytest.raises(UserError, match="install the package again"):
        PackagedAtlas(path).load()


# ── the distance of the trip ─────────────────────────────────────────────────
@pytest.mark.parametrize("text, figure", [
    ("From Madrid to Lima there are 9500 kilometers", "9500"), ("De Madrid a Lima son 9500 kilómetros de vuelo", "9500"),
    ("We flew 9500 kilometers from Madrid to Lima", "9500"), ("De Bogotá a Medellín hay 415 km por carretera", "415")])
def test_a_distance_said_as_such_goes_on_the_map(text, figure):
    got = card(text)
    assert got["template"] == "map" and (got["distance"], got["unit"]) == (figure, "km")


@pytest.mark.parametrize("text", [
    "De Madrid a Lima pagué 9500 millas", "De Madrid a Lima acumulé 9500 millas", "De Lima a Quito compré 2000 millas",
    "De Bogotá a Medellín ahorré 500 kilómetros",
    "The plane goes from Madrid to Lima at 900 kilometers per hour", "De Madrid a Lima el avión va a 900 km por hora",
    "De Bogotá a Medellín el avión sube a 11 km de altura", "From Bogotá to Medellín we stopped after 200 miles",
    "De Bogotá a Medellín gasté 300 km de datos", "From Madrid to Lima there are 90 kilometers", "Every 100 km from Madrid to Lima there is an island",
    "De Bogotá a Medellín hay 90 kilómetros de túneles"])
def test_any_other_figure_in_kilometers_keeps_its_card(text):
    got = card(text)
    assert got["template"] == "number" and "distance" not in got


def test_a_trip_with_only_its_end_keeps_the_figure():
    got = card("We traveled to Cusco and walked 20 kilometers")
    assert got["template"] == "number" and got["value"] == "20"


@pytest.mark.parametrize("label", ["1492 año del viaje", "2026 World Cup", "1999"])
def test_a_year_is_not_a_quantity_that_counts(label):
    s = scene(highlight="España", title="x", label=label)
    assert s.amount is None and label in said(s, 0.6)
    assert scene(highlight="España", label="51 millones de habitantes").amount.value == 51
    assert scene(highlight="España", label="1.500 habitantes").amount.value == 1500


# ── trips that are not one ───────────────────────────────────────────────────
@pytest.mark.parametrize("text", [
    "A letter from Jordan to London", "The pass went from Jordan to London.", "Una carta de Jordan a London", "They cancelled the flight from Madrid to Lima.", "Cancelaron el vuelo de Madrid a Lima.",
    "Dejaron de volar de Madrid a Lima.", "I dreamed of a trip from Madrid to Lima.", "Soñé con un viaje de Madrid a Lima.", "From Paris to Berlin is a movie.",
    "De Madrid a Lima es una película.", "Perdí el vuelo de Madrid a Lima.", "We flew from Madrid to Lima to Madrid.", "We flew from Madrid to Lima via Nowhereville."])
def test_no_map_for_what_was_not_a_trip(text):
    assert map_for(words(text), ATLAS.load) is None


@pytest.mark.parametrize("text", ["We went from Paris to London.", "We all went from Paris to London.", "My family went from Paris to London."])
def test_somebody_who_went_makes_a_trip_of_names_that_people_have_too(text):
    assert map_for(words(text), ATLAS.load) == {"template": "map", "from": "Paris", "to": "London"}


@pytest.mark.parametrize("text, stops", [
    ("We flew from Madrid to Lima to Quito.", "Madrid; Lima; Quito"), ("Volamos de Madrid a Lima y luego a Quito.", "Madrid; Lima; Quito"),
    ("We went from Paris to Berlin, then to Prague and then to Vienna.", "Paris; Berlin; Prague; Vienna")])
def test_a_trip_with_more_stops_shows_them_all(text, stops):
    first, *between, last = stops.split("; ")
    assert map_for(words(text), ATLAS.load) == {"template": "map", "from": first, "to": last, "via": "; ".join(between)}


# ── what the user writes ─────────────────────────────────────────────────────
@pytest.mark.parametrize("text", [
    '{"type":"FeatureCollection","features":5}', '{"type":"FeatureCollection","features":[3]}', '{"type":"Feature","geometry":[1]}',
    '{"type":"GeometryCollection","geometries":{"a":1}}', '{"type":"LineString","coordinates":7}', '{"type":"LineString","coordinates":{"a":1}}',
    '{"type":"MultiLineString","coordinates":[4,5]}', '{"type":"MultiLineString","coordinates":3}', '{"type":"LineString","coordinates":"abcd"}',
    '{"type":["LineString"],"coordinates":[[0,0],[1,1]]}', '{"type":"LineString","coordinates":[[1' + "0" * 400 + ',0],[1,1]]}',
    '{"type":"LineString","coordinates":[["1","2"],{"0":1}]}', '{"type":"LineString","coordinates":[[true,false],[1,1]]}'])
def test_a_route_that_is_not_well_made_says_so(text):
    with pytest.raises(PlanError, match="the route 'r.json'"):
        geo.read_route(text, "r.json")


def test_a_route_in_many_pieces_is_joined_fast():
    n = 40_000
    text = json.dumps({"type": "MultiLineString", "coordinates": [[[k * 1e-4, 0], [(k + 1) * 1e-4, 0]] for k in range(n)]})
    since = time.process_time()
    got = geo.read_route(text, "r.json")
    assert len(got) == 1 and len(got[0]) == n + 1 and time.process_time() - since < 4


def test_places_almost_on_the_same_spot_are_one_pin_that_is_seen():
    s = scene(places="Home@4.65,-74.05; Shop@4.65002,-74.05001", times="1, 2")
    assert [p.name for p in s.pins] == ["Home / Shop"]
    assert len(scene(places="Lima; Lima; Quito").pins) == 2
    for some in ("Home@4.65,-74.05; Shop@4.656,-74.05", "A@4.65,-74.05; B@4.66,-74.06; C@4.655,-74.05"):
        for size in SIZES:
            s = scene(size, places=some)
            x0, y0, x1, y1 = s.area
            for p in s.pins:
                a, b, c, d = s._pin_box(s._at(s.dur), p)
                assert x0 <= a and y0 <= b and c <= x1 and d <= y1 + 1, (size, p.name)


def test_a_name_is_written_as_the_user_says_it():
    assert scene(places="taiwán").pins[0].name == "Taiwán" and scene(places="cusco; lima").pins[0].name == "Cusco"
    assert scene(highlight="taiwán").named == "Taiwán" and scene(places="usa").pins[0].name == "USA"


def test_two_countries_in_a_list_are_two_places():
    assert [p.name for p in scene(places="Luxemburgo, Bélgica").pins] == ["Luxemburgo", "Bélgica"]
    for one in ("Granada, España", "Cusco, Perú", "Georgia, Estados Unidos"):
        assert len(scene(places=one).pins) == 1


def test_a_trip_of_a_few_steps_is_too_short():
    with pytest.raises(PlanError, match="too short"):
        scene(**{"from": "Home@4.65,-74.05", "to": "Shop@4.652,-74.05"})
    with pytest.raises(PlanError, match="the same place"):
        scene(**{"from": "Lima", "to": "lima"})


# ── what is seen ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("spec", [{"highlight": "Colombia", "title": "Un país con dos mares", "label": "51 millones de habitantes"}, {"highlight": "Rusia"},
                                  {"highlight": "San Marino", "title": "Uno de los más chicos"}])
def test_the_source_has_a_plate_under_it(size, spec):
    s = scene(size, source="Fuente: dato de ejemplo", **spec)
    paper, cv = s.st.theme["colors"]["paper"], probe(s, 4.9)
    text, box = next((w, b) for w, b in cv.text_boxes if w.startswith("Fuente"))
    assert any(a <= box[0] and b <= box[1] + 2 and c >= box[2] and d >= box[3] - 2 for a, b, c, d in s.papers), text
    assert contrast(s.source_ink, paper) >= 4.5


@pytest.mark.parametrize("size", SIZES)
def test_the_country_that_rises_is_named_unless_the_words_do(size):
    assert "Rusia" in said(scene(size, highlight="Rusia", title="El país más grande"), 4.9)
    for spec in ({"title": "Rusia, el más grande"}, {"label": "17 millones de km² tiene Rusia"}, {"title": "The size of Russia"}):
        s = scene(size, highlight="Rusia", **spec)
        assert not s.name_plate and said(s, 4.9).count("Rusia") <= 1
    assert "Rusia" in said(scene(size, highlight="Rusia", title="Prusia y más"), 4.9)
    s = scene(size, highlight="Colombia", label="51 millones de habitantes")
    x0, y0, x1, y1 = s.name_plate
    assert s.st.safe[0] <= x0 and x1 <= s.st.safe[2] and y1 <= s.card[1] or x0 >= s.card[2]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", ["San Marino", "Vaticano", "Mónaco", "Andorra", "Malta"])
def test_a_tiny_country_is_seen_where_it_is(size, name):
    s = scene(size, highlight=name)
    across = [np.ptp([s._at(t).ground(x, s.st.H / 2)[0] for x in (0, s.st.W)]) * s.km for t in (0.0, 4.9)]
    assert across[0] > 150 and across[0] > 1.5 * across[1]
    if s.plate:
        on = s._at(4.9)(np.stack([np.concatenate(s.plate)[:, 0], np.zeros(sum(map(len, s.plate))), np.concatenate(s.plate)[:, 1]], axis=1))
        assert max(np.ptp(on[:, 0]), np.ptp(on[:, 1])) > 0.16 * min(size)
    else:
        assert [p.name for p in s.pins] == [name]


@pytest.mark.parametrize("spec", [{"highlight": "Colombia", "label": "51 millones de habitantes"}, {"places": "Cusco"},
                                  {"places": "Madrid; París; Roma; Berlín; Londres"}])
def test_it_never_freezes_before_the_cut(spec):
    s = scene(**spec)
    size = [s._at(t).cam.distance for t in np.linspace(2.7, 5.0, 24)]
    assert 0.025 < size[0] / size[-1] - 1 < 0.05 and (np.diff(size) < 0).all()
    assert s.frame_state(4.0)[0] != s.frame_state(4.5)[0] and s.entrance <= 2.8
    before, late = (len(probe(s, t).shapes) for t in (2.75, 3.3))
    assert late > before                                                              # something else is drawn: the light that goes along
    if spec.get("label"):
        assert s._figure(s._share(1.6)) != s._figure(1.0) and s._figure(s._share(2.3)) == s._figure(1.0)


@pytest.mark.parametrize("theme", [None, DARK_PAPER, {"colors": {"paper": "#1C1B20", "ink": "#F4EFE2"}}])
def test_the_land_is_never_the_darkest_of_the_theme(theme):
    s = scene(theme=theme, highlight="Colombia")
    c = s.st.theme["colors"]
    light = max((c["paper"], c["ink"]), key=lambda x: to_oklab(x)[0])
    assert abs(to_oklab(s.land)[0] - to_oklab(light)[0]) < abs(to_oklab(s.land)[0] - min(to_oklab(c["paper"])[0], to_oklab(c["ink"])[0]))


@pytest.mark.parametrize("size", SIZES)
def test_a_short_trip_has_land_around_it(size):
    s = scene(size, **{"from": "Bogotá", "to": "Soacha@4.5794,-74.2168"})
    view = s._at(5.0)
    across = np.ptp([view.ground(x, (s.area[1] + s.area[3]) / 2)[0] for x in (0, s.st.W)]) * s.km
    assert across > 35 and not s.subjects                                            # (the region would fill the frame: it is left in its color)
    assert "Bogotá" in said(s, 4.9) and "Soacha" in said(s, 4.9)


def test_the_haze_of_a_wide_frame_ends_beside_the_words():
    s, seen = scene(LANDSCAPE, places="Madrid; París; Roma", title="Tres capitales"), []

    class Haze(ProbeCanvas):
        def fill_linear(self, path, a, b, stops, *rest, **more):
            seen.append((b[0], max(x[2] for x in stops)))
    s._haze(Haze(1920, 1080, s.st.measure))
    assert seen[0][0] <= s.words_right + s.st.px(41) and seen[0][1] <= 0.75


def test_the_pin_that_falls_is_over_the_names():
    s = scene(places="Ciudad de México; Bogotá", times="0.3, 1.5", title="Dos")
    order = []
    s._draw_pin = lambda cv, view, p, t: order.append(("pin", p.name))
    s._draw_name = lambda cv, view, p, t: order.append(("name", p.name))
    probe(s, 1.4)
    assert order.index(("pin", "Bogotá")) > order.index(("name", "Ciudad de México")) and order.index(("pin", "Ciudad de México")) < order.index(("name", "Bogotá"))


def test_the_ground_is_drawn_once_when_the_frame_is_too_large_for_the_memory():
    pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    r = SkiaGraphicRenderer(cache_mb=1.0, atlas=ATLAS)                                 # (as 2160×3840 with the usual 256)
    s = make_scene({"template": "map", "highlight": "Colombia"}, r.stage(270, 480, build_theme(None)))
    drawn, s._draw_page = [], (lambda f: lambda cv: (drawn.append(1), f(cv)))(s._draw_page)
    c = r.compositor(s)
    for t in (0.0, 0.5, 1.0, 3.0):
        c.frame(t)
    assert len(drawn) == 1


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", ["Chile", "Vietnam", "San Marino", "Portugal", "Panamá"])
def test_a_name_beside_its_country_does_not_rest_on_another_one(size, name):
    s = scene(size, highlight=name, title="Largo y angosto")
    x0, y0, x1, y1 = s.name_plate
    at = np.array([s.final.ground(x0 + (x1 - x0) * u, y0 + (y1 - y0) * v) for u in np.linspace(0, 1, 9) for v in (0, 0.5, 1)]) * [1, -1] * s.km
    others = s.shapes.on_land(at) & ~s.shapes.within(at, [s.risen.index])
    if name != "San Marino":                                                          # (Italy is all around it)
        assert others.mean() < 0.5
    tip = s.final(np.array([[s.name_tip[0], 0.0, s.name_tip[1]]]))[0]                 # and it points at its own land
    own = np.concatenate(s.plate)
    assert np.hypot(*(own - np.array(s.name_tip)).T).min() < 1e-6 and np.isfinite(tip).all()


@pytest.mark.parametrize("text", ["We flew from Madrid to Lima, Ohio", "Viajamos a Lima, Ohio", "Volamos de Bogotá a Lima y de Lima a Cusco",
                                  "We flew from Madrid to Lima and on to Quito"])
def test_no_map_of_another_place_or_of_half_the_trip(text):
    assert card(text)["template"] != "map"


def test_a_place_said_with_its_country_is_that_one():
    assert card("We flew from Madrid to Lima, Peru")["to"] == "Lima"
    assert card("Viajamos a Lima, Perú")["places"] == "Lima"


@pytest.mark.parametrize("text", ["Tuvimos que renunciar al viaje de Lima a Cusco", "We failed to get from Lima to Cusco, so we flew home"])
def test_a_trip_given_up_has_no_map(text):
    assert map_for(words(text), ATLAS.load) is None
