# Pilot 3: does `oopsie edit` close the gap in cost?

**Written before the first run.** The [results](#results) were added after it, and nothing else was changed.

In [pilot 2](PILOT2.md), a right program cost $0.155 in Oopsie (then Ratchet, through `patch`) and $0.030 in Python with agents that compare old and new. Since then Oopsie has [`show` and `edit`](../../../SPEC.md): edits by line address, never refused for what they do, and a short list of what became different. No agent has used them.

| Arm | What the agent is told |
|---|---|
| **P+** | Python; keep the old version and compare the two on random inputs. Word for word pilot 2, plus the sentence of [v3](../v3/README.md) about `python3 -I` |
| **O** | Oopsie; read the program with `oopsie show`, change it with `oopsie edit` |

The six tasks of pilot 2 with their hidden tests, 2 runs per task and arm: **24 runs** of `claude-haiku-5-5`. At most 60 turns, $0.25 and 45 minutes per run, as before. `python3 pilot3.py plan` prints the order and both prompts.

**Cost.** Expected: under $2. **The cap is $2.50**, checked before each start with $0.30 kept free for every run under way. What isn't known counts as $0.30.

**How it will be read**

| Dollars per right program, O / P+ | Meaning |
|---|---|
| at most 1.25 | The gap is closed, as far as 24 runs can tell. A larger test is worth its price |
| 1.25 to 2.5 | `edit` helps and is not enough |
| above 2.5 | `edit` didn't solve it (pilot 2: 5.2) |

- Silent bugs are reported and decide nothing: 12 runs per arm can't tell 1 from 3.
- The tasks are not new to the *tool*: its report was tried on patches and reference solutions of these six tasks. The agents have never seen them. This can favor O.
- After the first 4 runs I read the transcripts for faults of the harness. If one forces a change, all runs before it are thrown away, their cost counts towards the cap, and that is reported. Agents that struggle with Oopsie are no fault of the harness, and nothing is changed for them.

## Results

**`edit` helps and is not enough, by the table above: a right program costs 1.59 times as much in Oopsie as in Python.** In pilot 2 it was 5.2 times. All 12 Oopsie programs are right, which no setup of pilot 2 managed. Every run is in [pilot3/table.md](pilot3/table.md).

| 12 runs each | Python that compares | Oopsie with `edit` | Oopsie in pilot 2, with `patch` |
|---|---|---|---|
| Right | 11 | **12** | 9 |
| Silent bugs | 1 | **0** | 2 |
| Something old broken | 0 | 0 | 0 |
| Dollars per right program | **$0.036** | $0.058 | $0.155 |
| Turns | 14.7 | 13.3 | 22.9 |
| Tokens written | **32,131** | 45,743 | 66,001 |
| Seconds | 446 | **226** | |

- **The ratio is uncertain.** Drawing the runs again within each task gives 1.11 to 2.42 for dollars (95%). For written tokens it is 1.30 (1.08 to 1.59).
- **12 against 11 right proves nothing.** One more or less is chance.
- **Oopsie may be favored.** The report of `edit` was tried on these six tasks while it was built. The agents hadn't seen them. A fair test needs new tasks.
- **Cost: $1.10** of the $2.50. The first 4 runs showed no fault of the harness, so none was thrown away. No run ended early or lacks a count.

### Where the extra cost comes from

- **Long prompts.** Over 100,000 tokens each token costs five times as much. 3 runs of Oopsie got there (`desk` twice, `stock` once) and 1 of Python. Without that step the ratio would be 1.30.
- **Thinking.** The commands of an Oopsie agent are shorter, 11,700 characters against 17,200, and yet it writes 13,600 tokens more. What is left is thinking, whose text isn't recorded, so what it is about is not known.
- **By task**, from 0.88 (`intake`) over 1.34 (`leases`), 1.53 (`orders`), 1.65 (`desk`) and 2.04 (`holds`) to 2.66 (`stock`).

### What the transcripts show

- **`edit` was used as intended.** No program was changed in another way. Of 62 edits, 4 were not applied: unmatched braces, two edits of the same lines, or lines the agent hadn't seen yet. 25 were saved before the program compiled again, mostly because a struct or a signature had changed and its users had not. `patch` would have refused those.
- **The report caught real slips.** In `leases` 1 the agent saw that `fail a 0` had become `error: syntax`, a bug of its first edit, and repaired it in the next step. The missing count of tries in the same run was found by its own test, not by the report.
- **`show` repeats itself.** It prints a file with all that it uses. 3 runs asked for each file in turn, got about 60 KB, had it cut off by the `claude` command, and read the files again. These are the 3 runs that paid the higher price; whether this is why is not shown.
- **Python lost time to its own comparisons.** 7 of 12 Python runs had commands that ran into the limit of 2 minutes, 9 in all. No Oopsie run had one. That is a large part of the difference in seconds.

### The silent bug

`holds` P+ 1: `capture 0` or `release 0` answers `error: hold`. The task says that an ID is a number like the amounts of today, and an amount of 0 is `error: syntax`. The agent's comparison couldn't show it, because these commands are new.
