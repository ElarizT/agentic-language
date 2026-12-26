The program in the current directory lays out a text on a page. It reads the text from standard input and prints the page. `blocks` takes the text apart, `layout` puts the blocks on the page, `contents` answers questions about a text, and `main` reads the input. The tests in `tests/` show what it does today.

The page has to look different in some places:

- The second and all further lines of an item begin under the first word of the item, not under its mark.
- The numbers of a list are counted. The first item of a list has the number that was typed, and each further one has one more than the one before, whatever was typed. What ends a list is a block that isn't an item, an item that is less deep, or an item with `-` on the same level. Deeper items don't end it, and have lists of their own.
- The numbers of a list are as wide as the widest of them: shorter ones get spaces before them, so that all its items begin in the same column.
- A word for which a whole line isn't long enough no longer sticks out. It begins on a new line, as today, or right after the mark if it's the first word of an item. There it's cut, so that it fills each line to the end. What follows goes on after its last piece.
- In a quote, a line that has nothing after `>` ends a paragraph. On the page, a line `>` stands between two paragraphs. Several such lines count as one, and at the beginning or the end of a quote there's none.

Everything else stays as it is today, also the answers to `.contents`, `.count` and `.links`.
