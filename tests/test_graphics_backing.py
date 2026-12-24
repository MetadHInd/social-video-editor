"""Real footage under the graphics: what is asked for, how it is read in time, the picture it makes and, above all, that the
words are still read over it. Synthetic clips drawn here; the checks look at the pixels of the finished frames."""
from __future__ import annotations

import subprocess

import cv2
import numpy as np
import pytest

from conftest import requires_ffmpeg
from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.domain.graphics import build_theme, make_scene
from social_video_editor.domain.graphics import backing as bk
from social_video_editor.domain.models import PlanError

V, L, S = (540, 960), (960, 540), (540, 540)
CW, CH, FPS = 320, 180, 30
BARS = {"template": "bars", "title": "Time to open an app", "data": "From zero:100, In memory:20", "unit": "%", "source": "Source: a test", "dur": 2.0}
TITLE = {"template": "title", "text": "How does a message travel?", "kicker": "Chapter 1", "icon": "phone", "dur": 2.0}
LIST = {"template": "list", "title": "For a longer day", "items": "Lower the light; Close the maps", "dur": 2.0}
DIAGRAM = {"template": "diagram", "title": "The way of a message", "nodes": "Phone, Router, Internet", "edges": "Phone>Router; Router>Internet", "dur": 2.0}
NUMBER = {"template": "number", "value": "240", "unit": "ms", "label": "A message takes", "source": "Source: a test", "dur": 2.0}
LINE = {"template": "line_chart", "title": "Phones sold", "data": "2015:12, 2018:30, 2024:75", "source": "Source: a test", "dur": 2.0}
KINETIC = {"template": "kinetic_title", "text": "Your phone does not need more memory", "highlight": "memory", "dur": 2.0}
LIGHT = {"colors": {"bg": "#F2F2EE", "paper": "#15171C", "ink": "#F7F7F2", "accent": "#1F5FE0"}}


def white(t):
    return np.full((CH, CW, 3), 255, np.uint8)


def dark(t):
    return np.full((CH, CW, 3), 5, np.uint8)


def busy(t):
    """A crowd of shapes of every color that crosses the frame."""
    rng, im = np.random.default_rng(4), np.full((CH, CW, 3), 180, np.uint8)
    for i in range(60):
        x, y, way = rng.uniform(0, CW), rng.uniform(0, CH), rng.choice([-1, 1])
        cv2.circle(im, (int((x + way * 60 * t) % CW), int(y)), int(rng.uniform(6, 18)), tuple(int(c) for c in rng.integers(0, 255, 3)), -1)
    return im


def ramp(t):
    """Gray that grows with the clip: 40 at its start, 40 more each second."""
    return np.full((CH, CW, 3), int(min(40 + 40 * t, 255)), np.uint8)


def film(path, draw, seconds=3.0, times=None, rotate=0):
    """A clip whose frame at second t is draw(t); times: the instants of its frames (a variable rate)."""
    times = list(times) if times is not None else [k / FPS for k in range(round(seconds * FPS))]
    raw = b"".join(draw(t).tobytes() for t in times)
    vf = []
    if times != [k / FPS for k in range(len(times))]:
        chain = "0"
        for k, t in enumerate(times):
            chain = f"if(eq(N,{k}),{t:.5f},{chain})"
        vf = ["-vf", f"settb=1/90000,setpts='({chain})/TB'", "-fps_mode", "passthrough", "-video_track_timescale", "90000"]
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{CW}x{CH}", "-r", str(FPS), "-i", "-", *vf,
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-bf", "0", "-pix_fmt", "yuv420p", str(path)], input=raw, check=True)
    if rotate:
        turned = path.with_name(f"turned_{path.name}")
        subprocess.run([FFMPEG, "-y", "-v", "error", "-display_rotation", str(rotate), "-i", str(path), "-c", "copy", str(turned)], check=True)
        return str(turned)
    return str(path)


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    folder = tmp_path_factory.mktemp("clips")
    return {**{f.__name__: film(folder / f"{f.__name__}.mp4", f) for f in (white, dark, busy, ramp)},
            "short": film(folder / "short.mp4", busy, 0.6)}


@pytest.fixture(scope="module")
def draw():
    return SkiaGraphicRenderer()


def scene(draw, spec, size=L, theme=None, **more):
    return make_scene({**spec, **more}, draw.stage(*size, build_theme(theme or {})))


def place(draw, sc, *times):
    """The picture behind the things at those instants."""
    c = draw.compositor(sc)
    try:
        return [np.asarray(c._backdrop(t)).copy() for t in times]
    finally:
        c.close()


# ── what is asked for ────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec, expected", [
    ({}, None), ({"backdrop": "none"}, None), ({"backdrop": False}, None), ({"backdrop": "No"}, None),
    ({"backdrop": "a.mp4"}, bk.Ask("a.mp4")), ({"backdrop": "footage"}, bk.Ask(project=True)), ({"backdrop": True}, bk.Ask(project=True)),
    ({"backdrop_query": "city at night"}, bk.Ask(query="city at night")),
    ({"backdrop": {"broll": "city"}}, bk.Ask(query="city")),
    ({"backdrop": {"footage": "a.mp4", "start": 2, "focus_x": 0.2}}, bk.Ask("a.mp4", start=2.0, focus=(0.2, None)))])
def test_the_forms_of_backdrop(spec, expected):
    assert bk.asked(spec) == expected


@pytest.mark.parametrize("value, says", [
    (7, "backdrop: a file"), ({"file": "a.mp4"}, "unknown key 'file'"), ({}, "it needs 'footage'"),
    ({"footage": "a.mp4", "focus_x": 3}, "focus_x"), ({"footage": "a.mp4", "start": "soon"}, "start")])
def test_a_backdrop_written_wrong_says_what_to_write(value, says):
    with pytest.raises(PlanError, match=says):
        bk.asked({"backdrop": value})


def test_a_clip_is_used_as_it_is_or_earlier_or_slower_or_round_again():
    assert bk.timing(10, 2, 4) == bk.Timing(2, 1.0)
    assert bk.timing(10, 8, 4) == bk.Timing(6, 1.0)                 # what is left is too short: from a little earlier
    assert bk.timing(3, 0, 4) == bk.Timing(0, 0.75)
    loop = bk.timing(1.5, 0, 8)
    assert loop.speed == bk.SLOWEST and 0 < loop.cross < loop.lap < 8


def test_no_pass_of_a_loop_jumps_into_the_next():
    loop = bk.timing(1.5, 0, 8)
    weights: list[dict] = []
    for k in range(8 * 60):
        m = loop.moment(k / 60)
        weights.append({(m.lap, round(m.at, 4)): m.mix, **({(m.lap - 1, round(m.before, 4)): 1 - m.mix} if m.before is not None else {})})
        assert 0 <= m.at <= 1.5 + 1e-6 and (m.before is None or 0 <= m.before <= 1.5 + 1e-6)
    laps = [{lap: sum(w for (n, _), w in x.items() if n == lap) for lap in range(8)} for x in weights]
    assert max(abs(a[n] - b[n]) for a, b in zip(laps, laps[1:]) for n in a) < 0.06


# ── the picture ──────────────────────────────────────────────────────────────
@requires_ffmpeg
@pytest.mark.parametrize("size", [V, L, S])
def test_the_place_gives_way_to_the_footage_and_the_things_stay(draw, clips, size):
    plain, over = scene(draw, BARS, size), scene(draw, BARS, size, backdrop=clips["busy"])
    a, b = draw.still(plain, 1.5).astype(int), draw.still(over, 1.5).astype(int)
    assert a.shape == b.shape == (size[1], size[0], 3)
    changed = np.abs(a - b).max(axis=2)
    assert (changed > 12).mean() > 0.2                              # the wall
    accent = (a[..., 1] > 200) & (a[..., 0] > 150) & (a[..., 2] < 90)            # a bar and its icon, solid
    core = cv2.erode(accent.astype(np.uint8), np.ones((5, 5))) > 0
    assert core.sum() > 200 and np.median(changed[core]) <= 2
    floor = slice(int(over.horizon_line()) + 40, None)              # the ground it stands on is the scene's own
    pa, pb = (place(draw, s, 1.5)[0][floor].astype(int) for s in (plain, over))
    assert np.abs(pa - pb).mean() < 6                               # (what is on the wall is no reflection of the floor)


@requires_ffmpeg
@pytest.mark.parametrize("light", [0.55, 1.0])
def test_skin_stays_the_color_of_skin(draw, tmp_path, light):
    """Between a dark table and a white wall: a hand is warm, whatever the colors of the theme."""
    skin = (np.array([224, 172, 140]) * light).astype(np.uint8)

    def hand(t):
        im = np.full((CH, CW, 3), 30, np.uint8)
        im[:, CW // 2:] = 230
        im[20:90, 40:280] = skin
        return im
    c = draw.compositor(scene(draw, BARS, backdrop=film(tmp_path / "hand.mp4", hand)))
    r, g, b = c._footage._tone(np.full((4, 4, 3), skin, np.uint8))[0, 0].astype(float)
    c.close()
    assert r > g > b and r - b >= 0.4 * (int(skin[0]) - int(skin[2])), (r, g, b)


@requires_ffmpeg
@pytest.mark.parametrize("size", [V, L])
def test_the_beams_of_a_title_go_on_faintly_over_the_footage(draw, clips, size, monkeypatch):
    sc = scene(draw, TITLE, size)
    (px, y), radii = (sc.lamp_x, sc.horizon), [0.75 * sc.lamp_x, 0.9 * sc.lamp_x]

    def beams(sc):
        x = place(draw, sc, 1.5)[0].astype(np.float32).mean(axis=2)
        around = [np.array([x[int(y + r * np.sin(a)), int(px + r * np.cos(a))] for a in np.linspace(np.pi, 1.5 * np.pi, 200)]) for r in radii]
        return float(np.mean([np.abs(v - cv2.GaussianBlur(v[None], (0, 0), 20)[0]).mean() for v in around]))
    plain, over = beams(scene(draw, TITLE, size)), beams(scene(draw, TITLE, size, backdrop=clips["dark"]))
    monkeypatch.setattr(type(sc), "through", 0.0)
    none = beams(scene(draw, TITLE, size, backdrop=clips["dark"]))
    assert 0.10 * plain < over < 0.40 * plain and over > 1.5 * none


@requires_ffmpeg
@pytest.mark.parametrize("theme", [None, LIGHT], ids=["dark", "light"])
@pytest.mark.parametrize("clip", ["white", "busy", "dark"])
@pytest.mark.parametrize("spec", [BARS, TITLE, LIST, DIAGRAM, NUMBER, LINE, KINETIC], ids=lambda s: s["template"])
def test_every_word_is_read_over_any_footage(draw, clips, spec, clip, theme):
    for size in (V, L):
        over, plain = scene(draw, spec, size, theme, backdrop=clips[clip]), scene(draw, spec, size, theme)
        words = bk.words_on(over)
        assert words
        coming, settled = (0.6, 1.1), (over.settle, 1.97)
        pics = {name: [bk.luminance(p.astype(np.float32)) for p in place(draw, sc, *coming, *settled)] for name, sc in (("over", over), ("plain", plain))}
        horizon = over.horizon_line() or 1e9
        for w in words:
            x0, y0, x1, y1 = (int(v) for v in w.box)
            now, then = ([bk.contrast(x[y0:y1 + 1, x0:x1 + 1], w.colors) for x in pics[name]] for name in ("over", "plain"))
            if w.edged and min(then) < 3:                           # (only its outline tells it apart, here as there)
                continue
            least = 3.0 if w.size >= bk.LARGE * min(size) / 1080 else 4.5
            asked = min(min(then[2:]), bk.PLENTY)
            if not w.edged and y1 < horizon:                        # (on the floor what is behind it is the scene's own)
                asked = max(asked, least)
            assert min(now[2:]) >= 0.93 * asked, (w.text, size, "settled", now, then)
            for a, b in zip(now[:2], then[:2]):                     # while the light it comes in with passes by
                assert a >= 0.93 * min(b, 4.5) and (a >= 3.0 or b < 3.0), (w.text, size, "coming in", now, then)


@requires_ffmpeg
def test_the_shade_grows_only_where_it_is_needed(draw, clips):
    def shades(clip):
        c = draw.compositor(scene(draw, LINE, backdrop=clips[clip]))
        c.close()
        return {r.word.text: r.shade for r in c.readings}
    on_white, on_dark = shades("white"), shades("dark")
    assert max(on_white.values()) > bk.SHADE and max(on_white.values()) <= bk.SHADE_MOST
    assert sum(on_white.values()) > sum(on_dark.values())


@requires_ffmpeg
def test_the_first_frame_already_moves_and_no_frame_jumps(draw, clips):
    for clip in ("busy", "short"):
        pics = place(draw, scene(draw, LIST, backdrop=clips[clip], dur=3.0), *(k / FPS for k in range(80)))
        steps = [np.abs(a.astype(int) - b.astype(int)).mean() for a, b in zip(pics, pics[1:])]
        assert steps[0] > 0.05
        assert max(steps) < 4 * np.median(steps) + 0.3, clip


@requires_ffmpeg
def test_a_clip_with_a_variable_rate_goes_at_its_own_time(draw, tmp_path):
    from social_video_editor.adapters.skia.backing import Backing

    times = [0.0, 0.1, 0.15, 0.9, 1.0, 1.7, 2.4, 2.5]
    file = film(tmp_path / "vfr.mp4", ramp, times=times)
    c = draw.compositor(scene(draw, BARS, backdrop=file))
    foot: Backing = c._footage
    assert foot.timing.speed == 1.0
    for t in (0.0, 0.5, 0.95, 1.5, 1.9):
        shown = max(x for x in times if x <= t + 1e-6)
        assert foot.raw(t).mean() == pytest.approx(40 + 40 * shown, abs=5)
    c.close()


@requires_ffmpeg
def test_a_clip_recorded_upright_is_seen_upright(draw, tmp_path):
    def sky(t):
        im = np.full((CH, CW, 3), 20, np.uint8)
        im[:, :CW // 2] = 235
        return im
    file = film(tmp_path / "phone.mp4", sky, 2.2, rotate=90)
    c = draw.compositor(scene(draw, BARS, V, backdrop=file))
    x = c._footage.raw(0.5).mean(axis=2)
    c.close()
    top, bottom, left, right = x[:x.shape[0] // 3].mean(), x[-(x.shape[0] // 3):].mean(), x[:, :60].mean(), x[:, -60:].mean()
    assert abs(top - bottom) > 150 and abs(left - right) < 20


@requires_ffmpeg
def test_a_photo_grows_slowly_and_the_crop_keeps_its_subject(draw, tmp_path):
    im = np.full((300, 1200, 3), 128, np.uint8)
    rng = np.random.default_rng(1)
    im[60:240, 900:1100] = rng.integers(0, 255, (180, 200, 3))
    file = tmp_path / "wide.png"
    cv2.imwrite(str(file), im)
    c = draw.compositor(scene(draw, BARS, V, backdrop=str(file)))
    assert c._footage.focus[0] > 0.6
    a, b = c._backdrop(0.0).astype(int), c._backdrop(1.9).astype(int)
    c.close()
    assert np.abs(a - b).mean() > 0.3
    fixed = draw.compositor(scene(draw, BARS, V, backdrop={"footage": str(file), "focus_x": 0.1}))
    assert fixed._footage.focus[0] == pytest.approx(0.1)


@requires_ffmpeg
def test_frames_and_stills_are_the_same_picture_and_nothing_is_left_open(draw, clips):
    sc = scene(draw, BARS, backdrop=clips["busy"], dur=0.8)
    frames = [np.frombuffer(f, np.uint8).reshape(540, 960, 3) for f in draw.frames(sc, FPS, 24)]
    assert len(frames) == 24
    assert np.abs(frames[12].astype(int) - draw.still(scene(draw, BARS, backdrop=clips["busy"], dur=0.8), 12 / FPS).astype(int)).mean() < 1.5
    c = draw.compositor(sc)
    c._backdrop(0.1)
    children = [clip._child for clip in c._footage._clips]
    assert children and all(child.poll() is None for child in children)
    c.close()
    assert all(child.poll() is not None for child in children)
    assert c.cache.used >= c._footage.nbytes > 0


@requires_ffmpeg
def test_the_footage_goes_on_while_the_next_picture_comes_in(draw, clips):
    """A graphic is drawn a little past its end under a transition: a clip with no time to spare does not stop there."""
    sc = scene(draw, LIST, backdrop=clips["ramp"], dur=3.0)
    c = draw.compositor(sc, 3.6)
    grays = [c._footage.raw(k / FPS).mean() for k in range(84, 108)]
    c.close()
    assert grays[-1] > grays[5] > grays[0] and max(np.diff(grays)) < 3
    n = sum(1 for _ in draw.frames(sc, FPS, 100))
    assert n == 100


@requires_ffmpeg
@pytest.mark.parametrize("start, lasts", [(5.45, 1.1), (3.3, 0.3)])
def test_a_white_shot_in_the_middle_of_a_long_clip_does_not_hide_the_words(draw, tmp_path, start, lasts):
    file = film(tmp_path / "cuts.mp4", lambda t: white(t) if start <= t < start + lasts else dark(t), 12.0)
    over = scene(draw, TITLE, backdrop=file, dur=12.0)
    inside = [start + p * lasts for p in (0.2, 0.5, 0.8)]
    pics = [bk.luminance(p.astype(np.float32)) for p in place(draw, over, *inside, 9.0)]
    for w in bk.words_on(over):
        x0, y0, x1, y1 = (int(v) for v in w.box)
        reads = [bk.contrast(x[y0:y1 + 1, x0:x1 + 1], w.colors) for x in pics]
        assert min(reads) >= 0.93 * 4.5, (w.text, reads)
    # one shade for the whole graphic: the words do not go light and dark with every cut
    c = draw.compositor(over)
    a, b = c._footage.fixed_part(c._place(1.0)).copy(), c._footage.fixed_part(c._place(inside[1]))
    c.close()
    assert np.array_equal(a, b)


@requires_ffmpeg
def test_a_clip_that_cannot_be_jumped_into_is_read_from_its_beginning(draw, tmp_path):
    """A .ts with one key frame: jumping to its middle gives nothing."""
    whole = film(tmp_path / "whole.mp4", ramp, 5.0)
    file = tmp_path / "long.ts"
    subprocess.run([FFMPEG, "-y", "-v", "error", "-i", whole, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-g", "9999", "-bf", "0",
                    "-pix_fmt", "yuv420p", str(file)], check=True)
    c = draw.compositor(scene(draw, BARS, backdrop={"footage": str(file), "start": 2.8}))
    for t in (0.0, 1.0, 1.9):
        assert c._footage.raw(t).mean() == pytest.approx(40 + 40 * (2.8 + t), abs=5)
    c.close()
    over = scene(draw, TITLE, backdrop={"footage": str(file), "start": 2.8})
    c = draw.compositor(over)
    late = c._footage.matrix[:, 3]
    c.close()
    c = draw.compositor(scene(draw, TITLE, backdrop=str(file)))
    assert np.all(late < c._footage.matrix[:, 3] - 10)                       # what was looked at is that part of it (brighter), not its first frame
    c.close()


@requires_ffmpeg
def test_a_clip_without_pictures_says_so(draw, tmp_path):
    from social_video_editor.adapters.skia.clips import Clip

    file = tmp_path / "gone.mp4"
    file.write_bytes(open(film(tmp_path / "ok.mp4", ramp, 3.0), "rb").read())
    c = draw.compositor(scene(draw, BARS, backdrop=str(file)))
    c._footage._clip(0)._read = lambda k: None
    with pytest.raises(PlanError, match="gone.mp4"):
        c._footage.raw(1.0)
    c.close()
    assert Clip(None, str(file), cover=(64, 36, 0.5, 0.5)).pixels(80) is not None


def test_a_huge_photo_says_that_it_is(draw, tmp_path):
    from PIL import Image

    file = tmp_path / "huge.png"
    Image.new("1", (20000, 10000)).save(file)
    with pytest.raises(PlanError, match=r"huge.png is too large a photo .*smaller"):
        scene(draw, BARS, backdrop=str(file))
    assert "smaller" in draw.footage_problem(str(file))


# ── who takes it ─────────────────────────────────────────────────────────────
@requires_ffmpeg
def test_overlays_and_whole_pictures_ignore_it_and_say_so(draw, clips):
    over = scene(draw, {"template": "lower_third", "text": "Ana"}, backdrop=clips["busy"])
    assert over.footage is None and "drawn over the video" in over.no_footage
    news = {"template": "headline", "text": "Prices go up again", "outlet": "A paper", "dur": 1.5}
    paper = scene(draw, news, backdrop=clips["busy"])
    assert paper.footage is None and "whole frame" in paper.no_footage
    assert np.array_equal(draw.still(paper, 1.0), draw.still(scene(draw, news), 1.0))
    assert scene(draw, news, backdrop="footage").no_footage == ""       # nobody asked for it on this one


@requires_ffmpeg
def test_a_theme_turns_it_off_or_changes_the_treatment(draw, clips):
    off = scene(draw, BARS, theme={"backdrop": {"footage": False}}, backdrop=clips["busy"])
    assert off.footage is None and "theme turns footage off" in off.no_footage

    def color(tint):
        p = place(draw, scene(draw, BARS, theme={"backdrop": {"tint": tint}}, backdrop=clips["busy"]), 1.0)[0][40:240].astype(float)
        return np.abs(p - p.mean(axis=2, keepdims=True) - (p - p.mean(axis=2, keepdims=True)).mean(axis=(0, 1))).mean()
    assert color(0.0) > 1.6 * color(1.0)
    for wrong, says in (({"tint": 4}, "tint"), ({"haze": 1}, "unknown key 'haze'")):
        with pytest.raises(PlanError, match=says):
            scene(draw, BARS, theme={"backdrop": wrong})


def test_a_query_without_its_clip_keeps_the_place_and_says_what_to_run(draw):
    waiting = scene(draw, BARS, backdrop_query="city at night")
    assert waiting.footage is None and "sve broll" in waiting.no_footage and "city at night" in waiting.no_footage
    assert np.array_equal(draw.still(waiting, 1.0), draw.still(scene(draw, BARS), 1.0))


def test_a_file_that_is_not_there_is_an_error(draw, tmp_path):
    with pytest.raises(PlanError, match="not found or not a readable"):
        scene(draw, BARS, backdrop="nowhere.mp4")
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not a photo")
    with pytest.raises(PlanError, match="broken.jpg"):
        scene(draw, BARS, backdrop=str(broken))


def test_the_clips_of_a_project_go_where_their_words_say_and_never_twice_in_a_row():
    files = [("phone.mp4", {"phone", "table"}), ("city.mp4", {"city", "night"})]
    assert bk.share_out([{"city"}, {"message", "phone"}, {"night"}], files) == [1, 0, 1]
    got = bk.share_out([set()] * 6, files)
    assert all(a != b for a, b in zip(got, got[1:]))
