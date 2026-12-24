"""Places on the globe: distances, the flat projection of the `map` graphic and reading a route (GeoJSON or GPX).

Points are (longitude, latitude) in degrees, as in GeoJSON; distances are in kilometers on a sphere of the mean radius
of the Earth (off by 0.5 % at most from the real, slightly flat one). Pure functions: no files here.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections.abc import Sequence

import numpy as np

from .models import PlanError

EARTH_KM = 6371.0088
MILE_KM = 1.609344
LonLat = tuple[float, float]
_KM = set("km kms kilometer kilometers kilometre kilometres kilometro kilometros".split())
_MILES = set("mi mile miles milla millas".split())
_LETTERS = str.maketrans({"ł": "l", "ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d", "ı": "i", "ə": "e", "þ": "th"})


def plain(text: str) -> str:
    """A name as it is looked up: without accents, capitals and signs."""
    low = "".join(c for c in unicodedata.normalize("NFD", str(text or "")) if unicodedata.category(c) != "Mn").lower().translate(_LETTERS)
    return re.sub(r"[^a-z0-9]+", " ", low).strip()


def distance_unit(text) -> str | None:
    """"km" or "mi" for a unit of distance as it is written; None for any other."""
    name = plain(text)
    return "km" if name in _KM else "mi" if name in _MILES else None


# ── on the sphere ────────────────────────────────────────────────────────────
def vectors(points) -> np.ndarray:
    """(n × 3) directions from the middle of the Earth."""
    p = np.radians(np.asarray(points, float).reshape(-1, 2))
    c = np.cos(p[:, 1])
    return np.stack([c * np.cos(p[:, 0]), c * np.sin(p[:, 0]), np.sin(p[:, 1])], axis=1)


def lonlat(v) -> LonLat:
    x, y, z = (float(a) for a in v)
    return math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.hypot(x, y)))


def haversine(a: LonLat, b: LonLat) -> float:
    """Kilometers from a to b in a straight line over the ground (the great circle)."""
    (lon0, lat0), (lon1, lat1) = ((math.radians(p[0]), math.radians(p[1])) for p in (a, b))
    h = math.sin((lat1 - lat0) / 2) ** 2 + math.cos(lat0) * math.cos(lat1) * math.sin((lon1 - lon0) / 2) ** 2
    return 2 * EARTH_KM * math.asin(min(math.sqrt(h), 1.0))


def along(points: Sequence[LonLat]) -> np.ndarray:
    """Kilometers walked at each point of a line."""
    p = np.radians(np.asarray(points, float))
    if len(p) < 2:
        return np.zeros(len(p))
    d = np.diff(p, axis=0)
    h = np.sin(d[:, 1] / 2) ** 2 + np.cos(p[:-1, 1]) * np.cos(p[1:, 1]) * np.sin(d[:, 0] / 2) ** 2
    return np.concatenate([[0.0], np.cumsum(2 * EARTH_KM * np.arcsin(np.minimum(np.sqrt(h), 1.0)))])


def great_circle(a: LonLat, b: LonLat, n: int = 96) -> list[LonLat]:
    """n + 1 points of the shortest way from a to b."""
    u, v = vectors([a, b])
    w = math.acos(max(-1.0, min(float(u @ v), 1.0)))
    if w < 1e-9:
        return [a, b]
    if math.pi - w < 1e-6:                             # one is at the other end of the world: any way is as short; over the north
        v = vectors([(b[0], b[1] + (0.01 if b[1] < 0 else -0.01))])[0]
        w = math.acos(max(-1.0, min(float(u @ v), 1.0)))
    f = np.linspace(0, 1, n + 1)[:, None]
    return [lonlat(p) for p in (np.sin((1 - f) * w) * u + np.sin(f * w) * v) / math.sin(w)]


def middle(points: Sequence[LonLat]) -> tuple[LonLat, float]:
    """(the center of the smallest circle on the ground that holds the points, its radius in degrees)."""
    v = vectors(points)
    c = v.sum(axis=0)
    if np.linalg.norm(c) < 1e-6 * len(v):
        c = v[0] + 1e-3 * np.array([0.3, 0.5, 0.8])
    c /= np.linalg.norm(c)
    for k in range(1, 400):                            # towards the furthest one, each time less (Badoiu and Clarkson)
        far = v[int((v @ c).argmin())]
        c = c + (far - c) / (k + 1)
        c /= max(np.linalg.norm(c), 1e-9)
    return lonlat(c), math.degrees(math.acos(max(-1.0, min(float((v @ c).min()), 1.0))))


class Lambert:
    """The flat map: Lambert's azimuthal equal-area projection around a center. Areas are the real ones everywhere, there
    is no line where the world is cut (only the point opposite to the center, which becomes the rim) and the shortest way
    through the center is straight. In kilometers: x to the east, y to the north."""

    def __init__(self, center: LonLat):
        self.center = (float(center[0]), float(center[1]))
        lon, lat = math.radians(center[0]), math.radians(center[1])
        self.axes = np.array([(-math.sin(lon), math.cos(lon), 0.0),
                              (-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)),
                              (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat))])
        self.rim = 2 * EARTH_KM

    def flat(self, v: np.ndarray) -> np.ndarray:
        """Directions (n × 3, of `vectors`) → (n × 2) kilometers."""
        e, n, up = (np.asarray(v, float) @ self.axes.T).T
        e = np.where((up < 0) & (np.abs(e) + np.abs(n) < 1e-9), 1e-9, e)      # the opposite point is all the rim: one of its points
        side = np.hypot(e, n)
        reach = EARTH_KM * np.sqrt(np.maximum(2 - 2 * up, 0.0))
        k = np.divide(reach, side, out=np.full_like(side, EARTH_KM), where=side > 1e-12)
        return np.stack([e * k, n * k], axis=1)

    def __call__(self, points) -> np.ndarray:
        return self.flat(vectors(points))

    def one(self, point: LonLat) -> tuple[float, float]:
        x, y = self([point])[0].tolist()
        return x, y

    def back(self, x: float, y: float) -> LonLat:
        """The place of a point of the flat map."""
        r = math.hypot(x, y)
        if r < 1e-9:
            return self.center
        w = 2 * math.asin(min(r / self.rim, 1.0))
        return lonlat(math.sin(w) * (x / r * self.axes[0] + y / r * self.axes[1]) + math.cos(w) * self.axes[2])


# ── a route ──────────────────────────────────────────────────────────────────
MOST_TEXT = 40_000_000


def _number(v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise TypeError
    return float(v)


def _checked(line, name: str) -> list[LonLat]:
    out: list[LonLat] = []
    for p in _listed(line, name, "the points of a line"):
        try:
            if not isinstance(p, (list, tuple)):
                raise TypeError
            lon, lat = _number(p[0]), _number(p[1])
        except (TypeError, ValueError, IndexError, OverflowError):
            raise PlanError(f"the route '{name}' has a point that is not a pair of numbers: {str(p)[:60]}") from None
        if not (math.isfinite(lon) and math.isfinite(lat) and abs(lat) <= 90 and abs(lon) <= 360):
            hint = " (GeoJSON writes the longitude first)" if abs(lon) <= 90 and abs(lat) <= 360 else ""
            raise PlanError(f"the route '{name}' has a point outside the Earth: {lon:g}, {lat:g}{hint}")
        lon = (lon + 180) % 360 - 180
        if not out or (lon, lat) != out[-1]:
            out.append((lon, lat))
    return out


def _listed(value, name: str, what: str) -> list:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise PlanError(f"the route '{name}' is not well made: {what} have to be a list, not {str(value)[:40]}")
    return value


def _geojson(data, name: str) -> list[list]:
    if not isinstance(data, dict):
        raise PlanError(f"the route '{name}' is not GeoJSON: it has to be an object with a 'type'")
    kind, out = str(data.get("type")), []
    if kind == "FeatureCollection":
        for f in _listed(data.get("features"), name, "its features"):
            out += _geojson(f, name)
    elif kind == "Feature":
        out += _geojson(data["geometry"], name) if data.get("geometry") else []
    elif kind == "GeometryCollection":
        for g in _listed(data.get("geometries"), name, "its geometries"):
            out += _geojson(g, name)
    elif kind == "LineString":
        out.append(_listed(data.get("coordinates"), name, "its coordinates"))
    elif kind == "MultiLineString":
        out += _listed(data.get("coordinates"), name, "its coordinates")
    elif kind not in ("Point", "MultiPoint", "Polygon", "MultiPolygon"):
        raise PlanError(f"the route '{name}' is not GeoJSON: unknown type '{kind[:40]}'")
    return out


def _gpx(text: str, name: str) -> list[list]:
    from xml.etree import ElementTree

    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):       # nothing a GPX needs, and a way to fill the memory
        raise PlanError(f"the route '{name}' has a DOCTYPE, which a GPX never needs: export it again")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as e:
        raise PlanError(f"the route '{name}' is not a GPX that can be read: {e}") from None

    def here(tag: str, of=root) -> list:
        return [x for x in of.iter() if isinstance(x.tag, str) and x.tag.rpartition("}")[2] == tag]

    lines = [[(p.get("lon"), p.get("lat")) for p in here("trkpt", s)] for s in here("trkseg")]
    return lines or [[(p.get("lon"), p.get("lat")) for p in here("rtept", s)] for s in here("rte")]


def read_route(text: str, name: str) -> list[list[LonLat]]:
    """The pieces of the line a GeoJSON or GPX draws (`name`: the file, for the messages), in their order."""
    if len(text) > MOST_TEXT:
        raise PlanError(f"the route '{name}' is too large ({len(text) / 1e6:.0f} MB): simplify it")
    text = text.lstrip("\ufeff \t\r\n")
    if text.startswith("<"):
        found = _gpx(text, name)
    else:
        try:
            data = json.loads(text)
            found = _geojson(data, name)
        except (ValueError, RecursionError) as e:
            raise PlanError(f"the route '{name}' is neither GeoJSON nor GPX: {e}") from None
    pieces = [p for p in (_checked(line, name) for line in found) if len(p) > 1]
    if not pieces:
        raise PlanError(f"the route '{name}' has no line: a GeoJSON needs a LineString, a GPX a track (trk) or a route (rte)")
    joined = [pieces[0]]
    for p in pieces[1:]:                               # pieces that go on where the last one ended are one
        if haversine(joined[-1][-1], p[0]) < 0.05:
            joined[-1].extend(p[1:])
        else:
            joined.append(p)
    return joined
