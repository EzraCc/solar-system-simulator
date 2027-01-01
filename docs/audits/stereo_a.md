# Audit record: STEREO-A (`stereo_a`)

Second mission of the full audit (docs/flight-audit-checklist.md; pilot: docs/audits/lucy.md).

| | |
|---|---|
| Audit date | 2026-12-19/20; physics and fix placement redone 2026-12-21/22 |
| Engine checked against | 0.31.0 (`engine/VERSION`) for the drawn path; the first coast placement ran on 0.24.0 |
| Tools | `tools/pull_horizons.py` (coast placement, kicks), `tools/event_points.py`, `tools/arc_fit.py`; the flight file is stamped `pull_horizons.py@69b22e3014a5` |
| Horizons record | -234, "STEREO-A_merged", revised 2026-12-08, source DE441, fit to tracking through 2026-12-02, planning prediction after; 35 navigation-team segments `ahead_*.depm` from 2006-10-26, the last an `.epm` to 2027-04-02. Pulled again 2026-12-22 for the data file: same revision and fit-through |
| Output | `data/flights/stereo_a.json` (schema 2); run numbers `staging/coast/engine-0.24/stereo_a.{json,log}` (git-ignored); audit work in `staging/stereo_a/` (git-ignored) |
| Status | in `data/` (data PR after #97 and #98) |
| Text checked | 2026-12-23, against the mission pages: status now rests on NASA's page of 2026-12-17 and RAL Space's 20-year article; two loose phrases in the story fixed |

## Sections done, deferred, and why

| Section | State |
|---|---|
| §0 bounds | used as recorded: arc fit at 1e-5 r, fixes at the §7.1 bounds; the 1% gravity sphere for the Moon is relative to Earth's pull (see events) |
| §1 identity | done: aka, COSPAR 2006-047A, Horizons -234, agencies with roles, primary craft, `related` (STEREO-B), status with a dated source. Roles of Goddard and APL are from NSSDCA and an APL press release |
| §2 launch | done and sourced: 2006-10-26 00:52 UTC (APL and NASA HQ releases of 2006-10-25 say liftoff 8:52 p.m. EDT on the 25th; the STEREO Science Center orbit summary lists 26-Oct-2006 00:52), Pad 17-B, Cape Canaveral AFS (APL release; NASA launch status report), Delta II 7925-10L. **Conflict:** the Horizons header says 1:53 UTC, outside the 00:38-00:53 UTC launch window; the higher-tier sources win (reported to JPL with the glitch email). NSSDCA says "Cape Canaveral" only. Launch second dropped (minute precision is enough, maintainer 2026-12-20); provider and parking-orbit details not in the sources read |
| §3 physics | done, below. SRP in the engine's area form, with the unload cadence as the missing physics |
| §3 bodies | Moon (drawn). No small bodies. Earth passes: none (see Earth-side return). Launch vehicle, Earth-orbit phasing are drawn by the fixes |
| §4 instruments | deferred (first pass) |
| §5 narrative | done: `summary`, `goals`, `route`, `findings[]` (4), `surprises[]` (2, both STEREO-B), `modelNote`, `milestones[]` (2), story |
| §6 chapters | done (data layer): 1 gravity assist, 4 observations |
| §7 images | existing kept; nothing new |
| §8 provenance | Horizons block with revision, fit-through, sha256; fixes `tracked`/`predicted`; `calculated` stamped. `tools/reproduce.py` does not exist |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 5.4 | 8.7 |
| Leaves, after liftoff | 17.2 to 20.1 (second stage off at 17.2, third stage 18.6 to 20.1) | 18.7 |

- **Source:** planned times, https://www.issfd.org/ISSFD_2007/21-3.pdf (Table 1). Separation at 25 minutes agrees with the APL and NASA releases.
- **Result:** The same kind of launch. The real wait was about 3 minutes shorter; we leave as the third stage lights.

## Physics

### What the drawn path is now

**Re-placed 2026-12-23 from the checked files** (`pull_horizons.py@5d1d377ab1d7`, engine 0.31.0; the live file). The path is now read from the mission's own trajectory files, inside the stretches the data check left unflagged (`tools/clean_record.py`; `data/horizons-check/stereo_a/`), instead of Horizons' rows. No burn is flown where the record's position jumps; the path breaks at a jump only where a coast would otherwise leave the bound (user, 2026-12-22). **137 fixes** (seam 110, drift 13, flyby 6, encounter 4, provisional 2, launch 1, end 1), 84 n-body coasts, and **5 kicks**: A1 (11.709 m/s), A2+ (46.054 m/s), and three momentum dumps. The 190 other kicks went: the record steps to a new orbit solution at almost every dump, and P2 and the engineering burns come with a jump too. The two midway fixes are 2006-11-04 and 2006-11-09. At 2,948 random moments of the tracked span the drawn path is a median 247 km and at most 1,825 km from the files, at most 0.98 of the bound.

**Relabelled 2026-12-22: 29 "burns" are file joins** (`pull_horizons.py@69b22e3014a5`; the live file). The tool now calls a step a join when the position jumps further than its velocity change could move the craft. The 146 fixes are the same, at the same places; their reasons are now seam 102, burn 16, drift 13, flyby 6, encounter 4, provisional 3, launch 1, end 1. The 29 legs across the jumps are no longer flown as coasts, so the count goes from 119 to **90**. The 195 kicks stay, the first four refitted slightly (at most 0.003 m/s per component; engineering burn 1 moves 11 minutes). This explains the odd steps of 2014-04-30 (680 km jump), 2015-07-14 (2,974 km), and 2015-07-30 (268 km), listed below as unexplained.

**Corrected 2026-12-22: three burns were STEREO-B's** (engine 0.31.0, `pull_horizons.py@44145d51dd3d`). Each weekly status report has an Ahead and a Behind section, and A4+ (0.201 m/s, 2006-12-06), S1+ (11.065 m/s, 2006-12-21), and A5+ (0.786 m/s, 2007-01-08) stand only under Behind. This audit had read them as STEREO-A's. That is why S1+ left no step in this craft's trajectory; STEREO-B's shows all three at the published sizes (0.205, 11.068, 0.790 m/s). The kick labelled A5+ (0.010 m/s) is gone, so the file has **195 kicks** (149 momentum dumps, 41 unlisted steps, 5 manoeuvres). The fix and coast counts stay at 146 and 119, every other kick is unchanged, and no leg is over the bound. The midway fix of 2007-04-10 06:00 is now at 2007-04-09 18:00. Where the paragraphs below name A4+, S1+, or A5+, this correction applies.

**Re-placed 2026-12-22 on engine 0.29.0** (`pull_horizons.py@bb7d6d18c3f8`), which models Earth's flattening; same command as the placement below. It had **146 fixes** (burn 74, seam 44, drift 13, flyby 6, encounter 4, provisional 3, launch 1, end 1), 119 n-body coast legs, and 196 kicks (149 momentum dumps, 41 unlisted steps, 6 manoeuvres). The three midway fixes are 2006-11-04, 2006-11-09, and 2007-04-10. Twelve drift fixes in the first days are gone, and two more early manoeuvres fly as kicks instead of between fixes. A2+ now fits as one kick of 46.06 m/s (published 46). P2, of 2006-11-17, went from 5.88 to 2.75 m/s and its fit error from 23.7 to 1.3 km; no size is published for it. No leg is over the bound; the worst coast is unchanged, 2021-06-15 to 2022-09-27 (1,926 km, 0.999 of it).

**Re-placed 2026-12-22 with automatic encounters** (`pull_horizons.py@7a731fb`, engine 0.26.0; user: one consistent rule for every craft). That file had **163 fixes** (burn 80, seam 44, drift 25, flyby 6, encounter 4, provisional 2, launch 1, end 1), 123 n-body coast legs, and 194 kicks (149 momentum dumps, 41 unlisted steps, 4 published manoeuvres). The fixes at the 1% gravity sphere and sphere of influence are gone, and each closest approach to Earth and the Moon has one. Two midway (provisional) fixes, 2006-11-24 and 2007-04-10, hold the phasing loops and the first months after them; no leg is over the bound. The paragraphs below describe the 161-fix placement it replaced.

161 Horizons fixes, Sun-centred, from the launch (2006-10-26 01:00 UTC) to 2027-03-31, 159 tracked and 2 predicted (after 2026-12-02). Between event fixes the engine flies **121 n-body coast legs** (planets, Earth and the Moon apart, 1PN, light pressure as a sphere, mass); the other 40 legs are two-body arcs at the launch, burn brackets and kernel seams. The Moon swing-by is a pass: a marker on the fix at closest approach, with coasts through it. Why each fix is there: burn 80, seam 45, drift 25, encounter 4, gravity 2, soi 2, launch 1, flyby 1, end 1. **0 provisional fixes.** The engine was run at all 31,715 Horizons samples (6-hourly; finer near events) under the bound "event" (beta, `docs/fit-reports/audit-bounds.md` §4): every leg is at 1.00 of the bound or less.

- **Kicks:** 196 burns flown as instantaneous delta-v in `physical.thrust.kicks` (149 MOC-listed momentum dumps, 43 unlisted steps, 4 published manoeuvres), each fitted to Horizons within a quarter of the bound (worst 249.5 km against 250). Total 39.4 m/s; A1 fits as 11.709 m/s (published 11.7). 40 burns keep fix brackets: A2+ (46 m/s over 40 minutes), engineering burn 2, A4+, and dumps whose kick misses by more than the tolerance. 12 listed dumps show no step against the coast. Times come from the MOC list (85, plus 5 by day), the published day (4) or the residuals (102). No mass step at kicks: no STEREO Isp is published (mass test below: undetectable anyway).
- **Light pressure and mass** (`physical`): sphere, cr 1.3, area 7.0 m^2 (estimate, flagged), 588 kg; the arc fit below is the evidence.
- The old file had 26 Lambert legs and a fixed end 2027-02-25; the staged two-body version of 2026-12-20 had 235 fixes.
- **Parity:** v1 is frozen on its snapshot and can't draw coast legs; `check_v2_parity.py` reports STEREO-A's differences instead of failing them, and its 137,288 km allowance is gone. Colours are allotted from spans, so STEREO-A, STEREO-B and BepiColombo swap colours in v2.

### Event points (`events.json`; Horizons revised 2026-12-08)

| Encounter | Closest approach | Distance | Published | Relative speed |
|---|---|---|---|---|
| Moon | 2006-12-15 21:28:02 UTC (21:29:06 TDB) | 7,358.3 km from centre (5,620.9 km altitude) | APL: about 7,340 km "above the surface"; STEREO Science Center swing-by table 21:28 | 1.49 km/s |

The old file gave 5,622 km altitude; Horizons agrees (5,621). APL's 7,340 km matches the distance from the centre, so its "above the surface" is probably loose. The Moon's sphere of influence about Earth (Laplace, 62,000-70,000 km) is crossed 2006-12-15 03:39:38 and 12-16 15:05:04 UTC (v-infinity 1.02 km/s in and out). The 1% gravity sphere (Moon's pull against Earth's) is crossed repeatedly during the phasing orbits (2006-11-13 to 2007-01-26); the fix list uses the last pair, 12-13 09:44:47 in and 12-26 06:22:36 out. Each time has a craft fix (`events.json` has the craft and Moon states).

**Earth-side return 2023:** not an encounter. Heliocentric longitude equals Earth's on 2023-08-12 10:27 UTC (NASA: crosses the Sun-Earth line 12 August); closest to Earth 0.0554 AU (8.29 million km) on 2023-08-16/17, far outside Earth's 910,000 km sphere of influence and its 2.5 million km 1% sphere. Fixes sit at both times as `encounter` points. **Far side of the Sun:** longitude 180 degrees from Earth's 2015-05-19 06:13 UTC; farthest from Earth 1.98 AU on 2015-07-05. Fixes at both. (The 2015 radio blackout itself is not sourced.)

### Earth and the Moon (2026-12-21/22; `docs/fit-reports/earth-moon-coasts.md`)

The first coast placement left 20 provisional fixes in the 2006-07 phasing loops, missing by up to 335,000 km. The cause was the force model: coast legs had Earth and the Moon as one point at the engine's analytic barycentre (3,200-5,900 km from Horizons'). An Earth zone of fixes (639 fixes, 0 provisional) was turned down as a stopgap (user: fix the physics first). Engine 0.23.0 puts Earth and the Moon apart (Moon from Meeus ch. 47, 15.6 km worst) with Horizons' barycentre near Earth (`ephemeris.emb`), and 0.24.0 draws Earth's centre from the same Moon. The loops' published manoeuvres are in the plan (`burnsAt`). The Moon zone went (user, 2026-12-22: add fixes where coasts near a body miss, revisit the physics if there are too many), and S1+ (11.065 m/s in the reports) is left out because the Horizons trajectory shows no step that day. Result: 161 fixes, 0 provisional, unchanged from engine 0.23 to 0.24.

### Burns, and what the breaks are

The arc fit finds **no burns** after the Moon swing-by. The 18 breaks it calls "burn" are all 0.17-0.42 m/s steps 15 months apart that sit where a smooth residual reaches the bound. The cause, from daily residual accelerations (`scratch/resid_acc.py`: one-day n-body propagation from each Horizons state, true minus model velocity) and from the writer's burn detector on 6-hourly states:

- **Momentum unloads (now sourced).** `pull_horizons.py` finds **211 impulsive steps of 0.056 m/s or more** (`unloads.json`), 5-16 a year, at a 40-48 day spacing. The mission's own weekly MOC status reports (1,139 PDFs, `sources/pdfs/stereo-moc-status/`) list **190 Ahead momentum dumps with date, time and estimated delta V** (`dumps.json`; delta V 0.025-0.127 m/s, median 0.081, stated for 175; mean 0.079): the first outside a manoeuvre on 2006-12-13 (DOY 347), the 142nd on 2021-11-23 (the project's own count, SWG 2022-01-18), the 190th on 2026-11-20. 163 of the 190 coincide within 2 days with a Horizons step; where both give a delta V they agree (median ratio 1.02). So the steps are the dumps; they are known, not calculated. NASA's booklet says why: sunlight "slowly spins up the reaction wheels" and thrusters fire to desaturate them. Direction nearly constant: mostly sunward (radial -60 mm/s, tangential -12 mm/s per step in 2009).
- Larger steps stay unexplained: 2013-10-25 (0.92 m/s), 2014-04-30 (0.55), 2015-07-14 (1.57), 2015-07-30 (1.78, both after the 2015 far-side stretch, within a week of the 2015-07-23 segment seam), 2017-08-03 (0.66). Checked against the MOC reports: 2014-04-30 and 2017-08-03 fall on dumps #67 (0.087 m/s) and #101 (0.090 m/s) but the Horizons step is 6-7 times larger (the 2014-04-30 sample is also one of the glitches); 2013-10-25 and the two July 2015 steps (the week the craft left the 3-month solar conjunction, 2015-07-23 segment seam) have no matching MOC entry (the reports for those weeks list only a gyro-parameter load and HGA side-lobe operations). Still unexplained; no manoeuvre is announced anywhere in the reports after 2006-11-17.
- Early phasing: 9- and 8-day arcs (2006-10-27..11-14) do not fit n-body daily (Earth orbits); launch to the swing-by is drawn by fixes only. The arc fit's early "burns" (5.1, 48.3, 12.3 m/s) are phasing-orbit perigee passes, not manoeuvres.
- **Velocity glitches (fresh check 2026-12-20): all still there.** Horizons -234, revision of 2026-12-08, daily Sun-centred vectors 2006-10-27..2027-03-30 (`scratch/fresh_daily.txt`), test: served velocity minus the 5-point central difference of the served positions (median 0.0001 m/s on ordinary days). **88 of the 89 listed epochs are isolated spikes (0.4 to 2,455 m/s); the 89th, 2016-10-11 (1.2 m/s), now looks like an ordinary step** (neighbour almost as large) and is left out of the email. Each lasts minutes: 1-minute samples around 2012-12-06 00:00 TDB show vz 0.077, 0.103, 0.117, 0.110, 0.072, -0.071, -0.232 km/s (true about 0.0653); 6-hourly samples around 2015-07-15 show vz 1.297 km/s against about -0.009. **69 of the 88 fall on the calendar day of a MOC-listed momentum dump and 4 more within a day** (chance would be 3%), so the glitch is tied to how the unload steps sit in the trajectory file. Error report drafted, not sent: `contacts/stereo_a-horizons/` (glitches.csv 440 rows, email.md, contacts.md). The fixes (UTC 6-hourly) do not land on these nodes.

### Arc fit (W1) with and without solar radiation pressure

`tools/arc_fit.py` 2006-10-26 to 2027-03-31, bound 1e-5 r, daily samples. Numbers below are for arcs over 100 days (17 of 21-22).

| Run | Arcs | Median arc | Median rms | Worst rms | Breaks |
|---|---|---|---|---|---|
| no SRP | 22 | 463 d | 685 km | 800 km | 21 |
| SRP, fitted beta per arc (primary) | 21 | 464 d | 475 km | 598 km | 20 (18 "burn", 2 "missing physics") |
| SRP, **fixed spec beta** 1.21e-5 (area form) | 22 | 455 d | 463 km | 511 km | 21 |

- SRP cuts the median rms by 30% but barely changes the arc count: it removes the radial error, while the **along-track error does not change**. Split along / radial / out-of-plane on four 450-day windows (rms km, SRP vs none): 2008 radial 330 vs 589, along 366 vs 362, out-of-plane 38 vs 35; 2018 radial 241 vs 562, along 253 vs 289, out 116 vs 112; 2023 radial 232 vs 547, along 235 vs 257, out 27 vs 27; 2025-26 radial 329 vs 562, along 383 vs 380, out 51 vs 45. So the refinement changes the radial direction only; the arc length is set by the along-track drift the unloads cause.
- Fitted beta over arcs of 100 days or more: median 1.09e-5, range 0.91-1.51e-5 (the 2021-12 to 2023-02 arc is the high one, 1.51e-5).
- **Spec beta** from the engine's area form `srp: {cr, areaM2, massKg}` (beta = 7.65e-4 kg/m^2 x cr x A/m): cr 1.3 (assumed), A 7.0 m^2, m 588 kg gives **1.185e-5** (1.212e-5 with the earlier 575 kg), 9% above the median fit and inside its range; the fits below were run at 575 kg, and a re-run at 589 kg (`scratch/mass_test.py`, first step) gives median rms 460 km, the same. Mass: 547 kg dry, 610 kg wet (NASA booklet; NSSDCA and Horizons say 620); propellant is now sourced (see Mass loss below): mass is **588 kg** (547 + 40.84 kg usable by PVT, 2016-06-15), not the 575 first used. **The area is an estimate**: no published array area was found (the NASA booklet and eoPortal give dimensions and power only); 7.0 m^2 is the 1.1 x 1.2 m Sun-facing bus face plus two 2.6 x 1.1 m wings from the booklet's 6.5 m deployed width. A published value may be in Driesman et al., "The STEREO Observatory", Space Science Reviews 136, 17-44 (doi 10.1007/s11214-007-9286-z; Crossref-verified, paywalled, not read; the earlier draft wrongly called it a power-system paper).
- **Verdict:** the area form holds up. A beta fixed from it fits as well as one fitted per arc (463 vs 475 km median), so `physical` records cr 1.3, area 7.0 m^2 and mass 588 kg as the model, with the fitted betas per arc as evidence, and flags area and cr as unsourced. The arc count stays 22 with or without the fit, so SRP matters here for the radial error but not for how long an arc holds.
- The 2015 far-side stretch: a 70-day arc (2015-05-05 to 07-14) fits to **under 0.5 km**, then a 47-day arc with beta 3.6e-5.

### Mass loss: can the fit see it?

**Sources.** Specific impulse: no STEREO figure is published in anything found; the generic hydrazine 1-N-class range is 200-235 s (NASA small-spacecraft state-of-the-art report), 220 s used. Thrusters: twelve 4.4 N hydrazine, Aerojet (booklet). Masses: 547 kg dry, 610 kg wet (booklet; 620 per NSSDCA/Horizons header). **Published propellant remaining** (usable, measured by PVT, SWG 2022-01-18): 40.84 +/- 0.44 kg on 2016-06-15 and 38.43 +/- 0.46 kg on 2021-11-24, "burn rate ~0.3 kg/year". Early manoeuvres (MOC reports): A1 11.7 m/s (2006-10-30), A2+ 46 m/s (2006-11-14), P2 (2006-11-17, delta V not stated); with Isp 220 they used about 3.3 + 12.8 kg, and 610 kg wet less 547 dry leaves 63 kg, which together with the dumps leaves about the 40.8 kg measured in 2016 (620 kg would leave 10 kg unexplained: the booklet figure fits).

**Per-dump propellant.** The net rocket-equation cost of a dump of delta V at m = 589 kg and Isp 220 s is 0.273 kg per m/s. The PVT drop of 2.41 +/- 0.63 kg between the two readings spans 57 dumps with 4.88 m/s of reported delta V, i.e. **0.49 kg per m/s (0.042 kg per dump), 1.8 times the net figure (range 1.3-2.3)**: the couple factor, as expected for thrusters fired in pairs. All 190 dumps then use about 7.5 kg (range 5.5-9.5), so the craft was about 588 kg through 2016 and about 585 kg now. The staged file carried each dump's epoch, delta V and resulting delta m as `forces.unloads`; the data file flies the dumps as fitted kicks instead (decision 2 below), and the per-dump delta m stays here (empirical rate; replace by a published per-dump figure if one appears).

**Test** (`scratch/mass_test.py`, imports `tools/arc_fit.py`; results `scratch/mass_test_moc_k*.json`): for the 16 arcs over 100 days, propagate the fitted state with constant mass and with beta rising at every dump, and remove the part a refit of state and beta could absorb. With the calibrated loss (0.3-0.7 kg per arc, 0.05-0.11% of the mass) the two models differ by 7-15 km before the refit (the first arc, through the lunar swing-by, 520 km: the flyby amplifies it) and by **at most 3.1 km (rms 0.3-1.1 km) after it**, against arc misfits of 330-510 km rms and the 1,500 km bound. The change in rms is between -1.0 and +0.7 km. **Below what the data can detect**: stepping the mass does not make arcs fit better or run longer (their ends would move by under a day). At ten times the calibrated loss the leftover is 29 km max (10 km rms), still 2-3% of the misfit. The per-arc fitted beta rises 1.0 +/- 0.5 %/yr, ten times what mass loss gives (0.07 %/yr), so that trend is something else (cr, attitude, solar flux, model error), and a constant mass is the right model. The mass is still worth recording for the audit: it moves the spec beta by 2%, not the fit.

### Goal check

The drawn path stays within the bound "event" of Horizons at every sample, with coasts doing most of the work (121 of 161 legs) and no provisional fixes. `check_provisional_fixes.py`: none in `data/flights`.

## Narrative: what changed

`significance` and `statusNote` removed (text under `history.replaced-2026-12-20`). New fields, each fact once: `summary`, `goals`, `route`, `findings[]`, `surprises[]`, `modelNote`, `milestones[]` (2), `chapters[]` (5), `story`. Old `statusNote` described "Lambert legs between real positions about every 11 months" and a 5,622 km altitude: both superseded (235 fixes; altitude confirmed). The old `significance` claim that STEREO "directly imaged the entire Sun-to-Earth journey of a CME for the first time" is replaced by NASA's wording of the same firsts, undated. `route` says period 347-351 days and semi-major axis near 0.97 AU (from the fits: 0.966 AU early, 0.974 AU in 2023; the old file's 347 days).

## Sources consulted

All in `sources[]` of the flight file with a `tier` (navigation > primary > secondary), `read` and an archive in `sources/pdfs/` (git-ignored). Navigation: Horizons -234. Primary, **read**: NSSDCA 2006-047A; NASA Science STEREO page (updated 2026-12-17); APL releases 2006-10-25 (launch) and 2007-01-23 (Moon); NASA HQ release 06-340; NASA launch status report (pad 17-B, window); STEREO Science Center orbit summary; NASA Goddard 2023 and 2016 pages; GSFC STEREO-B status page; NASA STEREO booklet; STEREO SWG status 2022-01-18; 1,139 weekly MOC status reports; NASA small-spacecraft propulsion report (Isp range); Liu et al. 2014 (full text); Baker et al. 2013 (abstract through the NASA NTRS record: Wiley refused automated access). Secondary: eoPortal (cross-check only). Not read, Crossref-verified only: Kaiser et al. 2008 (no claim rests on it) and Driesman et al. 2008. **Wikipedia is no longer cited.** DOIs checked against Crossref 2026-12-20: 10.1007/s11214-007-9277-0, 10.1002/swe.20097, 10.1038/ncomms4481, 10.1007/s11214-007-9286-z.

### Citation errors found and fixed (2026-12-20)

| Item | Was | Now |
|---|---|---|
| Launch pad and time | Wikipedia via a search summary | APL and NASA releases read, SSC orbit summary; pad 17-B from APL and NASA's status report |
| 2012 storm date, "Earth missed" | from memory | eruption 23 July 2012, at STEREO-A about 19 h later (Liu, Baker); source faced away from Earth (STEREO-A 121 deg west of Earth; "directed away from Earth"); chapter window and finding rewritten |
| STEREO-B 2016 | search summary; said "six later attempts 27 Sep-9 Oct 2016 failed" (that came from Wikipedia, not NASA) | NASA pages read: contact 21 Aug 2016 18:27 EDT, silent since 23 Sep 2016, recovery ended with the last support on 17 Oct 2018; "same test went well on STEREO-A" removed (no source); the story's "one day" in August 2016 corrected to about a month |
| Driesman et al. | called a "power-system paper" | "The STEREO Observatory", SSR 136, 17-44 (Crossref); not read |
| Kaiser et al. 2008 | cited for the "firsts" without being read | removed from that finding; kept as unread background |
| SRP mass | 575 kg guess | 588 kg from published masses and PVT propellant |
| APL Moon release title | taken from the URL | page read, title and quote confirmed |
| Horizons header launch time | noted as hard to reconcile | outside the NASA launch window: reported as an error |
| NSSDCA text | says STEREO A "trails" Earth | wrong (A leads); not used; belongs in `docs/wikipedia-errors.md`-style outreach, not done here |

## Still unverified, with reasons

- Launch second and launch provider: the user ruled minute precision enough; the provider is not stated in the pages read.
- Solar array area and cr (assumed): no published value found; Driesman et al. 2008 may have it but is paywalled. Marked estimate in `physical.srp`.
- Specific impulse: only the generic hydrazine range (200-235 s) is published; the empirical per-dump propellant rate does not depend on it.
- P2 manoeuvre delta V (not stated in the MOC reports); the 15 dumps whose delta V is not stated (mean used, marked `calculated`).
- Unload cadence outliers: the Horizons steps of 2013-10-25 and 2015-07-14/30 have no MOC entry; the steps on 2014-04-30 and 2017-08-03 are 6-7 times the MOC dump delta V.
- Whether the Baker et al. full text agrees with its abstract on the eruption time (the Wiley text could not be fetched; the NTRS abstract and Liu et al. agree on 23 July 2012 and the 19 h transit).
- The 2015 communication blackout is not tied to a source beyond the MOC remark that the craft "exited the 3 month long solar conjunction" in July 2015 (roughly April to July 2015).
- Period and semi-major axis: our own fits; the booklet gives about 347 days.
- The first 3D and Sun-to-Earth firsts carry no date on NASA's page (finding keeps `date: null`).
- Contact at the STEREO mission for the glitch report: the SSC site did not respond; only JPL contacts are confirmed (`contacts.md`).

## Decisions for the maintainer

Answered on the way: the Earth zone (turned down), the Moon zone (dropped), S1+ (left out), the published manoeuvres that keep fixes (kept), the bound "event" (adopted as a beta). Answered by the user 2026-12-22 (all three below accepted):

1. **Area 7.0 m^2 and cr 1.3** (estimate, flagged): accepted by the user (2026-12-22) as long as it fits the physics. It does. `tools/srp_fit.py` (committed tools, 2026-12-22) on the 16 coasting arcs of 100 days or more up to the fit-through date: with 7.0 m^2, all 16 arcs pass arc_fit's rule (rms over arcs 455.7 km). One area fitted to all arcs is 6.33 m^2, rms 452.3 km, under 1% better. Still worth replacing with a published array area if one turns up (Driesman et al. 2008, paywalled). Run: `staging/srp_plates/stereo_a-law-area.{json,log}`.
2. **The momentum unloads:** the staged `forces.unloads` (190 rows with a calculated delta m) is left out. The dumps are now `physical.thrust.kicks`, fitted to Horizons and cited to the MOC list. The per-dump propellant estimate stays in this record (mass test: below what the data can detect).
3. **`findings[0]` has no date** (NASA gives none): kept as `date: null` with its note; the schema check accepts it.
