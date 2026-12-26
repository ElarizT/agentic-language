"""Runs one version of a program many times. A process of its own: worker.py FOLDER SCRATCH

Reads a case per line (JSON) and answers with what the program did. Every case gets a fork and an empty
folder, so nothing is left over from the one before. Standard input is handed out line by line: that
tells which line an answer belongs to. The fork also notes what the program touches (files, arguments,
environment, clock), and refuses what a made-up input must never reach: files elsewhere, network, commands.
"""
import atexit, compileall, importlib, io, json, os, re, resource, shutil, signal, sys, time

FOLDER, SCRATCH = os.path.realpath(sys.argv[1]), os.path.realpath(sys.argv[2])
LIBS = tuple({os.path.realpath(p) + "/" for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.__file__))})
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
MOST = 2_000_000        # characters of output that are kept


class In(io.BufferedIOBase):
    """Standard input, never more than one line at a time."""
    def __init__(self, data):
        self.data, self.at, self.lines, self.ended = data, 0, 0, False

    def readable(self):
        return True

    def _take(self, end):
        part = self.data[self.at:end]
        self.at += len(part)
        self.lines += part.count(b"\n") + (self.at == len(self.data) and part != b"" and not part.endswith(b"\n"))
        return part

    def readline(self, size=-1):
        self.ended |= self.at >= len(self.data)
        end = self.data.find(b"\n", self.at) + 1 or len(self.data)
        return self._take(end if size is None or size < 0 else min(end, self.at + size))

    def read1(self, size=-1):
        return self.readline(size)

    def read(self, size=-1):
        if size is None or size < 0:
            self.ended = True
            return self._take(len(self.data))
        self.ended |= self.at >= len(self.data)
        return self._take(self.at + size)

    def readinto(self, b):
        part = self.readline(len(b))
        b[:len(part)] = part
        return len(part)


class Out(io.BufferedIOBase):
    """Remembers how many lines had been read when each piece was written; -1 stands for: all, and the end was seen."""
    def __init__(self, source):
        self.source, self.parts, self.size = source, [], 0

    def writable(self):
        return True

    def write(self, b):
        b = bytes(b)
        self.size += len(b)
        if self.size <= MOST:
            at = -1 if self.source.ended else self.source.lines
            if self.parts and self.parts[-1][0] == at:
                self.parts[-1][1].append(b)
            else:
                self.parts.append((at, [b]))
        return len(b)


class Args(list):
    """sys.argv that notices when somebody looks at more than the name of the program."""
    looked = False

    def __getitem__(self, i):
        if i != 0:
            Args.looked = True
        return list.__getitem__(self, i)

    def __len__(self):
        Args.looked = True
        return list.__len__(self)

    def __iter__(self):
        Args.looked = True
        return list.__iter__(self)


def ours(depth=2):
    """Was this called by the program itself, and not by a library?"""
    f = sys._getframe(depth)
    while f and f.f_code.co_filename.startswith(("<frozen", os.path.dirname(os.__file__) + "/os.py", __file__)):
        f = f.f_back
    return bool(f) and f.f_code.co_filename.startswith(FOLDER)


def watch(touched, here):
    """Notes what the program touches. Nothing outside of `here` may be changed."""
    quiet = [False]

    def place(path):
        """("here", relative), ("own", relative), ("lib", ""), or ("out", path)"""
        p = os.path.normpath(os.path.join(os.getcwd(), os.fsdecode(path)))
        for name, root in (("here", here), ("own", FOLDER)):
            if p == root or p.startswith(root + "/"):
                return name, p[len(root) + 1:] or "."
        return ("lib", "") if p.startswith(LIBS) or p in ("/dev/null", "/dev/urandom", "/dev/random") else ("out", p)

    def saw(path, what):
        if isinstance(path, int) or path is None:
            return
        where, p = place(path)
        if where == "here":
            touched["files"].setdefault(p, set()).add(what)
        elif what == "write" and where != "lib" or where == "out" and what == "read":
            touched["blocked" if what == "write" else "outside"].add(f"{'writes' if what == 'write' else 'reads'} {p}" + (" in its own folder" if where == "own" else ""))
            if what == "write":
                raise PermissionError(f"pygate: a tried input may not write to {p}")

    def refuse(what):
        touched["blocked"].add(what)
        raise PermissionError(f"pygate: a tried input {what}, which is not allowed")

    def hook(event, args):
        if quiet[0]:
            return
        quiet[0] = True
        try:
            if event == "open":
                path, mode, flags = args
                writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & WRITES)
                if isinstance(path, (str, bytes, os.PathLike)):
                    if not writes and os.fsdecode(path).endswith((".py", ".pyc")) and place(path)[0] != "here":
                        return
                    if "+" in str(mode):
                        saw(path, "read")
                    saw(path, "write" if writes else "read")
            elif event in ("os.listdir", "os.scandir"):
                if ours(3):
                    saw(args[0] if args[0] is not None else ".", "list")
            elif event in ("os.mkdir", "os.remove", "os.rmdir", "os.truncate", "os.chmod", "os.utime"):
                saw(args[0], "write")
            elif event in ("os.rename", "os.link", "os.symlink"):
                saw(args[0], "write"), saw(args[1], "write")
            elif event == "sqlite3.connect":
                if args[0] not in (":memory:", ""):
                    saw(args[0], "read"), saw(args[0], "write")
            elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork", "os.forkpty", "pty.spawn"):
                refuse("starts another program")
            elif event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"):
                refuse("uses the network")
        finally:
            quiet[0] = False
    sys.addaudithook(hook)

    def looks(real):
        def f(path, *a, **k):
            if not quiet[0] and isinstance(path, (str, bytes, os.PathLike)) and ours():
                where, p = place(path)
                if where == "here" and p != ".":
                    touched["files"].setdefault(p, set()).add("look")
                elif where == "out":
                    touched["outside"].add(f"looks for {p}")
            return real(path, *a, **k)
        return f
    os.stat, os.lstat, os.access = looks(os.stat), looks(os.lstat), looks(os.access)

    E = type(os.environ)
    get, every = E.__getitem__, E.__iter__

    def one(self, key):
        if ours():
            touched["env"].add(os.fsdecode(key))
        return get(self, key)

    def all_(self):
        if ours():
            touched["env"].add("*")
        return every(self)
    E.__getitem__, E.__iter__ = one, all_
    for name in ("time", "time_ns", "localtime", "gmtime", "ctime", "strftime"):
        def f(*a, _real=getattr(time, name), _args={"localtime": 0, "gmtime": 0, "ctime": 0, "strftime": 1}.get(name)):
            if (_args is None or len(a) <= _args) and ours():
                touched["clock"].add("clock")
            return _real(*a)
        setattr(time, name, f)


def lines_run(seen, count):
    """The lines of the program that run, each once; or how often any line runs."""
    m = sys.monitoring
    m.use_tool_id(3, "pygate")
    m.restart_events()
    if count:
        def line(code, n):
            seen[0] += 1
    else:
        def line(code, n):
            if code.co_filename.startswith(FOLDER):
                seen.add((code.co_filename[len(FOLDER) + 1:], n))
            return m.DISABLE
    m.register_callback(3, m.events.LINE, line)
    m.set_events(3, m.events.LINE)


def child(case, here, codes, ran):
    """Runs the program in this process. Returns what is to be said about it."""
    signal.signal(signal.SIGALRM, signal.SIG_DFL)       # ends it whatever it is doing
    signal.setitimer(signal.ITIMER_REAL, case["limit"])
    os.chdir(here)
    data = case["stdin"].encode("utf-8", "surrogateescape")
    fd = os.memfd_create("stdin")
    os.write(fd, data)
    os.lseek(fd, 0, 0)
    os.dup2(fd, 0)
    source, out, err = In(data), None, io.StringIO()
    out = Out(source)
    sys.stdin = io.TextIOWrapper(source, encoding="utf-8")
    sys.stdout = io.TextIOWrapper(out, encoding="utf-8", write_through=True)
    sys.stderr = err
    for k in list(os.environ):
        del os.environ[k]
    os.environ.update({"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": here, **case["env"]})
    touched = {"files": {}, "outside": set(), "blocked": set(), "env": set(), "clock": set()}
    seen, end, answer = [0] if case.get("count") else set(ran), "ok", None
    real = sys.stdout, os.environ
    sys.path.insert(0, FOLDER)
    before = set(sys.modules)
    try:
        if case["call"]:
            module, name = case["call"].split(":")
            import ast
            args = ast.literal_eval(case["args"])
        else:
            script = f"{FOLDER}/{case['script']}"
            sys.path[0] = os.path.dirname(script)
            if script not in codes:
                codes[script] = compile(open(script, "rb").read(), script, "exec")
            sys.argv = Args([script] + case["argv"])
            main = type(sys)("__main__")
            main.__file__, main.__builtins__ = script, __builtins__
            sys.modules["__main__"] = main
        watch(touched, here)
        lines_run(seen, case.get("count"))
        if case["call"]:
            f = importlib.import_module(module)
            for part in name.split("."):
                f = getattr(f, part)
            was = repr(args)
            answer = re.sub(r" at 0x[0-9a-f]+>", ">", repr(f(*args)))
            if re.search(r"<[\w.]+(?: object)?>", answer):
                touched["outside"].add(f"returns something from {name} that shows only its type")
            if repr(args) != was:
                answer += f"\narguments afterwards: {args!r}"
        else:
            exec(codes[script], main.__dict__)
        atexit._run_exitfuncs()
    except SystemExit as e:
        if e.code not in (None, 0):
            end = f"exit {e.code if isinstance(e.code, int) else 1}"
            if not isinstance(e.code, int):
                err.write(f"{e.code}\n")
    except BaseException as e:
        end = f"crash {type(e).__name__}"
        touched["message"] = str(e)[:200]
    sys.monitoring.set_events(3, 0) if sys.monitoring.get_tool(3) else None
    try:
        real[0].flush()
    except Exception:
        pass
    parts = [[at, b"".join(p).decode("utf-8", "backslashreplace")] for at, p in out.parts]
    if answer is not None:
        parts.append([-1, answer + "\n"])
    libs = [m for m in sys.modules if m not in before and m != "__main__"]
    return {"end": end, "parts": parts, "err": err.getvalue()[-5000:], "at": -1 if source.ended else source.lines, "message": touched.pop("message", ""),
            "touched": {"args": Args.looked, "stdin": source.at > 0 or source.ended or os.lseek(0, 0, 1) > 0, **{k: sorted(v) for k, v in touched.items() if k != "files"},
                        "files": {f: sorted(v) for f, v in touched["files"].items()}},
            "ran": seen[0] if case.get("count") else sorted(seen), "libs": libs if case.get("libs") else []}


def load(name, ran):
    """Imports a module of the program here, for all forks to come, if a fork shows that nothing but definitions happens."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        said = b"no"
        try:
            touched = {"files": {}, "outside": set(), "blocked": set(), "env": set(), "clock": set()}
            sys.stdin, sys.stdout, sys.stderr = None, io.StringIO(), io.StringIO()
            sys.argv, threads = Args(["x"]), len(sys._current_frames())
            signal.setitimer(signal.ITIMER_REAL, 5)
            watch(touched, "/nowhere")
            importlib.import_module(name)
            if not any(touched.values()) and not Args.looked and not sys.stdout.getvalue() + sys.stderr.getvalue() and len(sys._current_frames()) == threads:
                said = b"ok"
        except BaseException:
            pass
        os.write(w, said)
        os._exit(0)
    os.close(w)
    with os.fdopen(r, "rb") as h:
        good = h.read() == b"ok"
    os.waitpid(pid, 0)
    if good:
        lines_run(ran, False)
        importlib.import_module(name)
        sys.monitoring.set_events(3, 0)
        sys.monitoring.free_tool_id(3)


def tree(root):
    """All files below, and the folders that are empty."""
    out = {}
    for a, ds, fs in os.walk(root):
        for f in fs:
            p = os.path.join(a, f)
            out[p[len(root) + 1:]] = open(p, "rb").read(MOST).decode("utf-8", "backslashreplace") if os.path.isfile(p) else "<not a file>"
        if not ds and not fs and a != root:
            out[a[len(root) + 1:] + "/"] = ""
    return out


def serve():
    asks, says = os.fdopen(os.dup(0), "r", encoding="utf-8"), os.fdopen(os.dup(1), "w", encoding="utf-8")
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1):
        os.dup2(null, fd)
    compileall.compile_dir(FOLDER, quiet=2)
    sys.dont_write_bytecode = True
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    codes, n, warm, ran = {}, 0, set(), set()
    for ask in asks:
        case = json.loads(ask)
        n += 1
        here = f"{SCRATCH}/{n}"
        os.mkdir(here)
        for f, text in list(case["files"].items()):
            try:
                os.makedirs(os.path.dirname(f"{here}/{f}") or here, exist_ok=True)
                if not f.endswith("/"):
                    with open(f"{here}/{f}", "wb") as h:
                        h.write(text.encode("utf-8", "surrogateescape"))
            except (OSError, ValueError):       # a made-up name that no disk takes, such as one that is too long
                del case["files"][f]
        what = case["call"].split(":")[0] or case["script"]
        case["libs"] = what not in warm         # what the program imports is loaded once, for all forks
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            try:
                os.close(r)
                said = json.dumps(child(case, here, codes, ran), ensure_ascii=True)
                with os.fdopen(w, "w") as h:
                    h.write(said)
            except BaseException as e:
                os.write(w, json.dumps({"end": f"broken {type(e).__name__}: {e}"}).encode())
            os._exit(0)
        os.close(w)
        with os.fdopen(r) as h:
            got = h.read()
        _, status = os.waitpid(pid, 0)
        if os.WIFSIGNALED(status):
            got = "" if os.WTERMSIG(status) == signal.SIGALRM else json.dumps({"end": f"crash signal {os.WTERMSIG(status)}"})
        said = {"end": "slow"} if not got else json.loads(got)
        said = {"parts": [], "err": "", "at": 0, "message": "", "ran": [], "touched": None, **said}
        left = tree(here)
        said["files"] = {f: left.get(f) for f in {**case["files"], **left} if left.get(f) != case["files"].get(f)}
        shutil.rmtree(here, ignore_errors=True)
        libs, script = said.pop("libs", []), f"{FOLDER}/{case['script']}"
        if what not in warm:
            warm.add(what)
            sys.path.insert(0, os.path.dirname(script) if case["script"] else FOLDER)
            for m in libs:
                if m not in sys.modules:
                    load(m, ran)
            del sys.path[0]
            try:
                codes[script] = compile(open(script, "rb").read(), script, "exec")
            except (OSError, SyntaxError, ValueError):
                pass
        says.write(json.dumps(said).replace(here, "<here>").replace(FOLDER, "<program>") + "\n")
        says.flush()


if __name__ == "__main__":
    serve()
