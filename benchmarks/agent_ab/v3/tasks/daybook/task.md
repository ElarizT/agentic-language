The program in the current directory takes orders from people nobody knows. It reads them from standard input, one per line, answers each with `ok` or the reason why it is refused, and stores the good ones in a file for each customer in the folder `orders`. `fields` splits a line, `order` checks the fields, `store` writes the files, and `main` reads the input. The tests in `tests/` show what it does today.

The way in which orders are read and stored has to change:

- Spaces around a field don't belong to it, and neither do spaces around the quotes of a field in quotes. Spaces between the quotes do belong to it. Only the space character counts.
- A new order isn't always the last line of the file any more: its line goes before the first line with a later date, and to the end only if there is none.
- If the file already has a line with the same date and exactly the same item, there is no new line. The quantity is added to the first such line, which stays where it is, and the answer is `ok, now N` with the new quantity. If it would be more than 999, the answer is `error: quantity`, and nothing is stored. An order that is added to a line counts as stored.

The files that are there can have their lines in any order, and the same item more than once: that's how they were written up to now. Apart from what is said here, they stay as they are, byte for byte. Everything else stays as it is today, also what an item can have in it and which error comes first if there are several.
