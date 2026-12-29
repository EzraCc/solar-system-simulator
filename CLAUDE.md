# Working notes for Claude Code

**Start here:** read `docs/NOW.md` (one screen: branch map, next actions, open decisions) before opening the plan.

`docs/NOW.md` and `docs/TODO.md` are the user's personal working notes: git-ignored since 2026-12-21 ("They are for me, not anyone else and don't need to be on git"). Keep them up to date locally; never commit them or put their updates in a pull request.

**To-dos (user, 2026-12-29):** `work/` holds one small file per task (git-ignored, the user's). Run
`tools/.venv/bin/python tools/work.py board` to see what is ready. Sort new tasks and inbox notes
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

## Data pulls — check at the start of each session

Run `tools/.venv/bin/python tools/refresh_check.py --todo` (no network).
It rewrites the data-pull block in `docs/TODO.md` from the log in
`docs/data-pulls.md`; if the last pull is more than 10 days old, it adds
a "data pull due" item. Mention it to the user when one is due. Pulls
are done by hand (no cron or scheduled routine, per the user,
2026-11-25); after each one, log it with
`refresh_check.py --update-baseline --log "what changed" --pr "#N"`.
