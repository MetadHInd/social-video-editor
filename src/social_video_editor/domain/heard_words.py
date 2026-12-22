"""What the transcriber is told, and what is corrected in the words it heard (no I/O).

`transcription.context` (vocabulary Whisper expects), `transcription.vad_pad_ms` (how much sound
the voice filter keeps around speech; other values, also 0, may bring back a first or last word that is lost) and `transcription.replace` (what was
heard → what must be written), read and checked in one place for projects, `sve transcribe` and `sve audio`.
"""
from __future__ import annotations

import re
import unicodedata

from .models import UserError

VAD_PAD_RANGE = (0, 3000)              # ms; null = the voice detector's own (400 in faster-whisper)
REPLACE_HINT = 'write what is heard and what to write instead, e.g. replace: {"acmi flow": "AcmeFlow"}'
_OPENING, _CLOSING = "¿¡\"'«“”‘([{", ".,;:!?…\"'»”’)]}"   # punctuation around a word (never + # % & @)
_ENDS_SENTENCE = tuple(".?!…")
_HYPHENS = "-‐‑"
MIN_WORD = 0.04                        # seconds: the least a word gets when one is split into several
_SPLIT = re.compile(rf"[{_HYPHENS}]+")


def context(t: dict | None) -> str:
    """transcription.context as one prompt; a list of words is joined with commas."""
    value = (t or {}).get("context")
    if value is None:
        return ""
    if isinstance(value, (list, tuple)) and all(isinstance(x, (str, int, float)) for x in value):
        return ", ".join(str(x).strip() for x in value if str(x).strip())
    if not isinstance(value, str):
        raise UserError(f"transcription.context: {value!r} is not text; write the names and words to expect, "
                        'e.g. context: "AcmeFlow, Zentrixa"')
    return value.strip()


def vad_pad_ms(t: dict | None) -> int | None:
    """transcription.vad_pad_ms, checked (None = the voice detector's default)."""
    value = (t or {}).get("vad_pad_ms")
    if value is None:
        return None
    low, high = VAD_PAD_RANGE
    try:
        ms = float(value) if not isinstance(value, bool) else None
    except (TypeError, ValueError):
        ms = None
    if ms is None or not low <= ms <= high:
        raise UserError(f"transcription.vad_pad_ms: {value!r} must be a number of milliseconds from {low} to {high} "
                        "(sound kept before and after speech), or null for the default")
    return int(round(ms))


def replacements(t: dict | None) -> dict[str, str]:
    """transcription.replace, checked: {heard: written}."""
    value = (t or {}).get("replace")
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise UserError(f"transcription.replace: {value!r} is not a list of pairs; {REPLACE_HINT}")
    out = {}
    for heard, written in value.items():
        for side in (heard, written):
            if side is None or isinstance(side, (bool, dict, list)):
                raise UserError(f"transcription.replace: {heard!r}: {written!r} is not text on both sides (put yes, "
                                f"no and similar words between quotes); {REPLACE_HINT}")
        a, b = " ".join(str(heard).split()), " ".join(str(written).split())
        if not _tokens(a) or not b:
            raise UserError(f"transcription.replace: {heard!r}: {written!r} has an empty side; {REPLACE_HINT}")
        out = merge(out, {a: b})
    return out


def merge(base, over):
    """Pairs of two layers (recipe, project, command line): the later one wins when both hear the same,
    also written with another case, accents or hyphens."""
    if not isinstance(base, dict) or not isinstance(over, dict):
        return over
    again = [_tokens(str(k)) for k in over]
    return {**{k: v for k, v in base.items() if _tokens(str(k)) not in again}, **over}


def parse_pairs(items: list[str] | None) -> dict[str, str]:
    """--replace A=B (repeatable) → {A: B}."""
    out = {}
    for item in items or []:
        heard, sep, written = str(item).partition("=")
        if not sep or not heard.strip() or not written.strip():
            raise UserError(f'--replace {item!r}: write HEARD=WRITTEN, e.g. --replace "acmi flow=AcmeFlow"')
        out[heard.strip()] = written.strip()
    return out


def checked(t: dict | None) -> dict:
    """Transcription settings with the three keys checked and normalized (only those present)."""
    out = dict(t or {})
    for key, read in (("context", context), ("vad_pad_ms", vad_pad_ms), ("replace", replacements)):
        if key in out:
            out[key] = read(out)
    return out


def asked_with(t: dict | None) -> dict:
    """The settings that change what is heard: a transcription made with others must be made again."""
    return {"context": context(t), "vad_pad_ms": vad_pad_ms(t)}


# ── replacing ────────────────────────────────────────────────────────────────

def _fold(text: str) -> str:
    """Lower case without accents; ñ is a letter of its own, not an n with an accent."""
    text = unicodedata.normalize("NFC", text).lower()
    return "".join(c if c == "ñ" else "".join(x for x in unicodedata.normalize("NFD", c)
                                             if unicodedata.category(x) != "Mn") for c in text)


def _split_edges(word: str) -> tuple[str, str, str]:
    """(punctuation before, the word, punctuation after)"""
    rest = word.lstrip(_OPENING)
    core = rest.rstrip(_CLOSING)
    return word[:len(word) - len(rest)], core, rest[len(core):]


def _tokens(text: str) -> list[str]:
    """Comparable pieces: split at spaces and hyphens ("X-Ray" = "X" "-Ray" = "x ray")."""
    out = []
    for word in str(text).split():
        out += [p for p in _SPLIT.split(_fold(_split_edges(word)[1])) if p]
    return out


def _glued(word: str) -> bool:
    """A word Whisper cut at a hyphen ("-Ray"): the rest of the word before it."""
    return len(word) > 1 and word[0] in _HYPHENS and word[1].isalnum()


def _match(words: list[dict], pieces: list[list[str]], i: int, wanted: list[str]) -> int | None:
    """The index after the last word when `wanted` is said from word i on, as whole words; else None."""
    if i and _glued(str(words[i]["word"]).strip()):
        return None
    got: list[str] = []
    for j in range(i, len(words)):
        got += pieces[j]
        if not pieces[j] or got != wanted[:len(got)]:
            return None
        if len(got) == len(wanted):
            if j + 1 < len(words) and _glued(str(words[j + 1]["word"]).strip()):
                return None
            return j + 1
        if _split_edges(str(words[j]["word"]).strip())[2].startswith(_ENDS_SENTENCE):
            return None                                     # never across the end of a sentence
    return None


def _shares(length: float, sizes: list[int]) -> list[float]:
    """`length` seconds shared out by size, nobody under MIN_WORD (nor under an equal part, if less)."""
    least = min(MIN_WORD, length / len(sizes))
    small: set[int] = set()
    while True:
        rest = sum(s for i, s in enumerate(sizes) if i not in small)
        left = length - least * len(small)
        parts = [least if i in small else left * s / rest for i, s in enumerate(sizes)]
        more = {i for i, p in enumerate(parts) if i not in small and p < least - 1e-9}
        if not more or len(small) + len(more) == len(sizes):
            return parts if not more else [length / len(sizes)] * len(sizes)
        small |= more


def _rewrite(group: list[dict], text: str) -> list[dict]:
    """The words of `group` written as `text`: one to one they keep their times; otherwise the time from
    the first to the last is shared out by the length of the new words, at least MIN_WORD each (or equal
    parts of a time too short for that). Punctuation around is kept."""
    new = text.split()
    before = _split_edges(str(group[0]["word"]).strip())[0]
    after = _split_edges(str(group[-1]["word"]).strip())[2]
    if before and not new[0].startswith(before):
        new[0] = before + new[0]
    if after and not new[-1].endswith(after):
        new[-1] += after
    if len(new) == len(group):
        return [{**w, "word": n} for w, n in zip(group, new)]
    start = float(group[0]["start"])
    length = max(float(group[-1]["end"]) - start, 0.0)
    parts, t, out = _shares(length, [len(n) for n in new]), 0.0, []
    digits = 3 if length >= 0.002 * len(new) else 6             # whole ms, unless they would be zero
    extra = {"prob": min(w["prob"] for w in group)} if all("prob" in w for w in group) else {}
    for n, part in zip(new, parts):
        a, t = start + t, t + part
        out.append({**group[0], "word": n, "start": round(a, digits), "end": round(start + t, digits), **extra})
    return out


def apply(words: list[dict], replace: dict[str, str]) -> list[dict]:
    """The transcription's words with every replacement made (`words` is not changed).

    Matches whole words, whatever their case and accents, one or several on either side; the longest
    match wins, and what was written is never replaced again."""
    rules = sorted(((_tokens(a), b) for a, b in (replace or {}).items()), key=lambda r: -len(r[0]))
    if not rules:
        return list(words or [])
    words = list(words or [])
    pieces = [_tokens(str(w["word"])) for w in words]
    out, i = [], 0
    while i < len(words):
        for wanted, text in rules:
            end = _match(words, pieces, i, wanted)
            if end is not None:
                out += _rewrite(words[i:end], text)
                i = end
                break
        else:
            out.append(words[i])
            i += 1
    return out
