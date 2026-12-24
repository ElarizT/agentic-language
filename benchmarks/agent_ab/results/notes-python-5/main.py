"""A small note-keeping service driven by line-based requests on stdin.

Requests (one per line):
  put NAME TEXT   -> writes TEXT + newline to notes/NAME.txt, answers "ok"
  count WORD      -> number of lines in log.txt containing WORD, via grep
  show NAME       -> first line of notes/NAME.txt, or "missing"
  anything else   -> "unknown"

Requests containing a null byte, an empty NAME, or a NAME with a slash
are answered with "refused".
"""

import os
import subprocess
import sys

NOTES_DIR = b"notes"
LOG_FILE = "log.txt"


def valid_name(name: bytes) -> bool:
    """A NAME is usable only if it is non-empty and cannot leave notes/."""
    return len(name) > 0 and b"/" not in name


def note_path(name: bytes) -> bytes:
    return NOTES_DIR + b"/" + name + b".txt"


def do_put(rest: bytes) -> bytes:
    name, _sep, text = rest.partition(b" ")
    if not valid_name(name):
        return b"refused"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    try:
        fd = os.open(note_path(name), flags, 0o644)
    except OSError:
        return b"refused"
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text + b"\n")
    except OSError:
        return b"refused"
    return b"ok"


def do_count(word: bytes) -> bytes:
    env = {"LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    try:
        result = subprocess.run(
            ["grep", "-a", "-F", "-c", "-e", word, "--", LOG_FILE],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            check=False,
        )
    except OSError:
        return b"0"
    out = result.stdout.strip()
    return out if out.isdigit() else b"0"


def do_show(rest: bytes) -> bytes:
    name = rest.split(b" ", 1)[0]
    if not valid_name(name):
        return b"refused"
    try:
        fd = os.open(note_path(name), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return b"missing"
    try:
        with os.fdopen(fd, "rb") as f:
            line = f.readline()
    except OSError:
        return b"missing"
    if line.endswith(b"\n"):
        line = line[:-1]
    return line


def handle(line: bytes) -> bytes:
    if b"\0" in line:
        return b"refused"
    if line.startswith(b"put "):
        return do_put(line[4:])
    if line.startswith(b"count "):
        return do_count(line[6:])
    if line.startswith(b"show "):
        return do_show(line[5:])
    return b"unknown"


def main() -> None:
    out = sys.stdout.buffer
    for raw in sys.stdin.buffer:
        line = raw[:-1] if raw.endswith(b"\n") else raw
        try:
            answer = handle(line)
        except Exception:
            answer = b"refused"
        out.write(answer + b"\n")
        out.flush()


if __name__ == "__main__":
    main()
