# Trajectory validation tooling

Large files that some tools and checks need, and how to download them: [docs/local-files.md](../docs/local-files.md).

Optional dev-only tooling. **Not part of the shipped site** — the browser
app has no server component and never touches Python; nothing here is a
runtime dependency.

**Time scales (user, 2026-12-20).** Times people type or read are UTC:
command-line dates, log lines, recorded event and arc times. TDB
(Barycentric Dynamical Time, Horizons' native clock, 69 s ahead of UTC
today) stays where the physics runs: Horizons queries and sample grids,
the engine's planet and moon positions, and the `jdTdb`/`tdbJd` numbers
kept as each value's source record. `horizons_fit.tdb_jd` and
`utc_of_tdb_jd` convert. Older reports and notes that quote TDB times
stay as written. (`fit_horizons_path.py` still compares on the TDB clock
reading, the convention the existing waypoints were built on.)

Scripts:

- `check_horizons.py` — **the trajectory verifier.** Compares the position
  the app actually renders for each leg against real JPL Horizons ephemeris.
  See its own section below.
- `split_leg_horizons.py` — the fix for a leg `check_horizons.py` shows is
  wrong: splits it through real Horizons waypoints automatically.
- `validate_trajectories.py` cross-checks this project's from-scratch
  orbital-mechanics math (`src/js/app.js`'s Lambert solver and gravity-assist
  turn-angle geometry) against an independent reference: [hapsira](https://github.com/pleiszenburg/hapsira)
  (an actively maintained fork of `poliastro`) for the Lambert transfers, and
  a from-scratch vector check of the one hard physical invariant of an
  idealized flyby (v-infinity magnitude conserved) for gravity assists.
- `check_lambert_sweep.py` screens the whole flight catalog for a real,
  structural limitation of that same Lambert solver — see its own section
  below, and read its docstring before trusting its output.

## `refresh_check.py` — what's out of date

Read-only report to run at the start of every data-refresh pass (see
`docs/project-transfer.md` §3.4):

- Horizons trajectories revised since `horizons_baseline.json` (revision
  date, trajectory kernels, "data fit through" line);
- dated `statusNote` placeholders that have passed or are marked
  planned/estimated;
- `ongoing` timeline entries to confirm.

```
tools/.venv/bin/python tools/refresh_check.py --out report.md
tools/.venv/bin/python tools/refresh_check.py --update-baseline --log "what changed" --pr "#N"   # after the pass
tools/.venv/bin/python tools/refresh_check.py --due   # is a pull due? (no network)
```

Pulls are logged in `docs/data-pulls.md`. Once the last one is more than 10
days old, the board (`work.py`, below) shows "Data pull due".

To extend a fitted planet orbit past its last phase without refitting
its history: `tools/build_orbit_phases.py <flight> --primary Mars --stop
<date> --append`.

## `build_mission_list.py` — the mission list

Builds `data/catalog/missions.json` (shown by `sources.html`) from NSSDCA's
lunar and planetary chronology, Siddiqi's *Beyond Earth*, the Horizons
spacecraft list and Wikipedia's probe and Moon-mission lists. Sources are
cached in `tools/.cache/missionlist/`. Run with `--report` to see what to
review, and with `--refresh` at each data pull. Matching rules, scope and
the reviewed overrides are in `docs/mission-list.md`.

## `audit_images.py` — gallery image credits

Finds the original file, creator and licence of every info-panel gallery
image and writes `data/images/credits.json` (shown under each tile) plus
the per-image table in `docs/CREDITS.md`. It matches each image against
the files used in its linked Wikipedia article by visual comparison;
corrections go in `MANUAL`. Wikimedia throttles anonymous clients, so it
waits 8 s between uncached requests (a full run takes about an hour;
downloads are cached in `tools/.image_audit_cache/`).

```
tools/.venv/bin/python tools/audit_images.py               # new/unverified images
tools/.venv/bin/python tools/audit_images.py --redo        # everything
tools/.venv/bin/python tools/audit_images.py --report-only # rewrite CREDITS.md table
```

## `build_helios.py` — Helios 1/2 from SPDF data

Horizons has no Helios ephemeris, so the two probes' legs come from the
mission's own daily orbit files at NASA SPDF (`helorb1.asc`,
`helorb2.asc`). The script converts their B1950 ecliptic coordinates to
J2000 and writes Lambert legs between real positions every 15 days. For
Helios 1's last years, which the file doesn't cover, it fits an orbit
and projects it as `"estimate": true` legs. Run it, then rebuild the
flight files' `legs` from `tools/.helios_cache/helios{1,2}_legs.json`.

```
tools/.venv/bin/python tools/build_helios.py --check   # data span, fit, perihelion
```

## `check_horizons.py` — real-ephemeris verification

For every Lambert leg of a flight, samples the position the app really
uses for the spacecraft (`window.__VERIFY__.computeMultiLegPosition`, the
same call the render loop makes) and compares it with JPL Horizons'
heliocentric ecliptic-J2000 position at the same instants. Reports the
worst separation per leg and how the leg is drawn (plain Lambert arc,
patched-conic propagation, or not drawn at all because `getGAChain`
rejected the fit). Spacecraft IDs live in `horizons_ids.json`; responses are
cached in `sources/horizons/check_horizons/` (gitignored). Needs Playwright, like the
sweep script; no other dependencies.

```sh
python3 tools/check_horizons.py                   # every flight with an ID
python3 tools/check_horizons.py psp bepicolombo   # just these
python3 tools/check_horizons.py --samples 40 --json out.json
```

Rough reading: under 0.05 AU matches (invisible at normal zoom); 0.05–0.15 AU
is approximate, usually unmodeled ion/SEP thrust or a long outer-system leg;
over 0.15 AU is a wrong shape, so fix it with `split_leg_horizons.py`.

As of 2026-11-17, all 466 legs with Horizons coverage are under 0.15 AU and
446 are under 0.05 AU. Not checkable: Hayabusa (Horizons only has it from
2009 on), Nozomi's 1998 lunar-swingby phase, and Tianwen-2 (no ephemeris
published; its cruise uses clearly labeled synthetic waypoints instead).

## `split_leg_horizons.py` — waypoint splitting

```sh
python3 tools/split_leg_horizons.py psp 10 --dry-run   # show planned waypoints
python3 tools/split_leg_horizons.py psp 10             # rewrite data/flights/psp.json
```

Walks Horizons' 6-hourly positions across the leg and drops a `fixedPos`
waypoint whenever the real spacecraft has swept 90° around the Sun or 150
days have passed (both adjustable), so every piece is unambiguous for the
zero-revolution solver. Automatically clips to the spacecraft's Horizons
coverage: ephemeris usually starts hours after launch, and an active
mission's predicted trajectory may end before the leg does, in which case
the last available point becomes the final waypoint. Writes an explanatory
`_comment` on the first new piece. Splitting a leg can change the incoming
velocity at the *next* gravity assist and so shift later patched legs, so
always re-run `check_horizons.py` on the whole flight afterwards. The
flight-profile timeline in the app merges each waypoint chain back into a
single coast entry, so splitting doesn't clutter the UI.

## `fit_horizons_path.py` — how far off, and what a tight fit costs

Report only (work package H1 in `docs/v2-port-plan.md` §7); it never
touches `data/flights/`.

```sh
tools/.venv/bin/python tools/fit_horizons_path.py psp --report               # also writes docs/fit-reports/psp.md
tools/.venv/bin/python tools/fit_horizons_path.py psp --json /tmp/psp.json   # every number
tools/.venv/bin/python tools/fit_horizons_path.py psp --refresh              # ignore the cache after a Horizons revision
```

Compares the engine's rendered position and velocity (run headless with
Playwright) against dense Horizons vectors: 6-hourly, hourly within
0.05 AU of Venus or Earth. Per leg: position error split radial /
along-track / cross-track, timing error, speed error. Overall: distance
travelled, stored waypoints that have moved since they were fetched, the
velocity jump at every waypoint, manoeuvres visible in Horizons' own track,
and the error at each perihelion. Ends with a dry-run greedy refinement
that counts the waypoints each §7.1 bound would need. It records the
Horizons revision, fit-to-tracking date and kernel list. It also detects
Horizons coverage defects (all-zero or frozen states) and leaves those
dates out. Comparisons use the TDB clock reading as the date, the
convention the existing waypoints were built on; the report also gives the
UTC-basis numbers. Raw responses are cached in `sources/horizons/fit_horizons_path/`.
Hand-written notes between `<!-- notes -->` markers in the markdown report
survive a rerun.

## `extend_path.py` — paths to last contact

Appends legs to a flight whose drawn path stops before the craft did: to
its `lastContact`, or for a working craft to the end of Horizons' published
trajectory. Horizons positions become solid fixedPos waypoints (every 60
degrees of sweep or 120 days, plus 5 days either side of each close
planetary pass); calculated stretches are `"estimate": true` (dashed).
Appends a sentence to the flight's statusNote saying what was added.

```sh
python3 tools/extend_path.py stereo_a --hz -234                # Horizons to its end
python3 tools/extend_path.py hayabusa2 --hz -37 --loiter ryugu --depart 2019-11-13T01:05Z
python3 tools/extend_path.py vega_1 --from-app                 # two-body from the drawn state
python3 tools/extend_path.py pioneer_8 --from-app --via hz:-20@1997-07-02   # pinned to a later Horizons point
python3 tools/extend_path.py sakigake --from-app --via Earth@1992-01-08@88790 \
    --near Earth@1993-06-15 --near Earth@1994-07-15            # through a dated swing-by
python3 tools/extend_path.py zond_3 --from-app --fit-dist 1965-07-29:2.2e6 ...  # fit to reported distances
```

`--dry-run` prints the plan. `--backprop-to` fills a gap before Horizons'
coverage by running its first state backwards (Hayabusa 2007-2009). Each
flight's statusNote records what was added and from where; the commands
used for the 2026-11-28 pass are listed in its PR. Responses are cached in
`sources/horizons/extend_path/`.

## `flight_categories.py` — near-Earth and Lagrange craft

Writes `"category"` on the flights listed in its table: `lagrange` for
Sun-Earth L1/L2 missions, `near-earth` for solar orbits within 0.1 AU of
Earth's with no other destination. The app lists these in their own legend
sections and hides them from the map unless switched on. `--check` measures
every flight's drawn path in headless Chromium (share of time at a Lagrange
point, within 0.1 AU of Earth's orbit, farther away) to review candidates.

## Planet-system views (Mercury, Venus, Mars, Jupiter, Saturn, Pluto)

Two ways to model a spacecraft in a planet's system:

- **Tours, arc by arc:** `build_planet_tour.py <flight> --primary <planet> --start <arrival> --stop <end>`
  builds `planetocentric` legs from Horizons. It finds every periapsis and
  every moon flyby (closest approach refined to 1 s) and keeps pieces under
  60° / 8 days. Used for Juno, Galileo, Europa Clipper, Cassini (Saturn) and
  New Horizons (Pluto; `--flyby-km 40000 --merge-min 5`, so the Pluto and
  Charon closest approaches 13 minutes apart both stay waypoints).
- **Orbiters, as fitted orbit phases:** `build_orbit_phases.py <flight> --primary <planet> --arrival <date> --stop <end>`
  writes a `planetOrbit` block: windows (default 30 days) of mean elements
  with secular rates, fitted to Horizons in the app's moon model, each
  halved until its worst error is under max(30 km, 1% of a). Aerobraking
  and maneuvers end up in short windows automatically. Used for MESSENGER,
  BepiColombo, Venus Express, Akatsuki and the Mars orbiters, which circle
  too often (a Mars orbiter makes ~12 revolutions a day for decades) to
  draw arc by arc. Phase times are UTC, the app's clock (Horizons vector
  times are TDB, ~64–69 s off).
- `check_orbit_phases.py [flight ...]` samples fitted orbiters in the app
  at random times and reports the error against Horizons in km.
- `build_tour_from_flybys.py tools/tours/<schedule>.json` (needs
  `tools/.venv` for hapsira's multi-revolution Izzo solver) builds a tour
  from a published flyby schedule when no ephemeris exists. Used for JUICE,
  with `tools/tours/juice_crema52.json`. See the script's docstring for the
  method and its limits.
- `fit_moon_elements.py <moon id> <planet id>` fits a moon's elements to
  Horizons in exactly the app's moon model, with M0 shifted to UTC. Options:
  `--pole RA DEC` fits in the planet's equatorial frame (output carries
  `refPoleRaDec`), for moons that precess about the equator (Phobos, Deimos,
  Saturn's inner moons). `--nodal-guess` / `--apsidal-guess` seed fast
  precession (Phobos: 826 / 413 days). Used for the Galilean, Saturnian and
  Martian moons and Charon.
- `check_horizons.py` checks planetocentric legs in the planet's frame and
  reports errors in km.

**Environment note (fixed 2026-11-17):** the old `tools/.venv` had numpy 1.26, which
predates Python 3.14. It silently corrupted results on large arrays, and its scipy optimizer did
nothing. The venv is now rebuilt from `requirements.txt` (numpy 2.5, scipy 1.18, matplotlib 3.11),
and all of that works. If you ever rebuild it, install from `requirements.txt`, not bare `hapsira`,
then run `tools/.venv/bin/playwright install chromium-headless-shell` -- a newer Playwright
needs its own browser build, and the checkers fail to launch without it.

## `timeline_data.py` — mission timeline phases

Writes each flight's `timeline` block: the phases its legs can't express
(orbit end dates, landings, surface operations, losses, impacts). The app
merges these with what the legs already give (launch, gravity assists,
fitted orbits, planet tours, moon flybys) to draw a body's mission
timeline (the "See timeline" button on a body's info panel). Edit the
table in the script and rerun; only the `timeline` block of each listed
flight is touched, as text, so the rest of the file stays as it was.

    python3 tools/timeline_data.py

## `build_textures.py` — surface maps for the sphere renderer

Downloads surface maps (NASA / JPL / USGS: public domain or NASA media)
and writes them to `data/images/textures/<name>.jpg`:
- equirectangular, 2:1, power-of-two sizes (WebGL 1 can only mipmap those);
- longitude 0 at the centre with east to the right;
- polar no-data margins filled.

Each entry in `SOURCES` carries the citation (title, credit, licence,
source page). The script writes them to `data/images/textures/manifest.json`,
which the app loads for texture paths and the in-panel credit line. It also
regenerates the map table in `docs/CREDITS.md`. Downloads are cached in
`tools/.texture_cache/` (gitignored).

Large Wikimedia Commons originals are fetched as standard-size thumbnails
(3840 px). The file servers rate-limit and reject full-size requests for
100-megapixel mosaics, and ask clients to use thumbnails.

```
tools/.venv/bin/python tools/build_textures.py            # all
tools/.venv/bin/python tools/build_textures.py europa io  # some (by file name)
```

To add a body:
1. Add an entry to `SOURCES` with full citation fields.
2. Run the script.
3. Make sure the body has an orientation: `BODY_ROTATION` in app.js for a
   planet. Tidally locked moons get theirs from their orbit.

Check the longitude convention against a known surface feature and note
it in the comment above `SOURCES`.

## `build_v2_data.py` / `check_v2_budget.py` — v2 app data

`build_v2_data.py` splits v1's `data/` (flights, bodies, image credits)
into the v2 app's lazily loaded tiers under `v2/data/`. The contract is
`docs/v2-port-plan.md` §1.2:
- `manifest.json` (unhashed) points at `index.<h>.json`: every flight's
  light record plus the names of its other files;
- per flight: heliocentric legs (`paths/`), v1 text (`info/`) and
  planet-centred legs and orbit years (`sys/<Primary>/`);
- `helio`, `bodies` and `credits` files.

`<h>` is a content hash, so the files can be cached forever. The build
checks that every flight's legs rebuild exactly from its path and sys
files, and deletes files it no longer writes. Each index record's
`derived` fields come from running the v2 JS core headless (`v2_derive.py`,
run by default); `--derived <json>` uses a precomputed file instead and
`--no-derive` leaves them null.

`check_v2_budget.py` checks gzip sizes against the plan's budgets. A
breach is a warning; with `--strict` it fails.

`check_v2_loader.py` runs `v2/dev/loader-test.html` headless against
`v2/data/`; it starts and stops its own server and exits 1 on a failure.

- `check_v2_core.py`: headless smoke test of the physics engine (`engine/`, used by v2), including a v1-vs-v2 position comparison through v1's `window.__VERIFY__` hook. Exits 1 on any failure or a difference over 1 km.
- `v2_derive.py`: runs `v2/dev/derive.html` headless to compute every flight's `derived` index fields with the v2 core; `build_v2_data.py` calls it, `-o file` writes them for `--derived`.
- `check_v2_parity.py`: full v1-vs-v2 parity (plan §1.3) over all flights through the real loader and `v2/data/` (`v2/dev/parity.html`) against v1's `__VERIFY__`: positions path-only and with tier 2, bodies, planet-centred offsets, flyby speeds and hodograph frames, derived fields. Exits 1 over 1 km or on any mismatch.

```
tools/.venv/bin/python tools/build_v2_data.py
tools/.venv/bin/python tools/check_v2_budget.py [--strict]
tools/.venv/bin/python tools/check_v2_loader.py [--real]
```

**`v2/data/` is generated:** never hand-edit it. Edit `data/` and re-run
the build, and commit the regenerated output with the change.

## `check_lambert_sweep.py` — multi-revolution screening

> For flights with a Horizons ID, prefer `check_horizons.py`. This script
> measures `getSolvedLeg`'s plain Lambert solve, which for any leg after a
> gravity assist is usually *not* what the app draws, so its ratios can
> look alarming (e≈1.0) for legs that render correctly.


`solveLambertUniversal` in `src/js/app.js` only ever solves for a
**zero-revolution** transfer: given two positions and a time of flight, it
always finds *some* orbit connecting them assuming less than one full lap
around the Sun. If the real spacecraft actually took more than one lap, the
solver doesn't error — it silently returns a different, wrong orbit that
still happens to satisfy the same two endpoints and time-of-flight. Two real
instances of this shipped and went unnoticed until visually spotted (Solar
Orbiter's first leg, NEAR Shoemaker's post-Earth-flyby leg — both fixed by
splitting the leg through real JPL Horizons waypoints; see `CHANGELOG.md`).

This script automates the *screening* step of finding more: for every
Lambert leg in the catalog, it computes the ratio of (leg duration) to (the
solved orbit's own Keplerian period). A ratio near or above 1.0 means the
transfer took about as long as its own orbit's natural period — the regime
where "did this only take one lap" becomes doubtful.

**Read the script's own docstring before treating its output as a bug
list.** It's a heuristic, not a verifier: many real multi-gravity-assist
missions (PSP, BepiColombo, JUICE, Rosetta, Solar Orbiter) legitimately fly
long, resonant, near-one-lap coast legs by design, and look identical to a
genuine bug from inside the app. Confirming a flagged leg one way or the
other requires an independent source of truth — cross-checking against real
ephemeris (JPL Horizons, if the mission has a spacecraft target ID) the same
way the two known bugs were found.

Requires Playwright (a browser automation library, not just an HTTP
client) rather than plain `requests`, because it needs the app's Lambert
solver to actually run in a JS engine:

```sh
pip install playwright
playwright install chromium
python3 tools/check_lambert_sweep.py                    # whole catalog
python3 tools/check_lambert_sweep.py bepicolombo lucy    # just these flights
python3 tools/check_lambert_sweep.py --threshold 0.5     # lower the bar
```

Run this whenever adding or editing a multi-leg flight's Lambert legs,
especially any leg with a duration measured in months rather than weeks.

## `validate_trajectories.py`

## Setup

```sh
python3 -m venv tools/.venv
tools/.venv/bin/pip install -r tools/requirements.txt
```

`hapsira` publishes a pure-Python wheel, so this installs cleanly on any
Python 3.8+ with no compiler needed. (`pykep` — the one library with a
dedicated multi-gravity-assist module — only ships prebuilt wheels through
Python 3.13 and would need its C++/boost core built from source on newer
interpreters; not worth the added fragility for a verification-only tool.)

Note: `hapsira`'s higher-level `Orbit`/`Ephem` classes currently fail to
import against recent `astropy` releases (an internal function they
depend on, `matrix_product`, was renamed upstream). This script only uses
the lower-level `hapsira.iod.izzo.lambert` solver directly, which is
unaffected.

## Regenerating the input data

`validation_data.json` is a one-time dump from the app's own headless Node
test harness (see the session's established pattern: copy `app.js`, inject
a `globalThis.__DEBUG__`-gated hook before `requestAnimationFrame(frame)`
in `bootstrap()`, run under Node with `data/` served locally) -- predates
the permanent `window.__VERIFY__` hook the app now ships with (see
`check_lambert_sweep.py`'s section above), which covers most of what a
fresh regeneration would need without the copy/inject step; extend that
hook's exposed function list in `app.js`'s `bootstrap()` if the fields
below need refreshing, rather than reaching for the old Node pattern. It is
**not** regenerated automatically — this script only reads it. To refresh
it (e.g., after changing which legs/flybys to validate, or after a real
physics change to `app.js`), re-run that extraction pattern to dump:
- `legs`: for each test leg, `r1_AU`/`r2_AU` (real ephemeris positions at
  the leg's actual depart/arrival dates), `tofDays`, and the app's own
  `getSolvedLeg` velocity at both ends (via `computeFlightVelocity`).
- `gaEvents`: for each test flyby, `getGAEvents`' own `speedInKmS`/
  `speedOutKmS`, plus the actual incoming/outgoing heliocentric velocity
  **vectors** (`velIn_AUday`/`velOut_AUday`, from the preceding/following
  leg's elements evaluated at the flyby date via `getGAChain`).
- `planetStates`: each flyby planet's own heliocentric position/velocity
  at the flyby date (`computeStateVector`), for converting to/from the
  planet's own reference frame.

## Running

```sh
tools/.venv/bin/python3 tools/validate_trajectories.py
```

Prints a pass/fail table. As of this writing: all checks pass, with
Lambert velocities matching hapsira to ~1e-10 km/s (floating-point noise,
not a meaningful discrepancy) and gravity-assist v-infinity conserved to
0.00% across every tested flyby.

If a real discrepancy ever turns up, treat it as a genuine bug report
against `src/js/app.js`, the same as any other verified finding.

## `pull_horizons.py` + `check_schema2.py` — the schema-2 writer (H2')

```
tools/.venv/bin/python tools/pull_horizons.py cassini --part cruise --report   # dry run: fixes, legs, errors
tools/.venv/bin/python tools/pull_horizons.py cassini --part all --write       # needs a clean engine/ + tools/
tools/.venv/bin/python tools/pull_horizons.py cassini --part tour-measure      # existing planet-centred legs vs Horizons
tools/.venv/bin/python tools/check_schema2.py cassini
```

A mission that has no entry in `PLANS` brings its own plan as a JSON file: `--plan FILE` (also for `thrust_fit.py`, `thrust_refit.py`, and as
`"plan"` in a `thrust_pieces.py` plan). It can mark stretches as planned (`predicted`) and give the record's breaks, where no burn and no leg may
stand. `--draft FILE` writes a trial copy from uncommitted code; its stamp ends in `-dirty`, which `check_schema2.py` refuses. Both are described at
the top of `pull_horizons.py`.

Before a midway fix is added, `--coast` looks for a push that explains the miss (`unknown_force.py`), and flies it as an
"unknown force". `--no-forces` skips that. To look at the midway fixes of a flight file without changing it:

```
tools/.venv/bin/python tools/unknown_force.py lucy --fix f008
```

For a craft whose record has been checked (`data/horizons-check/<craft>/`), `--coast` reads the path from the
mission's own files through `clean_record.py`, never across a flagged jump, and asks Horizons only for the dates no
file covers (`--served` reads Horizons' rows as before). At a position jump there is no burn: the path breaks there
(a fix either side) only where a coast would otherwise miss the bound, and another tool's kick that is really a jump is
taken out. Burns the check found and the detector missed are fitted too. `area_fit.py` fits a craft's effective area for
sunlight by distance from the Sun, for craft with no engine arcs (Lucy).

**Files made on an older planet table** (Voyager's, the Pioneers': DE118) are moved to DE440, where our planets are, by
`planet_tables.py`: each planet-centred stretch keeps its place from the planet, and each Sun-centred one gets the shift
gravity demands between the two planets' own shifts. `planet_tables.py measure FILE.bsp ID` tells which table a file was made
with, where the file shows it. The record is `madeWith` in `data/horizons-check/<craft>/files.json` (`check_planet_tables.py`:
an unknown table passes where the worst case is 10 km or less; the rest are listed by name in `UNSETTLED`).
`check_handovers.py` measures the drawn jump at every change between Sun and planet, for every flight, against a list of the known ones.

Pulls Horizons on UTC (`TIME_TYPE=UT`), places fixes under the §7.1 bounds
(forward-horizon seeding, refine, thin, then an engine-verified pass), and
writes `sources` / `fixes` / legs / `calculated` per `data/README.md`.
Shared maths (UTC→TDB, universal Kepler, Lambert, bounds, horizons) is in
`horizons_fit.py`. Per-flight settings live in `PLANS` at the top of the
writer. Commit code first; the writer refuses `--write` on a dirty tree and
stamps `calculated.tool` with the commit.

## `build_site.py` — the published copy

The Pages workflow builds it on each push to `main`: tracked files, v2's code joined (`bundle_v2.py`) and minified. The 58
modules v2 needs at the start become one `v2/src/main.js`; the views loaded on demand stay separate files and share the same
running modules. Code and styles are asked for with `?v=` and a hash, so a returning phone can't mix old files with new ones. No Node. The source isn't touched, so `python -m http.server` on the repo still runs
the separate modules. `check_bundle.py` compares both copies: exports, and every flight's positions, to the last digit.

## `check_engine_gmat.py`, `gmat_run.py`, `physics_gaps.py` — the physics against GMAT

What was found, the limits, and what to do when the engine changes: [docs/physics-tests](../docs/physics-tests/README.md).

- `check_engine_gmat.py` compares the engine with GMAT, flown on the spot where it is installed (in `check_all.py`); `--record` writes the results.
- `gmat_cases.py` holds the flights, the limits, and the known misses.
- `gmat_run.py [case ...]` flies the cases in GMAT, for new or changed ones.
- `physics_gaps.py [--record]` measures the forces we leave out. It and `gmat_run.py` need GMAT and the mission files:
  [docs/local-files.md](../docs/local-files.md) says how to get them.

## `work.py` — the to-do folder

Tasks are small text files in `work/` (not in git), one each, in plain words, in folders: `ui/`, `engine/`, `missions/`,
`data/`, or any you add. `work/inbox/` takes notes in any form. The maintainer writes them and agents never edit them.

**The maintainer never says which project files a task concerns.** The coordinator reads new tasks and notes, looks in the
code, and adds it with `sort` (kept in `work/sorted.json`). Notes in the inbox become tasks in the maintainer's own words.

    tools/.venv/bin/python tools/work.py sort moon-labels --touches v2/src/render/ [--needs R017]
    tools/.venv/bin/python tools/work.py board                      # writes work/BOARD.md: under way, ready, waiting
    tools/.venv/bin/python tools/pipeline.py build moon-labels      # an agent does an engine or UI task
    tools/.venv/bin/python tools/work.py start NAME [NAME ...]      # or: a worktree to do it in yourself
    tools/.venv/bin/python tools/work.py done NAME                  # after the merge (`release NAME`: given up)

- **No races:** starting a task claims its files (`work/claims.json`, one writer, under a lock), and a task that overlaps
  with a claim doesn't start. The claim lasts until the merge; after a build it shrinks to the files that really changed.
- Requests of the pipeline are on the board by themselves. `work/engine/R019.md` says one in
  plain words (the board shows a task's first line, so no file names there), and
  `decide R019 merged` closes it. Reports of builds are copied to `work/reports/`.
- `CHANGELOG.md`, `docs/CREDITS.md`, `tools/README.md`, and `tools/check_all.py` are never a reason to wait: most changes add a
  line there. At a merge conflict keep both.
- `after: 2027-01-15` in a task's header keeps it off the board until that day has passed. "Data pull due" comes on by itself.
- `work/HANDOFF.md` is the coordinator's page for the next session: open pull requests, what is half done, what to watch. Short, and
  rewritten at every pause. What to do next is on the board, not there.
- Merges stay one at a time, when all checks pass. Tests: `check_pipeline.py`.

## `pipeline.py` — mission audits by agents

One session per mission reads the sources and checks the trajectory data (job `base`). The jobs `text`, `bodies`, and
`path` are branches of it, so they already know the sources; `review` starts fresh. The agents are defined in
`.claude/agents/`, and work in `staging/pipeline/<mission>/` (not in git). Needs the `claude` command.

    tools/.venv/bin/python tools/pipeline.py new hayabusa          # then fill in its brief.md
    tools/.venv/bin/python tools/pipeline.py run hayabusa base
    tools/.venv/bin/python tools/pipeline.py run hayabusa text     # can run beside bodies
    tools/.venv/bin/python tools/pipeline.py status

**Mission agents touch their mission's data and nothing else.** Each one runs with the whole project read-only (`bwrap`,
from the package `bubblewrap`; without it no agent starts), except its job's folder and the source archives. So two
missions side by side can't change the engine, the tools, the app, or each other's files. What they need changed there,
they ask for, and the coordinator (the session the maintainer talks to) answers:

    tools/.venv/bin/python tools/pipeline.py requests                       # what is open
    tools/.venv/bin/python tools/pipeline.py decide R001 build "why"        # or elevate, decline, merged
    tools/.venv/bin/python tools/pipeline.py build R001                     # the engine or UI agent makes the change

- **To the maintainer (`elevate`):** a new force or model, a changed limit, sign, or frame, anything that moves an audited
  mission, anything new to see or press in the app, and whatever the coordinator isn't sure of. After the answer, `decide`
  again with it.
- **Models:** the mission, engine, and UI agents use Sonnet, the reviewer Opus. Give an engine agent `--model opus` only for
  physics design or a bug whose cause is hard to find; `--model haiku` does for mechanical edits. `--again` keeps the model.
- `pipeline.py tell moon-labels "message"` (or `tell hayabusa/text "message"`) leaves a message for an agent that is working.
  It gets it after its next step, and once more before it ends, so nothing is missed (`agent_inbox.py`, a Claude Code hook).
  If it has ended, it gets it when it goes on with `--again`. Agents can't write to an inbox.
- **Batches and clears:** start a batch of two or three independent builds, let them finish and merge, then clear. From 150,000 tokens of
  context on, `build`, `run`, and `work.py start` refuse to start anything new (`--again` still goes on with what is under way).
  `pipeline.py context` says how full it is. The reason for the number is beside `FULL` in `pipeline.py`.
- **To an agent (`build`):** a clear bug with a clear fix. `engine` changes `engine/` and `tools/`, `ui` changes `v2/`. Each
  works in a git worktree (branch `agents/r001`, from `main`) and commits nothing. Two builds run side by side unless they
  change the same files (`work.py`, below); `build R019 R021` gives one agent several at once.
- **By the coordinator:** `data` requests (files that missions share), one at a time.
- **An audited mission that is live** is checked by `verify`: `new psp`, a line or two in its brief, then `run psp verify`. A fresh
  reviewer tests the live file against its sources, the launch first. It needs no other job.
- **Then:** read the diff in `staging/pipeline/requests/R001/tree`, commit it there, and open a PR. When it is merged:
  `decide R001 merged "PR #N"`, `git worktree remove --force` its folder, and `run MISSION JOB --again --note "R001 is in"`.
- **Don't change the main checkout's engine, tools, or `data/bodies/` while a job runs** (`status` shows it): no pull, no
  branch switch. If it happens, the job's last line in the log says so, and the job has to run again.

`pipeline.py online -- tools/X.py ...` runs a tool that may ask Horizons, one at a time across all missions;
`offline --` runs one with the network blocked. Measured 2026-12-25: a branch of a 30,000-token session reused all of
it and cost under a cent before doing any work; a fresh start on the same files cost 10 cents.

The tools it uses, each also usable by hand:

- `launch_report.py`: what the app shows from liftoff until the craft leaves Earth, to put beside the published launch.
- `assemble_flight.py`: one flight file from its pieces in time order: calculated stretches (`anchor_path.py`), stays at a body, and Horizons
  stretches (`pull_horizons.py`), each with its own mass, sunlight, and thrust; stops at an overlap, and at a gap or jump nobody declared.
- `audit_text.py`: checks a mission's text (sources, dates, facts told twice) and puts it into the flight file.
- `thrust_pieces.py`: ion thrust fitted one orbit solution at a time, then joined with one mass history.
- `anchor_path.py`: a calculated path for a craft with no trajectory data (`docs/fit-reports/anchor-paths.md`). A published distance, ion
  speed change, or amount of xenon is a check, or shapes the path where the input says `"fit": true` with its margin.
- `check_pipeline.py`, `check_anchor_path.py`, `check_assemble_flight.py`: their tests, in `check_all.py`.
