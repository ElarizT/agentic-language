"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Fields are parted by commas. In quotes a comma is text, and `""` is one quote.
    Spaces (only the space character) around a field, or around its quotes, are not part of it."""
    out, i = [], 0
    while True:
        field = ""
        j = i
        while line[j:j + 1] == " ":
            j += 1
        if line[j:j + 1] == '"':
            i = j + 1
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
            while line[i:i + 1] == " ":
                i += 1
            if line[i:i + 1] not in ("", ","):
                raise Refused("quote")
        else:
            end = line.find(",", i)
            raw = line[i:] if end < 0 else line[i:end]
            field = raw.strip(" ")
            if '"' in field:
                raise Refused("quote")
            i += len(raw)
        out.append(field)
        if i >= len(line):
            return out
        i += 1
