"""A pytest plugin that writes down what the tests give to the program: python3 -m pytest -p pygate.record

It is switched on by PYGATE_RECORD, the file to write, and PYGATE_ROOT, the folder of the program. Two things are
written down: scripts of the program that a test starts, and functions of the program that a test calls with plain data.
What can't be written down is counted, so that the gate can say so.
"""
import json, os, subprocess, sys, types

from .cases import plain, tree

OUT, ROOT = os.environ.pop("PYGATE_RECORD", None), os.environ.pop("PYGATE_ROOT", "")
TOOL, NAME = 4, "pygate.record"
cases, missed = {}, {}
before = dict(os.environ)


def add(**k):
    cases.setdefault(json.dumps(k, sort_keys=True), k)


def miss(what):
    missed[what] = missed.get(what, 0) + 1


def script(args):
    """(script, arguments) of a command that starts a script of the program; a text if it can't be written down."""
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        return "a command as one text" if ".py" in str(args) else None
    args = [os.fsdecode(a) for a in args]
    if os.path.basename(args[0]).startswith("python") or args[0] == sys.executable:
        i = 1
        while i < len(args) and args[i].startswith("-") and args[i] not in ("-m", "-c", "-"):
            i += 2 if args[i] in ("-X", "-W") else 1
        if i < len(args) and args[i] in ("-m", "-c"):
            return f"python {args[i]} {args[i + 1] if args[i] == '-m' and i + 1 < len(args) else '...'}" if args[i:i + 2] != ["-m", "pytest"] else None
        args = args[i:]
    return (args[0], args[1:]) if args and args[0].endswith(".py") else None


def files(folder):
    """What the program finds where it runs."""
    if os.path.realpath(folder) != ROOT:
        return tree(folder)
    return tuple((f, t) for f, t in tree(folder) if not f.endswith((".py", ".pyc", "/")) and not any(p.startswith((".", "__")) or p == "tests" for p in f.split("/")))


start, talk = subprocess.Popen.__init__, subprocess.Popen.communicate


def init(self, args, *a, **k):
    got = script(args)
    self.pygate = None
    if isinstance(got, str):
        miss(f"a test starts {got}")
    elif got:
        cwd = os.fsdecode(k.get("cwd") or os.getcwd())
        path = os.path.realpath(os.path.join(cwd, got[0]))
        if path.startswith(ROOT + "/"):
            env = dict(k["env"]) if k.get("env") is not None else dict(os.environ)
            try:
                there = files(cwd)
                if sum(len(t) for _, t in there) > 1_000_000:
                    raise ValueError
                source = k.get("stdin")
                text = None
                if hasattr(source, "seekable") and source.seekable():
                    at = source.tell()
                    text = source.read()
                    source.seek(at)
                self.pygate = dict(script=path[len(ROOT) + 1:], argv=got[1], files=there, stdin=text, piped=source == subprocess.PIPE,
                                   env=sorted((x, y) for x, y in env.items() if before.get(x) != y and x not in ("PYTEST_CURRENT_TEST", "PYTHONPATH")))
            except (OSError, ValueError):
                miss(f"a test starts {got[0]} in a folder that can't be written down")
    start(self, args, *a, **k)
    if self.pygate and not self.pygate["piped"]:
        note(self, "")


def note(self, text):
    case, self.pygate = self.pygate, None
    case.pop("piped")
    text = case.pop("stdin") or text or ""
    add(**case, stdin=text if isinstance(text, str) else text.decode("utf-8", "surrogateescape"))


def communicate(self, input=None, *a, **k):
    if getattr(self, "pygate", None):
        note(self, input)
    return talk(self, input, *a, **k)


def test_file(path):
    name = os.path.basename(path)
    return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


def called(code, offset):
    if not code.co_filename.startswith(ROOT + "/") or test_file(code.co_filename) or code.co_name.startswith("<"):
        return sys.monitoring.DISABLE
    f = sys._getframe(1)
    if not f.f_back or not test_file(f.f_back.f_code.co_filename):
        return
    module, name = f.f_globals.get("__name__", ""), code.co_qualname
    n = code.co_argcount
    args = [f.f_locals.get(v) for v in code.co_varnames[:n]]
    at = n + code.co_kwonlyargcount
    if code.co_flags & 4:
        args += f.f_locals.get(code.co_varnames[at], ())
    named = code.co_kwonlyargcount or code.co_flags & 8 and f.f_locals.get(code.co_varnames[at + bool(code.co_flags & 4)])
    if "." in name or named or not all(plain(a) for a in args) or not isinstance(f.f_globals.get(name), types.FunctionType):
        miss(f"a test calls {module}.{name} with more than plain data")
    else:
        add(call=f"{module}:{name}", args=repr(tuple(args)))


def pytest_configure(config):
    if OUT:
        subprocess.Popen.__init__, subprocess.Popen.communicate = init, communicate
        m = sys.monitoring
        m.use_tool_id(TOOL, NAME)
        m.register_callback(TOOL, m.events.PY_START, called)
        m.set_events(TOOL, m.events.PY_START)


def pytest_unconfigure(config):
    if OUT:
        subprocess.Popen.__init__, subprocess.Popen.communicate = start, talk
        sys.monitoring.set_events(TOOL, 0)
        sys.monitoring.free_tool_id(TOOL)
        with open(OUT, "w") as f:
            json.dump({"cases": list(cases.values()), "missed": [f"{w}: not compared ({n} times)" for w, n in missed.items()]}, f)
