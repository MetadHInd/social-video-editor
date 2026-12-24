"""Automatic review of a rendered version (`sve check`): pure measurements and verdicts.

The adapters decode audio / run FFmpeg detectors; this module turns numbers into findings:
loudness, true peak, clipping, silences, loudness jumps at cuts, stem balance, typing clicks,
harshness, black / frozen frames, cuts vs beats, text boxes vs the safe zone and duration.
Thresholds: recipe section `check:` (DEFAULTS below are used for anything missing, e.g. old renders).
"""
from __future__ import annotations

import math
import re

import numpy as np

from .models import UserError

DEFAULTS = {
    "loudness_tolerance_lu": 1.0,     # integrated loudness within ±1 LU of audio.loudness
    "silence_db": -50.0,              # below this (dBFS RMS, 50 ms windows) is silence…
    "silence_sec": 0.5,               # …reported when longer than this
    "composed_silence_max_sec": 1.5,  # a silence inside a composed track's own silence is by design up to this
    "cut_jump_lu": 8.0,               # momentary loudness jump across a cut
    "sfx_max_vs_mix_lu": -6.0,        # sound-effect stem at most mix − 6 LU
    "music_max_vs_original_lu": 0.0,  # ASMR mode: music no louder than the original sound
    "music_min_under_voice_lu": 6.0,  # with voice: the music at least this far under it while it speaks
    "typing_max_per_sec": 20.0,       # keystroke clicks per second inside a typing burst
    "typing_max_vs_mix_lu": -6.0,     # typing clicks at most mix − 6 LU
    "harsh_ratio": 0.35,              # share of 2–5 kHz energy (60 Hz–16 kHz) of the whole mix
    "harsh_window_ratio": 0.55,       # …or of any 1 s window
    "black_min_sec": 0.1,
    "freeze_min_sec": 1.0,
    "beat_tolerance_sec": 0.05,       # median cut-to-beat deviation
    "safe_top": 0.06,                 # portrait / square: text boxes inside [safe_top, safe_bottom]·H…
    "safe_bottom": 0.78,
    "safe_right": 0.08,               # …and off the right 8 % where TikTok's buttons are…
    "right_rail": [0.35, 0.85],       # …(that column spans this part of the height)
    "duration_tolerance": 0.25,       # ±25 % of duration.target (over duration.max: a warning, see length_findings)
    "listen_max": 6,                  # snippets of the worst moments
    "listen_sec": 3.0,
}
SILENT_LUFS = -70.0
# Landscape output (W > H): generic title-safe area, no app buttons. A `check:` section may override
# them with the same keys (they are not in DEFAULTS / base.yaml).
LANDSCAPE_SAFE = {
    "landscape_safe_top": 0.05,       # text boxes inside [top, bottom]·H …
    "landscape_safe_bottom": 0.90,
    "landscape_safe_side": 0.05,      # … and this far from the left and right edges
}


# How long a video may be on each platform (sources quoted in docs/RESEARCH.md §5; checked 2026-12-22).
#   max_sec: the platform does not take it (or not as that format) → error
#   advise_sec: it is taken, but `advise` happens → warning
PLATFORM_LIMITS = {
    "tiktok": {"max_sec": 3600, "advise_sec": 600,
               "advise": "TikTok sets the longest upload per account and its in-app camera stops at 10 min",
               "source": "https://www.tiktok.com/creator-academy/article/power-of-tiktok-studio-web",
               "checked": "2026-12-22"},
    # reels: the source supports the 3 min threshold; the 20 min maximum is stated by third parties (RESEARCH.md §5)
    "reels": {"max_sec": 1200, "advise_sec": 180,
              "advise": "Instagram does not recommend reels over 3 min to people who do not follow the account",
              "source": "https://creators.instagram.com/faq", "checked": "2026-12-22"},
    "shorts": {"max_sec": 180, "advise_sec": None, "advise": None,
               "source": "https://support.google.com/youtube/answer/15424877", "checked": "2026-12-22"},
    "youtube": {"max_sec": 43200, "advise_sec": 900,
                "advise": "YouTube takes more than 15 min only from verified accounts",
                "source": "https://support.google.com/youtube/answer/71673", "checked": "2026-12-22"},
}
LENGTH_SLACK = 0.1           # a container is a few ms longer than its picture (the last AAC frame)


def platform_name(value) -> str | None:
    """output.platform / --platform → a key of PLATFORM_LIMITS, None when unset. Anything else is a mistake."""
    if value in (None, False, "", "none"):
        return None
    name = str(value).strip().lower()
    if name not in PLATFORM_LIMITS:
        raise UserError(f"Unknown platform '{value}' (output.platform, --platform). "
                        f"Options: {', '.join(PLATFORM_LIMITS)}")
    return name


def platform_findings(total: float, platform: str | None, W: int, H: int) -> dict:
    """What the platform says about a video of `total` seconds: {"platform", "assumed", "max_sec",
    "advise_sec", "errors", "warnings", "notes"}. A landscape video without a platform is taken as a
    YouTube one ("assumed": its advice is then only a note); a vertical / square one has no default."""
    assumed = platform is None and W > H
    name = "youtube" if assumed else platform
    out: dict = {"platform": name, "assumed": assumed, "max_sec": None, "advise_sec": None,
                 "errors": [], "warnings": [], "notes": []}
    if name is None:
        return out
    lim = PLATFORM_LIMITS[name]
    out.update(max_sec=lim["max_sec"], advise_sec=lim["advise_sec"])
    if total > lim["max_sec"] + LENGTH_SLACK:
        out["errors"].append(f"duration {total:.1f} s over the {lim['max_sec']} s {name} accepts")
    elif lim["advise_sec"] and total > lim["advise_sec"] + LENGTH_SLACK:
        out["notes" if assumed else "warnings"].append(f"duration {total:.1f} s: {lim['advise']}")
    if name == "shorts" and W > H:
        out["warnings"].append("wider than tall: YouTube publishes it as a normal video, not as a Short")
    if name == "youtube" and W <= H and total <= PLATFORM_LIMITS["shorts"]["max_sec"] + LENGTH_SLACK:
        out["notes"].append("vertical or square and up to 3 min: YouTube publishes it as a Short")
    return out


def length_findings(total: float, target: float | None, longest: float | None, strict: bool,
                    tolerance: float) -> tuple[list[str], list[str]]:
    """(errors, warnings) of the recipe's own length: over duration.max is a warning (an error with
    duration.strict), else far from duration.target a warning. None = not checked."""
    if longest is not None and total > longest:
        message = f"duration {total:.1f} s over the maximum {longest:g} s"
        return ([message], []) if strict else ([], [message])
    if target is not None and abs(total - target) > tolerance * target:
        return [], [f"duration {total:.1f} s vs target {target:g} s (± {tolerance:.0%})"]
    return [], []


# ── a video file without a project (sve check --video) ───────────────────────

BOXES_HINT = ('a list like [{"text": "Hello", "x": 90, "y": 400, "w": 800, "h": 120, "start": 0, "end": 2.5}] '
              '(pixels of the video, seconds), or a summary.json with "text_boxes"')
SCORE_HINT = ('the music_composed of a summary.json, a *_origin.json written with a composed track, or '
              '{"beats": [0.5, 1.0, …]} (seconds of the video)')


def parse_boxes(data, total: float, name: str = "--texts") -> list[dict]:
    """The text boxes of --texts, checked. start / end left out = the whole video."""
    rows = data.get("text_boxes") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows:
        raise UserError(f"{name}: there are no text boxes in it; write {BOXES_HINT}")
    out = []
    for i, b in enumerate(rows, 1):
        if not isinstance(b, dict):
            raise UserError(f"{name}: box {i} is not an object; write {BOXES_HINT}")
        n = {k: finite(b.get(k)) for k in ("x", "y", "w", "h")}
        n["start"], n["end"] = finite(b.get("start", 0.0)), finite(b.get("end", total))
        bad = [k for k, v in n.items() if v is None]
        if bad:
            raise UserError(f"{name}: box {i} needs a number in {', '.join(bad)}; write {BOXES_HINT}")
        if n["w"] <= 0 or n["h"] <= 0 or n["end"] < n["start"]:
            raise UserError(f"{name}: box {i} needs w and h over 0 and an end after its start")
        out.append({**b, **n, "text": str(b.get("text", ""))})
    return out


SUMMARY_HINT = "the summary.json of a render or the .summary.json of sve audio"


def frame_size(resolution) -> tuple[int, int] | None:
    """"1080x1920" → (1080, 1920); None when it is not that."""
    m = re.fullmatch(r"([1-9]\d*)x([1-9]\d*)", str(resolution or "").strip())
    return (int(m[1]), int(m[2])) if m else None


def scale_boxes(boxes: list[dict], size: tuple[int, int], to: tuple[int, int]) -> list[dict] | None:
    """Text boxes drawn in a picture of `size`, in the pixels of a copy of `to`; None when the copy has
    another shape (cropped or padded: where the texts ended up is unknown)."""
    if abs(size[0] * to[1] / (size[1] * to[0]) - 1) > 0.02:           # even sizes round a little
        return None
    kx, ky = to[0] / size[0], to[1] / size[1]
    return [{**b, "x": b["x"] * kx, "w": b["w"] * kx, "y": b["y"] * ky, "h": b["h"] * ky} for b in boxes]


def parse_summary(data, total: float, name: str) -> dict:
    """A summary written by somebody else's hands: every part `sve check` reads has the shape it expects,
    or a UserError that names the part. Parts that are missing stay missing."""
    def wrong(part: str, want: str):
        return UserError(f"{name}: \"{part}\" must be {want}; pass {SUMMARY_HINT}")

    if not isinstance(data, dict):
        raise UserError(f"{name}: it is not a summary; pass {SUMMARY_HINT}")
    out = {k: v for k, v in data.items() if v is not None}
    for part in ("audio", "stems", "music", "music_composed"):
        if part in out and not isinstance(out[part], dict):
            raise wrong(part, "an object")
    for part in ("shot_details", "cutaways", "typing", "text_boxes"):
        if part in out and not isinstance(out[part], list):
            raise wrong(part, "a list")
    if "duration_sec" in out and finite(out["duration_sec"]) is None:
        raise wrong("duration_sec", "a number of seconds")
    if "resolution" in out and frame_size(out["resolution"]) is None:
        raise wrong("resolution", 'a size like "1080x1920"')
    for key in ("target_lufs", "true_peak_target"):
        if (out.get("audio") or {}).get(key) is not None and finite(out["audio"][key]) is None:
            raise wrong(f"audio.{key}", "a number")
    if any(not isinstance(f, str) for f in (out.get("stems") or {}).values()):
        raise wrong("stems", "an object of file names")
    for d in out.get("shot_details") or []:
        if not isinstance(d, dict) or not isinstance(d.get("n", 0), int) or (
                d.get("cut_sec") is not None and finite(d["cut_sec"]) is None):
            raise wrong("shot_details", "a list of shots, with numbers in n and cut_sec")
    for b in out.get("typing") or []:
        if not isinstance(b, (list, tuple)) or len(b) != 3 or any(finite(x) is None for x in b):
            raise wrong("typing", "a list of [start, end, count]")
    for d in out.get("cutaways") or []:
        if not isinstance(d, dict) or not isinstance(d.get("kind") or "", str) or (
                d.get("type") == "broll" and None in (finite(d.get("start")), finite(d.get("end")))):
            raise wrong("cutaways", "a list of cutaways, with numbers in start and end")
    out["shot_details"] = [{**d, **({"cut_sec": float(d["cut_sec"])} if d.get("cut_sec") is not None else {})}
                           for d in out.get("shot_details") or []]
    if "typing" in out:
        out["typing"] = [[float(a), float(b), int(float(n))] for a, b, n in out["typing"]]
    if "cutaways" in out:
        out["cutaways"] = [{**d, **{k: float(d[k]) for k in ("start", "end") if finite(d.get(k)) is not None}}
                           for d in out["cutaways"]]
    if out.get("text_boxes"):
        out["text_boxes"] = parse_boxes(out["text_boxes"], total, f"{name}: text_boxes")
    if out.get("music_composed"):
        out["music_composed"] = parse_score(out["music_composed"], f"{name}: music_composed")
    return out


def parse_score(data, name: str = "--score") -> dict:
    """The beat grid of --score as a summary's `music_composed`: {"bpm", "sections": [[kind, start,
    end]], "beats"}. Takes a score, a proof of origin, a summary (its music_composed) or bare beats."""
    if isinstance(data, dict) and isinstance(data.get("music_composed"), dict):
        data = data["music_composed"]
    if not isinstance(data, dict):
        raise UserError(f"{name}: it is not a score; pass {SCORE_HINT}")
    sections = []
    for s in data.get("sections") or []:
        row = [s.get("kind"), s.get("start"), s.get("end")] if isinstance(s, dict) else s
        if not isinstance(row, (list, tuple)) or len(row) != 3 or finite(row[1]) is None or finite(row[2]) is None:
            raise UserError(f"{name}: a section needs kind, start and end; pass {SCORE_HINT}")
        sections.append([str(row[0]), float(row[1]), float(row[2])])
    beats = data.get("beats") or []
    if not isinstance(beats, list) or any(finite(b) is None for b in beats):
        raise UserError(f"{name}: beats must be a list of seconds; pass {SCORE_HINT}")
    bpm = finite(data.get("bpm"))
    if not beats and not (sections and bpm and bpm > 0):
        raise UserError(f"{name}: there are no beats in it; pass {SCORE_HINT}")
    return {**data, "bpm": bpm, "sections": sections, "beats": sorted(float(b) for b in beats)}


def scene_spans(scenes: list, total: float) -> list[dict]:
    """The shots of a file nobody described, from its detected scenes, shaped like the summary's."""
    return [{"n": i, "type": "video", "start": float(a), "end": float(b),
             "cut": float(b) if float(b) < total - 0.05 else None, "transition": None}
            for i, (a, b) in enumerate(scenes, 1)]


def thresholds(*layers: dict | None) -> dict:
    out = dict(DEFAULTS)
    for layer in layers:
        out.update({k: v for k, v in (layer or {}).items() if v is not None})
    return out


def finite(x, default=None):
    """float(x) unless it is missing / -inf / nan."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def energy_mean_db(values) -> float:
    """Mean of loudness values (dB / LUFS) in the energy domain."""
    v = np.asarray([x for x in values if x is not None and x > -120], float)
    if not len(v):
        return SILENT_LUFS
    return float(10 * np.log10(np.mean(10 ** (v / 10))))


# ── audio signal ─────────────────────────────────────────────────────────────

def rms_db(x: np.ndarray, sr: int, win: float = 0.05) -> tuple[np.ndarray, float]:
    """RMS level (dBFS) in consecutive windows → (levels, window seconds)."""
    hop = max(int(sr * win), 1)
    n = len(x) // hop
    if n == 0:
        return np.zeros(0), win
    frames = x[: n * hop].reshape(n, hop)
    return 20 * np.log10(np.sqrt(np.mean(frames ** 2, axis=1)) + 1e-10), hop / sr


def silences(x: np.ndarray, sr: int, threshold_db: float, min_sec: float) -> list[tuple[float, float]]:
    """Stretches quieter than threshold_db for longer than min_sec → [(start, end)]."""
    db, step = rms_db(x, sr)
    return silences_from_db(db, step, threshold_db, min_sec)


def silences_from_db(db: np.ndarray, step: float, threshold_db: float, min_sec: float) -> list[tuple[float, float]]:
    """silences() from the RMS levels of consecutive windows of `step` seconds."""
    out, start = [], None
    for i, quiet in enumerate(list(db < threshold_db) + [False]):
        if quiet and start is None:
            start = i
        elif not quiet and start is not None:
            if (i - start) * step > min_sec:
                out.append((round(start * step, 2), round(i * step, 2)))
            start = None
    return out


def clipping(x: np.ndarray, sr: int, level: float = 0.999, min_run: int = 2) -> list[tuple[float, int]]:
    """Runs of ≥ min_run consecutive samples at full scale → [(second, length)]."""
    hot = np.abs(x) >= level
    if not hot.any():
        return []
    d = np.diff(np.concatenate([[0], hot.astype(np.int8), [0]]))
    starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
    return [(round(s / sr, 3), int(e - s)) for s, e in zip(starts, ends) if e - s >= min_run]


def band_ratio(x: np.ndarray, sr: int, lo: float = 2000, hi: float = 5000,
               full: tuple[float, float] = (60, 16000), n_fft: int = 4096) -> float:
    """Share of the energy between lo and hi Hz (Welch average, Hann window)."""
    if len(x) < n_fft:
        x = np.pad(x, (0, n_fft - len(x)))
    hop = n_fft // 2
    n = 1 + (len(x) - n_fft) // hop
    win = np.hanning(n_fft)
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    spec = (np.abs(np.fft.rfft(x[idx] * win, axis=1)) ** 2).mean(axis=0)
    f = np.fft.rfftfreq(n_fft, 1 / sr)
    total = spec[(f >= full[0]) & (f < full[1])].sum()
    return float(spec[(f >= lo) & (f < hi)].sum() / total) if total > 0 else 0.0


def harshness(x: np.ndarray, sr: int, win: float = 1.0, floor_db: float = -45) -> dict:
    """2–5 kHz energy share: whole mix + worst 1 s window (ignoring near-silent windows)."""
    out = {"ratio": round(band_ratio(x, sr), 3), "worst_t": None, "worst_ratio": None}
    n = int(sr * win)
    best = (-1.0, None)
    for i in range(0, max(len(x) - n, 0) + 1, n // 2):
        seg = x[i:i + n]
        if 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-10) < floor_db:
            continue
        r = band_ratio(seg, sr, n_fft=2048)
        if r > best[0]:
            best = (r, i / sr)
    if best[1] is not None:
        out.update(worst_t=round(best[1] + win / 2, 2), worst_ratio=round(best[0], 3))
    return out


class AudioScan:
    """The whole-track measurements of `sve check` (clipping per channel, silences, harshness) fed
    block by block, so a long render is never decoded into memory at once. Same windows as
    clipping / silences / harshness on the whole signal; only the summation order differs.

    keep: [(first, last)] sample ranges kept in full (stereo), e.g. the AutoMix splices.
    """

    N_FFT, WIN_FFT = 4096, 2048

    def __init__(self, sr: int, keep: list[tuple[int, int]] = (), clip_level: float = 0.999,
                 win: float = 1.0, floor_db: float = -45):
        self.sr, self.clip_level, self.floor_db = sr, clip_level, floor_db
        self.n = 0                                          # samples seen
        self.mono = np.zeros(0)                             # unprocessed mono tail …
        self.base = 0                                       # … starting at this sample
        self.hop = max(int(sr * 0.05), 1)                   # rms_db windows
        self.db: list[np.ndarray] = []
        self.rms_pos = self.f_pos = self.h_pos = 0
        self.spec = np.zeros(self.N_FFT // 2 + 1)           # whole-mix Welch sum
        self.frames = 0
        self.hn = int(sr * win)                             # harshness windows (hop = half)
        self.best = (-1.0, None)
        self.hot: list[np.ndarray] = []
        self.keep = {(int(a), int(b)): [] for a, b in keep}
        self._win = np.hanning(self.N_FFT)

    def feed(self, stereo: np.ndarray) -> None:
        stereo = np.asarray(stereo)
        if not len(stereo):
            return
        start, end = self.n, self.n + len(stereo)
        hot = np.where(np.abs(stereo).max(axis=1) >= self.clip_level)[0]
        if len(hot):
            self.hot.append(hot + start)
        for (a, b), parts in self.keep.items():
            if a < end and b > start:
                parts.append(stereo[max(a - start, 0):min(b, end) - start])
        self.mono = np.concatenate([self.mono, stereo.mean(axis=1)])
        self.n = end
        self._process()

    def _seg(self, a: int, b: int) -> np.ndarray:
        return self.mono[a - self.base:b - self.base]

    def _process(self) -> None:
        end = self.n
        k = (end - self.rms_pos) // self.hop
        if k > 0:
            x = self._seg(self.rms_pos, self.rms_pos + k * self.hop).reshape(k, self.hop)
            self.db.append(20 * np.log10(np.sqrt(np.mean(x ** 2, axis=1)) + 1e-10))
            self.rms_pos += k * self.hop
        hop = self.N_FFT // 2
        k = 0 if end - self.f_pos < self.N_FFT else 1 + (end - self.f_pos - self.N_FFT) // hop
        if k > 0:
            x = self._seg(self.f_pos, self.f_pos + (k - 1) * hop + self.N_FFT)
            idx = np.arange(self.N_FFT)[None, :] + hop * np.arange(k)[:, None]
            self.spec += (np.abs(np.fft.rfft(x[idx] * self._win, axis=1)) ** 2).sum(axis=0)
            self.frames += k
            self.f_pos += k * hop
        while self.h_pos + self.hn <= end:
            self._harsh_window(self._seg(self.h_pos, self.h_pos + self.hn), self.h_pos)
            self.h_pos += self.hn // 2
        drop = min(self.rms_pos, self.f_pos, self.h_pos) - self.base
        if drop > 0:
            self.mono = self.mono[drop:]
            self.base += drop

    def _harsh_window(self, seg: np.ndarray, at: int) -> None:
        if 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-10) < self.floor_db:
            return
        r = band_ratio(seg, self.sr, n_fft=2048)
        if r > self.best[0]:
            self.best = (r, at / self.sr)

    def clipping(self, min_run: int = 2) -> list[tuple[float, int]]:
        if not self.hot:
            return []
        idx = np.concatenate(self.hot)
        breaks = np.where(np.diff(idx) != 1)[0]
        starts = np.concatenate([[0], breaks + 1])
        ends = np.concatenate([breaks + 1, [len(idx)]])
        return [(round(idx[a] / self.sr, 3), int(b - a)) for a, b in zip(starts, ends) if b - a >= min_run]

    def silences(self, threshold_db: float, min_sec: float) -> list[tuple[float, float]]:
        db = np.concatenate(self.db) if self.db else np.zeros(0)
        return silences_from_db(db, self.hop / self.sr, threshold_db, min_sec)

    def harshness(self, win: float = 1.0) -> dict:
        if self.frames:
            spec = self.spec
        else:                                               # shorter than one FFT: padded, as band_ratio
            x = np.pad(self._seg(self.base, self.n), (0, max(self.N_FFT - (self.n - self.base), 0)))
            spec = np.abs(np.fft.rfft(x[:self.N_FFT] * self._win)) ** 2
        f = np.fft.rfftfreq(self.N_FFT, 1 / self.sr)
        total = spec[(f >= 60) & (f < 16000)].sum()
        ratio = float(spec[(f >= 2000) & (f < 5000)].sum() / total) if total > 0 else 0.0
        if self.h_pos == 0 and self.n < self.hn and self.n:  # shorter than one window: the whole track
            self._harsh_window(self._seg(0, self.n), 0)
        out = {"ratio": round(ratio, 3), "worst_t": None, "worst_ratio": None}
        if self.best[1] is not None:
            out.update(worst_t=round(self.best[1] + win / 2, 2), worst_ratio=round(self.best[0], 3))
        return out

    @property
    def seconds(self) -> float:
        return self.n / self.sr

    def excerpt(self, a: int, b: int) -> np.ndarray:
        """Samples [a, b) of a kept range (empty if none contains it)."""
        for (k0, k1), parts in self.keep.items():
            if k0 <= a and b <= k1:
                x = np.concatenate(parts) if parts else np.zeros((0, 2), np.float32)
                return x[a - k0:b - k0]
        return np.zeros((0, 2), np.float32)


# ── timeline facts ───────────────────────────────────────────────────────────

def momentary_at(t: list[float], m: list[float], at: float) -> float | None:
    """Momentary loudness (400 ms window ending at `at`) from an ebur128 series."""
    if not t:
        return None
    i = int(np.argmin(np.abs(np.asarray(t) - at)))
    return finite(m[i])


def cut_jumps(t: list[float], momentary: list[float], cuts: list[float], floor: float = -50) -> list[dict]:
    """Loudness right before vs right after every cut (400 ms each side)."""
    out = []
    for c in cuts:
        before, after = momentary_at(t, momentary, c), momentary_at(t, momentary, c + 0.4)
        if before is None or after is None or max(before, after) < floor:
            continue
        before, after = max(before, floor), max(after, floor)
        out.append({"t": round(c, 3), "jump_lu": round(after - before, 1),
                    "before": round(before, 1), "after": round(after, 1)})
    return out


PAUSE_LUFS = -30.0          # momentary loudness of a pause in speech (the room, no voice)


VOICE_SILENT_LUFS = -45.0   # the voice stem quieter than this: nobody is speaking
VOICE_SPEAKING_LUFS = -40.0  # … louder than this: the voice is there


def voice_starts_or_stops(jump: dict, voice_t: list[float], voice_m: list[float]) -> bool:
    """A cut where the voice stem is silent on the quiet side and speaking on the loud one: speech
    starting or stopping (with music under it the pause is not near silence, so `pause_to_voice` misses
    it), not a loudness jump of the edit."""
    if not voice_t:
        return False
    c = float(jump["t"])
    at_before, at_after = momentary_at(voice_t, voice_m, c), momentary_at(voice_t, voice_m, c + 0.4)
    if at_before is None or at_after is None:
        return False
    quiet, loud = (at_before, at_after) if jump["jump_lu"] > 0 else (at_after, at_before)
    return quiet < VOICE_SILENT_LUFS and loud > VOICE_SPEAKING_LUFS


def designed_silence(span: tuple[float, float], composed: dict | None, longest: float, slack: float = 0.1) -> bool:
    """A silence of the mix inside a section a composed track leaves silent on purpose (it cuts the music
    dead at the conflict and the twist) and no longer than `longest` — longer, the gap is in the voice
    (a sentence missing) and is reported."""
    a, b = float(span[0]), float(span[1])
    if not composed or b - a > longest:
        return False
    return any(kind == "silence" and a >= float(s0) - slack and b <= float(s1) + slack
               for kind, s0, s1 in composed.get("sections") or [])


def cuts_follow_beat(music: dict | None, shots: list[dict] | None) -> bool:
    """Whether the edit puts its cuts on the beat (application/music.py): `music.align: exact`, a shot
    with "beats", or `music.cuts_on_beat` (true unless the recipe says otherwise; `explainer` and `talk`
    cut on the voice). Only then are cuts off the beat a finding."""
    m = music or {}
    return (str(m.get("align") or "") == "exact" or any(isinstance(s, dict) and "beats" in s for s in shots or [])
            or bool(m.get("cuts_on_beat", True)))


def pause_to_voice(jump: dict, integrated: float | None, pause: float = PAUSE_LUFS) -> bool:
    """A cut between a pause and the voice at its normal level (≤ integrated + 3 LU): speech starting or
    stopping, not a loudness jump — with a clean voice the pauses are near silence."""
    quiet, loud = min(jump["before"], jump["after"]), max(jump["before"], jump["after"])
    return quiet < pause and integrated is not None and loud <= integrated + 3


def speech_moments(momentary: list[float], integrated: float, below: float = 10.0) -> list[bool]:
    """Which momentary-loudness values (0.1 s apart) of a voice stem are speech: within `below` LU of
    its integrated loudness (a pause of 0.4 s or more falls further)."""
    return [m is not None and math.isfinite(m) and m > integrated - below for m in momentary]


def window_level(t: list[float], m: list[float], a: float, b: float) -> float:
    """Energy-mean momentary loudness of the windows ending inside [a + 0.2, b + 0.4]."""
    tt = np.asarray(t)
    sel = (tt >= a + 0.2) & (tt <= b + 0.4)
    return energy_mean_db([finite(m[i], -120) for i in np.where(sel)[0]])


def typing_bursts(keystrokes: list[float], gap: float = 0.25) -> list[list]:
    """Keystrokes grouped into bursts (pause > gap splits) → [[start, end, count]]."""
    out = []
    for k in sorted(keystrokes):
        if out and k - out[-1][1] <= gap:
            out[-1][1] = k
            out[-1][2] += 1
        else:
            out.append([k, k, 1])
    return [[round(a, 3), round(b, 3), n] for a, b, n in out]


def thin_keystrokes(keystrokes: list[float], max_per_sec: float, gap: float = 0.25) -> list[float]:
    """The keystrokes that get a click SOUND: at most `max_per_sec` clicks per second in every typing
    burst as `sve check` measures it (typing_bursts + burst_rate); the letters still appear at their
    own speed. Deterministic: an evenly spaced subset (by index) of each too-dense burst."""
    keys = sorted(keystrokes)
    if not max_per_sec or max_per_sec <= 0:
        return keys
    for _ in range(8):           # thinning may split a burst at a long pause: re-check the pieces
        out, dense = [], False
        i = 0
        while i < len(keys):     # the same bursts as typing_bursts (a pause > gap splits)
            j = i
            while j + 1 < len(keys) and keys[j + 1] - keys[j] <= gap:
                j += 1
            burst = keys[i:j + 1]
            n, span = len(burst), burst[-1] - burst[0] - 0.001     # 1 ms: typing_bursts rounds to ms
            if n > 2 and (span <= 0 or (n - 1) / span > max_per_sec):
                dense = True
                m = max(int(max(span, 0) * max_per_sec) + 1, 2)
                burst = [burst[round(k * (n - 1) / (m - 1))] for k in range(m)]
            out += burst
            i = j + 1
        keys = out
        if not dense:
            break
    return keys


def burst_rate(burst) -> float:
    a, b, n = burst
    return (n - 1) / (b - a) if n > 2 and b > a else 0.0


def composed_beats(composed: dict | None, total: float | None = None) -> list[float]:
    """The beat grid of a track the engine composed (cfg music._composed / summary music_composed):
    every music section (not a silence) has its beats every 60/bpm s from its start, as the composer
    wrote them (domain/compose.py), the grid starting again after each silence. Without sections (a
    score given to sve check as bare beats), its `beats` as they are."""
    if composed and not composed.get("sections") and composed.get("beats"):
        return [float(b) for b in composed["beats"] if total is None or 0 <= float(b) <= total + 1]
    if not composed or not composed.get("bpm"):
        return []
    T = 60.0 / float(composed["bpm"])
    out: list[float] = []
    for kind, start, end in composed.get("sections") or []:
        if kind == "silence":
            continue
        t = float(start)
        while t < float(end) - 1e-3 and (total is None or t <= total + 1):
            out.append(round(t, 4))
            t += T
    return sorted(set(out))


def beat_deviation(cuts: list[float], beats: list[float], half_beats: bool = False) -> list[float]:
    """Distance of every cut to the nearest beat (or half beat)."""
    if not beats:
        return []
    grid = np.asarray(sorted(beats), float)
    if half_beats and len(grid) > 1:
        grid = np.sort(np.concatenate([grid, (grid[:-1] + grid[1:]) / 2]))
    return [round(float(np.min(np.abs(grid - c))), 3) for c in cuts]


def outside_output_fades(black: list, output: dict, total: float | None, min_sec: float,
                         margin: float = 0.05) -> list:
    """Black stretches minus the intended fades of the whole video (output.fade_in from 0,
    output.fade_out up to the end); what is left counts only if still at least min_sec long."""
    fi = max(finite(output.get("fade_in"), 0.0), 0.0)
    fo = max(finite(output.get("fade_out"), 0.0), 0.0)
    if fi <= 0 and fo <= 0:
        return black
    out = []
    for a, b in black:
        if fi > 0 and a <= fi + margin:
            a = max(a, fi + margin)
        if fo > 0 and total and b >= total - fo - margin:
            b = min(b, total - fo - margin)
        if b - a >= min_sec:
            out.append([round(a, 3), round(b, 3)])
    return out


def overlaps(a: tuple[float, float], spans: list[tuple[float, float]], margin: float = 0.05) -> bool:
    return any(a[0] < e + margin and a[1] > s - margin for s, e in spans)


def safe_zone(W: int, H: int, th: dict) -> dict:
    """Safe area for the output's orientation (W > H = landscape), as fractions of W / H.

    Portrait and square: TikTok / Reels layout (caption and buttons at the bottom, button column on
    the right). Landscape: generic title-safe margins on every side; there is no right rail.
    """
    if W > H:
        ls = {k: float(th.get(k, v)) for k, v in LANDSCAPE_SAFE.items()}
        side = ls["landscape_safe_side"]
        return {"orientation": "landscape", "top": ls["landscape_safe_top"],
                "bottom": ls["landscape_safe_bottom"], "left": side, "right": side, "rail": None}
    return {"orientation": "portrait" if H > W else "square", "top": th["safe_top"],
            "bottom": th["safe_bottom"], "left": None, "right": th["safe_right"],
            "rail": (th.get("right_rail") or [0, 1])[:2]}


def box_issues(boxes: list[dict], W: int, H: int, th: dict) -> list[dict]:
    """Text boxes outside the safe zone: too high, too low, under the right-hand buttons (portrait) or
    too close to the side edges (landscape)."""
    z = safe_zone(W, H, th)
    top, bottom = z["top"] * H, z["bottom"] * H
    right = (1 - z["right"]) * W
    out = []
    for b in boxes:
        y0, y1 = b["y"], b["y"] + b["h"]
        where = []
        if y0 < top:
            where.append(f"top {y0 / H:.2f}·H < {z['top']}")
        if y1 > bottom:
            where.append(f"bottom {y1 / H:.2f}·H > {z['bottom']}")
        if b.get("w") is not None:
            x1 = b["x"] + b["w"]
            if z["rail"] is not None:
                r0, r1 = z["rail"]
                if x1 > right and y1 > r0 * H and y0 < r1 * H:
                    where.append(f"right edge {x1 / W:.2f}·W under the buttons")
            else:
                if b["x"] < z["left"] * W:
                    where.append(f"left edge {b['x'] / W:.2f}·W < {z['left']}")
                if x1 > right:
                    where.append(f"right edge {x1 / W:.2f}·W > {1 - z['right']:.2f}")
        if where:
            out.append({"text": b.get("text", ""), "kind": b.get("kind", "text"), "start": b["start"],
                        "end": b["end"], "issues": where, "estimated": bool(b.get("estimated"))})
    return out


def estimated_boxes(texts: list[dict], styles: dict, W: int, H: int) -> list[dict]:
    """Old renders (no recorded boxes): approximate boxes from each text's style (center, size)."""
    from .text_layout import resolve_style, text_scale

    out = []
    for tx in texts:
        st = resolve_style(tx, styles, text_scale(W, H))
        size = float(st.get("size", 60))
        lines = 1 + (1 if tx.get("description") else 0) + len(str(tx.get("text", ""))) // 28
        h = size * 1.25 * lines + size * 0.56
        cy = float(st.get("y", 0.5)) * H
        out.append({"kind": "text", "text": tx.get("text", ""), "x": 0, "y": cy - h / 2, "w": None, "h": h,
                    "start": tx.get("start", 0), "end": tx.get("end", 0), "estimated": True})
    return out


# ── listening snippets ───────────────────────────────────────────────────────

def pick_moments(candidates: list[dict], n: int, spacing: float = 2.0) -> list[dict]:
    """The n most severe moments, at most 2 of each kind, not closer than `spacing` seconds."""
    chosen, per_kind = [], {}
    for c in sorted(candidates, key=lambda c: -c["severity"]):
        if len(chosen) >= n:
            break
        if per_kind.get(c["kind"], 0) >= 2 or any(abs(c["t"] - x["t"]) < spacing for x in chosen):
            continue
        chosen.append(c)
        per_kind[c["kind"]] = per_kind.get(c["kind"], 0) + 1
    return sorted(chosen, key=lambda c: -c["severity"])


# What a moment to listen to can be: the snippets are named NN_<kind>.wav, and only those are replaced
MOMENT_KINDS = ("clipping", "silence", "harsh", "splice_gap", "splice_dip", "splice_peak", "sfx_loud", "music_masks",
                "typing_loud", "typing_dense", "loud_jump", "music_covers_voice", "off_beat")


def snippet_window(t: float, length: float, total: float) -> tuple[float, float]:
    """A ≤ length window centered on t, kept inside the video."""
    length = min(length, total)
    start = min(max(t - length / 2, 0.0), max(total - length, 0.0))
    return round(start, 3), round(length, 3)


def report_lines(result: dict, notes: list[str]) -> list[str]:
    """Compact text report."""
    m = result["metrics"]
    lines = [f"Check {result['version']}: {'OK' if result['ok'] else 'PROBLEMS'} — "
             f"{len(result['errors'])} errors, {len(result['warnings'])} warnings"]
    a = m.get("audio", {})
    if a:
        lines.append(f"  loudness {a.get('integrated_lufs')} LUFS (target {a.get('target_lufs')}), "
                     f"true peak {a.get('true_peak_dbtp')} dBTP, harshness {a.get('harsh_ratio')}")
    st = m.get("stems")
    if st:
        lines.append("  stems (LUFS, master gain applied): "
                     + ", ".join(f"{k} {v}" for k, v in st.items() if k in ("original", "music", "sfx")))
    mv = m.get("music_vs_voice")
    if mv:
        lines.append(f"  music under the voice: {mv.get('speech_lu')} LU while it speaks, {mv.get('pause_lu')} LU in "
                     f"pauses (closest {mv.get('worst_lu')} LU at {mv.get('worst_t')} s)")
    lines += [f"  ERROR  {e}" for e in result["errors"]]
    lines += [f"  warn   {w}" for w in result["warnings"]]
    lines += [f"  note   {x}" for x in notes]
    if result["listen"]:
        lines.append("  listen: " + ", ".join(result["listen"]))
    return lines
