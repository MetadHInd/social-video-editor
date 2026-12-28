"""Use case: fetch third-party clips for the plan's `broll` cutaways (`sve broll <project>`).

For every broll cutaway without a file: the sources of `broll.sources` are tried in order (the
official channel of a listed brand only when the query names that brand); the candidates are ranked
(domain/footage.py), the best few are downloaded into <project>/footage/, the vision model — when it
is available — picks the clip and the piece of it that show the query best, and the plan entry gets
its `file` and `clip_start`. Every file is written down in footage/credits.json (source, page,
author, license, hash, date, query) and a caption with the credit is added to the plan the first
time each author or brand is on screen. `--dry-run` only lists what would be fetched.

A clip that passed only just (relevance or interest within BORDER of `broll.min_match` /
`broll.min_interest`) is kept by the rules, unsure; when the decider's language model is available
(application/decide.py), it looks at one frame of the chosen piece — after the vision model is unloaded
— and a "no" drops the clip: the cue gets the illustrated card that a cue without a clip gets.
"""
from __future__ import annotations

import copy
import time
from pathlib import Path

import numpy as np

from ..domain import decide as dd
from ..domain import director, footage, review
from ..domain import products as dp
from ..domain.broll_text import say, translate
from ..domain.changes import KEYS as CHANGE_KEYS
from ..domain.cutaways import FREE_SECONDS, kind_of
from ..domain.footage import FootageError
from ..domain.graphics.backing import asked, spoken_words
from ..domain.models import PlanError, Project, UserError
from ..domain.timeline import compute_timeline
from ..log import log
from .backdrops import footage_name, graphics_of, named, refused_in
from .cutaways import arrange, footage_rule, place_cutaways
from .decide import run_decided
from .footage_use import Unreadable, in_use, named_by, read_entries
from .products import vision_available
from .services import Services

SEARCH_CACHE = footage.SEARCH_CACHE
SEARCH_TTL = 24 * 3600                      # stock libraries ask for search answers to be cached a day
PREVIEWS = "footage_preview"                # in the project cache: small copies of long videos, deleted after use
NO_PLACE = "the graphic {template} has no place that footage can take: it would not be seen"
BEHIND = "backdrop of"                      # name of the cue of a clip that goes under a graphic
SHOWN = 3                                   # candidates listed per cue by --dry-run
PAD = 0.5                                   # seconds kept around the piece of a long video
CARD_CONTENT = ("text", "items", "value", "data", "nodes", "rows", "lines", "image", "to", "places", "highlight")   # what makes a drawn card show something
AUTO_DIRECTOR = "director"                  # "_auto" of the b-roll the director proposed (domain/director.py)
LOOK_FPS = 1.0                              # frames per second the vision model looks at in a downloaded clip
MOTION_FRAMES = (0.15, 0.4, 0.65, 0.9)      # where in the chosen piece its motion is measured
INTEREST_WEIGHT = 1.0                       # how much "alive" counts against "on the subject" when ranking
CLOSE_LOOK = 0.02                           # stills whose scores differ less than this look equally good
CLOSE_FIT = 0.09                            # …and, without stills, clips at most two places apart that fit equally well
STILL_SLACK = 0.02                          # a still may score this much under the minimums and still be tried
TEXT_FPS = 4.0                              # frames per second searched for printed text (ads change fast; it is cheap)
CROP_FRAMES = (0.2, 0.5, 0.8)               # where in the chosen piece the crops are compared
TEXT_SHARE = 0.25                           # a clip whose best piece shows text in more of its frames is not used
EXTRA_TRIES = 2                             # more downloads per source when candidates are turned down for text
REJECTED = "footage_rejected.json"     # in the project cache: [source, id] of clips the language model turned down
DROP_SURE = 0.85                        # a clip is turned down only when the model is this sure it is bad
BORDER = 0.03                               # a clip this close to broll.min_match / min_interest passed only just
FRAMES = footage.FRAMES


def allowed_brands(svc: Services, cfg: dict) -> list[dict]:
    """The brands whose official channel may be used: `broll.brands` plus the pack's brands.yaml."""
    listed = list(footage.settings(cfg)["brands"] or [])
    pack = (cfg.get("graphics") or {}).get("pack")
    if pack and svc.packs is not None:
        listed += svc.packs.brands(pack)
    return footage.brands(listed)


class _Looker:
    """Looks at a downloaded clip: where it shows the query best (vision model, when it can be used),
    where it shows printed text (always: OpenCV), and where to crop it to fill the frame."""

    def __init__(self, svc: Services, project: Project, cfg: dict, W: int, H: int):
        self.svc, self.project, self.cfg, self.W, self.H = svc, project, cfg, W, H
        self._ok: bool | None = None

    @property
    def ok(self) -> bool:
        if self._ok is None:
            self._ok = vision_available(self.svc, self.cfg)
        return self._ok

    def judge(self, embeddings, query: str, said: str = "") -> tuple[list[float], list[float]]:
        """(relevance, interest) of pictures already embedded: how much each looks like the query or the
        sentence (the best of the two), and how alive it looks (lively − dull, domain/footage.py)."""
        v = self.vision_settings()
        emb = np.asarray(embeddings, np.float32)
        texts = [query] + ([said] if said and said != query else [])
        rel = (emb @ np.asarray(self.svc.visual.text_embeddings(texts, v), np.float32).T).max(axis=1)
        b = footage.settings(self.cfg)
        lively = (emb @ np.asarray(self.svc.visual.text_embeddings(list(b["lively"]), v), np.float32).T).max(axis=1)
        dull = (emb @ np.asarray(self.svc.visual.text_embeddings(list(b["dull"]), v), np.float32).T).max(axis=1)
        return [float(x) for x in rel], [float(x) for x in lively - dull]

    def vision_settings(self) -> dict:
        return {**dp.settings(self.cfg.get("vision"), self.cfg.get("language", "es")), "fps": LOOK_FPS}

    def look(self, path: Path, query: str, seconds: float, kind: str, said: str = "") -> dict:
        """{"start", "score" (relevance; None without the model), "interest" (None without the model),
        "text" (share of the piece's frames that show text), "focus" ((focus_x, focus_y), None when the clip is
        framed in the middle), "fit", "duration"}."""
        info = self.svc.probe.probe(path)
        duration = float(info.get("duration") or 0)
        spans = footage.crop_spans(info.get("width") or 0, info.get("height") or 0, self.W, self.H)
        t_text, boxes = self.svc.video.text_boxes(str(path), TEXT_FPS)
        raw = [min(footage.text_in(b, box) for _, _, box in spans) for b in boxes]
        texts, times, scores, v, query_emb = raw, t_text, None, None, None
        rel = alive = None
        if self.ok:
            v = self.vision_settings()
            t, emb = self.svc.visual.frame_embeddings(str(path), self.project.cache, f"footage_{Path(path).stem}", v)
            query_emb = np.asarray(self.svc.visual.text_embeddings([said or query], v), np.float32)
            rel, alive = self.judge(emb, query, said)
            times = list(t)
            scores = [r + INTEREST_WEIGHT * a for r, a in zip(rel, alive)]
        if self.ok and t_text:              # a frame "shows text" when any text frame of its second does
            texts = [max([tx for tt, tx in zip(t_text, raw) if abs(tt - x) <= 0.5 / LOOK_FPS] or [0.0]) for x in times]
        start, _, text = footage.choose_piece(times, scores, texts, seconds, duration, kind)
        score = lively = None
        if rel is not None:
            inside = [i for i, x in enumerate(times) if start - 1e-6 <= x < start + max(seconds, 1e-3)] or [0]
            score = sum(rel[i] for i in inside) / len(inside)
            lively = sum(alive[i] for i in inside) / len(inside)
        moving = self.svc.video.read_frames(str(path), [start + seconds * f for f in MOTION_FRAMES])
        motion = footage.motion_amount([np.asarray(f, np.float32).mean(axis=2) for f in moving if f is not None])
        focus, fit = None, None
        if len(spans) > 1:
            focus, fit, text = self._frame(path, info, spans, start, seconds, duration, t_text, boxes, query_emb, v)
        return {"start": start, "score": score, "text": text, "focus": focus, "fit": fit, "duration": duration,
                "motion": round(motion, 4),
                "interest": None if lively is None else footage.interest(lively, 0.0, motion)}

    def place(self, path: Path, query: str) -> tuple[tuple[float, float] | None, float | None]:
        """(focus, fit) of a whole clip in this frame, chosen as for the clips of a plan; (None, None)
        for a clip that is framed in the middle."""
        info = self.svc.probe.probe(path)
        spans = footage.crop_spans(info.get("width") or 0, info.get("height") or 0, self.W, self.H)
        if len(spans) == 1:
            return None, None
        t_text, boxes = self.svc.video.text_boxes(str(path), 1.0)
        v = query_emb = None
        if self.ok:
            v = self.vision_settings()
            query_emb = np.asarray(self.svc.visual.text_embeddings([query], v), np.float32)
        duration = float(info.get("duration") or 0)
        return self._frame(path, info, spans, 0.0, duration, duration, t_text, boxes, query_emb, v)[:2]

    def _frame(self, path, info, spans, start, seconds, duration, t_text, boxes, query_emb, v):
        """(focus, fit, text share) of a clip of another shape, from a few frames of the chosen piece: the
        subject whole (cropped around it, or shown large over a blurred copy when it is wider than the
        crop); a scene with detail everywhere is cropped where the query shows best with the least text."""
        end = min(start + seconds, duration)
        at = [start + (end - start) * f for f in CROP_FRAMES]
        inside = [i for i, x in enumerate(t_text) if start - 1e-6 <= x < end] or ([footage.nearest(t_text, start)] if t_text else [])
        frames = self.svc.video.read_frames(str(path), at)
        wide = spans[0][0] != spans[-1][0]
        profiles = [footage.detail_profile(f[:, :, ::-1], 1 if wide else 0) for f in frames]
        shape = footage.framing(info.get("width") or 0, info.get("height") or 0, self.W, self.H,
                                footage.subject_span(profiles), footage.subject_span(profiles, footage.WHOLE_MASS))
        if shape["mode"] in ("crop", "fit"):
            f = shape["focus"]
            show = shape.get("fit") or (spans[0][2][2] - spans[0][2][0] if wide else spans[0][2][3] - spans[0][2][1])
            a = (1 - show) * f
            box = (a, 0.0, a + show, 1.0) if wide else (0.0, a, 1.0, a + show)
            shown = sum(1 for i in inside if footage.text_in(boxes[i], box) > footage.TEXT_MAX) / max(len(inside), 1)
            return ((f, 0.5) if wide else (0.5, f)), shape.get("fit"), shown
        focus, shown = self._crop(frames, spans, inside, boxes, query_emb, v)
        return focus, None, shown

    def _crop(self, frames, spans, inside, boxes, query_emb, v):
        """(focus, text share) of the crop that shows the query best with the least text."""
        texts = [[footage.text_in(boxes[i], box) for i in inside] or [0.0] for _, _, box in spans]
        sims = None
        if query_emb is not None:
            if frames:
                crops = [[np.ascontiguousarray(f[int(y0 * f.shape[0]):int(y1 * f.shape[0]),
                                                 int(x0 * f.shape[1]):int(x1 * f.shape[1]), ::-1]) for f in frames]
                         for _, _, (x0, y0, x1, y1) in spans]
                emb = np.asarray(self.svc.visual.image_embeddings([c for row in crops for c in row], v), np.float32)
                flat = list(emb @ query_emb[0])
                sims = [flat[i * len(frames):(i + 1) * len(frames)] for i in range(len(spans))]
        best = footage.pick_crop(sims, texts)
        shown = sum(1 for x in texts[best] if x > footage.TEXT_MAX) / max(len(texts[best]), 1)
        return (spans[best][0], spans[best][1]), shown


def _lengths(svc: Services, cfg: dict, plan: dict, W: int, H: int, base: Path | None = None) -> dict[int, float]:
    """{cutaway index: seconds it is on screen}; {} for a plan that cannot be placed yet. base: the
    project folder (a graphic's files are relative to it, as in the render)."""
    try:
        placed, _ = place_cutaways(svc, cfg, plan, compute_timeline(plan, cfg), W, H, base=base)
    except (UserError, KeyError, TypeError, ValueError):
        return {}
    return {c.index: c.end - c.start for c in placed}


def _behind(plan: dict, takes) -> tuple[list[tuple[str, dict, dict]], list[dict]]:
    """The graphics that ask for a clip behind them with words → ([(name of the cue, a cue like the b-roll ones, the graphic)],
    [what to tell of the ones where it would not be seen]: nothing is looked for them). takes: cutaways.footage_rule."""
    out, not_seen = [], []
    for where, i, entry in graphics_of(plan):
        try:
            ask = asked(entry)
        except PlanError as e:
            raise PlanError(f"{named(where, i, entry)}: {e}") from None
        if ask is None or not ask.query:
            continue
        name = f"{BEHIND} {where} {i + (where == 'shot')}"
        if not takes(entry):
            not_seen.append({"n": name, "query": ask.query, "status": "not_seen", "file": ask.file or None, "candidates": [],
                             "notes": [NO_PLACE.format(template=entry.get("template"))]})
        else:
            out.append((name, {"query": ask.query, "_behind": True, "said": " ".join(sorted(spoken_words(entry))),
                               **({"file": ask.file} if ask.file else {})}, entry))
    return out, not_seen


def _behind_lengths(cfg: dict, plan: dict, lengths: dict[int, float]) -> dict[str, float]:
    """{name of the cue: seconds its graphic is on screen}."""
    out = {f"{BEHIND} cutaway {i}": seconds for i, seconds in lengths.items()}
    try:
        out.update({f"{BEHIND} shot {k.index + 1}": k.dur for k in compute_timeline(plan, cfg)})
    except (UserError, KeyError, TypeError, ValueError):
        pass
    return out


def _mark_behind(svc: Services, project: Project, cfg: dict, plan: dict, records: dict[str, dict], W: int, H: int, takes) -> None:
    """Writes in each record when its clip is seen under a graphic ("behind": [{"graphic", "start", "end"}], seconds of the
    video as the plan is now), and takes it away from the ones that are not."""
    if not records:
        return
    seen: dict[str, list[dict]] = {}
    try:
        tl = compute_timeline(plan, cfg)
        done = arrange(svc, cfg, copy.deepcopy(plan), tl, W, H, None, None, project.dir)
        when = {("cutaway", c.index): (c.start, c.end) for c in done.cutaways} | {("shot", k.index): (k.out_start, k.out_end) for k in tl}
        for where, specs in (("shot", done.shots), ("cutaway", done.specs)):
            for i, spec in specs.items():
                ask = asked(spec)
                file = footage_name(svc, project.dir, records, Path(ask.file).expanduser()) if ask is not None and ask.file else ""
                if file in records and takes(spec):
                    start, end = when[where, i]
                    seen.setdefault(file, []).append(
                        {"graphic": f"{where} {i + (where == 'shot')}", "start": round(start, 2), "end": round(end, 2)})
    except (UserError, KeyError, TypeError, ValueError):
        return                                  # a plan that cannot be placed yet: the render says why
    for file, rec in records.items():
        rec.pop("behind", None)
        if file in seen:
            rec["behind"] = sorted(seen[file], key=lambda x: x["start"])


def _search(svc: Services, cache: dict, src, query: str, limit: int, orientation: str | None, language: str,
            brand: dict | None, now: float) -> list[dict]:
    """A source's answer, cached a day (asked again when more results are wanted than were asked then)."""
    key = "|".join([src.name, language, orientation or "any", (brand or {}).get("channel_id", ""), query])
    hit = cache.get(key)
    if isinstance(hit, dict) and now - float(hit.get("at", 0)) < SEARCH_TTL \
            and int(hit.get("limit") or limit) >= limit:
        return hit["candidates"]
    found = src.search(query, limit, orientation, language, brand)
    cache[key] = {"at": round(now), "limit": limit, "candidates": found}
    return found


def _merged(found: list[dict]) -> list[dict]:
    """Results of several searches, each clip once (the first time it was found)."""
    seen, out = set(), []
    for c in found:
        key = (c.get("source"), str(c.get("id")))
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def _describe(c: dict, language: str = "en") -> str:
    size = f"{c['width']}×{c['height']}" if c.get("width") and c.get("height") else say("size unknown", language)
    title = f" “{c['title'][:40]}”" if c.get("title") else ""
    return (f"{c['source']} {c['id']}{title} · {c.get('author') or say('unknown author', language)} · {c.get('license') or '?'} · "
            f"{size} · {float(c.get('duration') or 0):.0f} s · {c.get('page') or ''}")


def fetch_broll(svc: Services, project: Project, dry_run: bool = False, force: bool = False, _retry: bool = False) -> dict:
    """Fetches a clip for every broll cutaway that has none (all of them with force) → what happened:
    {"cues": [{"n", "query", "status", "file", "source", "author", "license", "seconds", "score", "notes",
    "candidates"}], "fetched", "missing", "dry_run"}. status: fetched | kept (already has its file) |
    candidates (dry run) | missing (nothing usable was found) | no_query."""
    cfg = project.cfg
    plan = svc.projects.load_plan(project)
    if plan is None:
        raise UserError(f"No plan.json in {project.dir}: run `sve plan {project.name}` first")
    cues = [(i, c) for i, c in enumerate(plan.get("cutaways") or []) if kind_of(c, i) == "broll"]
    W, H = int(cfg["output"]["width"]), int(cfg["output"]["height"])
    takes = footage_rule(svc, cfg, W, H, base=project.dir)
    behind, not_seen = _behind(plan, takes)  # clips to go under a graphic: looked for like the others, written on the graphic
    cues += [(name, c) for name, c, _ in behind]
    out = {"cues": not_seen, "fetched": 0, "missing": 0, "dry_run": dry_run}
    if not cues:
        if not dry_run:                     # clips left by an earlier plan: their record says so
            records = _records(svc, project)
            told = copy.deepcopy(records)
            _mark_turned_down(plan, records)
            _mark_used(svc, project, plan, records)
            _mark_behind(svc, project, cfg, plan, records, W, H, takes)
            if records != told:
                _write_records(svc, project, records)
        return out
    s = footage.settings(cfg)
    sources = svc.footage or {}
    listed = allowed_brands(svc, cfg)
    orientation = "portrait" if H > W else "landscape" if W > H else "square"
    language = str(cfg.get("language", "es"))
    lengths = _lengths(svc, cfg, plan, W, H, project.dir)
    lengths.update(_behind_lengths(cfg, plan, lengths))
    keep_match = float(review.settings(cfg)["clip_match"]) > 0       # sve make judges the clips' match (review.clip_match)
    records = _records(svc, project)
    _mark_turned_down(plan, records)
    most = footage.max_bytes(s)
    for src in sources.values():
        src.max_bytes = most
    cache_path = project.cache / SEARCH_CACHE
    cache = svc.projects.read_json(cache_path)
    cache = cache if isinstance(cache, dict) else {}
    svc.projects.remove(project.cache / PREVIEWS)               # what an interrupted run left there
    looker = _Looker(svc, project, cfg, W, H)
    now = time.time()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    unready: dict[str, str] = {}
    changed = False
    doubts: list[dict] = []                 # clips that passed only just: the decider may look at them

    said_in = {x.get("n"): str(x.get("text") or "") for x in plan.get("sentences") or [] if isinstance(x, dict)}
    rejected_path = project.cache / REJECTED
    turned_down = {tuple(x) for x in svc.projects.read_json(rejected_path) or [] if isinstance(x, list) and len(x) == 2}
    taken = set()                           # clips the video already shows: never the same one in two places
    authors = set()                         # …and who filmed them: another author's clips are tried first
    subjects: set[frozenset] = set()        # …and what they show: so are the ones that show something else
    for _, c in cues:
        rec = records.get(str(c.get("file") or ""))
        if rec and not force and svc.projects.exists(project.dir / str(c["file"])):
            taken.add((rec.get("source"), _clip_id(str(c["file"]), rec)))
            authors.add(footage.author_key(rec))
            subjects.add(footage.subject(rec))
    for i, c in cues:
        query = str(c.get("query") or "").strip()
        entry = {"n": i, "query": query, "status": "missing", "file": c.get("file"), "notes": [], "candidates": []}
        out["cues"].append(entry)
        if c.get("file") and not force and svc.projects.exists(project.dir / str(c["file"])):
            entry["status"] = "kept"
            continue
        if not query:
            entry["status"] = "no_query"
            entry["notes"].append("no query to search with (query=\"…\"), and its file is missing")
            continue
        refused = {(records[f].get("source"), _clip_id(f, records[f]))           # turned down for this cue (sve make)
                   for f in c.get("_rejected") or [] if f in records}
        brand = footage.find_brand(c.get("brand") or query, listed)
        if c.get("brand") and brand is None:
            entry["notes"].append(f"brand '{c['brand']}' is not in the list of official channels (broll.brands)")
        on_screen = float(lengths.get(i) or c.get("seconds") or FREE_SECONDS)
        said = str(c.get("said") or said_in.get(c.get("at_sentence"), ""))
        searches = [(query, str(c.get("query_lang") or language))]
        if c.get("query_local") and str(c["query_local"]).strip() and c["query_local"] != query:
            searches.append((str(c["query_local"]).strip(), language))
        for name in ([str(c["source"])] if c.get("source") else s["sources"]):
            src = sources.get(name)
            if src is None:
                entry["notes"].append(f"{name}: unknown source ({', '.join(sorted(sources)) or 'none configured'})")
                continue
            if src.kind == footage.OFFICIAL and brand is None:
                continue                                    # no listed brand named: nothing official to look for
            if name not in unready:
                unready[name] = src.ready() or ""
            if unready[name]:
                entry["notes"].append(f"{name}: {unready[name]}")
                continue
            need = min(on_screen, footage.limit(src.kind, s))
            found, failed = [], None
            for q, lang in (searches[:1] if src.kind == footage.OFFICIAL else searches):
                try:
                    found += _search(svc, cache, src, q, int(s["search_limit"]), orientation, lang, brand, now)
                except FootageError as e:
                    failed = e
            found = _merged(found)
            if failed and not found:
                entry["notes"].append(f"{name}: {failed}")
                continue
            ranked, rejected = footage.rank(found, W, H, need, s, brand)
            ranked = [x for x in ranked if (x.get("source"), str(x.get("id"))) not in taken     # never the same clip twice
                      and (x.get("source"), str(x.get("id"))) not in turned_down                  # nor one turned down
                      and (x.get("source"), str(x.get("id"))) not in refused]
            if not ranked:
                why = f" ({rejected[0][1]})" if rejected else ""
                entry["notes"].append(f"{name}: nothing usable among {len(found)} results{why}")
                continue
            if dry_run:
                entry["status"], entry["source"] = "candidates", name
                entry["candidates"] = ranked[:SHOWN]
                break
            got = _take(svc, project, src, ranked, query, need, s, looker, entry, said,
                        frozenset() if _retry else authors,         # after a "no", the clips' own order decides
                        frozenset() if _retry else subjects)
            if got is None:
                continue
            cand, piece_file, start, score, piece, focus, fit, interest = got
            file = _store(svc, project, records, piece_file, footage.record(
                cand, "", svc.projects.file_hash(piece_file), query, stamp, piece))
            old = str(c.get("file") or "")
            before, old_rec = dict(c), records.get(old)
            c["file"], c["clip_start"] = file, round(start, 3)
            for k in ("focus_x", "focus_y", "fit", "_match"):
                c.pop(k, None)
            if keep_match and score is not None:
                c["_match"] = round(float(score), 3)        # private: what the review compares with review.clip_match
            if focus:                                       # where the clip is cropped to fill the frame
                c["focus_x"], c["focus_y"] = focus
            if fit:                                         # the subject is wider than a crop: shown whole, large
                c["fit"] = fit
            if c.get("_behind"):                            # it goes round when it is short: nothing to hold
                pass
            elif on_screen > footage.limit(src.kind, s) + 0.05:
                c["seconds"] = footage.limit(src.kind, s)
                entry["notes"].append(f"on screen {on_screen:.1f} s → held to {c['seconds']:g} s "
                                      f"(broll.max_seconds.{src.kind})")
            taken.add((cand.get("source"), str(cand.get("id"))))
            authors.add(footage.author_key(cand))
            subjects.add(footage.subject(cand))
            if old and old != file and svc.projects.is_gone(project.dir / old, project.dir / footage.FOLDER):
                records.pop(old, None)              # a clip replaced but still there keeps its record (unused now)
            entry.update(status="fetched", file=file, source=name, author=cand.get("author"),
                         license=cand.get("license"), seconds=round(need, 2),
                         score=None if score is None else round(float(score), 3))
            near = borderline(score, interest, s)
            if near is not None and not c.get("_behind"):
                doubts.append({"n": i, "entry": entry, "before": before, "old": old, "old_rec": old_rec, "file": file,
                               "at": round(start + need / 2, 2), "said": said or query, "clip": f"{name} {cand.get('id')}",
                               "key": (cand.get("source"), str(cand.get("id"))),
                               "match": near[0], "interest": near[1]})
            changed = True
            break
        if entry["status"] == "missing" and not entry["notes"]:
            entry["notes"].append("no source could be tried (broll.sources)")
    for name, c, owner in behind:
        if c.get("file") and not dry_run and any(e["n"] == name and e["status"] == "fetched" for e in out["cues"]):
            owner.pop("backdrop_query", None)
            owner["backdrop"] = {"broll": c["query"], "footage": c["file"], "start": c["clip_start"],
                                 **{k: c[k] for k in ("focus_x", "focus_y") if c.get(k) is not None}}
    if not dry_run:                         # no clip passed: an illustrated card with what is said, instead
        said = {int(x["n"]): x for x in plan.get("sentences") or [] if isinstance(x, dict) and x.get("words")}
        main = director.topic(list(said.values()))
        cards: dict[int, dict] = {}
        fallback = bool(s.get("fallback_card", True))
        shown = [e for e in out["cues"] if isinstance(e["n"], int)]         # (a graphic without its clip keeps its normal place)
        if doubts or (fallback and any(e["status"] == "missing" for e in shown)):
            frames: dict[int, Path | None] = {}
            drop, by, cards = run_decided(svc, project, lambda decide: _settle(
                svc, project, plan, shown, doubts, frames, said, main, fallback, language, decide))
            for d in doubts:
                if d["n"] in drop:
                    _drop(svc, project, plan, records, d, by[d["n"]])
                elif d["n"] in by:
                    plan["cutaways"][d["n"]]["_decided"] = by[d["n"]]
            if drop and not _retry:         # a clip turned down: the next candidate is tried before any drawing
                turned_down |= {d["key"] for d in doubts if d["n"] in drop}
                svc.projects.write_json(rejected_path, sorted(list(k) for k in turned_down))
                svc.projects.write_json(cache_path, cache)
                _write_records(svc, project, records)
                svc.projects.save_plan(project, plan)
                log(f"B-roll: {len(drop)} clip(s) turned down; trying the next candidates")
                return fetch_broll(svc, project, dry_run, False, _retry=True)
            if drop:                        # turned down again: never downloaded for this project again either
                turned_down |= {d["key"] for d in doubts if d["n"] in drop}
                svc.projects.write_json(rejected_path, sorted(list(k) for k in turned_down))
        for e in shown:
            c = plan["cutaways"][e["n"]]
            if e["status"] != "missing" or not s.get("fallback_card", True):
                continue
            card = cards.get(e["n"]) or {}
            keep = {k: c[k] for k in ("at_sentence", "until_sentence", "from_word", "seconds", "note", "_decided", *CHANGE_KEYS,
                                      "_change") if k in c}
            content = next((str(card[k]) for k in CARD_CONTENT if card.get(k)), "")
            if card.get("template") and content:          # a title, a scene, a list, a figure, bars… anything with content
                plan["cutaways"][e["n"]] = {"type": "graphic", **card, **keep, "_auto": c.get("_auto") or "card"}
                e["status"] = "card"
                e["notes"].append(f"no clip passed: an illustrated card instead ({card['template']} “{content}”)")
            elif c.get("_auto") == AUTO_DIRECTOR:
                plan["cutaways"][e["n"]] = None
                e["status"] = "dropped"
                e["notes"].append("no clip passed: removed (the presenter stays on camera)")
            else:
                continue
            changed = True
        if plan.get("cutaways"):
            plan["cutaways"] = [c for c in plan["cutaways"] if c is not None]
    out["fetched"] = sum(e["status"] == "fetched" for e in out["cues"])
    out["missing"] = sum(e["status"] in ("missing", "no_query") for e in out["cues"])
    svc.projects.write_json(cache_path, cache)
    svc.projects.remove(project.cache / PREVIEWS)
    if dry_run:
        return out
    credits_changed = _credit_overlays(plan, records, s)
    _mark_used(svc, project, plan, records)
    _mark_behind(svc, project, cfg, plan, records, W, H, takes)
    if records:
        _write_records(svc, project, records)
    if changed or credits_changed:
        svc.projects.save_plan(project, plan)
    return out


def _mark_turned_down(plan: dict, records: dict[str, dict]) -> None:
    """Writes in the record of each clip turned down for a cue that it was: the cue may go, or become a card."""
    for file in refused_in(plan):
        if file in records:
            records[file][footage.TURNED_DOWN] = True


def _records(svc: Services, project: Project) -> dict[str, dict]:
    return {r["file"]: r for r in _entries(svc, project) if footage.has_file(r)}


def _entries(svc: Services, project: Project) -> list[dict]:
    """footage/credits.json to be completed and written again: one that cannot be read is never overwritten."""
    try:
        return read_entries(svc, project.dir / footage.FOLDER)
    except Unreadable:
        raise UserError(f"{project.dir / footage.FOLDER / footage.RECORD} cannot be read; it says where the clips come from, "
                        "so it is not overwritten: fix its JSON first") from None


def _write_records(svc: Services, project: Project, records: dict[str, dict]) -> None:
    folder = project.dir / footage.FOLDER
    svc.projects.make_folder(folder)
    with svc.projects.locked(folder):
        _put_records(svc, project, records)


def _put_records(svc: Services, project: Project, records: dict[str, dict], without: str = "") -> None:
    """Writes the records over the ones on disk (the folder is locked). What only the disk has stays: entries
    without a file, a second record of a file, and clips another run added meanwhile — not the ones that are gone,
    nor `without`."""
    folder = project.dir / footage.FOLDER
    left, out = dict(records), []
    for r in reversed(_entries(svc, project)):
        file = r["file"] if footage.has_file(r) else None
        if file in left:
            out.append(left.pop(file))
        elif file is None or file in records or (file != without and not svc.projects.is_gone(project.dir / file, folder)):
            out.append(r)
    svc.projects.replace_json(folder / footage.RECORD, sorted([*reversed(out), *left.values()], key=lambda r: str(r.get("file") or "")))


def _store(svc: Services, project: Project, records: dict[str, dict], piece: Path, rec: dict) -> str:
    """Moves a finished piece into footage/ under a name nobody uses → "footage/<name>". Its record is written
    before the file is there, so an interruption never leaves a clip without its origin."""
    folder = project.dir / footage.FOLDER
    svc.projects.make_folder(folder)
    with svc.projects.locked(folder):
        named = [Path(f).name for f in (*records, *_records(svc, project))]
        file = f"{footage.FOLDER}/{free_name(svc, folder, piece.name, named)}"
        records[file] = {"file": file, **{k: v for k, v in rec.items() if k != "file"}}

        def undo() -> None:
            records.pop(file, None)
            _put_records(svc, project, records, without=file)
        publish_recorded(svc, piece, project.dir / file, lambda: _put_records(svc, project, records), undo)
    return file


def publish_recorded(svc: Services, src: Path, dst: Path, write, undo) -> None:
    """Writes the record (`write`), then moves the file to its place. If that does not happen, the record goes
    again (`undo`) — unless the file did arrive: then it keeps its record."""
    write()
    try:
        svc.projects.move_new(src, dst)
    except BaseException as e:
        if isinstance(e, FileExistsError) or not svc.projects.exists(dst):
            undo()
        raise


def free_name(svc: Services, folder: Path, name: str, also: list[str] | tuple = ()) -> str:
    """`name`, or name_2, name_3… when `folder` (or a record: also) has something with that stem: a file that is
    there is never replaced. Capitals and the form of the accents do not count (nor do they on many disks)."""
    taken = {footage.same_letters(Path(n).stem) for n in (*svc.projects.names_in(folder), *also)}
    stem, ext, n = Path(name).stem, Path(name).suffix, 1
    while footage.same_letters(stem if n == 1 else f"{stem}_{n}") in taken:
        n += 1
    return f"{stem if n == 1 else f'{stem}_{n}'}{ext}"


def _mark_used(svc: Services, project: Project, plan: dict, records: dict[str, dict]) -> bool:
    """Writes in each record whether the project uses its clip (footage_use.py: the rule of --clean too, except
    that the clips a cue turned down are not in use) → whether any changed."""
    try:
        named = named_by(svc, project, [plan], skip=(footage.REFUSED_KEY,))
    except Unreadable as e:
        log(f"B-roll: {e} cannot be read; the `used` flags of {footage.RECORD} stay as they are")
        return False
    before = [r.get("used") for r in records.values()]
    for file, rec in records.items():
        rec["used"] = in_use(svc, project, file, named)
    return before != [r["used"] for r in records.values()]


def _by_stills(svc: Services, project: Project, src, ranked: list[dict], query: str, said: str, need: float, s: dict,
              looker: _Looker, entry: dict, authors: set | frozenset = frozenset(),
              subjects: set | frozenset = frozenset()) -> tuple[list[dict], list[dict]]:
    """(the order to try them, the plain order) of the candidates. Plain: the candidates in the order their stills say (the ones that look like what is said and alive
    first); the ones whose still is clearly off are left out. Without the vision model, or without
    stills, the order is kept. To try: close scores settled by who filmed them and what they show (footage.new_authors_first)."""
    def as_ranked() -> tuple[list[dict], list[dict]]:          # the score footage.rank gave them
        marks = [footage.fit(c, looker.W, looker.H, need) - 0.04 * k for k, c in enumerate(ranked)]
        return footage.new_authors_first(ranked, authors, marks, CLOSE_FIT, subjects), ranked

    pool = ranked[:max(int(s["thumbnails"]), 0)]
    if not looker.ok or not pool:
        return as_ranked()
    files = []
    for c in pool:
        try:
            files.append(src.preview(c, project.cache / PREVIEWS / "stills" / footage.file_name(c, ".jpg")))
        except (FootageError, OSError):
            files.append(None)
    shown = [k for k, f in enumerate(files) if f is not None]
    if not shown:
        return as_ranked()
    emb = svc.visual.picture_embeddings([files[k] for k in shown], looker.vision_settings())
    rel, alive = looker.judge(emb, query, said)
    marks = {}
    for k, r, a in zip(shown, rel, alive):
        marks[k] = (r, a)
    keep, off = [], 0
    for k, c in enumerate(pool):
        if k not in marks:
            keep.append((float("-inf"), k, c))
            continue
        r, a = marks[k]
        if r < float(s["min_match"]) - STILL_SLACK or a < float(s["min_interest"]) - STILL_SLACK:
            off += 1
            continue
        keep.append((r + INTEREST_WEIGHT * a, -k, c))
    keep.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if off:
        entry["notes"].append(f"{src.name}: {off} of {len(pool)} left out by their still (off the subject or dull)")
    plain, rest = [c for _, _, c in keep], ranked[len(pool):]
    return footage.new_authors_first(plain, authors, [x[0] for x in keep], CLOSE_LOOK, subjects) + rest, plain + rest


def _take(svc: Services, project: Project, src, ranked: list[dict], query: str, need: float, s: dict,
          looker: _Looker, entry: dict, said: str = "", authors: set | frozenset = frozenset(),
          subjects: set | frozenset = frozenset()):
    """Downloads the best candidates of one source and keeps the one that shows the query best and no
    printed text → (candidate, its piece in the project cache, start inside it, score, piece of the original,
    focus, fit, interest) or None.
    Only the piece that is used is kept (plus PAD on each side): a stock clip is cut out of the download,
    an official one is downloaded again as that piece alone, in full quality.

    Another author's clips go first (authors: the ones already shown), and the ones of another subject (subjects:
    footage.subject of the ones already shown), but that only adds tries: if none of them will do, the ones the
    plain order would have tried are tried too."""
    several = max(int(s["candidates"]), 1) if looker.ok else 1      # nothing to compare them with: the first is taken
    tries = several + EXTRA_TRIES
    preferred, plain = _by_stills(svc, project, src, ranked, query, said, need, s, looker, entry, authors, subjects)
    looked: list[dict] = []
    for order in (preferred, plain[:tries]):
        got = _best_of(svc, project, src, [c for c in order if c not in looked], several, tries, looked, query, need, s,
                       looker, entry, said, subjects)
        if got is not None:
            return got
    return None


def _best_of(svc: Services, project: Project, src, order: list[dict], several: int, tries: int, looked: list[dict], query: str,
             need: float, s: dict, looker: _Looker, entry: dict, said: str, subjects: set | frozenset = frozenset()):
    """_take for one order of the candidates: `several` clips that pass are compared, out of `tries` downloads at
    most; one that repeats a subject of the video needs to be CLOSE_LOOK better. looked: every candidate downloaded
    is added to it."""
    folder = project.cache / PREVIEWS / "piece"
    tried: list[tuple[float, int, dict, Path, dict]] = []
    downloads = 0
    for k, cand in enumerate(order):
        if len(tried) >= several or downloads >= tries:
            break
        looked.append(cand)
        dest = project.cache / PREVIEWS / footage.file_name(cand)
        try:
            downloads += 1
            path = src.download(cand, dest, preview=src.kind == footage.OFFICIAL)
            seen = looker.look(path, query, need, src.kind, said)
        except (FootageError, UserError, OSError, ValueError, RuntimeError) as e:
            entry["notes"].append(f"{src.name} {cand.get('id')}: {e}")
            continue
        if seen["score"] is not None and seen["score"] < float(s["min_match"]):
            entry["notes"].append(f"{src.name} {cand.get('id')}: does not look like the query (match {seen['score']:.2f}, "
                                  f"below broll.min_match {float(s['min_match']):.2f}); not used")
            svc.projects.remove(path)
            continue
        if seen.get("interest") is not None and seen["interest"] < float(s["min_interest"]):
            entry["notes"].append(f"{src.name} {cand.get('id')}: looks dull (interest {seen['interest']:+.2f}, below "
                                  f"broll.min_interest {float(s['min_interest']):+.2f}); not used")
            svc.projects.remove(path)
            continue
        if seen["text"] > TEXT_SHARE and not s.get("text"):
            entry["notes"].append(f"{src.name} {cand.get('id')}: shows printed text (titles, captions) "
                                  f"in {seen['text']:.0%} of its best piece; not used (broll.text)")
            svc.projects.remove(path)
            continue
        value = float("-inf") if seen["score"] is None else float(seen["score"]) + INTEREST_WEIGHT * float(seen["interest"] or 0)
        if footage.repeats_subject(cand, subjects):
            value -= CLOSE_LOOK
        tried.append((value, -k, cand, path, seen))
    if not tried:
        return None
    tried.sort(key=lambda x: (x[0], x[1]), reverse=True)
    chosen = None
    for _, _, cand, path, seen in tried:
        if chosen is not None:
            svc.projects.remove(path)
            continue
        start = seen["start"]
        piece = (max(start - PAD, 0.0), min(start + need + PAD, seen["duration"] or start + need + PAD))
        try:
            if src.kind == footage.OFFICIAL:
                final = src.download(cand, folder / footage.file_name(cand), piece=piece)
            else:
                final = svc.encoder.cut_clip(path, piece[0], piece[1], folder / footage.file_name(cand))
        except (FootageError, RuntimeError) as e:
            entry["notes"].append(f"{src.name} {cand.get('id')}: {e}")
            continue
        finally:
            svc.projects.remove(path)
        shown = _text_in_piece(svc, final, seen["focus"], seen.get("fit"), looker) if not s.get("text") else 0.0
        if shown > TEXT_SHARE:                      # seen in full quality, the piece still shows text
            entry["notes"].append(f"{src.name} {cand.get('id')}: its piece shows printed text in {shown:.0%} of its "
                                  "frames (checked in full quality); not used (broll.text)")
            svc.projects.remove(final)
            continue
        chosen = (cand, final, start - piece[0], seen["score"], piece, seen["focus"], seen.get("fit"), seen.get("interest"))
    return chosen


def borderline(score, interest, s: dict) -> tuple[float, float] | None:
    """(distance of the relevance to broll.min_match, of the interest to broll.min_interest) of a clip
    that passed only just — one of them under BORDER —; None for a clip that passed clearly (or was
    not judged: no vision model)."""
    if score is None:
        return None
    match = float(score) - float(s["min_match"])
    alive = float("inf") if interest is None else float(interest) - float(s["min_interest"])
    return (match, alive) if min(match, alive) < BORDER else None


def sureness(distance: float) -> float:
    """How sure the rules are that a clip this far over a minimum is fine: 0.5 on it, 0.99 at BORDER."""
    return round(min(max(0.5 + distance / (2 * BORDER), 0.5), 0.99), 4)


def clip_questions(d: dict, image: str, language: str) -> tuple[dd.Question, dd.Question]:
    """(does the frame show what is said?, does it show something happening, clearly?) of a clip that
    passed only just; the rules' answer is yes to both (the clip is kept)."""
    es = language == "es"
    shows = (f"¿Esta imagen tiene relación con lo que dice la frase, aunque no sea exacta? Frase: «{d['said']}»" if es
             else f"Is this picture related to what the sentence says, even loosely? Sentence: “{d['said']}”")
    lively = ("¿La imagen se ve clara, es decir, no está oscura, borrosa ni vacía?" if es else
              "Does the picture look clear, that is, not dark, blurry or empty?")
    opts = dd.yes_no(language)
    return (dd.Question("clip_shows", "yesno", shows, opts, "", ("yes",), sureness(d["match"]), language, image=image),
            dd.Question("clip_lively", "yesno", lively, opts, "", ("yes",), sureness(d["interest"]), language, image=image))


def _frame(svc: Services, project: Project, d: dict) -> Path | None:
    """One frame of the chosen piece of a stored clip, in the project cache (None when it cannot be read)."""
    out = svc.cache.file(project.cache, f"{FRAMES}/{Path(d['file']).stem}.jpg")
    try:
        return svc.encoder.cover(project.dir / d["file"], d["at"], out)
    except (RuntimeError, OSError, ValueError) as e:
        log(f"B-roll: no frame of {d['file']} to look at ({e}); the clip is kept")
        return None


def _settle(svc: Services, project: Project, plan: dict, cues: list[dict], doubts: list[dict], frames: dict,
            said: dict, main: str, fallback: bool, language: str, decide: dd.Decide):
    """One pass of the decider (application/decide.py) → ({cue: the source that said "no"} of the clips
    dropped, {cue: source} of the clips a model judged, {cue: card} of the cues left without a clip).
    Only the language model looks at a picture: with the rules alone (or without it) every clip is kept
    and no frame is taken."""
    drop: dict[int, str] = {}
    by: dict[int, str] = {}
    if decide is not dd.rules_only and getattr(decide, "llm", True):
        for d in doubts:
            if d["n"] not in frames:            # taken once per run (the same file may hold another piece now)
                frames[d["n"]] = _frame(svc, project, d)
            if frames[d["n"]] is None:
                continue
            answers = [dd.ask(decide, q) for q in clip_questions(d, str(frames[d["n"]]), language)]
            judged = [a for a in answers if a.source != "rules"]
            no = [a for a in answers if a.value == "no" and a.confidence >= DROP_SURE]   # only a clearly bad clip goes
            if no:
                drop[d["n"]] = no[0].source
            if judged:
                by[d["n"]] = (no or judged)[0].source
    cards: dict[int, dict] = {}
    if fallback:
        before = {d["n"]: d["before"] for d in doubts}
        for e in cues:
            if e["status"] != "missing" and e["n"] not in drop:
                continue
            c = before[e["n"]] if e["n"] in drop else plan["cutaways"][e["n"]]
            card = {k: v for k, v in (c.get("fallback") or {}).items() if v}
            if not card and c.get("at_sentence") is not None and int(c["at_sentence"]) in said:
                card = director.card(said[int(c["at_sentence"])], main=main, decide=decide,
                                     opts=director.settings(project.cfg))
            cards[e["n"]] = card
    return drop, by, cards


def _drop(svc: Services, project: Project, plan: dict, records: dict, d: dict, source: str) -> None:
    """A clip the language model turned down: deleted, and the cue as it was before (without a clip)."""
    svc.projects.remove(project.dir / d["file"])
    records.pop(d["file"], None)
    if d["old"] and d["old_rec"] is not None:
        records[d["old"]] = d["old_rec"]
    plan["cutaways"][d["n"]] = {**d["before"], "_decided": source}
    e = d["entry"]
    for k in ("source", "author", "license", "seconds", "score"):
        e.pop(k, None)
    e.update(status="missing", file=d["before"].get("file"))
    why = f"{d['clip']}: passed only just, and the language model says its frame does not show it well; not used"
    e["notes"].append(why)
    log(f"B-roll [{d['n']}] “{e['query']}”: {d['file']} dropped ({why})")


def _text_in_piece(svc: Services, clip: Path, focus, fit, looker: "_Looker") -> float:
    """Share of the frames of a stored piece that show printed text where it will be on screen."""
    info = svc.probe.probe(clip)
    spans = footage.crop_spans(info.get("width") or 0, info.get("height") or 0, looker.W, looker.H)
    want = focus or (0.5, 0.5)
    box = min(spans, key=lambda sp: abs(sp[0] - want[0]) + abs(sp[1] - want[1]))[2]
    if fit and len(spans) > 1:
        wide = spans[0][0] != spans[-1][0]
        a = (1 - fit) * (want[0] if wide else want[1])
        box = (a, 0.0, a + fit, 1.0) if wide else (0.0, a, 1.0, a + fit)
    _, boxes = svc.video.text_boxes(str(clip), TEXT_FPS)
    return sum(1 for b in boxes if footage.text_in(b, box) > footage.TEXT_MAX) / max(len(boxes), 1)


def _clip_id(file: str, rec: dict) -> str:
    """The source's id of a recorded clip (older records only have it in the file name: <source>_<id>_…)."""
    if rec.get("id"):
        return str(rec["id"])
    name = Path(file).stem
    prefix = f"{rec.get('source')}_"
    return name[len(prefix):].split("_")[0] if name.startswith(prefix) else ""


def _credit_overlays(plan: dict, records: dict[str, dict], s: dict) -> bool:
    """Rewrites the credit captions (`_auto: credit`): a lower third the first time each author or
    brand's footage is on screen. → whether the plan changed."""
    cutaways = plan.get("cutaways") or []
    out, seen = [], set()
    for c in cutaways:
        if c.get("_auto") == footage.CREDIT_AUTO:
            continue
        out.append(c)
        rec = records.get(str(c.get("file") or "")) if s.get("credit") and c.get("type") == "broll" else None
        if rec is None:
            continue
        label = footage.credit_label(rec)
        if label in seen:
            continue
        seen.add(label)
        where = {"at_sentence": c["at_sentence"]} if c.get("at_sentence") is not None else {"start": c.get("start", 0)}
        if c.get("from_word"):                      # with the clip, not before it
            where["from_word"] = c["from_word"]
        out.append({"type": "graphic", "template": "lower_third", "kicker": "Video", "text": label, **where,
                    "seconds": float(s["credit_seconds"]), "_auto": footage.CREDIT_AUTO})
    if out == cutaways:
        return False
    plan["cutaways"] = out
    return True


def broll_lines(result: dict, language: str = "en") -> list[str]:
    """What `sve broll` prints, in `language` (the project's; domain/broll_text.py)."""
    def tell(template: str, **values) -> str:
        return say(template, language, **values)

    cues = result["cues"]
    if not cues:
        return [tell('The plan has no broll cutaways (a [broll query="…"] cue in the script adds one).')]
    kept = sum(e["status"] == "kept" for e in cues)
    if result["dry_run"]:
        lines = [tell("B-roll (dry run, nothing downloaded): {n} cues · {kept} already have a clip", n=len(cues), kept=kept)]
    else:
        lines = [tell("B-roll: {n} cues · {fetched} fetched · {kept} already had a clip · {missing} without a clip",
                      n=len(cues), fetched=result["fetched"], kept=kept, missing=result["missing"])]
    for e in cues:
        what = f"  [{e['n']}] “{e['query']}”" if e["query"] else f"  [{e['n']}] {e.get('file')}"
        if e["status"] == "kept":
            lines.append(tell("{cue}: keeps {file}", cue=what, file=e["file"]))
        elif e["status"] == "fetched":
            score = f", {tell('match {score}', score=format(e['score'], '.2f'))}" if e.get("score") is not None else ""
            lines.append(f"{what}: {e['file']} — {e['source']}, {e.get('author') or tell('unknown author')}, "
                         f"{e.get('license') or '?'} ({e['seconds']:g} s{score})")
        elif e["status"] == "candidates":
            lines.append(tell("{cue}: would look at", cue=what))
            lines += [f"      {_describe(c, language)}" for c in e["candidates"]]
        elif e["status"] == "not_seen":
            lines.append(tell("{cue}: not looked for", cue=what))
        elif e["status"] in ("dropped", "card"):
            lines.append(tell("{cue}: no clip found", cue=what))
        else:
            lines.append(tell("{cue}: ⚠ no clip", cue=what))
        lines += [f"      · {translate(n, language)}" for n in e["notes"]]
    if not result["dry_run"] and result["fetched"]:
        lines.append(tell("Record: {file} · next: sve render <project> --draft", file=f"{footage.FOLDER}/{footage.RECORD}"))
    return lines
