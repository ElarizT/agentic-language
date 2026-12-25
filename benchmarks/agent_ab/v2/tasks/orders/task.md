The program in the current directory keeps the orders of a wholesaler. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `money` knows amounts and rebates, `goods` the items with their prices and offers, `people` the customers. `orders` holds the orders and carries out commands, `report` answers questions, and `main` reads the input. The tests in `tests/` show what it does today.

Three things have to change. First, an order can have several items:

- `order CUSTOMER ITEM QTY ITEM QTY...` orders any number of items. An item that stands there more than once counts as one with all its pieces, in the place where it stands first.
- `send N ITEM QTY` and `back N ITEM QTY` say which item it is. If the order doesn't have it, the answer is `error: item`. For an order that has only one item, `send N QTY` and `back N QTY` still do; for any other order, the answer to them is `error: item`.
- The rebate is still rounded only once, for all pieces of an order together, so that its deliveries add up to its price.
- `show` and `open` have a line for each item, in the order in which the items were ordered. In `open` it's only those of which something has still to be sent.

Second, what has been agreed stays. An order keeps the prices and the rebate that it was made with, whatever happens later. Today a new price, offer or rebate also changes the orders that were made before, and so does `drop` if an offer isn't reached any more.

Third, two customers can turn out to be the same:

- After `merge A B`, B is only another name of A, in every command. All that B has ordered and paid belongs to A, and answers name A. The rebate and the limit are those of A.
- The answer is `ok`, or `error: same` if both names already belong to the same customer.

Everything else stays as it is today.
