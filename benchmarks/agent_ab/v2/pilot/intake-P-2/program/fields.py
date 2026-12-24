"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """The fields of the line. A field in quotes may hold commas; `""` is one quote."""
    fields: list[str] = []
    i, n = 0, len(line)
    while True:
        if i < n and line[i] == '"':
            text: list[str] = []
            i += 1
            while True:
                if i >= n:
                    raise Refused("quote")          # no closing quote
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        text.append('"')
                        i += 2
                        continue
                    i += 1                          # the closing quote
                    if i < n and line[i] != ",":
                        raise Refused("quote")      # text after the closing quote
                    break
                text.append(line[i])
                i += 1
            fields.append("".join(text))
        else:
            end = line.find(",", i)
            if end == -1:
                end = n
            field = line[i:end]
            if '"' in field:
                raise Refused("quote")
            fields.append(field)
            i = end
        if i >= n:
            return fields
        i += 1                                      # the comma
