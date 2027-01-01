"""From whistles to rallies (docs/spec/detection.md). Numbers in, numbers out: no files, no downloading."""
import math
from typing import NamedTuple

DOUBLE = 2.0  # two whistles this close are one signal
SHORTEST_RALLY, LONGEST_RALLY = 2.0, 60.0  # seconds, serve whistle to end whistle
SHORTEST_PAUSE = 4.0  # end whistle to the next serve whistle
MISSED = -7.0  # what a whistle the camera didn't hear costs a reading of the match


class Rally(NamedTuple):
    start: float  # the serve whistle
    end: float  # the whistle that ended the point
    why: str = ""


def signals(whistles):
    """(start, end) of each whistle signal, with a double whistle counted once."""
    found = []
    for whistle in sorted(whistles):
        if found and whistle.start - found[-1][1] < DOUBLE:
            found[-1][1] = max(found[-1][1], whistle.end)
        else:
            found.append([whistle.start, whistle.end])
    return found


def _bell(x, middle, spread):
    return -math.log(x * spread * 2.5066) - math.log(x / middle) ** 2 / (2 * spread**2)


def usual_pause(gaps):
    """The pause a referee leaves between points is steady and a rally's length isn't, so the most common gap is the pause."""
    gaps = [g for g in gaps if SHORTEST_PAUSE <= g <= 30]
    if len(gaps) < 8:
        return 10.0
    return max(gaps, key=lambda g: sum(1 for other in gaps if abs(other - g) <= 1.5))


def label(found):
    """Names each signal "serve" or "end": the likeliest reading of the whole match (a Viterbi path)."""
    if len(found) < 2:
        return []
    pause = usual_pause([b[0] - a[1] for a, b in zip(found, found[1:])])

    def rally(gap):
        return _bell(gap, 8.0, 0.7) if SHORTEST_RALLY <= gap <= LONGEST_RALLY else -math.inf

    def wait(gap):
        if gap < SHORTEST_PAUSE:
            return -math.inf
        # Mostly the steady pause; now and then a timeout or a chased ball
        return math.log(0.85 * math.exp(_bell(gap, pause, 0.18)) + 0.15 * math.exp(_bell(gap, 25.0, 0.8)))

    def step(before, after, gap):
        if before == "serve" and after == "end":
            return rally(gap)
        if before == "end" and after == "serve":
            return wait(gap)
        if before == "serve":  # the end whistle wasn't heard: a rally, then a pause
            return MISSED + wait(max(gap - 8.0, SHORTEST_PAUSE))
        return MISSED + rally(min(max(gap - pause, SHORTEST_RALLY), LONGEST_RALLY))  # the serve whistle wasn't heard

    # A match starts on a serve and stops on an end whistle: anything else means a whistle wasn't heard
    best = [{"serve": (0.0, None), "end": (MISSED, None)}]
    for i in range(1, len(found)):
        gap = found[i][0] - found[i - 1][1]
        best.append({name: max((best[i - 1][prev][0] + step(prev, name, gap), prev) for prev in ("serve", "end")) for name in ("serve", "end")})
    name = max(best[-1], key=lambda k: best[-1][k][0] + (MISSED if k == "serve" else 0))
    names = [name]
    for i in range(len(found) - 1, 0, -1):
        name = best[i][name][1]
        names.append(name)
    return list(reversed(names))


def find_rallies(whistles):
    """Every rally in a match, in order: each serve whistle that is followed by an end whistle."""
    found = signals(whistles)
    names = label(found)
    return [
        Rally(found[i][1], found[i + 1][0])
        for i in range(len(found) - 1)
        if names[i] == "serve" and names[i + 1] == "end"
    ]


def rank(rallies):
    """Longest first: a long rally is the one worth watching."""
    return [r._replace(why=f"{r.end - r.start:.0f} second rally") for r in sorted(rallies, key=lambda r: r.start - r.end)]
