# CourtClips

Automatic highlight and blooper clips from full match video.

Give it a full volleyball match, as a YouTube link or a video file. CourtClips listens for the ref's whistles, watches for the players
standing still before each serve, cuts the match into rallies, and shows the longest ones for you to pick. Picked rallies are saved as vertical clips, ready to post.

## On Windows

1. Install Python from [python.org](https://www.python.org/downloads/). On the first screen, tick **Add python.exe to PATH**.
2. Download this project (the green **Code** button, then **Download ZIP**) and unzip it.
3. Double-click `run.bat`. The first run installs what it needs, then the page opens in your browser.
4. Paste a YouTube link into the box, or a video file: right-click it in File Explorer, choose **Copy as path**, and paste.
   Then press **Find rallies**.

Downloaded matches are kept in the `.work` folder and exported clips in `clips`, both beside `run.bat`.
If a clip comes out wrong, paste the run's log into a chat: the window prints its path (in the `.logs` folder).
Under each clip you can say whether it's right; send that match's `.labels.json` file from `.work` along with the log.
To try a short stretch first, fill in **From** and **To**, like 10:00 and 20:00.

## If YouTube refuses

If a link fails because YouTube wants you to "confirm you're not a bot":

1. On the page, click **Sign in to YouTube** (this needs Google Chrome).
2. Sign in with the Chrome window that opens, then close that window.
3. Click **Find rallies** with **Use my YouTube sign-in** ticked (the sign-in button ticks it).

The sign-in stays for next time, even with a new download of CourtClips. It's kept apart from your everyday Chrome, in the
`.courtclip/chrome` folder in your user folder; delete that folder to sign out.

YouTube can limit accounts used for downloading, so a spare account is safest. A video file needs no sign-in.

## Checking a match against its score

Every point is one rally, so the points played say about how many rallies there should be. Replays can add up to 10% more:

    .venv\Scripts\python -m courtclips check https://youtu.be/VIDEO --points 93

## Where things stand

Early. The rally count has been checked against the scores of two matches; whether each clip is a real rally hasn't. See `SPEC.md`.
