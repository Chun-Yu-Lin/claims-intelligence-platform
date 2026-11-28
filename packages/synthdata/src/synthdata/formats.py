"""How values are printed on documents. Format variation picks a non-default style per doc."""

from datetime import date

DATE_STYLES = ("us", "iso", "long", "day_first")


def format_date(d: date, style: str = "us") -> str:
    match style:
        case "us":
            return f"{d:%m/%d/%Y}"
        case "iso":
            return d.isoformat()
        case "long":
            return f"{d:%b} {d.day}, {d.year}"
        case "day_first":  # written out, never numeric: 05/02 would be ambiguous
            return f"{d.day} {d:%B} {d.year}"
    raise ValueError(style)


def format_money(value: float, style: str = "usd") -> str:
    if style == "usd":
        return f"${value:,.2f}"
    if style == "plain_usd":
        return f"{value:.2f} USD"
    raise ValueError(style)


def format_policy(number: str, style: str = "plain") -> str:
    if style == "plain":
        return number
    if style == "spaced":
        return number.replace("-", " ")
    raise ValueError(style)
