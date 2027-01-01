"""The `edit` recipe: a whole video cut to one song, from a folder of photos and a few clips (pure logic).

The song decides everything. Its part is the one around the drop; each bar before the drop belongs to the day
until the song goes quiet (the sunset), and from the drop on it is night. Each part has its own look and its
own pattern of montage shots (domain/montage.py); the photos go to the part whose light they have, the ones
shown least first, so a big album is used whole before any photo comes back.
"""
from __future__ import annotations

import math
import re
from datetime import datetime

from .models import PlanError
from .montage import change_times

BAR = 4                                # beats
SETTINGS = {"length": 58.0, "drop_at": 0.5, "words": "auto", "places": True, "place_km": 20.0, "use_3d": True, "favorites": []}
QUIET_DB = 2.5                         # a bar this much under the usual level after the drop is quiet
MIN_SUNSET, MAX_SUNSET = 2, 0.6        # bars, and share of the bars before the drop
MIN_TALL = 1.15                        # height over width of a cut-out that can hold a vertical frame
SAME_MOMENT = 90.0                     # seconds: cut-outs taken closer than this may be the same subject
MOODS = ("day", "sunset", "neon")
BEFORE_BEAT = 0.002
SAME_VISIT = 600.0                      # …and in the same place, closer than this
LEAD = 0.05                            # a word starts to come in this much before it is sung: it is whole when it sounds
WORD_STAYS = 1.3
WORD_MOODS = {                         # what is said → the light of the photo behind it
    "neon": ("night", "nights", "dark", "moon", "stars", "shine", "shining", "light", "lights", "glow", "neon", "fire",
             "noche", "noches", "luna", "estrellas", "brilla", "brillar", "luz", "luces", "fuego", "oscuridad"),
    "sunset": ("begins", "begin", "sunset", "evening", "dusk", "empieza", "comienza", "atardecer", "ocaso"),
    "day": ("day", "sun", "morning", "summer", "sky", "sea", "beach", "día", "sol", "mañana", "verano", "cielo", "mar", "playa"),
}
SHORT_WORDS = 4                        # letters: shorter words of the title are not worth a whole frame

# What each part is made of: (style, beats, photos per beat), over and over until it is full. Behind a cut-out a photo
# has a whole beat: it comes in out of focus on it and is a print halfway. `first` and `last` are fixed.
PATTERNS = {
    "day": {"first": [("silhouette", 8, [1, 1])], "loop": [("place", 4, [1, 1])], "last": []},
    "sunset": {"first": [], "loop": [("clip", 4, None), ("silhouette", 4, [1, 1]), ("depth", 4, None), ("burst", 4, [1, 1])],
               "last": [("silhouette", 8, [1, 1])]},
    "neon": {"first": [("tunnel", 8, None)],
             "loop": [("silhouette", 8, [1, 1]), ("clip", 4, None), ("burst", 4, [2, 2]), ("depth", 4, None),
                      ("silhouette", 4, [1, 1]), ("clip", 4, None), ("tunnel", 8, None), ("burst", 4, [2, 4])],
             "last": [("wheel", 8, None)]},
}
# The name of a place is a small sign, so nobody takes it for a word of the song; at the top, clear of faces and of the words.
PLACE_STYLE = {"size": 54, "y": 0.06, "background": "#00000066", "color": "#FFFFFF", "animation": "pop"}
PHOTOS_3D = {"tunnel": 72, "wheel": 12}


def settings(cfg: dict) -> dict:
    """The `edit` settings with their defaults ({} or None: this is not an edit)."""
    e = cfg.get("edit")
    if not e or (isinstance(e, dict) and e.get("enabled") is False):
        return {}
    e = e if isinstance(e, dict) else {}
    if unknown := set(e) - set(SETTINGS) - {"enabled"}:
        raise PlanError(f"edit: unknown setting {', '.join(sorted(unknown))}. Options: {', '.join(SETTINGS)}")
    s = {**SETTINGS, **{k: v for k, v in e.items() if v is not None}}
    if not 5 <= float(s["length"]) <= 600 or not 0 <= float(s["drop_at"]) <= 1:
        raise PlanError("edit: 'length' goes from 5 to 600 seconds and 'drop_at' from 0 to 1 (share of the video)")
    return s


def favorite_of(path: str, favorites: list) -> dict | None:
    """The entry of `favorites` a photo belongs to: {"photo": its name, "as"?, "mood"?, "place"?, "focus"?, "at": "end"?,
    "behind": [names]? (what a silhouette has at its back), "group"? (the ones of a group are shown together), "order"}."""
    name = re.split(r"[\\/]", path)[-1].lower()
    for k, f in enumerate(favorites):
        f = f if isinstance(f, dict) else {"photo": f}
        want = str(f.get("photo") or "").lower()
        if want and name in (want, *(f"{want}{x}" for x in (".jpg", ".jpeg", ".heic", ".heif", ".png"))):
            return {**f, "order": k}
    return None


def _favorite_style(p: dict, min_score: float) -> str:
    if p["favorite"].get("group"):
        return "burst"
    return p["favorite"].get("as") or ("silhouette" if p["score"] >= min_score and p["tall"] >= MIN_TALL else "depth")


def section(song: dict, s: dict) -> dict:
    """{"start", "bar" (seconds), "before", "after" (bars)}: whole bars, the drop on the first beat of one.

    It starts a hair before a beat of the song, never after it: the cuts are counted from the first beat of the
    video, and one beat lost there would move every picture away from its word."""
    bar = float(song["interval"]) * BAR
    drop, end = float(song["drop"]), float(song["duration"])
    bars = int(float(s["length"]) / bar + 1e-6)
    room_before, room_after = int((drop + 0.02) / bar), int((end - drop) / bar)
    if bars < 4 or room_after < 2:
        raise PlanError("edit: the song is too short after its drop for an edit (try a longer 'length')")
    before = min(math.ceil(bars * float(s["drop_at"])), room_before)
    after = min(bars - before, room_after)
    before = min(bars - after, room_before)
    while before > max(bars // 4, 2) and _in_a_line(song.get("words") or [], drop - before * bar):
        before -= 1                                              # never in the middle of a line that is being sung
    start = drop - before * bar
    near = min(song.get("beats") or [start], key=lambda b: abs(b - start))
    start = near if abs(near - start) < bar / (2 * BAR) else start
    return {"start": round(max(start - BEFORE_BEAT, 0.0), 4), "bar": bar, "before": before, "after": after}


def _in_a_line(words: list[dict], at: float) -> bool:
    return any(-0.55 < float(w["at"]) - at < 0.3 for w in words)


def moods(part: dict, levels: dict | None) -> list[tuple[str, int]]:
    """[(mood, bars)]: the quiet bars right before the drop are the sunset, the ones before them the day."""
    n, quiet = part["before"], 0
    if n and levels:
        step, db = float(levels["step"]), levels["db"]

        def level(k: int) -> float:
            a = part["start"] + k * part["bar"]
            x = db[int(a / step): int((a + part["bar"]) / step)]
            return 10 * math.log10(sum(10 ** (v / 10) for v in x) / len(x)) if x else -60.0

        loud = sorted(level(n + k) for k in range(part["after"]))[part["after"] // 2] - QUIET_DB
        while quiet < n and level(n - 1 - quiet) < loud:
            quiet += 1
    if n:
        quiet = max(min(quiet or round(n / 3), int(n * MAX_SUNSET)), min(MIN_SUNSET, n))
    return [(m, b) for m, b in (("day", n - quiet), ("sunset", quiet), ("neon", part["after"])) if b]


def mood_of(light: float, warmth: float, taken: str | None) -> str:
    """The part a picture belongs to, from its mean light (0–1), its warmth (red − blue, −1…1) and the hour."""
    hour = None
    if taken:
        try:
            d = datetime.fromisoformat(taken)
            hour = d.hour + d.minute / 60
        except ValueError:
            pass
    if hour is not None and (hour >= 18.4 or hour < 5.2):
        return "neon"
    if light < 0.24:
        return "neon"
    if hour is not None and (hour >= 16.8 or hour < 6.5):
        return "sunset"
    return "sunset" if hour is None and warmth > 0.18 and light < 0.55 else "day"


def mood_of_word(text: str) -> str | None:
    """The light a word asks for: the picture under it has to say the same."""
    return next((m for m, words in WORD_MOODS.items() if text.lower() in words), None)


def asked_moods(shot: dict, dur: float, beats: list[float]) -> list[str | None]:
    """For each photo of a silhouette or burst, the light asked by the word on screen when it comes in."""
    out = []
    for t in change_times(dur, beats, shot["rate"] if isinstance(shot["rate"], list) else [shot["rate"]] * 2):
        on = [w for w in shot.get("words", []) if w["at"] - 0.12 <= t < w["end"] - 0.05]
        out.append(mood_of_word(on[-1]["text"]) if on else None)
    return out


def title_words(title: str, sung: list[dict]) -> list[dict]:
    """[{"text", "at"}] — the words of the song's title, each time they are sung."""
    wanted = {w for w in re.findall(r"[^\W\d_]+", title.lower()) if len(w) > SHORT_WORDS}
    out: list[dict] = []
    for w in sung:
        plain = "".join(re.findall(r"[^\W\d_]+", str(w["word"]).lower()))
        if plain in wanted and not (out and out[-1]["text"] == plain.upper() and w["start"] - out[-1]["at"] < 0.5):
            out.append({"text": plain.upper(), "at": round(float(w["start"]), 3)})
    return out


class _Pool:
    """Photos handed out the least shown first, spread over the album so neighbours are not alike."""

    def __init__(self, photos: list[dict]):
        self.photos = photos
        self.uses = {p["path"]: 0 for p in photos}
        self._spread = {p["path"]: (i * 0.6180339887) % 1.0 for i, p in enumerate(photos)}

    def take(self, n: int, *wanted, skip: str | None = None) -> list[str]:
        """n photos: first those that pass every test of `wanted`, then those that pass all but the last one, …"""
        def rank(p: dict) -> int:
            for k in range(len(wanted), 0, -1):
                if all(t(p) for t in wanted[:k]):
                    return len(wanted) - k
            return len(wanted)

        ranked = [(rank(p), self.uses[p["path"]], self._spread[p["path"]], p["path"]) for p in self.photos if p["path"] != skip]
        best = [r for r in ranked if r[0] <= (0 if sum(r[0] == 0 for r in ranked) >= min(n, 4) else 1)] or ranked
        chosen = [r[3] for r in sorted(best, key=lambda r: (r[1], r[0], r[2]))[:n]]
        for p in chosen:
            self.uses[p] += 1
        return chosen


def _slots(mood: str, beats: int, closing: bool = False) -> list[tuple]:
    """The pattern of a part, filled to exactly `beats`."""
    pattern = PATTERNS[mood]
    first, last = list(pattern["first"]), list(pattern["last"])
    if closing:                                                # a photo to end with: the wheel makes room for it
        last = [(x, n // 2, r) for x, n, r in last] + [("closing", 8, [1, 2])]
    while first and sum(x[1] for x in first + last) > beats:
        first.pop()
    while last and sum(x[1] for x in first + last) > beats:
        last.pop(0)
    left, out, k = beats - sum(x[1] for x in first + last), [], 0
    while left > 0:
        style, n, rate = pattern["loop"][k % len(pattern["loop"])]
        out.append((style, min(n, left), rate))
        left -= min(n, left)
        k += 1
    return first + out + last


def build_edit(photos: list[dict], clips: list[dict], song: dict, s: dict, min_score: float) -> dict:
    """The plan of the whole video.

    photos: {"path", "taken", "score", "tall", "mood", "place", "favorite" (favorite_of or None)}; clips: {"source", "mood", "best": [second, …] best first,
    "duration"}; song: {"interval", "drop", "duration", "levels", "words": [{"text", "at"}] in seconds of the song}."""
    if not photos:
        raise PlanError("edit: there are no photos in the sources")
    part = section(song, s)
    beat = part["bar"] / BAR
    heard = [w for w in song.get("words") or [] if float(w["at"]) >= part["start"]]
    pool, used_cuts, used_clips, on_screen = _Pool(photos), [], [], []
    places = _route(photos) if s["places"] else []
    where = {p["path"]: p["place"] for p in photos}
    said = {p["path"]: p.get("caption") for p in photos}
    shots, names, t = [], [], 0.0

    waiting = sorted((p for p in photos if p.get("favorite")), key=lambda p: p["favorite"]["order"])

    closing = next((p for p in waiting if p["favorite"].get("at") == "end"), None)
    if closing:
        waiting.remove(closing)

    def favorite(style: str, mood: str, place: str | None = None) -> dict | None:
        """The next favorite photo that wants to be shown this way, in this light (and in this place)."""
        for p in waiting:
            if _favorite_style(p, min_score) == style and p["mood"] == mood and (place is None or p["place"] == place):
                waiting.remove(p)
                return p
        return None

    def cutout(mood: str, place: str | None = None) -> dict | None:
        free = [p for p in photos if p["score"] >= min_score and p["tall"] >= MIN_TALL and not any(_same(p, q) for q in used_cuts)
                and not p.get("favorite")]
        if place is not None:
            free = [p for p in free if p["place"] == place]
        if not free:
            return None
        best = max(free, key=lambda p: (p["score"] + 0.25 * min(p["tall"], 2.0) + (0.50 if p["mood"] == mood else 0.0)
                   + (0.20 if not on_screen or p["place"] != on_screen[-1] else 0.0)
                   - 0.20 * sum(q["place"] == p["place"] for q in used_cuts if q["place"]), p["path"]))
        used_cuts.append(best)
        return best

    def clip(mood: str, dur: float) -> dict | None:
        for c in sorted(clips, key=lambda c: sum(u[0] == c["source"] for u in used_clips)):
            if c["mood"] != mood or c["duration"] < dur + 0.1:
                continue
            for at in c["best"]:
                at = min(at, c["duration"] - dur - 0.05)
                if not any(u[0] == c["source"] and abs(u[1] - at) < dur for u in used_clips):
                    used_clips.append((c["source"], at))
                    return {"source": c["source"], "start": round(at, 3), "end": round(at + dur, 3), "speed": 1,
                            "transition": "cut", "effects": []}
        return None

    stands = {place: cutout("day", place) for place in places}            # each place keeps its own, before anybody else takes it

    for mood, bars in moods(part, song.get("levels")):
        slots = _slots(mood, bars * BAR, mood == "neon" and closing is not None)
        route = iter(places if mood == "day" else [])
        for style, beats, rate in slots:
            dur, place = beats * beat, None
            if style == "clip":
                sung = any(0 <= w["at"] for w in _words_in(heard, part["start"] + t, dur))
                shot = None if sung else clip(mood, dur)              # a word needs a picture that can carry it
                if shot:
                    shots.append({**shot, "beats": beats, "_auto": mood})
                    t += dur
                    continue
                style = "depth"
            if style == "place":
                place = next(route, None)
                style = "silhouette"
            loved, together = None, []
            if style == "closing":
                loved, style = closing, _favorite_style(closing, min_score)
            if loved:
                pass
            elif style == "depth" or place or (style == "burst" and not (shots and shots[-1].get("_favorite"))):
                loved = favorite("depth", mood, place)
                style = "depth" if loved else style
            if not loved and style == "burst" and (first := favorite("burst", mood, place)):
                group = first["favorite"]["group"]
                together = [first, *(p for p in waiting if p["favorite"].get("group") == group)]
                waiting[:] = [p for p in waiting if p not in together]
                rate = [max(len(together) / beats, 0.25)] * 2
            if not loved and style == "silhouette":
                loved = favorite("silhouette", mood, place)
            if style in PHOTOS_3D and not s["use_3d"]:
                style, rate = "burst", [2, 4]
            subject = (loved or (stands.pop(place, None) if place else cutout(mood))) if style == "silhouette" else None
            if style == "silhouette" and subject is None:
                style = "burst"
            def light(p, m=mood):
                return p["mood"] == m

            def here(p, x=place):
                return p["place"] == x

            if style in PHOTOS_3D:
                n = PHOTOS_3D[style]
            elif style == "depth":
                n = 1
            else:
                n = len(change_times(dur, [k * beat for k in range(1, beats)], [float(r) for r in rate]))
            tests = [light] if place is None else [here, light]
            if style not in PHOTOS_3D:                           # a favorite is not given away before its moment
                tests = [lambda p, x=x: x(p) and not p.get("favorite") for x in tests] + [lambda p: not p.get("favorite")]
            if style in PHOTOS_3D and any(x.get("style") == "tunnel" for x in shots):
                tests = []                                       # the last flights bring back whoever has been seen least
            if style == "depth":
                tests.insert(0, lambda p: p["score"] >= min_score and p["tall"] >= MIN_TALL and p not in used_cuts)
            shot = {"type": "montage", "style": style, "beats": beats, "look": mood,
                    "photos": [loved["path"]] if loved and style == "depth" else pool.take(n, *tests, skip=subject and subject["path"])}
            behind = _behind(loved, photos) if style == "silhouette" and loved else []
            if together or behind:
                shown = together or behind
                for q in shot["photos"]:
                    pool.uses[q] -= 1
                shot["photos"] = [p["path"] for p in shown]
                shot["focuses"] = [(p.get("favorite") or {}).get("focus") for p in shown]
                for p in shown:
                    pool.uses[p["path"]] += 1
                if behind:
                    rate = [max(len(behind) / beats, 0.25)] * 2
            if style == "depth":
                used_cuts += [p for p in photos if p["path"] == shot["photos"][0]]
            if loved or together:
                shot["_favorite"] = True
            if loved and style == "depth":
                pool.uses[loved["path"]] += 1
                if loved["favorite"].get("focus"):
                    shot["focus"] = loved["favorite"]["focus"]
            if subject:
                on_screen.append(subject["place"])
                shot["subject"] = subject["path"]
                pool.uses[subject["path"]] += 1
            if style in ("silhouette", "burst"):
                shot["rate"] = rate
            words = _words_in(heard, part["start"] + t, dur)
            if words:
                shot["words"] = words
                if "rate" in shot and not (together or behind):
                    asked = asked_moods(shot, dur, [k * beat for k in range(1, beats)])
                    for m in {a for a in asked if a and a != mood}:
                        at = [k for k, a in enumerate(asked) if a == m and k < len(shot["photos"])]
                        for k, other in zip(at, pool.take(len(at), lambda p, m=m: p["mood"] == m and not p.get("favorite"), skip=shot.get("subject"))):
                            if place and style == "burst" and where[shot["photos"][k]] == place != where[other]:
                                pool.uses[other] -= 1                     # the sign says where this is: a photo from there stays
                                continue
                            pool.uses[shot["photos"][k]] -= 1
                            shot["photos"][k] = other
                shot["flicker"] = False                                       # the same letters all along: a word that is read at once
            if place:
                there = dur
                if style == "burst":                                          # the sign stays while the photos are from there
                    cuts = [0.0, *change_times(dur, [k * beat for k in range(1, beats)], [float(r) for r in shot["rate"]])]
                    there = next((c for c, q in zip(sorted(set(cuts)), shot["photos"]) if where[q] != place), dur)
                if there > 0.4:
                    names.append({"text": place, "start": round(t + 0.05, 3), "end": round(t + there - 0.1, 3), "style": "label", **PLACE_STYLE})
            if style == "silhouette" and any(written := [said.get(q) for q in shot["photos"]]):
                shot["captions"] = written
            shots.append({**shot, "_auto": mood})
            t += dur
    shown = sum(1 for u in pool.uses.values() if u)
    return {"note": f"Edit: {part['before']} bars before the drop and {part['after']} from it on; {shown} of {len(photos)} photos shown",
            "music_start": part["start"], "length": round(t, 3), "photos_shown": shown, "shots": shots, "texts": names}


def _behind(p: dict, photos: list[dict]) -> list[dict]:
    """The photos a favorite asks to have at its back, in its order."""
    wanted = p["favorite"].get("behind") or []
    found = [(f["order"], q) for q in photos if (f := favorite_of(q["path"], wanted))]
    return [q for _, q in sorted(found, key=lambda x: x[0])]


def _words_in(words: list[dict], start: float, dur: float) -> list[dict]:
    """What is being sung during a shot, in its own seconds, one word at a time. A word goes on over a cut: then it
    begins before the shot ("at" under 0)."""
    out = []
    for k, w in enumerate(words):
        at = float(w["at"]) - LEAD - start
        end = min(at + WORD_STAYS, float(words[k + 1]["at"]) - LEAD - start if k + 1 < len(words) else math.inf)
        if min(end, dur) - max(at, 0.0) >= 0.1:
            out.append({"text": w["text"], "at": round(at, 3), "end": round(end, 3)})
    return out


def _route(photos: list[dict]) -> list[str]:
    """The places of the photos, in the order of the trip, each once (the ones with a handful of photos)."""
    count: dict[str, int] = {}
    for p in sorted(photos, key=lambda p: (p["taken"] or "~", p["path"])):           # without a date: after the others
        if p["place"]:
            count[p["place"]] = count.get(p["place"], 0) + 1
    return [place for place, n in count.items() if n >= 4]


def _same(a: dict, b: dict) -> bool:
    if a["path"] == b["path"]:
        return True
    try:
        apart = abs((datetime.fromisoformat(a["taken"]) - datetime.fromisoformat(b["taken"])).total_seconds())
        return apart < (SAME_VISIT if a["place"] and a["place"] == b["place"] else SAME_MOMENT)
    except (TypeError, ValueError):
        return False


def best_moments(samples: list[dict], step: float = 2.0) -> list[float]:
    """Seconds of a clip worth showing, best first: color and movement, never its first instant."""
    top = {k: max((float(x[k]) for x in samples), default=0) or 1.0 for k in ("color", "motion")}
    by: dict[int, tuple[float, float]] = {}
    for x in samples:
        value = float(x["color"]) / top["color"] + 0.5 * float(x["motion"]) / top["motion"]
        k = int(float(x["t"]) / step)
        if value > by.get(k, (-1.0, 0.0))[0]:
            by[k] = (value, max(float(x["t"]) - 0.4, 0.2))
    return [round(at, 2) for _, at in sorted(by.values(), reverse=True)] or [0.2]
