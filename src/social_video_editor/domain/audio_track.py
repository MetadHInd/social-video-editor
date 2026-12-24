"""`sve audio`, the pure parts: the files a person writes for it (music sections, sound effects, accents)
read and checked, and the sentences the composer follows (from the voice's transcription, or from a script
aligned to it). No I/O: the use case (application/audio_track.py) reads the files and hands the data here.

Every time here is in seconds of the VIDEO, except where a function says "voice seconds" (the recording
alone, before it is placed at its offset).
"""
from __future__ import annotations

from collections.abc import Callable

from .compose import KINDS
from .models import UserError

SFX_NAMES = ("whoosh", "pop", "flash", "keystroke", "shutter")
SECTIONS_HINT = 'a list like [{"kind": "intro", "start": 0, "end": 6}, {"kind": "chorus", "start": 6, "end": 20}]'
EFFECTS_HINT = 'a list like [["whoosh", 1.2, -11], ["pop", 4.0]] (name, second, optional gain in dB)'
SENTENCE_END = ".?!…"
CLOSING = "\"'»”’)]"
LETTERS_PER_SECOND = 14.0   # speaking pace (about 160 words a minute)
BREATH_LETTERS = 5          # the pause after a sentence, in letters
SENTENCE_GAP = 1.2          # a pause this long ends a sentence even without a full stop


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def parse_sections(data, total: float, where: str = "the sections file",
                   of: str = "the video") -> list[dict]:
    """[{"kind", "start", "end"}] → music sections covering [0, total] in time order. Kinds:
    domain.compose.KINDS (intro, verse, chorus, break, suspense, outro, silence). Gaps between sections (and before
    the first / after the last) become silence; sections past the end of the video are dropped and the
    last one is cut at `total`. Anything malformed → UserError saying what to fix."""
    total = float(total)
    if not isinstance(data, list) or not data:
        raise UserError(f"{where} must be {SECTIONS_HINT}")
    items = []
    for i, s in enumerate(data, 1):
        if not isinstance(s, dict):
            raise UserError(f"{where}: section {i} is not an object; write {SECTIONS_HINT}")
        kind = str(s.get("kind", "")).strip().lower()
        if kind not in KINDS:
            raise UserError(f"{where}: section {i} has kind {s.get('kind')!r}; use one of: {', '.join(KINDS)}")
        start, end = _number(s.get("start")), _number(s.get("end"))
        if start is None or end is None:
            raise UserError(f"{where}: section {i} ({kind}) needs \"start\" and \"end\" in seconds (numbers)")
        if start < 0 or end <= start:
            raise UserError(f"{where}: section {i} ({kind}) goes from {start:g} to {end:g} s; it must start at 0 "
                            "or later and end after it starts")
        items.append((start, end, kind))
    items.sort()
    for (a0, b0, k0), (a1, _, k1) in zip(items, items[1:]):
        if a1 < b0 - 1e-3:
            raise UserError(f"{where}: {k0} ({a0:g}–{b0:g} s) and {k1} (from {a1:g} s) overlap; "
                            "a section must start where the previous one ends or later")
    items = [(a, min(b, total), k) for a, b, k in items if a < total - 1e-3]
    if not items:
        raise UserError(f"{where}: every section starts after the end of {of} ({total:.1f} s)")
    out: list[dict] = []
    pos = 0.0
    for a, b, k in items:
        if a > pos + 1e-3:
            out.append({"kind": "silence", "start": round(pos, 4), "end": round(a, 4), "why": "a gap in " + where})
        out.append({"kind": k, "start": round(max(a, pos), 4), "end": round(b, 4), "why": where})
        pos = b
    if pos < total - 1e-3:
        out.append({"kind": "silence", "start": round(pos, 4), "end": round(total, 4), "why": "after " + where})
    return out


def parse_effects(data, total: float, default_gain_db: float = -12.0,
                  where: str = "the effects file") -> list[tuple[str, float, float]]:
    """[[name, second, gain dB], …] (gain optional: `default_gain_db`) → events for SoundEffects.mix_track.
    Names: SFX_NAMES; the second must fall inside the video. Anything else → UserError saying what to fix."""
    total = float(total)
    if not isinstance(data, list):
        raise UserError(f"{where} must be {EFFECTS_HINT}")
    events = []
    for i, e in enumerate(data, 1):
        if not isinstance(e, (list, tuple)) or len(e) not in (2, 3):
            raise UserError(f"{where}: effect {i} is {e!r}; write {EFFECTS_HINT}")
        name = str(e[0]).strip().lower()
        if name not in SFX_NAMES:
            raise UserError(f"{where}: effect {i} is called {e[0]!r}; use one of: {', '.join(SFX_NAMES)}")
        t = _number(e[1])
        if t is None or not 0 <= t < total:
            raise UserError(f"{where}: effect {i} ({name}) is at {e[1]!r} s; it must be a second inside the video "
                            f"(0 to {total:.1f})")
        gain = _number(e[2]) if len(e) == 3 else float(default_gain_db)
        if gain is None:
            raise UserError(f"{where}: effect {i} ({name}) has gain {e[2]!r}; write a number of dB (e.g. -11)")
        events.append((name, round(t, 4), gain))
    return events


def parse_accents(text: str | None, total: float, of: str = "the video") -> list[float]:
    """"7.2,24.3" → [7.2, 24.3] (seconds inside `of`, sorted); UserError for anything else."""
    if not text or not str(text).strip():
        return []
    out = []
    for part in str(text).replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            t = float(part)
        except ValueError:
            raise UserError(f"--accents: {part!r} is not a second; write them like 7.2,24.3") from None
        if not 0 <= t < float(total):
            raise UserError(f"--accents: {t:g} s is outside {of} (0 to {float(total):.1f} s)")
        out.append(round(t, 4))
    return sorted(out)


def script_sentences(text: str, split: Callable[[str], list[str]]) -> list[str]:
    """The script's sentences numbered exactly as compose.arc_marks numbers them (comment lines, cue lines
    and blank lines skipped; each line split with the script's own splitter)."""
    out = []
    for raw in str(text).splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or (line.startswith("[") and line.endswith("]")):
            continue
        out.extend(split(line))
    return out


def _spoken_letters(text: str) -> float:
    """How long a sentence takes to say, in letters: its letters and digits plus a short breath after it."""
    return sum(c.isalnum() for c in text) + BREATH_LETTERS


def reading_seconds(sentences: list[str]) -> float:
    """The time it takes to read the sentences aloud (an estimate)."""
    return round(sum(map(_spoken_letters, sentences)) / LETTERS_PER_SECOND, 1)


def spread_sentences(sentences: list[str], total: float) -> list[dict]:
    """A script with no voice yet: its sentences one after another over `total` seconds, each as long as its
    text asks for → [{"n", "start", "end", "text"}]."""
    whole, done, out = sum(map(_spoken_letters, sentences)), 0.0, []
    for n, text in enumerate(sentences):
        start, done = float(total) * done / whole, done + _spoken_letters(text)
        out.append({"n": n, "start": round(start, 4), "end": round(float(total) * done / whole, 4), "text": text})
    return out


def transcript_sentences(words: list[dict]) -> list[dict]:
    """A transcription's words → sentences [{"n", "start", "end", "text"}] (voice seconds): a sentence ends
    on a word ending in . ? ! … (before closing quotes) or before a pause of SENTENCE_GAP seconds."""
    ordered = sorted((w for w in words or [] if str(w.get("word", "")).strip()), key=lambda w: float(w["start"]))
    groups: list[list[dict]] = []
    current: list[dict] = []
    for i, w in enumerate(ordered):
        current.append(w)
        word = str(w["word"]).strip().rstrip(CLOSING)
        nxt = ordered[i + 1] if i + 1 < len(ordered) else None
        if word[-1:] in tuple(SENTENCE_END) or nxt is None or float(nxt["start"]) - float(w["end"]) >= SENTENCE_GAP:
            groups.append(current)
            current = []
    return [{"n": n, "start": round(float(g[0]["start"]), 4), "end": round(float(g[-1]["end"]), 4),
             "text": " ".join(str(w["word"]).strip() for w in g)} for n, g in enumerate(groups)]


def aligned_sentences(sentences: list[str], matches: list[dict | None]) -> list[dict]:
    """The script's sentences found in the voice (domain.script_align.align, one match or None per
    sentence) → [{"n" (script sentence number), "start" (its first word), "end", "text"}] (voice seconds);
    the ones that were not said are left out."""
    out = []
    for n, (text, m) in enumerate(zip(sentences, matches)):
        if not m:
            continue
        timed = [w for w in m.get("words") or [] if len(w) >= 3 and w[1] is not None]
        start = float(timed[0][1]) if timed else float(m["start"])
        out.append({"n": n, "start": round(start, 4), "end": round(float(m["end"]), 4), "text": text})
    return sorted(out, key=lambda s: s["start"])


def shifted(sentences: list[dict], offset: float, total: float) -> list[dict]:
    """Sentences in voice seconds → video seconds (the voice starts at `offset`); the ones that start after
    the end of the video are dropped and the last end is cut at `total`."""
    out = []
    for s in sentences:
        a = float(s["start"]) + float(offset)
        if a >= float(total):
            continue
        out.append({**s, "start": round(a, 4), "end": round(min(float(s["end"]) + float(offset), float(total)), 4)})
    return out
