"""A piece of code that becomes another one: which words stay (and travel to their new place), which leave and which are new.

Pure text: the rows and columns; the templates (screens.py, solid_screens.py) put them on the screen.
"""
from __future__ import annotations

import difflib
from collections.abc import Callable
from dataclasses import dataclass

from . import motion

Tokens = Callable[[str], list[tuple[str, str]]]           # a line → its (text, kind) pieces


@dataclass(frozen=True)
class Listing:
    """Lines of code laid out in rows. wrapped: for each line, the (start, end) of its rows; first_row: where each line starts."""
    code: list[str]
    wrapped: list[list[tuple[int, int]]]
    first_row: list[int]
    rows: int


@dataclass(frozen=True)
class Piece:
    """A word (or a sign) of the change. was / now: (row, what is written before it on that row); None = it was not there / it leaves."""
    text: str
    kind: str
    was: tuple[int, str] | None
    now: tuple[int, str] | None


def listing(code: list[str], wrap: Callable[[str], list[tuple[int, int]]]) -> Listing:
    wrapped = [wrap(line) for line in code]
    first, at = [], 0
    for rows in wrapped:
        first.append(at)
        at += len(rows)
    return Listing(code, wrapped, first, at)


def _words(page: Listing, tokens: Tokens, indent: Callable[[str], int]) -> list[tuple[str, str, int, str]]:
    """(text, kind, row, what is before it on the row) of everything that is not a space."""
    out = []
    for line, rows, first in zip(page.code, page.wrapped, page.first_row):
        pieces, at = [], 0
        for text, kind in tokens(line):
            pieces.append((at, text, kind))
            at += len(text)
        for k, (a, b) in enumerate(rows):
            lead = " " * indent(line) if k else ""
            for start, text, kind in pieces:
                lo, hi = max(a, start), min(b, start + len(text))
                if lo < hi and text.strip():
                    out.append((line[lo:hi], kind, first + k, lead + line[a:lo]))
    return out


def pieces(before: Listing, after: Listing, tokens: Tokens, indent: Callable[[str], int]) -> list[Piece]:
    """What happens to every word when `before` becomes `after`. The words keep their order; a lone sign (a bracket, a comma)
    or number does not cross the screen to serve as another one."""
    old, new = _words(before, tokens, indent), _words(after, tokens, indent)
    out: list[Piece] = []
    left, came = set(range(len(old))), set(range(len(new)))
    for i, j, n in difflib.SequenceMatcher(None, [w[0] for w in old], [w[0] for w in new], autojunk=False).get_matching_blocks():
        signs = all(old[i + k][1] in ("other", "number") for k in range(n))
        for k in range(n):
            a, b = old[i + k], new[j + k]
            if signs and a[2] != b[2]:
                continue
            out.append(Piece(b[0], b[1], a[2:], b[2:]))
            left.discard(i + k)
            came.discard(j + k)
    return (out + [Piece(old[i][0], old[i][1], old[i][2:], None) for i in sorted(left)]
            + [Piece(new[j][0], new[j][1], None, new[j][2:]) for j in sorted(came)])


def news(change: list[Piece]) -> list[tuple[int, str, str]]:
    """(row, what is before it, text) of what is new, the words that follow each other on a row in one."""
    out: list[tuple[int, str, str]] = []
    for row, before, text in sorted((*p.now, p.text) for p in change if p.was is None and p.now):
        if out and out[-1][0] == row and not before[len(out[-1][1] + out[-1][2]):].strip() and before.startswith(out[-1][1] + out[-1][2]):
            text, before = before[len(out[-1][1]):] + text, out.pop()[1]
        out.append((row, before, text))
    return out


LEAVES, TRAVEL, COMES = 0.30, (0.16, 0.68), 0.64      # shares of the change: what leaves is gone, the rest travels, what is new comes


def arrived(p: float) -> float:
    """How much of what is new is there at `p` (0-1) of the change."""
    return motion.clamp01((p - COMES) / (1 - COMES))


def at(piece: Piece, p: float) -> tuple[float, float]:
    """Of a piece at `p` (0-1) of the change: (how far it is on its way, how visible it is)."""
    if piece.was and piece.now:
        return motion.ease_in_out(motion.clamp01((p - TRAVEL[0]) / (TRAVEL[1] - TRAVEL[0]))), 1.0
    if piece.was:
        return 0.0, 1 - motion.clamp01(p / LEAVES)
    return 1.0, motion.ease_out(arrived(p))
