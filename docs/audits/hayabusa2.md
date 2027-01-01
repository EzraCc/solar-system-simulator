# Audit record: Hayabusa2 (`hayabusa2`)

| | |
|---|---|
| Audit date | 2026-12-24 |
| Text checked | 2026-12-24 |
| Engine checked against | 0.36.0 (`engine/VERSION`) |
| Tools | `tools/horizons_data_check.py`, `tools/thrust_fit.py`, `tools/thrust_model.py`, `tools/thrust_refit.py`, `tools/fit_small_body_fixes.py`, `tools/pull_horizons.py`, `tools/fit_planet_fixes.py` |
| Record | JAXA's reconstructed path (NAIF), 2014-12-03 to 2023-09-05; Horizons (-37) for a day at the 2020 Earth pass and after September 2023 |
| Data check | `data/horizons-check/hayabusa2/`: Horizons' own path is up to 895,000 km from JAXA's |

## Launch

It circled Earth first, then burned again to leave. Ours leaves in one instant, so the published burn is given from start to end (`tools/launch_report.py`). Checked 2026-12-27, and again 2026-12-31 on engine 0.43.0, which works the moment of leaving back from the path.

| Minutes | Published | Ours |
|---|---|---|
| Wait in parking orbit | 88.1 | 91.7 |
| Leaves, after liftoff | 99.4 to 103.5 | 101.7 |

- **Source:** as flown, quick review by Mitsubishi Heavy Industries, https://www.mhi.com/notice/pdf/notice_20141203.pdf. Separation at 107.4.
- **Result:** The same kind of launch: the long wait is real, a whole turn. Our instant falls in the middle of the burn.

## Path

169 fixes, 75 coasts, 1 midway fix (2022-11-23). 46 of the fixes are from JAXA's path, up to 5 September 2023.

- **Every leg is inside the bound** (60 s along the path, 1,000 km to the side). The worst are at 1.00 of it, just after launch; the worst coast is at 0.99.
- **From December 2015 to Ryugu is two coasts** under ion thrust, two and a half years, broken once in February 2018.
- **After September 2023 most fixes sit on breaks.** Horizons joins solutions of about a week each, and they disagree by up to 6,689 km. No burn is flown across a break.
- **Ryugu:** the craft follows the asteroid while it is there. The three days before arrival and after departure are plain connecting curves. Ryugu has 11 fixes from JAXA's own files, at most 1,480 km off (0.84 of the bound). It is shown from Earth's flyby in December 2015 to the capsule's return in December 2020, and Torifune from then to March 2027 (engine 0.39.1).
- **Torifune:** new in the engine (0.36.0), with 4 fixes, at most 324 km off. It is exact at the flyby.
- **Earth:** its waypoints already covered both flybys. Refitting changed none.

## Found on the way

- **The placement tool counted pushes twice.** It fitted 14 small steps on top of thrust that had already been fitted from one end of the stretch to the other. The coast from 2015 to 2018 then missed by 18,020 km (9.2 times the bound); without the extra steps it misses by 4,468 km (3.1), which one break fixes. The thrust fit now records its stretches (`physical.thrust.refitted`), and nothing is added inside them.
- **The same tool stopped after a set number of passes without saying that legs were still over the bound.** It now says so.
- **`tools/check_v2_planet_states.py` flew split paths without their thrust,** a path the app never draws. It now takes the thrust as the app's loader does.
- **The data check's result depended on what else had been fetched.** A row asked for later, within a minute of the hourly table's, pushed that one out. Fixed; the committed flags come out unchanged.

## Forces

- **Ion engines:** 197 stretches of thrust and 49 short burns. The most is 33 mN; JAXA gives 28 at most. Our stretches trade length against level, so a few come out high.
- **Size of the pushes, ours and JAXA's (m/s):** March 2015 45.1 and 44; May 3.9 and 4; June 11.1 and 11; September 1.3 and 1.3; spring 2016 about 130 and 127; 2018 about 388 and 393.
- **Four unlisted pushes** on 2021-02-09, 02-15, 02-23, and 03-16 (0.35 to 0.57 m/s) looked like joins between weekly solutions. They are not: in JAXA's hourly rows each is a steady push for about three hours, 0.175 m/s an hour or about 25 mN, the level of the ion engines. They are flown as short burns.
- **Thrust from mid-August to 15 September 2026 is probably not real.** JAXA says ion engine B failed in mid-August, and its supply was found broken in late August. Horizons' weekly solutions run a few days ahead, so they seem to hold the planned push: the path jumps by 1,920 to 3,567 km at handovers from 12 August to 9 September, and on 16 September by 2,202 km, with 6.2 m/s taken back off the speed along the path. We follow Horizons there, inside the bound, until JAXA's own path is out. The restart matches: JAXA gives 9 July, our fit 2026-07-09 02:41.
- **Xenon:** 23.7 kg to Ryugu (JAXA: 24), and 5.9 on the way home (7).
- **Sunlight** (reflectivity factor 1.3): 12 m². The record alone gives 14.9 at 0.95 AU, 12.1 at 1.15, and 8.9 at 1.4.
- **Mass:** 609 kg at launch. About 543 at departure from Ryugu and 520 after the Earth return, both worked back from the published xenon and speed left; about 2% uncertain. We found no published mass for the capsule and assumed 16 kg.

## Events

| | Our track | Published |
|---|---|---|
| Earth, 2015 (UTC) | 12-03 10:08:10, 3,090 km up, 10.27 km/s (JAXA's path) | |
| Arrival at Ryugu | 21.1 km from it | 2018-06-27 00:35, 20.7 km up (JAXA) |
| Departure from Ryugu | | 2019-11-13 01:00 (JAXA) |
| TCM-3 | 2020-11-26 06:58, 1.19 m/s | 2020-11-26, about 1.2 m/s (JAXA briefing) |
| TCM-5, off the capsule's path | 2020-12-05 06:58, 12.2 m/s as one burn | 07:30 to 08:30, three burns (JAXA); 12 m/s (Saiki 2023) |
| Earth, 2020 (UTC) | 12-05 17:32, 341 km up, 11.74 km/s (Horizons) | 17:32, 330 km (Saiki 2023) |
| Torifune | Horizons: about 4.2 km | 2026-07-05 09:30, about 744 m from the centre (JAXA) |

- JAXA's event timeline puts TCM-3 on 2020-11-25. Its briefing and our fit both give the 26th, which is used.
- First touchdown was 2019-02-21 22:29 UTC. Pages that say 22 February use Japan time.
- JAXA's paths of Ryugu and the craft put the craft 21.1 km away at arrival. JPL's file of Ryugu is 109 to 124 km from JAXA's, so JAXA's is used.

## Text

- **The plan changed in November 2026:** 1998 KY26 was dropped after the engine failure, and the next target is 2015 BM510 in April 2028 (JAXA, 9 December 2026, in Japanese). JAXA's mission page in English still gave the old plan on 2026-12-24.
- The old text gave one Earth flyby. There are two, 2015 and 2020. The two planned for 2027 and 2028 went with the plan to reach 1998 KY26.
- Sources: JAXA's event timeline, mission page, and press releases, NASA, DLR, CNES, JST Science Japan, Saiki et al. (2023), and four papers on the crater and the samples (abstracts only), read 2026-12-24.

## Not done

- The flight around Ryugu itself: no asteroid view exists or is planned.
- The capsule's own path: it left the craft twelve hours before landing.
- 2015 BM510 (April 2028), until the published path reaches it. It ends on 2027-03-05.
- An image of Torifune, and instruments.
