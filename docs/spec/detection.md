# Detection

Finding rallies and ranking them. Part of the spec: start at `SPEC.md`.

Code: `courtclip/whistles.py` (sound to whistles), `courtclip/rallies.py` (whistles to rallies, ranking), `tests/test_whistles.py`, `tests/test_rallies.py`

## Finding whistles

- **The ref's whistle marks each point** (Mike, Jan 1): one for the serve, one when the point ends. A rally is what's between them.
- **Voices, cheers and a mic'd player are never used** (`SPEC.md`, "Decisions to keep").
- A whistle is a steady tone between 3 and 4.5 kHz that lasts at least 0.2 seconds. Shorter tones at that pitch are shoes squeaking
  on the floor, and a gym is full of them.
- Two whistles less than 2 seconds apart are one signal.

## Finding rallies

- Each signal is named "serve" or "end" by the likeliest reading of the whole match. What tells them apart: the pause a ref leaves
  between points is steady (about 8 seconds in the matches looked at), and a rally's length isn't.
- A rally is a serve followed by an end, 2 to 60 seconds apart. A whistle the camera didn't hear costs one rally, not the rest of
  the match.
- A match starts on a serve and stops on an end whistle.

## Ranking

Longest rally first. The rally to catch: a hit, a dig that flies back over, a second hit, another dig back over, a third hit, then a
shank. An earlier tool missed it (Mike, Jan 1).

## Checking a match against its score

`python -m courtclip check LINK --points N` counts the rallies and compares with the points played (Mike, Jan 1: the scores say
how many rallies there should be). The page takes the points too.

## What was measured (Jan 1)

On one real 40-minute match of 93 points, whistles taken from the video's own sound:

- 102 rallies found while the match was on, 9 more after it ended. That's 10% over.
- The count moves a lot with the shortest whistle allowed: 0.15 seconds gave 113 in the match, 0.3 gave 79.
- The gym has two courts, and the camera hears both refs. Telling them apart by pitch, length or loudness didn't hold up.

## Not known yet

- **Whether each rally found is a real rally.** Only the count was checked, not the clips. A long gap between whistles can be a
  timeout as easily as a long rally.
- How it does on the other court, at the other gym, and on the match with the three-hit rally.
- Whether movement in the picture can tell a rally from a pause. A rough try (a tiny picture, three frames a second) showed nothing.

## Bloopers

Not built. Harder than highlights: what's funny is a matter of taste. First guesses: very short rallies, and a ball that flies off at
an odd angle. They'd be offered in the list to pick from, never posted on their own.
