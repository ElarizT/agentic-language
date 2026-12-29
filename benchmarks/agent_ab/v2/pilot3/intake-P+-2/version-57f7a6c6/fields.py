"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Splits at the commas that are not in quotes.

    A field that begins with `"` is in quotes: it ends at the next `"` that is not
    doubled, a comma between the quotes is text, and `""` stands for one quote.
    Any other quote is refused.
    """
    fields: list[str] = []
    i = 0
    n = len(line)
    while True:
        if i < n and line[i] == '"':
            text: list[str] = []
            i += 1
            while True:
                if i >= n:
                    raise Refused("quote")          # the closing quote is missing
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
            if '"' in line[i:end]:
                raise Refused("quote")
            fields.append(line[i:end])
            i = end
        if i >= n:
            return fields
        i += 1                                      # the comma
