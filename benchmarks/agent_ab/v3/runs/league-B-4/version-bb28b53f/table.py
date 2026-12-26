"""The table: who is where, and why."""
from dataclasses import dataclass

from league import League, Match


@dataclass
class Record:
    """What a team has done in some matches."""
    team: str
    won: int = 0
    drawn: int = 0
    lost: int = 0
    shot: int = 0
    got: int = 0

    def add(self, m: Match) -> None:
        shot, got = m.of(self.team)
        self.won += shot > got
        self.drawn += shot == got
        self.lost += shot < got
        self.shot += shot
        self.got += got

    def played(self) -> int:
        return self.won + self.drawn + self.lost

    def points(self) -> int:
        """3 for a win and 1 for a draw."""
        return 3 * self.won + self.drawn


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match]) -> Record:
    out = Record(team)
    for m in matches:
        out.add(m)
    return out


def order(r: Record) -> tuple[int, ...]:
    """The better team has the smaller one: more points, then the higher difference of goals, then more goals."""
    return -r.points(), r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records = sorted((record(t, league.played(t)) for t in league.teams), key=lambda r: (order(r), r.team))
    out: list[Place] = []
    for i, r in enumerate(records):
        same = i > 0 and order(records[i - 1]) == order(r)
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
