import subprocess
import sys


def path(name):
    return None if name == "" or "/" in name else f"notes/{name}.txt"


def answer(line):
    word, space, rest = line.partition(" ")
    if not space or word not in ("put", "count", "show"):
        return "unknown"
    if "\0" in rest:
        return "refused"
    if word == "count":
        return subprocess.run(["grep", "-c", "-F", "-e", rest, "--", "log.txt"], capture_output=True, text=True).stdout.strip()
    name, _, text = rest.partition(" ") if word == "put" else (rest, "", "")
    file = path(name)
    if file is None:
        return "refused"
    if word == "put":
        with open(file, "w") as f:
            f.write(text + "\n")
        return "ok"
    try:
        with open(file) as f:
            return f.readline().rstrip("\n")
    except FileNotFoundError:
        return "missing"


for line in sys.stdin.read().split("\n")[:-1]:
    print(answer(line), flush=True)
