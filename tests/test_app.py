import unittest
from unittest import mock

import numpy as np

from courtclip import app, media
from courtclip.whistles import SR

from test_whistles import sound


class Analyse(unittest.TestCase):
    def test_sound_read_in_pieces_gives_the_same_rallies_as_in_one(self):
        tones = [(t, 0.5, 3700) for t in (5, 12, 21.4, 25.4, 34.8, 52.8, 62.2, 69.2, 78.6, 83.6, 93, 102, 111.4, 115.4, 124.8, 135.8)]
        samples = sound(150, tones)
        pieces = [samples[i : i + SR * 7 + 13] for i in range(0, len(samples), SR * 7 + 13)]
        with mock.patch.object(media, "movement", return_value=None):
            with mock.patch.object(media, "sound", return_value=iter([samples])):
                whole = app.analyse("match.mp4")
            with mock.patch.object(media, "sound", return_value=iter(pieces)):
                in_pieces = app.analyse("match.mp4")
        self.assertEqual(len(whole), 8)
        self.assertEqual(whole, in_pieces)

    def test_no_sound(self):
        with mock.patch.object(media, "sound", return_value=iter([])):
            self.assertEqual(app.analyse("match.mp4"), [])


class Links(unittest.TestCase):
    def test_one_video_only(self):
        for link in ("https://youtu.be/abcdefghijk", "https://www.youtube.com/watch?v=abcdefghijk", "https://youtu.be/abcdefghijk?t=10"):
            self.assertTrue(media.LINK.fullmatch(link), link)
        for link in (
            "https://www.youtube.com/playlist?list=PLabcdefghijk",
            "https://www.youtube.com/channel/UCabcdefghijk/videos",
            "https://evil.example/watch?v=abcdefghijk",
            "https://a@youtube.com/watch?v=abcdefghijk",
            "file:///C:/Users/someone/video.mp4",
            "https://youtu.be/abcdefghijk\n",
        ):
            self.assertFalse(media.LINK.fullmatch(link), link)


if __name__ == "__main__":
    unittest.main()
