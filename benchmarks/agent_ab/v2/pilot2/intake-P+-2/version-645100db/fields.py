"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Splits at the commas that are not in quotes. A field that begins with `"` is in quotes:
    it ends at the closing `"`, `""` in it is one quote, and nothing but a comma may follow it."""
    fields: list[str] = []
    i, n = 0, len(line)
    while True:
        if i < n and line[i] == '"':
            text: list[str] = []
            j = i + 1
            while True:
                if j >= n:
                    raise Refused("quote")          # the closing quote is missing
                if line[j] == '"':
                    if j + 1 < n and line[j + 1] == '"':
                        text.append('"')
                        j += 2
                        continue
                    break                            # the closing quote
                text.append(line[j])
                j += 1
            j += 1
            if j < n and line[j] != ",":
                raise Refused("quote")               # something after the closing quote
            fields.append("".join(text))
            if j == n:
                return fields
            i = j + 1
        else:
            j = line.find(",", i)
            if j == -1:
                j = n
            if '"' in line[i:j]:
                raise Refused("quote")
            fields.append(line[i:j])
            if j == n:
                return fields
            i = j + 1
