"""`sve thumbs --video`: sheets of any video's frames with the second written on each."""
from __future__ import annotations

import subprocess

import numpy as np
import pytest
from PIL import Image

from conftest import requires_ffmpeg
from social_video_editor import cli
from social_video_editor.adapters.pillow.composer import PillowComposer
from social_video_editor.adapters.system.tools import FFMPEG
from social_video_editor.domain.models import UserError
from social_video_editor.domain.timebase import MAX_FRAMES, frame_times

COLORS = {"red": (255, 0, 0), "lime": (0, 255, 0), "blue": (0, 0, 255)}


def test_seconds():
    assert frame_times(10, "1, 2.5,4") == [1.0, 2.5, 4.0]
    assert frame_times(5, every=2) == [0.0, 2.0, 4.0] and frame_times(4, every=2) == [0.0, 2.0]
    assert frame_times(10, every=2, start=3, end=8) == [3.0, 5.0, 7.0]
    assert frame_times(10.001, "10") == [10.0] and frame_times(9.998, "10") == [9.998]
    assert len(frame_times(3600)) <= 24 and frame_times(0.3) == [0.0]


@pytest.mark.parametrize("kw, message", [
    ({"at": "1,99"}, "99 s is outside the video, whose picture lasts 10.00 s"), ({"at": "1,x"}, "'x' is not a second"),
    ({"at": "-1"}, "outside"), ({"at": "nan"}, "outside"), ({"at": ","}, "at least one"),
    ({"at": "1", "every": 2}, "without --every"), ({"every": 0}, "above 0"), ({"every": float("nan")}, "above 0"),
    ({"every": 0.01}, "use --every 0.12 or more"), ({"start": 12}, "--start"), ({"start": 5, "end": 5}, "after --start"),
])
def test_bad_seconds_say_what_to_fix(kw, message):
    with pytest.raises(UserError, match=message):
        frame_times(10, **kw)
    assert len(frame_times(10, every=0.12)) <= MAX_FRAMES


def make(path, size, extra=()):
    parts = [x for c in COLORS for x in ("-f", "lavfi", "-i", f"color={c}:s={size}:r=25:d=1")]
    subprocess.run([FFMPEG, "-v", "error", "-y", *parts, *extra, "-filter_complex", "[0][1][2]concat=n=3:v=1[v]", "-map",
                    "[v]", *(("-map", "3:a") if extra else ()), "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def colour_at(sheet, column, columns):
    cw = (sheet.width - 6) // columns
    return np.asarray(sheet)[sheet.height // 2, 6 + column * cw + cw // 2].astype(int)


@requires_ffmpeg
@pytest.mark.parametrize("size", ["90x160", "160x90"])
def test_each_frame_is_the_one_at_its_second(tmp_path, monkeypatch, capsys, size):
    monkeypatch.setenv("SVE_WORKSPACE", str(tmp_path))
    video = make(tmp_path / "clip.mp4", size)
    cli.main(["vistazo", "--video", str(video), "--en", "2.5,0.5,3"])          # any order; 3 = the very end
    (path,) = [x for x in capsys.readouterr().out.split("\n") if x.endswith(".jpg")]
    assert path.startswith(str(tmp_path / "cache" / "thumbs" / "clip_"))
    sheet = Image.open(path).convert("RGB")
    for k, name in enumerate(("blue", "red", "blue")):
        assert np.abs(colour_at(sheet, k, 3) - COLORS[name]).max() < 40
    cell = np.asarray(sheet)[6:, 6:(sheet.width - 6) // 3]
    label = cell[:cell.shape[0] // 4, :cell.shape[1] // 2].astype(int)
    assert (label.min(axis=2) > 220).sum() > 30                                 # white figures on the picture
    w, h = map(int, size.split("x"))
    assert (sheet.width / 3) / sheet.height == pytest.approx(w / h, rel=0.06)   # the shape is kept


def time_in(rgb) -> float:
    """The second written in the pictures of `clock`. The steps are wide (36 and 8 levels), so that the rounding of each
    FFmpeg does not turn a frame into its neighbour."""
    green = np.asarray(rgb)[..., 1].astype(float) * 219 / 255
    h, w = green.shape
    left, right = (float(green[h // 2:h * 9 // 10, int(w * a):int(w * b)].mean()) for a, b in ((0.15, 0.35), (0.65, 0.85)))
    return round(left / 36) + round(right / 8) / 25


def clock(path, select, extra=()):
    """A 6 s clip that says its time (the second on the left half, the frame of that second on the right), keeping only the
    frames of `select`."""
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "nullsrc=s=64x64:r=25:d=6,format=yuv420p,"
                    f"geq=lum='16+if(lt(X,32),floor(N/25)*36,mod(N,25)*8)':cb=128:cr=128,select='{select}'", *extra, "-fps_mode", "vfr", "-crf", "4", str(path)],
                   check=True)
    return path


@requires_ffmpeg
@pytest.mark.parametrize("ext", ["mp4", "mkv"])
def test_a_variable_frame_rate_shows_the_frame_on_screen(tmp_path, ext):
    from social_video_editor.adapters.ffmpeg.encoder import FfmpegEncoder

    # every frame for 2 s, then one a second: 0, 0.04 … 1.96, 2, 3, 4, 5
    video = clock(tmp_path / f"vfr.{ext}", "lt(t,2)+not(mod(n,25))")
    read = FfmpegEncoder().frame_reader(video)
    for asked, shown in ((0, 0), (0.5, 0.48), (1.96, 1.96), (2.5, 2), (3.4, 3), (4, 4), (4.99, 4), (5, 5)):
        assert time_in(read(asked)) == pytest.approx(shown, abs=0.03), asked


@requires_ffmpeg
def test_a_bare_stream_without_times(tmp_path):
    from social_video_editor.adapters.ffmpeg.encoder import FfmpegEncoder

    read = FfmpegEncoder().frame_reader(clock(tmp_path / "bare.h264", "1"))
    assert read.length == pytest.approx(6, abs=0.01)
    for t in (0, 1.0, 3.4):
        assert time_in(read(t)) == pytest.approx(t, abs=0.05)


@requires_ffmpeg
def test_a_vfr_sheet(tmp_path):
    video = clock(tmp_path / "vfr.mp4", "lt(t,2)+not(mod(n,25))")
    cli.main(["thumbs", "--video", str(video), "--at", "3.4", "--out", str(tmp_path / "o")])
    sheet = np.asarray(Image.open(next((tmp_path / "o").glob("*.jpg"))).convert("RGB"))
    assert time_in(sheet) == pytest.approx(3, abs=0.05)


@requires_ffmpeg
def test_the_length_is_the_pictures_when_the_sound_outlasts_it(tmp_path, capsys):
    video = make(tmp_path / "long.mp4", "90x160", ("-f", "lavfi", "-i", "sine=d=8"))
    cli.main(["thumbs", "--video", str(video), "--every", "1", "--out", str(tmp_path / "o")])
    sheet = Image.open(next((tmp_path / "o").glob("*.jpg"))).convert("RGB")
    assert [int(np.abs(colour_at(sheet, k, 3) - c).max() < 40) for k, c in enumerate(COLORS.values())] == [1, 1, 1]
    assert "dark cells" not in capsys.readouterr().out
    with pytest.raises(UserError, match="whose picture lasts 3.00 s"):
        cli.main(["thumbs", "--video", str(video), "--at", "5"])


@requires_ffmpeg
@pytest.mark.parametrize("ext", ["mp4", "mkv", "mov", "ts"])          # .ts: the file does not say how long it lasts
def test_a_video_of_one_frame(tmp_path, ext):
    video = tmp_path / f"one.{ext}"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", "-pix_fmt", "yuv420p",
                    str(video)], check=True)
    for k, args in enumerate(([], ["--at", "0"], ["--every", "1"])):
        cli.main(["thumbs", "--video", str(video), *args, "--out", str(tmp_path / f"o{k}")])
        sheet = Image.open(next((tmp_path / f"o{k}").glob("*.jpg"))).convert("RGB")
        assert np.abs(colour_at(sheet, 0, 1) - COLORS["red"]).max() < 40


def test_sheets_are_split_and_a_lost_frame_is_dark(tmp_path):
    frame = np.full((90, 160, 3), 200, np.uint8)
    paths = PillowComposer().frame_sheets([float(t) for t in range(20)], lambda t: None if t == 1 else frame, tmp_path, "x")
    assert len(paths) == 2 and all(max(Image.open(p).size) < 1600 for p in paths)
    assert colour_at(Image.open(paths[0]).crop((0, 0, 1476, 280)), 1, 3).max() < 80


@requires_ffmpeg
def test_mistakes_are_explained(tmp_path):
    text, sound = tmp_path / "a.mp4", tmp_path / "a.wav"
    text.write_text("no")
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=d=1", str(sound)], check=True)
    for args, message in ((["--video", str(tmp_path / "no.mp4")], "does not exist"), (["--video", str(text)], "could not be read"),
                          (["--video", str(sound)], "with a picture"), (["p", "--video", str(text)], "without a project"),
                          ([], "Say what to look at"), (["p", "--at", "1"], "only go with --video")):
        with pytest.raises(UserError, match=message):
            cli.main(["thumbs", *args])
