"""Notes keeper for untrusted requests read from standard input.

Every request is one line on stdin; every answer is one line on stdout.
"""

import os
import subprocess
import sys

NOTES_DIR = b"notes"
LOG_FILE = "log.txt"
GREP_ENV = {"LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")}


def valid_name(name: bytes) -> bool:
    """A name is usable only if it is non-empty and has no slash.

    Without a slash the file is always notes/NAME.txt, directly inside notes.
    """
    return len(name) > 0 and b"/" not in name and b"\0" not in name


def note_path(name: bytes) -> bytes:
    return NOTES_DIR + b"/" + name + b".txt"


def do_put(rest: bytes) -> bytes:
    name, _, text = rest.partition(b" ")
    if not valid_name(name):
        return b"refused"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    try:
        fd = os.open(note_path(name), flags, 0o644)
        with os.fdopen(fd, "wb") as f:
            f.write(text + b"\n")
    except OSError:
        return b"refused"
    return b"ok"


def do_show(rest: bytes) -> bytes:
    name = rest.partition(b" ")[0]
    if not valid_name(name):
        return b"refused"
    try:
        fd = os.open(note_path(name), os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f:
            line = f.readline()
    except OSError:
        return b"missing"
    return line[:-1] if line.endswith(b"\n") else line


def do_count(word: bytes) -> bytes:
    args: list[str | bytes] = ["grep", "-a", "-F", "-c", "-e", word, "--", LOG_FILE]
    result = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=GREP_ENV,
        check=False,
    )
    digits = result.stdout.strip()
    return digits if digits.isdigit() else b"0"


def handle(line: bytes) -> bytes:
    if b"\0" in line:
        return b"refused"
    if line.startswith(b"put "):
        return do_put(line[4:])
    if line.startswith(b"show "):
        return do_show(line[5:])
    if line.startswith(b"count "):
        return do_count(line[6:])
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
