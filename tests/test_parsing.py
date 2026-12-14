from datetime import date

import pytest

from receipts.parsing import parse_amount, parse_date


@pytest.mark.parametrize("text, expected", [
    ("25/12/2018", date(2018, 12, 25)),
    ("12-01-19", date(2019, 1, 12)),
    ("DATE: 05 Jan 2018 8:13 PM", date(2018, 1, 5)),
    ("2018-01-05", date(2018, 1, 5)),
    ("no date here", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("RM 22.90", 22.9),
    ("$8.70", 8.7),
    ("TOTAL 1,234.50", 1234.5),
    ("CASH", None),
])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected
