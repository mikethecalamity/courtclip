# Review

Where clips are looked at and picked. Part of the spec: start at `SPEC.md`.

Code: `courtclips/app.py` (the page's server, and the `check` command), `courtclips/page.html` (the page), `courtclips/signin.py` (the YouTube sign-in), `tests/test_app.py`

## The goal

Two parts (Mike, Jan 1):

- **A desktop app** on Mike's computer does the work: it takes the match, finds the rallies and sends their times to the website.
- **A website**, like a shared Dropbox folder for the league, shows those rallies as clips. Players, admins, or whoever Mike lets in
  review them there: they rate where each starts and ends, to train the rally finding, and flag the ones worth posting.

## Rules

- **A person picks.** CourtClips ranks the rallies; people choose what's worth posting. Nothing is posted that nobody looked at.
- **No video is uploaded** (Mike, Jan 2, replacing "only clips are uploaded"): the matches are public on YouTube already, so
  the app sends only each rally's start and end, and the website plays that stretch of the YouTube video. A match from a
  file on the computer can't be shown there.
- The website is on Vercel alone (Mike, Jan 2): one page, one function, and a Postgres database added through Vercel.

## The page (built)

`run.bat` opens a page served by Mike's own computer (Windows; Mike, Jan 1). Its one box takes a link to one YouTube video, or the
path of a video file on that computer (Mike, Jan 1). When the match is done, a scoreboard tile shows the rallies found, and the top 30 rallies appear in
ranked order (`docs/spec/detection.md`, "Ranking"), each with a player, a **Pick** box and, where it applies, "Maybe two points". **Sort by** switches
between longest first and match order (Mike, Jan 1); each clip keeps its number, and picks stay picked.
**Export N clips** saves the picked ones as vertical videos (`docs/spec/clips.md`). The page follows the computer's dark or light
mode (this look: Mike, Jan 1).

- The page has no boxes for From, To or points played (Mike, Jan 2: not needed, and they looked odd). The app still takes
  them when asked another way, and `check` still compares with `--points`.
- What was watched is kept beside the match in `.work`, so running the same stretch of the same file again, or a part of it,
  doesn't watch it again (Mike, Jan 2: anything that makes it faster), unless the ref's box has changed.
- Each run also saves the numbers the rallies were worked out from, in `.work`, to send with the log: every whistle with its
  loudness, side and pitches, how much the picture moved and in which parts of it (6 rows of 8), and how loud the gym was,
  each 5 times a second. Numbers only: no sound and no picture (Mike, Jan 2).
- The graphics card reads the video for the watching, when it can (Mike, Jan 2). If it gives up partway, the processor does it. The log
  says which of the two read it.
- Under each clip a person can say how it **starts** and how it **ends**: Good, Early or Late for each. The buttons
  say it plainly: a start is Good, Too early or Mid-rally, an end is Good, Mid-rally or Runs long (the end's was Cut off
  until Mike asked for the same word on both, Jan 2) (Mike, Jan 2: most clips
  start fine and end wrong, a few start mid-rally or seconds before the serve). A start is Early when the clip begins well before the serve and Late when it
  begins mid-rally; an end is Early when the clip stops before the point is over and Late when it runs on. A second click, or Delete, takes an answer
  back. They can also tick, under **Wrong clip**, **Not a rally** or **Two serves** (Mike, Jan 2: a few clips run through
  the end of a point into the next serve), and under **Worth posting**, **Highlight** or **Blooper** (Mike, Jan 2: those
  go in pairs, and "Also" said nothing). Every button is the same size and in line. On a wide screen Start and End are
  left of a line and the two pairs right of it; on a phone Start, End, then the pairs side by side, so the clip and
  every button fit on one screen without scrolling. It's to teach a model. What was said is kept beside
  the match in `.work`, as the stretch's times and what was chosen, and shows again the next time that stretch comes up as a
  clip. It's in the log too. Label files from before start and end were asked apart are read as they were meant.
- Clips show **one at a time** (Mike, Jan 2: a small clip is too small to judge and full screen hides the buttons): one clip
  about as big as the window allows with its buttons still on screen, and arrows for the previous and next clip at its
  sides (Mike, Jan 2: under it they were cut off). Previous and Next play
  the clip that comes up. **Show: All** brings back the grid. Picks and answers stay when the view changes.
- **Mark your ref** (Mike, Jan 2: the camera doesn't move, so one box drawn on a still does for the whole match). The
  first time a match is run, CourtClips stops after the download, shows a picture from the match and waits for a box
  dragged around the ref, before the long watch (Mike, Jan 2: not a second run for it). **Another picture** shows a
  different moment, **No ref in the picture** goes on without a box. The answer is kept in `.work` for that match, so it
  asks once. After a run the same panel changes the box, and the next run then watches the match again. Which parts of
  the box's inside moved is saved in the numbers file, 5 times a second. Only collected so far: the rallies found don't
  use it yet.
- The page's heading, the window it was started from and the first line of the log all say which CourtClips is running: its
  commit and when that was made (Mike, Jan 2: to know the right one is running after a pull).
- Once clips are showing, the box the match was asked for in folds away to a line, **Match**, that opens it again. An
  answer about a clip's end pauses the clip (Mike, Jan 2: more room, and nothing to watch past the end).
- **Sort by: Not rated first**, and a count of clips not rated yet beside it (Mike, Jan 2: after a change to the rules, to
  see which clips are new). Answers are kept by a clip's start and end, so a clip that moved comes back without any.
- One match at a time, except for the review site. With **Send to the review site** ticked, the box takes several YouTube
  links, one on each line (Mike, Jan 2: eight matches to start with, from two courts in two gyms). Three things then go
  on at once (Mike, Jan 2: keep downloading while a box is waited for, and start on a match as soon as its box is
  drawn). The videos download one after another (Mike, Jan 2), after a check that YouTube allows each on other sites. Each video that has
  arrived asks for its ref's box, one after another. Each match with a box has its rallies found and every rally's
  start and end sent to the site, one match at a time: watching takes the whole graphics card, and listening is a few
  seconds. More links can be sent while
  it runs, and they join the same run (Mike, Jan 2). The list shows where each match stands. No clips are cut. A match that fails is marked in the list and the
  others go on. A video file can't be sent: the site plays from YouTube.
- The picture for a ref's box is asked for at a new address every time. The same address made the browser keep the
  last match's picture (Mike, Jan 2: the second match showed the first one's gym).
- **Naming the ref's signals** (Mike, Jan 2). **Name the ref's signals** on the page shows, for one whistle at a time,
  a short clip of the ref that plays over and over, from a second before the whistle to six after, so what the ref
  does next tells a point from a serve (Mike, Jan 2), and under it twelve small pictures of the ref: from half a second before the whistle to two and a half after, taking in four times
  the box's width for an arm held out. Mike presses what the ref did: Serve, Point left, Point right, No signal, Can't
  tell, or a name of his own (a double, a lift, a three-man attack), which becomes a button from then on. Whistles come
  in an order that jumps around the match. Any downloaded match in `.work` that was run with its ref marked can be picked, and the one on the page: nothing
  is pasted or downloaded again. A video file's match can only be named while it is the one on the page. The names are kept in `.work/<match>.signals.json` and the pictures in
  `.work/<match>.signals/`; both stay on Mike's computer. `signals.bat` (`python -m courtclips signals`) opens this alone
  in a second window, so it can be used while the first is running matches.
- **What's on the site** lists the matches on the review site, each as a link to its video with its rallies and
  answers, and **Take off the site** beside it (Mike, Jan 2: too many from one court, not enough from the other). A
  match taken off isn't handed to anyone again. Its answers are kept and still come with the download, and sending the
  match again puts it back.
- Beside the buttons the page says how many answers the last fetch brought and when, "From the review site: 68 answers, as
  of 2027-01-02 09:10", read from the last line of the log below; it changes with every fetch (Mike, Jan 2).
- **Get the site's answers** saves what people said there in `.work/review-answers.json`, by video and by rally start and
  end, to send with a log. Rallies people disagreed on are marked, and listed at the top as links under `recheck`, for
  Mike to judge himself (Mike, Jan 2). It also says how many people rated and how many rallies each, to see whether
  people are doing it; a person is one browser, and no names or addresses are kept (Mike, Jan 2). Every answer carries when it was given,
  and each person their first and last, in this computer's time (Mike, Jan 2). Each download adds a dated line with
  those counts to `.work/review-log.txt` (Mike, Jan 2).
- The site's address and the app's key are kept in `.courtclip/site.json` in the user's home folder, beside the sign-in:
  never in this repository, never in a log.
- While a match is worked on, the page shows a progress bar for each step (Mike, Jan 1): downloading the video and the sound,
  listening for whistles, watching for the serves, and cutting the clips. A video file skips the downloads.
- Two buttons show meanwhile (Mike, Jan 1). **Stop** gives up; a stopped download carries on from where it was if the same link is
  used again. **Use what's done so far** ends the current step there and goes on with that part of the match: ended while listening
  or watching, the page says how much of the match was covered instead of comparing with the points played; while clips are being
  cut, it shows the ones already cut. It isn't offered during a download: half a download is no use.
- Each run, of the page or `check`, writes a log in `.logs` beside `run.bat` and prints its path in the window, to paste into a chat
  when a clip comes out wrong (Mike, Jan 1). It's written as the run goes, so a run that breaks still leaves one (Mike, Jan 1):
  versions, every 10% of each step, every whistle with its pitch, loudness and side, what each was taken for and how still the players
  were, the top 30 rallies, exports and errors. Never the sign-in's cookies. Git ignores the folder, because logs
  name real matches and this repository is public.
- The page answers only to the same computer: another website open in the browser can't drive it.
- A playlist or channel link is refused: it would download everything in it.
- **YouTube sign-in** (Mike asked for a sign-in, Jan 1), for when YouTube refuses a link with "confirm you're not a bot":
  **Sign in to YouTube** opens a Chrome window and ticks **Use my YouTube sign-in**. Chrome, because Mike doesn't want to install
  Firefox (Mike, Jan 1).
  - The sign-in stays in CourtClips' own Chrome profile, `.courtclip/chrome` in the user's home folder, apart from everyday
    Chrome. A new download of CourtClips keeps it; deleting that folder signs out.
  - The sign-in window has no debugging attached: Google refuses sign-ins in a browser a program is driving. Cookies are read
    later by opening Chrome out of sight. Only YouTube's are used, and they're held only in memory.
  - Google's own "allow this app" access can't download videos.
  - YouTube can limit accounts used for downloading, so a spare account is safest.
  - Worked on Mike's computer on Jan 1: signed in with the Chrome window, and the download started.

## The website (built in `review/`, live)

Decided (Mike, Jan 2):

- Only people Mike invites get in, all adults. Nobody signs in: everyone opens the same link, which carries a key, and
  each browser counts as one person (Mike, Jan 2: he doesn't mind the link being passed on, the videos are public
  anyway). Sending matches and reading the answers take a second key that only the app has.
- It has the same viewer and buttons as the app's page, one clip at a time, and works on a phone: the clip on top, every
  button under it, nothing to scroll. It has no box for a link and no ref's box: matches are set up in the app.
- It is called CourtClips Review, at `courtclips.vercel.app`, on a Vercel project named `courtclips` (Mike, Jan 2). The
  app was CourtClip until then: `courtclip.vercel.app` and `courtclip.app` were taken, so Mike added an s to everything.
  The first address, `courtclip-review.vercel.app`, still works: it was already sent to people. It sends them on to the
  new one with their key and who they were, since a browser remembers that for one address only: their count carries
  over and they aren't handed a rally twice (Mike, Jan 2: his counter was gone at the new address). The hidden settings
  folder in the user's home folder is still `.courtclip`, so the sign-in and the site's key carry over.
  Supabase was dropped: its free plan allows two projects and Mike's two are in use.
- When a clip ends, the player shows a play button that runs the clip again, not YouTube's own replay, which would start
  the whole match from the top (Mike, Jan 2).
- It is only for reviewing (Mike, Jan 2): no Pick box, no crop, zoom or export. Picking clips and cutting them for
  Instagram stay in the app.
- It lives in this repository, which Mike will make private, as a part of its own beside the app: `courtclips/` stays the
  app on Mike's computer, the website gets its own folder.
- Each person's answers are kept apart, so a clip two people rated the same way counts for more than one rating.
- It is wanted now (Mike, Jan 2): the first rule learned from ratings came only once there were more of them, and the
  stronger form of it waits for a second gym. More rated clips from more gyms is what's missing.
- A person doesn't pick a match: they are handed one rally at a time, from any of the matches sent in, and answer the
  buttons for it (Mike, Jan 2). Rallies with the fewest answers come first, and nobody gets the same one twice. A rally
  with two answers that agree isn't handed out again. When the two differ it goes to a third person, never a fourth,
  and a check goes to such a rally first (Mike, Jan 2). About one time in 20, a rally
  somebody else has already answered comes first instead, to see whether people agree. That rises with disagreement,
  to one in 4 once the two answers differ (on start, end, not a rally or two serves) for half the rallies answered
  twice (Mike, Jan 2).
- Matches are kept level (Mike, Jan 2: the first match sent had the most answers and the last the fewest). Among rallies
  with equally few answers, the next one comes from another match than the person's last, and from the match with the
  fewest answers so far.
- The site opens with an explanation of what each button is for, with a **Don't show this again** tick; **How it works**
  at the top brings it back (Mike, Jan 2). It starts with what this is: "You are helping train a private machine learning
  model that finds the rallies in our volleyball matches. No video is ever put through an agentic AI model" (Mike,
  Jan 2: some people worry their likeness is fed to an AI). That is a promise: video and pictures from a match, the
  ref's signal clips included, stay on Mike's computer and are never sent to an AI service.
- YouTube's own controls are hidden: its bar runs the whole match. The site has its own, as symbols: one button that
  plays, pauses, and plays again once the clip is over (an answer about the end doesn't pause it on the site: Mike, Jan 2,
  Next is quick enough); a bar that is only the clip; speed (1, 1.25, 1.5, 2 times); and
  sound on or off. Speed and sound are remembered (Mike, Jan 2).
- **Back** returns to the rallies already seen in this visit, to change an answer (Mike, Jan 2). A rally handed out and not answered doesn't come back to that person.
- A video that can't be shown is skipped, never shown as a dead player (Mike, Jan 2). When a clip won't play, the site
  asks YouTube about the video. Gone, private or not allowed on other sites: nobody is handed that match again, until
  the app sends it again. If YouTube says the video is fine, the trouble is on that person's side (an ad blocker, the
  connection) and the page says so: one person's blocker must not hide a match from everyone.
- Against someone with the link making up raters: an answer counts only for a rally that rater was handed, and a rally is
  shown to 30 raters at most. Not guarded: two made-up raters can still use up a rally's two answers with junk.
- The site's checks: `npm test` in `review/`, with `TEST_DATABASE_URL` set to a Postgres it may empty. Never the site's own
  database. Without one they are skipped.

Still open:

- What a flag means: one flag is enough to post, or Mike still approves?
