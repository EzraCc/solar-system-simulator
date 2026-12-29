# v2 port plan: physics + data (tracking doc)

The working plan for moving v1's physics and data into v2. Product design: `docs/ux-plan.md`. This file is the **source of truth for status and next steps** across sessions. Update the status table and "Next steps" at the end of every session.

- Branch: `v2/core-data` (local only; CLAUDE.md push policy).
- Rules: **port, don't rewrite.** Copy v1 functions with the smallest edits (imports/exports, a flight registry in place of the `FLIGHTS_RAW` global), so v2 positions match v1 to floating-point precision. **v1's text stays as-is** (significance, notes, flight-profile wording). Story-mode rewrites come later, mission by mission. v1 files are never edited by this work.
- Tooling available here: `tools/.venv` has Python 3.14, Playwright + headless Chromium (JS runs headless, so there's no need for Node), Pillow, numpy, hapsira. ffmpeg is in `~/.local/bin`.

---

## 1. Contracts (fixed before parallel work; change only by editing this section)

### 1.1 Core module map (`engine/`, pure ES modules, no DOM)

The app.js line ranges are from the v1 file at commit `cf2dd7b`. The porting agent refines exact ranges.

| Module | From app.js | Contents |
|---|---|---|
| `constants.js` | 19–75 | AU_KM, GM values, J2000, obliquity, unit helpers |
| `time.js` | 920–953 | daysSinceJ2000, dateFromDaysSinceJ2000, parseFlightDate |
| `kepler.js` | 916–1033, 1149–1287 | solveKepler(+hyperbolic), Stumpff, stateVectorToElements, computeStateVector |
| `bodies.js` | 76–148, 247–915, 1288–1345 | planet/moon/small-body element tables + metas, Moon, Mars moons, OUTER_MOONS, Charon, Dimorphos, computeMoonStateAtDays, computeSmallBodyState |
| `lambert.js` | 988–1148 | solveLambertUniversal |
| `registry.js` | new | flight registry: `registerFlight(key, record)`, `mergeFlightPart(key, part)`, `getRaw(key)`, `hasPart(key, part)`. Replaces `FLIGHTS_RAW`/`FLIGHTS_ORDER` |
| `flights.js` | 1346–1893 | isMultiLeg, flightEndpoints (minus DOM), lastContact, silences, coastAfterPath, getFlightDates, getLegBoundaries, getSolvedFlight, computeFlightPosition, geocentric legs, getCurrentOrbitElements |
| `lagrange.js` | 2054–2120 | getLagrangePositions etc. |
| `multileg.js` | 2121–2199, 2975–3052 | getBodyPositionAtDays, getSolvedLeg, computeMultiLegPosition |
| `planetocentric.js` | 2200–2297, 9019–9200 | planetocentric legs, systemPrimary/systemMoons, getPlanetOrbiters, orbiterPhaseAt/OffsetKm, getPlanetTours, tour windows |
| `gravityAssist.js` | 2298–2385, 2463–2974 | v3 helpers, flybyGeometry, computeGADeparture, GA SOI windows, getGAChain, computeFlightVelocity |
| `hodograph.js` | 1894–2053, 2386–2462, 2720–2764 | getHodographElements, hodographVelocity/Circle, getHodographFrameOptions |
| `axes.js` | 8641–8720, 9726 | BODY_ROTATION, iauBodyAxes, lockedMoonAxes, moonAxesAt |
| `helio.js` | 9267–9440 (no draw code) | HELIO_* constants, HELIO_CROSSINGS, helioPositionAt, boundary shapes |
| `timeline.js` | 5267–5390, 6880–6992, 7349–7670 | flight categories, FLIGHT_PALETTE, flightActiveSpan, buildFlightColorMap, getFlightTimeline, buildLegEntries / buildScrubberEvents **as data** (strings kept verbatim; the HTML wrappers move to the UI later) |
| `index.js` | new | re-exports the public API |

Drawing code mixed into those ranges (drawFlightArcByTime, drawMultiLegArcs, drawSOIOverlay, drawReferencePlane, …) is **not** ported here. It goes to `v2/src/render/` in Phase 2. Pure helpers they call (e.g. computeSatelliteOffset) go to core.

**Laziness:**
- Core functions take a flight key and read the registry.
- When a flight's planet-centred part isn't loaded, positions inside a `planet_stay` span fall back to the primary's centre (`computeMultiLegPosition` handles it).
- `hasPart(key, 'sys:<Primary>')` tells the UI to fetch it.

### 1.2 Generated data (`v2/data/`, written only by `tools/build_v2_data.py`)

```
v2/data/manifest.json                 unhashed, tiny: {schema, generated, index: "index.<h>.json"}
v2/data/index.<h>.json                every flight's light record + derived fields + file names
v2/data/paths/<key>.<h>.json          heliocentric legs (tier 0b: fetched when the flight is visible or selected)
v2/data/info/<key>.<h>.json           v1 text + assets + timeline + milestones + sources (tier 1)
v2/data/sys/<Primary>/<key>.<h>.json  planetocentric legs of that run (tier 2)
v2/data/sys/<Primary>/<key>.orbit.<YYYY>.<h>.json   planetOrbit phases for one year (tier 2)
v2/data/helio.<h>.json                heliospherePath for the craft that have one (tier 3)
v2/data/bodies.<h>.json, credits.<h>.json
```
- `<h>` = first 10 hex of SHA-256 of the file bytes. JSON is minified and UTF-8.
- **Index record:**
  - Contents: the raw flight's top-level fields **minus** `legs`, `planetOrbit`, `heliospherePath` and the text and asset fields (`significance`, `statusNote`, `payload`, `assets`, `dataSources`, `timeline`, `milestones`, `*Source`).
  - Plus `files`: `{path, info, sys: {Primary: {legs, orbit: {YYYY: file}}}, helio}`.
  - Plus `derived`: `{launchDays, arrivalDays, span: [a, b|null], colorIndex, primaries: [...], destinations: [...], endpoints: {launchBody, launchDate, destinationBody, arrival}}`. `null` stands for Infinity.
  - `colorIndex` = `FLIGHT_PALETTE.indexOf(buildFlightColorMap()[key])`, computed with **all** flights registered as full v1 records. A subset gives different colours.
  - The core reads `derived` at boot, before a flight's path loads. `getFlightDates` throws if both `derived` and the legs are missing.
  - `derived` is computed by **running the v2 JS core headless** (`tools/v2_derive.py` → `v2/dev/derive.html`), never re-implemented in Python.
- **Path file:**
  - It holds the full `legs` array with each maximal run of `planetocentric` legs replaced by one placeholder: `{"type":"planet_stay","primaryBody":P,"departDate":first.departDate,"arrivalDate":last.arrivalDate,"legRange":[i0,i1]}`.
  - Loading `sys/P/<key>` splices the original legs back at `legRange`, so the restored array is **identical to v1's** and the leg indices match.
  - Flat-schema flights (no `legs`) have no path file; their fields stay in the index record.
- **Numbers:** values are copied exactly. No rounding: `fixedPos` rounded even to 12 decimals moved positions by up to 1.7 km (1e-9 AU is about 150 m, and the Lambert/GA fits amplify it). Exact copies keep parity at 0 km for about 6 KB more gzip across all path files.
- **Budgets** (checked by `tools/check_v2_budget.py`, gzip -9):

  | Item | Limit |
  |---|---|
  | manifest + index | ≤ 30 KB |
  | boot JS + CSS (Phase 2) | ≤ 100 KB |
  | any path file | ≤ 40 KB |
  | any info file | ≤ 10 KB |
  | any sys legs file | ≤ 80 KB |
  | any orbit-year file | ≤ 40 KB |

  A breach prints a warning in Phase 1 and fails the check from Phase 2 onwards.

Measured on 2026-12-10 data, for scale (gzip):
- All heliocentric legs together: 139 KB, which is why they're per-flight and lazy.
- All info: 93 KB, at most 3 KB per flight.
- All planet-centred data: 728 KB. The biggest, ExoMars TGO's planetOrbit at 190 KB, is why orbits are split per year.
- Heliosphere paths: 15 KB.

### 1.3 Parity (definition of done for the port)
- `tools/check_v2_parity.py` (Playwright) runs v1 and v2 side by side.
- **v1 reference:** v1's **unmodified** page `index.html` exposes a read-only `window.__VERIFY__` hook (it has been in app.js since commit 23a1c91, for trajectory checks), with FLIGHTS_RAW and the position functions.
- **v2:** `v2/dev/parity.html` imports `engine/index.js` and loads data through the real loader from `v2/data/`.
- **Comparison:**
  - Every flight's heliocentric position at 40 dates across its span: once in the path-only state (outside `planet_stay` spans) and once after `loadSystem` (everywhere).
  - All bodies at 20 dates.
  - Planet-centred offsets at 20 dates inside each tour/orbit, with tier 2 loaded.
  - Hodograph frame options at gravity-assist midpoints.
  - `derived` against v1's `flightActiveSpan` and colours.
- **Pass:** max |Δ| < 1 km (positions) and < 1e-9 relative (velocities), for every flight.
- **Caveat:** v1's Lagrange cache is keyed by whole day and depends on call order, so query Lagrange points at whole days.
- Already done: `tools/check_v2_core.py` gives 0.000 km on 7 flights (287 samples) and all bodies.

---

## 2. Work packages

Status: ☐ not started · ◐ in progress · ☑ done · ⛔ blocked. Sessions are rough sizes (one session ≈ one usage window of focused work).

| ID | Package | Depends on | Owner | Size | Status |
|---|---|---|---|---|---|
| WP0 | This plan + contracts | — | main | 0.5 | ☑ |
| WP1 | Core port, part A: constants, time, kepler, bodies, lambert, registry | WP0 | agent "core" | 0.5–1 | ☑ |
| WP2 | Core port, part B: flights, multileg, lagrange, planetocentric, gravityAssist, hodograph, axes, helio, timeline | WP1 | agent "core" | 1–1.5 | ☑ |
| WP3 | `tools/build_v2_data.py` split + hashing + manifest (derived = placeholder) + `tools/check_v2_budget.py` | WP0 | agent "data" | 0.5–1 | ☑ ee22bb7 |
| WP4 | `v2/src/data/loader.js`: manifest/index fetch, dedupe, cache, register into core, `planet_stay` splice, orbit-year chunks | WP1 (registry), WP3 | agent "data" → main | 0.5 | ☑ 95ceeba (real registry 14/14) |
| WP5 | `tools/v2_derive.py` + `v2/dev/derive.html`: derived fields via headless core; build calls it | WP2, WP3 | main | 0.5 | ☑ |
| WP6 | Parity harness + run; fix drift | WP2, WP4, WP5 | agent "parity" | 1 | ☑ |
| WP7 | Phase 1 wrap-up: README for v2/, TODO/CHANGELOG, regenerate data after PR #49 merges | WP6 | main | 0.25 | ☑ |
| P2 | Phase 2 shell: render port (solar view), sheet/tabs/HUD, Now tab, SW, budget enforce | WP6 | — | 3–4 | ☐ |
| P3 | Mission mode + chapter bar + system view (tier 2) | P2 | — | 2–3 | ☐ |
| P4… | Story, browse, learn, rockets/agencies, sub-craft, onboarding, social (see ux-plan phases) | P3 | — | — | ☐ |

```mermaid
gantt
  title v2 Phase 1: physics + data (sessions, not dates)
  dateFormat X
  axisFormat %s
  section Contracts
  WP0 plan + contracts            :done, wp0, 0, 1
  section Core (agent "core")
  WP1 core A (math, bodies)       :wp1, after wp0, 2
  WP2 core B (flights, GA, tours) :wp2, after wp1, 3
  section Data (agent "data")
  WP3 build split + budgets       :wp3, after wp0, 2
  WP4 loader                      :wp4, after wp3, 1
  section Integration (main)
  WP5 derive via headless core    :wp5, after wp2, 1
  WP6 parity + fixes              :wp6, after wp5, 2
  WP7 wrap-up, regen after #49    :wp7, after wp6, 1
```

**Blockers and how they're avoided**
- **PR #49 not merged** (Odyssey, BepiColombo, Roman data). Not a blocker: `v2/data/` is generated, so re-run the build after the merge (WP7).
- **`derived` needs the ported core.** WP3 writes placeholders, so the loader and budgets proceed. WP5 fills them in once WP2 lands.
- **No Node.** Playwright + Chromium in `tools/.venv` runs JS headless (derive and parity).
- **Two agents on one branch.** Agents edit disjoint paths (core: `engine/`; data: `tools/build_v2_data.py`, `tools/check_v2_budget.py`, `v2/data/`, `v2/src/data/`) and **don't commit**. Main reviews and commits.
- **Usage windows.** Each WP ends in a committed, working state. This file's "Next steps" says exactly where to resume.

---

## 3. Session log and next steps

### 2026-12-10, session 1
- Mapped app.js: 355 functions. Physics and data occupy lines 19–3558 plus clusters (timeline 6880–7670, system 9019–9200, axes 8641–8720, helio 9267–9440). UI/render is from 3559 on.
- Measured tier sizes (above) and fixed the contracts.
- Started WP1+WP2 (agent "core") and WP3 (agent "data") in parallel.

- WP3 done (ee22bb7): all budgets pass. Index 10.8 KB gz (derived still null). Per-file maxima: path 17.6 (isee3), info 3.5, sys legs 59.2 (Cassini), orbit-year 29.3 KB (TGO 2018). The build is deterministic.
- WP4 done (95ceeba): **two leg states only**, path-only (placeholders) or exactly v1. `loadSystem(key, P)` splices all of a flight's primaries at once, part `sys`. Orbits are per primary and year (part `orbit:P`). `tools/check_v2_loader.py` passes 14/14 against the stub registry.

- WP1+WP2 done: `engine/` has 15 modules, about 4,500 lines copied by line range, every change marked `v2:`.
  - `tools/check_v2_core.py`: 62/62 checks, v1 vs v2 0.000 km. `check_v2_loader.py --real`: 14/14.
  - The loader now merges info/helio into the registry.
  - The hodograph functions take a `ui` state argument: `getHodographElements(t, frameKey, ui)`, `getHodographFrameOptions(t, ui)`, `getGaSoiDisplayBounds(w, ui)`.
  - Left for render/UI: every draw function (`drawMultiLegArcs` needs a `planet_stay` case), the visibility rules, and the HTML wrappers. Lists are in `engine/README.md`.
  - **Leg indices shift in the path-only state**: GA event indices, `flyby:N` keys and leg-entry indices change when `sys` merges. The UI re-queries on `getVersion(key)`.

### 2026-12-11, session 2
- WP5 done. `derived` is computed headless from all 113 full flights (`tools/v2_derive.py`, run by the build by default; `--no-derive` / `--derived FILE`). Index 16.2 KB gz.
- WP6 done. `tools/check_v2_parity.py` covers all 113 flights, about 4 s:
  - 8,934 heliocentric positions (path-only, then full) and 520 planet-centred offsets: 0 km.
  - 91 body samples: 0 km.
  - 76 GA speeds and SOI windows, and 4,388 orbit element sets: within 1e-9.
  - 72 hodograph frame options: identical.
  - Derived fields: identical.
  - The one fix: no `fixedPos` rounding.
  - Not comparable through `__VERIFY__`: destinations, endpoints, primaries, and the Phobos/Deimos/Charon positions.
- **Phase 1 physics + data is functionally complete.** Left: WP7 (regenerate after PR #49, wrap-up).

### 2026-12-14 to 12-16, sessions (moved from docs/NOW.md at the 12-16 merge)

- Done 12-14: full v2 suite on core-data after the n-body merge (budget, loader 14/14, core 62/62, parity 0 km on 117 flights, render 0 failures, UI 507/507, n-body 17/17). check_moon_fixes never finished before (one huge headless call killed the page; now batched, 00954a4): 20 moons pass, **Nereid fails every decade** (2,600-66,000 km after the fix vs an 80 km bound). Pre-existing, not the merge: the fit samples every ~12 d (1/30 of its period) and its e = 0.75 pericentre pass falls between samples; it needs denser sampling or a different fix form. **Fixed 12-16 (PR #61, engine 0.14.0):** two-body arcs about the Neptune barycentre, all decades within bound (docs/fit-reports/moons-nereid.md). Engine 0.10.0 (738cdb7): zonal harmonics; Earth's J2 takes the Moon 858 -> 186 km and Earth 11 -> 3 km; J3-J5 add nothing visible.
- Done 12-14 (3c44aca): v2 render keeps sampled paths between frames (render/pathcache.js). At a 4x CPU slowdown: Voyager 1 selected 42 -> 20 ms a frame, Saturn system 20 -> 12. What's left: system views spend 40-56% in sphere texture drawImage; the solar view's cost is now projection (rotateWorld) of many points. Not started.
- Done 12-14: engine 0.11.0, `rings` (a belt's mass as analytic rings about a host body). DE440's other 339 asteroids as two rings about the Sun (2.58 AU with 42.3%, 3.19 AU; tools/fit_belt_rings.py), with Earth's J2-J5: Jupiter 29 -> 6.1 km, Saturn 12 -> 4.7, Earth 3.2 -> 2.3, Venus 1.1 -> 0.7; Mars 11 -> 12, Uranus 9 -> 12, Pluto 13 -> 16 (cancellations gone). As 36 orbiting points per ring Jupiter is 3.4 (the belt responds to Jupiter; a rigid ring can't), at 3x the cost. Self-checks 20/20, core 62/62.
- Done 12-14: main-belt alternatives tested, not adopted (user: a few km over 45 years is under a second along the orbit, not worth more Horizons data, bodies and run time): orbiting point rings (Jupiter 6.1 -> 3.4 km, 3x cost), tracking ten asteroids (Saturn 4.7 -> 0.9, Jupiter 4.5, Mars no better). Record: docs/fit-reports/nbody-belt.md (tools/check_nbody_belt_options.py, names the six). Errors split along/off the path (timing vs path shape): the options shift timing <1 s and paths <=1.5 km. Sol model limits in engine/README.md: Mercury-Saturn <0.5 s along, paths within 0.7 km (Earth 2); Uranus-Pluto 5-14 km off their paths; the Moon ~3 min along, 69 km out of plane.
- Done 12-14/16 (f18e788, 3bc3620): engine 0.12.0, the Moon's error split up and closed: 186 -> 0.24 km over 1955-2041. The 69 km out of plane was a bug: the check scripts' Earth pole was tilted the wrong way (-y). Then EIH (`relativity: 'eih'`, every body's 1PN terms; 162 -> 31 km, a mean-motion drift), the Moon's figure (`figure`: J2M, C22M about IAU axes; -> 5.4), Earth's tides (`tides`, DE430 three bands; -> 0.23, ndot -26.2"/cy^2 vs -25.82). The Sun's J2 (existing `zonal`) takes Mercury 5.6 -> 0.46 km (EIH had unmasked it), Earth -> 0.47. Run 18 -> 44 s. Not adopted (record: docs/fit-reports/nbody-moon.md, tools/check_nbody_moon_options.py, tools/nbody_moon_terms.js): Earth's pole precession (0.24 -> 0.04 km on the Moon), a librationless figure, degree 3 about principal axes. Self-checks 25/25, core 62/62; belt record re-run on the new model (deltas same to 0.02 km). Read the DE430 report's equations with the pdf skill (memory: reference_pdf-reading).
- Done 12-16 (5b8f4b2): tools/check_frames.py pins frame and sign conventions to Horizons data (every copy of the equatorial-to-ecliptic rotation, every hand-written pole, the Moon's IAU axes; 11/11). History: no sign was ever toggled; each sign bug was fixed once. Run it after touching frame, pole or rotation code (engine/README.md, "Frames and signs").
- Done 12-16: v2 merged and live at /v2/ (PRs #56, #57); v2/data-cassini merged as engine 0.13.0; Horizons caches and cited PDFs moved to git-ignored `sources/` with tracked CITATIONS.md (`tools/source_store.py`).
- Done 12-16 (v2/nbody-kbo): open n-body options weighed (user picked 3): Uranus-Pluto's 5-14 km off their paths were DE440's 30 untracked KBOs. Tracked (JPL IOM 392R-21-005 Table 1, Horizons states at 2000-01-01): Uranus 12 -> 1.7 km, Neptune 6.3 -> 1.5, Pluto 16 -> 1.2, Saturn 4.6 -> 3.9; every path within 1.2 km. The Kuiper ring as one analytic ring about the Sun instead of 36 points (same pull within 0.1 km, 44 -> 13 s), so the run stays 43 s. No engine code change. Not done: Wisdom-Holman correctors (plain WH at 0.1 d is slower than RKF for Sol and 118 km off for Mercury; only worth it when long or many-particle runs need WH), belt bodies as an option (declined 12-14; with the KBOs, tracking ten asteroids would take Saturn 3.9 -> 0.2 km, under 0.5 s).

**Next steps** (update at end of each session). **Priority (maintainer, 2026-12-11): get v2 running, committed and merged first. All data work waits until v2 runs and the engine is stable.**
0. **2026-12-16: v2 is merged and live at /v2/** (PRs #56, #57; engine 0.13.0 with Cassini-Huygens schema 2 merged in). Current state and order of work: `docs/NOW.md`. Next: the user's phone test.
1. Earth system view (P3.1b, engine 0.2.0) and physical Earth launch paths (P3.1c, engine 0.3.0) done. Follow-ups:
   - Hayabusa's first leg stays within ~100 km of Earth (no launch model); check its data or the engine;
   - model departures that aren't a flight's first leg (Mangalyaan's Earth→Mars);
   - real site and launch time from D4.
2. **Maintainer test in the desktop mobile emulator** (`python3 -m http.server 8000` → `http://localhost:8000/v2/`). Then fix what it finds.
3. **Merge to main** (v2 unlinked at `/v2/`; phone tests happen on GitHub Pages from there). This needs the CLAUDE.md flag changed for this merge, with the maintainer's go-ahead.
4. Small v2 items done (P4a display toggles + engine velocity 0.4.0; P4b aka search, Mission/Body cards, Bodies tab, captions, Learn/More placeholders). Follow-ups:
   - cards in the URL and Back stack;
   - moons' "Missions here" (needs flybys from info timelines);
   - moon labels overlap in the Saturn system view (render);
5. **Phase 4 (story):** Voyager 1 authored story, gravity-well gauge, mobile hodograph card.
6. **Release prep:**
   - a "Try the new mobile version" link from v1;
   - the minify decision (boot code is about 160 KB gz with comments against a 100 KB budget; §5).
7. **Engine before data:** E0 (coast from fix vel, GA restart at fixes, checkpoints, ENGINE_VERSION).
8. **Later (data, deferred):**
   - H2' Parker refit (code PR first, then a data PR);
   - D2, D3, H4/H5, E1–E3;
   - mission-mapping side queue §6 (M2 next) at window ends;
   - **Started 2026-12-11 (maintainer):** H2' schema-2 writer + Cassini-Huygens pull (branch v2/data-cassini: code commits, then data commits; Huygens as sub-craft with separation, entry, landing on Titan). **2026-12-12:** writer `tools/pull_horizons.py` + `check_schema2.py`; cruise and Saturn approach refitted on Horizons fixes; Huygens drawn as a sub-craft from its own fixes (engine 0.6.1 `subcraft.js`; Saturn system view; phases "Huygens separates" / "lands on Titan"; `craft[]` is a first case, to be finalised in the full audit). Saturn tour measured only (refit about 7,000 fixes, over budget, decision pending); report `docs/fit-reports/cassini.md`; PL1 planets vs Horizons with planet fixes where the analytic model breaks the bound (branch v2/planets; engine 0.7.0; parity compared with fixes off);
   - **Paused 2026-12-12 (usage limit), all uncommitted work kept in place:** F-round 2 (F15–F19) in the main checkout (UI files dirty; camctl.js, panel.js new); PL1b per-flight planet states in ../ss-planets (v2/planets); Cassini flyby markers + compact fixes in ../ss-cassini (v2/data-cassini). Merge order when resumed: F-round 2 → v2/planets → v2/data-cassini. Next design step: PL1c, after PL1b: system barycentres fixed against Horizons at the Sol level (position bound only, no 60 s timing bound), planet and moons fixed around the barycentre at the system level (replaces PL1's single-point planet fixes; brings moon fixes).
   - **Top priority from 2026-12-13 (user): all other work paused until planet systems and moons are right.** PL1c feasibility, checked against Horizons on 2005-01-14:
     - Horizons serves system barycentres as their own targets: 3 Earth-Moon, 5 Jupiter, 6 Saturn, 7 Uranus, 8 Neptune, 9 Pluto (DE441). Planet centres (399, 599, 699, 999...) and moons (301, 601, 901...) come from the satellite ephemerides (sat441, jup365, plu060) on top of them.
     - Planet centre to barycentre: Earth 4,473 km, Jupiter 141, Saturn 298, Pluto 2,132.
     - The two layers close: EMB rebuilt from Earth + Moon with DE441's mass ratio matches Horizons to 0.0 m; the Pluto barycentre from Pluto + Charon alone matches to 0.1 km. The plan works as designed: fix barycentres at the Sol level, fix planet and moons around them at the system level.
     - Planet model error before fixes is flat across 1955-2040 (Saturn 2.4-4.5M km every decade), not growing from a date: the mean-element model leaves out the planets' pull on each other; it is not a 2-body breakdown that starts somewhere. Pluto is the exception (minimum near 2010, growing either side: a rate error). Horizons fixes, not an n-body integrator, are the fix for planets.
     - Spacecraft: patched conics switch at the sphere of influence (Jupiter 48M km, Saturn 55M, Uranus 52M, Neptune 87M; Earth 0.93M). A wider "perturbation sphere" where a planet's pull is 1% of the Sun's: Jupiter 241M km, Saturn 241M, Uranus 190M, Neptune 323M, Earth 2.6M. At 0.1%: Jupiter and Saturn about 760M km (~5 AU). Proposed test before any n-body work: measure each leg's Horizons error against time spent inside a planet's 1% sphere but outside its SOI.
   - **Engine direction (user, 2026-12-13): the engine is a general physics engine, not a Sol-only one.** It must model any system (a star S, planets given mass and orbit; exoplanet systems with no Horizons data) with good physics, which means n-body integration where 2-body isn't good enough. Horizons has two roles in the Sol system: **verification** of the engine's physics, and **accuracy** (fixes/waypoints) for what we draw. The earlier note "Horizons fixes, not an n-body integrator" applies only to *drawing the Sol planets*. The engine still gets n-body, and it is validated by integrating the Sol system from a Horizons state and comparing with Horizons over time.
   - **Gravigram (isolated, not designed yet; from v1's to-do):** a visual of the force vectors on a body (magnitude and direction from each planet, moon and the Sun, plus their sum and where it acts). Positions come from Horizons in the Sol system, or from the engine elsewhere. Kept separate from PL1c and n-body work for now. Not to be confused with docs/gravigram-spec.md, which is misnamed (it covers gravity-assist chains).
   - **PL1b done 2026-12-13** (v2/planets 3ad1d47..dd178da, engine 0.7.1): each path file carries the exact planet states its legs use (270 states, +15.8 KB gz over 73 files; index +3.9 KB). Without chunks, paths now match the all-chunks paths exactly (they were off by up to 3.24M km). Open: (a) user sign-off on the `stereo_a: 137288` km parity allowance (fixes-on mode; the Moon fix moved STEREO-A leg 2 from 6.82 to 6.93M km off Horizons); (b) v1 bug to fix later: the Lagrange-point cache is keyed on the floor day and shared with loiter samples (Chang'e 2 leg ending at L2 is off 8,494 km).
   - **Waypoint policy (user, 2026-12-13): no spot fixes to missions for now; waypoints are evidence, not truth.**
     - Horizons isn't uniformly definitive. Each spacecraft ephemeris has a provenance header (e.g. STEREO-A: "Fit to tracking data through 2026-Dec-02, 3-4 month planning prediction thereafter", built from the mission's DEPM files). Old missions can be pre-launch predicts or sparse reconstructions; recent times are predictions. Record that header and its date range as each fix's quality tier.
     - **W1, after the n-body core: a whole-trajectory consistency checker, not pairwise.** (User, 2026-12-13: look at many points over a longer view, not each waypoint against the previous leg.) A gap between two points can't tell a bad point from a burn, and one bad point spoils two gaps. Method, in the style of orbit determination:
       1. **Sample densely, store sparsely.** Test against dense Horizons samples (daily, cached), not only the stored waypoints. Horizons is continuous, so any date can be sampled.
       2. **Fit ballistic arcs over windows of many points.** Least-squares fit of one initial state, propagated with the n-body engine, to every sample in a window, with a robust loss so a single outlier can't drag the fit. Grow each arc until the residuals stop fitting.
       3. **Classify by the shape of the residuals:**
          - **Burn / course correction:** samples before and after fit two different arcs cleanly; there's a break at one time. That gives the burn's time and Δv, checked against the mission's maneuver list and its engine's limits (impulsive vs ion/low-thrust: a slow steady drift fitted as a thrust arc).
          - **Missing physics:** a smooth, systematic residual that grows with the time spent near a body (e.g. STEREO-A near Earth in 2023). It disappears when the perturber is added, so it's a model problem, not data.
          - **Anomalous point:** one sample, or a short run, off while the points on both sides fit the same arc. Flagged for review, never auto-corrected. Also check Horizons' own trajectory-file boundaries (the list in each ephemeris header), where joins can jump.
       4. **Waypoints come out of the fit.** Store one waypoint per arc boundary (burns, plus the start and end of each fitted arc) with the fitted state. Not "whenever a leg is off".
       Output per flight: arcs, burns (time, Δv, matched event or not), flagged points, and residual plots.
   - **Moon fix bound accepted (user, 2026-12-13):** max(1e-5 * r, 10 km), with r the moon's distance from its planet. The data set is a standalone product: close to Horizons within a stated bound, but every fix file names Horizons (target, centre, ephemeris source) as the definitive source.
     - Corrections go into the physics first, waypoints last. Example: STEREO-A's worst leg (leg 20, 0.073 AU) is its 2023 pass near Earth (0.057 AU from Earth in Aug 2023, co-orbiting for a year). That's Earth's pull, which our Sun-only legs leave out: an n-body problem, not bad data.
   - **PL1c done 2026-12-13 (v2/planets, engine 0.8.0; commits 8672f58, c528a4d, 2700990, 6d4c6dd, 91c8636 code; 3d78643 data):** Sol layer = Horizons fixes of the system barycentres 1-9, position bound 1e-5 r only (1,344 fixes; PL1 had 2,196); planet centre = barycentre + moons' offset (closure <= 28.5 km Earth, <= 3 km elsewhere). System layer = moon fixes for the 21 drawn moons (engine/moonfixes.js, tools/fit_moon_fixes.py): B-spline x frequency corrections per moon and decade, bound max(1e-5 x distance, 10 km) (user, 2026-12-13), lazy chunks planets/moons/<system>/<decade> (64 chunks, 1.9 MB gz total, largest Uranus 1980 103 KB vs the provisional 80 KB budget). Fix files and data/README state each bound, the Horizons target/centre/ephemeris, and that Horizons is definitive.
   - **Next action (Step 3, n-body), when the user resumes it:** branch v2/nbody (local, from c528a4d) already holds a first n-body core: 345e0c8 engine 0.9.0 engine/nbody.js (RKF7(8) adaptive + Wisdom-Holman, test particles, optional 1PN; tools/check_engine_nbody.py 11/11) and e91f4c3 the Horizons verification (tools/check_nbody_horizons.py, docs/fit-reports/nbody.md: with 1PN, 1955-2041, Mercury <= 4 km, Earth 14, Mars 22, Jupiter 20, Saturn 9, Uranus 110, Neptune 201, Pluto 134, Moon 860 km). Built before the scope change and not reviewed: review it, merge v2/planets into it (engine VERSION/README/index.js conflicts: take both), rerun both tools once, then decide whether Step 4 needs asteroids (Mars) or Earth's J2 (Moon).
   - **Merged 2026-12-13:** F21; main (PRs #53–#55); v2/moon-fix. **Next merges:** v2/planets (after PL1b) → v2/data-cassini.
   - **Ready to merge after F21 and v2/planets:** v2/data-cassini (Cassini/Huygens schema 2, flyby markers, compact fixes; engine 0.6.2 in v1+v2; renumber the engine version and bump `app.js?v` past main's 128 at merge). Follow-ups from it:
     - Pioneer 10/11 and Voyager 1/2 list only Earth as their target (pre-existing): count planet-centred legs' planets for all flights, v1+v2 in step;
     - flyby speed in/out for fix-based flybys is taken at closest approach (e.g. 41.7 → 44.9 km/s at Venus 1); measure at the sphere-of-influence edges instead, as the flight profile's "gained X km/s" expects.
   - **Decisions pending (maintainer):** PL1 timing bound for outer planets; Moon rate bug fix (v1+v2); moon fixes; PL1 parity allowance sign-off; Cassini Saturn tour refit (93% of hourly samples outside the bounds; a full refit is ~7,000 fixes, 1.4–4 MB);
   - D4: launch site and launch time per flight from NSSDCA (replaces the P3.1c fallbacks);
   - **Full audit** of every flight (instruments, findings, physics, waypoints, sources): checklist in `docs/flight-audit-checklist.md`. It runs after v2 is running and the engine is stable; D4, H2', D2, D3 and H4/H5 fold into it.
9. **Deferred:** licence (our own code and calculated data only), engine name.

---

## 4. Physics engine as its own project (proposal, 2026-12-11)

**The landscape** (searched on npm and GitHub, 2026-12-11; terms included orbital mechanics, astrodynamics, celestial mechanics, astrophysics, physics engine, n-body, gravity assist, patched conic, Lambert, flight dynamics, interplanetary trajectory and ephemeris):
- **Mature, but ephemeris only** (where planets and moons are, no spacecraft trajectories):
  - `astronomia` (MIT, Meeus/VSOP87, about 7.6M downloads a month).
  - `astronomy-engine` (MIT, about 2M a month, last release 2023).
  - Swiss Ephemeris ports (AGPL).
- **Earth-satellite tools:** `ootk` / KeepTrack (AGPL, SGP4, has a Lambert solver), `satellite.js`, `pious-squid` (MIT, unmaintained since 2019 to 2022).
- **Apps, not libraries:** jsorrery (MIT, an N-body orrery), Harmony of the Spheres.
- **Small or unmaintained helpers:** `orbjs` (2015), `orbital-mechanics-kit`, `@interstellar-tools/equations` (formula collection), OrbitLab and chipi/orrery (Lambert/porkchop demos).
- **Nothing** in JS/TS does **interplanetary mission trajectories**: multi-leg Lambert chains, patched-conic gravity assists, planet-centred tours, fitted orbiter phases, and real-mission data checked against JPL Horizons. The mature tools for that are Python/C++ (ESA's pykep, lamberthub, hapsira), which is why this project cross-checks with hapsira.

**Revised 2026-12-11: sub-folders of this repo, each usable on its own (no separate repos for now).**
- **Layout:**
  - `engine/`: the physics (moved from `v2/src/core/` on 2026-12-11).
  - `data/`: stays where it is, as the mission dataset. Moving it would mean editing v1.
  - `v2/`: the app. It imports `../engine/index.js` and reads the generated data.
- **Each of `engine/` and `data/` gets its own:**
  - `README.md` (what it is, scope, API or schema, how to use it, synonyms for search: see `docs/ux-plan.md` §3.11);
  - `LICENSE`, `CHANGELOG.md` and `CITATION.cff`;
  - its tests (the `check_v2_*` tools);
  - version tags (`engine-v0.1.0`, `data-2026.12.10`).
- **How others use a sub-folder without cloning the app:**
  - **Engine:** import straight from the public repo through jsDelivr's GitHub CDN at a tag, for example `https://cdn.jsdelivr.net/gh/EzraCc/solar-system-simulator@engine-v0.1.0/engine/index.js`. The engine is plain ES modules, so no npm or build is needed.
  - **Data:** fetch JSON files from the same CDN, from GitHub Pages, or with a sparse checkout.
  - **Contributions** come as PRs that touch only that folder.
- **Rules that keep the folders separable:**
  - `engine/` imports nothing outside itself.
  - `data/` stays self-describing: a schema doc and the sources in each file.
  - The app depends on both; neither depends on the app.
  - If a split is ever wanted, `git subtree split --prefix=engine` makes a repo with full history in one command.
- **When to really split:** only if outside contributors or issue volume make a separate repo worth it. A dedicated repo is also easier to find on GitHub, so a read-only mirror repo is a cheap middle step.
- **When:** done 2026-12-11. `v2/src/core/` moved to `engine/` (git mv, history kept). Cleaning up the public API waits until after Phase 3, as below.

**Original staged proposal** (steps 2–4 still apply, with "own repo" replaced by "own folder" above):
1. **Now:** `engine/` is already a pure, DOM-free module set that imports only itself, and it has its own tests (`check_v2_core.py`, `check_v2_parity.py`). Keep that boundary as a rule: core never imports data, ui or render.
2. **After v2 Phase 3** (once the API has been proven by real use):
   - Clean up the public API: instances instead of module singletons, explicit units and frames, `ui` state passed as arguments (already partly done).
   - Do every step with parity at 0 km as the guard.
3. **Split:**
   - Move it to its own repo with `git subtree split`, so the history is kept.
   - Distribute it as plain ES modules (GitHub releases plus a CDN such as jsDelivr). No Node needed locally; an npm publish, if wanted, can run in GitHub Actions.
   - This app then imports a pinned version.
4. **The mission dataset** (113 flights, checked against Horizons, with sources) could be a second, separate project. It may matter more to others than the engine. It needs its own licence review: third-party text (Wikipedia is CC BY-SA), image terms, Horizons (public).

**Decisions needed from the maintainer:**
- **Licence:** the repo has none today. Suggested: MIT or Apache-2.0 for the code, CC BY 4.0 for our own data, with third-party terms noted.
- The library's name.
- Whether the dataset is split out too.
- **Scope statement:** "two-body patched conics for visualization and education, not mission design" (no N-body, no perturbations).

---

## 5. Phase 2: the shell (v2 becomes usable)

**Goal:** `/v2/` opens on a phone and shows the solar system at today's date:
- a HUD (play/pause, date, speed);
- a bottom sheet with the **Now** tab (date presets + active-mission list with phase chips);
- tabs for Missions/Bodies/Learn/More (stubs are fine);
- tapping a mission selects it and draws its path, with the viewer full/mini/closed.

Data stays lazy throughout (index first; the path files of visible flights only). Mission lock, chapters and system views are Phase 3.

### 5.1 Contracts

**`v2/src/state.js`** (main writes it first; both agents import it). This is the app store:
- `get()`, `set(patch)`, `subscribe(fn)`.
- Fields:
  - time: `days` (sim days since J2000), `playing`, `speed` (days per real second);
  - `selectedFlight`, `lockedBody`;
  - `mode` ('explore' | 'mission' | 'body' | 'lesson');
  - `viewer` ('full' | 'mini' | 'closed'), `sheet` ('peek' | 'half' | 'full'), `tab`;
  - `scope` ('solar'; 'system:P' / 'helio' in P3).
- The clock ticks in `v2/src/clock.js` (requestAnimationFrame, paused when the viewer is closed and nothing animates).

**`v2/src/render/solar.js`** (agent "render"), ported from app.js. The pieces:
- camera 3647–3975;
- `frame()` 10400–10992 split into draw passes;
- drawBody 11063, drawStars 11015;
- orbit ellipses 8207–8480;
- flight arcs 8265 and drawMultiLegArcs 3082 (plus a `planet_stay` case: draw nothing inside the stay, or a short segment at the primary);
- current-orbit 8369, Lagrange markers 3304, small-body markers/arcs 8537–8600;
- labels.

Its API:
- `createSolarView(canvas, { engine, state, assets })` returns `{ resize(w, h, dpr), render(), pick(x, y) → [{kind: 'flight'|'body', key, distPx}] sorted, camera: {reset(), frameBody(name), frameFlight(key), setFromURL(params)}, onNeedData(fn) }`.
- `onNeedData` asks the shell to `loadPath(key)` for flights that become visible. Render never fetches.
- Visibility rules (v1's isFlightVisible etc.) move into `v2/src/render/visibility.js`, taking state as arguments.
- The sphere renderer (8598–8925, WebGL) is **lazy-loaded** with `import()`, only above a size threshold. Until then, discs use v1's gradient fallback.
- Gestures: one-finger rotate, pinch zoom, two-finger pan (v1 3780–3940 logic). Tap goes through `pick()`, and the shell decides what happens (P3 adds the mission lock and disambiguation picker).

**The shell** (agent "shell"): `v2/index.html`, `v2/src/main.js`, `v2/src/ui/{sheet,tabs,hud,viewer,now,router}.js`, `v2/src/ui/style.css`:
- Phone-first layout per `docs/ux-plan.md` §3.1; desktop gets a docked sheet.
- `router.js` keeps state in the URL (`date`, `flight`, `body`, `tab`, `viewer`) with history for Back.
- The Now tab uses the index `derived.span` / `endpoints` and engine timeline phases for its chips. It needs no path files.
- No framework; ES modules; CSS custom properties; 44 px targets; `prefers-reduced-motion`.
- Boot order: manifest → index → startup file (a marker per craft) → first paint (HUD + sheet + canvas with planets). Mission paths load when asked for. Until the first paint the launch status check covers the page (inline in `v2/index.html`, `window.__boot`; `main.js` reports to it).

### 5.2 Work packages

| ID | Package | Depends on | Owner | Size | Status |
|---|---|---|---|---|---|
| P2.0 | `state.js` + `clock.js` + empty `main.js` / `index.html` skeleton | — | main | 0.25 | ☑ |
| P2.1 | Render port: camera, bodies, orbits, flight arcs (planet_stay), markers, labels, pick, gestures; lazy sphere renderer | P2.0 | agent "render" | 2 | ☑ c61fb89 |
| P2.2 | Shell: layout, sheet (snap/drag), tabs, HUD, viewer states, router/URL/back, desktop docked | P2.0 | agent "shell" | 1.5 | ☑ f5d02da |
| P2.3 | Now tab: date presets, active list with phase chips, tap to select | P2.2 | agent "shell" | 0.5 | ☑ f5d02da |
| P2.4 | Integration: shell + render + loader; boot order; onNeedData → loadPath | P2.1, P2.2 | main | 0.5 | ☑ |
| P2.5 | Service worker (shell + index cache, stale-while-revalidate data) + budget check of boot JS/CSS | P2.4 | main | 0.5 | ☑ (budget: release decision) |
| P2.6 | Headless UI checks: `tools/check_v2_ui.py` (Playwright at 375×667, 412×915 and 1440×900; screenshots in `debug/screenshots/v2/`; boot bytes; no console errors); visual parity of the solar view against v1 at a few fixed URLs | P2.4 | agent "render" or main | 0.5 | ☐ |

```mermaid
gantt
  title v2 Phase 2: shell (sessions)
  dateFormat X
  axisFormat %s
  P2.0 state + skeleton      :p20, 0, 1
  P2.1 render port           :p21, after p20, 4
  P2.2 shell layout          :p22, after p20, 3
  P2.3 Now tab               :p23, after p22, 1
  P2.4 integration           :p24, after p21, 1
  P2.5 service worker+budget :p25, after p24, 1
  P2.6 UI checks             :p26, after p24, 1
```

**P2.5 status (2026-12-11):**
- `v2/sw.js` is done:
  - content-hashed data is cache-first;
  - code, HTML and the v1 textures are network-first with an offline fallback;
  - offline reload tested headless: planets, 19 paths and the Now tab all show.
- **Boot transfer, measured** (gzip estimate):
  - code: engine 86.5 + render 38.1 + shell 23.0 = **148 KB**, against a 100 KB code budget;
  - index: 18.5 KB;
  - visible paths: 42.7 KB (17 files, fetched after first paint).
- **The code is over budget only because of comments and whitespace.** Stripping them cuts gzip by about 55% (measured earlier), to ~66 KB.
- **Pages deploys `main` as-is** (`build_type=legacy`). The minify step therefore needs either a committed `v2/dist/` or a switch to an Actions Pages deploy (a Python step, no Node), which would also change how v1 is served.
- **This is a release-time decision for the maintainer.** It doesn't block Phase 3; until then the code budget check stays informational.

**Deploy minify (no Node):** decided at release. The options are Python `rjsmin`/`rcssmin` in the build (they strip comments and whitespace, about 55% smaller gzipped by today's measurement, with no name mangling), or serving the sources as-is. Source stays commented either way.

---

## 6. Side queue: mapping the rest of the mission list (maintainer, 2026-12-11)

**Priority:** v2 comes first. Mission mapping runs **at the end of a usage window**, not in the middle of v2 work, and it is **never skipped entirely**: at least one batch a week, so it doesn't pile up.

**When a batch runs:**
- When the maintainer says a window is close to resetting. Claude can't see usage limits; `/usage` in Claude Code shows them.
- Or at the end of a session, once v2 work is committed and the tracker is updated.

**Batch rules:**
- A batch is 3–4 missions, sized to fit one window's tail. Each batch stands alone and is committed when it's done.
- Work is on v1's canonical `data/flights/` (on a branch off `main`, like a data pull; check the CLAUDE.md push policy on that branch before pushing).
- v2 picks new flights up when `tools/build_v2_data.py` is re-run (WP7).
- Process and per-mission data: `docs/missing-flights.md` and `docs/project-transfer.md` §3.4. Verify with `check_horizons.py`.

**Status, from `data/catalog/missions.json`** (330 entries: 248 in scope, 113 mapped):

| Batch | Missions | Needs | Status |
|---|---|---|---|
| M1 | Kepler, Spitzer, MarCO-A, MarCO-B | Horizons | ☑ a367580 (branch map-m1, local) |
| M2 | BioSentinel, Lunar Flashlight, LICIACube (under DART) | Horizons | ☐ |
| M3 | IKAROS, PROCYON, Shin'en 2, DESPATCH | calculated | ☐ |
| M4 | Luna 1, Pioneer 4, Ranger 3 | calculated | ☐ |
| M5 | 15–17 Sun–Earth L1/L2 missions (SOHO, ACE, Wind, Webb, Gaia, ...) | Earth–Moon system view | blocked on v2 system scopes (Phase 3+) |
| M6+ | ~100 lunar missions, in batches by decade | Earth–Moon system view | blocked, same |
| — | 7 lost near Earth (CONTOUR, NEA Scout, ...) | nothing to draw | list only |

The Earth–Moon system view is the gate for M5 and later. It belongs in v2 as a system scope (P3: `scope: 'system:Earth'`), not in v1.

---

## 7. Horizons fitting: error-driven waypoints and checkpoints (maintainer, 2026-12-11)

**Why:**
- Waypoints are placed today by fixed rules (`extend_path.py`: every N degrees around the Sun or N days, plus points either side of planet passes).
- `check_horizons.py` samples 16 points per leg and flags only at 0.05 / 0.15 AU (7.5 / 22 million km).
- So course corrections, sunlight-pressure drift and other unmodelled thrust between waypoints go unseen unless they're huge. Parker Solar Probe may be corrected only at its Venus flybys.
- **Goal:** test our physics against Horizons' dense track, keep paths sparse where the math already matches, add points only where it deviates, and record where and why.

**Scope:**
- Flights with a Horizons trajectory (`tools/horizons_ids.json`).
- Calculated pre-Horizons paths stay dashed estimates, checked against published events only (check 4 below).
- It edits v1's canonical `data/flights/`, so v1 improves too; v2 picks it up with a rebuild, and parity stays at 0 km.

### 7.1 The tool: `tools/fit_horizons_path.py <flight> [--tol-km N] [--report|--write]`
1. **Truth:** the dense Horizons vectors (position and velocity, Sun-centred, ecliptic J2000): 6-hourly, and hourly within a planet's sphere of influence.
   - Cached in a git-ignored `sources/horizons/fit_horizons_path/` (not committed).
   - The Horizons revision date is recorded so `refresh_check.py` knows when to refit.
2. **Model:** the engine run headless (Playwright, like `check_v2_parity.py`) gives our position and velocity at every truth time.
3. **Refine:** while any leg's error is over tolerance, add a waypoint at the worst point.
4. **Thin:** remove a waypoint if merging its two legs stays within tolerance. Points that mark real events (flybys, documented burns) are never removed. This can shrink files.
5. **Write** the legs plus the fields in §7.3; `--report` only prints.

**Tolerance: a mathematical error bound, not a screen-pixel rule** (maintainer, 2026-12-11: the data set is for others too, and their zoom and uses differ from ours). Each waypoint decision uses the first of these that binds:
1. **Floor, the source's own accuracy.** Horizons rarely states a spacecraft's position uncertainty, so the floor is inferred from what the header does say (reconstructed from tracking vs predicted) and from the planets' ephemeris (DE440/441) near flybys:
   - Tracked reconstructions are typically at the km level or better.
   - Predictions degrade with time from the last tracking, to thousands of km or more.
   - Where a mission's navigation paper gives a figure, cite it per flight (H4).
   Details: Fitting closer than Horizons' accuracy is meaningless. Tracked reconstructions are typically km-level; predictions after the last tracking much worse.
   - The floor is per segment, from the trajectory's header (fit-to-tracking date, prediction span), noted in the leg's `err`.
   - Past the floor, extra points add bytes, not truth.
2. **Relative position error, scale-free:**
   - **Default |Δr| ≤ 1×10⁻⁵ · r**, where r is the distance from the body the leg is centred on: the Sun for heliocentric legs, the planet for planet-centred legs.
   - That is an angular error of about 2 arcseconds as seen from the centre: ~1,500 km at 1 AU, ~600 km at Mercury, ~45,000 km at Neptune, ~40 m at 4,000 km from a planet.
   - The same rule holds at every distance and for any zoom or use, and it matches how two-body model error grows.
3. **Along-track timing:** |along-track error| / speed ≤ **60 s**, so event times (closest approach, perihelion, crossings) derived from the data are good to about a minute.
4. **Relative speed error:** |Δv| ≤ **1×10⁻⁴ · v** (~3 m/s at 30 km/s). Any implied speed change at a waypoint below that is treated as fitting noise, not a burn.

**The bounds are published:**
- The defaults are starting values, to be tuned from H1's Parker report (how many waypoints each bound costs).
- The values used, and the floor reached, are written into the data set's metadata and per leg (`err`). Users can see the guarantee and go to Horizons when they need tighter.
- The app's display uses the same data; it never sets the tolerance.

### 7.2 Checks (each with a tolerance; all reported per leg)
1. **Position error, split three ways:** radial (toward the Sun), along the path, and cross-track. The along-path error divided by speed is reported as a **timing error** ("model 40 min ahead").
2. **Speed** around the Sun, and relative to the planet at each flyby. A pure gravity assist should have equal arrival and departure speed relative to the planet, a built-in self-check.
3. **Forward horizon: how long our physics holds from each fix** (revised again 2026-12-11; replaces the error ÷ distance ratio, which is noisy just after a fix where the distance is small).
   - From each fix, take Horizons' full state (position and velocity) and propagate it forward with our model (two-body around the leg's centre). Find the time until the error first breaks a §7.1 bound: the **horizon**.
   - **It catches problems as they start:**
     - after a burn the velocity differs at once, so error grows linearly and the horizon is short;
     - steady forces (sunlight pressure near perihelion) grow error with t², giving a moderate horizon;
     - inside a planet's gravity well, two-body around the Sun fails almost at once, so the horizon collapses to hours. That marks the flyby zone automatically, to hand to a planet-centred leg.
   - **Placement rule:** the next fix goes no later than the horizon.
     - The stored leg stays a Lambert arc between two fixes, which pins both ends. For a steady unmodelled force, a two-ended fit's worst error is about ¼ of the forward error over the same span (a·T²/8 against a·T²/2).
     - So spacing fixes by the forward horizon meets the bound with margin, and no velocity needs storing.
   - **Where velocity comes from:**
     - The horizon test runs only in the build tool, which has Horizons' velocities from the dense download.
     - The app never propagates from a single point. Each leg is defined by two fixes and the time between them (Lambert), which fixes the orbit and so the velocity along it.
     - The stored `vel` (§7.3) is needed only where something propagates *from* a fix with no later fix to pin it: the end of a path (the coast for a craft with no further data), and a fix right after a burn that is the path's last.
   - **Recorded per fix:** the horizon (in days). It's published with the data, and the HUD Data layer can show it ("two-body holds 41 days after TCM-3"). Short horizons show where real forces beyond gravity act.
   - **The same horizon spaces the checkpoints,** so jumping to any date needs at most one horizon's worth of calculation from the nearest fix.
   - The mission-total distance stays only as the odometer readout (`cumKm`).
4. **Events against independent published sources,** not only Horizons: closest-approach times and distances, perihelion dates and distances (e.g. NASA's Parker perihelion list), SOI entry. Each is cited.
5. **Speed change implied at each waypoint** (the jump in velocity between the legs that meet there):
   - If it matches a documented burn (a TCM or deep-space manoeuvre), the waypoint gets the label `burn` and the source.
   - If it doesn't, it is flagged as a possible artefact.
   - The implied speed changes are summed and compared with the mission's published delta-v budget.

### 7.3 Data fields (store only what can't be calculated)
- **On every waypoint (checkpoints):** `cumKm` (distance travelled since launch) and `cumDvKms` (total implied speed change).
  - Readouts at any date are then "nearest checkpoint plus part of one leg", never a sum from launch.
  - Waypoints also restart the gravity-assist chain (`getGAChain` is built from launch today), so jumping in time reaches back only to the nearest checkpoint.
- **Only where our calculation misses tolerance:** `vel` (Horizons velocity, km/s) and `why` (`flyby` | `burn` | `drift` | `fit`, with a `src` for burns).
- **Per leg:** `err` (max km, of which radial / along / cross, timing in minutes, speed in m/s). This feeds the Data layer of the HUD Display menu (`docs/ux-plan.md` §3.1).
- **Not stored:** distance from Earth or the Sun, light time and speed. The engine calculates them from positions it already has.

### 7.4 Engine changes (in `engine/`, parity re-checked after each)
- Leg lookup in `computeMultiLegPosition` by binary search (Juno has 446 legs; it's a linear scan today).
- The gravity-assist chain restarts at a fixedPos waypoint.
- Readout helpers: `distanceTravelled(key, t)` and `implied delta-v` from the checkpoints; speed, light time and Earth distance from positions.

### 7.5 Work packages

| ID | Package | Depends on | Size | Status |
|---|---|---|---|---|
| H1 ☑ | `fit_horizons_path.py --report` (checks 1–3, 5) on Parker Solar Probe, the test case: how far off are we, where, and how many waypoints each bound in §7.1 costs | — | 1 | ☑ |
| H2 | Refine/thin + `--write`, the §7.3 fields, flight-file schema doc; Parker written and verified in v1 and v2 | H1 | 1 | ☐ |
| H3 | Engine: binary-search lookup, GA chain restart, checkpoint readouts; parity 0 km | H2 | 0.5 | ☐ |
| H4 | Check 4 (published events) table per flight, cited | H1 | 0.5 + per flight | ☐ |
| H5 | Roll out to every Horizons flight in batches of 3–5 (window-tail queue, §6 rules), worst-first by H1's report | H2 | per batch | ☐ |
| H6 | HUD Display menu readouts + Data layer in v2 (with Phase 3) | H3, P2.4 | 1 | ☐ |

**Order:**
- H1 and H2 come after Phase 2 closes (P2.5/P2.6) and before Phase 3's chapter work, since chapters use the same events.
- H5 runs as window-tail batches alongside the M-batches.

### 7.6 H1 findings (Parker Solar Probe, 2026-12-11; full report `docs/fit-reports/psp.md`)
- **The physics is wrong on the flyby legs, not the waypoint legs.**
  - The 96 tracked waypoint-to-waypoint legs have a median worst error of 36 km.
  - The three Venus-to-Venus patched-conic legs (2018–2021, 2–3 orbits each, no waypoints) are off by 4–11 million km, worst at perihelion 2020-06-07. They passed `check_horizons` only because its flag is at 0.15 AU (22 million km).
  - Legs pinned to Venus are off by 0.8–3.4 million km and 8–32 h, because flybys sit at midnight while the real closest approaches are 3–20 h later, and our analytic Venus is 1,500–12,000 km from JPL's.
- **Time-scale bug, which affects every flight built with these tools:**
  - `split_leg_horizons.py` and `extend_path.py` fetch Horizons positions in TDB (Horizons' default) and store them under UTC dates, so every waypoint is ~69 s late (~13,000 km at Parker's perihelion).
  - The other tools already pass `TIME_TYPE=UT`.
- **Horizons has defects of its own:**
  - the current Parker revision returns frozen and then all-zero states from 2026-11-16 to 2027-04-05;
  - an 88 m/s kernel seam at 2025-06-25.
  - Data must be screened before any waypoint is written.
- **The predicted part goes stale:** Parker's planning trajectory moved by up to 1 million km (91 min by 2029) since the 11-28 pull.
- **`refresh_check.py` misses Parker's fit date** ("Fit to post-launch tracking data through" doesn't match its pattern).
- **Waypoint cost** (today 175):
  - 1e-5·r alone: 148;
  - 60 s alone: 136;
  - 1e-4·v: ~1,390, almost all inside Venus approaches;
  - all three, with flyby zones handed to planet-centred legs: 350.
- **Real burns detected:** Horizons' own track shows 12 steps (7.55 m/s); 3 match published NASA course corrections (Aug 2018, Dec 2019, May 2021).

**H2 changes (replacing the original H2 scope):**
1. Fix the time scale first:
   - `TIME_TYPE=UT` in `split_leg_horizons.py` and `extend_path.py`;
   - refit existing waypoints, for Parker in H2 and for every Horizons flight in H5 (the fix is in the tools; each flight's data changes when it's refit).
2. Flybys at the hour-precise closest approach from Horizons:
   - the legs either side pinned to Horizons' craft position, not our analytic planet;
   - the ~0.05 AU flyby zone given to planet-centred legs, or a relaxed speed bound there.
3. Replace multi-orbit patched legs with waypoint chains.
4. **The predicted part** (after the fit-to-tracking date): fitted to a coarse rule only, marked as a prediction, refit whenever `refresh_check` sees a new revision.
5. Screen the Horizons data before writing anything:
   - skip frozen or zero rows;
   - put waypoints at kernel seams so an arc never spans one.
6. Default bounds: position 1e-5·r plus timing 60 s. The speed bound starts at 1e-3·v and is tuned after item 2.
7. Fix the `refresh_check.py` fit-date pattern.
8. `check_horizons.py` thresholds: replace the 0.05 / 0.15 AU flags with the §7.1 bounds, so this can't hide again.

---

## 8. Data provenance, reproducibility, and physics upgrades (maintainer, 2026-12-11)

**Principle:** the mission data set is a source for other people. Each value must say:
- what came from JPL Horizons, with when and how it was fetched;
- what we calculated, and with which engine version and tool version.

Anyone must be able to reproduce our numbers and test our methods. Somewhat larger files are acceptable for this. This supersedes "store only what can't be calculated" (§7.3) for source data; derived values may still be recomputed.

### 8.1 Two layers in each flight's data

**Source layer: values as received, never altered.**
- Every fix stores Horizons' full state at that instant: position and **velocity**, with the epoch in both TDB (Horizons' native) and UTC.
- Each fix also records:
  - frame (ecliptic J2000), centre, units;
  - target ID;
  - Horizons revision date, kernel (SPK) name, and its tracked / predicted span ("fit to tracking through ...");
  - fetch timestamp;
  - the exact query (API parameters).
- Non-Horizons sources (NSSDCA orbit figures, Siddiqi, NASA SPDF for Helios) get the same treatment: the value, citation and page, fetched date.

**Derived layer: values we calculated, each stamped with how.**
- Legs, flyby elements, `cumKm`, `cumDvKms`, implied speed changes, horizons and `err`.
- Each is stamped with:
  - `engine` version (semver in `engine/VERSION`, bumped on any physics change);
  - tool name and git commit;
  - tolerance settings;
  - the force model used (§8.3).

### 8.2 Keep it light: incremental pulls, a periodic full audit, no dense archive (revised 2026-12-11)
**What is kept as source data:** only the fixes (Horizons' position and velocity at each waypoint, with provenance). That is a few hundred rows per flight.
- The dense download used to fit and check them stays in the local git-ignored cache. Only its revision and checksum are recorded.
- **Consequence:** legs are exactly reproducible from the fixes plus the engine version. Error and horizon figures can be re-derived against Horizons, matching exactly while the recorded revision is current.

**Routine pull (incremental):**
- Re-fetch only from the previous "fit to tracking" date onward: the predicted part, which becomes newly tracked, and the new future.
- Replaced fixes keep a history entry: the old value, its revision, and the date replaced.
- Each fix records the revision and date it was last updated.
- H1 supports this: of Parker's 59 fixes that moved in two weeks, all 59 were predicted points and none were tracked; tracked fixes matched today's Horizons at a median of 0 km.

**Full audit (periodic, e.g. yearly per flight, or when a check finds a moved tracked fix):**
- Re-fetch the whole record from the latest Horizons revision, catching any refit of earlier tracked data.
- Every routine pull also spot-checks a few old tracked fixes, so an earlier correction triggers an audit.

**Hosting (maintainer, 2026-12-11):** GitHub Pages only, from this public repo, which is the master record; its history is the audit trail. No Zenodo, and no other CDN or object store for the app.
- jsDelivr remains only a way *others* may choose to load `engine/` from the public repo; the app doesn't depend on it.

**Size:**
- Tracked files are 45.7 MB today: images 30.0, flights 7.2, v2/data 5.8.
- Velocities and provenance at fixes add about 1–2 MB raw.
- **Images stay as they are:** small thumbnails in the repo, each borrowed from its owner, with a citation and a link out to the full-quality source, following the owner's usage terms.
  - Where an owner doesn't permit reuse, the entry is a text-only link (no copy in the repo).
  - `tools/audit_images.py` checks this; keep it at 100%.
- **`tools/reproduce.py <flight>`** rebuilds a flight's derived layer from its fixes and the recorded engine version. It must match exactly or list every difference, and it runs in the checks so engine changes that alter data are caught and versioned.
- **Data set releases are versioned** (`data-YYYY.MM.DD`) with a changelog of what was re-pulled (Horizons revisions) and what was recalculated (engine version).

### 8.3 Physics engine upgrades (engine/, each behind parity checks and an engine version bump)
1. **A numerical integrator** (`propagate(state, t, forces)`, adaptive step, e.g. RKF78 or DOP853) alongside the closed-form two-body solution, used in the build tools and on demand in the app (cached per leg).
2. **Gravity wells:** planets as point masses perturbing heliocentric motion (n-body on top of our ephemeris), replacing patched conics where they fail (H1: Parker's Venus legs).
   - Prerequisite: planet positions near flybys must be good enough. H1 found our analytic Venus 1,500–12,000 km from JPL's DE441.
   - Options: higher-accuracy planet series, or Chebyshev fits of DE440 planet positions stored as source data for flyby windows.
3. **Solar radiation pressure:** a "cannonball" model (force ∝ C_r·A/m / r²).
   - C_r·A/m comes from a published value where one exists, otherwise from a fit to Horizons over a quiet tracked span.
   - It is recorded as a fitted parameter with its span, so later refits are traceable.
   - Averages hold over time, as the maintainer noted. Perihelion pushes (H1: 1.7–2.1 m/s per Parker perihelion) are where it matters most.
4. **Optional later:** relativity (matters for Parker and Mercury orbiters), Earth–Moon detail.
5. **Effect on the data:** better physics means longer forward horizons (§7.2, check 3), so fewer fixes are needed. Every fix, horizon and error figure says which force model produced it.

### 8.4 Power-user exposure
- **A "Data provenance" card per flight** (in the HUD Display menu's Data group, and in the mission card's Sources section). It shows:
  - Horizons target and revision, kernels, tracked vs predicted spans, fetch date;
  - number of fixes, worst error per leg, shortest horizons and why (burn, flyby, sunlight pressure);
  - engine version and force model;
  - links to the Horizons query and the archived snapshot.
- Hidden in the Simple preset.

### 8.5 Work packages

| ID | Package | Depends on | Status |
|---|---|---|---|
| D1 | Schema: source/derived layers (+ rule: code commits first, data pulls/fits in later separate commits; writers refuse a dirty engine/ or tools/), provenance fields, `engine/VERSION`; schema doc in `data/README.md`. **Decide before H2 writes anything.** | — | ☑ spec in data/README.md; tooling in H2 |
| D1b | Schema 2 for non-Horizons sources (published elements/events as source values; calculated waypoints with generator), engine uses (fix vel for coasts, GA chain restart at fixes, checkpoints), leg `model` for E1–E3; v2 build `prov/` tier + `loadProv`; block renamed `calculated` | — | ☑ |
| E0 | Engine: **the Moon's rate bug: fixed 2026-12-13** (v1 PR #54, Meeus ch. 47 mean elements; max error 811,000 → 15,000 km; STEREO flybys re-anchored on Horizons; v2 branch v2/moon-fix to merge). Was (found in PL1, 2026-12-12): `computeSatelliteOffset` uses the sidereal period for the mean anomaly and the 8.85-yr apsidal period for ω, so the Moon's mean longitude drifts ~0.058°/day; correct only near 2000, off by up to 810,000 km (2.1 × r). Affects the Earth view and lunar flybys (STEREO). Same code in v1; fixing it changes v1's drawing. Engine: hyperbolic `computeFlightVelocity` sign **fixed 2026-12-11** (engine 0.5.0; v1 PR #51; no drawn path changed in either app). Also: coast from last fix `vel`; GA chain restart at fixes; checkpoint readouts; `ENGINE_VERSION` export (needed before H2' writes data) | D1b | ☐ |
| D4 | **Launch site + launch time per flight** (data, later): fill `launchSite` and launch UTC to the second for every flight from NASA NSSDCA spacecraft records (already cached by `tools/check_nssdca.py`; cite each), Siddiqi as a cross-check. Replaces P3.1c's fallbacks (`site: assumed` = agency's usual site for the era; `time: inferred` = time when the site rotates into the departure plane). Sites table: `data/catalog/launch_sites.json` (finite list, cited). | P3.1c | ☐ |
| D2 | Incremental pull + fix history + audit spot-checks in `fit_horizons_path.py` / `refresh_check.py` (no dense archive) | D1 | ☐ |
| D3 | `tools/reproduce.py` + check (from fixes + engine version) | D1 | ☐ |
| E1 | Integrator in engine/ (two-body only at first; must match Kepler to numerical precision) | — | ☐ |
| E2 | Planet point-mass perturbations + better planet positions near flybys | E1 | ☐ |
| E3 | Solar radiation pressure, with fitted C_r·A/m per craft | E1 | ☐ |
| H2' | H2 as revised (§7.6), writing the D1 schema; Parker first | D1, D2 | ☐ |
| V1 | Data provenance card in v2 (with the HUD Display menu, H6) | D1 | ☐ |

**Order:** D1 → D2 → H2' (Parker) → D3 → E1 → E2/E3, refitting with longer horizons. V1 comes with Phase 3.

**Whose data this is (maintainer, 2026-12-11):**
- The trajectories, images and texts are borrowed: from JPL Horizons, NASA, ESA, JAXA, Siddiqi, Wikipedia and others. Each source's terms apply to its values.
- Our own contribution is the selection and curation, the calculated (derived) layer, the tools and the engine.
- So any licence we choose covers only that contribution. The data set README must state each source's terms and credit them; it must not relicense borrowed material.

**Open decisions for the maintainer:**
- A licence for our own code and derived data (not urgent: v2 working comes first).

---

## 9. Phase 3: mission mode, system views, Missions tab (started 2026-12-11)

**Contracts.**
- **State** (`state.js`, added by main): `chapter`, `display`, `displayOpts`; `scope` gains `'system:<Primary>'`.
- **Render (agent "render3"):**
  - **System view as a scope:** when `state.scope === 'system:P'`, the view draws P's system: the primary, its moons and their orbits, and the selected flight's planet-centred legs plus fitted orbit phases. Port v1 PLANET SYSTEM VIEW (app.js ~8926–9266) and `drawSystemFrame` (10056–10398). Leaving it returns to the solar scope with the selection kept.
  - **Data:** `onNeedParts(fn)` receives request objects `{key, part: 'sys', primary}` / `{key, part: 'orbit', primary, years}`; render still never fetches. `onNeedData` (paths) is unchanged.
  - **Insets:** `setInsets({top, right, bottom, left})` (CSS px) so framing centres on the visible area above and beside the sheet.
  - **Mission dimming:** in `mode === 'mission'` other flights are dimmed and the small-body clutter is off.
  - **Desktop hover highlight:** `pick` on pointer move, with no state change.
  - Chapter camera presets are not needed: the shell calls `camera.frameFlight` / `frameBody`.
- **Shell (agent "shell3"):**
  - **Mission mode lock:** a 🔒 chip in the HUD and an exit button. In mission mode a canvas tap never changes the selection: a tap near a body on the route offers "go to chapter / open card", any other tap shows a brief "🔒 locked" hint. Back exits.
  - **Disambiguation picker** (explore mode): when `hits` has more than one candidate within the radius, show a small list, never a guess.
  - **Chapter bar:** generated chapters per flight (launch, cruise legs, each flyby / arrival / orbit insertion, end) from the index plus engine timeline helpers (`v2/src/ui/chapters.js`), with prev/next and tap-to-jump. A flyby chapter at a primary that has system data sets `scope: 'system:P'`.
  - **Scope chip:** shows and switches the scope (Solar System, the system of the locked body or chapter).
  - **Missions tab:** search (name, aka, agency, target) plus filter chips (agency, target, decade, status), alphabetical, a row tap selects. From the index only.
  - **HUD Display menu (H6, first cut):** ⚙ sheet with presets plus toggles stored in `display` / `displayOpts` and localStorage, and readouts for date, speed and distance from the Sun of the selected craft (engine positions; speed by finite difference until the engine helper exists).
  - **Gap fixes from P2:** speed long-press slider, landscape drawer closes on outside tap.
- **Main:** integration, `onNeedParts` → `loader.loadSystem` / `loadOrbitYears`, checks.

| ID | Package | Owner | Status |
|---|---|---|---|
| P3.0 | state keys + contract | main | ☑ |
| P3.1 | System view scope, onNeedParts, insets, mission dimming, hover | render3 | ☑ 9d4f901 |
| P3.2 | Mission lock, picker, chapter bar, scope chip, Missions tab, Display menu, P2 gaps | shell3 | ☑ |
| P3.3 | Integration + checks | main | ☑ |

### 9.5 Maintainer feedback, round 1 (emulator test, 2026-12-11)

| # | Area | Feedback | Planned change | State |
|---|---|---|---|---|
| F1 | HUD | The date appears twice: the date chip, and again in the UTC readout below. | One date display: the HUD chip. The readout drops it (or shows only the time part when useful). | ☑ |
| F1b | HUD | Mobile landscape: "N missions active on <date>" repeats the date. | The active count sits beside the HUD date chip; the Now heading drops the date. The date shows once on every viewport. | ☑ |
| F2 | HUD | UTC minutes are meaningless at 1 yr/min and similar speeds. | Date/time precision follows the speed: date only at ≥ 1 day/s, hours at hour scales, minutes and seconds only at slow speeds. | ☑ |
| F3 | HUD | The speed chip cycles through every speed. | A select box (native `<select>`), so the user picks directly. | ☑ |
| F4 | HUD | Speed doesn't adapt when the view changes (Voyager 1 at Jupiter: months/s is useless; the craft is in the system briefly). v1 adjusts speed on system switch. | Port v1's speed adjustment on scope change (system view entry picks a speed suited to the time in the system; leaving restores). | ☑ |
| F5 | HUD | The scope (system) selector looks broken in the solar view with nothing selected. | Disable it when it can't do anything, or make it work; never a dead control. | ☑ |
| F5b | Layout | The ^ chevron and × sit top right on mobile, away from the info panel they control; × expands the panel instead of minimizing it. | Move them into the panel header; × minimizes (peek), ^ expands. | ☐ |
| F6 | Date sheet | The date repeats many times; there's both a picker and an exact-entry field. | Keep only the date picker (native date input, so the device's locale decides how dates are typed); drop the exact field and the repeats. Supersedes the earlier ISO-entry rule for v2. | ☑ |
| F7 | Now tab | Advertises "now" but is full of tutorial-like buttons. | Now shows what's active now. First-run help becomes game-style hints: a highlight or pulse on a control the user hasn't tried yet, cleared once used (localStorage), not buttons in the tab. | ☑ |
| F8 | Now tab | Decade chips jump to e.g. 1960 and say nothing is active; users want what launched or flew in that decade. | Hide the decade chips for now. Later feature (not now): a decade summary of who was doing what. | ☑ |
| F9 | Now tab | The featured list (Voyager, Cassini, Curiosity, New Horizons) has no stated reason and doesn't change with the date; it doesn't belong in "Now". | Remove it from Now. A future guided-tour or featured area may reuse it, with a reason per mission. | ☑ |
| F10 | Chapter bar | Chapter chips are pills; vertical padding wastes viewer space. | Rectangles with small rounded corners and less vertical padding; 44px touch target kept via the hit area, not visible height. Bar height measured before and after. | ☑ |
| F11 | Chapter bar | No clear title for the mission being followed. | The flight's name and colour dot on one compact line at the chapter bar, with the current phase; tap opens the Mission card. | ☑ |
| F12 | Wording | "Chapters" is the wrong noun. | User-visible text says "phases" (mission phases: launch, cruise, flyby, orbit, interstellar); internal names (`chapter` key, URL param) unchanged. | ☑ |
| F13 | Cards | Missions mention each other with no link (Hera says it follows up DART; Pioneer 11's 1979 Saturn ring-plane crossing informed Voyager 2's route). | **Links between missions:** (1) in card text, a mention of another catalog mission's name or `aka` becomes a link that opens that mission's card (built at data-build time into the info file as link spans, so no matching runs at boot; whole-word, longest name first, skip the card's own mission); (2) an explicit `related` list in the flight file (`{key, relation: "follow-up of" / "preceded by" / "sister craft" / "informed route of", source}`), shown as a "Related missions" row in the Mission card, cited. Start with Hera ↔ DART and Pioneer 11 → Voyager 1/2; fill the rest in the full audit (docs/flight-audit-checklist.md §1). | ☐ |
| F14 | Sources | URLs in sources show as plain text (Hera's sources: several URLs to select and copy by hand); citations follow no standard. | (1) **Every URL is a link.** External links open in a new tab, marked: a ↗ icon plus visually hidden "(opens in a new tab)" text (WCAG G201), `rel="noopener noreferrer"`. Reason: v2 is an app with state in the URL; leaving it mid-mission on a phone is the worse outcome, and the marker keeps it predictable. In-app links (mission and body cards) stay in the same view. (2) **Citations in AAS style** (American Astronomical Society journals: author–year, as used across astrophysics and NASA ADS), with DOI or ADS bibcode links where they exist; web pages as author/organisation, year, title, site, URL, accessed date. Applies to card Sources, `sources.html` and docs/CREDITS.md; the data files store structured fields (authors, year, title, venue, doi, bibcode, url, accessed) so any style can be rendered. Hera first as the test case; the rest in the full audit. | ☐ |
| F15 | Tab bar | Tapping the active tab does nothing. | Tapping the active tab closes the panel (phone: sheet to peek; landscape/desktop: drawer closed); tapping it again reopens. | ☑ |
| F16 | Panels | Panels need a clear close, gestures, sizing. | Every panel has a visible × (close) in its header. Gestures: swipe left closes the side drawer (landscape/desktop), swipe down lowers the sheet (already), both with a visible alternative. Side drawer width resizable by a drag handle (keyboard-operable, remembered in localStorage), plus a full-screen ⇄ panel toggle. | ☑ |
| F17 | Camera | No camera control without multi-finger gestures (desktop emulators, limited mobility, switch or keyboard users, screen readers). | On-screen camera controls: zoom +/−, rotate ←→↑↓, pan, reset/recentre, each a labelled ≥44px button and keyboard-operable (arrows, +/−, 0); collapsible into one "camera" button; announced state for screen readers (what's in view, scale). | ☑ |
| F18 | Hints | Tips can't be turned off. | A "Tips" on/off toggle (More tab and the ⚙ menu), remembered; off hides all hints. | ☑ |
| F19 | Hints | Tip timing is wrong: after tapping a mission, a tip about the Missions tab appeared. Cause: hints.js shows the next unseen hint in a fixed list 4 s after the previous one clears, regardless of what the user is doing. | Hints become **context-aware**: each hint has the context it belongs to (Now list, mission mode, system view, …) and a trigger (e.g. idle there for N s without having used the control). No hint right after an action, or for a context the user isn't in; mission-mode hints (phase bar, ×, ⓘ) appear only in mission mode. | ☑ |
| F20 | Help | A first-time visitor gets no "what is this?" | A short **"What is this?" intro** on first visit: one card, 2–3 sentences (a map of every spacecraft sent beyond Earth orbit since 1958, real trajectories from NASA/JPL data; follow one, travel in time, explore planets), with "Start exploring" to dismiss; shown once (localStorage), respects the Tips toggle (F18), never blocks the view for returning users. A **? help menu** (a ? button in the HUD or More) opens it again, plus: how to use the controls (gestures and the on-screen camera buttons, F17), what the colours, dashed lines and markers mean, the Tips toggle, and Sources/About. Copy uses the findability synonym clusters (ux-plan §3.11). | ☑ |
| F21 | Bug | Voyager 1 on 2026-12-11 shows at 54.5 AU with speed 0.00 km/s (really ~170 AU, ~17 km/s). Cause: its legs end in 1994 (where it leaves the Sol view); v2's `flightPositionAt` keeps returning the last leg's end after that, and v2 doesn't apply v1's "leaves the Solar System view" cutoff. Same for Voyager 2, Pioneer 10, New Horizons (the flights with a `heliospherePath`). | (1) The solar view hides a craft past its Sol-view cutoff, as v1 does; the cutoff date goes in the index (no helio fetch needed). (2) Readouts and mission mode past the cutoff use `helioPositionAt` / the heliosphere path, loading the helio tier (15.6 KB gz) when such a flight is selected. (3) `getCraftVelocity` past the cutoff from the heliosphere path. (4) Check: Voyager 1 at 2026-12-11 reads ~170 AU and ~17 km/s; not drawn in the solar view. **Fix first when work resumes.** | ☑ |
| F22 | Heliosphere view | On phones, v1's right-aligned crossing labels ("Termination shock · V1 2004-12-16 · 94 AU") are clipped at the left edge, and labels near the Sun overlap (Voyager 1 / Pluto orbit / 1 AU / 10 AU). | Labels kept on screen (flip side or shorten on narrow screens: "TS · V1 · 94 AU"), collision-avoid craft labels against ring and orbit labels, ring labels hidden when they'd overlap. | ☑ |

Also from this round: New Horizons' path after Jupiter was blank (engine 0.6.0 fix, ☑).

Later features noted from this round (not scheduled): decade summary (F8); guided tour / featured missions with reasons (F9).
