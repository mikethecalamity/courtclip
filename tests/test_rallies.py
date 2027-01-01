import unittest

from courtclip.rallies import find_rallies, rank, signals
from courtclip.whistles import Whistle


def match(rally_lengths, pause=9.0, start=10.0):
    """Serve and end whistles for rallies of these lengths, with a steady pause between points."""
    whistles, t = [], start
    for length in rally_lengths:
        whistles += [Whistle(t, t + 0.5, 3700, 40), Whistle(t + 0.5 + length, t + 0.9 + length, 3700, 40)]
        t += 0.9 + length + pause
    return whistles


LENGTHS = [6, 3, 11, 5, 24, 7, 4, 9, 6, 13, 5, 8, 3, 7, 10, 6]


class FindRallies(unittest.TestCase):
    def test_one_rally_for_each_point_with_its_length(self):
        rallies = find_rallies(match(LENGTHS))
        self.assertEqual([round(r.end - r.start) for r in rallies], LENGTHS)

    def test_the_longest_rally_ranks_first(self):
        best = rank(find_rallies(match(LENGTHS)))[0]
        self.assertEqual(round(best.end - best.start), 24)
        self.assertEqual(best.why, "24 second rally")

    def test_a_double_whistle_is_one_signal(self):
        whistles = match(LENGTHS)
        whistles.append(Whistle(whistles[8].start + 1.2, whistles[8].start + 1.5, 3900, 44))
        self.assertEqual(len(signals(whistles)), 2 * len(LENGTHS))
        self.assertEqual(len(find_rallies(whistles)), len(LENGTHS))

    def test_a_missed_end_whistle_costs_one_rally_not_the_rest(self):
        whistles = match(LENGTHS)
        del whistles[9]  # the end of the fifth point wasn't heard
        lengths = [round(r.end - r.start) for r in find_rallies(whistles)]
        self.assertEqual(lengths[:4], LENGTHS[:4])
        self.assertEqual(lengths[-10:], LENGTHS[-10:])

    def test_a_video_with_one_rally(self):
        for length in (3, 8, 18, 40):
            self.assertEqual([round(r.end - r.start) for r in find_rallies(match([length]))], [length])

    def test_too_little_to_go_on(self):
        self.assertEqual(find_rallies([]), [])
        self.assertEqual(find_rallies([Whistle(5, 5.5, 3700, 40)]), [])


if __name__ == "__main__":
    unittest.main()
