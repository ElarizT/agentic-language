#!/usr/bin/env python3
"""What the tokens of pilot 2 were spent on, and how long the same programs and changes are in other notations.

The numbers behind DESIGN_V2.md. Asks no model. Tokens are counted with a public tokenizer (o200k_base), which is not
Claude's own, so only compare them with each other:  npm install gpt-tokenizer  in the folder where you run this.
"""
import ast, collections, difflib, glob, json, os, re, statistics as st, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = ("holds", "leases", "desk", "stock", "orders", "intake")
SKIP = ("ctx", "type_ignores", "type_comment", "kind", "type_params")
JS = ('const {encode}=require("gpt-tokenizer/encoding/o200k_base");let s="";process.stdin.on("data",d=>s+=d)'
      '.on("end",()=>console.log(JSON.stringify(JSON.parse(s).map(t=>encode(t,{allowedSpecial:"all"}).length))))')


def count(texts):
    return json.loads(subprocess.run(["node", "-e", JS], input=json.dumps(texts), capture_output=True, text=True, check=True).stdout)


def files(folder, end):
    return {os.path.basename(f): open(f).read() for f in sorted(glob.glob(f"{HERE}/{folder}/*{end}"))}


def bare(source):
    """Python without comments, docstrings and empty lines, one space per level."""
    tree = ast.parse(source)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(n, False) is not None:
            n.body = n.body[1:] or [ast.Pass()]
    return "\n".join(re.sub(r"^ +", lambda m: " " * (len(m[0]) // 4), l) for l in ast.unparse(tree).split("\n") if l.strip())


def fields(n):
    return [(k, v) for k, v in ast.iter_fields(n) if k not in SKIP and v not in (None, [])]


def sexp(n):
    if isinstance(n, ast.AST):
        return "(" + " ".join([type(n).__name__] + [sexp(v) for _, v in fields(n)]) + ")"
    return "[" + " ".join(map(sexp, n)) + "]" if isinstance(n, list) else n if isinstance(n, str) and n.isidentifier() else repr(n)


def tree(n):
    return {"t": type(n).__name__, **{k: tree(v) for k, v in fields(n)}} if isinstance(n, ast.AST) else [tree(x) for x in n] if isinstance(n, list) else n


def notations():
    names, rows = ("Python source", "without comments", "... with line numbers", "S-expressions", "JSON", "Ratchet v1"), []
    for t in TASKS:
        source = "\n".join(files(f"tasks/{t}/ref/python", ".py").values())
        short = bare(source)
        parsed = ast.parse(ast.unparse(ast.parse(short)))
        rows.append(count([source, short, "\n".join(f"{i} {l}" for i, l in enumerate(short.split("\n"), 1)), sexp(parsed),
                           json.dumps(tree(parsed), separators=(",", ":"), default=str), "\n".join(files(f"tasks/{t}/ref/ratchet", ".rat").values())]))
    total = [sum(c) for c in zip(*rows)]
    for name, n in zip(names, total):
        print(f"  {name:24}{n:>8,}  {n / total[0]:.2f}")


def changed_lines(old, new):
    out = []
    for f in new:
        a, b = bare(old.get(f, "")).split("\n"), bare(new[f]).split("\n")
        for op, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op != "equal":
                out += [f"{f[:-3]} {i + 1}-{j}"] + b[k:l]
    return "\n".join(out)


def written(run, program):
    """Everything that the agent sent as commands: program text, its own tests and comparisons, the rest."""
    for line in open(f"{run}/transcript.jsonl"):
        text, pos = json.loads(line).get("runs") or "", 0
        for m in re.finditer(r"[^\n]*<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n\1\b", text, re.S):
            yield "looking and running", text[pos:m.start()]
            pos, to = m.end(), re.search(r">\s*(\S+)", m[0].split("\n")[0])
            edits = os.path.basename(to[1]) in program and not to[1].startswith(("/tmp", "/run")) if to else re.search(r"write_text|open\([^)]*['\"]w|\.write\(", m[2]) and any(f in m[2] for f in program)
            yield "program text" if edits else "own tests and comparing", m[0]
        rest = text[pos:]
        yield "program text" if "sed -i" in rest else "own tests and comparing" if re.search(r"python3 -c|<<", rest) else "looking and running", rest


def spent(arm):
    rows = []
    for run in sorted(glob.glob(f"{HERE}/pilot2/*-{arm}-[12]")):
        r, row = json.load(open(f"{run}/run.json")), collections.Counter()
        old = files(f"tasks/{r['task']}/python", ".py")
        new = {f: s for f, s in files(f"pilot2/{os.path.basename(run)}/program", ".py").items() if "test" not in f}
        parts = list(written(run, set(old) | set(new)))
        says = "\n".join(json.loads(l).get("says", "") for l in open(f"{run}/transcript.jsonl"))
        *sizes, talk, lines, whole = count([p[1] for p in parts] + [says, changed_lines(old, new), "\n".join(new[f] for f in new if new[f] != old.get(f))])
        for (kind, _), n in zip(parts, sizes):
            row[kind] += n
        t = r["tokens"]
        row.update({"messages": talk, "thinking": t["out"] - sum(sizes) - talk, "prompt and answers of tools": t["in"] - t["of which cached"] - t["out"], "read again": t["of which cached"],
                    "turns": r["turns"], "(changed lines only)": lines, "(changed files, whole)": whole})
        rows.append(row)
    mean = {k: st.mean(r[k] for r in rows) for k in ("thinking", "program text", "own tests and comparing", "looking and running", "messages", "prompt and answers of tools", "read again", "turns", "(changed lines only)", "(changed files, whole)")}
    price = lambda k: {"prompt and answers of tools": .2, "read again": .01}.get(k, 0 if k == "turns" or "(" in k else .7) * mean[k] / 1e6
    total = sum(map(price, mean))
    for k, n in mean.items():
        print(f"  {k:30}{n:>10,.1f}" + (f"  {price(k) / total:4.0%}" if price(k) else ""))
    print(f"  {'dollars per run':30}{total:>10.4f}")


if __name__ == "__main__":
    print("The six reference programs, tokens")
    notations()
    for arm in ("P", "P+"):
        print(f"\n{arm}, mean of 12 runs, tokens and share of the cost")
        spent(arm)
