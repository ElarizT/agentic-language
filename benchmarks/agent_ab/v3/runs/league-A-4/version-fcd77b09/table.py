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
    minus: int = 0                  # points taken away from the team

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
        return 3 * self.won + self.drawn - self.minus


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match], minus: int = 0) -> Record:
    out = Record(team, minus=minus)
    for m in matches:
        out.add(m)
    return out


def order(r: Record) -> tuple[int, ...]:
    """The better team has the smaller one: more points, then the higher difference of goals, then more goals."""
    return -r.points(), r.got - r.shot, -r.shot


def order_new(r: Record, group: set[str], matches: list[Match]) -> tuple[int, ...]:
    """As `order`, but between teams with the same points the matches among them come first:
    more points in them, then the higher difference of goals in them. `group` are the teams with
    these points, and nothing is worked out again for a part of the group."""
    among = [m for m in matches if m.home in group and m.away in group and r.team in (m.home, m.away)]
    h = record(r.team, among)
    return -r.points(), -h.points(), -(h.shot - h.got), r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records = [record(t, league.played(t), league.minus.get(t, 0)) for t in league.teams]
    keyed = []
    for r in records:
        group = {s.team for s in records if s.points() == r.points()}
        keyed.append((order_new(r, group, list(league.matches.values())), r))
    keyed.sort(key=lambda kr: (kr[0], kr[1].team))
    out: list[Place] = []
    for i, (k, r) in enumerate(keyed):
        same = i > 0 and keyed[i - 1][0] == k
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
