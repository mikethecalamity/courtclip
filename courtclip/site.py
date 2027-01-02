"""The review website (docs/spec/review.md, "The website"): what the app sends it, and nothing else."""
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

SETTINGS = Path.home() / ".courtclip" / "site.json"  # beside the sign-in: never in the repository, never in a log
HOW = f'To send matches to the review site, save its address and your key in {SETTINGS}, as {{"url": "https://...", "key": "..."}}'


def settings():
    """(address, key), or ValueError saying how to set them."""
    try:
        kept = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))  # -sig: Notepad and PowerShell put a mark at the start
        url, key = kept["url"].rstrip("/"), kept["key"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError(HOW) from None
    if not re.fullmatch(r"https://[\w.-]+", url) or not isinstance(key, str) or not re.fullmatch(r"[\w-]{16,}", key):
        raise ValueError(HOW)
    return url, key


def video(link):
    """The YouTube video a link is to."""
    return re.search(r"(?:[?&]v=|live/|shorts/|youtu\.be/)([\w-]{11})", link).group(1)  # [?&]: not the tail of another parameter, like rv=


def shows(video):
    """Can this video be played on another website? Asked of YouTube, which answers without a sign-in."""
    try:
        with urllib.request.urlopen(f"https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v={video}", timeout=15):
            return True
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403, 404):  # gone, private, or its owner doesn't allow it
            return False
        raise


def ask(**what):
    url, key = settings()
    asked = urllib.request.Request(f"{url}/api/rpc", json.dumps(what).encode(), {"Content-Type": "application/json"})
    asked.add_unredirected_header("Authorization", f"Bearer {key}")  # not passed on if the site ever answers with a redirect
    try:
        with urllib.request.urlopen(asked, timeout=60) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        try:
            said = json.load(error)["error"]
        except (ValueError, KeyError, TypeError):
            said = f"error {error.code}"
        raise RuntimeError(f"The review site said: {said}") from None


def send(video, rallies):
    """A match's rallies, as (start, end) → how many of them the site didn't have yet."""
    return ask(do="send", youtube=video, rallies=[[start, end] for start, end in rallies])["added"]


def matches(hide=None):
    """The matches on the site → [{youtube, gone, rallies, answers}]. `hide` takes one off first: nobody is handed it
    again, its answers are kept, and sending it again puts it back."""
    if hide:
        ask(do="hide", youtube=hide)
    return ask(do="matches")["matches"]


def answers():
    """Everything people have said on the site → {video: [each answer, with its rally's start and end]}."""
    return {match["youtube"]: ask(do="answers", youtube=match["youtube"])["answers"] for match in ask(do="matches")["matches"]}
