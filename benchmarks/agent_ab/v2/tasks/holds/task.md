The program in the current directory keeps accounts. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `ledger` holds the accounts and carries out commands, `report` prints them, and `main` reads the input and runs batches. The tests in `tests/` show what it does today.

Add reservations of money:

- `time T` sets the clock to the whole number T and answers `ok`. The clock starts at 0 and never goes back: a T below the current time answers `error: time`.
- `hold NAME N UNTIL` reserves the amount N of an account until the time UNTIL, and answers `hold ID`. The first hold ever made has the ID 1, the next one 2, and so on. If UNTIL is not later than the clock, the answer is `error: time`; otherwise, if N is more than the free money of the account, it is `error: funds`. If there is no such account, it is `error: account`, as in the other commands.
- A hold is live from then on until it is captured, released, or the clock reaches UNTIL. The free money of an account is its balance minus its live holds. `transfer` can only take free money, too; otherwise it answers `error: funds`.
- `capture ID` takes the amount of a hold off the balance and ends the hold. `release ID` ends the hold without taking anything. Both answer `ok`, or `error: hold` if there is no live hold with this ID.
- An account with live holds can't be closed. The answer is then `error: holds`, not `error: funds`.
- `table` prints one line for each account, in the order in which they were opened: the name, filled up with spaces to as many characters as the longest name has; a space; the balance; a space; the free money.

N and ID are numbers like the amounts of today. So are T and UNTIL, except that they can be 0. All the new commands can be used in a batch, except `table`, which is unknown there like `show`. A batch that fails leaves no trace: everything is as if the batch had never been there.

Everything else stays as it is today.
