The program in the current directory keeps the orders of a wholesaler. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `money` knows amounts and rebates, `goods` the items with their prices and offers, `people` the customers. `orders` holds the orders and carries out commands, `report` answers questions, and `main` reads the input. The tests in `tests/` show what it does today.

Some of this has to change:

- The rebate is no longer rounded once for all pieces of an order, but once for all pieces of each item of the order. So the deliveries of an item add up to its price, and the price of an order is the sum of its items.
- `send` is refused with `error: limit` if the customer has a limit and would then owe more than it. What a customer owes is the amount that `account` shows as `owes`. Every other reason to refuse comes first. `order` still looks at the limit in the way it does today.
- `open` leaves out the orders of customers who owe more than their limit.
- `drop N ITEM` drops only this item, and answers as `drop N` does. If the order doesn't have it, the answer is `error: item`. If nothing of it has still to be sent, it is `error: sent`.
- `pay` answers with what the customer owes now, for example `owes 12.50`. If the customer has paid too much, that is below zero, as in `account`.

Everything else stays as it is today.
