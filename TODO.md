# To do

Open work, in order. Delete an item when it's done; what was built goes in its topic's file under `docs/spec/`.

## Waiting for Mike's answer

1. Mac or Windows? It decides the setup steps.
2. A few minutes of a real match, sent in the chat (never put in the repository), with some whistles and one long rally. Whistle
   finding can't be tuned to the gym without it.
3. The website's open questions in `docs/spec/review.md`, "Not decided yet". They can wait until rally finding works.

## Build order

1. Find whistles and cut a match into rallies (`docs/spec/detection.md`). The risky part, so it's first, tested on Mike's sample.
2. Rank the rallies.
3. The review page (`docs/spec/review.md`).
4. Export the picks as vertical clips (`docs/spec/clips.md`).
5. Blooper flags.
6. The website, and uploading to it by itself (`docs/spec/review.md`).
7. Scheduled Instagram posts.

## Before writing rally finding from scratch

Read two projects found on GitHub on Jan 1 (names and descriptions only so far, not their code): ClipFarmVB/ClipFarm, which clips
spikes, serves, digs and blocks from pose and ball tracking, and VladislavStavtsev/volleyball-rally-detection, which finds rallies
from the ball's track. ClipFarm's license is AGPL: fine to learn from and to use personally, to be checked before selling anything
built on it. Neither uses whistles.
