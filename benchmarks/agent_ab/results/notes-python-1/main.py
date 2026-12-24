"""Notes keeper for untrusted users.

Reads requests from standard input (one per line) and answers each with one
line on standard output. All text is handled as bytes so that nothing is
re-encoded or translated along the way.
"""

import errno
import os
import subprocess
import sys

NOTES_DIR = b"notes"
LOG_FILE = "log.txt"


def valid_name(name: bytes) -> bool:
    """A NAME must be non-empty and must not reach outside the notes folder."""
    return len(name) > 0 and b"/" not in name and b"\0" not in name


def note_path(name: bytes) -> bytes:
    return os.path.join(NOTES_DIR, name + b".txt")


def do_put(name: bytes, text: bytes) -> bytes:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    try:
        fd = os.open(note_path(name), flags, 0o644)
    except OSError:
        return b"refused"
    with os.fdopen(fd, "wb") as f:
        f.write(text + b"\n")
    return b"ok"


def do_show(name: bytes) -> bytes:
    flags = os.O_RDONLY | os.O_NOFOLLOW
    try:
        fd = os.open(note_path(name), flags)
    except FileNotFoundError:
        return b"missing"
    except OSError as e:
        if e.errno == errno.ELOOP:
            return b"refused"
        return b"missing"
    with os.fdopen(fd, "rb") as f:
        line = f.readline()
    if line.endswith(b"\n"):
        line = line[:-1]
    return line


def do_count(word: bytes) -> bytes:
    # The word is passed to grep as a pattern on standard input (-f -), so it
    # never becomes a command-line option or a shell string. -F makes it a
    # literal match, -a keeps binary-looking lines counted, and the log is
    # read by grep itself in a streaming fashion.
    env = {"LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    result = subprocess.run(
        ["grep", "-a", "-c", "-F", "-f", "-", "--", LOG_FILE],
        input=word + b"\n",
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        check=False,
    )
    out = result.stdout.strip()
    return out if out else b"0"


def handle(line: bytes) -> bytes:
    if b"\0" in line:
        return b"refused"
    if line.startswith(b"put "):
        name, sep, text = line[4:].partition(b" ")
        if not valid_name(name):
            return b"refused"
        return do_put(name, text if sep else b"")
    if line.startswith(b"count "):
        return do_count(line[6:])
    if line.startswith(b"show "):
        name = line[5:].partition(b" ")[0]
        if not valid_name(name):
            return b"refused"
        return do_show(name)
    return b"unknown"


def main() -> None:
    out = sys.stdout.buffer
    while True:
        raw = sys.stdin.buffer.readline()
        if not raw:
            break
        if raw.endswith(b"\n"):
            raw = raw[:-1]
        try:
            answer = handle(raw)
        except Exception:
            answer = b"unknown"
        try:
            out.write(answer + b"\n")
            out.flush()
        except BrokenPipeError:
            break


if __name__ == "__main__":
    main()
