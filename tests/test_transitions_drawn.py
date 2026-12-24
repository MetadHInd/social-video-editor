"""The transitions the engine draws (domain/transition_motion.py, changes.py): what they leave untouched (lengths,
words, first and last frame), what they never do (dark or bright frames), and where they start from."""
from __future__ import annotations

import json
import math
import os
import subprocess

import numpy as np
import pytest
import yaml
from conftest import requires_ffmpeg
from test_cutaways_render import explainer_project

from social_video_editor.adapters.ffmpeg import filters
from social_video_editor.adapters.ffmpeg.encoder import FfmpegEncoder
from social_video_editor.adapters.ffmpeg.transition_renderer import FfmpegTransitionRenderer
from social_video_editor.adapters.opencv.transition_painter import Painter, Planes
from social_video_editor.adapters.system.tools import FFMPEG, FFPROBE
from social_video_editor.domain import changes
from social_video_editor.domain import transition_motion as tm
from social_video_editor.domain.cutaways import Cutaway, soften
from social_video_editor.domain.graphics import build_theme, make_scene
from social_video_editor.domain.models import PlanError
from social_video_editor.domain.transitions import CUTAWAY_NAMES, DRAWN, TRANSITIONS

SHAPES = {"vertical": (180, 320), "landscape": (320, 180), "square": (240, 240)}
CFG = {"script": {"cutaway_fade": 0.2}, "transitions": {}, "output": {"fps": 30}}


def marks(W, H):
    return tm.Marks(point=(0.4 * W, 0.6 * H), area=(0.2 * W, 0.3 * H, 0.7 * W, 0.6 * H), leave=(0.8 * W, 0.4 * H),
                    land=(0.3 * W, 0.5 * H))


def flat(W, H, y, u=128, v=128) -> Planes:
    uv = np.empty((H // 2, W // 2, 2), np.uint8)
    uv[:] = (u, v)
    return Planes(np.full((H, W), y, np.uint8), uv)


# ── the drawing ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("name", DRAWN)
def test_it_starts_and_ends_as_its_neighbours_and_never_goes_dark_or_white(name, shape):
    W, H = SHAPES[shape]
    old, new = flat(W, H, 110), flat(W, H, 140)
    p = Painter(name, W, H, marks(W, H), 24)
    assert p.name == name                                                      # with its marks, no fallback
    assert p.frame(old, new, 0.0) is old and p.frame(old, new, 1.0) is new
    seen = []
    for k in range(1, 23):
        y = p.frame(old, new, tm.progress(k, 24)).y
        assert 72 <= y.mean() <= 146 and np.quantile(y, 0.02) >= 60             # shadows, but never a dark frame
        assert (y > 200).mean() < 0.05                                          # a line of light, never a flash
        seen.append(y.astype(float).mean())
    assert abs(seen[0] - 110) < 4 and abs(seen[-1] - 140) < 4                    # it starts and lands softly
    assert max(abs(a - b) for a, b in zip(seen, seen[1:])) < 9                  # and nothing jumps


def test_the_pictures_given_are_not_painted_on():
    W, H = 180, 320
    for name in DRAWN:
        old, new = flat(W, H, 110), flat(W, H, 140)
        Painter(name, W, H, marks(W, H), 20).frame(old, new, 0.5)
        assert (old.y == 110).all() and (new.y == 140).all() and (old.uv == 128).all() and (new.uv == 128).all()


@pytest.mark.parametrize("name", DRAWN)
def test_a_painter_leaves_nothing_in_memory_once_it_is_done(name):
    import gc
    import weakref

    W, H = 180, 320
    painter = Painter(name, W, H, marks(W, H), 20)
    painter.frame(flat(W, H, 110), flat(W, H, 140), 0.5)
    gone = weakref.ref(painter)
    gc.disable()
    try:
        del painter
        assert gone() is None                                                   # a cycle would wait for the collector
    finally:
        gc.enable()


def test_without_a_place_to_go_into_or_after_it_slides():
    assert tm.drawable("through", tm.Marks(), 180, 320) == tm.drawable("follow", tm.Marks(), 180, 320) == "glide"
    assert tm.drawable("out_of", tm.Marks(area=(0, 0, 180, 320)), 180, 320) == "glide"          # it is the whole frame already
    assert tm.drawable("through", tm.Marks(area=(10, 10, 14, 14)), 180, 320) == "glide"
    assert tm.drawable("crystal", tm.Marks(), 180, 320) == "crystal"


@pytest.mark.parametrize("shape", SHAPES)
def test_the_facets_are_few_and_tile_the_frame(shape):
    W, H = SHAPES[shape]
    pieces = tm.facets(W, H, None)

    def area(c):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, c[1:] + c[:1]))) / 2
    assert 5 <= len(pieces) <= 10
    assert sum(area(f.corners) for f in pieces) == pytest.approx(W * H, rel=1e-6)


def test_the_dive_ends_with_the_area_filling_the_frame():
    end = tm.dive(1.0, 1080, 1920, (200, 300, 700, 900))
    assert end.level == 1 and end.sheet == pytest.approx((0, 0, 1080, 1920), abs=1e-6)
    start = tm.dive(0.0, 1080, 1920, (200, 300, 700, 900))
    assert (start.zoom, start.level, start.lit) == (1, 0, 1)


# ── the clips ────────────────────────────────────────────────────────────────
def pictures(W, H, n, seed):
    """n frames of a moving gradient with a block: every frame is different."""
    yy, xx = np.mgrid[0:H, 0:W]
    for k in range(n):
        a = np.stack([(xx * 0.5 + 2 * k + seed) % 200 + 20, (yy * 0.4 + seed * 2) % 180 + 30, np.full((H, W), 90 + seed % 60)], -1)
        a[H // 4:H // 2, (4 * k) % (W // 2):(4 * k) % (W // 2) + W // 4] = 230
        yield a.astype(np.uint8).tobytes()


def raw(path, W, H):
    out = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.uint8).reshape(-1, H, W)


def seen(path, W, H):
    """The frames of a clip as they are seen (RGB, its color tags honored)."""
    out = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.uint8).reshape(-1, H, W, 3).astype(int)


def shot(path, W, H, fps, n, source):
    """A clip tagged BT.709, as the engine encodes the shots of a video. source: a lavfi picture."""
    vf = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"{source}:s={W}x{H}:r={fps},format=rgb24", "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-frames:v", str(n), "-t", f"{n / fps:.4f}", "-vf", vf, "-c:v", "libx264", "-crf", "10",
                    "-c:a", "pcm_s16le", str(path)], check=True)
    return path


@pytest.mark.integration
@requires_ffmpeg
@pytest.mark.parametrize("shape,fps", [("vertical", 25), ("landscape", 24), ("square", 50)])
def test_each_clip_has_its_frames_and_meets_its_neighbours(tmp_path, shape, fps):
    W, H = SHAPES[shape]
    enc, r = FfmpegEncoder(), FfmpegTransitionRenderer()
    a = enc.encode_frames(pictures(W, H, 30, 0), 30, W, H, fps, tmp_path / "a.mkv")
    b = enc.encode_frames(pictures(W, H, 30, 77), 30, W, H, fps, tmp_path / "b.mkv")
    old, new = seen(a, W, H), seen(b, W, H)
    for name in DRAWN:
        out = r.render(name, {"file": a, "first": 17}, {"file": b, "first": 0}, 13, W, H, fps, marks(W, H), tmp_path / f"{name}.mkv")
        got = seen(out, W, H)
        assert len(got) == 13
        assert np.abs(got[0] - old[17]).mean() < 2.5 and np.abs(got[-1] - new[12]).mean() < 2.5
    again = r.render("crystal", {"file": a, "first": 17}, {"file": b, "first": 0}, 13, W, H, fps, marks(W, H), tmp_path / "2.mkv")
    assert (tmp_path / "crystal.mkv").read_bytes() == again.read_bytes()        # same input, same bytes


@pytest.mark.integration
@requires_ffmpeg
def test_a_source_that_ends_early_holds_its_last_frame_and_an_empty_one_is_an_error(tmp_path):
    W, H = SHAPES["vertical"]
    enc, r = FfmpegEncoder(), FfmpegTransitionRenderer()
    a = enc.encode_frames(pictures(W, H, 10, 0), 10, W, H, 30, tmp_path / "a.mkv")
    out = r.render("glide", {"file": a, "first": 6}, {"file": a, "first": 0}, 12, W, H, 30, tm.Marks(), tmp_path / "t.mkv")
    assert len(raw(out, W, H)) == 12
    out = r.render("glide", {"file": a, "first": 40}, {"file": a, "first": 0}, 12, W, H, 30, tm.Marks(), tmp_path / "late.mkv")
    got = seen(out, W, H)
    assert len(got) == 12 and np.abs(got[0] - seen(a, W, H)[9]).mean() < 2.5           # it had ended: its last frame
    empty = tmp_path / "empty.mkv"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1", "-c:a", "pcm_s16le", str(empty)],
                   check=True)
    with pytest.raises(RuntimeError, match="No picture to draw a transition from in .*empty.mkv"):
        r.render("glide", {"file": empty, "first": 40}, {"file": a, "first": 0}, 12, W, H, 30, tm.Marks(), tmp_path / "x.mkv")
    assert not (tmp_path / "x.mkv").exists()


@pytest.mark.integration
@requires_ffmpeg
def test_the_colors_do_not_step_where_a_change_meets_a_shot_and_a_graphic(tmp_path):
    """The shots are tagged BT.709 and the graphics carry no tag: the piece shows both as they are seen."""
    W, H, r = 180, 320, FfmpegTransitionRenderer()
    video = shot(tmp_path / "v.mkv", W, H, 30, 20, "color=c=0xC82A1E")
    graphic = FfmpegEncoder().encode_frames((bytes([194, 242, 46]) * (W * H) for _ in range(20)), 20, W, H, 30, tmp_path / "g.mkv")
    looks = {f: seen(f, W, H)[10].reshape(-1, 3).mean(axis=0) for f in (video, graphic)}
    joined = {"segments": [{"dur": 20 / 30, "overlap": 0.0, "transition": "cut"}] * 2, "files": [graphic, video], "first": 20}
    for k, (a, b) in enumerate(((video, graphic), (graphic, video), (video, joined), (joined, graphic))):
        old, new = ({"file": x, "first": 3} if x is not joined else x for x in (a, b))
        out = seen(r.render("glide", old, new, 10, W, H, 30, tm.Marks(), tmp_path / f"{k}.mkv"), W, H)
        ends = [looks[video if x is joined else x] for x in (a, b)]
        assert np.abs(out[0].reshape(-1, 3).mean(axis=0) - ends[0]).max() < 6
        assert np.abs(out[-1].reshape(-1, 3).mean(axis=0) - ends[1]).max() < 6
    graph, v, a = filters.join(joined["segments"], 30)                                  # and in the video: each its own color
    whole = tmp_path / "whole.mkv"
    subprocess.run([FFMPEG, "-v", "error", "-i", str(graphic), "-i", str(video), "-filter_complex", f"{graph};{v}format=yuv420p[p]",
                    "-map", "[p]", "-map", a, "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-colorspace", "bt709", "-c:v", "libx264", "-crf", "8", "-c:a", "pcm_s16le", str(whole)], check=True)
    for k, source in ((10, graphic), (30, video)):
        assert np.abs(seen(whole, W, H)[k].reshape(-1, 3).mean(axis=0) - looks[source]).max() < 6, k
    dot = r.render("follow", {"file": video}, {"file": video}, 9, W, H, 30, tm.Marks(leave=(90, 160), land=(90, 160), color="#2E7DF2"),
                   tmp_path / "dot.mkv")
    frame = seen(dot, W, H)[4].reshape(-1, 3)
    assert np.abs(frame - (0x2E, 0x7D, 0xF2)).max(axis=1).min() < 14                     # …and the dot has its own color


def counting(path, W, H, fps, n):
    """n frames, each with its number written in eight black or white bars."""
    def frame(k):
        a = np.zeros((H, W, 3), np.uint8)
        for bit in range(8):
            a[:, bit * W // 8:(bit + 1) * W // 8] = 235 if k >> bit & 1 else 20
        return a.tobytes()
    return FfmpegEncoder().encode_frames((frame(k) for k in range(n)), n, W, H, fps, path)


@pytest.mark.integration
@requires_ffmpeg
@pytest.mark.parametrize("fps", [24, 25, 30, 60])
def test_a_picture_over_the_video_plays_every_frame_once_whatever_its_start(tmp_path, fps):
    """Seconds divided by the time base fell short of the frame at some starts (4.1 s at 30): one frame stayed twice."""
    W, H, n = 64, 48, fps
    over = counting(tmp_path / "over.mkv", W, H, fps, n + 4)
    under = [FfmpegEncoder().encode_frames((bytes([90]) * (W * H * 3) for _ in range(3 * fps)), 3 * fps, W, H, fps, tmp_path / f"u{k}.mkv")
             for k in range(2)]
    joins = [{"dur": 3.0, "overlap": 0.0, "transition": "cut"}, {"dur": 3.0, "overlap": 0.4, "transition": "dissolve"}]
    joins[1]["overlap"] = round(0.4 * fps) / fps
    for first in (0, round(0.7 * fps), round(1.1 * fps), round(1 / 3 * fps) + 1, round(4.1 * fps), round(4.3 * fps) + 1):
        for fade in (0.0, 0.2):
            graph, v, a = filters.join(joins, fps)
            laid, v = filters.cutaways(v, [{"start": first / fps, "end": (first + n) / fps, "fade_in": fade, "fade_out": 0.0}], 2, fps)
            out = subprocess.run([FFMPEG, "-v", "error", *(x for f in (*under, over) for x in ("-i", str(f))), "-filter_complex",
                                  f"{graph};{laid}", "-map", v, "-f", "rawvideo", "-pix_fmt", "gray", "-", "-map", a, "-f", "null", os.devnull],
                                 capture_output=True, check=True).stdout
            frames = np.frombuffer(out, np.uint8).reshape(-1, H, W)
            read = [sum(int(f[24, bit * 8 + 4] > 128) << bit for bit in range(8)) for f in frames[first:first + n]]
            whole = round(fade * fps) + 1 if fade else 0
            assert read[whole:] == list(range(whole, n)), (first, fade)
            assert not first or np.abs(frames[first - 1].astype(int) - 90).max() < 8                 # nothing of it before its time


# ── the changes of the cutaways ──────────────────────────────────────────────
def cut(i, start, end, kind="graphic", overlay=False, pip=False):
    return Cutaway(i, kind, {"template": "title", "text": "A"}, start, end, overlay, None, pip)


def test_what_the_plan_asks_becomes_changes_that_do_not_move_anything():
    placed = [cut(0, 1.0, 4.0), cut(1, 4.0, 7.0), cut(2, 9.0, 12.0)]
    entries = [{"transition": "wipe_circle"}, {"transition": "crystal", "transition_out": "glide"}, {}]
    found = changes.find(placed, entries, CFG, 30, 15.0)
    assert [(c.name, c.first, c.n, c.before, c.after) for c in found.drawn] == [
        ("wipe_circle", 30, 21, None, 0), ("crystal", 120, 27, 0, 1), ("glide", 189, 21, 1, None)]
    assert found.tails == {0: 27} and set(found.hushed) == {0}                  # the first goes on under the second
    assert 2 not in found.soft                                                  # nothing written: as always


def test_short_or_windowed_ones_dissolve_and_say_so():
    placed = [cut(0, 1.0, 1.7), cut(1, 3.0, 6.0, pip=True), cut(2, 0.0, 0.0)]
    found = changes.find(placed[:2], [{"transition": "crystal"}, {"transition": "through"}], CFG, 30, 15.0)
    assert found.drawn == [] and [round(s["in"], 2) for s in found.soft.values()] == [0.2, 0.2]
    assert "only 0.2 s for it" in found.warnings[0] and "window" in found.warnings[1]
    first = changes.find([cut(0, 0.0, 3.0)], [{"transition": "crystal", "transition_out": "crystal"}], CFG, 30, 3.0)
    assert first.drawn == []                                                    # nothing before it, nothing after it


@pytest.mark.parametrize("entry,message", [
    ({"transition": "whip"}, "Cutaway 0: transition 'whip' does not exist or is not for cutaways"),
    ({"transition_out": "sparkles"}, "transition_out 'sparkles'"),
    ({"transition": "through", "transition_at": "0.5"}, "transition_at must be"),
    ({"transition": "through", "transition_at": "0.5, 0.5, 0, 0.2"}, "transition_at must be"),
    ({"transition": "through", "transition_at": "left"}, "transition_at must be")])
def test_mistakes_are_explained(entry, message):
    with pytest.raises(PlanError, match=message):
        changes.find([cut(0, 1.0, 4.0)], [entry], CFG, 30, 9.0)


def test_a_change_from_or_to_shots_that_change_too_dissolves_and_says_so():
    """The picture under it was read with a plain dissolve instead of their transition: it jumped."""
    entries = [{"transition": "crystal", "transition_out": "glide"}]
    placed = [cut(0, 2.0, 6.0)]
    assert len(changes.find(placed, entries, CFG, 30, 9.0, [(100, 120), (185, 200)]).drawn) == 2
    found = changes.find(placed, entries, CFG, 30, 9.0, [(70, 90)])
    assert [c.name for c in found.drawn] == ["glide"] and found.soft[0]["in"] > 0 and "their own transition" in found.warnings[0]
    found = changes.find(placed, entries, CFG, 30, 9.0, [(160, 175)])
    assert [c.name for c in found.drawn] == ["crystal"] and found.soft[0]["out"] > 0 and len(found.warnings) == 1
    pair = [cut(0, 2.0, 4.0), cut(1, 4.0, 6.0)]                                  # from one cutaway to another nothing under them shows
    assert [c.name for c in changes.find(pair, [{}, {"transition": "crystal"}], CFG, 30, 9.0, [(118, 130)]).drawn] == ["crystal"]


def test_dissolves_of_the_plan_are_as_before_unless_a_cutaway_has_its_own():
    def files():
        return [{"start": 1.0, "end": 3.0, "alpha": False}, {"start": 3.0, "end": 6.0, "alpha": False}]
    plain = soften(files(), 0.2, 30, 9.0)
    assert [(f["fade_in"], f["fade_out"], f.get("hold")) for f in plain] == [(0.2, 0.0, 0.2333), (0.2, 0.2, None)]
    own = files()
    own[1]["soft"] = {"in": 0.5, "out": 0.0}
    assert [(f["fade_in"], f["fade_out"], f.get("hold")) for f in soften(own, 0.2, 30, 9.0)] == [
        (0.2, 0.0, 0.5333), (0.5, 0.0, None)]


def test_every_drawn_transition_joins_cutaways_and_has_a_sound():
    assert set(DRAWN) <= set(CUTAWAY_NAMES) and all(TRANSITIONS[n].sound and TRANSITIONS[n].fixed for n in DRAWN)


# ── whole videos ─────────────────────────────────────────────────────────────
def project(workspace, name, shots, W, H, fps, cutaways=None):
    d = workspace / "projects" / name
    d.mkdir(parents=True)
    (d / "project.yaml").write_text(yaml.safe_dump({
        "name": name, "recipe": "base", "sources": [],
        "settings": {"output": {"width": W, "height": H, "fps": fps}, "music": {"file": "none"}, "subtitles": {"auto": False},
                     "export": {"cover": False}, "script": {"cutaway_fade": 0.2}}}), encoding="utf-8")
    (d / "plan.json").write_text(json.dumps({"shots": shots, "texts": [], **({"cutaways": cutaways} if cutaways else {})}),
                                 encoding="utf-8")
    return d


def rendered(d):
    from social_video_editor import cli

    cli.main(["render", d.name])
    v = max((p for p in d.glob("v*") if p.is_dir()), key=lambda p: p.stat().st_mtime)
    return next(v.glob("*.mp4")), json.loads((v / "summary.json").read_text(encoding="utf-8"))


def frames_of(path):
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    return int(out.strip().strip(","))


def title(text, transition="cut", dur=1.4, **more):
    return {"type": "graphic", "template": "title", "text": text, "dur": dur, "transition": transition, **more}


@pytest.mark.integration
@requires_ffmpeg
def test_a_chain_of_drawn_shots_is_as_long_as_with_dissolves(workspace):
    pytest.importorskip("skia", exc_type=ImportError)
    names = ["wipe_circle", "crystal", "follow", "glide"]
    chain = [title("One"), *(title(f"Shot {n}", n) for n in names), title("Tiny", "through", 0.4, transition_at="0.2,0.2,0.5,0.5")]
    d = project(workspace, "chain", chain, 180, 320, 25)
    video, summary = rendered(d)
    overlaps = [round(min(TRANSITIONS[n].duration, 0.7) * 25) / 25 for n in names]     # at most half of either shot
    expected = 1.4 * 5 + 0.4 - sum(overlaps) - 0.2
    assert summary["duration_sec"] == pytest.approx(expected, abs=0.05)
    assert abs(frames_of(video) - expected * 25) <= 1
    clips = sorted((d / "cache" / "segments").glob("change_*.mkv"))
    assert len(clips) == 4                                                      # the tiny shot only dissolves


@pytest.mark.integration
@requires_ffmpeg
@pytest.mark.parametrize("shape", SHAPES)
def test_cutaways_change_without_touching_the_sound_or_the_times(workspace, shape):
    pytest.importorskip("skia", exc_type=ImportError)
    W, H = SHAPES[shape]
    shots = [title("Under", dur=5.0)]
    cuts = [{**title("First"), "start": 1.0, "end": 2.6}, {**title("Second"), "start": 2.6, "end": 4.2}]
    for c in cuts:
        del c["dur"], c["transition"]
    joined = [{**cuts[0], "transition": "wipe_circle"}, {**cuts[1], "transition": "crystal", "transition_out": "glide"}]
    a, plain = rendered(project(workspace, "plain", shots, W, H, 30, cuts))
    b, drawn = rendered(project(workspace, "drawn", shots, W, H, 30, joined))
    times = [[(c["start"], c["end"]) for c in s["cutaways"]] for s in (plain, drawn)]
    assert times[0] == times[1] and plain["duration_sec"] == drawn["duration_sec"]
    x, y = raw(a, W, H).astype(int), raw(b, W, H).astype(int)
    assert len(x) == len(y)
    far = [k for k in range(len(x)) if not any(lo - 9 <= k <= lo + 32 for lo in (30, 78)) and not 104 <= k <= 128]
    assert max(np.abs(x[k] - y[k]).mean() for k in far) < 1.5                   # away from the changes, the same video
    assert np.abs(x[88] - y[88]).mean() > 0.5
    assert min(f.mean() for f in y) > 0.5 * min(f.mean() for f in x)            # no black frame


@pytest.mark.integration
@requires_ffmpeg
@pytest.mark.parametrize("kinds", ["photo graphic", "broll graphic", "photo broll", "short graphic"])
def test_a_photo_or_a_clip_goes_with_a_drawn_change_too(workspace, kinds):
    """They used to be exactly as long as their cutaway: there was no picture left to draw the change from."""
    pytest.importorskip("skia", exc_type=ImportError)
    from PIL import Image
    W, H = 180, 320
    one, two = kinds.split()
    d = project(workspace, "mixed", [title("Under", dur=5.0)], W, H, 30)
    yy, xx = np.mgrid[0:640, 0:360]
    Image.fromarray(np.stack([xx * 0.5 + 40, yy * 0.3 + 30, 120 + 0 * xx], -1).astype(np.uint8)).save(d / "photo.jpg")
    shot(d / "clip.mp4", W, H, 30, 90, "testsrc2=duration=9")
    shot(d / "short.mp4", W, H, 30, 48, "testsrc2=duration=9")                              # as long as its cutaway, not a frame more
    spec = {"photo": {"type": "photo", "file": "photo.jpg", "motion": "zoom_in"}, "broll": {"type": "broll", "file": "clip.mp4"},
            "short": {"type": "broll", "file": "short.mp4"}, "graphic": {"type": "graphic", "template": "title", "text": "Second"}}
    cuts = [{**spec[one], "start": 1.0, "end": 2.6}, {**spec[two], "start": 2.6, "end": 4.2, "transition": "wipe_circle"}]
    (d / "plan.json").write_text(json.dumps({"shots": [title("Under", dur=5.0)], "texts": [], "cutaways": cuts}), encoding="utf-8")
    video, _ = rendered(d)
    frames = seen(video, W, H)
    assert len(list((d / "cache" / "segments").glob("change_*.mkv"))) == 1
    step = [np.abs(frames[k + 1] - frames[k]).mean() for k in range(70, 104)]
    assert step[78 - 71] < 6                                                    # the last frame before it, the first of it: no jump
    if one != "short":                                                          # it goes on moving under the change
        assert np.abs(frames[82][10:60] - frames[79][10:60]).mean() > 0.3


@pytest.mark.integration
def test_the_words_of_a_graphic_go_before_the_next_one_and_the_rest_stays():
    pytest.importorskip("skia", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer

    r = SkiaGraphicRenderer()

    def drawn(until):
        scene = make_scene({"template": "bars", "title": "A title", "data": "One:10, Two:40", "dur": 2.0},
                           r.stage(360, 640, build_theme()))
        scene.words_until = until
        return [np.frombuffer(bytes(f), np.uint8).reshape(640, 360, 3).astype(int) for f in r.frames(scene, 10, 24)]

    whole, fading = drawn(None), drawn(2.0)
    assert (whole[16] == fading[16]).all()                                      # until then, the same graphic
    white = [(f[60:150].min(axis=2) > 200).sum() for f in (whole[22], fading[22])]
    assert white[0] > 150 and white[1] < white[0] / 10                          # the title is gone
    assert math.isclose(fading[22][330:].mean(), whole[22][330:].mean(), rel_tol=0.25)      # the bars are still there


@pytest.mark.integration
@requires_ffmpeg
def test_a_cutaway_over_a_change_of_the_shots_never_jumps(workspace, capsys):
    pytest.importorskip("skia", exc_type=ImportError)
    W, H = 180, 320
    colors = [{"template": "title", "text": t} for t in ("One", "Two")]
    shots = [{"type": "graphic", **colors[0], "dur": 3.0, "transition": "cut"}, {"type": "graphic", **colors[1], "dur": 3.0, "transition": "glide"}]
    cuts = [{"type": "graphic", "template": "title", "text": "Over", "start": 2.6, "end": 4.6, "transition": "wipe_circle"}]
    video, _ = rendered(project(workspace, "cross", shots, W, H, 30, cuts))
    log = capsys.readouterr()
    assert "no wipe_circle (the shots under it change with their own transition" in log.out + log.err
    frames = seen(video, W, H)
    step = [np.abs(b - a).mean() for a, b in zip(frames[60:110], frames[61:111])]
    assert max(b - a for a, b in zip(step, step[1:])) < 6


@pytest.mark.integration
def test_the_words_in_front_of_the_subject_go_with_the_others():
    pytest.importorskip("skia", exc_type=ImportError)
    from social_video_editor.adapters.skia.renderer import SkiaGraphicRenderer
    from social_video_editor.domain.graphics.paths import rect

    r = SkiaGraphicRenderer()
    scene = make_scene({"template": "title", "text": "A title", "dur": 2.0, "camera": "push"}, r.stage(360, 640, build_theme()))

    class Front(type(scene)):
        def foreground(self, cv, t):
            cv.fill(rect(20, 500, 60, 40), "#00FF00")
            cv.text("IN FRONT", 100, 540, "body", 40, "#FF00FF")
    scene.__class__, scene.words_until = Front, 2.0
    frames = [np.frombuffer(bytes(f), np.uint8).reshape(640, 360, 3).astype(int) for f in r.frames(scene, 10, 24)]

    def words(f):
        return ((f[..., 0] > 200) & (f[..., 1] < 90) & (f[..., 2] > 200)).sum()
    assert words(frames[15]) > 100 and words(frames[22]) == 0
    assert ((frames[22][..., 1] > 200) & (frames[22][..., 0] < 90)).sum() > 100              # what is not a word stays


@requires_ffmpeg
def test_a_sound_made_by_the_engine_is_the_same_every_time(tmp_path):
    from social_video_editor.adapters.ffmpeg.sfx import FfmpegSoundEffects

    made = []
    for k in range(2):
        folder = tmp_path / str(k)
        folder.mkdir()
        made.append(FfmpegSoundEffects(lambda folder=folder: folder).path("whoosh").read_bytes())
    assert made[0] == made[1]


@pytest.mark.integration
@requires_ffmpeg
def test_from_the_presenter_and_back_the_voice_is_the_same(workspace, monkeypatch, capsys):
    """A photo that comes in from the presenter across one of their cuts, and a change back to them."""
    monkeypatch.chdir(workspace.parent)
    d = explainer_project(workspace, "How does a message travel?\nAnd they travel apart.\n[photo file=\"board.png\" transicion=circulo_abre "
                                     "transicion_salida=deslizar]\nEvery time you send one, it splits again.\n[camera]\nAnd they travel apart.\n",
                          {"output": {"width": 180, "height": 320}, "script": {"support": False, "auto_broll": False}})
    from social_video_editor import cli

    cli.main(["plan", "demo"])
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    (cue,) = plan["cutaways"]
    assert (cue["transition"], cue["transition_out"]) == ("wipe_circle", "glide")
    b, drawn = rendered(d)
    log = capsys.readouterr()
    assert "transition wipe_circle: main track" in log.out + log.err and "main track (0.70 s)" in log.out + log.err
    del cue["transition"], cue["transition_out"]
    (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    a, plain = rendered(d)
    assert [(c["start"], c["end"]) for c in plain["cutaways"]] == [(c["start"], c["end"]) for c in drawn["cutaways"]]
    assert frames_of(a) == frames_of(b)

    def voice(path):
        out = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        return np.frombuffer(out, np.float32)
    x, y = voice(a), voice(b)
    n = min(len(x), len(y)) - 100
    assert abs(len(x) - len(y)) < 200 and np.corrcoef(x[:n], y[:n])[0, 1] > 0.9          # (the second has two whooshes more)
