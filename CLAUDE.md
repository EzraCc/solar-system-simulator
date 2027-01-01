# Working notes for Claude Code

**Start here:** run `tools/.venv/bin/python tools/work.py board` to see what is ready, and read `work/HANDOFF.md` (what the last
session left). At the end of a piece of work, bring `work/HANDOFF.md` up to date; new to-dos become tasks in `work/`, not lines in it.

**Work in batches, then clear (user, 2027-01-01):** start a batch of tasks, let them finish and merge, and stop for the user to `/clear`
once the context is at 150,000 tokens (`tools/pipeline.py context`; the tools refuse new work from there). A fresh session goes on down the board.

**Never commit `work/`, `docs/NOW.md`, or `docs/TODO.md`,** or put them in a pull request: they are the user's own and git-ignored.
NOW and TODO are an archive since 2026-12-29: look things up there, don't add to them.

**To-dos:** `work/` holds one small file per task. Sort new tasks and inbox notes yourself: find the files they concern in the code and
add them with `work.py sort`. Never ask the user to name project files. Never edit the user's task files, start work through
`pipeline.py build` or `work.py start` so its files are claimed, and close it after the merge. How: `tools/README.md`, "`work.py`".

## v1 is a deprecated prototype (user, 2026-12-20)

Don't port fixes or features to v1 (`index.html`, `src/`), and don't hold v2 back for parity. v2 merges leave v1 files untouched: check
`git diff --name-only origin/main...HEAD` before merging. v1 reads a frozen snapshot in `v1/data/` (images still live), so `data/` can change freely for v2.

## Push policy: check this before every `git push`

**Current mode: PUSH FREELY (v2 included).** (User, 2026-12-16.)

- **PUSH FREELY:** push each verified, working commit to its topic branch without asking, and reach `main` through a pull request. Never
  push straight to `main`. `main` is live on GitHub Pages, v2 under `/v2/`.
- **LOCAL ONLY:** commit locally; no push or pull request until the user says so.
- Read the mode here before each push, not from memory: it can change mid-session. To change it, edit the bolded line and say so in the conversation.
- A new prototype or experimental feature area starts as LOCAL ONLY, even if the line above still says PUSH FREELY from an earlier
  task: ask before flipping it back. If unsure which mode applies, ask; a push is hard to undo.

## Source archives (git-ignored)

PDFs we read go in `sources/pdfs/`, raw JPL Horizons responses in `sources/horizons/` (via `tools/source_store.py`); each folder's
`CITATIONS.md` is tracked and lists sources with access dates. Don't re-poll Horizons for data we hold: fetch only for active and new
craft, add files only, then run `tools/source_store.py --citations`.

**Suspended for the audit (user, 2026-12-21):** while the audit runs, pick craft by what they test (e.g. Dawn and Deep Space 1 for ion
thrust) and fetch Horizons for ended craft as needed, not active craft first. Still: don't re-poll data we hold, add files only. Restore
the rule when the audit ends, and say so in the conversation.

## Data pulls

The board shows "Data pull due" once the last pull in `docs/data-pulls.md` is more than 10 days old. Mention it to the user then, not
before. Pulls are done by hand (no cron or scheduled routine, per the user); after each one, log it with
`refresh_check.py --update-baseline --log "what changed" --pr "#N"`.
