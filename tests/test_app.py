import json
import logging
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

import numpy as np
from yt_dlp.cookies import YoutubeDLCookieJar
from yt_dlp.utils import DownloadError

from courtclip import app, media, signin
from courtclip.rallies import Rally
from courtclip.whistles import SR, Whistle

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


class Progress(unittest.TestCase):
    def test_download_counts_picture_and_sound_apart(self):
        steps = []
        with tempfile.TemporaryDirectory() as folder, mock.patch("yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.side_effect = DownloadError("x")
            with self.assertRaises(DownloadError):
                media.download("https://youtu.be/abcdefghijk", Path(folder), say=lambda *step: steps.append(step))
        (hook,) = ydl.call_args.args[0]["progress_hooks"]
        hook({"downloaded_bytes": 5, "info_dict": {}})  # size not known yet
        hook({"downloaded_bytes": 5, "total_bytes": 20, "info_dict": {"vcodec": "avc1"}})
        hook({"downloaded_bytes": 9, "total_bytes_estimate": 10, "info_dict": {"vcodec": "none"}})
        self.assertEqual(steps, [("Downloading the video", 0.25), ("Downloading the sound", 0.9)])


    def test_steps_end_full_and_a_length_nobody_knows_is_no_number(self):
        steps = []
        one_minute = [np.zeros(SR * 30, dtype=np.float32)] * 2
        for total in (60, None):
            with (
                mock.patch.object(media, "length", return_value=total),
                mock.patch.object(media, "sound", return_value=iter(one_minute)),
                mock.patch.object(media, "movement", side_effect=lambda file, seen: seen(60)),
            ):
                app.analyse("match.mp4", lambda step, share=None: steps.append(share))
        self.assertEqual(steps, [None, 0.5, 1, None, 1] + [None, None])


class Log(unittest.TestCase):
    def test_says_what_each_whistle_was_taken_for(self):
        whistles = [Whistle(t, t + 0.5, 3700.0, -20.0) for t in (5, 12, 21.4, 25.4)]
        with self.assertLogs("courtclip", "INFO") as logged:
            app.log_match(whistles, None, app.find_rallies(whistles))
        text = "\n".join(logged.output)
        self.assertIn("0:05.0 serve\n0:12.0 end\n0:21.4 serve\n0:25.4 end", text)
        self.assertIn("#1 0:05.5 to 0:12.0, 6 second rally", text)

    def test_opens_without_a_log_when_it_cant_be_written(self):
        with tempfile.NamedTemporaryFile() as taken, mock.patch.object(app, "LOGS", Path(taken.name)), mock.patch("builtins.print") as said:
            app.start_log()
        self.assertIn("No log", said.call_args.args[0])

    def test_clock_rounds_up_to_the_minute(self):
        self.assertEqual([app.clock(s) for s in (59.96, 61.25, 3725)], ["1:00.0", "1:01.2", "62:05.0"])

    def test_file_is_written_where_it_says(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "LOGS", Path(folder) / ".logs"), mock.patch("builtins.print") as said:
            app.start_log()
            handler = app.log.handlers[-1]
            try:
                app.log.info("hello é")
            finally:  # Windows can't delete the folder while the file is open
                app.log.removeHandler(handler)
                app.log.setLevel(logging.NOTSET)
                handler.close()
            self.assertIn("hello é", Path(said.call_args.args[0].removeprefix("Log: ")).read_text(encoding="utf-8"))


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

    def test_sign_in_button(self):
        with mock.patch.object(signin, "start") as start:
            self.assertEqual(self.ask("POST", "/signin", {}), 200)
            self.assertIn(signin.PAGE, start.call_args.args)
        with mock.patch.object(signin, "start", side_effect=RuntimeError("Couldn't find Chrome on this computer")):
            with self.assertLogs("courtclip"):
                self.assertEqual(self.ask("POST", "/signin", {}), 500)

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


def cookie(name, domain=".youtube.com", expires=1999999999.5):
    return {"name": name, "value": "made-up", "domain": domain, "path": "/", "secure": True, "expires": expires}


class SignIn(unittest.TestCase):
    def download(self, cookies, error):
        with tempfile.TemporaryDirectory() as folder, mock.patch("yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.side_effect = DownloadError(error)
            with self.assertRaises((RuntimeError, DownloadError)) as raised:
                media.download("https://youtu.be/abcdefghijk", Path(folder), cookies)
        return ydl.call_args.args[0], str(raised.exception)

    def test_says_what_to_do_when_youtube_refuses(self):
        refused = "Sign in to confirm you’re not a bot"
        self.assertIn("wants a sign-in", self.download(None, refused)[1])
        self.assertIn("still refused", self.download("x", refused)[1])
        self.assertIn("Private video", self.download(None, "Private video")[1])

    def test_used_only_when_ticked(self):
        link = "https://youtu.be/abcdefghijk"
        with mock.patch.object(media, "download") as download, mock.patch.object(signin, "cookies", return_value="x"):
            app.fetch(link)
            app.fetch(link, signed_in=True)
        self.assertEqual([call.args[2] for call in download.call_args_list], [None, "x"])

    def test_only_youtubes_cookies_reach_the_downloader(self):
        found = [cookie("LOGIN_INFO"), cookie("YSC", expires=-1), cookie("SID", ".google.com"), cookie("X", ".notyoutube.com")]
        options = self.download(signin.as_text(found), "x")[0]
        jar = YoutubeDLCookieJar(options["cookiefile"])
        jar.load()
        self.assertEqual({(c.name, c.domain, c.value) for c in jar}, {(n, ".youtube.com", "made-up") for n in ("LOGIN_INFO", "YSC")})

    def test_window_still_open(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(signin, "PROFILE", Path(folder)):
            with mock.patch.object(signin, "start", return_value=mock.Mock(**{"poll.return_value": 0})):
                with self.assertRaisesRegex(RuntimeError, "Close the Chrome window"):
                    signin.cookies()
        self.assertFalse(signin.using.locked())

    def test_signed_out(self):
        with self.assertRaisesRegex(RuntimeError, "not signed in"):
            signin.as_text([cookie("YSC"), cookie("LOGIN_INFO", ".google.com")])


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
