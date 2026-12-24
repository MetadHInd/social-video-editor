"""What written figures measure: a chart draws what they say or tells what to write, and nobody wins by a misread label."""
import pytest

from social_video_editor.domain.graphics import build_theme, make_scene
from social_video_editor.domain.graphics.measures import better, chart_values, compare, money_before, winner
from social_video_editor.domain.graphics.scene import Stage
from social_video_editor.domain.graphics.spec import pairs
from social_video_editor.domain.models import PlanError


def chart(text, unit="", language="es"):
    values, decimals, shown = chart_values(text.split("|"), "bars", text, unit, language)
    return [round(v, 4) for v in values], decimals, unit or shown


@pytest.mark.parametrize("text,unit,expected", [
    ("1h 20m|45 min", "", ([80, 45], 0, "min")), ("1h20|50 min", "", ([80, 50], 0, "min")), ("30 °C|86 °F", "", ([30, 30], 0, "°C")),
    ("30 °C|86 °F", "°F", ([86, 86], 0, "°F")), ("50 °F|60 °F", "", ([50, 60], 0, "°F")),
    ("$1,200|$900", "", ([1200, 900], 0, "")), ("35 min/day|2 h/day", "", ([35, 120], 0, "min/day")),
    ("5000 mAh|5 Ah", "", ([5000, 5000], 0, "mAh")), ("60 mph|90 km/h", "", ([96.5606, 90], 0, "km/h")),
    ("1.2B|800M", "", ([1.2, 0.8], 1, "B")), ("512 B|1 KB", "", ([512, 1000], 0, "B")), ("2 millones|800 mil", "", ([2, 0.8], 1, "millones")),
    ("1 TB|500 MB", "", ([1000000, 500], 0, "MB")), ("1 TB|500 GB", "", ([1, 0.5], 1, "TB")), ("2 h|35 min", "", ([120, 35], 0, "min")),
    ("90 min|2 h", "h", ([1.5, 2], 1, "h")), ("90 min|2 h", "", ([90, 120], 0, "min")), ("1.2M|800K", "users", ([1200000, 800000], 0, "users")),
    ("€10|12 €", "", ([10, 12], 0, "€")), ("$1.2B|$800M", "", ([1.2, 0.8], 1, "B")), ("90 kWh|2 MWh", "", ([90, 2000], 0, "kWh")),
    ("1 MW|900 kW", "", ([1, 0.9], 1, "MW")), ("5 ms|300 µs", "", ([5, 0.3], 1, "ms")), ("20 min aprox|2 h", "", ([20, 120], 0, "min")),
    ("-1 h 30 min|1 h", "", ([-1.5, 1], 1, "h")), ("1 año|6 meses", "", ([1, 0.5], 1, "año")), ("0,2|1,5", "", ([0.2, 1.5], 1, "")),
    ("1.200,5|900", "", ([1200.5, 900], 1, "")), ("1 200|900", "", ([1200, 900], 0, "")), ("12 cars|30 vans", "", ([12, 30], 0, "")),
    ("15|40", "%", ([15, 40], 0, "%")), ("0|40 min|2 h", "", ([0, 40, 120], 0, "min"))])
def test_a_chart_draws_what_its_figures_say(text, unit, expected):
    assert chart(text, unit) == expected


@pytest.mark.parametrize("text,unit,says", [
    ("2.500 m|3 km", "", "could be 2500 or 2.5"), ("1,250 kg|3 kg", "", "could be 1250 or 1.25"), ("1.200|1.500", "", "could be 1200 or 1.2"),
    ("10-20 min|2 h", "", "cannot read '10-20 min' as one figure"), ("5 ±2 m|3 m", "", "cannot read"), ("1:20|2:10", "", "cannot read"),
    ("20 min|2 fortnights", "", "does not know the unit 'fortnights'"), ("5 zu|3 mzu", "", "does not know the unit 'zu'"),
    ("35 min|40 kg", "", "do not measure the same"), ("$20|45 kg", "", "do not measure the same"), ("35|2 h|20 min", "", "'35' has no unit"),
    ("90 min|2 h", "kg", "'unit' is 'kg'"), ("1 s|1 year", "year", "would be shown as 0"), ("free|3", "", "every value needs a number")])
def test_a_chart_never_guesses_a_figure(text, unit, says):
    with pytest.raises(PlanError, match=says):
        chart(text, unit)


def test_a_grouped_number_is_read_by_its_company_and_its_language():
    assert chart("1.200|1.200.000")[0] == [1200, 1200000] and chart("1.250|0.5")[0] == [1.25, 0.5]
    assert chart("1,250 kg|3 kg", language="en")[0] == [1250, 3]
    exact = [v for _, v in pairs([["A", 1.125], ["B", 3], ["C", 1e18]])]                  # numbers of plan.json are never ambiguous
    assert chart_values(exact, "bars", None)[:2] == ([1.125, 3, 1e18], 3)


def test_the_labels_show_the_converted_figures_and_their_currency():
    st = Stage(1080, 1920, build_theme(), language="es")
    for name in ("bars", "line_chart"):
        for style in ("solid", "flat"):
            st.theme["decor"]["style"] = style
            scene = make_scene({"template": name, "data": "A:$1.2B, B:$800M"}, st)
            assert scene.prefix == "$" and scene.unit == "B"
            assert (scene._value if name == "line_chart" else scene._text)(0.8) == "$0,8"
    assert money_before(["$1", "$2"], "$") == "" and money_before(["$1", "2"]) == ""


@pytest.mark.parametrize("label,a,b", [
    ("RAM used", "1 GB", "2 GB"), ("RAM usada", "1 GB", "2 GB"), ("Storage needed", "1 GB", "2 GB"), ("Almacenamiento necesario", "1 GB", "2 GB"),
    ("Storage (used)", "1 GB", "2 GB"), ("Battery wear", "10%", "20%"), ("Desgaste de la batería", "10%", "20%"),
    ("Battery charging", "30 min", "60 min"), ("Carga de la batería", "30 min", "60 min"), ("Accuracy", "±2 mm", "±5 mm"), ("Precisión", "2 mm", "5 mm"),
    ("Noise cancelling", "20 dB", "30 dB"), ("Cancelación de ruido", "20 dB", "30 dB"), ("Errors fixed", "3", "9"), ("Errores corregidos", "3", "9"),
    ("Debt paid", "$3", "$9"), ("Deuda pagada", "$3", "$9"), ("Weight capacity", "3 kg", "9 kg"), ("Heat resistance", "3", "9")])
def test_a_label_with_a_word_that_may_turn_it_around_has_no_winner(label, a, b):
    assert better(label) is None or winner(label, a, b) is None
    assert winner(label, a, b) is None


@pytest.mark.parametrize("label,way", [("Price", -1), ("Average price", -1), ("Precio medio", -1), ("Battery (h)", 1), ("Waiting time", -1), ("Errors", -1),
                                       ("Tiempo de espera", -1), ("Vida de la batería", 1), ("Download speed", 1), ("Price drop", None), ("Colour", None)])
def test_the_labels_that_surely_say_which_way_is_better(label, way):
    assert better(label) == way


def test_the_accuracy_of_a_percentage_can_win_and_minutes_after_hours_are_compared():
    assert winner("Accuracy", "98 %", "95 %") == 0 and winner("Battery", "1h 20m", "90 min") == 1
    assert compare("-1 h 30 min", "1 h") == (-5400, 3600) and compare("60 mph", "90 km/h")[0] > compare("60 mph", "90 km/h")[1]
