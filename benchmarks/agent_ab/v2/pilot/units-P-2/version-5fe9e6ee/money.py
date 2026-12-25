"""Amounts of money, kept in cents."""


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


def digits(text: str) -> bool:
    return text != "" and all(c in "0123456789" for c in text)


def parse(text: str) -> int:
    """`12`, `-12.5` or `12.50`, with at most 9 digits before the point."""
    minus = text.startswith("-")
    whole, point, rest = text[minus:].partition(".")
    if not digits(whole) or len(whole) > 9:
        raise Refused("amount")
    if point and (not digits(rest) or len(rest) > 2):
        raise Refused("amount")
    cents = int(whole) * 100 + int((rest + "00")[:2])
    return -cents if minus else cents


def show(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02}"
