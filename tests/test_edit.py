"""The `edit` recipe: which part of the song, what belongs to each time of day, and a plan that fits it (pure logic)."""
from __future__ import annotations

import pytest

from social_video_editor.container import build_services
from social_video_editor.domain import edit as de
from social_video_editor.domain.models import PlanError
from social_video_editor.domain.montage import change_times, check_shot

BEAT = 0.5
SONG = {"interval": BEAT, "drop": 60.0, "duration": 120.0, "levels": None, "words": []}


def album(n=60):
    out = []
    for i in range(n):
        out.append({"path": f"/a/{i:03d}.jpg", "taken": f"2030-01-01T{8 + i // 6:02d}:{(i % 6) * 10:02d}:00", "tall": 1.6,
                    "score": 0.9 if i % 3 == 0 else 0.0, "mood": ("day", "sunset", "neon")[i * 3 // n],
                    "place": ("North", "South")[i % 2]})
    return out


def levels(quiet_from=52.0, drop=60.0):
    return {"step": 0.1, "db": [(-20.0 if quiet_from <= k / 10 < drop else -10.0) for k in range(1200)]}


def test_the_drop_falls_on_a_bar_near_the_middle():
    part = de.section(SONG, de.settings({"edit": {"length": 41}}))
    assert part["before"] + part["after"] == 20 and part["before"] == 10
    assert part["start"] == pytest.approx(60 - 10 * 2.0, abs=0.003)


def test_the_part_stays_inside_the_song():
    early = de.section({**SONG, "drop": 5.0}, de.settings({"edit": {"length": 40}}))
    late = de.section({**SONG, "drop": 112.0}, de.settings({"edit": {"length": 40}}))
    assert early["start"] >= 0 and early["before"] == 2 and early["after"] == 18
    assert late["after"] == 4 and late["before"] == 16


def test_the_quiet_bars_are_the_sunset():
    part = de.section(SONG, de.settings({"edit": {"length": 40}}))
    assert de.moods(part, levels()) == [("day", 6), ("sunset", 4), ("neon", 10)]
    assert dict(de.moods(part, None))["sunset"] == 3               # a song that never goes quiet still has one


@pytest.mark.parametrize("light,taken,mood", [(0.5, "2030-01-01T12:00:00", "day"), (0.5, "2030-01-01T17:30:00", "sunset"),
                                              (0.5, "2030-01-01T20:00:00", "neon"), (0.1, "2030-01-01T12:00:00", "neon"),
                                              (0.5, None, "day")])
def test_what_light_a_photo_has(light, taken, mood):
    assert de.mood_of(light, 0.0, taken) == mood


def plan(**kw):
    s = de.settings({"edit": {"length": 40, **kw.pop("edit", {})}})
    song = {**SONG, "levels": levels(), **kw.pop("song", {})}
    return de.build_edit(kw.pop("photos", album()), kw.pop("clips", []), song, s, 0.55)


def test_the_plan_fills_the_part_and_every_shot_is_valid():
    p = plan()
    assert sum(s["beats"] for s in p["shots"]) == 80 and p["length"] == pytest.approx(40)
    for i, s in enumerate(p["shots"]):
        check_shot(s, i)
    assert p["photos_shown"] == 60                                  # nobody is left out of the album
    assert p == plan()                                              # the same photos, the same video


def test_each_place_has_its_sign_and_its_own_photos():
    p = plan(song={"drop": 62.0, "levels": levels(56.0, 62.0)})
    assert [x["text"] for x in p["texts"]] == ["North", "South"]
    where, t, shown = {x["path"]: x["place"] for x in album()}, 0.0, {}
    for s in p["shots"]:
        shown[round(t + 0.05, 3)] = s
        t += s["beats"] * BEAT
    first = shown[p["texts"][0]["start"]]
    assert all(where[q] == "North" for q in first["photos"]) and where[first["subject"]] == "North"


def test_a_sign_never_names_another_place():
    """Words such as "night" bring photos of another light: under a sign, in a burst, only ones from there."""
    words = [{"text": "NIGHT", "at": 44.5}]
    photos = [{**p, "score": 0.0} for p in album()]
    p, where = plan(photos=photos, song={"words": words}), {x["path"]: x["place"] for x in photos}
    assert len(p["texts"]) == 2
    for sign in p["texts"]:
        t = 0.0
        for shot in p["shots"]:
            dur = shot.get("beats", 0) * BEAT
            if t <= sign["start"] < t + dur:
                cuts = change_times(dur, [k * BEAT for k in range(1, shot["beats"])], [float(r) for r in shot["rate"]])
                assert {where[q] for c, q in zip(cuts, shot["photos"]) if t + c < sign["end"]} == {sign["text"]}
            t += dur


def test_a_cut_out_is_never_used_twice():
    used = [s["subject"] for s in plan()["shots"] if s.get("subject")]
    assert used and len(used) == len(set(used))


def test_without_cut_outs_or_3d_there_are_bursts():
    flat = [{**p, "score": 0.0} for p in album()]
    styles = {s["style"] for s in plan(photos=flat, edit={"use_3d": False})["shots"]}
    assert styles <= {"burst", "depth"}


def test_clips_show_different_moments():
    clips = [{"source": 7, "mood": "neon", "duration": 30.0, "best": [4.0, 4.5, 20.0]}]
    shown = [s for s in plan(clips=clips)["shots"] if "source" in s]
    assert shown and [s["start"] for s in shown][:2] == [4.0, 20.0][:len(shown)]
    assert all(s["end"] <= 30.0 for s in shown)


@pytest.mark.parametrize("shift", [0.0, 0.0003, -0.0003])
def test_every_word_is_on_screen_when_it_is_sung(shift):
    """Through the real cuts on the beat: a start a hair after a beat once moved everything by one beat."""
    from social_video_editor.domain.timeline import align_to_beats
    from social_video_editor.domain.music import beats_in_video

    sung = [("GLOW", 41.3), ("NIGHT", 47.7), ("SHINE", 55.1), ("GLOW", 69.9), ("GO", 70.6), ("NIGHT", 79.0)]
    beats = [round(k * BEAT + shift, 6) for k in range(240)]
    p = plan(song={"beats": beats, "drop": 60.0, "words": [{"text": a, "at": b} for a, b in sung]})
    align_to_beats(p, beats_in_video({"beats": beats}, p["music_start"], 120), {"output": {"fps": 30}, "transitions": {}}, [])
    t, found = p["music_start"], []
    for s in p["shots"]:
        found += [(w["text"], t + w["at"] + de.LEAD) for w in s.get("words", []) if w["at"] >= 0 or not found]
        t += s["dur"]
    assert [a for a, _ in found] == [a for a, _ in sung]
    assert all(abs(x - y) < 0.04 for (_, x), (_, y) in zip(found, sung))


def test_a_word_goes_on_over_a_cut():
    words = [{"text": "GLOW", "at": 9.9}, {"text": "GO", "at": 10.6}]
    assert [w["text"] for w in de._words_in(words, 8.0, 2.0)] == ["GLOW"]
    assert [(w["text"], w["at"] < 0) for w in de._words_in(words, 10.0, 2.0)] == [("GLOW", True), ("GO", False)]


def test_it_never_starts_in_the_middle_of_a_line():
    part = de.section({**SONG, "words": [{"text": "NIGHT", "at": 39.8}]}, de.settings({"edit": {"length": 41}}))
    assert part["start"] == pytest.approx(42.0, abs=0.003)


def test_the_picture_says_what_the_word_says():
    p = plan(song={"words": [{"text": "NIGHT", "at": 44.3}]})
    mood = {x["path"]: x["mood"] for x in album()}
    shot = next(s for s in p["shots"] if s.get("words"))
    asked = de.asked_moods(shot, shot["beats"] * BEAT, [k * BEAT for k in range(1, shot["beats"])])
    assert "neon" in asked and all(mood[q] == "neon" for q, a in zip(shot["photos"], asked) if a == "neon")


def test_title_words_skip_the_short_ones():
    sung = [{"word": "The", "start": 1.0}, {"word": " Lights,", "start": 1.5}, {"word": "lights", "start": 1.7}, {"word": "of", "start": 2.0}]
    assert de.title_words("The Lights of Nowhere", sung) == [{"text": "LIGHTS", "at": 1.5}]


def test_a_wrong_setting_says_so():
    with pytest.raises(PlanError, match="lenght"):
        de.settings({"edit": {"lenght": 30}})
    with pytest.raises(PlanError):
        de.settings({"edit": {"length": 1}})
    with pytest.raises(PlanError):
        de.build_edit([], [], SONG, de.settings({"edit": {"length": 40}}), 0.5)
    assert de.settings({}) == {} and de.settings({"edit": {"enabled": False}}) == {}


def test_a_favorite_has_a_moment_of_its_own():
    wanted = ["007", {"photo": "055.jpg", "as": "depth", "focus": [0.1, 0.5]}]
    photos = [{**p, "favorite": de.favorite_of(p["path"], wanted)} for p in album()]
    p = plan(photos=photos, edit={"places": False})
    alone = [s for s in p["shots"] if s["photos"] == ["/a/055.jpg"]]
    assert len(alone) == 1 and alone[0]["style"] == "depth" and alone[0]["focus"] == [0.1, 0.5]
    assert de.favorite_of("C:\\\\x\\\\DAD.HEIC", ["dad"]) == {"photo": "dad", "order": 0} and de.favorite_of("/a/dad2.jpg", ["dad"]) is None


def test_a_photo_to_end_with():
    photos = [{**p, "favorite": de.favorite_of(p["path"], [{"photo": "003", "at": "end"}])} for p in album()]
    p = plan(photos=photos)
    assert p["shots"][-1]["subject"] == "/a/003.jpg" and p["shots"][-1]["beats"] == 8
    assert p["shots"][-2]["style"] == "wheel" and sum(s["beats"] for s in p["shots"]) == 80


def test_favorites_of_a_group_go_together_and_behind_another():
    wanted = [{"photo": "054", "group": "home", "focus": [0.2, 0.5]}, {"photo": "055", "group": "home"},
              {"photo": "003", "at": "end", "mood": "neon", "behind": ["055", "054"]}]
    photos = [{**p, "favorite": de.favorite_of(p["path"], wanted)} for p in album()]
    shots = plan(photos=photos, edit={"places": False})["shots"]
    home = [s for s in shots if s["photos"] == ["/a/054.jpg", "/a/055.jpg"]]
    assert len(home) == 1 and home[0]["style"] == "burst" and home[0]["focuses"] == [[0.2, 0.5], None]
    assert shots[-1]["photos"] == ["/a/055.jpg", "/a/054.jpg"]


def test_best_moments_start_with_color_and_movement():
    samples = [{"t": t / 2, "color": 10 + (40 if 8 <= t / 2 < 9 else 0), "motion": 1.0} for t in range(24)]
    assert de.best_moments(samples)[0] == pytest.approx(7.6, abs=0.5)
    assert de.best_moments([]) == [0.2]


def test_the_recipe_and_the_closest_city():
    svc = build_services()
    cfg = svc.recipes.load("edit") if hasattr(svc, "recipes") else None
    if cfg is not None:
        assert de.settings(cfg)["length"] == 58.0
    atlas = svc.atlas.load()
    assert atlas.city_near((2.35, 48.86), 20, "en") == "Paris"
    assert atlas.city_near((-30.0, 40.0), 20, "en") is None
