"""Montage shots: when the photos change, how masks are graded, and the frames that come out (synthetic pictures)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from conftest import requires_ffmpeg
from social_video_editor.application.montage import photo_record
from social_video_editor.container import build_services
from social_video_editor.domain import montage as dm
from social_video_editor.domain.models import PlanError
from social_video_editor.domain.pieces import MontageShot, make_shot
from social_video_editor.domain.subjects import MIN_SCORE, base_row, crop_window, focus_of, grade, standing

BEATS = [k * 0.5 for k in range(8)]


def test_changes_fall_on_every_beat():
    times = dm.change_times(4.0, BEATS, [4, 4])
    assert len(times) == 32
    assert all(min(abs(b - t) for t in times) < 1e-3 for b in BEATS)


def test_changes_speed_up():
    times = dm.change_times(4.0, BEATS, [1, 6])
    gaps = np.diff([*times, 4.0])
    assert gaps[0] == pytest.approx(0.5) and gaps[-1] < 0.12
    assert gaps.min() >= 1 / dm.MAX_CHANGES_PER_SECOND - 1e-3


def test_changes_every_other_beat_and_without_music():
    assert dm.change_times(4.0, BEATS, [0.5, 0.5]) == [0.0, 1.0, 2.0, 3.0]
    assert dm.change_times(2.0, [], [1, 1]) == [0.0, 0.5, 1.0, 1.5]
    assert dm.change_times(2.0, BEATS, [0, 0]) == [0.0]


def test_words_come_and_go():
    w = {"text": "GO", "at": 1.0, "end": 2.0}
    assert dm.word_level(w, 0.9, 4) == 0 and dm.word_level(w, 1.5, 4) == 1 and dm.word_level(w, 2.1, 4) == 0
    assert 0 < dm.word_level(w, 1.95, 4) < 0.5


@pytest.mark.parametrize("bad", [{"style": "nope"}, {"photos": []}, {"look": "nope"}, {"style": "silhouette"},
                                 {"words": [{"at": 1}]}, {"rate": -1}])
def test_wrong_montage_says_so(bad):
    with pytest.raises(PlanError):
        make_shot({"type": "montage", "photos": ["a.jpg"], **bad}, 0).settings


def test_montage_is_a_shot():
    shot = make_shot({"type": "montage", "photos": ["a.jpg"], "beats": 4}, 2)
    assert isinstance(shot, MontageShot) and shot.settings["style"] == "burst"
    shot.fit_to_duration(1.86, None, [])
    assert shot.duration() == pytest.approx(1.8667, abs=1e-3)


def test_a_covered_word_moves_up():
    assert dm.word_place([0.2, 0.0]) == 0 and dm.word_place([0.5, 0.4, 0.1]) == 2 and dm.word_place([0.5, 0.4]) == 1


def disc(cx, cy, r, h=200, w=150):
    y, x = np.ogrid[:h, :w]
    return ((x - cx) ** 2 + (y - cy) ** 2 < r * r).astype(np.float32)


def test_grade_prefers_a_whole_subject():
    whole = grade(disc(75, 110, 40))
    cropped = grade(disc(5, 110, 60))
    assert whole["score"] >= MIN_SCORE > cropped["score"]
    assert grade(np.zeros((20, 20)))["score"] == 0 and grade(np.ones((20, 20)))["score"] == 0
    assert grade(disc(75, 110, 40), largest_piece=0.3)["score"] < whole["score"]


def test_crop_stays_inside_and_follows_the_focus():
    left, top, w, h = crop_window(4000, 3000, 1080, 1920, (0.95, 0.5))
    assert left + w == pytest.approx(4000) and top == 0 and h == pytest.approx(3000)
    assert w / h == pytest.approx(1080 / 1920)
    assert focus_of({"grade": {"score": 0.9, "box": [0.2, 0.2, 0.4, 0.6]}, "salient": None}) == pytest.approx((0.3, 0.4))
    assert focus_of({"grade": {"score": 0.1, "box": [0, 0, 1, 1]}, "salient": [0.6, 0.0, 1.0, 1.0]}) == pytest.approx((0.8, 0.5))


class FakeSubjects:
    def problem(self):
        return None

    def find(self, photo):
        return {"mask": disc(75, 110, 45), "largest_piece": 1.0, "salient": None}


@pytest.fixture
def album(tmp_path):
    from PIL import Image

    out = []
    for i, c in enumerate([(220, 30, 30), (30, 220, 30), (30, 30, 220)]):
        out.append(tmp_path / f"p{i}.jpg")
        Image.new("RGB", (150, 200), c).save(out[-1])
    return out


def drawn(svc, tmp_path, shot, n=12, W=90, H=160):
    s = dm.check_shot(shot)
    photos = [photo_record(svc, tmp_path / "work", Path(p)) for p in s["photos"]]
    subject = photo_record(svc, tmp_path / "work", Path(s["subject"])) if s["subject"] else None
    raw = list(svc.montages.frames(s, photos, subject, W, H, 30, n, [[0.0, True], [0.2, False]], tmp_path / "work"))
    assert len(raw) == n and all(len(f) == W * H * 3 for f in raw)
    return [np.frombuffer(f, np.uint8).reshape(H, W, 3) for f in raw]


def test_burst_changes_photo_on_the_beat(tmp_path, album):
    svc = build_services()
    svc.subjects = None
    frames = drawn(svc, tmp_path, {"style": "burst", "photos": [str(p) for p in album], "rate": 1})
    assert frames[3][80, 45].argmax() == 0 and frames[9][80, 45].argmax() == 1


def test_silhouette_stays_in_front_and_hides_the_word(tmp_path, album):
    svc = build_services()
    svc.subjects = FakeSubjects()
    shot = {"style": "silhouette", "subject": str(album[0]), "photos": [str(album[1])], "rate": 1}
    plain = drawn(svc, tmp_path, shot)[6]
    worded = drawn(svc, tmp_path, {**shot, "words": [{"text": "WWW", "at": 0, "y": 0.62}]})[6]
    center, side = (slice(100, 110), slice(40, 50)), (slice(60, 140), slice(0, 90))
    assert plain[center].mean(axis=(0, 1)).argmax() == 0 and plain[35:55].mean(axis=(0, 1)).argmax() == 1      # red in front, green behind
    assert np.abs(plain[center].astype(int) - worded[center]).mean() < 12
    assert np.abs(plain[side].astype(int) - worded[side]).mean() > 1


def test_a_cut_out_is_cut_at_its_foot():
    mask = np.zeros((200, 100), np.float32)
    mask[20:150, 30:70] = 1                              # a body…
    for k in range(20):
        mask[150 + k, 30 + 2 * k:70] = 1                 # …whose base is seen from a corner
    assert 148 <= base_row(mask) <= 153
    assert base_row(np.zeros((9, 9))) == 0


def test_what_does_not_reach_the_ground_is_left_out():
    mask = np.zeros((100, 100), np.float32)
    mask[10:100, 10:50] = 1
    mask[10:60, 70:90] = 1
    labels = np.where(mask > 0, 1, 0)
    labels[:, 60:] *= 2
    out = standing(mask, labels, base_row(mask))
    assert out[:, 10:50].max() == 1 and out[:, 70:90].max() == 0


def test_a_silhouette_never_floats(tmp_path, album):
    svc = build_services()
    svc.subjects = FakeSubjects()
    for f in drawn(svc, tmp_path, {"style": "silhouette", "subject": str(album[0]), "photos": [str(album[1])], "rate": 1}):
        assert f[-1, 40:50].mean(axis=0).argmax() == 0      # the red subject touches the bottom edge in every frame


def test_what_is_at_the_edge_of_a_photo_stays_in_the_frame():
    from social_video_editor.adapters.opencv.montage_painter import MontagePainter

    rgb = np.zeros((320, 180, 3), np.uint8)
    rgb[:, :18] = (255, 0, 0)                                      # somebody at the left edge, a tenth of the photo
    shot = dm.check_shot({"type": "montage", "style": "depth", "photos": ["a"], "focus": [0.0, 0.5]})
    painter = MontagePainter(shot, [{"rgb": rgb, "focus": (0.5, 0.5), "mask": None}], None, 90, 160, [], [], [], 2.0)
    for k in (0, 30, 59):
        frame = painter.frame(k, 30)
        assert (frame[80, :8, 0].astype(int) > frame[80, 60, 0].astype(int) + 60).all()


def test_a_cut_out_is_the_largest_thing():
    for ratio in (0.25, 0.4, 0.6, 1.0, 1.6):
        width = dm.subject_size(ratio, 9 / 16, False)
        height = width * 9 / 16 / ratio
        assert width <= 1 and height <= 0.79 and (width > 0.9 or height > 0.75)
    assert dm.subject_size(0.8, 9 / 16, True) > 1


def test_a_photo_comes_in_out_of_focus_and_becomes_a_print():
    for length in (0.23, 0.46, 0.93):
        levels = [dm.focus_level(length * k / 40, length) for k in range(41)]
        assert levels[0] == levels[5] == 0 and levels[20] == levels[40] == 1
        assert levels == sorted(levels)


def test_a_print_keeps_the_whole_photo_sharp_and_in_its_colors():
    from social_video_editor.adapters.opencv.montage_painter import MontagePainter

    rng = np.random.default_rng(1)
    behind = np.repeat(np.repeat(rng.integers(40, 215, (80, 60, 3), np.uint8), 4, 0), 4, 1)
    body, mask = np.full((320, 180, 3), 128, np.uint8), np.zeros((320, 180), np.float32)
    mask[100:, 60:120] = 1
    shot = dm.check_shot({"style": "silhouette", "subject": "s", "photos": ["a"], "rate": 0})
    painter = MontagePainter(shot, [{"rgb": behind, "focus": (0.5, 0.5), "mask": None}],
                             {"rgb": body, "focus": (0.5, 0.5), "mask": mask}, 180, 320, [], [], [], 2.0)
    paper, alpha, _ = painter._print(0)
    room, edge = int(180 * 0.06), int(180 * 0.020)
    photo = paper[room + edge:-room - edge, room + edge:-room - edge].astype(int)
    assert photo.shape[0] / photo.shape[1] == pytest.approx(4 / 3, abs=0.03)                 # whole: nothing is cropped
    photo, behind = photo[photo.shape[0] // 4:], behind[80:]                                 # (under the tape of its corner)
    assert np.abs(photo.mean(axis=(0, 1)) - behind.mean(axis=(0, 1))).max() < 3
    assert photo.std() > 0.8 * behind.std()
    assert painter.frame(30, 30).shape == (320, 180, 3)


def test_what_is_written_on_a_print():
    assert dm.caption_of("Lisboa", "2030-05-14T10:00:00", "es") == "Lisboa, 14 may"
    assert dm.caption_of("Lisbon", "2030-05-14T10:00:00", "en") == "Lisbon, May 14"
    assert dm.caption_of(None, "2030-12-01") == "1 dic" and dm.caption_of("Lisboa", None) == "Lisboa"
    assert dm.caption_of(None, None) is None and dm.caption_of(None, "not a date") is None


def test_the_subject_never_covers_what_is_written():
    from social_video_editor.adapters.opencv.montage_painter import MontagePainter
    from social_video_editor.adapters.opencv.montage_renderer import montage_fonts

    photo, body = np.full((600, 450, 3), 90, np.uint8), np.full((640, 360, 3), 128, np.uint8)
    for x0, x1, written in ((150, 210, True), (20, 150, True), (4, 356, False)):
        mask = np.zeros((640, 360), np.float32)
        mask[150:, x0:x1] = 1
        shot = dm.check_shot({"style": "silhouette", "subject": "s", "photos": ["a"], "rate": 0, "captions": ["Lisboa, 14 may"]})
        p = MontagePainter(shot, [{"rgb": photo, "focus": (0.5, 0.5), "mask": None}], {"rgb": body, "focus": (0.5, 0.5), "mask": mask},
                           360, 640, montage_fonts(), [], [], 2.0, montage_fonts()[0])
        h = int(600 * min(360 * 0.90 / 450, 640 * 0.64 / 600))
        w = h * 450 // 600
        lines, foot = p._caption(0, w, h)
        assert bool(lines) == written and (foot > 360 * 0.05) == written
        y = int(p._top(False) + 360 * 0.020 + h)
        alpha = p._view(p._cut[1], 1.0, border=0)[y:y + foot]
        left = 360 * dm.print_place(0)[0] - w / 2 - int(360 * 0.020)
        for ink, x in lines:
            assert alpha[:, int(left + x):int(left + x) + ink.shape[1]].max() < 0.3
            assert 0 <= left + x and left + x + ink.shape[1] <= 360


def test_words_move_like_what_they_say():
    assert [dm.word_motion(w) for w in ("SHINE", "Night", "DANCING", "begins", "FEEL", "EYES", "HOUSE")] == [
        "shine", "stars", "dance", "rise", "heart", "open", "land"]
    for motion in (*dm.WORD_MOTIONS, "land"):
        for j in range(8):                                     # whole and in its place soon after it is sung
            down, angle, stretch, level = dm.letter_pose(motion, j, 0.45, 2.3)
            assert abs(down) < 0.07 and abs(angle) < 5 and stretch > 0.98 and level == 1
    a, b = dm.letter_pose("dance", 0, 1.0, 2.0), dm.letter_pose("dance", 1, 1.0, 2.0)
    assert a[0] * b[0] < 0                                      # one up, the next one down


def test_a_photo_is_prepared_once(tmp_path, album):
    svc = build_services()
    svc.subjects = FakeSubjects()
    first = photo_record(svc, tmp_path / "work", album[0])
    svc.subjects = None
    assert photo_record(svc, tmp_path / "work", album[0]) == first
    assert first["mask"] and first["score"] > MIN_SCORE


@requires_ffmpeg
def test_3d_style_without_blender_renders_as_a_burst(tmp_path, album, monkeypatch, capsys):
    from social_video_editor.application.render import render
    from social_video_editor.domain.models import Project

    svc = build_services()
    svc.subjects = None
    monkeypatch.setattr(svc.montages.films, "problem", lambda: "no Blender here")
    cfg = svc.recipes.load("base")
    cfg["output"].update(width=90, height=160)
    cfg["music"]["file"] = False
    plan = {"shots": [{"type": "montage", "style": "tunnel", "dur": 1.0, "photos": [str(p) for p in album]}], "texts": []}
    project = Project(name="x", dir=tmp_path, recipe="base", sources=[], cfg=cfg)
    render(svc, project, plan, draft=True)
    assert "drawn as a burst: no Blender here" in capsys.readouterr().out


def test_doctor_says_what_montages_need(monkeypatch):
    from social_video_editor.adapters.system.doctor import montage_checks

    class No:
        def problem(self):
            return "needs macOS"

        def problem_3d(self):
            return "needs Blender"

    said = {name: (status, text) for status, name, text in montage_checks(No(), No())}
    assert said["Cut-out subjects"] == ("optional", "needs macOS") and said["3D montages"] == ("optional", "needs Blender")
    assert "HEIC photos" in said


def test_vision_can_be_asked_by_several_threads_at_once(tmp_path):
    """In a new process, where nothing has been looked up yet."""
    import os
    import subprocess
    import sys

    from PIL import Image, ImageDraw
    from social_video_editor.adapters.apple.subjects import AppleSubjectFinder

    if AppleSubjectFinder().problem():
        pytest.skip("no Apple Vision here")
    im = Image.new("RGB", (400, 600), (120, 170, 220))
    ImageDraw.Draw(im).ellipse((100, 200, 300, 560), fill=(200, 60, 40))
    im.save(tmp_path / "a.jpg")
    code = ("import sys; from concurrent.futures import ThreadPoolExecutor as T\n"
            "from social_video_editor.adapters.apple.subjects import AppleSubjectFinder as A\n"
            "print(len(list(T(6).map(lambda _: A().find(sys.argv[1]), range(12)))))")
    here = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))}             # the code under test, not an installed one
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path / "a.jpg")], capture_output=True, text=True, env=here)
    assert r.returncode == 0 and r.stdout.strip() == "12", r.stderr[-400:]


def test_the_camera_never_runs_into_the_word_of_a_tunnel(tmp_path):
    """Filmed for real, very small: the word grows, is never the whole picture, and is gone when it ends."""
    import json
    import subprocess

    from PIL import Image
    from social_video_editor.adapters.blender.films import SCRIPT, blender_program

    program = blender_program()
    if program is None:
        pytest.skip("no Blender here")
    Image.new("RGB", (60, 80), (20, 60, 200)).save(tmp_path / "a.jpg")
    spec = {"style": "tunnel", "W": 90, "H": 160, "fps": 10, "frames": 28, "beats": [k * 0.46 for k in range(6)],
            "words": [{"text": "MIND", "at": 0.9, "end": 2.2}], "photos": [{"path": str(tmp_path / "a.jpg"), "w": 60, "h": 80}],
            "font": None, "ink": [255, 0, 255], "accent": [255, 0, 255], "colors": [[0, 255, 0]], "out": str(tmp_path)}
    (tmp_path / "spec.json").write_text(json.dumps(spec))
    subprocess.run([program, "--background", "--factory-startup", "--python-exit-code", "3", "--python", str(SCRIPT), "--",
                    str(tmp_path / "spec.json")], check=True, capture_output=True, timeout=170)
    covered = []
    for k in range(28):
        rgb = np.asarray(Image.open(tmp_path / f"{k:05d}.jpg").convert("RGB")).astype(int)
        covered.append(float(((rgb[..., 0] > 120) & (rgb[..., 1] < 110) & (rgb[..., 2] > 120)).mean()))
    assert covered[5] < 0.01 and covered[25] < 0.01
    assert 0.01 < covered[11] < covered[19] and max(covered) < 0.45, covered
