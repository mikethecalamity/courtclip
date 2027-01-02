"""The page on this computer: paste a link, look at the ranked rallies, pick some, export them (docs/spec/review.md).

Usage:
    python -m courtclips                       open the page
    python -m courtclips check LINK --points N  count the rallies in a match and compare with the points played
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import functools
import hashlib
import itertools
import json
import logging
import math
import os
import platform
import queue
import random
import re
import shutil
import subprocess
import threading
import webbrowser
import zipfile
import zlib
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path

import numpy as np

from . import media, signin, site
from .rallies import find_rallies, label, rank, signals
from .whistles import HOP, SR, Frames, find_whistles, frames, side, spectrum

HOME = Path.cwd()
WORK, CLIPS, LOGS = HOME / ".work", HOME / "clips", HOME / ".logs"
PORT = 8765
SHOWN = 30  # rallies cut for the page
LEAD, TAIL = 2.0, 2.5  # seconds kept before the serve whistle and after the last one
PAGE = (Path(__file__).parent / "page.html").read_bytes()

# Each gets its own bar on the page. A file on this computer starts at the third
STEPS = ("Downloading the video", "Downloading the sound", "Listening for whistles", "Watching for the serves", "Cutting the clips")

# What a person can say about a clip: what a model learns from
PARTS = {"starts": ("good", "early", "late"), "ends": ("good", "early", "late")}  # one answer each, or None
KINDS = ("not_rally", "two_serves", "highlight", "blooper")  # ticked or not
# What the first label files said, before a clip's start and end were asked about apart
OLD_LABELS = {"good": {"starts": "good", "ends": "good"}, "late": {"starts": "late"}, "long": {"ends": "late"},
              "short": {"ends": "early"}, "not": {"not_rally": True}}

job = {"steps": [], "status": "idle", "step": "", "share": None, "title": "", "rallies": [], "error": "", "points": None, "found": 0, "span": None, "ref": None, "asking": False, "matches": [], "adding": False}
more = []  # links sent while several matches are being run: they join that run. Touched only with `lock` held
lock = threading.Lock()
log = logging.getLogger("courtclips")
answered = threading.Event()  # the ref's box was drawn, or there's no ref to draw it around
stop, enough = threading.Event(), threading.Event()  # the page's two buttons: give up, or go on with what this step has so far


class Stopped(Exception):
    pass


def clock(seconds):
    tenths = round(seconds * 10)
    return f"{tenths // 600}:{tenths // 10 % 60:02d}.{tenths % 10}"


@functools.lru_cache(maxsize=None)
def running():
    """Which CourtClips this is: its git commit and when that was made, as "13e120c 2027-01-02 04:58". "?" without git (a ZIP)."""
    try:
        told = subprocess.run(["git", "log", "-1", "--format=%h %cd", "--date=format-local:%Y-%m-%d %H:%M"], cwd=Path(__file__).parent, capture_output=True, text=True)
    except OSError:
        return "?"
    return told.stdout.strip() or "?"


def start_log():
    """A file for this run, to paste into a chat when a clip comes out wrong. Never log a sign-in's cookies."""
    file = LOGS / f"{datetime.now():%Y-%m-%d-%H%M%S}.log"
    try:
        LOGS.mkdir(exist_ok=True)
        handler = logging.FileHandler(file, encoding="utf-8")
    except OSError as error:
        return print(f"No log this time: {error}")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("CourtClips %s, Python %s, %s, yt-dlp %s", running(), platform.python_version(), platform.platform(), version("yt-dlp"))
    print(f"Log: {file}")


def log_match(whistles, movement, rallies):
    """What a wrong clip is worked out from: every whistle, what it was taken for and how still the players were, then the top clips."""
    found = signals(whistles, movement)
    lines = [f"{clock(start)} {name} {longest:.1f}s" + ("" if still is None else f" {still:.2f}") for (start, _, still, longest), name in zip(found, label(found))]
    log.info("%d whistles, %d signals, picture %s. Time, name, longest toot, stillness (low is still):\n%s",
             len(whistles), len(found), "read" if movement else "not read", "\n".join(lines))
    top = [f"#{place} {clock(r.start)} to {clock(r.end)}, {r.why}" for place, r in enumerate(rank(rallies)[:SHOWN], 1)]
    log.info("%d rallies found. The top %d:\n%s", len(rallies), len(top), "\n".join(top))


def whistle_sides(file, whistles, going=lambda: True, start=0, end=None):
    """For the log, which side each whistle comes from: (all of it, its first 0.15 seconds, before the gym's echo), as `side`
    gives them. Then its `spectrum` on the left and on the right. Only as many as were reached when it ends early."""
    found, at_sample = [], 0
    with closing(media.sound(file, sides=2, start=start, end=end)) as pieces:
        for piece in pieces:
            while len(found) < len(whistles) and (at := round((whistles[len(found)].start - start) * SR) - at_sample) < piece.shape[1]:
                # shortcut: a whistle across two pieces is measured on the first part only, join them if sides decide rallies
                whistle = whistles[len(found)]
                left, right = piece[:, at : at + round((whistle.end - whistle.start) * SR)]
                first = round(0.15 * SR)
                found.append((side(left, right, whistle.freq), side(left[:first], right[:first], whistle.freq), np.stack([spectrum(left), spectrum(right)])))
            at_sample += piece.shape[1]
            if len(found) == len(whistles) or not going():
                break
    return found


def watch(file, start, end, seen, where=None, box=None, ref=None):
    """`media.movement`, kept beside the match: the same stretch of the same file is only watched once."""
    where, ref, box = [] if where is None else where, [] if ref is None else ref, list(box or [])
    kept = WORK / f"{name(Path(file))}.watched.npz"
    try:
        stat = os.stat(file)
    except OSError:
        return media.movement(file, seen=seen, start=start, end=end, where=where, box=box, ref=ref)
    mark = [stat.st_size, stat.st_mtime_ns, 2]  # the last number: raise it when movement is measured another way
    try:
        with np.load(kept) as old:
            times = old["times"]
            if old["mark"].tolist() == mark and (old["box"].tolist() if "box" in old else []) == box and old["span"][0] <= start and (end or math.inf) <= old["span"][1]:
                inside = (times >= start) & (times <= (end or math.inf))
                moved, parts, boxed = old["moved"][inside].tolist(), old["where"][inside], old["ref"][inside] if box else []  # all read before a list is touched
                where.extend(parts)
                ref.extend(boxed)
                log.info("Picture: kept from an earlier run")
                return (times[inside].tolist(), moved) if inside.any() else None
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error):
        pass  # none kept yet, or unreadable: watch it
    ended = False

    def seeing(seconds):
        nonlocal ended
        ended = seen(seconds)
        return ended

    moved = media.movement(file, seen=seeing, start=start, end=end, where=where, box=box, ref=ref)
    if moved:
        # shortcut: one stretch kept for each match, the latest; keep several if ranges get swapped back and forth
        upto = moved[0][-1] if ended else end or math.inf
        try:
            WORK.mkdir(parents=True, exist_ok=True)
            parts, boxed = (np.array(found, dtype=np.uint8).reshape(-1, 6, 8) for found in (where, ref))
            np.savez_compressed(kept, mark=mark, box=box, span=[start, upto], times=moved[0], moved=moved[1], where=parts, ref=boxed)
        except OSError as error:
            log.info("Couldn't keep what was watched: %s", error)
    return moved


def keep_numbers(file, whistles, sides, moved, loud=(), start=0, where=(), ref=(), box=()):
    """Everything the rallies were worked out from, in one file to send with the log. Numbers only: no sound, no picture."""
    if not Path(file).is_file():
        return
    out = WORK / f"{name(Path(file))}.numbers.npz"
    try:
        WORK.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            out,
            whistles=np.array(whistles, dtype=float).reshape(-1, 4),
            sides=np.array([found[:2] for found in sides], dtype=float).reshape(-1, 2),
            spectra=np.array([found[2] for found in sides], dtype=np.float32),
            times=moved[0] if moved else [],
            moved=moved[1] if moved else [],
            # How loud the gym is, 5 times a second from `loud_from`: a cheer after a rally shows here
            loud=np.array(loud[: len(loud) // 15 * 15], dtype=np.float32).reshape(-1, 15).mean(axis=1),
            loud_from=start,
            # Which parts of the picture moved at each of `times`: 6 rows of 8, each 0 to 255
            where=np.array(where, dtype=np.uint8).reshape(-1, 6, 8),
            # The same for the inside of the ref's box, `ref_box`: left, top, width, height as shares of the picture
            ref=np.array(ref, dtype=np.uint8).reshape(-1, 6, 8),
            ref_box=np.array(box or [], dtype=float),
        )
        log.info("Numbers to send with this log: %s, in the .work folder", out.name)
    except OSError as error:
        log.info("Couldn't save the numbers: %s", error)


def analyse(file, say=lambda step, share=None: None, start=0, end=None):
    """Every rally in a match, or between `start` and `end` seconds of it, in order. Also the stretch that was looked at,
    as (from, to) seconds: None for the whole match."""
    parts, kept, heard = [], np.zeros(0, dtype=np.float32), 0
    length, until = media.length(file), None
    if length and start >= length:
        raise ValueError(f"That range starts after the video ends, at {clock(length)}")
    if length and end:
        end = min(end, length)
    total = (min(end or length, length) if length else end or 0) - start  # seconds to get through

    def reached(step, seconds):
        say(step, seconds / total if total > 0 else None)

    say(STEPS[2])
    with closing(media.sound(file, start=start, end=end)) as pieces:  # ends ffmpeg at once when stopped early
        for piece in pieces:
            heard += len(piece) / SR
            reached(STEPS[2], heard)
            samples = np.concatenate([kept, piece])
            parts.append(frames(samples))
            # Carry the samples the next frame still needs, so frames stay 13 ms apart across pieces
            kept = samples[len(parts[-1].freq) * HOP :]
            if enough.is_set():
                total, until = heard, start + heard
                break
    if not parts:
        log.info("No sound in this video")
        return [], None if (start, end) == (0, None) else (start, end or length)
    sound = Frames(*(np.concatenate(column) for column in zip(*parts)))
    whistles = find_whistles(*sound)
    whistles = [whistle._replace(start=whistle.start + start, end=whistle.end + start) for whistle in whistles]

    def going():
        say(STEPS[2], 1)
        return until is not None or not enough.is_set()  # a press that already cut the listening short is used up

    try:
        sides = whistle_sides(file, whistles, going, start, end)
    except RuntimeError as error:  # only for the log: the match goes on without
        log.info("No sides: %s", error)
        sides = []
    # Logged before the long watch, so it's there if that goes wrong
    heard_at = [f"{clock(w.start)} {w.end - w.start:.1f}s {w.freq:.0f}Hz {w.level:.0f}dB" for w in whistles]
    heard_at = [line + (f" {sides[i][0]:+.1f} {sides[i][1]:+.1f}" if i < len(sides) else "") for i, line in enumerate(heard_at)]
    log.info("%d whistles heard. Time, length, pitch, loudness, then side in dB (+ left, - right, all 0 for a mono video): whole, first moment:\n%s",
             len(whistles), "\n".join(heard_at))
    say(STEPS[3])

    def seen(seconds):
        nonlocal until
        reached(STEPS[3], seconds - start)
        if enough.is_set():
            until = seconds
            return True

    where, ref, box = [], [], read_box(file)
    if box:
        log.info("Watching the ref's box: %s", " ".join(f"{share:.3f}" for share in box))
    moved = watch(file, start, until or end, seen, where, box, ref)
    if until is not None:
        log.info("Ended early, at %s", clock(until))
        whistles = [whistle for whistle in whistles if whistle.end <= until]
    keep_numbers(file, whistles, sides, moved, sound.level, start, where, ref, box)
    rallies = find_rallies(whistles, moved)
    log_match(whistles, moved, rallies)
    return rallies, None if (start, end, until) == (0, None, None) else (start, until or end or length)


def fetch(source, say=lambda step, share=None: None, signed_in=False):
    """A link or a file on this computer → (file, title)."""
    if Path(source).is_file():
        return Path(source).resolve(), Path(source).stem
    say(STEPS[0])
    return media.download(source, WORK, signin.cookies() if signed_in else None, say)


def name(file):
    """What a match's clips are named after, safe in a web address. Cameras reuse file names, so a file that wasn't
    downloaded also gets a mark made from where it is: one match's clips never replace another's."""
    plain = re.sub(r"[^\w-]+", "-", file.stem, flags=re.ASCII)[:60].strip("-") or "match"
    return plain if file.parent == WORK else f"{plain}-{hashlib.sha256(str(file).encode()).hexdigest()[:8]}"


def move_old_work(old, new):
    """The folder was called `work` before Jan 2: what's in it is kept, under the new name."""
    if not old.is_dir():
        return
    try:
        if new.exists():
            raise OSError(f"{new.name} is already there")
        old.rename(new)
    except OSError as error:
        print(f"Couldn't rename the {old.name} folder to {new.name}, so what's in it isn't used: {error}")


# What Mike said the ref did at a whistle (docs/spec/detection.md, "The ref's signals"). His own names are added to these
SIGNALS = ("Serve", "Point left", "Point right", "No signal", "Can't tell")


def pulled():
    """The last time the site's answers were fetched, as the page shows it: "68 answers, as of 2027-01-02 09:10". "" if never."""
    try:
        last = (WORK / "review-log.txt").read_text(encoding="utf-8").splitlines()[-1]
    except (OSError, IndexError):
        return ""
    found = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d)  (\d+) answers", last)
    return f"{found[2]} answers, as of {found[1]}" if found else ""


def signals_file(file):
    return WORK / f"{name(Path(file))}.signals.json"


def read_signals(file, kept=None):
    """{"whistle's time, to a tenth": what the ref did}"""
    try:
        said = json.loads((kept or signals_file(file)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def signal_times(file):
    """When this match's whistles were, from its last run, in an order that stays the same and jumps around the match:
    the first ones named are then from all of it, not its first five minutes."""
    try:
        with np.load(WORK / f"{name(Path(file))}.numbers.npz") as kept:
            times = [round(float(start), 1) for start in kept["whistles"][:, 0]]
    except (OSError, ValueError, KeyError, IndexError, EOFError, zipfile.BadZipFile, zlib.error):  # the last three: being written by the other window
        return []
    times = list(dict.fromkeys(times))  # two in the same tenth of a second are one to name
    random.Random(0).shuffle(times)
    return times


def signal_video(match):
    """The video of a match in the .work folder, by the name its files there start with, or None. Any match that was
    downloaded, and the one on the page now: no link has to be pasted again."""
    if not re.fullmatch(r"[\w-]{1,80}", match):
        return None
    with lock:
        now = job.get("file")
    if now and name(Path(now)) == match:
        return now
    return str(WORK / f"{match}.mp4") if (WORK / f"{match}.mp4").is_file() else None


def signal_matches():
    """The matches whose whistles can be named: run at least once, with the ref marked."""
    found = []
    for numbers in sorted(WORK.glob("*.numbers.npz")):
        file = signal_video(numbers.name[:-12])
        if file and read_box(file):
            found.append({"match": numbers.name[:-12]} | {key: value for key, value in next_signal(file).items() if key in ("named", "whistles")})
    return found


def next_signal(file):
    """What the page needs for the next whistle nobody has named."""
    times, said = signal_times(file), read_signals(file)
    names = list(dict.fromkeys([*SIGNALS, *(says for kept in sorted(WORK.glob("*.signals.json")) for says in read_signals(None, kept).values() if isinstance(says, str))]))  # names used for any match
    return {"at": next((at for at in times if f"{at:.1f}" not in said), None), "named": sum(f"{at:.1f}" in said for at in times), "whistles": len(times), "names": names[:40]}


def labels_file(file):
    return WORK / f"{name(Path(file))}.labels.json"


def read_labels(file):
    """What was said about this match's clips so far: {"from-to": {"start", "end", "starts", "ends", ...}}, times in seconds.
    A file that's there but can't be read is a ValueError: it's what a model learns from, so nothing may write over it."""
    try:
        found = json.loads(labels_file(file).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise ValueError(str(error)) from error
    if not isinstance(found, dict) or not all(isinstance(said, dict) for said in found.values()):
        raise ValueError("not a list of clips")
    for said in found.values():
        if said.get("label") in tuple(OLD_LABELS):  # one it doesn't know stays as it is; an answer given since wins
            said.update(OLD_LABELS[said.pop("label")] | said)
    return found


def box_file(file):
    return WORK / f"{name(Path(file))}.ref.json"


def right_box(box):
    """Whether `box` is a left, top, width and height that fit inside the picture, as shares of it."""
    if not (isinstance(box, list) and len(box) == 4 and all(isinstance(share, (int, float)) and not isinstance(share, bool) for share in box)):
        return False
    left, top, wide, high = box
    return all(0 <= share <= 1 for share in box) and wide >= 0.01 and high >= 0.01 and left + wide <= 1 and top + high <= 1


def asked_for_box(file):
    """Whether this match's box was answered before, with a box or with "no ref". A damaged answer counts as none."""
    try:
        json.loads(box_file(file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return True


@functools.lru_cache(maxsize=4)
def seconds_of(file):
    """`media.length`, remembered: the page asks for a picture of the same match again and again."""
    return media.length(file) or 0


def read_box(file):
    """The box drawn around this match's ref, or None."""
    try:
        box = json.loads(box_file(file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return box if right_box(box) else None


def stretch_key(start, end):
    return f"{start:.1f}-{end:.1f}"


def teller():
    """What a run reports its steps with: to the page and the log, and where Stop is noticed."""
    logged = 0  # tenths of this step

    def say(step, share=None):
        nonlocal logged
        share = None if share is None else min(1, round(share, 2))
        # share: how much of the step is done, 0 to 1. None when nobody can tell
        if stop.is_set():
            raise Stopped
        with lock:
            if step != job["step"]:
                log.info(step)
                logged = 0
                enough.clear()
            if share and int(share * 10) > logged:
                logged = int(share * 10)
                log.info("  %d%%", logged * 10)
            job.update(step=step, share=share)

    return say


asks = itertools.count(1)


def ask_for_box(file):
    """Waits for the ref's box on the page, the first time a match is run: it has to be there before the long watch."""
    if asked_for_box(file):
        return
    answered.clear()
    with lock:
        job.update(file=str(file), asking=next(asks))  # a number of its own: the page can tell one match's question from the next
    log.info("Waiting for the ref's box")
    try:
        while not answered.wait(0.2):
            if stop.is_set():
                raise Stopped
    finally:
        with lock:
            job["asking"] = False


def send_matches(links, signed_in=False):
    """Several matches for the review site. Three things go on at once: the videos download, one after another; each one that has
    arrived asks for its ref's box; and each one with a box has its rallies found and sent, one at a time, since
    watching takes the whole graphics card. No clips are cut. One match failing doesn't stop the others."""
    say = teller()
    links = list(links)
    matches = [{"title": link, "note": "Waiting", "failed": False, "done": False} for link in links]
    files, arrived, boxed = {}, queue.SimpleQueue(), queue.SimpleQueue()
    asked = sent = found = 0  # matches through each of the three: downloaded and asked about, given to the finder, done there

    def note(at, **what):
        with lock:
            matches[at].update(what)
            job["matches"] = [dict(match) for match in matches]

    def failed(at, step, error):
        log.error("Match %d failed while %s", at + 1, step, exc_info=error)
        note(at, note=(str(error) or type(error).__name__)[:300], failed=True, done=True)

    def get(at, link):
        def progress(step, share=None):
            if stop.is_set():
                raise Stopped
            note(at, note=step if share is None else f"{step}, {share:.0%}")

        try:
            progress("Getting the video")
            if not site.shows(site.video(link)):
                raise RuntimeError("YouTube doesn't allow this video on other sites, or it's private: the review site couldn't show it")
            file, title = fetch(link, progress, signed_in)
            log.info("Match %d: %s, %s, %s", at + 1, title, clock(media.length(file) or 0), media.picture(file))
            note(at, title=title, note="Waiting for the ref's box")
            files[at] = file
        except Stopped:
            pass
        except Exception as error:
            failed(at, "getting it", error)
        finally:
            arrived.put(at)

    def find():
        nonlocal found
        while (at := boxed.get()) is not None:
            found += 1
            if stop.is_set():
                continue
            try:
                note(at, note="Finding the rallies")
                log.info("Match %d: finding the rallies", at + 1)
                rallies, _ = analyse(files[at], say)
                note(at, note="Sending")
                added = site.send(site.video(links[at]), [(rally.start, rally.end) for rally in rallies]) if rallies else 0  # the site takes no empty match
                log.info("Match %d: %d rallies found, %d new on the site", at + 1, len(rallies), added)
                note(at, note=f"{len(rallies)} rallies found, {added} new on the review site" if rallies else "No rallies found", done=True)
            except Stopped:
                pass
            except Exception as error:
                failed(at, "finding its rallies", error)
            with lock:
                job.update(step="Waiting for the next match", share=None)  # not still "watching" while a box or a download is waited for

    log.info("%d matches for the review site, YouTube sign-in: %s", len(links), signed_in)
    try:
        note(0)
        finder = threading.Thread(target=find, daemon=True)
        finder.start()
        try:
            with ThreadPoolExecutor(1) as getting:  # one at a time (Mike, Jan 2): YouTube may slow or refuse more
                for at, link in enumerate(links):
                    getting.submit(get, at, link)
                while True:
                    with lock:  # matches added on the page join in, until the last one here is done
                        have = {site.video(link) for link in links}
                        new = list({site.video(link): link for link in more if site.video(link) not in have}.values())
                        more.clear()
                        if not new and asked == len(links) and found == sent:
                            job["adding"] = False
                            break
                        matches.extend({"title": link, "note": "Waiting", "failed": False, "done": False} for link in new)
                    for link in new:
                        log.info("Match %d added to this run", len(links) + 1)
                        links.append(link)
                        note(len(links) - 1)
                        getting.submit(get, len(links) - 1, link)
                    if stop.is_set():
                        raise Stopped
                    try:
                        at = arrived.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    asked += 1
                    if at in files:
                        note(at, note="Draw the ref's box")
                        ask_for_box(files[at])
                        with lock:
                            job["file"] = None  # its box is drawn: nothing on the page may change it during the long part
                        note(at, note="Waiting its turn")
                        sent += 1
                        boxed.put(at)
        finally:
            boxed.put(None)
            finder.join()
        if stop.is_set():  # pressed during the last send
            raise Stopped
        with lock:
            job.update(status="done", step="", title=f"{len(links)} {'match' if len(links) == 1 else 'matches'} for the review site", file=None)
        log.info("Done")
    except Stopped:
        log.info("Stopped")
        for at, match in enumerate(matches):
            if not match["done"]:
                note(at, note="Stopped")
        with lock:
            job.update(status="stopped", step="", file=None)
    except Exception as error:  # the page shows it: a thread's error would otherwise be lost
        log.exception("Failed")
        with lock:
            job.update(status="error", error=str(error)[:300], file=None)
    finally:
        with lock:
            job["adding"] = False
            more.clear()


def run(link, points, signed_in=False, start=0, end=None):
    say = teller()
    log.info("Match: %s, points played: %s, YouTube sign-in: %s, from %s to %s", link if media.LINK.fullmatch(link) else Path(link).name,
             points, signed_in, clock(start), clock(end) if end else "the end")
    try:
        file, title = fetch(link, say, signed_in)
        log.info("%s, %s, %s", title, clock(media.length(file) or 0), media.picture(file))
        ask_for_box(file)
        rallies, span = analyse(file, say, start, end)
        top = rank(rallies)[:SHOWN]
        folder = WORK / name(file)
        folder.mkdir(parents=True, exist_ok=True)
        shown = []
        try:
            said = read_labels(file)
        except ValueError as error:
            log.info("Couldn't read %s: %s", labels_file(file).name, error)
            said = {}
        for place, rally in enumerate(top, 1):
            say(STEPS[4], (place - 1) / len(top))
            saved = f"{round(rally.start):05d}.mp4"
            media.cut(file, rally.start - LEAD, rally.end + TAIL, folder / saved)
            shown.append({"id": saved, "clip": f"/clip/{folder.name}/{saved}", "start": rally.start, "end": rally.end, "doubt": rally.doubt,
                          **{key: said.get(stretch_key(rally.start, rally.end), {}).get(key) for key in (*PARTS, *KINDS)}})
            if enough.is_set():
                log.info("Ended early: %d clips of %d", place, len(top))
                break
        with lock:
            if stop.is_set():  # pressed during the last clip
                raise Stopped
            job.update(status="done", step="", title=title, rallies=shown, found=len(rallies), points=points, span=span, file=str(file), ref=read_box(file))
        log.info("Done")
    except Stopped:
        log.info("Stopped")
        with lock:
            job.update(status="stopped", step="")
    except Exception as error:  # the page shows it: a thread's error would otherwise be lost
        log.exception("Failed")
        with lock:
            job.update(status="error", error=str(error)[:300])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, kind="application/json", **more):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for header, value in more.items():
            self.send_header(header.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        # Another website open in the browser must not be able to drive this page's server
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if not self.local():
            return self.send(403, {"error": "local only"})
        if self.path == "/":
            return self.send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/state":
            with lock:
                return self.send(200, {k: v for k, v in job.items() if k != "file"} | {"version": running(), "pulled": pulled()})
        # After &: only there to make the address new, so the browser asks again
        if re.fullmatch(r"/still(\?\d{0,15}(&\d{1,15})?)?", self.path):  # a picture of the match on the page, to draw the ref's box on
            if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):  # another website's page: it would start ffmpeg
                return self.send(403, {"error": "local only"})
            with lock:
                file = job.get("file")
            try:
                # The number asked for picks one of ten moments spread over the match: the ref isn't on the stand in all of them
                at = seconds_of(file) * ((int(self.path[7:].split("&")[0] or 0) + 2) % 10 + 0.5) / 10 if file else 0
                return self.send(200, media.still(file, at), "image/jpeg") if file else self.send(404, {"error": "not found"})
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                return self.send(404, {"error": "not found"})
        signal = re.fullmatch(r"/signal\?([\w-]{1,80})&(\d{1,6}\.\d)(&clip)?", self.path)  # what a match's ref did at the whistle then
        if signal:
            if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
                return self.send(403, {"error": "local only"})
            file = signal_video(signal[1])
            box = file and read_box(file)
            if not box or float(signal[2]) not in signal_times(file):
                return self.send(404, {"error": "not found"})
            try:
                kept = WORK / f"{signal[1]}.signals" / f"{signal[2]}.jpg"  # kept: to send along when a model is made from them
                kept.parent.mkdir(parents=True, exist_ok=True)
                if signal[3]:  # the same moment moving, and longer: what the ref does next tells a point from a serve
                    kept, new = kept.with_suffix(".mp4"), kept.with_suffix(".new.mp4")
                    if not kept.is_file():
                        media.blip(file, float(signal[2]), box, new)
                        os.replace(new, kept)  # never a half-written one, when both windows ask at once
                    return self.send(200, kept.read_bytes(), "video/mp4")
                if not kept.is_file():
                    kept.write_bytes(media.strip(file, float(signal[2]), box))
                return self.send(200, kept.read_bytes(), "image/jpeg")
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                return self.send(404, {"error": "not found"})
        clip = re.fullmatch(r"/clip/([\w-]{1,80})/(\d{5}\.mp4)", self.path)
        if clip and (WORK / clip[1] / clip[2]).is_file():
            whole = (WORK / clip[1] / clip[2]).read_bytes()
            # The browser only lets a clip be skipped through if it can ask for a part of it
            part = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            first, last = (int(part[1]), min(int(part[2] or len(whole)), len(whole) - 1)) if part else (0, -1)
            if first <= last:
                return self.send(206, whole[first : last + 1], "video/mp4", Content_Range=f"bytes {first}-{last}/{len(whole)}")
            return self.send(200, whole, "video/mp4", Accept_Ranges="bytes")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.send(403, {"error": "local only"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 100_000)))
        except ValueError:
            return self.send(400, {"error": "bad request"})
        if not isinstance(body, dict) or not isinstance(body.get("ids", []), list):
            return self.send(400, {"error": "bad request"})
        if self.path == "/start":
            link, points = str(body.get("link", "")).strip().strip('"'), body.get("points")
            links = link.split()  # several, for the review site
            if body.get("send") is True:
                if not links or len(links) > 50 or not all(media.LINK.fullmatch(one) for one in links):
                    return self.send(400, {"error": "Only YouTube links can go to the review site, one on each line"})
                links = list({site.video(one): one for one in links}.values())  # each video once, however its link is written
                try:
                    site.settings()
                except ValueError as error:
                    return self.send(400, {"error": str(error)})
            elif len(links) > 1 and all(media.LINK.fullmatch(one) for one in links):
                return self.send(400, {"error": "Several matches at once only go to the review site: tick Send to the review site"})
            if body.get("send") is not True and not media.LINK.fullmatch(link) and not os.path.isfile(link):
                return self.send(400, {"error": "That isn't a YouTube link, or a video file on this computer"})
            start, end = body.get("from") or 0, body.get("to")
            day = 86400 if end is None else end
            if not all(isinstance(at, (int, float)) for at in (start, day)) or not 0 <= start <= day - 1 <= 86400:
                return self.send(400, {"error": "The range has to end after it starts"})
            with lock:
                if job["status"] == "working" and job["adding"] and body.get("send") is True:
                    more.extend(links)  # they join the run that's going
                    return self.send(200, {"added": len(links)})
                if job["status"] == "working":
                    return self.send(409, {"error": "Already working. To add matches to this run, tick Send to the review site" if job["adding"] else "Already working on a match"})
                job.update(status="working", step="Getting the videos" if body.get("send") is True else "Starting", steps=STEPS[2:4] if body.get("send") is True else STEPS if media.LINK.fullmatch(link) else STEPS[2:], share=None, rallies=[], error="", adding=body.get("send") is True, title="", points=None, found=0, span=None, ref=None, matches=[], file=None, asking=False)
                stop.clear()
                enough.clear()
            points = points if isinstance(points, int) and 0 < points < 1000 else None
            if body.get("send") is True:
                threading.Thread(target=send_matches, args=(links, body.get("signin") is True), daemon=True).start()
            else:
                threading.Thread(target=run, args=(link, points, body.get("signin") is True, start, end), daemon=True).start()
            return self.send(200, {})
        if self.path == "/site":  # the matches on the review site; with `hide`, one is taken off it first
            hide = body.get("hide")
            if hide is not None and not (isinstance(hide, str) and re.fullmatch(r"[\w-]{11}", hide)):
                return self.send(400, {"error": "That isn't a YouTube video"})
            try:
                found = site.matches(hide)
            except (ValueError, RuntimeError, OSError, LookupError, TypeError) as error:
                return self.send(400, {"error": str(error)[:300] or "The review site's answer couldn't be read"})
            if hide:
                log.info("Review site: %s taken off", hide)
            return self.send(200, {"matches": found})
        if self.path == "/answers":  # what people said on the review site, kept beside the matches to send with a log
            try:
                said = site.answers()
            except (ValueError, RuntimeError, OSError, LookupError, TypeError) as error:  # the last two: an answer that isn't the site's
                return self.send(400, {"error": str(error)[:300] or "The review site's answer couldn't be read"})
            WORK.mkdir(parents=True, exist_ok=True)
            # Where people didn't agree, a link to each rally for Mike to judge himself (docs/spec/review.md)
            recheck = sorted({f"https://youtu.be/{video}?t={int(max(0, one['start'] - LEAD))}" for video, each in said.items() for one in each if one.get("disagreed")})
            # How many rallies each person rated, most first. A person is one browser: the site keeps no names or addresses
            when = lambda stamp: f"{datetime.fromisoformat(stamp).astimezone():%Y-%m-%d %H:%M}"  # the site's clock is UTC; this computer's here
            by = {}
            for one in (one for each in said.values() for one in each):
                by.setdefault(one["rater"], []).append(one["at"])
            who = sorted(({"rated": len(times), "first": when(min(times)), "last": when(max(times))} for times in by.values()), key=lambda person: -person["rated"])
            people = [person["rated"] for person in who]
            (WORK / "review-answers.json").write_text(json.dumps({"people": who, "recheck": recheck, "answers": said}, indent=1), encoding="utf-8")
            count = sum(len(each) for each in said.values())
            log.info("Review site: %d answers for %d matches from %d people %s, %d rallies to recheck", count, len(said), len(people), people, len(recheck))
            with open(WORK / "review-log.txt", "a", encoding="utf-8") as kept:  # one line a download, to see it grow
                kept.write(f"{datetime.now():%Y-%m-%d %H:%M}  {count} answers, {len(said)} matches, {len(people)} people {people}, {len(recheck)} to recheck\n")
            return self.send(200, {"answers": count, "matches": len(said), "people": people, "recheck": len(recheck), "file": str(WORK / "review-answers.json"), "log": str(WORK / "review-log.txt")})
        if self.path == "/stop":
            with lock:
                if job["status"] != "working":
                    return self.send(409, {"error": "Nothing is running"})
                if not body.get("keep"):
                    stop.set()
                elif body.get("step") == job["step"] and job["step"] in STEPS[2:]:
                    enough.set()
                else:  # the page is a moment behind: this would cut short a step that has only just begun
                    return self.send(409, {"error": "That step had just finished. Click again to cut this one short"})
            return self.send(200, {})
        if self.path == "/signin":
            try:
                signin.open_window()
            except (RuntimeError, OSError) as error:
                log.exception("Sign-in window failed")
                return self.send(500, {"error": str(error)[:300]})
            return self.send(200, {})
        if self.path == "/ref":
            with lock:
                file, box = job.get("file"), body.get("box")
                if "box" not in body or box is not None and not right_box(box):  # None: there's no ref in the picture
                    return self.send(400, {"error": "That isn't a box inside the picture"})
                if not file:
                    return self.send(400, {"error": "Find a match's rallies first"})
                if "asking" in body and body["asking"] != job["asking"]:  # drawn on the picture of the match before
                    return self.send(409, {"error": "That picture was another match's. Draw the box on this one"})
                try:
                    WORK.mkdir(parents=True, exist_ok=True)
                    box_file(file).write_text(json.dumps(box), encoding="utf-8")
                except OSError as error:
                    return self.send(500, {"error": f"Couldn't save the box: {error}"[:300]})
                job["ref"] = box
                shutil.rmtree(WORK / f"{name(Path(file))}.signals", ignore_errors=True)  # the ref's pictures were cut around the old box
            answered.set()
            log.info("Ref's box: %s", " ".join(f"{share:.3f}" for share in box) if box else "none, no ref in the picture")
            return self.send(200, {})
        if self.path == "/signal":  # no match: which matches can be named. With `at` and `says`: names one whistle
            if "match" not in body:
                return self.send(200, {"matches": signal_matches()})
            file = signal_video(body["match"]) if isinstance(body["match"], str) else None
            if not file or not read_box(file):
                return self.send(400, {"error": "That match hasn't been run with its ref marked"})
            if "at" in body:
                at, says = body.get("at"), body.get("says")
                if not isinstance(says, str) or not re.fullmatch(r"[\w][\w '-]{0,29}", says) or at not in signal_times(file):
                    return self.send(400, {"error": "A name is up to 30 letters, numbers and spaces"})
                try:
                    with lock:
                        kept = signals_file(file)
                        kept.with_suffix(".new").write_text(json.dumps(read_signals(file) | {f"{at:.1f}": says}, indent=1), encoding="utf-8")
                        os.replace(kept.with_suffix(".new"), kept)  # all of it or none: a crash can't leave half a file
                except OSError as error:
                    return self.send(500, {"error": f"Couldn't save it: {error}"[:300]})
            return self.send(200, next_signal(file))
        if self.path == "/label":
            with lock:
                file, new = job.get("file"), {key: body[key] for key in (*PARTS, *KINDS) if key in body}
                place = next((place for place, rally in enumerate(job["rallies"], 1) if rally["id"] == body.get("id")), None)
                # An answer of None takes it back
                right = new and all(new.get(part) in (*PARTS[part], None) for part in PARTS) and all(isinstance(new.get(kind, False), bool) for kind in KINDS)
                if not right:
                    return self.send(400, {"error": "That isn't something to say about a clip"})
                if not file or not place:
                    return self.send(400, {"error": "That clip isn't on the page any more"})
                rally = job["rallies"][place - 1]
                key, kept = stretch_key(rally["start"], rally["end"]), labels_file(file)
                try:  # shortcut: written while the page's other questions wait, a few KB; move it out if that's ever felt
                    said = read_labels(file)
                    said[key] = said.get(key, {}) | {"start": rally["start"], "end": rally["end"]} | new
                    WORK.mkdir(parents=True, exist_ok=True)
                    kept.with_suffix(".new").write_text(json.dumps(said, indent=1), encoding="utf-8")
                    os.replace(kept.with_suffix(".new"), kept)  # all of it or none: a crash can't leave half a file
                except (OSError, ValueError) as error:
                    return self.send(500, {"error": f"Couldn't save that in {kept.name}: {error}"[:300]})
                rally.update(new)
            log.info("Clip #%d, %s to %s, said: %s", place, clock(rally["start"]), clock(rally["end"]), new)
            return self.send(200, {})
        if self.path == "/export":
            with lock:
                file, rallies = job.get("file"), {r["id"]: r for r in job["rallies"]}
            picked = [rallies[i] for i in body.get("ids", []) if isinstance(i, str) and i in rallies]
            if not file or not picked:
                return self.send(400, {"error": "Pick at least one clip"})
            try:
                center, zoom = float(body.get("center", 0.5)), float(body.get("zoom", 1))
            except (TypeError, ValueError, OverflowError):
                return self.send(400, {"error": "Crop and zoom have to be numbers"})
            places = [f"#{place}" for place, rally in enumerate(rallies.values(), 1) if rally in picked]
            log.info("Exporting %s, crop %s, zoom %s", " ".join(places), center, zoom)
            CLIPS.mkdir(exist_ok=True)
            try:
                for rally in picked:
                    out = CLIPS / f"{name(Path(file))}-{rally['id']}"
                    media.cut_vertical(file, rally["start"] - LEAD, rally["end"] + TAIL, out, center, zoom)
            except (RuntimeError, OSError) as error:
                log.exception("Export failed")
                return self.send(500, {"error": str(error)[:300]})
            return self.send(200, {"folder": str(CLIPS), "count": len(picked)})
        self.send(404, {"error": "not found"})


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows a second copy could otherwise share the port, each with its own match


def check(source, points):
    last = None

    def say(step, share=None):
        nonlocal last
        if step != last:  # once a step, not at every percent
            print(step)
        last = step

    try:
        file, _ = fetch(source, say)
        rallies, _ = analyse(file, say)
    except (RuntimeError, ValueError) as error:
        return print(error)
    print(f"Rallies found: {len(rallies)}" + (f"   Points played: {points}   Difference: {len(rallies) - points:+d}" if points else ""))
    for place, rally in enumerate(rank(rallies)[:10], 1):
        start = round(rally.start)
        print(f"{place:2d}. {start // 60}:{start % 60:02d}  {rally.end - rally.start:4.1f}s  {rally.why}")


def main():
    parser = argparse.ArgumentParser(prog="python -m courtclips", description="Rally clips from a full match video.")
    sub = parser.add_subparsers(dest="command")
    checker = sub.add_parser("check", help="count the rallies in a match and compare with the points played")
    checker.add_argument("source", help="a YouTube link, or a video file on this computer")
    checker.add_argument("--points", type=int, help="points played in the match: both teams' scores in every set, added up")
    sub.add_parser("signals", help="a second window, only for naming the ref's signals, that can be open while matches are run")
    args = parser.parse_args()
    global PORT
    page = ""
    if args.command == "signals":
        PORT, page = PORT + 1, "#signals"
    if args.command == "check":
        start_log()
        return check(args.source, args.points)
    try:
        server = Server(("127.0.0.1", PORT), Handler)  # this computer only, never the network
    except OSError:
        return print(f"CourtClips is already open at http://127.0.0.1:{PORT}")
    move_old_work(HOME / "work", WORK)
    print(f"CourtClips {running()} is open at http://127.0.0.1:{PORT}  (Ctrl+C here to stop)")
    start_log()
    webbrowser.open(f"http://127.0.0.1:{PORT}/{page}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        stop.set()  # downloads still waiting their turn give up, so the window closes now


if __name__ == "__main__":
    main()
