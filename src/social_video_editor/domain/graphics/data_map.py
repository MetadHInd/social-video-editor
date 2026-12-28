"""`map` in the solid look: countries as thick plates over a lit sea, pins that land on them and a marker that draws the way
while the camera goes with it and opens at the end, when the names and the distance are read.

The ground (sea, plates, walls, borders) is one flat page seen from above, drawn once (canvas.page) and laid in perspective
in each frame: a plate of height h is drawn on it with its top moved h / tan(pitch) to the back, which is where the camera
sees it. Only what moves is drawn each time: the way, the pins, the names, the waves, the clouds and the plate that rises.

The projection is Lambert's azimuthal equal-area one around the middle of what is shown (domain/geo.Lambert): right for a
region as for a continent, near the poles and across 180°. World units: x to the east, z to the south, y up; `self.km`
kilometers each.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

import numpy as np

from .. import geo
from ..atlas import CITY, COUNTRY, REGION, Place, as_said, pieces_of
from ..models import PlanError
from . import kit, motion, sets, solids, space
from .amounts import Amount, read_amount
from .canvas import PAGE_PIXELS, Canvas
from .colors import contrast, mix, to_oklab
from .data_diagram import _hits, _View
from .links import figures, wordless
from .paths import Path, Point, circle, dashes, oval, poly, rect
from .scene import Scene, template
from .spec import number
from .theme import ink

Box = tuple[float, float, float, float]
MOST = 8                        # places
FOV = 24.0
RATE = 60                       # the way of the camera is worked out this many times a second
RISE, TALL = 0.10, 0.34         # how thick a country is, and how much more the one that rises
FEWEST_KM = 6.0                 # a view is never narrower than this
AROUND_KM = 90.0                # places near each other are seen with this much land around them…
AROUND = 3.4                    # …or this many times what they take
TOO_SHORT = 0.5                 # km: a trip shorter than this is not one, and places nearer than this are one pin
NO_SHAPE = 5.0                  # km across: a smaller country has no true shape in the data: a pin says where it is
TINY = 60.0                     # km: what rises and reaches less than this is first seen with what is around it
DRIFT = 0.036                   # the camera goes on this much (of its scale) from when all is read to the cut
NOTHING = ("-", "no", "none", "ninguna", "ninguno")
WHERE = "Graphic 'map'"
SAID = {"es": {"straight": "en línea recta", "legs": "tramos en línea recta", "route": "siguiendo la ruta"}, "en": {"straight": "in a straight line", "legs": "in straight legs", "route": "along the route"}}


@dataclass
class Pin:
    name: str
    at: geo.LonLat
    place: Place
    spot: Point = (0.0, 0.0)            # on the board (x, z)
    lands: float = 0.2                  # second
    side: tuple[float, float] = (1.0, 0.0)
    rows: tuple = ()
    size: float = 0.0


@template("map")
class Map(Scene):
    """from · to · via · places · route · highlight · distance · unit · zoom · title · kicker · label · source · times · color"""

    camera = "none"                                        # it has its own (an asked `camera` still moves the picture)
    default_dur = 5.0
    scales = (1.0,)
    still_place = True
    own_picture = True                                     # the board fills the frame: no footage behind it
    beat_share = 0.6
    pitch = 52.0
    solid = True

    # ── reading ──────────────────────────────────────────────────────────────
    def layout(self) -> None:
        st, sp = self.st, self.spec
        if st.atlas is None:
            raise PlanError(f"{WHERE}: there is no map data on this stage")
        self.atlas, self.told = st.atlas(), []
        self.color = ink(st.theme, sp.get("color"))[0]
        self.other = solids.other_ink(st, self.color)
        self._read()
        self._times()
        self._measure()
        self._compose()
        self._board()
        self.subjects: list[int] = [-1]                               # (known once the ground is there: _decor)
        self.spare = [0.0, 0.0, 0.0, 0.0]                             # room for the names, on each side of the last picture
        for _ in range(8):
            self._journey()
            self._place_names()
            if not self._make_room():
                break
        self._decor()
        self.block = (0.0, 0.0)

    def _read(self) -> None:
        sp, lang = self.spec, self.st.language
        given = {k: str(sp.get(k)).strip() for k in ("from", "to", "via", "highlight", "route") if sp.get(k) not in (None, "", [])}
        stops, kinds = self._several(sp.get("places"))
        if not given and not stops:
            raise PlanError(f"{WHERE} needs a place: 'from' and 'to', 'places', 'route' (a GeoJSON or GPX file) or 'highlight'")
        between, between_kinds = self._several(sp.get("via"))
        if between and (stops or "route" in given or not ("from" in given and "to" in given)):
            raise PlanError(f"{WHERE}: 'via' has the stops between 'from' and 'to', and goes only with them")
        if len(between) > MOST - 2:
            raise PlanError(f"{WHERE} takes 1 to {MOST - 2} stops in 'via', not {len(between)}")
        if len(stops) > MOST:
            raise PlanError(f"{WHERE} takes 1 to {MOST} places, not {len(stops)}")
        self.route: list[list[geo.LonLat]] = []
        self.pins: list[Pin] = []
        self.ends: tuple[Pin, Pin] | None = None
        self.by_land = "route" in given
        self.legs, passed = np.array([0.0, 1.0]), []                  # the shares of the way at which it touches the ground
        if self.by_land:
            text = self.st.read(given["route"])
            if text is None:
                raise PlanError(f"{WHERE}: the route file '{given['route']}' is not there or is not a text (GeoJSON or GPX, in the project's folder)")
            try:
                self.route = geo.read_route(text, given["route"].replace("\\", "/").rpartition("/")[2])
            except PlanError as e:
                raise PlanError(f"{WHERE}: {e}") from None
            ends = []
            for key, at in (("from", self.route[0][0]), ("to", self.route[-1][-1])):       # only the names of its two ends
                name = given.get(key, "").partition("@")[0].partition(",")[0].strip()
                ends.append(Pin(name, at, Place("", -1, name, name, at)))
            self.ends = (ends[0], ends[1])
            if len(self.route) > 1:
                self.told.append(f"map: the route has {len(self.route)} separate pieces, and the marker jumps from one to the next")
        elif "from" in given or "to" in given:
            if not ("from" in given and "to" in given):
                raise PlanError(f"{WHERE}: a trip needs both 'from' and 'to' (one place alone goes in 'places')")
            self.ends = (self._pin(given["from"], "from"), self._pin(given["to"], "to"))
            apart = geo.haversine(self.ends[0].at, self.ends[1].at)
            if apart < 0.005:
                raise PlanError(f"{WHERE}: 'from' and 'to' are the same place ({given['from']})")
            if apart < TOO_SHORT:
                raise PlanError(f"{WHERE}: the trip is too short for a map: {1000 * apart:.0f} m from '{given['from']}' to '{given['to']}' "
                                f"(show it as one place, in 'places')")
            passed = [self._pin(text, "via", between_kinds) for text in between]
            way = [self.ends[0], *passed, self.ends[1]]
            close = next((q for p, q in zip(way, way[1:]) if geo.haversine(p.at, q.at) < TOO_SHORT), None)
            if close:
                raise PlanError(f"{WHERE}, via: '{close.name}' is where the trip already was")
            twice = next((q for k, q in enumerate(way) if any(geo.haversine(p.at, q.at) < TOO_SHORT for p in way[:k])), None)
            if twice:
                raise PlanError(f"{WHERE}, via: '{twice.name}' is twice in the trip, and each place goes once")
            if passed and len(pieces_of(sp.get("times"))) > 2:
                raise PlanError(f"{WHERE}: times are the seconds it leaves and arrives (\"0.5, 3\"); the stops come on the way")
            legs = [geo.great_circle(p.at, q.at) for p, q in zip(way, way[1:])]
            self.route = [[*legs[0], *(p for leg in legs[1:] for p in leg[1:])]]
            far = np.cumsum([0.0, *(geo.along(leg)[-1] for leg in legs)])
            self.legs = far / far[-1]
        self.pins, self.kept = [*(self.ends or ()), *passed], []
        for k, text in enumerate(stops):                             # places (almost) on the same spot are one pin with their names
            p = self._pin(text, "places", kinds)
            same = next((q for q in self.pins if geo.haversine(p.at, q.at) < TOO_SHORT), None)
            if same is None:
                self.pins.append(p)
                self.kept.append(k)
            elif p.name and geo.plain(p.name) not in (geo.plain(x) for x in same.name.split(" / ")):
                same.name = f"{same.name} / {p.name}" if same.name else p.name
        self.risen = self.atlas.find(given["highlight"], lang, f"{WHERE}, highlight", (COUNTRY, REGION)) if "highlight" in given else None
        self.named = as_said(given["highlight"], self.risen, lang) if self.risen else ""
        self.tiny = False
        if self.risen and self._across(self.risen) < NO_SHAPE:
            self.tiny = True
            if all(geo.haversine(self.risen.at, q.at) >= TOO_SHORT for q in self.pins):
                self.pins.append(Pin(self.named, self.risen.at, self.risen))
                self.kept.append(len(stops))
            self.risen = None
        z = 1.0 if sp.get("zoom") in (None, "") else number(sp["zoom"])
        if z is None or not 0.2 <= z <= 8:
            raise PlanError(f"{WHERE}: zoom goes from 0.2 (further) to 8 (nearer), 1 is the usual one, not {sp['zoom']!r}")
        self.zoom = z

    def _several(self, value) -> tuple[list[str], tuple]:
        """(the places written in a key, the kinds they can be of)."""
        stops, kinds = pieces_of(value), (CITY, COUNTRY, REGION)
        if len(stops) == 2 and not any(c in str(value) for c in "@;|") and not isinstance(value, (list, tuple)):
            whole = ", ".join(stops)                                 # "Cusco, Peru" is one place, not two
            got = self.atlas.called(whole, self.st.language)
            if len(got) == 1 and got[0].kind == REGION and self._neighbours(*stops):
                kinds = (COUNTRY,)                                   # …but "Luxembourg, Belgium" are two countries
            elif len(got) == 1:
                stops = [whole]
        return stops, kinds

    def _pin(self, text: str, key: str, kinds: tuple = (CITY, COUNTRY, REGION)) -> Pin:
        p = self.atlas.find(text, self.st.language, f"{WHERE}, {key}", kinds)
        return Pin(p.es if not p.kind else as_said(text, p, self.st.language), p.at, p)

    def _neighbours(self, *names: str) -> bool:
        """Whether two names are of countries with a border in common."""
        some = [self.atlas.called(n, self.st.language, (COUNTRY,)) for n in names]
        return all(len(x) == 1 for x in some) and self.atlas.touch(some[0][0].index, some[1][0].index)

    def _across(self, place: Place) -> float:
        """The side (km) of a square as large as a country or a region; 0 when the data has no line of it."""
        lines = self.atlas.lines(geo.Lambert(place.at), 0.0, (-1.0, -1.0, 1.0, 1.0), only=place)
        rings = lines.country(place.index) if place.kind == COUNTRY else lines.region(place.index)
        return math.sqrt(sum(abs(float((r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]).sum() / 2)) for r in rings))

    def _times(self) -> None:
        dur, trip = self.dur, bool(self.ends)
        alone = len(self.pins) - 2 * trip
        self.leaves, self.arrives = min(0.5, 0.12 * dur), 0.0
        rest = min(max(1.5, 0.32 * dur), 0.5 * dur)
        self.arrives = max(min(self.leaves + 4.0, dur - rest), self.leaves + 0.2)
        if trip:
            given = pieces_of(self.spec.get("times")) if not isinstance(self.spec.get("times"), (int, float)) else [self.spec["times"]]
            if given:
                got = [number(v) for v in given[:2]]
                if any(v is None or v < 0 for v in got) or len(got) > 1 and got[1] <= got[0]:
                    raise PlanError(f"{WHERE}: times are the seconds it leaves and arrives (\"0.5, 3\"), not '{self.spec['times']}'")
                self.leaves = min(got[0], max(dur - 0.7, 0.0))
                self.arrives = min(got[1], dur - 0.3) if len(got) > 1 else max(self.arrives, self.leaves + 0.4)
                self.arrives = max(self.arrives, self.leaves + 0.2)
            self.pins[0].lands, self.pins[1].lands = 0.12, self.arrives
            when = np.linspace(self.leaves, self.arrives, 200)
            for i, p in enumerate(self.pins[2:]):                     # a stop, when the marker is there; any other, on the way
                if len(self.legs) > 2:
                    p.lands = float(np.interp(self.legs[i + 1], [self._gone(x) for x in when], when))
                else:
                    p.lands = self.leaves + (self.arrives - self.leaves) * (i + 1) / (alone + 1)
        elif alone:
            given = self.spec.get("times")
            each = given if isinstance(given, (list, tuple)) else [] if given is None or isinstance(given, (int, float)) else pieces_of(given)
            if len(self.kept) < len(each):
                given = [v for k, v in enumerate(each) if k in self.kept]
            at = sets.times({"times": given}, alone, dur, "map", first=0.3, step=max(0.35, min(0.8, 0.5 * dur / alone)), rest=max(0.9, 0.25 * dur))
            for p, a in zip(self.pins, at):
                p.lands = a
        self.follows = trip and dur >= 2.6 and self.arrives - self.leaves >= 0.9
        last = max([p.lands for p in self.pins] or [0.0])
        self.rises = 0.05, min(0.9, 0.4 * dur)
        if trip:
            self.settle = self.calm = min(self.arrives + (1.0 if self.follows else 0.5), dur)
            self.drift = 0.0
        else:                                                         # all is there at `calm`, and the camera goes on slowly until the cut
            self.calm = self.entrance = min(max(last + 0.5, min(0.5 * dur, 2.6)), dur)
            self.settle = dur
            self.drift = min(DRIFT * dur / max(dur - self.calm, 0.1), 2.4 * DRIFT)
        self.late = max(0.6 * dur, self.calm)                         # when a light goes along the borders

    # ── what is said ─────────────────────────────────────────────────────────
    def _measure(self) -> None:
        """The figure: the one given, or the kilometers measured. What was measured says how."""
        sp, lang = self.spec, self.st.language
        said, unit = sp.get("distance"), str(sp.get("unit") or "").strip()
        self.amount: Amount | None = None
        self.figure_before = self.figure_after = self.note = ""
        self.lengths = [geo.along(p) for p in self.route]
        self.long_km = float(sum(w[-1] for w in self.lengths))
        hidden = said is False or str(said or "").strip().lower() in NOTHING
        if said not in (None, "") and not hidden:
            self.amount = read_amount(said, lang, f"{WHERE}, distance")
            self.figure_after = "" if self.amount.after.strip() else " " + (unit or "km")
        elif self.ends and not hidden and (self.by_land or all(p.place.kind in ("", CITY) for p in (self.ends if len(self.legs) == 2 else self.pins))):
            name = geo.distance_unit(unit or "km")
            if name is None:
                raise PlanError(f"{WHERE}: the distance can be measured in km or mi, not in '{unit}' (write the figure in 'distance')")
            value = self.long_km / (geo.MILE_KM if name == "mi" else 1.0)
            places = 1 if value < 10 else 0
            value = round(value, places) if value < 1000 else round(value, -1)        # (two centers of cities: no more is known)
            self.amount = Amount("", value, "", places)
            self.figure_before, self.figure_after = "≈ ", f" {name}"
            self.note = SAID[lang]["route" if self.by_land else "legs" if len(self.legs) > 2 else "straight"]
        self.label = str(sp.get("label") or "").strip()
        if self.amount is None and self.label:                       # a figure said in the label is the figure: "51 million people"
            m = re.match(r"([^\w\s]?\s?[-+]?\d[\d.,]*\s?[%°]?)(?:\s+(.*))?$", self.label, re.S)
            if m and not re.fullmatch(r"1\d{3}|20\d\d|2100", m[1].strip()):         # (a bare year is not a quantity)
                try:
                    self.amount, self.label = read_amount(m[1].strip(), lang, f"{WHERE}, label"), (m[2] or "").strip()
                except PlanError:
                    pass

    def _figure(self, share: float = 1.0) -> str:
        a = self.amount
        value = a.value if share >= 1 else a.value * share
        return f"{self.figure_before}{a.written(value, self.st.language)}{self.figure_after}"

    # ── where things go ──────────────────────────────────────────────────────
    def _compose(self) -> None:
        """The title, the figure and the room left for the map. A wide frame has its words in a column on the left."""
        st, sp = self.st, self.spec
        x0, y0, x1, y1 = st.safe
        self.wide_frame, tall = st.W >= 1.3 * st.H, st.H >= 1.3 * st.W
        self.kicker, self.source = str(sp.get("kicker") or "").strip(), str(sp.get("source") or "").strip()
        words = bool(sp.get("title") or self.kicker or self.amount or self.label)
        column = 0.37 * st.safe_w if self.wide_frame and words else st.safe_w
        kick = st.px(66) if self.kicker else 0.0
        self.head = solids.Heading(self, st.px(108 if tall else 96 if self.wide_frame else 84), 3 if self.wide_frame else 2 if tall else 1,
                                   at=(x0, y0 + kick), width=column)
        self.kicker_at = (x0, y0 + st.px(24))
        top = self.head.bottom if self.head.rows else y0 + kick
        low = y1
        # the plate of the figure
        self.big = st.px(118 if tall else 104 if self.wide_frame else 80)
        self.small = max(st.px(42 if tall else 38 if self.wide_frame else 34), solids.least(st))
        pad, most = st.px(34 if tall else 28), column - st.px(20)
        self.figure_text = self._figure() if self.amount else ""
        if self.figure_text:
            self.big = kit.fit_size(st, self.figure_text, "number", self.big, most - 2 * pad)
        self.notes: list[str] = []
        for text in (self.note, self.label):
            if text:
                rows, size = solids.fitted(st, text, "label", self.small, most - 2 * pad, 2)
                self.small = min(self.small, size)
                self.notes += rows
        # the source is the last row of the plate, or has one of its own
        self.source_rows, self.source_size = solids.fitted(st, self.source, "label", solids.least(st), most - 2 * pad, 2) if self.source else ([], 0.0)
        c = st.theme["colors"]
        self.source_ink = next((x for k in (0.4, 0.3, 0.2, 0.1) if contrast(x := mix(c["ink"], c["paper"], k), c["paper"]) >= 5), c["ink"])
        self.card: Box | None = None
        self.source_plate: Box | None = None
        if self.source_rows and not (self.figure_text or self.notes):
            w = max(st.measure(r, "label", self.source_size) for r in self.source_rows) + 1.2 * pad
            h = (len(self.source_rows) * 1.2 + 0.5) * self.source_size
            self.source_plate = (x0, y1 - h, x0 + w, y1)
            if not (self.wide_frame and words):
                low = y1 - h - st.px(10)
        if self.figure_text or self.notes:
            w = max([st.measure(self.figure_text, "number", self.big) if self.figure_text else 0.0, *(st.measure(r, "label", self.small) for r in self.notes),
                     *(st.measure(r, "label", self.source_size) for r in self.source_rows)]) + 2 * pad
            h = (0.86 * self.big if self.figure_text else 0.0) + len(self.notes) * 1.2 * self.small + 1.5 * pad + (0.1 * self.big if self.figure_text and self.notes else 0.0)
            h += (1.2 * len(self.source_rows) + 0.3) * self.source_size if self.source_rows else 0.0
            if self.wide_frame:
                cy = min(max((top + low) / 2 + st.px(40), top + st.px(44) + h / 2), low - h / 2)
                self.card = (x0, cy - h / 2, x0 + w, cy + h / 2)
            else:
                self.card = (x0, low - h, x0 + w, low)
        self.papers = [b for b in (self.card, self.source_plate) if b]
        self.pad = pad
        self.words_right = x0 + column if self.wide_frame and words else 0.0
        gap = st.px(26)
        if self.wide_frame:
            self.area = (x0 + column + st.px(60) if words else x0, y0, x1, y1)
        else:
            self.area = (x0, top + gap if self.head.rows or self.kicker else y0, x1, (self.card[1] if self.card else low) - gap)
        self.under = kit.caption_box(st, str(sp["caption"]))[1] if sp.get("caption") else float(st.H)
        if self.under - gap < self.area[3]:
            self.area = (*self.area[:3], self.under - gap)

    # ── the board ────────────────────────────────────────────────────────────
    def _board(self) -> None:
        """The flat map: its center, its scale and the countries that are the subject."""
        points = [p.at for p in self.pins] + [q for line in self.route for q in line[::max(1, len(line) // 200)]]
        mine = None
        if self.risen:
            mine = self._main_part(self.risen)
            points += mine[2]
        center, wide = geo.middle(points)
        if wide > 100:
            self.told.append("map: these places are all around the world, so the shapes near the edges are stretched")
        lone = self.pins[0] if len(self.pins) == 1 and not self.risen else None
        radius = wide * math.pi / 180 * geo.EARTH_KM
        self.home_km, self.reach = 0.0, mine[1] if mine else 0.0
        self.least_km = FEWEST_KM                                     # how much is seen across, at least
        if not self.risen:
            self.least_km = max(FEWEST_KM, min(AROUND_KM, AROUND * 2 * radius))
        elif self.reach < TINY:
            self.least_km = max(FEWEST_KM, 4.4 * self.reach)
        if lone:
            home = self._land_of(lone)
            if home is not None:
                there, reach, edge = self._main_part(home)
                self.home_km = min(max(reach, 120.0), 2000.0)
                off = geo.haversine(there, lone.at)                   # the country is seen in the first picture, the place is in the middle of the last
                radius = self.home_km + min(off, self.home_km) * 0.3
            else:
                radius = 600.0
                self.home_km = radius
        self.flat = geo.Lambert(center)
        self.km = max(radius, 0.3 * self.least_km, FEWEST_KM / 2) / 5
        for p in self.pins:
            p.spot = self._spot(p.at)
        # the way, in the units of the board, with the share of the distance at each point
        self.ways, walked = [], 0.0
        for line, far in zip(self.route, self.lengths):
            xy = self.flat(line) / self.km
            self.ways.append((np.stack([xy[:, 0], -xy[:, 1]], axis=1), (walked + far) / max(self.long_km, 1e-9)))
            walked += float(far[-1])
        self.main = np.zeros((0, 2))
        if mine:
            xy = self.flat(mine[2]) / self.km
            self.main = np.stack([xy[:, 0], -xy[:, 1]], axis=1)

    def _spot(self, at: geo.LonLat) -> Point:
        x, y = self.flat.one(at)
        return x / self.km, -y / self.km

    def _main_part(self, place: Place) -> tuple[geo.LonLat, float, list]:
        """(middle, reach in km, some points of its border) of the largest piece of a country or a region and what is near
        it: France without Guiana, the United States without Hawaii. What is far is drawn, but not framed."""
        flat = geo.Lambert(place.at)
        for km in (25.0, 4.0, 0.0) if place.kind == COUNTRY else (4.0, 0.0):        # (a small one is lost with less detail)
            lines = self.atlas.lines(flat, km, (-1.0, -1.0, 1.0, 1.0), only=place)
            rings = lines.country(place.index) if place.kind == COUNTRY else lines.region(place.index)
            rings = [r for r in rings if np.hypot(r[:, 0], r[:, 1]).max() < 1.01 * flat.rim]
            if rings and max(float(np.ptp(r, axis=0).max()) for r in rings) > 20 * km:
                break
        if not rings:
            return place.at, 60.0, [flat.back(x, y) for x, y in ((-40, 0), (40, 0), (0, -40), (0, 40))]
        size = [abs(float((r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]).sum() / 2)) for r in rings]
        big = rings[int(np.argmax(size))]
        mid = (big.max(axis=0) + big.min(axis=0)) / 2
        reach = float(np.linalg.norm(big - mid, axis=1).max())
        kept = [r for r, s in zip(rings, size) if s >= 0.3 * max(size) or float(np.linalg.norm(r - mid, axis=1).max()) < 1.45 * reach]
        every = np.concatenate(kept)
        hull = space._hull([tuple(p) for p in every.tolist()])
        around = [flat.back(x, y) for x, y in hull]
        there, wide = geo.middle(around)
        return there, wide * math.pi / 180 * geo.EARTH_KM, around

    def _land_of(self, pin: Pin) -> Place | None:
        """The country a pin is in."""
        if pin.place.country >= 0:
            return self.atlas.place(COUNTRY, pin.place.country)
        flat = geo.Lambert(pin.at)
        found = self.atlas.lines(flat, 4.0, (-600.0, -600.0, 600.0, 600.0)).holding(0.0, 0.0)
        return None if found is None else self.atlas.place(COUNTRY, found)

    # ── the camera ───────────────────────────────────────────────────────────
    def _air(self, u):
        """How high the way is at the share `u` of it (0 on the ground): one jump from each stop to the next one."""
        if self.by_land:
            return 0.0 * u
        long = np.diff(self.legs)
        k = np.clip(np.searchsorted(self.legs, u, "right") - 1, 0, len(long) - 1)
        v = (u - self.legs[k]) / long[k]
        return self.arc * (long[k] / long.max()) * 4 * v * (1 - v)

    def _on_way(self, u: float) -> tuple[float, float, float]:
        """The point of the way at the share `u` (x, y, z)."""
        u = min(max(u, 0.0), 1.0)
        way, far = next(((w, f) for w, f in self.ways if u <= f[-1] + 1e-9), self.ways[-1])
        x, z = float(np.interp(u, far, way[:, 0])), float(np.interp(u, far, way[:, 1]))
        return self._raised(x, z, self._air(u))

    def _raised(self, x: float, z: float, high: float) -> tuple[float, float, float]:
        return x, self.floor + high, z

    def _gone(self, t: float) -> float:
        """The share of the way that is done."""
        return motion.ease_in_out(motion.progress(t, self.leaves, self.arrives - self.leaves))

    def _fit(self, points: np.ndarray, area: Box, pitch: float, least_km: float = 0.0) -> tuple:
        """The nearest place of the camera from which the points are inside the area, and `least_km` are seen across:
        (x, z, log distance, cx, cy, pitch)."""
        st = self.st
        mid = (points.max(axis=0) + points.min(axis=0)) / 2
        base = space.Camera(0.0, pitch, 10.0, (float(mid[0]), 0.0, float(mid[2])), FOV, size=max(st.W, st.H))

        def bounds(far: float) -> Box:
            on = _View(replace(base, distance=far))(points)
            return on[:, 0].min(), on[:, 1].min(), on[:, 0].max(), on[:, 1].max()

        near, far = max(0.05, base.focal * least_km / self.km / min(st.W, st.H)), 400.0
        for k in range(30):
            d = math.sqrt(near * far) if k else near
            b = bounds(d)
            if b[2] - b[0] <= area[2] - area[0] and b[3] - b[1] <= area[3] - area[1]:
                far = d
            else:
                near = d
        b = bounds(far)
        return (float(mid[0]), float(mid[2]), math.log(far), (area[0] + area[2] - b[0] - b[2]) / 2, (area[1] + area[3] - b[1] - b[3]) / 2, pitch)

    def _least_far(self, shot: tuple, km: float) -> tuple:
        """The shot, not nearer than a view `km` wide."""
        focal = space.Camera(size=max(self.st.W, self.st.H), fov=FOV).focal
        return (*shot[:2], max(shot[2], math.log(focal * km / self.km / min(self.st.W, self.st.H))), *shot[3:])

    def _journey(self) -> None:
        """The three shots — the one it opens with, the one that goes with the marker and the last one, where everything is
        read — and the way of the camera between them."""
        st, z = self.st, self.zoom
        self.floor = RISE if self.solid else 0.0
        self.tallest = TALL if self.solid else 0.0
        self.pin_high = st.px(96 if not self.wide_frame else 84)
        x0, y0, x1, y1 = self.area
        side = min(st.px(80), 0.12 * (x1 - x0))
        a, b, c, d = self.spare
        inner = (x0 + side + a, y0 + (min(self.pin_high * 1.25, 0.3 * (y1 - y0)) if self.pins else st.px(30)) + b,
                 x1 - side - c, y1 - min(st.px(60), 0.12 * (y1 - y0)) - d)
        inner = (min(inner[0], inner[2] - st.px(60)), min(inner[1], inner[3] - st.px(60)), inner[2], inner[3])
        self.arc = 0.0
        if self.ends and not self.by_land:
            way = [self.pins[0], *self.pins[2:len(self.legs)], self.pins[1]]
            self.arc = min(0.24 * max(math.dist(p.spot, q.spot) for p, q in zip(way, way[1:])), 2.4)
        lone = len(self.pins) == 1 and not self.risen
        pts = [(x, self.floor, y) for x, y in (p.spot for p in self.pins)]
        for k in range(33 if self.ends else 0):
            pts.append(self._on_way(k / 32))
        pts += [(x, self.floor, y) for x, y in self.main.tolist()]
        if lone:
            r = self.home_km / self.km
            (cx, cz), some = self.pins[0].spot, np.linspace(0, 2 * math.pi, 25)
            ring = lambda k: np.stack([cx + k * r * np.cos(some), np.full(25, self.floor), cz + k * r * np.sin(some)], axis=1)
            last = self._fit(ring(0.62 / z), inner, self.pitch)
            first = self._fit(ring((2.3 if self.tiny else 1.25) / min(z, 1.6)), self.area, self.pitch)
            first = (*first[:3], last[3], last[4], first[5] + (4.0 if self.solid else 0.0))
        else:
            last = self._fit(np.array(pts, float), inner, self.pitch, self.least_km)
            if self.risen and not self.pins:
                last = (*last[:2], last[2] - math.log(z) + 0.05, *last[3:])
            else:                                                     # nearer would leave something out
                last = (*last[:2], last[2] - math.log(min(z, 1.0)), *last[3:])
            back = 0.42 if self.risen and not self.pins else 0.24
            first = (last[0], last[1], last[2] + back, *last[3:5], self.pitch + (4.0 if self.solid else 0.0))
            if self.risen and self.reach < TINY:                      # it is seen where it is, and then from near
                first = self._least_far(first, 3.0 * TINY)
        self.last = self._least_far(last, FEWEST_KM)
        self.first = first if first[2] > self.last[2] else (*first[:2], self.last[2] + 0.25, *first[3:])
        near = self.last[2] + math.log(0.62)
        self.beside = (0.0, 0.0, near, (x0 + x1) / 2, y0 + 0.56 * (y1 - y0), self.pitch - (3.0 if self.solid else 0.0))
        # where the camera looks while it goes along: at the marker, smoothly and a little ahead
        n = max(int(self.dur * RATE) + 2, 4)
        at = np.array([self._on_way(self._gone(i / RATE + 0.1)) if self.ends else (self.last[0], 0.0, self.last[1]) for i in range(n)], float)[:, [0, 2]]
        pad = int(0.8 * RATE)
        bell = np.exp(-0.5 * (np.arange(-pad, pad + 1) / (0.22 * RATE)) ** 2)
        bell /= bell.sum()
        self._way = np.stack([np.convolve(np.concatenate([np.full(pad, v[0]), v, np.full(pad, v[-1])]), bell, "valid") for v in at.T], axis=1)
        self.final = self._at(self.dur)

    def _shot(self, t: float) -> tuple:
        def between(a: tuple, b: tuple, p: float) -> tuple:
            return tuple(u + (v - u) * p for u, v in zip(a, b))

        if not self.follows:
            length = max(self.calm, 0.4)
            p = 1 - (1 - motion.clamp01((t + 0.12) / (length + 0.12))) ** 2.6         # moving at the cut, and it comes to rest
            return between(self.first, self.last, p)
        i = min(max(t * RATE, 0.0), len(self._way) - 1.001)
        k = int(i)
        x, zz = (self._way[k] + (self._way[k + 1] - self._way[k]) * (i - k)).tolist()
        here = (x, zz, *self.beside[2:])
        come = self.leaves + 0.35 * (self.arrives - self.leaves)
        shot = between(self.first, here, 1 - (1 - motion.clamp01((t + 0.12) / (come + 0.12))) ** 2.4)
        away = motion.progress(t, self.arrives - 0.25, self.calm - self.arrives + 0.25)
        return between(shot, self.last, away * away * away * (away * (6 * away - 15) + 10))

    def _at(self, t: float) -> _View:
        """The camera at `t`."""
        on = self.drift * (1 - motion.clamp01(t / self.dur))          # (all along, so it never starts nor stops)
        t = min(t, self.calm)
        x, z, far, cx, cy, pitch = self._shot(t)
        far += on
        rest = 1 - motion.clamp01(t / max(self.calm, 0.01))
        yaw = -5.0 * rest ** 1.5 if self.solid else 0.0
        return _View(space.Camera(yaw, pitch, math.exp(far), (x, 0.0, z), FOV, center=(cx, cy), size=max(self.st.W, self.st.H)))

    # ── the ground, drawn once ───────────────────────────────────────────────
    def _colors(self) -> None:
        p, c = solids.palette(self.st), self.st.theme["colors"]
        self.deep, light = sorted((c["paper"], c["ink"]), key=lambda x: to_oklab(x)[0])     # (a theme may have dark plates with light letters)
        if p.light:
            self.sea, self.sea_lit = mix(c["bg"], c["ghost_a"], 0.42), mix(c["bg"], c["ghost_a"], 0.24)
            self.land, self.wall, self.edge = mix(light, c["muted"], 0.24), mix(c["muted"], self.deep, 0.12), "#FFFFFF"
            self.groove = mix(c["muted"], c["bg"], 0.35)
        else:
            self.sea, self.sea_lit = mix(c["bg"], c["ghost_a"], 0.26), mix(c["bg"], c["ghost_a"], 0.62)
            self.land, self.wall, self.edge = mix(p.calm, light, 0.12 if light == c["paper"] else 0.4), mix(p.calm, c["bg"], 0.62), light
            self.groove = mix(p.calm, c["bg"], 0.55)
        self.dark = c["bg"] if not p.light else mix(c["muted"], self.deep, 0.4)
        self.shade = self.dark if not p.light else mix(self.sea, "#000000", 0.4)

    def _decor(self) -> None:
        """The page of the ground: as large as all the camera sees, at the size it is seen from the nearest."""
        st = self.st
        self._colors()
        views = [self._at(self.dur * k / 40) for k in range(41)] + [self._at(self.calm)]
        m = st.px(30)
        spots = [v.ground(x, y) for v in views for x in (-m, st.W + m) for y in (-m, st.H + m)]
        (xa, xb), (za, zb) = ((min(v), max(v)) for v in zip(*spots))
        self.page_box = (xa, za, xb, zb)
        self.page_unit = min(max(v.cam.focal / v.cam.distance for v in views), 9000 / max(xb - xa, zb - za))
        self.lift = 1 / math.tan(math.radians(self.pitch)) if self.solid else 0.0
        pixel = self.km / self.page_unit                              # km in a pixel of the nearest view
        box = (xa * self.km, -zb * self.km, xb * self.km, -za * self.km)
        room = 0.5 * max(box[2] - box[0], box[3] - box[1])
        box = (box[0] - room, box[1] - room, box[2] + room, box[3] + room)
        self.shapes = self.atlas.lines(self.flat, 0.9 * pixel, box)
        self.near = False
        self.subjects = self._subjects()
        if self.pins and self._covered() > 0.62:                      # all is one country: its regions are the pieces then
            self.near = True
            self.shapes = self.atlas.lines(self.flat, 0.9 * pixel, box, regions=True)
            self.subjects = self._subjects()
            if self._covered() > 0.62:                                # …and one of them is all too: it says nothing in a color
                self.subjects = []
        self.plate = self._risen_plate(pixel)
        self.borders = self._long_borders()
        self.fine = self._fine_lines(pixel)
        self._name_land()
        self._sea_life()

    def _subjects(self) -> list[int]:
        """The countries the graphic is about: where the pins are, or where the way starts and ends."""
        out = []
        for p in self.pins:
            i = p.place.region if self.near else p.place.country
            if i < 0:
                i = self.shapes.holding(p.spot[0] * self.km, -p.spot[1] * self.km)
            if i is not None and i not in out:
                out.append(i)
        return out

    def _covered(self) -> float:
        """The share of the last picture that the countries of the graphic take."""
        x0, y0, x1, y1 = self.area
        spots = [self.final.ground(x0 + (x1 - x0) * (i + 0.5) / 8, y0 + (y1 - y0) * (j + 0.5) / 8) for i in range(8) for j in range(8)]
        return float(self.shapes.within(np.array([(x, -z) for x, z in spots]) * self.km, self.subjects).mean())

    def _risen_plate(self, pixel: float) -> list[np.ndarray]:
        """The closed lines of what rises (x, z), as fine as it can be drawn in each frame."""
        if not self.risen:
            return []
        p, km = self.risen, 0.8 * pixel
        while True:
            lines = self.atlas.lines(self.flat, km, (-1.0, -1.0, 1.0, 1.0), only=p)
            rings = lines.country(p.index) if p.kind == COUNTRY else lines.region(p.index)
            if sum(len(r) for r in rings) <= 2600 or km > 500:
                break
            km *= 1.5
        self.inside = [np.stack([q[:, 0], -q[:, 1]], axis=1) / self.km for q in lines.inner(p.index)] if p.kind == COUNTRY else []
        if sum(len(q) for q in self.inside) > 2200:
            self.inside = []
        return [np.stack([r[:, 0], -r[:, 1]], axis=1) / self.km for r in rings]

    def _long_borders(self) -> list[tuple[np.ndarray, np.ndarray, float]]:
        """The lines a light goes along: the longest one of what rises, or of each country with a pin: (points, share of its
        length at each one, height)."""
        if self.ends:
            return []
        high = self.floor + self.tallest if self.plate else 1.75 * self.floor
        groups = [self.plate] if self.plate else [[np.stack([r[:, 0], -r[:, 1]], axis=1) / self.km for r in self.shapes.country(i)] for i in self.subjects]
        out = []
        for rings in groups:
            if not rings:
                continue
            ring = max(rings, key=lambda r: float(np.linalg.norm(np.diff(r, axis=0), axis=1).sum()))
            ring = ring[np.unique(np.linspace(0, len(ring) - 1, 700).astype(int))]
            walked = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))]
            out.append((ring, walked / max(walked[-1], 1e-9), high))
        return out

    def _fine_lines(self, pixel: float) -> list[tuple[np.ndarray, str, float]]:
        """The borders and coasts of the last picture, drawn again over a page that is too large to have them sharp."""
        xa, za, xb, zb = self.page_box
        drawn = min(self.page_unit, math.sqrt(PAGE_PIXELS / ((xb - xa) * (zb - za))))              # pixels in a unit of the page
        if 1.4 * drawn > self.final.cam.focal / self.final.cam.distance:
            return []
        out = []
        for lines, color, wide in ((self.shapes.between(), self.groove, 4.2), (self.shapes.coasts(), self.edge, 2.4)):
            for q in lines:
                p = np.stack([q[:, 0], np.full(len(q), self.floor * self.km), -q[:, 1]], axis=1) / self.km
                on = self._at(self.calm)(p)
                if ((on[:, 0] > -self.st.W) & (on[:, 0] < 2 * self.st.W) & (on[:, 1] > -self.st.H) & (on[:, 1] < 2 * self.st.H)).any():
                    out.append((p, color, wide))
        return out

    def _paper(self, line: np.ndarray, high: float = 0.0) -> np.ndarray:
        """Kilometers of the flat map → pixels of the page, `high` units over the sea."""
        s, (xa, za, _, _) = self.page_unit, self.page_box
        return np.stack([(line[:, 0] / self.km - xa) * s, (-line[:, 1] / self.km - za - high * self.lift) * s], axis=1)

    def _draw_page(self, cv: Canvas) -> None:
        s = self.page_unit
        (xa, za, xb, zb), L = self.page_box, self.shapes
        W, H = (xb - xa) * s, (zb - za) * s
        whole = rect(0, 0, W, H)
        px = s * self.last_size                                       # a pixel of the last picture, at 1080
        sx, sy = self._paper(np.array([[self.last[0] * self.km, -self.last[1] * self.km]]))[0].tolist()
        cv.fill(whole, self.sea)
        if self.solid:
            cv.fill_radial(whole, (sx, sy), 0.62 * max(W, H), [(0, self.sea_lit, 1), (0.45, self.sea_lit, 0.62), (1, self.sea_lit, 0)])
        coasts = space._path([self._paper(q).tolist() for q in L.coasts()], closed=False)
        shore = mix(self.sea_lit, "#FFFFFF", 0.35)
        for wide, alpha in ((0.62, 0.07), (0.40, 0.09), (0.22, 0.12), (0.10, 0.2)) if self.solid else ((0.22, 0.12),):
            cv.stroke(coasts, shore, wide * s, alpha)
        cv.stroke(self._graticule(), shore, 2.0 * px, 0.22)
        every = [i for i in L.countries]
        rings = {i: L.country(i) for i in every}
        rise = self.floor
        if self.solid:                                                # their shadow on the sea, and their sides
            flat = space._path([self._paper(r).tolist() for i in every for r in rings[i]])
            cv.fill(flat.moved(0.07 * s, 0.075 * s), self.shade, 0.42)
            self._walls(cv, [(q, 0.0, rise) for i in every for q, other in L.sides(i) if other < 0], self.wall)
        for i in every:
            tint = mix(self.land, self.sea_lit if i % 2 else self.edge, 0.05 + 0.08 * motion.noise(i * 1.7))
            cv.fill(space._path([self._paper(r, rise).tolist() for r in rings[i]]), tint)
        land = space._path([self._paper(r, rise).tolist() for i in every for r in rings[i]])
        if self.solid:                                                # the lamp, from the upper left
            cv.fill_linear(land, (0, 0), (W, H), [(0, "#FFFFFF", 0.13), (0.5, "#FFFFFF", 0.0), (1, self.dark, 0.22)])
        between = space._path([self._paper(q, rise).tolist() for q in L.between()], closed=False)
        cv.stroke(between, self.groove, 4.2 * px)
        if self.solid:
            cv.stroke(between.moved(1.6 * px, 2.2 * px), self.edge, 1.4 * px, 0.3)
        top = space._path([self._paper(q, rise).tolist() for q in L.coasts()], closed=False)
        cv.stroke(top, self.edge, 2.4 * px, 0.6)
        if self.near:
            cv.stroke(space._path([self._paper(q, rise).tolist() for q in L.frontiers()], closed=False), self.edge, 5 * px, 0.75)
        for i in self.subjects:
            self._raise_on_page(cv, i, rings[i], px)
        mid, far = self._paper(np.array([[0.0, 0.0]]))[0].tolist(), self.flat.rim / self.km * s
        if math.hypot(max(mid[0], W - mid[0]), max(mid[1], H - mid[1])) > 0.76 * far:      # the other side of the world, all stretched, is left in the dark
            cv.fill_radial(whole, tuple(mid), 1.05 * far, [(0, self.sea, 0), (0.72, self.sea, 0), (0.88, self.sea, 1), (1, self.sea, 1)])

    def _raise_on_page(self, cv: Canvas, i: int, rings: list, px: float) -> None:
        """A country of the way: in the color of the graphic, a little higher than its neighbours."""
        st, L, s = self.st, self.shapes, self.page_unit
        low, high = self.floor, 1.75 * self.floor
        soft = mix(self.color, self.land, 0.22)
        lying = space._path([self._paper(r, low).tolist() for r in rings])
        if self.solid:
            cv.fill(lying.moved(0.05 * s, 0.05 * s), self.shade, 0.34)
            self._walls(cv, [(q, 0.0 if other < 0 else low, high) for q, other in L.sides(i)], mix(self.color, self.dark, 0.45))
        top = space._path([self._paper(r, high).tolist() for r in rings])
        cv.fill(top, soft)
        if self.solid:
            b = top.bounds()
            cv.fill_linear(top, (b[0], b[1]), (b[2], b[3]), [(0, "#FFFFFF", 0.22), (0.5, "#FFFFFF", 0.0), (1, self.deep, 0.16)])
        inner = space._path([self._paper(q, high).tolist() for q in L.inner(i)], closed=False)
        cv.stroke(inner, mix(self.color, st.theme["colors"]["ink"], 0.6), 1.7 * px, 0.45)
        cv.stroke(space._path([self._paper(q, high).tolist() for q, _ in L.sides(i)], closed=False), mix(self.color, "#FFFFFF", 0.6), 3.0 * px, 0.9)

    def _walls(self, cv: Canvas, sides: list, color: str) -> None:
        """The sides of plates that look to the camera (the south): lines with the plate on their left, from a height to another."""
        tones: dict[int, list] = {}
        for line, low, high in sides:
            a, b = self._paper(line, low), self._paper(line, high)
            for tone, quads in _facing(a, b):
                tones.setdefault(tone, []).extend(quads)
        light = "#FFFFFF"
        for tone, quads in tones.items():                             # what turns to the left gets the light
            tint = mix(color, light, 0.16 + 0.07 * tone) if tone >= 0 else mix(color, self.dark, -0.14 * tone)
            path = space._path(quads)
            cv.fill(path, tint)
            cv.stroke(path, tint, 0.8)

    def _graticule(self) -> Path:
        """Meridians and parallels."""
        xa, za, xb, zb = (v * self.km for v in self.page_box)
        wide = max(xb - xa, zb - za) / 111.2
        step = next((s for s in (1, 2, 5, 10, 15) if wide / s <= 12), 30)
        lon0, lat0 = self.flat.center
        lats = [v for v in range(-90 + step, 90, step) if abs(v - lat0) < wide]
        reach = min(wide / max(math.cos(math.radians(min(abs(lat0) + wide / 2, 89.0))), 0.02), 180.0)
        mid = round(lon0 / step) * step
        lons = [mid + k * step for k in range(-int(reach // step) - 1, int(reach // step) + 2) if abs(k * step) <= 180]
        fine = np.linspace(-1, 1, 61)
        lines = [self.flat(np.stack([lon0 + fine * reach, np.full(61, v)], axis=1)) for v in lats]
        lo, hi = max(lat0 - wide, -90 + step), min(lat0 + wide, 90 - step)
        lines += [self.flat(np.stack([np.full(61, v), (lo + hi) / 2 + fine * (hi - lo) / 2], axis=1)) for v in lons]
        out = []
        for q in lines:
            cut = np.flatnonzero(np.linalg.norm(np.diff(q, axis=0), axis=1) > 0.3 * self.flat.rim) + 1      # (over the point opposite)
            out += [self._paper(part).tolist() for part in np.split(q, cut) if len(part) > 1]
        return space._path(out, closed=False)

    @property
    def last_size(self) -> float:
        """Units of the board in a pixel (at 1080) of the last picture."""
        return self.st.u * math.exp(self.last[2]) / space.Camera(size=max(self.st.W, self.st.H), fov=FOV).focal

    def _lay_page(self, cv: Canvas, view: _View) -> None:
        xa, za, xb, zb = self.page_box
        quad = [(x, y) for x, y, _ in view([(xa, 0, za), (xb, 0, za), (xb, 0, zb), (xa, 0, zb)]).tolist()]
        cv.page("map", (xb - xa) * self.page_unit, (zb - za) * self.page_unit, quad, self._draw_page)

    # ── names ────────────────────────────────────────────────────────────────
    def _pin_box(self, view: _View, p: Pin) -> Box:
        x, y, _ = view.one(p.spot[0], self._pin_floor(p), p.spot[1])
        h = self.pin_high
        return x - 0.34 * h, y - 1.02 * h, x + 0.34 * h, y + 0.14 * h

    def _pin_floor(self, p: Pin) -> float:
        """How high the ground is where a pin stands."""
        return (1.75 if self.subjects else 1.0) * self.floor

    def _name_box(self, view: _View, p: Pin, side: tuple[float, float] | None = None) -> Box:
        x0, y0, x1, y1 = self._pin_box(view, p)
        w, h = solids.plate_size(self.st, p.rows, p.size)
        sx, sy = side or p.side
        gap = self.st.px(8)
        cx, cy = (x0 + x1) / 2 + sx * ((x1 - x0) / 2 + gap + w / 2), y0 + 0.36 * (y1 - y0)
        if sy < 0:
            cy = y0 - gap - h / 2
        elif sy > 0:
            cy = y1 + 0.14 * self.pin_high + gap + h / 2                    # clear of the marker too
        if sy:
            cx = (x0 + x1) / 2 + sx * 0.36 * w
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2

    def _place_names(self) -> None:
        """Each name beside its pin, on the side where it covers no pin, name or way in any of the moments of the camera."""
        st = self.st
        some = [p for p in self.pins if p.name]
        size = st.px(50 if len(some) <= 3 else 44 if len(some) <= 5 else 38)
        size = max(size if not self.wide_frame else 0.86 * size, solids.least(st))
        for p in some:
            p.rows, p.size = solids.fitted(st, p.name, "label", size, min(st.px(420), 0.62 * (self.area[2] - self.area[0])), 2)
        times = [self.dur] if not self.follows else [self.dur, self.settle, *(self.leaves + (self.arrives - self.leaves) * k / 6 for k in range(7)), 0.0]
        views = [self._at(t) for t in times]
        way = [np.array([v.one(*self._on_way(k / 96))[:2] for k in range(97)]) if self.ends else np.zeros((0, 2)) for v in views]
        sides = [(1, 0), (-1, 0), (0, -1), (0, 1), (1, -1), (-1, -1), (1, 1), (-1, 1)]
        set_: list[Pin] = []

        def cost(p: Pin, side) -> float:
            total = 0.02 * sides.index(side)
            for q, (view, line) in enumerate(zip(views, way)):
                weight = 3.0 if q == 0 else 0.4
                b = self._name_box(view, p, side)
                x0, y0, x1, y1 = self.area
                out = max(x0 - b[0], 0) + max(y0 - b[1], 0) + max(b[2] - x1, 0) + max(b[3] - y1, 0)
                total += weight * 0.012 * out / st.u if q == 0 else 0.0
                total += weight * 6 * sum(_hits(b, self._pin_box(view, o), st.px(4)) for o in self.pins if o is not p)
                total += weight * 9 * sum(_hits(b, self._name_box(view, o), st.px(8)) for o in set_)
                if len(line):
                    total += (8.0 if q == 0 else weight) * 0.2 * float(((line[:, 0] > b[0] - 8) & (line[:, 0] < b[2] + 8) & (line[:, 1] > b[1] - 8) & (line[:, 1] < b[3] + 8)).sum())
            return total

        for _ in range(3):                                            # the first ones choose again once the others are there
            for p in some:
                set_ = [o for o in some if o is not p and o.lands >= 0 and (o in set_ or _ > 0)]
                p.side = min(sides, key=lambda s: cost(p, s))
                set_.append(p)
        final = views[0]
        for i, p in enumerate(some):                                  # the later ones that would cover another are not said
            if any(_hits(self._name_box(final, p), self._name_box(final, o)) > 0 for o in some[:i] if o.rows) \
                    or any(_hits(self._name_box(final, p), self._pin_box(final, o)) > 0.25 for o in some if o is not p):
                p.rows = ()
        mute = ", ".join(repr(p.name) for p in some if not p.rows)
        self.crowded = f"map: there is no room for {mute}: use fewer places, or two maps" if mute else ""

    def _name_land(self) -> None:
        """The name of what rises, on it (or beside it, when it is small): a map never leaves which country it is to be guessed.
        Not when the words of the graphic say it already. Beside it, it is over the sea before than over another country, and
        it points at its own."""
        self.name_plate: Box | None = None
        words = f" {geo.plain(' '.join(str(self.spec.get(k) or '') for k in ('title', 'label', 'kicker')))} "
        if not self.risen or any(f" {geo.plain(n)} " in words for n in (self.named, self.risen.es, self.risen.en)):
            return
        st = self.st
        x0, y0, x1, y1 = self.area
        self.name_rows, self.name_size = solids.fitted(st, self.named, "label", st.px(60 if not self.wide_frame else 52), min(0.8 * (x1 - x0), st.px(620)), 2)
        w, h = solids.plate_size(st, self.name_rows, self.name_size)
        high = self.floor + self.tallest
        ring = max(self.plate, key=lambda r: float(np.linalg.norm(np.ptp(r, axis=0))))          # the largest piece: not its islands
        edge = self.final(np.stack([ring[:, 0], np.full(len(ring), high), ring[:, 1]], axis=1))[:, :2]
        (a, b), (c, d), gap = edge.min(axis=0).tolist(), edge.max(axis=0).tolist(), st.px(26)
        cx, cy = (a + c) / 2, (b + d) / 2
        spots = [(cx, cy)] + [(a + (c - a) * i / 8, b + (d - b) * j / 8) for i in range(1, 8) for j in range(1, 8)]
        spots += [(cx, d + gap + h / 2), (cx, b - gap - h / 2)]
        for k in (0.5, 0.35, 0.65, 0.2, 0.8):                         # close to its sides, at some heights
            y = b + (d - b) * k
            row = edge[np.abs(edge[:, 1] - y) < 0.7 * h]
            if len(row):
                spots += [(row[:, 0].max() + gap + w / 2, y), (row[:, 0].min() - gap - w / 2, y)]
        x, z = edge[:, 0], edge[:, 1]
        size = abs(float((x[:-1] * z[1:] - x[1:] * z[:-1]).sum() / 2))
        busy = [self._pin_box(self.final, p) for p in self.pins] + [self._name_box(self.final, p) for p in self.pins if p.rows]

        spots = np.array(spots)                                       # each plate at 27 points: over its land, over another one or over the sea
        net = np.array([(w * (i / 8 - 0.5), h * (j / 2 - 0.5)) for i in range(9) for j in range(3)])
        every = (spots[:, None, :] + net[None]).reshape(-1, 2)
        own = _within(edge[:: max(1, len(edge) // 500)], every).reshape(-1, 27).mean(axis=1)
        ground = np.array([self.final.ground(x, y) for x, y in every.tolist()]) * [1, -1] * self.km
        other = np.maximum(self.shapes.on_land(ground).reshape(-1, 27).mean(axis=1) - own, 0.0)
        costs = 0.6 * np.hypot(spots[:, 0] - cx, spots[:, 1] - cy) / max(c - a, d - b) + 1.3 * other
        costs += 10 * np.maximum(own * w * h / max(size, 1.0) - 0.25, 0.0) + 2.4 * np.minimum(own, 1 - own)       # it hides it, or cuts it in two
        for k, (x, y) in enumerate(spots.tolist()):
            box = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
            out = max(x0 - box[0], 0) + max(y0 - box[1], 0) + max(box[2] - x1, 0) + max(box[3] - y1, 0)
            costs[k] += out / st.px(20) + 5 * sum(_hits(box, o, st.px(6)) for o in busy)
        best = int(np.argmin(costs))
        x, y = spots[best].tolist()
        x, y = min(max(x, x0 + w / 2), x1 - w / 2), min(max(y, y0 + h / 2), y1 - h / 2)
        self.name_plate = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
        self.name_spot = self.final.ground(x, y)                      # it goes with the land
        away = np.hypot(np.maximum(np.abs(edge[:, 0] - x) - w / 2, 0), np.maximum(np.abs(edge[:, 1] - y) - h / 2, 0))
        near = int(np.argmin(away + 0.05 * np.hypot(edge[:, 0] - x, edge[:, 1] - y)))
        self.name_tip = tuple(ring[near].tolist())
        self.name_points = bool(own[best] < 0.4)
        self.name_at = min(0.6 if self.reach >= TINY else 0.62 * self.calm, 0.5 * self.dur)

    def _make_room(self) -> bool:
        """Whether a name of the last picture was out of the room of the map: it opens a bit more then."""
        boxes = [self._name_box(self.final, p) for p in self.pins if p.rows]
        if not boxes:
            return False
        m = self.st.px(16)
        x0, y0, x1, y1 = self.area[0] + m, self.area[1] + m, self.area[2] - m, self.area[3] - m
        out = [max(max(x0 - b[0] for b in boxes), 0.0), max(max(y0 - b[1] for b in boxes), 0.0),
               max(max(b[2] - x1 for b in boxes), 0.0), max(max(b[3] - y1 for b in boxes), 0.0)]
        if max(out) < 1:
            return False
        self.spare = [a + b + self.st.px(4) * (b > 0) for a, b in zip(self.spare, out)]
        return True

    def warnings(self) -> list[str]:
        return self.told + ([self.crowded] if self.crowded else [])

    # ── what lives on it ─────────────────────────────────────────────────────
    def _sea_life(self) -> None:
        """Small waves where there is water, and clouds away from what is read."""
        st, rnd = self.st, motion.noise
        final = self._at(self.dur)
        xa, za, xb, zb = self.page_box
        spots = np.array([(xa + (xb - xa) * (i + 0.2 + 0.6 * rnd(i * 3.1 + j * 7.7)) / 15, za + (zb - za) * (j + 0.2 + 0.6 * rnd(i * 5.3 + j * 2.9)) / 15)
                          for i in range(15) for j in range(15)])
        wet = ~self.shapes.on_land(np.stack([spots[:, 0], -spots[:, 1]], axis=1) * self.km)
        self.waves = spots[wet][:90]
        busy = [self._pin_box(final, p) for p in self.pins] + [self._name_box(final, p) for p in self.pins if p.rows]
        busy += [b for b in (self.name_plate, self.source_plate) if b]
        line = [final.one(*self._on_way(k / 20))[:2] for k in range(21)] if self.ends else []
        self.clouds: list[tuple] = []
        tries = []
        for q in range(60 if self.solid and solids.alive(st) else 0):
            x, y, size = rnd(q * 3.7 + 1) * 1.1 * st.W - 0.05 * st.W, (0.12 + 0.8 * rnd(q * 9.1 + 2)) * st.H, st.px(95 + 70 * rnd(q * 5.1))
            tries.append((x, y, size, (x - 1.5 * size, y - 0.7 * size, x + 1.5 * size, y + 1.1 * size), final.ground(x, y)))
        spots = [final.ground(x + d * size, y + e * size) for x, y, size, _, _ in tries for d in (-1.1, -0.6, 0.0, 0.6, 1.1) for e in (-0.6, 0.0, 0.5)]
        over = self.shapes.within(np.array([(x, -z) for x, z in spots]).reshape(-1, 2) * self.km, self.subjects).reshape(-1, 15).any(axis=1)
        risen = np.concatenate(self.plate) if self.plate else np.zeros((0, 2))
        risen = final(np.stack([risen[:, 0], np.full(len(risen), self.floor), risen[:, 1]], axis=1))
        for q, ((x, y, size, box, (gx, gz)), on_main) in enumerate(zip(tries, over.tolist())):
            on_main = on_main or bool(((risen[:, 0] > box[0]) & (risen[:, 0] < box[2]) & (risen[:, 1] > box[1]) & (risen[:, 1] < box[3])).any()) \
                or self.risen is not None and self.area[0] + st.px(60) < x < self.area[2] - st.px(60) and self.area[1] < y < self.area[3]
            if on_main or x < self.words_right + st.px(300) * self.wide_frame or any(_hits(box, b, st.px(20)) > 0 for b in busy + [(c[4], c[5], c[6], c[7]) for c in self.clouds]) \
                    or any(box[0] < a < box[2] and box[1] < b < box[3] for a, b in line):
                continue
            self.clouds.append((gx, gz, size / final.one(gx, 0, gz)[2], q, *box))
            if len(self.clouds) == (4 if st.H > st.W else 3):
                break

    def _draw_waves(self, cv: Canvas, view: _View, t: float) -> None:
        if not len(self.waves):
            return
        st = self.st
        live = solids.alive(st)
        k = 26 * self.last_size
        shape = np.array([(-1.0, 0.0), (-0.5, -0.32), (0.0, 0.0), (0.5, -0.32), (1.0, 0.0)])
        groups: list[list] = [[], [], []]
        for g in range(3):
            some = self.waves[g::3]
            drift = 0.5 * k * sets.sway(t, g / 3) if live else 0.0
            pts = some[:, None, :] + shape[None] * k + np.array([drift, 0.0])
            on = view(np.concatenate([pts.reshape(-1, 2)[:, :1], np.zeros((pts.shape[0] * 5, 1)), pts.reshape(-1, 2)[:, 1:]], axis=1))[:, :2]
            for w in on.reshape(-1, 5, 2):
                if -20 < w[2, 0] < st.W + 20 and -20 < w[2, 1] < st.H + 20:
                    groups[g].append(w)
        for g, some in enumerate(groups):
            if some:
                cmds = []
                for w in some:
                    (a, b, c, d, e) = w.tolist()
                    cmds += [("M", *a), ("C", *b, *b, *c), ("C", *d, *d, *e)]
                cv.stroke(Path(tuple(cmds)), mix(self.sea_lit, "#FFFFFF", 0.55), st.px(3.2), 0.28 + 0.34 * (motion.wave(t, g / 3) if live else 0.5))

    def _draw_clouds(self, cv: Canvas, view: _View, t: float) -> None:
        st = self.st
        for gx, gz, size, q, *_ in self.clouds:
            drift = 0.35 * size * sets.sway(t, q * 0.37)
            x, y, k = view.one(gx + drift, 0.0, gz)
            r = size * k
            grown = k / self.final.one(gx, 0.0, gz)[2]                 # (from very far they would be specks: they come in later)
            alpha = 0.86 * motion.clamp01((grown - 0.34) / 0.26)
            if alpha < 0.03 or x < -2 * r or x > st.W + 2 * r or y < -2 * r or y > st.H + 2 * r:
                continue
            dark = st.theme["colors"]["shadow"]
            cv.fill_radial(oval(x + 0.2 * r, y + 0.75 * r, 1.3 * r, 0.36 * r), (x + 0.2 * r, y + 0.75 * r), 1.3 * r, [(0, dark, 0.23 * alpha), (1, dark, 0.0)])
            puffs = [(x + dx * r, y + dy * r, s * r) for dx, dy, s in ((-0.78, 0.12, 0.40), (0.80, 0.14, 0.36), (-0.24, -0.10, 0.60), (0.36, 0.0, 0.50))]
            body = Path(tuple(c for a, b, k in puffs for c in circle(a, b, k).cmds) + rect(x - 0.8 * r, y + 0.1 * r, 1.6 * r, 0.4 * r).cmds)
            cv.push_alpha(alpha)                                      # one body, lit from above
            cv.fill_linear(body, (0, y - 0.7 * r), (0, y + 0.55 * r), [(0, "#FFFFFF", 1), (0.5, "#F1F5FF", 1), (1, "#C3D0EC", 1)])
            for a, b, k in puffs:
                cv.fill_radial(circle(a, b, k), (a - 0.25 * k, b - 0.35 * k), 1.1 * k, [(0, "#FFFFFF", 0.9), (1, "#FFFFFF", 0.0)])
            cv.restore()

    # ── drawing ──────────────────────────────────────────────────────────────
    def scenery(self, cv: Canvas, t: float) -> None:
        m = solids.past(self.st)
        cv.fill(rect(-m, -m, self.st.W + 2 * m, self.st.H + 2 * m), self.sea)

    def on_stage(self) -> bool:
        return self.solid

    def draw(self, cv: Canvas, t: float) -> None:
        view = self._at(t)
        self._lay_page(cv, view)
        for line, color, wide in self.fine:
            cv.stroke(poly(view(line)[:, :2].tolist(), closed=False), color, self.st.px(0.6 * wide), motion.progress(t, 0.3 * self.calm, 0.5 * self.calm))
        self._draw_waves(cv, view, t)
        if self.plate:
            self._draw_plate(cv, view, t)
        self._draw_clouds(cv, view, t)
        if self.ends:
            self._draw_way(cv, view, t)
        self._draw_light(cv, view, t)
        order = sorted(self.pins, key=lambda p: p.spot[1])
        falling = [p for p in order if t < p.lands + 0.3 and not (self.ends and p in self.ends)]       # these are over the names
        for p in order:
            if p not in falling:
                self._draw_pin(cv, view, p, t)
        if self.ends and t < self.arrives + 0.25:
            self._draw_marker(cv, view, t)
        self._haze(cv)
        self._draw_land_name(cv, view, t)
        for p in order:
            if p not in falling:
                self._draw_name(cv, view, p, t)
        for p in falling:
            self._draw_name(cv, view, p, t)
        for p in falling:
            self._draw_pin(cv, view, p, t)
        self._draw_words(cv, t)

    def _draw_land_name(self, cv: Canvas, view: _View, t: float) -> None:
        if self.name_plate and t > self.name_at:
            x, y, _ = view.one(self.name_spot[0], 0.0, self.name_spot[1])
            q = motion.progress(t, self.name_at, 0.3)
            tx, ty, _ = view.one(self.name_tip[0], self.floor + self.tallest, self.name_tip[1])
            far, half = math.hypot(tx - x, ty - y), self.st.px(17)
            if self.name_points and q > 0.5 and far > half and not wordless(cv):
                nx, ny = -(ty - y) / far * half, (tx - x) / far * half
                cv.fill(poly([(x + nx, y + ny), (tx, ty), (x - nx, y - ny)]), self.st.theme["colors"]["paper"])
            solids.plate(cv, self.st, self.name_rows, x, y, self.name_size, 1, scale=motion.stamp_scale(q, 0.6))

    def _draw_light(self, cv: Canvas, view: _View, t: float) -> None:
        """Once all is read, a light goes once along the borders of the subject, and its pins open their rings again."""
        st, long = self.st, min(1.5, 0.9 * (self.dur - self.late))
        u = (t - self.late) / long if long > 0.3 else -1.0
        if self.ends or not 0 < u < 1:
            return
        for ring, share, high in self.borders:
            on = view(np.stack([ring[:, 0], np.full(len(ring), high), ring[:, 1]], axis=1))[:, :2]
            some = on[(share > u - 0.10) & (share < u + 0.02)]
            if len(some) > 1:
                line, k = poly(some.tolist(), closed=False), math.sin(math.pi * u) ** 0.6
                cv.stroke(line, mix(self.color, "#FFFFFF", 0.5), st.px(16), 0.35 * k)
                cv.stroke(line, "#FFFFFF", st.px(7), 0.95 * k)
        for i, p in enumerate(self.pins):
            s = u * long - 0.12 * i
            if 0 < s < 0.7:
                x, y, _ = view.one(p.spot[0], self._pin_floor(p), p.spot[1])
                r = (0.25 + 1.05 * motion.ease_out(s / 0.7)) * self.pin_high
                cv.stroke(oval(x, y, r, r * 0.62), self.other, st.px(7) * (1 - s / 0.7), 0.9 * (1 - s / 0.7))

    def _draw_plate(self, cv: Canvas, view: _View, t: float) -> None:
        """What rises: a thick plate in the color of the graphic that comes up from the board."""
        st, a = self.st, self.rises
        up = motion.action(0.12 + 0.88 * motion.progress(t, a[0] - 0.1, a[1] - a[0]), 0.0, 0.0, 1.1)
        low, high = self.floor, self.floor + self.tallest * up
        n = [len(r) for r in self.plate]
        every = np.concatenate(self.plate)

        def at(y: float, dx: float = 0.0, dz: float = 0.0) -> np.ndarray:
            return view(np.stack([every[:, 0] + dx, np.full(len(every), y), every[:, 1] + dz], axis=1))[:, :2]

        ends = np.cumsum(n)[:-1]
        top = at(high)
        if self.solid:
            fall = 0.55 * (high - low) + 0.02
            cv.fill(space._path([q.tolist() for q in np.split(at(low, fall, 0.8 * fall), ends)]), st.theme["colors"]["shadow"], 0.36)
            foot, wall = at(low), mix(self.color, self.dark, 0.5)
            tones: dict[int, list] = {}
            for a0, b0 in zip(np.split(foot, ends), np.split(top, ends)):
                for tone, quads in _facing(a0, b0):
                    tones.setdefault(tone, []).extend(quads)
            for tone, quads in tones.items():
                if quads:
                    tint = mix(wall, "#FFFFFF", 0.10 + 0.06 * tone) if tone >= 0 else mix(wall, self.dark, -0.15 * tone)
                    path = space._path(quads)
                    cv.fill(path, tint)
                    cv.stroke(path, tint, 0.9)
        face = space._path([q.tolist() for q in np.split(top, ends)])
        cv.fill(face, self.color)
        x0, y0 = top.min(axis=0).tolist()
        x1, y1 = top.max(axis=0).tolist()
        if self.solid:
            cv.fill_linear(face, (x0, y0), (x1, y1), [(0, "#FFFFFF", 0.3), (0.5, "#FFFFFF", 0.0), (1, self.deep, 0.2)])
        if self.inside:
            stops = np.cumsum([len(q) for q in self.inside])[:-1]
            some = np.concatenate(self.inside)
            on = view(np.stack([some[:, 0], np.full(len(some), high), some[:, 1]], axis=1))[:, :2]
            cv.stroke(space._path([q.tolist() for q in np.split(on, stops)], closed=False), mix(self.color, st.theme["colors"]["ink"], 0.6), st.px(2), 0.4)
        cv.stroke(face, mix(self.color, "#FFFFFF", 0.7), st.px(3.5), 0.95)

    # the way
    def _line(self, view: _View, a: float, b: float, air: bool = True) -> list[list[Point]]:
        """The way from the share `a` to `b` on the screen, piece by piece."""
        out = []
        for way, far in self.ways:
            lo, hi = max(a, float(far[0])), min(b, float(far[-1]))
            if hi - lo < 1e-6:
                continue
            inner = far[(far > lo) & (far < hi)]
            if len(inner) > 320:
                inner = inner[np.linspace(0, len(inner) - 1, 320).astype(int)]
            u = np.concatenate([[lo], inner, [hi]])
            x, z = np.interp(u, far, way[:, 0]), np.interp(u, far, way[:, 1])
            pts = np.stack(self._raised(x, z, self._air(u)), axis=1) if air else np.stack([x, np.full(len(u), self.floor), z], axis=1)
            out.append(view(pts)[:, :2].tolist())
        return out

    def _draw_way(self, cv: Canvas, view: _View, t: float) -> None:
        st, done = self.st, self._gone(t)
        ink_, white = st.theme["colors"]["ink"], "#FFFFFF"
        wide = st.px(13 if not self.wide_frame else 11)
        ahead = self._line(view, done, 1.0, False)
        if self.by_land:
            for line in ahead:
                cv.stroke(poly(line, closed=False), ink_, 0.8 * wide, 0.5)
                cv.stroke(poly(line, closed=False), white, 0.34 * wide, 0.6)
        else:                                                         # where it goes, on the ground
            for line in ahead:
                for dash in dashes(line, st.px(16), st.px(20)):
                    cv.stroke(poly(dash, closed=False), white, 0.36 * wide, 0.6)
        if done <= 0.001:
            return
        if not self.by_land and self.solid:
            for line in self._line(view, 0.0, done, False):
                cv.stroke(poly(line, closed=False), st.theme["colors"]["shadow"], 1.1 * wide, 0.3)
        lines = self._line(view, 0.0, done)
        if self.solid and solids.glows(st):
            for line in lines:
                cv.stroke(poly(line, closed=False), self.other, 3.2 * wide, 0.16)
        for color, k in ((ink_, 1.7), (self.other, 1.0), (mix(self.other, white, 0.7), 0.3)):
            for line in lines:
                cv.stroke(poly(line, closed=False), color, k * wide)
        if done >= 1 and solids.alive(st):                            # it stays in use: light goes along it
            u = motion.loop(t)
            for line in self._line(view, max(u - 0.045, 0.0), min(u + 0.045, 1.0)):
                cv.stroke(poly(line, closed=False), white, 0.5 * wide, 0.9 * math.sin(math.pi * u))

    def _marker(self, t: float) -> Point:
        """Where the marker is on the screen."""
        return self._at(t).one(*self._on_way(self._gone(t)))[:2]

    def _draw_marker(self, cv: Canvas, view: _View, t: float) -> None:
        st, u = self.st, self._gone(t)
        x, y, z = self._on_way(u)
        alpha = 1 - motion.progress(t, self.arrives + 0.05, 0.2)
        sx, sy, _ = view.one(x, y, z)
        gx, gy, _ = view.one(x, self.floor, z)
        scale = 1.7 if not self.wide_frame else 1.45
        if not self.by_land and self.solid:
            solids.contact(cv, st, gx, gy, st.px(30), 0.55 * alpha, 0.5)
        if alpha < 0.98:
            cv.push_alpha(max(alpha, 0.0))
        kit.trail(cv, st, "marker", self._marker, t, scale=scale)
        if self.solid:
            solids.runner(cv, st, sx, sy, t, scale, self.other)
        else:
            kit.draw_element("marker", cv, st, sx, sy, t, scale=scale)
        if alpha < 0.98:
            cv.restore()

    def _seen(self, box: Box) -> float:
        """How much something is seen (0-1): it fades out before it leaves the room of the map."""
        x0, y0, x1, y1 = self.area
        st = self.st
        spare = min(box[0] - (x0 if self.words_right else 0.0) + st.px(30), box[1] - (y0 if self.head.rows else 0.0) + st.px(50), (st.W if not self.words_right else st.W) - box[2],
                    (y1 if self.card and not self.wide_frame else min(self.under, st.H)) + st.px(30) - box[3])
        return motion.clamp01(spare / st.px(40) + 0.4) if spare < st.px(24) else 1.0

    def _draw_pin(self, cv: Canvas, view: _View, p: Pin, t: float) -> None:
        """A pin that falls on its place, sinks a little and springs back."""
        st = self.st
        since = t - p.lands
        if since < -0.28:
            return
        alpha = self._seen(self._pin_box(view, p))
        if alpha <= 0.03:
            return
        x, y, k = view.one(p.spot[0], self._pin_floor(p), p.spot[1])
        h, start = self.pin_high, self.ends is not None and p is self.pins[0]
        color = "#FFFFFF" if start else self.other
        fall = motion.clamp01(-since / 0.28) ** 2 * 3.2 * h
        squash = 0.26 * math.exp(-7 * since) * math.cos(17 * since) if since > 0 else -0.08 * min(fall / h, 1)
        ink_ = st.theme["colors"]["ink"]
        if alpha < 0.98:
            cv.push_alpha(alpha)
        for q in range(2):                                            # it opens rings on the ground
            s = since - 0.12 * q
            if 0 < s < 0.7:
                r = (0.25 + 1.05 * motion.ease_out(s / 0.7)) * h
                cv.stroke(oval(x, y, r, r * 0.62), color, st.px(7) * (1 - s / 0.7), 0.9 * (1 - s / 0.7))
        if self.solid:
            solids.contact(cv, st, x, y, h * (0.34 - 0.05 * min(fall / h, 2)), 0.6 * (1 - 0.35 * min(fall / h, 2)), 0.55)
        else:
            cv.fill(oval(x, y, 0.2 * h, 0.09 * h), st.theme["colors"]["shadow"], 0.3)
        w, hh, y = h * (1 + 0.6 * squash), h * (1 - squash), y - fall
        r, top = 0.31 * w, y - hh + 0.31 * hh
        body = Path((("M", x, y), ("C", x - 0.10 * w, y - 0.30 * hh, x - r, y - 0.40 * hh, x - r, top), ("C", x - r, top - 0.41 * hh * 1.0, x + r, top - 0.41 * hh, x + r, top),
                     ("C", x + r, y - 0.40 * hh, x + 0.10 * w, y - 0.30 * hh, x, y), ("Z",)))
        cv.stroke(body, ink_, st.px(8))
        cv.fill_linear(body, (x - r, top), (x + r, top), [(0, mix(color, "#FFFFFF", 0.35), 1), (0.45, color, 1), (1, mix(color, ink_, 0.42), 1)])
        cv.fill(circle(x, top, 0.145 * w), ink_)
        cv.fill(circle(x, top, 0.10 * w), "#FFFFFF" if not start else self.color)
        cv.fill(oval(x - 0.15 * w, top - 0.15 * hh, 0.05 * w, 0.075 * hh), "#FFFFFF", 0.8)
        if alpha < 0.98:
            cv.restore()

    def _draw_name(self, cv: Canvas, view: _View, p: Pin, t: float) -> None:
        if not p.rows or wordless(cv):
            return
        q = motion.progress(t, p.lands - 0.02, 0.3)
        box = self._name_box(view, p)
        x0, y0, x1, y1 = self.st.safe
        spare = min(box[0] - (self.area[0] if self.words_right else x0), box[1] - (self.area[1] if self.head.rows or self.kicker else y0), x1 - box[2],
                    (self.area[3] if not self.wide_frame else min(y1, self.under)) - box[3])
        alpha = motion.clamp01((spare + 3) / self.st.px(14)) * min(1.0, 3 * q)
        if q <= 0 or alpha <= 0.06:
            return
        if alpha < 0.98:
            cv.push_alpha(alpha)
        solids.plate(cv, self.st, list(p.rows), (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, p.size, self.pins.index(p), scale=motion.stamp_scale(q, 0.6))
        if alpha < 0.98:
            cv.restore()

    # what is written over it
    def _haze(self, cv: Canvas) -> None:
        """The far end of the board goes into the dark, and the words are read over it."""
        st, p = self.st, solids.palette(self.st)
        m, dark = solids.past(st), mix(self.sea, p.wall, 0.0 if p.light else 0.55)
        if self.words_right:
            x = self.words_right + st.px(40)
            cv.fill_linear(rect(-m, -m, x + m, st.H + 2 * m), (0, 0), (x, 0), [(0, dark, 0.72), (0.55, dark, 0.65), (0.8, dark, 0.34), (1, dark, 0)])
            return
        some = bool(self.head.rows or self.kicker)
        low = self.area[1] + st.px(110) if some else 0.11 * st.H
        strong, knee = (0.96, max(self.area[1] - st.px(50), 1.0) / low) if some else (0.55, 0.4)
        cv.fill_linear(rect(-m, -m, st.W + 2 * m, low + m), (0, 0), (0, low),
                       [(0, dark, strong), (knee, dark, strong * 0.84), (0.5 + 0.5 * knee, dark, strong * 0.32), (1, dark, 0)])

    def _share(self, t: float) -> float:
        """How much of its figure is counted at `t`."""
        if self.ends:
            return self._gone(t)
        return motion.ease_out(motion.progress(t, 0.15, max(min(2.05, 0.45 * self.dur), 0.3)))

    def _draw_words(self, cv: Canvas, t: float) -> None:
        st = self.st
        if self.kicker:
            kit.tag(cv, st, self.kicker, *self.kicker_at, max(st.px(36), solids.least(st)), fill=self.color, color=sets.on(st, self.color))
        self.head.draw(cv, t)
        if self.card and (self.figures_stay or not wordless(cv)):
            with figures(cv, self.figures_stay):
                self._draw_card(cv, t)
        if self.source_plate and not wordless(cv):
            x0, y0, x1, y1 = self.source_plate
            kit.box(cv, st, x0, y0, x1 - x0, y1 - y0)
            self._draw_source(cv, x0 + 0.6 * self.pad, y0 + 0.25 * self.source_size)

    def _draw_source(self, cv: Canvas, x: float, y: float) -> None:
        for k, row in enumerate(self.source_rows):
            kit.text(cv, self.st, row, x, y + (k + 0.86) * 1.2 * self.source_size, "label", self.source_size, self.source_ink)

    def _draw_card(self, cv: Canvas, t: float) -> None:
        """The plate with the figure, which counts as the marker goes, and what it is."""
        st, c = self.st, self.st.theme["colors"]
        x0, y0, x1, y1 = self.card
        p = motion.progress(t, 0.0, 0.35)
        grown = motion.action(0.35 + 0.65 * p, 0.0, 0.0, 1.2)
        quad = sets.plate(cv, st, (x0 + x1) / 2, (y0 + y1) / 2 + (1 - grown) * st.px(60), x1 - x0, y1 - y0, yaw=-9.0 * (1 - p), pitch=0.0, thick=st.px(22),
                          color=c["paper"], side=mix(self.color, c["ink"], 0.35), radius=st.px(18), lift=st.px(14), shadow=0.4)
        if quad is not None:
            with sets.on_quad(cv, quad, x1 - x0, y1 - y0):
                y = 0.75 * self.pad
                if self.figure_text:
                    kit.text(cv, st, self._figure(self._share(t)), self.pad, y + 0.77 * self.big, "number", self.big, c["ink"])
                    y += 0.86 * self.big + (0.1 * self.big if self.notes else 0.0)
                for k, row in enumerate(self.notes):
                    kit.text(cv, st, row, self.pad, y + (k + 0.86) * 1.2 * self.small, "label", self.small, mix(c["ink"], c["paper"], 0.18))
                y += (1.2 * self.small * len(self.notes)) + 0.3 * self.source_size
                self._draw_source(cv, self.pad, y)

    # ── for the rest of the video ────────────────────────────────────────────
    def focus(self) -> Point:
        if self.pins:
            p = self.pins[1] if self.ends else self.pins[-1]
            return self.final.one(p.spot[0], self.floor, p.spot[1])[:2]
        x0, y0, x1, y1 = self.area
        return (x0 + x1) / 2, (y0 + y1) / 2

    def portal(self, t: float) -> Box:
        """The place to go into: around the last pin, or what rises."""
        st, view = self.st, self._at(t)
        if self.pins:
            p = self.pins[1] if self.ends else self.pins[-1]
            x, y, _ = view.one(p.spot[0], self.floor, p.spot[1])
            w = 0.24
        else:
            x, y = self.focus()
            w = 0.42
        w, h = w * st.W, w * st.H
        x, y = min(max(x, w / 2), st.W - w / 2), min(max(y, h / 2), st.H - h / 2)
        return x - w / 2, y - h / 2, x + w / 2, y + h / 2

    def traveler(self, t: float) -> Point:
        """The point the eye leaves from or lands on: the marker, then the place it came to."""
        return self._marker(t) if self.ends and t < self.arrives else self.focus()

    def shines(self) -> float | None:
        return self.arrives if self.ends else None

    def sounds(self) -> list[tuple[str, float]]:
        return [("whoosh", 0.0)] + [("pop", max(p.lands, 0.0)) for p in sorted(self.pins, key=lambda p: p.lands)] + (
            [("pop", self.rises[1])] if self.risen and not self.pins else [])

    def lines(self) -> list[str]:
        return [x for x in (self.kicker, " ".join(self.head.rows), self.named if self.name_plate else "", *(p.name for p in self.pins if p.rows), self.figure_text, *self.notes) if x]


def _within(ring: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Which points are inside a line, closed."""
    a, b = ring, np.roll(ring, -1, axis=0)
    out = np.zeros(len(points), bool)
    for (ax, ay), (bx, by) in zip(a.tolist(), b.tolist()):
        if ay != by:
            out ^= ((ay > points[:, 1]) != (by > points[:, 1])) & (points[:, 0] < ax + (points[:, 1] - ay) * (bx - ax) / (by - ay))
    return out


def _facing(low: np.ndarray, high: np.ndarray) -> list[tuple[int, list]]:
    """The sides of a plate that look to the camera, between its foot and its top on the screen: (how much each one turns
    to the right, -2 to 2, and their four corners)."""
    step = np.diff(low, axis=0)
    front = step[:, 0] > 1e-4
    if not front.any():
        return []
    turn = np.rint(2 * step[:, 1] / np.maximum(np.hypot(step[:, 0], step[:, 1]), 1e-6)).astype(int)[front]
    quads = np.stack([low[:-1], low[1:], high[1:], high[:-1]], axis=1)[front]
    return [(v, quads[turn == v].tolist()) for v in np.unique(turn).tolist()]


class FlatMap(Map):
    """The same map seen from right above, without volume: for `decor.style: flat`."""

    name = "map"
    pitch = 90.0
    solid = False
    flat = None

    def _raised(self, x, z, high):
        return x, 0.0 * high, z - 0.6 * high                          # the way bends, as nothing is seen of its height


Map.flat = FlatMap

__all__ = ["FlatMap", "Map"]
