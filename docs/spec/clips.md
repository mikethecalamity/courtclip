# Clips

Cutting, cropping and posting. Part of the spec: start at `SPEC.md`.

Code: `courtclip/media.py` (downloading, reading the sound, cutting), `courtclip/app.py` (padding, export), `courtclip/page.html` (Crop and Zoom)

- **Clips to look at** are quick copies, from 2 seconds before the serve whistle to 2.5 seconds after the end whistle, kept in the
  `work` folder beside the app. A copy may start a moment early.
- **Picked rallies become vertical clips** (1080 by 1920), zoomed in a little on the action (Mike, Jan 1), saved in the `clips`
  folder beside the app. **Crop** moves the cut left or right, and **Zoom** goes from 1 to 3. Both are typed in by hand for now:
  the app doesn't follow the ball.
- **Scheduled Instagram posts** are wanted (Mike, Jan 1), not built. Until then, Meta Business Suite schedules posts for free.
- The full match stays on Mike's computer. Clips go to the website once it exists (`docs/spec/review.md`). Neither ever goes in the
  repository (`SPEC.md`, "Decisions to keep").
