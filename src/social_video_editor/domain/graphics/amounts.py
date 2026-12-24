"""Amounts written by a person ("$1,200", "12,50 €", "-$50", "1.5M") read exactly or not at all.

number() (spec.py) takes the first number of a text, which is enough for a figure shown as it was written. What adds
values up or counts to one of them needs the whole value: a total that is wrong is worse than no total. So what can be
read in two ways, holds more than one number or is in another unit is an error that says how to write it.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..models import PlanError
from .spec import format_number, spoken

_GROUPS = " \u00a0\u202f'’"                              # what may stand between groups of three figures besides . and ,
_FIGURES = re.compile(rf"[0-9]+(?:[{_GROUPS}][0-9]{{3}}(?![0-9])|[.,][0-9]+)*")
_MINUS = "-−–"


@dataclass(frozen=True)
class Amount:
    before: str = ""          # what is written before the number ("$")
    value: float = 0.0
    after: str = ""           # and after it (" kg", "%")
    decimals: int = 0

    @property
    def unit(self) -> str:
        """The unit, whichever side it is written on: "$" in "$5" and in "5 $"."""
        unit = "".join((self.before + self.after).split()).replace("K", "k")      # (M and m stay apart: millions, meters)
        return unit[:-1] if len(unit) > 3 and unit[-1] == "s" else unit             # day, days

    def written(self, value: float, language: str, decimals: int | None = None) -> str:
        """Another value in the way this one is written: "-$1,250"."""
        places = self.decimals if decimals is None else decimals
        shown = format_number(abs(value), language, places)
        minus = "-" if value < 0 and any(c in "123456789" for c in shown) else ""
        return f"{minus}{self.before}{shown}{self.after}"


def _wrong(where: str, text: str, why: str) -> PlanError:
    return PlanError(f"{where}: '{text}' {why}")


def _figures(text: str, whole: str, language: str, where: str) -> tuple[float, int]:
    """(value, decimals) of a run of figures with its separators."""
    plain = re.sub(rf"[{_GROUPS}]", "", text)
    marks = [c for c in plain if c in ".,"]
    grouped = len(plain) != len(text)
    if grouped and len(re.split(rf"[{_GROUPS}]", text)[0]) > 3:
        raise _wrong(where, whole, "is not a number that can be read: the thousands go in groups of three")
    thousands, point = ("." if spoken(language) == "es" else ","), None
    if len(set(marks)) == 2:
        point = marks[-1]                                # 1.250,50 and 1,250.50: the last one is the decimal one
    elif len(marks) == 1:
        head, tail = re.split(r"[.,]", plain)
        if grouped or len(tail) != 3 or len(head) > 3 or head.startswith("0"):
            point = marks[0]                             # 12,50 · 2.5 · 0.125 · 1250.125: it cannot be thousands
        elif marks[0] != thousands:
            other = format_number(float(head + tail), language)
            short = tail.rstrip("0") or "0"
            short += "0" if len(short) == 3 else ""
            raise _wrong(where, whole, f"can be read in two ways: write {head}{tail} or {other} for thousands, or {head}{marks[0]}{short} for decimals")
    head, tail = plain.rpartition(point)[::2] if point else (plain, "")
    if point and head.count(point):
        raise _wrong(where, whole, "is not a number that can be read (two decimal marks)")
    groups = re.split(r"[.,]", head)
    if len(groups) > 1 and (len(groups[0]) > 3 or any(len(g) != 3 for g in groups[1:])):
        raise _wrong(where, whole, "is not a number that can be read: the thousands go in groups of three")
    return float("".join(groups) + "." + (tail or "0")), len(tail)


def read_amount(value, language: str, where: str) -> Amount:
    """The amount in a text or a plain number. where: the start of the error ("Graphic 'pile'")."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        v = float(value) if abs(value) < 1e300 else math.inf
        if not math.isfinite(v):
            raise _wrong(where, str(value), "is not a number that can be shown")
        return Amount("", v, "", len(f"{v:.6f}".rstrip("0").partition(".")[2]))
    text = str(value).strip()
    found = list(_FIGURES.finditer(text))
    if not found:
        raise _wrong(where, text, "has no number")
    if len(found) > 1:
        raise _wrong(where, text, "has more than one number: write only one")
    m = found[0]
    if re.search(r"(?:^|[^A-Za-z/])[.,]$", text[:m.start()]):
        raise _wrong(where, text, f"starts with its decimals: write 0{text[m.start() - 1:]}")
    v, places = _figures(m.group(), text, language, where)
    before, after = text[:m.start()], text[m.end():]
    if before.count("(") and after.count(")") and not before.replace("(", "").strip(" $€£¥"):
        raise _wrong(where, text, f"can be read as a negative amount: write -{before.replace('(', '').strip()}{m.group()} or take the brackets away")
    lead, sign = before.lstrip(), 1.0
    if lead[:1] and lead[0] in _MINUS + "+":             # -$50
        sign, before = (1.0 if lead[0] == "+" else -1.0), lead[1:].lstrip()
    elif before.rstrip()[-1:] and before.rstrip()[-1] in _MINUS + "+":       # $-50
        head, mark = before.rstrip()[:-1], before.rstrip()[-1]
        if head[-1:].isalnum():
            raise _wrong(where, text, "can be read as a negative number or as a dash: write the sign first (-50) or take it away")
        sign, before = (1.0 if mark == "+" else -1.0), head
    if any(c in _MINUS + "+" for c in before) or after.strip()[:1] and after.strip()[0] in _MINUS + "+":
        raise _wrong(where, text, "has a sign that cannot be read: write it first (-50)")
    return Amount(before, sign * v, after, places)


def same_unit(amounts: list[Amount], texts: list[str], where: str) -> None:
    """PlanError when they cannot be added up as they are written."""
    for a, text in zip(amounts, texts):
        if a.unit != amounts[0].unit:
            raise PlanError(f"{where}: '{texts[0]}' and '{text}' are not in the same unit, so they cannot be added up: write them in the same one, "
                            "or write the total yourself")
