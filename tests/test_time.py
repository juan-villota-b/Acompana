from datetime import datetime

from app.spanish_time import (
    clock_words,
    parse_when,
    spoken_datetime,
    time_sentence,
    until_sentence,
)

NOW = datetime(2026, 12, 8, 10, 0).astimezone()


def test_parse_absolute_time_next_occurrence():
    when = parse_when("tengo a las 4 y media de la mañana tomar agua", NOW)
    assert when is not None
    assert when.due.hour == 4 and when.due.minute == 30
    assert when.due.date().day == 9


def test_parse_colon_time_and_afternoon_period():
    when = parse_when("a las 4:30 de la tarde", NOW)
    assert when.due.hour == 16 and when.due.minute == 30
    assert when.due.date().day == 8


def test_parse_tomorrow_and_past_tomorrow():
    tomorrow = parse_when("mañana a las 8 de la tarde llamar a mamá", NOW)
    assert tomorrow.due.day == 9 and tomorrow.due.hour == 20
    later = parse_when("pasado mañana a las 6", NOW)
    assert later.due.day == 10 and later.due.hour == 6


def test_parse_relative_and_weekday():
    relative = parse_when("en 10 minutos tomar agua", NOW)
    assert relative.due == NOW.replace(minute=10)
    monday = parse_when("el lunes a las 7", NOW)
    assert monday.due.weekday() == 0 and monday.due.day == 14


def test_parse_noon_and_midnight():
    noon = parse_when("a las 12 del mediodía", NOW)
    assert noon.due.day == 8 and noon.due.hour == 12
    midnight = parse_when("a las 12 de la noche", NOW)
    assert midnight.due.day == 9 and midnight.due.hour == 0


def test_clock_wording():
    assert clock_words(datetime(2026, 12, 8, 4, 30)) == "las cuatro y media de la mañana"
    assert clock_words(datetime(2026, 12, 8, 16, 15)) == "las cuatro y cuarto de la tarde"
    assert clock_words(datetime(2026, 12, 8, 13, 30)) == "la una y media de la tarde"
    assert time_sentence(datetime(2026, 12, 8, 4, 30)) == "Son las cuatro y media de la mañana."
    assert time_sentence(datetime(2026, 12, 8, 1, 0)) == "Es la una en punto de la mañana."
    assert "mañana a las cuatro y media" in spoken_datetime(datetime(2026, 12, 9, 4, 30), NOW)
    assert until_sentence(datetime(2026, 12, 8, 17, 0), NOW) == (
        "Faltan siete horas para las cinco en punto de la tarde."
    )
