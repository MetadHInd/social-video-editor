"""The amounts somebody says, each one whole: "dos punto cinco por ciento" is 2.5 %, "una hora y veinte" is 80 min and
"menos cinco" is -5; none of them is a 5, a 20 or an hour. domain/anchors.py looks for the figures of a graphic in them.

An amount that cannot be told for sure ("between 20 and 30", "at 12 o'clock", "a las 12") is left out: a figure at the
wrong word is worse than none.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .graphics.measures import known_unit
from .numbers import LONE, NUMBER_MARK, SCALES, SPELLED, fold
from .script import tokens

EDGE = ",.;:?!…"
_CLOSERS = "\"'»”’)]"
_GLUED = re.compile(r"([$€£]?)(\d[\d.,]*)([^\W\d_]+[²³]?|%|°[CF]?|[$€£])?(?:(\d+)(min|m)?)?")
_MONEY = {"$": "dollars", "€": "euros", "£": "pounds"}
_AND = ("y", "and")
_POINT = ("punto", "point", "coma", "con")
_PARTS = {("media",): 0.5, ("medio",): 0.5, ("half",): 0.5, ("a", "half"): 0.5, ("cuarto",): 0.25, ("quarter",): 0.25, ("a", "quarter"): 0.25}
_HALVES = {"medio": "o", "media": "a", "half": ""}       # and how the unit after each one ends: "media hora", never "social media minutes"
_QUARTERS = ("cuarto", "cuartos", "quarter", "quarters")
_WHOLES = {"media": ("hora", "semana"), "medio": ("dia", "mes", "ano", "minuto", "segundo"),          # half of which of them can be said
           "half": ("hour", "day", "week", "month", "year", "minute", "second")}
_AND_A_HALF = {"hora": "media", "semana": "media", "dia": "medio", "mes": "medio", "ano": "medio", "minuto": "medio",     # "hora y media", alone
               **dict.fromkeys(("hour", "day", "week", "month", "year", "minute"), "half")}
_THEN = ("later", "ago", "long", "despues", "antes", "tarde", "seguida", "seguidas")          # "an hour and a half later"
_OR_SO = ("mas", "menos", "asi", "so", "more", "less")                                        # "media hora o más"
_VAGUE = ("pico", "algo", "something", "change", "bit")   # "una hora y pico"
_MINUS = ("menos", "minus", "negative", "negativo", "negativa")
_LEAST = ("al", "lo", "o", "ni")                        # "al menos", "por lo menos", "más o menos"
_DOWN = ("baj", "cae", "cay", "caid", "redu", "perd", "pierd", "menos", "fell", "fall", "drop", "down", "lost", "lose", "less", "lower", "decreas", "shr")
_CLOCK = ("oclock", "am", "pm", "clock")
_NOT_UNITS = ("in", "ha", "pa", "a", "an", "as", "me", "no", "se", "t")    # words before they are inches or hectares
# what may come after a number that counts nothing: the sentence goes on
_LINKS = frozenset("""a al de del en y e o u que pero si cuando mas menos como ya no por para con sin entre hasta desde cada hoy ahora solo es son era eran
    fue the of in on at to and or but if when while than then as is are was were it by for from with every each per now today only so because""".split())
_ALIASES = {**dict.fromkeys(("giga", "gigas", "gig", "gigs"), ("GB", "Gbps")), **dict.fromkeys(("mega", "megas", "meg", "megs"), ("MB", "Mbps")),
            **dict.fromkeys(("tera", "teras"), ("TB",)), **dict.fromkeys(("gigabyte", "gigabytes"), ("GB",)), **dict.fromkeys(("megabyte", "megabytes"), ("MB",)),
            **dict.fromkeys(("kilobyte", "kilobytes"), ("KB",)), **dict.fromkeys(("terabyte", "terabytes"), ("TB",))}
_LONG = ("dia", "dias", "day", "days", "semana", "week", "mes", "month", "ano", "year")       # "20 minutes a day" are 20 minutes
_TIMES = {"hour": 3600, "minute": 60, "second": 1}


@dataclass
class Amount:
    """One amount: the token it starts at, its number and what it measures."""

    token: int
    value: float
    texts: list[str] = field(default_factory=list)       # with its unit, as measures reads it; any of them is what was said
    other: bool = False                                  # it counts something that is not a known unit: "20 people"
    lone: bool = False                                   # "un / one": an article most times
    down: bool = False                                   # what is said around it goes down: "cae un 5 %"
    last: int = 0                                        # its last word, its unit aside


def written(value: float) -> str:
    """A number as measures reads it in one way only ("1.125" could be a thousand)."""
    if float(value).is_integer():
        return str(int(value))
    text = f"{value:.6f}".rstrip("0")
    return text + "0" if len(text.partition(".")[2]) == 3 else text


def closed(word: str) -> bool:
    """Whether a word ends a clause: what follows it says something else."""
    return word.rstrip().rstrip(_CLOSERS)[-1:] in tuple(EDGE)


def plain(word: str) -> str:
    return "".join(tokens(str(word)))


# ── the words, one thing each ────────────────────────────────────────────────
def split_words(words: list[list], years: frozenset[int] = frozenset()) -> list[list]:
    """The words of the voice with what is written together taken apart ("$800", "16GB", "2h30", "-5%") and the years that
    English says in two halves as one word ("twenty twenty-one" → 2021). years: the ones the graphic names."""
    out: list[list] = []
    for word, start, end in ([str(w[0]), w[1], w[2] if len(w) > 2 else w[1]] for w in words):
        body = word.strip().lstrip("¿¡\"'«“(")
        stripped = body.rstrip(_CLOSERS + EDGE)
        tail = body[len(stripped):]
        sign = stripped[:1] if stripped[:1] in ("-", "−", "+") else ""
        m = _GLUED.fullmatch(stripped[len(sign):])
        if not m or not (sign or m.group(1) or m.group(3) or m.group(4)) or m.group(4) and str(m.group(3)).lower() not in ("h", "m", "min"):
            out.append([word, start, end])
            continue
        money, digits, unit, more, small = m.groups()
        if unit == "s" and digits.endswith("0") and len(digits) > 1:                    # "the 80s", "the 1990s"
            out.append([f"{digits}s".replace("0", "o"), start, end])
            continue
        parts = ["menos"] * (sign in ("-", "−") and bool(sign)) + [digits] + [_MONEY.get(x, x) for x in (unit, money) if x]
        parts += [more, small or "min"] if more else []
        parts[-1] += tail
        out += [[p, start, end] for p in parts]
    return _years(out, years)


def _two_digits(raw: list[str], i: int) -> tuple[int, int] | None:
    """(a number from 10 to 99 said in English from word i on, the word after it)."""
    if i >= len(raw):
        return None
    said = [SPELLED.get(t, 0) if t in _ENGLISH else 0 for t in tokens(raw[i])]
    if len(said) == 2 and said[0] in range(20, 100, 10) and 0 < said[1] < 10:
        return sum(said), i + 1
    if len(said) != 1 or not 10 <= said[0] < 100:
        return None
    after = tokens(raw[i + 1]) if i + 1 < len(raw) and not closed(raw[i]) else []
    if said[0] >= 20 and len(after) == 1 and after[0] in _ENGLISH and 0 < SPELLED[after[0]] < 10:
        return said[0] + SPELLED[after[0]], i + 2
    return said[0], i + 1


_ENGLISH = frozenset("""one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen
    twenty thirty forty fifty sixty seventy eighty ninety""".split())


def _years(words: list[list], years: frozenset[int]) -> list[list]:
    raw, out, i = [str(w[0]) for w in words], [], 0
    while i < len(raw):
        high = tokens(raw[i])
        first = SPELLED[high[0]] if len(high) == 1 and high[0] in _ENGLISH else 0
        low = _two_digits(raw, i + 1) if 11 <= first <= 20 and not closed(raw[i]) else None
        if low and (first >= 17 or first * 100 + low[0] in years):
            tail = raw[low[1] - 1][-1:] if closed(raw[low[1] - 1]) else ""
            out.append([f"{first * 100 + low[0]}{tail}", words[i][1], words[low[1] - 1][2]])
            i = low[1]
            continue
        out.append(words[i])
        i += 1
    return out


def _worth(word: str) -> list[int]:
    return [100 if t == "hundred" else SPELLED[t] for t in tokens(word) if t in SPELLED or t == "hundred"]


def folded(raw: list[str]) -> list[tuple[str, int, int]]:
    """numbers.fold, with two numbers said one after the other kept apart: "dos mil veinte diecinueve" is 2020 and 19."""
    cuts, before = [0], 0                                              # before: the last number word, 0 = none
    for i, word in enumerate(raw):
        worth, parts = _worth(word), tokens(word)
        if parts == ["y"] or parts == ["and"]:
            nxt = _worth(raw[i + 1]) if i + 1 < len(raw) else []
            if before and nxt and not _adds(before, nxt[0]):
                cuts.append(i)
                before = 0
            continue
        if before and worth and worth[0] != 100 and not _adds(before, worth[0]):
            cuts.append(i)
        before = worth[-1] if worth and not closed(word) else 0
    out = []
    for a, b in zip(cuts, [*cuts[1:], len(raw)], strict=True):
        out += [(t, a + i, a + j) for t, i, j in fold(raw[a:b])]
    return out


def _adds(before: int, after: int) -> bool:
    return before % 100 == 0 and after < 100 or before in range(20, 100, 10) and after < 10


# ── the amounts ──────────────────────────────────────────────────────────────
class _Reader:
    def __init__(self, said: list[tuple[str, int, int]], raw: list[str]):
        self.raw, self.words = raw, [plain(w) for w in raw]
        self.at = {a: (k, t, b) for k, (t, a, b) in enumerate(said) if t.startswith(NUMBER_MARK) or t in LONE}
        self.token = {a: k for k, (_, a, _) in reversed(list(enumerate(said)))}

    def open(self, i: int) -> bool:
        """Whether word i goes on with the clause of the one before it."""
        return 0 < i < len(self.raw) and not closed(self.raw[i - 1])

    def word(self, i: int) -> str:
        return self.words[i] if self.open(i) else ""

    def part(self, i: int) -> tuple[float, int]:
        """(0.5, the word after it) for "y media", "and a half" from word i on; (0, i) when it is not there."""
        if self.word(i) in _AND:
            for n in (2, 1):
                share = _PARTS.get(tuple(self.word(j) for j in range(i + 1, i + 1 + n)))
                if share:
                    return share, i + 1 + n
        return 0.0, i

    def decimals(self, i: int) -> tuple[str, int]:
        """("5", the word after it) for "punto cinco" from word i on."""
        if self.word(i) not in _POINT or not self.open(i + 1) or i + 1 not in self.at:
            return "", i
        digits, j = "", i + 1
        while j in self.at and (j == i + 1 or self.open(j) and len(digits) == j - i - 1):
            token = self.at[j][1]
            value = LONE[token] if token in LONE else float(token[1:])
            if value != int(value) or value >= 1000 or digits and value > 9:
                break
            digits += str(int(value))
            j = self.at[j][2] + 1
        return digits, j

    def unit(self, i: int) -> tuple[list[str], int]:
        """(the units written from word i on, the most complete first; the word after the shortest of them)."""
        found: list[tuple[str, int]] = []
        for n in range(1, 5):
            if not self.open(i + n - 1):
                break
            words = [w.strip("¿?¡!.,;:()\"'«»…") for w in self.raw[i:i + n]]
            if self.words[i] in _NOT_UNITS:
                break
            for name in _ALIASES.get(self.words[i], (words[0],)):
                text = " ".join([name, *words[1:]])
                if text and known_unit(f"1 {text}"):
                    found.append((text, n))
        if not found:
            return [], i
        longest, shortest = max(n for _, n in found), min(n for _, n in found)
        whole = longest == shortest or self.words[i + longest - 1] in _LONG          # "20 minutes a day"; not "50 km per hour"
        texts = [t for t, n in found if n == longest or whole and n == shortest]
        return texts, i + (shortest if whole else longest)

    def amounts(self) -> list[Amount]:
        out, i, unsure = [], 0, 0
        while i < len(self.raw):
            before = [self.words[j] if j >= 0 else "" for j in (i - 2, i - 1)]
            if i not in self.at:
                got, i = self.share(i)
                less = before[1] in _MINUS and before[0] not in _LEAST        # "una hora menos media hora"
                other = self.word(i) in ("o", "u", "or") and self.word(i + 1) not in _OR_SO
                if got and not unsure and not less and not other and before[1] not in ("entre", "between", "o", "u", "or"):
                    out.append(got)
                continue
            nxt = self.at[i][2] + 1
            if before[1] in ("entre", "between") or self.word(nxt) in ("o", "u", "or") and self.open(nxt + 1) and nxt + 1 in self.at:
                unsure = 2                                               # "between 20 and 30", "five or ten"
            got, i = self.amount(i)
            clock = before[0] == "a" and before[1] in ("la", "las") or self.word(i) in _CLOCK
            if got and not unsure and not clock:
                out.append(got)
            unsure = max(unsure - 1, 0)
        return out

    def amount(self, i: int) -> tuple[Amount | None, int]:
        """The amount that starts at word i (None: it is not clear) and the word after it."""
        token, name, last = self.at[i]
        value, j = float(LONE[name] if name in LONE else name[1:]), last + 1
        scale = SCALES.get(self.words[last], 1)
        digits, after = self.decimals(j)
        if digits:
            value, j = value + float(f"0.{digits}"), after
            if self.word(j) in SCALES:
                value, j = value * SCALES[self.word(j)], j + 1
        else:
            share, after = self.part(j)
            if share:
                value, j = value + share * scale, after
                if self.word(j) in SCALES:
                    value, j = value * SCALES[self.word(j)], j + 1
        quarters = self.quarter(j) if self.open(j) else j
        if quarters > j and float(value).is_integer() and self.one(quarters)[0]:         # "tres cuartos de hora"
            value, j = value / 4, quarters
        if scale > 1 and self.word(j) in ("de", "of"):                  # "un millón de dólares"
            j += 1
        around = [w for w in (*self.words[max(i - 4, 0):i], *(self.word(k) for k in range(j, min(j + 4, len(self.raw))))) if w]
        negative = i > 0 and self.words[i - 1] in _MINUS and self.open(i) and (i < 2 or self.words[i - 2] not in _LEAST)
        got = Amount(token, -value if negative else value, lone=name in LONE and j == last + 1, down=any(w.startswith(_DOWN) for w in around), last=j - 1)
        units, end = self.unit(j)
        if units:
            joined = self.joined(value, units, end)
            if joined is None:
                return None, self.after(end)
            texts, end = joined
            got.texts = [f"-{t}" if negative else t for t in texts]
            return got, end
        got.other = bool(self.word(j)) and self.word(j) not in _LINKS and j not in self.at
        return got, max(j, i + 1)

    def one(self, i: int) -> tuple[list[str], int]:
        """`unit`, when it is said of one thing: "hora", not "horas"."""
        word = self.word(i)
        single = (word == "mes" or not word.endswith("s")) and (word in _ALIASES or known_unit(f"1 {word}"))
        return self.unit(i) if single else ([], i)

    def quarter(self, i: int) -> int:
        """The word after "cuartos de", "quarter of an" from word i on; i when it is not there."""
        if i >= len(self.words) or self.words[i] not in _QUARTERS or self.word(i + 1) not in ("de", "of"):
            return i
        return i + 2 + (self.word(i + 2) in ("a", "an", "un", "una"))

    def again(self, i: int) -> bool:
        """Whether word i is said twice, as in "día tras día" or "hora a hora": it measures nothing."""
        return bool(self.word(i)) and self.word(i + 1) in ("a", "tras", "by", "after", "por") and self.word(i + 2) == self.word(i)

    def goes_on(self, i: int) -> bool:
        """Whether word i counts something more: "hora y media | docena", not "hora y media | de video"."""
        return bool(self.word(i)) and self.word(i) not in _LINKS and self.word(i) not in _THEN and not self.again(i)

    def share(self, i: int) -> tuple[Amount | None, int]:
        """(the amount said from word i on without a number, the word after it): "media hora", "half a million", "a quarter of an
        hour", "hora y media". None and the next word when there is none."""
        said, nothing = self.words[i], (None, i + 1)
        before = self.words[i - 1] if self.open(i) else ""
        if said in _HALVES:
            j = i + 1 + (said == "half" and self.word(i + 1) in ("a", "an"))
            name = self.word(j)
            if name in SCALES and name != "mil":
                value, j = 0.5 * SCALES[name], j + 1
                j += self.word(j) in ("de", "of")
                texts, end = self.unit(j)
                other = not texts and bool(self.word(j)) and self.word(j) not in _LINKS and j not in self.at
                return Amount(self.token[i], value, [f"{written(value)} {u}" for u in texts], other, last=j - 1), max(end, j)
            noon = name == "dia" and (before in ("a", "al", "del", "el", "hasta", "de") or self.word(j + 1) != "de")
            if noon or self.again(j) or name not in _WHOLES[said] and name not in _ALIASES and not name.endswith(_HALVES[said]):
                return nothing
            value, (texts, end) = 0.5, self.one(j)
        elif said in ("cuarto", "quarter") and (j := self.quarter(i)) > i and (before == "a" or self.word(j) in ("hora", "hour")):
            value, (texts, end) = 0.25, self.one(j)
        elif said in _AND_A_HALF and before not in ("por", "per") and (got := self.part(i + 1))[0]:
            half = _AND_A_HALF[said]
            if self.words[got[1] - 1] != half and (said != "hora" or got[0] != 0.25) or half == "half" and got[1] != i + 4 \
                    or got[0] == 0.25 and self.word(got[1]) == "de" or self.goes_on(got[1]):
                return nothing
            value, texts, end = 1 + got[0], [said], got[1]
        else:
            return nothing
        if not texts:
            return nothing
        if self.part(end)[0] and not self.of_another(self.part(end)[1]):       # "media hora y media": who knows
            return None, self.part(end)[1]
        joined = self.joined(value, texts, end)
        if joined is None:
            return None, self.after(end)
        return Amount(self.token[i], value, joined[0], last=i), joined[1]

    def of_another(self, i: int) -> bool:
        """Whether the "half" or "quarter" just before word i is of what follows it: "veinte minutos y media | hora"."""
        said, name = self.words[i - 1], self.word(i)
        if said in _QUARTERS:
            return name in ("de", "of")
        if said == "half" and self.words[i - 2] != "a" and name in ("a", "an", "the", "of"):
            return True
        return name in _WHOLES.get(said, ()) and not self.again(i)

    def after(self, i: int) -> int:
        """The word after the number that follows word i ("y veinte")."""
        i += self.word(i) in _AND
        return self.at[i][2] + 1 if i in self.at else i

    def joined(self, value: float, units: list[str], i: int) -> tuple[list[str], int] | None:
        """An amount with its unit and the rest of it: "una hora y veinte (minutos)", "dos horas y media", "5 euros con 20".
        None when what follows may be a part of it or not."""
        whole = [f"{written(value)} {u}" for u in units]
        share, after = self.part(i)
        if share and self.of_another(after):                                      # "veinte minutos y media hora" are two…
            if self.words[after - 1] == "half" and self.words[after - 2] == "a":  # …"two hours and a half day trip", who knows
                return None
        elif share:
            return [f"{written(value + share)} {u}" for u in units], after
        size = next((s for n, s in _TIMES.items() if self._is(units[-1], n)), 0)
        q = i + (self.word(i) in (*_AND, "con"))
        if self.word(i) in _AND and (self.word(q) in _VAGUE or self.word(q) in ("a", "un") and self.word(q + 1) in _VAGUE) \
                or size and self.word(i) in _MINUS and (i + 1 in self.at or self.word(i + 1) in ("cuarto", "a", *_HALVES)):      # "dos horas menos cuarto"
            return None
        if not self.open(q) or q not in self.at or not size and self.word(i) != "con":
            return whole, i
        _, name, last = self.at[q]
        more = float(LONE[name] if name in LONE else name[1:])
        if size and self.word(last + 1) in _QUARTERS:                    # "una hora y tres cuartos (de hora)"
            j = self.quarter(last + 1)
            if size == 3600 and more in (1, 3) and (self.word(j) in ("hora", "hour") if j > last + 1 else not self.goes_on(last + 2)):
                return [f"{written(value + more / 4)} {u}" for u in units], j + 1 if j > last + 1 else last + 2
            return whole, i
        smaller, end = self.unit(last + 1)
        if not size:                                                     # money and its cents
            return ([f"{written(value + more / 100)} {u}" for u in units], last + 1) if more < 100 and not smaller else (whole, i)
        if smaller:
            less = next((s for n, s in _TIMES.items() if self._is(smaller[-1], n)), 0)
            return ([f"{written((value * size + more * less) / less)} {smaller[-1]}"], end) if 0 < less < size else (whole, i)
        if name in LONE:                                                 # "una hora y una ducha"
            return whole, i
        follows = self.word(last + 1)
        if size == 1 or more >= 60 or follows and (follows not in _LINKS or last + 1 in self.at):
            return None
        return [f"{written(value * size / 60 + more)} min" if size == 3600 else f"{written(value * 60 + more)} s"], last + 1

    @staticmethod
    def _is(unit: str, name: str) -> bool:
        names = {"hour": ("h", "hr", "hrs", "hour", "hours", "hora", "horas"), "minute": ("min", "mins", "minute", "minutes", "minuto", "minutos"),
                 "second": ("s", "sec", "secs", "seg", "second", "seconds", "segundo", "segundos")}
        return plain(unit) in names[name]


def amounts(said: list[tuple[str, int, int]], raw: list[str]) -> list[Amount]:
    """Every amount of the voice, in order. said: `folded(raw)`."""
    return _Reader(said, raw).amounts()


def in_units(figure: str) -> list[str]:
    """A written figure in the units the engine compares: "12 gigas" → "12 GB", "12 Gbps"."""
    number, _, unit = figure.rpartition(" ")
    return [f"{number} {u}" for u in _ALIASES.get(unit.lower(), (unit,))] if number else [figure]


__all__ = ["Amount", "amounts", "closed", "folded", "in_units", "plain", "split_words", "written"]
