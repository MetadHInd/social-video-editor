"""The map data and the geography behind the `map` graphic: distances, the projection, names, routes."""
from __future__ import annotations

import json
import math
from importlib.resources import files

import numpy as np
import pytest

from social_video_editor.adapters.files.atlas import PackagedAtlas
from social_video_editor.domain import geo
from social_video_editor.domain.atlas import COUNTRY, REGION, _whole, pieces_of
from social_video_editor.domain.models import PlanError, UserError

MADRID, LIMA, TOKYO, LOS_ANGELES = (-3.70, 40.42), (-77.04, -12.05), (139.69, 35.69), (-118.24, 34.05)


@pytest.fixture(scope="module")
def atlas():
    return PackagedAtlas().load()


# ── on the sphere ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("a, b, km", [(MADRID, LIMA, 9510), (TOKYO, LOS_ANGELES, 8815), ((-74.07, 4.71), (-75.57, 6.24), 238),
                                      ((-0.13, 51.51), (2.35, 48.86), 344), ((0, 90), (0, -90), 20015)])
def test_known_distances(a, b, km):
    assert geo.haversine(a, b) == pytest.approx(km, rel=0.006) and geo.haversine(b, a) == pytest.approx(geo.haversine(a, b))
    way = geo.great_circle(a, b)
    assert geo.along(way)[-1] == pytest.approx(geo.haversine(a, b), rel=1e-3)
    assert way[0] == pytest.approx(a, abs=1e-6) or abs(a[1]) == 90


def test_the_shortest_way_over_the_pacific_does_not_go_round_the_world():
    lons = [p[0] for p in geo.great_circle(TOKYO, LOS_ANGELES)]
    assert not any(-110 < x < 130 for x in lons) and max(lons) > 175 and min(lons) < -175


def test_the_projection_keeps_areas_and_goes_there_and_back():
    flat = geo.Lambert((30, 60))
    for p in [(30, 60), (-150, 80), (179.9, 10), (30, -20), (10, 89.9)]:
        assert flat.back(*flat.one(p)) == pytest.approx(p, abs=1e-6)
    for lon, lat in [(30, 60), (100, 20), (-120, 85), (30, -40)]:        # a small square has the same area wherever it is
        d = 0.05
        xy = flat([(lon - d, lat - d), (lon + d, lat - d), (lon + d, lat + d), (lon - d, lat + d)])
        x, y = xy.T
        area = abs((x * np.roll(y, -1) - np.roll(x, -1) * y).sum()) / 2
        real = (2 * d * math.pi / 180 * geo.EARTH_KM) ** 2 * math.cos(math.radians(lat))
        assert area == pytest.approx(real, rel=2e-3), (lon, lat)
    a, b = (flat([geo.lonlat(v)])[0] for v in (flat.axes[2] * math.cos(0.5) + flat.axes[0] * math.sin(0.5), flat.axes[2]))
    assert b == pytest.approx((0, 0), abs=1e-6) and a[1] == pytest.approx(0, abs=1e-6)


def test_the_middle_of_some_places_holds_them_all():
    center, wide = geo.middle([TOKYO, LOS_ANGELES])
    assert abs(center[0]) > 150 and wide == pytest.approx(geo.haversine(TOKYO, LOS_ANGELES) / 2 / 111.195, rel=0.01)
    center, wide = geo.middle([(0, 0), (180, 0)])                                    # one opposite to the other
    assert wide == pytest.approx(90, abs=1)


# ── the data ─────────────────────────────────────────────────────────────────
def test_the_package_brings_the_data_and_it_is_small():
    path = files("social_video_editor") / "data" / "atlas" / "world.npz"
    assert len(path.read_bytes()) <= 1_000_000


def test_a_varint_is_read_back():
    def written(values):
        out = []
        for v in values:
            z = (v << 1) ^ (v >> 63)
            while z > 127:
                out.append(z & 127 | 128)
                z >>= 7
            out.append(z)
        return np.array(out, np.uint8)
    values = [0, -1, 1, 63, -64, 64, 20000, -90000, 5]
    assert _whole(written(values)).tolist() == values


def test_a_broken_or_newer_file_says_what_to_do(tmp_path):
    bad = tmp_path / "x.npz"
    bad.write_bytes(b"nothing")
    with pytest.raises(UserError, match="install the package again"):
        PackagedAtlas(bad).load()
    with pytest.raises(UserError, match="install the package again"):
        PackagedAtlas(tmp_path / "none.npz").load()
    np.savez(bad, about=np.frombuffer(json.dumps({"format": 99}).encode(), np.uint8))
    with pytest.raises(UserError, match="another version"):
        PackagedAtlas(bad).load()


def area(rings):
    return sum(float((r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]).sum() / 2 + (r[-1, 0] * r[0, 1] - r[0, 0] * r[-1, 1]) / 2) for r in rings)


@pytest.mark.parametrize("name, km2", [("Colombia", 1_141_000), ("Fiji", 18_300), ("Russia", 16_900_000), ("Antarctica", 12_300_000), ("Iceland", 102_000)])
@pytest.mark.parametrize("center", [None, (-160, -20)])
def test_a_country_is_whole_wherever_the_map_is_centered(atlas, name, km2, center):
    """Fiji and Russia cross 180°, Antarctica has the pole inside: their area is the real one."""
    p = atlas.find(name, "en", "x", (COUNTRY,))
    flat = geo.Lambert(center or p.at)
    rings = atlas.lines(flat, 3.0, (-1, -1, 1, 1), only=p).country(p.index)
    assert area(rings) == pytest.approx(km2, rel=0.06)
    assert max(np.linalg.norm(np.diff(r, axis=0), axis=1).max() for r in rings) < 2500          # no line crosses the map


def test_crimea_is_part_of_ukraine(atlas):
    """The region, its cities and what is drawn when a country is lit (docs/ATLAS.md)."""
    ukraine, russia = (atlas.find(n, "en", "x", (COUNTRY,)) for n in ("Ukraine", "Russia"))
    for name in ("Crimea", "Sevastopol"):
        assert atlas.region_country[atlas.find(f"{name}, Ukraine", "en", "x", (REGION,)).index] == ukraine.index
        with pytest.raises(PlanError):
            atlas.find(f"{name}, Russia", "en", "x", (REGION,))
    simferopol = atlas.find("Simferopol, Ukraine", "en", "x")
    flat, box = geo.Lambert(simferopol.at), (-150, -150, 150, 150)
    near = [min((np.linalg.norm(r, axis=1).min() for r in atlas.lines(flat, 1.0, box, only=p).country(p.index) if len(r)), default=9e9) for p in (ukraine, russia)]
    assert near[0] < 60 < 150 < near[1]                          # the coast of Crimea is a border of Ukraine; Russia starts beyond the strait


def test_a_country_around_the_opposite_point_is_what_is_outside_its_line(atlas):
    p = atlas.find("Russia", "en", "x", (COUNTRY,))
    flat = geo.Lambert((-80, -60))                                                    # its opposite point is in Siberia
    lines = atlas.lines(flat, 25.0, (-9000, -9000, 9000, 9000))
    far = flat([(100, 60)])
    assert lines.within(far, [p.index])[0] and not lines.within(flat([(-80, -60)]), [p.index])[0]
    assert area(atlas.lines(flat, 5.0, (-1, -1, 1, 1), only=p).country(p.index)) == pytest.approx(16_900_000, rel=0.12)


def test_land_and_water_and_who_is_where(atlas):
    flat = geo.Lambert((-60, 0))
    lines = atlas.lines(flat, 5.0, (-4000, -4000, 4000, 4000))
    spots = flat([MADRID, LIMA, (-74.07, 4.71), (-40, 10), (-90, -10)])
    assert lines.on_land(spots[1:]).tolist() == [True, True, False, False]
    assert atlas.country_en[lines.holding(*spots[2])] == "Colombia" and lines.holding(*spots[3]) is None


def test_less_detail_is_fewer_points_and_neighbours_still_share_their_border(atlas):
    flat, box = geo.Lambert((10, 47)), (-800, -800, 800, 800)
    fine, coarse = (atlas.lines(flat, km, box) for km in (0.5, 20))
    assert sum(map(len, coarse.pieces.values())) < 0.3 * sum(map(len, fine.pieces.values()))
    ch, at = (atlas.find(n, "en", "x").index for n in ("Switzerland", "Austria"))
    mine = {tuple(np.sort(q[[0, -1]].round(3).ravel())) for q, other in coarse.sides(ch) if other == at}
    theirs = {tuple(np.sort(q[[0, -1]].round(3).ravel())) for q, other in coarse.sides(at) if other == ch}
    assert mine and mine == theirs


# ── names ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text, name, kind", [("Bogota", "Bogotá", "city"), ("MEDELLÍN", "Medellín", "city"), ("Nueva York", "Nueva York", "city"), ("Tokyo", "Tokio", "city"),
                                              ("Cordoba, Spain", "Córdoba", "city"), ("Córdoba, ar", "Córdoba", "city"), ("Georgia, country", "Georgia", "country"),
                                              ("Kansas City, Missouri", "Kansas City", "city"), ("EE. UU.", "Estados Unidos", "country"), ("Cundinamarca", "Cundinamarca", "region")])
def test_a_place_is_found_by_any_of_its_names(atlas, text, name, kind):
    p = atlas.find(text, "es", "x")
    assert p.name("es") == name and p.kind == kind


def test_a_name_of_several_places_lists_them_and_each_option_works(atlas):
    with pytest.raises(PlanError, match="there are 4 places called 'Córdoba'") as e:
        atlas.find("Córdoba", "en", "Graphic 'map', to")
    options = str(e.value).rpartition("these: ")[2].split("; ")
    assert "Córdoba, Spain" in options and len(options) == 4
    assert len({atlas.find(o, "en", "x").index for o in options}) == 4


def test_every_city_can_be_named(atlas):
    """Whatever the message proposes picks exactly one place."""
    for i in range(0, len(atlas.city_es), 7):
        p = atlas.place("city", i)
        same = atlas.called(p.en)
        if len(same) > 1 and p in same:
            assert geo.haversine(atlas.find(atlas.full_name(p, "en"), "en", "x").at, p.at) < 2


def test_a_place_that_is_not_there_says_what_can_be_done(atlas):
    with pytest.raises(PlanError, match=r"no place called 'Bogata'.*Did you mean Bogotá, Colombia.*Name@latitude,longitude"):
        atlas.find("Bogata", "en", "x")
    with pytest.raises(PlanError, match="Did you mean .*Lima, Peru"):
        atlas.find("Lima, France", "en", "x")
    for wrong in ("Home@95,10", "Home@north", "Home@10"):
        with pytest.raises(PlanError, match="is not a point: write Name@latitude,longitude"):
            atlas.find(wrong, "en", "x")
    home = atlas.find("My home @ 4.65, -74.05", "en", "x")
    assert home.at == (-74.05, 4.65) and home.name("en") == "My home"
    assert atlas.find("Antioquia, Colombia", "es", "x", (COUNTRY, REGION)).kind == REGION


def test_a_list_of_places_keeps_its_points_whole():
    assert pieces_of("Lima; Córdoba, Spain; Home@4.6,-74") == ["Lima", "Córdoba, Spain", "Home@4.6,-74"]
    assert pieces_of("Lima, Home@4.6,-74, Quito") == ["Lima", "Home@4.6,-74", "Quito"]
    assert pieces_of(["A", " "]) == ["A"] and pieces_of(None) == []


# ── routes ───────────────────────────────────────────────────────────────────
def gpx(points, tag="trk"):
    pts = "".join(f'<{"trkpt" if tag == "trk" else "rtept"} lat="{la}" lon="{lo}"><ele>3</ele></{"trkpt" if tag == "trk" else "rtept"}>' for lo, la in points)
    body = f"<trk><trkseg>{pts}</trkseg></trk>" if tag == "trk" else f"<rte>{pts}</rte>"
    return f'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">{body}</gpx>'


def test_the_same_line_from_every_kind_of_file():
    line = [(-74.0, 4.6), (-74.5, 5.0), (-75.5, 6.2)]
    string = {"type": "LineString", "coordinates": [[*p, 12.0] for p in line]}
    whole = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}},
                                                       {"type": "Feature", "geometry": {"type": "GeometryCollection", "geometries": [string]}}]}
    for text in (json.dumps(string), json.dumps(whole), "\ufeff" + gpx(line), gpx(line, "rte")):
        assert geo.read_route(text, "a") == [line]
    parts = {"type": "MultiLineString", "coordinates": [line[:2], line[1:], [[0, 0], [1, 1]]]}
    assert geo.read_route(json.dumps(parts), "a") == [line, [(0.0, 0.0), (1.0, 1.0)]]


@pytest.mark.parametrize("text, message", [
    ("hello", "neither GeoJSON nor GPX"), ("[1, 2]", "is not GeoJSON"), ('{"type": "Topology"}', "unknown type 'Topology'"), ("<gpx><trk>", "not a GPX that can be read"),
    ('{"type": "Point", "coordinates": [1, 2]}', "has no line"), ('{"type": "LineString", "coordinates": [[1, 2]]}', "has no line"),
    ('{"type": "LineString", "coordinates": [[4.6, -174], [5, -175]]}', "GeoJSON writes the longitude first"),
    ('{"type": "LineString", "coordinates": [["a", 2], [5, 5]]}', "not a pair of numbers"),
    ('<!DOCTYPE gpx [<!ENTITY a "b">]><gpx/>', "DOCTYPE")])
def test_a_route_that_cannot_be_used_says_why(text, message):
    with pytest.raises(PlanError, match=message):
        geo.read_route(text, "ride.gpx")
