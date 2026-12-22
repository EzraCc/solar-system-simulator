# Earth and Moon in coast legs (findings, 2026-12-21)

Written so the physics work doesn't have to repeat the diagnosis. Status: **fixed in engine 0.23.0** (branch `engine/earth-moon-coasts`; results at the end). The user turned down a stopgap (an Earth zone of fix chains for STEREO-A, PR #91, left unmerged): "Let's not do a stopgap. Let's fix the physics before updating STEREO-A." Test the physics change on its own branch first.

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
| Dec 6 | 340 | A4+ (STEREO-B's) | 0.201 m/s |
| Dec 13 | 347 | first momentum dump | about 0.08 m/s |
| Dec 21 | 355 | S1+ (STEREO-B's) | 11.065 m/s |
| Jan 8 | 008 | A5+ (STEREO-B's) | not stated |
| Jan 18 | 018 | momentum dump | about 0.08 m/s |

**Correction (2026-12-22):** A4+, S1+, and A5+ are STEREO-B's burns. Each report has an Ahead and a Behind section, and these three stand only under Behind (reports of 2006 day 344, 2006 day 358, and 2007 day 014; A5+ is 0.786 m/s there). They were listed for STEREO-A by mistake, which is why its trajectory shows no S1+ and a 10 mm/s fit for A5+. Read what is said about them below in that light. STEREO-B's own trajectory shows all three: 0.205, 11.068, and 0.790 m/s. The plan now lists five manoeuvres for STEREO-A.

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

## Result (engine 0.23.0, 2026-12-22)

**Since engine 0.26.0** the barycentre near Earth comes from the shared mission waypoints in `data/bodies/planet_fixes.json`, and `ephemeris.emb` and `tools/emb_ephemeris.py` are gone. The same test gives 695 km at worst.

**The engine** (`engine/README.md` 0.23.0):
- The Moon from Meeus ch. 47 (`engine/lunar.js`): 15.6 km max, 5.8 km rms from Horizons' Moon minus Earth, hourly over 2006-10-27 to 2007-06-01 (the Almanac's low-precision Moon: 1,754 km). That answers "where to start" step 1: the engine had no Moon good enough. Its mean elements are off by thousands of km, so a lunar theory replaced them.
- Earth = EMB - mu m and the Moon = EMB + (1 - mu) m in the coast's force table. The analytic barycentre is 1,240-4,141 km from Horizons' over the span, so a flight near Earth carries Horizons' correction, `ephemeris.emb`: points every 5 days within 0.05 AU of Earth (`tools/emb_ephemeris.py`, held responses first). A cubic Hermite through points 10 days apart leaves 0.2 km; 20 days apart, 0.9 km.
- Reading between samples. Near a body, steps are capped by speed over distance (an escape is near radial, so the turn alone undercounts) and read by a cubic Hermite. Everywhere, the craft's non-solar acceleration is added to the arcs about the Sun. Without that term the arcs missed about 300 km over 4-day steps 0.03 AU from Earth: the 2007-01-19 to 03-01 stretch read 424 km, 115 km with it, the same as 0.25-day steps. Under ion thrust the read missed 896 km over 4-day steps, 6.5 km with the term.
- A kick keeps a sample on each side (`nbody.js`). The arc read back from the post-kick velocity was wrong before the kick.

**The test above, through the engine** (`tools/check_earth_moon_coasts.py`). Same stretches, worst miss in km; the engine's own coast with its planets (analytic), 1PN and a sphere's light (beta 1.18e-5):

| Stretch (UTC) | one point, analytic barycentre (engine 0.22) | one point, Horizons' barycentre | apart, analytic | apart, Horizons' barycentre (0.23) | the diagnosis (Horizons ephemerides) |
|---|---|---|---|---|---|
| 2006-11-03 to 11-14 | 20,948 | 19,885 | 2,075 | 686 | 696 |
| 2006-11-18 to 12-06 | 326,342 | 452,926 | 161,202 | 304 | 301 |
| 2006-12-07 to 12-13 | 3,405 | 12,364 | 10,145 | 74 | 76 |
| 2006-12-17 to 12-21 | 5,040 | 4,799 | 488 | 0.8 | 0.9 |
| 2006-12-22 to 2007-01-08 | 733 | 663 | 1,323 | 12 | 18 |
| 2007-01-09 to 01-18 | 81 | 28 | 75 | 8.5 | 11 |
| 2007-01-19 to 03-01 | 588 | 143 | 577 | 115 | 157 |

Both halves are needed: the Moon apart, and Horizons' barycentre near Earth.

**Coast placement** (bound "event", kicks; staged in `staging/coast/engine-0.23/`):

| STEREO-A | fixes | provisional |
|---|---|---|
| engine 0.22 (baseline, `engine-0.22/stereo_a-kicks.json`) | 172 | 16 |
| rejected stopgap (Earth zone 0.02 AU) | 639 | 0 |
| engine 0.23, plan as before (`stereo_a-kicks.json`) | 154 | 3 (all 2006-10-29 to 11-29, across the unlisted manoeuvres) |
| engine 0.23 with the published manoeuvres (`stereo_a-burns.json`) | **169** | **0** |

- The plan now lists the eight published manoeuvres of the loops (`burnsAt`, days only, from the operations reports). Five fly as kicks: engineering burn 1 0.19 m/s; **A1 11.709 m/s (published 11.7)**; P2 6.20 m/s (not published); A5+ 0.010 m/s ("a delta V of 0.?" in the report, truncated in the text); S1+ shows no step against the coast (4 mm/s), though the report gives 11.065 m/s. Open: the operations reports may date S1+ differently from the burn in the trajectory. Three keep their fixes: A2+ (46 m/s in a 40-minute burn, so not instantaneous: a kick misses by 543 km), engineering burn 2 (553 km) and A4+ (254 km against a tolerance of 250).
- Two pull fixes on the way: a published date inside a detected span over 2 days takes its own day as its bracket. The two-body detector reads the whole loop period as one "continuous" burn, which had made A4+ a 46-day burn. The day bracket is half a day wider either side (Parker's TCM-01 is dated 2018-08-19 and burned 2018-08-20 06:09 UTC), less beside another published date, and a published manoeuvre never takes over another's candidate.
- A narrower bracket (the bare day) gave 162 fixes but loses Parker's TCM-01; the 7 extra fixes are the wider brackets of the three manoeuvres that keep fixes.
- The 2006-12-13 dump fits as 0.37 m/s, against the list's 0.08 m/s: it sits beside the Moon zone. Recheck if the Moon zone goes.

**Parker (regression):** 150 fixes, 0 provisional, as at 0.22. Five barycentre points cover the launch weeks. TCM-01 is now timed from the residuals inside its day bracket: 2018-08-20 07:43, 10.26 m/s (0.22: 06:09 from the detected step, 10.42 m/s; Vaquero et al. 2023 give the date only).

**Not done here:** BepiColombo (no coast placement yet; its thrust model is flown in coasts next) and Lucy (no coast legs), so no regression run. Not yet decided: whether STEREO-A's Moon zone can go now that the Moon is in the physics, and whether coasts should run through flyby spheres generally. The checks on held samples (`check_provisional_fixes.py`, branch `tools/kick-sources-provisional`) still need a rerun on the new staged files.

## Decisions and rerun (user, 2026-12-22)

- **The Moon zone goes.** "When we have craft passing near bodies, we add waypoints to correct. If there are too many, we'll revisit the physics." The plan's new `passes` key keeps the Moon's closest approach (its fix, the gravity_assist marker, the encounter bound) without a fix chain.
- **S1+ is left out.** "Trust Horizons, if there was a burn everything downstream would be off including body flybys." The trajectory shows no step on day 355.
- **A2+, engineering burn 2 and A4+ keep their fixes.** Within the bound, and burn mechanics aren't worth more for our use.
- **Detector fix on the way:** without the zone, the two-body residuals from 2006-10-29 to 12-26 read as one 629 m/s kernel "seam". That blocked every coast and kick check for two months: 304 fixes. A seam is now at most a day long (`horizons_fit.detect_burns`).

| STEREO-A | fixes | provisional |
|---|---|---|
| engine 0.23, Moon zone, published manoeuvres (`stereo_a-burns`) | 169 | 0 |
| **no Moon zone, no S1+ (`stereo_a-nozone`)** | **161** | **0** |

- The swing-by keeps event fixes only (closest approach, SOI in and out, 1% sphere in and out), with coasts between.
- The 2006-12-13 dump now fits as 0.117 m/s, against the list's "about 0.08" and the list's own range for dumps (0.025-0.127). It no longer contradicts the source.
- Parker, rerun with the detector change: 150 fixes, 0 provisional, unchanged.
