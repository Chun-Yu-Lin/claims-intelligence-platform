from datetime import date

from synthdata.formats import format_date, format_money, format_policy

D = date(2026, 2, 5)


def test_date_styles():
    assert format_date(D, "us") == "02/05/2026"
    assert format_date(D, "iso") == "2026-02-05"
    assert format_date(D, "long") == "Feb 5, 2026"
    assert format_date(D, "day_first") == "5 February 2026"


def test_money_and_policy_styles():
    assert format_money(1234.5, "usd") == "$1,234.50"
    assert format_money(1234.5, "plain_usd") == "1234.50 USD"
    assert format_policy("HO3-1234567", "plain") == "HO3-1234567"
    assert format_policy("HO3-1234567", "spaced") == "HO3 1234567"
