# To do

Open work, in order. Delete an item when it's done; what was built goes in its topic's file under `docs/spec/`.

## Waiting for Mike

1. Run a real match through the page and say which of the top clips are real rallies and which aren't. That's the check nobody
   has done yet (`docs/spec/detection.md`, "Not known yet").
2. The website's open questions in `docs/spec/review.md`, "The website". They can wait until rally finding is trusted.

## Build order

1. Run the app itself on the two measured matches and compare with `docs/spec/detection.md`, "What was measured".
2. Pick the right end whistle when two follow a serve: today the later one often wins, and the rally comes out too long.
3. Tell this court's ref from the next court's: try the whistle's own loudness and pitches from the numbers
   file; if they don't, follow both games at once, or look at how the ref moves inside the box drawn on the page (recorded now,
   nothing measured yet) or read the hand signals there (`docs/spec/detection.md`, "Wanted, not built"). Whistle sides were
   tried and don't (Jan 2).
4. Highlight and blooper flags, learned from ticked clips once there are enough (`docs/spec/detection.md`, "Bloopers").
5. An Instagram frame to drag and resize on the clip, in place of the Crop and Zoom sliders (`docs/spec/clips.md`, "Wanted").
6. Find the ball, then start and end a clip by when it's inside the frame (`docs/spec/clips.md`, "Wanted").
7. Crop that follows the play, instead of one setting by hand. It needs the ball too.
8. The website is built (`review/`). Left: its database (Mike adds Neon in Vercel), then **Send to the site** in the app, with a
   check that the video can be shown on other sites, and reading the answers back (`docs/spec/review.md`).
9. Scheduled Instagram posts.

## Before writing more rally finding from scratch

Read two projects found on GitHub on Jan 1 (names and descriptions only so far, not their code): ClipFarmVB/ClipFarm, which clips
spikes, serves, digs and blocks from pose and ball tracking, and VladislavStavtsev/volleyball-rally-detection, which finds rallies
from the ball's track. ClipFarm's license is AGPL: fine to learn from and to use personally, to be checked before selling anything
built on it. Neither uses whistles.
