The program in the current directory keeps the stock of a shop. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `lots` holds the pieces of one item, `shop` holds the items, sales and buyers and carries out commands, `report` answers questions, and `main` reads the input. The tests in `tests/` show what it does today.

Some commands have to work in another way:

- `lose` takes the pieces from the newest lots first. `sell` still takes them from the oldest.
- Pieces that come back with `back` don't go into their old lots any more. They become new lots, the newest that there are, with the number of this entry. It's one lot for each lot that they were taken from, with the same cost, in the order in which the pieces come back. That's as today: those that were taken last come back first.
- `sell` is refused with `error: loss` if the pieces cost more than the buyer pays for them. Only for a price of 0 it isn't: that's a present. If there aren't enough pieces, the answer is still `error: stock`.
- An item of which no piece is left is always short, even if its minimum is 0.
- `top` shows only items with a profit above 0. If there's none, the answer is `nothing`.

What is refused changes nothing and uses up no number. Everything else stays as it is today.
