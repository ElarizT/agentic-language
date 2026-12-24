"""Amounts of money, kept in tenths of a cent."""


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


def digits(text: str) -> bool:
    return text != "" and all(c in "0123456789" for c in text)


def parse(text: str) -> int:
    """`12`, `-12.5` or `12.505`, with at most 9 digits before the point."""
    minus = text.startswith("-")
    whole, point, rest = text[minus:].partition(".")
    if not digits(whole) or len(whole) > 9:
        raise Refused("amount")
    if point and (not digits(rest) or len(rest) > 3):
        raise Refused("amount")
    tenths = int(whole) * 1000 + int((rest + "000")[:3])
    return -tenths if minus else tenths


def show(tenths: int) -> str:
    sign = "-" if tenths < 0 else ""
    text = f"{sign}{abs(tenths) // 1000}.{abs(tenths) % 1000:03}"
    return text.removesuffix("0") if tenths % 10 == 0 else text


def to_cents(tenths: int) -> int:
    """Rounded to the nearest cent, and half a cent away from zero."""
    size = (abs(tenths) + 5) // 10
    return -size if tenths < 0 else size
