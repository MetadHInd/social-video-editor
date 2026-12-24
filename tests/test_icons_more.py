"""The second set of illustrations (icons_more.py): the words that reach each one, the ones that must not, the
names that only count as a whole label, the seamless loop, and the optional depth (theme icon_depth)."""
from __future__ import annotations

import pytest

from social_video_editor.domain.graphics import RecordingCanvas, Stage, build_theme, icons, make_scene, motion, saved
from social_video_editor.domain.graphics.icons import DESCRIPTIONS, ICONS, LABELS, WORDS, draw_icon, find_icon, label_icon
from social_video_editor.domain.graphics.paths import circle, rect
from social_video_editor.domain.models import PlanError

PRINTED = {"stroke": {"outline": 6, "halo": 3}}

SAID = {                # icon → (Spanish sentence, English sentence, a near miss that must not give it)
    "truck": ("Los camiones salen temprano", "The trucks leave early", "Van a salir"),
    "fleet": ("Toda la flota conectada", "The whole fleet online", "Flotar en el mar"),
    "car": ("Tu carro nuevo", "Your car is new", "Guardado automático"),
    "parcel": ("Llegó la encomienda", "The parcel arrived", "Un paquete de datos"),
    "warehouse": ("El centro de distribución", "A distribution center", "El almacén de datos"),
    "fuel": ("Gastas menos gasolina", "You burn less gasoline", "Gaseosa fría"),
    "road": ("En la carretera", "On the highway", "A road map"),
    "route": ("La mejor ruta", "A long itinerary", "La ruta del archivo"),
    "thermometer": ("Sube la temperatura", "The temperature rises", "Una temporada larga"),
    "snowflake": ("Cae nieve", "Snow falls", "Una nevada fuerte"),
    "receipt": ("Guarda los recibos", "Keep the receipt", "Recibo un correo"),
    "bank": ("Tu cuenta bancaria", "Your bank account", "Un banco de pruebas"),
    "clipboard": ("Copia al portapapeles", "Copy to the clipboard", "Portarse bien"),
    "id_card": ("Tu cédula", "Your ID card", "The same idea"),
    "stamp": ("Un sello de goma", "A rubber stamp", "Lleva el sello de la casa"),
    "deadline": ("La fecha límite", "The deadline", "Sin límite"),
    "house": ("Una casa inteligente", "A smart home", "Llega a casa tarde"),
    "shop": ("En el supermercado", "At the supermarket", "Store the file"),
    "remote": ("Busca el control remoto", "The remote control is lost", "Un servidor remoto"),
    "flashlight": ("Prende la linterna", "Turn on the flashlight", "Lines of text"),
    "wallet": ("Saca la billetera", "Your wallet is empty", "La cartera de clientes"),
    "worker": ("El obrero llega", "Wear a hard hat", "Un ingeniero de software"),
    "star": ("Cinco estrellas", "Five stars", "La estrella del show"),
    "trophy": ("Ganó un premio", "It won an award", "Es premium"),
    "graphics_card": ("Una tarjeta gráfica", "A graphics card", "Una tarjeta de crédito"),
    "memory_modules": ("Dos módulos de memoria", "Two memory modules", "Un módulo de clases"),
    "usb_c": ("Un cargador tipo C", "A type-C port", "Hepatitis tipo C"),
    "headphones": ("Usa audífonos", "Wear headphones", "Un audio"),
    "smartwatch": ("Un reloj inteligente", "A smartwatch", "Un reloj viejo"),
    "gamepad": ("Un videojuego nuevo", "A gamepad", "Un juego de llaves"),
    "printer": ("La impresora falla", "The printer fails", "Me impresiona"),
    "robot": ("La IA responde", "A robot answers", "Había otra"),
    "qr_code": ("Escanea el código QR", "Scan the QR code", "El código postal"),
    "hourglass": ("Un reloj de arena", "An hourglass", "La arena de la playa"),
    "magnet": ("Un imán fuerte", "A strong magnet", "Una imagen"),
}
NEW = sorted(n for n, fn in ICONS.items() if fn.__module__.endswith(".icons_more"))


def test_every_new_illustration_is_described_and_tried_here():
    assert NEW == sorted(SAID)
    assert all(DESCRIPTIONS[n][0] and DESCRIPTIONS[n][1] for n in NEW)


@pytest.mark.parametrize("name", sorted(SAID))
def test_words_that_reach_it_and_a_near_miss(name):
    es, en, miss = SAID[name]
    assert find_icon(es) == name and find_icon(en) == name
    assert find_icon(miss) != name


@pytest.mark.parametrize("text, name", [
    ("La llave de tu casa", "key"), ("Your house keys", "key"), ("El wifi de la casa", "router"), ("En el mapa", "pin"),
    ("Tienda de apps", "app"), ("Un cable USB-C", "cable"), ("El reloj", "clock"), ("La factura", "money"),
    ("La memoria RAM", "ram"), ("Una GPU", "chip"), ("Tu documento", "file"), ("Un calendario", "calendar"),
    ("Road map", "pin"), ("Un cable", "cable"), ("La fecha", "calendar"), ("Un video", "video"),
])
def test_the_illustrations_that_were_there_keep_their_words(text, name):
    assert find_icon(text) == name and label_icon(text) == name


@pytest.mark.parametrize("label, name", [
    ("Casa", "house"), ("La casa", "house"), ("Tus casas", "house"), ("HOUSE", "house"), ("Boxes", "parcel"), ("Caja", "parcel"),
    ("Recibo", "receipt"), ("Bodega", "warehouse"), ("The warehouse", "warehouse"), ("El banco", "bank"), ("The store", "shop"), ("Técnicos", "worker"), ("Ícono", None), ("La", None),
    ("Técnica", "worker"), ("Trabajadoras", "worker"), ("La operaria", "worker"), ("Ganadora", "trophy"), ("Ingeniera", "worker"),
    ("Al banco", "bank"), ("Esta casa", "house"), ("Este ticket", "receipt"), ("Mi casa", "house"), ("Ruta", "route"),
    ("El almacén", "warehouse"), ("Tipo C", "usb_c"), ("Casco", "worker"), ("Estrellas", "star"), ("Casa / Hogar", "house"),
    ("Algo / Tienda", "shop"),
    ("Casa de apuestas", None), ("Banco de pruebas", None), ("", None),
])
def test_common_words_name_it_only_as_a_whole_label(label, name):
    assert label_icon(label) == name
    if name:
        assert find_icon(label) is None          # a sentence that says it draws nothing


@pytest.mark.parametrize("label", ["A.I.", "I.A.", "La IA", "AI"])
def test_initials_with_dots(label):
    assert label_icon(label) == "robot"


@pytest.mark.parametrize("text", ["Un apretón de manos", "A handshake", "Acuerdo", "Pide el reembolso", "Loans"])
def test_there_is_no_drawing_of_hands(text):
    assert find_icon(text) is None and label_icon(text) is None


def test_labels_and_words_do_not_overlap():
    assert not set(LABELS) & set(WORDS)


def test_a_diagram_reads_its_nodes_as_labels():
    st = Stage(1920, 1080, build_theme())
    assert make_scene({"template": "diagram", "nodes": "Tienda, Camión, Casa"}, st).icons == ["shop", "truck", "house"]


def _calls(name: str, t: float, theme: dict | None = None, size: float = 200) -> RecordingCanvas:
    st = Stage(1080, 1920, build_theme(PRINTED, theme))
    cv = RecordingCanvas(st.W, st.H)
    draw_icon(cv, st, name, 500, 500, size, "#00A95C", t=t)
    return cv


@pytest.mark.parametrize("name", NEW)
def test_it_moves_and_repeats_with_the_ambient_loop(name):
    loop = motion.LOOP_TICKS / motion.ON_TWOS_FPS
    assert _calls(name, 0.01).calls == _calls(name, 0.01 + loop).calls
    assert len({repr(_calls(name, 0.01 + loop * k / 8).calls) for k in range(8)}) > 1
    still = {"motion": {"ambient": False}}
    assert _calls(name, 0.3, still).calls == _calls(name, 1.3, still).calls
    assert not _calls(name, 0.3).texts()


@pytest.mark.parametrize("name", NEW)
def test_it_stays_near_its_box_all_along_the_loop(name, monkeypatch):
    """Everything drawn, contours included, within 58 of the center on each axis (the box is 50; the contour
    of a printed look takes 4.5 more at this size)."""
    monkeypatch.setattr(icons, "LOOSE", 0.0)
    st = Stage(1080, 1920, build_theme(PRINTED))
    for tick in range(motion.LOOP_TICKS):
        seen = icons._Cast(RecordingCanvas(st.W, st.H))
        ICONS[name](icons.Pen(seen, st, 2.0, "#00A95C", tick / motion.ON_TWOS_FPS + 0.01))
        reach = max(abs(v) + width / 2 for parts in seen.groups.values() for path, width, _ in parts for v in path.bounds())
        assert 40 < reach <= 58, tick


# ── depth ────────────────────────────────────────────────────────────────────
def _depth(name: str, value, t: float = 0.4, size: float = 200) -> list[tuple]:
    """The calls that depth adds under the drawing."""
    flat, deep = _calls(name, t, size=size), _calls(name, t, {"icon_depth": value}, size)
    assert deep.calls[-(len(flat.calls) - 3):] == flat.calls[3:]                             # the drawing itself, on top
    assert deep.count("save") + deep.count("push_alpha") == deep.count("restore")
    return deep.calls[3:len(deep.calls) - len(flat.calls) + 3]


def test_depth_is_off_by_default_and_any_part_turns_it_on():
    flat = _calls("truck", 0.4)
    for off in (None, 0, {}, {"amount": 0}, {"shadow": 0, "side": 0, "rim": 0}):
        assert _calls("truck", 0.4, {"icon_depth": off}).calls == flat.calls
    assert _depth("truck", 1) == _depth("truck", {"amount": 1}) == _depth("truck", {"shadow": 1})
    assert _depth("truck", {"shadow": 0.5}) == _depth("truck", {"amount": 1, "shadow": 0.5}) != _depth("truck", 1)


def test_the_light_comes_from_the_upper_left_and_large_drawings_get_less():
    def offsets(size: float = 200, **parts) -> list[tuple]:
        calls = _depth("chip", {"shadow": 0, "side": 0, "rim": 0, **parts}, size=size)
        return [c[1:] for c in calls if c[0] == "translate"]
    assert all(dx > 0 and dy > 0 for dx, dy in offsets(shadow=1) + offsets(side=1))
    assert offsets(rim=1) and all(dx < 0 and dy < 0 for dx, dy in offsets(rim=1))
    assert max(offsets(600, side=1)) < max(offsets(side=1))


def test_the_shadow_is_one_layer_with_dots_of_a_size_set_on_screen():
    cells = []
    for size in (90, 200, 600):
        calls = _depth("house", {"side": 0, "rim": 0}, size=size)
        assert [c[0] for c in calls].count("push_alpha") == 1
        dots = [c for c in calls if c[0] == "halftone"]
        assert len(dots) == 1                                                # one shape: overlaps are not darker
        assert ("scale", 100 / size, 100 / size, 0.0, 0.0) in [c if c[0] != "scale" else (c[0], *map(float, c[1:])) for c in calls]
        cells.append(dots[0][3])
    assert 4 <= cells[0] < cells[1] < cells[2] <= 11


def test_loose_details_have_no_side_of_their_own():
    st = Stage(1080, 1920, build_theme(PRINTED))
    seen = icons._Cast(RecordingCanvas(st.W, st.H))
    pen = icons._CastPen(seen, st, 2.0, "#00A95C")
    pen.part(circle(30, 30, 4), "#FFFFFF")
    pen.stroke(circle(0, 0, 40), "#FFFFFF")
    pen.led(0, 0)
    assert not seen.groups
    pen.outline(circle(0, 0, 40), circle(30, 30, 4))                          # part of something large: it stays
    assert [len(parts) for parts in seen.groups.values()] == [2]


def test_what_is_kept_follows_the_canvas_moves_and_fades():
    seen = icons._Cast(RecordingCanvas(100, 100))
    with saved(seen):
        seen.translate(10, 0)
        seen.rotate(90)
        seen.scale(2)
        seen.push_alpha(0.5)
        seen.fill(rect(0, 0, 10, 20), "#FFFFFF", 0.5)
        seen.restore()
    seen.push_alpha(0.0)
    seen.fill(rect(0, 0, 50, 50), "#FFFFFF")
    ((alpha, ((path, _, filled),)),) = seen.groups.items()
    assert alpha == 0.25 and filled and path.bounds() == pytest.approx((-30, 0, 10, 20))


@pytest.mark.parametrize("value, message", [
    ("lots", "give numbers"), ({"amount": 1, "shadow": "x"}, "give numbers"), ({"amount": -1}, "from 0 to 2"),
    ({"amount": 1, "glow": 1}, "unknown key 'glow'"), (float("nan"), "from 0 to 2"), ({"rim": float("inf")}, "from 0 to 2"),
    (3, "from 0 to 2"),
])
def test_a_wrong_depth_says_what_to_write(value, message):
    with pytest.raises(PlanError, match=message):
        _calls("truck", 0.4, {"icon_depth": value})
    st = Stage(1920, 1080, build_theme({"icon_depth": value}))
    with pytest.raises(PlanError, match=message):                            # told when the graphic is made, not drawn
        make_scene({"template": "diagram", "nodes": "Tienda, Camión"}, st)


def _pixels(name: str, theme: dict | None = None, t: float = 0.4, side: int = 700, size: float = 480):
    skia = pytest.importorskip("skia")
    from social_video_editor.adapters.skia.renderer import FontBook, ImageStore, SkiaCanvas

    st = Stage(side, side, build_theme(PRINTED, theme))
    cv = SkiaCanvas(skia, side, side, FontBook(skia, {}), ImageStore(skia))
    cv.begin()
    cv.fill(rect(0, 0, side, side), "#F4F4F0")
    draw_icon(cv, st, name, side / 2, side / 2, size, "#2F7BFF", t=t)
    return cv.rgb().astype(int)


def test_the_qr_picture_scans_to_nothing():
    cv2 = pytest.importorskip("cv2")
    for t in (0.0, 0.5, 1.0, 1.5):
        assert cv2.QRCodeDetector().detectAndDecode(_pixels("qr_code", t=t).astype("uint8"))[0] == ""


def test_the_shadow_falls_to_the_lower_right():
    dark = (_pixels("house").sum(2) - _pixels("house", {"icon_depth": 1}).sum(2)) > 60
    rows, cols = dark.nonzero()
    assert dark.sum() > 2000 and rows.mean() > 350 and cols.mean() > 350


@pytest.mark.parametrize("name", ["printer", "warning", "tower", "stamp"])
def test_depth_does_not_make_the_loop_jump(name):
    """From one step to the next, the last one back to the first included, the picture with depth changes about
    as much as the flat one: a part that fades takes its side and its shadow with it."""
    def changes(theme: dict | None) -> list[float]:
        frames = [_pixels(name, theme, k / motion.ON_TWOS_FPS + 1e-4, 240, 160) for k in range(motion.LOOP_TICKS + 1)]
        assert (frames[0] == frames[-1]).all()
        return [abs(b - a).mean() for a, b in zip(frames, frames[1:])]
    flat, deep = changes(None), changes({"icon_depth": 1})
    assert all(d <= 2.2 * f + 0.25 for f, d in zip(flat, deep))
