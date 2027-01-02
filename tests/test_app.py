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

from courtclips import app, media, signin
from courtclips.rallies import Rally
from courtclips.whistles import SR, Whistle

from test_whistles import sound


def playing(pieces):
    """A stand-in for `media.sound`: the same pieces, in mono or the same on both sides."""
    return lambda file, sides=1, **stretch: (piece if sides == 1 else np.stack([piece, piece]) for piece in pieces)


class Analyse(unittest.TestCase):
    def test_sound_read_in_pieces_gives_the_same_rallies_as_in_one(self):
        tones = [(t, 0.5, 3700) for t in (5, 12, 21.4, 25.4, 34.8, 52.8, 62.2, 69.2, 78.6, 83.6, 93, 102, 111.4, 115.4, 124.8, 135.8)]
        samples = sound(150, tones)
        pieces = [samples[i : i + SR * 7 + 13] for i in range(0, len(samples), SR * 7 + 13)]
        with mock.patch.object(media, "movement", return_value=None):
            with mock.patch.object(media, "sound", playing([samples])):
                whole, _ = app.analyse("match.mp4")
            with mock.patch.object(media, "sound", playing(pieces)):
                in_pieces, _ = app.analyse("match.mp4")
        self.assertEqual(len(whole), 8)
        self.assertEqual(whole, in_pieces)

    def test_a_match_goes_on_without_sides(self):
        samples = sound(30, [(5, 0.5, 3700), (12, 0.5, 3700)])

        def broken(file, sides=1, **stretch):
            if sides == 2:
                raise RuntimeError("Couldn't read the sound of that video")
            return playing([samples])(file)

        with mock.patch.object(media, "sound", broken), mock.patch.object(media, "movement", return_value=None):
            rallies, _ = app.analyse("match.mp4")
        self.assertEqual(len(rallies), 1)

    def test_a_stretch_of_a_match(self):
        samples = sound(40, [(5, 0.5, 3700), (12, 0.5, 3700), (21.4, 0.5, 3700), (25.4, 0.5, 3700)])
        asked = {}
        with (
            mock.patch.object(media, "length", return_value=3600),
            mock.patch.object(media, "sound", lambda file, sides=1, **stretch: asked.update(stretch) or playing([samples])(file, sides)),
            mock.patch.object(media, "movement", return_value=None),
            self.assertLogs("courtclips", "INFO") as logged,
        ):
            rallies, span = app.analyse("match.mp4", start=600, end=640)
        self.assertEqual((asked, span), ({"start": 600, "end": 640}, (600, 640)))
        self.assertEqual([int(r.start) for r in rallies], [605, 621])  # counted from the start of the match
        self.assertIn("10:05.0 0.5s", "\n".join(logged.output))

    def test_a_stretch_past_the_end(self):
        with mock.patch.object(media, "length", return_value=600), self.assertRaisesRegex(ValueError, "10:00"):
            app.analyse("match.mp4", start=700)

    def test_watching_is_kept_for_next_time(self):
        calls = []

        def movement(file, seen, start, end, where, box, ref):
            calls.append((start, end))
            times = np.arange(start + 0.2, (end or 100) + 0.01, 0.2).tolist()
            times = times[: next((i for i, at in enumerate(times) if seen(at)), len(times)) + 1]
            where.extend(np.full((len(times), 6, 8), 7, dtype=np.uint8))
            if box:
                ref.extend(np.full((len(times), 6, 8), 9, dtype=np.uint8))
            return times, [0.5] * len(times)

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder)), mock.patch.object(media, "movement", movement):
            match = Path(folder) / "match.mp4"
            match.write_bytes(b"one")
            whole = app.watch(match, 0, None, lambda s: False)
            where = []
            part = app.watch(match, 20, 30, lambda s: False, where)
            self.assertEqual(np.array(where).shape, (len(part[0]), 6, 8))  # kept along with it
            self.assertEqual((calls, [round(at, 3) for at in (whole[0][-1], part[0][0], part[0][-1])]), ([(0, None)], [100, 20, 30]))
            match.write_bytes(b"another match")
            app.watch(match, 0, 50, lambda s: False)
            app.watch(match, 40, None, lambda s: False)  # past what's kept
            app.watch(match, 0, 80, lambda s: s >= 10)  # cut short: only what was watched is kept
            app.watch(match, 0, 5, lambda s: False)
            app.watch(match, 0, 50, lambda s: False)
            (Path(folder) / "match.watched.npz").write_bytes(b"")  # CourtClips was closed while saving
            app.watch(match, 0, 50, lambda s: False)
            ref = []
            app.watch(match, 0, 50, lambda s: False, box=[0.8, 0.2, 0.1, 0.3], ref=ref)  # a box drawn since: watched again, for the box
            again = []
            app.watch(match, 0, 50, lambda s: False, box=[0.8, 0.2, 0.1, 0.3], ref=again)
            self.assertEqual((len(ref), np.unique(again).tolist(), np.array(again).shape[1:]), (250, [9], (6, 8)))  # kept, not watched a third time
        self.assertEqual(calls, [(0, None), (0, 50), (40, None), (0, 80), (0, 50), (0, 50), (0, 50)])

    def test_numbers_are_kept_to_send(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder) / ".work"):
            match = Path(folder) / "match.mp4"
            match.write_bytes(b"")
            whistles = [Whistle(5.0, 5.5, 3700.0, 20.0), Whistle(12.0, 12.5, 3700.0, 20.0)]
            app.keep_numbers(match, whistles, [(1.5, 2.0, np.zeros((2, 256)))], ([0.2, 0.4], [0.1, 0.3]), np.zeros(40), 60, [np.zeros((6, 8), dtype=np.uint8)] * 2)
            app.keep_numbers(Path(folder) / "gone.mp4", whistles, [], None)
            (kept,) = (Path(folder) / ".work").iterdir()
            with np.load(kept) as numbers:
                shapes = {key: numbers[key].shape for key in numbers}
        self.assertEqual(shapes, {"whistles": (2, 4), "sides": (1, 2), "spectra": (1, 2, 256), "times": (2,), "moved": (2,), "loud": (2,), "loud_from": (), "where": (2, 6, 8), "ref": (0, 6, 8), "ref_box": (0,)})

    def test_no_sound(self):
        with mock.patch.object(media, "sound", playing([])):
            self.assertEqual(app.analyse("match.mp4"), ([], None))


    def test_sides_of_whistles_in_different_pieces(self):
        left = sound(20, [(3, 0.5, 3700), (15, 0.5, 3700)])
        right = sound(20, [(8, 0.5, 3700), (15, 0.5, 3700)])
        whistles = [Whistle(t, t + 0.5, 3700.0, 20.0) for t in (3, 8, 15)]
        pieces = np.split(np.stack([left, right]), 2, axis=1)
        with mock.patch.object(media, "sound", lambda file, sides, **stretch: (piece for piece in pieces)):
            sides = app.whistle_sides("match.mp4", whistles)
            self.assertEqual(len(app.whistle_sides("match.mp4", whistles, going=lambda: False)), 2)
        for number in (0, 1):  # the whole whistle, its first moment
            left, right, middle = (pair[number] for pair in sides)
            self.assertGreater(left, 20)
            self.assertLess(right, -20)
            self.assertLess(abs(middle), 3)


class Watching(unittest.TestCase):
    def test_goes_on_without_the_graphics_card_when_it_gives_up(self):
        corner = np.zeros((90, 160), dtype=np.uint8)
        corner[:15, 140:] = 200  # only the top right part of the picture
        frames = [bytes([shade]) * (160 * 90) for shade in (0, 200, 0)] + [corner.tobytes()]
        asked = []

        class Ffmpeg:
            def __init__(self, command, **how):
                asked.append(command)
                card = "-hwaccel" in command and command.index("-hwaccel") < command.index("-i")
                self.stdout = mock.Mock(read=mock.Mock(side_effect=(frames[:2] if card and not says else frames) + [b""]))
                self.returncode = 1 if card and not says else 0
                how["stderr"].write(says)

            wait = lambda self: None
            __enter__ = lambda self: self
            __exit__ = lambda self, *error: None

        says = b""
        with mock.patch("subprocess.Popen", Ffmpeg):
            with self.assertLogs("courtclips") as logged:
                where = []
                times, moved = media.movement("match.mp4", start=60, where=where)
        # The picture flips between black and bright, then only its top right part does. The card's half-read start is dropped
        last = np.zeros((6, 8), dtype=int)
        last[0, 7] = 255
        self.assertEqual(np.array(where).tolist(), [np.full((6, 8), 255).tolist()] * 2 + [last.tolist()])
        self.assertEqual([line.split(":", 2)[2] for line in logged.output],
                         ["Couldn't read the picture with the graphics card, trying the processor", "Picture read by the processor"])
        self.assertEqual(len(asked), 2)
        # With a box around the ref, its inside comes under the whole picture: here only the box's top right moved
        both = [bytes(160 * 90 * 2), bytes(160 * 90) + corner.tobytes()]
        ffmpeg = mock.MagicMock(returncode=0, stdout=mock.Mock(read=mock.Mock(side_effect=both + [b""])))
        ffmpeg.__enter__.return_value = ffmpeg
        with mock.patch("subprocess.Popen", return_value=ffmpeg) as started, self.assertLogs("courtclips"):
            boxed = []
            self.assertEqual(media.movement("match.mp4", box=[0.8, 0.2, 0.1, 0.3], ref=boxed), ([0.2], [0.0]))
        self.assertEqual(np.array(boxed).tolist(), [last.tolist()])
        self.assertIn("crop=iw*0.1000:ih*0.3000:iw*0.8000:ih*0.2000", started.call_args.args[0][started.call_args.args[0].index("-vf") + 1])
        for says, who in ((b"[dec:h264] Using auto hwaccel type d3d11va with new default device.", "graphics card (d3d11va)"),
                          (b"Using auto hwaccel type d3d11va with new default device.\nFailed setup for format d3d11: hwaccel", "processor")):
            with mock.patch("subprocess.Popen", Ffmpeg), self.assertLogs("courtclips") as logged:
                media.movement("match.mp4")
            self.assertEqual(logged.output, [f"INFO:courtclips:Picture read by the {who}"])
        self.assertEqual(([round(at, 1) for at in times], moved), ([60.2, 60.4, 60.6], [1.0, 1.0, 0.0]))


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
        self.assertEqual(steps, [("Downloading the video", None), ("Downloading the video", 0.25), ("Downloading the sound", 0.9)])


    def test_steps_end_full_and_a_length_nobody_knows_is_no_number(self):
        steps = []
        one_minute = [np.zeros(SR * 30, dtype=np.float32)] * 2
        for total in (60, None):
            with (
                mock.patch.object(media, "length", return_value=total),
                mock.patch.object(media, "sound", playing(one_minute)),
                mock.patch.object(media, "movement", side_effect=lambda file, seen, **stretch: [seen(60), None][1]),
            ):
                app.analyse("match.mp4", lambda step, share=None: steps.append(share))
        self.assertEqual(steps, [None, 0.5, 1, None, 1] + [None] * 5)


class Stop(unittest.TestCase):
    def setUp(self):
        asked = mock.patch.object(app, "asked_for_box", return_value=True)
        asked.start()
        self.addCleanup(asked.stop)

    def test_stop_while_it_waits_for_the_refs_box(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder)), mock.patch.object(app, "asked_for_box", return_value=False), \
                mock.patch.object(app, "fetch", return_value=(Path(folder) / "match.mp4", "Match")), mock.patch.object(media, "length", return_value=60), \
                mock.patch.object(media, "picture", return_value=""), mock.patch.object(app, "analyse") as analyse:
            running = threading.Thread(target=app.run, args=("match.mp4", None))
            running.start()
            stop = time.monotonic() + 5
            while not app.job["asking"] and time.monotonic() < stop:
                time.sleep(0.01)
            app.stop.set()
            running.join(5)
        self.assertEqual((app.job["status"], app.job["asking"], app.job.get("ref"), analyse.called), ("stopped", False, None, False))
        self.addCleanup(app.stop.clear)
        self.addCleanup(app.enough.clear)
        job = mock.patch.dict(app.job, status="working", step="", rallies=[])
        job.start()
        self.addCleanup(job.stop)

    def match(self, at):
        """150 seconds of whistles, with the "use what's done" button pressed `at` (step, seconds)."""
        tones = [(t, 0.5, 3700) for t in (5, 12, 21.4, 25.4, 34.8, 52.8, 62.2, 69.2, 78.6, 83.6, 93, 102, 111.4, 115.4, 124.8, 135.8)]
        samples = sound(150, tones)

        def say(step, share=None):
            if step == at[0] and share and share * 150 >= at[1]:
                app.enough.set()
            elif step != at[0]:
                app.enough.clear()

        def movement(file, seen, start, end, where, box, ref):
            watched = next((s for s in range(1, 151) if seen(s)), end or 150)
            self.assertEqual(watched, at[1])

        with (
            mock.patch.object(media, "length", return_value=150),
            mock.patch.object(media, "sound", playing(np.split(samples, 15))),
            mock.patch.object(media, "movement", movement),
        ):
            return app.analyse("match.mp4", say)

    def test_going_on_with_part_of_a_match(self):
        for step in ("Listening for whistles", "Watching for the serves"):
            rallies, span = self.match((step, 60))
            self.assertEqual(span, (0, 60))
            self.assertEqual([round(r.start) for r in rallies], [5, 22, 35], step)

    def test_buttons_while_cutting(self):
        rallies = [Rally(start, start + 9) for start in (10, 30, 50)]
        for button, status, clips in ((app.enough, "done", 1), (app.stop, "stopped", 0)):
            app.stop.clear()
            with (
                tempfile.TemporaryDirectory() as folder,
                mock.patch.object(app, "WORK", Path(folder)),
                mock.patch.object(app, "fetch", return_value=(Path("match.mp4"), "Match")),
                mock.patch.object(media, "length", return_value=90),
                mock.patch.object(app, "analyse", return_value=(rallies[-1:] if button is app.stop else rallies, None)),
                mock.patch.object(media, "cut", side_effect=lambda *args: button.set()),
            ):
                app.job.update(status="working", rallies=[])
                app.run("match.mp4", None)
            self.assertEqual((app.job["status"], len(app.job["rallies"])), (status, clips))

    def test_stop_gives_up(self):
        def fetch(link, say, signed_in):
            app.stop.set()
            say(app.STEPS[0], 0.5)

        with mock.patch.object(app, "fetch", fetch):
            app.run("https://youtu.be/abcdefghijk", None)
        self.assertEqual(app.job["status"], "stopped")


class Log(unittest.TestCase):
    def setUp(self):
        asked = mock.patch.object(app, "asked_for_box", return_value=True)
        asked.start()
        self.addCleanup(asked.stop)

    def test_says_what_each_whistle_was_taken_for(self):
        whistles = [Whistle(t, t + 0.5, 3700.0, -20.0) for t in (5, 12, 21.4, 25.4)]
        with self.assertLogs("courtclips", "INFO") as logged:
            app.log_match(whistles, None, app.find_rallies(whistles))
        text = "\n".join(logged.output)
        self.assertIn("0:05.0 serve 0.5s\n0:12.0 end 0.5s\n0:21.4 serve 0.5s\n0:25.4 end 0.5s", text)
        self.assertIn("#1 0:05.5 to 0:12.0, 6 second rally", text)

    def test_opens_without_a_log_when_it_cant_be_written(self):
        with tempfile.NamedTemporaryFile() as taken, mock.patch.object(app, "LOGS", Path(taken.name)), mock.patch("builtins.print") as said:
            app.start_log()
        self.assertIn("No log", said.call_args.args[0])

    def test_clock_rounds_up_to_the_minute(self):
        self.assertEqual([app.clock(s) for s in (59.96, 61.25, 3725)], ["1:00.0", "1:01.2", "62:05.0"])

    def test_is_written_as_the_run_goes(self):
        def analyse(file, say, *stretch):
            for share in (None, 0.05, 0.31, 0.35, 1, 1.2):
                say(app.STEPS[3], share)
            raise RuntimeError("something weird")

        with (
            mock.patch.dict(app.job, status="working", step="Starting"),
            mock.patch.object(app, "fetch", return_value=(Path("match.mp4"), "Match")),
            mock.patch.object(media, "length", return_value=90),
            mock.patch.object(app, "analyse", analyse),
            self.assertLogs("courtclips", "INFO") as logged,
        ):
            app.run("match.mp4", None)
        self.assertEqual([r.getMessage() for r in logged.records][2:], ["Watching for the serves", "  30%", "  100%", "Failed"])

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

    def ask(self, method, path, body=None, **more):
        page = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(page.close)
        page.request(method, path, json.dumps(body), {"Host": f"127.0.0.1:{app.PORT}", "Content-Type": "application/json", **more})
        self.answer = page.getresponse()
        return self.answer.status

    def test_a_video_file_on_this_computer(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            match = home / "Court 2, é.final.mp4"
            match.touch()

            def cut(file, start, end, out):
                out.write_bytes(b"clip")

            with (
                mock.patch.object(app, "WORK", home / ".work"),
                mock.patch.dict(app.job),
                mock.patch.object(app, "analyse", return_value=([Rally(10, 20)], None)),
                mock.patch.object(media, "cut", cut),
            ):
                app.job["status"] = "idle"
                self.assertEqual(self.ask("POST", "/start", {"link": f'"{match}"'}), 200)  # Windows copies a path with quotes
                stop = time.monotonic() + 5
                while not app.job["asking"] and time.monotonic() < stop:  # a match it hasn't seen: it waits for the ref's box
                    time.sleep(0.01)
                asking = app.job["asking"]
                self.assertEqual((self.ask("POST", "/ref", {"box": None, "asking": asking - 1}), app.job["asking"]), (409, asking))  # the match before's picture
                self.assertEqual((app.job["status"], self.ask("POST", "/ref", {"box": None, "asking": asking})), ("working", 200))
                while app.job["status"] == "working" and time.monotonic() < stop:
                    time.sleep(0.01)
                self.assertEqual((app.job["status"], app.job["asking"], app.read_box(match)), ("done", False, None), app.job["error"])
                self.assertTrue(app.box_file(match).is_file())  # not asked again for this match
                self.assertEqual(self.ask("GET", app.job["rallies"][0]["clip"]), 200)

    def test_the_refs_box_is_kept_for_the_match(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder)), mock.patch.dict(app.job, file=f"{folder}/match.mp4", rallies=[]):
            for box, status in (([0.8, 0.2, 0.1, 0.3], 200), ([0.95, 0.2, 0.1, 0.3], 400), ([0.1, 0.2, 0, 0.3], 400), ([-0.1, 0.2, 0.1, 0.3], 400),
                                ([0.1, 0.2, 0.1], 400), ([0.1, 0.2, True, 0.3], 400), ("0.1 0.2 0.1 0.3", 400), ([10**400, 0, 0.5, 0.5], 400), ([0.1, 0.2, float("nan"), 0.3], 400)):
                self.assertEqual(self.ask("POST", "/ref", {"box": box}), status, box)
            self.assertEqual((app.read_box(f"{folder}/match.mp4"), app.job["ref"]), ([0.8, 0.2, 0.1, 0.3],) * 2)
            self.assertEqual((self.ask("POST", "/ref", {}), self.ask("POST", "/ref", {"box": None}), app.read_box(f"{folder}/match.mp4")), (400, 200, None))
            app.box_file(f"{folder}/match.mp4").write_text("{")  # damaged: as if none was drawn
            self.assertIsNone(app.read_box(f"{folder}/match.mp4"))
            with mock.patch.object(media, "still", return_value=b"jpeg") as still:
                self.assertEqual((self.ask("GET", "/still?1&1798875545258"), self.answer.read()), (200, b"jpeg"))
                self.assertEqual(self.ask("GET", "/still", **{"Sec-Fetch-Site": "cross-site"}), 403)  # another website's page
            self.assertEqual((still.call_count, still.call_args.args[0], self.ask("GET", "/still?x")), (1, f"{folder}/match.mp4", 404))
        with mock.patch.dict(app.job, file=None):
            self.assertEqual((self.ask("GET", "/still"), self.ask("POST", "/ref", {"box": [0.8, 0.2, 0.1, 0.3]})), (404, 400))

    def test_what_is_said_about_a_clip_is_kept(self):
        rallies = [{"id": "00010.mp4", "start": 10.04, "end": 20.0}, {"id": "00030.mp4", "start": 30.0, "end": 41.26}]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder)), mock.patch.dict(app.job, file=f"{folder}/match.mp4", rallies=rallies):
            for said, status in (
                ({"id": "00030.mp4", "ends": "late"}, 200), ({"id": "00030.mp4", "blooper": True}, 200), ({"id": "00030.mp4", "two_serves": True}, 200), ({"id": "00030.mp4", "starts": "good"}, 200),
                ({"id": "00030.mp4", "ends": "early"}, 200), ({"id": "00030.mp4", "highlight": "yes"}, 400), ({"id": "00030.mp4"}, 400),
                ({"id": "00010.mp4", "starts": "good"}, 200), ({"id": "00010.mp4", "starts": None}, 200),  # taken back
                ({"id": "00010.mp4", "starts": "nice"}, 400), ({"id": "00010.mp4", "label": "good"}, 400), ({"id": "00050.mp4", "ends": "good"}, 400),
                ({"id": "00010.mp4", "blooper": None}, 400), ({"id": "00010.mp4", "starts": True}, 400), ({"id": "00010.mp4", "ends": []}, 400),
            ):
                self.assertEqual(self.ask("POST", "/label", said), status, said)
            self.assertEqual(app.read_labels(f"{folder}/match.mp4"), {
                "10.0-20.0": {"start": 10.04, "end": 20.0, "starts": None},
                "30.0-41.3": {"start": 30.0, "end": 41.26, "starts": "good", "ends": "early", "blooper": True, "two_serves": True}})
            self.assertEqual([(rally.get("starts"), rally.get("ends")) for rally in app.job["rallies"]], [(None, None), ("good", "early")])
            app.labels_file(f"{folder}/match.mp4").write_text("[1]")  # damaged: nothing may write over it
            self.assertEqual(self.ask("POST", "/label", {"id": "00010.mp4", "ends": "late"}), 500)
            self.assertEqual(sorted(file.name for file in Path(folder).iterdir()), ["match.labels.json"])
            self.assertEqual(app.labels_file(f"{folder}/match.mp4").read_text(), "[1]")

    def test_labels_from_before_start_and_end_were_asked_apart(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder)):
            old = {"1.0-9.0": {"start": 1, "end": 9, "label": "short", "highlight": True}, "20.0-30.0": {"start": 20, "end": 30, "label": "good"},
                   "40.0-50.0": {"start": 40, "end": 50, "label": "not"}, "60.0-70.0": {"start": 60, "end": 70, "label": "long", "ends": "good"},
                   "80.0-90.0": {"start": 80, "end": 90, "label": ["odd"]}}
            app.labels_file("match.mp4").write_text(json.dumps(old))
            self.assertEqual(app.read_labels("match.mp4"), {
                "1.0-9.0": {"start": 1, "end": 9, "ends": "early", "highlight": True}, "20.0-30.0": {"start": 20, "end": 30, "starts": "good", "ends": "good"},
                "40.0-50.0": {"start": 40, "end": 50, "not_rally": True}, "60.0-70.0": {"start": 60, "end": 70, "ends": "good"},
                "80.0-90.0": {"start": 80, "end": 90, "label": ["odd"]}})

    def test_the_folder_from_before_it_was_called_dot_work(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print") as told:
            old, new = Path(folder) / "work", Path(folder) / ".work"
            app.move_old_work(old, new)  # nothing to move
            old.mkdir()
            (old / "match.mp4").touch()
            app.move_old_work(old, new)
            self.assertEqual(([file.name for file in new.iterdir()], old.exists(), told.called), (["match.mp4"], False, False))
            old.mkdir()
            app.move_old_work(old, new)  # both there: neither is touched, and it says so
            self.assertTrue(old.is_dir() and (new / "match.mp4").exists() and told.called)

    def test_only_the_pick_boxes_choose_clips_to_export(self):
        self.assertIn(b'"#list .pick input:checked"', app.PAGE)  # not the boxes that say whether a clip is right

    def test_a_clip_can_be_skipped_through(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder)):
            (Path(folder) / "match").mkdir()
            (Path(folder) / "match" / "00010.mp4").write_bytes(b"0123456789")
            for asked, status, body, says in (("bytes=2-5", 206, b"2345", "bytes 2-5/10"), ("bytes=7-", 206, b"789", "bytes 7-9/10"), ("bytes=20-", 200, b"0123456789", None), ("bytes=5-2", 200, b"0123456789", None)):
                self.assertEqual(self.ask("GET", "/clip/match/00010.mp4", Range=asked), status)
                self.assertEqual((self.answer.read(), self.answer.getheader("Content-Range")), (body, says))

    def test_same_file_name_in_two_folders_gets_two_names(self):
        self.assertNotEqual(app.name(Path("a/GX010001.mp4")), app.name(Path("b/GX010001.mp4")))
        self.assertEqual(app.name(app.WORK / "abcdefghijk.mp4"), "abcdefghijk")

    def test_neither_a_link_nor_a_file(self):
        for link in ("", "C:/nowhere/match.mp4", tempfile.gettempdir(), "x" * 5000, "a\0b"):
            self.assertEqual(self.ask("POST", "/start", {"link": link}), 400, link[:40])

    def test_stop_buttons(self):
        self.addCleanup(app.stop.clear)
        self.addCleanup(app.enough.clear)
        with mock.patch.dict(app.job, status="idle"):
            self.assertEqual(self.ask("POST", "/stop", {}), 409)
        with mock.patch.dict(app.job, status="working", step=app.STEPS[3]):
            self.assertEqual(self.ask("POST", "/stop", {"keep": True, "step": app.STEPS[2]}), 409)  # the page was behind
            self.assertFalse(app.enough.is_set())
            self.assertEqual(self.ask("POST", "/stop", {"keep": True, "step": app.STEPS[3]}), 200)
            self.assertTrue(app.enough.is_set() and not app.stop.is_set())
            self.assertEqual(self.ask("POST", "/stop", {}), 200)
            self.assertTrue(app.stop.is_set())

    def test_a_range_that_ends_before_it_starts_is_refused(self):
        for stretch in ({"from": 60, "to": 30}, {"from": -1}, {"from": "60"}, {"to": [90]}, {"to": 0}, {"to": float("inf")}, {"from": 10**400}):
            self.assertEqual(self.ask("POST", "/start", {"link": "https://youtu.be/abcdefghijk", **stretch}), 400, stretch)

    def test_sign_in_button(self):
        with mock.patch.object(signin, "start") as start:
            self.assertEqual(self.ask("POST", "/signin", {}), 200)
            self.assertIn(signin.PAGE, start.call_args.args)
        with mock.patch.object(signin, "start", side_effect=RuntimeError("Couldn't find Chrome on this computer")):
            with self.assertLogs("courtclips"):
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
