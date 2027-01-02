"""Naming what the ref did at a whistle. Made-up matches only."""
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

import numpy as np

from courtclips import app, media


class Signals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name) / ".work"
        self.work.mkdir()
        self.match = self.work / "match.mp4"
        self.match.touch()
        np.savez_compressed(self.work / "match.numbers.npz", whistles=np.array([[t, t + 0.5, 3700, 60] for t in (5.04, 12, 21.4, 30)]))
        for patch in (mock.patch.object(app, "WORK", self.work), mock.patch.dict(app.job, status="working", file=None)):
            patch.start()
            self.addCleanup(patch.stop)
        self.server = app.Server(("127.0.0.1", 0), app.Handler)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def ask(self, method, path, body=None, **more):
        page = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(page.close)
        page.request(method, path, json.dumps(body), {"Host": f"127.0.0.1:{app.PORT}", "Content-Type": "application/json", **more})
        answer = page.getresponse()
        return answer.status, answer.read()

    def test_a_numbers_file_half_written_by_the_other_window_is_no_match_yet(self):
        app.box_file(self.match).write_text("[0.5, 0.2, 0.05, 0.1]", encoding="utf-8")
        whole = (self.work / "match.numbers.npz").read_bytes()
        (self.work / "match.numbers.npz").write_bytes(whole[: len(whole) // 2])
        self.assertEqual(json.loads(self.ask("POST", "/signal", {})[1]), {"matches": [{"match": "match", "named": 0, "whistles": 0}]})

    def test_two_whistles_in_the_same_tenth_are_one_to_name(self):
        np.savez_compressed(self.work / "match.numbers.npz", whistles=np.array([[t, t + 0.5, 3700, 60] for t in (12.01, 12.04, 30)]))
        self.assertEqual(sorted(app.signal_times(self.match)), [12.0, 30.0])

    def test_a_new_box_throws_out_the_pictures_cut_around_the_old_one(self):
        (self.work / "match.signals").mkdir()
        (self.work / "match.signals" / "12.0.jpg").write_bytes(b"old")
        with mock.patch.dict(app.job, file=str(self.match)):
            self.assertEqual(self.ask("POST", "/ref", {"box": [0.1, 0.1, 0.1, 0.1]})[0], 200)
        self.assertFalse((self.work / "match.signals").exists())

    def test_nothing_to_name_until_the_ref_is_marked(self):
        self.assertEqual((json.loads(self.ask("POST", "/signal", {})[1]), self.ask("POST", "/signal", {"match": "match"})[0], self.ask("GET", "/signal?match&12.0")[0]), ({"matches": []}, 400, 404))

    def test_each_whistle_is_named_once_and_a_new_name_becomes_a_button(self):
        app.box_file(self.match).write_text("[0.5, 0.2, 0.05, 0.1]", encoding="utf-8")
        self.assertEqual(json.loads(self.ask("POST", "/signal", {})[1]), {"matches": [{"match": "match", "named": 0, "whistles": 4}]})
        self.assertEqual(self.ask("POST", "/signal", {"match": "../match"})[0], 400)
        first = json.loads(self.ask("POST", "/signal", {"match": "match"})[1])
        self.assertEqual((first["named"], first["whistles"], first["names"]), (0, 4, list(app.SIGNALS)))
        self.assertIn(first["at"], (5.0, 12.0, 21.4, 30.0))
        for wrong in ({"at": 99.0, "says": "Serve"}, {"at": first["at"], "says": "<b>"}, {"at": first["at"], "says": "x" * 31}, {"at": first["at"]}):
            self.assertEqual(self.ask("POST", "/signal", {"match": "match"} | wrong)[0], 400, wrong)
        seen = [first["at"]]
        for says in ("Serve", "Three-man attack", "Serve", "Point left"):
            answer = json.loads(self.ask("POST", "/signal", {"match": "match", "at": seen[-1], "says": says})[1])
            seen.append(answer["at"])
        self.assertEqual((sorted(seen[:4]), seen[4], answer["named"]), ([5.0, 12.0, 21.4, 30.0], None, 4))
        self.assertEqual(answer["names"], [*app.SIGNALS, "Three-man attack"])
        self.assertEqual(sorted(app.read_signals(self.match).values()), ["Point left", "Serve", "Serve", "Three-man attack"])

    def test_the_pictures_are_made_once_kept_and_only_for_this_page(self):
        app.box_file(self.match).write_text("[0.5, 0.2, 0.05, 0.1]", encoding="utf-8")
        with mock.patch.object(media, "blip", side_effect=lambda file, at, box, out: Path(out).write_bytes(b"mp4")) as blip:
            for _ in range(2):  # made once, then kept
                self.assertEqual(self.ask("GET", "/signal?match&12.0&clip")[:2], (200, b"mp4"))
            self.assertEqual(self.ask("GET", "/signal?match&13.0&clip")[0], 404)
        self.assertEqual((blip.call_count, blip.call_args.args[1:3], [one.name for one in (self.work / "match.signals").iterdir()]), (1, (12.0, [0.5, 0.2, 0.05, 0.1]), ["12.0.mp4"]))
        with mock.patch.object(media, "strip", return_value=b"jpeg") as strip:
            self.assertEqual(self.ask("GET", "/signal?match&12.0"), (200, b"jpeg"))
            self.assertEqual(self.ask("GET", "/signal?match&12.0"), (200, b"jpeg"))
            self.assertEqual((self.ask("GET", "/signal?match&13.0")[0], self.ask("GET", "/signal?match&12.0", **{"Sec-Fetch-Site": "cross-site"})[0]), (404, 403))
        self.assertEqual((strip.call_count, strip.call_args.args[1:]), (1, (12.0, [0.5, 0.2, 0.05, 0.1])))
        self.assertEqual((self.work / "match.signals" / "12.0.jpg").read_bytes(), b"jpeg")


if __name__ == "__main__":
    unittest.main()
