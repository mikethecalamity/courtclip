"""A YouTube sign-in kept in a Chrome profile of CourtClips' own, apart from the person's everyday Chrome (docs/spec/review.md).

The sign-in window is plain Chrome with nothing attached: Google refuses sign-ins in a browser a program is driving. Once it's closed,
Chrome is opened out of sight on the same profile and asked for YouTube's cookies, since only Chrome itself can unlock them."""
import atexit
import contextlib
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from websockets.sync.client import connect

PROFILE = Path.home() / ".courtclip" / "chrome"  # outside the project: a new download of CourtClips keeps the sign-in
PAGE = "https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26next%3D%252F"

using = threading.Lock()  # one Chrome at a time can have the profile open


def chrome():
    folders = [os.environ.get(place) for place in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    places = [Path(folder) / "Google/Chrome/Application/chrome.exe" for folder in folders if folder]
    places.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    found = next((str(place) for place in places if place.is_file()), None) or shutil.which("google-chrome")
    if not found:
        raise RuntimeError("Couldn't find Chrome on this computer")
    return found


def start(*args):
    PROFILE.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        [chrome(), f"--user-data-dir={PROFILE}", "--no-first-run", "--no-default-browser-check", *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def open_window():
    if using.locked():
        raise RuntimeError("Still reading your sign-in. Try again in a moment")
    start("--disable-background-mode", PAGE)  # closing the window has to close Chrome, or the profile stays in use


def cookies():
    """YouTube's cookies from the profile, as the text of a cookies.txt. Only ever held in memory."""
    with using:
        return as_text(read())


def read():
    if not PROFILE.is_dir():
        raise RuntimeError("Click Sign in to YouTube first")
    address = PROFILE / "DevToolsActivePort"  # Chrome writes where it's listening here
    address.unlink(missing_ok=True)
    hidden = start("--headless=new", "--remote-debugging-port=0", "about:blank")
    atexit.register(hidden.kill)  # CourtClips closed partway must not leave it running
    try:
        stop = time.monotonic() + 20
        while not (address.is_file() and len(lines := address.read_text().split()) == 2):
            # With its window still open, Chrome hands over to that window and quits
            if hidden.poll() is not None or time.monotonic() > stop:
                raise RuntimeError("Close the Chrome window you signed in with, then try again")
            time.sleep(0.1)
        with connect(f"ws://127.0.0.1:{lines[0]}{lines[1]}", proxy=None, max_size=None) as browser:
            browser.send(json.dumps({"id": 1, "method": "Storage.getCookies"}))
            while (answer := json.loads(browser.recv(timeout=20))).get("id") != 1:
                pass
            browser.send(json.dumps({"id": 2, "method": "Browser.close"}))
        with contextlib.suppress(subprocess.TimeoutExpired):
            hidden.wait(10)
    finally:
        if hidden.poll() is None:
            hidden.kill()
    return answer["result"]["cookies"]


def as_text(found):
    ours = [c for c in found if c["domain"].lstrip(".") == "youtube.com" or c["domain"].endswith(".youtube.com")]
    if not any(c["name"] == "LOGIN_INFO" for c in ours):
        raise RuntimeError("You're not signed in to YouTube yet. Click Sign in to YouTube")
    yes = {True: "TRUE", False: "FALSE"}
    rows = [
        (c["domain"], yes[c["domain"].startswith(".")], c["path"], yes[c["secure"]], str(max(0, int(c["expires"]))), c["name"], c["value"])
        for c in ours
    ]
    return "# Netscape HTTP Cookie File\n" + "".join("\t".join(row) + "\n" for row in rows)
