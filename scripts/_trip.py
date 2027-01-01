"""A trip that never happened, for the demo of the `edit` recipe: its photos and its song.

  * photos: low-poly places rendered with Blender (_trip_scene.py), with EXIF date and GPS like those of a phone. The
    coordinates are in the middle of the Atlantic, and the names of the places are made up (`PLACES`);
  * song: drums, bass, pad and a lead (numpy) that go quiet for four bars and come back with everything: the drop.
"""
from __future__ import annotations

import json
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

SCENE = Path(__file__).with_name("_trip_scene.py")
SR = 44100
PLACES = [{"name": "Lighthouse Bay", "lat": 30.0, "lon": -40.0}, {"name": "Palm Cove", "lat": 31.0, "lon": -40.0},
          {"name": "Windmill Hill", "lat": 32.0, "lon": -40.0}]
STAYS = [("lighthouse", 0), ("boat", 0), ("palm", 1), ("traveler", 1), ("windmill", 2), ("balloon", 2)]       # what is seen, and where
HOURS = {"day": 10.5, "sunset": 17.3, "night": 20.2}
BLENDERS = 3                            # at the same time

BPM = 120.0
LEAD_IN, QUIET, LOUD = 3, 4, 6          # bars: full, quiet, full again from the drop on


def make_trip(folder: Path, program: str, width: int = 900, height: int = 1200) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    pictures = [{"path": str(folder / f"{kind}_{mood}_{k + 1}.jpg"), "kind": kind, "mood": mood, "turn": turn, "seed": 40 * n + 10 * j + k,
                 "place": place, "taken": datetime(2024, 7, 5 + 2 * place + k) + timedelta(hours=HOURS[mood], minutes=23 * (n % 2))}
                for n, (kind, place) in enumerate(STAYS) for j, mood in enumerate(HOURS) for k, turn in enumerate((10, -24))]

    def shoot(part: int) -> None:
        job = folder / f"_job_{part}.json"
        mine = [{k: v for k, v in p.items() if k not in ("place", "taken")} for p in pictures[part::BLENDERS]]
        job.write_text(json.dumps({"width": width, "height": height, "pictures": mine}), encoding="utf-8")
        done = subprocess.run([program, "--background", "--factory-startup", "--python-exit-code", "3", "--python", str(SCENE), "--", str(job)],
                              capture_output=True, text=True)
        job.unlink()
        if done.returncode:
            raise SystemExit(f"Blender could not draw the trip: {(done.stderr or done.stdout)[-800:]}")

    with ThreadPoolExecutor(BLENDERS) as pool:
        list(pool.map(shoot, range(BLENDERS)))
    for p in pictures:
        _sign(Path(p["path"]), p["taken"], PLACES[p["place"]])
    return [Path(p["path"]) for p in pictures]


def _sign(photo: Path, taken: datetime, place: dict) -> None:
    """Date and GPS, as a phone writes them."""
    im = Image.open(photo).convert("RGB")
    exif, stamp = Image.Exif(), taken.strftime("%Y:%m:%d %H:%M:%S")
    exif[306] = stamp
    exif.get_ifd(0x8769)[36867] = stamp
    exif.get_ifd(0x8825).update({1: "N" if place["lat"] >= 0 else "S", 2: (abs(place["lat"]), 0.0, 0.0),
                                 3: "E" if place["lon"] >= 0 else "W", 4: (abs(place["lon"]), 0.0, 0.0)})
    im.save(photo, "JPEG", quality=92, exif=exif.tobytes())


def make_song(path: Path) -> float:
    """Writes the song; returns the second of its drop."""
    rng, beat = np.random.default_rng(5), 60 / BPM
    bars, lead = LEAD_IN + QUIET + LOUD, 0.5
    n = int((lead + bars * 4 * beat + 1.5) * SR)
    y = np.zeros(n)

    def put(at: float, sound: np.ndarray, gain: float) -> None:
        i = int((lead + at) * SR)
        m = min(len(sound), n - i)
        y[i:i + m] += gain * sound[:m]

    def time(seconds: float) -> np.ndarray:
        return np.arange(int(seconds * SR)) / SR

    def saw(hz: float, t: np.ndarray, partials: int = 9) -> np.ndarray:
        return sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, partials + 1))

    t = time(0.28)
    kick = np.sin(2 * np.pi * (48 * t + 3.2 * (1 - np.exp(-t * 32)))) * np.exp(-t * 11)
    t = time(0.2)
    snare = (0.7 * np.diff(rng.standard_normal(len(t)), prepend=0) + 0.5 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 20)
    t = time(0.05)
    hat = np.diff(rng.standard_normal(len(t)), prepend=0) * np.exp(-t * 85)
    roots = [110.0, 87.31, 130.81, 98.0]                                            # Am, F, C, G
    thirds = [1.189, 1.26, 1.26, 1.26]
    tune = [(0, 4), (1, 3), (1.5, 4), (2, 7), (3, 4), (3.5, 3)]
    steps = [0, 2, 3, 5, 7, 8, 10, 12]
    for b in range(bars):
        at, root, quiet = b * 4 * beat, roots[b % 4], LEAD_IN <= b < LEAD_IN + QUIET
        drop = b >= LEAD_IN + QUIET
        t = time(4 * beat)
        swell = np.minimum(1, t / 0.08) * np.minimum(1, (4 * beat - t) / 0.12)
        for f in (2 * root, 2 * root * thirds[b % 4], 3 * root):
            put(at, (saw(f, t, 5) + saw(f * 1.004, t, 5)) * swell, 0.028 if quiet else 0.05)
        if not quiet:
            for k in range(4):
                put(at + k * beat, kick, 1.0)
                put(at + k * beat, hat, 0.25)
                put(at + (k + 0.5) * beat, hat, 0.10)
                if k % 2:
                    put(at + k * beat, snare, 0.5 if drop else 0.3)
                for half in (0, 0.5):
                    s = time(beat * 0.45)
                    put(at + (k + half) * beat, saw(root / 2, s, 6) * np.exp(-s * 5), 0.20 if drop else 0.14)
        if drop or quiet:
            for when, step in tune:
                s = time(beat * 0.9)
                put(at + when * beat, saw(440 * 2 ** (steps[step] / 12), s, 4) * np.exp(-s * 6), 0.10 if drop else 0.045)
        if b == LEAD_IN + QUIET - 1:                                                # a rise into the drop
            s = time(4 * beat)
            put(at, np.diff(rng.standard_normal(len(s)), prepend=0) * (s / s[-1]) ** 2.5, 0.06)
    y = np.tanh(0.9 * y / np.abs(y).max() * 1.6)
    y[-int(1.5 * SR):] *= np.linspace(1, 0, int(1.5 * SR)) ** 2
    pcm = (np.stack([y, y], axis=1) * 0.8 * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return lead + (LEAD_IN + QUIET) * 4 * beat
