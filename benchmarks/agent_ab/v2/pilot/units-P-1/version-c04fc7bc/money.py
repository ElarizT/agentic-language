"""Amounts of money, kept in tenths of a cent."""


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


def digits(text: str) -> bool:
    return text != "" and all(c in "0123456789" for c in text)


def parse(text: str) -> int:
    """`12`, `-12.5`, `12.50` or `-0.001`, with at most 9 digits before the point and 3 after."""
    minus = text.startswith("-")
    whole, point, rest = text[minus:].partition(".")
    if not digits(whole) or len(whole) > 9:
        raise Refused("amount")
    if point and (not digits(rest) or len(rest) > 3):
        raise Refused("amount")
    tenths = int(whole) * 1000 + int((rest + "000")[:3])
    return -tenths if minus else tenths


def show(tenths: int) -> str:
    """Two decimals, and a third one only if it isn't 0."""
    sign = "-" if tenths < 0 else ""
    frac = f"{abs(tenths) % 1000:03}"
    if frac[2] == "0":
        frac = frac[:2]
    return f"{sign}{abs(tenths) // 1000}.{frac}"


def to_cents(tenths: int) -> int:
    """Whole cents, rounded to the nearest cent, and half a cent away from zero."""
    size = (abs(tenths) + 5) // 10
    return -size if tenths < 0 else size
