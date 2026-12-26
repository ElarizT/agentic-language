The program in the current directory keeps accounts. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `ledger` holds the accounts and the holds on their money and carries out commands, `report` prints them, and `main` reads the input and runs batches. The tests in `tests/` show what it does today.

Some of this has to change:

- `credit NAME N` lets the balance of an account go down to N below zero, and answers `ok`. N is a number like that of `time`, and without this command it is 0. The free money of an account is now its balance and its credit together, minus its live holds. If the free money would be below 0 with the new credit, the answer is `error: funds`, and the credit stays as it was.
- A `transfer` to another account now has a fee, which the source pays on top: 1 for each 100 that are begun, so 1 for an amount of 100 and 2 for 101. The fee goes to nobody. If the free money isn't enough for the amount and the fee, the answer is `error: funds`. A transfer to the same account has no fee.
- `capture ID N` takes only the amount N of a hold. The rest of the hold stays live, with the same ID and until the same time; if nothing is left, the hold ends. If N is more than what is left of the hold, the answer is `error: funds`. `capture ID` takes all that is left, as today.
- `show` prints the accounts with a balance below 0 first and then the others, both in the order in which they were opened. `table` stays in the order in which they were opened.

The new forms can be used in a batch, too. Everything else stays as it is today.
