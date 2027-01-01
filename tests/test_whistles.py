import unittest

import numpy as np

from courtclip.whistles import SR, find_whistles, frames, side


def sound(seconds, tones):
    """Quiet gym noise with a steady tone for each (start, length, pitch)."""
    t = np.arange(SR * seconds) / SR
    samples = 0.01 * np.random.default_rng(1).standard_normal(len(t))
    for start, length, pitch in tones:
        on = (t >= start) & (t < start + length)
        samples[on] += 0.1 * np.sin(2 * np.pi * pitch * t[on])
    return samples.astype(np.float32)


class FindWhistles(unittest.TestCase):
    def test_finds_each_whistle_where_it_is(self):
        found = find_whistles(*frames(sound(20, [(3, 0.5, 3700), (9, 0.3, 3950), (15, 0.8, 3530)])))
        self.assertEqual(len(found), 3)
        for whistle, (start, length, pitch) in zip(found, [(3, 0.5, 3700), (9, 0.3, 3950), (15, 0.8, 3530)]):
            self.assertAlmostEqual(whistle.start, start, delta=0.06)
            self.assertAlmostEqual(whistle.end, start + length, delta=0.06)
            self.assertAlmostEqual(whistle.freq, pitch, delta=20)

    def test_side_a_whistle_comes_from(self):
        whistle, quiet = sound(1, [(0, 1, 3700)]), sound(1, [])
        self.assertAlmostEqual(side(whistle, whistle / 2, 3700), 6, delta=0.1)
        self.assertAlmostEqual(side(whistle / 2, whistle, 3700), -6, delta=0.1)
        self.assertEqual(side(whistle, whistle, 3700), 0)
        self.assertGreater(side(whistle, quiet, 3700), 20)

    def test_a_squeak_a_low_hum_and_noise_are_not_whistles(self):
        # 80 ms at whistle pitch is a shoe; 1 kHz is a voice or a hum
        self.assertEqual(find_whistles(*frames(sound(10, [(2, 0.08, 3700), (5, 1.0, 1000)]))), [])

    def test_no_sound_at_all(self):
        self.assertEqual(find_whistles(*frames(np.zeros(SR * 3, dtype=np.float32))), [])
        self.assertEqual(find_whistles(*frames(np.zeros(10, dtype=np.float32))), [])


if __name__ == "__main__":
    unittest.main()
