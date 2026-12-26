"""The answers to questions. They change nothing."""
from command import Command, number
from league import League
from table import Place, record, table


def letter(shot: int, got: int) -> str:
    return "W" if shot > got else "D" if shot == got else "L"


def row(p: Place) -> str:
    r = p.record
    return f"{p.rank}. {r.team} {r.played()} {r.won}-{r.drawn}-{r.lost} {r.shot}:{r.got} {r.points()}"


def form(league: League, team: str) -> str:
    """The last five matches of a team, the newest last."""
    last = league.played(league.team(team))[-5:]
    return "".join(letter(*m.of(team)) for m in last) or "none"


def info(league: League, team: str) -> list[str]:
    """How a team does at home and away, and its place."""
    all = league.played(league.team(team))
    home = record(team, [m for m in all if m.home == team])
    away = record(team, [m for m in all if m.away == team])
    place = next(p for p in table(league) if p.record.team == team)
    return [f"{team}: place {place.rank} of {len(league.teams)}, {place.record.points()} points"] + [
        f"{where} {r.won}-{r.drawn}-{r.lost} {r.shot}:{r.got}" for where, r in (("home", home), ("away", away))]


def best(league: League, n: int) -> list[str]:
    """The teams with the most goals; if it is the same number, by their names."""
    goals = sorted((-record(t, league.played(t)).shot, t) for t in league.teams)
    return [f"{t} {-g}" for g, t in goals[:n] if g < 0]


def still_open(league: League) -> list[str]:
    """How many matches each team has still to play: everybody plays everybody else at home and away."""
    all = 2 * (len(league.teams) - 1)
    return [f"{t} {all - len(league.played(t))}" for t in league.teams if len(league.played(t)) < all]


def leader(league: League) -> str:
    """Who has the most points: all of them in the order of the table; if it is one team, how many points it is ahead of the next most."""
    places = table(league)
    if not places:
        return ""
    top = max(p.record.points() for p in places)
    first = [p.record for p in places if p.record.points() == top]
    if len(first) == 1 and len(places) > 1:
        next_most = max(p.record.points() for p in places if p.record.team != first[0].team)
        return f"{first[0].team} by {top - next_most}"
    return " ".join(r.team for r in first)


def answer(league: League, c: Command) -> list[str]:
    if c.verb == "table":
        return [row(p) for p in table(league)]
    if c.verb == "form":
        return [form(league, c.words[0])]
    if c.verb == "team-info":
        return info(league, c.words[0])
    if c.verb == "match":
        m = league.match(c.words[0], c.words[1])
        return [f"{m.home} {m.goals[0]}:{m.goals[1]} {m.away}"]
    if c.verb == "best":
        return best(league, number(c.words[0], 1)) or ["none"]
    if c.verb == "open":
        return still_open(league) or ["none"]
    return [leader(league) or "none"]
