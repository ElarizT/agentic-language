"""Reads the log from standard input and answers each event."""
import sys

from event import Event, Refused, parse
from jobs import Queue
from report import rows


def answer(queue: Queue, e: Event) -> list[str]:
    queue.tick(e.time)
    queue.expire()
    if e.verb == "add":
        tries = int(e.args[1]) if len(e.args) == 2 else None
        return [queue.add(e.args[0], tries)]
    if e.verb == "revive":
        return [queue.revive(e.args[0])]
    if e.verb == "take":
        return [queue.take(e.args[0])]
    if e.verb == "done":
        return [queue.done(e.args[0], e.args[1])]
    if e.verb == "fail":
        return [queue.fail(e.args[0], e.args[1])]
    if e.verb == "beat":
        return [queue.beat(e.args[0], e.args[1])]
    return rows(queue)


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    queue = Queue()
    for line in sys.stdin:
        try:
            for row in answer(queue, parse(line.rstrip("\n"))):
                print(row)
        except Refused as e:
            print(f"error: {e}")


main()
