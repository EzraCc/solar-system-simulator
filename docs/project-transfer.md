# Solar System Orbital Mechanics Visualizer — Project Transfer Document

**Generated:** 2026-06-18  
**Transferring from:** Claude (claude.ai conversation, multi-session)  
**Transferring to:** Claude Code or Cowork  
**Purpose:** Full context, decision history, and current state for continued development

> **STATUS (updated 2026-08-01): Historical/archival.** This document captures
> the project's state as of the initial claude.ai→Claude Code transfer
> (single-flight-arc model, 3 missions, no gravity assists). Nearly everything
> in this file's own Section 7 backlog has since shipped — see the per-item
> status notes added there, `docs/gravigram-spec.md` (its gravity-assist
> chain trajectory feature is implemented; note that doc's own name is a
> misnomer — see its top banner, "gravigram" properly refers to an
> unrelated, unbuilt net-force/momentum teaching visual), and
> `CHANGELOG.md` for what actually happened. Sections 1–6, 8, and 9 below are
> kept as-is for their still-accurate architectural/decision-rationale content
> (Lambert solver flow, Y-flip convention, lazy-solve contract, etc.), but
> file paths and line counts in Section 2 predate the `src/js/`, `src/css/`,
> `data/flights/` reorganization — see the current `README.md` "Project
> structure" section for the real layout. Section 10 (unrelated personal
> research notes) and Section 11 (a session transcript path that no longer
> exists on disk) have been removed as out of scope for this file.

---

## 1. What This Project Is

A browser-based 3D solar system orbital mechanics visualizer built as a multi-file web app (HTML + CSS + JS + per-flight JSON data files). It uses real Keplerian physics throughout — not a cartoon representation — with real orbital elements sourced from authoritative data, a universal-variable Lambert solver for flight trajectories, and verified numerics throughout.

**Original direction (dropped 2026-11-17):** The project started as the intended physics layer for a cargo/logistics game between planetary bodies. That's no longer the goal — the maintainer confirmed the project has since become something else — so don't treat a gameplay layer as planned work or design toward it.

---

## 2. Current File Stack

After the file-split refactor completed at the end of this session, the project lives at:

```
index.html              — markup only, no inline CSS or JS
style.css               — 205 lines, all visual styling
app.js                  — ~1941 lines, all simulation logic
flights/
  manifest.json         — ordered list of flight keys (the only place flight inclusion is declared)
  curiosity.json        — per-flight data file
  perseverance.json     — per-flight data file
  akatsuki.json         — per-flight data file
```

**Delivered as:** `solar-system-split.zip`

**Important:** Because `app.js` uses `fetch()` to load the flight files, the app must be served from a local HTTP server. Opening `index.html` directly as a `file://` URL will block the fetch calls with a CORS error. Use `python3 -m http.server` or equivalent.

---

## 3. Physics Architecture

### 3.1 Coordinate System

- Heliocentric, ecliptic plane
- Units: AU (positions), days (time)
- Origin: Sol at `[0, 0, 0]`
- Epoch: J2000 (2000-01-01T12:00:00Z)
- Time variable throughout: `daysSinceJ2000` (a float)

### 3.2 Planet Positions — Keplerian Propagation

All 8 major planets use real orbital elements (`PLANET_ELEMENTS` in `app.js`). Position at any time is computed via `computeStateVector(elements, daysSinceEpoch)`:
1. Advance mean anomaly M from epoch
2. Solve Kepler's equation iteratively (`solveKepler`, Newton-Raphson)
3. Compute position in orbital plane
4. Rotate by argument of perihelion (ω), inclination (i), longitude of ascending node (Ω) via 3-2-3 Euler rotation

### 3.3 Moon Positions — Satellite Offsets

Earth's Moon, Phobos, and Deimos use `computeSatelliteOffset(elements, daysSinceEpoch)`:
- Same Kepler propagation as planets
- Result is an **offset from the primary**, not absolute heliocentric position
- Moon has real precessing node (`nodalPeriodDays: 18.61 * 365.25`) and precessing perigee (`apsidalPeriodDays: 8.85 * 365.25`)
- Moon inclination is 5.145° — real, not flat — verified numerically to produce ~35,000 km Z-swing
- Final position: `buildSatelliteAbs()` adds the primary's heliocentric state

### 3.4 Flight Trajectories — Lambert Solver

Flights (real interplanetary missions) use a universal-variable Lambert solver:

**Data flow for a given flight key:**
1. `getFlightDates(key)` — cheap, pure date arithmetic only. Returns `{launchDays, arrivalDays, tofDays}`. Uses `daysSinceJ2000()` on the raw JSON's `launchDate`/`arrival` fields. Memoized. **Never triggers the Lambert solve.**
2. `getSolvedFlight(key)` — expensive, deferred. Calls `computeStateVector()` for both planets at launch/arrival, determines sweep direction (Type-I vs Type-II from actual geometry via cross-product check), calls `solveLambertUniversal()`, then `stateVectorToElements()` to convert the result into Keplerian elements. **Memoized — only runs once per flight per session.**

**Laziness contract (critical for scalability):**  
`getSolvedFlight` is only called when a flight is either (a) explicitly selected by clicking it, or (b) the simulated date falls within its `launchDays..arrivalDays` window and the render loop actually needs to draw its arc or compute its spacecraft marker position. The visibility gate (`isFlightVisible`) uses only `getFlightDates` — it never triggers a solve.

**Adding a flight:** Drop a new JSON file in `flights/` matching the schema (see Section 5.2), add its key to `flights/manifest.json`'s `order` array. No JS changes needed.

**Catalog update cycle — checking for new launches:** This catalog is manually curated against real missions, so it drifts out of date as new spacecraft launch. There's no automated feed; each update is a manual pass. To bring it current:

0. **Run `tools/refresh_check.py` first** (added 2026-11-25). It's a read-only report: which Horizons trajectories were revised since the baseline in `tools/horizons_baseline.json` (revision date, trajectory kernels, "data fit through" line), which dated `statusNote` placeholders have passed or are marked planned/estimated, and which `ongoing` timeline entries to confirm. After the pass, run it with `--update-baseline --log "what changed" --pr "#N"`: that resets the baseline, adds the pass to `docs/data-pulls.md`, and refreshes the data-pull block in `docs/TODO.md` (a "pull due" item appears there once the last pull is more than 10 days old). Fitted planet orbits (`planetOrbit`) end at a fixed date; extend them without refitting history with `tools/build_orbit_phases.py <flight> --primary <planet> --stop <date> --append`.
1. **Find the cutoff.** Look at `manifest.json`'s `order` array — it's kept in strict launch-date order, so the last entry (before whatever this update adds) is the most recent mission already covered, and that mission's own launch date is the "since" boundary for this pass. As of 2026-11-25 the last entry is **MMX (launched 2026-10-19)**. The last pass was **2026-11-25** (no new interplanetary or L1/L2 launches since 2026-11-17); the next update should check from 2026-11-25 forward. (Note that MMX was already in the catalog as a pre-launch placeholder, so "last entry" and "last pass date" can differ; record the pass date here each time.)
2. **Search for what launched since then.** Wikipedia's `<year> in spaceflight` page (e.g. `2026_in_spaceflight`) and its quarterly `List of spaceflight launches in <months> <year>` sub-pages are the fastest single source — they list every orbital launch with payload names, so scan for anything headed beyond Earth orbit. Cross-check any hit against the agency's own mission page (NASA/ESA/JAXA/ISRO/CNSA/etc.) for exact launch date, launch vehicle, mass, and destination.
3. **Scope: what counts as catalog-worthy.** Historically this meant "leaves Earth's SOI toward another body" (a planet, moon, asteroid, or comet) — pure Earth-orbit science satellites (astrophysics telescopes, Earth-observation, most heliophysics missions in a conventional Earth orbit) were out of scope. **This was deliberately broadened on 2026-08-30** to also include Earth–Sun L1/L2 station-keeping observatories (Roman was the first addition under the new scope) — a genuine three-body-adjacent trajectory with its own transfer dynamics, not "just" an Earth-orbit satellite, and one this simulator already models correctly (see the `Earth_L2` handling used by ESCAPADE's loiter leg). When scanning for new launches, missions headed to Sun-Earth L1 or L2 are now in scope too, not only interplanetary departures.
4. **Refresh in-flight missions, not just new launches.** Each pass should also revisit every `En Route` flight's estimated dates and placeholder flyby altitudes (search each `statusNote` for "estimate", "placeholder", "pending"). JPL Horizons is usually the best single source: most active NASA/ESA/JAXA missions publish a predicted trajectory there (IDs in `tools/horizons_ids.json`), from which arrival/rendezvous dates can be read directly (spacecraft-to-target distance over time) — that's how Hera's 2026-10-29 Didymos arrival, ESCAPADE's real flyby/Mars dates, and MMX's ~2027-08-31 Mars arrival were pinned down in the 2026-11-17 pass.
5. **A mission that hasn't reached its destination yet is still worth adding**, using an *estimated* arrival date sourced from the agency's own public statements (a stated transit duration, a targeted orbit-insertion date) rather than waiting for real trajectory data to become public. Flag the estimate explicitly in that flight's own `statusNote` (see MMX's and Roman's `statusNote` for the pattern) so a later pass knows to replace it once the real number is public — "update later with actuals" is the expected lifecycle for a just-launched mission's flight file, not a one-time placeholder to be forgotten.

**Known structural limitation — read before adding any long-duration Lambert leg:** `solveLambertUniversal` only ever solves a ZERO-revolution transfer (assumes the spacecraft takes less than one full lap around the Sun). If the real spacecraft actually took more than one lap, the solver doesn't error — it silently returns a different, wrong orbit shape that still satisfies the same two endpoints and time-of-flight (both Solar Orbiter's first leg and NEAR Shoemaker's post-Earth-flyby leg shipped with exactly this bug before being caught and fixed by splitting through real JPL Horizons waypoints — see `CHANGELOG.md`). Run `tools/check_horizons.py <flight>` against any new or edited flight that has a Horizons ID before considering it done — it compares the position the app actually renders against real ephemeris, leg by leg, and is the real verifier. If a leg is off by more than ~0.15 AU, `tools/split_leg_horizons.py <flight> <leg>` splits it through real waypoints automatically. `tools/check_lambert_sweep.py` remains as a cheap screen for flights with no Horizons coverage; see `tools/README.md` for both tools' limits.

### 3.5 Camera / Rendering

- Camera is yaw + pitch rotation around the scene origin (Sol)
- `rotateWorld(x, y, z)` → camera space
- `worldToScreen(x, y, z)` → `[screenX, screenY, rz]`
  - Screen Y is **flipped**: `cy - ry * pxPerAU` (increasing world Y = upward on screen = decreasing pixel Y)
  - This flip must be accounted for anywhere that converts a world-space direction vector to screen space (e.g., the lighting direction for sphere shading)
  - **`rz` is depth, growing away from the viewer.** It is the *negated* third rotated axis: with x right and y up, the viewer sits on the +z2 side (the default view looks down from ecliptic north; orbits run counterclockwise). Draw order is largest `rz` first. Before 2026-11-25 the sign was the other way, which mirror-imaged every overlap; don't flip it back (see the comment on `rotateWorld`).
- Zoom: `pxPerAU`, range 2–20,000. Ceiling was raised from 4,000 this session to make the Moon's orbital inclination visually perceptible
- Camera follow: when a body is locked (`lockedBodyName`), `camX`/`camY` are adjusted each frame to keep the body centered

### 3.6 Sphere Rendering

Bodies are drawn as lit, optionally textured spheres by `sphereGL` (the SPHERE RENDERER section of `app.js`), a small offscreen WebGL canvas copied into the 2D canvas with `drawImage` at the point in the depth-sorted draw order where the disc belongs. Per pixel, the fragment shader casts a ray into the body's own frame, hits the (oblate) spheroid, samples the equirectangular map at that latitude/longitude, and lights it by the angle to Sol, so the terminator is exact for any Sun/camera geometry.
- Orientation: `BODY_ROTATION` (IAU WGCCRE 2015 pole and prime meridian) for planets via `iauBodyAxes`; tidally locked moons via `lockedMoonAxes` (pole = orbit normal, prime meridian toward the planet).
- Maps: `data/images/textures/`, built by `tools/build_textures.py`, listed with credits in `data/images/textures/manifest.json` (loaded as `TEXTURE_INFO`). Credits are shown in the info panels and in `docs/CREDITS.md`.
- Extras: Saturn's ring shadow on the planet (shader), the planet's shadow on the rings (2D ring sectors), limb darkening for the giants, thin atmosphere halos (`ATMOSPHERES`).
- Fallback: `drawBody`'s offset radial gradient (the earlier shading) when WebGL is unavailable, for bodies under 4 px, and for Sol (flat fill plus glow).

---

## 4. UI Architecture

### 4.1 Panels

All panels are `<div class="panel">` positioned via CSS. Active panels:
- `#legend-panel` — collapsible Planets and Flights accordion groups
- `#date-panel` — date display/edit with toggle state (Edit ↔ Go to date + ✕)
- `#time-panel` — speed slider + Play/Pause
- `#locked-panel` — info panel for the currently-tracked body or flight
- `#camera-controls` — Reset view + Stop tracking buttons
- `#scale-toggle-panel` — "Compare true sizes" toggle
- `#size-compare-panel` — true-scale diameter bar

### 4.2 State Variables (key globals in the IIFE)

| Variable | Type | Role |
|---|---|---|
| `simDate` | `Date` | Current simulated date |
| `paused` | `bool` | Whether the simulation is advancing |
| `lockedBodyName` | `string\|null` | Name of currently tracked body (or null) |
| `selectedFlightKey` | `string\|null` | Key of currently selected flight (or null) |
| `pxPerAU` | `float` | Current zoom level (2–20,000) |
| `yaw`, `pitch` | `float` | Camera rotation angles (radians) |
| `camX`, `camY` | `float` | Camera pan offset (screen pixels) |
| `renderedBodies` | `array` | Populated each frame; used for hit-testing |

### 4.3 Critical State Rules

**`lockedBodyName` and `selectedFlightKey` are mutually exclusive in practice:**  
Locking a body (any planet, moon, or Sol) clears `selectedFlightKey` — *unless* the lock came from `selectFlight()`'s own internal call, which passes `{preserveFlightSelection: true}` to `lockBody()` to avoid immediately clearing the selection it just set.

**`setPaused(value)` is the single source of truth for date-edit mode:**  
It controls: the `paused` flag, the Play/Pause button label, the date input's `readOnly` state, and the visibility of the Edit vs. (Go-to-date + ✕) button groups. Nothing else should toggle these directly.

**`isFlightVisible(key, daysSinceEpoch)` is the single gate for flight rendering:**  
All arc-drawing and marker-placement code checks this first. It uses `getFlightDates()` only (cheap). Any code that then needs the solved trajectory calls `getSolvedFlight()` after the gate passes.

### 4.4 Legend Architecture

Two separate builder functions:
- `buildLegend()` — planets + moons. Moons appear as indented accordion rows only when their parent planet is `lockedBodyName`
- `buildFlightsLegend()` — flights. Reads `FLIGHTS_RAW[key].name` only, no solve triggered

Both call `buildLegend()` via `lockBody()` when the locked body changes (to re-render moon visibility). `buildFlightsLegend()` is called from `lockBody()` (to clear stale selection highlight) and from `selectFlight()`.

---

## 5. Data Schemas

### 5.1 Planet Orbital Elements (`PLANET_ELEMENTS`)

```js
{
  a: float,           // semi-major axis, AU
  e: float,           // eccentricity
  iDeg: float,        // inclination, degrees
  OmDeg: float,       // longitude of ascending node, degrees (at J2000)
  wDeg: float,        // argument of perihelion, degrees (at J2000)
  LDeg: float,        // mean longitude, degrees (at J2000)
  dOmDeg: float,      // rate of change of Om, degrees/century
  dwDeg: float,       // rate of change of w, degrees/century
  dLDeg: float,       // rate of change of L, degrees/century
}
```

### 5.2 Per-Flight JSON Schema (`flights/<key>.json`)

```json
{
  "key": "string",              // must match filename and manifest entry
  "name": "string",             // display name
  "launchBody": "string",       // must be a key in PLANET_ELEMENTS (e.g. "Earth")
  "destinationBody": "string",  // must be a key in PLANET_ELEMENTS (e.g. "Mars")
  "launchDate": "YYYY-MM-DD",
  "arrival": "YYYY-MM-DD",      // intended arrival date (single field regardless of outcome)
  "rocket": "string",
  "payload": "string",
  "status": "string",           // e.g. "Success", "Orbit insertion failed"
  "statusNote": "string|null",  // free text for non-success outcomes
  "_designNote": "string"       // optional, internal documentation only, ignored by app.js
}
```

**Key constraint:** `launchBody` and `destinationBody` must both be present in `PLANET_ELEMENTS`. The Lambert solver calls `computeStateVector(PLANET_ELEMENTS[raw.launchBody], ...)` — if the key doesn't exist, this will throw at solve time (when the flight is first selected or encountered, not at load time).

### 5.3 Flights Manifest (`flights/manifest.json`)

```json
{
  "_comment": "string",
  "order": ["key1", "key2", ...]
}
```

`order` controls display order in the Flights legend. Every key listed must have a corresponding `flights/<key>.json` file.

---

## 6. Known Bugs Fixed This Session (Do Not Re-Introduce)

### 6.1 Stale Flight Selection (`selectedFlightKey` never cleared)
**Symptom:** After clicking a flight to view it, its arc would remain drawn indefinitely even after the simulated date moved far past its arrival, because `selectedFlightKey` was never cleared unless you re-clicked the same flight.  
**Fix:** `lockBody()` now clears `selectedFlightKey` whenever called, *unless* the caller passes `{preserveFlightSelection: true}`. `selectFlight()` passes this flag on its own internal `lockBody()` call.

### 6.2 Premature `buildFlightsLegend()` Call
**Symptom (introduced during file split):** `buildFlightsLegend()` previously ran synchronously at definition time, before `loadFlightsRaw()` had resolved, producing an empty legend.  
**Fix:** Moved to the async `bootstrap()` function at the end of `app.js`, which `await`s `loadFlightsRaw()` before calling it.

### 6.3 Click Hit-Testing: Flights vs. Planets
**Symptom:** Clicking a flight marker that overlapped a planet body in screen space would unpredictably select either one.  
**Fix:** The canvas click handler uses a two-pass approach: checks flight markers first regardless of depth order, falls back to non-flight bodies only if no flight was hit.

### 6.4 Date Panel Button Toggle State
**Symptom:** "Go to date" was always visible even when the field was readonly (meaningless); "Edit" was visible even when already editing.  
**Fix:** `setPaused()` now controls button visibility as part of its existing "single source of truth" role. Not-paused = "Edit" button visible, "Go to date" + "✕" hidden. Paused = reverse.

### 6.5 Y-Flip in Light Direction Computation
**Symptom (potential):** The sphere shading's light direction needed an explicit Y-flip to match `worldToScreen`'s sign convention (`cy - ry * pxPerAU`). A naive rotation without the flip would light the wrong hemisphere.  
**Fix:** `lightDirY = -ry / screenMag` (not `+ry`). Verified numerically with two independent geometric test cases.

---

## 7. Backlog (Explicitly Queued Items)

### 7.1 Parker Solar Probe (Flight) — ✅ DONE
PSP's real trajectory uses 7 sequential Venus gravity-assist flybys over 7 years and 24 solar orbits. **Cannot be added as a single Lambert arc.** Queued for after a "gravgram" (gravity-assist chain visualization) feature is built. Do not attempt to add it as a simple flight.

The gravigram feature (`docs/gravigram-spec.md`) is fully implemented — multi-leg
schema, patched-conic gravity assists with real turn-angle geometry, and
`data/flights/psp.json` exists in the catalog with all 7 Venus flybys.

### 7.2 Flight Arc Color Legend by Type — ❌ DROPPED (2026-11-17)
Superseded by per-flight colors. Each flight gets its own hue from `flightColor()` in `src/js/app.js`: golden-angle (137.508°) steps through `FLIGHTS_ORDER`, at fixed saturation and lightness, so neighboring flights always look different and the scheme scales to any catalog size. The old single-color (`#7fd99c`) arcs are gone. The maintainer dropped mission-type coloring: it would be redundant with per-flight colors and would undo their purpose by giving many flights the same color. Don't reintroduce a per-type palette, and don't hand-assign colors to individual flights. New flights get a distinct color automatically from their position in `manifest.json`.

### 7.3 Missions Catalog (`interplanetary_missions.json`) — ❌ REMOVED / superseded
Correction (2026-11-28): the file is in the repo, at `data/catalog/interplanetary_missions.json` (44 entries, mostly first-pass); superseded by `data/catalog/missions.json` (all years, four sources; see `docs/mission-list.md`). Original note: this standalone research artifact was never carried into the repo. `data/flights/manifest.json` is now the actual single source of truth for which missions are included (57 as of 2026-08-01), each backed by a real per-mission JSON file researched and verified individually at add-time rather than through a separate catalog file. Treat this section as historical only.

### 7.4 Expansion Categories (from missions catalog) — ✅ ALL DONE
Every capability gap listed below has since been built and used:

| Expansion needed | Status |
|---|---|
| Gravity-assist / multi-flyby chains | ✅ Done — `docs/gravigram-spec.md`; BepiColombo, JUICE, New Horizons, ESCAPADE, Parker Solar Probe, Lucy, etc. all implemented |
| Multi-target tours (no single arrival) | ✅ Done — Lucy (multiple asteroid targets), Dawn (Vesta then Ceres), OSIRIS-REx all in the catalog |
| Absent target body types: asteroids | ✅ Done — DART, Hera, Psyche, Lucy, Hayabusa, Hayabusa2, Rosetta all present |
| Absent target body types: comets | ✅ Done — Rosetta (67P), Deep Impact (Tempel 1), plus hyperbolic-orbit comets added for Ulysses (see `docs/gravigram-spec.md` Part B in the mutable-riding-church plan) |
| Absent target body types: specific moons | ✅ Done — full Galilean/Saturnian/Uranian moon sets plus Triton implemented (`docs/satellite-addition-spec.md`) |
| Absent target body types: dwarf planets | ✅ Done — Pluto/Charon (combined-GM binary system) and Ceres (dual `asteroid`+`dwarf_planet` tag) both present |

### 7.5 Missions with Direct Transfers — ✅ ALL ADDED
Every mission in the original list below is now in `data/flights/manifest.json` as its own JSON file:

Mars Odyssey, Spirit (MER-A), Opportunity (MER-B), Mars Express, MRO, Phoenix, MAVEN,
InSight, ExoMars TGO, Hope/Al-Amal, Tianwen-1, Mangalyaan — all present and verified
(Mangalyaan specifically uses the geocentric-orbit-raising leg type, not a plain
direct arc, since its real trajectory includes an Earth-orbit-raising phase before
translunar injection).

---

## 8. Key Design Decisions and Their Rationale

### 8.1 Single Lambert Arc Per Flight
The simulator models each flight as a single heliocentric transfer arc from the launch planet's position at launch date to the destination planet's position at arrival date. This is accurate for direct-transfer missions (the majority of Mars missions) but cannot represent gravity-assist chains, multi-revolution trajectories, or staged missions. This is a known, accepted limitation — it's appropriate for a visualization tool at this stage. The missions catalog tracks which missions would need model expansion.

### 8.2 `arrival` as a Single Field (Not Planned + Actual)
After research confirmed that Curiosity and Perseverance both landed on exactly their pre-launch announced dates (NASA's own press kit stated the landing date was fixed regardless of launch day within the window), a single `arrival` field was chosen over a `planned`/`actual` pair. This field always represents the intended arrival date the trajectory was calculated toward. Outcomes are captured in `status`/`statusNote` as a separate axis. This schema handles future failure cases (a mission lost during cruise still has a well-defined intended arrival date) without requiring a nullable `arrivalActual` field.

### 8.3 Screen Y-Flip Convention
`worldToScreen` uses `cy - ry * pxPerAU` — increasing world Y moves *up* on screen (decreasing pixel Y). This is the standard math-coordinates-vs-screen-coordinates inversion. Any code that converts a world-space direction vector to screen space must apply the same flip. Current locations where this matters: sphere lighting (`lightDirY = -ry / screenMag`) and the camera-follow correction. If you add any feature that involves projecting world directions to screen (e.g., arrow indicators, velocity vectors), remember the flip.

### 8.4 Lazy Lambert Solve
The expensive trajectory computation is deferred until first actual need (selection or in-transit encounter) and then memoized. This was originally a scalability decision for a since-dropped thousands-of-flights logistics-game direction, but it still pays off as the catalog grows (several flights now have dozens of waypoint legs). The cheap `getFlightDates()` / expensive `getSolvedFlight()` split must be maintained — do not collapse them back into a single always-eager function.

### 8.5 Per-Flight JSON Files
Each flight is its own file (not an array in a single flights.json) so that adding a new flight requires adding one file + one manifest line, with no JS edits. This also makes it easy to track individual flights in version control, review them independently, and eventually validate them against the missions catalog's verification system.

### 8.6 Zoom Ceiling at 20,000 px/AU
Raised from 4,000 this session specifically so that the Moon's 5.145° orbital inclination produces a visually perceptible elevation wobble (~89px of vertical travel across one orbit at max zoom, locked on Earth). At 4,000 px/AU, this was sub-pixel and invisible despite the physics being correct. The number 20,000 was chosen by computing the actual screen-pixel swing at candidate zoom levels and picking one where the inclination reads clearly.

### 8.7 Moon Physics Confirmation
The Moon uses full 6-DOF orbital elements including real inclination and both node and perigee precession. A user report that the Moon looked "flat" was investigated, confirmed to be a rendering-scale issue (the physics was correct all along), and resolved by raising the zoom ceiling. This was verified by direct numerical sampling of Z-offset across one full orbit (±35,000 km confirmed, matching `sin(5.145°) × 384,399 km`).

---

## 9. Numerical Verification Tests (Reference)

These tests were run during this session to verify specific physics claims. The test code is not in the shipped files but is archived in the session transcript. Run them again if you ever need to verify a regression:

- **Lambert solver correctness:** Verify that Curiosity's solved arc endpoints match Earth's position at 2011-11-26 and Mars's position at 2012-08-06 to machine precision (~1e-13 AU). `sweepDeg` should be ~172.4° (Type-I).
- **Akatsuki Type-II confirmation:** Akatsuki's arc should produce `sweepDeg > 180°` (~219°), confirming a Type-II (long-way) transfer. If it comes out ~141°, the sweep-direction logic has regressed.
- **Light direction sign test:** Body at world `(1, 0, 0)` should produce `lightDirX ≈ -1.0` (pointing toward screen-left, where Sol is). Body at world `(0, 1, 0)` should produce `lightDirY ≈ +1.0` (pointing downward in screen space, toward Sol which is below).
- **Lazy solve verification:** After `bootstrap()`, a frame rendered at a date with no flights in transit should log zero `getSolvedFlight` calls. A frame at 2020-10-01 should log exactly `['perseverance', 'perseverance']` (arc + marker) with no other flights solved.

---

*(Former Section 10, "Pending Research / To-Do Items," and Section 11, "Session
Transcript Reference," removed 2026-08-01: Section 10 was unrelated personal
research notes with no connection to this codebase, and Section 11 pointed at
`/mnt/transcripts/2026-06-18-14-37-08-solar-sim-and-mission-catalog.txt`, which
no longer exists on disk. Neither belongs in this project's docs.)*
