"""Illustrations of things outside the screen that an explainer also talks about: transport and goods (truck,
fleet, car, parcel, warehouse, road, route, fuel), paperwork and money (receipt, bank, clipboard, ID card,
stamp, deadline), places and people (house, shop, worker), weather, prizes, and more
devices (graphics card, memory modules, USB-C, headphones, smartwatch, gamepad, printer, robot, QR code…).

Same rules as icons.py: a 100 × 100 box centered on the origin, the silhouette first (Pen.outline), then the
fills with their details, one side in shade, and a little life that loops (Pen.phase / Pen.on). A word that is
common in another sense ("casa", "box", "store") is one of the `labels`: it names the thing only when it is a
whole label (icons.label_icon), never inside a sentence.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from . import motion
from .canvas import saved
from .icons import DESCRIPTIONS, Pen, _arc, icon
from .icons_extra import TAU, _line, _twinkle
from .paths import Path, circle, dashes, length, oval, point_at, poly, rect, round_rect, smooth, smooth_points


GRASS, TREE = "#5DAE6B", "#2F7D4F"        # land is green whatever the ink


# ── shared parts ─────────────────────────────────────────────────────────────
def _side(pen: Pen, path: Path, alpha: float = 0.2) -> None:
    """The side away from the light (upper left): flat, without an edge."""
    pen.fill(path, pen.ink, alpha)


def _shine(pen: Pen, *pts: tuple[float, float], width: float = 2.6, alpha: float = 0.75) -> None:
    pen.stroke(smooth(list(pts), closed=False), pen.paper, width, alpha)


def _swing(pen: Pen, amount: float, cycles: int = 1, offset: float = 0.0) -> float:
    """-amount … amount, back and forth; 0 when the theme keeps things still."""
    return amount * math.sin(TAU * cycles * pen.phase(offset)) if pen.alive else 0.0


def _run(pen: Pen, offset: float = 0.0, still: float = 0.4) -> float:
    """Where something that goes round and round is, 0…1; `still` when the theme keeps things still."""
    return pen.phase(offset) if pen.alive else still


def _inside(pen: Pen, clip: Path, draw: Callable[[], None]) -> None:
    with saved(pen.cv):
        pen.cv.clip(clip)
        draw()


def _sweep(pen: Pen, clip: Path, x0: float, x1: float, y0: float, y1: float, width: float = 9.0, alpha: float = 0.32) -> None:
    """A band of light that crosses a part once per loop."""
    if not pen.alive:
        return
    x = x0 - width * 3 + (x1 - x0 + width * 6) * pen.phase()
    lean = (y1 - y0) * 0.22
    _inside(pen, clip, lambda: pen.fill(poly([(x + lean, y0), (x + width + lean, y0), (x + width - lean, y1), (x - lean, y1)]),
                                        pen.paper, alpha))


def _wheel(pen: Pen, x: float, y: float, r: float, turn: float) -> None:
    tyre = circle(x, y, r)
    pen.outline(tyre)
    pen.fill(tyre, pen.dark)
    pen.stroke(_arc(x, y, r * 0.8, 195, 285), pen.paper, r * 0.1, 0.45)
    pen.part(circle(x, y, r * 0.58), pen.paper)
    for k in range(5):
        a = math.radians(turn + 72 * k)
        _line(pen, x, y, x + r * 0.46 * math.cos(a), y + r * 0.46 * math.sin(a), pen.ink, r * 0.15)
    pen.fill(circle(x, y, r * 0.18), pen.metal)


def _puffs(pen: Pen, x: float, y: float, dx: float, dy: float, r: float, n: int = 3) -> None:
    """Smoke or exhaust: puffs that leave (x, y), grow and fade."""
    for k in range(n):
        f = _run(pen, k / n, 0.2 + 0.25 * k)
        pen.fill(circle(x + dx * f, y + dy * f + 1.5 * math.sin(TAU * f), r * (0.45 + 0.75 * f)), pen.paper, 0.75 * (1 - f))


# ── transport and goods ──────────────────────────────────────────────────────
@icon("truck", words=("camion", "camiones", "trucks", "lorry", "lorries", "camioneta", "camionetas", "furgoneta",
                      "furgonetas", "camionero", "trucker"))
def truck(pen: Pen) -> None:
    turn = 360 * _run(pen)
    _puffs(pen, -46, 26, -5, -14, 4)
    with saved(pen.cv):
        pen.cv.translate(0, _swing(pen, 0.8, 4))
        box = round_rect(-47, -33, 60, 52, 3)
        cab = smooth([(14, -17), (31, -17), (35, -14), (43, 1), (48, 5), (48, 20), (14, 20)], tension=0.12)
        chassis = rect(-46, 18, 94, 7)
        pen.outline(box, cab, chassis)
        pen.fill(chassis, pen.dark)
        pen.fill(box, pen.color)
        _side(pen, rect(-47, 8, 60, 11))
        pen.shade(rect(-47, 8, 60, 11), 0.35)
        for x in (-35, -23, -11, 1):                                         # ribs of the box
            _line(pen, x, -28, x, 14, pen.ink, 1.3, 0.35)
        band = rect(-47, -15, 60, 9)
        pen.fill(band, pen.paper, 0.92)
        for x in (-38, -28, -18):
            pen.fill(poly([(x, -13), (x + 5, -10.5), (x, -8)]), pen.ink, 0.75)
        _shine(pen, (-42, -28.5), (-20, -28.5), width=2.4)
        pen.fill(cab, pen.paper)
        _side(pen, rect(14, 11, 34, 9), 0.18)
        window = poly([(20, -12), (30, -12), (38, 2), (20, 2)])
        pen.part(window, pen.dark)
        _inside(pen, window, lambda: pen.fill(poly([(22, 3), (30, -13), (34, -13), (26, 3)]), pen.paper, 0.4))
        _line(pen, 17, -11, 17, 17, pen.ink, 1.3, 0.5)
        pen.fill(round_rect(21, 6, 6, 2.2, 1.1), pen.ink, 0.7)
        pen.part(round_rect(43, 7, 5, 6, 1.5), pen.metal)
        pen.flash(box)
    for x in (-35.5, -8.5, 32):
        _wheel(pen, x, 26, 8.5, turn)


def _truck_front(pen: Pen, x: float, y: float, s: float, color: str, offset: float) -> None:
    with saved(pen.cv):
        pen.cv.translate(x, y + _swing(pen, 0.7, 4, offset))
        pen.cv.scale(s)
        box = round_rect(-23, -44, 46, 66, 4)
        cab = round_rect(-20, -22, 40, 46, 6)
        tyres = [round_rect(-21, 17, 12, 13, 3), round_rect(9, 17, 12, 13, 3)]
        mirrors = [round_rect(-29, -14, 6, 13, 2.5), round_rect(23, -14, 6, 13, 2.5)]
        pen.outline(box, *mirrors, *tyres)
        for p in (*tyres, *mirrors):
            pen.fill(p, pen.dark)
        pen.fill(box, color)
        _side(pen, rect(10, -44, 13, 66))
        _shine(pen, (-17, -38.5), (6, -38.5), width=2.4)
        for k in range(3):
            pen.fill(circle(-9 + 9 * k, -30, 1.7), pen.metal)
        pen.part(cab, pen.paper)
        glass = round_rect(-15.5, -17, 31, 16, 3)
        pen.part(glass, pen.dark)
        _inside(pen, glass, lambda: pen.fill(poly([(-12, 0), (-4, -18), (2, -18), (-6, 0)]), pen.paper, 0.4))
        for k in range(3):                                                   # the grille
            pen.fill(round_rect(-8, 4 + 4 * k, 16, 2, 1), pen.ink, 0.65)
        lit = pen.on(offset, 0.7) or pen.active > 0.2
        for side in (-1, 1):
            pen.part(circle(side * 14, 9, 4), pen.metal if lit else pen.muted)
            if lit:
                pen.fill(circle(side * 14, 9, 2), pen.paper)
        pen.part(round_rect(-22, 17, 44, 6.5, 2), pen.muted)


@icon("fleet", words=("flota", "flotas", "flotilla", "fleets"))
def fleet(pen: Pen) -> None:
    for side in (-1, 1):
        _truck_front(pen, side * 30, -2, 0.72, pen.color, 0.5 + 0.17 * side)
    _truck_front(pen, 0, 10, 0.95, pen.color, 0.0)


@icon("car", words=("carro", "carros", "coche", "coches", "autos", "automovil", "automoviles", "cars", "automobile"),
      labels=("auto", "vehiculo", "vehicle"))
def car(pen: Pen) -> None:
    turn = 360 * _run(pen)
    _puffs(pen, -44, 24, -5, -13, 4)
    with saved(pen.cv):
        pen.cv.translate(0, _swing(pen, 0.8, 4))
        roof = smooth([(-29, -4), (-21, -23), (-14, -27), (10, -27), (18, -23), (31, -4)], tension=0.25)
        body = smooth([(-46, 0), (-40, -5), (28, -5), (42, -1), (48, 6), (48, 18), (44, 21), (-43, 21), (-47, 17)], tension=0.22)
        pen.outline(roof, body)
        pen.fill(roof, pen.color)
        pen.fill(body, pen.color)
        lower = poly([(-46, 11), (48, 11), (47, 20), (44, 21), (-43, 21), (-46, 18)])
        _side(pen, lower, 0.24)
        pen.shade(lower, 0.3)
        for glass in (poly([(-23, -5), (-16.5, -20), (-11, -22), (-4, -22), (-4, -5)]),
                      poly([(1, -5), (1, -22), (9, -22), (14.5, -20), (25, -5)])):
            pen.part(glass, pen.dark)
            _inside(pen, glass, lambda: [pen.fill(poly([(x, -4), (x + 8, -23), (x + 12, -23), (x + 4, -4)]), pen.paper, 0.4)
                                         for x in (-19, 5)])
        _line(pen, -1.5, -4, -1.5, 15, pen.ink, 1.4, 0.55)
        for x in (-10, 14):
            pen.fill(round_rect(x, 1.5, 7, 2.4, 1.2), pen.ink, 0.7)
        _shine(pen, (-38, -0.5), (-16, -1), width=2.4)
        _shine(pen, (-13, -24.5), (4, -24.5), width=2)
        pen.part(round_rect(40.5, 2, 7, 6, 2.5), pen.metal)
        pen.part(round_rect(-47, 2, 5, 7, 2), pen.alert)
        pen.part(round_rect(38, 14, 11, 5, 2), pen.muted)
        pen.flash(body)
    for x in (-27, 29):
        _wheel(pen, x, 21, 11, turn)


@icon("parcel", words=("encomienda", "encomiendas", "parcels", "paqueteria", "caja de carton", "cardboard box"),
      labels=("paquete", "caja", "box", "package", "pedido", "envio", "shipment"))
def parcel(pen: Pen) -> None:
    hop = 5 * motion.wave(pen.t, cycles=2) if pen.alive else 0.0
    pen.fill(oval(2, 44, 38 - hop, 4.5), pen.ink, 0.35)
    with saved(pen.cv):
        pen.cv.translate(0, -hop)
        top = poly([(0, -43), (42, -23), (0, -3), (-42, -23)])
        left = poly([(-42, -23), (0, -3), (0, 44), (-42, 23)])
        right = poly([(42, -23), (0, -3), (0, 44), (42, 23)])
        pen.outline(poly([(0, -43), (42, -23), (42, 23), (0, 44), (-42, 23), (-42, -23)]))
        for face in (top, left, right):
            pen.fill(face, pen.color)
        pen.fill(top, pen.paper, 0.38)
        _side(pen, right, 0.26)
        pen.shade(right, 0.3)
        for face in (top, left, right):
            pen.stroke(face, pen.ink, pen.line * 0.55)
        pen.part(poly([(-25, -31), (17, -11), (25, -15), (-17, -35)]), pen.paper)     # the tape, over the top…
        pen.part(poly([(17, -11), (25, -15), (25, 0), (21, -1), (17, 4)]), pen.paper)  # …and down the side
        label = poly([(-36, -8), (-13, 3), (-13, 23), (-36, 12)])
        pen.part(label, pen.paper)
        for k, w in enumerate((2.4, 1.2, 2.4, 1.2, 1.8)):                    # bars of the label
            x = -32.5 + 3.6 * k
            pen.fill(poly([(x, -2 + 0.48 * (x + 32)), (x + w, -2 + 0.48 * (x + w + 32)), (x + w, 6 + 0.48 * (x + w + 32)),
                           (x, 6 + 0.48 * (x + 32))]), pen.ink, 0.8)
        _line(pen, -32, 10, -18, 16.7, pen.ink, 1.8, 0.5)
        for x in (12, 24):                                                   # this way up
            y = 32 - x * 0.48
            pen.stroke(poly([(x, y), (x, y - 13)], closed=False), pen.ink, 2.8)
            pen.stroke(poly([(x - 4, y - 7), (x, y - 13), (x + 4, y - 11)], closed=False), pen.ink, 2.8)
        _shine(pen, (-37, -18), (-24, -11.8), width=2.4)
        pen.flash(top)


@icon("warehouse", words=("centro de distribucion", "centros de distribucion",
                          "distribution center", "distribution centers"),
      labels=("almacen", "almacenes", "bodega", "bodegas", "warehouse", "warehouses", "deposito", "inventario", "inventory"), named=False)
def warehouse(pen: Pen) -> None:
    body = poly([(-43, -14), (0, -36), (43, -14), (43, 40), (-43, 40)])
    roof = poly([(-49, -11), (0, -37), (49, -11), (49, -20), (0, -46), (-49, -20)])
    ground = round_rect(-49, 39, 98, 6, 3)
    pen.outline(body, roof, ground)
    pen.fill(body, pen.paper)
    _side(pen, poly([(30, -20), (43, -14), (43, 40), (30, 40)]), 0.2)
    pen.shade(poly([(30, -20), (43, -14), (43, 40), (30, 40)]), 0.3)
    for y in (0, 10, 20, 30):
        _line(pen, -41, y, 41, y, pen.ink, 1.1, 0.25)
    pen.part(roof, pen.color)
    _side(pen, poly([(0, -37), (49, -11), (49, -20), (0, -46)]), 0.24)
    _shine(pen, (-43, -19.5), (-14, -35), width=2.2)
    pen.part(circle(0, -22, 5.5), pen.dark)                                  # the fan under the roof
    for k in range(3):
        a = TAU * (k / 3 + _run(pen))
        _line(pen, 0, -22, 4 * math.cos(a), -22 + 4 * math.sin(a), pen.paper, 1.8)
    pen.fill(ground, pen.muted)
    door = rect(-28, -8, 56, 47)
    pen.part(door, pen.dark)

    def stock() -> None:
        for shelf, row in ((22, ((-25, 14, 12), (-9, 11, 10), (4, 15, 13), (21, 10, 8))),
                           (39, ((-26, 17, 14), (-6, 13, 12), (10, 16, 13)))):
            for k, (x, w, h) in enumerate(row):
                crate = rect(x, shelf - h, w, h)
                pen.part(crate, pen.color if k % 2 == 0 else pen.metal)
                pen.fill(rect(x + w * 0.4, shelf - h, w * 0.2, h * 0.45), pen.paper, 0.85)
                _side(pen, rect(x + w * 0.75, shelf - h, w * 0.25, h), 0.2)
            pen.fill(rect(-28, shelf, 56, 2), pen.muted)

    _inside(pen, door, stock)
    drop = 13 + _swing(pen, 6)                                               # the shutter goes up and down
    pen.part(rect(-28, -8, 56, drop), pen.muted)
    for k in range(1, int(drop / 4) + 1):
        _line(pen, -27, -8 + 4 * k, 27, -8 + 4 * k, pen.ink, 1.1, 0.4)
    pen.fill(rect(-28, -10 + drop, 56, 2.6), pen.ink)
    for x, offset in ((-35.5, 0.0), (35.5, 0.5)):
        pen.led(x, -4, 2.4, offset=offset, color=pen.metal)


@icon("fuel", words=("gasolina", "gasolinera", "gasolineras", "combustible", "combustibles", "diesel", "surtidor",
                     "surtidores", "gasoline", "petrol", "gas station", "fuel pump"))
def fuel(pen: Pen) -> None:
    way = [(16, 20), (25, 29), (35, 24), (39.5, 8), (39.5, -12)]
    pen.cable(smooth(way, closed=False, tension=0.5), 5)
    pts = smooth_points(way)
    for k in range(3):                                                       # what flows through the hose
        f = _run(pen, k / 3, 0.2 + 0.3 * k)
        (x, y), _ = point_at(pts, f)
        pen.fill(circle(x, y, 1.6), pen.color, min(1.0, 6 * f, 6 * (1 - f)))
    nozzle = poly([(34, -9), (45, -9), (45, -26), (40, -33), (24, -37), (23, -31), (34, -26)])
    body = round_rect(-36, -44, 54, 82, 7)
    foot = round_rect(-42, 37, 66, 8, 3)
    holster = round_rect(15, -41, 10, 14, 2.5)
    pen.outline(body, foot, holster, nozzle)
    pen.part(nozzle, pen.muted)
    _side(pen, poly([(41, -9), (45, -9), (45, -26), (41, -31)]), 0.25)
    pen.fill(rect(36, -17, 7, 2.2), pen.ink, 0.6)
    pen.part(holster, pen.dark)
    pen.fill(foot, pen.dark)
    pen.fill(body, pen.color)
    _side(pen, round_rect(5, -44, 13, 82, 6), 0.22)
    pen.shade(round_rect(5, -44, 13, 82, 6), 0.3)
    _shine(pen, (-31.5, -36), (-31.5, -10))
    screen = round_rect(-27, -36, 36, 23, 3)
    pen.part(screen, pen.dark)
    for k in range(5):                                                       # the counter runs
        h = 4 + 11 * motion.wave(pen.t, k * 0.21) if pen.alive else 6 + 1.6 * k
        pen.fill(rect(-23 + 6 * k, -17 - h, 4, h), pen.paper, 0.9)
    badge = circle(-9, 9, 13)
    pen.part(badge, pen.paper)
    drop = smooth([(-9, -1), (-2.5, 10), (-9, 17.5), (-15.5, 10)], tension=0.55)
    pen.part(drop, pen.dark)
    pen.stroke(_arc(-9, 11, 3.6, 100, 180, 5), pen.paper, 1.7, 0.9)
    for k in range(3):
        pen.led(-19 + 10 * k, 29, 2.3, offset=k / 3, color=pen.paper)
    pen.flash(screen)


@icon("road", words=("carretera", "carreteras", "autopista", "autopistas", "highway", "highways", "motorway", "freeway"),
      labels=("camino", "via"), named=False)
def road(pen: Pen) -> None:
    disc = circle(0, 0, 45)
    pen.outline(disc)
    pen.fill(disc, pen.color)

    def land() -> None:
        pen.fill(rect(-50, -50, 100, 60), pen.paper, 0.72)
        pen.part(circle(19, -24, 9), pen.metal)                             # the sun
        drift = _swing(pen, 3)
        for x, y, w in ((-30 + drift, -28, 20), (-22 + drift, -32, 12)):
            pen.fill(round_rect(x, y, w, 5, 2.5), pen.paper, 0.9)
        peaks = poly([(-50, -2), (-30, -20), (-18, -8), (-4, -24), (16, -4), (30, -13), (50, 0), (50, 8), (-50, 8)])
        pen.part(peaks, pen.muted)
        _side(pen, poly([(-4, -24), (16, -4), (12, 2), (0, 2)]), 0.24)
        _side(pen, poly([(-30, -20), (-18, -8), (-20, 2), (-27, 2)]), 0.24)
        pen.fill(rect(-50, 0, 100, 50), GRASS)
        _side(pen, poly([(-50, 34), (50, 22), (50, 50), (-50, 50)]), 0.2)
        _line(pen, -50, 0, 50, 0, pen.ink, 1.6)
        tar = poly([(-5, 0), (5, 0), (36, 50), (-36, 50)])
        pen.part(tar, pen.dark)
        for side in (-1, 1):
            pen.fill(poly([(side * 3.8, 0), (side * 4.4, 0), (side * 32, 50), (side * 28, 50)]), pen.paper, 0.9)
        for k in range(5):                                                   # the dashes come towards us
            a = ((k + _run(pen, 0, 0.5)) / 5) ** 2.2
            b = min((k + _run(pen, 0, 0.5) + 0.5) / 5, 1.1) ** 2.2
            pen.fill(poly([(-0.4 - 3.4 * a, 50 * a), (0.4 + 3.4 * a, 50 * a), (0.4 + 3.4 * b, 50 * b), (-0.4 - 3.4 * b, 50 * b)]),
                     pen.metal)
        for x, y, s in ((-32, 14, 1.0), (33, 12, 0.85)):                     # a tree on each side
            pen.fill(rect(x - 1.2 * s, y - 2, 2.4 * s, 9 * s), pen.ink)
            pen.part(poly([(x, y - 17 * s), (x + 7 * s, y + 1), (x - 7 * s, y + 1)]), TREE)

    _inside(pen, disc, land)
    pen.stroke(disc, pen.ink, pen.line)
    pen.flash(disc)


def _pin(pen: Pen, x: float, y: float, s: float, color: str) -> None:
    drop = smooth([(x, y), (x - 9 * s, y - 14 * s), (x - 10 * s, y - 24 * s), (x, y - 33 * s), (x + 10 * s, y - 24 * s),
                   (x + 9 * s, y - 14 * s)], tension=0.42)
    pen.outline(drop)
    pen.fill(drop, color)
    _side(pen, smooth([(x, y), (x + 4 * s, y - 14 * s), (x + 4 * s, y - 31 * s), (x + 10 * s, y - 24 * s),
                       (x + 9 * s, y - 14 * s)], tension=0.3), 0.22)
    pen.part(circle(x, y - 22 * s, 4.4 * s), pen.paper)


@icon("route", words=("itinerario", "itinerarios", "itinerary", "trayecto", "trayectos", "mejor ruta", "best route"),
      labels=("ruta", "rutas", "route", "routes", "recorrido", "recorridos"), named=False)
def route(pen: Pen) -> None:
    sheet = round_rect(-46, -28, 92, 72, 8)
    pen.outline(sheet)
    pen.fill(sheet, pen.paper)

    def streets() -> None:
        pen.fill(smooth([(-50, 22), (-20, 14), (2, 26), (30, 36), (24, 50), (-50, 50)], tension=0.5), pen.color, 0.35)
        pen.fill(round_rect(2, -24, 20, 15, 3), pen.muted, 0.4)
        pen.fill(round_rect(-16, -24, 14, 15, 3), pen.muted, 0.4)
        for a, b in (((-50, -4), (50, -4)), ((-50, 34), (50, 30)), ((-7, -30), (-3, 50)), ((27, -30), (24, 50))):
            _line(pen, *a, *b, pen.ink, 1.5, 0.22)
        _side(pen, rect(-46, 38, 92, 6), 0.16)

    _inside(pen, sheet, streets)
    way = [(-28, 27), (-10, 33), (5, 24), (0, 11), (-6, 1), (8, -6), (27, -2)]
    path = smooth(way, closed=False)
    pen.stroke(path, pen.ink, 8.5)
    pen.stroke(path, pen.color, 5)
    pts = smooth_points(way)
    period = length(pts) / 9                                                 # whole dashes: they march one step per third of the loop
    for d in dashes(pts, period * 0.45, period * 0.55, -period * 3 * _run(pen, 0, 0.0)):
        pen.stroke(poly(d, closed=False), pen.paper, 1.8)
    f = _run(pen, 0, 0.5)                                                    # someone on the way
    (x, y), _ = point_at(pts, f)
    seen = min(1.0, 7 * f, 7 * (1 - f))
    pen.fill(circle(x, y, 5.6), pen.ink, seen)
    pen.fill(circle(x, y, 3.8), pen.paper, seen)
    _pin(pen, -28, 27, 0.95, pen.muted)
    _pin(pen, 27, -2 - 2.5 * motion.wave(pen.t, 0.1) * pen.alive, 1.32, pen.alert)


# ── weather ──────────────────────────────────────────────────────────────────
@icon("thermometer", words=("termometro", "termometros", "temperatura", "temperaturas", "temperature", "temperatures",
                            "fiebre", "fever"), labels=("calor", "heat"))
def thermometer(pen: Pen) -> None:
    level = 0.55 + _swing(pen, 0.3) + 0.12 * pen.active
    tube = round_rect(-24, -47, 24, 72, 12)
    bulb = circle(-12, 27, 20)
    pen.outline(tube, bulb)
    pen.fill(tube, pen.paper)
    pen.fill(bulb, pen.paper)
    _inside(pen, tube, lambda: _side(pen, rect(-6, -48, 7, 57), 0.16))
    _side(pen, smooth([(-1, 43), (6, 34), (8, 24), (2, 15), (3, 28)]), 0.2)
    top = 12 - 50 * min(level, 1.0)
    pen.fill(round_rect(-17, -40, 10, 56, 5), pen.ink, 0.2)
    pen.part(circle(-12, 27, 14), pen.color)
    pen.fill(round_rect(-17, top, 10, 20 - top, 4), pen.color)
    pen.fill(circle(-12, 27, 13), pen.color)
    pen.stroke(_arc(-12, 27, 9, 180, 250), pen.paper, 2.8, 0.9)
    _shine(pen, (-20, -34), (-20, -4), width=2, alpha=1)
    for k in range(3):                                                       # the scale, below the sun
        y = 11 - 10.5 * k
        x = 13 if k else 21
        _line(pen, 7, y, x, y, pen.ink, 2.6 + 2 * pen.line)
        _line(pen, 7, y, x, y, pen.color if y >= top else pen.paper, 2.6)
    beam = 15 + _swing(pen, 1.3, 2)                                          # a small sun
    turn = TAU / 16 * _run(pen, 0, 0.0) * 2
    rays = poly([((beam if k % 2 == 0 else 9.5) * math.cos(TAU * k / 16 + turn) + 34,
                  (beam if k % 2 == 0 else 9.5) * math.sin(TAU * k / 16 + turn) - 32) for k in range(16)])
    pen.outline(rays)
    pen.fill(rays, pen.metal)
    pen.part(circle(34, -32, 7), pen.paper)
    pen.flash(tube)


@icon("snowflake", words=("nieve", "copo de nieve", "copos de nieve", "snow", "snowflakes"),
      labels=("nevada", "nevadas", "frio", "cold", "invierno", "winter", "hielo", "ice"))
def snowflake(pen: Pen) -> None:
    with saved(pen.cv):
        pen.cv.rotate(60 * _run(pen, 0, 0.0))                                # six equal arms: a sixth of a turn is a loop
        arms = []
        for k in range(6):
            a = math.radians(60 * k - 90)

            def at(r: float, spread: float = 0.0, a: float = a) -> tuple[float, float]:
                return r * math.cos(a) - spread * math.sin(a), r * math.sin(a) + spread * math.cos(a)

            arms += [poly([at(0), at(42)], closed=False), poly([at(36, -10), at(27), at(36, 10)], closed=False),
                     poly([at(21, -7), at(14.5), at(21, 7)], closed=False)]
        pen.cable(Path(sum((arm.cmds for arm in arms), ())), 4.6, pen.color)
        for arm in arms[::3]:
            pen.stroke(arm, pen.paper, 1.5, 0.85)
        core = poly([(11 * math.cos(TAU * k / 6), 11 * math.sin(TAU * k / 6)) for k in range(6)])
        pen.part(core, pen.paper)
        for k in range(3):
            a = TAU * k / 6
            _side(pen, poly([(0, 0), (11 * math.cos(a), 11 * math.sin(a)), (11 * math.cos(a + TAU / 6), 11 * math.sin(a + TAU / 6))]),
                  0.1 + 0.07 * k)
    for x, y, r, o in ((37, -37, 6, 0.0), (-39, 33, 5, 0.4), (-37, -39, 4, 0.7)):
        _twinkle(pen, x, y, r, o)


# ── paperwork and money ──────────────────────────────────────────────────────
@icon("receipt", words=("recibos", "receipts", "comprobante", "comprobantes", "invoice", "invoices", "recibo de luz",
                        "recibo de compra", "ticket de compra"), labels=("recibo", "ticket", "boleta"))
def receipt(pen: Pen) -> None:
    out = _swing(pen, 3)
    slot = round_rect(-42, -46, 84, 17, 7)
    zig = [(-29, 38 + out)] + [(-29 + 58 * (k + 0.5) / 6 + (58 / 12 if j else 0), 38 + out + (0 if j else 7))
                               for k in range(6) for j in (0, 1)]
    page = poly([(29, -38), (-29, -38), *zig[:-1], (29, 38 + out)])
    pen.outline(slot, page)
    pen.fill(slot, pen.dark)
    pen.fill(page, pen.paper)
    pen.fill(rect(-29, -36, 58, 9), pen.ink, 0.28)                           # the shadow of the slot on the page
    _side(pen, poly([(18, -36), (29, -36), (29, 38 + out), (18, 38 + out)]), 0.13)
    pen.shade(poly([(18, -30), (29, -30), (29, 38 + out), (18, 38 + out)]), 0.25)
    y = -20 + out
    for k, w in enumerate((21, 15, 24)):
        pen.fill(rect(-23, y + 8 * k, w, 3), pen.ink, 0.6)
        pen.fill(rect(12, y + 8 * k, 10, 3), pen.ink, 0.85)
    for k in range(9):
        pen.fill(rect(-23 + 5.2 * k, y + 24.5, 3, 1.5), pen.ink, 0.6)
    total = round_rect(-24, y + 29, 48, 10, 2)
    pen.part(total, pen.color)
    pen.fill(rect(-20, y + 32.6, 14, 3), pen.ink)
    pen.fill(rect(6, y + 32.6, 14, 3), pen.ink)
    x = -22.0
    for k in range(13):                                                      # the bar code
        w = (2.6, 1.2, 1.8, 1.2)[k % 4]
        pen.fill(rect(x, y + 43, w, 9), pen.ink, 0.85)
        x += w + 1.7
    pen.part(round_rect(-34, -40, 68, 5, 2.5), pen.ink)
    _shine(pen, (-35, -43), (-14, -43), width=1.8, alpha=0.5)
    pen.led(35.5, -41, 2, offset=0.2)
    pen.flash(total)


@icon("bank", words=("cuenta bancaria", "cuentas bancarias", "bank account", "bank accounts", "bancario", "bancaria",
                     "bancarios", "bancarias", "banking"), labels=("banco", "bancos", "bank"), named=False)
def bank(pen: Pen) -> None:
    roof = poly([(0, -46), (46, -20), (46, -14), (-46, -14), (-46, -20)])
    hall = rect(-37, -14, 74, 44)
    steps = [round_rect(-42, 29, 84, 8, 1.5), round_rect(-48, 36, 96, 9, 1.5)]
    pen.outline(roof, hall, *steps)
    pen.fill(hall, pen.dark)
    pen.part(rect(-7, 0, 14, 29), pen.metal)
    _line(pen, 0, 1, 0, 28, pen.ink, 1.3, 0.8)
    for x in (-33, -17.5, 7.5, 22):                                      # columns
        pen.part(rect(x, -11, 11, 40), pen.paper)
        _side(pen, rect(x + 7, -11, 4, 40), 0.24)
        _line(pen, x + 3, -5, x + 3, 23, pen.ink, 1.1, 0.35)
        for y in (-14, 25):
            pen.part(round_rect(x - 1.8, y, 14.6, 4.5, 1), pen.paper)
    pen.part(roof, pen.color)
    _side(pen, poly([(0, -46), (46, -20), (46, -14), (12, -14)]), 0.22)
    pen.shade(poly([(0, -46), (46, -20), (46, -14), (12, -14)]), 0.28)
    _shine(pen, (-38, -20.5), (-9, -37), width=2.4)
    for s, c in zip(steps, (pen.paper, pen.muted)):
        pen.part(s, c)
    coin = circle(0, -26.5, 8.5)
    pen.outline(coin)
    pen.fill(coin, pen.metal)
    pen.stroke(circle(0, -26.5, 6), pen.ink, 0.9, 0.55)
    pen.fill(rect(-1.1, -30, 2.2, 7), pen.ink, 0.65)
    _sweep(pen, coin, -9, 9, -36, -17, 4, 0.6)
    pen.flash(roof)


@icon("clipboard", words=("portapapeles", "clipboards", "checklist", "checklists", "lista de tareas",
                          "lista de verificacion", "to do list", "formulario", "formularios"), labels=("tareas", "tasks"))
def clipboard(pen: Pen) -> None:
    board = round_rect(-35, -38, 70, 83, 7)
    clip = smooth([(-18, -30), (-17, -38), (-8, -40), (-6, -47), (6, -47), (8, -40), (17, -38), (18, -30)], tension=0.2)
    pen.outline(board, clip)
    pen.fill(board, pen.color)
    _side(pen, round_rect(22, -38, 13, 83, 6), 0.24)
    page = poly([(-28, -31), (28, -31), (28, 28), (18, 38), (-28, 38)])
    pen.part(page, pen.paper)
    pen.shade(rect(-28, 29, 44, 9), 0.22)
    pen.part(poly([(28, 28), (18, 38), (18, 28)]), pen.muted)
    now = _run(pen, 0, 0.7) * 4                                              # three rows get their check, then it starts over
    fade = min(1.0, (4 - now) / 0.5)
    for k in range(3):
        y = -19 + 17 * k
        pen.part(round_rect(-23, y, 11, 11, 2.5), pen.paper)
        pen.fill(rect(-7, y + 1.5, 27 - 6 * (k % 2), 3), pen.ink, 0.65)
        pen.fill(rect(-7, y + 7, 17, 2.4), pen.ink, 0.35)
        if now > k + 0.6 or pen.active > 0.2:
            pen.fill(round_rect(-23, y, 11, 11, 2.5), pen.color, fade)
            pen.stroke(round_rect(-23, y, 11, 11, 2.5), pen.ink, pen.line * 0.55)
            pen.stroke(poly([(-21, y + 5), (-18, y + 9), (-10, y - 2)], closed=False), pen.ink, 3, fade)
    pen.fill(clip, pen.metal)
    _side(pen, poly([(8, -40), (17, -38), (18, -30), (8, -30)]), 0.25)
    pen.stroke(clip, pen.ink, pen.line * 0.55)
    pen.part(circle(0, -41, 2.4), pen.dark)
    _shine(pen, (-13, -34.5), (3, -34.5), width=2)
    row = sum(motion.ease_in_out((now - k) / 0.25) for k in (1, 2))          # the pencil goes down with the checks…
    row -= 2 * motion.ease_in_out((now - 3.4) / 0.55)                        # …and back up
    nib = _swing(pen, 1.6, 8)
    with saved(pen.cv):
        pen.cv.translate(17 + nib, -8 + 17 * row)
        pen.cv.rotate(38)
        lead, wood, rubber = poly([(0, 0), (-4.5, -9), (4.5, -9)]), rect(-4.5, -34, 9, 25), round_rect(-4.5, -41, 9, 8, 2.5)
        pen.outline(lead, wood, rubber)
        pen.fill(lead, pen.skin)
        pen.fill(poly([(0, 0), (-1.8, -3.6), (1.8, -3.6)]), pen.ink)
        pen.fill(wood, pen.metal)
        _side(pen, rect(1.2, -34, 3.3, 25), 0.28)
        pen.part(rubber, pen.alert)


@icon("id_card", words=("cedula", "cedulas", "carnet", "carnets", "id card", "id cards", "documento de identidad",
                        "licencia de conducir", "driver's license"), labels=("identificacion", "credencial", "badge", "id"),
      named=False)
def id_card(pen: Pen) -> None:
    with saved(pen.cv):
        pen.cv.rotate(_swing(pen, 3.2), 0, -48)
        for side in (-1, 1):
            strap = poly([(side * 19, -48), (side * 25, -48), (side * 4, -28), (side * -2, -28)])
            pen.outline(strap)
            pen.fill(strap, pen.color)
        card = round_rect(-45, -24, 90, 62, 7)
        hook = round_rect(-7, -32, 14, 11, 3)
        pen.outline(card, hook)
        pen.fill(card, pen.paper)
        head = Path(round_rect(-45, -24, 90, 14, 6).cmds)
        pen.fill(head, pen.color)
        _side(pen, rect(-45, 30, 90, 8), 0.15)
        pen.shade(rect(-42, 30, 84, 7), 0.25)
        pen.part(hook, pen.metal)
        pen.fill(round_rect(-8, -19, 16, 4, 2), pen.ink)
        photo = round_rect(-38, -5, 29, 34, 3)
        pen.part(photo, pen.muted)

        def portrait() -> None:
            pen.part(smooth([(-38, 32), (-35, 20), (-28, 16), (-19, 16), (-12, 20), (-9, 32)], tension=0.4), pen.dark)
            pen.fill(rect(-26.5, 11, 6, 7), pen.skin)
            pen.part(circle(-23.5, 7, 7.5), pen.skin)
            pen.fill(smooth([(-31.5, 7), (-30, -1.5), (-22, -3.5), (-16, 1), (-15.6, 7), (-19, 2.5), (-26, 2)], tension=0.4), pen.ink)
            for x in (-26, -21):
                pen.fill(circle(x, 7.5, 1), pen.ink)

        _inside(pen, photo, portrait)
        for y, w, a in ((-3, 38, 0.8), (5, 28, 0.45), (12, 34, 0.45)):
            pen.fill(rect(-2, y, w, 3.4), pen.ink, a)
        chip = round_rect(-2, 19, 14, 10, 2)
        pen.part(chip, pen.metal)
        _line(pen, 5, 19.5, 5, 28.5, pen.ink, 1.1, 0.7)
        _line(pen, -1.5, 24, 11.5, 24, pen.ink, 1.1, 0.7)
        pen.stroke(circle(30, 23, 6.5), pen.color, 2.6)
        pen.stroke(poly([(26.8, 23), (29.3, 25.8), (33.6, 20.2)], closed=False), pen.ink, 2.2)
        _sweep(pen, card, -45, 45, -24, 38)
        pen.flash(card)


@icon("stamp", words=("rubber stamp", "rubber stamps", "sello de goma", "sello de caucho"),
      labels=("sello", "sellos", "stamp", "aprobado", "approved"), named=False)
def stamp(pen: Pen) -> None:
    p = _run(pen, 0, 0.75)
    up = 17 * (0.5 - 0.5 * math.cos(TAU * p)) ** 0.7                          # down at the ends of the loop, up in the middle
    sheet = poly([(-42, 22), (34, 22), (47, 46), (-47, 46)])
    pen.outline(sheet)
    pen.fill(sheet, pen.paper)
    _side(pen, poly([(-46, 42), (45, 42), (47, 46), (-47, 46)]), 0.2)
    pen.fill(oval(0, 34, 28 - 0.6 * up, 7 - 0.12 * up), pen.ink, 0.45 * (1 - up / 20))
    pen.stroke(oval(0, 33, 27, 7.5), pen.color, 3)                           # the mark it leaves
    pen.stroke(oval(0, 33, 21, 5), pen.color, 1.4)
    pen.stroke(poly([(-8, 33), (-2, 36), (10, 30)], closed=False), pen.color, 3)
    with saved(pen.cv):
        pen.cv.translate(0, -up + 1)
        knob = smooth([(0, -31), (12, -28), (15, -17), (8, -6), (6, 4), (10, 12), (-10, 12), (-6, 4), (-8, -6), (-15, -17),
                       (-12, -28)], tension=0.45)
        block = round_rect(-29, 11, 58, 13, 4)
        rubber = round_rect(-26, 23, 52, 8, 2)
        pen.outline(knob, block, rubber)
        pen.fill(rubber, pen.color)
        pen.fill(knob, pen.metal)
        _side(pen, smooth([(3, -30), (12, -28), (15, -17), (8, -6), (6, 4), (10, 12), (3, 12), (1, 2), (5, -12)], tension=0.45), 0.26)
        _shine(pen, (-9, -23), (-10, -16), (-7, -10), width=3.2)
        pen.part(block, pen.dark)
        _shine(pen, (-23, 15), (4, 15), width=2, alpha=0.6)
        _side(pen, rect(16, 24, 9, 6), 0.25)
        pen.flash(block)
    if p < 0.09 or p > 0.94:                                                 # the blow
        for side in (-1, 1):
            for dx, dy in ((9, -7), (12, 1)):
                _line(pen, side * 34, 22, side * (34 + dx), 22 + dy, pen.paper, 2.8)


@icon("remote", words=("control remoto", "controles remotos", "mando a distancia", "remote control", "remote controls"), named=False)
def remote(pen: Pen) -> None:
    with saved(pen.cv):
        pen.cv.translate(-3, 8)
        pen.cv.scale(0.86, 0.86)
        with saved(pen.cv):
            pen.cv.rotate(16)
            body = round_rect(-17, -44, 34, 90, 13)
            pen.outline(body)
            pen.fill(body, pen.dark)
            _side(pen, round_rect(8, -40, 9, 82, 5), 0.3)
            _shine(pen, (-12.5, -32), (-12.5, 14), width=2.2, alpha=0.5)
            pen.led(0, -37, 2.2, 0.1, pen.alert)
            pen.part(circle(0, -19, 11), pen.metal)
            pen.part(circle(0, -19, 4.6), pen.color)
            for x, y in ((0, -27), (0, -11), (-8, -19), (8, -19)):
                pen.fill(circle(x, y, 1.4), pen.ink)
            lit = int(pen.phase() * 6) if pen.alive else 0                       # the key that is being pressed
            for i in range(6):
                key = round_rect(-10.5 + 12 * (i % 2), 0 + 9.5 * (i // 2), 9, 6.4, 2.6)
                pen.part(key, pen.color if i == lit else pen.paper)
            pen.part(round_rect(-10.5, 31, 21, 7, 3.5), pen.alert)
            pen.flash(body)
        for k in range(3):                                                       # what it sends
            a = 1.0 if not pen.alive else 0.25 + 0.75 * (1 - abs(((pen.phase() * 3) % 1.0) - k / 3))
            pen.stroke(_arc(13, -44, 9 + 7 * k, 262, 322), pen.color, 3.4, min(a, 1.0))


@icon("flashlight", words=("linterna", "linternas", "flashlights", "torch light"))
def flashlight(pen: Pen) -> None:
    with saved(pen.cv):
        pen.cv.translate(-8, 7)
        pen.cv.rotate(-28)
        pen.cv.scale(0.86, 0.86)
        beam = poly([(14, -13), (54, -26), (54, 26), (14, 13)])
        pen.fill(beam, "#FFE27A", 0.42 + 0.14 * math.sin(TAU * pen.phase()) * pen.alive)
        pen.fill(poly([(14, -7), (54, -13), (54, 13), (14, 7)]), "#FFF6CF", 0.6)
        grip, neck, head = round_rect(-46, -9.5, 42, 19, 5), poly([(-6, -9.5), (6, -16), (6, 16), (-6, 9.5)]), round_rect(5, -17, 11, 34, 4)
        pen.outline(grip, neck, head)
        pen.fill(grip, pen.color)
        pen.part(neck, pen.metal)
        pen.part(head, pen.dark)
        _side(pen, round_rect(-46, 3, 42, 6.5, 3), 0.28)
        for k in range(5):
            _line(pen, -40 + 5 * k, -5.5, -40 + 5 * k, 5.5, pen.ink, 1.5, 0.6)
        pen.part(round_rect(-15, -12.5, 9, 5, 2), pen.alert)
        _shine(pen, (-42, -6.5), (-20, -6.5), width=1.8)
        pen.fill(oval(15.5, 0, 2.6, 13), "#FFF6CF")
        pen.flash(grip)


@icon("wallet", words=("billetera", "billeteras", "monedero", "monederos", "wallets"), labels=("cartera", "carteras", "purse"))
def wallet(pen: Pen) -> None:
    for k, (tone, dy) in enumerate(((pen.alert, -31), (pen.metal, -24))):    # cards that look out of it
        up = _swing(pen, 1.6, offset=0.3 * k)
        card = round_rect(-30 + 6 * k, dy + up, 50, 30, 4)
        pen.outline(card)
        pen.fill(card, tone)
        _line(pen, -30 + 6 * k, dy + 7 + up, 20 + 6 * k, dy + 7 + up, pen.ink, 3, 0.45)
    body, flap = round_rect(-42, -14, 82, 52, 8), round_rect(14, 2, 32, 20, 6)
    pen.outline(body, flap)
    pen.fill(body, pen.color)
    _side(pen, round_rect(-42, 24, 82, 14, 7), 0.22)
    pen.stroke(round_rect(-37, -9, 72, 42, 5), pen.paper, 1.5, 0.55)
    _shine(pen, (-34, -4), (-6, -4), width=2.4, alpha=0.6)
    pen.part(flap, pen.dark)
    pen.part(circle(25, 12, 4.2), pen.metal)
    pen.flash(body)


@icon("deadline", words=("deadlines", "fecha limite", "fechas limite", "due date", "due dates", "vencimiento", "vencimientos",
                         "appointment", "appointments"), labels=("cita", "plazo", "plazos", "turno"))
def deadline(pen: Pen) -> None:
    page = round_rect(-45, -36, 72, 68, 7)
    pen.outline(page)
    pen.fill(page, pen.paper)
    _side(pen, rect(-45, 26, 72, 6), 0.18)
    head = poly([(-45, -20), (-45, -30), (-43, -34), (-39, -36), (21, -36), (25, -34), (27, -30), (27, -20)])
    pen.part(head, pen.color)
    for x in (-28, -9, 10):
        pen.part(round_rect(x - 2.5, -44, 5, 14, 2.5), pen.metal)
    p = _run(pen, 0, 0.65)
    today = int(p * 11)                                      # the days go by towards the marked one
    for k in range(12):
        x, y = -39 + 16 * (k % 4), -14 + 13.5 * (k // 4)
        cell = round_rect(x, y, 11, 9, 2)
        if k == 9:
            pen.part(cell, pen.alert)
        else:
            pen.fill(cell, pen.ink, 0.2 + 0.42 * (k < today) * min(1.0, (1 - p) / 0.15))
    dial = circle(23, 20, 24)
    pen.outline(dial)
    pen.fill(dial, pen.color)
    _side(pen, smooth([(26, 44), (40, 37), (47, 20), (40, 4), (43, 22), (37, 35)]), 0.25)
    face = circle(23, 20, 18)
    pen.part(face, pen.paper)
    for k in range(12):
        a = TAU * k / 12
        r = 12.5 if k % 3 == 0 else 14.2
        _line(pen, 23 + r * math.cos(a), 20 + r * math.sin(a), 23 + 15.6 * math.cos(a), 20 + 15.6 * math.sin(a), pen.ink, 1.7)
    m = TAU * _run(pen, 0, 0.0) - TAU / 4
    pen.fill(poly([(23, 20)] + [(23 + 12 * math.cos(-TAU / 4 + (m + TAU / 4) * i / 12), 20 + 12 * math.sin(-TAU / 4 + (m + TAU / 4) * i / 12))
                                for i in range(13)]), pen.color, 0.6 * (1 - p))
    _line(pen, 23, 20, 30, 24, pen.ink, 3.4)
    _line(pen, 23, 20, 23 + 12 * math.cos(m), 20 + 12 * math.sin(m), pen.alert, 2.6)
    pen.fill(circle(23, 20, 2.6), pen.ink)
    pen.stroke(_arc(23, 20, 21, 195, 245), pen.paper, 2.2, 0.8)
    pen.flash(face)


# ── places, people, prizes ───────────────────────────────────────────────────
@icon("house", words=("houses", "vivienda", "viviendas", "casa inteligente", "smart home", "casita"),
      labels=("casa", "casas", "hogar", "house", "home"), named=False)
def house(pen: Pen) -> None:
    _puffs(pen, 25, -42, 9, -9, 4.5)
    chimney = rect(19, -40, 12, 22)
    walls = poly([(-34, -4), (0, -34), (34, -4), (34, 40), (-34, 40)])
    roof = poly([(0, -45), (47, -5), (40, 3), (0, -31), (-40, 3), (-47, -5)])
    lawn = round_rect(-48, 38, 96, 7, 3.5)
    pen.outline(chimney, walls, roof, lawn)
    pen.fill(chimney, pen.muted)
    pen.fill(rect(19, -40, 12, 4), pen.ink, 0.45)
    pen.fill(walls, pen.paper)
    _side(pen, poly([(20, -16), (34, -4), (34, 40), (20, 40)]), 0.18)
    pen.shade(poly([(20, -16), (34, -4), (34, 40), (20, 40)]), 0.28)
    pen.fill(poly([(0, -31), (34, -3), (34, 3), (0, -24), (-34, 3), (-34, -3)]), pen.ink, 0.22)
    pen.part(roof, pen.color)
    _side(pen, poly([(0, -45), (47, -5), (40, 3), (0, -31)]), 0.22)
    _shine(pen, (-40, -6), (-7, -34.5), width=2.8)
    pen.part(circle(0, -13, 5.5), pen.dark)
    _line(pen, -5, -13, 5, -13, pen.ink, 1.2)
    _line(pen, 0, -18, 0, -8, pen.ink, 1.2)
    lit = pen.on(0.1, 0.75) or pen.active > 0.2
    window = round_rect(4, 7, 22, 18, 2)
    pen.part(window, pen.metal if lit else pen.dark)
    if lit:
        pen.fill(poly([(6, 23), (12, 9), (16, 9), (10, 23)]), pen.paper, 0.6)
    _line(pen, 15, 7, 15, 25, pen.ink, 1.6)
    _line(pen, 4, 16, 26, 16, pen.ink, 1.6)
    pen.part(round_rect(2, 25, 26, 4, 1.5), pen.paper)
    pen.part(Path((*_arc(-15, 16, 10, 180, 360, 14).cmds, ("L", -5, 40), ("L", -25, 40), ("Z",))), pen.color)
    _side(pen, rect(-10, 13, 5, 27), 0.24)
    pen.part(round_rect(-20, 14, 10, 8, 2), pen.paper)
    pen.fill(circle(-9.5, 28, 1.7), pen.ink)
    sway = _swing(pen, 1.2, 2)
    for side in (-1, 1):                                                     # the bushes move a little in the wind
        for x, r in ((side * 42, 6.0), (side * 35, 8.0)):
            pen.part(circle(x + sway * r / 8, 37, r), pen.color, thin=False)
        pen.fill(circle(side * 35 - 2.5 + sway, 33, 1.7), pen.paper, 0.7)
    pen.fill(lawn, pen.muted)


@icon("shop", words=("supermercado", "supermercados", "supermarket", "supermarkets", "minimarket", "tienda fisica", "storefront",
                     "local comercial"), labels=("tienda", "tiendas", "shop", "shops", "store", "stores", "negocio", "comercio"),
      named=False)
def shop(pen: Pen) -> None:
    walls = rect(-38, -26, 76, 66)
    sign = round_rect(-27, -46, 54, 14, 4)
    step = round_rect(-45, 38, 90, 7, 3)
    n, x0, w = 6, -46, 92 / 6
    awning = poly([(-38, -33), (38, -33), (46, -10), (-46, -10)])
    scallops = [circle(x0 + w * (k + 0.5), -10, w / 2) for k in range(n)]
    pen.outline(sign, walls, step, awning, *scallops)
    pen.fill(walls, pen.paper)
    _side(pen, rect(30, -10, 8, 48), 0.18)
    glass = round_rect(-33, 4, 38, 26, 2)
    pen.part(glass, pen.dark)

    def display() -> None:
        pen.fill(rect(-33, 4, 38, 26), pen.metal, 0.35 if pen.on(0.0, 0.8) else 0.12)
        pen.part(rect(-30, 17, 9, 12), pen.color)                            # goods in the window
        pen.part(smooth([(-17, 29), (-18, 19), (-14, 15), (-14, 10), (-10, 10), (-10, 15), (-6, 19), (-7, 29)], tension=0.3), pen.paper)
        pen.part(circle(-1, 24, 5), pen.alert)
        pen.fill(poly([(-33, 26), (-23, 4), (-17, 4), (-29, 30), (-33, 30)]), pen.paper, 0.3)

    _inside(pen, glass, display)
    pen.part(rect(-35, 29, 42, 4), pen.color)
    door = rect(12, 2, 18, 37)
    pen.part(door, pen.color)
    pen.part(rect(15, 6, 12, 17), pen.dark)
    pen.fill(poly([(16, 22), (22, 7), (25, 7), (19, 22)]), pen.paper, 0.4)
    pen.fill(circle(16, 28, 1.7), pen.ink)
    pen.part(sign, pen.dark)
    for k in range(5):                                                       # the bulbs of the sign, one after another
        lit = not pen.alive or pen.active > 0.2 or int(pen.phase() * 10) % 5 == k
        pen.fill(circle(-18 + 9 * k, -39, 2.6), pen.metal, 1.0 if lit else 0.35)
    for k in range(n):
        a, b = -38 + 76 * k / n, -38 + 76 * (k + 1) / n
        c, d = x0 + w * k, x0 + w * (k + 1)
        color = pen.color if k % 2 == 0 else pen.paper
        half = _arc((c + d) / 2, -10, w / 2, 0, 180, 10)
        strip = Path(poly([(a, -33), (b, -33), (d, -10)], closed=False).cmds + tuple(("L", *p[1:]) for p in half.cmds) + (("Z",),))
        pen.part(strip, color)
    _side(pen, poly([(-46, -14), (46, -14), (46, -9), (-46, -9)]), 0.2)
    pen.fill(step, pen.muted)
    pen.flash(sign)


@icon("worker", words=("obrero", "obreros", "obrera", "obreras", "construction worker", "hard hat", "casco de seguridad"),
      labels=("ingeniero", "ingeniera", "engineer", "casco", "helmet", "tecnico", "tecnica", "technician", "trabajador",
              "trabajadora", "worker", "operario", "operaria"), named=False)
def worker(pen: Pen) -> None:
    shoulders = smooth([(-39, 45), (-35, 24), (-14, 13), (14, 13), (35, 24), (39, 45)], tension=0.45)
    head = circle(0, -6, 19)
    dome = smooth([(-23, -15), (-20, -33), (-7, -43), (7, -43), (20, -33), (23, -15)], tension=0.4)
    brim = round_rect(-28, -18, 56, 8, 4)
    pen.outline(shoulders, head, dome, brim)
    pen.fill(shoulders, pen.dark)
    vest = [poly([(-26, 19), (-13, 13), (-3, 30), (-3, 45), (-29, 45)]), poly([(26, 19), (13, 13), (3, 30), (3, 45), (29, 45)])]
    for part in vest:
        pen.fill(part, pen.color)

    def bands() -> None:                                                     # they shine, and end where the vest does
        for side in (-1, 1):
            pen.fill(poly([(side * 23, 12), (side * 17, 12), (side * 14, 46), (side * 20, 46)]), pen.paper)
            pen.fill(poly([(side * 32, 33), (0, 33), (0, 38), (side * 32, 38)]), pen.paper)

    for part in vest:
        _inside(pen, part, bands)
        pen.stroke(part, pen.ink, pen.line * 0.55)
    _side(pen, smooth([(23, 45), (24, 20), (35, 24), (39, 45)], tension=0.3), 0.22)
    pen.part(poly([(-7, 8), (7, 8), (8, 15), (0, 21), (-8, 15)]), pen.skin)
    pen.fill(head, pen.skin)
    _side(pen, smooth([(10, -10), (19, -10), (18, 2), (6, 12), (12, 1)]), 0.15)
    blink = pen.alive and 0.45 < pen.phase() < 0.52
    look = _swing(pen, 1.2)
    for x in (-7, 7):
        if blink:
            _line(pen, x - 2.4, -4, x + 2.4, -4, pen.ink, 2)
        else:
            pen.fill(circle(x + look, -4, 2.4), pen.ink)
        pen.fill(circle(x * 1.75, 2, 3), pen.alert, 0.3)
    pen.stroke(_arc(0, -2.5, 9, 48, 132, 12), pen.ink, 2.2)
    pen.fill(dome, pen.color)
    _side(pen, smooth([(8, -43), (20, -33), (23, -15), (12, -15), (14, -30)], tension=0.35), 0.24)
    pen.part(round_rect(-5, -46, 10, 30, 4), pen.color)
    _shine(pen, (-17, -21), (-15, -31), (-9, -37), width=3)
    pen.part(brim, pen.color, thin=False)
    pen.fill(round_rect(-23, -16.5, 26, 2, 1), pen.paper, 0.7)
    pen.part(circle(0, -26, 5), pen.dark)                                    # the lamp
    pen.fill(circle(0, -26, 3), pen.paper, 1.0 if pen.on(0.2, 0.7) or pen.active > 0.2 else 0.3)


def _five(r: float, inner: float, cy: float = 0.0) -> list[tuple[float, float]]:
    return [((r if k % 2 == 0 else inner) * math.cos(TAU * k / 10 - TAU / 4),
             cy + (r if k % 2 == 0 else inner) * math.sin(TAU * k / 10 - TAU / 4)) for k in range(10)]


@icon("star", words=("cinco estrellas", "5 estrellas", "five stars", "5 stars"),
      labels=("estrella", "estrellas", "star", "stars", "favorito", "favorite", "calificacion", "rating"), named=False)
def star(pen: Pen) -> None:
    k = 1 + _swing(pen, 0.03)
    pts = [(x * k, y * k + 4) for x, y in _five(43, 20.5)]
    shape = poly(pts)
    pen.outline(shape)
    pen.stroke(shape, pen.ink, pen.line * 2.4)
    pen.fill(shape, pen.color)
    for i in range(0, 10, 2):                                                # each point has a lit side and one in shade
        _side(pen, poly([(0, 4), pts[i], pts[(i + 1) % 10]]), 0.26 if 0 < i < 8 else 0.14)
        pen.fill(poly([(0, 4), pts[i], pts[i - 1]]), pen.paper, 0.28 if i in (0, 8) else 0.1)
    pen.shade(poly([(0, 4), pts[4], pts[5], pts[3]]), 0.3)
    pen.stroke(shape, pen.ink, pen.line * 0.6)
    _shine(pen, (pts[9][0] * 0.55, pts[9][1] * 0.55 + 2), (pts[0][0] - 3.5, pts[0][1] + 15), width=3)
    _sweep(pen, shape, -42, 42, -40, 42, 10, 0.4)
    for x, y, r, o in ((37, -34, 7, 0.0), (-38, -31, 5.5, 0.35), (41, 38, 5, 0.65)):
        _twinkle(pen, x, y, r, o)


@icon("trophy", words=("trofeo", "trofeos", "trophies", "premio", "premios", "award", "awards", "campeon", "campeones",
                       "campeona", "campeonas", "champion", "champions"), labels=("ganador", "ganadora", "winner", "logro"))
def trophy(pen: Pen) -> None:
    for k in range(7):                                                       # confetti
        f = _run(pen, k * 0.37, 0.15 + 0.1 * k)
        x = (-44, 40, -34, 46, -47, 33, 43)[k]
        chip = rect(-2.2, -1.4, 4.4, 2.8)
        with saved(pen.cv):
            pen.cv.translate(x + 2.5 * math.sin(TAU * f), -48 + 76 * f)
            pen.cv.rotate(360 * f)
            pen.fill(chip, (pen.color, pen.alert, pen.paper)[k % 3], min(1.0, 4 * f, 4 * (1 - f)))
    for side in (-1, 1):
        pen.cable(smooth([(side * 23, -32), (side * 39, -33), (side * 38, -14), (side * 17, -2)], closed=False, tension=0.55), 5, pen.color)
    cup = smooth([(-27, -41), (27, -41), (25, -18), (13, 2), (5, 9), (-5, 9), (-13, 2), (-25, -18)], tension=0.25)
    stem = poly([(-5, 7), (5, 7), (8, 21), (-8, 21)])
    rim = round_rect(-30, -46, 60, 8, 4)
    base = [round_rect(-16, 19, 32, 8, 2), round_rect(-24, 26, 48, 18, 3)]
    pen.outline(cup, stem, rim, *base)
    pen.part(stem, pen.color)
    _side(pen, poly([(1, 7), (5, 7), (8, 21), (2, 21)]), 0.28)
    pen.fill(cup, pen.color)
    dim = smooth([(12, -40), (27, -41), (25, -18), (13, 2), (5, 9), (0, 9), (9, -4), (14, -22)], tension=0.25)
    _side(pen, dim, 0.24)
    pen.shade(dim, 0.28)
    pen.part(rim, pen.color)
    pen.fill(round_rect(-25, -44, 24, 2.4, 1.2), pen.paper, 0.8)
    _shine(pen, (-20, -33), (-18.5, -19), (-13, -8), width=3.4)
    pen.part(poly(_five(10.5, 4.8, -20)), pen.paper)
    _sweep(pen, cup, -28, 28, -41, 10, 7)
    pen.part(base[0], pen.metal)
    pen.part(base[1], pen.dark)
    pen.part(round_rect(-13, 31, 26, 8, 1.5), pen.metal)
    pen.fill(rect(-8, 34, 16, 2), pen.ink, 0.65)
    pen.flash(cup)


# ── more devices ─────────────────────────────────────────────────────────────
@icon("graphics_card", words=("tarjeta grafica", "tarjetas graficas", "tarjeta de video", "tarjetas de video", "graphics card",
                              "graphics cards", "video card", "video cards"), named=False)
def graphics_card(pen: Pen) -> None:
    turn = 360 * _run(pen, 0, 0.05)
    bracket = poly([(-49, -31), (-42, -31), (-42, 40), (-46, 40), (-46, 33), (-49, 33)])
    pins = rect(-29, 24, 46, 10)
    body = poly([(-42, -26), (42, -26), (48, -19), (48, 19), (42, 26), (-42, 26)])
    plug = rect(22, -32, 17, 8)
    pen.outline(bracket, pins, body, plug)
    pen.fill(bracket, pen.muted)
    pen.fill(plug, pen.dark)
    for k in range(4):
        pen.fill(rect(24 + 3.6 * k, -30, 2, 4), pen.metal)
    pen.fill(pins, pen.metal)
    for k in range(1, 11):
        _line(pen, -29 + 4.2 * k, 27, -29 + 4.2 * k, 33.5, pen.ink, 1.1, 0.7)
    pen.fill(rect(-14, 26, 4, 8), pen.ink)
    pen.fill(body, pen.color)
    _side(pen, poly([(-42, 16), (48, 16), (48, 19), (42, 26), (-42, 26)]), 0.26)
    pen.shade(poly([(-42, 16), (48, 16), (48, 19), (42, 26), (-42, 26)]), 0.3)
    _shine(pen, (-37, -22), (-10, -22), width=2.2)
    for k in range(7):                                                       # the fins between the fans
        _line(pen, 1 + 2 * (k - 3), -15, 1 + 2 * (k - 3), 15, pen.ink, 0.9, 0.45)
    for x in (-21, 23):
        ring = circle(x, 0, 19)
        pen.part(ring, pen.dark, thin=False)
        for k in range(7):
            a = math.radians(turn + 360 * k / 7)

            def at(r: float, da: float, a: float = a, x: float = x) -> tuple[float, float]:
                return x + r * math.cos(a + da), r * math.sin(a + da)

            blade = smooth([at(5, 0), at(11, 0.12), at(16.5, 0.5), at(16, 0.82), at(9.5, 0.62), at(5, 0.7)], tension=0.4)
            pen.fill(blade, pen.paper, 0.9 if k % 2 == 0 else 0.7)
        pen.part(circle(x, 0, 6), pen.color)
        pen.fill(circle(x - 1.6, -1.8, 1.6), pen.paper, 0.8)
        pen.stroke(_arc(x, 0, 16.6, 200, 250), pen.paper, 1.4, 0.55)
    for k in range(3):
        pen.led(-39.2, -14 + 14 * k, 1.6, offset=k / 3, color=pen.paper)
    pen.flash(body)


@icon("memory_modules", words=("modulo de memoria", "modulos de memoria", "memory module", "memory modules", "memory stick",
                               "memory sticks", "kit de memoria"), named=False)
def memory_modules(pen: Pen) -> None:
    chase = int(_run(pen, 0, 0.0) * 12)
    for k, (dx, dy) in enumerate(((14, -25), (7, -3), (0, 19))):             # from the back to the front
        with saved(pen.cv):
            pen.cv.translate(dx - 7, dy)
            comb = [(-42, 0)] + [p for i in range(8) for p in ((-42 + 10.5 * i + 1.5, -18), (-42 + 10.5 * i + 8, -18),
                                                               (-42 + 10.5 * i + 9.2, -14.5), (-42 + 10.5 * i + 10.5, -14.5))][:-2]
            sink = poly([*comb, (42, -14.5), (42, 14), (-42, 14)])
            pins = rect(-38, 13, 76, 8)
            pen.outline(sink, pins)
            pen.fill(pins, pen.metal)
            for i in range(1, 15):
                _line(pen, -38 + 5.07 * i, 15, -38 + 5.07 * i, 20.5, pen.ink, 1.1, 0.6)
            pen.fill(rect(-7, 13, 4.5, 8.5), pen.ink)
            pen.fill(sink, pen.color)
            if k < 2:
                _side(pen, sink, 0.3 - 0.13 * k)
            _side(pen, rect(-42, 7, 84, 7), 0.22)
            pen.shade(rect(-42, 7, 84, 7), 0.28)
            plate = poly([(-30, -8), (26, -8), (32, 4), (-24, 4)])
            pen.part(plate, pen.dark)
            pen.fill(rect(-20, -3.5, 22, 2.6), pen.paper, 0.75)
            _shine(pen, (-38, -9), (-38, 3), width=2)
            for i in range(4):                                               # lights run along every module
                on = not pen.alive or pen.active > 0.2 or (chase + k) % 4 == i
                pen.fill(circle(10 + 5 * i, -2.2, 1.7), pen.paper, 1.0 if on else 0.25)


@icon("usb_c", words=("usb c", "usb-c", "usbc", "usb tipo c", "cable tipo c", "cargador tipo c", "puerto tipo c", "usb type c",
                       "type c cable", "type c charger", "type c port"), labels=("tipo c", "type c", "type-c"), named=False)
def usb_c(pen: Pen) -> None:
    push = _swing(pen, 1.8)
    pts = smooth_points([(46, 45), (26, 45), (8, 46), (0, 41), (0, 32)])
    pen.cable(poly(pts, closed=False), 7, pen.dark)
    f = _run(pen, 0, 0.5)                                                    # charge that comes up the cable
    for k in range(3):
        g = (f + k / 3) % 1.0
        (x, y), _ = point_at(pts, g)
        pen.fill(circle(x, y, 2.2), pen.color, min(1.0, 7 * g))
    device = round_rect(-44, -48, 88, 27, 7)                                 # the oval port is what tells it apart
    pen.outline(device)
    pen.fill(device, pen.paper)
    _side(pen, round_rect(-44, -27, 88, 6, 3), 0.2)
    pen.part(round_rect(-21, -42, 42, 14, 7), pen.metal, thin=False)
    pen.part(round_rect(-16.5, -38.6, 33, 7.2, 3.6), pen.ink)
    pen.fill(round_rect(-10, -36.2, 20, 2.4, 1.2), pen.paper)
    pen.led(35, -35, 2.6, color=pen.color)
    with saved(pen.cv):
        pen.cv.translate(0, push)
        relief = poly([(-8, 24), (8, 24), (5.5, 36), (-5.5, 36)])
        body = round_rect(-20, -4, 40, 30, 8)
        shell = round_rect(-14, -14, 28, 16, 4)
        pen.outline(relief, body, shell)
        pen.fill(relief, pen.dark)
        for y in (29, 32.5):
            _line(pen, -5, y, 5, y, pen.paper, 1.5, 0.45)
        pen.fill(shell, pen.metal)
        _side(pen, rect(7, -13, 7, 11), 0.25)
        pen.fill(body, pen.color)
        _side(pen, round_rect(9, -4, 11, 30, 6), 0.24)
        pen.shade(round_rect(9, -4, 11, 30, 6), 0.3)
        _shine(pen, (-15, 3), (-15, 15), alpha=0.7)
        pen.part(poly([(4, -1), (-8, 12), (-1, 12), (-4, 23), (8, 9), (1, 9)]), pen.paper)
        pen.flash(body)
    if pen.on(0.1, 0.45) or pen.active > 0.2:
        for side in (-1, 1):
            _line(pen, side * 22, -13, side * 31, -10, pen.paper, 2.6)


@icon("headphones", words=("audifono", "audifonos", "auricular", "auriculares", "headphone", "headset", "headsets", "earbuds",
                           "earphones"))
def headphones(pen: Pen) -> None:
    for k in range(3):                                                       # what they play
        h = 9 + 13 * motion.wave(pen.t, k * 0.37, 2) if pen.alive else (12, 22, 15)[k]
        for color, w in ((pen.ink, 4 + 2 * pen.line), (pen.color, 4)):
            _line(pen, -9 + 9 * k, 16 - h / 2, -9 + 9 * k, 16 + h / 2, color, w)
    band = _arc(0, 2, 36, 183, 357, 24)
    pen.cable(band, 9, pen.dark)
    pen.stroke(_arc(0, 2, 38, 205, 262, 10), pen.paper, 2.2, 0.55)
    pad = _arc(0, 2, 31, 225, 315, 12)
    pen.stroke(pad, pen.ink, 6 + pen.line)
    pen.stroke(pad, pen.color, 6)
    for side in (-1, 1):
        def m(x: float, side: int = side) -> float:
            return side * x
        yoke = poly([(m(33), -8), (m(39), -8), (m(41), 6), (m(33), 6)])
        cushion = round_rect(min(m(20), m(29)), -5, 9, 39, 4.5)
        cup = smooth([(m(28), -7), (m(40), -6), (m(47), 4), (m(48), 15), (m(47), 26), (m(40), 36), (m(28), 37)], tension=0.35)
        pen.outline(yoke, cushion, cup)
        pen.fill(yoke, pen.metal)
        pen.fill(cushion, pen.dark)
        pen.fill(cup, pen.color)
        if side > 0:
            _side(pen, smooth([(40, -6), (47, 4), (48, 15), (47, 26), (40, 36), (28, 37), (36, 26), (39, 12)], tension=0.35), 0.26)
        else:
            _side(pen, smooth([(-46, 26), (-40, 36), (-28, 37), (-28, 28), (-37, 27)], tension=0.35), 0.24)
            _shine(pen, (-43, 5), (-40, -1), (-34, -3), width=2.6)
        pen.part(circle(m(38), 15, 5.2), pen.paper)
        pen.led(m(38), 15, 2, offset=0.25 * side)
    pen.flash(oval(-38, 15, 9, 20))


@icon("smartwatch", words=("reloj inteligente", "relojes inteligentes", "smartwatches", "smart watch", "smart watches"))
def smartwatch(pen: Pen) -> None:
    straps = [poly([(-18, -28), (-15, -49), (15, -49), (18, -28)]), poly([(-18, 28), (-15, 49), (15, 49), (18, 28)])]
    crown = [round_rect(30, -13, 7, 13, 2.5), round_rect(30, 6, 5, 12, 2)]
    case = round_rect(-32, -34, 64, 68, 17)
    pen.outline(*straps, *crown, case)
    for s in straps:
        pen.fill(s, pen.color)
    _side(pen, poly([(6, -28), (5, -49), (15, -49), (18, -28)]), 0.24)
    _side(pen, poly([(6, 28), (5, 49), (15, 49), (18, 28)]), 0.24)
    for y in (39, 45):
        pen.fill(round_rect(-4, y - 1.2, 8, 2.4, 1.2), pen.ink, 0.6)
    for y in (-45, -39):
        _line(pen, -11, y, 11, y, pen.ink, 1.2, 0.35)
    for c in crown:
        pen.fill(c, pen.metal)
    pen.fill(case, pen.metal)
    _side(pen, poly([(22, -32), (32, -20), (32, 20), (22, 33), (24, 0)]), 0.25)
    screen = round_rect(-26, -28, 52, 56, 12)
    pen.part(screen, pen.dark)
    for r, base, col, off in ((17, 0.72, pen.color, 0.0), (11, 0.5, pen.metal, 0.4)):      # the rings of the day
        full = base + 0.2 * math.sin(TAU * pen.phase(off)) if pen.alive else base
        pen.stroke(circle(0, -7, r), pen.paper, 4, 0.16)
        pen.stroke(_arc(0, -7, r, -90, -90 + 360 * full, 28), col, 4)
    heart = smooth([(0, -2.5), (-5, -8), (-2.7, -11.4), (0, -9.4), (2.7, -11.4), (5, -8)], tension=0.35)
    pen.fill(heart, pen.paper, 1.0 if pen.on(0.0, 0.25) or pen.on(0.5, 0.25) else 0.6)

    def pulse() -> None:
        shift = 26 * _run(pen, 0, 0.0)                                       # the beat runs by, one period per loop
        for k in range(-1, 3):
            x = -26 + 26 * k - shift
            pen.stroke(poly([(x, 19), (x + 8, 19), (x + 11, 14), (x + 15, 24), (x + 18, 19), (x + 26, 19)], closed=False),
                       pen.paper, 2.2)

    _inside(pen, round_rect(-22, 12, 44, 14, 4), pulse)
    _shine(pen, (-29, -17), (-26, -26), (-18, -31), width=2.2)
    pen.flash(screen)


@icon("gamepad", words=("videojuego", "videojuegos", "video game", "video games", "videogame", "videogames", "gamepads",
                        "joystick", "joysticks", "game controller", "control de videojuegos", "gaming", "gamer", "gamers"),
      labels=("consola", "mando", "controller", "juego", "juegos", "game", "games"))
def gamepad(pen: Pen) -> None:
    pen.cable(smooth([(0, -20), (2, -34), (16, -38), (22, -48)], closed=False), 3.6)
    triggers = [round_rect(-36, -29, 21, 13, 5), round_rect(15, -29, 21, 13, 5)]
    body = smooth([(-22, -23), (22, -23), (38, -19), (46, 4), (49, 26), (42, 36), (31, 32), (18, 15), (-18, 15), (-31, 32),
                   (-42, 36), (-49, 26), (-46, 4), (-38, -19)], tension=0.42)
    pen.outline(*triggers, body)
    for tr in triggers:
        pen.fill(tr, pen.dark)
    pen.fill(body, pen.color)
    dim = smooth([(49, 26), (42, 36), (31, 32), (18, 15), (-18, 15), (-31, 32), (-42, 36), (-48, 30), (-40, 28), (-26, 9), (26, 9),
                  (40, 27)], tension=0.35)
    _side(pen, dim, 0.24)
    pen.shade(dim, 0.28)
    _shine(pen, (-38, -10), (-33, -16), (-22, -18.5), width=2.8)
    cross = poly([(-31, -13), (-25, -13), (-25, -8), (-20, -8), (-20, -2), (-25, -2), (-25, 3), (-31, 3), (-31, -2), (-36, -2),
                  (-36, -8), (-31, -8)])
    pen.part(cross, pen.dark)
    pen.fill(circle(-28, -5, 1.8), pen.paper, 0.5)
    now = int(_run(pen, 0, 0.1) * 8) % 4                                     # someone is playing
    for k, (x, y, c) in enumerate(((28, -13, pen.paper), (36, -5, pen.alert), (28, 3, pen.metal), (20, -5, pen.muted))):
        down = pen.alive and k == now
        pen.fill(circle(x, y + 1.2, 4.4), pen.ink)
        pen.part(circle(x, y + (0.8 if down else -0.4), 4), pen.paper if down else c)
    a = TAU * _run(pen, 0, 0.1)
    for side in (-1, 1):
        x, y = side * 11, 6
        pen.part(circle(x, y, 7.4), pen.dark)
        dx, dy = 1.9 * math.cos(a * side), 1.9 * math.sin(a * side)
        pen.part(circle(x + dx, y + dy, 5), pen.muted)
        pen.fill(circle(x + dx - 1.4, y + dy - 1.6, 1.4), pen.paper, 0.8)
    pen.part(round_rect(-9, -17, 18, 9, 3), pen.dark)
    pen.led(0, -12.5, 2, offset=0.1, color=pen.paper)
    pen.flash(body)


@icon("printer", words=("impresora", "impresoras", "printers", "fotocopiadora", "photocopier"))
def printer(pen: Pen) -> None:
    feed = _run(pen, 0, 0.75)
    stock = poly([(-23, -18), (-26, -45), (22, -45), (25, -18)])
    body = round_rect(-45, -20, 90, 45, 8)
    last = max(0.0, (feed - 0.75) / 0.25)                                    # a finished page drops while the next one shows
    out = 8 * last if last > 0 else 8 + 23 * feed / 0.75

    def sheet(length_out: float) -> Path:
        return poly([(-25, 14), (25, 14), (28, 14 + length_out), (-28, 14 + length_out)])

    page = sheet(max(out, 3.0))
    pen.outline(stock, body, page)
    pen.fill(stock, pen.paper)
    _side(pen, poly([(14, -45), (22, -45), (25, -18), (15, -18)]), 0.15)
    for y in (-38, -31):
        _line(pen, -18, y, 10, y, pen.ink, 1.8, 0.3)
    pen.fill(body, pen.color)
    pen.fill(poly([(-45, -11), (-43, -17), (-38, -20), (38, -20), (43, -17), (45, -11)]), pen.paper, 0.35)
    _side(pen, round_rect(-45, 12, 90, 13, 6), 0.26)
    pen.shade(round_rect(-45, 12, 90, 13, 6), 0.3)
    _line(pen, -44, -9, 44, -9, pen.ink, 1.4, 0.55)
    _shine(pen, (-39, -16), (-20, -16), width=2.2)
    panel = round_rect(16, -5, 23, 11, 2.5)
    pen.part(panel, pen.dark)
    pen.fill(rect(19, -2, 17 * feed, 2), pen.paper, 0.9)
    pen.fill(rect(19, 1.6, 10, 1.6), pen.paper, 0.4)
    for k in range(2):
        pen.led(-36 + 9 * k, 0, 2.6, offset=0.4 * k, color=pen.paper if k else pen.alert)
    pen.part(round_rect(-31, 11, 62, 6.5, 3), pen.ink)

    def page_out(length_out: float) -> None:                                 # what it prints comes out with the page
        paper = sheet(length_out)
        pen.part(paper, pen.paper)
        y = 14 + length_out

        def printed() -> None:
            pen.part(rect(-20, y - 13, 17, 9), pen.color)
            for k, w in enumerate((18, 12)):
                pen.fill(rect(2, y - 12 + 5 * k, w, 2.4), pen.ink, 0.6)
            for k, w in enumerate((39, 30)):
                pen.fill(rect(-20, y - 20 - 5.5 * k, w, 2.4), pen.ink, 0.45)
            pen.fill(rect(-30, 14, 60, 4.5), pen.ink, 0.3)

        _inside(pen, paper, printed)

    page_out(max(out, 3.0))
    if last > 0:
        with saved(pen.cv):
            pen.cv.push_alpha(1 - last)
            pen.cv.translate(0, 7 * last)
            pen.outline(sheet(31))
            page_out(31)
            pen.cv.restore()
    pen.flash(panel)


@icon("robot", words=("robots", "bot", "bots", "chatbot", "chatbots", "chatgpt", "ia", "ai", "inteligencia artificial",
                      "artificial intelligence", "asistente virtual", "asistente de ia", "ai assistant"),
      labels=("asistente", "assistant", "modelo de lenguaje"))
def robot(pen: Pen) -> None:
    tilt = _swing(pen, 2.5)
    wave, sorry = _swing(pen, 14, 2), pen.active < 0              # (something went wrong: it does not wave nor smile)
    hand = (38, 40) if sorry else (43 + wave * 0.12, 7)
    left = smooth([(-23, 24), (-36, 28), (-38, 40)], closed=False)
    right = smooth([(23, 24), (36, 28), hand] if sorry else [(23, 24), (36, 22), (hand[0], 8)], closed=False)
    pen.cable(left, 6, pen.muted)
    pen.cable(right, 6, pen.muted)
    for x, y in ((-38, 40), hand):
        pen.part(circle(x, y, 5.6), pen.color, thin=False)
    neck = rect(-7, 8, 14, 9)
    torso = smooth([(-24, 17), (24, 17), (27, 32), (20, 47), (-20, 47), (-27, 32)], tension=0.28)
    pen.outline(neck, torso)
    pen.fill(neck, pen.muted)
    pen.fill(torso, pen.paper)
    _side(pen, smooth([(12, 17), (24, 17), (27, 32), (20, 47), (8, 47), (15, 32)], tension=0.28), 0.2)
    pen.part(circle(0, 31, 7.5), pen.dark)
    pen.fill(circle(0, 31, 3 + 2 * (motion.wave(pen.t, cycles=2) if pen.alive else 0.5)), pen.color)
    with saved(pen.cv):
        pen.cv.rotate(tilt, 0, 10)
        pen.cable(poly([(0, -30), (0, -41)], closed=False), 3, pen.muted)
        ears = [round_rect(-42, -18, 9, 18, 4), round_rect(33, -18, 9, 18, 4)]
        skull = round_rect(-35, -32, 70, 43, 16)
        pen.outline(*ears, skull)
        for e in ears:
            pen.fill(e, pen.color)
        pen.fill(skull, pen.paper)
        _side(pen, smooth([(22, -31), (35, -19), (35, -3), (24, 11), (-22, 11), (-30, 7), (18, 5), (28, -8)], tension=0.35), 0.2)
        _shine(pen, (-30, -16), (-27, -24), (-19, -28.5), width=2.6, alpha=1)
        pen.part(circle(0, -43, 5), pen.alert if pen.on(0.0, 0.5) or pen.active > 0.2 else pen.muted, thin=False)
        face = round_rect(-27, -24, 54, 27, 11)
        pen.part(face, pen.color, thin=False)
        blink = pen.alive and 0.6 < pen.phase() < 0.67
        look = _swing(pen, 2)
        for x in (-12, 12):
            if blink:
                _line(pen, x - 4 + look, -12, x + 4 + look, -12, pen.ink, 2.6)
            else:
                pen.fill(round_rect(x - 4 + look, -18.5, 8, 11.5, 4), pen.ink)
                pen.fill(circle(x - 1.4 + look, -15.6, 1.6), pen.paper)
        pen.stroke(_arc(0, 4.5, 9, 228, 312, 12) if sorry else _arc(0, -10.5, 9, 48, 132, 12), pen.ink, 2.3)
        pen.flash(face)


# 17 × 17 is a size no QR code has (the smallest is 21), so the pattern reads as one and scans to nothing
_QR = 17


def _qr_dark(c: int, r: int) -> bool:
    for x0, y0 in ((0, 0), (_QR - 5, 0), (0, _QR - 5)):
        if x0 - 1 <= c <= x0 + 5 and y0 - 1 <= r <= y0 + 5:
            return False                                                     # the corner eyes are drawn whole
    return motion.noise(c * 17.3 + r * 5.9 + c * r * 0.71) > 0.5


@icon("qr_code", words=("qr", "codigo qr", "codigos qr", "qr code", "qr codes"), named=False)
def qr_code(pen: Pen) -> None:
    card = round_rect(-38, -38, 76, 76, 7)
    pen.outline(card)
    pen.fill(card, pen.paper)
    _side(pen, poly([(-34, 38), (34, 38), (38, 33), (-38, 33)]), 0.2)
    u, o = 66 / _QR, -33.0
    for r in range(_QR):
        c = 0
        while c < _QR:                                                       # each run of dark squares as one piece
            end = c
            while end < _QR and _qr_dark(end, r):
                end += 1
            if end > c:
                pen.fill(rect(o + c * u, o + r * u, (end - c) * u, u + (0.4 if r < _QR - 1 else 0)), pen.ink)
            c = end + 1
    for x0, y0 in ((0, 0), (_QR - 5, 0), (0, _QR - 5)):
        x, y = o + x0 * u, o + y0 * u
        pen.fill(round_rect(x, y, 5 * u, 5 * u, 4), pen.ink)
        pen.fill(round_rect(x + 0.8 * u, y + 0.8 * u, 3.4 * u, 3.4 * u, 2.6), pen.paper)
        pen.fill(round_rect(x + 1.5 * u, y + 1.5 * u, 2 * u, 2 * u, 1.6), pen.color)
        pen.stroke(round_rect(x + 1.5 * u, y + 1.5 * u, 2 * u, 2 * u, 1.6), pen.ink, 1.2)
    for sx in (-1, 1):                                                       # the corners of the reader
        for sy in (-1, 1):
            corner = poly([(sx * 47, sy * 33), (sx * 47, sy * 47), (sx * 33, sy * 47)], closed=False)
            pen.stroke(corner, pen.ink, 4.5 + 2 * pen.line)
            pen.stroke(corner, pen.color, 4.5)
    y = _swing(pen, 33)                                                      # and its light, up and down
    pen.fill(rect(-38, y - 6, 76, 12), pen.alert, 0.22)
    pen.stroke(poly([(-43, y), (43, y)], closed=False), pen.alert, 2.8)
    pen.flash(card)


@icon("hourglass", words=("reloj de arena", "relojes de arena", "hourglasses", "sand clock"), labels=("espera", "waiting"))
def hourglass(pen: Pen) -> None:
    p = _run(pen, 0, 0.45)
    done = min(p / 0.8, 1.0)                                                 # it empties, then turns over: a full loop
    turn = 180 * motion.ease_in_out((p - 0.82) / 0.18) if p > 0.82 else 0.0
    with saved(pen.cv):
        pen.cv.scale(1 - 0.14 * math.sin(math.radians(turn)))                # its corners stay in the box
        pen.cv.rotate(turn)
        glass = smooth([(-25, -36), (25, -36), (23, -18), (5, -2), (5, 2), (23, 18), (25, 36), (-25, 36), (-23, 18), (-5, 2),
                        (-5, -2), (-23, -18)], tension=0.35)
        posts = [round_rect(side * 33 - 2.5, -38, 5, 76, 2.5) for side in (-1, 1)]
        caps = [round_rect(-39, -46, 78, 11, 5), round_rect(-39, 35, 78, 11, 5)]
        pen.outline(*posts, glass, *caps)
        for post in posts:
            pen.fill(post, pen.metal)
        pen.fill(glass, pen.paper)

        def sand() -> None:
            top = -29 + 29 * done
            if done < 1:
                pen.fill(poly([(-30, top - 1), (0, min(top + 4 * min(1.0, 4 * done), 0)), (30, top - 1), (30, 0), (-30, 0)]), pen.color)
                pen.fill(rect(-1.3, -1, 2.6, 37), pen.color)
            q = turn / 180                                                   # turning over, the pile fills the neck again
            low, side, base = (motion.lerp(a, b, q) for a, b in ((36 - 27 * done ** 0.8, -1), (43 - 27 * done ** 0.8, 0), (37, 30)))
            if done > 0:
                pen.fill(smooth([(-32, base), (-22, side), (0, low), (22, side), (32, base)], tension=0.4 * (1 - q)), pen.color)

        _inside(pen, glass, sand)
        pen.stroke(glass, pen.ink, pen.line * 0.7)
        for cap in caps:
            pen.fill(cap, pen.dark)
            pen.stroke(cap, pen.ink, pen.line * 0.6)
        if turn > 90:                                                        # the light stays where it is
            pen.cv.rotate(180)
        light = abs(math.cos(math.radians(turn)))
        _side(pen, smooth([(13, -36), (25, -36), (23, -18), (6, -3), (11, -18)], tension=0.35), 0.13 * light)
        _side(pen, smooth([(6, 3), (23, 18), (25, 36), (13, 36), (12, 20)], tension=0.35), 0.13 * light)
        _shine(pen, (-19, -29), (-17, -19), (-10, -11), width=2.8, alpha=light)
        _shine(pen, (-18, 30), (-17, 22), width=2.6, alpha=0.9 * light)
        for y in (-41, 40):
            _line(pen, -32, y, 6, y, pen.paper, 2.2, 0.55 * light)


@icon("magnet", words=("iman", "imanes", "magnets", "magnetico", "magnetica", "magnetic"))
def magnet(pen: Pen) -> None:
    pull = _run(pen, 0, 0.35)
    for side in (-1, 1):                                                     # the field, wave by wave
        for k in range(3):
            f = (pull + k / 3) % 1.0
            pen.stroke(_arc(side * 23, 35 + 10 * (1 - f), 5 + 5 * (1 - f), 200, 340, 8), pen.paper, 2.4, 0.9 * math.sin(math.pi * f))
    with saved(pen.cv):
        pen.cv.translate(_swing(pen, 0.7, 8), 0)
        shape = Path(poly([(-35, 28), (-35, -10)], closed=False).cmds
                     + tuple(("L", *c[1:]) for c in _arc(0, -10, 35, 180, 360, 30).cmds)
                     + (("L", 35, 28), ("L", 13, 28), ("L", 13, -10))
                     + tuple(("L", *c[1:]) for c in _arc(0, -10, 13, 360, 180, 20).cmds)
                     + (("L", -13, 28), ("Z",)))
        pen.outline(shape)
        pen.fill(shape, pen.color)
        dim = Path((("M", 26, 14), ("L", 26, -10))
                   + tuple(("L", *c[1:]) for c in _arc(0, -10, 26, 360, 290, 12).cmds)
                   + tuple(("L", *c[1:]) for c in _arc(0, -10, 35, 290, 360, 12).cmds) + (("L", 35, 14), ("Z",)))
        _side(pen, dim, 0.26)
        pen.shade(dim, 0.3)
        _side(pen, Path((("M", -18, 14), ("L", -18, -10)) + tuple(("L", *c[1:]) for c in _arc(0, -10, 18, 180, 300, 12).cmds)
                        + tuple(("L", *c[1:]) for c in _arc(0, -10, 13, 300, 180, 12).cmds) + (("L", -13, 14), ("Z",))), 0.2)
        for x in (-35, 13):
            pen.part(rect(x, 13, 22, 15), pen.paper)
            _side(pen, rect(x + 15, 13, 7, 15), 0.24)
        pen.stroke(_arc(0, -10, 30, 185, 250, 12), pen.paper, 3.2, 0.8)
        pen.flash(shape)
    for x, y, r, k in ((-24, 41, 6, 0.0), (24, 41, 5.4, 0.5)):               # a nut and a ball that cannot resist
        lift = 5 * motion.wave(pen.t, k, 2) if pen.alive else 3.0
        if k:
            ball = circle(x, y - lift + 2, r)
            pen.outline(ball)
            pen.fill(ball, pen.metal)
            pen.fill(circle(x - 1.8, y - lift, 1.7), pen.paper, 0.9)
        else:
            nut = poly([(x + r * 1.2 * math.cos(TAU * i / 6), y - lift + r * 1.2 * math.sin(TAU * i / 6)) for i in range(6)])
            pen.outline(nut)
            pen.fill(nut, pen.metal)
            pen.part(circle(x, y - lift, 2.6), pen.dark)


DESCRIPTIONS.update({
    "remote": ("un control remoto", "a remote control"),
    "flashlight": ("una linterna", "a flashlight"),
    "wallet": ("una billetera", "a wallet"),
    "truck": ("un camión", "a truck"),
    "fleet": ("una flota de camiones", "a fleet of trucks"),
    "car": ("un carro", "a car"),
    "parcel": ("una caja o un paquete para enviar", "a box or a parcel to ship"),
    "warehouse": ("una bodega o un almacén con mercancía", "a warehouse with goods"),
    "fuel": ("un surtidor de gasolina o el combustible", "a fuel pump or fuel"),
    "road": ("una carretera", "a road"),
    "route": ("una ruta entre dos lugares", "a route between two places"),
    "thermometer": ("un termómetro o la temperatura", "a thermometer or the temperature"),
    "snowflake": ("un copo de nieve o el frío", "a snowflake or the cold"),
    "receipt": ("un recibo de compra", "a receipt"),
    "bank": ("un banco (de dinero)", "a bank (for money)"),
    "clipboard": ("una lista de tareas en una tabla", "a checklist on a clipboard"),
    "id_card": ("un carnet o documento de identidad", "an ID card"),
    "stamp": ("un sello que aprueba un papel", "a rubber stamp approving a paper"),
    "deadline": ("una fecha límite: un calendario con reloj", "a deadline: a calendar with a clock"),
    "house": ("una casa", "a house"),
    "shop": ("una tienda", "a shop"),
    "worker": ("una persona con casco de trabajo", "a person with a hard hat"),
    "star": ("una estrella", "a star"),
    "trophy": ("un trofeo o un premio", "a trophy or a prize"),
    "graphics_card": ("una tarjeta gráfica", "a graphics card"),
    "memory_modules": ("varios módulos de memoria", "several memory modules"),
    "usb_c": ("un conector USB-C", "a USB-C plug"),
    "headphones": ("unos audífonos", "a pair of headphones"),
    "smartwatch": ("un reloj inteligente", "a smartwatch"),
    "gamepad": ("un control de videojuegos", "a game controller"),
    "printer": ("una impresora", "a printer"),
    "robot": ("un robot o la inteligencia artificial", "a robot or artificial intelligence"),
    "qr_code": ("un código QR", "a QR code"),
    "hourglass": ("un reloj de arena: esperar", "an hourglass: waiting"),
    "magnet": ("un imán", "a magnet"),
})
