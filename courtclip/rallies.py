"""From whistles, and how much the picture moves, to rallies (docs/spec/detection.md). Numbers in, numbers out: no files."""
import math
from bisect import bisect_left
from itertools import accumulate
from statistics import median, pstdev
from typing import NamedTuple

DOUBLE = 2.0  # two whistles this close are one signal
SHORTEST_RALLY, LONGEST_RALLY = 2.0, 60.0  # seconds, serve whistle to end whistle
SHORTEST_PAUSE = 4.0  # end whistle to the next serve whistle
MISSED = -7.0  # what a whistle the camera didn't hear costs a reading of the match
OTHER = -3.5  # what it costs to leave a whistle out: the next court's referee, or a second toot
LONG = 2.0  # how much a whistle's length changes that cost: the next court's whistles are heard shorter (Mike's match, Jan 2)
CHEAPEST = -2.5  # but never cheaper than this: cheaper, and a referee who blows short for a while loses real rallies
LOOK_BACK = 4  # how many whistles in a row may be left out
STILL = 0.45  # under this share of its usual movement, the picture is still: everyone is waiting for a serve


class Rally(NamedTuple):
    start: float  # the serve whistle
    end: float  # the whistle that ended the point
    doubt: bool = False  # everyone stood still partway through: likely two points, or a pause
    why: str = ""


def usual_movement(movement):
    """What the picture's movement is measured against: its middle value over the match. None without a picture, or with one
    that never moves (a frozen camera says nothing about the players)."""
    if movement is None or len(movement[0]) < 10:
        return None
    return median(movement[1]) or None


def stillness(times, moved, usual, start, end, window=1.5):
    """The quietest `window` seconds of the picture between `start` and `end`, against `usual`: 0.1 is very still, 1 is as
    busy as usual. None when the picture wasn't read there."""
    if not usual or end - start < window:
        return None
    quietest, at = None, start
    while at + window <= end + 1e-9:
        a, b = bisect_left(times, at), bisect_left(times, at + window)
        if b - a >= 3:
            value = sum(moved[a:b]) / (b - a)
            quietest = value if quietest is None else min(quietest, value)
        at += 0.25
    return None if quietest is None else quietest / usual


def signals(whistles, movement=None):
    """[start, end, how still the picture gets around it, its longest toot] for each whistle signal, a double whistle counted once."""
    found = []
    for whistle in sorted(whistles):
        if found and whistle.start - found[-1][1] < DOUBLE:
            found[-1][1] = max(found[-1][1], whistle.end)
            found[-1][3] = max(found[-1][3], whistle.end - whistle.start)
        else:
            found.append([whistle.start, whistle.end, None, whistle.end - whistle.start])
    usual = usual_movement(movement)
    if usual:
        for signal in found:
            # Players settle a little before the serve whistle and serve a few seconds after it
            signal[2] = stillness(*movement, usual, signal[1] - 2, signal[1] + 4)
    return found


def _bell(x, middle, spread):
    return -math.log(x * spread * 2.5066) - math.log(x / middle) ** 2 / (2 * spread**2)


def usual_pause(gaps):
    """The pause a referee leaves between points is steadier than a rally's length, so the most common gap is the pause."""
    gaps = [g for g in gaps if SHORTEST_PAUSE <= g <= 30]
    if len(gaps) < 8:
        return 10.0
    return max(gaps, key=lambda g: sum(1 for other in gaps if abs(other - g) <= 1.5))


def _leans_serve(still):
    """Players freeze for a serve and not after a point: how far a signal's stillness tips it towards "serve"."""
    if still is None:
        return 0.0
    # Set on one real match: its whistles fell into two heaps, under 0.45 and over 0.7
    return 4.0 if still < 0.35 else 2.0 if still < 0.55 else -1.0 if still < 0.75 else -2.0


def label(found):
    """Names each signal "serve", "end" or "other": the likeliest reading of the whole match (a Viterbi path)."""
    if not found:
        return []
    pause = usual_pause([b[0] - a[1] for a, b in zip(found, found[1:])])

    # A whistle shorter than this match's usual one is cheap to leave out, a longer one dear. Within 2 spreads: one very
    # long whistle mustn't decide a match. The spread is never taken for under 0.3 s: where one referee blows them all
    # about alike, a tenth of a second must not tell them apart
    lengths = [signal[3] for signal in found]
    middle, spread = median(lengths), max(pstdev(lengths), 0.3)
    skip = [min(CHEAPEST, OTHER - LONG * min(2.0, max(-2.0, (length - middle) / spread))) for length in lengths]
    skipped = [0.0, *accumulate(skip)]  # skipped[j] - skipped[i]: what leaving out signals i up to j costs

    def rally(gap):
        return _bell(gap, 8.0, 0.7) if SHORTEST_RALLY <= gap <= LONGEST_RALLY else -math.inf

    def wait(gap):
        if gap < SHORTEST_PAUSE:
            return -math.inf
        # Mostly the usual pause; now and then a timeout or a chased ball
        return math.log(0.85 * math.exp(_bell(gap, pause, 0.18)) + 0.15 * math.exp(_bell(gap, 25.0, 0.8)))

    def step(before, after, gap):
        if before == "serve" and after == "end":
            return rally(gap)
        if before == "end" and after == "serve":
            return wait(gap)
        if before == "serve":  # the end whistle wasn't heard: a rally, then a pause
            return MISSED + wait(max(gap - 8.0, SHORTEST_PAUSE))
        return MISSED + rally(min(max(gap - pause, SHORTEST_RALLY), LONGEST_RALLY))  # the serve whistle wasn't heard

    # best[i][name] = (score of the best reading that names signal i `name`, the (signal, name) before it)
    best = []
    for i, (start, _, still, _) in enumerate(found):
        best.append({})
        for name in ("serve", "end"):
            # A match starts on a serve and stops on an end whistle: anything else means a whistle wasn't heard
            ways = [((0.0 if name == "serve" else MISSED) + skipped[i], None)]
            for j in range(max(0, i - LOOK_BACK), i):
                for before in ("serve", "end"):
                    ways.append((best[j][before][0] + step(before, name, start - found[j][1]) + skipped[i] - skipped[j + 1], (j, before)))
            score, came_from = max(ways, key=lambda way: way[0])
            best[i][name] = (score + _leans_serve(still) / 2 * (1 if name == "serve" else -1), came_from)
    last = len(found) - 1
    at = max(
        ((i, name) for i in range(len(found)) for name in ("serve", "end")),
        key=lambda k: best[k[0]][k[1]][0] + skipped[last + 1] - skipped[k[0] + 1] + (MISSED if k[1] == "serve" else 0),
    )
    names = ["other"] * len(found)
    while at:
        names[at[0]] = at[1]
        at = best[at[0]][at[1]][1]
    return names


def find_rallies(whistles, movement=None):
    """Every rally in a match, in order: each serve whistle that is followed by an end whistle.

    `movement` is (times, how much of the picture moved at each). With it, whistles are told apart by what the players do
    around them; without it, by their spacing alone.
    """
    found = signals(whistles, movement)
    names = label(found)
    kept = [i for i, name in enumerate(names) if name != "other"]
    usual = usual_movement(movement)
    rallies = []
    for a, b in zip(kept, kept[1:]):
        if names[a] == "serve" and names[b] == "end":
            start, end = found[a][1], found[b][0]
            # Past the wait for the serve, nobody stands still in a rally
            inside = stillness(*movement, usual, start + 5, end - 1) if usual else None
            rallies.append(Rally(start, end, inside is not None and inside < STILL))
    return rallies


def rank(rallies):
    """Longest first: a long rally is the one worth watching. Doubtful ones go last."""
    ordered = sorted(rallies, key=lambda r: (r.doubt, r.start - r.end))
    return [r._replace(why=f"{r.end - r.start:.0f} second rally" + (", maybe two points" if r.doubt else "")) for r in ordered]
