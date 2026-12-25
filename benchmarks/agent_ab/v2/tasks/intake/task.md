The program in the current directory takes orders from people nobody knows. It reads them from standard input, one per line, answers each with `ok` or the reason why it is refused, and appends the good ones to a file for each customer in the folder `orders`. `fields` splits a line, `order` checks the fields, `store` writes the files, and `main` reads the input. The tests in `tests/` show what it does today.

An order is `CUSTOMER,ITEM,QUANTITY,DATE`. An item can have any characters: none of them is a reason to refuse it, and it is stored exactly as it was sent. The quantity is stored as a number, as today: `007` as `7`. Add this:

- A field can be in quotes: it begins with `"` and ends with `"`. Between them a comma is part of the text, and `""` stands for one quote. The quotes around the field don't belong to it. Every other quote is `error: quote`: in a field that doesn't begin with one, after the end of a field in quotes, or if the closing quote is missing.
- The date can also be written `DD.MM.YYYY`, always with two, two and four digits. The file has all dates as `YYYY-MM-DD`.
- An item can have at most 30 characters, otherwise it is `error: item`.

If several things are wrong, the first in this order is answered, as today: a quote, the number of fields, the customer, the item, the quantity, the date. Everything else stays as it is today.
