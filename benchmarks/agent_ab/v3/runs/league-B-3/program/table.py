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
    taken: int = 0      # points taken away from the team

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


def head_to_head(team: str, group: list[str], matches: list[Match]) -> tuple[int, int]:
    """Points and difference of goals in the matches that the team played against the others of its group."""
    points = diff = 0
    for m in matches:
        if m.home in group and m.away in group and team in (m.home, m.away):
            shot, got = m.of(team)
            points += 3 if shot > got else 1 if shot == got else 0
            diff += shot - got
    return points, diff


def order(r: Record, h: tuple[int, int]) -> tuple[int, ...]:
    """The better team has the smaller one: more points, then in the matches between the teams with that many points
    more points and a higher difference of goals, then the higher difference of goals, then more goals."""
    return -r.points(), -h[0], -h[1], r.got - r.shot, -r.shot


def table(league: League) -> list[Place]:
    """The best first. Teams that are equal in everything share a place, and stand there by their names."""
    records = [record(t, league.played(t), league.minus.get(t, 0)) for t in league.teams]
    matches = list(league.matches.values())
    keyed = []
    for r in records:
        group = [s.team for s in records if s.points() == r.points()]
        keyed.append((order(r, head_to_head(r.team, group, matches)), r.team, r))
    keyed.sort(key=lambda k: (k[0], k[1]))
    out: list[Place] = []
    for i, (o, _, r) in enumerate(keyed):
        same = i > 0 and keyed[i - 1][0] == o
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
