The program in the current directory merges edits of a document that several devices made offline. It reads the edits from standard input, one per line, then a line `---`, then questions, and answers each question. `edit` takes a line apart, `merge` puts the edits in order, `view` answers the questions, and `main` reads the input. The tests in `tests/` show what it does today.

It gives the right answers, but it is far too slow. Make it fast: with 200,000 edits and 100,000 questions of any kind it has to finish in 10 seconds. That holds for every input of this size that makes it print at most 1,000,000 lines.

Nothing else may change. For every input it has to print exactly what it prints today.
