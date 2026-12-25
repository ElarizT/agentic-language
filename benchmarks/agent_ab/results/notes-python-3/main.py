"""Notes keeper for untrusted users. Reads requests from stdin, one per line."""

import errno
import os
import shutil
import subprocess
import sys

NOTES_DIR = b"notes"
LOG_FILE = b"log.txt"


def do_put(rest: bytes) -> bytes:
    name, _, text = rest.partition(b" ")
    if not name or b"/" in name:
        return b"refused"
    path = os.path.join(NOTES_DIR, name + b".txt")
    try:
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW,
            0o644,
        )
    except OSError:
        return b"refused"
    with os.fdopen(fd, "wb") as f:
        f.write(text + b"\n")
    return b"ok"


def do_show(rest: bytes) -> bytes:
    name = rest.partition(b" ")[0]
    if not name or b"/" in name:
        return b"refused"
    path = os.path.join(NOTES_DIR, name + b".txt")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return b"missing"
    except OSError as err:
        if err.errno in (errno.ENOTDIR, errno.EISDIR):
            return b"missing"
        return b"refused"
    try:
        with os.fdopen(fd, "rb") as f:
            line = f.readline()
    except IsADirectoryError:
        return b"missing"
    if line.endswith(b"\n"):
        line = line[:-1]
    return line


def do_count(word: bytes) -> bytes:
    grep = os.fsencode(shutil.which("grep") or "/usr/bin/grep")
    result = subprocess.run(
        [grep, b"-a", b"-F", b"-c", b"-e", word, b"--", LOG_FILE],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"LC_ALL": "C"},
    )
    out = result.stdout.strip()
    if not out.isdigit():
        return b"refused"
    return out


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
