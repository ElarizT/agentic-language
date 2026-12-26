The program in the current directory answers questions about tables. It reads commands from standard input, one per line, and answers each. The tables come from files in the folder `data`. `values` compares values, `table` makes new tables out of others, `files` reads and writes them, and `main` reads the input. The tests in `tests/` show what it does today.

An empty value in a table means that something isn't known. Today it's a text like any other. That has to change:

- `where` never takes a row with an empty value in the column that it looks at, whatever the operator is.
- `order` puts rows with an empty value in this column last, also with `down`, and they stay in the order that they had.
- With `down`, too, rows with the same value stay in the order that they had. Today it's turned around. `top` shows the first row of this order, or `nothing` if every row has an empty value there.
- `sum` and the sum of `group` leave empty values out; if there's nothing else, the sum is 0. A text is still `error: number`. In the first column of `group`, all empty values are one group, which comes last.
- `join` keeps the rows of the first table for which there's no row in the second one. They stand in their usual place, once, with empty values in the columns of the second table. An empty value in the common column isn't the same as any other, not even as another empty one.

Everything else stays as it is today: `print` and `save` write an empty value as nothing, and for `unique` two empty values are the same.
