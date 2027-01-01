"""Runs Blender in the background (no window) on data/blender/montage_scenes.py and hands its frames over.

Blender is a program of its own, never imported: $SVE_BLENDER, `blender` on PATH, or its usual place. The engine
writes a JSON with what the scene shows; Blender writes numbered pictures, which are read and deleted in order."""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parents[2] / "data" / "blender" / "montage_scenes.py"
PLACES = ("/Applications/Blender.app/Contents/MacOS/Blender", "~/Applications/Blender.app/Contents/MacOS/Blender")
STALL_SEC = 180            # no new frame for this long: something is wrong (the first one compiles shaders)
HINT = "3D montages need Blender (https://www.blender.org, or set SVE_BLENDER to its program)"


def blender_program() -> str | None:
    wanted = os.environ.get("SVE_BLENDER")
    if wanted:
        return shutil.which(wanted)
    return shutil.which("blender") or next((str(p) for p in (Path(x).expanduser() for x in PLACES) if p.is_file()), None)


class BlenderFilms:
    def problem(self) -> str | None:
        return None if blender_program() else HINT

    def frames(self, spec: dict, work: Path) -> Iterator[np.ndarray]:
        """The spec's frames as uint8 RGB arrays, in order, while Blender goes on with the next ones."""
        import cv2

        program = blender_program()
        if program is None:
            raise RuntimeError(HINT)
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="blender_", dir=work) as tmp:
            file = Path(tmp) / "spec.json"
            file.write_text(json.dumps({**spec, "out": tmp}), encoding="utf-8")
            p = subprocess.Popen([program, "--background", "--factory-startup", "--python-exit-code", "3", "--python",
                                  str(SCRIPT), "--", str(file)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace")
            lines: queue.Queue = queue.Queue()
            threading.Thread(target=_read, args=(p.stdout, lines), daemon=True).start()
            tail: list[str] = []
            try:
                for k in range(spec["frames"]):
                    while True:
                        try:
                            line = lines.get(timeout=STALL_SEC)
                        except queue.Empty:
                            raise RuntimeError(f"Blender stopped answering at frame {k}") from None
                        if line is None:
                            raise RuntimeError(f"Blender stopped at frame {k} of {spec['frames']}: {' '.join(tail)[-700:]}")
                        if line.startswith(f"FRAME {k}"):
                            break
                        tail = [*tail[-12:], line.strip()]
                    picture = Path(tmp) / f"{k:05d}.jpg"
                    data = cv2.imread(str(picture), cv2.IMREAD_COLOR)
                    picture.unlink()
                    yield cv2.cvtColor(data, cv2.COLOR_BGR2RGB)
            finally:
                if p.poll() is None:
                    p.terminate()
                p.wait(timeout=20)


def _read(pipe, lines: queue.Queue) -> None:
    for line in pipe:
        lines.put(line)
    lines.put(None)
