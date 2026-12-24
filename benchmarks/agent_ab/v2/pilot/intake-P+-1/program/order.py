"""Checks the fields of an order."""
from dataclasses import dataclass

from fields import Refused

LETTERS = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
# Characters that end a line for some readers; an item with one could not be read back as one line.
LINE_BREAKS = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"


@dataclass(frozen=True)
class Order:
    customer: str
    item: str
    quantity: int
    date: str


def only(text: str, allowed: str) -> bool:
    """Is there text, and is all of it allowed?"""
    return text != "" and all(c in allowed for c in text)


def customer(text: str) -> str:
    """1 to 20 small letters, digits and `-`, and a letter first."""
    if not only(text, LETTERS + DIGITS + "-") or len(text) > 20 or text[0] not in LETTERS:
        raise Refused("customer")
    return text


def item(text: str) -> str:
    """1 to 30 characters, none of them a line break or something that can't be written as UTF-8."""
    if text == "" or len(text) > 30 or any(c in LINE_BREAKS for c in text):
        raise Refused("item")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise Refused("item") from None
    return text


def quantity(text: str) -> int:
    """1 to 999."""
    if not only(text, DIGITS) or len(text) > 3 or int(text) == 0:
        raise Refused("quantity")
    return int(text)


def days(year: int, month: int) -> int:
    """How many days a month has."""
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        return 29 if leap else 28
    return 30 if month in (4, 6, 9, 11) else 31


def date(text: str) -> str:
    """`YYYY-MM-DD` or `DD.MM.YYYY`, a day that exists, from the year 2000 on. Returns `YYYY-MM-DD`."""
    if "." in text:
        parts = text.split(".")
        if [len(p) for p in parts] != [2, 2, 4] or not all(only(p, DIGITS) for p in parts):
            raise Refused("date")
        day, month, year = (int(p) for p in parts)
    else:
        parts = text.split("-")
        if [len(p) for p in parts] != [4, 2, 2] or not all(only(p, DIGITS) for p in parts):
            raise Refused("date")
        year, month, day = (int(p) for p in parts)
    if year < 2000 or not 1 <= month <= 12 or not 1 <= day <= days(year, month):
        raise Refused("date")
    return f"{year:04d}-{month:02d}-{day:02d}"


def check(fields: list[str]) -> Order:
    if len(fields) != 4:
        raise Refused("fields")
    return Order(customer(fields[0]), item(fields[1]), quantity(fields[2]), date(fields[3]))
