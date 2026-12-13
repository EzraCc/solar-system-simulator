# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-13. Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
| Branch (worktree) | Holds | State |
|---|---|---|
| `main` (live v1) | v1, PRs to #55 | live, `app.js?v=130` |
| `v2/core-data` (this checkout) | v2 app, F1-F22, heliosphere, Moon fix, **PL1-PL1c planets + 21 moons (engine 0.8.0)** | local only, base for merges; all checks pass (UI 507/507) |
| `v2/planets` (../ss-planets) | merged into core-data 2026-12-13 | can delete |
| `v2/nbody` (../ss-nbody) | engine 0.9.0 n-body core + Horizons check (docs/fit-reports/nbody.md) | checks pass (self 11/11; vs Horizons 1955-2041 Mercury 4 km, Neptune 201 km); **needs Opus code review**, then merge core-data into it |
| `v2/data-cassini` (../ss-cassini) | Cassini-Huygens data, sub-craft, targets fix, SOI flyby speeds (engine 0.6.3) | ready, merges after v2/planets |
| `v2/moon-fix` | merged into core-data | can delete |

## Paused (user, 2026-12-13: usage)
Nothing running. Shell work F13/F14 (mission links, citations) on hold.

## Next actions, in order
1. Review v2/nbody (Opus), merge v2/planets into it, merge to core-data.
2. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
3. Merge v2/data-cassini. Renumber engine versions at each merge.

## Open decisions (user)
- Sign off on parity allowances: STEREO-A 137,288 km, plus PL1 planet-fix allowances.
- Saturn tour refit option.

## Standing rules (details in CLAUDE.md and memory)
- v2/* stays local. Code commits before data commits. Fix v1 too for shared bugs.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
