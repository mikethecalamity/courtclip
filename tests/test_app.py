import json
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

import numpy as np
from yt_dlp.utils import DownloadError

from courtclip import app, media
from courtclip.rallies import Rally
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


class Page(unittest.TestCase):
    def setUp(self):
        self.server = app.Server(("127.0.0.1", 0), app.Handler)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def ask(self, method, path, body=None):
        page = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(page.close)
        page.request(method, path, json.dumps(body), {"Host": f"127.0.0.1:{app.PORT}", "Content-Type": "application/json"})
        return page.getresponse().status

    def test_a_video_file_on_this_computer(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            match = home / "Court 2, é.final.mp4"
            match.touch()

            def cut(file, start, end, out):
                out.write_bytes(b"clip")

            with (
                mock.patch.object(app, "WORK", home / "work"),
                mock.patch.dict(app.job),
                mock.patch.object(app, "analyse", return_value=[Rally(10, 20)]),
                mock.patch.object(media, "cut", cut),
            ):
                app.job["status"] = "idle"
                self.assertEqual(self.ask("POST", "/start", {"link": f'"{match}"'}), 200)  # Windows copies a path with quotes
                stop = time.monotonic() + 5
                while app.job["status"] == "working" and time.monotonic() < stop:
                    time.sleep(0.01)
                self.assertEqual(app.job["status"], "done", app.job["error"])
                self.assertEqual(self.ask("GET", app.job["rallies"][0]["clip"]), 200)

    def test_same_file_name_in_two_folders_gets_two_names(self):
        self.assertNotEqual(app.name(Path("a/GX010001.mp4")), app.name(Path("b/GX010001.mp4")))
        self.assertEqual(app.name(app.WORK / "abcdefghijk.mp4"), "abcdefghijk")

    def test_neither_a_link_nor_a_file(self):
        for link in ("", "C:/nowhere/match.mp4", tempfile.gettempdir(), "x" * 5000, "a\0b"):
            self.assertEqual(self.ask("POST", "/start", {"link": link}), 400, link[:40])

    def test_crop_at_the_left_edge_stays_there(self):
        rally = {"id": "00010.mp4", "start": 10.0, "end": 20.0}
        with (
            tempfile.TemporaryDirectory() as clips,
            mock.patch.object(app, "CLIPS", Path(clips)),
            mock.patch.dict(app.job, file="match.mp4", rallies=[rally]),
            mock.patch.object(media, "cut_vertical") as cut,
        ):
            self.assertEqual(self.ask("POST", "/export", {"ids": ["00010.mp4"], "center": 0, "zoom": 1.2}), 200)
        self.assertEqual(cut.call_args.args[-2:], (0, 1.2))


class SignIn(unittest.TestCase):
    def download(self, signin, error):
        with tempfile.TemporaryDirectory() as folder, mock.patch("yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.side_effect = DownloadError(error)
            with self.assertRaises((RuntimeError, DownloadError)) as raised:
                media.download("https://youtu.be/abcdefghijk", Path(folder), signin)
        return ydl.call_args.args[0], str(raised.exception)

    def test_firefox_is_used_only_when_ticked(self):
        self.assertNotIn("cookiesfrombrowser", self.download(False, "x")[0])
        self.assertEqual(self.download(True, "x")[0]["cookiesfrombrowser"], ("firefox",))

    def test_says_what_to_do_when_youtube_refuses(self):
        refused = "Sign in to confirm you’re not a bot"
        self.assertIn("Tick the Firefox box", self.download(False, refused)[1])
        self.assertIn("still refused", self.download(True, refused)[1])
        self.assertIn("Install it", self.download(True, "could not find firefox cookies database in 'x'")[1])
        self.assertIn("Private video", self.download(False, "Private video")[1])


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
