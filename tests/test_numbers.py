import pytest

from app.spanish_numbers import (
    amount_to_words,
    cardinal_to_words,
    denomination_to_words,
    parse_spanish_amount,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("cero", 0),
        ("mil", 1_000),
        ("dos mil", 2_000),
        ("veinte mil", 20_000),
        ("veintiún mil", 21_000),
        ("cien mil", 100_000),
        ("ciento veinte mil", 120_000),
        ("un millón", 1_000_000),
        ("dos millones", 2_000_000),
        ("dos millones quinientos mil", 2_500_000),
        ("mil quinientos", 1_500),
        ("treinta y dos", 32),
        ("quinientos mil", 500_000),
        ("20.000", 20_000),
        ("20000", 20_000),
        ("veinte mil pesos", 20_000),
        ("veinte mil de pesos", 20_000),
    ],
)
def test_valid_amounts(text, expected):
    assert parse_spanish_amount(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", "veinte patos", "mil mil", "millones", "y veinte", "veinte y", "dos de tres"],
)
def test_invalid_amounts_are_rejected(text):
    with pytest.raises(ValueError):
        parse_spanish_amount(text)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (21_000, "veintiún mil pesos"),
        (25_000, "veinticinco mil pesos"),
        (60_000, "sesenta mil pesos"),
        (120_000, "ciento veinte mil pesos"),
        (1_000_000, "un millón de pesos"),
        (2_000_000, "dos millones de pesos"),
    ],
)
def test_amount_to_words(value, expected):
    assert amount_to_words(value) == expected


def test_cardinal_round_trip_for_common_totals():
    for value in (1_000, 5_000, 18_000, 32_000, 75_000, 100_000, 250_000):
        assert parse_spanish_amount(cardinal_to_words(value)) == value


def test_denomination_speech():
    assert denomination_to_words(20_000) == "veinte mil pesos"
    assert denomination_to_words(100_000) == "cien mil pesos"
    with pytest.raises(ValueError):
        denomination_to_words(50)
