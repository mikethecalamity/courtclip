# CourtClips: product spec

Give it a full match video (a YouTube link or a file), get a short list of ranked rally clips to pick from, and export the picks ready to post. Built
first for Mike's rec volleyball league, which films about 3 hours of games a week and wants highlights and bloopers for a league
Instagram account.

This describes CourtClips as it is, with the rules Mike has set. Open work is in `TODO.md`.

## Where to look

This page has the main rules. Everything else is by topic, one file each. Read the ones your work touches.

| File                     | What's in it                                                               |
| ------------------------ | -------------------------------------------------------------------------- |
| `docs/spec/detection.md` | Finding rallies from whistles and motion, ranking them, spotting bloopers. |
| `docs/spec/review.md`    | The desktop app and the website where people review and flag clips.        |
| `docs/spec/clips.md`     | Cutting, cropping to vertical, and posting to Instagram.                   |
| `CLAUDE.md`              | How to work here: checks, reviewers, rules.                                |

A new decision goes in its topic's file, with who and when: "(Mike, Jan 1)". It goes here only if it applies everywhere.
Each rule is written once; other files point to it.

## Status

Built: the page on Mike's computer (paste a YouTube link or a video file's path, get the longest rallies, say whether each is right, pick, export vertical clips), and a command that
checks a match's rally count against its score. Rallies come from whistles, and from the players standing still before each serve. Not built: finding highlights and bloopers by itself, the website, uploading,
Instagram posts, following the ball when cropping.

**Not proven yet:** that the top clips are real rallies. The count has been checked on two matches and the whistles' names on one
short stretch (`docs/spec/detection.md`, "What was measured").

## Decisions to keep

- **Whistles and movement find the plays. Voices never do** (Mike, Jan 1). An earlier tool followed one mic'd player's reactions: it
  picked wrong moments and favored that player's team. Details in `docs/spec/detection.md`.
- **For the whole league, not one player** (Mike, Jan 1). Both teams count the same.
- **Five good clips from a match is a win, and time doesn't matter** (Mike, Jan 1). Processing may take as long as the match itself.
- **Even just cutting a match into rallies helps** (Mike, Jan 1). So that comes first, and ranking after.
- **A desktop app and a website** (Mike, Jan 1). The app on Mike's computer finds a match's rallies and sends their times; on the
  website, players and admins rate and flag them as clips played from YouTube (`docs/spec/review.md`). The app comes first, with a page of
  its own, so finding and cutting stay apart from the page.
- **The name is CourtClips**, one word, singular (Mike, Jan 1).
- **This repository is public.** No video, sound or pictures from real games in it, and made-up names only.

## The camera

Fixed, just behind the back line on one side. The near side is clear. The far side is small but usable (Mike, Jan 1).

## Working on it

- Python, on Mike's computer (Windows). `run.bat` installs what's in `requirements.txt` into the project's own `.venv` folder, never into the computer's Python: that broke another of Mike's tools (Mike, Jan 1). Then it opens the page. Checks: `python -m unittest discover -s tests` and `python tools/check_docs.py`.
- `tools/check_docs.py` fails when a doc names a file that doesn't exist. Run it after moving or renaming anything.
