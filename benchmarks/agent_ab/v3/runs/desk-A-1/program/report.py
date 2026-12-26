"""The answers to questions. They change nothing."""
from clock import show
from desk import Desk, Ticket, verdict
from event import Event


def running(desk: Desk) -> list[Ticket]:
    """The tickets whose clock runs, the one that is due first at the top; of two at the same time, the older one."""
    for k in desk.tickets.values():
        desk.refresh(k)
    return sorted((k for k in desk.tickets.values() if k.since is not None), key=lambda k: k.due)


def waiting(desk: Desk) -> list[Ticket]:
    """The tickets that wait, the one with the least time left at the top; of two with the same, the older one."""
    return sorted((k for k in desk.tickets.values() if k.since is None), key=lambda k: k.limit - k.used)


def table(desk: Desk, t: int) -> list[str]:
    rows = [f"{k.name} due {show(k.due)}" for k in running(desk)]
    rows += [f"{k.name} waits, {verdict(desk.left(k, t))}" for k in waiting(desk)]
    return rows


def work(desk: Desk, person: str, t: int) -> int:
    """How long this person has had tickets whose clock ran, in seconds of working time."""
    now = sum(desk.cal.between(k.since, t) for k in desk.tickets.values() if k.person == person and k.since is not None)
    return desk.spent.get(person, 0) + now


def answer(desk: Desk, e: Event) -> list[str]:
    if e.verb == "left":
        return [verdict(desk.left(desk.ticket(e.words[0]), e.time))]
    if e.verb == "next":
        return [next((k.name for k in running(desk) if k.person == e.words[0]), "none")]
    if e.verb == "work":
        return [str(work(desk, e.words[0], e.time))]
    if e.verb == "sum":
        return [f"{desk.done} done, {desk.late} late, {len(desk.tickets)} open"]
    return table(desk, e.time)
