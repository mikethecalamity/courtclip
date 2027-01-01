# Review

Where clips are looked at and picked. Planned, not built. Part of the spec: start at `SPEC.md`.

## The goal

Two parts (Mike, Jan 1):

- **A desktop app** on Mike's computer does the work: it takes the match, cuts it into clips and uploads them by itself.
- **A website**, like a shared Dropbox folder for the league, shows the uploaded clips. Players, admins, or whoever Mike lets in
  review them there and flag the ones worth posting.

## Rules

- **A person picks.** CourtClip ranks the rallies and uploads the top ones; people flag what's worth posting. Nothing is posted that
  nobody looked at.
- **Only clips are uploaded**, never the full match.
- Mike already builds with Next.js, Supabase and Vercel, so the website would use those.

## First version

A page served by Mike's own computer, opened in his browser: paste a YouTube link, and the ranked rallies appear on the same page
when the match is done. It answers only to that computer. It's there to prove the rally finding before the website is built.

## Not decided yet

- Who may see the website: anyone with a link, or only people who sign in? The clips show real people.
- What a flag means: one flag is enough to post, or Mike still approves?
- Where the clips are stored, and for how long.
