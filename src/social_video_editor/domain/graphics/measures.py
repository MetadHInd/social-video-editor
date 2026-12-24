"""What a written figure measures: "35 min" and "2 hours" can be compared once converted, "$120" and "45 kg" cannot.

    compare("35 min", "2 hours")   (2100.0, 7200.0), or None when their units do not match or it is not clear
    same_scale(["1 h", "45 min"])  the same for any number of figures
    chart_values(["2 h", "35 min"], "bars", …)   ([120.0, 35.0], 0, "min"), or a PlanError that says what to write
    winner("Price", "$9", "$5")    1: the second one
    better("Price")                -1: less is better · 1: more is better · None: it depends, so nobody wins
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import NamedTuple

from ..models import PlanError
from .spec import Exact

_FIGURE = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)|\d+(?:[.,]\d+)*)(?:[eE][+-]?\d+(?![\w.,]))?")
_GROUPED = {sep: re.compile(rf"[1-9]\d{{0,2}}(?:\{sep}\d{{3}})+") for sep in ".,"}
_SAME = str.maketrans({"µ": "u", "μ": "u", "º": "°", "˚": "°", "²": "2", "³": "3", "−": "-", "–": "-", "—": "-", "\u00a0": " ", "\u202f": " "})
_DASHES = str.maketrans("−–—\u00a0\u202f", "---  ")
_CURRENCIES = {name: names.split()[0] for names in (
    "$ dollar dollars dolar dolares", "usd us$", "€ eur euro euros", "£ gbp pound pounds libra libras", "¥ yen yenes jpy", "₹ inr rupee rupees rupia rupias",
    "peso pesos", "mxn mx$", "cop cop$", "ars ar$", "clp", "pen", "brl r$", "chf", "cny yuan") for name in names.split()}


class Unit(NamedTuple):
    """What is measured and how much one of it is: `kind` "" = a plain number, "?…" = a word the engine does not know."""

    kind: str
    size: float = 1.0
    shift: float = 0.0       # only temperatures: where their zero is
    many: float = 1.0        # the thousands or millions that are in `size`
    text: str = ""

    @property
    def known(self) -> bool:
        return bool(self.kind) and "?" not in self.kind


def _table(*rows) -> dict[str, tuple[str, float]]:
    return {name: (kind, size) for kind, size, names in rows for name in names.split()}


_UNITS = _table(
    ("time", 1e-9, "ns nanosecond nanosegundo"), ("time", 1e-6, "us microsecond microsegundo"),
    ("time", 0.001, "ms msec millisecond milisegundo"), ("time", 1, "s sec seg second segundo"), ("time", 60, "min minute minuto"),
    ("time", 3600, "h hr hour hora"), ("time", 86400, "d day dia"), ("time", 604800, "week semana"),
    ("time", 2629800, "month mes"), ("time", 31557600, "yr year ano"),
    ("length", 1e-9, "nm"), ("length", 1e-6, "um micra micron"), ("length", 0.001, "mm"), ("length", 0.01, "cm"),
    ("length", 1, "m meter metre metro"), ("length", 1000, "km kilometer kilometre kilometro"),
    ("length", 0.0254, "in inch pulgada"), ("length", 0.3048, "ft foot feet pie"), ("length", 0.9144, "yd yard yarda"), ("length", 1609.344, "mi mile milla"),
    ("area", 1e-4, "cm2"), ("area", 1, "m2 sqm"), ("area", 1e4, "ha hectare hectarea"), ("area", 1e6, "km2"), ("area", 0.09290304, "ft2 sqft"),
    ("mass", 1e-6, "mg"), ("mass", 0.001, "g gr gram gramo"), ("mass", 1, "kg kilo kilogram kilogramo"), ("mass", 1000, "t ton tonne tonelada"),
    ("mass", 0.45359237, "lb"), ("mass", 0.028349523125, "oz ounce onza"),
    ("volume", 0.001, "ml cm3 cc"), ("volume", 0.01, "cl"), ("volume", 1, "l lt liter litre litro dm3"), ("volume", 1000, "m3"), ("volume", 3.785411784, "gal gallon galon"),
    ("data", 1, "byte"), ("data", 1e3, "kb"), ("data", 1e6, "mb"), ("data", 1e9, "gb"), ("data", 1e12, "tb"), ("data", 1e15, "pb"),
    ("data", 1024, "kib"), ("data", 1024 ** 2, "mib"), ("data", 1024 ** 3, "gib"), ("data", 1024 ** 4, "tib"),
    ("data/time", 0.125, "bps"), ("data/time", 125, "kbps"), ("data/time", 125e3, "mbps"), ("data/time", 125e6, "gbps"),
    ("length/time", 1609.344 / 3600, "mph"), ("length/time", 1 / 3.6, "kmh kph kmph"), ("length/time", 1852 / 3600, "kn knot nudo"),
    ("power", 1, "w watt vatio"), ("power", 1000, "kw kilowatt kilovatio"), ("power", 1e6, "mw megawatt megavatio"), ("power", 1e9, "gw gigawatt gigavatio"),
    ("energy", 1, "wh"), ("energy", 1000, "kwh"), ("energy", 1e6, "mwh"), ("energy", 1e9, "gwh"), ("energy", 1e12, "twh"),
    ("energy", 1 / 3600, "j joule julio"), ("energy", 1 / 3.6, "kj"), ("energy", 4184 / 3600, "kcal"), ("energy", 4.184 / 3600, "cal"),
    ("charge", 0.001, "mah"), ("charge", 1, "ah"), ("voltage", 0.001, "mv"), ("voltage", 1, "v volt voltio"), ("voltage", 1000, "kv"),
    ("current", 0.001, "ma"), ("current", 1, "amp amperio ampere"),
    ("frequency", 1, "hz"), ("frequency", 1e3, "khz"), ("frequency", 1e6, "mhz"), ("frequency", 1e9, "ghz"),
    ("pressure", 1, "pa"), ("pressure", 1000, "kpa"), ("pressure", 1e5, "bar"), ("pressure", 6894.757, "psi"),
    ("noise", 1, "db dba"), ("%", 1, "% pct percent porciento"))
_CASED = {"Kb": ("data", 125.0), "Mb": ("data", 125e3), "Gb": ("data", 125e6), "mW": ("power", 0.001), "A": ("current", 1.0)}      # where a capital matters
_HEAT = {"°c": (1.0, 0.0), "celsius": (1.0, 0.0), "°f": (5 / 9, -160 / 9), "fahrenheit": (5 / 9, -160 / 9), "kelvin": (1.0, -273.15)}
_HEAT |= {f"{word} {name}": _HEAT[name] for word in ("grado", "grados", "degree", "degrees") for name in ("celsius", "fahrenheit")}
_WORDS = {"mil": 1e3, "thousand": 1e3, "million": 1e6, "millions": 1e6, "millon": 1e6, "millones": 1e6, "mil millones": 1e9, "billion": 1e9,
          "billions": 1e9, "bn": 1e9, "mn": 1e6, "billon": 1e12, "billones": 1e12, "trillion": 1e12, "trillions": 1e12, "tn": 1e12}
_MANY = re.compile(rf"({'|'.join(sorted(_WORDS, key=len, reverse=True))}|k|mm|m|b|t)(?:\s+(?:of\s+|de\s+)?|(?=[$€£¥₹])|$)(.*)", re.I)
_PER = re.compile(r"(.*?)\s*(?:/|\b(?:per|por|cada|every|a la|al|a|an)\b)\s*(.+)")
_ABOUT = r"approx(?:imately)?|aprox(?:imadamente)?|about|around|roughly|nearly|almost|circa|ca|unos|unas|casi|or so|m[aá]s o menos|on average|average|avg|de media|en promedio|en total|total"
_ABOUT_BEFORE = re.compile(rf"^(?:[≈~∼]|(?:{_ABOUT})\b\.?)\s*", re.I)
_ABOUT_AFTER = re.compile(rf"\s*[(,]?\s*\b(?:{_ABOUT})\b\.?\s*\)?$", re.I)
_LOOSE = {"up to", "hasta", "over", "mas de", "more than", "less than", "menos de", "under", "at least", "al menos", "desde", "from", "<", ">", "≤", "≥", "+"}


def _plain(text: str) -> str:
    flat = unicodedata.normalize("NFD", str(text).translate(_SAME))
    return "".join(ch for ch in flat if not unicodedata.combining(ch)).strip()


def _single(name: str) -> tuple[str, ...]:
    return (name, name[:-1] if name.endswith("s") else name, name[:-2] if name.endswith("es") else name)


def _unit(text: str, money: bool = False, data: bool = False) -> Unit | None:
    """What is written after a figure, as a Unit; None when it is no quantity (5G). `money`, `data`: what the figures
    around it are, which says whether a "B" is billions or bytes."""
    said = " ".join(str(text).split()).strip(" .")
    raw = re.sub(r"\s+", " ", _plain(text)).strip(" .")
    low = raw.lower()
    if not raw:
        return Unit("")
    if low in ("per cent", "por ciento", "por cien"):
        low = raw = "%"
    if raw == "G":
        return None
    if low in _CURRENCIES:
        return Unit(_CURRENCIES[low], text=said)
    if low in _HEAT:
        return Unit("heat", *_HEAT[low], text=said)
    if raw in _CASED:
        return Unit(*_CASED[raw], text=said)
    if raw == "B" and data:
        return Unit("data", 1.0, text=said)
    m = _MANY.fullmatch(raw)
    if m:
        mark, rest = m.group(1), m.group(2).strip()
        size = _WORDS.get(mark.lower()) or (1e3 if mark in "kK" else 1e6 if mark in ("M", "MM") or (money and mark in ("m", "mm")) else
                                             1e9 if mark == "B" or (money and mark == "b") else 1e12 if money and mark in "tT" else None)
        if size:
            inner = _unit(rest, money, data)
            return None if inner is None else Unit(inner.kind, size * inner.size, inner.shift, size * inner.many, said)
    for name in _single(low):
        if name in _UNITS:
            return Unit(*_UNITS[name], text=said)
    m = _PER.fullmatch(raw)
    if m:
        over, under = _unit(m.group(1), money, data), _unit(m.group(2), money, data)
        if over is None or under is None or over.shift or under.shift:
            return None
        return Unit(f"{over.kind}/{under.kind}", over.size / under.size, 0.0, over.many, said)
    return Unit("?" + min(_single(low), key=len), text=said)


@dataclass(frozen=True)
class Figure:
    """One written quantity: its parts ("1 h 30 min" has two), what it measures and what goes with it."""

    parts: tuple[tuple[str, Unit], ...]
    kind: str
    sign: float = 1.0
    loose: str = ""                  # "up to", "±", …: it is not exactly that figure
    exact: float | None = None       # it was given as a number, not as a text

    @property
    def unit(self) -> Unit:
        return self.parts[0][1]

    @property
    def bare(self) -> bool:
        return not self.kind and self.unit.many == 1.0


def _is_data(values) -> bool:
    return any(re.search(r"\d\s*[KMGTP]i?[Bb]\b", str(v)) for v in values)


def _read(value, data: bool = False) -> Figure | None:
    """The quantity a text writes, or None when it is not one ("10-20 min" is two)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Exact)):
        return Figure(((str(value), Unit("")),), "", exact=float(value))
    text = re.sub(r"(?<=\d)(h|min|m|s)(?=\d)", r"\1 ", str(value).strip().translate(_DASHES), flags=re.I)
    found = list(_FIGURE.finditer(text))
    if not found:
        return None
    before, sign = _plain(text[:found[0].start()]).lower(), 1.0
    if before.endswith(("-", "+")) or before.startswith("-"):
        sign = -1.0 if "-" in before else 1.0
        before = before.strip("+- ")
    before = _ABOUT_BEFORE.sub("", before).strip(" .")
    words = before.split()
    money = next((_CURRENCIES[w] for w in (before, *words[-1:], *words[:1]) if w in _CURRENCIES), "")
    if money:
        before = " ".join(w for w in words if w not in _CURRENCIES)
    tails = [text[m.end():n.start() if n else len(text)] for m, n in zip(found, [*found[1:], None])]
    if len(found) == 2 and tails[0].strip() == "/":                    # a mark out of a total: 4.5/5
        after = _unit(tails[1])
        return None if after is None else Figure(((found[0].group(), Unit("")),), f"/{found[1].group()} {after.kind}".strip(), sign, before)
    paid = bool(money) or any(ch in tail for tail in tails for ch in "$€£¥₹")
    parts: list[tuple[str, Unit]] = []
    for m, tail in zip(found, tails):
        tail = _ABOUT_AFTER.sub("", tail).strip()
        if tail == "+":
            tail, before = "", before or "+"
        unit = _unit(tail, paid, data)
        if parts and unit is not None and parts[-1][1].kind == "time":     # "1h 20m", "1h20": what follows hours are minutes
            last = parts[-1][1].size
            if (unit.text.lower() == "m" or not unit.kind and unit.many == 1) and last in (3600, 60):
                unit = Unit("time", last / 60, text="min" if last == 3600 else "s")
        if unit is None:
            return None
        parts.append((m.group(), unit))
    if len(parts) > 1 and (any(u.kind != "time" for _, u in parts) or any(a[1].size <= b[1].size for a, b in zip(parts, parts[1:]))):
        return None
    kind = parts[0][1].kind
    if money and kind != money:
        kind = kind if kind in _CURRENCIES.values() else money + kind             # "$20 MXN" are pesos; "$5/kg"
    return Figure(tuple(parts), kind, sign, before)


def _separators(digits: str) -> tuple[str, str]:
    """(what surely marks its thousands, what surely marks its decimals) in a number."""
    dot, comma = digits.rfind("."), digits.rfind(",")
    if dot >= 0 and comma >= 0:
        return (",", ".") if dot > comma else (".", ",")
    sep = "." if dot >= 0 else "," if comma >= 0 else ""
    if not sep:
        return "", ""
    if _GROUPED[sep].fullmatch(digits):
        return (sep, "") if digits.count(sep) > 1 else ("", "")
    return ("", sep) if digits.count(sep) == 1 else ("", "")


def _size(digits: str, others: list[str], money: bool, language: str = "", alike: bool = True) -> tuple[float, int] | None:
    """(the number a text writes, its decimals). "1.200" may be 1200 or 1.2: the figures next to it say which, or None.
    `alike`: figures that are all written that way are all taken as thousands."""
    body, _, power = digits.lower().partition("e")
    body = re.sub(r"[ \u00a0\u202f]", "", body)
    ten = 10.0 ** int(power) if power else 1.0

    def read(thousands: str, decimals: str) -> tuple[float, int]:
        plain = body.replace(thousands, "") if thousands else body
        plain = plain.replace(decimals, ".") if decimals else plain
        return float(plain) * ten, 0 if power else len(plain.partition(".")[2])

    groups, point = _separators(body)
    if groups or point or not ("." in body or "," in body):
        return read(groups, point)
    sep = "." if "." in body else ","
    if not _GROUPED[sep].fullmatch(body):
        return None
    rest = [_separators(re.sub(r"[ \u00a0\u202f]|e.*", "", o.lower())) for o in others]
    decimal = any(d == sep for _, d in rest)
    thousands = any(g == sep or (d and d != sep) for g, d in rest)
    if decimal and thousands:
        return None
    if decimal:
        return read("", sep)
    if thousands or money or (sep == "," and language == "en") or (alike and others and all(_GROUPED[sep].fullmatch(o) for o in others)):
        return read(sep, "")
    return None


def _amounts(figures: list[Figure], language: str, alike: bool = True) -> list[list[tuple[float, int]] | None]:
    """The numbers of each figure (one per part), None where a separator could be read in two ways."""
    digits = [d for f in figures if f.exact is None for d, _ in f.parts]
    out: list = []
    for f in figures:
        if f.exact is not None:
            text = str(f.parts[0][0]).lower()
            out.append([(f.exact, 0 if "e" in text or f.exact == int(f.exact) else len(text.partition(".")[2]))])
            continue
        sizes = []
        for d, _ in f.parts:
            others = list(digits)
            others.remove(d)
            sizes.append(_size(d, others, any(c in f.kind.split("/") for c in _CURRENCIES.values()) and "/" not in f.kind, language, alike))
        out.append(None if any(s is None for s in sizes) else sizes)
    return out


def _total(figure: Figure, amounts: list[tuple[float, int]]) -> float:
    """A figure in the base unit of what it measures."""
    return figure.sign * sum(v * u.size for (v, _), (_, u) in zip(amounts, figure.parts)) + figure.unit.shift


def same_scale(values, language: str = "") -> list[float] | None:
    """The figures on one scale (the base unit), or None when they do not measure the same or are not clear."""
    values = list(values)
    data = _is_data(values)
    figures = [_read(v, data) for v in values]
    if not figures or any(f is None for f in figures):
        return None
    if len({(f.kind, f.loose) for f in figures}) > 1 or figures[0].loose == "±":
        return None
    amounts = _amounts(figures, language)
    if any(a is None for a in amounts):
        return None
    if figures[0].unit.shift and len({f.unit[1:3] for f in figures}) == 1:      # °F and °F: as they are written
        return [f.sign * a[0][0] for f, a in zip(figures, amounts)]
    return [_total(f, a) for f, a in zip(figures, amounts)]


def compare(a, b, language: str = "") -> tuple[float, float] | None:
    """Two figures on one scale, or None when comparing them would not be true."""
    both = same_scale([a, b], language)
    return None if both is None else (both[0], both[1])


def known_unit(text: str) -> bool:
    """Whether a figure is written with a unit the engine knows ("20 min", "40 %"), not with any word ("20 cars")."""
    figure = _read(text)
    return figure is not None and figure.unit.known


# ── the figures of a chart ───────────────────────────────────────────────────
def _decimals(values: list[float]) -> int | None:
    """The fewest decimals that write the values: exact with up to two, else within half a percent of each."""
    for d in range(3):
        if all(abs(round(v, d) - v) <= 1e-9 * max(abs(v), 1e-3) for v in values):
            return d
    return next((d for d in range(7) if all(abs(round(v, d) - v) <= 0.005 * abs(v) for v in values)), None)


def _things(figures: list[Figure]) -> bool:
    """12 cars and 30 vans are both things that are counted; "zu" and "mzu" may be units of anything."""
    return all(f.bare or f.kind.startswith("?") and re.fullmatch(r"[a-z]{4,}(?: [a-z]+)*", _plain(f.unit.text)) for f in figures)


def chart_values(written: list[str], template: str, data, asked: str = "", language: str = "") -> tuple[list[float], int, str]:
    """(values, decimals, unit) of the figures of one chart, all in one unit: the one `asked` for, else the first one that is
    written, else the one that writes them all without rounding ("2 h, 35 min" → 120 and 35 min). What cannot be read for
    sure, or does not measure the same, is a PlanError: a chart never draws a figure it did not understand."""
    where = f"Graphic '{template}': "
    texts = ", ".join(str(w) for w in written)
    bytes_ = _is_data([*written, f"1 {asked}"])
    figures = []
    for w in written:
        if not re.search(r"\d", str(w)):
            raise PlanError(f"{where}every value needs a number (data={data!r})")
        f = _read(w, bytes_)
        if f is None or f.loose == "±":
            raise PlanError(f"{where}cannot read '{w}' as one figure. Write a number and its unit, like 15, 15 min or 1 h 30 min "
                            "(a range or two figures are not one)")
        figures.append(f)
    amounts = _amounts(figures, language, alike=False)
    for w, a in zip(written, amounts):
        if a is None:
            part = _FIGURE.search(str(w)).group()
            raise PlanError(f"{where}'{w}' could be {re.sub(r'[.,]', '', part)} or {part.replace(',', '.').rstrip('0').rstrip('.')}: "
                            "write thousands without a separator and decimals with a point")
    kinds = sorted({f.kind for f in figures if f.kind})
    if len(kinds) > 1 and not (things := _things(figures)):
        odd = [f.unit.text for f in figures if "?" in f.kind]
        if odd and any("?" not in k for k in kinds) or odd and not things:
            raise PlanError(f"{where}does not know the unit '{odd[0]}' and cannot take {texts} to one scale. Write all its figures in the same unit")
        raise PlanError(f"{where}its figures do not measure the same ({texts}): one chart takes one unit. Use one graphic for each, or `versus`")
    kind = kinds[0] if len(kinds) == 1 else ""
    values = [f.sign * a[0][0] for f, a in zip(figures, amounts)]
    totals = [_total(f, a) for f, a in zip(figures, amounts)]
    decimals = max(d for a in amounts for _, d in a)
    scales = {f.unit[1:3] for f in figures if not f.bare}
    single = all(len(f.parts) == 1 for f in figures)
    if kind and any(f.bare and v for f, v in zip(figures, values)):
        want = _unit(asked, kind in _CURRENCIES.values(), bytes_) if str(asked or "").strip() else None
        if len(scales) > 1 or any(f.unit.many != 1 for f in figures) or (want and want.kind == kind and want[1:3] not in scales):
            w = next(w for w, f, v in zip(written, figures, values) if f.bare and v)
            raise PlanError(f"{where}'{w}' has no unit and the other figures do ({texts}): write its unit too")
        totals = [_total(Figure(f.parts, "", f.sign), a) if not f.bare else v * figures[_first(figures)].unit.size + figures[_first(figures)].unit.shift
                  for f, a, v in zip(figures, amounts, values)]
    alike = single and (len(scales) <= 1 if kind else len({f.unit[1:3] for f in figures}) == 1)

    target = None
    if str(asked or "").strip():
        want = _unit(asked, kind in _CURRENCIES.values(), bytes_) or Unit("?")
        if not kind and all(f.bare for f in figures):
            return values, min(decimals, 6), ""
        if want.kind == kind and kind:
            target = want
        elif not kind or "?" in kind:                                    # thousands or millions of something
            target = Unit(kind, want.many, text=want.text)
        elif want.kind == "" and kind in _CURRENCIES.values():
            target = Unit(kind, want.many, text=want.text)
        elif want.known and not want.kind.startswith((kind + "/", "/")):
            raise PlanError(f"{where}'unit' is '{asked}', but its figures are {texts}")
        elif not alike:
            raise PlanError(f"{where}does not know how to take {texts} to '{asked}'. Write its figures in the unit you ask for")
        if target is None:
            return values, min(decimals, 6), ""
    if target is None and alike:
        same = all(not f.bare for f in figures) and len(kinds) == 1 or not kinds and figures[0].unit.many != 1
        return values, min(decimals, 6), next((f.unit.text for f in figures if f.unit.text), "") if same else ""
    if target is not None and alike and target[1:3] == figures[_first(figures)].unit[1:3]:
        return values, min(decimals, 6), ""

    def taken(unit: Unit) -> list[float]:
        return [float(f"{(v - unit.shift) / unit.size:.12g}") for v in totals]

    if target is None:
        units = list(dict.fromkeys(u for f in figures for _, u in f.parts if u.kind == kind or u.many != 1 or not f.bare or not kind))
        target = units[0]
        if (_decimals(taken(target)) or 0) > 1 or _decimals(taken(target)) is None or any(abs(round(v, 1) - v) > 1e-9 for v in taken(target)):
            target = min(units, key=lambda u: u.size)                    # the smallest one writes them all without rounding
    out = taken(target)
    need = _decimals(out)
    if need is None:
        raise PlanError(f"{where}{texts} cannot be written in one unit{f' ({asked})' if asked else ''}: the smallest would be shown as 0. "
                        "Use closer figures or another `unit`")
    return out, need, "" if asked else target.text


def _first(figures: list[Figure]) -> int:
    return next(i for i, f in enumerate(figures) if not f.bare)


def money_before(written: list[str], asked: str = "") -> str:
    """The currency sign when it is before every figure ("$1.2M, $900K" → "$") and the unit asked for does not have it."""
    signs = {m.group(1) if (m := re.match(r"\s*[-+−]?\s*((?:US)?\$|[€£¥₹])", str(w))) else "" for w in written}
    sign = signs.pop() if len(signs) == 1 else ""
    return "" if sign and any(ch in str(asked) for ch in "$€£¥₹") else sign


# ── who wins ─────────────────────────────────────────────────────────────────
_LESS = set("price cost fee weight wait waiting delay latency lag heat overheating noise consumption emission error failure debt "
            "precio costo coste tarifa comision peso espera demora retraso latencia calor calentamiento ruido consumo emision "
            "error fallo falla averia deuda".split())
_MORE = set("battery speed memory storage ram resolution performance score rating warranty efficiency accuracy saving quality "
            "bateria autonomia velocidad memoria almacenamiento resolucion rendimiento puntuacion garantia eficiencia precision ahorro calidad".split())
_PHRASES = {tuple(p.split()): way for way, group in (
    (-1, "waiting time|wait time|load time|loading time|charging time|charge time|boot time|startup time|delivery time|response time|"
         "tiempo espera|tiempo carga|tiempo arranque|tiempo entrega|tiempo respuesta"),
    (1, "battery life|vida bateria|duracion bateria")) for p in group.split("|")}
_STOP = set("the a an of in for to and de del la el los las en y e".split())           # words that say nothing by themselves…
_NEUTRAL = set("total average mean final overall monthly yearly annual medio media mensual anual promedio "       # …or that do not turn a term around
               "download upload internet wifi internal shipping sound image picture build video audio "
               "descarga subida interno interna envio sonido imagen".split())
_LASTS = {"battery", "bateria", "autonomia", "warranty", "garantia"}
_PLAIN_ONLY = {"accuracy", "precision"}                                            # ±2 mm is better than ±5 mm; 98 % than 90 %


def _words(label: str) -> list[str]:
    """The words of a label that say something, one form for singular and plural. A unit in parentheses is not one."""
    def aside(m) -> str:
        unit = _unit(m.group(1))
        return " " if unit is None or unit.known else f" {m.group(1)} "

    text = re.sub(r"\(([^)]*)\)", aside, _plain(label).lower())
    known = _LESS | _MORE | _STOP | _NEUTRAL
    return [next((w for w in _single(word) if w in known), word) for word in re.findall(r"[a-z]+|\d+", text) if word not in _STOP]


def better(label: str) -> int | None:
    """Whether more (1) or less (-1) is clearly better for what a row is about, in English or Spanish; None: it depends.
    Every word of the label has to be a known one: "RAM" yes, "RAM used" no."""
    words, ways = _words(label), set()
    for phrase, way in _PHRASES.items():
        for i in range(len(words) - len(phrase) + 1):
            if tuple(words[i:i + len(phrase)]) == phrase:
                words = words[:i] + words[i + len(phrase):]
                ways.add(way)
                break
    for word in words:
        if word in _LESS or word in _MORE:
            ways.add(-1 if word in _LESS else 1)
        elif word not in _NEUTRAL:
            return None
    return ways.pop() if len(ways) == 1 else None


def winner(label: str, a, b, language: str = "") -> int | None:
    """0 when the first figure is the better one, 1 the second, None when it is a tie or nobody can say for sure."""
    both, way = compare(a, b, language), better(label)
    if both is None or way is None or both[0] == both[1]:
        return None
    kind, words = _read(a).kind, set(_words(label))
    if way > 0 and kind == "time" and not _LASTS & words:
        return None                                                  # "Speed: 3 s": more seconds are not more speed
    if words & _PLAIN_ONLY and kind not in ("", "%") and not kind.startswith("/"):
        return None
    return 0 if (both[0] - both[1]) * way > 0 else 1


__all__ = ["better", "chart_values", "compare", "money_before", "same_scale", "winner"]
