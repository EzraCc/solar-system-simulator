# Working notes for Claude Code

**Start here (user, 2026-12-29):** run `tools/.venv/bin/python tools/work.py board` to see what is ready, and read
`work/HANDOFF.md` (what the last session left: open pull requests, what is half done). At the end of a piece of work,
bring `work/HANDOFF.md` up to date; new to-dos become tasks in `work/`, not lines in it.

**Work in batches, then clear (user, 2027-01-01):** start a batch of tasks, let them finish and merge, and stop for the user to `/clear`
once the context is at 150,000 tokens (`tools/pipeline.py context`; the tools refuse new work from there). A fresh session goes on down the board.

`docs/NOW.md` and `docs/TODO.md` are the archive of the notes used until 2026-12-29: look things up there, don't add to
them. They and `work/` are the user's own and git-ignored ("They are for me, not anyone else and don't need to be on
git"): never commit them or put them in a pull request.

**To-dos:** `work/` holds one small file per task. Sort new tasks and inbox notes
yourself: find the files they concern in the code and add them with `work.py sort`. Never ask the user to name
project files (user, 2026-12-29). Never edit the user's task files, start work through
`pipeline.py build` or `work.py start` so its files are claimed, and close it after the merge. How: `tools/README.md`, "`work.py`".

## v1 is a deprecated prototype (user, 2026-12-20)

v1 (`index.html`, `src/`) is labelled a deprecated prototype: not usable on mobile, no user base to keep, and keeping it in step was costing v2 progress. Its last change is the planet-fix port (branch `v1/planet-fixes`) and a deprecation banner (`v1/deprecate`). After those merge, don't port fixes or features to v1, and don't hold v2 work back for v1/v2 parity. v2 merges still leave v1 files untouched. Since 2026-12-20 v1 reads a frozen data snapshot in `v1/data/` (flights and body fixes; images still live), so `data/` can change freely for v2.

## Push policy — check this before every `git push`

**Current mode: PUSH FREELY (v2 included).** Switched 2026-12-16 at the
user's request ("change the git push rules so v2 pushes, then push and
merge things. I need to test it live. v1 should be isolated"): `v2/*`
branches are pushed like any feature branch and reach `main` through a
PR, so the v2 app is live on GitHub Pages under `/v2/`. v1 stays
isolated: a v2 merge must not change `index.html`, `src/` or other v1
files (check `git diff --name-only origin/main...HEAD` before merging).
(Before this: LOCAL ONLY for the v2 rebuild from 2026-12-10 until the
user could try it on a phone; PUSH FREELY on feature branches from
2026-11-25; LOCAL ONLY from 2026-11-17 for the system-view prototype.)

The other mode is **LOCAL ONLY**: commit locally, don't push or open
PRs until the user says so. In PUSH FREELY it is OK to push after each
verified, working commit to its topic branch without asking each time;
never push straight to `main`.

To change modes, edit the bolded line above. Whoever changes it should
say so out loud in the conversation too, since the file alone is easy to
miss mid-session.

**Rules for working with this flag:**
- Check this section before any `git push` in this repo — don't rely on
  memory of what mode a given task started in, since it can change
  mid-session.
- Default to **LOCAL ONLY** whenever starting a new prototype/
  experimental feature area, even if the file still says PUSH FREELY
  from a previous task — ask explicitly before flipping it back, rather
  than assuming the earlier mode still applies to genuinely new work.
- If genuinely unsure which mode should apply to what you're about to
  do, ask rather than guess. Pushing is much harder to cleanly undo than
  waiting one extra turn to confirm.

(Added 2026-08-03 after a real miss: asked to prototype the velocity-
hodograph dashboard locally only, but it got pushed anyway once
verification passed, because there was no durable record of that
instruction outside the conversation itself.)

## Source archives (git-ignored)

PDFs we read go in `sources/pdfs/`, raw JPL Horizons responses in
`sources/horizons/` (via `tools/source_store.py`); each folder's
`CITATIONS.md` is tracked and lists sources with access dates. Don't
re-poll Horizons for data we hold: fetch only for active and new craft,
add files only, then run `tools/source_store.py --citations`.

**Suspended for the audit (user, 2026-12-21):** the active-first order
and "fetch only for active and new craft" are lifted while the audit
runs: "If we're doing a mission to fix the physics early on we need to
use appropriate craft. we'll put it back in place after the audit."
Pick craft by what they test (e.g. Dawn and Deep Space 1 for ion
thrust) and fetch Horizons for ended craft as needed. Still: don't
re-poll data we hold, add files only. Restore the rule when the audit
ends (and say so in the conversation).

## Data pulls

The board shows "Data pull due" once the last pull in `docs/data-pulls.md`
is more than 10 days old. Mention it to the user then, not before. Pulls
are done by hand (no cron or scheduled routine, per the user,
2026-11-25); after each one, log it with
`refresh_check.py --update-baseline --log "what changed" --pr "#N"`.
