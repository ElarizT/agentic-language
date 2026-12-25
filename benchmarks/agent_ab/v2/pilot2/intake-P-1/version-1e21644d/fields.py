"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    if '"' in line:
        raise Refused("quote")
    return line.split(",")
