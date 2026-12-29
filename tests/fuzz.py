#!/usr/bin/env python3
"""Random programs: the interpreter, native code and sanitized native code must agree.

usage: tests/fuzz.py [--n 40] [--seed 0] [--jobs 4] [--undo] [--bin target/release/oopsie]
--undo makes programs full of `attempt`: lists, texts and maps change before something fails.
A failing program is kept and its path printed. Needs gcc for the sanitizer build.
"""
import argparse, concurrent.futures as cf, os, random, subprocess, sys, tempfile

INT, STR, BOOL = "int", "str", "bool"
TYPES = [INT, STR, BOOL, "[int]", "[str]", "[[int]]", "{str: int}", "{int: [str]}", "P", "[P]", "E", "[E]", "int?", "str?", "P?", "N"]
HEAD = """struct P { a: int, s: str, xs: [int] }
struct N { v: str, next: N?, ps: [P] }
enum E { EA, EB(int), EC(str, [int]), ED(E, E) }
fn pkey(p: P) -> str { return p.s }
fn ekey(e: E) -> int { return len(to_str(e)) }
"""

class Gen:
    def __init__(self, seed, undo=False):
        self.r = random.Random(seed)
        self.undo = undo
        self.n = 0
        self.fns = []  # (name, [(type, mut)], ret, fails)

    def name(self):
        self.n += 1
        return f"v{self.n}"

    def pick(self, *a):
        return self.r.choice(a)

    def vars(self, env, t, mut=False):
        return [n for n, (u, m) in env.items() if u == t and (m or not mut)]

    # An expression of type t; `can` allows calls that fail.
    def e(self, env, t, d, can=False):
        r = self.r
        vs = self.vars(env, t)
        if vs and r.random() < (0.45 if d > 0 else 0.8):
            return r.choice(vs)
        if d > 0 and r.random() < 0.15:
            return f"(if {self.e(env, BOOL, d - 1, can)} {{ {self.e(env, t, d - 1, can)} }} else {{ {self.e(env, t, d - 1, can)} }})"
        if d > 0 and r.random() < 0.08 and t in (INT, STR, "P"):
            return f"({self.e(env, t + '?', d - 1, can)} ?? {self.e(env, t, d - 1, can)})"
        if d > 0 and r.random() < 0.08:
            x = self.name()
            y = self.name()
            f = lambda extra: self.e({**env, **{k: (u, False) for k, u in extra.items()}}, t, d - 1, can)
            return f"match {self.e(env, 'E', d - 1, can)} {{ EB({x}) => {f({x: INT})}, EC({y}, _) => {f({y: STR})}, _ => {f({})} }}"
        if d > 0:
            fs = [f for f in self.fns if f[2] == t and not any(m for _, m in f[1]) and (can or not f[3])]
            if fs and r.random() < 0.3:
                f = r.choice(fs)
                return f"{f[0]}({', '.join(self.e(env, u, d - 1, can) for u, _ in f[1])})" + ("?" if f[3] else "")
        E = lambda t: self.e(env, t, d - 1, can)
        texts = self.vars(env, STR)
        if d > 0 and texts and t in (INT, STR) and r.random() < 0.15:
            # Positions in text, always in range.
            s = r.choice(texts)
            at = f"abs({E(INT)} % (len({s}) + 1))"
            return {
                INT: self.pick(f"(if {s} == \"\" {{ {E(INT)} }} else {{ code({s}, abs({E(INT)} % len({s}))) }})", f"byte_len({s})", f"(index_of({s}, {E(STR)}) ?? {E(INT)})", at),
                STR: self.pick(f"slice({s}, {at}, len({s}))", f"slice({s}, 0, {at})", f"chr(if {s} == \"\" {{ 233 }} else {{ code({s}, 0) }})", f"to_str([{s}])", f"byte_slice({s}, 0, byte_len({s}) / 2)"),
            }[t]
        if d <= 0:
            return {
                INT: str(r.randint(-3, 9)), STR: self.pick('""', '"a"', '"bc"', '"xyz"', '"é"', '"→b\\xc3"', '"\\xa9z"'), BOOL: self.pick("true", "false"),
                "[int]": self.pick("[1, 2]", "[3]", "fill(3, 7)"), "[str]": self.pick('["q", "r"]', '["s"]'), "[[int]]": self.pick("[[1], [2, 3]]", "[[4]]"),
                "{str: int}": self.pick('{"k": 1}', '{"a": 2, "b": 3}'), "{int: [str]}": self.pick('{1: ["o"]}', '{2: ["t", "u"], 3: ["w"]}'),
                "P": f'P {{ a: {r.randint(0, 9)}, s: "p{r.randint(0, 9)}", xs: [{r.randint(0, 9)}] }}', "[P]": '[P { a: 1, s: "z", xs: [1] }]',
                "E": self.pick("EA", "EB(4)", 'EC("e", [5])', 'ED(EA, EC("f", [6, 7]))'), "[E]": '[EA, EC("g", [8])]',
                "int?": f"some({r.randint(0, 9)})", "str?": 'some("o")', "P?": 'some(P { a: 0, s: "n", xs: [2] })',
                "N": 'N { v: "leaf", next: none, ps: [] }',
            }[t]
        return r.choice({
            INT: [lambda: f"wrap_add({E(INT)}, {E(INT)})", lambda: f"wrap_mul({E(INT)}, {E(INT)})", lambda: f"len({E(self.pick(STR, '[int]', '[[int]]', '{str: int}', '[P]'))})",
                  lambda: f"min({E(INT)}, {E(INT)})", lambda: f"(get({E('{str: int}')}, {E(STR)}) ?? {E(INT)})", lambda: f"({E(INT)} % 7)",
                  lambda: f"(index_of({E('[int]')}, {E(INT)}) ?? {E(INT)})", lambda: f"len(keys({E('{int: [str]}')}))", lambda: f"(checked_add({E(INT)}, {E(INT)}) ?? 5)"],
            STR: [lambda: f"({E(STR)} + {E(STR)})", lambda: f'f"{{{E(INT)}}}-{{{E(STR)}}}"', lambda: f"to_str({E(self.pick('[int]', 'P', 'E', 'int?'))})", lambda: f"upper({E(STR)})",
                  lambda: f'join({E("[str]")}, "/")', lambda: f"slice({E(STR)}, 0, 0)", lambda: f'replace({E(STR)}, "a", "bb")', lambda: f"trim({E(STR)})"],
            BOOL: [lambda: f"({E(INT)} < {E(INT)})", lambda: (lambda t: f"({E(t)} == {E(t)})")(self.pick(*TYPES)), lambda: f"!{E(BOOL)}", lambda: f"({E(BOOL)} && {E(BOOL)})",
                   lambda: f"({E(BOOL)} || {E(BOOL)})", lambda: f"contains({E('[str]')}, {E(STR)})", lambda: f"is_some({E('P?')})", lambda: f"({E(STR)} < {E(STR)})"],
            "[int]": [lambda: f"[{E(INT)}, {E(INT)}]", lambda: f"({E('[int]')} + {E('[int]')})", lambda: f"values({E('{str: int}')})", lambda: f"slice({E('[int]')}, 0, 0)", lambda: f"fill(2, {E(INT)})"],
            "[str]": [lambda: f"[{E(STR)}]", lambda: f'split({E(STR)}, {self.pick(chr(34) + "b" + chr(34), chr(34) * 2)})', lambda: f"keys({E('{str: int}')})", lambda: f"(get({E('{int: [str]}')}, {E(INT)}) ?? {E('[str]')})"],
            "[[int]]": [lambda: f"[{E('[int]')}, {E('[int]')}]", lambda: f"fill(2, {E('[int]')})"],
            "{str: int}": [lambda: f"{{{E(STR)}: {E(INT)}, {E(STR)}: {E(INT)}}}"],
            "{int: [str]}": [lambda: f"{{{E(INT)}: {E('[str]')}}}"],
            "P": [lambda: f"P {{ a: {E(INT)}, s: {E(STR)}, xs: {E('[int]')} }}"],
            "[P]": [lambda: f"[{E('P')}, {E('P')}]", lambda: f"fill(2, {E('P')})"],
            "E": [lambda: f"EB({E(INT)})", lambda: f"EC({E(STR)}, {E('[int]')})", lambda: f"ED({E('E')}, {E('E')})"],
            "[E]": [lambda: f"[{E('E')}, {E('E')}]"],
            "int?": [lambda: f"some({E(INT)})", lambda: f"parse_int({E(STR)})", lambda: f"get({E('{str: int}')}, {E(STR)})"],
            "str?": [lambda: f"some({E(STR)})"],
            "P?": [lambda: f"some({E('P')})"],
            "N": [lambda: f"N {{ v: {E(STR)}, next: some({E('N')}), ps: {E('[P]')} }}", lambda: f"N {{ v: {E(STR)}, next: none, ps: {E('[P]')} }}"],
        }[t])()

    def block(self, env, d, ctx, n=None):
        env = dict(env)
        out = []
        for _ in range(n or self.r.randint(1, 4)):
            out += self.s(env, d, ctx)
        # Now and then leave early.
        if self.r.random() < 0.18 and ctx["depth"]:
            k = self.r.random()
            if ctx["loop"] and k < 0.5:
                out.append(self.pick("break", "continue"))
            elif ctx["fails"] and k < 0.75:
                out.append(f"fail {self.e(env, STR, 1)}")
            else:
                out.append(f"return {self.e(env, ctx['ret'], 1, ctx['fails'])}")
        return out

    def nest(self, env, d, ctx, **kw):
        b = self.block(env, d - 1, {**ctx, "depth": ctx["depth"] + 1, **kw})
        return ["  " + l for l in b]

    # Something fails after variables have changed; then they must be as before.
    def attempt(self, env, d, ctx):
        r, x = self.r, self.name()
        muts = [n for n, (_, m) in env.items() if m]
        def leaves(b):
            return b and b[-1].strip().startswith(("return", "break", "continue", "fail"))
        body, els = self.nest(env, d, ctx, fails=True), self.nest({**env, x: (STR, False)}, d, ctx)
        # What follows has to be reachable.
        if leaves(body):
            body.pop()
        if leaves(els):
            els.pop()
        if r.random() < 0.6:
            body += [f"  if {self.e(env, BOOL, 1)} {{ fail {self.e(env, STR, 1)} }}"]
        out = ["attempt {", *body, f"}} else {x} {{", f"  print({x})", *els, "}"]
        if r.random() < 0.5:
            out = [f"for {self.name()} in 0..{r.randint(2, 3)} {{", *("  " + l for l in out), "}"]
        return out + [f"print({n})" for n in muts]

    # Statements after which a variable only has more at its end.
    def grow(self, env, n, t, can):
        W = lambda t: self.e({a: b for a, b in env.items() if a != n}, t, 1, can)
        el = {"[int]": INT, "[str]": STR, "[[int]]": "[int]", "[P]": "P", "[E]": "E"}.get(t)
        return {STR: [f"{n} += {W(STR)}"], "P": [f"push(mut {n}.xs, {W(INT)})", f"{n}.s += {W(STR)}", f"{n}.a = {W(INT)}", f"{n}.xs += {W('[int]')}"],
                "N": [f"{n}.v += {W(STR)}", f"push(mut {n}.ps, {W('P')})"]}.get(t, [f"push(mut {n}, {W(el)})", f"{n} += {W(t)}"] if el else [])

    def s(self, env, d, ctx):
        r = self.r
        can = ctx["fails"]
        E = lambda t, d=2: self.e(env, t, d, can)
        muts = [(n, t) for n, (t, m) in env.items() if m]
        if self.undo and muts:
            if d > 0 and r.random() < 0.25:
                return self.attempt(env, d, ctx)
            more = self.grow(env, *r.choice(muts), can)
            if more and r.random() < 0.6:
                return [r.choice(more)]
        k = r.random()
        if k < 0.25 or not muts:
            t, n = r.choice(TYPES), self.name()
            v = E(t)
            env[n] = (t, r.random() < 0.75)
            return [f"{'var' if env[n][1] else 'let'} {n}: {t} = {v}"]
        n, t = r.choice(muts)
        without = {a: b for a, b in env.items() if a != n}
        W = lambda t, d=1: self.e(without, t, d, can)
        if k < 0.60:
            el = {"[int]": INT, "[str]": STR, "[[int]]": "[int]", "[P]": "P", "[E]": "E"}.get(t)
            if el:
                x = self.name()
                pos = f"let {x} = abs({E(INT, 1)} % len({n}))"
                inside = {
                    "[int]": [f"{n}[{x}] = {W(INT)}", f"{n}[{x}] -= {n}[{x}] / 2"], "[str]": [f"{n}[{x}] += {W(STR)}"],
                    "[[int]]": [f"push(mut {n}[{x}], {W(INT)})", f"{n}[{x}] = {W('[int]')}", f"reverse(mut {n}[{x}])"],
                    "[P]": [f"{n}[{x}].a = {W(INT)}", f"{n}[{x}].s += {W(STR)}", f"push(mut {n}[{x}].xs, {W(INT)})", f"sort_by(mut {n}, pkey)"],
                    "[E]": [f"{n}[{x}] = {W('E')}", f"sort_by(mut {n}, ekey)"],
                }[t] + [f"{n}[{x}] = {W(el)}", f"swap(mut {n}, {x}, 0)", f"insert(mut {n}, {x}, {W(el)})", f"let {self.name()} = remove_at(mut {n}, {x})"]
                y = self.name()
                return r.choice([
                    [f"push(mut {n}, {W(el)})"],
                    [f"{n} += {E(t)}"],
                    [f"let {y} = pop(mut {n})", f"print({y})"],
                    [f"if len({n}) > 0 {{", f"  {pos}", f"  {r.choice(inside)}", "}"],
                    [f"if len({n}) > 0 {{", f"  {pos}", f"  {r.choice(inside)}", "}"],
                ])
            return r.choice({
                INT: [[f"{n} = {E(INT)}"], [f"{n} = {n} % 1000"]], STR: [[f"{n} += {E(STR)}"], [f"{n} = {E(STR)}"], [f'{n} += f"{{{E(INT)}}}" + {E(STR)}'], [f"if len({n}) > 150 {{ {n} = slice({n}, 0, 9) }}"]],
                BOOL: [[f"{n} = {E(BOOL)}"]],
                "{str: int}": [[f"{n}[{E(STR, 1)}] = {E(INT, 1)}"], [f"remove(mut {n}, {W(STR)})"], self.count(env, n)],
                "{int: [str]}": [[f"{n}[{E(INT, 1)}] = {E('[str]', 1)}"], [f"remove(mut {n}, {W(INT)})"]],
                "P": [[f"{n}.a = {E(INT)}"], [f"{n}.s = {E(STR)}"], [f"push(mut {n}.xs, {W(INT)})"], [f"{n}.xs = {E('[int]')}"], [f"{n} = {E('P')}"]],
                "E": [[f"{n} = {E('E')}"], [f"{n} = ED({n}, {n})", f"if len(to_str({n})) > 200 {{ {n} = EA }}"]], "int?": [[f"{n} = {E('int?')}"], [f"{n} = none"]], "str?": [[f"{n} = {E('str?')}"]], "P?": [[f"{n} = {E('P?')}"], [f"{n} = none"]],
                "N": [[f"{n} = N {{ v: {E(STR, 1)}, next: some({n}), ps: {n}.ps }}", f"if len(to_str({n})) > 300 {{ {n} = {E('N', 0)} }}"], [f"{n}.v += {W(STR)}"], [f"push(mut {n}.ps, {W('P')})", f"if len({n}.ps) > 5 {{ {n}.ps = [] }}"], [f"{n}.next = none"]],
            }[t])
        if k < 0.68:
            fs = [f for f in self.fns if any(m for _, m in f[1]) and (can or not f[3])]
            r.shuffle(fs)
            for f in fs:
                used, args = set(), []
                for u, m in f[1]:
                    c = [v for v in self.vars(env, u, True) if v not in used] if m else [None]
                    if not c:
                        break
                    args.append((u, r.choice(c)))
                    used.add(args[-1][1])
                else:
                    rest = {a: b for a, b in env.items() if a not in used}
                    a = ", ".join(f"mut {v}" if v else self.e(rest, u, 1, can) for u, v in args)
                    y = self.name()
                    env[y] = (f[2], False)
                    return [f"let {y} = {f[0]}({a})" + ("?" if f[3] else "")]
            return [f"print({E(t)})"]
        if d <= 0 or k < 0.74:
            return [f"print({E(r.choice(TYPES))})"]
        if k < 0.80:
            c = E(BOOL)
            return [f"if {c} {{", *self.nest(env, d, ctx), "} else {", *self.nest(env, d, ctx), "}"]
        if k < 0.85:
            i = self.name()
            return [f"for {i} in 0..{r.randint(1, 4)} {{", *self.nest({**env, i: (INT, False)}, d, ctx, loop=True), "}"]
        if k < 0.90:
            u, el = r.choice([("[int]", INT), ("[str]", STR), ("[P]", "P"), ("[E]", "E"), ("[[int]]", "[int]")])
            x, a = self.name(), self.name()
            # Bounded, because the body may grow what it walks over.
            return [f"let {a} = {E(u)}", f"for {x} in slice({a}, 0, min(len({a}), 4)) {{" if r.random() < 0.5 else f"if len({a}) < 6 {{ for {x} in {a} {{", *self.nest({**env, x: (el, False), a: (u, False)}, d, ctx, loop=True), "}"]
        if k < 0.93:
            a, b = self.name(), self.name()
            x, y, z = self.name(), self.name(), self.name()
            return [f"match {E('E')} {{", "  EA => {", *self.nest(env, d, ctx), "  }", f"  EC({x}, {y}) => {{", *self.nest({**env, x: (STR, False), y: ("[int]", False)}, d, ctx), "  }",
                    f"  ED({z}, _) => {{", *self.nest({**env, z: ("E", False)}, d, ctx), "  }", "  _ => {}", "}"]
        if k < 0.96:
            x = self.name()
            u, el = r.choice([("P?", "P"), ("str?", STR)])
            return [f"match {E(u)} {{", f"  some({x}) => {{", *self.nest({**env, x: (el, False)}, d, ctx), "  }", "  none => {", *self.nest(env, d, ctx), "  }", "}"]
        x = self.name()
        return ["attempt {", *self.nest(env, d, ctx, fails=True), f"}} else {x} {{", f"  print({x})", *self.nest({**env, x: (STR, False)}, d, ctx), "}"]

    def count(self, env, n):
        k = self.vars(env, STR)
        return [f"{n}[{k[0]}] = (get({n}, {k[0]}) ?? 0) + 1"] if k else [f"{n} = {{}}"]

    def program(self):
        out = [HEAD]
        for i in range(6):
            ps = [(self.r.choice(TYPES), self.r.random() < 0.4) for _ in range(self.r.randint(1, 3))]
            ret, fails, name = self.r.choice(TYPES), self.r.random() < 0.3, f"f{i}"
            env = {self.name(): p for p in ps}
            head = ", ".join(f"{'mut ' if m else ''}{n}: {t}" for n, (t, m) in env.items())
            b = self.block(env, 3, {"ret": ret, "fails": fails, "loop": False, "depth": 0}, 6)
            b.append(f"return {self.e(env, ret, 1, fails)}")
            out.append(f"fn {name}({head}) -> {ret} uses io{' fails' if fails else ''} {{\n" + "\n".join("  " + l for l in b) + "\n}\n")
            self.fns.append((name, ps, ret, fails))
        m = []
        for name, ps, ret, fails in self.fns:
            for _ in range(2):
                args = []
                for t, mu in ps:
                    v = self.name()
                    m.append(f"var {v}: {t} = {self.e({}, t, 1)}" if mu else f"let {v} = {self.e({}, t, 1)}")
                    args.append(("mut " if mu else "") + v)
                call = f"{name}({', '.join(args)})"
                x = self.name()
                m += [f"attempt {{", f"  let {x} = {call}?", f"  print({x})", "} else err { print(err) }"] if fails else [f"let {x} = {call}", f"print({x})"]
                m += [f"print({a[4:]})" for a in args if a.startswith("mut ")]
        out.append("fn main() uses io {\n" + "\n".join("  " + l for l in m) + "\n}\n")
        return "\n".join(out)

class Maps:
    """A program whose maps change in many ways, also nested, shared and in long series, until something fails."""
    TYPES = """struct Q { xs: [int], k: {str: int}, n: int }
struct S { m: {int: int}, t: {str: [int]}, q: {int: Q}, n: int, w: str }

fn rnd(mut r: int, n: int) -> int {
  r = (r * 48271) % 2147483647
  return r % n
}

fn odd(i: int) -> int fails {
  if i % 3 == 1 { fail f"odd {i}" }
  return i
}

fn put(mut m: {int: int}, i: int, n: int) { m[i] = n }

fn into(n: int, mut s: S, i: int) { s.m[i] = n }
"""

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.n = 0
        # Where all of `s` can be replaced, an attempt copies it. Its maps go back on their own only in the other half.
        self.whole = seed % 4 == 1

    def name(self):
        self.n += 1
        return f"v{self.n}"

    # Statements that change a map from int to int, a Q, or an S; `i` is a number that differs from time to time.
    def ints(self, m, i, fails=False):
        r, j, k, v, many = self.r, self.name(), self.name(), self.name(), self.r.choice([3, 9, 40, 70])
        if fails and r.random() < 0.2:
            return r.choice([[f"put(mut {m}, {i}, odd({i})?)"], [f"put(mut {m}, odd({i} + 1)?, 7)"], [f"{m}[odd({i})?] = 8"], [f"{m}[{i}] = odd({i} + 2)?"], [f"remove(mut {m}, odd({i})?)"]])
        return r.choice([
            [f"{m}[{i}] = {i} * {r.randint(2, 9)}"], [f"{m}[{i}] = (get({m}, {i}) ?? 0) + 1"], [f"remove(mut {m}, {i})"], [f"if contains({m}, {i}) {{ {m}[{i}] += 3 }}"],
            [f"for {j} in 0..{many} {{ {m}[{j} * {r.randint(1, 3)} + {r.randint(0, 9)}] = {j} }}"], [f"for {j} in 0..{many} {{ remove(mut {m}, {j}) }}"], [f"for {j} in {i}..{i} + {r.choice([10, 13, 18, 22])} {{ remove(mut {m}, {j}) }}"],
            [f"for {k}, {v} in {m} {{", f"  if {k} % {r.randint(2, 4)} == 0 {{ remove(mut {m}, {k}) }} else {{ {m}[{k} + {r.randint(1, 3)}] = {v} }}", "}"],
            [f"let {k} = {m}", f"{m}[{i}] = len({k})", f"print(len({k}))"], [f"var {k} = {m}", f"{k}[{i}] = 1", f"remove(mut {m}, {i})", f"print(len({k}))"],
            [f"var {k} = {m}", f"remove(mut {k}, {i})", f"{m} = {k}"], [f"{m} = {{{i}: 1}}"] if r.random() < 0.6 else [f"{m}[{i} + 1] = 0"], [f"let {k} = {m}", f"{m} = {{}}", f"for {j}, {v} in {k} {{ if {j} % 2 == 0 {{ {m}[{j}] = {v} }} }}"],
        ])

    def item(self, q, i, fails=False):
        r = self.r
        if fails and r.random() < 0.2:
            return r.choice([[f"push(mut {q}.xs, odd({i})?)"], [f"{q}.n += odd({i})?"], [f"{q}.k[\"a\"] = odd({i} + 1)?"]])
        return r.choice([[f"push(mut {q}.xs, {i})"], [f"{q}.k[f\"{{{i} % 5}}\"] = {i}"], [f"remove(mut {q}.k, f\"{{{i} % 5}}\")"], [f"{q}.n += {i}"], [f"{q}.k = {{}}"], [f"if len({q}.xs) > 0 {{ {q}.xs[0] = {i} }}"]])

    def state(self, s, i, calls):
        r, k = self.r, self.name()
        has = lambda b: [f"if contains({s}.q, {i}) {{", *("  " + l for l in b), "}"]
        ways = [self.ints(f"{s}.m", i, calls), self.ints(f"{s}.m", i, calls), [f"{s}.q[{i}] = Q {{ xs: [{i}], k: {{\"a\": {i}}}, n: 0 }}"], has(self.item(f"{s}.q[{i}]", i, calls)), has(self.item(f"{s}.q[{i}]", i, calls)),
                has([f"{s}.q[{i} + 1] = {s}.q[{i}]"]), [f"remove(mut {s}.q, {i})"], [f"let {k} = f\"t{{{i} % 7}}\"", f"if contains({s}.t, {k}) {{ push(mut {s}.t[{k}], {i}) }} else {{ {s}.t[{k}] = [{i}] }}"],
                [f"remove(mut {s}.t, f\"t{{{i} % 7}}\")"], [f"{s}.n += {i}", f"{s}.w += \"x\""], [f"var {k} = {s}", f"{k}.m[{i}] = 5", f"{s}.n = len({k}.m)"], [f"var {k} = {s}", f"{k}.m[{i}] = 6", f"{s} = {k}" if self.whole else f"{s}.m = {k}.m"]]
        if calls:
            ways += [[f"into({i}, mut {s}, odd({i})?)"], [f"put(mut {s}.m, {i}, odd({i} + 1)?)"], [f"g(mut {s}.m, mut r)?"], has([f"h(mut {s}.q[{i}], mut r)?"]), [f"if d > 0 {{ f(mut {s}, mut r, d - 1)? }}"]]
        return r.choice(ways)

    def block(self, one, d, fails, n, inside=True):
        r, out = self.r, []
        for _ in range(n):
            i, k = self.name(), r.random()
            out.append(f"let {i} = rnd(mut r, {r.choice([4, 12, 40])})")
            if d > 0 and k < 0.2:
                e = self.name()
                out += ["attempt {", *("  " + l for l in self.block(one, d - 1, True, r.randint(1, 4), inside)), f"}} else {e} {{", f"  print({e})", *("  " + l for l in self.block(one, d - 1, fails, 1, inside)), "}"]
            elif d > 0 and k < 0.3:
                out += [f"for {self.name()} in 0..{r.randint(2, 5)} {{", *("  " + l for l in self.block(one, d - 1, fails, r.randint(1, 3), inside)), f"  if {i} == 2 {{ {r.choice(['break', 'continue'])} }}", "}"]
            else:
                out += one(i, fails)
            if fails and r.random() < 0.3:
                out.append(f"if {i} % {r.randint(2, 6)} == 1 {{ " + (f'fail "e{i}"' if not inside or r.random() < 0.8 else "return") + " }")
        return out

    def program(self):
        r = self.r
        put = lambda b: "\n".join("  " + l for l in b)
        f = self.block(lambda i, c: self.state("s", i, c), 2, True, 6)
        g = self.block(lambda i, c: self.ints("m", i, c), 1, True, 4)
        h = self.block(lambda i, c: self.item("q", i, c), 1, True, 4)
        main = self.block(lambda i, c: self.state("s", i, c), 3, True, 7, False)
        return self.TYPES + f"""
fn g(mut m: {{int: int}}, mut r: int) uses io fails {{
{put(g)}
}}

fn h(mut q: Q, mut r: int) uses io fails {{
{put(h)}
}}

fn f(mut s: S, mut r: int, d: int) uses io fails {{
{put(f)}
}}

fn main() uses io {{
  var s = S {{ m: {{}}, t: {{}}, q: {{}}, n: 0, w: "" }}
  for i in 0..{r.choice([0, 8, 16, 17, 32, 40])} {{ s.m[i] = i }}
  for i in 0..{r.choice([0, 3, 8, 16, 20])} {{ s.q[i] = Q {{ xs: [i], k: {{"0": 1, "z": i}}, n: i }} }}
  let d = 2
  var r = {r.randint(1, 10 ** 6)}
  for i in 0..{r.randint(5, 25)} {{
    r = (r + 7919 * i) % 2147483646 + 1        // a failure takes it back too
    attempt {{
{put("  " + l for l in main)}
    }} else e {{
      print(e)
    }}
    print(s)
  }}
}}
"""


def balance(s):
    """The `if len(a) < 6 { for ... }` form leaves one brace open; close it."""
    out, stack = [], []
    for l in s.split("\n"):
        t = l.strip()
        if t.startswith("if len(") and "{ for " in t:
            stack.append(len(l) - len(l.lstrip()))
        out.append(l)
        if t == "}" and stack and len(l) - len(l.lstrip()) == stack[-1]:
            stack.pop()
            out[-1] += " }"
    return "\n".join(out)

def program(seed, undo):
    return Maps(seed).program() if undo and seed % 2 else balance(Gen(seed, undo).program())

def run(cmd, seconds=20):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=seconds, stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return "timeout", b"", b""

GOOD = ("ok", "trap", "slow", "skipped")

def one(a, seed, d):
    f = os.path.join(d, f"{seed}.oopsie")
    with open(f, "w") as h:
        h.write(program(seed, a.undo))
    c, out, err = run([a.bin, "run", f], 3)
    if c == 2 and b"E108" in out + err:
        return seed, "skipped", ""  # code after a branch that always leaves
    if c == 2:
        return seed, "invalid", (out + err).decode(errors="replace")[:600]
    if c == "timeout" or len(out) > 2_000_000:
        return seed, "slow", ""  # values that double in size; nothing to learn
    cc = os.path.join(d, f"{seed}.c")
    n = run([a.bin, "run", "--native", f])
    if (c, out) != n[:2]:
        return seed, "DIFFERS", f"interpreter exit {c}, native exit {n[0]}: {(err + n[2]).decode(errors='replace')[:600]}"
    run([a.bin, "build", "--emit-c", f, "-o", cc])
    x = cc[:-2]
    b = run(["gcc", "-DR_PLAIN_ALLOC", "-g", "-O0", "-std=gnu11", "-w", "-fsanitize=address,undefined", "-fno-sanitize=alignment", cc, "-o", x, "-lm", "-lpthread"])
    if b[0] != 0:
        return seed, "GCC", b[2].decode(errors="replace")[:600]
    s = run([x])
    # A trap ends the program at once, so memory still in use is no leak then.
    if s[1] != out or (s[0] != c and c != 4) or b"runtime error" in s[2] or (c != 4 and b"Sanitizer" in s[2]):
        return seed, "SANITIZER", s[2].decode(errors="replace")[:1500]
    return seed, "trap" if c == 4 else "ok", err.decode(errors="replace")[:200]

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=40)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--undo", action="store_true")
    p.add_argument("--bin", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target/release/oopsie"))
    a = p.parse_args()
    d = tempfile.mkdtemp(prefix="oopsie-fuzz-")
    n = {}
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for seed, kind, msg in ex.map(lambda s: one(a, s, d), range(a.seed, a.seed + a.n)):
            n[kind] = n.get(kind, 0) + 1
            if kind in GOOD:
                for y in (".oopsie", ".c", ""):
                    if os.path.exists(f"{d}/{seed}{y}"):
                        os.remove(f"{d}/{seed}{y}")
            if kind not in GOOD:
                print(f"--- {kind}: {d}/{seed}.oopsie\n{msg}")
    print(n)
    if not os.listdir(d):
        os.rmdir(d)
    sys.exit(any(k not in GOOD for k in n))
