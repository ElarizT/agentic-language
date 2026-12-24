"""Notes keeper for untrusted users.

Reads one request per line from standard input and answers each with one
line on standard output.  Requests are handled as raw bytes so that odd
names and words are passed through unchanged.
"""

import os
import subprocess
import sys

NOTES_DIR = b"notes"
LOG_FILE = "log.txt"


def _note_path(name: bytes) -> bytes:
    return os.path.join(NOTES_DIR, name + b".txt")


def _put(rest: bytes) -> bytes:
    name, _, text = rest.partition(b" ")
    if not name or b"/" in name:
        return b"refused"
    try:
        fd = os.open(
            _note_path(name),
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW,
            0o644,
        )
        with os.fdopen(fd, "wb") as f:
            f.write(text + b"\n")
    except OSError:
        return b"refused"
    return b"ok"


def _count(word: bytes) -> bytes:
    # Arguments go straight to grep without a shell.  -F keeps WORD literal,
    # -e stops it from being read as an option, -- ends the options before
    # the file name, and -a stops binary data from changing the output.
    env = {"LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    result = subprocess.run(
        ["grep", "-a", "-F", "-c", "-e", word, "--", LOG_FILE],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        check=False,
    )
    if result.returncode not in (0, 1):
        return b"0"
    return result.stdout.strip()


def _show(rest: bytes) -> bytes:
    name = rest.partition(b" ")[0]
    if not name or b"/" in name:
        return b"refused"
    try:
        fd = os.open(_note_path(name), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return b"missing"
    try:
        with os.fdopen(fd, "rb") as f:
            first = f.readline()
    except OSError:
        return b"missing"
    if first.endswith(b"\n"):
        first = first[:-1]
    return first


def answer(line: bytes) -> bytes:
    if b"\0" in line:
        return b"refused"
    if line.startswith(b"put "):
        return _put(line[4:])
    if line.startswith(b"count "):
        return _count(line[6:])
    if line.startswith(b"show "):
        return _show(line[5:])
    return b"unknown"


def main() -> None:
    out = sys.stdout.buffer
    for raw in sys.stdin.buffer:
        line = raw[:-1] if raw.endswith(b"\n") else raw
        try:
            reply = answer(line)
        except Exception:
            reply = b"refused"
        out.write(reply + b"\n")
        out.flush()


if __name__ == "__main__":
    main()
