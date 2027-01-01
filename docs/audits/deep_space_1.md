# Audit record: Deep Space 1 (`deep_space_1`)

| | |
|---|---|
| Audit date | 2026-12-25 |
| Text checked | 2026-12-25 |
| Engine checked against | 0.36.0 (`engine/VERSION`) |
| Tools | `tools/horizons_data_check.py`, `tools/thrust_fit.py`, `tools/thrust_model.py`, `tools/thrust_refit.py`, `tools/fit_small_body_fixes.py`, `tools/pull_horizons.py` |
| Record | The navigation team's radio solutions (NAIF, the file Horizons serves as -30), 1998-10-24 to 2001-12-18; tracking ends 2001-12-15 |
| Data check | `data/horizons-check/deep_space_1/`: 27 jumps between solutions, up to 44,250 km |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 35.7 | 38.8 |
| Leaves, after liftoff | 46.2 to 49.7 (second stage 46.2 to 47.1, third stage 48.6 to 49.7) | 48.8 |

- **Source:** planned times, NASA launch press kit of October 1998, pp. 14 and 15, https://www.jpl.nasa.gov/news/press_kits/ds1launch.pdf. Separation at 53.4, which matches the 13:01 UTC that NSSDCA gives for the third-stage burn.
- **Result:** The same kind of launch; our instant falls inside the last burn.

## Path

**Placed again 2026-12-31** (engine 0.42.2; the live file), looking for a push before adding a midway fix (`tools/unknown_force.py`). 47 fixes, 25 coasts; 6 of the fixes are midway ones (there were 54, with 13). The 47 are the same points as before.

- **Every leg is inside the bound** (60 s along the path, 1,000 km to the side). The worst are at 1.00 of it, just after launch; the worst coast is at 0.92.
- **Most of the fixes sit on jumps.** No burn is flown across one.
- **Eight months without the engine, now one push** (4 November 1999 to 15 June 2000). Something steady pushed the craft by 7.5e-7 m/s² (7.46e-7 to 7.55e-7), 14.6 m/s in all. It points away from the Sun and turns with the line to Earth. With it, the coast misses by 898 km (0.79 of the bound), was 24,650; seven midway fixes are gone. 99% of it is in the record's own speed.
  - **The cause is not known.** It is about five times what sunlight gives. Our best guess is the small thrusters: the craft had lost its star tracker and held its direction with them, and no source gives the size of their pushes.
  - **A burn that never was is gone.** The 5.8 m/s kick of 1999-11-04 was the step of the 610 km jump in the record a day earlier (5.75 m/s). It had hidden this push.
- **Braille and Borrelly** have 4 fixes each, at most 331 and 697 km off, and exact at the flyby.

## Forces

- **Ion engine:** 162 stretches of thrust and 27 short burns, fitted inside each solution, each stretch within 0.18 of the bound. The most is 73 mN; the engine could give 92.
- **Speed given and xenon used, ours and published:**

| Up to | Ours | Published |
|---|---|---|
| End of July 1999 | 712 m/s | 699.6 m/s, 11.4 kg |
| 20 October 1999 | 1.23 km/s, 19.9 kg | 1.32 km/s, 21.6 kg |
| 1 September 2001 | 3.67 km/s, 61.0 kg | 3.8 km/s, 63.5 kg |
| 18 December 2001 | 4.23 km/s, 70.0 kg | 4.3 km/s, 90% of 81.5 kg |

  Ours is a few percent low. Part of that is the thrust inside the jumps, which we don't fill in: the one of 1 to 6 September 1999 alone hides five days under thrust.
- **8 to 18 July 2000 holds a push the engine could not have made, and the next solution drops it.** The record has about 117 mN. The part in the plane of the orbit is a steady 40 mN, the level flown right after. The rest is all sideways: 21 m/s a day to the north until the evening of 11 July, then as much to the south.
  - **The path after 18 July doesn't follow from it.** Carried on with the whole push, the path misses the next solution by 9,036 km and 60.7 m/s sideways. With the sideways part left out from 8 July, it misses by 6,268 km and 3.9 m/s. Along the plane both agree with it to about 1 m/s and 1,100 km. So the sideways push is an error of that solution, not thrust.
  - **It starts earlier.** From 29 June to 5 July the record has 55 mN: again 40 in the plane, and 7 m/s a day to the south. At the level flown in the following weeks (about 41 mN in all) most of that can't be real either. But without any of it the next solution is missed by 39 m/s, so some push to the south did happen; about 10 mN over the whole time would do, and the engine could give that.
  - **Probable cause:** the sideways direction was at right angles to the line to Earth (within 0.1 degrees), where radio tracking measures no motion directly. And from 28 June the craft thrust with its antenna away from Earth, with contact about once a week for 6 to 8 hours (JPL's mission logs of 4 July and 8 August 2000). The sideways push changes sign at those contacts: 5, 11, and 18 July. The logs mention no navigation problem. They do say the craft once lost its star for about two days and took several to recover, with no date given.
  - **What we fly:** the 40 mN in the plane; five fixes follow the record's sideways swing. No unknown push is put there: while the engine runs, one can't be told from an error in the thrust or in the record (2026-12-31). The days from 29 June to 5 July are within the engine's range, so they are flown as recorded.
- **Specific impulse:** 2,960 s to October 1999 and 2,550 s after June 2000, from the published xenon and speed. The engine's own range was 1,975 to 3,180 s.
- **Mass:** 486.3 kg at launch, about 389 at the end. Hydrazine is run in straight lines between its published amounts (31.1 kg at launch, 16 at the end of January 2000, 9 at the end of September 2000); the last 4 kg are our guess.
- **Sunlight** (reflectivity factor 1.3): 17 m². The two wings make 14.5 (eight panels of 160 by 113 cm, NSSDCA); the rest is our estimate for the body. The record can't test it, since the small thrusters hide it.

## Events

| | Our track | Published |
|---|---|---|
| Braille (UTC) | 1999-07-29 04:45:34 | 04:46 (NASA) |
| Distance | 102 km from today's orbit of Braille; 28.4 km in the optical file | 28.3 ± 1.5 km (Rayman and Varghese 2001); 26 km (NASA, NSSDCA) |
| Borrelly (UTC) | 2001-09-22 22:29:31 | 22:29:33 (NASA) |
| Distance | 2,185 km; 2,171.4 km in the optical file | 2,171 km (NASA) |

- The path is the radio one. The distances shown in the app come from the optical files, which were measured against the bodies.
- **Borrelly's place comes from the optical file.** JPL's present orbit of it is fitted to 2014 to 2025 and is 230,000 km out in 2001; the older one is 37,000 km out.
- **Borrelly's own gas pushes it,** and the optical file holds that push: it fits the standard comet law with constant terms (A1 6.82e-9 and A2 -1.26e-9 AU a day squared), in the same direction as JPL's present ones and about twice as strong. Since engine 0.37.0 the comet is flown with it, so it is shown from the Braille flyby on, within 831 km of the mission's own path (0.37 of our limit for bodies). Without the push that limit is passed on 14 January 2001. `tools/check_body_data.py` counts it too: the comet's 60-day steps miss by 818 km without it and by 2 with it.
- A last correction before Braille, on 1999-07-28 at 22:25, is not in the radio path.

## Text

- The old text gave "roughly 26 km" at Braille; the team's own paper gives 28.3.
- Sources: five papers and reports by the mission's team, NASA, NSSDCA, and JPL's mission logs, read 2026-12-25. The papers on Braille and Borrelly's surfaces were read as abstracts only.
- Hours of engine operation differ between pages (16,265 at NASA Science, 16,246 at NASA Glenn), so the text gives none.

## Not done

- Images of Braille and Borrelly, and instruments.
