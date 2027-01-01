# To do

Open work, in order. Delete an item when it's done; what was built goes in its topic's file under `docs/spec/`.

## Waiting for Mike

1. Run a real match through the page and say which of the top clips are real rallies and which aren't. That's the check nobody
   has done yet (`docs/spec/detection.md`, "Not known yet").
2. The website's open questions in `docs/spec/review.md`, "The website". They can wait until rally finding is trusted.

## Build order

1. Run the app itself on the two measured matches and compare with `docs/spec/detection.md`, "What was measured".
2. Pick the right end whistle when two follow a serve: today the later one often wins, and the rally comes out too long.
3. Blooper flags (`docs/spec/detection.md`, "Bloopers").
4. Crop that follows the play, instead of one setting by hand.
5. The website, and uploading to it by itself (`docs/spec/review.md`).
6. Scheduled Instagram posts.

## Before writing more rally finding from scratch

Read two projects found on GitHub on Jan 1 (names and descriptions only so far, not their code): ClipFarmVB/ClipFarm, which clips
spikes, serves, digs and blocks from pose and ball tracking, and VladislavStavtsev/volleyball-rally-detection, which finds rallies
from the ball's track. ClipFarm's license is AGPL: fine to learn from and to use personally, to be checked before selling anything
built on it. Neither uses whistles.
