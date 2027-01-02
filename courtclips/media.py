"""Getting a match onto this computer, reading its sound, and cutting clips. Everything that touches files or other programs."""
import io
import logging
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from .whistles import SR

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
# One video only: a playlist or channel link would download everything in it
LINK = re.compile(
    r"https://(?:(?:www\.|m\.)?youtube\.com/(?:watch\?(?:[\w=&.%-]*&)?v=|live/|shorts/)|youtu\.be/)[\w-]{11}(?:[?&][\w=&.%-]*)?"
)


def _run(args):
    # A list, never a shell string: links, titles and file names are untrusted (SPEC.md)
    done = subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, args)], capture_output=True)
    if done.returncode:
        raise RuntimeError(done.stderr.decode(errors="replace").strip()[-400:] or "ffmpeg failed")


def download(link, folder, cookies=None, say=lambda step, share=None: None):
    """Downloads a YouTube link into `folder`. Returns (file, title). The file is named by the video's id, never its title.
    `cookies` is a YouTube sign-in, as the text of a cookies.txt."""
    if not LINK.fullmatch(link):
        raise ValueError("That isn't a YouTube link")
    import deno
    import yt_dlp

    def progress(now):
        total = now.get("total_bytes") or now.get("total_bytes_estimate")
        # The picture and the sound come as two downloads
        what = "sound" if now.get("info_dict", {}).get("vcodec") == "none" else "video"
        say(f"Downloading the {what}", now.get("downloaded_bytes", 0) / total if total else None)

    folder.mkdir(parents=True, exist_ok=True)
    options = {
        "progress_hooks": [progress],
        # H.264 when YouTube has it: graphics cards from before 2020 can't read the newer AV1, and a processor reads it slowly
        "format": "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "outtmpl": str(folder / "%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "ffmpeg_location": FFMPEG,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "js_runtimes": {"deno": {"path": deno.find_deno_bin()}},  # pip's folder for programs is often not on PATH
    }
    if cookies:
        options["cookiefile"] = io.StringIO(cookies)  # in memory: yt-dlp writes back to a real file
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(link, download=True)
    except yt_dlp.utils.DownloadError as error:
        if "not a bot" not in str(error):
            raise
        if cookies:
            raise RuntimeError("YouTube still refused. Click Sign in to YouTube to sign in again, or use a video file.") from error
        raise RuntimeError("YouTube wants a sign-in first. Click Sign in to YouTube on the page, or use a video file.") from error
    if not re.fullmatch(r"[\w-]{6,20}", info["id"]):
        raise ValueError("Unexpected video id")
    return Path(info["requested_downloads"][0]["filepath"]), info.get("title") or info["id"]


def _about(file):
    return subprocess.run([FFMPEG, "-i", str(file)], capture_output=True).stderr.decode(errors="replace")


def picture(file):
    """What kind of picture the file holds, for the log: some kinds are much slower to watch."""
    found = re.search(r"Video: ([^\n]*)", _about(file))
    return found[1][:120] if found else "no picture"


def _stretch(start, end):
    # Before -i: ffmpeg jumps there instead of reading everything before it
    return ["-ss", f"{start:.2f}", *(["-t", f"{end - start:.2f}"] if end else [])]


def length(file):
    """Seconds of video, for the progress bars. None when the file doesn't say."""
    about = _about(file)
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", about)
    return int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3]) if found else None


def sound(file, seconds=60, sides=1, start=0, end=None):
    """The match's sound as pieces of mono samples at SR, `seconds` at a time, so a 3-hour match never sits in memory whole.
    With `sides=2` each piece is a row for the left and a row for the right. Only from `start` to `end` seconds, if given."""
    want = SR * seconds * 4 * sides
    with subprocess.Popen(
        [FFMPEG, "-v", "error", *_stretch(start, end), "-i", str(file), "-vn", "-ac", str(sides), "-ar", str(SR), "-f", "f32le", "-"], stdout=subprocess.PIPE
    ) as ffmpeg:
        try:
            while piece := ffmpeg.stdout.read(want):
                samples = np.frombuffer(piece[: len(piece) // (4 * sides) * 4 * sides], dtype="<f4")
                yield samples if sides == 1 else samples.reshape(-1, sides).T
        except BaseException:  # stopped early: don't wait for the rest of the match
            ffmpeg.kill()
            raise
    if ffmpeg.returncode:
        raise RuntimeError("Couldn't read the sound of that video")


def movement(file, each=0.2, seen=lambda seconds: False, start=0, end=None, card=True, where=None, box=None, ref=None):
    """How much of the picture changes, five times a second: (times, share of the court's part of the picture that moved),
    or None for a file with no picture.

    The picture is shrunk to 160 by 90 and read in grey: enough to see twelve players stop and start.
    `seen` is told how many seconds into the match it has got, and ends the watching there by saying True.
    Only from `start` to `end` seconds, if given; the times are still counted from the start of the match.
    A list given as `where` gets, for each time, which parts of the whole picture moved: 6 rows of 8 shares, each 0 to 255.
    With a `box` around the ref (left, top, width, height, as shares of the picture), the list given as `ref` gets the same
    for the inside of that box alone: the ref's arm is too small to show in the whole picture.
    Only for the numbers file, to find out whether a rally moves in other parts of the picture than a walk back to serve.
    """
    width, height = 160, 90
    times, moved, before, ended = [], [], None, False
    grey = f"fps={1 / each:g},scale={width}:{height},format=gray"
    if box:  # the ref's box, stretched to the same size, under the whole picture: one pass reads both
        left, top, wide, high = (f"{share:.4f}" for share in box)
        small = f"scale={width}:{height}"
        grey = f"fps={1 / each:g},split[a][b];[a]{small}[all];[b]crop=iw*{wide}:ih*{high}:iw*{left}:ih*{top},{small}[ref];[all][ref]vstack,format=gray"
    parts = lambda changed: np.round(changed.reshape(6, height // 6, 8, width // 8).mean(axis=(1, 3)) * 255).astype(np.uint8)
    size = width * height * (2 if box else 1)
    # The graphics card reads the video if it can: ffmpeg goes back to the processor by itself if the card can't start
    command = [FFMPEG, "-v", "info", "-nostats", *(["-hwaccel", "auto"] if card else []), *_stretch(start, end), "-i", str(file), "-an", "-vf", grey, "-f", "rawvideo", "-"]
    # What ffmpeg says tells who read the video. It goes to a file, not a pipe: nobody reads it until the end, and a full pipe
    # would stop ffmpeg
    with tempfile.TemporaryFile() as told, subprocess.Popen(command, stdout=subprocess.PIPE, stderr=told) as ffmpeg:
        try:
            while not ended:
                raw = ffmpeg.stdout.read(size)
                if len(raw) < size:
                    break
                frame = np.frombuffer(raw, dtype=np.uint8).reshape(-1, width).astype(np.int16)
                if before is not None:
                    changed = np.abs(frame - before) > 22
                    if box and ref is not None:
                        ref.append(parts(changed[height:]))
                    changed = changed[:height]
                    times.append(start + len(times) * each + each)
                    # The middle and bottom of the picture: the court, not the wall or the next court's far end
                    moved.append(float(changed[28:86, 12:148].mean()))
                    if where is not None:
                        where.append(parts(changed))
                    ended = seen(times[-1])
                before = frame
        except BaseException:
            ffmpeg.kill()
            raise
        if ended:
            ffmpeg.kill()
        ffmpeg.wait()  # all of what it says is in the file only now
        told.seek(0)
        said = told.read(1_000_000).decode(errors="replace")  # the start is enough: a damaged video can fill pages
    using = re.search(r"Using auto hwaccel type (\w+)", said)
    log, gave_up = logging.getLogger("courtclips"), "Failed setup for format" in said or "No device available" in said
    if ffmpeg.returncode and not ended:
        if card:  # the card gave up partway: watch it again the slow way
            log.info("Couldn't read the picture with the graphics card, trying the processor")
            for found in (where, ref):
                if found is not None:
                    found.clear()
            return movement(file, each, seen, start, end, card=False, where=where, box=box, ref=ref)
        if times:
            raise RuntimeError("Couldn't read the picture of that video")
    if times:
        log.info("Picture read by the %s", f"graphics card ({using[1]})" if using and not gave_up else "processor")
    return (times, moved) if times else None  # no picture at all: whistles alone will have to do


def still(file, at=0):
    """One picture from the match, `at` seconds in, as a JPEG no wider than 960: for drawing the ref's box on."""
    command = [FFMPEG, "-v", "error", "-ss", f"{max(0, at):.2f}", "-i", str(file), "-frames:v", "1", "-vf", "scale='min(960,iw)':-2", "-f", "mjpeg", "-"]
    found = subprocess.run(command, capture_output=True, timeout=60)
    if found.returncode or not found.stdout:
        raise RuntimeError("Couldn't get a picture from that video")
    return found.stdout


def _around(box):
    """The crop that takes in the ref and more: four times the box's width and twice its height, for an arm held out."""
    left, top, width, height = box
    wide, tall = min(1, width * 4), min(1, height * 2)
    x, y = min(max(0, left + width / 2 - wide / 2), 1 - wide), min(max(0, top - height / 2), 1 - tall)
    return f"crop=iw*{wide:.4f}:ih*{tall:.4f}:iw*{x:.4f}:ih*{y:.4f}"


def blip(file, at, box, out):
    """The ref around a whistle `at` seconds in, as a small video with its sound: from a second before to six after, long
    enough to see what the ref does next (a point is followed by a serve signal, a serve signal by play)."""
    look = ["-vf", f"{_around(box)},scale=-2:360,setsar=1", "-c:v", "libx264", "-crf", "24", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart"]
    _run(["-ss", f"{max(0, at - 1):.2f}", "-i", str(file), "-t", "7", *look, str(out)])


def strip(file, at, box):
    """What the ref did around a whistle `at` seconds in: twelve small pictures, from half a second before to two and a
    half after, side by side in two rows, as a JPEG. `box` is the ref's; the pictures take in more, for an arm held out."""
    look = f"{_around(box)},fps=4,scale=-2:180,tile=6x2"
    command = [FFMPEG, "-v", "error", "-ss", f"{max(0, at - 0.5):.2f}", "-t", "3", "-i", str(file), "-frames:v", "1", "-vf", look, "-f", "mjpeg", "-"]
    found = subprocess.run(command, capture_output=True, timeout=60)
    if found.returncode or not found.stdout:  # also a whistle in the video's last moments: too few pictures to fill the rows
        raise RuntimeError("Couldn't get pictures from that video")
    return found.stdout


def cut(file, start, end, out):
    """A quick copy of one stretch, for looking at. It may start a moment early, at the frame before `start` that can stand alone."""
    start = max(0, start)
    _run(["-ss", f"{start:.2f}", "-i", file, "-t", f"{end - start:.2f}", "-c", "copy", "-avoid_negative_ts", "make_zero", out])


def cut_vertical(file, start, end, out, center=0.5, zoom=1.0):
    """A 9:16 clip for Instagram, cut from the part of the picture around `center` (0 is the left edge, 1 the right)."""
    start, center, zoom = max(0, start), min(1, max(0, center)), min(3, max(1, zoom))
    height = f"ih/{zoom:.3f}"
    width = f"{height}*9/16"
    crop = f"crop={width}:{height}:(iw-{width})*{center:.3f}:(ih-{height})/2,scale=1080:1920,setsar=1"
    encode = ["-vf", crop, "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-c:a", "aac"]
    _run(["-ss", f"{start:.2f}", "-i", file, "-t", f"{end - start:.2f}", *encode, out])
