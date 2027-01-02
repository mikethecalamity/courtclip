import unittest

from courtclips.rallies import find_rallies, rank, signals, stillness
from courtclips.whistles import Whistle


def match(rally_lengths, pause=9.0, start=10.0):
    """Serve and end whistles for rallies of these lengths, with a steady pause between points."""
    whistles, t = [], start
    for length in rally_lengths:
        whistles += [Whistle(t, t + 0.5, 3700, 40), Whistle(t + 0.5 + length, t + 0.9 + length, 3700, 40)]
        t += 0.9 + length + pause
    return whistles


LENGTHS = [6, 3, 11, 5, 24, 7, 4, 9, 6, 13, 5, 8, 3, 7, 10, 6]


def picture(whistles, seconds=300):
    """How much the picture moves, five times a second: busy, but still for 3 seconds from each serve whistle."""
    times = [i * 0.2 for i in range(1, seconds * 5)]
    serves = [w.start for w in whistles[::2]]
    return times, [0.02 if any(0 <= t - s <= 3 for s in serves) else 0.25 for t in times]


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

    def test_the_next_courts_short_whistles_in_a_rally_are_left_out(self):
        whistles, t = [], 10.0  # this court's referee blows a full second
        for length in LENGTHS:
            whistles += [Whistle(t, t + 1, 3700, 40), Whistle(t + 1 + length, t + 2 + length, 3700, 40)]
            if length >= 9:  # and the next court's is heard, short, a third of the way through each long rally
                whistles.append(Whistle(t + 1 + length * 0.3, t + 1.3 + length * 0.3, 3700, 40))
            t += 2 + length + 9
        self.assertEqual([round(r.end - r.start) for r in find_rallies(whistles)], LENGTHS)

    def test_a_referee_who_blows_short_for_a_while_loses_no_rallies(self):
        whistles, t = [], 10.0
        for point, length in enumerate(LENGTHS * 2):
            blow = 0.5 if 12 <= point < 22 else 1.1
            whistles += [Whistle(t, t + blow, 3700, 40), Whistle(t + blow + length, t + 2 * blow + length, 3700, 40)]
            t += 2 * blow + length + 9
        self.assertEqual([round(r.end - r.start) for r in find_rallies(whistles)], LENGTHS * 2)

    def test_a_missed_end_whistle_costs_the_rallies_beside_it_not_the_rest(self):
        whistles = match(LENGTHS)
        del whistles[9]  # the end of the fifth point wasn't heard
        lengths = [round(r.end - r.start) for r in find_rallies(whistles)]
        self.assertEqual(lengths[:4], LENGTHS[:4])
        self.assertEqual(lengths[-9:], LENGTHS[-9:])

    def test_a_video_with_one_rally(self):
        for length in (3, 8, 18, 40):
            self.assertEqual([round(r.end - r.start) for r in find_rallies(match([length]))], [length])

    def test_the_next_courts_whistles_are_left_out_when_the_picture_shows_the_serves(self):
        whistles = match(LENGTHS)
        movement = picture(whistles)
        strays = [Whistle(w.start + 3.0, w.start + 3.3, 3900, 38) for w in whistles[4::6]]  # mid-rally and mid-pause
        rallies = find_rallies(whistles + strays, movement)
        self.assertEqual([round(r.end - r.start) for r in rallies], LENGTHS)
        self.assertFalse(any(r.doubt for r in rallies))

    def test_a_rally_where_everyone_stops_partway_is_doubted_and_ranked_last(self):
        whistles = match(LENGTHS)
        times, moved = picture(whistles)
        long_one = whistles[8]  # the 24 second rally: make the picture still from 10 to 14 seconds in
        moved = [0.02 if 10 <= t - long_one.end <= 14 else m for t, m in zip(times, moved)]
        ranked = rank(find_rallies(whistles, (times, moved)))
        self.assertEqual(round(ranked[0].end - ranked[0].start), 13)
        self.assertTrue(ranked[-1].doubt)
        self.assertEqual(ranked[-1].why, "24 second rally, maybe two points")

    def test_stillness(self):
        times = [i * 0.2 for i in range(1, 500)]
        moved = [0.03 if 40 <= t <= 43 else 0.3 for t in times]
        self.assertAlmostEqual(stillness(times, moved, 0.3, 38, 46), 0.1, delta=0.03)
        self.assertAlmostEqual(stillness(times, moved, 0.3, 50, 56), 1.0, delta=0.03)
        self.assertIsNone(stillness(times, moved, 0.3, 200, 206))  # past the end of the picture
        self.assertIsNone(stillness(times, moved, None, 38, 46))

    def test_a_frozen_picture_is_no_picture(self):
        whistles = match(LENGTHS)
        frozen = ([i * 0.2 for i in range(1, 1500)], [0.0] * 1499)
        self.assertEqual(find_rallies(whistles, frozen), find_rallies(whistles))

    def test_too_little_to_go_on(self):
        self.assertEqual(find_rallies([]), [])
        self.assertEqual(find_rallies([Whistle(5, 5.5, 3700, 40)]), [])


if __name__ == "__main__":
    unittest.main()
