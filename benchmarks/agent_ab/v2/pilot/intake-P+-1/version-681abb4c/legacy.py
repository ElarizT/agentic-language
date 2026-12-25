"""The versions of `split`, `item` and `date` as they were before the quote, item-length and dotted-date rules. Kept for comparison in tests."""
from fields import Refused
from order import DIGITS, only


def split_old(line: str) -> list[str]:
    if '"' in line:
        raise Refused("quote")
    return line.split(",")


def item_old(text: str) -> str:
    if text == "":
        raise Refused("item")
    return text


def days(year: int, month: int) -> int:
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        return 29 if leap else 28
    return 30 if month in (4, 6, 9, 11) else 31


def date_old(text: str) -> str:
    parts = text.split("-")
    if [len(p) for p in parts] != [4, 2, 2] or not all(only(p, DIGITS) for p in parts):
        raise Refused("date")
    year, month, day = (int(p) for p in parts)
    if year < 2000 or not 1 <= month <= 12 or not 1 <= day <= days(year, month):
        raise Refused("date")
    return text
