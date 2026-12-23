"""Graphics that follow the voice (application/voice.py): the spec that is drawn gets the seconds its items are said and, when
its template asks, what is heard; the captions of a script (text_layout.whole_phrases)."""
from __future__ import annotations

import copy
from types import SimpleNamespace as Fake

import pytest

from social_video_editor.adapters.files.cache import JsonCacheStore
from social_video_editor.application.cutaways import arrange
from social_video_editor.application.report import FULL, _cutaway_lines
from social_video_editor.application.transitions import words_of
from social_video_editor.application.voice import quiet_stretch, voice_report
from social_video_editor.domain.cutaways import resolve
from social_video_editor.domain.graphics import RecordingCanvas, Stage, TEMPLATES, build_theme, make_scene, template
from social_video_editor.domain.graphics.links import READ, WORDS_FADE
from social_video_editor.domain.graphics.scene import Scene
from social_video_editor.domain.pieces import Sequence
from social_video_editor.domain.text_layout import subtitle_groups, whole_phrases
from social_video_editor.domain.timeline import compute_timeline

VIDEO = {"width": 1080, "height": 1920, "has_audio": True}
SENTENCES = [["This", "is", "what", "it", "takes."], ["Every", "day", "you", "lose", "twenty", "seconds,"], ["and", "in", "a", "year", "two", "hours."]]
BARS = {"type": "graphic", "template": "bars", "data": "Every day:20 s; A year:120 min", "at_sentence": 1, "until_sentence": 2}
GAP = 0.5                      # seconds between words, in the recording


class Graphics:
    """Lays graphics out as the renderer does and draws nothing."""

    def ready(self):
        return None

    def stage(self, W, H, theme, language):
        return Stage(W, H, theme, language=language)


@pytest.fixture
def svc():
    return Fake(graphics=Graphics(), packs=None, cache=JsonCacheStore(), projects=Fake(exists=lambda p: False), probe=None)


@pytest.fixture
def explainer(recipes) -> dict:
    cfg = copy.deepcopy(recipes.load("explainer"))
    cfg["language"] = "en"
    return cfg


@pytest.fixture
def listener():
    before = dict(TEMPLATES)

    @template("listener")
    class Listener(Scene):
        hears = True

        def layout(self):
            self.settle = 1.0

        def draw(self, cv, t): ...

    yield Listener
    TEMPLATES.clear(), TEMPLATES.update(before)


def spoken(sentences=SENTENCES) -> tuple[list[dict], dict[str, float]]:
    """(plan sentences with the time of each word, {word: the second it is said in the recording})."""
    out, at, t = [], {}, 0.0
    for n, ws in enumerate(sentences):
        timed = []
        for w in ws:
            timed.append([w, round(t, 3), round(t + 0.4, 3)])
            at[w] = t
            t += GAP
        out.append({"n": n, "text": " ".join(ws), "source": 0, "start": timed[0][1], "end": timed[-1][2], "words": timed})
    return out, at


def plan_of(*cutaways, shots=None) -> dict:
    sentences, _ = spoken()
    return {"sentences": sentences, "cutaways": [dict(c) for c in cutaways],
            "shots": shots or [{"source": 0, "start": 0.0, "end": 9.0, "transition": "cut"}]}


def specs_of(svc, cfg, plan, heard=None):
    tl = compute_timeline(Sequence.from_plan(plan), cfg)
    done = arrange(svc, cfg, plan, tl, 1080, 1920, [VIDEO], [{"words": heard or []}])
    return done, tl


# ── times ────────────────────────────────────────────────────────────────────
def test_a_bar_is_read_when_its_figure_is_said(svc, explainer):
    plan = plan_of(BARS)
    before = copy.deepcopy(plan)
    done, _ = specs_of(svc, explainer, plan)
    (cut,), at = done.cutaways, spoken()[1]
    assert done.specs[0]["times"] == pytest.approx([at["twenty"] - cut.start, at["two"] - cut.start], abs=0.002)
    assert plan == before                                              # nothing is written in the plan
    scene = make_scene(done.specs[0], Stage(1080, 1920, build_theme(), language="en"))
    for text, word in (("20", "twenty"), ("7,200", "two")):
        def shown(t, text=text):
            cv = RecordingCanvas(1080, 1920)
            scene.draw(cv, t)
            return any(c[0] == "text" and c[1] == text and c[7] > 0.9 for c in cv.calls)
        first = next(i / 100 for i in range(int(scene.dur * 100)) if shown(i / 100))
        assert cut.start + first == pytest.approx(at[word], abs=0.1)
    assert [cut.start + t for name, t in scene.sounds() if name == "pop"] == pytest.approx([at["two"]], abs=0.01)


def test_the_times_follow_a_faster_shot_and_a_join(svc, explainer):
    _, at = spoken()
    fast, _ = specs_of(svc, explainer, plan_of(BARS, shots=[{"source": 0, "start": 0.0, "end": 9.0, "speed": 2, "transition": "cut"}]))
    (cut,) = fast.cutaways
    assert [cut.start + t for t in fast.specs[0]["times"]] == pytest.approx([at["twenty"] / 2, at["two"] / 2], abs=0.01)
    # half a second of silence taken out between the two sentences, the two parts dissolved into each other
    cut_at, back = at["and"] - 0.05, at["and"] - 0.05
    joined, tl = specs_of(svc, explainer, plan_of(BARS, shots=[{"source": 0, "start": 0.0, "end": cut_at, "transition": "cut"},
                                                                  {"source": 0, "start": back, "end": 9.0, "transition": "dissolve"}]))
    (cut,) = joined.cutaways
    assert tl[1].overlap > 0
    assert cut.start + joined.specs[0]["times"][1] == pytest.approx(tl[1].out_start + at["two"] - back, abs=0.01)


def test_what_the_user_writes_wins_and_the_switch_turns_it_off(svc, explainer, cfg):
    assert specs_of(svc, explainer, plan_of({**BARS, "times": "1, 2"}))[0].specs[0]["times"] == "1, 2"
    assert specs_of(svc, explainer, plan_of({**BARS, "times": "-"}))[0].specs[0]["times"] == "-"
    off = {**explainer, "script": {**explainer["script"], "anchor_graphics": False}}
    assert "times" not in specs_of(svc, off, plan_of(BARS))[0].specs[0]
    assert "times" not in specs_of(svc, {**cfg, "language": "en"}, plan_of(BARS))[0].specs[0]          # only the explainer does it by itself
    asked = {**cfg, "language": "en", "script": {**cfg["script"], "anchor_graphics": True}}
    assert "times" in specs_of(svc, asked, plan_of(BARS))[0].specs[0]


def test_without_a_script_the_words_that_were_heard_say_it(svc, explainer):
    heard = [{"word": w, "start": a, "end": b, "prob": 1.0} for s in spoken()[0] for w, a, b in s["words"]]
    plan = {**plan_of({k: v for k, v in BARS.items() if "sentence" not in k} | {"start": 2.0, "end": 8.4}), "sentences": []}
    done, _ = specs_of(svc, explainer, plan, heard)
    assert done.specs[0]["times"] == pytest.approx([spoken()[1]["twenty"] - 2.0, spoken()[1]["two"] - 2.0], abs=0.002)
    assert "times" not in specs_of(svc, explainer, plan)[0].specs[0]                                    # nobody speaks


def test_what_is_said_of_its_sentence_before_it_comes_in_is_there_from_the_start(svc, explainer):
    late = {**BARS, "from_word": [0, spoken()[1]["and"]]}
    done, _ = specs_of(svc, explainer, plan_of(late))
    assert done.cutaways[0].start > spoken()[1]["twenty"] and done.specs[0]["times"][0] == 0.0
    assert done.cutaways[0].start + done.specs[0]["times"][1] == pytest.approx(spoken()[1]["two"], abs=0.002)


def test_the_words_of_a_graphic_go_after_its_last_item_is_read(svc, explainer):
    """A drawn transition to the next graphic hides the words of this one: not before what the voice said last is read."""
    plan = plan_of({**BARS, "until_sentence": 2}, {"type": "graphic", "template": "title", "text": "Next", "start": 8.0, "transition": "through"},
                   shots=[{"source": 0, "start": 0.0, "end": 12.0, "transition": "cut"}])
    done, tl = specs_of(svc, explainer, plan)
    cut = done.cutaways[0]
    n = round((cut.end - cut.start) * 30)
    asked = cut.end - cut.start - 1.4                                    # when the transition wants them gone
    ends = {}
    for name, spec in (("said", done.specs[0]), ("own", {**done.specs[0], "times": None})):
        scene = make_scene(spec, Stage(1080, 1920, build_theme(), language="en"))
        words_of(scene, asked, n / 30 + 0.4)
        ends[name] = scene.words_until
    assert ends["own"] == pytest.approx(asked)
    last = done.specs[0]["times"][-1]
    assert ends["said"] - WORDS_FADE >= min(last + READ, n / 30 + 0.4 - WORDS_FADE) - 1e-6 and ends["said"] > asked
    assert [round(c.start * 30, 6) % 1 for c in done.cutaways] == [0.0, 0.0]


def test_a_graphic_that_comes_in_on_the_word_of_its_first_item_has_it_from_the_start(svc, explainer):
    at = spoken()[1]
    late = {k: v for k, v in BARS.items() if "sentence" not in k} | {"start": at["twenty"] + 0.05, "end": 8.4}
    done, _ = specs_of(svc, explainer, plan_of(late))
    assert done.cutaways[0].start > at["twenty"]
    assert done.specs[0]["times"] == [0.0, pytest.approx(at["two"] - done.cutaways[0].start, abs=0.002)]


# ── heard ────────────────────────────────────────────────────────────────────
def test_only_a_template_that_hears_gets_the_words(svc, explainer, listener):
    done, _ = specs_of(svc, explainer, plan_of({"type": "graphic", "template": "listener", "at_sentence": 1}, {**BARS, "at_sentence": 2}))
    heard, start = done.specs[0]["heard"], done.cutaways[0].start
    assert [w for w, _, _ in heard][:6] == SENTENCES[1]
    assert heard[4][1] == pytest.approx(spoken()[1]["twenty"] - start, abs=0.002) and heard[4][2] > heard[4][1]
    assert "heard" not in done.specs[1]                                  # (so its cached clip does not depend on them)
    silent = {**plan_of({"type": "graphic", "template": "listener", "start": 1.0, "end": 3.0}), "sentences": []}
    assert specs_of(svc, explainer, silent)[0].specs[0]["heard"] == []
    off = {**explainer, "script": {**explainer["script"], "anchor_graphics": False}}
    assert "heard" in specs_of(svc, off, plan_of({"type": "graphic", "template": "listener", "at_sentence": 1}))[0].specs[0]


# ── report ───────────────────────────────────────────────────────────────────
def test_the_report_says_which_graphics_follow_and_where_nothing_new_comes(explainer):
    other = {"type": "graphic", "template": "list", "items": "Oranges; Pears", "at_sentence": 0, "until_sentence": 0}
    plan = plan_of(other, BARS)
    tl = compute_timeline(Sequence.from_plan(plan), explainer)
    placed, _ = resolve(plan, tl, 30)
    found = voice_report(explainer, plan, tl, placed)
    assert [c["what"] for c in found["follow"]] == ["bars"] and [c["what"] for c in found["own_pace"]] == ["list"]
    assert [(c["what"], c["from"], c["to"]) for c in found["still"]] == [("bars", 2.0, 5.0)]
    cuts = {"count": 2, "placed": [{"what": c.label, "start": c.start, "end": c.end} for c in placed], "warnings": ["one", "two", "three"]}
    lines, before = _cutaway_lines({**cuts, "voice": found}, 3), _cutaway_lines(cuts, 3)
    assert len(lines) == len(before) and sum("voice: 1/2 graphics follow it" in x for x in lines) == 1        # not a line longer
    assert lines[-3] == "  ⚠ one" and "⚠ bars 2.5 s: nothing new in it from 2.0 to 5.0 s" in lines[-2] and "+2 more warnings" in lines[-1]
    full = "\n".join(_cutaway_lines({**cuts, "voice": found}, FULL))
    assert "at their own pace: list 0.0 s" in full and "three" in full and "nothing new in it" in full
    assert voice_report(explainer, {**plan, "sentences": []}, tl, placed) is None


def test_a_still_part_is_told_only_when_the_times_are_known_and_it_is_long():
    two = {"template": "list", "items": "A; B"}
    assert quiet_stretch({**two, "times": "0.5, 1"}, 6.0) == (1.0, 6.0)
    assert quiet_stretch({**two, "times": "1, 3"}, 5.0) is None and quiet_stretch(two, 9.0) is None
    assert quiet_stretch({**two, "times": "0.5, 1"}, 3.9) is None and quiet_stretch({**two, "times": "soon"}, 9.0) is None


# ── captions ─────────────────────────────────────────────────────────────────
def captions(text: str, cfg: dict, pauses: dict[int, float] | None = None) -> list[str]:
    t, words = 0.0, []
    for i, w in enumerate(text.split()):
        t += (pauses or {}).get(i, 0.0)
        words.append({"word": w, "start": round(t, 2), "end": round(t + 0.28, 2)})
        t += 0.3
    tl = compute_timeline(Sequence.from_plan({"shots": [{"source": 0, "start": 0.0, "end": t + 1, "transition": "cut"}]}), cfg)
    groups = subtitle_groups([{"words": words}], tl, cfg)
    assert [w["word"] for g in groups for w in g["words"]] == text.split()
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(groups, groups[1:], strict=False))
    return [" ".join(w["word"] for w in g["words"]) for g in groups]


def test_no_caption_ends_on_a_word_that_leads_to_the_next_nor_has_one_alone(explainer):
    text = "The battery of the phone and the screen of the laptop last a lot more than you think, right?"
    assert captions(text, explainer) == ["The battery", "of the phone", "and the screen", "of the laptop", "last a lot", "more than you", "think, right?"]
    spanish = captions("Pero, la verdad es que el celular y la tableta gastan mucho más de lo que crees.", explainer)
    assert spanish[0] == "Pero, la verdad" and spanish[-1] == "que crees." and "celular y" not in spanish
    assert captions("In one year that is two hours of your life.", explainer) == ["In one year", "that is", "two hours", "of your life."]
    assert all(len(c) <= explainer["subtitles"]["max_chars"] and 2 <= len(c.split()) <= 3 for c in spanish)


def test_pauses_sentences_and_long_words_still_separate(explainer):
    assert captions("Yes. We can do", explainer) == ["Yes.", "We can do"]
    assert captions("so we do it", explainer, {3: 0.8}) == ["so we do", "it"]                        # after a pause: alone
    assert captions("internationalization is hard", explainer) == ["internationalization", "is hard"]


def test_the_other_recipes_keep_their_captions(cfg):
    text = "The battery of the phone and the screen of the laptop last a lot more than you think, right?"
    assert captions(text, cfg) == [
        "The battery of", "the phone and", "the screen of", "the laptop last", "a lot more", "than you think,", "right?"]


def test_captions_that_were_good_stay_as_they_were():
    ws = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.28, "shot": 0} for i, w in enumerate("one two three four five six".split())]
    assert whole_phrases([ws[:3], ws[3:]], 3, 18) == [ws[:3], ws[3:]]
