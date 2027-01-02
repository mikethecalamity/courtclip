# Detection

Finding rallies and ranking them. Part of the spec: start at `SPEC.md`.

Code: `courtclips/whistles.py` (sound to whistles), `courtclips/rallies.py` (whistles and movement to rallies, ranking), `courtclips/media.py` (`movement` reads the picture), `tests/test_whistles.py`, `tests/test_rallies.py`

## Finding whistles

- **The ref's whistle marks each point** (Mike, Jan 1): one for the serve, one when the point ends. A rally is what's between them.
- **Voices, cheers and a mic'd player are never used** (`SPEC.md`, "Decisions to keep"). Whistles and the picture are.
- A whistle is a steady tone between 3 and 4.5 kHz that lasts at least 0.2 seconds. Shorter tones at that pitch are shoes squeaking
  on the floor, and a gym is full of them.
- Two whistles less than 2 seconds apart are one signal.

## Finding rallies

- **Everyone stands still for a serve.** In the seconds around a serve whistle the players freeze and wait; after the whistle that
  ends a point they don't. So the picture tells a serve whistle from an end whistle. It's read small (160 by 90, five times a
  second), and only how much of it changes is used. With no picture, or a frozen one, whistles are named by their spacing alone.
- Each signal is named "serve", "end" or "other" by the likeliest reading of the whole match: what the picture shows around it,
  and how far it is from the whistles before it. A rally is 2 to 60 seconds; the pause between points is at least 4 and usually
  about 7.
- **"Other" is the next court's ref**, or an extra toot. The gym has two courts and the camera hears both refs. Pitch and length
  didn't tell them apart; what the players in the picture do does.
- A rally is a serve followed by an end. A whistle the camera didn't hear costs the rallies beside it, not the rest of the match.
- A match starts on a serve and stops on an end whistle.

## Ranking

Longest rally first. The rally to catch: a hit, a dig that flies back over, a second hit, another dig back over, a third hit, then a
shank. An earlier tool missed it (Mike, Jan 1).

A rally where everyone stood still partway through is marked "maybe two points" and goes to the bottom: an end whistle was
probably missed.

## Checking a match against its score

`python -m courtclips check LINK --points N` counts the rallies and compares with the points played (Mike, Jan 1: the scores say
how many rallies there should be). The page takes the points too.

**Up to 10% more rallies than points is normal**: some rallies are replayed, so they end without a point (Mike, Jan 1, a gut feel, not
measured). Finding fewer than the points played still means some were missed.

## What was measured (Jan 1)

Two real matches from the same gym, one on each court, with the numbers taken from the videos' own sound and picture:

| Match                    | Points played | Rallies found                      |
| ------------------------ | ------------- | ---------------------------------- |
| 40 minutes, sound only   | 93            | 95 while it was on, 3 after it     |
| 74 minutes, with picture | 217           | 204                                |

- On 75 seconds of the second match looked at frame by frame, 8 of 10 whistles were named right. One end whistle was left out as
  "other" and the whistle after it taken for the end, which made that rally 5 seconds too long.
- Where the picture gave a clear answer (very still, or clearly not), the names agreed with it 84% of the time.
- Without the picture the count still came out close, but which gaps were called rallies was often wrong: pauses and rallies are
  about as long as each other.
- **The side a whistle comes from doesn't tell the two courts apart** (Jan 2, on an 88-minute match where the other court's ref
  stands on the far side): all 1009 whistles sounded within about 2 dB of the middle, in one heap. The camera's two
  microphones are too close together. Loudness in that log was the whole gym's, not the whistle's own, so it said nothing either.
- On that match 278 rallies were found for 226 points, and the two clips Mike checked were both wrong: one ended at a whistle
  that didn't end the point, one ran past the end whistle to the next.
- **The 30 longest clips of that match, rated by Mike on both ends** (Jan 2): 13 right. Starts: 22 good, 5 mid-rally, 2 too
  early. Ends: 14 good, 6 cut off, 10 run long. Where a clip ran long, the real end whistle was heard and passed over for a
  later one. So the whistles are found: what goes wrong is choosing among them. Only long clips were rated, so this says
  nothing yet about the short ones, where the 30 to 50 rallies too many must be.
- **No change to the numbers in the rules beat the rules as they are** (Jan 2, replaying that match against the ratings):
  dropping quiet whistles, a looser pause, a different usual rally length and a different price for leaving a whistle out
  each fixed 1 to 5 of the wrong clips and broke 1 to 8 of the 13 right ones. Dropping the 113 quietest whistles alone
  changed 5 right clips: one reading of the whole match means a small change far away moves a clip.
- How much the picture moves in the seconds around a whistle is no different for a real end and a wrong one: players walk
  between points too. Telling them apart needs more from the picture than how much of it changes. Which parts of it move is
  now recorded (Mike, Jan 2), and on that match it didn't help either: from 14 measures of where the picture moved before
  and after a whistle, a small model told 24 of 42 known whistles right (23 real ends, 19 not), where always guessing
  "real end" gets 23. Only about 3% of the picture moves at any time, nearly all of it in one band across the middle:
  from the camera's distance, 6 rows of 8 is too coarse to see a rally. The graphics card read that match's picture
  (dxva2) in 7 min 43 s.
- **The ref's box didn't help** (Jan 2, Mike's box on that match): how much moves inside it around a whistle is the same
  for this court's whistles as for the next court's (45 against 19 known ones). Players pass through the box in a rally,
  and that drowns the ref's arm. Reading the ref needs the shape of the movement, not the amount.
- **A tighter box does tell them apart** (Jan 2, Mike's second box, around the ref's upper body only, 39 clips rated):
  movement in it around a whistle is about four times higher for this court's point ends than for whistles that aren't
  this court's, and one measure alone sorts 48 of 57 right, where the wide box sorted none. It is not in the rules yet:
  added to the leave-out price the way whistle length is, it broke 4 to 6 of the 19 right clips for every clip it fixed.
  Tell people to box the upper body, not the whole stand.
- **The next court's whistles are heard shorter, and that is now used** (Jan 2). On that match the longest toot of a
  signal is 1.14 s for a real end and 0.75 s for a whistle that isn't this court's. A whistle shorter than the match's
  usual one now costs less to leave out, and a longer one more (`LONG` in `courtclips/rallies.py`), within a limit
  (`CHEAPEST`). On that match: of the 17 rated clips that were wrong, 5 change the right way; of the 13 that were
  right, 2 change; the count stays where it was, 279 for 278 (226 to 249 would be normal). Without the limit it was 8
  and 3, and 260 rallies, but a made-up match whose referee blows short for a while then lost a third of its rallies,
  so the limit stays until more gyms are rated. One match, one gym: a second gym has to confirm it (Mike, Jan 2: one model for
  every gym). Also seen, not used: the gym gets quieter after a real end and louder after a whistle in a rally, which
  told 33 of 42 apart alone but made the whole match's reading worse when added.
- **Sorting that match's whistles by their sound gave no two clear groups** (Jan 2): not by the mix of pitches, nor by the
  whistle's own loudness, which sits at 35 to 41 dB for nearly all of them. The 6 whistles known to be the other court's were a
  little shorter and quieter, but 6 is too few to trust.
- Watching that match took under 8 minutes as H.264 with the graphics card asked for, against about 19 before.
- The count is touchy: the shortest whistle allowed (0.2 seconds) and the cost of leaving a whistle out were both set on these
  two matches.

## The ref's signals (Mike, Jan 2)

What the ref does with their arms tells whistles apart: a serve signal starts a rally, a point to one side ends it and
says who won, and no signal at all means the whistle was probably the next court's. To learn them, Mike names what the
ref did at a sample of whistles, on the page (`docs/spec/review.md`, "Naming the ref's signals"). Nothing uses the names
yet: they are what a model will be made from.

## Not known yet

- **Whether the whistle's own loudness or pitches tell the two courts apart.** Both are in the numbers file each run saves.
- **Whether each of the top clips is a real rally.** Counts, one short stretch and two clips were checked, not the rest.
- How it does at the other gym, and on the match with the three-hit rally. Three minutes of that match's sound were checked: the
  ref's whistles are there, long and loud, about 30 of them.
- Whether "maybe two points" catches what it should: it hasn't been measured.
- The Jan 1 measurements were made in a browser, on the same numbers the app works out from a downloaded file. The app's own
  reading of those two matches hasn't been compared with them.

## Wanted, not built

- **Which set a clip is from** (Mike, Jan 2), when a whole match is given. Mike's guess is the long whistle that ends a set. On
  the one match looked at that doesn't show: the longest whistles are mid-set, and with the next court's whistles there is never
  more than 30 seconds of quiet. Counting rallies against each set's score would do it, once the rally count can be trusted.
- **One learned model for every gym** (Mike, Jan 2): trained on matches from several gyms, not one model for each. It is
  kept in this repository as a small file of numbers, so `git pull` brings it; if it grows past what a repository should
  hold, it moves to a release download. The matches, ratings and numbers files it is trained from never go in the
  repository.
- **Read the ref's hand signals** (Mike, Jan 1): two thumbs up is a replay, another signal ends a real point. A signal right after a
  whistle would also show that the whistle was this court's. Mike can see them in his own 1080p video, but not every video will
  show them, so nothing may depend on it.
- **A box around the ref** (Mike, Jan 1), optional: without one, rallies are found the way they are now. Drawing it and
  recording what moves inside it are built (`docs/spec/review.md`, "Mark your ref"); nothing is measured from it yet, and the
  rallies don't use it.

## Bloopers

Not built. Highlights and bloopers will be learned from the clips people tick on the page, once there are enough (Mike, Jan 2;
`docs/spec/review.md`); nothing is trained yet. Bloopers are the harder one: what's funny is a matter of taste. First guesses: very
short rallies, and a ball that flies off at an odd angle. They'd be offered in the list to pick from, never posted on their own.
