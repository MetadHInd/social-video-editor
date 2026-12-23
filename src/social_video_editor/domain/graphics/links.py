"""What a graphic offers to the one that follows it: its words fade just before the change, it says which part of
it is a screen or a window to go into, and which point the eye leaves from. The defaults of the hooks of Scene
(words_level, portal, traveler), and where those places are on the frame, through its camera."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from . import camera as cameras
from . import lands
from .motion import ease_in_out
from .probe import ProbeCanvas

READ = 0.8                  # seconds the last thing that lands is read before the words go
WORDS_FADE = 0.25           # seconds the words take to go
AREA_LEAST = 0.06           # share of a side of the frame: a smaller area is no place to go into
AREA_MOST = 0.94            # …and one that is already the whole frame has nothing to travel

Box = tuple[float, float, float, float]


def words_level(until: float | None, t: float, since: float | None = None) -> float:
    """1 from WORDS_FADE after `since` until WORDS_FADE before `until`; 0 before the first and after the second."""
    level = 1.0 if until is None else 1 - ease_in_out(1 - (until - t) / WORDS_FADE)
    return level if since is None else min(level, ease_in_out((t - since) / WORDS_FADE))


def wordless(cv) -> bool:
    """Whether the canvas is drawing the graphic without its words: a plate that is only there to carry one (a label, a
    stamp, a total) is left out with it, or it would stay blank."""
    return bool(getattr(cv, "wordless", False))


@contextmanager
def figures(cv, stay: bool = True) -> Iterator[None]:
    """What is written inside is a picture, not words, and stays when they go: the letter on a tile that has no icon; or,
    with stay=scene.figures_stay, the leaves of a counter when the next picture comes in beside this one, not over it."""
    was = wordless(cv)
    if was and stay:
        cv.wordless = False
    try:
        yield
    finally:
        if was:
            cv.wordless = True


def read_until(until: float, scene, end: float) -> float:
    """`until`, or later when the last thing that comes in (a graphic whose items wait for the voice) would not have been
    on screen READ seconds before its words start to go; never after `end`, the last moment it is seen."""
    if not any(scene.spec.get(k) not in (None, "", []) for k in ("times", "at")):
        return until
    return max(until, min(_landed(scene) + READ + WORDS_FADE, end))


def _landed(scene) -> float:
    """When everything has come in. A graphic that never rests (its settle is its end) says so with its last item."""
    given = lands.entries(scene.spec.get("times")) if scene.spec.get("times") is not None else []
    if scene.settle < scene.dur - 1e-6 or all(v is None for v in given):
        return scene.settle
    return lands.lands(scene.spec, len(given), scene.dur, str(getattr(scene, "name", "")))[-1]


def words_fading_from(until: float | None) -> float | None:
    """The second from which the words of a graphic are not whole."""
    return None if until is None else until - WORDS_FADE


def largest_picture(scene, t: float) -> Box | None:
    """The box of the largest photo or screenshot the graphic shows at `t`, if it is a place to go into."""
    st = scene.st
    cv = ProbeCanvas(st.W, st.H, st.measure)
    scene.draw(cv, t)
    boxes = [box for name, box in cv.shapes if name == "image"]
    fits = [b for b in boxes if AREA_LEAST < min((b[2] - b[0]) / st.W, (b[3] - b[1]) / st.H) < AREA_MOST]
    return max(fits, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=None)


class OnFrame:
    """The places a scene names, in pixels of the frame at a moment: what the camera does to its drawing included."""

    def __init__(self, scene):
        self.scene = scene
        self.camera = scene.shot() if scene.layered() else None

    def point(self, p: tuple[float, float] | None, t: float) -> tuple[float, float] | None:
        if p is None:
            return None
        return cameras.apply(self.camera.matrix(cameras.SUBJECT, t), *p) if self.camera else (float(p[0]), float(p[1]))

    def box(self, b: Box | None, t: float) -> Box | None:
        if b is None:
            return None
        corners = [self.point((x, y), t) for x in (b[0], b[2]) for y in (b[1], b[3])]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        return min(xs), min(ys), max(xs), max(ys)


def color_of(scene) -> str:
    """The color of its dot: the graphic's own, else the one of the value that matters."""
    own = getattr(scene, "color", None)
    return own if isinstance(own, str) and own.startswith("#") and len(own) == 7 else scene.st.theme["colors"]["accent"]
