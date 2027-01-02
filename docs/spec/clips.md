# Clips

Cutting, cropping and posting. Part of the spec: start at `SPEC.md`.

Code: `courtclips/media.py` (downloading, reading the sound, cutting), `courtclips/app.py` (padding, export), `courtclips/page.html` (Crop and Zoom)

- **Downloads prefer H.264 video**, up to 1080p (Mike, Jan 2, for speed): graphics cards from before 2020 can't read the newer AV1,
  and a processor reads it slowly. If YouTube has no H.264, whatever MP4 it has is taken.
- **Clips to look at** are quick copies, from 2 seconds before the serve whistle to 2.5 seconds after the end whistle, kept in the
  `.work` folder beside the app (Mike, Jan 2: was `work`; an old one is renamed when CourtClips opens). A copy may start a moment
  early.
- **Picked rallies become vertical clips** (1080 by 1920), zoomed in a little on the action (Mike, Jan 1), saved in the `clips`
  folder beside the app. The **Crop** slider moves the cut left or right, and the **Zoom** slider goes from 1 to 3: one setting for
  all picked clips. It's set by hand for now: the app doesn't follow the ball.
- **Clips from a video file** are named after it, plus a short mark made from its location, so files with the same name don't
  overwrite each other's clips.
- **Each picked clip shows a frame of exactly what the export keeps.** The sums in `courtclips/page.html`'s CSS must stay the same
  as `cut_vertical` in `courtclips/media.py`.
- **Scheduled Instagram posts** are wanted (Mike, Jan 1), not built. Until then, Meta Business Suite schedules posts for free.
- The full match stays on Mike's computer. Only rally times go to the website once it exists (`docs/spec/review.md`). Neither a match nor a clip ever goes in the
  repository (`SPEC.md`, "Decisions to keep").

## Wanted, not built

- **A frame to place by hand** (Mike, Jan 1): a rectangle in the shape of a phone screen, dragged and resized on the clip itself. It can be
  bigger than the picture; the part outside comes out as black borders.
- **Cut by the ball** (Mike, Jan 1): keep only the part of a rally where the ball is inside the frame, so a slow start or end is cut off by
  itself. Nothing finds the ball yet. Still to settle: a ball that leaves the frame for a moment mid-rally, such as a high pass, shouldn't
  cut the clip there.
