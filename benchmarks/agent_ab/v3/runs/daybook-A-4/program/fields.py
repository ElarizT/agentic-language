"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Fields are parted by commas. In quotes a comma is text, and `""` is one quote.
    Spaces around a field, or around the quotes of a quoted field, are not part of it."""
    out, i = [], 0
    while True:
        # skip the spaces before the field
        while line[i:i + 1] == " ":
            i += 1
        if line[i:i + 1] == '"':
            i += 1
            field = ""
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
            # skip the spaces after the closing quote
            while line[i:i + 1] == " ":
                i += 1
            if line[i:i + 1] not in ("", ","):
                raise Refused("quote")
        else:
            end = line.find(",", i)
            raw = line[i:] if end < 0 else line[i:end]
            if '"' in raw:
                raise Refused("quote")
            field = raw.strip(" ")
            i += len(raw)
        out.append(field)
        if i >= len(line):
            return out
        i += 1
