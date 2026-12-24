"""A film: a scene of renderer/ (docs/RENDERER.md) shown inside a graphic, on a transparent background.

A template asks for its picture at a second like it asks for a moment of a video, and puts it wherever it wants, under its own
camera and light:

    self.film = Film("code", 900, 600, self.dur, {"steps": [...]})
    cv.image(self.film.at(t), x, y, w, h)

They need a Chrome, so a template always has another way to be drawn: `Stage.films` is "" where there is none.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..models import PlanError

FPS = 30
MARK = "film:"


@dataclass(frozen=True)
class Film:
    scene: str
    width: int                       # pixels it is drawn with
    height: int
    seconds: float                   # how long it is needed: after it, its last picture stays
    data: dict = field(default_factory=dict)
    fonts: dict = field(default_factory=dict)      # family, as the scene calls it → font file
    fps: int = FPS

    def __post_init__(self):
        if not (0 < self.width <= 4096 and 0 < self.height <= 4096 and self.fps > 0 and 0 < self.seconds < float("inf")):
            raise PlanError(f"Film '{self.scene}': {self.width}x{self.height}, {self.seconds} s at {self.fps} fps cannot be drawn")
        try:
            said = json.dumps({"scene": self.scene, "width": self.width, "height": self.height, "fps": self.fps, "frames": self.frames,
                               "data": self.data, "fonts": self.fonts}, sort_keys=True, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as e:
            raise PlanError(f"Film '{self.scene}': its data cannot be sent ({e})") from None
        object.__setattr__(self, "_said", MARK + said)

    @property
    def frames(self) -> int:
        return max(int(round(self.seconds * self.fps)), 1)

    def at(self, t: float) -> str:
        """The name of its picture at second `t` (for canvas.image)."""
        return f"{self._said}#t={max(t, 0.0):.4f}"
