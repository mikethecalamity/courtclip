# How to work on this project

You (the main session) plan, build, and give final sign-off. The rules you need are in the project's files, next to what they're
about. The agents are fresh eyes on a finished change.

## Where the rules are

| File                     | What's in it                                                           |
| ------------------------ | ---------------------------------------------------------------------- |
| `SPEC.md`                | The main rules, and which `docs/spec/` file covers the topic you're on |
| `docs/spec/detection.md` | Finding whistles and rallies, ranking, and what's been measured        |
| `docs/spec/review.md`    | The desktop app, and the website where people flag clips               |
| `docs/spec/clips.md`     | Cutting, cropping and posting clips                                    |
| `TODO.md`                | Open work, in order, and what's waiting for Mike's answer              |

Read `SPEC.md`, then only the topic files your work touches. That keeps a chat's context small: each rule is written once, in its
topic's file, and other files point to it.

## The reviewers

None of them edits files, except docs-keeper, which edits only docs.

| Agent             | Model  | Use for                                                                             |
| ----------------- | ------ | ----------------------------------------------------------------------------------- |
| code-reviewer     | haiku  | Every code change. Pass `model: sonnet` for detection and ranking                   |
| security-reviewer | sonnet | Changes to downloading, running other programs, file paths, the local page          |
| test-runner       | haiku  | Running tests and reporting failures                                                |
| docs-keeper       | sonnet | Every change, last: fixes the docs it made wrong. `sweep <file>` checks a whole doc |

Run the ones a change needs side by side, never more than 6 agents at once. A change to docs only needs none of them.

## How work goes

**Feature or cleanup:** read the topic's spec → build it with its tests → checks → reviewers → fix what they found → docs-keeper → commit it
all together.

**Bug:** reproduce it and find the root cause, look for the same mistake elsewhere, fix it, and add a test that would have caught it.

## Rules

- Never let two agents edit the same file.
- Finished work that passes its checks is always merged to `main` and pushed: Mike runs what `git pull` gives him. Only until
  CourtClips works well; then big changes get tested on their own branch first (Mike, Jan 1).
- Give each agent the specific files and goal in its prompt; they don't see this conversation.
- Verify reports before acting on them. Haiku agents can be wrong.
- Work isn't done until the tests pass and code-reviewer has no "Must fix" items. Fix the "Should fix" items and nitpicks too; for one
  that's wrong or would make things worse, tell Mike why it was left.

## CourtClips specifics

- Python, run as `python` (never `python3` in docs or usage lines). A script that changes files takes `--dry-run`.
- Checks: `python -m unittest discover -s tests` and `python tools/check_docs.py`.
- Keep the spec current: every change to what the app does, and every decision Mike makes, goes in its topic's file under `docs/spec/`
  (or `SPEC.md`, if it applies everywhere) with the same commit, with who and when: "(Mike, Jan 1)".
- Finding and ranking rallies are pure functions with tests: numbers in, numbers out. Keep downloading, files and the page out of them.
- **This repository is public.** No match video, clips, screenshots or sound from real games, and no real names of players, teams, refs
  or leagues. Made-up names only in tests, examples and docs.
- Short summaries for Mike in plain words. End with what was skipped or not checked.

@.claude/pstack-models.md
