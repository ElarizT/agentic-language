# pygate

You changed a Python program. pygate runs the version from git and the one in your folder on many inputs, made from the
inputs in your tests, and lists every kind of difference with a small example. You repair it, or you say that it is wanted.

Version 1, an experiment: [step 1](step1/REPORT.md) says what it finds and what it misses. It needs Python 3.13 and
nothing else, runs on Linux, and never asks a model.

```console
$ python3 -m pygate --run main.py --cases 'tests/*' --all
DIFFERENCES: 6 kinds are not claimed (4,028 inputs in 10.0 s)
Looked at by the program: standard input (varied 3,024 times); files orders/*.txt (varied 1,002 times). Never looked at: arguments, environment, clock

No claim covers these. Repair the program, or claim them:
  [...]
  f84f  line: `N N ·`, other values (file orders/*.txt)   seen 2 times
        <orders/ann.txt: 2024-01-05 1 milk>  ann,cups name0 plates,01,2024-03-01
        old: 2024-03-01 1 cups name0 plates
        new: 2024-03-01 01 cups name0 plates
  0452  line: `error: quote` -> `error: fields`   seen 191 times
        """""""""""""""""""""""""""""""""""""""",tea,2024-03-01
        old: error: quote
        new: error: fields
  [...]

Changed lines that no input reached: order.py:59
```

This is a real run on a program from the first pilot, with four of the six kinds left out. The first one here is a bug: the
file has to say `1`. The second one is wanted.

Without `--all`, the answer is short: one example for each command that answers differently, and the rest as numbers.

| Exit code | Meaning |
|---|---|
| 0 | every difference that was found is claimed, and nothing is known to be uncovered |
| 1 | a difference is not claimed |
| 2 | no such difference, but something could not be compared. **This is not a pass** |
| 3 | nothing could be tried |

## Where the inputs come from

- **Folders**: `--run main.py --cases 'tests/*'`. Each folder has the standard input in `in`, and if the program needs them
  `args`, `env` (lines `NAME=value`) and the files where it runs in `before/`.
- **pytest**: `--pytest`. It runs your tests once and writes down which scripts of the program they start, and which of its
  functions they call with plain data. What it can't write down is listed as not covered.

It varies standard input, files, arguments, environment variables and function arguments, as far as the program looks at them.

## Claims

They stand in `pygate.toml`, which can also hold `run`, `cases` and `pytest`:

```toml
[[change]]
why = "an order keeps the price that it was made with"
where = "verb == 'show' and any(w[:1] == ['item'] for w in before)"
kinds = ["5be0"]

[[faster]]
why = "no longer goes through time second by second"

[[gap]]
what = "clock"
why = "only used for the name of the log file"
```

A difference is claimed if `where` holds for it **and** its kind is listed. A condition alone claims nothing: inside of it,
pygate shows every kind that it finds, not only the first one of each input. `where` is a Python expression with `line`, `words`,
`verb`, `before` (the words of each earlier line), `old`, `new`, `where`, `files`, `argv`, `env` and `args`.

With `narrow = true` at the top of the file, kinds need to be listed only for a condition that holds for more than a third of
all commands. In step 1, narrow conditions caught the same planted bugs whether the kinds inside were read or not.

`--save tests/accepted` writes the examples of all claimed kinds as pytest tests.

## `gate`: edits by line address

A front end for agents, `python3 -m pygate.agent`. Every line has an address, its number in the old version, and keeps it when
other lines change. New lines get letters, such as `83a`. Each edit runs the tests in `tests/` and the comparison, and names
changed lines that no input reached by address too:

```console
$ gate edit <<'END'
@orders 83
            who = self.people.get(name)
            who.paid += amount(c.words[1])
            return f"owes {euros(self.owes(who))}"
END
Changed 1 place. New addresses: orders.py:83-83b
Tests: 5 of 5 pass
DIFFERENCES: 1 kind not claimed, in 1 command (1,811 inputs in 6 s)
pay: 1 kind, such as c3e5
  pay nut 2.50
  old: ok
  new: owes -2.50
```

`gate want 'CONDITION' 'WHY'` says where a difference is wanted, `gate try` shows both answers to an input, `gate check` is the
longer comparison at the end. In [a test with 96 runs](../benchmarks/agent_ab/v3/README.md)
agents with `gate` made programs at 1.54 times the cost of agents told to compare old and new themselves. They had 2 silent
bugs against 4, too few to say whether `gate` prevents any.

## What a kind is

The command that got another answer, and the form of the old and the new answer. Numbers count as `N`, names as `·`. So
`sent for 3.13` and `sent for 9.99` have the same form, and a wrong amount can hide in a kind that is claimed for a right one.

## What it can't do

- It only sees whole programs, and functions that a test calls with plain data. Methods and objects are listed as not covered.
- A made-up input may not use the network, start programs or write outside of its folder. That is refused, and listed as not covered.
- It runs both versions at the same time, so it finds nothing that depends on the date.
- It tries a few hundred to a few thousand inputs. What needs a rare one, it misses, and it can't say so.
