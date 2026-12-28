"""Splits text into visible units: single characters or whole emoji.

A composed emoji counts as ONE unit, so the typewriter effect never shows half an emoji:
ZWJ sequences (👩‍👩‍👧), variation selector (❤️), skin tones (👍🏽), flags (🇲🇽), keycaps (1️⃣) and
tag sequences (subdivision flags).
"""
from __future__ import annotations

import re
import unicodedata

_VS15, _VS16, _ZWJ = "\ufe0e", "\ufe0f", "\u200d"
_RI = "\U0001F1E6-\U0001F1FF"                 # regional indicators (flags are pairs)
_MOD = "\U0001F3FB-\U0001F3FF"                # skin tone modifiers
_TAGS = "\U000E0020-\U000E007F"               # tag sequences (🏴 subdivision flags)
_BASE = "\U0001F000-\U0001F1E5\U0001F200-\U0001F3FA\U0001F400-\U0001FAFF☀-➿⬀-⯿⌀-⏿"
_SIGNS = "©®‼⁉™ℹ↔-↙↩↪Ⓜ▪▫▶◀◻-◾⤴⤵〰〽㊗㊙"            # letters and signs of a text, and pictures only when VS16 says so
_ELEMENT = f"(?:[{_BASE}]{_VS16}?|[{_SIGNS}]{_VS16}|[◽◾])[{_MOD}]?[{_TAGS}]*"
_KEYCAP = f"[0-9#*]{_VS16}?\u20e3"
EMOJI = (f"{_KEYCAP}|[{_RI}]{{2}}|{_ELEMENT}(?:{_ZWJ}{_ELEMENT})*|[{_RI}{_MOD}]")          # (a pattern for others too)
_EMOJI = re.compile(EMOJI)
# the ones below U+1F000 that are pictures by themselves; the rest (✓ ★ ☀ ❤) are letters unless VS16 follows
_PICTURES = frozenset("⌚⌛⏩⏪⏫⏬⏰⏳◽◾☔☕♈♉♊♋♌♍♎♏♐♑♒♓♿⚓⚡⚪⚫⚽⚾⛄⛅⛎⛔⛪⛲⛳⛵⛺⛽✅✊✋✨❌❎❓❔❕❗➕➖➗➰➿⬛⬜⭐⭕")


def units(text: str) -> list[str]:
    """Visible units: single characters or complete emoji."""
    out, i = [], 0
    for m in _EMOJI.finditer(text):
        out += list(text[i:m.start()])
        out.append(m.group())
        i = m.end()
    out += list(text[i:])
    return [u for u in out if u not in (_VS16, _ZWJ)]


def is_emoji(u: str) -> bool:
    return bool(_EMOJI.fullmatch(u))


def is_picture(u: str) -> bool:
    """Whether a unit is a small picture in color, and not a sign of the font (✓ ★ →)."""
    return is_emoji(u) and (len(u) > 1 or u >= "\U0001F000" or u in _PICTURES)


def pieces(text: str) -> list[tuple[str, bool]]:
    """(unit, whether it is a picture) of a line. VS15 after an emoji asks for the sign of the font."""
    out: list[tuple[str, bool]] = []
    for u in units(text):
        if u != _VS15:
            out.append((u, is_picture(u)))
        elif out:
            out[-1] = (out[-1][0], False)
    return out


def scalars(u: str) -> list[str]:
    """The characters of an emoji that have a drawing of their own (not what joins or changes them)."""
    return [c for c in u if c not in (_VS15, _VS16, _ZWJ, "\u20e3") and not "\U000E0020" <= c <= "\U000E007F"]


def as_letters(u: str) -> str:
    """How an emoji is written with letters: a flag with its two (🇲🇽 → MX), a keycap with its sign (1️⃣ → 1); "" for any other."""
    if u[0].isascii():
        return u[0]
    codes = [ord(c) - 0x1F1E6 for c in u]
    return "".join(chr(65 + c) for c in codes) if len(codes) == 2 and all(0 <= c < 26 for c in codes) else ""


def whole(text: str, n: int) -> int:
    """`n`, or less when the first `n` characters would end with part of an emoji."""
    if text.isascii():
        return n
    return next((m.start() for m in _EMOJI.finditer(text) if m.start() < n < m.end()), n)


def columns(text: str) -> int:
    """How many columns of a monospaced font a text takes: two for a picture or a wide (CJK) letter."""
    if text.isascii():
        return len(text)
    return sum(2 if picture or unicodedata.east_asian_width(u[0]) in "WF" else len(u) for u, picture in pieces(text))


def reach(text: str, start: int, width: int) -> int:
    """The end of what fits in `width` columns from `start` on (at least one unit)."""
    if text.isascii():
        return start + width
    end, taken = start, 0
    while end < len(text):
        m = _EMOJI.match(text, end)
        u = m.group() if m else text[end]
        taken += columns(u)
        if taken > width and end > start:
            break
        end += len(u)
    return end


def clean(text: str) -> str:
    """Collapses whitespace."""
    return re.sub(r"\s+", " ", text).strip()
