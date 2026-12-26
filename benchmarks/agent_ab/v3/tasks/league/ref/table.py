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
    minus: int = 0          # points that were taken away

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
        return 3 * self.won + self.drawn - self.minus


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match]) -> Record:
    out = Record(team)
    for m in matches:
        out.add(m)
    return out


def order(r: Record, direct: Record) -> tuple[int, ...]:
    """The better team has the smaller one: more points, then more points and the higher difference of goals in the
    matches between all teams with these points, then the higher difference of all goals, then more goals."""
    return -r.points(), -direct.points(), direct.got - direct.shot, r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records = [record(t, league.played(t)) for t in league.teams]
    for r in records:
        r.minus = league.minus.get(r.team, 0)
    keys: dict[str, tuple[int, ...]] = {}
    for r in records:
        equal = {x.team for x in records if x.points() == r.points()}
        keys[r.team] = order(r, record(r.team, [m for m in league.played(r.team) if {m.home, m.away} <= equal]))
    records.sort(key=lambda r: (keys[r.team], r.team))
    out: list[Place] = []
    for i, r in enumerate(records):
        same = i > 0 and keys[records[i - 1].team] == keys[r.team]
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
