from app.multi import split_commands


def test_splits_clear_commands():
    assert split_commands("prende la linterna y apaga la luz") == [
        "prende la linterna",
        "apaga la luz",
    ]
    assert split_commands("dime la hora y anota cinco mil en pan") == [
        "dime la hora",
        "anota cinco mil en pan",
    ]


def test_keeps_numbers_and_clock_phrases_together():
    assert split_commands("avísame en una hora y media") == ["avísame en una hora y media"]
    assert split_commands("treinta y un mil") == ["treinta y un mil"]
    assert split_commands("a las seis y cuarto de la mañana") == ["a las seis y cuarto de la mañana"]
    assert split_commands("suma 10 y 6") == ["suma 10 y 6"]


def test_splits_strong_connectors():
    assert split_commands("cancela el recordatorio y luego entra a ajustes") == [
        "cancela el recordatorio",
        "entra a ajustes",
    ]
