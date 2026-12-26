"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def skip(line: str, i: int) -> int:
    """Where the spaces end that begin here."""
    while line[i:i + 1] == " ":
        i += 1
    return i


def split(line: str) -> list[str]:
    """Fields are parted by commas. In quotes a comma is text, and `""` is one quote. Spaces around a field, or
    around its quotes, don't belong to it."""
    out, i = [], 0
    while True:
        i = skip(line, i)
        field = ""
        if line[i:i + 1] == '"':
            i += 1
            while True:
                end = line.find('"', i)
                if end < 0:
                    raise Refused("quote")
                field += line[i:end]
                i = end + 1
                if line[i:i + 1] != '"':
                    break
                field += '"'
                i += 1
            i = skip(line, i)
            if line[i:i + 1] not in ("", ","):
                raise Refused("quote")
        else:
            end = line.find(",", i)
            field = line[i:] if end < 0 else line[i:end]
            if '"' in field:
                raise Refused("quote")
            i += len(field)
            field = field.rstrip(" ")
        out.append(field)
        if i >= len(line):
            return out
        i += 1
