The program in the current directory keeps the balances of a club. It reads commands from standard input, one per line, and answers each. `money` reads and shows amounts, `store` reads and writes the file `book.txt`, `rules` holds the rules for interest, charges and shares, `report` prints the balances, and `main` carries out the commands. The tests in `tests/` show what it does today.

All amounts are kept in cents. From now on they have to be kept in tenths of a cent:

- An amount in the input can have up to three decimals. An amount is shown with two decimals, as today, and with a third one only if that isn't 0: `1.25`, `1.255`, `-0.001`.
- Interest and shares are now worked out to a tenth of a cent, and otherwise by the rules of today.
- Every other amount of money in the program, such as a limit or a minimum, stays the same amount of money.
- `save` writes files that begin with the line `book 2` and hold tenths of a cent. Files that begin with `book 1` hold cents, as today, and have to be read correctly, too.

Add one command:

- `export` prints a line for each balance, in the order of the book: the name, a space, and the balance in whole cents, rounded to the nearest cent, and half a cent away from zero. Then it prints `rest N`, where N is the sum of all balances minus the sum of the exported amounts, in tenths of a cent. Like `show`, it changes nothing.

Everything else stays as it is today.
