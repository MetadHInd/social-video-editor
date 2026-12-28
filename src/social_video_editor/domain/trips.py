"""A trip or a place that a sentence names → a `map` for the director (domain/director.py). A false fact on the screen is worse
than no map: on any doubt there is none."""
from __future__ import annotations

import re
from collections.abc import Callable

from .atlas import COUNTRY, Atlas, Place
from .geo import MILE_KM, distance_unit, haversine, plain
from .models import PlanError
from .numbers import spelled
from .suggest_solid import asserted

INSIDE = set("de del la las los el of the da do dos y and".split())          # small words that a name may have in it
JOINS = {"de": ("a",), "desde": ("a", "hasta"), "from": ("to",)}
GOING = re.compile(r"(viaj\w+|vol(o|e|amos|aron|ar)|vuel\w+|lleg\w+|travel\w*|fly|flew|flying|flight|trip|arriv\w+)$")
RIDE = re.compile(r"(viaj\w+|vol(o|e|amos|aron|ar|ando)|vuelos?|fuimos|travel\w*|fly|flew|flying|flights?|trip|drove)$")
SOMEBODY = set("i you he she we they who all both family parents friends company team everyone everybody".split())         # a pass and a letter went from Jordan to London too
# names that people have too, as they are said in Spanish or in English
ALSO_PEOPLE = set("sofia florencia florence victoria santiago jordan chad georgia lorena valencia carolina paris london israel india america "
                  "asuncion austin charlotte madison jackson houston lincoln dallas brooklyn milan roma kingston phoenix sydney adelaide "
                  "alexandria regina savannah aurora cordoba leon mercedes milagros salvador trinidad kenya cuba".split())
# what turns a trip into one that did not happen, or into the name of something else
UNDONE = re.compile(r"(cancel\w*|suspend\w*|aplaz\w*|postpon\w*|dej(o|e|a|an|ar|aron|amos|ado)|stop(s|ped)?|quit|gave|perdi\w*|perder|missed|miss|renunci\w*|fail\w*|"
                    r"suen\w*|son(e|o|ar|aba|aban|amos|aron|ando)|dream\w*|imagin\w*|plan(s|ned|ning|ea\w*|es)?|quer\w+|refus\w*|"
                    r"peliculas?|film\w*|movies?|novelas?|novels?|libros?|books?|cancion\w*|songs?|series?|show|juegos?|games?|titul\w*|titled?|"
                    r"called|llama\w*|leyenda|legend|cuento|story|historia|instead|vez|antiguamente|ban\w*|prohib\w*)$")
THEN = set("and then y luego despues finally finalmente later e".split())
BY, BACK = set("via through por pasando stopping escala parada".split()), set("back vuelta regreso regresa regresamos volvimos".split())
MOST = 4                    # words of a name
GOES_ON = {"a", "hasta", "to", "de", "desde", "from"}                        # with a name after it, once the trip has been said
STOPS = 8

# how a sentence says that a figure is what the trip measures
MEASURES = set("hay son es there are is its distancia distance separan separa recorrimos recorrio recorrieron recorri recorrer recorre hicimos "
               "manejamos volamos volo volaron viajamos viajo viajaron flew traveled travelled drove drive covered covers rode cover travel fly "
               "miden mide measures of about some unos casi approximately around roughly aproximadamente the los nearly exactly exactamente "
               "just solo only".split())
NOT_BEFORE = set("after tras despues cada every each first last primeros ultimos at por per faltan quedan left within over below above under "
                 "gaste gasto usa usamos used burned sube subio baja climbs climbed altura last next proximos walked caminamos".split())
AFTER_IT = set("apart away long between entre desde from to hasta a in en y and".split())
OF_IT = {"de": set("distancia viaje vuelo recorrido camino carretera ruta trayecto".split()), "of": set("distance road travel flight driving flying".split()),
         "por": set("carretera tierra aire avion mar".split()), "by": set("road air car plane sea train".split()), "en": set("avion carro coche tren total linea".split()),
         "in": set("total a".split())}


def map_for(words: list[tuple[str, float]], atlas: Callable[[], Atlas]) -> dict | None:
    """The `map` of a sentence that says, word for word, "from Madrid to Lima" / "de Bogotá a Medellín" (with all its stops when
    there are more), or that somebody travels to a place, when the atlas knows those names and each one is only one place. None
    on any doubt: a question, a negation, a condition, a rumor (suggest_solid.asserted), a trip that was cancelled, dreamed or
    is the name of a film, a name without its capital, one that goes on ("Los Angeles Lakers"), two that people are called too.
    atlas: called only when the sentence has the shape of a trip."""
    said = [w.strip() for w, _ in words]
    low = [plain(w) for w in said]
    if not asserted(words) or any(UNDONE.fullmatch(w) for w in low):
        return None

    def capital(k: int) -> bool:
        return k < len(said) and said[k].strip("«»\"“”(")[:1].isupper()

    def name(at: int, last: int | None = None) -> tuple[Place, int] | None:
        """(the place whose name starts at a word, the word after it); it has to end before the word `last`, when given."""
        for n in range(MOST, 0, -1):
            some = said[at:at + n]
            if len(some) < n or last is not None and at + n != last:
                continue
            if any(re.search(r"[.,;:!)]", w) for w in (some if last else some[:-1])) \
                    or not all(capital(at + k) or (0 < k < n - 1 and low[at + k] in INSIDE) for k in range(n)):
                continue
            goes_on = capital(at + n) and not re.search(r"[.,;:!)]$", some[-1])
            found = [] if goes_on else atlas().called(" ".join(low[at:at + n]))
            if len(found) == 1:
                return found[0], at + n
            if goes_on or found:
                return None
        return None

    def is_another(place: Place, start: int, end: int) -> bool:
        """Whether what follows the comma says that it is another place: "Lima, Ohio"."""
        return said[end - 1].endswith(",") and capital(end) and place not in atlas().called(" ".join([*low[start:end - 1], low[end - 1] + ",", low[end]]))

    for i, word in enumerate(low):
        for j in range(i + 2, min(i + 2 + MOST, len(low))) if word in JOINS else ():
            if low[j] in JOINS[word]:
                a, b = name(i + 1, j), name(j + 1)
                if not (a and b) or a[0] == b[0]:
                    continue
                stops, texts, after = [a[0], b[0]], [_written(said[i + 1:j]), _written(said[j + 1:b[1]])], b[1]
                while True:                                           # "…to Lima, and then to Quito"
                    k = after
                    while k < len(low) and low[k] in THEN:
                        k += 1
                    if k >= len(low) or low[k] not in JOINS[word] or not capital(k + 1):
                        break
                    c = name(k + 1)
                    if c is None or c[0] in stops or len(stops) == STOPS:
                        return None
                    stops.append(c[0])
                    texts.append(_written(said[k + 1:c[1]]))
                    after = c[1]
                if is_another(stops[-1], after - len(texts[-1].split()), after):
                    return None
                if any(low[k] in GOES_ON and capital(k + 1) or low[k] in BACK or low[k] in BY and (capital(k + 1) or capital(k + 2)) for k in range(after, len(low))):
                    return None                                       # it goes by some other place, or comes back
                if {plain(t) for t in texts} <= ALSO_PEOPLE and not any(RIDE.fullmatch(w) or w == "went" and k and low[k - 1] in SOMEBODY for k, w in list(enumerate(low))[max(i - 3, 0):i]):
                    return None
                if len(stops) > 2:
                    return {"template": "map", "from": texts[0], "to": texts[-1], "via": "; ".join(texts[1:-1])}
                return {"template": "map", "from": texts[0], "to": texts[1]}
    for i, word in enumerate(low[:-2]):
        if GOING.fullmatch(word) and low[i + 1] in ("a", "to", "in"):
            got = name(i + 2)
            text = _written(said[i + 2:got[1]]) if got else ""
            if got and plain(text) not in ALSO_PEOPLE and not is_another(got[0], i + 2, got[1]):
                return {"template": "map", "highlight" if got[0].kind == COUNTRY else "places": text}
    return None


def is_its_distance(words: list[tuple[str, float]], figure: dict, trip: dict, atlas: Callable[[], Atlas]) -> bool:
    """Whether a figure of a sentence (director.figure) is the distance of its trip: the sentence says so ("there are 9,500 km",
    "we flew 9,500 km", "9,500 km apart"; never "900 km per hour" nor "after 200 miles"), and it can be: not less than the
    straight line, nor four times as much."""
    unit = distance_unit(figure.get("unit"))
    if unit is None or "to" not in trip or "via" in trip:
        return False
    low = [plain(w) for w, _ in words]
    at = next((k for k, w in enumerate(low) if w == plain(figure["unit"])), -1)
    said = [w for w, _ in words]
    first, long = next(((k, got[0]) for k in range(max(at, 0)) if (got := spelled(said, k)) and got[1] == at), (-1, 0.0))
    if first < 0:
        return False
    ends = re.search(r"[.,;:!]$", words[at][0].strip()) or at + 1 == len(low)
    after, then = (low[at + 1], low[at + 2] if at + 2 < len(low) else "") if not ends else ("", "")
    before = low[max(first - 3, 0):first]
    if any(w in NOT_BEFORE for w in before) or before and not any(w in MEASURES for w in before):
        return False
    if after and after not in AFTER_IT and then not in OF_IT.get(after, ()):
        return False
    try:
        a, b = (atlas().find(trip[k], "es", k) for k in ("from", "to"))
    except PlanError:
        return False
    long *= MILE_KM if unit == "mi" else 1.0
    straight = haversine(a.at, b.at)
    return COUNTRY not in (a.kind, b.kind) and 0.93 * straight <= long <= 4 * straight


def _written(words: list[str]) -> str:
    return " ".join(words).strip(" .,;:!¡«»\"“”()…")
