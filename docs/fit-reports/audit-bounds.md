# Audit bounds, v1 (docs/flight-audit-checklist.md §0)

Written 2026-12-19 for the Lucy pilot. A first version: each choice is tested and recorded here with the commands that made it, so it can be rerun and revised.

## 1. Arc-fit bound ("this arc fits")

**Tool:** `tools/arc_fit.py` (commit e331118, engine 0.14.0). Daily Horizons samples; n-body model: Sun, planets, the Moon, Earth J2-J5, the Sun's 1PN term; DE440 GMs. An arc fits while every sample is within `rel * r` (r = distance from the Sun, floor 10 km), allowing at most two consecutive outliers.

**Runs** (output in `staging/bounds/` and `staging/lucy/`, git-ignored):

    tools/.venv/bin/python tools/arc_fit.py lucy --start 2021-10-17 --stop 2033-03-12 [--srp] --rel {1e-5,3e-6,1e-6}
    tools/.venv/bin/python tools/arc_fit.py stereo_a --start 2007-01-01 --stop 2026-11-30 [--srp] --rel {1e-5,3e-6}

| Craft | rel | SRP | Arcs | Median arc | Median arc rms | Breaks >= 10 m/s | Smaller breaks |
|---|---|---|---|---|---|---|---|
| Lucy (1-5.5 AU) | 1e-5 | no | 26 | 132 d | 633 km | 6 | 19 |
| Lucy | 1e-5 | yes | 16 | 232 d | 407 km | 6 | 9 |
| Lucy | 3e-6 | yes | 21 | 176 d | 130 km | 6 | 14 |
| Lucy | 1e-6 | yes | 27 | 96 d | 49 km | 6 | 20 |
| STEREO-A (~1 AU) | 1e-5 | no | 18 | 457 d | 673 km | 0 | 17 |
| STEREO-A | 1e-5 | yes | 17 | 465 d | 480 km | 0 | 16 |
| STEREO-A | 3e-6 | yes | 34 | 232 d | 153 km | 0 | 33 |

**What the runs show**
- **Large burns are found at every bound.** All six Lucy burns of 10 m/s or more (the 2024 DSM pair, the 17 m/s clean-up, DSM-3, DSM-4 and the two planned 2028 burns) come out within 1-3 days and within 0.5% of the published or 10-minute-detector Δv, at 1e-5, 3e-6 and 1e-6.
- **Tighter bounds mostly add breaks with no burn behind them.** At 1e-6, Lucy's 20 small breaks include burns found late and steps from forces the model lacks. Small burns (1-5 m/s) are found at a close Δv but 5-35 days late at 1e-5 (docs/audits/lucy.md).
- **A steady unmodelled force breaks arcs on a cadence.** STEREO-A breaks every 427-496 days at 0.17-0.25 m/s each: an even accumulation (momentum dumps or an imperfect SRP model), not burns. The classifier calls most of them burns; a cadence rule (evenly spaced breaks of similar size are missing physics) is needed.
- **SRP matters for both craft.** The fitted beta is steady per craft: STEREO-A about 1.1e-5, Lucy 5-9e-5 (larger arrays for its mass; rising after the 2024 burn). SRP takes Lucy from 26 to 16 arcs.
- **STEREO-A's 2023 pass near Earth fits** inside one arc (2023-02-13 to 2024-05-25, 342 km rms) with the n-body model. This is the stretch that was 0.073 AU off with Sun-only legs (TODO §1).
- STEREO-A's 2015 solar conjunction is a short, odd arc (47 days, beta 3.6e-5).

**Choice (v1):** the arc fit classifies with **rel = 1e-5** and SRP on where the craft has it. It finds every large burn and the fewest spurious breaks. Small-burn times come from the 10-minute detector in `pull_horizons.py`, not from break times. The drawn path keeps the §7.1 bounds (relPos 1e-5 r, timing 60 s, relVel 1e-3): those apply to what the engine draws (two-body arcs between fixes), not to this n-body fit.

**Not run:** Cassini's cruise and a separate clean-coast control. Cassini has ended, and Horizons is not polled again for ended craft (CLAUDE.md, tools/source_store.py). Its archived 6-hour UTC pulls could be read instead (a tool change). Lucy's predicted span 2026-04 to 2027-04 serves as the clean coast: one arc of 363 days at 28 km rms with SRP.

## 2. "Gravity starts to matter" (1% of the Sun's pull)

The radius where a body's pull on the craft is 1% of the Sun's: d = r_craft * sqrt(GM_body / (0.01 GM_sun)). `tools/event_points.py`, tested on Lucy's three Earth flybys:

| Flyby | 1% sphere radius | Crossed (before / after CA) | SOI (Laplace) radius | Crossed |
|---|---|---|---|---|
| 2022-10-16 | 2.54-2.59 million km | 5.4 d / 5.5 d | 922,000 km | 1.9 d / 1.9 d |
| 2024-12-13 | 2.51-2.58 million km | 2.7 d / 2.8 d | 910,000 km | 0.97 d / 0.97 d |
| 2030-12-26 | 2.52-2.58 million km | 2.3 d / 2.4 d | 909,000 km | 0.84 d / 0.84 d |

**What it changes:** two fixes per flyby on top of the SOI pair and closest approach (Lucy: 6 of 120 fixes). The writer's planet zone for Lucy is 0.02 AU (3.0 million km), just outside the 1% sphere, so the relaxed speed bound covers the whole stretch where Earth's pull is more than 1% of the Sun's. **Kept at 1%** for v1.

## 3. Small-body window

How long a body drawn by two-body motion from one Horizons state stays within a bound. Measured on Lucy's seven targets, starting from Horizons' state at closest approach, Sun-only as the engine draws (docs/audits/lucy.md):

| Bound | Window (each side of closest approach) |
|---|---|
| 1e-5 r | 71-130 days |
| 100 km | 11-15 days |
| 10 km | 3-4 days |

The drawn elements today (one 2026 epoch) are 54,000 km to 5.8 million km off at Lucy's flybys. **Proposed rule (v1):** a window of fixes around each interaction. Spacing: the 100 km window (about two weeks) near closest approach, widening to the 1e-5 r window, out to the craft's approach and departure (about ±60 days; NSSDCA's encounter timeline starts 60 days before). Outside the windows the body is `approximate`. **Nereid not run yet:** it needs the same measurement in the Neptune system.

**Built 2026-12-19 (engine 0.16.0).** The rule as built (`tools/fit_small_body_fixes.py`, `engine/smallbodyfixes.js`): a ±60-day window; truth hourly within 3 days, 6-hourly within 20 days and daily beyond; fixes placed greedily until every sample is within min(max(2% of the craft's distance, 10 km), 1e-5 r); two-body arcs blended between fixes. Lucy: 4 fixes per flyby; worst sample 0.06-0.16 of the bound; closest-approach distance within 0.2 km of Horizons for all seven targets.

### Reach past the outer fixes (2026-12-19, `tools/measure_small_body_reach.py`)

How long the path calculated from a window's outer fix stays within a bound, against Horizons daily for ±3 years around each flyby. Days from the outer fix (before / after the window):

| Body (r, AU) | planets' pull, µm/s² | two-body 1e-5 r | rule 1e-5 r | two-body 1e-4 r | two-body 1e-3 r | n-body, max error over 3 years |
|---|---|---|---|---|---|---|
| Dinkinesh (2.2) | 0.15 / 0.11 | 86 / 102 | 77 / 92 | 312 / 287 | 925 / 863 | 4.8 / 22 km |
| Donaldjohanson (2.0) | 0.16 / 0.06 | 71 / 121 | 70 / 119 | 222 / 354 | 524 / 739 | 0.8 / 0.6 km |
| Eurybates (5.7) | 0.13 / 0.14 | 127 / 136 | 133 / 127 | 389 / 409 | > 3 yr | 0.7 / 2.0 km |
| Polymele (5.7) | 0.13 / 0.13 | 131 / 137 | 131 / 130 | 395 / 404 | > 3 yr | 0.7 / 2.2 km |
| Leucus (5.6) | 0.15 / 0.19 | 133 / 122 | 123 / 109 | 395 / 385 | > 3 yr | 1.2 / 2.5 km |
| Orus (5.3) | 0.14 / 0.17 | 113 / 110 | 123 / 112 | 344 / 345 | 983 / 1,006 | 2.4 / 2.1 km |
| Patroclus (5.4) | 0.13 / 0.20 | 119 / 103 | 127 / 103 | 369 / 332 | 906 / 1,037 | 1.7 / 2.5 km |

- **Mass and shape don't enter.** All bodies fall alike around the Sun; the body's own pull on itself doesn't move its centre. What sets the reach is where the body is: the planets' pull there (mostly Jupiter's) against the bound, which grows with distance from the Sun.
- **The rule** t = √(2 B / a_p) is within 10% of the measured two-body reach in all 14 cases at 1e-5 r and 1e-4 r (it overestimates at 1e-3 r, where the error stops growing as t²). With a factor 0.85 it never passes the measured value; that is what `fit_small_body_fixes.py` stores (`windows[].reach`), and the app hides the body beyond. Lucy's targets are now shown 60-113 days past each side of their ±60-day windows (264-341 days in all).
- **The n-body model from one fix holds for years** (≤ 22 km over ±3 years with Horizons planet states).

### N-body in the browser (engine 0.17.0, 2026-12-19)

Built: from each window's outer fixes the engine integrates the body with the Sun and eight planets on their analytic orbits (deterministic: every device and the tool agree), lazily, sampled every 16 days. Against Horizons daily for ±3 years from the outer fixes:

| Planets used | Sample step | Worst body | Worst, fraction of 1e-5 r | Time per 6 years of span (desktop) |
|---|---|---|---|---|
| analytic | 4 d | Dinkinesh 2,863 km | 0.81 (Trojans 0.12-0.17) | 62 ms |
| analytic | 16 d | Dinkinesh 2,869 km | 0.81 | 27 ms |
| Horizons planet fixes | 4 d | Donaldjohanson 380 km | 0.13 (others 0.02-0.04) | 430 ms |

The analytic planets set the error (Jupiter's position, through its pull); the 16-day samples add ~5 km. Chosen: analytic, 16 days. **Shown interval** (`show`): the flight's previous event to its next, checked daily against Horizons by `fit_small_body_fixes.py` and cut where it would pass 1e-5 r. On Lucy's actual intervals (0.7-2.7 years per body) the worst is 0.11 of 1e-5 r (Donaldjohanson, 429 km); none needed a cut. All seven bodies' spans integrate in 50 ms.

## 4. Drawn-path bound, v2: "event" (beta, adopted 2026-12-21)

**Why change.** The §7.1 position bound, 1e-5 of the distance from the Sun, is about 2 arcseconds seen from the Sun. It's 69 km at Parker's perihelion (0.046 AU), where a coast's error is mostly timing, and 600,000 km at 40 AU, where it allows far too much.

**The rule** (`tools/horizons_fit.py` `Bounds(mode="event")`, the default in `pull_horizons.py --bound event`):
- **Timing**, the error along the path: within 60 s. That's the app's finest clock (real-time play, permalinks to the minute) and the precision event times are published to.
- **Shape**, the error radial and out of the plane, where the paths really differ: within a fixed 1,000 km (`--shape-km`), not a share of r. It isn't divided by speed.
- **Encounters**, inside a flyby zone: the whole error within 2% of the distance to the body, at least 10 km (the small-body rule of §3).
- **Planning predictions**, after Horizons' fit-to-tracking date: event fixes only, with no provisional fixes. Coast misses are listed in `calculated.predictedCoastMisses`. The plan itself moves by up to a million km between revisions (Parker, 2026-11).
- The speed bound (1e-3 v outside zones and burns) is unchanged.

**Trial, audited craft only** (coast placement, `staging/psp/pull-event.log`, `staging/stereo_a/pull-{rel,event}.log`):

| Craft | 1e-5 r + 60 s | event |
|---|---|---|
| Parker | 204 fixes, 4 provisional (all in the 2027-2030 prediction) | 216 fixes, 0 provisional; encounter rule +12 at Venus; 14 predicted coasts at ~1.09 (steady ~1,090 km off the path, -38 s) |
| STEREO-A | 499 fixes, 20 provisional | 505 fixes, the same 20 provisional (Earth-Moon loops, Oct 2006 - Feb 2007; the plan has no Earth zone) |

**STEREO-A Earth zone (2026-12-21, `staging/stereo_a/pull-event-earthzone.log`).** The 20 provisional fixes all sat inside Earth's well: launch to 2007-02-09, four phasing perigees (Nov 6, Nov 17, Nov 29, Dec 12) with apogees near the Moon's distance, then the escape after the lunar swing-by. Two causes, both measured. (1) A coast leg's force model can't follow a craft there: Earth and Moon are one point mass at the analytic Earth-Moon barycentre, 3,200-5,900 km from Horizons' barycentre in 2006-07 and 4,700 km from Earth's centre, with no Moon. A test integration from Horizons states between the manoeuvres (DOP853, Sun, Venus, Mars and Jupiter, light pressure, Horizons ephemerides) settles it. With Earth and Moon as one point at Horizons' own barycentre, the loops miss by 12,000-450,000 km (Nov 3-14, Nov 18 - Dec 6, Dec 7-13). With Earth and Moon apart they miss by 75-700 km, and by 1-160 km on the escape legs. Perigees are 34,000-50,000 km from Earth's centre. (2) The loops hold manoeuvres no coast knew of (MOC weekly reports: A1 11.7 m/s Oct 30, engineering burns Oct 28 and Nov 2, A2+ 46 m/s Nov 14, P2 Nov 17, A4+ 0.2 m/s Dec 6, dump Dec 13, S1+ 11.1 m/s Dec 21, A5+ Jan 8, dump Jan 18). The detector can't see them: two-body residuals from Earth's pull read as "continuous" burns from Oct 29 to Apr 29. Fix: an Earth zone of 0.02 AU, just outside Earth's 1% gravity sphere (0.0174 AU with the Moon's GM), the same rule and radius as the other plans' Earth zones. Coasts stop at a flyby's 1% sphere (`engine/coastlegs.js`), so the loops are fix chains on the encounter bound (2% of the distance to Earth). Result: **639 fixes, 0 provisional**, every coast leg inside the bound (worst 0.25 of it, was 47.6), every fix leg at 1.00 or less. The zone span holds 176 fixes (was 47, of which 20 provisional): 43 on the four perigee days and 13 on launch day. Coasting the loops would need Earth and the Moon apart in the coast force model, with ephemerides good to well under the barycentre offset (engine work, not done). The tool also drops Horizons rows before the plan's start (the zone around the launch fetched them; a fix at 00:02 put the first leg's arrival before its departure).

**Status: beta** (user, 2026-12-21: "use the new bound for now but mark it as a beta - if things get too far out of position with it, we'll reconsider things"). Every file written under it carries `calculated.tolerances.status: "beta"`. The 1,000 km shape figure is untested beyond about 3 AU: none of the audited craft (STEREO-A, Parker, BepiColombo, Dawn, Psyche) goes farther, so revisit it when an outer craft is audited. **Watch for:** paths visibly off in the app, closest-approach distances or times off against Horizons or the sources, and predicted-span misses growing across revisions.
