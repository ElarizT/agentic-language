"""Checks the fields of an order."""
from dataclasses import dataclass

from fields import Refused

LETTERS = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"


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
    """1 to 30 characters."""
    if text == "" or len(text) > 30:
        raise Refused("item")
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
    """`YYYY-MM-DD` or `DD.MM.YYYY`, a day that exists, from the year 2000 on.

    The result is always `YYYY-MM-DD`.
    """
    if "." in text:
        parts = text.split(".")
        if [len(p) for p in parts] != [2, 2, 4] or not all(only(p, DIGITS) for p in parts):
            raise Refused("date")
        day_text, month_text, year_text = parts
    else:
        parts = text.split("-")
        if [len(p) for p in parts] != [4, 2, 2] or not all(only(p, DIGITS) for p in parts):
            raise Refused("date")
        year_text, month_text, day_text = parts
    year, month, day = int(year_text), int(month_text), int(day_text)
    if year < 2000 or not 1 <= month <= 12 or not 1 <= day <= days(year, month):
        raise Refused("date")
    return f"{year_text}-{month_text}-{day_text}"


def check(fields: list[str]) -> Order:
    if len(fields) != 4:
        raise Refused("fields")
    return Order(customer(fields[0]), item(fields[1]), quantity(fields[2]), date(fields[3]))
