# CourtClip

Automatic highlight and blooper clips from full match video.

Give it a full volleyball match, as a YouTube link or a video file. CourtClip listens for the ref's whistles, watches for the players
standing still before each serve, cuts the match into rallies, and shows the longest ones for you to pick. Picked rallies are saved as vertical clips, ready to post.

## On Windows

1. Install Python from [python.org](https://www.python.org/downloads/). On the first screen, tick **Add python.exe to PATH**.
2. Download this project (the green **Code** button, then **Download ZIP**) and unzip it.
3. Double-click `run.bat`. The first run installs what it needs, then the page opens in your browser.
4. Paste a YouTube link into the box, or a video file: right-click it in File Explorer, choose **Copy as path**, and paste.
   Then press **Find rallies**.

Downloaded matches are kept in the `work` folder and exported clips in `clips`, both beside `run.bat`.

## If YouTube refuses

If a link fails because YouTube wants you to "confirm you're not a bot":

1. Install [Firefox](https://www.mozilla.org/firefox/) and sign in to YouTube there. Chrome and Edge won't work: Windows locks
   their sign-ins.
2. On the page, tick **Use my YouTube sign-in from Firefox** and try again. CourtClip doesn't save the sign-in.

YouTube can limit accounts used for downloading, so a spare account is safest. A video file needs no sign-in.

## Checking a match against its score

Every point is one rally, so the points played say how many rallies there should be:

    python -m courtclip check https://youtu.be/VIDEO --points 93

## Where things stand

Early. The rally count has been checked against the scores of two matches; whether each clip is a real rally hasn't. See `SPEC.md`.
