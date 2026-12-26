# The first 4 runs, read only for faults of the harness

26 December 2026. The hidden tests were not run on them. They were thrown away because of the fault below,
and the 96 runs that count began afresh. What was changed is in the [README](../README.md).

| Run | Dollars | Tokens read, all turns | of which cached | Written | Largest prompt, at most about | Turns | Seconds |
|---|---|---|---|---|---|---|---|
| orders A 1 | 0.0311 | 413,976 | 364,399 | 35,140 | 50,000 | 14 | 262 |
| orders B 1 | 0.0436 | 553,066 | 484,715 | 50,081 | 68,000 | 14 | 341 |
| sheet A 1 | 0.0381 | 769,779 | 714,705 | 39,840 | 55,000 | 23 | 475 |
| sheet B 1 | 0.0244 | 423,713 | 385,027 | 25,687 | 39,000 | 17 | 275 |

The size of a single prompt is not saved. The estimate is all tokens that didn't come from the cache, plus a small common start.
All four costs fit the price below 100,000 tokens ($0.20 per million written to the cache, $0.01 read from it, $0.50 for output).

## Fault: a note of the CLI breaks Python programs

The `claude` command adds a note to each agent's context: "Run any Python that reads them with `-I`". With `-I` a program can't
import the modules in its own folder, so all programs of the test crash. It was used in 3 of 4 runs (not in orders A 1).

- orders B 1 and sheet B 1 lost one command each.
- sheet A 1 compared the old with the new program on 1,200 inputs, both crashed each time, and it read "0 diffs". It noticed.
  An agent that doesn't notice has a comparison that means nothing. This hits setup A more than B, since `gate` starts the
  programs itself, so it could make B look better than it is.

`--safe-mode`, `--exclude-dynamic-system-prompt-sections` and leaving out the `CLAUDE_CODE_REMOTE*` variables don't remove the note.
With `--bare` no request was sent.

## Privacy

The CLI also puts the address of the account's owner and a link to the session that started the run into the context. Neither is in a saved file.

## Friction with the gate

- sheet B 1: 7 times `gate check`, OK at the 2nd and the 7th. After the first OK the agent added a test of its own with `gate try`. In one
  input a difference that isn't claimed hides those after it, so they came one after the other: `set`, `text`, `users`.
- sheet B 1: the condition `verb == 'get'` went from 33% to 34% of all commands, past the limit of a third, and had to be claimed again, twice.
- orders B 1: 2 times `gate check`, but 15 times `gate want`, each with a comparison of 6 s. The agent counted `words` with the verb left out.
- "such as" after a condition shows the last line of the input, not the command whose answer changed (`get H5: error: formula -> ok`).
- "In no test, so hardly compared" lists words that aren't commands (`area`, `call`, `minus`), each time.
