"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Splits at the commas. A field in quotes may contain commas, and `""` is one quote."""
    fields: list[str] = []
    i, n = 0, len(line)
    while True:
        if i < n and line[i] == '"':
            i += 1
            text: list[str] = []
            while True:
                if i >= n:
                    raise Refused("quote")          # closing quote missing
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        text.append('"')
                        i += 2
                        continue
                    i += 1                          # the closing quote
                    break
                text.append(line[i])
                i += 1
            if i < n and line[i] != ",":
                raise Refused("quote")              # text after the closing quote
            fields.append("".join(text))
        else:
            end = line.find(",", i)
            if end == -1:
                end = n
            text_plain = line[i:end]
            if '"' in text_plain:
                raise Refused("quote")
            fields.append(text_plain)
            i = end
        if i >= n:
            return fields
        i += 1                                      # skip the comma
