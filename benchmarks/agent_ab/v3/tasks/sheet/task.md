The program in the current directory is a small spreadsheet. It reads commands from standard input, one per line, and answers each. `names` knows the names of cells, `formula` reads formulas, `sheet` holds the cells and works out their values, and `main` reads the input. The tests in `tests/` show what it does today.

Some of the results have to change:

- `^` binds more strongly than a minus sign before it, so `-2^2` is -4, and it's worked out from the right: `2^3^2` is `2^(3^2)`. A minus sign can still stand after `^`, as in `2^-1`.
- In an area such as `A1:B3`, functions leave out cells that are empty or hold a text, also if the text is the result of a formula. An area with an error in it still gives this error. Everywhere else an empty cell still counts as 0, and a text is still `#value`, also as an argument of its own such as `A1` in `sum(A1,B1:B3)`.
- If nothing is left, `sum`, `count`, `min` and `max` give 0, and `avg` gives `#div`.
- In a formula, a `$` before the letter or the number of a cell keeps it as it is when the formula is copied: `$A1`, `A$1` or `$A$1`. It changes nothing else, and `text` shows the formula with it. This holds in areas, too.
- Results are still shown with two decimals, but a half is now rounded away from zero: 0.125 is shown as `0.13`, and -0.125 as `-0.13`.

Everything else stays as it is today.
