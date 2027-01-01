"""The countries, regions and main cities the `map` graphic knows: finding a place by its name and the shapes to draw.

The data comes from a port (ports.AtlasSource) as an `Atlas`; its format is in docs/ATLAS.md. Borders are those of
Natural Earth, but for Crimea and Sevastopol, which are drawn as part of Ukraine (docs/ATLAS.md).
"""
from __future__ import annotations

import difflib
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from .geo import EARTH_KM, LonLat, Lambert, plain, vectors
from .models import PlanError

CITY, COUNTRY, REGION = "city", "country", "region"
KINDS = {"city": CITY, "ciudad": CITY, "country": COUNTRY, "pais": COUNTRY, "region": REGION, "state": REGION, "estado": REGION,
         "province": REGION, "provincia": REGION, "department": REGION, "departamento": REGION}
KIND_NAMES = {"es": {CITY: "ciudad", COUNTRY: "país", REGION: "región"}, "en": {CITY: "city", COUNTRY: "country", REGION: "region"}}
# other ways people write a country, by its code
ALSO = {"USA": "united states|usa|us|u s a|eeuu|ee uu|estados unidos de america|united states of america", "GBR": "uk|u k|gran bretana|great britain",
        "NLD": "holanda|holland", "CZE": "republica checa|czech republic|chequia", "KOR": "corea del sur|south korea",
        "PRK": "corea del norte|north korea", "ARE": "emiratos arabes|uae", "CIV": "costa de marfil|ivory coast",
        "MMR": "birmania|burma", "CHN": "china", "COD": "congo kinshasa", "COG": "congo brazzaville", "SWZ": "suazilandia|swaziland",
        "TUR": "turquia|turkey", "RUS": "rusia|russia", "DOM": "dominicana", "BIH": "bosnia",
        "NZL": "nueva zelandia", "SAU": "arabia saudi"}
CITIES_ALSO = {("MEX", "ciudad juarez"): "juarez", ("VNM", "ho chi minh city"): "saigon", ("CHN", "beijing"): "peking", ("IND", "tiruchirappalli"): "trichy"}
SHORT = {"usa", "us", "uk", "eeuu", "uae"}                       # written in capitals
Box = tuple[float, float, float, float]
_COORDS = r"[-+]?\d+(?:\.\d+)?\s*,\s*[-+]?\d+(?:\.\d+)?"


@dataclass(frozen=True)
class Place:
    """Something the atlas knows, or a point the user wrote (`kind` ""). country, region: their numbers in the atlas, or -1."""

    kind: str
    index: int
    es: str
    en: str
    at: LonLat
    country: int = -1
    region: int = -1

    def name(self, language: str) -> str:
        return self.es if language == "es" else self.en


def _rows(blob: np.ndarray) -> list[str]:
    return bytes(blob).decode("utf-8").split("\n")


def _whole(blob: np.ndarray) -> np.ndarray:
    """The numbers of a varint stream: 7 bits a byte, the lowest first, zigzag."""
    b = np.asarray(blob, np.uint8)
    last = np.flatnonzero(b < 128)
    first = np.concatenate([[0], last[:-1] + 1])
    place = np.arange(len(b)) - np.repeat(first, last - first + 1)
    z = np.add.reduceat((b & 127).astype(np.int64) << (7 * place), first)
    return (z >> 1) ^ -(z & 1)


class Atlas:
    """The data of the file (docs/ATLAS.md), read once."""

    def __init__(self, data: dict[str, np.ndarray], about: dict):
        self.about = about
        self.grid, self.finest, self.levels = float(about["grid"]), float(about["finest_km"]), int(about["levels"])
        self.country_a3, self.country_code = _rows(data["country_a3"]), _rows(data["country_code"])
        self.country_es, self.country_en, self._country_name = (_rows(data[k]) for k in ("country_es", "country_en", "country_name"))
        self.region_es, self.region_en, self._region_name = (_rows(data[k]) for k in ("region_es", "region_en", "region_name"))
        self.city_es, self.city_en, self._city_name = (_rows(data[k]) for k in ("city_es", "city_en", "city_name"))
        self.country_at, self.region_at = data["country_at"].astype(float), data["region_at"].astype(float)
        self.city_at = data["city_at"] / 1000.0
        self.region_country = data["region_country"].astype(int)
        self.city_country, self.city_region = data["city_country"].astype(int), data["city_region"].astype(int)
        self.city_people = data["city_people"].astype(int)
        self._data = data
        if missing := {"levels", "arc_points", "arc_start", "arc_left", "arc_right", "arc_level", "steps_lon", "steps_lat"} - set(data):
            raise KeyError(", ".join(sorted(missing)))

    # ── the lines ────────────────────────────────────────────────────────────
    @cached_property
    def _lines(self) -> dict[str, np.ndarray]:
        d = self._data
        n = d["arc_points"].astype(np.int64)
        lon0, lat0 = np.cumsum(_whole(d["arc_start"]).reshape(2, -1), axis=1)
        first = np.concatenate([[0], np.cumsum(n)[:-1]])
        out = []
        for start, steps in ((lon0, d["steps_lon"]), (lat0, d["steps_lat"])):
            each = np.zeros(int(n.sum()), np.int64)
            inner = np.ones(len(each), bool)
            inner[first] = False
            each[inner] = _whole(steps)
            walked = np.cumsum(each)
            out.append(start.repeat(n) + walked - walked[first].repeat(n))
        lon, lat = out
        left, right = d["arc_left"].astype(int), d["arc_right"].astype(int)
        land = np.append(self.region_country, -1)                  # region → country (-1: water)
        turn = int(360 * self.grid)
        ids = (lon % turn) * (int(180 * self.grid) + 1) + lat + int(90 * self.grid)       # a number for each point of the grid
        ids[np.abs(lat) == int(90 * self.grid)] = -1 - (lat[np.abs(lat) == int(90 * self.grid)] > 0)
        return {"first": first, "n": n, "sphere": vectors(np.stack([lon, lat], axis=1) / self.grid), "level": d["levels"],
                "left": left, "right": right, "home": land[left], "away": land[right], "whole": d["arc_level"].astype(int),
                "from": ids[first], "to": ids[first + n - 1]}

    def detail(self, km: float) -> int:
        """The level whose lines are off by `km` at most."""
        return min(int(math.log2(km / self.finest)), self.levels - 1) if km > self.finest else 0

    def lines(self, flat: Lambert, km: float, box: Box, only: Place | None = None, regions: bool = False) -> Lines:
        """The borders of the countries that have something inside a box of the flat map (x0, y0, x1, y1), off by `km` at
        most; or only those of a country or a region (the box does not matter then). regions: the same with the regions of
        the countries in the place of the countries."""
        return Lines(self._lines, flat, self.detail(km), box, only, regions)

    # ── names ────────────────────────────────────────────────────────────────
    @cached_property
    def _index(self) -> dict[str, list[tuple[str, int]]]:
        """Plain name → what is called so."""
        out: dict[str, list[tuple[str, int]]] = {}

        def add(kind: str, i: int, *names: str) -> None:
            for k in {plain(n) for n in names} - {""}:
                out.setdefault(k, []).append((kind, i))

        for i in range(len(self.city_es)):
            also = CITIES_ALSO.get((self.country_a3[self.city_country[i]], plain(self._city_name[i])), "")
            add(CITY, i, self.city_es[i], self.city_en[i], self._city_name[i], also)
        for i, a3 in enumerate(self.country_a3):
            add(COUNTRY, i, self.country_es[i], self.country_en[i], self._country_name[i], *ALSO.get(a3, "").split("|"))
        for i in range(len(self.region_es)):
            add(REGION, i, self.region_es[i], self.region_en[i], self._region_name[i])
        return out

    def place(self, kind: str, i: int) -> Place:
        if kind == CITY:
            return Place(CITY, i, self.city_es[i], self.city_en[i], tuple(self.city_at[i].tolist()), int(self.city_country[i]), int(self.city_region[i]))
        if kind == COUNTRY:
            return Place(COUNTRY, i, self.country_es[i], self.country_en[i], tuple(self.country_at[i].tolist()), i)
        return Place(REGION, i, self.region_es[i], self.region_en[i], tuple(self.region_at[i].tolist()), int(self.region_country[i]), i)

    def called(self, text: str, language: str = "es", kinds: Sequence[str] = (CITY, COUNTRY, REGION)) -> list[Place]:
        """Everything with this name, or "Name, Country" (or its region, or "country" / "city" / "region"). A city inside a
        region or a country of the same name is one place: the first of `kinds` stays."""
        name, _, rest = str(text).partition(",")
        said = self._index.get(plain(name), ())
        short = re.sub(r"^ciudad (de )?|^city of | city$", "", plain(name))
        if not said and short != plain(name):                         # "New York City", "Ciudad de Lima": the city, never its region
            said = [x for x in self._index.get(short, ()) if x[0] == CITY]
        found = [self.place(k, i) for k, i in said if k in kinds]
        for q in (plain(x) for x in rest.split(",")):
            if q:
                found = [p for p in found if self._is_of(p, q)]
        kept: list[Place] = []
        for p in sorted(found, key=lambda p: kinds.index(p.kind)):
            if not any(self._same_spot(p, o) for o in kept):
                kept.append(p)
        return kept

    def _is_of(self, p: Place, q: str) -> bool:
        if KINDS.get(q) == p.kind:
            return True
        if p.kind != COUNTRY and p.country >= 0 and (q in (self.country_a3[p.country].lower(), self.country_code[p.country].lower())
                                                      or (COUNTRY, p.country) in self._index.get(q, ())):
            return True
        return p.kind == CITY and p.region >= 0 and (REGION, p.region) in self._index.get(q, ())

    @staticmethod
    def _same_spot(a: Place, b: Place) -> bool:
        """Whether one is inside the other."""
        if a.kind == b.kind:
            return False
        if COUNTRY in (a.kind, b.kind):
            return a.country == b.country
        return a.region == b.region >= 0 or a.country == b.country       # (a city beside its region of the same name)

    def touch(self, a: int, b: int) -> bool:
        """Whether two countries have a border in common."""
        d = self._lines
        return bool((((d["home"] == a) & (d["away"] == b)) | ((d["home"] == b) & (d["away"] == a))).any())

    def city_near(self, at: LonLat, km: float, language: str) -> str | None:
        """The name of the closest city to a point, when it is within `km`."""
        apart = np.arccos(np.clip(vectors(self.city_at) @ vectors([at])[0], -1, 1)) * EARTH_KM
        i = int(np.argmin(apart))
        return (self.city_es if language == "es" else self.city_en)[i] if apart[i] <= km else None

    def full_name(self, p: Place, language: str) -> str:
        """A name that only this one has: "Name, Country", else with its region, else with what it is."""
        def said(o: Place, how: int) -> str:
            land = self.place(COUNTRY, o.country).name(language) if o.kind != COUNTRY and o.country >= 0 else KIND_NAMES[language][o.kind]
            if how == 1 and o.kind == CITY and o.region >= 0:
                land = self.place(REGION, o.region).name(language)
            return f"{o.name(language)}, {land}" + (f", {KIND_NAMES[language][o.kind]}" if how == 2 else "")

        for how in range(3):
            if len(self.called(said(p, how), language)) == 1:
                return said(p, how)
        return f"{p.name(language)}@{p.at[1]:.2f},{p.at[0]:.2f}"

    def find(self, text: str, language: str, where: str, kinds: Sequence[str] = (CITY, COUNTRY, REGION)) -> Place:
        """The one place a text names ("Lima", "Córdoba, Spain", "Home@4.65,-74.05"). PlanError when there is none or several."""
        text = str(text).strip()
        spot = re.fullmatch(rf"(.*?)@\s*({_COORDS})", text, re.S)
        if spot or "@" in text:
            lat, lon = (float(v) for v in spot[2].split(",")) if spot else (99.0, 0.0)
            if abs(lat) > 90 or abs(lon) > 180:
                raise PlanError(f"{where}: '{text}' is not a point: write Name@latitude,longitude (Home@4.65,-74.05)")
            return Place("", -1, spot[1].strip(), spot[1].strip(), (lon, lat))
        got = self.called(text, language, kinds)
        if len(got) == 1:
            return got[0]
        if got:
            options = "; ".join(self.full_name(p, language) for p in got[:8]) + ("…" if len(got) > 8 else "")
            raise PlanError(f"{where}: there are {len(got)} places called '{text}'. Write one of these: {options}")
        name = plain(text.partition(",")[0])
        if "," in text and self.called(name, language, kinds):
            near = [self.full_name(p, language) for p in self.called(name, language, kinds)][:5]
        else:
            near = [self.full_name(self.called(k, language, kinds)[0], language)
                    for k in difflib.get_close_matches(name, [k for k, v in self._index.items() if any(x in kinds for x, _ in v)], 3, 0.75)]
        write = "" if CITY not in kinds else ", or its point as Name@latitude,longitude"
        raise PlanError(f"{where}: no place called '{text}' in the table of countries, regions and main cities. "
                        + (f"Did you mean {' / '.join(near)}? " if near else "") + f"Check the name{write}")


class Lines:
    """The borders a map shows: each one once, with who is on each side (countries, or regions: their numbers)."""

    def __init__(self, data: dict, flat: Lambert, level: int, box: Box, only: Place | None = None, regions: bool = False):
        self.rim = flat.rim
        d = self._d = {**data, "home": data["left"], "away": data["right"], "land": (data["home"], data["away"])} if regions else data
        xy = flat.flat(d["sphere"])
        if only is not None:
            self.countries = [only.country]
            side = ("home", "away") if only.kind == COUNTRY else ("left", "right")
            wanted = (d[side[0]] == only.index) | (d[side[1]] == only.index)
        else:
            x0, y0, x1, y1 = box
            inside = (xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1)
            near = np.logical_or.reduceat(inside, d["first"])        # (a long side may cross the box with no point in it: the caller leaves room)
            self.countries = sorted(set(np.unique(np.concatenate([d["home"][near], d["away"][near]])).tolist()) - {-1})
            wanted = np.isin(d["home"], self.countries) | np.isin(d["away"], self.countries)
        keep = d["level"] >= level
        self.pieces: dict[int, np.ndarray] = {}
        for k in np.flatnonzero(wanted & (d["whole"] >= level)).tolist():
            a, b = int(d["first"][k]), int(d["first"][k] + d["n"][k])
            line = xy[a:b][keep[a:b]]
            if len(line) > 1:
                self.pieces[k] = line
        self._around_of: dict[int, list[int]] = {}               # country → its outer borders
        for k in self.pieces:
            a, b = int(d["home"][k]), int(d["away"][k])
            if a != b:
                self._around_of.setdefault(a, []).append(k)
                self._around_of.setdefault(b, []).append(k)

    def country(self, i: int) -> list[np.ndarray]:
        """The closed lines of a country, its inside on their left (y to the north)."""
        return self._rings(self._around_of.get(i, []), self._d["home"], i)

    def sides(self, i: int) -> list[tuple[np.ndarray, int]]:
        """(a border of a country with its inside on the left, the country beyond it or -1 for the water)."""
        home, away = self._d["home"], self._d["away"]
        return [(self.pieces[k], int(away[k])) if home[k] == i else (self.pieces[k][::-1], int(home[k])) for k in self._around_of.get(i, [])]

    def holding(self, x: float, y: float) -> int | None:
        """The country a point of the flat map is in."""
        at = np.array([(x, y)])
        return next((i for i in self.countries if self.within(at, [i])[0]), None)

    def on_land(self, points: np.ndarray) -> np.ndarray:
        """Which points (n × 2) are in one of the countries that are here."""
        return self.within(points, self.countries)

    def within(self, points: np.ndarray, countries: Sequence[int]) -> np.ndarray:
        """Which points (n × 2) are in one of those countries."""
        d, mine = self._d, set(countries)
        ks = {k for i in mine for k in self._around_of.get(i, []) if (int(d["home"][k]) in mine) != (int(d["away"][k]) in mine)}
        lines = [self.pieces[k] if int(d["home"][k]) in mine else self.pieces[k][::-1] for k in ks]
        turn = sum(float((p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1]).sum()) for p in lines) / 2
        # (one that has the point opposite to the center is all that is outside its line)
        return _odd(lines, points) != (turn < -0.02 * math.pi * self.rim ** 2)

    def region(self, i: int) -> list[np.ndarray]:
        return self._rings([k for k in self.pieces if (self._d["left"][k] == i) != (self._d["right"][k] == i)], self._d["left"], i)

    def inner(self, country: int) -> list[np.ndarray]:
        """The borders between the regions of a country."""
        return [p for k, p in self.pieces.items() if self._d["home"][k] == self._d["away"][k] == country]

    def frontiers(self) -> list[np.ndarray]:
        """The borders between countries, when what is drawn is their regions."""
        home, away = self._d.get("land") or (self._d["home"], self._d["away"])
        return [p for k, p in self.pieces.items() if 0 <= home[k] != away[k] >= 0]

    def coasts(self) -> list[np.ndarray]:
        return [p for k, p in self.pieces.items() if min(self._d["home"][k], self._d["away"][k]) < 0]

    def between(self) -> list[np.ndarray]:
        """The borders between two countries."""
        return [p for k, p in self.pieces.items() if 0 <= self._d["home"][k] != self._d["away"][k] >= 0]

    def _rings(self, ks: list[int], left: np.ndarray, i: int) -> list[np.ndarray]:
        d, leaving = self._d, {}
        for k in ks:
            a, b, line = int(d["from"][k]), int(d["to"][k]), self.pieces[k]
            if left[k] != i:
                a, b, line = b, a, line[::-1]
            leaving.setdefault(a, []).append((b, line))
        rings = []
        for start in list(leaving):
            while leaving[start]:
                b, line = leaving[start].pop()
                parts = [line]
                while b != start and leaving.get(b):
                    b, line = leaving[b].pop()
                    parts.append(line[1:])
                ring = self._around(np.concatenate(parts))
                if len(ring) > 3:
                    rings.append(ring)
        # a country around the point opposite to the center is what is outside its line: the rim of the map closes it
        if rings and sum(_area(r) for r in rings) < -0.02 * math.pi * self.rim ** 2:
            a = np.linspace(0, 2 * math.pi, 97)
            rings.append(1.001 * self.rim * np.stack([np.cos(a), np.sin(a)], axis=1))
        return rings

    def _around(self, ring: np.ndarray) -> np.ndarray:
        """A line that passes by the point opposite to the center jumps from one side of the map to the other: it goes along the rim."""
        far = np.hypot(ring[:, 0], ring[:, 1]) > 0.72 * self.rim
        if not far.any():
            return ring
        step = np.linalg.norm(np.diff(ring, axis=0), axis=1)
        jumps = np.flatnonzero((step > 0.8 * self.rim) & far[:-1] & far[1:])
        if not len(jumps):
            return ring
        out, last = [], 0
        for j in jumps.tolist():
            a, b = (math.atan2(p[1], p[0]) for p in ring[j:j + 2])
            turn = (b - a + math.pi) % (2 * math.pi) - math.pi
            arc = a + np.linspace(0, turn, 24)
            out += [ring[last:j + 1], 1.001 * self.rim * np.stack([np.cos(arc), np.sin(arc)], axis=1)]
            last = j + 1
        return np.concatenate([*out, ring[last:]])


def _odd(lines: list[np.ndarray], points: np.ndarray) -> np.ndarray:
    """Which points have an odd number of lines to their right: they are inside, when the lines close."""
    if not lines:
        return np.zeros(len(points), bool)
    a, b = np.concatenate([p[:-1] for p in lines]), np.concatenate([p[1:] for p in lines])
    out = np.zeros(len(points), bool)
    for k, (x, y) in enumerate(np.asarray(points, float).tolist()):
        cross = (a[:, 1] > y) != (b[:, 1] > y)
        p, q = a[cross], b[cross]
        out[k] = (p[:, 0] + (y - p[:, 1]) / (q[:, 1] - p[:, 1]) * (q[:, 0] - p[:, 0]) > x).sum() % 2
    return out


def _area(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum() / 2)


def as_said(typed: str, p: Place, language: str) -> str:
    """The name to show for a place as the user called it ("Cusco", "Taiwán"), with the accents of the table when it is the same."""
    typed, name = typed.partition("@")[0].partition(",")[0].strip(), p.name(language)
    if not typed or plain(typed) == plain(name):
        return name
    if typed != typed.lower():
        return typed
    if plain(typed) in SHORT:
        return typed.upper()
    small = set("de del la las los el y and of the e do da dos".split())
    return " ".join(w if k and w in small else w[:1].upper() + w[1:] for k, w in enumerate(typed.split()))


def pieces_of(value) -> list[str]:
    """A list of places as it is written: split on ";" (or "|"), else on ",", but "Name@lat,lon" stays whole."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value)
    sep = next((s for s in ";|" if s in text), None)
    parts = text.split(sep) if sep else re.findall(rf"[^,@]+(?:@\s*{_COORDS})?|@[^,]*", text)
    return [p.strip() for p in parts if p.strip()]
