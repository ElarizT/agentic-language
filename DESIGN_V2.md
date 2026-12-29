# Oopsie v2: a design

A draft. Part of sections 1 and 2 has been built into Oopsie since: `show`, `edit`, `diff` and `accept`. The rest has not: no new notation, no core of 400 tokens. Agents have used `show` and `edit` in [pilot 3](benchmarks/agent_ab/v2/PILOT3.md), and nothing else of it. The goal: an agent makes fewer silent mistakes than in Python, Rust or C++, at a lower cost.

- **A dense notation, a small spec and fewer turns are not enough.** Together they save about 10% of what a Python agent costs. Two thirds of the cost is thinking.
- **Comparing old and new is not enough either.** Python agents that do it already broke nothing old in pilot 2 (0 of 12 runs). Their one silent bug was in *new* behavior, and our Python gate doesn't show it.
- So v2 has to make agents **think less** and **find mistakes in what is new**. Nothing measured so far shows that it would. **Both can be tested on Python first, for $3 to $5 and without a compiler. I would do that before writing one.**

## Where the money goes

One run of P+ (Python, compares with the old version) cost $0.0279 on average in [pilot 2](benchmarks/agent_ab/v2/PILOT2.md):

| | Tokens | Share of the cost |
|---|---|---|
| Thinking | 26,170 | **66%** |
| Program text | 2,160 | 5% |
| Own tests and comparing | 1,790 | 5% |
| Other commands and messages | 1,300 | 3% |
| Prompt and answers of tools | 9,380 | 7% |
| Reading all of it again, 13.5 turns | 398,890, from the cache | 14% |

What each idea saves on that, if thinking stays the same:

| Idea | Measured | Saves at most |
|---|---|---|
| Send only the changed lines | 1,000 tokens instead of 2,160 | 3% |
| Write no comparison by hand | 760 tokens for tests, as in plain Python, instead of 1,790 | 3% |
| 9 turns instead of 13.5 (a guess) | each turn reads 29,500 tokens again | 5% |
| Core spec of 400 tokens instead of 2,900 | v1 paid $0.0011 per run for its spec | nothing against Python, 1% of v1 |
| **All of them** | | **about 10%** |

**To be 20% cheaper than Python, v2 also needs about 15% less thinking.** Oopsie v1 needed more than twice as much.

Thinking is what is left after everything visible. Tokens are counted with a public tokenizer, not Claude's own, so the ratios are safer than the numbers. [`spent.py`](benchmarks/agent_ab/v2/spent.py) prints both this and the next table.

## 1. One form for the program, edits by address

**The program is stored as a tree, but the agent reads and writes lines.** Written out, the tree is the least dense form of all. The same six programs:

| Notation | Tokens, Python source = 1 |
|---|---|
| Tree as JSON | 5.66 |
| Tree as S-expressions | 2.22 |
| Oopsie v1 | 1.37 |
| Python source | 1 |
| **Python without comments, with line numbers** | **0.95** |

Tokenizers and models are made for text like Python. So v2 looks like typed Python, and saves on edits instead of on symbols:

```
$ rt show number
fn number(text: str) -> int !:
1   if not text.isdigit(): fail "syntax"
2   return int(text)

$ rt edit <<END
number.1: if len(text) != 1 or text not in "123456789": fail "syntax"
END
```

- **One stored form.** The tool fixes order, spacing and spelling. Common variants such as `x = x + 1` are accepted and stored in the standard form.
- **An address is a function and a line.** It means the version that the agent saw last. If that line has changed since, the reply shows the new one. v1 wanted a hash instead, and agents forgot it.
- **For people,** `rt print` writes plain, typed Python with the comments, which are kept beside the tree. That file runs in CPython. So the language can be tested by running both: the answers must be the same.

## 2. Look first, claim second, at every version

`rt edit` changes a draft. Its reply already holds the comparison with the last sealed version, so looking costs no turn. This is a mock-up of the reply to the edit above, a real bug of two agents in pilot 2:

```
draft of v8: compiles, 5 of 5 tests pass
k1  done: `error: lease` -> `error: syntax`   by number.1
    4 done ann 123456789
    old: error: lease
    new: error: syntax
```

A difference never blocks an edit, only `rt seal`. v1 refused 61 of 85 patches, 27 of them without need.

| [Step 1](pygate/step1/REPORT.md) of the Python gate | In v2 |
|---|---|
| Kinds of difference, each with its smallest example: no false alarm on 26 correct programs | the same |
| **Narrow conditions catch 334 of 349 planted bugs, whether the kinds inside are read or not.** One claim for everything: 301 | a claim is a condition. Its kinds have to be listed only if it covers over a third of all commands (the limit is a guess). In `orders` that leaves 6 to 12 to read instead of 35 to 40, in 19 of 20 runs |
| A wide condition hid 4 bugs that looked like a wanted difference | a kind also contains the edit that causes it, found by running the draft without that edit |
| 10 bugs were missed because they need a rare value, such as month 12 | the compiler knows every comparison, and makes inputs for both sides and the limit itself |
| Gaps are found while running, and are never a pass | outside data comes only through six functions, so gaps are known when compiling. `rt seal` refuses them |

**For new behavior: predict first, then look.** There is no old answer to compare with. In pilot 2, one Python program had such a bug, and in 10 runs of the gate no example gave it away. So `rt try` picks inputs that mix new commands with old state, and shows them *without* the program's answers. The agent writes down what the task asks for, and then sees where its program disagrees. This finds slips, not misread tasks. It is untested, and it costs thinking.

## 3. A core of 400 tokens

This is all that an agent gets at the start: 378 tokens. v1 has grown to 1,601 words, about 2,900 tokens.

```
Oopsie: a line gives the answer it gives in Python, or an error.

types  int float bool str [T] {K: V} T?
       rec Item(name: str, qty: int)      enum Cmd: Add(str, int) | Quit
fn take(mut shop: Shop, who: str) -> int !:
    n = shop.stock[who] else fail "unknown"
    pay(mut shop, n)!
    match cmd:
        Add(name, k): ...
        Quit: ...
mut: the function may change it. !: it may fail; `f()!` passes that on, `f() else x` handles it, also for a missing key or none.
No aliases: write copy(xs). Only lines() args() env(NAME) file(PATH) now() random() reach outside.

rt show [take shop]    lines with their addresses
rt edit <<END          all of it or nothing
take.2: NEW LINES      replaces line 2 and its block
take.2-4:              removes
take.2+ NEW LINES      adds after
fn new(...): ...       a whole function
END
The reply: errors with their fix, failed tests, and each kind of difference to the sealed version, with an id, the edit that causes it and a small input. Differences never block an edit. Repair them, or claim the wanted ones:
rt want where 'cmd == "show" and seen("order")' why "orders keep their price"
                       over a third of all commands: list the ids too
rt try                 inputs that use what is new; write the answers the task asks for, then see where yours differ
rt seal                the next version, once every difference is claimed and nothing is left uncovered
rt why CODE            more about a message
```

**What makes this possible: a line gives the answer that it gives in Python, or an error.** An error can explain itself, a different answer can't. All four silent bugs of Oopsie in pilot 1 came from one such difference: `len` counted bytes.

| A rule that ... | is delivered like this |
|---|---|
| can be repaired without a decision | the tool repairs it and says so in one line. No turn is lost |
| needs a decision, and is rarely met | the message holds the rule, the place and a repair to send back, in at most 60 tokens |
| costs a turn in more than 2% of the runs | it belongs in the core |
| neither the compiler nor the running program can notice | it may not exist |

**Late delivery is not free.** A lost turn costs about $0.0019, 100 tokens of core about $0.00003 per run. That is where the 2% come from.

**Agents hardly tripped over the language.** Of the 61 refused patches in pilot 2, *one* broke a rule of it. 7 forgot a caller or a field, 16 broke the patch format, 37 were about claims and crashes. So it is mainly the format that has to get simpler.

## 4. The benchmark that decides

**The claim: on changes to existing programs, v2 beats the best Python setup in silent bugs, dollars and tokens.** A tie is a loss.

| Arm | |
|---|---|
| **A** | Python, told to compare with the old version (P+ of pilot 2) |
| **B** | Python with pygate, edits by address and "predict first": every idea here that needs no language |
| **C** | Oopsie v2 |

Without B, a win of C could be the gate's and not the language's.

| Step | Agent runs | Stop if |
|---|---|---|
| **0. On paper.** The six old programs written in v2 by hand; pygate names the edit behind each kind | none | they need rules that don't fit into 400 tokens, or the 4 hidden bugs stay hidden |
| **1. The ideas on Python.** A against B, 12 tasks, 4 runs each | 96, $3 to $5 | B is not at least 10% cheaper than A. Then the ideas don't reduce thinking, and a new language is unlikely to |
| **2. Can v2 be learned?** A small compiler, 3 easy tasks | 12, under $1 | C needs over 1.3 times the tokens of B |
| **3. The decision.** A, B and C, 24 tasks, 6 runs each | 432, $12 to $21, hard stop $25 | |

**Step 1 has run, and the result is NO-GO**: B cost 1.54 times as much as A per right program, so steps 2 and 3 are not done. See [benchmarks/agent_ab/v3](benchmarks/agent_ab/v3/README.md). It left out "predict first". Its rule is stricter than the one here, and is the one that counts.

**v2 wins only if all four hold in step 3**, each against the better of A and B:

1. At most half as many silent bugs, p < 0.05 (test within tasks)
2. At most 0.8 times the dollars per right program, with the 95% interval below 1
3. At most 0.8 times the tokens per right program, in the same way
4. At least as many right programs

**Otherwise it has lost:** work on the language ends, and pygate for Python is what remains.

- **Tasks:** changes to programs of 250 to 500 lines. Half of the hidden tests are about what must stay, a third about new and old together. Somebody other than the author of v2 writes or reviews them, and they are fixed before the compiler is.
- **They must be hard.** A task stays if A fails silently in 1 or 2 of 4 separate trial runs. That takes about 160 more runs, $5 to $8. With silent bugs in 25% of the runs of A, step 3 sees a drop to 10% with a chance of 93%, and to 12.5% with 82%. With the 8% of pilot 2, a drop to 4% would be seen only 22% of the time.
- **The same for all:** model (`claude-haiku-5-5`), task text and number of turns. Failed runs count in the cost.
- **Dollars** are based on the $0.028 of a P+ run in pilot 2, and up to 1.7 times that for harder tasks. What C costs is not known.

**Rust and C++:** no agent has written either in this project. If v2 wins step 3, two more arms on the same tasks can test that claim. Until then, nobody should make it.

## What I expect

**On today's evidence, I expect v2 not to win.** Cost depends on thinking, where v1 went the wrong way. Silent bugs depend on "predict first", which nobody has tried. If B turns out as good as C, the result is a good tool for Python, so step 1 is worth its money in either case.

The author of v1 also wrote this design. That is why the limits stand here before there is anything to measure.
