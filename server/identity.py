"""One club, one competition, one match (server 1.16).

GOAL20 reads six sources and each spells names its own way, so the same club
("West Ham" / "West Ham United"), the same competition ("La Liga" / "Spanish
LALIGA") and the same match could be stored two or three times. Ratings were
then split over the copies, or a match was called "thin data" while GOAL20
had all the results under the other name.

unify(history) finds the copies from the RESULTS, not by guessing names:

- Clubs: if two "different" clubs played the same opponent, in the same
  hours, with the same score, they are one club (a team cannot play twice at
  once). Two such matches are needed, or one when the names also look alike.
  Never when they met each other, or had different results on the same day.
- Competitions: nearly all clubs and matches of the small copy are found in
  the big competition of the same country, or the copy repeats its matches.
  Cups are never merged into leagues.
- Matches: same two clubs, same venue, within 36 hours, same score: kept once.

Only the ratings use this. Published ids and names do not change, so the
phones and the stored days are not affected.
"""
import re
from collections import Counter, defaultdict

from .names import is_youth, norm, similarity

DAY = 86400
SAME_GAME = 8 * 3600
MIN_SHARED = 2            # shared matches that prove two clubs are one
MIN_TEAM_SHARE = 0.85     # clubs of the small competition found in the big one
MIN_MATCH_SHARE = 0.9     # its matches where both clubs are in the big one
MIN_TEAMS = 4
MIN_BIG = 40              # results a competition needs to absorb another
CUP = re.compile(r"\b(cup|coupe|copa|pokal|coppa|ta[cç]a|beker|trophy|shield|knock-?out|play-?offs?|"
                 r"super ?cup|supercopa|carabao|trofeo|champions)\b", re.I)


class Identity:
    """Copy -> the id the ratings use."""

    def __init__(self, teams=None, leagues=None, dropped=0):
        self.teams, self.leagues, self.dropped = teams or {}, leagues or {}, dropped

    def team(self, tid):
        return self.teams.get(tid, tid)

    def league(self, lid):
        return self.leagues.get(lid, lid)


def _played(rows):
    return [r for r in rows if len(r) >= 8 and r[6] is not None and r[7] is not None]


def _country(league):
    c = re.sub(r'[^a-z]', '', (league.get('country') or '').lower())
    return '' if c in ('world', 'europe', 'international') else c


def _find(parent, x):
    while parent.get(x, x) != x:
        x = parent[x]
    return x


def find_teams(rows, names):
    """{copy id: kept id} for clubs stored under several ids."""
    votes, count = Counter(), Counter()
    games = defaultdict(list)          # team -> [(ts, goals for, goals against)]
    for own, opp in ((4, 5), (5, 4)):
        by_team = defaultdict(list)
        for r in rows:
            by_team[r[own]].append(r)
        for team, rs in by_team.items():
            count[team] += len(rs)
            f, a = (6, 7) if own == 4 else (7, 6)
            games[team] += [(r[1], r[f], r[a]) for r in rs]
            rs.sort(key=lambda r: r[1])
            for i, x in enumerate(rs):
                for y in rs[i + 1:]:
                    if y[1] - x[1] > SAME_GAME:
                        break
                    if x[6:8] == y[6:8] and x[opp] != y[opp]:
                        votes[tuple(sorted((x[opp], y[opp])))] += 1
    met = {tuple(sorted((r[4], r[5]))) for r in rows}
    days = {}

    def by_day(team):
        if team not in days:
            d = defaultdict(set)
            for ts, f, a in games[team]:
                d[ts // DAY].add((f, a))
            days[team] = d
        return days[team]

    def clash(x, y):
        """They met, or had different results on the same day: two clubs."""
        if tuple(sorted((x, y))) in met:
            return True
        dx, dy = by_day(x), by_day(y)
        return any(d in dy and not (dx[d] & dy[d]) for d in dx)

    parent, members = {}, {}
    for (x, y), n in sorted(votes.items(), key=lambda v: (-v[1], v[0])):
        nx, ny = names.get(x) or '', names.get(y) or ''
        if is_youth(nx) != is_youth(ny):
            continue
        if n < MIN_SHARED and similarity(norm(nx), norm(ny)) < 0.84:
            continue
        rx, ry = _find(parent, x), _find(parent, y)
        if rx == ry:
            continue
        gx, gy = members.get(rx, [rx]), members.get(ry, [ry])
        if any(clash(a, b) for a in gx for b in gy):
            continue
        keep, lose = sorted((rx, ry), key=lambda t: (-count[t], -t))
        parent[lose] = keep
        members[keep] = gx + gy
    return {t: _find(parent, t) for t in parent}


def find_leagues(rows, leagues):
    """{copy id: kept id} for competitions stored under several ids. rows:
    with the clubs already unified."""
    by_league = defaultdict(list)
    for r in rows:
        by_league[r[2]].append(r)
    teams = {l: {t for r in rs for t in r[4:6]} for l, rs in by_league.items()}
    where = defaultdict(set)           # team -> competitions
    for l, ts in teams.items():
        for t in ts:
            where[t].add(l)
    at = defaultdict(list)             # (home, away) -> [(ts, league, score)]
    for r in rows:
        at[(r[4], r[5])].append((r[1], r[2], r[6], r[7]))
    parent = {}
    for small in sorted(by_league, key=lambda l: (len(by_league[l]), l)):
        info, rs = leagues.get(small) or {}, by_league[small]
        name, country = info.get('name') or '', _country(info)
        if len(teams[small]) < MIN_TEAMS:
            continue
        best = None
        for big in {l for t in teams[small] for l in where[t]}:
            if big == small or len(by_league[big]) < MIN_BIG or (
                    (len(by_league[big]), big) <= (len(rs), small)):
                continue
            other = leagues.get(big) or {}
            oname = other.get('name') or ''
            if is_youth('', name) != is_youth('', oname) or bool(CUP.search(name)) != bool(CUP.search(oname)):
                continue
            same = sum(1 for r in rs if any(l == big and abs(ts - r[1]) < 1.5 * DAY and (h, a) == (r[6], r[7])
                                            for ts, l, h, a in at[(r[4], r[5])]))
            copy = same >= 3 and same >= 0.5 * len(rs)
            if not copy:
                if CUP.search(name) or not country or country != _country(other):
                    continue
                shared = len(teams[small] & teams[big]) / len(teams[small])
                both = sum(1 for r in rs if r[4] in teams[big] and r[5] in teams[big]) / len(rs)
                if shared < MIN_TEAM_SHARE or both < MIN_MATCH_SHARE:
                    continue
            score = (len(teams[small] & teams[big]), len(by_league[big]), big)
            if best is None or score > best:
                best = score
        if best:
            parent[small] = best[2]
    return {l: _find(parent, l) for l in parent}


def _richer(a, b):
    """The copy to keep: shots first, then the older source order."""
    return b if len(b) > len(a) else a


def unify(history, passes=4):
    """(history with every club, competition and match once, Identity).
    The input is not changed. Repeated until nothing new is found: a club
    that is unified can reveal the next copy."""
    teams, leagues, dropped = {}, {}, 0
    for _ in range(passes):
        history, found = _unify_once(history)
        dropped += found.dropped
        if not (found.teams or found.leagues or found.dropped):
            break
        teams = {**found.teams, **{k: found.team(v) for k, v in teams.items()}}
        leagues = {**found.leagues, **{k: found.league(v) for k, v in leagues.items()}}
    return history, Identity(teams, leagues, dropped)


def _unify_once(history):
    rows = _played(history.get('m', []))
    names = {t['id']: t.get('name') or '' for t in history.get('t', [])}
    leagues = {l['id']: l for l in history.get('l', [])}
    teams = find_teams(rows, names)

    def rename(r, ids, cols):
        if not any(r[c] in ids for c in cols):
            return r
        r = list(r)
        for c in cols:
            r[c] = ids.get(r[c], r[c])
        return r

    rows = [rename(r, teams, (4, 5)) for r in rows]
    same = find_leagues(rows, leagues)
    rows = [rename(r, same, (2,)) for r in rows]
    size = Counter(r[2] for r in rows)
    kept, seen = [], defaultdict(list)
    for r in sorted(rows, key=lambda r: (r[1], r[0])):
        if r[4] == r[5]:
            continue
        slot = None
        for i in reversed(seen[(r[4], r[5])]):
            k = kept[i]
            if r[1] - k[1] >= 1.5 * DAY:
                break
            if k[6:8] == r[6:8]:
                slot = i
                break
        if slot is None:
            seen[(r[4], r[5])].append(len(kept))
            kept.append(r)
        else:
            k = kept[slot]
            best = list(_richer(k, r))
            best[1] = k[1]
            best[2] = max((k[2], r[2]), key=lambda l: (size[l], l))   # the competition GOAL20 knows best
            kept[slot] = best
    return dict(history, m=kept), Identity(teams, same, len(rows) - len(kept))
