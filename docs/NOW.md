# NOW: where things stand (one screen; rewrite at every pause)

Updated 2026-12-13 (evening). Read this first. Open plan sections (docs/v2-port-plan.md) only when a task needs them.

## Branch map
| Branch (worktree) | Holds | State |
|---|---|---|
| `main` (live v1) | v1, PRs to #55 | live, `app.js?v=130` |
| `v2/core-data` (this checkout) | v2 app, F1-F22, heliosphere, Moon fix, **PL1-PL1c planets + 21 moons (engine 0.8.0)** | local only, base for merges; all checks pass (UI 507/507) |
| `v2/planets` (../ss-planets) | merged into core-data 2026-12-13 | can delete |
| `v2/nbody` (../ss-nbody) | merged into core-data 2026-12-13 (engine 0.9.1) | can delete; full v2 check suite not yet re-run after the merge |
| `v2/data-cassini` (../ss-cassini) | Cassini-Huygens data, sub-craft, targets fix, SOI flyby speeds (engine 0.6.3) | ready, merges after v2/planets |
| `v2/moon-fix` | merged into core-data | can delete |

## Paused (user, 2026-12-13: usage)
Nothing running. Shell work F13/F14 (mission links, citations) on hold.

## Next actions, in order
1. Re-run the full v2 check suite on core-data (n-body merged; n-body self-checks 14/14 already pass). Open n-body physics (user to pick): Earth J2 for the Moon (858 km), the Sun's J2, WH symplectic correctors (Mercury needs 0.1 d steps without them), belt bodies as an engine option.
2. W1 whole-trajectory consistency checker (plan, "Waypoint policy").
3. Merge v2/data-cassini. Renumber engine versions at each merge.

## Open decisions (user)
- Sign off on parity allowances: STEREO-A 137,288 km, plus PL1 planet-fix allowances.
- Saturn tour refit option.

## Standing rules (details in CLAUDE.md and memory)
- v2/* stays local. Code commits before data commits. Fix v1 too for shared bugs.
- No spot-fixing missions with waypoints: physics first, then W1.
- Agent models: Sonnet for data/checks, Haiku for mechanical work, Opus for physics/review.
