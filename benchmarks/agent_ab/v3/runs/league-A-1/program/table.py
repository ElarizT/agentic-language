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
    penalty: int = 0                # points taken away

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
        """3 for a win and 1 for a draw, less what was taken away."""
        return 3 * self.won + self.drawn - self.penalty


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match]) -> Record:
    out = Record(team)
    for m in matches:
        out.add(m)
    return out


def head_to_head(team: str, matches: list[Match]) -> tuple[int, int]:
    """The points and the difference of goals of a team in the matches among the teams that have as many points."""
    points = gd = 0
    for m in matches:
        shot, got = m.of(team)
        points += 3 if shot > got else 1 if shot == got else 0
        gd += shot - got
    return points, gd


def order(r: Record, h2h: tuple[int, int]) -> tuple[int, ...]:
    """The better team has the smaller one: more points, then more points and the higher difference of goals
    in the matches among the teams with the same points, then the higher difference of goals, then more goals."""
    return -r.points(), -h2h[0], -h2h[1], r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records = {t: record(t, league.played(t)) for t in league.teams}
    for t, r in records.items():
        r.penalty = league.penalty(t)
    keys: dict[str, tuple[int, ...]] = {}
    for t in league.teams:
        r = records[t]
        among = [m for m in league.played(t)
                 if records[m.away if m.home == t else m.home].points() == r.points()]
        keys[t] = order(r, head_to_head(t, among))
    ranked = sorted(league.teams, key=lambda t: (keys[t], t))
    out: list[Place] = []
    for i, t in enumerate(ranked):
        same = i > 0 and keys[ranked[i - 1]] == keys[t]
        out.append(Place(out[-1].rank if same else i + 1, records[t]))
    return out
