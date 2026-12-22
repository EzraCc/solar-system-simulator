# Earth and Moon in coast legs (findings, 2026-12-21)

Written so the physics work doesn't have to repeat the diagnosis. Status: **open**. The user turned down a stopgap (an Earth zone of fix chains for STEREO-A, PR #91, left unmerged): "Let's not do a stopgap. Let's fix the physics before updating STEREO-A." Test the physics change on its own branch first.

## The problem

STEREO-A's coast placement (bound "event") leaves 20 provisional midway fixes (19 with burns as kicks, #90), all inside Earth's well from launch (2006-10-26) to about 2007-02-09: four phasing loops, the lunar swing-by (2006-12-15), and the escape. The coasts miss by up to 335,000 km, with timing off by thousands of seconds; the worst leg is 47.6 times the bound. Staged logs: `staging/stereo_a/pull-event.log` (before kicks), `staging/stereo_a/pull-kicks.log` (after).

## Cause 1: the coast force model (measured)

- A coast leg treats Earth and the Moon as **one point mass at the engine's analytic Earth-Moon barycentre**. There is no separate Moon.
- That point is **3,200-5,900 km from Horizons' barycentre** over 2006-10 to 2007-05 (`computeStateVectorAnalytic` against Horizons body 3). The barycentre is up to 4,937 km from Earth's centre.
- Phasing geometry (6-hour grid): perigees 49,789 km (Nov 6), 33,758 km (Nov 17), 36,009 km (Nov 29), 41,938 km (Dec 12); apogees 415,000-442,000 km, near the Moon's distance.
- **Test** (`staging/stereo_a/scratch/earth_zone_diag.py`, output `earth_zone_diag.out`; git-ignored, local). Integrated with DOP853 (rtol 1e-11) from the Horizons state at the start of each stretch that has no manoeuvre. Forces: Sun, Venus, Mars and Jupiter, sunlight pressure. Horizons ephemerides for Earth, the Moon and the barycentre (hourly; files in `sources/horizons/`, added 2026-12-21). Worst miss per stretch:

  | Stretch (UTC) | Earth and Moon as one point at Horizons' barycentre | Earth and Moon apart |
  |---|---|---|
  | 2006-11-03 to 11-14 | 19,886 km | 696 km |
  | 2006-11-18 to 12-06 | 452,806 km | 301 km |
  | 2006-12-07 to 12-13 | 12,362 km | 76 km |
  | 2006-12-17 to 12-21 | 4,799 km | 0.9 km |
  | 2006-12-22 to 2007-01-08 | 658 km | 18 km |
  | 2007-01-09 to 01-18 | 29 km | 11 km |
  | 2007-01-19 to 03-01 | 171 km | 157 km |

  Even at Horizons' exact barycentre, one point fails. So the fix is Earth and the Moon as separate bodies, not a better barycentre. Step size and timing sensitivity at perigee are ruled out.
- **What the engine change needs:** Earth and Moon positions good to well under the ~5,000 km barycentre offset, ideally to the tens of kilometres the test reached with Horizons ephemerides. Check what the engine's Moon model (`engine/moonfixes.js`, planet fixes) gives in 2006-07 against Horizons before relying on it. The change is general (every craft near Earth: launches, Earth flybys, Lucy, BepiColombo, Parker's launch), so recheck those with `tools/check_coast_legs.py`, `check_engine_nbody.py`, `check_provisional_fixes.py`, and v2 parity.
- Coast legs currently stop at a flyby's 1% gravity sphere (`engine/coastlegs.js`), which is why zones exist. With Earth and the Moon apart, decide whether coasts can run through Earth's sphere.

## Cause 2: manoeuvres the coasts didn't know about

From the mission's weekly operations status reports (Ahead; archived in `sources/pdfs/stereo-moc-status/`, listed in `sources/pdfs/CITATIONS.md`). The burn detector can't see them: inside Earth's well its two-body residuals read as one long "continuous" burn (Oct 29 to Dec 14, Dec 17 to Apr 29). With Earth and the Moon apart in the model, the residuals should show them as steps, and the kicks tool (#90) can fly them.

| Date (2006-07) | Day of year | Manoeuvre | Delta V |
|---|---|---|---|
| Oct 28 | 301 | engineering burn 1 | not stated |
| Oct 30 | 303 | A1, perigee raising | 11.7 m/s |
| Nov 2 | 306 | engineering burn 2 | not stated |
| Nov 14 | 318 | A2+ (40 minutes) | 46 m/s |
| Nov 17 | 321 | P2, just before perigee | not stated |
| Dec 6 | 340 | A4+ | 0.201 m/s |
| Dec 13 | 347 | first momentum dump | about 0.08 m/s |
| Dec 21 | 355 | S1+ | 11.065 m/s |
| Jan 8 | 008 | A5+ | not stated |
| Jan 18 | 018 | momentum dump | about 0.08 m/s |

Also open: the dumps of 2007-03-01, 04-05 and 04-12 sit in the remaining "continuous" span. With kicks (#90), 03-01 and 04-12 were fitted (list times); recheck after the physics change. The 2007-09-25 kick got its fixes back only because of a loop-era coast over the bound: rerun after the change.

## Other things found on the way (keep)

- **The pull checks coasts only on its own sample grid** (6-hourly for STEREO-A), which misses peaks near Earth. Retest against every held sample (`check_provisional_fixes.py`, branch `tools/kick-sources-provisional`): 13 STEREO-A coasts between 2006-10-29 and 2007-01-22 are over the bound, up to 48 times it; one midway fix's coast reads 3,536 km on the 6-hour grid and 19,370 km on all samples. So the pull's "every leg inside the bound" doesn't hold for STEREO-A there. Decide denser checking near Earth as part of this fix (it may add fixes the physics fix makes unnecessary). Parker: no tracked coast over the bound on held samples.

- **Horizons rows before the plan's start.** A zone around the launch fetched rows from before the plan's start (00:02 against launch 00:52). A fix there gave a first leg that arrived before it departed, and the Lambert solver crashed. Fixed on the #91 branch (`cruise_truth` drops rows before `t0`, commit bc6d957). Carry this fix into the physics branch (cherry-pick that hunk, not the Earth zone).
- **The rejected stopgap, for comparison:** an Earth zone of 0.02 AU (just outside Earth's 1% gravity sphere, 0.0174 AU with the Moon's mass) gave 639 fixes, 0 provisional, worst coast leg 0.25 of the bound; 176 fixes inside the zone (43 on the four perigee days, 13 on launch day). Staged: `staging/stereo_a/pull-event-earthzone.{json,log}`. The physics fix should beat this on fix count at the same bound.
- **STEREO-A position jumps** at 31 velocity steps (2011-2022, up to about 3,000 km) are logged as outside-data issue H4 (local branch `docs/data-issues`). They keep their fixes; they're unrelated to the Earth-Moon problem.

## Where to start

1. Measure the engine's Moon and Earth positions against Horizons over 2006-10 to 2007-05.
2. Put Earth and the Moon apart in the coast force model (`engine/coastlegs.js`, `engine/nbody.js`), bump the engine version, rerun the engine checks.
3. Rerun STEREO-A coast placement with kicks on a new staging file. Compare with the stopgap's numbers above and the 19 provisional fixes in `pull-kicks.log`. Then Parker, BepiColombo and Lucy for regressions (test only on audited craft).
