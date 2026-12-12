# Horizons fit report: Cassini-Huygens (`cassini`)

Written 2026-12-12 with the first schema-2 pull (`tools/pull_horizons.py cassini --part all --write`, at commit 54acfa3, engine 0.6.1; docs/v2-port-plan.md H2'). The flight file's `calculated` block has the per-fix and per-leg numbers; this page summarises them.

## What was refitted

- **Cruise, 1997-10-15 09:28 to 2004-03-12 18:00 UTC (heliocentric).** 185 Horizons fixes (target -82, `@10`, UTC), 184 fix-to-fix Lambert legs plus the launch leg. They replace the old 8 Lambert and 4 gravity-assist legs. Why each fix is there: drift 146, burn 18, flyby 13, kernel seam 6, launch 1, end 1. Every leg meets the §7.1 bounds when checked in the engine against 18,077 Horizons states (relPos 1e-5·r, timing 60 s, relVel 1e-3; speed not scored inside planet zones, at burns or at launch). Largest leg error 7,800 km (near Jupiter, r ≈ 5.3 AU).
- **Saturn approach, 2004-03-12 18:00 to 2004-07-01 00:00 UTC (Saturn-centred).** The engine's Lambert can't solve very short, strongly hyperbolic heliocentric arcs near Saturn, so the path switches to Saturn-centred legs at the edge of Saturn's sphere of influence (~0.36 AU). 23 fixes (`@699`, km, km/s), 0 legs over a bound on a 1 h grid (2,864 states). Largest leg error 488 km at r ≈ 49 million km.
- **Huygens, 2004-12-25 02:00 to 2005-01-14 09:04 UTC.** 14 Saturn-centred fixes and 6 Titan-centred fixes (target -150, within 60,000 km of Titan), on `craft[huygens].path`. Measured in the engine against Horizons: the Saturn-centred part is within 36 km (1.0e-5·r). The Titan-centred part is exact relative to the engine's Titan, which is about 240 km from Horizons' Titan, so in Saturn's frame it is 242 km off and has a 233 km seam where the frames change.
  - Horizons labels -150 as the **predicted** descent trajectory (ESA/JPL, valid as of 2005-01-06), so these fixes are `kind: "predicted"`.
  - From the last fix (09:04, near the entry interface) to the landing at 11:38:11 the probe is shown as a straight blend in Titan's frame (flagged `estimate`). After that it sits at the landing site, 10.573°S 192.335°W.

## Flybys, from Horizons (closest approach, refined between samples)

| Flyby | UTC | From centre | Altitude | Published |
|---|---|---|---|---|
| Venus 1 | 1998-04-26 13:44:41 | 6,336.2 km | 284.4 km | 284 km (PDS cruise MAPS) |
| Venus 2 | 1999-06-24 20:29:55 | 6,654.4 km | 602.6 km | 603 km, 20:30 UT (PDS); old file said 623 km |
| Earth | 1999-08-18 03:28:25 | 7,549.8 km | 1,178.8 km | 1,186 km, 03:28 UT (PDS); old file said 1,171 km |
| Jupiter | 2000-12-30 10:04:22 | 9,794,460 km | — | 9.7 million km (PDS) |

## Burns found in Horizons' own track

These are the velocity left over after two-body propagation between consecutive states (10-minute grid around each). Impulsive steps of 1 m/s or more are fixes, `why: "burn"`.

| UTC | Δv | Note |
|---|---|---|
| 1997-11-09 20:00 | 2.8 m/s | |
| **1998-12-03 06:00–07:30** | **450.2 m/s** | Deep Space Maneuver |
| 1999-02-04 20:00 | 11.6 m/s | |
| 1999-07-19 16:00 | 5.0 m/s | |
| 1999-08-02 21:30 | 36.3 m/s | |
| 1999-08-11 15:30 | 12.3 m/s | |
| 1999-08-31 16:00 | 6.7 m/s | |
| 2000-06-14 12:00–18:00 | 0.6 m/s | |
| 2002-04-03 18:00–24:00 | 0.9 m/s | |
| 2003-05-01 20:00 | 1.4 m/s | |
| 2003-10-01 18:00 | 2.0 m/s | |
| 2004-05-27 22:20 | 34.6 m/s | approach (Saturn-centred part) |

- The residual floor is 15 mm/s, so the threshold is 0.30 m/s. The approach is measured on a 1 h grid: floor 155 mm/s, threshold 3.1 m/s.
- These are not manoeuvres:
  - a 43.5 m/s step at the 1999-07-06 kernel seam;
  - slow changes across the edges of the Jupiter zone (2000-09/10 and 2001-03/04).

## Horizons defects (source as received, not corrected)

- **Kernel seams:** 1998-05-28, 1999-07-06, 1999-08-19, 2001-03-07, 2002-04-11, 2003-01-01, 2004-05-01 and 2004-07-01. Each is a fix.
- At **2004-05-01 12:00** the two kernels disagree by about 2,800 km in position. The one-hour leg across it (approach leg 189) shows 2,793 km in `check_horizons.py`.
- At 1999-07-06 there is a 43.5 m/s velocity step.

## Engine planet model vs Horizons

The planet-centred legs are exact in the planet's frame. The analytic planet itself is off:

| Body | When | Error |
|---|---|---|
| Saturn | 2004-06 | 3.24 million km |
| Jupiter | 2000-12 | 0.87 million km |
| Venus | 1998 | 3,700–3,850 km |
| Venus | 1999 | 5,400–5,570 km |
| Earth | 1999-08 | 9,400–10,200 km |
| Earth | launch | 4,400–4,950 km |
| Titan | 2005-01 | about 240 km from Horizons' Titan, in Saturn's frame |

Effects:
- The heliocentric-to-Saturn handover on 2004-03-12 shows the Saturn error as a seam in the Solar System view.
- In system views the craft can pass inside the drawn Venus or Earth. PL1 (branch v2/planets) addresses the planets.

## Saturn tour (2004-07-01 to 2017-09-15): measured, not refitted

- **Measured:** 115,786 hourly Horizons states (`@699`, UTC). The tour legs (built 2026-11-19, relPos rounded to 0.1 km) have:
  - median error 144 km and max 59,976 km (leg 217, 2004-08-18);
  - median relative error 7.1e-5.
  - 93% of samples break the position/timing bounds, and only 56 of 1,999 legs meet them.
- **What a refit would cost:** 547 fixes for 2005 alone, against 133 legs today. That is roughly 7,000 fixes over 13 years, well over the 300 KB limit, so the refit is **stopped for a decision**.
