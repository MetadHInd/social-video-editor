"""How the director goes from one picture to the next: most changes are the plain dissolve; a few of them, where the
words turn, get a transition that says what the turn is (a change of topic, a closer look, a cause and its effect, a
comparison, a return). `script.auto_transitions: false` turns it off.

Rules (choose): a special transition comes after at least GAP_CLEAR plain changes when the words say it plainly, GAP_HINT
when only what is on screen suggests it; never the same special one twice in a row; none in the first second of the
video, nor next to a picture shown for less than SHORT seconds. Between two graphics the plain dissolve is written too:
that way the words of the first fade before the second's come in (changes.py). What is written by hand is kept and counts. The same
plan gives the same transitions.
"""
from __future__ import annotations

from collections.abc import Sequence

from .changes import follows, transition_of
from .cutaways import Cutaway
from .script import tokens
from .transitions import DRAWN

MARK = "_change"            # why the director chose it (kept in the plan; an entry without it was written by hand)
GAP_CLEAR = 3
GAP_HINT = 4
LONGEST = 1.0               # seconds: no transition the director writes takes more
SHORT = 1.6
FIRST = 1.0
PLAIN = "plain"
TOPIC, DETAIL, CAUSE, COMPARISON, BACK = "topic", "detail", "cause", "comparison", "return"
# What a sentence opens with (after "and", "but"…), without accents. OPENS: phrases that say it by themselves.
OPENS = {
    TOPIC: ("ahora hablemos", "ahora vamos con", "hablemos de", "otro tema", "pasemos a", "vamos con el siguiente", "vamos con la siguiente",
            "vamos con otra", "vamos con otro", "cambiando de tema", "en segundo lugar", "en tercer lugar",
            "now lets talk", "now let us talk", "lets talk about", "let us talk about", "next up", "moving on", "on to the next"),
    DETAIL: ("por ejemplo", "en concreto", "mira lo que", "mira como", "veamos como", "veamos que", "veamos por que", "veamos un ejemplo", "vamos a ver como",
             "vamos a ver que", "vamos a ver por que", "for example", "for instance", "lets look", "let us look", "take a look",
             "look at what", "look at how", "zoom in", "heres how", "here is how"),
    CAUSE: ("por eso", "como resultado", "por lo tanto", "por tanto", "debido a", "thats why", "that is why", "this is why",
            "as a result", "because of", "which means"),
    COMPARISON: ("en cambio", "mientras que", "en comparacion", "comparado con", "por el contrario", "al contrario", "compared to",
                 "compared with", "in contrast", "by contrast", "on the other hand"),
    BACK: ("volviendo al tema", "volviendo al principio", "volviendo a lo", "volvamos a lo", "volvamos al", "como decia", "como te decia", "recuerda que",
           "en conclusion", "lets go back to", "let us go back to", "as i said", "to sum up", "in conclusion"),
}
# …and those that open many other sentences ("Next week…", "Second hand…", "So many…", "Al final de la calle…"): they say
# it only when the voice stops right after them, at a comma or a colon
PAUSED = {
    TOPIC: ("otra cosa", "lo siguiente", "siguiente", "segundo", "tercero", "numero dos", "numero tres", "next", "another thing",
            "second", "secondly", "third", "thirdly", "number two", "number three"),
    DETAIL: ("en detalle", "veamos", "mira", "fijate", "por dentro", "mas de cerca", "look", "inside", "up close", "in detail", "specifically"),
    CAUSE: ("por esto", "entonces", "asi que", "resultado", "el resultado", "so", "therefore", "the result", "result"),
    COMPARISON: ("frente a eso", "frente a esto", "instead", "whereas", "meanwhile", "mientras tanto"),
    BACK: ("volviendo", "volvamos", "de vuelta", "recuerda", "en resumen", "al final", "going back", "remember", "in short", "in the end"),
}
LEADS = set("y pero o bueno and but well ok".split())
ORDINALS = set("primero segundo tercero cuarto quinto first second third fourth fifth".split())
COMPARES = ("versus", "options")                                  # graphics that are a comparison by themselves
SPECIAL = {TOPIC: ("crystal", "wipe_circle"), DETAIL: ("through", "wipe_circle"), CAUSE: ("follow", "glide"),
           COMPARISON: ("glide", "wipe_circle"), BACK: ("out_of", "wipe_circle", "glide")}


def meaning(text: str) -> str | None:
    """What a sentence does after the one before it, by how it opens; None: it just goes on."""
    said = [(w, t) for raw in str(text).replace("'", "").replace("’", "").split() for w, t in [("".join(tokens(raw)), raw)] if w]
    while said and said[0][0] in LEADS:
        said = said[1:]
    words = [w for w, _ in said]
    opening = " ".join(words[:5]) + " "
    for kind, opens in OPENS.items():
        if any(opening.startswith(f"{x} ") for x in opens):
            return kind
    stop = next((k for k, (_, raw) in enumerate(said[:4]) if raw.endswith((",", ":"))), None)
    if stop is None:
        return None
    pause, after = " ".join(words[:stop + 1]), words[stop + 1:stop + 2]
    if after and after[0] in ORDINALS:                               # "second, third and fourth": a list, not a turn
        return None
    return next((kind for kind, opens in PAUSED.items() if pause in opens), None)


def clear(cutaways: list[dict]) -> None:
    """Forgets what the director chose before (in place); what is written by hand stays."""
    for c in cutaways:
        for key in str(c.pop(MARK, "") or "").split():
            c.pop(key.partition(":")[0], None)


def choose(cutaways: list[dict], placed: list[Cutaway], sentences: list[dict], fps: int, total: float,
           busy: Sequence[tuple[int, int]] = ()) -> int:
    """Writes `transition` / `transition_out` on the full-frame cutaways of the plan (in place) → how many. placed:
    where they ended up on the video; sentences: the plan's; busy: the frames of the video in which its shots already change
    with a drawn transition."""
    clear(cutaways)
    texts = {int(s["n"]): str(s.get("text") or "") for s in sentences or [] if s.get("n") is not None}
    row = sorted((c for c in placed if not c.overlay), key=lambda c: (c.start, c.index))
    plain, last, count = GAP_HINT, None, 0
    seen: set[int] = set()

    def crossed(t: float, way: int) -> bool:                                       # the shots change where this change would be
        a, b = sorted((t * fps, t * fps + way * LONGEST * fps))
        return any(first < b and end > a for first, end in busy)

    def take(entry: dict, key: str, kinds: tuple[str, ...], why: str, need: int) -> bool:
        nonlocal plain, last, count
        name = next((k for k in kinds if k != last), None)
        if name is None or plain < need:
            return False
        entry[key] = name
        entry[MARK] = f"{entry.get(MARK, '')} {key}:{why}".strip()
        plain, last, count = 0, name, count + 1
        return True

    def written(entry: dict, key: str, index: int) -> bool:
        nonlocal plain, last
        name = transition_of(entry, key, index)
        if name in DRAWN:
            plain, last = 0, name
        elif name:
            plain += 1
        return name is not None

    for k, c in enumerate(row):
        entry = cutaways[c.index]
        before = row[k - 1] if k and follows(row[k - 1], c, fps) else None
        after = row[k + 1] if k + 1 < len(row) else None
        length = c.end - c.start
        open_before = c.start - (row[k - 1].end if k else 0.0)                     # of the main track, before it
        calm = min(length, before.end - before.start if before else open_before) >= SHORT and c.start >= FIRST \
            and not (c.pip or before is not None and before.pip) and (before is not None or not crossed(c.start, 1))
        if c.start > 0.5 / fps and not written(entry, "transition", c.index):
            why, sure = None, False
            if c.sentences and c.sentences[0] not in seen:                          # (a sentence turns once)
                why = meaning(texts.get(c.sentences[0], ""))
                sure = why is not None
            if why is None and before is not None and str(c.spec.get("template")) in COMPARES:
                why = COMPARISON
            done = calm and why is not None and take(entry, "transition", _fits(why, before, c), why, GAP_CLEAR if sure else GAP_HINT)
            plain += not done
            if not done and before is not None and before.kind == c.kind == "graphic":      # the plain dissolve, said: the words
                entry["transition"] = "dissolve"                                            # of the first go before the second's come
                entry[MARK] = f"transition:{PLAIN}"
        if c.sentences:
            seen.update(range(c.sentences[0], c.sentences[1] + 1))
        if (after is None or not follows(c, after, fps)) and c.end < total - 0.5 / fps and not written(entry, "transition_out", c.index):
            n = c.sentences[1] + 1 if c.sentences and not entry.get("seconds") else None                         # what is said when the presenter comes back
            why = meaning(texts.get(n, "")) if n is not None and n not in seen else None
            free = (after.start if after else total) - c.end
            done = why in (TOPIC, BACK) and min(length, free) >= SHORT and not c.pip and not crossed(c.end, -1) and take(
                entry, "transition_out", tuple(x for x in SPECIAL[why] if x != "out_of"), why, GAP_CLEAR)
            if done:
                seen.add(n)
            plain += not done
    return count


def _fits(why: str, before: Cutaway | None, c: Cutaway) -> tuple[str, ...]:
    """The transitions of a meaning that have what they need: a screen to go into or out of, a graphic to leave."""
    def screen(x: Cutaway | None) -> bool:
        return x is not None and x.kind == "graphic" and bool(x.spec.get("image"))
    ready = {"through": screen(before), "out_of": screen(c), "follow": before is not None and before.kind == c.kind == "graphic"}
    return tuple(name for name in SPECIAL[why] if ready.get(name, True))
