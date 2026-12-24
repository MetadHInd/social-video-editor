"""When the director proposes the solid graphics (stamps, options, flip_counter, pile, radar, device, kinetic_title):
only when the voice says what they show. Every rule reads words as they were said and returns the spec of a graphic,
with "at" (the second it starts being said), "_times" (when each of its items is said) or "_said_at" (when the chosen
one is) — or None. A figure, a verdict, a winner or a file that was not said or is not there is never filled in.

  - stamps: two or more statements, each one declared true or false ("X: a myth. Y is true.").
  - options: "A or B?", between things; the chosen one only when the next sentence is "the answer is A".
  - flip_counter: a figure said to go from one value to another, or how many of something are left.
  - pile: amounts with a name, and the total that was said, when it is what they add up to.
  - radar: one thing that sends something to three or more.
  - morph: one thing that turns into another ("your phone turns into a remote"), when there is an illustration of both.
  - sketch: a thing and two to six parts it is said to have inside or to be made of.
  - device: steps in an app or a page, and a capture or recording of the project that the sentence names.
  - kinetic_title: a hook, a turn or a closing line of 3 to 8 words, written as it was said.

When in doubt, no graphic: a sentence that denies, asks, supposes or quotes (`asserted`) shows no data, and what is shown
as a thing has to look like one where it was said (`_thing`: an article, a proper name), as there is no grammar model here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .graphics import TEMPLATES
from .graphics.icons import label_icon
from .numbers import spelled
from .script import tokens

Words = list[tuple[str, float]]
NAMES = ("device", "stamps", "flip_counter", "options", "pile", "radar", "morph", "sketch", "kinetic_title")
RECORDING_EXT = (".mp4", ".mov", ".m4v", ".webm")
RECORDING_NAMES = ("screenrecording", "screen recording", "screencast", "grabacion de pantalla", "grabación de pantalla")

_EDGE = (",", ";", ":", ".", "?", "!", "…")
DETERMINERS = set("el la los las lo un una unos unas tu tus su sus mi mis este esta estos estas the a an your my this these".split())
JOINS = set("y e o u and or".split())
PRONOUNS = set("yo tu el ella ellos ellas nosotros eso esto ese esta este que quien i you he she it we they that this which who".split())
TRUE = set("verdad verdadero verdadera cierto cierta true".split())
FALSE = set("falso falsa mentira false".split())
MYTH = set("mito myth".split())
IS = set("es son era is are was s".split())
COPULAS = set("is are was were".split())
NOT = set("no ni not nor never nunca jamas tampoco nada nadie ningun ninguno ninguna nothing nobody none neither without sin hardly barely "
          "apenas isnt arent wasnt werent dont doesnt didnt cant cannot wont couldnt shouldnt wouldnt hasnt havent hadnt aint mustnt "
          "isn aren wasn weren don doesn didn couldn shouldn wouldn hasn haven hadn ain".split())
# what is supposed, wished, heard or only almost so
HEDGES = set("maybe perhaps possibly probably supposedly allegedly apparently seemingly if unless whether almost nearly seems seem "
             "think thinks thought believe believes guess wish hope imagine suppose supposed say says said claim claims heard rumor "
             "rumors "
             "quiza quizas probablemente posiblemente supuestamente aparentemente casi parece parecen creo cree creen crees pienso piensa "
             "piensan supongo supone suponen supon imagina imaginate ojala espero dicen dice dijo dijeron dicho cuentan segun rumor "
             "rumores".split())
MODALS = set("can could may might would should must will shall going ll d want wants wanted need needs try tries used "
             "puede pueden podria podrian podia debe deben deberia deberian seria serian habria va van iba iban voy vas quiero quiere quieren "
             "intenta solia".split())
HEDGED = (("tal", "vez"), ("a", "lo", "mejor"), ("no", "se"), ("puede", "que"), ("se", "supone"), ("or", "so"), ("mas", "o", "menos"),
          ("more", "or", "less"), ("kind", "of"), ("sort", "of"))
APPROX = set("mas menos casi unos unas alrededor cerca aproximadamente about around over under nearly almost than roughly approximately "
             "least most between entre hasta up only".split())
CHANGES = set("paso pasa pasaron subio sube subieron bajo baja bajaron cayo cae cayeron crecio crece crecieron salto aumento aumentaron "
              "disminuyo redujo went goes go rose rises dropped drops fell falls grew grows jumped climbed increased decreased shrank "
              "cambio changed".split())
FROM, TO = set("de desde from".split()), set("a al hasta to until".split())
NO_UNIT = FROM | TO | JOINS | DETERMINERS | set("en in on por per for con with al del que that so but pero".split())
LEFT = set("quedan queda faltan falta".split())
TIME = set("dia dias hora horas minuto minutos semana semanas mes meses ano anos day days hour hours minute minutes week weeks "
           "month months year years".split())
AGAINST = set("vs versus contra frente antes mientras than compared while before".split())
COUNTED = set("people men women children gente gb mb tb kb km kg cm mm mg ml mph kmh fps hz mah kwh".split())
TOTALS = set("total suma suman adds altogether".split())
SCHEDULE = set("am pm oclock every each daily cada todos todas nightly weekly".split())
WAITS = set("abre abren abra abran abrir abierto cierra cierran cerrado open opens opening close closes closed closing wait waits waiting "
            "esperar espera esperas esperando horario schedule tarda tardan takes take".split())
MONEY = set("dolar dolares peso pesos euro euros usd eur mxn dollar dollars pound pounds buck bucks".split())
COST_VERBS = set("cuesta cuestan vale valen son es sale salen costs cost is are at de of for".split())
AFTER_AMOUNT = set("de en del for in on of".split())
SENDS = set("manda mandan envia envian transmite transmiten reparte reparten distribuye distribuyen avisa avisan notifica notifican "
            "sends send sent broadcasts broadcast transmits transmit delivers deliver distributes distribute forwards forward notifies "
            "notify alerts alert mando enviaron envio".split())
TELLS = set("notifies notify alerts alert".split())               # …whom, with no "to"
TOWARDS = set("a al con entre to with across among".split())
# words that are not (part of) the name of a thing
NO_NAME = PRONOUNS | NOT | HEDGES | MODALS | COPULAS | CHANGES | set(
    "es son era eran fue fueron ser estar esta estan estaba hay ha han he had has have having be been being am do does did done get gets "
    "got make makes made go come comes keep keeps let lets when while where how why whose then also too just still now yet already "
    "very so because since until after before during today yesterday tomorrow always sometimes often again here there "
    "soon even seldom rarely tonight ahora pronto asi fin vez rara repente nunca "
    "cuando donde como porque pues entonces tambien solo ya aun todavia hoy ayer manana siempre veces luego despues antes mientras "
    "tiene tienen tenia hace hacen hizo hago pone ponen sigue siguen muy se te le les me nos lo si and y e o u or pero but "
    "everything everyone everybody something someone anything todo todos toda todas algo alguien cualquiera one ones thing things cosa "
    "cosas rest other others otro otra otros otras first last next each every cada both ambos esos esas those than that que".split())
# "X turns into Y": the words between the two things, the longest first
BECOMES = tuple(sorted((tuple(x.split()) for x in (
    "se convierte en", "se convirtio en", "se convierten en", "se ha convertido en", "se transforma en", "se transformo en", "se vuelve", "se volvio",
    "turns into", "turned into", "turn into", "has turned into", "transforms into", "transformed into", "becomes", "became", "morphs into")), key=len, reverse=True))
INSIDE = tuple(sorted((tuple(x.split()) for x in (
    "esta hecho de", "esta hecha de", "se compone de", "esta compuesto por", "esta compuesta por", "lleva dentro", "lleva por dentro", "tiene dentro",
    "tiene por dentro", "por dentro tiene", "por dentro lleva", "is made of", "is made up of", "has inside", "is built from", "consists of")), key=len, reverse=True))
STEPS = set("toca pulsa abre entra entras abres tocas ve vas desliza selecciona elige escribe activa desactiva busca haz "
            "tap open go press click swipe scroll select choose type turn enable disable".split())
ANSWERS = (("la", "respuesta", "es"), ("la", "respuesta", "correcta", "es"), ("the", "answer", "is"), ("the", "correct", "answer", "is"),
           ("the", "right", "answer", "is"))
WHICH = set("which what who cual cuales que quien".split())
ASKING = set("prefieres prefiere eliges quieres usas tienes compras es son cual que mejor te quedas con do you prefer would rather choose want "
             "use have is are which what better it gusta gustan compro compras elegirias".split())
TURNS = (("pero",), ("sin", "embargo"), ("hasta", "que"), ("y", "de", "pronto"), ("ahora", "no"), ("but",), ("however",), ("until",),
         ("and", "then"), ("not", "anymore"))
TITLE_WORDS = (3, 8)
SENTENCES = 7               # statements with their verdict may take this many sentences
LINE_SECONDS = 1.2          # a line said faster than this is not read
GAP = 3                     # graphics between two kinetic titles proposed for a turn, at least


def registered(name: str) -> bool:
    """Whether this engine (or a pack) has the template: a suggestion that cannot be drawn is not made."""
    return name in TEMPLATES


def _plain(words: Words) -> list[str]:
    return ["".join(tokens(w)) for w, _ in words]


def _clean(word: str) -> str:
    return str(word).strip("¿?¡!.,;:«»\"'()…“”")


def _capital(text: str) -> str:
    first = text.split()[0] if text.split() else ""
    return text if any(c.isupper() for c in first[1:]) else text[:1].upper() + text[1:]


def _name(words: Words, most: int, tail: set[str] = frozenset(), article: bool = False) -> str | None:
    """What some words name: no article or connector before it, none of `tail` after it; None when nothing is left
    or it is longer than `most` words."""
    plain = _plain(words)
    a, b = 0, len(words)
    drop = JOINS | TOWARDS | AFTER_AMOUNT | (set() if article else DETERMINERS)
    while a < b and (not plain[a] or plain[a] in drop):
        a += 1
    while b > a and (not plain[b - 1] or plain[b - 1] in tail):
        b -= 1
    if not 0 < b - a <= most or b - a == 1 and plain[a] in PRONOUNS | DETERMINERS:
        return None
    text = " ".join(_clean(w) for w, _ in words[a:b])
    return None if any(c in text for c in ";:|") else _capital(text)


def _clauses(words: Words, marks: tuple[str, ...]) -> list[Words]:
    out: list[Words] = [[]]
    for w in words:
        out[-1].append(w)
        if w[0].rstrip().endswith(marks):
            out.append([])
    return [c for c in out if c]


# ── what was said, and what was not ──────────────────────────────────────────
def asserted(words: Words, asks: bool = False, modals: bool = True) -> bool:
    """Whether a sentence says what it says as a fact: it denies, asks, supposes and quotes nothing. asks: it may be a
    question; modals: "can", "would", "va a"… count as supposing."""
    plain = _plain(words)
    for (raw, _), x in zip(words, plain):
        if x in NOT or x in HEDGES and not _affirms(raw) or modals and x in MODALS or not asks and ("?" in raw or "¿" in raw):
            return False
        if re.search(r"n['’]t\b", raw.lower()) or _clean(raw).lower() == "si":            # ("sí" is not "si")
            return False
    return not any(tuple(plain[k:k + len(h)]) == h for h in HEDGED for k in range(len(plain)))


def _affirms(raw: str) -> bool:
    return _clean(raw).lower() == "sí"


def _articled(words: Words) -> Words:
    """English words with "a" as the article it is (in Spanish it is "to")."""
    return [("the" if "".join(tokens(x)) == "a" else x, t) for x, t in words]


def _proper(word: str, first: bool) -> bool:
    """A word written as a name: "iPhone", "TV", "Android" (not when it only opens the sentence)."""
    word = _clean(word)
    return any(c.isupper() for c in word[1:]) or not first and word[:1].isupper()


def _thing(words: Words, most: int, first: float | None = None, plural: bool = False) -> str | None:
    """The name of a thing as it was said, without its article; None when nothing shows that it is one: it needs an
    article (or "your", "su"…) before it, or to be written as a name. first: when the sentence starts (its first word
    has a capital anyway); plural: "phones" is enough."""
    a, plain = 0, _plain(words)
    while a < len(words) and (not plain[a] or plain[a] in JOINS | TOWARDS):
        a += 1
    b = len(words)
    while b > a and not plain[b - 1]:
        b -= 1
    article = a > 0 and plain[a - 1] in ("al", "del")            # ("al celular": its article is in there)
    if a < b and plain[a] in DETERMINERS:
        article, a = True, a + 1
    rest = plain[a:b]
    if not 0 < len(rest) <= most or any(x in NO_NAME or x in SENDS or x.endswith(("ly", "mente")) for x in rest):
        return None
    if any(x in DETERMINERS and (k == 0 or rest[k - 1] not in ("de", "of")) for k, x in enumerate(rest)):
        return None
    if any(w.rstrip().endswith(_EDGE) for w, _ in words[a:b - 1]):
        return None
    if not article and not all(_proper(w, t == first) or k and x[:1].isdigit() for k, ((w, t), x) in enumerate(zip(words[a:b], rest))) \
            and not (plural and all(x.endswith("s") and len(x) > 3 for x in rest)):
        return None
    text = " ".join(_clean(w) for w, _ in words[a:b])
    return None if any(c in text for c in ";:|") else _capital(text)


# ── amounts ──────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Said:
    """A figure as it was said: words i to end (exclusive), its text as written, its value and its unit."""

    i: int
    end: int
    text: str
    value: float
    unit: str


_FIGURE = re.compile(r"([$€£])?(\d[\d.,]*)(%)?")


def _amount(words: Words, plain: list[str], i: int) -> Said | None:
    raw = _clean(words[i][0])
    got = _FIGURE.fullmatch(raw)
    if got:
        digits, end = got[2], i + 1
        value = _value(digits)
        unit = got[1] or got[3] or ""
    else:
        found = spelled([w for w, _ in words], i)
        if found is None or plain[i] in ("un", "una", "uno", "one", "a"):
            return None
        value, end = float(found[0]), found[1]
        digits, unit = f"{value:g}" if value < 1e6 else str(int(value)), ""
    if value is None:
        return None
    if not unit and not words[end - 1][0].rstrip().endswith(_EDGE):
        if plain[end:end + 2] == ["por", "ciento"]:
            unit, end = "%", end + 2
        elif end < len(words) and plain[end] == "percent":
            unit, end = "%", end + 1
        elif end < len(words) and (plain[end] in MONEY or plain[end] in TIME):
            unit, end = _clean(words[end][0]), end + 1
    return Said(i, end, digits, value, unit)


def _value(digits: str) -> float | None:
    """"1,200" / "1.200" → 1200; "9.5" → 9.5 (only to add up and compare; what is shown is what was written)."""
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", digits):
        return float(re.sub(r"[.,]", "", digits))
    try:
        return float(digits.replace(",", "."))
    except ValueError:
        return None


def _amounts(words: Words) -> list[Said]:
    plain, out, i = _plain(words), [], 0
    while i < len(words):
        got = _amount(words, plain, i)
        if got is None:
            i += 1
            continue
        out.append(got)
        i = got.end
    return out


def _same(a: str, b: str) -> bool:
    x, y = ("".join(tokens(u)).rstrip("s") or u for u in (a, b))
    return x == y or x.rstrip("e") == y.rstrip("e")


def _written(s: Said, unit: str) -> str:
    return f"{unit}{s.text}" if unit in tuple("$€£") else f"{s.text}{unit}" if unit == "%" else f"{s.text} {unit}".strip()


# ── the graphics ─────────────────────────────────────────────────────────────
def flip_counter(words: Words) -> dict | None:
    """"It went from $800 to $1,200", "12 days left" / "quedan 12 días": the change is said, not worked out."""
    if not asserted(words):
        return None
    plain, figures = _plain(words), _amounts(words)
    for a, b in zip(figures, figures[1:]):
        if a.i == 0 or plain[a.i - 1] not in FROM or b.i != a.end + 1 or plain[a.end] not in TO or a.value == b.value:
            continue
        verb = next((k for k in range(a.i - 2, -1, -1) if plain[k] in CHANGES), None)
        if verb is None or words[a.end - 1][0].rstrip().endswith(_EDGE) or a.unit and b.unit and not _same(a.unit, b.unit):
            continue
        between = words[verb + 1:a.i - 1]                    # "went up from", "subió el precio de"
        subject = _thing(between, 4) if between else None
        if between and subject is None and not all(x in ("up", "down", "all", "the", "way") for x in _plain(between)):
            continue
        after = "" if b.end >= len(words) or words[b.end - 1][0].rstrip().endswith(_EDGE) else plain[b.end]
        if after in SCHEDULE | JOINS - {"y", "e", "and"} or tuple(plain[b.end:b.end + 2]) in (("de", "la"), ("in", "the"), ("at", "night")):
            continue                                         # opening hours; "to 1,200 or 1,300"
        unit = b.unit or a.unit
        if not unit and _countable(after) and _ends(words, plain, b.end):
            unit = _clean(words[b.end][0])                   # "from 64 to 256 gigabytes"
        if not unit and max(a.value, b.value) <= 24:         # "it goes from 7 to 9": hours, most likely
            continue
        shown = unit in tuple("$€£")
        spec = {"template": "flip_counter", "from": f"{unit}{a.text}" if shown else a.text, "to": f"{unit}{b.text}" if shown else b.text}
        if unit and not shown:
            spec["unit"] = unit
        before = _clauses(words[:verb], (",", ";", ":"))
        label = subject or (_thing(before[-1], 4, words[0][1]) if before else None)
        if label:
            spec["label"] = label
        return {**spec, "at": words[a.i - 1][1], "_times": [words[b.i][1]]}
    return _left(words, plain, figures)


def _countable(word: str) -> bool:
    """Whether it may be what is counted: a plural or a symbol ("boletos", "GB"), never "overnight"."""
    return word in COUNTED or word.endswith("s") and len(word) > 3 and word not in NO_NAME | NO_UNIT


def _ends(words: Words, plain: list[str], k: int) -> bool:
    """Whether word k closes what is being named: nothing comes after it, or a stop, or a word that opens something else."""
    return k + 1 >= len(words) or words[k][0].rstrip().endswith(_EDGE) or plain[k + 1] in NO_UNIT | set("para until before hasta".split())


def _left(words: Words, plain: list[str], figures: list[Said]) -> dict | None:
    """"12 days left", "quedan 3 boletos": how many of what are left. Not how long until a door opens."""
    if any(x in WAITS for x in plain):
        return None
    for f in figures:
        noun = f.end - bool(f.unit)
        if f.unit in ("%", *"$€£") or noun >= len(words) or words[noun - 1][0].rstrip().endswith(_EDGE) or f.value < 2 or f.i and plain[f.i - 1] in APPROX or not _countable(plain[noun]):
            continue
        near = plain[f.i - 1] if f.i else ""
        there = noun + 1 < len(words) and plain[noun + 1] in ("left", "remaining") and not words[noun][0].rstrip().endswith(_EDGE)
        done = there and (noun + 2 >= len(words) or words[noun + 1][0].rstrip().endswith(_EDGE)
                          or plain[noun + 2] in ("in", "on", "to", "until", "before", "for", "and"))
        if done or near in LEFT and _ends(words, plain, noun):
            return {"template": "flip_counter", "to": f.text, "unit": _clean(words[noun][0]), "at": words[max(f.i - 1, 0)][1],
                    "_times": [words[f.i][1]]}
    return None


def pile(words: Words) -> dict | None:
    """Amounts with a name and the total they add up to, all of it said: "rent is $800, food $300: $1,100 in total"."""
    plain, figures = _plain(words), _amounts(words)
    if len(figures) < 3 or not asserted(words) or any(x in AGAINST or x in CHANGES or x in ("o", "u", "or") for x in plain):
        return None
    if any(f.i and plain[f.i - 1] in APPROX - {"mas"} or plain[max(f.i - 2, 0):f.i] in (["mas", "de"], ["menos", "de"], ["cerca", "de"])
           for f in figures):
        return None
    unit = next((f.unit for f in figures if f.unit), "")
    if not unit or any(f.unit and not _same(f.unit, unit) for f in figures):
        return None
    total, parts = figures[-1], figures[:-1]                 # the total closes the sum
    said = plain[parts[-1].end:total.i] + plain[total.end:total.end + 2]
    if not any(x in TOTALS for x in said) or abs(sum(f.value for f in parts) - total.value) > 1e-6 or len(parts) > 8:
        return None
    after = all(f.end < len(plain) and plain[f.end] in AFTER_AMOUNT for f in parts)
    names, times = [], []
    for k, f in enumerate(parts):
        if after:
            stop = next((j for j in range(f.end, len(words)) if words[j][0].rstrip().endswith(_EDGE)
                         or j + 1 < len(words) and (plain[j + 1] in JOINS or plain[j + 1] in TOTALS)), len(words) - 1)
            piece = words[f.end:stop + 1]
        else:
            begin = parts[k - 1].end if k else 0
            piece = _clauses(words[begin:f.i], (":", ";", ".", ",")) or [[]]
            piece = piece[-1]
            while piece and "".join(tokens(piece[-1][0])) in COST_VERBS:
                piece = piece[:-1]
        name = _name(piece, 3)
        if not name or any(x in NO_NAME - {"mas", "otros"} or x.endswith(("ly", "mente")) for x in tokens(name)):
            return None
        names.append(name)
        times.append(words[f.i][1])
    if len(set(names)) < len(names):
        return None
    return {"template": "pile", "items": "; ".join(f"{n}:{_written(f, unit)}" for n, f in zip(names, parts)), "total": "yes",
            "at": words[0][1], "_times": times}


def radar(words: Words) -> dict | None:
    """One thing that sends something to three or more: "the router sends the signal to the phone, the TV and the laptop"."""
    plain = _plain(words)
    verb = next((k for k in range(1, len(plain)) if plain[k] in SENDS), None)
    if verb is None or not asserted(words) or any(x in ("o", "u", "or") for x in plain):
        return None
    before = _clauses(words[:verb], (",", ";", ":"))[-1]
    while before and "".join(tokens(before[-1][0])) in ("se", "te", "le", "les"):
        before = before[:-1]
    one = before[:1] and "".join(tokens(before[0][0])) == "one"                    # "one backup sends…"
    english = "to" in plain[verb + 1:] or plain[verb].endswith("s")                # (there "a" is an article)
    if english:
        before, words = _articled(before), _articled(words)
    hub = _name(before, 3) if one and _thing([("the", 0.0), *before[1:]], 2) else _thing(before, 3, words[0][1])
    start = next((k for k in range(verb + 1, len(plain)) if plain[k] in (("to",) if "to" in plain[verb + 1:] else ("a", "al"))),
                 verb if plain[verb] in TELLS else None)
    if hub is None or start is None:
        return None
    items, times = _listed(words[start + (plain[start] != "al"):], words[0][1], plural=True)
    if not 3 <= len(items) <= 8:
        return None
    return {"template": "radar", "hub": hub, "items": "; ".join(items), "at": words[0][1], "_times": times}


def _listed(words: Words, first: float | None = None, plural: bool = False) -> tuple[list[str], list[float]]:
    """"the phone, the TV and the laptop" → its names and when each is said; nothing when one of them is not a thing."""
    plain = _plain(words)
    parts: list[Words] = [[]]
    for k, w in enumerate(words):
        if plain[k] in JOINS and parts[-1]:
            parts.append([])
            continue
        parts[-1].append(w)
        if w[0].rstrip().endswith((",",)):
            parts.append([])
    names, times = [], []
    for part in (p for p in parts if p):
        name = _thing(part, 3, first, plural)
        if name is None or _amounts(part):                       # (hours, amounts)
            return [], []
        names.append(name)
        times.append(part[0][1])
    return names, times


def _around(words: Words, links: tuple[tuple[str, ...], ...]) -> tuple[Words, Words] | None:
    """What is said before and after the first of some expressions; None when none is said."""
    plain = _plain(words)
    for k in range(1, len(plain)):
        for link in links:
            if tuple(plain[k:k + len(link)]) == link and not any(w.rstrip().endswith(_EDGE) for w, _ in words[k:k + len(link)]):
                return words[:k], words[k + len(link):]
    return None


def _straight(words: Words, before: Words, rest: Words) -> bool:
    """Whether the sentence is just one thing, the link and a list: nothing said first ("it is false: …", "if you pay, …"), quoted,
    offered as a choice or added after the last of the list ("a chip and a cable, a bargain")."""
    if len(_clauses(before, (",", ";", ":"))) > 1 or any(c in '"“”«»' for w, _ in words for c in w) or {"o", "u", "or"} & set(_plain(words)):
        return False
    pieces = _clauses(rest, (",", ";", ":", "."))
    joined = [any(x in JOINS for x in _plain(p)) for p in pieces]
    return not any(w.rstrip().endswith((";", ":")) for w, _ in rest) and (joined[-1] if len(pieces) > 1 else True) and not any(joined[:-1])


def morph(words: Words) -> dict | None:
    """"Your phone turns into a camera (and then into a flashlight)": things that can be drawn, each one said to become the next."""
    if not asserted(words) or _amounts(words) or (got := _around(words, BECOMES)) is None:
        return None
    before, rest = got
    if not _straight(words, before, rest) or _plain(before)[-1] == "to":     # ("refuses to turn into")
        return None
    if any(x in ("into", "becomes", "became") for x in _plain(words)):
        before, rest = _articled(before), _articled(rest)
    pieces: list[Words] = [[]]
    for w, x in zip(rest, _plain(rest)):
        if pieces[-1] and (x in JOINS or pieces[-1][-1][0].rstrip().endswith((",", ";"))):
            pieces.append([])
        if x not in JOINS:
            pieces[-1].append(w)
    then = set("then later into luego despues".split())
    names, times = [_thing(before, 3, words[0][1])], [before[0][1]]
    for k, piece in enumerate(p for p in pieces if p):
        while k and piece and (_plain(piece)[0] in then or _plain(piece)[0] == "en" and _plain(piece)[1:2] in (["un"], ["una"])):
            piece = piece[1:]
        names.append(_thing(piece, 3) if piece else None)
        times.append(piece[0][1] if piece else 0.0)
    icons = [label_icon(x) if x else None for x in names]
    if not 2 <= len(names) <= 4 or None in icons or any(a == b for a, b in zip(icons, icons[1:])):
        return None                                          # (what cannot be drawn, or would turn into itself)
    return {"template": "morph", "items": "; ".join(names), "at": words[0][1], "_times": times}


def sketch(words: Words) -> dict | None:
    """"A router is made of an antenna, a chip and a cable": a thing that can be drawn and what it is said to have inside."""
    if not asserted(words) or _amounts(words) or (got := _around(words, INSIDE)) is None:
        return None
    before, rest = got
    if not _straight(words, before, rest):
        return None
    if any(x in ("is", "has", "of", "made", "from") for x in _plain(words)):
        before, rest = _articled(before), _articled(rest)
    name = _thing(before, 3, words[0][1])
    items, times = _listed(rest, words[0][1], plural=True)
    if name is None or label_icon(name) is None or not 2 <= len(items) <= 6 or 2 * sum(label_icon(x) is not None for x in items) < len(items):
        return None
    return {"template": "sketch", "subject": name, "items": "; ".join(items), "at": words[0][1], "_times": times}


BACKWARDS = set("it its that this eso esto esa ese aquello".split())
VAGUE = (PRONOUNS - {"el", "este", "esta", "that", "que", "this", "tu"}) | set(
    "one ones thing things part rest other everything something todo algo cosa cosas parte otra otro uno una vez first second last primero "
    "primera segundo segunda ultimo ultima".split())


def _verdict(words: Words) -> tuple[str | None, str] | None:
    """(what is declared, its mark): "Closing apps saves battery: a myth", "It is true that heat hurts it". The
    statement is None when only the verdict is said ("A myth."); None: no verdict, or one that is not clear."""
    plain = _plain(words)
    hits = [k for k, x in enumerate(plain) if x in TRUE | FALSE | MYTH]
    if len(hits) != 1:
        return None
    k = hits[0]
    word = plain[k]
    mark = "myth" if word in MYTH else "false" if word in FALSE else "true"
    skip = IS | DETERMINERS | set("it its that this eso esto totalmente completamente completely totally pure puro".split())
    a = k
    while a > 0 and plain[a - 1] in skip:
        a -= 1
    b = k + 1
    rest = words[b:]
    if a == 0 and not [x for x in plain[b:] if x not in skip]:
        return None, mark
    if a == 0:                                               # "it is false that…", "myth: …"
        if plain[b:b + 1] == ["que"] and mark != "true":      # ("es falso que ahorre…": the statement was not said as such)
            return None
        if plain[b:b + 1] == ["que"] or plain[b:b + 1] == ["that"]:
            rest = words[b + 1:]
        elif not words[k][0].rstrip().endswith(":"):
            return None
        said = _name(rest, 8, article=True)
    else:
        if [x for x in plain[b:] if x]:                      # something more is said after it: not a verdict on what is before
            return None
        if not words[a - 1][0].rstrip().endswith(":") and (words[a - 1][0].rstrip().endswith(_EDGE) or a == k
                                                           or any(x in BACKWARDS for x in plain[a:k])):
            return None                                      # "I know that is true", "As you know, false": of something else
        said = _name(words[:a], 8, article=True)
    vague = said is None or len(said.split()) < 2 or any(x in VAGUE for x in tokens(said))
    return None if vague else (said, mark)


def stamps(group: list[Words]) -> tuple[dict, int] | None:
    """Two or more statements declared true or false, one after another → (spec, sentences it takes)."""
    found: list[tuple[str, str, float]] = []
    waiting: tuple[str, float] | None = None
    used = 0
    for n, words in enumerate(group):
        asks = words[-1][0].rstrip().endswith("?")
        if not asserted(words, asks) or waiting and asks:
            break
        pieces = _clauses(words, (";",))
        if len(pieces) == 1 and len([x for x in _plain(words) if x in TRUE | FALSE | MYTH]) > 1:
            pieces = _clauses(words, (",", ";"))
        got = [_verdict(p) for p in pieces]
        if waiting and len(got) == 1 and got[0] and got[0][0] is None:       # "Does it save battery? A myth."
            found.append((waiting[0], got[0][1], words[0][1]))
            waiting, used = None, n + 1
            continue
        if waiting:
            break
        if not asks and all(g and g[0] for g in got):
            found += [(g[0], g[1], p[-1][1]) for g, p in zip(got, pieces)]
            used = n + 1
            continue
        asked = _name(words, 8, article=True) if asks and _plain(words)[0] not in WHICH | {"how", "why", "when", "where", "como", "cuando"} else None
        if asked is None or n + 1 >= len(group):
            break
        waiting = (asked, words[0][1])
    if not 2 <= len(found) <= 9:
        return None
    return {"template": "stamps", "items": "; ".join(f[0] for f in found), "marks": ", ".join(f[1] for f in found),
            "at": group[0][0][1], "_times": [f[2] for f in found]}, used


def options(group: list[Words]) -> tuple[dict, int] | None:
    """"iPhone or Android?" → its choices, when they are things; the chosen one when the next sentence is "the answer
    is Android"."""
    words = group[0]
    if not words[-1][0].rstrip().endswith("?") or not asserted(words, asks=True, modals=False):
        return None
    plain = _plain(words)
    joins = [k for k, x in enumerate(plain) if x in ("o", "u", "or")]
    if len(joins) != 1 or not 0 < joins[0] < len(words) - 1:
        return None
    begin = 0
    for k in range(joins[0]):                                # the question may come before: "Which one: A or B?"
        if words[k][0].rstrip().endswith((":", "?", ".")) or plain[0] in WHICH and begin == 0 and words[k][0].rstrip().endswith(","):
            begin = k + 1
    asked = begin
    while begin < joins[0] and plain[begin] in ASKING:
        begin += 1
    if begin > asked and plain[begin - 1] in COPULAS:            # "Is the phone or the tablet broken?"
        return None
    named = begin == 0 and joins[0] == 1 and words[0][0].lstrip("¿")[:1].isupper() and _proper(words[-1][0], False)     # "Android or iPhone?"
    if plain[joins[0]] == "or":
        words = _articled(words)
    items, _ = _listed([(w.rstrip("?"), t) for w, t in words[begin:]], None if named else words[0][1])
    sizes = [len(x.split()) for x in items]
    if not 2 <= len(items) <= 8 or max(sizes) - min(sizes) > 1 or any(x.casefold() in ("no", "not") for x in items):
        return None
    spec = {"template": "options", "items": "; ".join(items), "at": words[begin][1]}
    if len(group) > 1 and asserted(group[1]):
        answer = _plain(group[1])
        lead = next((len(a) for a in ANSWERS if tuple(answer[:len(a)]) == a), None)
        given = [x for x in answer[lead:] if x not in DETERMINERS] if lead else []
        named = next((x for x in items if ["".join(tokens(w)) for w in x.split()] == given), None)
        if named:
            return {**spec, "highlight": named, "_said_at": group[1][answer.index(given[0], lead)][1]}, 2
    return spec, 1


def device(words: Words, screen: dict | None) -> dict | None:
    """The capture the sentence names (director.screen_for) on a device, when it says what to do in it."""
    if screen is None or not any(x in STEPS for x in _plain(words)) or not asserted(words, modals=False):
        return None
    return {"template": "device", "image": screen["image"], "at": screen["at"]}


def is_recording(name: str) -> bool:
    """A video whose name says it was recorded from a screen."""
    low = str(name).replace("\\", "/").rsplit("/", 1)[-1].lower().replace("_", " ").replace("-", " ")
    return low.endswith(RECORDING_EXT) and any(w in low for w in RECORDING_NAMES)


def is_turn(words: Words) -> bool:
    plain = tuple(_plain(words))
    return any(plain[:len(t)] == t for t in TURNS)


def kinetic_title(words: Words) -> dict | None:
    """A line of 3 to 8 words, each one when it is said, with its longest word on the slab."""
    said = [(_clean(w), t) for w, t in words if _clean(w)]
    if not TITLE_WORDS[0] <= len(said) <= TITLE_WORDS[1] or any("|" in w or " " in w for w, _ in said):
        return None
    longest = max(range(len(said)), key=lambda k: (len(said[k][0]), k))
    text = _capital(" ".join(w for w, _ in said)) + ("?" if words[-1][0].rstrip().endswith("?") else "")
    spec = {"template": "kinetic_title", "text": text, "at": said[0][1], "_times": [t for _, t in said]}
    if len(said[longest][0]) >= 5:
        spec["highlight"] = text.split()[longest].rstrip("?")
    return spec


def describe(spec: dict, es: bool) -> str:
    """A suggestion in one line (for a model that picks one drawing among several)."""
    kind, items = spec["template"], spec.get("items")
    text = {"device": ("una grabación o captura en un dispositivo", "a recording or capture on a device", spec.get("image")),
            "stamps": ("afirmaciones con su sello", "statements that get a stamp", f"{items} ({spec.get('marks')})"),
            "flip_counter": ("un contador que cambia", "a counter that turns", " → ".join(str(spec[k]) for k in ("from", "to") if spec.get(k))
                             + f" {spec.get('unit') or ''}".rstrip()),
            "options": ("opciones para elegir", "choices", items), "pile": ("cuentas que se suman", "amounts that pile up", items),
            "radar": ("algo que llega a muchos", "one thing that reaches many", f"{spec.get('hub')} → {items}"),
            "morph": ("una cosa que se convierte en otra", "one thing that turns into another", items),
            "sketch": ("un dibujo con sus partes", "a drawing with its parts", f"{spec.get('subject')}: {items}"),
            "kinetic_title": ("la frase, palabra por palabra", "the line, word by word", spec.get("text"))}[kind]
    return f"{text[0] if es else text[1]}: {text[2]}"


def for_sentence(words: Words) -> dict | None:
    """The first of them that one sentence asks for by itself."""
    for name, rule in (("flip_counter", flip_counter), ("pile", pile), ("radar", radar), ("morph", morph), ("sketch", sketch)):
        if registered(name) and (got := rule(words)) is not None:
            return got
    return None


def over(group: list[Words]) -> tuple[dict, int] | None:
    """The first of those that may take more than one sentence → (spec, how many it takes)."""
    for name, rule in (("stamps", stamps), ("options", options)):
        if registered(name) and (got := rule(group)) is not None:
            return got
    return None
