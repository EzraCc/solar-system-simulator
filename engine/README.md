# Physics engine (`engine/`)

Pure ES modules, no DOM, ported from v1's `src/js/app.js` (commit `cf2dd7b`) for work packages WP1 and WP2 in `docs/v2-port-plan.md`. The rule is **port, don't rewrite**:

- Function bodies and comments are v1's, copied by line range with a script.
- Every change is marked with a `v2:` comment. The changes are:
  - ES `import`/`export`.
  - The registry in place of `FLIGHTS_RAW[...]` and `FLIGHTS_ORDER`.
  - UI state passed in as parameters.
  - `planet_stay` placeholders.
- User-facing strings are verbatim.

Import everything from `index.js`.

Check: `v2/dev/core-smoke.html`, an ES-module page run headless with Playwright. It loads seven full v1 flight files, exercises the API, tests the laziness path, and logs the results. Spot-checked against the unmodified v1 page through its `window.__VERIFY__` hook, 287 flight positions and all body samples matched v1 exactly (0 km).

## Modules

| Module | v1 lines | Contents |
|---|---|---|
| `registry.js` | new (replaces 183–184) | flight registry, part tracking, versions, cache invalidation |
| `constants.js` | 18–71, 3983 | AU, GM values, J2000, `D2R`, SOI/Hill helpers, `EARTH_YEAR_DAYS` |
| `time.js` | 915–950 | `daysSinceJ2000`, `dateFromDaysSinceJ2000`, `parseFlightDate` |
| `kepler.js` | 952–985, 1143–1279, 1281–1341, 3463–3557 | `solveKepler`(+hyperbolic), `stateVectorToElements`, `computeStateVector`, `computeSmallBodyState`, `refPoleBasis`, `computeSatelliteOffset` |
| `lambert.js` | 987–1141 | Stumpff functions, `solveLambertUniversal` |
| `bodies.js` | 73–146, 246–914, 1823–1843 | `PLANET_ELEMENTS`/`META`, `PLANET_ORDER`, Sun, galactic direction, Moon, `computeMoonStateAtDays`, `getGAFlybyState`/`Meta`, Mars moons, `OUTER_MOONS`, `SMALL_BODIES`, Charon, Dimorphos, `resolveLockedMoonElements` |
| `flights.js` | 1343–1822, 5969–6034 | `isMultiLeg`, `flightEndpoints`, last contact, silences, `coastAfterPath`, `getFlightDates`, `getLegBoundaries`, `getSolvedFlight`, `computeFlightPosition`, geocentric legs, `getCurrentOrbitElements`, `isEarthSystemLeg`, `boundBodyAt`; v2 additions `pathPending`, `flightPositionAt`, `planetStayAt` |
| `hodograph.js` | 1844–2051, 2384–2447, 2692–2753 | `computeGeocentricOrbitSolFrame`, `getHodographElements`, `hodographVelocity`/`Circle`, `getGaSoiDisplayBounds`, `getHodographFrameOptions` |
| `lagrange.js` | 2053–2118 | `getLagrangePositions`, `getCachedLagrange` |
| `multileg.js` | 2120–2197, 2971–3046 | `getBodyPositionAtDays`, `getSolvedLeg`, `computeMultiLegPosition` |
| `planetocentric.js` | 2199–2295, 8936, 9018–9098, 9107–9110, 9117–9200 | planetocentric legs, `SYSTEM_VIEW_PRIMARIES`, `systemPrimary`/`Moons`, `getPlanetOrbiters`, `orbiterPhaseAt`/`OffsetKm`, `getSystemMissions`, `missionOffsetKm`, `tourApoTimes`, `tourCurrentOrbitWindow`, `getPlanetTours` |
| `subcraft.js` | — (new in v2, engine 0.13.0) | sub-craft from `craft[]`: `subcraftStateKm`, `subcraftPathKm`, `bodySurfaceOffsetKm`, `subcraftInSystem` |
| `gravityAssist.js` | 2297–2383, 2449–2691, 2754–2970 | `v3*` helpers, `rotateAroundAxis`, `computeFlightVelocity`, `flybyGeometry`, `computeGADeparture`, SOI windows, `getGAEvents`, `getGAChain` |
| `axes.js` | 8635–8651, 8679–8717, 9725–9730 | `BODY_ROTATION`, `iauBodyAxes`, `lockedMoonAxes`, `moonAxesAt` |
| `helio.js` | 9266–9311, 9315–9351, 9375–9422 | `HELIO_*` constants, `HELIO_CROSSINGS`/`STYLE`, `helioFlights`, `helioPositionAt`, `helioInnerPath`, `helioRadiusFrac`, `helioCircle`, `helioAngles`, `helioShape`, `helioSurfacePoint` |
| `timeline.js` | 5257–5272 (minus 5268), 5316–5388, 6860–7009, 7020–7027, 7253–7261, 7276–7328, 7343–7413, 7422–7668 | flight categories, `FLIGHT_PALETTE`, `flightActiveSpan`, `buildFlightColorMap`, `flightColor`, `getMissionsToBody`, `TL_KINDS`, `getFlightTimeline`, `bodyTimelineRows`, `tlYear`/`Date`/`Span`, `bodyMissions`, `resolveBodyKeyName`, `getFlightDestinations`, `describeLegBody`, `orbitShapeChangeHtml`, `buildLegEntries`, `getFlightMilestones`, `buildTimelineEntries`, `flightProfileItems`, `buildScrubberEvents` |
| `index.js` | new | `export *` from every module |

Modules export their top-level names. Private memo caches stay unexported unless another module needs one. No two modules share a top-level name, so `export *` is unambiguous.

## Frames and signs

Pinned to data by `tools/check_frames.py`: run it after touching any frame, pole or rotation code. A sign
change must name the check that pins it; if none does, add one there first (a data anchor, not a derivation:
the Earth pole was once derived, wrongly, and passed every check that only compared copies with each other).

| Convention | Which way | Pinned by |
|---|---|---|
| Equatorial (ICRF) to ecliptic J2000 | tilt about +x by the obliquity, 84381.448" (23.4392911 deg): y' = cos e y + sin e z, z' = -sin e y + cos e z; one copy in the engine, `axes.js` `eqToEcl` | Horizons' own rotation, fitted from the same vectors in both frames |
| Earth's north pole in ecliptic J2000 | ecliptic longitude 90 deg: [0, +sin e, cos e] | the same; the Sun at declination +23.44 in June |
| IAU pole (RA, Dec) and prime meridian W | pole from (RA, Dec) in ICRF, node at RA + 90 deg, X turned from the node by +W about the pole | `check_engine_nbody.py` (axes), the Moon's long axis at Earth on average in `check_frames.py` |
| IAU series time | d days from J2000.0 = JD 2451545.0 TDB; a system's t = 0 given as `jd0` (the Sol checks start at JD 2451544.5) | the Moon's long axis at Earth (half a day off turns it 6.6 deg) |
| Tide lag | the bulge leads: turned by +spin x tauR about the pole (right-handed), T's position at t - tauO | `check_engine_nbody.py`: a delayed tide moves the moon outward at the theory's rate |
| Moon principal axes from mean-Earth axes | v_PA = Rz(c) Ry(b) Rx(a) v_ME, frame rotations, (a, b, c) = (0.30, 78.56, 67.92)" | `check_nbody_moon_options.py`: this sign makes C22's torque cancel degree 3's (the other doubles it) |

## Public API notes (where it differs from v1)

- **Flights are looked up by key in the registry.** Use `getRaw(key)` and `listFlights()` (manifest order).
- **`flightPositionAt(key, t)`** (new): v1's dispatch. A multi-leg flight goes to `computeMultiLegPosition`; a flat one to `computeFlightPosition(getSolvedFlight(key), t)`. It returns `null` while the path isn't loaded.
- **`planetStayAt(key, t)`** (new): returns `{legIndex, legRange, primary, pos, vel}` while a `planet_stay` placeholder is active. `pos` and `vel` are the primary's heliocentric state.
- **Hodograph functions take UI state as a parameter:**
  - `getHodographElements(t, frameKey, ui)` and `getHodographFrameOptions(t, ui)` take `ui = {selectedFlightKey, lockedBodyName, paused, speedMultiplier}`.
  - `getGaSoiDisplayBounds(w, ui)` with no `ui` means paused, so the window isn't padded.
  - `computeGeocentricOrbitSolFrame(info, t, selectedFlightKey)`.
- **`iauBodyAxes(rot, d, sphereDaysPerFrame = 0)`**: v1 read the spin-hold rate from a `frame()` global.
- **Data halves of v1 HTML builders:**
  - `flightProfileItems(key)` returns `[{color, html}]`. `html` is v1's line text, with its inline `<strong>` and entities.
  - `bodyMissions(name)` returns `{rows, visits, flybys, isMoon}`.
  - `orbitShapeChangeHtml` is kept as is: it's a text fragment, with entities, used inside profile lines.

## Registry and laziness contract

- `registerFlight(key, record)` adds a record. A record without `files` is a **full v1 record**: every part counts as present. A record with `files` and `derived` is a **v2 index record**.
- `mergeFlightPart(key, part, data)` does `Object.assign(record, data)` and marks `part` loaded. These are the same semantics as `v2/src/data/loader.js` and its `registry-stub.js`. The parts:
  - `'path'` `{legs}`
  - `'sys'` `{legs}`: v1's full array, spliced by the loader
  - `'orbit:<P>'` `{planetOrbit}`
  - `'info'`: the info file
  - `'helio'` `{heliospherePath}`
- `hasPart(key, part)` is true when nothing of that part is missing. That means it was merged, the record is full, or the index lists no such file. `'sys:<P>'` is satisfied by the loader's single `'sys'` merge.
- Every register or merge does three things:
  - It bumps `getVersion(key)`.
  - It clears that flight's entries in every cache registered with `registerCache(obj)`. Entries are keyed by `key` or `key:...`.
  - It clears every cache registered with scope `'all'` (`_tourCache`, `_orbiterCache`, `_helioShape`) and resets the colour map through `onFlightChange`.
- `clearCaches(key?)` is exported for manual use.
- **`planet_stay`** `{type, primaryBody, departDate, arrivalDate, legRange}`:
  - `getLegBoundaries` gives it a boundary `{type:'planet_stay', index, dDays, aDays, primary}`.
  - `computeMultiLegPosition` returns the primary's heliocentric position inside it.
  - `getFlightDates` counts it as an end leg, so launch and arrival days are identical with or without tier 2 (tested).
  - `getFlightTimeline` uses its span for the orbit or flyby entry (no periapsis label or moon flybys until tier 2).
  - `buildLegEntries` emits `{kind:'planet_stay', ...}`.
  - `flightProfileItems` and `buildScrubberEvents` emit a "`<Primary>` orbital tour" line or marker with `pending: true`.
  - `boundBodyAt` treats a stay under 30 days as a flyby (null) and a longer one as a capture.
  - `planetocentricStateAt` returns null until tier 2 is loaded.
- **Index record with no path loaded** (`pathPending(raw)`):
  - `getFlightDates` reads `derived.launchDays`/`arrivalDays`. It throws if `derived` is null.
  - `flightEndpoints` reads `derived.endpoints`.
  - `getFlightDestinations` reads `derived.destinations`.
  - `flightColor` reads `derived.colorIndex` whenever it's present.
  - `flightActiveSpan` uses `derived.span` (null means Infinity) until path, info and helio are all present.
  - `computeMultiLegPosition`, `flightPositionAt` and `getCurrentOrbitElements` return null.
- **Leg indices** are indices into the *current* `legs` array. With placeholders in, legs after a stay have smaller indices than in v1. GA events' `legIndex`, hodograph `flyby:N` frame keys and `buildLegEntries` indices all shift when `'sys'` is merged. Re-query after a version bump.

## Left for `render/` (Phase 2)

- **Solar view drawing:** `drawFlightArcByTime`, `drawMultiLegArcs` and `ESTIMATE_DASH`. `drawMultiLegArcs` needs a `planet_stay` case: nothing to draw, or a marker at the primary.
- **Markers and overlays:**
  - `drawDiamondMarker`, `drawLagrangeMarkers` (reads `selectedFlightKey`)
  - `drawSOIOverlay`, `drawReferencePlane`, `drawWorldArrow`
  - `drawSolOverlay` (it uses `GALACTIC_MOTION_DIR_ECLIPTIC`, which is in `bodies.js`)
- **Orbit and arc drawing:** `drawOrbitEllipse`, `drawFlightArc`, `drawCurrentOrbitEllipse`, `drawOrbitEllipseAroundPoint`, `drawSmallBodyOrbitEllipse`, `drawSmallBodyArcByTime`, `drawSmallBodyMarker`.
- **Sphere renderer:** `sphereGL`, `viewBasisRows`, `bodyRingsForShader`, `LIMB_DARKENING`, `ATMOSPHERES`/`drawAtmosphere`, `textureSrc`, `hexToRgb01`.
- **Rings:** `drawSaturnRingsHalf`, `NARROW_RINGS`, `SATURN_RINGS`, `SATURN_POLE`.
- **System view:** `svPathLayer`, `svProject`.
- **Heliosphere layer:** `helioProject`, `helioStroke`, `helioLabel`, `drawHelioBoundary`, `drawHelioFrame`.

## Left for the UI (Phase 2+), with TODOs

- **Visibility rules (they read UI state):**
  - `isFlightVisible` (`selectedFlightKey`, `sceneVisibilityMode`, category switches)
  - `isSatelliteVisible`, `isSmallBodyVisible`, `isSmallBodyOrbitVisible`
  - `showFlightCategory`, `isFlightCategoryShown`, `setFlightCategoryShown`
  - `TRAJECTORY_WINDOW_DAYS`, `SMALL_BODY_VISIBILITY_PAD_DAYS`
  - TODO: if they move to core, pass `{selectedFlightKey, lockedBodyName, sceneVisibilityMode, showFlightCategory}` in.
- **HTML wrappers (TODO, rebuild on the core data):**
  - `flightProfileHtml`: the collapsed "Flight profile (n)" section, rebuilt around `flightProfileItems`.
  - `legTimelineItemHtml`: the dot plus text for each item.
  - `bodyMissionsHtml`: "Missions here" / "Flybys and gravity assists" / "See timeline", rebuilt on `bodyMissions`.
  - `flightDestinationsHtml`, on `getFlightDestinations`.
  - `orbiterPanelHtml`, `formatLockedPanelContent`, `formatBodySize`, `assetGalleryHtml`, `learnMoreHtml`, `trajectorySourcesHtml`, `textureCreditHtml`, `escapeHtml`.
- **Timeline chart:** `tlShortName` (needs `TL_LABEL_W`), `tlTicks`, `renderTimeline`.
- **System view UI:** `systemBodyDisplayName`, `svCurrentOrbitOnly`, `SYSTEM_DEFAULT_EXTENT_KM`, `SYSTEM_DEFAULT_SPEED`.
- **Data loading:** `loadFlightsRaw`, `loadBodyInfo`, `loadTextureInfo`, `loadImageCredits`. These are replaced by `v2/src/data/loader.js`.
- **Clock and controls:** `BASE_DAYS_PER_MS` and the rest of the clock and speed code. `PLANET_SYMBOL`.
- **Unused in v1:** `hslToHex` isn't ported.

## v1 quirks kept on purpose

- **`getCachedLagrange` is order-dependent.** It caches L-points per `planet:floor(day)` with the planet position of the first call that day. So `getBodyPositionAtDays('Earth_L2', t)` depends on which `t` of that day was asked first. The cache is never cleared. Parity checks must query in the same order as v1, or compare at whole days.
- **Caches written onto objects:**
  - `iauBodyAxes` stores `_heldW` on the shared `BODY_ROTATION` entries.
  - `refPoleBasis` caches `_refBasis` on moon element objects.
  - `helioPathPoints` caches `_t` on the flight's `heliospherePath`.
- **Text quirks:**
  - `buildLegEntries` calls every planetocentric run a "tour", flybys included. Voyager 1's Jupiter pass reads "Jupiter orbital tour (... orbits, ... moon flybys)".
  - `getFlightTimeline` and the profile text use `toLocaleString()`, so they're locale-dependent.
  - The colour comment above `FLIGHT_PALETTE` still describes the old golden-angle scheme.
- **Errors swallowed or thrown as in v1:**
  - `flightActiveSpan` swallows any timeline error and falls back to path dates.
  - `getSolvedFlight` throws on a multi-leg flight.
- **Colours depend on every registered flight.** `buildFlightColorMap` is interval colouring over *all* registered flights. A page that registers a subset gets different colours than v1, which is why index records carry `derived.colorIndex`.

## Deviations from the plan's module map

- **Stumpff functions** are in `lambert.js`, not `kepler.js`. Only the Lambert solver uses them, and the v1 Lambert banner sits above them.
- **Moved into `kepler.js`:**
  - `computeSmallBodyState`: pure elements-to-state, with no table dependency; the plan had it in `bodies.js`.
  - `computeSatelliteOffset` and `refPoleBasis`: the plan didn't place them.
- **Moved into `bodies.js`:**
  - `resolveLockedMoonElements` (it's a body-table lookup). The plan's range put it in `flights.js`.
  - `getGAFlybyState`/`Meta`, which sit in the Moon section in v1.
- **Moved into `hodograph.js`:** `computeGeocentricOrbitSolFrame` (only the hodograph uses it), plus `getGaSoiDisplayBounds` and `HODOGRAPH_SOI_*`.
- **Added to the map:**
  - `boundBodyAt`, `isEarthSystemLeg` and `EARTH_SYSTEM_*` (v1 5969–6034) in `flights.js`. They're pure physics, needed for "bound craft leave the solar view".
  - `SYSTEM_VIEW_PRIMARIES` (`systemPrimaryForBodyName` needs it) and `getSystemMissions`/`missionOffsetKm` in `planetocentric.js`.
- **Engine 0.2.0 (P3.1b, new capability, no physics change):** Earth is a system primary (`SYSTEM_VIEW_PRIMARIES`, `systemPrimary('Earth')` with unit "R⊕", `systemMoons('Earth')` = the Moon), so `systemPrimaryForBodyName('Earth')` is now `'Earth'`. New in `planetocentric.js`: `sunPlanetLagrangeKm(primary, t)` (L1/L2/L4/L5 in km from the planet, at the exact t, not through `getCachedLagrange`, whose once-per-day planet position is off by up to ~2.6 million km in Earth's frame) and `earthMoonLagrangeKm(t)`. `tools/build_v2_data.py` splits only `planetocentric` legs, so its output is unchanged (dry run: same index hash); parity stays 0 km.
- **Engine 0.3.0 (P3.1c, new module, no change to existing results):** `departure.js`, physical Earth departures for the Earth view. `getDepartureModel(key, {table, site, launchTime})` returns the launch → ascent → parking orbit → Earth-centred arc → hand-off model with `posKm(t)`, `samples()` (`ascent` kept apart: it's an estimate) and flags `siteCase` (`given` | `assumed` | `equator`) and `timeCase` (`given` | `inferred`). Also `resolveLaunchSite`, `earthSurfaceDir`/`earthLatLon` (IAU Earth rotation; `iauBodyAxes` is called on a copy of the table entry because it keeps a spin-hold angle on it), `PARKING_ALT_KM`, `ASCENT_DAYS`, `ASCENT_DOWNRANGE_DEG`, `NEAR_FIX_KM`. Kinds: `geo` (the ascent inserts at a perigee of the first geocentric_orbit leg and ends there: Mangalyaan, Aditya-L1), `fix` (Earth-centred Lambert through the first leg's end when it's within 2 million km: an early Horizons fix, a lunar swing-by), `lpoint` (Sun-Earth L1/L2 target: the longest Lambert arc that reaches the point without looping past it, then held on the point to the leg's arrival), `soi` (Lambert to the flight's own path where the hyperbola reaches the SOI). v-infinity is taken from the drawn path itself (finite difference over 0.1 day from the leg's start), so it follows whichever solution the engine uses; the gravity-assist chain's elements gave 73 km/s for New Horizons. Circular parking orbits are propagated as a rotation, because `stateVectorToElements` sets w = nu = 0 when e < 1e-12. Nothing else uses it: legs, the build and parity are unchanged.
- **Engine 0.15.0 (n-body: optional terms for planet-moon systems; v2/nbody-systems):** the terms JPL's satellite ephemerides use, each optional and free when absent, each a general form of an existing option: a simple form for a first model or teaching, an advanced form for an ephemeris' full set.
- **Engine 0.17.0 (small bodies by physics while they matter; v2/small-body-nbody):** `smallbodyfixes.js` now integrates a fixed body with the Sun and the eight planets (`integrateSmallBody`: nbody.js rkf78, tol 1e-10, planets on their analytic orbits so every device and the tool agree) from each window's outer fixes across the window's `show` interval: the flight's previous event to its next, while the mission is heading to the body. A span is integrated the first time a date in it is drawn, kept as samples every 16 days, read by cubic Hermite (`hermiteSample`); ~5 ms per year of span on a desktop. Against Horizons daily on Lucy's targets, 3 years out: within 0.12-0.81 of 1e-5 r (the two-body coast left 1e-5 r in 71-137 days). Tiers: `pinned` in a window (always shown), `approximate` within `show`, `hidden` beyond and while a flight's fixes are on their way (`declareSmallBodyFixes`). The v2 build puts each flight's fixes in its path file. The 0.16.0 `reach` windows still work.
- **Engine 0.16.0 (solar radiation pressure and small-body fixes; v2/audit-tools, Lucy audit pilot):** two new capabilities, each free when unused. **`nbody.js` radiation pressure:** a particle (craft) takes `srp: {beta}` (the outward push as a fraction of the star's pull; negative values are taken so a fit can cross zero) or `{cr, areaM2, massKg}`, mapped to beta = cr A/m L / (4 pi c GM) with `star.luminosityW` (default IAU nominal 3.828e26 W) and `def.units.gmToSI` (default AU^3/day^2); exported `srpBeta`, `SOLAR_LUMINOSITY_W`. Cannonball model (no shadow, no attitude), radial from the star, no reaction on the star; rkf78 only (wh refuses it), switched off per run with `off: ['srp']`; massive bodies refuse it. Self-check 22 (`tools/check_engine_nbody.py`): a particle with beta moves as Kepler about (1 - beta) GM to 1e-12 AU over 900 days. `tools/arc_fit.py --srp` now uses it and reproduces the trial force's Lucy fit exactly (16 arcs, betas to 7e-7). Flights where it matters say so in `forces.srp` (`arc_fit.py --list-srp`). **`smallbodyfixes.js`:** Horizons states of asteroids and comets around craft interactions (`data/bodies/small_body_fixes.json`, from `tools/fit_small_body_fixes.py`), installed as `SMALL_BODIES[key].elements._fix` (the hook Pluto uses): two-body arcs about the Sun from both neighbouring fixes, smoothstep-blended (exact at each fix, velocity continuous), coasting on the end fixes' orbits outside; `setSmallBodyFixes`, `addSmallBodyFixes`, `smallBodyTier` (`pinned` in a window, `approximate` within the window's `reach`, `hidden` beyond; added on v2/small-body-reach), `smallBodyShown`, `smallBodyOrbitElements` (orbit line through the nearest fix), `smallBodyFixesInfo`, `smallBodyFixesGeneration`. Lucy's seven targets go from 54,000 km to 5.8 million km off at the flybys to within 0.2 km of Horizons' craft-to-body distance. v2 loader installs the file at `init()` (not with `planetFixes: false`, so parity is unchanged). v1 does not use engine/ and is unchanged.
  - `figure.terms: [[n, m, C, S], ...]` is a body-fixed gravity field of any degree and order, with an exact gradient (Cunningham's recurrences, Montenbruck & Gill 2000 §3.2). J2/C22 is now its degree-2 case through the same code. `unnormalise(n, m)` converts normalised coefficients.
  - `figure.rotation: {locked: host}` is a synchronous moon's figure, long axis at the host.
  - `zonal.rotation` (with `frame`, `jd0`) is a moving pole (an IAU model with periodic terms) in place of the fixed `pole`.
  - `tides: {R, k2, lag, spin, pole, on}` is the simple form of the three-band tides: Mignard's constant time lag, with `lag` a number or `{raiser: lag}`.
  - `reach` (zonal, figure) skips objects farther away.
  - `integrate(..., {off: ['zonal', 'rings', 'figure', 'tides']})` leaves terms out of a run without rebuilding the system.
  - Self-checks (`tools/check_engine_nbody.py`, 31 checks):
    - the field to degree 6 against a numerical gradient, and the simple form against the same terms;
    - a still and a turning pole;
    - a locked figure against the IAU figure pointed at the host;
    - the tide lag against Mignard's formula;
    - `off` against the system without the terms.
  - These replace the trial forces of `tools/nbody_system_terms.js` (deleted). The results match the trial within 0.1 km, and Mars's field costs 1.8x the base run instead of 15x (exact gradient instead of finite differences).
  - The Sol model's tables are unchanged.
  - Report: `docs/fit-reports/nbody-systems.md`. No planet-moon system holds its bound for decades even with every term, so the simulator keeps Horizons fixes for moons and uses none of these.
- **Engine 0.14.0 (v2/nereid-fix; v2 only, v1 has no moon fixes):** `moonfixes.js` takes a second fix form, `form: 'kepler'` pieces: Horizons states about the system barycentre and blended two-body arcs between them (`keplerDrift` from `nbody.js`), then the planet's centre taken off with `planetCentreOffset`. Used for Nereid, whose spline fix failed every decade (2,600-66,000 km vs an 80 km bound): about Neptune's centre it carries Neptune's 74 km, 5.88-d wobble from Triton, and its e = 0.75 pericentre needs harmonics to ~80 / period. Other moons unchanged. Record: docs/fit-reports/moons-nereid.md.
- **Engine 0.13.0 (merge of v2/data-cassini, where it was 0.6.1-0.6.3; v1 in step):** `getFlightDestinations` counts the planet of every planet-centred leg (Pioneer 10/11 and Voyager 1/2 listed only Earth; positions unchanged). A flyby marker between fix legs takes its speeds, a and e in and out from the Sun-only orbits through the states where the drawn path crosses the planet's sphere of influence, both evaluated at closest approach (`fixLegSoiState`), so "gained X km/s" is the flyby's own change. Cassini: Venus +3.7, Venus +3.0, Earth +4.2, Jupiter +2.1 km/s.
- **Engine 0.13.0, part 2 (was 0.6.2; schema-2 flyby markers; v1 in step, no other flight changes):** a `gravity_assist` leg followed by a lambert leg that starts at a fix (`fromBody.fixedPos`) is a marker only: `getGAChain` uses that leg's own Lambert solve (accepted, `isPatched`) instead of the roll-angle patched state. The GA event still records body, date, periapsis and speeds. `getFlightDestinations` also counts the primary of planet-centred legs that start at a fix (Cassini reaches Saturn on Saturn-centred fix legs). Orbit readout labels for fix legs look past other fix legs to the nearest flyby marker ("En route to Venus flyby"). Cassini's positions are unchanged by its markers (0 AU); a dense v1 dump of every other flight is identical before and after.
- **Engine 0.13.0, part 3 (was 0.6.1; new module, nothing existing changed):** `subcraft.js`: sub-craft from a flight's `craft[]` (docs/ux-plan.md §3.9). `subcraftStateKm(key, craftKey, t)` gives a released craft's system-centred position: Lambert arcs about a planet or a moon (Titan GM from JPL SAT441) between its own Horizons fixes, a linear descent blend (flagged `estimate`) and then a landed point fixed on the moon in the same body-fixed axes the moon is drawn with (`axes.js moonAxesAt`; `bodySurfaceOffsetKm`), so a lander moves with its moon. `subcraftPathKm` samples the path for drawing. The primary craft's positions are untouched (Huygens: `tools/check_subcraft.py`). v1 has no sub-craft and ignores `craft`.
- **Sol model, 2026-12-16 (no engine change; check scripts only):** DE440's Kuiper belt is now its ring as one analytic `rings` entry about the Sun (44 AU, the DE440 ring's GM) instead of 36 orbiting points (the same pull within 0.1 km; the ring's phase moves Pluto 0.2 km; run 44 → 13 s), plus DE440's 30 individual KBOs as bodies (names, NAIF ids and GMs from JPL IOM 392R-21-005, Table 1; Horizons states at 2000-01-01 TDB; `KBOS`/`kbo_states()`/`kuiper()` in `tools/check_nbody_horizons.py`). The KBOs were the outer planets' shape error: Uranus 12 → 1.7 km, Neptune 6.3 → 1.5, Pluto 16 → 1.2, Saturn 4.6 → 3.9; off their paths 5–14 → at most 1.2 km. Run time with both: 43 s (was 44). New limits of the Sol model over 1955–2041 against DE441 (`docs/fit-reports/nbody.md`): Mercury, Venus, Earth and the Moon within 0.5 km; Mars 12 km, Jupiter 5.7, Saturn 3.9, Uranus 1.7, Neptune 1.5, Pluto 1.2, all under 0.5 s along their paths, and every path within 1.2 km. Plain Wisdom–Holman's error is almost all along-track (Mercury at 2 d: 47,142 km along, 55 km off) and at a usable step it is no faster than RKF 7(8) here (0.1 d: 1.4 s and 118 km for Mercury, RKF 0.5 s); symplectic correctors would fix that, not done.
- **Engine 0.11.0 (n-body: rings):** any body may carry `rings: [{a, gm, pole, soft}]`, circular rings of mass centred on it and moving with it (pole fixed, default [0, 0, 1]): a belt too numerous to track, e.g. the main belt's untracked asteroids about the Sun, or a planet's untracked small moons. The pull of a uniform ring comes from the complete elliptic integrals K and E (arithmetic-geometric mean); `soft` widens it into a ring of Plummer-softened points so the pull stays finite for an object crossing it. The host takes the reaction, so momentum is conserved; `energy()` includes the ring potential; Wisdom–Holman applies it as a kick. `ringPotential(sys, p)` gives the potential at a point. DE440's other 339 asteroids as two rings about the Sun (2.58 and 3.19 AU, `tools/fit_belt_rings.py`) against Horizons: Jupiter 29 → 6.1 km, Saturn 12 → 4.7 km over 1955–2041 (as two rings of 36 orbiting points, which respond to Jupiter, Jupiter 3.4 km at 3x the run time) (`docs/fit-reports/nbody.md`). Self-checks: the pull and potential against a 200,000-point sum (thin and softened), conservation with a heavy tilted ring, wh vs rkf78. Adopted for the Sol model: the four largest asteroids tracked plus the two rings; orbiting point rings and tracking ten asteroids were tested and not adopted (they shift bodies along their paths by under a second over 45 years and move no path by more than about 1.5 km; `docs/fit-reports/nbody-belt.md`, `tools/check_nbody_belt_options.py`). Limits of the Sol model over 1955–2041 against DE441, split along the path (timing) and off it (path shape): Mercury to Saturn under 0.5 s along, paths within 0.7 km (Earth 2 km); Uranus, Neptune and Pluto 0.7–2.8 s along and 5–14 km off their paths; the Moon 179 km along (about 3 min) and 69 km out of its plane.
- **Engine 0.12.0 (n-body: EIH, figures, tides):** three general options, as JPL's DE440 models them (Folkner et al. 2014, IPN Progress Report 42-196). `relativity: 'eih'` integrates the Einstein–Infeld–Hoffmann point-mass equations (1PN, β = γ = 1, their eq. 27): every massive body's 1PN field on every other object, not only the star's Schwarzschild term; `eihMinGM` limits the 1PN sources to bodies at least that heavy (lighter ones still pull in Newton's form). A body may carry `figure: {R, J2, C22, rotation, frame, jd0}`, a triaxial body (degree-2 harmonics) whose axes follow an IAU WGCCRE rotation model (pole, prime meridian and periodic terms; `figureAxes(fig, t)`), pulling on every other object and taking the reaction; and `tides: {R, k, tauO, tauR, spin, pole, raisers, on}`, the degree-2 tides raised on it by other bodies in three bands (long-period, diurnal, semidiurnal) with Love numbers and orbital and rotational time delays (their eq. 31-32), acting on the bodies listed in `on`. `integrate()` also takes `forces: [f(t, x, v, out, sys)]`, extra accelerations (for trials; `tools/nbody_moon_terms.js`). Forces now get the time of each RKF stage. EIH, figures, tides and forces need RKF 7(8) (Wisdom–Holman refuses them) and are not in `energy()`. Self-checks: EIH equals the Schwarzschild term for a test particle and gives a binary's 1PN periastron advance; a J2-only figure equals `zonal`, the pull is −∇Φ, momentum is kept; the tide bands sum to one tide without delays, and a delayed tide moves a moon out at the constant-time-lag rate. For the Sol model the Moon gets J2M and C22M about the IAU axes, Earth DE440's tides on the Moon, the Sun DE440's J2 (existing `zonal`), with EIH; the check scripts' Earth pole was also tilted the wrong way (fixed). Every term was first tried alone (option minus the old model, split along and off the path): `docs/fit-reports/nbody-moon.md`, `tools/check_nbody_moon_options.py`, with the ones not adopted (Earth's pole precession, a librationless figure, the Moon's degree 3 about its principal axes). Against DE441 over 1955–2041 the Moon goes 186 → 0.24 km (EIH 162 → 31, its figure → 5.4, tides → 0.23, after the pole fix took its out-of-plane error 69 → 1.6 km), and the Sun's J2 takes Mercury 5.6 → 0.46 km and Earth → 0.47 km; run time 18 → 44 s for the whole span. New limits of the Sol model (`docs/fit-reports/nbody.md`): Mercury, Venus, Earth and the Moon within 0.5 km; Mars 12 km, Jupiter 5.8, Saturn 4.6, all along-track (under 0.5 s); Uranus, Neptune and Pluto 5–14 km off their paths. What is left for the Moon is mostly Earth's pole precession (0.24 → 0.04 km with it; not worth it).
- **Engine 0.10.0 (n-body: a body's shape):** any body, the star too, may carry `zonal: {R, J: [J2, J3, ...], pole}`, its zonal harmonics about a fixed spin axis (unit vector in the system's frame). The force is the gradient of the zonal potential (Legendre recurrences, no pole singularity), with the reaction on the other massive body (momentum kept); `energy()` includes the zonal potential; Wisdom–Holman applies it as a kick (the star's share through the star-relative coordinates). Earth's J2–J5 (DE440) against Horizons: the Moon 858 → 186 km, Earth 11 → 3 km over 1955–2041 (`docs/fit-reports/nbody.md`). Self-checks: energy, spin-axis angular momentum and momentum kept with J2–J5; a low orbit's node regresses at the J2 rate; wh vs rkf78 with a star's J2.
- **Engine 0.9.1 (n-body fixes):** Wisdom–Holman works about the centre of mass (taken out on entry, moved on at its constant velocity on exit): before, it assumed the given states were about a centre of mass at rest, and with frame 'barycentric' states whose centre of mass moves (a subset of a real system: Horizons' barycentre includes the asteroids and the Kuiper belt) it put the star and every velocity off (3.5 km/s of drift: 10⁹ km in 10 years). The star's 1PN term now also pushes back on the star (momentum kept); in 'wh' its velocity is taken relative to the star. `centreOfMass(sys)`. With frame 'star' a non-zero `star.pos`/`star.vel` is refused (it was applied to element sets only). Self-checks: wh against rkf78 with a moving centre of mass, momentum with 1PN.
- **Engine 0.9.0 (n-body core):** `nbody.js`, general (any star system, not Sol-only). A system is a star plus bodies (name, GM, and a star-centred state or orbital elements, at an epoch) and massless test particles: `makeSystem(def)`, `integrate(sys, t1, opts)` (forward or backward; pure: returns a new state), `bodyState(sys, name, about)`, `energy`, `angularMomentum`, `elementsToState`, `keplerDrift` (universal variables, any conic). Two integrators: `method: 'rkf78'` (Runge–Kutta–Fehlberg 7(8), adaptive with local error control, `tol`) for accuracy, and `method: 'wh'` (Wisdom–Holman in democratic heliocentric coordinates, fixed `step`, symplectic) for long runs. `relativity: true` adds the star's 1PN (Schwarzschild) term. Self-checks in `tools/check_engine_nbody.py` (table consistency, two-body vs Kepler, energy and angular momentum, 8th/2nd order of convergence, time reversal, Mercury's 43″/century, an exoplanet system from elements). Verified against Horizons in `docs/fit-reports/nbody.md`. Not used by the app yet.
- **Engine 0.8.0 (PL1c, planets and moons in two layers):** *Sol layer* (`planetfixes.js`): the planet fixes are now Horizons states of the system barycentres (Horizons 1–9; 1 and 2 are Mercury's and Venus's centres, 3 the Earth–Moon barycentre), on a base of the analytic elements at TDB, with a position bound only (|Δr| ≤ 1e-5·r; the 60 s timing bound is dropped for planets). Two-body arcs for Mercury, Venus and the Earth–Moon barycentre, a Hermite correction elsewhere. *System layer*: the planet centre is the barycentre plus `planetCentreOffset(name, t)`: Earth − μ_Moon·Moon (the AA low-precision Moon), outer planets and Pluto − Σ GM_moon/GM_system · moon (the engine's own moon models). Closure against Horizons' centres: ≤ 28.5 km (Earth), ≤ 2.9 km elsewhere. *Moon fixes* (`moonfixes.js`): per moon and decade, a correction to the drawn moon's model fitted to Horizons (`tools/fit_moon_fixes.py`, `data/bodies/moon_fixes.json`): cubic B-splines times a few frequencies, in the model's radial/along-track/normal frame, meeting 1e-5 of the moon's distance. `computeSatelliteOffset` calls an element set's `_fix(t)` hook when one is installed (`computeSatelliteOffsetAnalytic` is the model). Lazy: `declareMoonFixChunks({system: [{id, from, to}]})`, `moonFixesMissing(system, t, margin)`, `addMoonFixChunk(chunk)`; `setMoonFixes(data)` for the whole file. Moon fixes move the drawn moons and moon-pinned planet-centred legs only: planet centres and `computeMoonStateAtDays` (flight legs to the Moon) keep the models, so heliocentric paths don't change when a system view loads its moons. Checked by `tools/check_moon_fixes.py` (independent Horizons grid, Cassini flybys, Huygens).
- **Engine 0.7.1 (PL1b, exact planet states per flight):** `addPlanetStates({"<planet>@<t>": [dx, dy, dz(, dvx, dvy, dvz)]})` installs fix-corrected planet states at the exact dates a flight's legs use (Lambert endpoints at a planet, flyby states, flat-schema launch and arrival), as differences from the analytic model, velocity only where the legs read it. Used where no loaded chunk covers the date, so a path drawn far from the view date is the same as with every chunk loaded (no jump when the user scrubs there). `recordPlanetQueries(on)` is the build's helper for finding those dates. Measured by `tools/check_v2_planet_states.py`.
- **Engine 0.7.0 (PL1, planet fixes; behind data, off without it):** `planetfixes.js`. `setPlanetFixes(data)` installs Horizons-anchored planets from `data/bodies/planet_fixes.json` (loaded by the v2 loader from `index.planets`); `setPlanetFixes(null)` restores the analytic planets exactly. `kepler.js` `computeStateVector`/`computeSmallBodyState` now call an element set's `_fix(t)` hook when one is installed (the analytic bodies stay exported as `computeStateVectorAnalytic`/`computeSmallBodyStateAnalytic`). The base model under the fixes: analytic elements evaluated at TT (catalog dates are UTC: `ttMinusUtcSeconds`), Earth moved from the Earth–Moon barycentre to its centre (low-precision Moon), the outer planets and Pluto moved from their system barycentres to their centres (moon wobble, `MOON_GM`). On top of it, between fixes: a cubic Hermite of (Horizons − base) in position and velocity (Earth, Mars, outer planets, Pluto), or for Mercury and Venus two-body arcs from the neighbouring fixes, smoothstep-blended. Positions and velocities match at every fix; `vel` returned by `computeStateVector` is the derivative of the position (so `planetVelocityAtDays` agrees with it). Outside the fixes' span the correction is held at its end value. The result meets plan §7.1 (|Δr| ≤ 1e-5·r and along-track ≤ 60 s) for every planet 1955–2040; before, the errors were up to 9,100 km (Mercury) to 4.5 million km (Saturn) and 17 million km (Pluto). Moons are planet-relative and so follow; Lagrange points follow (`clearLagrangeCache`, added in `lagrange.js`). v1 parity is checked with the fixes off (`loader.init(url, {planetFixes: false})`, `?planetFixes=1` on `v2/dev/parity.html` to turn them on). **Lazy loading:** the v2 app loads the fixes by decade. `declarePlanetFixChunks(table)` records which chunks exist, `planetFixesMissing(t, margin = 365)` names the unloaded ones within the margin of t, and `addPlanetFixChunk(chunk)` installs one. A date is corrected only when a loaded chunk covers it; other dates use the analytic model. Each chunk carries one overlapping fix beyond either edge, and both interpolation methods use only the two fixes bracketing t, so chunked positions equal the whole file's (checked to 1e-9 AU at every edge in `check_v2_render.py`). `planetFixesGeneration()` is bumped on every change, for caches outside the engine (the Earth-view path).
- **Engine 0.6.2 (bug fix; the Moon moves):** `MOON_ELEMENTS` now uses Meeus ch. 47 / ELP-2000/82 mean elements (Simon et al. 1994) with correct rates: the mean anomaly runs at the anomalistic month (27.55455 d, new optional `periodAnomalisticDays`, which `computeSatelliteOffset` and the hodograph prefer over `periodSiderealDays`), ω at 5.997 yr (the 8.85-yr period is the longitude of perigee's), the node at 18.60 yr in ecliptic J2000; mean longitude keeps the sidereal month. Before, the mean anomaly ran at the sidereal rate from Schlyter's epoch values (1.5 d before J2000), so the Moon drifted ~0.06°/day: vs JPL Horizons 1955–2040 max 810,626 km, median 549,702 km; now max 15,131 km, median 6,560 km (evection and variation are left). Other moons have fitted, self-consistent rates and don't change. In v1 too (branch fix-moon-rates). Flights whose drawn path moves: STEREO-B (patched arc after its 2007 lunar flyby, now split through Horizons waypoints; flyby times and altitudes of both STEREOs from Horizons), Nozomi's 1998 lunar legs, Zond 3 (estimated, dashed).
- **Engine 0.6.0 (drawing change; positions unchanged):** `getGAChain` accepts a rejected flyby fit's plain Lambert refit when it is single-pass: e < 0.85 (as before), or hyperbolic (no revolutions to miss), or spanning under 0.6 of its own period (the `check_lambert_sweep.py` threshold). New Horizons after Jupiter (e ≈ 1.4; within 0.025 AU of Horizons) and Parker's leg 45 (within 0.007 AU) are now drawn and get orbit readouts; before, the path was blank after Jupiter. v1 adopted the same rule in PR #52.
- **Engine 0.5.0 (bug fix):** `computeFlightVelocity`'s hyperbolic branch now has the correct sign on the perifocal y-rate (with a<0, y = −a·√(e²−1)·sinh H). Fixed the same way in v1 (PR #51). Drawn paths are unchanged in both apps: the only flyby that follows a Sun-hyperbolic segment is New Horizons at Jupiter, whose chain fit is rejected and refit either way. `keplerVelocity` now just calls it.
- **Engine 0.4.0 (P4a, new module, no change to existing results):** `velocity.js`. `getCraftVelocity(key, t)` returns `{au: [AU/day], kms: [km/s], speedKms}`, heliocentric, or null where `flightPositionAt` is null. `getCraftState(key, t)` returns `{pos, vel}`. The dispatch mirrors `computeMultiLegPosition` branch for branch: lambert legs (gravity-assist chain elements when the flight has flybys), the coast after the path, geocentric_orbit, planetocentric, planet_stay, loiter, and the stretches between legs. Also exported: `bodyVelocityAtDays` (Lagrange points move as the exact point does, though their positions are cached once per day; fixedPos waypoints give 0), `planetVelocityAtDays` and `keplerVelocity`. Two engine quirks are worked around here and left alone elsewhere, because v1 parity depends on them:
  - `computeStateVector`'s `vel` is the two-body velocity of the instantaneous elements, while its position follows JPL's fitted element rates. They differ by up to ~6e-4 (Jupiter, Saturn), so planet velocity is the ±0.01-day central difference of the position.
  - `computeFlightVelocity`'s hyperbolic branch had the sign of the perifocal y-rate flipped. Fixed in 0.5.0, below.
  - Checked by `tools/check_v2_render.py`: matches a ±60 s difference of the position to 1e-6 relative on 4,797 samples over all 117 flights, with planet-centred legs both unloaded and loaded.
  - `EARTH_YEAR_DAYS` in `constants.js`.
  - `getMissionsToBody`, `bodyTimelineRows`, `tlYear`/`tlDate`/`tlSpan`, `resolveBodyKeyName`, `describeLegBody`, `apsisAU`, `periodDaysFor` and `ION_THRUST_MISSIONS` in `timeline.js`.
- **Registry shape:**
  - `mergeFlightPart` takes `(key, part, data)`, not `(key, part)`, matching the loader.
  - The loader merges all of a flight's planet-centred legs as one `'sys'` part. `hasPart` accepts both `'sys'` and `'sys:<P>'`.
  - Extra exports: `setFlightOrder`, `hasFlight`, `isFullRecord`, `getVersion`, `onFlightChange`, `registerCache`, `clearCaches`, `resetRegistry`.
