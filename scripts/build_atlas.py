#!/usr/bin/env python3
"""Builds the map data of the `map` graphic (src/social_video_editor/data/atlas/world.npz) from Natural Earth.

    python scripts/build_atlas.py FOLDER [--out FILE]

FOLDER holds these files of https://github.com/nvkelso/natural-earth-vector (folder `geojson/`, public domain; the
version used is in the file `VERSION` of that repository):

    ne_10m_admin_1_states_provinces_lakes.geojson     the regions, without the large lakes
    ne_10m_admin_0_countries.geojson                  the names of the countries
    ne_10m_populated_places.geojson                   the cities
    VERSION

Only numpy is needed. It is a tool for who maintains the engine: a render never runs it, nor uses the network.
Borders are the ones of Natural Earth, as they come (its default point of view: who controls a place), but for the regions of
`BELONG`, which are put in the country they are internationally recognized as part of.

What it does: the borders between regions are cut into arcs (a line with one region on each side, so a border is stored
once and two neighbours always fit), the cut of the data at 180° is undone, each point gets the level of detail from which
it can be left out, and everything goes on a grid of 1/250 of a degree. The format is explained in docs/ATLAS.md and read
by adapters/files/atlas.py.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

GRID = 250                         # steps per degree
KM = 6371.0088
FINEST = 0.7                       # km: a point that moves the line less than this is not kept
LEVELS = 9                         # detail: each one twice as coarse as the one before
LEAST_AREA = 10.0                  # km²: smaller islands and lakes are left out (never the largest piece of a region)
FEWEST_PEOPLE = 200_000            # a city with this many…
CAPITAL_PEOPLE = 40_000            # …or the capital of a region with this many, or any capital of a country
SHADED = 10                        # a city is left out when another of its name has this many times its people
POLE = 90 * GRID


LETTERS = str.maketrans({"ł": "l", "ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d", "ı": "i", "ə": "e", "þ": "th"})


# What the names of the source say wrong, found by reading every city whose translations differ from its own name, every
# capital and every city of over a million people (and the regions the same way). "country/its region/NAME" → (own name,
# Spanish, English), or None when the place is not there (a village with the people of its famous namesake, or a city twice).
CITIES: dict[str, tuple[str, str, str] | None] = {
    "SAU/Ha'il/Hail": ("Hail", "Hail", "Hail"), "MEX/Sinaloa/Mazatlán": ("Mazatlán", "Mazatlán", "Mazatlán"),
    "MEX/Tamaulipas/Tampico": ("Tampico", "Tampico", "Tampico"), "IND/Orissa/Cuttack": ("Cuttack", "Cuttack", "Cuttack"),
    "IND/Dadra and Nagar Haveli/Bhuj": ("Bhuj", "Bhuj", "Bhuj"), "IND/Tamil Nadu/Tiruchirappalli": ("Tiruchirappalli", "Tiruchirappalli", "Tiruchirappalli"),
    "NER/Maradi/Niamey": ("Maradi", "Maradi", "Maradi"), "DOM/Puerto Plata/Puerto Plata": ("Puerto Plata", "Puerto Plata", "Puerto Plata"),
    "BOL/El Beni/Santa Ana": ("Santa Ana del Yacuma", "Santa Ana del Yacuma", "Santa Ana del Yacuma"),
    "PAN/Colón/Colón": ("Colón", "Colón", "Colón"), "URY/Tacuarembó/Tacuarembó": ("Tacuarembó", "Tacuarembó", "Tacuarembó"),
    "MEX/Guanajuato/Celaya": ("Celaya", "Celaya", "Celaya"), "MAR/Oriental/Oujda": ("Oujda", "Uchda", "Oujda"),
    "EGY/Ad Daqahliyah/El Mansura": ("El Mansura", "Mansura", "Mansoura"), "IRQ/Maysan/Al Amarah": ("Al Amarah", "Amara", "Amarah"),
    "KHM/Kâmpôt/Kampot": ("Kampot", "Kampot", "Kampot"), "CMR/Littoral/Edéa": ("Edéa", "Edéa", "Edéa"),
    "ETH/Addis Ababa/Harar": ("Harar", "Harar", "Harar"), "MYS/Melaka/Malacca": ("Malacca", "Malaca", "Malacca"),
    "CHN/Hubei/Jianmen": ("Tianmen", "Tianmen", "Tianmen"), "CHN/Hubei/Jingmen": ("Jingmen", "Jingmen", "Jingmen"),
    "CHN/Liaoning/Jinxi": ("Huludao", "Huludao", "Huludao"), "CHN/Tianjin/Hangu": ("Hangu", "Hangu", "Hangu"),
    "CHN/Fujian/Ninde": ("Ningde", "Ningde", "Ningde"), "CHN/Nei Mongol/Chifeng": ("Chifeng", "Chifeng", "Chifeng"),
    "CHN/Xinjiang Uygur/Hami": ("Hami", "Hami", "Hami"), "CHN/Xinjiang Uygur/Shache": ("Shache", "Yarkand", "Yarkand"),
    "CHN/Xinjiang Uygur/Kuqa": ("Kuqa", "Kuqa", "Kuqa"),
    "MEX/Sonora/Mazatlán": None, "BRA/Amapi/Vila Velha": None, "BRA/Amazonas/Natal": None, "BRA/Amazonas/Crato": None,
    "RUS/Evenk/Noginsk": None, "TUR/Sakarya/Sakarya": None}
# names that a far city has too, and are right all the same (they are put after the namesakes are weighed, so none is lost)
SHARED = {"ITA/Toscana/Florence": ("Florencia", "Florence"), "LBN/North Lebanon/Ṭarābulus": ("Trípoli", "Tripoli"),
          "CHN/Guangdong/Guangzhou": ("Cantón", "Guangzhou")}
# The regions that are not drawn in the country the source puts them in (who controls them), with their cities:
# (country of the source, region) → country. Crimea and Sevastopol: resolution 68/262 of the UN General Assembly.
BELONG = {("RUS", "Crimea"): "UKR", ("RUS", "Sevastopol"): "UKR"}
COUNTRIES = {"PGA": ("Islas Spratly", "Spratly Islands"), "CSI": ("Islas del Mar del Coral", "Coral Sea Islands")}
# "country/NAME" → (Spanish, English); None: its own name in both
REGIONS: dict[str, tuple[str, str] | None] = {
    "DNK/Hovedstaden": ("Región Capital", "Capital Region"), "HKG/Eastern": ("Oriental", "Eastern"), "HKG/Islands": ("Islas", "Islands"),
    "KHM/Kâmpóng Spœ": ("Kompung Speu", "Kampong Speu"),
    "KOS/Prizren": None, "KOS/Priština": ("Pristina", "Pristina"), "KOS/Kosovska Kamenica": None, "MLI/Sikasso": None, "GBR/City": ("City de Londres", "City of London"),
    "MDG/Alaotra-Mangoro": None, "MDG/Atsinanana": None, "MDG/Analanjirofo": None, "MDG/Analamanga": None, "MDG/Bongolava": None,
    "MDG/Vakinankaratra": None, "MDG/Itasy": None, "PAN/Bocas del Toro": None, "PHL/Surigao del Norte": None,
    "SDN/Western Darfur": ("Darfur Occidental", "West Darfur"), "SVN/Bohinj": None, "SVN/Zasavska": None, "SVN/Ljubljana": ("Liubliana", "Ljubljana"),
    "SYR/UNDOF": None, "BIH/West Bosnia": ("Bosnia Occidental", "West Bosnia"), "ARE/Neutral Zone": ("Zona neutral", "Neutral Zone"),
    "LBY/Tajura' wa an Nawahi al Arba": None, "TON/Ha'apai": None, "UGA/Namutumba": None, "UGA/Maracha": None, "PAK/F.C.T.": ("Islamabad", "Islamabad"),
    "RUS/Moskovskaya": ("Óblast de Moscú", "Moscow Oblast"), "RUS/Altay": ("Krai de Altái", "Altai Krai"), "RUS/Gorno-Altay": ("República de Altái", "Altai Republic"),
    "ITA/Bozen": ("Bolzano", "South Tyrol"), "ITA/Genova": ("Génova", "Genoa"), "NIC/Atlántico Sur": ("Costa Caribe Sur", "South Caribbean Coast"),
    "NIC/Atlántico Norte": ("Costa Caribe Norte", "North Caribbean Coast"), "NCL/Îles Loyauté": ("Islas de la Lealtad", "Loyalty Islands"),
    "PNG/North Solomons": ("Bougainville", "Bougainville"), "GRC/Kentriki Makedonia": ("Macedonia Central", "Central Macedonia"),
    "GRC/Ionioi Nisoi": ("Islas Jónicas", "Ionian Islands"), "GRC/Peloponnisos": ("Peloponeso", "Peloponnese"),
    "COL/San Andrés y Providencia": ("San Andrés y Providencia", "San Andrés and Providencia"),
    "ETH/Southern Nations, Nationalities and Peoples": ("Naciones, Nacionalidades y Pueblos del Sur", "Southern Nations, Nationalities, and Peoples"),
    "TJK/Tadzhikistan Territories": ("Distritos de Subordinación Republicana", "Districts of Republican Subordination"),
    "ZAF/Eastern Cape": ("Cabo Oriental", "Eastern Cape"), "ZAF/Northern Cape": ("Cabo Septentrional", "Northern Cape"), "ZAF/Western Cape": ("Cabo Occidental", "Western Cape"),
    "IRL/North Tipperary": None, "IRL/South Tipperary": None, "TTO/Eastern Tobago": None, "TTO/Western Tobago": None, "TWN/Chiayi": ("Chiayi", "Chiayi"),
    "UKR/Kiev": ("Óblast de Kiev", "Kyiv Oblast"), "HRV/Zagrebacka": ("Condado de Zagreb", "Zagreb County"), "CZE/Plzeňský": ("Pilsen", "Plzeň")}
FAR = 50.0                         # km: another city with the name of a translation this far away means the translation is of that one


def plain(text: str | None) -> str:
    """A name as it is looked up: without accents, capitals and signs (as domain/geo.plain)."""
    low = "".join(c for c in unicodedata.normalize("NFD", text or "") if unicodedata.category(c) != "Mn").lower().translate(LETTERS)
    return re.sub(r"[^a-z0-9]+", " ", low).strip()


def features(folder: Path, name: str) -> list[dict]:
    return json.loads((folder / f"{name}.geojson").read_text(encoding="utf-8"))["features"]


def rings_of(geometry: dict):
    """(ring, is it a hole?) of a Polygon or MultiPolygon."""
    many = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    for polygon in many:
        for k, ring in enumerate(polygon):
            yield ring, k > 0


# ── arcs ─────────────────────────────────────────────────────────────────────
FINE = 1_000_000                   # the original points are told apart to this part of a degree


def key(p) -> tuple[int, int]:
    """A point of the sphere: 180° east and west are one line, and each pole one point."""
    lon, lat = round(p[0] * FINE), round(p[1] * FINE)
    if abs(lat) >= 90 * FINE - 50:
        return 0, int(math.copysign(90 * FINE, lat))
    return (180 * FINE if lon <= -180 * FINE + 50 or lon >= 180 * FINE - 50 else lon), lat


def on_cut(a, b) -> bool:
    return all(abs(p[0]) == 180 * FINE or abs(p[1]) == 90 * FINE for p in (a, b))


def borders(regions: list[dict]) -> dict:
    """Undirected edge (a < b) → [region on the left of a→b, region on its right] (-1: water)."""
    edges: dict = {}
    cut: dict = defaultdict(list)                                   # region → its edges along 180° or to a pole
    for r, f in enumerate(regions):
        for ring, hole in rings_of(f["geometry"]):
            pts = [key(p) for p in ring]
            flat = [(p[0], p[1]) for p in ring]
            area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(flat, flat[1:]))
            if (area > 0) == hole:                                  # the region is always on the left
                pts.reverse()
            for a, b in zip(pts, pts[1:]):
                if a == b:
                    continue
                if on_cut(a, b):
                    cut[r].append((a, b))
                    continue
                side = 0 if a < b else 1
                edge = edges.setdefault((a, b) if a < b else (b, a), [-1, -1])
                edge[side] = r
    for r, some in cut.items():                                     # both sides of the cut of one region: they cancel out
        stops = sorted({p[1] for e in some for p in e})
        count: Counter = Counter()
        for a, b in some:
            lo, hi = sorted((a[1], b[1]))
            inner = [y for y in stops if lo <= y <= hi]
            for y0, y1 in zip(inner, inner[1:]):
                count[(y0, y1)] += 1 if a[1] < b[1] else -1
        for (y0, y1), n in count.items():
            if n:
                a, b = (0 if abs(y0) == 90 * FINE else 180 * FINE, y0), (0 if abs(y1) == 90 * FINE else 180 * FINE, y1)
                if n < 0:
                    a, b = b, a
                edges.setdefault((a, b) if a < b else (b, a), [-1, -1])[0 if a < b else 1] = r
    return {e: s for e, s in edges.items() if s[0] != s[1]}


def arcs_of(edges: dict) -> list[tuple[list, int, int]]:
    """[(points, region on the left, region on the right)]: lines that go on while the two regions are the same."""
    at: dict = defaultdict(list)
    for (a, b), (left, right) in edges.items():
        at[a].append((b, left, right))
        at[b].append((a, right, left))

    def through(p) -> bool:
        ways = at[p]
        return len(ways) == 2 and {ways[0][1:], ways[1][1:]} == {ways[0][1:], ways[0][1:][::-1]}

    done, out = set(), []

    def follow(a, b, left, right):
        line = [a, b]
        done.add((a, b) if a < b else (b, a))
        while through(line[-1]) and line[-1] != line[0]:
            here, before = line[-1], line[-2]
            nxt = next((w for w in at[here] if w[0] != before), None)
            if nxt is None:
                break
            e = (here, nxt[0]) if here < nxt[0] else (nxt[0], here)
            if e in done:
                break
            done.add(e)
            line.append(nxt[0])
        out.append((line, left, right))

    for p in list(at):
        if not through(p):
            for b, left, right in at[p]:
                if ((p, b) if p < b else (b, p)) not in done:
                    follow(p, b, left, right)
    for (a, b), (left, right) in edges.items():                      # what is left are whole rings
        if (a, b) not in done:
            follow(a, b, left, right)
    return out


# ── detail ───────────────────────────────────────────────────────────────────
def sphere(points) -> np.ndarray:
    p = np.radians(np.asarray(points, float) / FINE)
    c = np.cos(p[:, 1])
    return KM * np.stack([c * np.cos(p[:, 0]), c * np.sin(p[:, 0]), np.sin(p[:, 1])], axis=1)


def significance(xyz: np.ndarray, ring: bool) -> np.ndarray:
    """For each point, the tolerance (km) from which Douglas and Peucker's method leaves it out (never more than the
    one of the points around it, so any tolerance gives a good line)."""
    n = len(xyz)
    out = np.zeros(n)
    out[0] = out[-1] = np.inf
    todo = [(0, n - 1, np.inf)]
    if ring:
        far = np.linalg.norm(xyz - xyz[0], axis=1)
        k = int(far.argmax())
        size = float(far[k])
        out[k] = size
        # a third corner, or a small island would become a line
        a, b = xyz[0], xyz[k]
        off = np.linalg.norm(np.cross(xyz - a, b - a), axis=1) / max(np.linalg.norm(b - a), 1e-9)
        j = int(off.argmax())
        out[j] = max(out[j], size)
        stops = sorted({0, k, j, n - 1})
        todo = [(p, q, size) for p, q in zip(stops, stops[1:])]
    while todo:
        i, j, cap = todo.pop()
        if j - i < 2:
            continue
        a, b, p = xyz[i], xyz[j], xyz[i + 1:j]
        d = b - a
        k = np.clip(((p - a) @ d) / max(float(d @ d), 1e-12), 0, 1)[:, None]
        off = np.linalg.norm(p - a - k * d, axis=1)
        m = int(off.argmax())
        s = min(float(off[m]), cap)
        if s < FINEST * 0.999:
            continue
        m += i + 1
        out[m] = max(out[m], s)
        todo += [(i, m, s), (m, j, s)]
    return out


def ring_area(xyz: np.ndarray) -> float:
    return float(np.linalg.norm(np.cross(xyz[:-1] - xyz[0], xyz[1:] - xyz[0]).sum(axis=0)) / 2)


# ── writing ──────────────────────────────────────────────────────────────────
def varint(values: np.ndarray) -> np.ndarray:
    """Whole numbers, small ones in one byte: zigzag (0, -1, 1, -2… → 0, 1, 2, 3…), then 7 bits a byte, the lowest first."""
    z = np.asarray(values, np.int64)
    z = (z << 1) ^ (z >> 63)
    out = []
    for v in z.tolist():
        while v > 127:
            out.append(v & 127 | 128)
            v >>= 7
        out.append(v)
    return np.array(out, np.uint8)


def text(rows: list[str]) -> np.ndarray:
    assert not any("\n" in r for r in rows)
    return np.frombuffer("\n".join(rows).encode("utf-8"), np.uint8)


def bare(said: str, own: str) -> str:
    """A name without what kind of place it is, when that is all it adds ("Kashgar City", "Ciudad de Jilin", "Jubail governorate")."""
    said = re.sub(r"\s+(governorate|county)$", "", said, flags=re.I)
    short = re.sub(r"^ciudad de\s+|\s+city$", "", said, flags=re.I)
    return short if plain(short) == plain(own) else said


def names_of(p: dict, main: dict[str, set], me: int, *keys: str) -> tuple[str, str]:
    """(Spanish, English) names. A translation that is the name of another region of the country is a mistake of the data:
    the local name is used."""
    own = str(p[keys[0]] or "").strip()
    out = []
    for k in keys[1:]:
        said = re.sub(r"^(del|de|las|los|la|of|comarca|municipio de)\s+", "", str(p.get(k) or "").strip())
        wrong = plain(said) != plain(own) and main.get(plain(said), {me}) - {me}
        out.append(own if wrong or not plain(said) else said[:1].upper() + said[1:])
    return out[0], out[1]


def where(p: dict) -> str:
    return f"{p['ADM0_A3']}/{p['ADM1NAME']}/{p['NAME']}"


def cities_of(people: list[dict], lands: set[str]) -> list[tuple[dict, str, str, str]]:
    """[(the city, its own name, Spanish, English)]. A translation is turned down (its own name stays) when it is the name
    of a country (but for a capital: Singapore), or that of another city far away: the local one, or a translation of a larger one."""
    seen = {where(p) for p in people}
    lost = [k for k in (*CITIES, *SHARED) if k not in seen]
    if lost:
        raise SystemExit(f"corrections of cities that the source does not have: {lost}")
    some = [(p, *(CITIES.get(where(p)) or (p["NAME"], p["NAME_ES"], p["NAME_EN"]))) for p in people if CITIES.get(where(p), True)]
    at = vectors([(c[0]["LONGITUDE"], c[0]["LATITUDE"]) for c in some])
    size = [c[0]["POP_MAX"] for c in some]
    local, said_of = defaultdict(list), defaultdict(list)
    for i, (_, own, es, en) in enumerate(some):
        local[plain(own)].append(i)
        for n in {plain(es), plain(en)} - {plain(own), ""}:
            said_of[n].append(i)
    out, turned = [], []
    for i, (p, own, es, en) in enumerate(some):
        capital = p["FEATURECLA"] in ("Admin-0 capital", "Admin-0 region capital")
        got = []
        for said in (es, en):
            said = bare(str(said or "").strip(), own) or own
            others = [j for j in local[plain(said)] + [j for j in said_of[plain(said)] if size[j] > size[i]] if j != i]
            far = any(KM * math.acos(max(-1.0, min(float(at[i] @ at[j]), 1.0))) > FAR for j in others)
            if plain(said) != plain(own) and (plain(said) in lands and not capital or far):
                turned.append(f"{own}: {said}")
                said = own
            got.append(said)
        out.append((p, own, *got))
    print(f"names of cities turned down: {'; '.join(turned)}")
    out = [c for i, c in enumerate(out) if not any(j != i and (size[j], -j) > (size[i], -i) and out[j][0]["ADM1NAME"] == c[0]["ADM1NAME"]
                                                   and KM * math.acos(max(-1.0, min(float(at[i] @ at[j]), 1.0))) < FAR for j in local[plain(c[1])])]
    most: dict = defaultdict(int)
    for p, *names in out:
        for n in {plain(x) for x in names}:
            most[n] = max(most[n], p["POP_MAX"])
    return [(p, own, *(SHARED.get(where(p)) or (es, en))) for p, own, es, en in out
            if p["FEATURECLA"] == "Admin-0 capital" or all(p["POP_MAX"] * SHADED >= most[plain(x)] for x in (own, es, en))]


def put_where_they_belong(rows: list[tuple[dict, str, str]]) -> None:
    """Applies BELONG to the regions and the cities: (properties, key of the country, key of the region)."""
    found = set()
    for p, country, region in rows:
        if to := BELONG.get((p[country], p[region])):
            found.add((p[country], p[region]))
            p[country] = to
    if lost := set(BELONG) - found:
        raise SystemExit(f"regions of BELONG that the source does not have: {sorted(lost)}")


def vectors(points) -> np.ndarray:
    p = np.radians(np.asarray(points, float))
    c = np.cos(p[:, 1])
    return np.stack([c * np.cos(p[:, 0]), c * np.sin(p[:, 0]), np.sin(p[:, 1])], axis=1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "src/social_video_editor/data/atlas/world.npz")
    a = ap.parse_args()

    regions = features(a.folder, "ne_10m_admin_1_states_provinces_lakes")
    regions = [f for f in regions if f["geometry"]]
    people = [f["properties"] for f in features(a.folder, "ne_10m_populated_places")]
    put_where_they_belong([(f["properties"], "adm0_a3", "name") for f in regions] + [(p, "ADM0_A3", "ADM1NAME") for p in people])
    used = {f["properties"]["adm0_a3"] for f in regions}
    countries = sorted((f["properties"] for f in features(a.folder, "ne_10m_admin_0_countries") if f["properties"]["ADM0_A3"] in used),
                       key=lambda p: p["ADM0_A3"])
    number = {p["ADM0_A3"]: i for i, p in enumerate(countries)}
    regions.sort(key=lambda f: (number[f["properties"]["adm0_a3"]], f["properties"]["adm1_code"]))

    arcs = arcs_of(borders(regions))
    kept, sizes = [], defaultdict(float)
    measured = []
    for line, left, right in arcs:
        ring = line[0] == line[-1]
        xyz = sphere(line)
        area = ring_area(xyz) if ring else math.inf
        measured.append((line, left, right, xyz, area))
        for r in (left, right):
            if r >= 0:
                sizes[r] = max(sizes[r], area)
    for line, left, right, xyz, area in measured:
        if area < LEAST_AREA and not any(r >= 0 and sizes[r] == area for r in (left, right)):
            continue
        sig = significance(xyz, area < math.inf)
        keep = sig > 0
        grid = np.rint(np.asarray(line, float)[keep] * GRID / FINE).astype(np.int64)
        level = np.clip(np.floor(np.log2(np.maximum(sig[keep], FINEST) / FINEST)), 0, LEVELS - 1).astype(np.uint8)
        level[[0, -1]] = LEVELS - 1
        same = np.r_[False, (np.diff(grid, axis=0) == 0).all(axis=1)]
        same[-1] = False
        grid, level = grid[~same], level[~same]
        # (a line that goes over 180° goes on past it, so its steps stay small)
        lon = grid[:, 0] + 360 * GRID * np.r_[0, np.cumsum(-np.rint(np.diff(grid[:, 0]) / (360 * GRID)))].astype(np.int64)
        whole = min(int(math.log2(max(math.sqrt(area), FINEST) / FINEST)), LEVELS - 1) if area < math.inf else LEVELS - 1
        kept.append((np.stack([lon, grid[:, 1]], axis=1), level, left, right, whole))
    kept.sort(key=lambda k: (max(k[2], k[3]), min(k[2], k[3]), len(k[0])))

    starts = np.array([k[0][0] for k in kept])
    steps = np.concatenate([np.diff(k[0], axis=0) for k in kept])

    # cities
    some = [p for p in people if p["ADM0_A3"] in number and (p["POP_MAX"] >= FEWEST_PEOPLE or p["FEATURECLA"].startswith("Admin-0") or (
        p["FEATURECLA"].startswith("Admin-1") and p["POP_MAX"] >= CAPITAL_PEOPLE))]
    names = {p["ADM0_A3"]: COUNTRIES.get(p["ADM0_A3"]) or (p["NAME_ES"] or p["NAME"], p["NAME_EN"] or p["NAME"]) for p in countries}
    cities = cities_of(some, {plain(n) for pair in names.values() for n in pair} | {plain(p["NAME"]) for p in countries})
    cities.sort(key=lambda c: (-c[0]["POP_MAX"], c[1]))
    region_names: dict = defaultdict(dict)
    for i, f in enumerate(regions):
        p = f["properties"]
        for k in ("name", "name_en", "name_es", "gn_name", "woe_name"):
            region_names[p["adm0_a3"]].setdefault(plain(p.get(k)), i)
    lost = set(REGIONS) - {f"{f['properties']['adm0_a3']}/{f['properties']['name']}" for f in regions}
    if lost:
        raise SystemExit(f"corrections of regions that the source does not have: {sorted(lost)}")
    region_called: dict = defaultdict(dict)
    for i, f in enumerate(regions):
        region_called[f["properties"]["adm0_a3"]].setdefault(plain(f["properties"]["name"]), set()).add(i)
    told = []
    for i, f in enumerate(regions):
        p = f["properties"]
        fixed = REGIONS.get(f"{p['adm0_a3']}/{p['name']}", ())
        told.append((p["name"], p["name"]) if fixed is None else fixed or names_of({**p, "name": p["name"] or p["name_en"] or p["gn_name"]}, region_called[p["adm0_a3"]], i, "name", "name_es", "name_en"))

    version = (a.folder / "VERSION").read_text(encoding="utf-8").strip()
    about = {"format": 1, "source": f"Natural Earth {version}, 1:10m (public domain), naturalearthdata.com", "grid": GRID, "finest_km": FINEST,
             "levels": LEVELS}
    data = {
        "about": text([json.dumps(about)]),
        "arc_points": np.array([len(k[0]) for k in kept], np.uint16), "arc_left": np.array([k[2] for k in kept], np.int16),
        "arc_right": np.array([k[3] for k in kept], np.int16), "arc_level": np.array([k[4] for k in kept], np.uint8),
        "arc_start": varint(np.diff(starts, axis=0, prepend=0).T.ravel()),
        "steps_lon": varint(steps[:, 0]), "steps_lat": varint(steps[:, 1]),
        "levels": np.concatenate([k[1] for k in kept]),
        "country_code": text([p["ISO_A2_EH"] if p["ISO_A2_EH"] != "-99" else "" for p in countries]),
        "country_a3": text([p["ADM0_A3"] for p in countries]),
        "country_es": text([names[p["ADM0_A3"]][0] for p in countries]), "country_en": text([names[p["ADM0_A3"]][1] for p in countries]),
        "country_name": text([p["NAME"] for p in countries]),
        "country_at": np.array([(p["LABEL_X"], p["LABEL_Y"]) for p in countries], np.float32),
        "region_country": np.array([number[f["properties"]["adm0_a3"]] for f in regions], np.int16),
        "region_es": text([t[0] for t in told]), "region_en": text([t[1] for t in told]),
        "region_name": text([f["properties"]["name"] or "" for f in regions]),
        "region_at": np.array([(f["properties"]["longitude"], f["properties"]["latitude"]) for f in regions], np.float32),
        "city_country": np.array([number[c[0]["ADM0_A3"]] for c in cities], np.int16),
        "city_region": np.array([region_names[c[0]["ADM0_A3"]].get(plain(c[0]["ADM1NAME"]), -1) for c in cities], np.int16),
        "city_es": text([c[2] for c in cities]), "city_en": text([c[3] for c in cities]), "city_name": text([c[1] for c in cities]),
        "city_at": np.rint(np.array([(c[0]["LONGITUDE"], c[0]["LATITUDE"]) for c in cities]) * 1000).astype(np.int32),
        "city_people": np.array([max(c[0]["POP_MAX"], 0) // 1000 for c in cities], np.uint16),
        "city_capital": np.array([c[0]["FEATURECLA"] == "Admin-0 capital" for c in cities], np.uint8),
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, **data)
    print(f"{a.out}: {a.out.stat().st_size / 1e6:.2f} MB · {len(countries)} countries, {len(regions)} regions, {len(cities)} cities, "
          f"{len(kept)} arcs, {len(steps) + len(kept)} points · {about['source']}")


if __name__ == "__main__":
    main()
