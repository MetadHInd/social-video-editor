"""The director's transitions by meaning (domain/director_flow.py) and the solid graphics it proposes
(domain/suggest_solid.py): what is said decides, with a budget, and nothing is made up."""
from __future__ import annotations

import copy
import json

import pytest
from conftest import requires_ffmpeg
from test_cutaways_render import explainer_project
from test_director_choices import ON, plan_for, w

from social_video_editor.application.cutaways import TOGETHER, arrange
from social_video_editor.container import build_services
from social_video_editor.domain import changes, director, director_flow, suggest_solid
from social_video_editor.domain.cutaways import Cutaway
from social_video_editor.domain.graphics import TEMPLATES
from social_video_editor.domain.timeline import compute_timeline
from social_video_editor.domain.transitions import DRAWN

FPS = 30


def flow(texts: list[str], seconds: float = 3.0, between: float = 0.0, entries: dict | None = None, specs: dict | None = None,
         start: float = 2.0):
    """A graphic over each sentence, one after another → the entries once the director has chosen."""
    cuts = [{"type": "graphic", "template": "title", "at_sentence": n, **(entries or {}).get(n, {})} for n in range(len(texts))]
    placed = [Cutaway(n, "graphic", {"template": "title", **(specs or {}).get(n, {})}, start + n * (seconds + between),
                      start + n * (seconds + between) + seconds, False, (n, n)) for n in range(len(texts))]
    total = placed[-1].end + 3.0
    count = director_flow.choose(cuts, placed, [{"n": n, "text": t} for n, t in enumerate(texts)], FPS, total)
    assert count == sum(not x.endswith(":plain") for c in cuts for x in str(c.get("_change") or "").split())
    changes.find(placed, cuts, {"script": {"cutaway_fade": 0.2}}, FPS, total)               # all of it can be drawn
    return cuts


# ── transitions ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,kind", [
    ("Now let's talk about money.", "topic"), ("Ahora hablemos de dinero.", "topic"), ("Y segundo, el precio.", "topic"),
    ("For example, this one.", "detail"), ("Mira lo que pasa por dentro.", "detail"), ("So, it fails.", "cause"),
    ("That's why it is slow.", "cause"), ("Por eso falla.", "cause"), ("En cambio, el otro dura más.", "comparison"),
    ("But instead, they wait.", "comparison"), ("Volviendo al principio, no era eso.", "return"), ("In short, do not.", "return"),
    ("The battery is so old.", None), ("El segundo dura más.", None), ("Nextdoor there is one.", None), ("", None)])
def test_a_turn_is_read_at_the_start_of_the_sentence(text, kind):
    assert director_flow.meaning(text) == kind


@pytest.mark.parametrize("text", [
    "Next week the price goes up.", "Next door, there is a shop.", "Second hand phones last less.", "Second, third and fourth place get nothing.",
    "So many people do it.", "So far it works.", "So it goes.", "While you sleep it updates.", "Third party apps can read it.",
    "Inside my house there is no signal.", "Look at me.", "Remember that summer?", "Instead of paying you wait.", "Back to school sales start.",
    "In the end of the street there is one.", "Result oriented people use it.", "On to something.", "In short supply since May.",
    "Dentro de dos días llega.", "Al final de la calle hay otro.", "Frente a mi casa hay una antena.", "Segundo piso, tercera puerta.",
    "Entonces tenía diez años.", "Mira a tu alrededor.", "Siguiente parada: el centro.", "Ahora vamos a casa.", "Vamos con mi madre.",
    "Recuerda a tu abuela.", "De vuelta a casa lo apagas.", "Resultado de ayer: tres a uno.", "Veamos.", "Volviendo a casa se apaga.",
    "Así que duerme poco.", "Mientras duermes se actualiza.", "Tercero B es mi salón."])
def test_an_ordinary_opening_is_not_a_turn(text):
    assert director_flow.meaning(text) is None


@pytest.mark.parametrize("text,kind", [
    ("Next, the price.", "topic"), ("Second: the battery.", "topic"), ("Look, it is empty.", "detail"), ("Por dentro, es otra cosa.", "detail"),
    ("Entonces, se apaga.", "cause"), ("Mientras tanto, sube.", "comparison"), ("Al final, gana.", "return"), ("Remember, one is enough.", "return"),
    ("Pero en resumen: sí.", "return")])
def test_the_same_words_turn_when_the_voice_stops_after_them(text, kind):
    assert director_flow.meaning(text) == kind


def test_none_next_to_the_window_of_the_presenter_nor_where_the_shots_already_change():
    texts = ["It goes on."] * 4 + ["Now let's talk about this."]
    placed = [Cutaway(n, "graphic", {"template": "title"}, 2 + 3 * n, 5 + 3 * n, False, (n, n), pip=n == 3) for n in range(5)]

    def chosen(row, busy=()):
        cuts = [{"type": "graphic", "template": "title", "at_sentence": n} for n in range(5)]
        director_flow.choose(cuts, row, [{"n": n, "text": t} for n, t in enumerate(texts)], FPS, 24.0, busy)
        return cuts[4].get("transition") or cuts[3].get("transition_out")
    assert chosen(placed) == "dissolve"                                         # (find would only refuse it, with a warning)
    alone = [Cutaway(n, "graphic", {"template": "title"}, 2 + 4 * n, 4 + 4 * n, False, (n, n)) for n in range(5)]
    assert chosen(alone) == "crystal" and chosen(alone, [(15 * FPS + 5, 18 * FPS + 5)]) is None and chosen(alone, [(60, 80)]) == "crystal"


def test_most_changes_dissolve_and_special_ones_are_spaced_and_differ():
    texts = ["Now let's talk about this."] * 14
    cuts = flow(texts)
    at = [n for n, c in enumerate(cuts) if c.get("transition") in DRAWN]
    names = [cuts[n]["transition"] for n in at]
    assert at and all(b - a > director_flow.GAP_CLEAR for a, b in zip(at, at[1:])) and len(at) <= len(texts) / 3
    assert set(names) <= set(DRAWN) and all(a != b for a, b in zip(names, names[1:]))
    assert all(cuts[n]["_change"] == "transition:topic" for n in at)
    assert all(c["transition"] == "dissolve" for n, c in enumerate(cuts) if n and n not in at)     # said, so its words fade
    assert flow(texts) == cuts                                                  # same input, same plan


def test_each_turn_gets_a_transition_it_can_draw():
    plain = ["It goes on."] * 4
    assert flow([*plain, "So, it fails."])[4]["transition"] == "follow"           # from one graphic to another
    assert flow([*plain, "So, it fails."], between=2.0)[4]["transition"] == "glide"     # from the presenter: nothing to go after
    screen = {"image": "a.png"}
    assert flow([*plain, "For example, this."], specs={3: screen})[4]["transition"] == "through"
    assert flow([*plain, "For example, this."])[4]["transition"] == "wipe_circle"
    assert flow([*plain, "Let's go back to the app."], specs={4: screen})[4]["transition"] == "out_of"
    assert flow([*plain, "It goes on."], specs={4: {"template": "versus"}})[4]["transition"] == "glide"


def test_none_in_the_first_second_nor_next_to_a_short_picture():
    turn = ["Now let's talk about this."]
    assert "transition" not in flow(turn, start=0.4)[0] and "transition" in flow(turn, start=2.0)[0]
    assert not any(c.get("transition") in DRAWN for c in flow(turn * 9, seconds=1.4))


def test_what_is_written_by_hand_stays_and_counts():
    texts = ["It goes on.", "Now let's talk about this.", "It goes on.", "It goes on.", "It goes on.", "Next, the price."]
    cuts = flow(texts, entries={0: {"transition": "crystal"}, 5: {"transition": "dissolve"}})
    assert (cuts[0]["transition"], cuts[5]["transition"]) == ("crystal", "dissolve") and "_change" not in cuts[0]
    assert cuts[1]["transition"] == "dissolve"                                   # too soon after the one written
    later = flow([*texts[:5], "Next, the price."], entries={0: {"transition": "crystal"}})
    assert later[5]["transition"] == "wipe_circle"                               # not the same one again


def test_choosing_again_forgets_only_its_own_choices():
    cuts = flow(["It goes on."] * 4 + ["So, it fails."], entries={0: {"transition_out": "glide"}})
    again = copy.deepcopy(cuts)
    director_flow.clear(again)
    assert again == [{k: v for k, v in c.items() if k not in ("_change", "transition")} for c in cuts]
    assert again[0]["transition_out"] == "glide"


def test_the_presenter_comes_back_with_a_transition_when_the_topic_changes():
    cuts = [{"type": "graphic", "template": "title", "at_sentence": n} for n in (0, 2)]
    placed = [Cutaway(k, "graphic", {"template": "title"}, s, s + 3, False, (n, n)) for k, (n, s) in enumerate(((0, 2.0), (2, 9.0)))]
    said = [{"n": 0, "text": "It goes on."}, {"n": 1, "text": "Now let's talk about money."}, {"n": 2, "text": "It is short."}]
    director_flow.choose(cuts, placed, said, FPS, 15.0)
    assert cuts[0]["transition_out"] == "crystal" and "transition" not in cuts[1]


# ── the solid graphics ───────────────────────────────────────────────────────
def test_a_figure_that_changes_turns_and_a_range_of_hours_does_not():
    got = director.said_data(w("The price went from $800 to $1,200 in a year."), opts=ON)
    assert (got["template"], got["from"], got["to"], got["label"]) == ("flip_counter", "$800", "$1,200", "Price")
    assert got["_times"] == [2.4]                                                # when "$1,200" is said
    es = director.said_data(w("La luz bajó de ochenta a cuarenta dólares."), opts=ON)
    assert (es["from"], es["to"], es["unit"]) == ("80", "40", "dólares")
    size = suggest_solid.flip_counter(w("It went from 64 to 256 gigabytes and it is full."))
    assert (size["from"], size["to"], size["unit"]) == ("64", "256", "gigabytes")
    left = director.said_data(w("Quedan 12 días para la entrega."), opts=ON)
    assert (left["to"], left["unit"]) == ("12", "días") and "from" not in left
    for text in ("Trabajo de 7 a 9 de la noche.", "From 7 to 9 I sleep.", "It went from 30 days to 4 dollars."):
        assert suggest_solid.flip_counter(w(text)) is None


def test_amounts_that_add_up_pile_with_the_total_that_was_said():
    got = suggest_solid.pile(w("La renta cuesta $800, la comida $300 y el transporte $100: en total $1,200."))
    assert got["items"] == "Renta:$800; Comida:$300; Transporte:$100" and got["total"] == "yes" and len(got["_times"]) == 3
    added = suggest_solid.pile(w("La renta son 800 dólares, la comida 300 y el gas 90: en total 1190 dólares."))
    assert added["total"] == "yes" and "1190" not in added["items"]
    assert suggest_solid.pile(w("$800 for rent and $300 for food, $1,100 in total."))["items"] == "Rent:$800; Food:$300"
    for text in ("Rent is $800 plus food $300, total $1,500.",                   # it does not add up
                 "La renta cuesta $800, la comida $300 y el transporte $100.",   # nobody added it up
                 "The iPhone costs $800 and the Pixel $700.", "I have 3 cats and 2 dogs.", "Before it was $800, then $300, now $100."):
        assert suggest_solid.pile(w(text)) is None


def test_one_thing_that_reaches_many():
    got = suggest_solid.radar(w("The router sends the signal to the phone, the TV and the laptop."))
    assert (got["hub"], got["items"], got["_times"]) == ("Router", "Phone; TV; Laptop", [2.4, 3.2, 4.4])
    assert suggest_solid.radar(w("Remember, one backup sends your photos to your phone, your tablet and your laptop."))["hub"] == "One backup"
    for text in ("It sends it to the phone, the TV and the laptop.", "The server sends the file to the phone.", "Eso llega a todos."):
        assert suggest_solid.radar(w(text)) is None


# What each sentence (or each few, separated by " | ") gets, in one place: the template and what it shows, or nothing. Most of
# them get nothing: a figure, a verdict or a choice that was denied, asked, supposed, heard or only looks like one.
SAID = {
    "en": [
        ("The price went from $800 to $1,200.", ("flip_counter", {"from": "$800", "to": "$1,200", "label": "Price"})),
        ("It grew from 64 to 256 gigabytes in ten years.", ("flip_counter", {"to": "256", "unit": "gigabytes"})),
        ("The team grew from 5 to 40 people, and it shows.", ("flip_counter", {"from": "5", "to": "40", "unit": "people", "label": "Team"})),
        ("There are 3 tickets left.", ("flip_counter", {"to": "3", "unit": "tickets"})),
        ("You have 12 days left to return it.", ("flip_counter", {"to": "12", "unit": "days"})),
        ("Rent is $800, food $300 and the bus $100: $1,200 in total.", ("pile", {"items": "Rent:$800; Food:$300; Bus:$100"})),
        ("The server sends the alert to the phone, the watch and the car.", ("radar", {"hub": "Server", "items": "Phone; Watch; Car"})),
        ("The app notifies phones, tablets and laptops.", ("radar", {"hub": "App", "items": "Phones; Tablets; Laptops"})),
        ("Closing apps saves battery: that is a myth. | Heat hurts the battery: true.", ("stamps", {"marks": "myth, true"})),
        ("Android or iPhone?", ("options", {"items": "Android; iPhone"})),
        ("Which wins, Android or iPhone?", ("options", {"items": "Android; iPhone", "highlight": None})),
        ("Would you rather have the phone or the tablet? | The answer is the tablet.", ("options", {"highlight": "Tablet"})),
        ("The phone or the tablet? | The tablet wins by far.", ("options", {"highlight": None})),
        ("The price did not go from $800 to $1,200.", None), ("The price didn't go from $800 to $1,200.", None),
        ("Did it go from $800 to $1,200?", None), ("Maybe it went from $800 to $1,200.", None), ("It could go from $800 to $1,200.", None),
        ("If it goes from $800 to $1,200, I sell.", None), ("They say it went from $800 to $1,200.", None),
        ("The price almost went from $800 to $1,200.", None), ("The price went from $800 to $1,200 or $1,300.", None),
        ("The shop goes from 9 to 5.", None), ("The class went from 7 to 9 every night.", None), ("I worked there from 2010 to 2024.", None),
        ("It took 20 minutes to go there.", None), ("He left 3 days ago.", None), ("It opens in 10 minutes, wait for the 5 people left.", None),
        ("More than 12 days left.", None), ("There are about 12 days left.", None),
        ("Maybe that is true. | Heat hurts the battery: true.", None), ("I know that is true. | Heat hurts the battery: true.", None),
        ("As you know, that is false. | Heat hurts the battery: true.", None),
        ("Heat does not hurt it: true. | Closing apps saves battery: a myth.", None),
        ("Supposedly closing apps saves battery: true. | Heat hurts the battery: true.", None),
        ("What kills the battery? | A myth. | Heat hurts it: true.", None),
        ("Rent is $800, food $300 and the bus $100.", None), ("Rent is over $800, food $300: $1,100 in total.", None),
        ("Rent is $800 or $900 and food $300, $1,100 in total.", None), ("Rent is $800, food $300: $1,500 in total.", None),
        ("The router does not send the signal to the phone, the TV and the laptop.", None),
        ("The alarm sends a sound to wake up, stretch and eat.", None), ("The bus reaches the city at 5, 6 and 7.", None),
        ("The router sends the phone, the TV and the laptop.", None), ("She sends a photo to the phone, the TV or the laptop.", None),
        ("Is the phone or the tablet broken?", None), ("Do you run or hide?", None), ("Do you want to pay now or later?", None),
        ("Did Ana or Luis call?", None), ("Is it true or false?", None), ("Do you not like the phone or the tablet?", None),
    ],
    "es": [
        ("El precio pasó de $800 a $1,200.", ("flip_counter", {"from": "$800", "to": "$1,200", "label": "Precio"})),
        ("Subió el precio de 800 a 1200 dólares.", ("flip_counter", {"from": "800", "unit": "dólares", "label": "Precio"})),
        ("La luz bajó de ochenta a cuarenta dólares.", ("flip_counter", {"from": "80", "to": "40", "label": "Luz"})),
        ("Quedan 12 días para la entrega.", ("flip_counter", {"to": "12", "unit": "días"})),
        ("Me quedan 3 boletos.", ("flip_counter", {"to": "3", "unit": "boletos"})),
        ("La renta cuesta $800 y la comida $300: en total $1,100.", ("pile", {"items": "Renta:$800; Comida:$300"})),
        ("El router manda la señal al celular, a la tele y a la laptop.", ("radar", {"hub": "Router", "items": "Celular; Tele; Laptop"})),
        ("La alarma avisa a tu mamá, a tu vecino y a la policía.", ("radar", {"hub": "Alarma", "items": "Mamá; Vecino; Policía"})),
        ("Cerrar apps ahorra batería: es un mito. | El calor daña la batería: verdad.", ("stamps", {"marks": "myth, true"})),
        ("Es verdad que el calor daña la batería. | Cerrar apps ahorra batería: falso.", ("stamps", {"marks": "true, false"})),
        ("¿iPhone o Android?", ("options", {"items": "iPhone; Android"})),
        ("¿Prefieres el cable o la nube? | La respuesta es la nube.", ("options", {"items": "Cable; Nube", "highlight": "Nube"})),
        ("¿El cable o la nube? | Creo que la respuesta es la nube.", ("options", {"highlight": None})),
        ("El precio no pasó de $800 a $1,200.", None), ("¿El precio pasó de $800 a $1,200?", None), ("Quizá pasó de $800 a $1,200.", None),
        ("Tal vez pasó de $800 a $1,200.", None), ("Puede que pase de $800 a $1,200.", None), ("Si pasó de $800 a $1,200, lo vendo.", None),
        ("Creo que pasó de $800 a $1,200.", None), ("No sé si pasó de $800 a $1,200.", None), ("Dicen que pasó de $800 a $1,200.", None),
        ("Casi pasó de $800 a $1,200.", None), ("Abre de 9 a 18 horas.", None), ("La clase pasó de 7 a 9 de la noche.", None),
        ("Viví ahí de 2010 a 2024.", None), ("Me queda a 10 minutos.", None), ("Faltan 10 minutos para que abran.", None),
        ("Quedan más de 12 días.", None), ("Quedan menos de 3 boletos.", None),
        ("Gasté más de 300 dólares en renta, 200 en comida: en total 500 dólares.", None),
        ("La renta son $800, la comida $300 y el gas $90.", None), ("Son $800 de renta o $300 de cuarto, en total $1,100.", None),
        ("La renta cuesta $800, la comida $300: en total $2,000.", None),
        ("El router no envía la señal al celular, a la tele y a la laptop.", None), ("El correo llega a las 5, a las 6 y a las 7.", None),
        ("El correo se envía a las cinco, a las seis y a las siete.", None), ("La app te manda a dormir, a comer y a correr.", None),
        ("El celular recibe, manda y borra fotos.", None), ("Ella manda la foto, el video y el audio.", None),
        ("¿El router envía la señal al celular, a la tele y a la laptop?", None),
        ("Tal vez eso es verdad. | El calor daña la batería: verdad.", None), ("Sé que eso es verdad. | El calor daña la batería: verdad.", None),
        ("No es verdad que ahorre batería. | El calor daña la batería: verdad.", None),
        ("Creo que cerrar apps ahorra batería: verdad. | El calor daña la batería: verdad.", None),
        ("La verdad es que me gusta. | El calor daña la batería: verdad.", None),
        ("¿Vienes o te quedas?", None), ("¿Llamó Ana o Luis?", None), ("¿Quieres comer o dormir?", None), ("¿Ahora o nunca?", None),
        ("¿Es verdad o mentira?", None), ("¿El celular o esperas al nuevo?", None),
    ]}


@pytest.mark.parametrize("text,wanted", [x for rows in SAID.values() for x in rows])
def test_nothing_is_shown_that_was_not_literally_said(text, wanted):
    group = [w(t, 10.0 * k) for k, t in enumerate(text.split(" | "))]
    several = suggest_solid.over(group)
    got = several[0] if several else next((g for x in group if (g := suggest_solid.for_sentence(x))), None)
    if wanted is None:
        assert got is None
    else:
        assert got and got["template"] == wanted[0] and {k: got.get(k) for k in wanted[1]} == wanted[1]


def test_the_table_of_sentences_has_plenty_that_give_nothing():
    for rows in SAID.values():
        assert len(rows) >= 40 and sum(x[1] is None for x in rows) >= len(rows) / 2


def test_statements_get_the_verdict_that_was_said():
    spec, used = suggest_solid.over([w("Closing apps saves battery: a myth."), w("Heat hurts the battery: true.", 10), w("Fine.", 20)])
    assert used == 2 and spec["items"] == "Closing apps saves battery; Heat hurts the battery" and spec["marks"] == "myth, true"
    asked, used = suggest_solid.over([w("Does it save battery?"), w("False.", 10), w("Is heat bad for it?", 20), w("That is true.", 30)])
    assert used == 4 and asked["marks"] == "false, true"
    for group in (["La verdad es que me gusta.", "No es verdad que duela."], ["Closing apps is a myth.", "It lasts longer."],
                  ["It is not a myth.", "Heat is bad: true."], ["Closing apps saves battery.", "Heat hurts it."]):
        assert suggest_solid.over([w(t, 10 * k) for k, t in enumerate(group)]) is None


def test_a_choice_has_a_winner_only_when_it_is_said():
    spec, used = suggest_solid.over([w("¿iPhone o Android?"), w("La respuesta es Android.", 10)])
    assert (spec["items"], spec["highlight"], spec["_said_at"], used) == ("iPhone; Android", "Android", 11.2, 2)
    open_, used = suggest_solid.over([w("Which one is better: the phone or the tablet?"), w("I like both.", 10)])
    assert open_["items"] == "Phone; Tablet" and "highlight" not in open_ and used == 1
    for text in ("Do you want to save money or not?", "¿Vienes tú o voy yo mañana a tu casa?", "Red or blue."):
        assert suggest_solid.over([w(text)]) is None


def test_steps_with_a_capture_go_on_a_device_and_never_without_one():
    said = w("Open the wifi settings and tap your network.")
    assert director.said_data(said, opts=ON, screens=["screenshot_wifi_settings.png"])["template"] == "device"
    assert director.said_data(said, opts=ON, screens=["Screen Recording wifi settings.mp4"])["image"].endswith(".mp4")
    assert director.said_data(said, opts=ON, screens=[]) is None
    assert director.said_data(w("The wifi settings changed."), opts=ON, screens=["screen recording wifi settings.mp4"]) is None


LONG = "Every message you send crosses the whole ocean before anybody gets to read it at home."


def test_a_turn_is_a_kinetic_title_now_and_then():
    plan = plan_for([LONG, "But almost nobody ever told you why.", LONG, "But that is never the whole story.", LONG, "Bye."])
    got = director.propose(plan, {"script": {"auto_broll": True}, "language": "en"}, set())
    lines = [c for c in got if c.get("template") == "kinetic_title"]
    assert [c["text"] for c in lines] == ["But almost nobody ever told you why"]                # the second comes too soon
    assert len(lines[0]["item_times"]) == 7 and lines[0]["item_times"][0][0] == 0


def test_only_templates_that_are_registered_are_proposed(monkeypatch):
    text = "The price went from $800 to $1,200 in a year."
    monkeypatch.delitem(TEMPLATES, "flip_counter")
    assert (director.said_data(w(text), opts=ON) or {}).get("template") != "flip_counter"
    monkeypatch.setitem(TEMPLATES, "flip_counter", object)                       # a stand-in: a pack's own
    assert director.said_data(w(text), opts=ON)["template"] == "flip_counter"


def test_a_written_cue_next_to_it_is_not_repeated():
    plan = plan_for([LONG, "The price went from $800 to $1,200 in just a year.", "It is what it is, and it will stay like that for long.", LONG, "Bye."])
    cfg = {"script": {"auto_broll": True}, "language": "en"}
    free = director.propose(plan, cfg, set())
    assert any(c.get("template") == "flip_counter" for c in free)
    for n in (0, 2):
        plan["cutaways"] = [{"type": "graphic", "template": "flip_counter", "to": "3", "at_sentence": n}]
        assert not any(c.get("template") == "flip_counter" for c in director.propose(plan, cfg, set()))
        off = director.propose(plan, {"script": {"auto_broll": True, "auto_templates": False}, "language": "en"}, set())
        assert not any(c.get("template") in suggest_solid.NAMES for c in off)


def test_the_moment_of_the_choice_reaches_the_graphic():
    from social_video_editor.domain.cutaways import resolve

    plan = {"shots": [{"source": 0, "start": 10.0, "end": 20.0, "transition": "cut"}],
            "sentences": [{"n": 0, "text": "A or B?", "source": 0, "start": 11.0, "end": 18.0}],
            "cutaways": [{"type": "graphic", "template": "options", "items": "A; B", "highlight": "B", "said_at": [0, 14.5], "at_sentence": 0}]}
    (c,), _ = resolve(plan, compute_timeline(plan, {"output": {"fps": 30}, "transitions": {}}), 30)
    assert c.spec["at"] == pytest.approx(3.5) and "said_at" not in c.spec
    assert json.dumps(c.spec)


# ── from the script to the plan ──────────────────────────────────────────────
@pytest.mark.integration
@requires_ffmpeg
def test_with_both_settings_off_the_plan_and_the_cameras_are_the_ones_of_before(workspace, monkeypatch):
    pytest.importorskip("skia", exc_type=ImportError)
    from social_video_editor.cli import main

    monkeypatch.chdir(workspace.parent)
    script = "How does a message travel?\n[title text=\"One\"]\nAnd they travel apart.\n[title text=\"Two\"]\nEvery time you send one, it splits again.\n"
    d = explainer_project(workspace, script, {"script": {"support": False, "auto_broll": True, "auto_templates": False,
                                                         "auto_transitions": False}})
    main(["plan", "demo"])
    off = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    assert TOGETHER not in off and not any(k.startswith(("transition", "_change")) for c in off["cutaways"] for k in c)
    settings = (d / "project.yaml").read_text(encoding="utf-8")
    (d / "project.yaml").write_text(settings.replace("auto_transitions: false", "auto_transitions: true"), encoding="utf-8")
    main(["plan", "demo", "--force"])
    on = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    assert on.pop(TOGETHER) is True and [{k: v for k, v in c.items() if k not in ("transition", "_change")} for c in on["cutaways"]] == off["cutaways"]


def test_shots_and_cutaways_take_turns_at_the_camera_moves():
    pytest.importorskip("skia", exc_type=ImportError)
    svc = build_services()
    cfg = {"output": {"width": 180, "height": 320, "fps": 30}, "transitions": {}}
    shot = {"type": "graphic", "template": "bars", "data": "A:1, B:2", "dur": 4.0, "transition": "cut"}
    plan = {"shots": [shot, shot], "cutaways": [{"type": "graphic", "template": "bars", "data": "A:1, B:2", "start": 2.0, "end": 4.0}]}
    tl = compute_timeline(plan, cfg)

    def moves(p):
        a = arrange(svc, cfg, p, tl, 180, 320, None, None)
        return [a.shots[0]["camera"], a.specs[0]["camera"], a.shots[1]["camera"]]
    apart, together = moves(plan), moves({**plan, TOGETHER: True})
    assert apart[0] == apart[1] and apart[0] != apart[2]                         # each layer by itself, as always
    assert together[0] != together[1] != together[2]


@pytest.mark.parametrize("text, want", [
    ("Your phone turns into a camera.", "Phone; Camera"), ("Your phone turns into a camera and then into a flashlight.", "Phone; Camera; Flashlight"),
    ("Tu celular se convierte en una cámara, una linterna y una billetera.", "Celular; Cámara; Linterna; Billetera"),
    ("Your phone does not turn into a camera.", None), ("Does your phone turn into a camera?", None), ("Maybe your phone turns into a camera.", None),
    ("The phone becomes faster.", None), ("Tu teléfono se vuelve lento.", None), ("El agua se convierte en hielo.", None)])
def test_one_thing_that_turns_into_another(text, want):
    got = suggest_solid.morph(w(text))
    assert (got and got["items"]) == want
    if got:
        assert len(got["_times"]) == want.count(";") + 1 and got["_times"] == sorted(got["_times"])


@pytest.mark.parametrize("text, want", [
    ("A router is made of an antenna, a chip and a cable.", ("Router", "Antenna; Chip; Cable")),
    ("Tu celular tiene dentro una batería, una cámara y un chip.", ("Celular", "Batería; Cámara; Chip")),
    ("A router is not made of an antenna, a chip and a cable.", None), ("Is a router made of an antenna, a chip and a cable?", None),
    ("Tu celular tiene una cámara buena.", None), ("A phone has inside a chip or a battery.", None), ("The cake is made of flour, sugar and milk.", None)])
def test_a_thing_and_what_it_has_inside(text, want):
    got = suggest_solid.sketch(w(text))
    assert (got and (got["subject"], got["items"])) == want


@pytest.mark.parametrize("text", [
    "Your phone turns into a camera or a flashlight.", "Tu celular se convierte en una cámara o una linterna.", "Your phone refuses to turn into a camera.",
    "The phone failed to turn into a camera.", "Tu celular rara vez se convierte en una cámara.", "Your phone seldom becomes a camera.",
    "Es falso: tu celular se convierte en una cámara.", "Myth: your phone turns into a camera.", "En teoría, tu celular se convierte en una cámara.",
    "As long as you pay, your phone turns into a camera.", "A diferencia de tu laptop, tu celular se convierte en una cámara.",
    "\"Tu celular se convierte en una cámara.\"", "Tu celular se convierte en una cámara, en la noche.", "Your phone turns into a camera, the battery dies.",
    "Tu cámara se vuelve tu billetera; tu celular, tu banco.", "Tu celular tiene dentro un chip y un cable, una locura.",
    "A phone is made of a battery and a camera, a bargain.", "Es falso: tu celular tiene dentro un chip y un cable."])
def test_what_is_not_said_outright_draws_neither(text):
    assert suggest_solid.morph(w(text)) is None and suggest_solid.sketch(w(text)) is None


def test_the_things_of_a_list_with_and():
    got = suggest_solid.morph(w("Tu celular se convierte en una cámara, una linterna y una billetera."))
    assert got["items"] == "Celular; Cámara; Linterna; Billetera"
    assert suggest_solid.morph(w("Your phone turns into a camera and then into a flashlight."))["items"] == "Phone; Camera; Flashlight"
