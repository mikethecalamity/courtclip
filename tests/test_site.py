"""Sending matches to the review site, and reading its answers back. Made-up videos only."""
import io
from datetime import datetime
import json
import tempfile
import threading
import unittest
import urllib.error
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from courtclips import app, media, site

ONE, TWO = "https://www.youtube.com/watch?v=aaaaaaaaaaa", "https://youtu.be/bbbbbbbbbbb"


class Settings(unittest.TestCase):
    def kept(self, text):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(site, "SETTINGS", Path(folder) / "site.json"):
            if text is not None:
                site.SETTINGS.write_text(text, encoding="utf-8")
            return site.settings()

    def test_the_address_and_key_are_read(self):
        for mark in ("", "\ufeff"):  # as Notepad saves it
            self.assertEqual(self.kept(mark + '{"url": "https://review.example/", "key": "made-up-key-0123456789"}'), ("https://review.example", "made-up-key-0123456789"))

    def test_without_them_it_says_how_to_set_them(self):
        for text in (None, "", "[]", '{"url": "https://review.example"}', '{"url": "http://review.example", "key": "made-up-key-0123456789"}',
                     '{"url": "https://review.example/x?y", "key": "made-up-key-0123456789"}', '{"url": "https://review.example", "key": "short"}',
                     '{"url": 5, "key": "made-up-key-0123456789"}'):
            with self.subTest(text), self.assertRaisesRegex(ValueError, "site.json"):
                self.kept(text)

    def test_the_video_a_link_is_to(self):
        self.assertEqual([site.video(link) for link in (ONE, TWO, "https://www.youtube.com/watch?rv=ddddddddddd&v=ccccccccccc&x=1")], ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"])

    def test_the_key_goes_to_the_site_only_and_its_refusal_is_passed_on(self):
        asked = []

        def urlopen(request, timeout):
            asked.append((request.full_url, request.get_header("Authorization"), json.loads(request.data)))
            self.assertNotIn("Authorization", request.headers)  # those headers follow a redirect to another site
            if len(asked) == 2:
                raise urllib.error.HTTPError(request.full_url, 401, "no", {}, io.BytesIO(b'{"error": "This link doesn\'t work."}'))
            return io.BytesIO(b'{"added": 2}')

        with mock.patch.object(site, "settings", return_value=("https://review.example", "made-up-key-0123456789")), mock.patch.object(site.urllib.request, "urlopen", urlopen):
            self.assertEqual(site.send("aaaaaaaaaaa", [(10.04, 20), (30, 45.5)]), 2)
            with self.assertRaisesRegex(RuntimeError, "This link doesn't work") as refused:
                site.send("aaaaaaaaaaa", [(1, 2)])
        self.assertEqual(asked[0], ("https://review.example/api/rpc", "Bearer made-up-key-0123456789", {"do": "send", "youtube": "aaaaaaaaaaa", "rallies": [[10.04, 20], [30, 45.5]]}))
        self.assertNotIn("made-up-key", str(refused.exception))


class Several(unittest.TestCase):
    def setUp(self):
        self.addCleanup(app.stop.clear)
        job = mock.patch.dict(app.job, status="working", step="", matches=[])
        job.start()
        self.addCleanup(job.stop)

    def run_them(self, shows=lambda video: True, fetch=None, rallies=None, send=None):
        order, sent = [], []
        rallies = [SimpleNamespace(start=10.0, end=20.0), SimpleNamespace(start=30.0, end=45.5)] if rallies is None else rallies

        def default(link, say, signed_in):
            if link == TWO:
                raise RuntimeError("YouTube refused it")
            return Path("one.mp4"), "Court 2 final"

        def analyse(file, say):
            order.append("found")
            return rallies, None

        with mock.patch.object(app, "fetch", fetch or default), mock.patch.object(app, "ask_for_box", lambda file: order.append("box")), \
                mock.patch.object(app, "analyse", analyse), mock.patch.object(media, "length", return_value=60), mock.patch.object(media, "picture", return_value=""), \
                mock.patch.object(site, "shows", shows), mock.patch.object(site, "send", send or (lambda video, times: sent.append((video, times)) or len(times))):
            app.send_matches([ONE, TWO])
        return order, sent

    def test_a_match_is_watched_only_once_its_ref_is_boxed_and_one_failing_leaves_the_other(self):
        order, sent = self.run_them(fetch=lambda link, say, signed_in: (Path(site.video(link) + ".mp4"), "Court"))
        self.assertEqual((order[0], sorted(order), len(sent)), ("box", ["box", "box", "found", "found"], 2))
        order, sent = self.run_them()
        self.assertEqual((order, sent), (["box", "found"], [("aaaaaaaaaaa", [(10.0, 20.0), (30.0, 45.5)])]))
        self.assertEqual(app.job["status"], "done")
        self.assertEqual([(m["title"], m["note"], m["failed"]) for m in app.job["matches"]],
                         [("Court 2 final", "2 rallies found, 2 new on the review site", False), (TWO, "YouTube refused it", True)])
        self.assertIsNone(app.job["file"])

    def test_a_video_other_sites_cant_show_isnt_downloaded(self):
        fetched = []
        order, sent = self.run_them(shows=lambda video: video != "aaaaaaaaaaa", fetch=lambda link, say, signed_in: fetched.append(link) or (Path("two.mp4"), "Court 1"))
        self.assertEqual((fetched, [video for video, _ in sent]), ([TWO], ["bbbbbbbbbbb"]))
        self.assertTrue(app.job["matches"][0]["failed"])
        self.assertIn("other sites", app.job["matches"][0]["note"])

    def test_a_match_is_found_while_the_next_still_downloads(self):
        found, let_go = threading.Event(), []

        def fetch(link, say, signed_in):
            if link == TWO:  # held back until the first match has been watched
                let_go.append(found.wait(5))
            return Path(site.video(link) + ".mp4"), "Court"

        with mock.patch.object(app.log, "info", side_effect=lambda text, *more: found.set() if "rallies found" in text else None):
            order, sent = self.run_them(fetch=fetch)
        self.assertEqual((let_go, order, len(sent)), ([True], ["box", "found", "box", "found"], 2))

    def test_stop_while_one_is_watched_skips_the_one_waiting_its_turn(self):
        watched = []

        def analyse(file, say):
            watched.append((file.name, app.job["file"]))  # nothing on the page can change a box now
            app.stop.set()
            say("Watching for the serves")

        with mock.patch.object(app, "fetch", lambda link, say, signed_in: (Path(site.video(link) + ".mp4"), "Court")), mock.patch.object(app, "ask_for_box", lambda file: None), \
                mock.patch.object(app, "analyse", analyse), mock.patch.object(media, "length", return_value=60), mock.patch.object(media, "picture", return_value=""), \
                mock.patch.object(site, "shows", return_value=True), mock.patch.object(site, "send") as send:
            running = threading.Thread(target=app.send_matches, args=([ONE, TWO],))
            running.start()
            running.join(5)
        self.assertEqual((running.is_alive(), len(watched), watched[0][1], send.called, app.job["status"]), (False, 1, None, False, "stopped"))

    def test_each_match_asks_for_its_box_with_a_number_of_its_own(self):
        asked = []

        def answer():  # the page: notes the number it was asked with, then saves a box
            asked.append(app.job["asking"])
            app.answered.set()

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "asked_for_box", return_value=False):
            for match in ("one.mp4", "two.mp4"):
                page = threading.Timer(0.1, answer)
                page.start()
                app.ask_for_box(Path(folder) / match)
                page.join()
                self.assertIs(app.job["asking"], False)
        self.assertTrue(asked[0] and asked[1] and asked[0] != asked[1], asked)

    def test_a_match_added_while_the_first_is_watched_joins_the_run(self):
        sent = []

        def analyse(file, say):
            with app.lock:
                app.more.extend([TWO, ONE, "https://youtu.be/bbbbbbbbbbb?t=9"])  # what the page adds: one new video, written twice, and one already here
            return [SimpleNamespace(start=10.0, end=20.0)], None

        with mock.patch.object(app, "fetch", lambda link, say, signed_in: (Path(site.video(link) + ".mp4"), "Court")), mock.patch.object(app, "ask_for_box", lambda file: None), \
                mock.patch.object(app, "analyse", analyse), mock.patch.object(media, "length", return_value=60), mock.patch.object(media, "picture", return_value=""), \
                mock.patch.object(site, "shows", return_value=True), mock.patch.object(site, "send", lambda video, times: sent.append(video) or 1), mock.patch.dict(app.job, adding=True):
            app.send_matches([ONE])
            self.assertEqual((sent, len(app.job["matches"]), app.job["status"], app.job["adding"], app.more), (["aaaaaaaaaaa", "bbbbbbbbbbb"], 2, "done", False, []))

    def test_stop_ends_all_of_them(self):
        def fetch(link, say, signed_in):
            app.stop.set()
            say("Downloading the video")

        order, sent = self.run_them(fetch=fetch)
        self.assertEqual((app.job["status"], order, sent), ("stopped", [], []))
        self.assertEqual([match["note"] for match in app.job["matches"]], ["Stopped", "Stopped"])

    def test_stop_during_the_last_send_isnt_called_done(self):
        self.run_them(fetch=lambda link, say, signed_in: (Path("one.mp4"), "Court"), send=lambda video, times: app.stop.set() or 2)
        self.assertEqual(app.job["status"], "stopped")

    def test_a_match_with_no_rallies_isnt_a_failure_and_isnt_sent(self):
        order, sent = self.run_them(fetch=lambda link, say, signed_in: (Path("one.mp4"), "Court"), rallies=[])
        self.assertEqual((sent, app.job["status"]), ([], "done"))
        self.assertEqual([(match["note"], match["failed"]) for match in app.job["matches"]], [("No rallies found", False)] * 2)


class Page(unittest.TestCase):
    def setUp(self):
        self.server = app.Server(("127.0.0.1", 0), app.Handler)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        job = mock.patch.dict(app.job, status="idle")
        job.start()
        self.addCleanup(job.stop)

    def ask(self, path, body):
        page = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(page.close)
        page.request("POST", path, json.dumps(body), {"Host": f"127.0.0.1:{app.PORT}", "Content-Type": "application/json"})
        answer = page.getresponse()
        return answer.status, json.load(answer)

    def test_what_cant_be_sent_is_turned_away_before_anything_starts(self):
        with mock.patch.object(site, "settings", return_value=("https://review.example", "made-up-key-0123456789")), mock.patch.object(app, "send_matches") as started:
            self.assertEqual(self.ask("/start", {"link": f"{ONE}\n{TWO}"})[0], 400)  # several, and not for the site
            self.assertEqual(self.ask("/start", {"link": f"{ONE}\nC:\\match.mp4", "send": True})[0], 400)  # a file can't be shown there
            self.assertEqual(self.ask("/start", {"link": "", "send": True})[0], 400)
        with mock.patch.object(site, "settings", side_effect=ValueError("save it in site.json")), mock.patch.object(app, "send_matches") as unset:
            self.assertEqual(self.ask("/start", {"link": ONE, "send": True}), (400, {"error": "save it in site.json"}))
        self.assertFalse(started.called or unset.called)
        self.assertEqual(app.job["status"], "idle")

    def test_links_sent_during_a_run_for_the_site_join_it_and_nothing_else_does(self):
        self.addCleanup(app.more.clear)
        with mock.patch.object(site, "settings", return_value=("https://review.example", "made-up-key-0123456789")), mock.patch.object(app, "send_matches") as started, \
                mock.patch.dict(app.job, status="working", adding=True):
            self.assertEqual(self.ask("/start", {"link": TWO, "send": True}), (200, {"added": 1}))
            self.assertEqual((self.ask("/start", {"link": ONE})[0], app.more), (409, [TWO]))
            app.job["adding"] = False  # a single match is being run
            self.assertEqual((self.ask("/start", {"link": ONE, "send": True})[0], app.more), (409, [TWO]))
        self.assertFalse(started.called)

    def test_several_links_start_once_each(self):
        with mock.patch.object(site, "settings", return_value=("https://review.example", "made-up-key-0123456789")), mock.patch.object(app, "send_matches") as started:
            self.assertEqual(self.ask("/start", {"link": f"{ONE}\n {TWO}\nhttps://youtu.be/aaaaaaaaaaa?t=30\n", "send": True, "signin": True})[0], 200)
            for _ in range(100):
                if started.called:
                    break
                threading.Event().wait(0.02)
        started.assert_called_once_with(["https://youtu.be/aaaaaaaaaaa?t=30", TWO], True)  # one video once, however its link is written

    def test_the_sites_matches_are_listed_and_one_can_be_taken_off(self):
        on = [{"youtube": "aaaaaaaaaaa", "gone": False, "rallies": 2, "answers": 1}]
        with mock.patch.object(site, "matches", return_value=on) as matches:
            self.assertEqual(self.ask("/site", {}), (200, {"matches": on}))
            self.assertEqual(self.ask("/site", {"hide": "aaaaaaaaaaa"})[0], 200)
            self.assertEqual((self.ask("/site", {"hide": "../x"})[0], self.ask("/site", {"hide": 5})[0]), (400, 400))
        self.assertEqual([call.args for call in matches.call_args_list], [(None,), ("aaaaaaaaaaa",)])
        with mock.patch.object(site, "ask", side_effect=[{"hidden": True}, {"matches": on}]) as asked:
            self.assertEqual(site.matches("aaaaaaaaaaa"), on)
        self.assertEqual(asked.call_args_list[0].kwargs, {"do": "hide", "youtube": "aaaaaaaaaaa"})

    def test_the_sites_answers_are_kept_beside_the_matches(self):
        said = {"aaaaaaaaaaa": [{"start": 10, "end": 20, "rater": "someone", "ends": "late", "disagreed": True, "at": "2027-01-02T15:04:00.000Z"},
                                {"start": 10, "end": 20, "rater": "other", "ends": "good", "disagreed": True, "at": "2027-01-02T16:00:00.000Z"},
                                {"start": 40, "end": 50, "rater": "someone", "ends": "good", "disagreed": False, "at": "2027-01-03T09:30:00.000Z"}], "bbbbbbbbbbb": []}
        local = lambda stamp: f"{datetime.fromisoformat(stamp).astimezone():%Y-%m-%d %H:%M}"
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app, "WORK", Path(folder) / ".work"), mock.patch.object(site, "answers", return_value=said):
            self.assertEqual(app.pulled(), "")  # never fetched
            status, answer = self.ask("/answers", {})
            self.assertRegex(app.pulled(), r"^3 answers, as of \d{4}-\d\d-\d\d \d\d:\d\d$")  # what the page shows under the buttons
            self.assertEqual((status, answer["answers"], answer["matches"]), (200, 3, 2))
            self.assertEqual((answer["recheck"], answer["people"]), (1, [2, 1]))
            self.ask("/answers", {})
            lines = (Path(folder) / ".work" / "review-log.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(lines[0].endswith("3 answers, 2 matches, 2 people [2, 1], 1 to recheck"), lines[0])
            self.assertEqual(json.loads((Path(folder) / ".work" / "review-answers.json").read_text(encoding="utf-8")), {"people": [{"rated": 2, "first": local("2027-01-02T15:04:00+00:00"), "last": local("2027-01-03T09:30:00+00:00")},
                                         {"rated": 1, "first": local("2027-01-02T16:00:00+00:00"), "last": local("2027-01-02T16:00:00+00:00")}],
                              "recheck": ["https://youtu.be/aaaaaaaaaaa?t=8"], "answers": said})
        with mock.patch.object(site, "answers", side_effect=RuntimeError("The review site said: no")):
            self.assertEqual(self.ask("/answers", {}), (400, {"error": "The review site said: no"}))
        with mock.patch.object(site, "ask", return_value={"something": "else"}):  # not the site's answer
            self.assertEqual(self.ask("/answers", {})[0], 400)


if __name__ == "__main__":
    unittest.main()
