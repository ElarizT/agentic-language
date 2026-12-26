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
    penalty: int = 0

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


def head_to_head(league: League, group: list[str]) -> dict[str, tuple[int, int]]:
    """Points and difference of goals of each team of the group, in the matches between the teams of the group only."""
    out = {t: (0, 0) for t in group}
    for m in league.matches.values():
        if m.home in out and m.away in out:
            for t in (m.home, m.away):
                shot, got = m.of(t)
                pts, diff = out[t]
                out[t] = (pts + (3 if shot > got else 1 if shot == got else 0), diff + shot - got)
    return out


def table(league: League) -> list[Place]:
    """The best first. More points, then (among teams with the same points, once for all of them) the matches
    between them, then the difference of goals and the goals of all matches. Teams that are equal in everything
    share a place, and stand there by their names."""
    records = []
    for t in league.teams:
        r = record(t, league.played(t))
        r.penalty = league.penalty.get(t, 0)
        records.append(r)
    groups: dict[int, list[str]] = {}
    for r in records:
        groups.setdefault(r.points(), []).append(r.team)
    within = {p: head_to_head(league, g) for p, g in groups.items()}

    def key(r: Record) -> tuple[int, ...]:
        pts, diff = within[r.points()][r.team]
        return -r.points(), -pts, -diff, r.got - r.shot, -r.shot

    ordered = sorted(((key(r), r) for r in records), key=lambda kr: (kr[0], kr[1].team))
    out: list[Place] = []
    for i, (k, r) in enumerate(ordered):
        same = i > 0 and ordered[i - 1][0] == k
        out.append(Place(out[-1].rank if same else i + 1, r))
    return out
