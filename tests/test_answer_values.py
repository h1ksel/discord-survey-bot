"""Concrete values from free text: numbers, units, scales, yes/no, anomalies."""
import pytest

import answer_values as av


@pytest.mark.parametrize("text,expected", [
    ("120000 секунд", (2000.0, True)),
    ("Хвилин тридцять", (30.0, True)),
    ("десь 10-15 хв", (12.5, True)),
    ("півгодини", (30.0, True)),
    ("дві години", (120.0, True)),
    ("ну 15", (15.0, False)),
    ("4", (4.0, False)),
    ("довго", None),
])
def test_parse_number(text, expected):
    assert av.parse_number(text) == expected


def test_scale_out_of_range_is_anomaly():
    nv = av.numeric_values("scale", "Оцініть за шкалою від 1 до 5", ["10", "4", "5", "не знаю"])
    assert nv.values == [4.0, 5.0] and nv.unparsed == 1
    assert [(a.text, a.reason) for a in nv.anomalies] == [("10", "out_of_scale")]


def test_wait_longer_than_a_day_is_anomaly():
    nv = av.numeric_values("number", "Скільки часу ви стоїте в черзі?", ["120000 секунд", "Хвилин тридцять"])
    assert nv.values == [30.0] and nv.minutes
    assert nv.anomalies[0].reason == "too_long" and nv.anomalies[0].value == 2000.0
    assert nv.stats()["median"] == 30.0


def test_bare_number_is_minutes_when_question_asks_minutes():
    nv = av.numeric_values("number", "Скільки хвилин ви стоїте в черзі?", ["15", "20 хв"])
    assert nv.minutes and nv.values == [15.0, 20.0]


def test_yes_no_counts():
    counts = av.yes_no_counts(["Так", "Ну так, встигаю", "Ні, не встигаю", "ееее ні",
                               "Іноді не вистачає часу", "залежить від дня"])
    assert counts == {"yes": 2, "no": 2, "partly": 1, "other": 1}


def test_units_and_yes_no_match_whole_words_only():
    assert av.parse_number("5, бо секретар запізнюється") == (5.0, False)
    assert av.parse_number("3, як годиться") == (3.0, False)
    assert av.parse_number("2 год") == (120.0, True)
    assert av.parse_yes_no("Так, не маю з цим проблем") == "yes"
    assert av.parse_yes_no("таке собі") == "other"
    assert av.parse_yes_no("Не дуже") == "no"
    nv = av.numeric_values("number", "Скільки разів ви хвилювались?", ["2000"])
    assert not nv.minutes and nv.values == [2000.0]
