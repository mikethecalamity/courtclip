import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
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


class Export(unittest.TestCase):
    def test_crop_at_the_left_edge_stays_there(self):
        server = app.Server(("127.0.0.1", 0), app.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        rally = {"id": "00010.mp4", "start": 10.0, "end": 20.0}
        with (
            tempfile.TemporaryDirectory() as clips,
            mock.patch.object(app, "CLIPS", Path(clips)),
            mock.patch.dict(app.job, file="match.mp4", rallies=[rally]),
            mock.patch.object(media, "cut_vertical") as cut,
        ):
            page = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            self.addCleanup(page.close)
            body = json.dumps({"ids": ["00010.mp4"], "center": 0, "zoom": 1.2})
            page.request("POST", "/export", body, {"Host": f"127.0.0.1:{app.PORT}", "Content-Type": "application/json"})
            self.assertEqual(page.getresponse().status, 200)
        self.assertEqual(cut.call_args.args[-2:], (0, 1.2))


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
