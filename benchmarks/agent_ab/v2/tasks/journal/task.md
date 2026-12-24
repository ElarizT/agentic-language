The program in the current directory keeps values under keys. It reads commands from standard input, one per line, and answers each. `change` reads and writes one line of the file `data.log`, `log` reads and appends whole batches, `state` holds the values, and `main` carries out the commands. The tests in `tests/` show what it does today.

The program can be killed at any moment, also in the middle of writing. The file `data.log` can then end after any byte of what was being written, and today the program answers `error: damaged` when it is started again. Add recovery:

- A line is only complete with its line end, and a batch is only complete with its complete `commit` line.
- If the file ends with an incomplete batch, the program goes on from the state after the last complete batch. Before anything else it cuts the incomplete batch off the file and prints `recovered N`, where N is the number of complete batches in the file.
- The incomplete batch can hold any number of complete lines, which have to be right, and after them one incomplete line, which can be anything. A file that is wrong in any other way is still answered with `error: damaged`, and it isn't changed.
- After a recovery everything works as if the killed program had never begun the incomplete batch. The program can be killed again at any later time.

You can assume that the program isn't killed while it recovers. Complete files stay as they are, byte for byte, and everything else stays as it is today.
