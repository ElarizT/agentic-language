"""The values in a table. All are texts; those that look like whole numbers are compared as numbers."""


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


def is_number(text: str) -> bool:
    digits = text.removeprefix("-")
    return digits != "" and all(c in "0123456789" for c in digits)


def key(text: str) -> tuple[int, int, str]:
    """To sort by: numbers first, by their value, then texts, and last the empty value (not known)."""
    if text == "":
        return (2, 0, "")
    return (0, int(text), "") if is_number(text) else (1, 0, text)


def holds(a: str, operator: str, b: str) -> bool:
    """`a operator b`. A number is never equal to a text, and always less."""
    x, y = key(a), key(b)
    if operator == "=":
        return x == y
    if operator == "!=":
        return x != y
    if operator == "<":
        return x < y
    if operator == ">":
        return x > y
    if operator == "<=":
        return x <= y
    if operator == ">=":
        return x >= y
    raise Refused("operator")
