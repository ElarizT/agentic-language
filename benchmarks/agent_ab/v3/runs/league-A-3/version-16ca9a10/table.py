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
    taken: int = 0                  # points taken away by `minus`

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
        """3 for a win and 1 for a draw, less the points taken away."""
        return 3 * self.won + self.drawn - self.taken


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match], taken: int = 0) -> Record:
    out = Record(team, taken=taken)
    for m in matches:
        out.add(m)
    return out


def head(team: str, group: set[str], matches: list[Match]) -> tuple[int, int]:
    """Points and difference of goals of a team in the matches between the teams of its group only."""
    points = 0
    diff = 0
    for m in matches:
        if m.home in group and m.away in group and team in (m.home, m.away):
            shot, got = m.of(team)
            points += 3 if shot > got else 1 if shot == got else 0
            diff += shot - got
    return points, diff


def order(r: Record, h: tuple[int, int]) -> tuple[int, ...]:
    """The better team has the smaller one: more points, then the matches between the equal teams
    (points, then difference of goals), then the difference of goals, then more goals."""
    return -r.points(), -h[0], -h[1], r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records = [record(t, league.played(t), league.taken.get(t, 0)) for t in league.teams]
    played = list(league.matches.values())
    keys: dict[str, tuple[int, ...]] = {}
    for r in records:
        group = {x.team for x in records if x.points() == r.points()}
        keys[r.team] = order(r, head(r.team, group, played))
    records.sort(key=lambda r: (keys[r.team], r.team))
    out: list[Place] = []
    for i, r in enumerate(records):
        same = i > 0 and keys[records[i - 1].team] == keys[r.team]
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
