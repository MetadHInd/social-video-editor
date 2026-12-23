"""Use case: check a rendered version without anyone listening or looking (`sve check`).

Reads vN/<video>.mp4 + vN/stems/*.wav + summary / plan_used / config_used (legacy Spanish files too)
and writes check.json:
  {"version": "v3", "ok": true, "errors": [...], "warnings": [...], "metrics": {...},
   "listen": ["listen/01_loud_jump.wav", ...]}
plus ≤ 3 s snippets of the worst moments in listen/ (escuchar/ with `language: es`). Everything is
written to the version folder, or to --out DIR (the version folder is then never touched).
Renders made before stems / text boxes were recorded are checked too: the checks that need them
are skipped (or estimated) and say so in metrics.notes; metrics.skipped = {check: why} lists every
check that could not run.

`check_file` runs the same checks on any video file (`sve check --video X.mp4`): it builds the
dictionary `load_version` would give from the file itself plus what is known about it (a summary like
the one of `sve audio`, text boxes, the score of its music, stems). The video is only ever read.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ..domain import check as ck
from ..domain import footage as fg
from ..domain.config import labels
from ..domain.models import UserError
from ..domain import voice_levels
from ..domain.music import beats_in_video
from ..domain.timeline import absolute_texts, compute_timeline
from .music import effective_analysis, music_analysis
from .services import Services

SR = 48000
BLOCK_AUDIO_SEC = 600       # longer renders: the audio is analysed block by block (ck.AudioScan)
BLOCK_SEC = 30.0
_MMSS = re.compile(r"(\d+):(\d+(?:\.\d+)?)")


def _seconds(mmss: str) -> float:
    m = _MMSS.match(mmss.strip())
    return int(m.group(1)) * 60 + float(m.group(2)) if m else 0.0


def shot_spans(summary: dict) -> list[dict]:
    """[{"n", "type", "start", "end", "cut"}] from the summary's shot details."""
    out = []
    for d in summary.get("shot_details", []):
        a, _, b = str(d.get("in_video", "")).partition("–")
        out.append({"n": d.get("n"), "type": d.get("type", "video"), "start": _seconds(a), "end": _seconds(b),
                    "cut": d.get("cut_sec"), "transition": d.get("transition")})
    return out


def _project_check(svc: Services, folder: Path) -> dict:
    """Current check thresholds of the project (tuned after the render); {} if it cannot be loaded."""
    try:
        return svc.projects.load(folder).cfg.get("check") or {}
    except (UserError, OSError, ValueError):
        return {}


class Checker:
    def __init__(self, svc: Services, version: dict, th: dict):
        self.svc, self.v, self.th = svc, version, th
        self.cfg, self.summary, self.plan = version["config"], version["summary"], version["plan"]
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.notes: list[str] = []
        self.skipped: dict[str, str] = {}
        self.from_file = bool(version.get("file"))      # any video (check_file), not a render of the engine
        self.platform = ck.platform_name(self.cfg["output"].get("platform"))
        self.metrics: dict = {}
        self.moments: list[dict] = []
        res = str(self.summary.get("resolution", ""))
        if "x" in res:
            self.W, self.H = (int(x) for x in res.split("x"))
        else:
            self.W, self.H = int(self.cfg["output"]["width"]), int(self.cfg["output"]["height"])
        self.spans = version.get("spans") or shot_spans(self.summary)
        self.cuts = [s["cut"] for s in self.spans[:-1] if s["cut"] is not None]

    def skip(self, check: str, why: str) -> None:
        """A check that cannot run for lack of data: said out loud, never passed in silence."""
        self.skipped[check] = why
        self.notes.append(why)

    def sound_cuts(self) -> list[float]:
        """The cuts where the sound changes too. A shot that "continues" the previous one (a long shot
        reframed between two sentences: the same source, not a sample skipped) is a cut of the picture
        only: what the level does there is the speech itself, not the edit."""
        shots = self.plan.get("shots", [])

        def straight_on(i: int) -> bool:
            if i + 1 >= len(shots) or not shots[i + 1].get("continues"):
                return False
            a, b = shots[i], shots[i + 1]
            try:
                return a.get("source") == b.get("source") and abs(float(b["start"]) - float(a["end"])) < 0.01
            except (KeyError, TypeError, ValueError):
                return False
        return [s["cut"] for i, s in enumerate(self.spans[:-1]) if s["cut"] is not None and not straight_on(i)]

    def moment(self, kind: str, t: float, severity: float, why: str) -> None:
        self.moments.append({"kind": kind, "t": round(float(t), 2), "severity": round(float(severity), 2), "why": why})

    # ── audio of the final video ─────────────────────────────────────────────
    def audio(self, video: Path) -> tuple[dict, np.ndarray]:
        th, a = self.th, self.cfg["audio"]
        L = self.svc.inspector.loudness(video)
        target, tp_max = float(a["loudness"]), float(a["true_peak"])
        I, tp = ck.finite(L["integrated"]), ck.finite(L["true_peak"])
        self.metrics["audio"] = {"integrated_lufs": I, "target_lufs": target, "true_peak_dbtp": tp,
                                 "true_peak_max": tp_max, "lra": ck.finite(L["lra"]),
                                 # what the mastering measured: the same ebur128 measurement (renders made
                                 # before it used loudnorm, which differs on very short videos)
                                 "engine_lufs": ck.finite(self.summary.get("audio", {}).get("after_lufs"))}
        if I is None or abs(I - target) > th["loudness_tolerance_lu"]:
            self.errors.append(f"integrated loudness {I} LUFS, target {target} ± {th['loudness_tolerance_lu']} LU")
        if tp is not None and tp > tp_max + 0.05:
            self.errors.append(f"true peak {tp} dBTP above {tp_max} dBTP")
        length = max([float(self.summary.get("duration_sec") or 0)] + [float(x) for x in L.get("t") or [0]][-1:])
        if length > BLOCK_AUDIO_SEC and hasattr(self.svc.inspector, "audio_blocks"):
            scan = ck.AudioScan(SR, self._splice_ranges())
            for block in self.svc.inspector.audio_blocks(video, SR, BLOCK_SEC):
                scan.feed(block)
            clips, x = scan.clipping(), None
            self.splices(scan.excerpt, scan.seconds, L)
            sil = scan.silences(th["silence_db"], th["silence_sec"])
            harsh = scan.harshness
        else:
            stereo = self.svc.inspector.audio(video, SR)
            clips = ck.clipping(np.abs(stereo).max(axis=1), SR)      # per channel, never a downmix
            self.splices(lambda a, b: stereo[a:b], len(stereo) / SR, L)
            x = stereo.mean(axis=1)
            sil = ck.silences(x, SR, th["silence_db"], th["silence_sec"])
            harsh = lambda: ck.harshness(x, SR)                     # noqa: E731
        self.metrics["audio"]["clipped_runs"] = len(clips)
        if clips:
            self.errors.append(f"clipping: {len(clips)} runs of full-scale samples (first at {clips[0][0]} s)")
            for t, n in sorted(clips, key=lambda c: -c[1])[:2]:
                self.moment("clipping", t, 10 + n, f"{n} clipped samples")
        self.metrics["audio"]["silences"] = sil
        composed = (self.cfg.get("music") or {}).get("_composed") or self.summary.get("music_composed")
        designed = [x for x in sil if ck.designed_silence(x, composed, float(th["composed_silence_max_sec"]))]
        if designed:
            self.metrics["audio"]["designed_silences"] = designed
            self.notes.append(f"{len(designed)} silence(s) inside the composed track's own silences (by design)")
        for a_, b_ in (x for x in sil if x not in designed):
            self.warnings.append(f"silence {a_:.2f}–{b_:.2f} s ({b_ - a_:.1f} s below {th['silence_db']} dBFS)")
            self.moment("silence", a_, 1 + (b_ - a_) / th["silence_sec"], f"{b_ - a_:.1f} s of silence")
        jumps = ck.cut_jumps(L["t"], L["momentary"], self.sound_cuts())
        big = [j for j in jumps if abs(j["jump_lu"]) > th["cut_jump_lu"] and not ck.pause_to_voice(j, I)]
        self.metrics["audio"]["cut_jump_max_lu"] = max((abs(j["jump_lu"]) for j in jumps), default=None)
        self.metrics["audio"]["cut_jumps"] = big
        self._jumps = big                   # reported after the stems (cut_jumps): the voice stem may explain them
        h = harsh()
        self.metrics["audio"].update(harsh_ratio=h["ratio"], harsh_worst_t=h["worst_t"],
                                     harsh_worst_ratio=h["worst_ratio"])
        if h["ratio"] > th["harsh_ratio"]:
            self.warnings.append(f"harsh mix: {h['ratio']:.0%} of the energy in 2–5 kHz (max {th['harsh_ratio']:.0%})")
        if h["worst_ratio"] is not None and h["worst_ratio"] > th["harsh_window_ratio"]:
            self.warnings.append(f"harsh moment at {h['worst_t']:.1f} s: {h['worst_ratio']:.0%} in 2–5 kHz")
            self.moment("harsh", h["worst_t"], h["worst_ratio"] / th["harsh_window_ratio"], "2–5 kHz peak")
        return L, x

    # ── AutoMix splices (playlist renders) ───────────────────────────────────
    def _splice_ranges(self) -> list[tuple[int, int]]:
        """Sample ranges splices() reads (kept in full by the block-wise scan)."""
        mix = (self.cfg.get("music") or {}).get("_automix") or {}
        return [(int(max(float(sp["start"]) - 0.5, 0) * SR), int((max(float(sp["end"]), 0.0) + 0.5) * SR) + 1)
                for sp in mix.get("splices") or []]

    def splices(self, excerpt, total: float, L: dict) -> None:
        """Around every song change of an AutoMix: no silence > splice_silence_sec, no momentary
        loudness dip > splice_dip_db below the neighbouring music, no true peak over audio.true_peak.
        excerpt(first, last) → stereo samples; total: seconds of audio."""
        mix = (self.cfg.get("music") or {}).get("_automix") or {}
        if not mix.get("splices"):
            return
        th = self.th
        sil_sec = float(th.get("splice_silence_sec", 0.3))
        dip_max = float(th.get("splice_dip_db", 2.0))
        tp_max = float(self.cfg["audio"]["true_peak"])
        t, mom = np.asarray(L["t"], float), np.asarray(L["momentary"], float)
        out = []
        for sp in mix["splices"]:
            a, b = max(float(sp["start"]), 0.0), min(float(sp["end"]), total)
            if b <= a:
                continue
            i0, i1 = int(max(a - 0.5, 0) * SR), int(min(b + 0.5, total) * SR)
            seg = excerpt(i0, i1)
            gaps = [(round(x0 + i0 / SR, 2), round(x1 + i0 / SR, 2))
                    for x0, x1 in ck.silences(seg.mean(axis=1), SR, th["silence_db"], sil_sec)]
            tp = _true_peak_db(seg)
            dip = _splice_dip(t, mom, a, b)
            res = {"t": sp["t"], "start": round(a, 2), "end": round(b, 2), "silences": gaps,
                   "true_peak_dbtp": tp, "dip_db": dip}
            out.append(res)
            for g0, g1 in gaps:
                self.warnings.append(f"AutoMix splice at {sp['t']:.1f} s: silence {g0:.2f}–{g1:.2f} s")
                self.moment("splice_gap", g0, 3, f"{g1 - g0:.1f} s gap at a song change")
            if dip is not None and dip > dip_max:
                self.warnings.append(f"AutoMix splice at {sp['t']:.1f} s: loudness dips {dip:.1f} dB "
                                     f"below the neighbouring music (max {dip_max:g})")
                self.moment("splice_dip", (a + b) / 2, 1 + dip / dip_max, f"{dip:.1f} dB dip at a song change")
            if tp is not None and tp > tp_max + 0.05:
                self.errors.append(f"AutoMix splice at {sp['t']:.1f} s: true peak {tp:+.1f} dBTP above {tp_max:+g}")
                self.moment("splice_peak", sp["t"], 5, f"true peak {tp:+.1f} dBTP at a song change")
        self.metrics["automix"] = {"splices": out}

    # ── stems: balance and typing level ──────────────────────────────────────
    def stems(self, mix: dict) -> None:
        stems = self.v["stems"]
        if not stems:
            why = ("pass --stems, or a --summary that names them" if self.from_file else
                   "not written: long render or no original sound, export.stems: true writes them"
                   if "stems" in self.summary else "rendered before stems existed")
            self.skip("stems", f"no stems ({why}): stem balance and typing level skipped")
            return
        th, audio = self.th, self.summary.get("audio", {})
        gain = ck.finite(audio.get("master_gain_db"))
        if gain is None:
            before, after = ck.finite(audio.get("before_lufs")), ck.finite(audio.get("after_lufs"))
            gain = after - before if before is not None and after is not None else 0.0
        I_mix = ck.finite(mix["integrated"], ck.SILENT_LUFS)
        L = {k: self.svc.inspector.loudness(p) for k, p in stems.items()}
        eff = {k: round(ck.finite(v["integrated"], ck.SILENT_LUFS) + gain, 1) for k, v in L.items()}
        self.metrics["stems"] = {**eff, "master_gain_db": round(gain, 2), "mix": I_mix}
        if self.plan.get("sentences") or (self.cfg.get("music") or {}).get("relative_to_voice"):
            self._voice = L.get("original")     # the original sound is a voice: it tells speech from a jump

        def worst(a: dict, b: dict, offset: float) -> tuple[float, float]:
            """Moment where stem a (+gain) is furthest above b (both audible) → (diff, t)."""
            best = (-99.0, 0.0)
            for t, ma, mb in zip(a["t"], a["momentary"], b["momentary"]):
                if ma > -60 and mb > -60 and ma + offset - mb > best[0]:
                    best = (ma + offset - mb, t - 0.2)
            return best

        if "sfx" in eff and eff["sfx"] > I_mix + th["sfx_max_vs_mix_lu"]:
            self.warnings.append(f"sound effects too loud: {eff['sfx']} LUFS vs mix {I_mix} "
                                 f"(max mix {th['sfx_max_vs_mix_lu']:+g} LU)")
            d, t = worst(L["sfx"], mix, gain)
            self.moment("sfx_loud", t, 1 + d / 6, f"sfx {d:+.1f} LU over the mix")
        if self.cfg["audio"].get("asmr") and "music" in eff and "original" in eff:
            if eff["music"] > eff["original"] + th["music_max_vs_original_lu"]:
                self.warnings.append(f"ASMR: music ({eff['music']} LUFS) masks the original sound "
                                     f"({eff['original']} LUFS)")
                d, t = worst(L["music"], L["original"], 0.0)
                self.moment("music_masks", t, 1 + d / 6, f"music {d:+.1f} LU over the original")
        if "music" in L and "original" in L and not self.cfg["audio"].get("asmr"):
            self.music_under_voice(L["original"], L["music"])
        bursts = [b for b in self.summary.get("typing") or [] if b[2] >= 3]
        if "sfx" in L and bursts:
            levels = [(ck.window_level(L["sfx"]["t"], L["sfx"]["momentary"], a, b) + gain
                       - ck.window_level(mix["t"], mix["momentary"], a, b), (a + b) / 2) for a, b, _ in bursts]
            d, t = max(levels)
            self.metrics["typing_max_vs_mix_lu"] = round(d, 1)
            if d > th["typing_max_vs_mix_lu"]:
                self.warnings.append(f"typing clicks too loud: {d:+.1f} LU vs the mix at {t:.1f} s "
                                     f"(max {th['typing_max_vs_mix_lu']:+g})")
                self.moment("typing_loud", t, 1 + (d - th["typing_max_vs_mix_lu"]) / 6, f"typing {d:+.1f} LU")

    def cut_jumps(self) -> None:
        """The loudness jumps at cuts, except where the voice stem shows speech starting or stopping
        (a pause filled by music is not near silence, so the mix alone cannot tell)."""
        th, voice = self.th, getattr(self, "_voice", None) or {}
        real = [j for j in getattr(self, "_jumps", []) if not ck.voice_starts_or_stops(j, voice.get("t") or [],
                                                                                         voice.get("momentary") or [])]
        if len(real) < len(getattr(self, "_jumps", [])):
            self.metrics["audio"]["cut_jumps_speech"] = [j for j in self._jumps if j not in real]
        self.metrics["audio"]["cut_jumps"] = real
        for j in real:
            self.warnings.append(f"loudness jump {j['jump_lu']:+.1f} LU at the cut {j['t']:.2f} s "
                                 f"({j['before']} → {j['after']} LUFS)")
            self.moment("loud_jump", j["t"], abs(j["jump_lu"]) / th["cut_jump_lu"], f"{j['jump_lu']:+.1f} LU at a cut")

    def music_under_voice(self, voice: dict, music: dict) -> None:
        """How far the music sits under the voice (both stems pre-master: the same gain), while it speaks
        and in pauses; a warning when it is closer than check.music_min_under_voice_lu while it speaks."""
        I = ck.finite(voice.get("integrated"))
        if I is None or I < -60 or not voice.get("momentary") or not music.get("momentary"):
            return
        b = voice_levels.music_balance(I, voice["momentary"], music["momentary"],
                                       ck.speech_moments(voice["momentary"], I))
        if b["speech_lu"] is None:
            return
        t = voice["t"][b["worst_i"]] - 0.2 if b["worst_i"] is not None and b["worst_i"] < len(voice["t"]) else None
        self.metrics["music_vs_voice"] = {"speech_lu": b["speech_lu"], "pause_lu": b["pause_lu"],
                                          "worst_lu": b["worst_lu"], "worst_t": None if t is None else round(t, 1)}
        lim = float(self.th["music_min_under_voice_lu"])
        if b["speech_lu"] < lim:
            self.warnings.append(f"music covers the voice: only {b['speech_lu']:+.1f} LU under it while it speaks "
                                 f"(min {lim:g})")
            if t is not None:
                self.moment("music_covers_voice", t, 1 + (lim - b["worst_lu"]) / 6,
                            f"music {b['worst_lu']:+.1f} LU under the voice")

    def typing_density(self) -> None:
        bursts = self.summary.get("typing")
        if bursts is None:
            self.skip("typing", f"typing bursts not recorded{'' if self.from_file else ' (old render)'}: "
                                "typing density skipped")
            return
        rates = [(ck.burst_rate(b), b) for b in bursts]
        rate, burst = max(rates, default=(0.0, None), key=lambda r: r[0])
        self.metrics["typing"] = {"bursts": len(bursts), "clicks": sum(b[2] for b in bursts),
                                  "max_per_sec": round(rate, 1)}
        if burst and rate > self.th["typing_max_per_sec"]:
            self.warnings.append(f"typing too dense: {rate:.0f} clicks/s at {burst[0]:.1f} s "
                                 f"(max {self.th['typing_max_per_sec']:g})")
            self.moment("typing_dense", (burst[0] + burst[1]) / 2, rate / self.th["typing_max_per_sec"],
                        f"{rate:.0f} clicks/s")

    # ── picture ──────────────────────────────────────────────────────────────
    def video(self, video: Path) -> None:
        th = self.th
        ev = self.svc.inspector.video_events(video, th["black_min_sec"], th["freeze_min_sec"])
        fades = [(s["start"] - 0.3, s["start"] + 0.5) for s in self.spans if s["transition"] == "fade_black"]
        black = [b for b in ev["black"] if not ck.overlaps((b[0], b[1]), fades)]
        black = ck.outside_output_fades(black, self.cfg.get("output") or {}, self._total(), th["black_min_sec"])
        drawn = [(s["start"], s["end"]) for s in self.spans if s["type"] in ("polaroid", "collage", "photo")]
        shots = self.plan.get("shots", [])
        frozen = [(s["start"], s["end"]) for s in self.spans
                  if s["n"] and s["n"] - 1 < len(shots)
                  and any(e.get("type") == "freeze" for e in shots[s["n"] - 1].get("effects", []))]
        freeze = [f for f in ev["freeze"] if f[1] is not None and not ck.overlaps((f[0], f[1]), drawn + frozen, -0.05)]
        self.metrics["video"] = {"black": black, "freeze": freeze, "ignored_freezes": len(ev["freeze"]) - len(freeze)}
        for a, b in black:
            self.errors.append(f"black frames {a:.2f}–{b:.2f} s")
        for a, b in freeze:
            self.warnings.append(f"frozen picture {a:.2f}–{b:.2f} s ({b - a:.1f} s)")

    def _total(self) -> float | None:
        return float(self.summary.get("duration_sec") or 0) or None

    # ── third-party footage ──────────────────────────────────────────────────
    def footage(self) -> None:
        """B-roll fetched from other people's sources: each clip within its limit, the official
        channels' share of the video, and a record (footage/credits.json) for every file."""
        used = [d for d in self.summary.get("cutaways") or [] if d.get("type") == "broll" and d.get("third_party")]
        used += [{**d, "behind": True} for d in self.summary.get("backdrops") or [] if d.get("third_party")]
        if not used:
            if self.from_file and "cutaways" not in self.summary:
                self.skip("footage", "no record of its clips: third-party footage check skipped")
            return
        total = self._total() or 0.0
        found = fg.issues(used, total, fg.settings(self.cfg))
        seconds: dict[str, float] = {}
        for d in used:
            kind = d.get("kind") or fg.STOCK
            seconds[kind] = round(seconds.get(kind, 0.0) + float(d["end"]) - float(d["start"]), 2)
        self.metrics["footage"] = {"clips": len(used), "seconds": seconds, "issues": [code for code, _ in found]}
        self.warnings += [message for _, message in found]

    def texts(self) -> None:
        boxes = self.summary.get("text_boxes")
        if boxes is None and not self.plan.get("shots") and self.from_file:
            self.skip("safe_zone", f"{self.v.get('no_boxes') or 'no text boxes'} (pass --texts): "
                                   "safe-zone check skipped")
            return
        if boxes is None:
            try:
                tl = compute_timeline(self.plan, self.cfg)
                texts = absolute_texts(self.plan, tl)
            except Exception as e:          # a very old plan the current engine cannot place
                self.skip("safe_zone", f"text boxes not recorded and not estimable ({e}): safe-zone check skipped")
                return
            boxes = ck.estimated_boxes(texts, self.cfg["texts"]["styles"], self.W, self.H)
            self.notes.append("text boxes not recorded (old render): estimated from the styles (no right-edge check)")
        issues = ck.box_issues(boxes, self.W, self.H, self.th)
        self.metrics["text_boxes"] = {"count": len(boxes), "outside_safe_zone": len(issues),
                                      "zone": ck.safe_zone(self.W, self.H, self.th)["orientation"],
                                      "issues": [{k: i[k] for k in ("text", "start", "end", "issues") if k in i}
                                                 for i in issues]}
        for i in issues:
            self.warnings.append(f"text \"{i['text'][:30]}\" ({i['start']:.1f}–{i['end']:.1f} s) outside the safe "
                                 f"zone: {', '.join(i['issues'])}" + (" (estimated)" if i["estimated"] else ""))

    # ── music, duration ──────────────────────────────────────────────────────
    def beats(self, folder: Path, total: float) -> None:
        mus = self.summary.get("music")
        if not mus or not self.cuts:
            self.skip("beats", f"no {'cuts' if mus and self.from_file else 'music'}: cut-to-beat check skipped")
            return
        if (self.cfg.get("music") or {}).get("_automix"):           # playlist: the mix's own beat grid
            tl = self.svc.projects.read_json(Path(self.v["dir"]) / "automix.json")
            if not isinstance(tl, dict) or not tl.get("beats"):
                self.skip("beats", "AutoMix timeline (automix.json) missing: cut-to-beat check skipped")
                return
            tempos = [s.get("tempo") for s in tl.get("songs", []) if s.get("tempo")]
            self._beat_deviation([b for b in tl["beats"] if 0 <= b <= total + 1],
                                 round(float(np.median(tempos)), 2) if tempos else None)
            return
        composed = (self.cfg.get("music") or {}).get("_composed") or self.summary.get("music_composed")
        if composed:                                                # music.file: compose — the composer's own grid
            self._beat_deviation(ck.composed_beats(composed, total), composed.get("bpm"))
            return
        try:
            path = self.svc.projects.find_music(self.cfg["music"], folder)
        except UserError:
            path = None
        if not path:
            self.skip("beats", f"music file {mus.get('file')} not found: cut-to-beat check skipped")
            return
        am = effective_analysis(music_analysis(self.svc, path, folder / "cache", save=False), self.cfg["music"])
        beats = beats_in_video(am, float(mus.get("start_sec") or 0), total)
        self._beat_deviation(beats, am.get("tempo"))

    def _beat_deviation(self, beats: list[float], tempo) -> None:
        dev = ck.beat_deviation(self.cuts, beats, bool(self.cfg["music"].get("half_beats", True)))
        if not dev:
            return
        med = float(np.median(dev))
        judged = ck.cuts_follow_beat(self.cfg.get("music"), self.plan.get("shots"))
        self.metrics["beats"] = {"tempo": tempo, "cuts": len(dev), "median_ms": round(med * 1000),
                                 "max_ms": round(max(dev) * 1000), "judged": judged}
        if not judged:                      # the cuts follow the voice (music.cuts_on_beat: false): nothing to fix
            self.notes.append("the cuts follow the voice, not the beat (music.cuts_on_beat: false): not judged")
            return
        tol = self.th["beat_tolerance_sec"]
        if med > tol:
            self.warnings.append(f"cuts off the beat: median {med * 1000:.0f} ms (max {tol * 1000:.0f} ms)")
        for c, d in zip(self.cuts, dev):
            if d > 2 * tol:
                self.moment("off_beat", c, d / tol / 2, f"cut {d * 1000:.0f} ms off the beat")

    def duration(self, total: float) -> None:
        """duration.max / duration.target null or 0 → not checked. A slideshow fitted to its music
        (photo.fit_to_music) lasts as long as the music: only reported. The platform's limits are always
        checked when there is a platform."""
        d = self.cfg.get("duration") or {}
        target, mx = _limit(d.get("target", 30)), _limit(d.get("max", 60))
        p = ck.platform_findings(total, self.platform, self.W, self.H)
        self.metrics["duration"] = {"sec": round(total, 2), "target": target, "max": mx,
                                    "strict": bool(d.get("strict")),
                                    **{k: p[k] for k in ("platform", "assumed", "max_sec", "advise_sec")}}
        self.errors += p["errors"]
        self.warnings += p["warnings"]
        self.notes += p["notes"]
        if p["platform"] is None:
            self.skip("platform", "no platform (--platform or output.platform): its length limit not checked")
        fitted = bool((self.cfg.get("photo") or {}).get("fit_to_music")) and \
            any(s.get("type") == "photo" for s in self.plan.get("shots", []))
        if fitted:
            self.notes.append("photos fitted to the music: the duration follows the music (not checked)")
            return
        errors, warnings = ck.length_findings(total, target, mx, bool(d.get("strict")),
                                              float(self.th["duration_tolerance"]))
        self.errors += errors
        self.warnings += warnings


def _limit(v) -> float | None:
    """A duration limit from the recipe: null / 0 / false → None (no limit)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def _true_peak_db(x: np.ndarray) -> float | None:
    """4x-oversampled peak (dBTP) of a short stereo excerpt."""
    if not len(x):
        return None
    from scipy.signal import resample_poly
    peak = float(np.abs(resample_poly(x.astype(np.float64), 4, 1, axis=0)).max())
    return round(20 * np.log10(peak), 2) if peak > 0 else None


def _splice_dip(t: np.ndarray, mom: np.ndarray, a: float, b: float, side: float = 5.0) -> float | None:
    """How far the quietest second inside [a, b] falls below the quieter of the music around it
    (energy means of the momentary loudness, [a − 1 − side, a − 1] and [b + 1, b + 1 + side])."""
    def level(lo: float, hi: float) -> float | None:
        m = (t >= lo) & (t < hi) & np.isfinite(mom) & (mom > -70)
        return float(10 * np.log10(np.mean(10 ** (mom[m] / 10)))) if m.sum() >= 3 else None

    sides = [v for v in (level(a - 1 - side, a - 1), level(b + 1, b + 1 + side)) if v is not None]
    inside = [v for v in (level(x, x + 1.0) for x in np.arange(a, max(b - 1.0, a) + 1e-9, 0.5)) if v is not None]
    if not sides or not inside:
        return None
    return round(min(sides) - min(inside), 2)


def check_version(svc: Services, project: str, version: str | None = None,
                  out: str | Path | None = None, platform: str | None = None) -> tuple[dict, list[str]]:
    """Runs every check → (check.json content, notes). Writes check.json + snippets to `out` or the version.
    platform: checked against this one instead of the version's output.platform."""
    if svc.inspector is None:
        raise UserError("No render inspector configured")
    folder = svc.projects.resolve(project)
    v = svc.projects.load_version(folder, version)
    if v["video"] is None:
        raise UserError(f"No video in {v['dir']}")
    out_dir = Path(out).expanduser().absolute() if out else v["dir"]
    _can_write(svc, out_dir, v["config"])
    if platform:
        v["config"]["output"]["platform"] = platform
    th = ck.thresholds(v["config"].get("check"), _project_check(svc, folder))
    c = Checker(svc, v, th)
    total = float(v["summary"].get("duration_sec") or 0) or None
    mix = _sound(c, v["video"])
    total = total or (mix["t"][-1] if mix["t"] else 0.0)
    c.typing_density()
    c.video(v["video"])
    c.texts()
    c.footage()
    c.beats(folder, total)
    c.duration(total)
    return _finish(c, out_dir, total)


def _listen_name(cfg: dict) -> str:
    return labels(cfg.get("language", "es"))["listen"]


def _can_write(svc: Services, out_dir: Path, cfg: dict) -> None:
    """Said before the analysis (minutes of a long video), not when its report cannot be written."""
    for d in (out_dir, out_dir / _listen_name(cfg)):
        problem = svc.projects.folder_problem(d)
        if problem:
            raise UserError(f"The report cannot be written: {problem}. Pass another folder with --out DIR")


def _sound(c: Checker, video: Path) -> dict:
    """Every check of the sound → the loudness series of the mix."""
    mix, _ = c.audio(video)
    c.stems(mix)
    c.cut_jumps()
    return mix


def _finish(c: Checker, out_dir: Path, total: float, sound: bool = True) -> tuple[dict, list[str]]:
    """Writes the snippets of the worst moments (sound=False: a video without audio has none) and check.json."""
    svc, v, th = c.svc, c.v, c.th
    sub = _listen_name(v["config"])
    listen_dir = out_dir / sub
    for kind in ck.MOMENT_KINDS:                  # stale snippets of an earlier check, and nothing else
        svc.projects.clear_files(listen_dir, f"[0-9][0-9]_{kind}.wav")
    listen = []
    picks = ck.pick_moments(c.moments, int(th["listen_max"])) if sound else []
    for i, m in enumerate(picks, 1):
        start, dur = ck.snippet_window(m["t"], float(th["listen_sec"]), total)
        name = f"{i:02d}_{m['kind']}.wav"
        svc.inspector.snippet(v["video"], start, dur, listen_dir / name)
        listen.append(f"{sub}/{name}")
        m["file"], m["start"] = f"{sub}/{name}", start
    c.metrics["moments"] = picks
    c.metrics["notes"] = c.notes
    c.metrics["skipped"] = c.skipped
    c.metrics["thresholds"] = th
    result = {"version": v["name"], "ok": not c.errors, "errors": c.errors, "warnings": c.warnings,
              "metrics": c.metrics, "listen": listen}
    svc.projects.write_json(out_dir / "check.json", result)
    return result, c.notes


# ── any video file ───────────────────────────────────────────────────────────

CHECK_DIR = "_check"         # <video stem>_check/ next to the video: check.json + listen/
STEM_NAMES = ("original", "music", "sfx")
NOT_FOLDERS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".json", ".wav")


def _json(svc: Services, path, flag: str, hint: str):
    p = Path(path).expanduser()
    data = svc.projects.read_json(p)
    if data is None:
        raise UserError(f"{flag}: {p} {'is not valid JSON' if svc.projects.exists(p) else 'does not exist'}; "
                        f"pass {hint}")
    return data


def _file_info(svc: Services, video: Path) -> dict:
    if not svc.projects.exists(video):
        raise UserError(f"--video: {video} does not exist")
    try:
        info = svc.probe.probe(video)
    except Exception as e:                     # ffprobe could not read it
        raise UserError(f"--video: {video.name} could not be read as a video: pass an .mp4 / .mov file") from e
    if not info.get("width") or not float(info.get("duration") or 0) > 0:
        raise UserError(f"--video: {video.name} has no picture or no length: pass a finished video")
    return info


def _file_summary(svc: Services, video: Path, given, total: float) -> tuple[dict, Path, list[str], list[str]]:
    """(summary, its folder, notes, warnings): --summary, or the one `sve audio` leaves next to the video.

    Given by hand it is used (a mistake in it is explained). Found by itself, only when it is surely about
    this very file: same name and length, and the video's own SHA-256 when it carries one (copies keep it,
    whatever their dates), else written after the video. An old one would judge the video by the wrong
    loudness target."""
    path = Path(given).expanduser().absolute() if given else video.with_suffix(".summary.json")
    if given:
        raw = _json(svc, path, "--summary", ck.SUMMARY_HINT)
        data = ck.parse_summary(svc.projects.translate_summary(raw), total, f"--summary: {path.name}")
        said = data.get("duration_sec")
        other = said is not None and abs(float(said) - total) > 0.5
        return data, path.parent, [], [f"{path.name} describes a video of {said} s and this one lasts {total:.1f} s: "
                                       "is it its summary?"] if other else []
    if not svc.projects.exists(path):
        return {}, video.parent, [], []

    def ignored(why: str):
        return {}, video.parent, [], [f"{path.name}, next to the video, {why}: ignored (to use it anyway: "
                                      f"--summary {path.name})"]
    try:
        data = ck.parse_summary(svc.projects.translate_summary(svc.projects.read_json(path)), total, path.name)
    except UserError as e:
        return {}, video.parent, [], [f"next to the video, ignored — {e}"]
    if data.get("video") != video.name or abs(float(data.get("duration_sec", -1)) - total) > 0.5:
        return ignored("does not say it is about it (its name and length)")
    if data.get("video_sha256"):
        if data["video_sha256"] != svc.projects.file_hash(video):
            return ignored("is about an earlier version of the file")
    else:
        written, made = (svc.probe.fingerprint(p)["mtime_ns"] or 0 for p in (path, video))
        if written < made:
            return ignored("is older than it")
    return data, path.parent, [f"read with {path.name}, found next to the video"], []


def _file_stems(svc: Services, folder, summary: dict, base: Path) -> tuple[dict, list[str]]:
    """({original, music, sfx: wav}, notes): the folder of --stems, or the ones the summary names."""
    if folder:
        d = Path(folder).expanduser()
        found = {k: d / f"{k}.wav" for k in STEM_NAMES if svc.projects.exists(d / f"{k}.wav")}
        if not found:
            raise UserError(f"--stems: {d} has none of original.wav, music.wav, sfx.wav")
        return found, []
    named = {k: base / str(f) for k, f in (summary.get("stems") or {}).items() if k in STEM_NAMES}
    lost = [k for k, p in named.items() if not svc.projects.exists(p)]
    return ({k: p for k, p in named.items() if k not in lost},
            [f"stems the summary names and are not there: {', '.join(lost)}"] if lost else [])


def check_file(svc: Services, video, texts=None, summary=None, score=None, stems=None,
               platform: str | None = None, out=None) -> tuple[dict, list[str]]:
    """The checks of `check_version` on any video file → (check.json content, notes).

    video: read only. texts / summary / score: JSON files (ck.BOXES_HINT, a render's or sve audio's
    summary, ck.SCORE_HINT); stems: a folder with original / music / sfx .wav; out: folder for
    check.json and the snippets (default <video stem>_check/ next to the video). The settings are the
    base recipe's, with the loudness and true peak a summary says it was mastered to; size and length are
    always the file's own. Without shots in the summary, the cuts are the scenes detected."""
    if svc.inspector is None:
        raise UserError("No render inspector configured")
    video = Path(video).expanduser().absolute()         # "-x.mp4" would be an option to FFmpeg
    out_dir = Path(out).expanduser().absolute() if out else video.with_name(video.stem + CHECK_DIR)
    if out_dir.suffix.lower() in NOT_FOLDERS:
        raise UserError(f"--out: {out_dir.name} is a file name; pass a folder for check.json and the snippets")
    cfg = svc.recipes.load("base")
    cfg["output"]["platform"] = ck.platform_name(platform)
    info = _file_info(svc, video)
    _can_write(svc, out_dir, cfg)
    total = float(info["duration"])
    size = (int(info["width"]), int(info["height"]))
    data, base, notes, warnings = _file_summary(svc, video, summary, total)
    no_boxes = None
    if data.get("text_boxes") and not texts:            # drawn at the summary's size, not this copy's
        drawn = ck.frame_size(data.get("resolution"))
        data["text_boxes"] = ck.scale_boxes(data["text_boxes"], drawn, size) if drawn else None
        if data["text_boxes"] is None:
            no_boxes = (f"the text boxes of the summary are for a {drawn[0]}x{drawn[1]} picture and this one is "
                        f"{size[0]}x{size[1]}" if drawn else "the summary does not say the size its text boxes are for")
    data = {**data, "video": video.name, "duration_sec": round(total, 2), "resolution": f"{size[0]}x{size[1]}"}
    mastered = data.get("audio") or {}
    for key, said in (("loudness", "target_lufs"), ("true_peak", "true_peak_target")):
        if ck.finite(mastered.get(said)) is not None:
            cfg["audio"][key] = float(mastered[said])
    if texts:
        data["text_boxes"] = ck.parse_boxes(_json(svc, texts, "--texts", ck.BOXES_HINT), total)
    if score:
        data["music_composed"] = ck.parse_score(_json(svc, score, "--score", ck.SCORE_HINT))
        data["music"] = data.get("music") or {"file": Path(score).name, "start_sec": 0.0}
    tracks, lost = _file_stems(svc, stems, data, base)
    spans = shot_spans(data)
    if not spans:
        try:
            spans = ck.scene_spans(svc.video.scenes(str(video), float(cfg["analysis"]["scene_threshold"])), total)
        except Exception as e:                 # the detector cannot open it: the rest is still checked
            lost.append(f"cuts could not be detected ({e}): nothing is checked at the cuts")
        else:
            n = sum(s["cut"] is not None for s in spans)        # [] = one single shot, or it could not run
            notes.append(f"{n} cuts found by scene detection" if n else
                         "no cuts found by scene detection (one shot, or it could not read the video)")

    c = Checker(svc, {"dir": video.parent, "name": video.name, "video": video, "summary": data, "plan": {},
                      "config": cfg, "stems": tracks, "spans": spans, "file": True, "no_boxes": no_boxes}, ck.thresholds(cfg.get("check")))
    c.notes += notes + lost
    c.warnings += warnings
    sound = bool(info.get("has_audio"))
    if sound:
        _sound(c, video)
        if tracks and not {"original", "music"} <= set(tracks):
            c.skip("music_vs_voice", "without both the original and the music stem: music under the voice skipped")
    else:
        c.warnings.append("the video has no audio track")
        c.skip("audio", "no audio track: loudness, clipping, silences, harshness and stems skipped")
    c.typing_density()
    c.video(video)
    c.texts()
    c.footage()
    if score:
        c.beats(video.parent, total)
    else:                                       # nobody said the cuts should be on a beat
        c.skip("beats", "no score (pass --score): cut-to-beat check skipped")
    c.duration(total)
    return _finish(c, out_dir, total, sound)
