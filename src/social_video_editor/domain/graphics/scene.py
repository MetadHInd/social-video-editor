"""A graphic as a scene: where it is drawn (Stage), what it draws at each instant (Scene) and the
registries of templates and reusable elements (packs add to both).

A full-frame scene has three layers at different depths — scenery() behind, draw() the subject,
foreground() in front — that the camera (camera.py) moves by different amounts, plus the narration
caption, which stays still on top. An overlay (drawn over the video) is a single flat picture."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

from ..models import PlanError
from . import camera as cameras
from . import links, motion
from .canvas import Canvas, fake_measure
from .probe import ProbeCanvas, union
from .spec import seconds, spoken

# safe zone as fractions (x0, y0, x1, y1): vertical keeps clear of the apps' buttons on the right and
# leaves the band below for the narration box (kit.caption) and the apps' own texts; landscape leaves
# room for subtitles
SAFE_VERTICAL = (0.06, 0.08, 0.88, 0.77)
SAFE_LANDSCAPE = (0.08, 0.10, 0.92, 0.82)
# a graphic is laid out at the largest of these scales at which it fits in the safe zone
SCALES = (3.0, 2.8, 2.6, 2.4, 2.2, 2.0, 1.8, 1.65, 1.5, 1.35, 1.2, 1.1, 1.0, 0.9, 0.8)


@dataclass
class Stage:
    """The frame a graphic is laid out for. Sizes in templates are written for a 1080-wide (or
    1080-tall) frame and multiplied by `u`."""

    W: int
    H: int
    theme: dict
    measure: Callable[[str, str, float], float] = fake_measure
    language: str = "es"
    image_size: Callable[[str], tuple[int, int] | None] = lambda file: (1000, 1000)     # None = unreadable
    gray: Callable[[str], object] = lambda file: None    # a small gray copy of a picture (rows × columns, 0-255) or None
    clip: Callable[[str], tuple[int, int, float] | None] = lambda file: None      # a video: width, height, seconds
    photo: Callable[[str], tuple[int, int] | None] = lambda file: (1000, 1000)     # the size of any photo (a phone's too); None: unreadable
    read: Callable[[str], str | None] = lambda file: None      # a text file (a route), or None when it is not there
    atlas: Callable[[], object] | None = None                  # the countries and cities (domain/atlas.Atlas), read when asked
    font_file: Callable[[str], str | None] = lambda role: None      # the file of a font of the theme ("display", "mono"…), for a film
    films: str = ""            # what draws the scenes of films.py here (it changes with them); "": nothing does
    varied: bool = field(default=False, init=False)      # each ambient loop may differ (the renderer turns it on)
    u: float = field(init=False)
    vertical: bool = field(init=False)
    safe: tuple[float, float, float, float] = field(init=False)

    def __post_init__(self):
        self.language = spoken(self.language)
        self.u = min(self.W, self.H) / 1080
        self.vertical = self.H > self.W
        f = self.theme.get("safe", {}).get("vertical" if self.vertical else "landscape") or (
            SAFE_VERTICAL if self.vertical else SAFE_LANDSCAPE)
        self.safe = (f[0] * self.W, f[1] * self.H, f[2] * self.W, f[3] * self.H)

    def px(self, v: float) -> float:
        return v * self.u

    @property
    def safe_w(self) -> float:
        return self.safe[2] - self.safe[0]

    @property
    def safe_h(self) -> float:
        return self.safe[3] - self.safe[1]

    @property
    def center(self) -> tuple[float, float]:
        return (self.safe[0] + self.safe[2]) / 2, (self.safe[1] + self.safe[3]) / 2


BEAMS = 0.3                 # how much of a wall with beams of light is seen through footage: they are what gives it its push


class Scene(ABC):
    """One graphic: laid out once (layout) and drawn for any instant (draw)."""

    name = ""
    overlay = False            # True: drawn over the video on a transparent background
    default_dur = 3.5
    neighbours = False                     # True: its spec gets `around` and `before` (application/graphic.py)
    hears = False                          # True: its spec gets `heard`, what is said while it is seen: [[word, start, end], …]
    entrance: float | None = None          # seconds until it can be read, when it is not `settle` (a scene that
    #                                        never settles sets settle = dur, and says here when it has come in)
    camera: str | None = None  # a move this template always takes ("none": it stays still); None: from the theme
    beat_share = 1.0           # how much of the theme's pulse it takes: less where small letters or figures are read
    parallax: tuple[float, float, float] | None = None     # depths of scenery, draw and foreground (None: the theme's)

    flat: type | None = None   # how this template is drawn with the theme's decor.style "flat", and when it does not fit
    still_place = False        # True: its scenery() never changes, so the renderer draws it once

    own_picture = False        # True: it draws the whole frame itself (a page on a table): footage never goes behind it
    unasked_footage = True     # False: footage goes behind it only when it is written on that graphic, not with graphics.backdrop
    through = 0.0              # how much of its place is seen through footage where it has no floor (a board seen from above)
    no_footage = ""            # why it has none though it asked for some
    film = None                # the scene drawn in Chrome it shows (films.Film), if it shows one
    footage = None             # the real footage behind it (backing.Footage; make_scene sets it), None: its normal place

    scales: tuple[float, ...] | None = None      # sizes tried, largest first (None: from the theme)

    def __init_subclass__(cls, **kwargs):
        """A template that draws a place of its own says itself whether it stands still: what it inherits is about the
        place it replaces, and one that moves would be frozen."""
        super().__init_subclass__(**kwargs)
        if "scenery" in vars(cls) and "still_place" not in vars(cls):
            cls.still_place = False

    def __init__(self, spec: dict, stage: Stage):
        self.spec, self.st = spec, stage
        self.dur = seconds(spec, "duration" if spec.get("dur") in (None, "") else "dur", self.default_dur)
        self.beats: list = []              # the music under it: [[second from its start, downbeat], …]
        self.laps = 1                      # ambient loops before the settled picture repeats (motion.LAPS at most)
        self.exit_at: float | None = None  # when a closing animation starts (None: it just stays)
        sc = stage.theme.get("scale") or {}
        top = float(sc.get("max_vertical" if stage.vertical else "max", 1.8))
        self.fill = float(sc.get("fill", 0.94))
        for k in self.scales or [s for s in SCALES if s <= top] or [1.0]:
            self.k = k
            self.block = (0.0, 0.0)        # (width, height) the content needs: layout() sets it
            self.settle = self.dur         # when the entrances are over (layout() lowers it)
            self.layout()
            if self.fits():
                break
        self.settle = min(self.settle, self.dur)

    def z(self, v: float) -> float:
        """A size written for a 1080 frame, in pixels of this stage at the scale the graphic got."""
        return v * self.st.u * self.k

    def fits(self) -> bool:
        """Whether the content laid out at the current scale stays inside the safe zone."""
        w, h = self.block
        return w <= self.st.safe_w + 1 and h <= self.st.safe_h * self.fill + 1

    @abstractmethod
    def layout(self) -> None:
        """Reads the spec and places everything at scale self.k (sizes through self.z), and sets
        self.block. Called once per scale tried. Raises PlanError for a bad spec."""

    @abstractmethod
    def draw(self, cv: Canvas, t: float) -> None:
        """Draws the graphic at `t` seconds (the backdrop is already there)."""

    def focus(self) -> tuple[float, float] | None:
        """The point the graphic is about (the main bar, the figure, the product): the camera moves around it
        and the light falls on it. None: the middle of what is drawn."""
        return None

    def shines(self) -> float | None:
        """When the light on that point is at its brightest: when what the graphic is about gets there. None: at once."""
        return None

    def scenery(self, cv: Canvas, t: float) -> None:
        """The place behind a full-frame graphic: the theme's stage (kit.scenery). A template — a pack's
        one too — may draw a place of its own here instead (a room, a street)."""
        from . import kit

        kit.scenery(cv, self.st, t, seed=sum(map(ord, self.name)))

    def foreground(self, cv: Canvas, t: float) -> None:
        """What is in front of the subject (nothing by default): out-of-focus leaves, a window frame, the back
        of a chair. It moves more than the subject; keep it off the words. Not drawn on overlays."""

    def caption(self, cv: Canvas, t: float) -> None:
        """What is being said while the graphic is on screen: fixed, the camera does not move it."""
        from . import kit

        if self.spec.get("caption"):
            kit.caption(cv, self.st, str(self.spec["caption"]), t)

    def caption_level(self, t: float) -> float:
        """How visible the caption is at `t` (0-1). A template lowers it at the end, so that two captions are
        never read at once while one graphic dissolves into the next."""
        return self.words_level(t)

    # ── what connects it with the next picture (links.py; the transitions of domain/changes.py) ──
    words_until: float | None = None     # the second its words are gone, when a graphic follows it (None: they stay)
    words_from: float | None = None      # …and the one they start to come in, when it comes out of another picture
    figures_stay = False                 # the next picture comes in beside it: figures that are the subject stay

    def words_level(self, t: float) -> float:
        """How visible its words are at `t` (0-1): the renderer applies it to everything drawn as text, so two
        titles are never read at once. Use it for words made of something else (solid letters), or override it."""
        return links.words_level(self.words_until, t, self.words_from)

    def portal(self, t: float) -> tuple[float, float, float, float] | None:
        """The screen, window or marked area (x0, y0, x1, y1) the camera may go into (`through`) or come out of
        (`out_of`) at `t`, where the template draws it. By default the largest picture it shows; None: none."""
        return links.largest_picture(self, t)

    def portal_corners(self, t: float) -> tuple[tuple[float, float], ...] | None:
        """The four corners of that screen as it is drawn, from its top left one on, when it may be turned: the camera goes
        so close to one whose shape is not the frame's (a phone in a wide frame) that an upright box would not match its
        edges. By default those of the picture that is in the portal; None: the portal is upright."""
        return links.picture_corners(self, t)

    def traveler(self, t: float) -> tuple[float, float] | None:
        """Where the dot that takes the eye to the next graphic (`follow`) leaves from at `t`, or lands when this
        one comes in: a marker, the end of a line. By default the point the graphic is about."""
        return self.focus()

    def paint(self, cv: Canvas, t: float) -> None:
        """Every layer flat, without camera, lights or particles."""
        if not self.overlay:
            self.scenery(cv, t)
        self.draw(cv, t)
        if not self.overlay:
            self.foreground(cv, t)
        if not getattr(cv, "wordless", False):          # (the renderer, while the words fade)
            self.caption(cv, t)

    # ── depth: what the renderer does with the layers ────────────────────────
    def on_stage(self) -> bool:
        """Whether the theme's lights and particles belong here: yes on the theme's own stage, no in a place
        a template draws itself (it has its own light). Override it to choose."""
        return type(self).scenery is Scene.scenery

    def horizon_line(self) -> float | None:
        """Where the floor of its place starts, in pixels from the top (None: there is no floor): with footage behind the
        graphic, the floor stays under what stands on it and the footage takes the wall."""
        return None

    def takes_footage(self) -> bool:
        """Whether real footage can take the wall of its place: not on an overlay, nor where the template draws a place or a whole
        picture of its own. A pack's template may say so itself."""
        return not self.overlay and not self.own_picture and type(self).paint is Scene.paint and self.on_stage()

    def layered(self) -> bool:
        """Whether the renderer has to put the layers together itself (camera, lights, particles, footage). False:
        paint() is the whole picture."""
        if self.overlay or type(self).paint is not Scene.paint:
            return False
        if self.footage is not None:
            return True
        d = self.st.theme["decor"]
        lit = self.on_stage() and any(float(d.get(k) or 0) > 0 for k in ("lights", "particles", "entrance_light"))
        return lit or self._move() != "none" or bool(self.beats and self.pulse() > 0)

    def pulse(self) -> float:
        """How much the camera beats with the music (theme motion.pulse; 0: not at all)."""
        return 0.0 if self.overlay or self.camera == "none" else self.beat_share * cameras.pulse_of(self.st.theme)

    def leaves(self) -> dict:
        """What the next graphic of the video may want to know of this one (e.g. {"place": "street"}): it
        arrives in the `before` of a template that asks for its neighbours."""
        return {}

    def _move(self) -> str:
        if self.overlay:
            return "none"
        spec = self.spec if self.camera is None or self.spec.get("camera") else {**self.spec, "camera": self.camera}
        move = cameras.choose(spec, self.st.theme, self.st.vertical, self.name)
        return move if cameras.amount_of(self.spec, self.st.theme) > 0 else "none"

    def shot(self) -> cameras.Camera:
        """The camera of this graphic, with its move fitted to what the graphic draws."""
        st, move = self.st, self._move()
        moves = move != "none" or bool(self.beats and self.pulse() > 0)
        words, edges, middle = self.extent() if moves else (None, (), None)
        return cameras.Camera(st.W, st.H, move, cameras.amount_of(self.spec, st.theme), self.dur, self.settle, st.safe,
                              words, edges, self.beats, self.pulse(), self.parallax or cameras.parallax_of(st.theme),
                              cameras._seed(self.spec, self.name), self.focus() or middle)

    def extent(self) -> tuple[tuple[float, float, float, float] | None, tuple[str, ...], tuple[float, float] | None]:
        """(the box all its words take, the frame edges something of the subject is drawn up to all the time
        — a table, not what flies by — and the middle of all it draws)."""
        st, words, edges, drawn = self.st, [], None, []
        near, inside = st.px(40), st.px(5)             # (a wobbling line may stay a little inside)
        for t in sorted({self.settle * 0.6, self.settle, (self.settle + self.dur) / 2, max(self.dur - 0.04, 0.0)}):
            cv = ProbeCanvas(st.W, st.H, st.measure)
            self.draw(cv, t)
            # a word still flying in from outside is not where the words are
            words += [b for _, b in cv.text_boxes if t >= self.settle or (st.safe[0] - 1 <= b[0] and st.safe[1] - 1 <= b[1] and b[2] <= st.safe[2] + 1 and b[3] <= st.safe[3] + 1)]
            drawn += [box for _, box in cv.text_boxes + cv.shapes]
            now = set()
            for _, (x0, y0, x1, y1) in cv.shapes:
                tall, wide = y1 - y0 > 0.08 * st.H, x1 - x0 > 0.08 * st.W
                now |= {e for e, there in (("left", tall and -near < x0 < inside), ("right", tall and st.W - inside < x1 < st.W + near),
                                             ("top", wide and -near < y0 < inside), ("bottom", wide and st.H - inside < y1 < st.H + near))
                        if there}
            if t >= self.settle:
                edges = now if edges is None else edges & now
        box = union(drawn)
        middle = ((max(box[0], 0.0) + min(box[2], st.W)) / 2, (max(box[1], 0.0) + min(box[3], st.H)) / 2) if box else None
        return union(words), tuple(sorted(edges or ())), middle

    def frame_state(self, t: float) -> tuple[tuple, float]:
        """(key, time to draw) for the frame at `t`: frames with the same key look the same, so the
        renderer draws each key once. Objects move on twos when the theme says so. After the
        entrances the picture keeps living (ambient motion, stroke wobble) in a loop of
        motion.LOOP_TICKS steps (`laps` of them when what varies is on), so a settled graphic costs that
        many drawings at most."""
        m = self.st.theme["motion"]
        tick = motion.ticks(t)
        td = tick / motion.ON_TWOS_FPS if m.get("on_twos") else t
        first = motion.ticks(self.settle - 1e-9) + 1          # first whole tick at or after settle
        if (self.exit_at is not None and td >= self.exit_at) or tick < first:
            return ("moving", round(td, 4)), td
        alive = m.get("boil") or m.get("ambient", True)
        phase = (tick - first) % (motion.LOOP_TICKS * (self.laps if m.get("ambient", True) else 1)) if alive else 0
        return ("settled", phase), (first + phase) / motion.ON_TWOS_FPS

    def sounds(self) -> list[tuple[str, float]]:
        """(sound effect, seconds from the start of the graphic)."""
        return [("whoosh", 0.0)]

    def warnings(self) -> list[str]:
        """What is not a mistake but looks like one: told to the user when the graphic is made."""
        return []

    def lines(self) -> list[str]:
        """The words on screen once everything has appeared (to check there is time to read them)."""
        return []


TEMPLATES: dict[str, type[Scene]] = {}
ELEMENTS: dict[str, Callable] = {}
DRESSERS: list[Callable] = []


def template(name: str):
    """Registers a Scene class as a template (a pack can replace a built-in one)."""
    def register(cls: type[Scene]) -> type[Scene]:
        cls.name = name
        TEMPLATES[name] = cls
        return cls
    return register


def element(name: str):
    """Registers a reusable drawing, `fn(cv, st, x, y, t, **options)` (packs replace "marker" etc.)."""
    def register(fn: Callable) -> Callable:
        ELEMENTS[name] = fn
        return fn
    return register


def dresser(fn: Callable) -> Callable:
    """Registers `fn(spec, words, language) -> dict | None`: a pack's way to complete a graphic the engine
    chose for a sentence with what the whole sentence says (e.g. the place and mood of a scene). It returns
    the spec with its keys added, or None to leave it as it is."""
    DRESSERS.append(fn)
    return fn


def dress(spec: dict, words: list[str], language: str = "es") -> dict:
    """The spec of a graphic chosen for a sentence (`words`: its words as said), completed by the dressers
    a pack registered (none: the spec unchanged, the same object)."""
    for fn in DRESSERS:
        out = fn(dict(spec), list(words), language)
        if out:
            spec = out
    return spec


STYLES = {"solid": "solid", "flat": "flat", "solido": "solid", "sólido": "solid", "plano": "flat"}


def style_of(theme: dict) -> str:
    """The theme's decor.style: "solid" (default) or "flat" (the drawings without a place or volume)."""
    asked = theme["decor"].get("style")
    name = "solid" if asked in (None, "") else str(asked).strip().lower()
    if name not in STYLES:
        raise PlanError(f"theme decor.style: unknown style '{asked}'. Options: solid, flat")
    return STYLES[name]


def _check_theme(theme: dict) -> None:
    """PlanError when a value of the theme that only the renderer reads is wrong: told when the scene is
    made, not halfway through a render."""
    from .backing import look_of
    from .icons import check_depth

    check_depth(theme)
    look_of(theme)
    style_of(theme)
    cameras.parallax_of(theme)
    trail = str(theme["motion"].get("trail") or "none")
    if trail not in ("copies", "blur", "none"):
        raise PlanError(f"theme motion.trail: unknown value '{trail}'. Options: copies, blur, none")
    cameras.pulse_of(theme)
    for key in ("lights", "particles", "entrance_light"):
        cameras.number(theme["decor"].get(key) or 0, f"theme decor.{key}")


def vary_cameras(specs: list[dict], theme: dict, vertical: bool) -> list[dict]:
    """The specs of the graphics of a video in order, so that no two in a row take the same camera move."""
    def fixed(spec: dict) -> bool:
        kind = TEMPLATES.get(str(spec.get("template") or "").lower())
        return kind is None or kind.overlay or kind.camera is not None

    return cameras.varied(specs, theme, vertical, fixed)


def make_scene(spec: dict, stage: Stage) -> Scene:
    from .backing import of_scene

    name = str(spec.get("template") or "").lower()
    if name not in TEMPLATES:
        raise PlanError(f"Unknown graphic template '{name}'. Options: {', '.join(sorted(TEMPLATES))}")
    try:
        _check_theme(stage.theme)
        kind = TEMPLATES[name]
        flat = vars(kind).get("flat")           # its own: a pack's template built on this one is never swapped for the engine's
        scene = kind(spec, stage) if flat is None or style_of(stage.theme) == "solid" else flat(spec, stage)
        if type(scene) is kind and flat is not None and not scene.fits():     # it would not be read in its place
            try:
                scene = flat(spec, stage)
            except PlanError:                    # (more than the flat one takes: as it is)
                pass
        scene.footage, scene.no_footage = of_scene(scene)
        scene._move()                        # a camera that does not exist is an error of the plan, not of the render
        return scene
    except ValueError as e:                  # e.g. an unknown color name
        raise PlanError(f"Graphic '{name}': {e}") from None
