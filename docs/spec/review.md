# Review

Where clips are looked at and picked. Part of the spec: start at `SPEC.md`.

Code: `courtclip/app.py` (the page's server, and the `check` command), `courtclip/page.html` (the page), `tests/test_app.py`

## The goal

Two parts (Mike, Jan 1):

- **A desktop app** on Mike's computer does the work: it takes the match, cuts it into clips and uploads them by itself.
- **A website**, like a shared Dropbox folder for the league, shows the uploaded clips. Players, admins, or whoever Mike lets in
  review them there and flag the ones worth posting.

## Rules

- **A person picks.** CourtClip ranks the rallies; people choose what's worth posting. Nothing is posted that nobody looked at.
- **Only clips are uploaded**, never the full match.
- Mike already builds with Next.js, Supabase and Vercel, so the website would use those.

## The page (built)

`run.bat` opens a page served by Mike's own computer (Windows; Mike, Jan 1). Its one box takes a link to one YouTube video, or the
path of a video file on that computer (Mike, Jan 1); points played are optional. When the match is done, scoreboard tiles show the rallies found and any points played, and the top 30 rallies appear in
ranked order (`docs/spec/detection.md`, "Ranking"), each with a player, a **Pick** box and, where it applies, "Maybe two points".
**Export N clips** saves the picked ones as vertical videos (`docs/spec/clips.md`). The page follows the computer's dark or light
mode (this look: Mike, Jan 1).

- One match at a time.
- The page answers only to the same computer: another website open in the browser can't drive it.
- A playlist or channel link is refused: it would download everything in it.
- **Use my YouTube sign-in from Firefox** (Mike asked for a sign-in, Jan 1) is a box to tick when YouTube refuses a link with
  "confirm you're not a bot". Firefox only: Chrome and Edge lock their sign-ins on Windows. CourtClip doesn't save the sign-in.
  YouTube can limit accounts used for downloading, so a spare account is safest.

## The website (not built)

Not decided yet:

- Who may see it: anyone with a link, or only people who sign in? The clips show real people.
- What a flag means: one flag is enough to post, or Mike still approves?
- Where the clips are stored, and for how long.
