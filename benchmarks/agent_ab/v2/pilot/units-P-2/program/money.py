"""Amounts of money, kept in tenths of a cent (a unit is 0.001)."""


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


def digits(text: str) -> bool:
    return text != "" and all(c in "0123456789" for c in text)


def parse(text: str) -> int:
    """`12`, `-12.5`, `12.50` or `-0.001`, with at most 9 digits before the point and 3 after it."""
    minus = text.startswith("-")
    whole, point, rest = text[minus:].partition(".")
    if not digits(whole) or len(whole) > 9:
        raise Refused("amount")
    if point and (not digits(rest) or len(rest) > 3):
        raise Refused("amount")
    units = int(whole) * 1000 + int((rest + "000")[:3])
    return -units if minus else units


def show(units: int) -> str:
    """Two decimals, and a third one only if it isn't 0."""
    sign = "-" if units < 0 else ""
    whole, frac = divmod(abs(units), 1000)
    if frac % 10 == 0:
        return f"{sign}{whole}.{frac // 10:02}"
    return f"{sign}{whole}.{frac:03}"
