The program in the current directory keeps the stock of a shop. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `lots` holds the pieces of one item, `shop` holds the items, sales and buyers and carries out commands, `report` answers questions, and `main` reads the input. The tests in `tests/` show what it does today.

Every purchase, sale, return and loss is an entry with a number. People make mistakes, so add a command that takes an entry back:

- `cancel N` cancels the entry N and answers `ok`. Afterwards everything is as if this entry had never been made. Only its number stays used: the other entries keep theirs, and so does the next one.
- What was refused stays refused, even if it would have been possible without the entry.
- If a later `sell`, `back`, `lose` or `min` would not have been possible without the entry, the answer is `error: needed`, and nothing changes.
- If there's no entry N, or it has been cancelled already, the answer is `error: entry`. N is a number like that of `sale`.
- It has to be fast: 20,000 entries of 1,000 items, followed by 20,000 times `cancel`, have to be answered in 10 seconds.

Everything else stays as it is today.
