# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-13. Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
| Branch (worktree) | Holds | State |
|---|---|---|
| `main` (live v1) | v1, PRs to #55 | live, `app.js?v=130` |
| `v2/core-data` (this checkout) | v2 app, F1-F22, F21 heliosphere, Moon fix, merged main | local only, base for merges |
| `v2/planets` (../ss-planets) | PL1 + PL1b + **PL1c** (engine 0.8.0: barycentre fixes, planet offsets from moons, 21 moon fixes) | done 3d78643; render/UI/Saturn checks were still running (logs in scratchpad `checks.txt`); not merged |
| `v2/nbody` (../ss-nbody) | engine 0.9.0 n-body core + Horizons check (docs/fit-reports/nbody.md) | built early, **unreviewed**, not merged |
| `v2/data-cassini` (../ss-cassini) | Cassini-Huygens data, sub-craft, targets fix, SOI flyby speeds (engine 0.6.3) | ready, merges after v2/planets |
| `v2/moon-fix` | merged into core-data | can delete |

## Paused (user, 2026-12-13: usage)
Nothing running. Shell work F13/F14 (mission links, citations) on hold.

## Next actions, in order
1. Confirm the v2/planets check results (render, UI, Saturn moons vs Cassini/Huygens), then merge v2/planets into v2/core-data.
2. Review v2/nbody (Opus), merge v2/planets into it, merge to core-data.
3. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
4. Merge v2/data-cassini. Renumber engine versions at each merge.

## Open decisions (user)
- Uranus/Jupiter moon chunks are 83-103 KB gz, over the provisional 80 KB budget: raise the budget, or relax Uranus's moon bound.
- Sign off on parity allowances: STEREO-A 137,288 km, plus PL1 planet-fix allowances.
- Saturn tour refit option.

## Standing rules (details in CLAUDE.md and memory)
- v2/* stays local. Code commits before data commits. Fix v1 too for shared bugs.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
