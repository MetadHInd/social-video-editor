"""When the voice says each item of a graphic: its bar, its point, its row.

`item_seconds(spec, words)` compares the data of a graphic with the words said while it is on screen and gives the
second each item is said, for its `times` (graphics/lands.py). An item is known by its figure ("dos horas" is 2 h and is
120 min), by its label ("al año", "Battery") or by the words of its value, in Spanish and in English, with their plurals
and other endings. It is only told when it is sure:

- what several items share decides none of them, and a small number alone ("two") needs its unit or its label next to it;
- an amount is taken whole (said_amounts.py), and one that measures or counts something else is not the figure: a figure
  at the wrong word is worse than none;
- of several places where an item may be said, the ones that keep the order of the data are taken;
- fewer than half of the items found, or one that is clearly said out of order, and nothing is told: the graphic keeps
  its own pace.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .atlas import pieces_of
from .graphics.measures import compare
from .graphics.spec import pairs, split_list
from .models import PlanError
from .numbers import NUMBER_MARK, fold, spelled
from .said_amounts import Amount, amounts, closed, folded, in_units, split_words, written

NEAR = 2.5                 # seconds between a figure and its label for one to back the other
SURE, WEAK, LABEL = 3.0, 1.6, 2.0          # a figure with its unit, a figure alone, a whole label
BACKED = 0.6               # what a label next to its figure adds
BEFORE = 1.0               # what being said before the graphic takes away: said again while it is seen, that one counts
CLEAR = 2.0                # from here on a place is one where the item is certainly said
SMALL = 10                 # a number up to here is said for many things
# words that say nothing by themselves in a label
EMPTY = set("a al el la los las lo de del en y e o u un una unos unas por para con que se su sus mi tu es son "
            "the an of in on at to and or per is are it its my your with for".split())
_ENDS = ("iendo", "ando", "ados", "adas", "idos", "idas", "ado", "ada", "ido", "ida", "ing", "ed", "er", "ly", "ar", "ir", "an", "en",
         "as", "os", "es", "a", "o", "e")
_MORE = ("r", "n", "ndo", "do", "da", "ing", "ed", "er", "ly")          # what a short word may add ("baja" → "bajar")
_LOOSE = "<>≤≥≈~∼+± "              # what a written figure may carry around it
_PESOS = ("peso", "pesos", "mxn", "cop", "ars", "clp")        # "$" is also how they are written


@dataclass
class Item:
    """What one item of a graphic shows, as it can be said."""

    label: str = ""
    figures: list[str] = field(default_factory=list)       # "120 min", "20 h": any of them brings the item
    words: str = ""                                        # its value, when it is words
    same: int | None = None                                # it is the same thing as this other item (a node visited twice)


@dataclass
class _Said:
    """One token of the voice."""

    token: str
    at: float
    word: int                     # position of its first word
    last: int


# ── what a graphic shows ─────────────────────────────────────────────────────
def _figure_or_words(label: str, value: str, unit: str = "", prefix: str = "") -> Item:
    value = str(value).strip().rstrip("*").strip()
    if not any(ch.isdigit() for ch in value):
        return Item(label, [], value)
    plain = all(ch.isdigit() or ch in ".,+-  " for ch in value)
    return Item(label, [f"{prefix}{value} {unit}".strip() if plain else value])


def _nodes(spec: dict) -> list[Item]:
    """The stops of the marker: the thing it leaves from and the end of each arrow."""
    names = [n.partition(":")[0].strip() for n in split_list(spec.get("nodes"))]
    written = split_list(spec.get("edges"))
    if written == ["-"] or len(names) < 2:
        return []
    ends = [e.partition(":")[0].partition(">") for e in written]
    way = [ends[0][0].strip(), *(b.strip() for _, _, b in ends)] if ends else names
    first: dict[str, int] = {}
    return [Item(n, same=first.setdefault(n, i)) for i, n in enumerate(way)]


def items_of(spec: dict) -> list[Item]:
    """The items of a graphic that can wait for the voice, in the order of its data; [] when it has none."""
    kind = str(spec.get("template") or "").lower()
    unit, prefix = str(spec.get("unit") or ""), str(spec.get("prefix") or "")
    if kind in ("bars", "line_chart"):
        return [_figure_or_words(label, v, unit, prefix) for label, v in pairs(spec.get("data"))]
    if kind == "number":
        return [_figure_or_words("", str(spec.get("value") or ""), unit, prefix)]
    if kind == "versus":
        out = []
        rows = spec.get("rows")
        for row in rows if isinstance(rows, (list, tuple)) else (str(rows or "").split(";") if ";" in str(rows) else str(rows or "").split(",")):
            label, sep, values = str(row).rpartition(":")
            sides = [_figure_or_words(label, v) for v in values.split("|")]
            if sep:
                out.append(Item(label, [f for s in sides for f in s.figures], " ".join(s.words for s in sides)))
        return out
    if kind == "diagram":
        return _nodes(spec)
    if kind == "map":                                        # (a trip has its own pace: its two ends are said in one breath)
        written, stops = spec.get("places"), pieces_of(spec.get("places"))
        if any(spec.get(k) for k in ("from", "to", "route", "highlight")) or len(stops) == 2 and isinstance(written, str) and not re.search("[;|@]", written):
            return []                                        # ("Cusco, Peru" may be one place)
        return [Item(re.split("[@,]", p)[0].strip()) for p in stops]
    if kind == "pile":
        return [_figure_or_words(a, b) if a else Item(b) for a, b in pairs(spec.get("items"))]
    if kind in ("list", "stamps", "radar", "sketch", "morph", "bullets", "callouts"):
        return [Item(text) for text in split_list(spec.get("items"))]
    return []


# ── words ────────────────────────────────────────────────────────────────────
def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("ces"):
        return word[:-3] + "z"
    if len(word) > 4 and word.endswith("es") and word[-3] not in "aeiou":
        return word[:-2]
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _root(word: str) -> str:
    """A word without its ending ("cargar", "carga", "cargando" → "carg"), never shorter than four letters."""
    return next((word[:-len(end)] for end in _ENDS if word.endswith(end) and len(word) - len(end) >= 4), word)


def _alike(a: str, b: str) -> float:
    """How surely two words are the same one: 1 as written or in plural, less with another ending, 0 not at all."""
    if a == b:
        return 1.0
    if a.startswith(NUMBER_MARK) or b.startswith(NUMBER_MARK):
        return 0.0
    x, y = _singular(a), _singular(b)
    if x == y:
        return 1.0
    short, long = sorted((x, y), key=len)
    if len(short) < 4:
        return 0.0
    return 0.7 if _root(x) == _root(y) or long.startswith(short) and long[len(short):] in _MORE else 0.0


def _content(text: str) -> list[str]:
    """The words of a label that say something, numbers as fold() writes them."""
    return list(dict.fromkeys(t for t, _, _ in fold(str(text).split()) if t not in EMPTY))


# ── places where an item may be said ─────────────────────────────────────────
@dataclass
class _Figure:
    """A written figure, ready to be looked for: its number (None when it has several parts) and its text without its sign."""

    number: float | None
    texts: list[str]
    plain: bool                   # no unit: it may count anything
    negative: bool
    dollars: bool


def _figure(text: str) -> _Figure:
    bare = str(text).strip().strip(_LOOSE)
    negative = bare[:1] in ("-", "−", "–")
    bare = bare.lstrip("-−– ") if negative else bare
    runs = [m for m in re.finditer(r"\d[\d.,]*", bare.partition("/")[0])]
    got = spelled([runs[0].group().rstrip(".,")], 0) if len(runs) == 1 and not re.search(r"\d[eE]\d", bare) else None
    return _Figure(got[0] if got else None, in_units(bare), all(ch.isdigit() or ch in ".,+  " for ch in bare), negative, "$" in bare)


def _close(both: tuple[float, float] | None) -> bool:
    return both is not None and math.isclose(both[0], both[1], rel_tol=2e-3, abs_tol=1e-9)


def _says(figure: _Figure, amount: Amount, language: str) -> bool:
    """Whether an amount said with its unit is the figure, whatever unit each one is in ("3 M" is "three million")."""
    for said in amount.texts or [written(abs(amount.value))]:
        said = said.lstrip("-")
        if any(_close(compare(text, said, language)) for text in figure.texts):
            return True
        if figure.dollars and figure.number == abs(amount.value) and said.split()[-1].lower() in _PESOS:
            return True
        if figure.number == abs(amount.value) and any(                    # ("1.200 km" could be read in two ways: this one is said)
                _close(compare(re.sub(r"\d[\d.,]*", written(figure.number), text, count=1), said, language)) for text in figure.texts):
            return True
    return False


def _by_figure(item: Item, heard: list[Amount], said: list[_Said], language: str) -> list[tuple[float, float, str, int]]:
    """(second, how sure, what it needs, its token) of each place where a figure of the item is said. It needs "": nothing,
    "near": its label near it, "before": its label before it in the same clause (the number counts something else)."""
    out = []
    for figure in map(_figure, item.figures):
        for a in heard:
            if figure.negative != (a.value < 0) and not (figure.negative and a.down):
                continue
            at = said[a.token].at
            if not figure.plain and _says(figure, a, language):
                out.append((at, SURE, "", a.token))
            elif figure.number is not None and not a.lone and math.isclose(figure.number, abs(a.value), rel_tol=1e-9):
                small = figure.number <= SMALL
                if figure.plain:
                    counts = bool(item.label) and (a.other or bool(a.texts))
                    out.append((at, WEAK if small else SURE, "near" if small or counts else "", a.token))
                elif not a.texts:                                        # (20 % is not said by "20 minutes")
                    out.append((at, WEAK, "before" if a.other else "near" if small else "", a.token))
    return out


def _nearness(at: float, labels: list[tuple[float, float]], said: list[_Said], raw: list[str]) -> tuple[float, float]:
    """(how far the nearest label is, in seconds: more when a comma is between them; what it adds to a figure said at `at`)."""
    best = (math.inf, 0.0)
    for t, sure in labels:
        if abs(t - at) <= NEAR:
            low, high = sorted((t, at))
            ends = sum(closed(raw[s.last]) for s in said if low <= s.at < high)
            far = abs(t - at) + ends
            best = min(best, (far, sure * max(1 - 0.5 * far / NEAR, 0.1)))
    return best


def _by_label(wanted: list[str], said: list[_Said], shared: set[str], others: set[str]) -> list[tuple[float, float]]:
    """(second, how sure) of each place where the words of a label are said, near each other. others: the
    words of the other items: one of them never says this item by its ending ("marca", "marco")."""
    own = [w for w in wanted if _singular(w) not in shared]
    if not own:
        return []
    hits = []                                                              # (position, word of the label, how alike)
    for k, s in enumerate(said):
        for w in own:
            sure = _alike(w, s.token)
            if sure == 1.0 or sure and not any(_alike(o, s.token) for o in others | shared):
                hits.append((k, w, sure))
    out = []
    for k, w, sure in hits:
        found = {w: sure}
        for j, other, how in hits:
            if k < j <= k + len(wanted) + 3:
                found[other] = max(found.get(other, 0.0), how)
        share = sum(found.values()) / len(own)
        if share >= 0.5:
            out.append((said[k].at, LABEL * share))
    return out


def _places(items: list[Item], words: list[list], language: str) -> list[list[tuple[float, float]]]:
    """For each item, the places where it may be said: (second, how sure)."""
    wanted = [_content(i.label) if i.label else [] for i in items]
    values = [_content(i.words) if i.words else [] for i in items]
    years = frozenset(int(w[1:]) for ws in wanted for w in ws if re.fullmatch(rf"{NUMBER_MARK}(1[1-9]|20)\d\d", w))
    words = split_words(words, years)
    raw = [str(w[0]) for w in words]
    tokens_ = folded(raw)
    said = [_Said(t, float(words[a][1]), a, b) for t, a, b in tokens_]
    heard = amounts(tokens_, raw)

    def repeated(lists: list[list[str]]) -> set[str]:
        seen: dict[str, set[int]] = {}
        for i, ws in enumerate(lists):
            for w in ws:
                seen.setdefault(_singular(w), set()).add(i if items[i].same is None else items[i].same)
        return {w for w, who in seen.items() if len(who) > 1}

    def rest(lists: list[list[str]], i: int) -> set[str]:
        same = items[i].same
        return {w for j, ws in enumerate(lists) if j != i and (same is None or items[j].same != same) for w in ws} - set(lists[i])

    shared, common = repeated(wanted), repeated(values)
    labels = [_by_label(ws, said, shared, rest(wanted, i)) for i, ws in enumerate(wanted)]
    figures = [_by_figure(i, heard, said, language) for i in items]
    out = []
    for i in range(len(items)):
        places: dict[float, float] = {}
        others: dict[float, float] = {}
        for j, found in enumerate(figures):
            for at, sure, _, _ in found if j != i else ():
                others[at] = max(others.get(at, 0.0), sure)
        for at, sure, needs, _ in figures[i]:
            far, near = _nearness(at, labels[i], said, raw)
            if others.get(at, 0.0) >= sure or needs and not near:
                continue
            if needs and min((_nearness(at, ls, said, raw)[0] for j, ls in enumerate(labels) if j != i), default=math.inf) < far - 1e-6:
                continue                                                   # it goes with another one's label
            if needs == "before" and not any(at - NEAR <= t < at and not any(closed(raw[s.last]) for s in said if t <= s.at < at)
                                             for t, _ in labels[i]):
                continue
            places[at] = max(places.get(at, 0.0), sure + BACKED * near)
        for at, sure in [*labels[i], *_by_label(values[i], said, common, rest(values, i))]:
            places[at] = max(places.get(at, 0.0), sure)
        out.append(sorted((at, sure - (BEFORE if at < 0 else 0.0)) for at, sure in places.items()))
    return out


# ── the ones that keep the order ─────────────────────────────────────────────
def _in_order(places: list[list[tuple[float, float]]]) -> list[float | None]:
    """The surest places that never go back, the earliest among equals; None for an item without one."""
    best: list[tuple[float, float, list[float | None]]] = [(0.0, -math.inf, [])]       # (how sure, the last second, the places)
    for options in places:
        after: dict[float, tuple[float, float, list[float | None]]] = {}
        for total, last, way in best:
            for at, sure in [(None, 0.0), *options]:
                if at is not None and at <= last:
                    continue
                end = last if at is None else at
                new = (total + sure, end, [*way, at])
                if end not in after or new[0] > after[end][0] + 1e-9:
                    after[end] = new
        best = list(after.values())
    return max(best, key=lambda b: (round(b[0], 6), -b[1]))[2]


def item_seconds(spec: dict, words: list[list], language: str = "") -> list[float | None] | None:
    """The second each item of the graphic is said: `words` are [[word, start, end], …] in seconds from the start of the
    graphic (negative: said just before it). 0 for one that was said before; None for one it is not sure of. None for all
    of them when the voice does not follow the graphic."""
    items = items_of(spec)
    if not items or not words:
        return None
    try:
        places = _places(items, words, language)
    except (PlanError, OverflowError):                                                      # a figure that cannot be read: said when it is drawn
        return None
    if str(spec.get("template") or "").lower() == "map":                   # "como en Roma" is not the city of Como
        names = [{str(w[0]).strip(_LOOSE) for w in words if abs(w[1] - at) < 1e-6} for at in (o[0] for p in places for o in p)]
        told = iter(names)
        places = [[o for o in p if any(n[:1] != n[:1].lower() or not n[:1].isalpha() for n in next(told))] for p in places]
    way = _in_order(places)
    found = sum(at is not None for at in way)
    if not found or 2 * found < len(items):
        return None
    if any(at is None and any(sure >= CLEAR for _, sure in options) for at, options in zip(way, places, strict=True)):
        return None                                                        # it is said, and not in this order
    return [None if at is None else round(max(at, 0.0), 3) for at in way]


__all__ = ["Item", "item_seconds", "items_of"]
