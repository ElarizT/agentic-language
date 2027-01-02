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
    taken: int = 0      # points taken away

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
        """3 for a win and 1 for a draw, less those taken away."""
        return 3 * self.won + self.drawn - self.taken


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
    """The better team has the smaller one: more points; then more points and the higher difference of goals in
    `direct`, the matches against the teams with as many points; then the difference of goals and the goals of all."""
    return -r.points(), -direct.points(), direct.got - direct.shot, r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records: list[Record] = []
    level: dict[int, set[str]] = {}         # the teams with each number of points
    for t in league.teams:
        r = record(t, league.played(t))
        r.taken = league.taken.get(t, 0)
        records.append(r)
        level.setdefault(r.points(), set()).add(t)
    keys: dict[str, tuple[int, ...]] = {}
    for r in records:
        among = level[r.points()]
        direct = record(r.team, [m for m in league.played(r.team) if m.home in among and m.away in among])
        keys[r.team] = order(r, direct)
    records.sort(key=lambda r: (keys[r.team], r.team))
    out: list[Place] = []
    for i, r in enumerate(records):
        same = i > 0 and keys[records[i - 1].team] == keys[r.team]
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
