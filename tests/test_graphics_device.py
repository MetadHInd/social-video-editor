"""The `device` template: a picture or a video on a solid device. The videos are synthetic: each frame is one gray that
says which frame it is, so a test reads from the pixels what second is on the screen."""
from __future__ import annotations

import subprocess

import numpy as np
import pytest

from conftest import requires_ffmpeg
from social_video_editor.adapters.files import legacy_es
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.application.cutaways import files_signature, project_files
from social_video_editor.container import build_services
from social_video_editor.domain.graphics import Stage, build_theme, make_scene, parse_cue
from social_video_editor.domain.graphics.device import read_taps
from social_video_editor.domain.graphics.probe import ProbeCanvas
from social_video_editor.domain.models import PlanError

VERTICAL, LANDSCAPE = (1080, 1920), (1920, 1080)
PRINTED = {"stroke": {"outline": 6, "halo": 3}, "halftone": {"shadow_offset": 12}, "motion": {"on_twos": True}}
LONG = "An uncommonly long title that explains the whole application from its beginning to its very end"


def stage(size=VERTICAL, shape=(720, 1560), clip=None, theme=None):
    return Stage(*size, build_theme(theme), image_size=lambda file: shape, clip=lambda file: clip)


def scene(size=VERTICAL, shape=(720, 1560), clip=None, theme=None, **spec):
    return make_scene({"template": "device", "image": "a.mp4" if clip else "a.png", **spec}, stage(size, shape, clip, theme))


def probe(s, t):
    cv = ProbeCanvas(s.st.W, s.st.H, s.st.measure)
    s.draw(cv, t)
    return cv


# ── what it asks for ─────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec, message", [
    ({"image": ""}, "needs 'image'"),
    ({"device": "watch"}, "not one of phone, tablet, laptop"),
    ({"area": "0.1, 0.2, 0.3"}, "area is 'x, y, width, height'"),
    ({"area": "0.8, 0.2, 0.3, 0.1"}, "inside the screen"),
    ({"taps": "0.5"}, "a tap is 'x, y, second'"),
    ({"taps": "0.5, 1.4, 1"}, "from 0 to 1"),
    ({"clip_start": "-2"}, "0 or more seconds"),
    ({"clip_start": "soon"}, "number of seconds"),
])
def test_mistakes_say_what_to_fix(spec, message):
    with pytest.raises(PlanError, match=message):
        scene(**spec)


def test_a_missing_or_unreadable_file_and_a_start_past_the_end_are_errors():
    with pytest.raises(PlanError, match="not found or not readable: gone.mp4"):
        scene(image="gone.mp4")
    with pytest.raises(PlanError, match="not found or not readable: gone.png"):
        make_scene({"template": "device", "image": "gone.png"}, Stage(*VERTICAL, build_theme(), image_size=lambda f: None))
    with pytest.raises(PlanError, match=r"clip_start 9 is past the end of a.mp4 \(4.0 s\)"):
        scene(clip=(720, 1560, 4.0), clip_start=9)


def test_the_device_follows_the_shape_of_the_picture_unless_it_is_said():
    assert scene(shape=(720, 1560)).screens[0].kind == "phone"
    assert scene(shape=(1000, 1200)).screens[0].kind == "tablet"
    assert scene(shape=(1600, 1000)).screens[0].kind == "laptop"
    assert scene(shape=(1600, 1000), device="tablet").screens[0].kind == "tablet"


def test_taps_are_read_as_text_or_data_and_come_one_after_another_without_seconds():
    assert read_taps("0.5, 0.3, 1.2; 0.7, 0.8") == [(0.5, 0.3, 1.2), (0.7, 0.8, None)]
    assert read_taps([[0.5, 0.3, 1]]) == [(0.5, 0.3, 1.0)] and read_taps(None) == []
    at = [when for _, _, when in scene(taps="0.5,0.3; 0.7,0.8").taps]
    assert at[1] == pytest.approx(at[0] + 0.9)
    assert ("pop", 1.2) in scene(taps="0.5, 0.3, 1.2").sounds()


def test_spanish_names_with_accents_and_capitals():
    spec = legacy_es.graphic(parse_cue('Dispositivo imagen="a.mp4" dispositivo=Teléfono inicio_clip=2 área="0,0,1,0.2" área_en=1 toques="0.5,0.5" Título=x'))
    assert spec == {"template": "device", "image": "a.mp4", "device": "phone", "clip_start": "2", "area": "0,0,1,0.2", "area_at": "1",
                    "taps": "0.5,0.5", "title": "x"}
    assert legacy_es.cue({"template": "dispositivo", "dispositivo2": "Portátil"}) == {"template": "device", "device2": "laptop"}


# ── the picture ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
@pytest.mark.parametrize("theme", [None, PRINTED])
@pytest.mark.parametrize("spec", [
    {}, {"title": LONG, "kicker": "New", "label": "A note that is also rather long", "source": "Source: sample"},
    {"title": "Hi", "area": "0.1,0.1,0.8,0.15", "label": "Look here"}, {"title": "Two", "image2": "b.png"}, {"dur": 1.5, "area": "0,0,1,0.2", "taps": "0.5,0.5,1.4"},
    {"dur": 12, "taps": "0.5,0.5,1; 0.2,0.9,11.9"}])
@pytest.mark.parametrize("shape", [(720, 1560), (1600, 1000)])
def test_its_words_stay_in_the_safe_zone_and_never_on_each_other(size, theme, spec, shape):
    s = scene(size, shape, theme=theme, **spec)
    x0, y0, x1, y1 = s.st.safe
    for t in (0.0, 0.3, s.settle, s.dur - 0.05):
        words = [b for _, b in probe(s, t).text_boxes]
        for b in words:
            assert b[0] > x0 - 30 and b[2] < x1 + 30 and b[1] > y0 - 40 and b[3] < y1 + 40, (t, b)
        for i, a in enumerate(words):
            for b in words[i + 1:]:
                assert min(a[2], b[2]) - max(a[0], b[0]) < 6 or min(a[3], b[3]) - max(a[1], b[1]) < 0.3 * (a[3] - a[1]), (t, a, b)


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_screen_is_large_and_there_from_the_first_frame_and_comes_closer(size):
    s = scene(size, title="Hello")

    def area(t):
        images = [b for name, b in probe(s, t).shapes if name == "image"]
        return max((b[2] - b[0]) * (b[3] - b[1]) for b in images) / (size[0] * size[1])
    assert area(0.0) > 0.08 and area(s.arrive) > 1.3 * area(0.0) and area(s.arrive) > 0.12


def test_a_phone_fills_the_frame():
    def box(size, **spec):
        s = scene(size, title="Hello", **spec)
        images = [b for name, b in probe(s, s.dur - 0.05).shapes if name == "image"]
        return max(images, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    a = box(VERTICAL)
    assert (a[2] - a[0]) / 1080 > 0.5
    for spec in ({}, {"caption": "One line of text"}):
        a = box(LANDSCAPE, **spec)
        assert (a[3] - a[1]) / 1080 > 0.78 and a[1] > 0 and a[3] < 1080


@pytest.mark.parametrize("size", [VERTICAL, LANDSCAPE])
def test_the_label_of_the_raised_area_hangs_from_it_and_the_screen_comes_back(size):
    s = scene(size, area="0.03,0.15,0.94,0.15", label="Updated every night", area_at=1.0, dur=6.0)
    (_, y, _, h), _, _, _ = s._slab(5.0)
    assert y + h + s._foot(1.0) <= 1.0
    letters = next(b for w, b in probe(s, 5.0).text_boxes if w == "Updated every night")
    assert letters[3] - letters[1] > 18

    s._reflection = lambda *args: None

    def dim(t):
        ink = s.st.theme["colors"]["ink"]
        return max(c[3] for c in probe(s, t).calls if c[0] == "fill" and c[2] == ink and c[3] < 0.39 and c[1].bounds()[:2] == (0, 0)
                   and c[1].bounds()[2] == 1000)
    assert 0.29 < dim(1.7) < 0.36 and 0.17 < dim(5.0) < 0.23


def test_the_raised_area_is_level_and_larger_than_on_the_screen():
    s = scene(area="0.1,0.3,0.4,0.1", area_at=1.0)
    (x, y, w, h), q, lift, (ax, ay, aw, ah) = s._slab(s.settle)
    assert q == 1.0 and w > 1.5 * aw and lift > 0 and w / h == pytest.approx(aw / ah)
    assert abs(s._pose(s.settle)[0]) < abs(s._pose(1.0)[0])          # it turned towards the viewer to be read


def test_a_video_is_drawn_for_each_frame_in_step_and_stops_with_its_last_one():
    s = scene(clip=(720, 1560, 3.0), clip_start=1.0, dur=5.0)

    def shown(t):
        return {c[1] for c in probe(s, t).calls if c[0] == "image"}
    assert shown(0.5) == {"a.mp4#t=1.5000"} and shown(4.0) == {"a.mp4#t=3.0000"}
    assert s.frame_state(1.51)[0] != s.frame_state(1.52)[0]           # also between two steps of an animation on twos
    assert s.frame_state(4.0)[0][0] == "settled"                      # it ended: the usual loop
    still = scene()
    assert still.frame_state(4.0)[0][0] == "settled"


def test_a_page_longer_than_the_screen_goes_down_and_stops_at_the_area():
    s = scene(shape=(1000, 6000))
    assert s.screens[0].scrolls and s._scroll(s.screens[0], 0.0) == 0 and s._scroll(s.screens[0], s.dur) == 1
    at = scene(shape=(1000, 6000), area="0,0.5,1,0.05", area_at=2.0)
    assert at._scroll(at.screens[0], 2.0) == at._scroll(at.screens[0], 4.0) == 1


# ── real videos ──────────────────────────────────────────────────────────────
W, H, STEP = 108, 234, 7


def gray(k: int) -> int:
    return 16 + STEP * (k % 32)


def record(path, times, rotate=0):
    """A video whose frame k is the gray(k), with the times given (the last one lasts 0.1 s; without an edit list, where FFmpeg 7 cuts
    that one away)."""
    raw = b"".join(np.full((H, W, 3), gray(k), np.uint8).tobytes() for k in range(len(times)))
    turns = "+".join(f"eq(N,{k})*{t:.6f}" for k, t in enumerate(times))
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "-", "-vf",
                    f"settb=1/90000,setpts='({turns})/TB'", "-fps_mode", "passthrough", "-use_editlist", "0", "-c:v", "libx264", "-qp", "1", "-pix_fmt", "yuv420p", str(path)],
                   input=raw, check=True)
    if rotate:
        turned = path.with_name("turned.mp4")
        subprocess.run([FFMPEG, "-y", "-v", "error", "-display_rotation", str(rotate), "-i", str(path), "-c", "copy", str(turned)], check=True)
        return turned
    return path


def level(image) -> int:
    pixels = image.toarray()
    return int(round(float(pixels[pixels.shape[0] // 2, pixels.shape[1] // 2, :3].mean())))


@pytest.fixture
def clips():
    skia = pytest.importorskip("skia", reason="the graphics extra is not installed", exc_type=ImportError)
    from social_video_editor.adapters.skia.clips import ClipStore

    store = ClipStore(skia)
    yield store
    store.close()


@requires_ffmpeg
def test_the_frame_on_screen_is_the_one_of_that_second_whatever_the_rate_and_the_order(clips, tmp_path):
    times = [0.0, 0.03, 0.06, 0.5, 0.52, 0.9, 1.4, 1.45, 2.3, 4.9, 5.0]           # a variable frame rate
    file = str(record(tmp_path / "vfr.mp4", times))
    assert clips.about(file)[:2] == (W, H) and 5.0 < clips.about(file)[2] < 8.0      # (its last frame has no end of its own)
    wanted = [(0.0, 0), (0.04, 1), (0.3, 2), (0.49, 2), (0.51, 3), (1.0, 5), (2.0, 7), (4.0, 8), (4.95, 9), (9.0, 10), (0.55, 4), (4.0, 8), (0.0, 0)]
    for t, k in wanted:
        assert abs(level(clips.get(f"{file}#t={t}")) - gray(k)) <= 3, (t, k)


@requires_ffmpeg
def test_a_clip_held_sideways_is_shown_upright(clips, tmp_path):
    file = str(record(tmp_path / "v.mp4", [k / 30 for k in range(6)], rotate=90))
    assert clips.about(file)[:2] == (H, W)
    picture = clips.get(f"{file}#t=0.1")
    assert (picture.width(), picture.height()) == (H, W) and abs(level(picture) - gray(3)) <= 3


@requires_ffmpeg
@pytest.mark.parametrize("rotate, shape", [(0, (W * 4 / 3, H)), (90, (H, W * 4 / 3))])
def test_a_clip_whose_pixels_are_not_square_is_shown_as_wide_as_it_is_watched(clips, tmp_path, rotate, shape):
    plain = record(tmp_path / "v.mp4", [k / 30 for k in range(6)])
    wide = tmp_path / "wide.mp4"
    subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(plain), "-vf", "setsar=4/3", "-c:v", "libx264", "-qp", "1", str(wide)], check=True)
    if rotate:
        turned = tmp_path / "wide_turned.mp4"
        subprocess.run([FFMPEG, "-y", "-v", "error", "-display_rotation", str(rotate), "-i", str(wide), "-c", "copy", str(turned)], check=True)
        wide = turned
    w, h, _ = clips.about(str(wide))
    assert w / h == pytest.approx(shape[0] / shape[1], rel=0.03)
    picture = clips.get(f"{wide}#t=0.1")
    assert picture.width() / picture.height() == pytest.approx(shape[0] / shape[1], rel=0.03) and abs(level(picture) - gray(3)) <= 3


@requires_ffmpeg
def test_one_picture_of_a_graphic_leaves_no_decoder_running(tmp_path):
    pytest.importorskip("skia", reason="the graphics extra is not installed", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    file, renderer = str(record(tmp_path / "v.mp4", [k / 15 for k in range(30)])), SkiaGraphicRenderer()
    s = make_scene({"template": "device", "image": file, "dur": 2.0}, renderer.stage(270, 480, build_theme()))
    assert renderer.still(s, 1.0).any()
    store = renderer._images.clips._clips
    assert store and all(c._child is None for _, c in store.values())


@requires_ffmpeg
def test_a_file_that_is_not_a_video_and_one_that_is_replaced(clips, tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    assert clips.about(str(bad)) is None and clips.about(str(tmp_path / "gone.mp4")) is None
    file = record(tmp_path / "v.mp4", [0.0, 0.1])
    assert abs(level(clips.get(f"{file}#t=0")) - gray(0)) <= 3
    record(tmp_path / "v.mp4", [0.0, 0.1, 0.2, 0.3])
    assert abs(level(clips.get(f"{file}#t=0.35")) - gray(3)) <= 3


@requires_ffmpeg
def test_a_recording_plays_inside_the_rendered_graphic_and_is_not_kept_in_memory(tmp_path):
    pytest.importorskip("skia", reason="the graphics extra is not installed", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    file = str(record(tmp_path / "v.mp4", [k / 15 for k in range(30)]))
    renderer = SkiaGraphicRenderer()
    st = renderer.stage(360, 640, build_theme({"decor": {"entrance_light": 0, "particles": 0}}))
    s = make_scene({"template": "device", "image": file, "dur": 2.0, "camera": "none"}, st)
    x = (s.cam.project((0.0, s.screens[0].h * 0.5, 0.0)))
    seen = []
    for i, frame in enumerate(renderer.frames(s, 30, 60)):
        if i in (30, 40, 50, 58):
            seen.append(int(np.frombuffer(frame, np.uint8).reshape(640, 360, 3)[int(x[1]) + 20, int(x[0]) - 30].mean()))
    for got, k in zip(seen, (15, 20, 25, 29)):
        assert abs(got - gray(k)) < 26, (seen, k)                      # (a band of light crosses the glass)
    assert not renderer._images._images                                # no frame of it was kept as a picture
    assert all(c._child is None for _, c in renderer._images.clips._clips.values())      # and nothing is left running


def test_the_files_are_found_in_the_project_and_are_part_of_the_cache_key(tmp_path):
    svc = build_services()
    (tmp_path / "a.mp4").write_bytes(b"one")
    (tmp_path / "b.png").write_bytes(b"two")
    spec = project_files(svc, tmp_path, {"template": "device", "image": "a.mp4", "image2": "b.png"})
    assert spec["image"] == str(tmp_path / "a.mp4") and spec["image2"] == str(tmp_path / "b.png")
    before = files_signature(svc, spec)
    assert set(before) == {"image", "image2"}
    (tmp_path / "b.png").write_bytes(b"another one")
    assert files_signature(svc, spec) != before
