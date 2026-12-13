# Mission data set: spacecraft trajectories, flybys and sources

Real interplanetary spacecraft missions (probes, orbiters, landers; 1959 to now) as JSON: launch, flybys and gravity assists, transfer orbits, planet tours, and Sun–Earth L1/L2 stays. Trajectory positions come from JPL Horizons ephemerides and other cited sources; the transfer arcs between them are calculated with the orbital-mechanics engine in `../engine/`. Used by the Solar System Simulator (v1 at `/`, v2 at `/v2/`).

**Whose data this is.** The trajectories, images and texts are borrowed: JPL Horizons, NASA, ESA, JAXA, NSSDCA, A. A. Siddiqi's *Beyond Earth*, Wikipedia and others. Each value keeps its source's terms, and every source is credited (`../docs/CREDITS.md`, and per flight in `dataSources`). Our own contribution is the selection and curation, the calculated (derived) values, and the tools. Any licence on this project covers only that contribution.

## Layout

| Path | Contents |
|---|---|
| `flights/<key>.json` | One flight (mission or craft): metadata, text, legs, and (schema 2) source fixes plus derived fit values |
| `flights/manifest.json` | Flight keys in launch order |
| `catalog/missions.json` | Every mission that left Earth orbit or tried to, 1958 onward, with sources; `flights` links to mapped ones |
| `bodies/info.json` | Planets, moons and small bodies: text and figures |
| `images/` | Small borrowed previews (credited in `images/credits.json`) linking to full-quality originals |

## Flight file schema 2 (provenance; D1, 2026-12-11)

Schema 2 adds three blocks to a flight file: `sources` and `fixes` (the source layer) and `calculated` (the derived layer; named so it doesn't clash with the v2 index's own `derived` fields). Every schema-1 field stays as it is, so v1 reads schema-2 files unchanged: v1 ignores unknown keys, and legs still carry `fixedPos`.

```jsonc
{
  "schemaVersion": 2,

  // ---- SOURCE LAYER: values as received, never altered ----
  "sources": [
    {
      "id": "hz-2026-12-08",               // referenced by fixes[].source
      "type": "horizons",                   // horizons | publication | dataset
      "target": "-96",                      // Horizons COMMAND
      "revision": "2026-12-08",             // the "Revised:" header date
      "fitThrough": "2026-11-15",           // last tracking used; after this, prediction
      "kernels": ["parker_od268...bsp", "..."],   // SPK names from the header, as listed
      "fetched": "2026-12-11T17:20:00Z",
      "query": { "CENTER": "500@10", "REF_PLANE": "ECLIPTIC", "REF_SYSTEM": "J2000",
                 "VEC_TABLE": "2", "OUT_UNITS": "AU-D", "TIME_TYPE": "UT" },
      "sha256": "…"                         // of the dense response the fixes were taken from (not stored)
    }
    // publications: { "id", "type": "publication", "citation", "page", "url", "fetched" }
  ],
  "frame": { "centre": "Sun", "plane": "ecliptic", "epoch": "J2000",
             "posUnit": "AU", "velUnit": "AU/day", "time": "UTC" },
  "fixes": [
    {
      "id": "f042",
      "t": "2021-11-23T18:00:00Z",          // UTC, the catalog's time scale
      "tdbJd": 2459542.2508,                // same instant in TDB (Horizons' native scale)
      "pos": [-0.0484559267, -0.1381960143, 0.0008595079],   // full precision, as received
      "vel": [ 0.01, -0.02, 0.0003 ],       // as received
      "source": "hz-2026-12-08",
      "kind": "tracked",                    // tracked | predicted (from the source's fitThrough)
      "history": [                          // replaced values, newest first (incremental pulls)
        { "pos": [], "vel": [], "source": "hz-2026-11-28", "replaced": "2026-12-11" }
      ]
    }
  ],

  // ---- DERIVED LAYER: calculated by us, stamped with how ----
  "calculated": {
    "engine": "0.1.0",                      // engine/VERSION used
    "tool": "fit_horizons_path.py@<git commit>",
    "generated": "2026-12-11T18:00:00Z",
    "forceModel": "two-body",               // two-body | two-body+planets | +srp(…)
    "tolerances": { "relPos": 1e-5, "timingS": 60, "relVel": 1e-3, "floor": "source" },
    "fixes": {                              // keyed by fix id
      "f042": { "why": "fit",               // flyby | burn | drift | seam | sweep | fit
                "horizonDays": 41.2,        // forward horizon from this fix (plan §7.2, check 3)
                "cumKm": 3.81e9, "cumDvKms": 21.9,
                "burn": { "dvMs": 0.34, "src": "NASA blog, 2019-12-08" } }   // only for why=burn
    },
    "legs": {                               // keyed by leg index, as a string
      "20": { "err": { "maxKm": 36, "radialKm": 5, "alongKm": 34, "crossKm": 9,
                       "timingS": 0.3, "speedMs": 0.1 } }
    }
  },

  // ---- LEGS (schema 1, unchanged): what the apps draw ----
  "legs": [
    { "type": "lambert",
      "fromBody": { "fixedPos": [], "fix": "f041" },   // fixedPos == fixes[f041].pos (checked)
      "toBody":   { "fixedPos": [], "fix": "f042" },
      "departDate": "2021-10-…Z", "arrivalDate": "2021-11-23T18:00:00Z" }
  ]
}
```

**Rules**
- **Source values are never overwritten.** A newer pull replaces a fix's `pos`, `vel`, `source` and `kind`, and moves the old values into `history` with the date they were replaced.
- **Times:**
  - `t` is UTC (Horizons queried with `TIME_TYPE=UT`); `tdbJd` keeps the native scale.
  - Every `fixedPos` leg endpoint must reference a fix (`fix`), and its date must equal that fix's `t`. The check tool enforces both.
- **Precision:** numbers are stored as received, never rounded.
- **Anything in `calculated` can be regenerated** from the source layer with the stated engine version and tool (`tools/reproduce.py`, WP D3). A change in engine or tool that alters it bumps `engine/VERSION` or is reviewed as a data change.
- **Code first, then data, in separate commits (maintainer, 2026-12-11).** Changes to the physics engine or the data tools are committed on their own first. Data pulls and fits run afterwards from that committed code, and their output goes in a later, separate commit.
  - `calculated.tool` and `calculated.engine` therefore name code that exists in the history, and anyone can check it out and reproduce the data.
  - Writing tools refuse to `--write` when `engine/` or `tools/` has uncommitted changes, and record the HEAD commit they ran from.
  - Never mix a physics or tool change and a data refresh in one commit.
- **Without a source:** flights or spans with no Horizons data (calculated from published orbit figures) have no fixes. Their legs keep `"estimate": true` (drawn dashed) and cite a `publication` source.
- **Size:** fixes add about 0.2 KB each, a few hundred per long mission. The dense Horizons download used for fitting is not stored, only its `sha256` and revision.
- **Pulls** (plan §8.2):
  - A **routine pull** refreshes fixes from the previous `fitThrough` onward and spot-checks a few older tracked fixes.
  - A **full audit** re-fetches the whole record.

### Schema 2 for sources other than Horizons (pre-Horizons, foreign, other datasets)

Many flights have no Horizons trajectory: most launched before about 1990, Soviet and Chinese missions, and some ESA/JAXA spans. Schema 2 covers them by what their source actually gives.

| Source gives | Source layer (as received) | Derived layer (ours) |
|---|---|---|
| **States** (position + velocity): Horizons, an agency's SPICE kernels (e.g. ESA/JAXA), NASA SPDF (Helios) | `sources[]` (`type`: `horizons` / `spice` / `dataset`, with file name, URL, checksum) + `fixes[]` | legs between fixes |
| **Orbital elements** (NSSDCA perihelion/aphelion/inclination/period; Siddiqi) | `sources[]` with `type: "publication"` and `values.elements` (e.g. `{ "q": 0.806, "Q": 0.995, "i": 3.35, "period": 311.6, "epoch": "…" }`) + citation/page | `calculated.waypoints[]`, calculated from the elements |
| **Events** (launch time, flyby date and distance, landing, last contact, perihelion dates) | `sources[]` with `values.events` (`[{ "type": "flyby", "body": "Venus", "t": "…", "distanceKm": 7600 }]`) + citation | constraints for calculated paths; check 4 for fitted ones |

- **`calculated.waypoints[]`:** positions we calculated, never presented as measurements. Each is `{ "id": "w07", "t", "pos", "vel"?, "generator": "build_solar_orbit.py@<commit>", "inputs": ["nssdc-1960-001A"] }`. Legs reference them with `"wp": "w07"` (a measured fix uses `"fix"`). Legs built on waypoints keep `"estimate": true` (drawn dashed).
- **The same rules apply as for Horizons:** source values are never overwritten, every derived value names its generator and engine version, and code is committed before the data it produces.
- **A source with nothing to draw** (launch failures, craft lost in Earth orbit) stays in `catalog/missions.json` only.

### How the engine and the apps use schema 2
- **Legs (schema 1) are what both apps draw;** v1 ignores everything new.
- **The engine (v2) additionally uses:**
  - **The last fix's `vel`** to coast past the end of a path. Today it uses the last Lambert leg's end velocity, which is wrong after a burn there.
  - **Fixes as restart points** for the gravity-assist chain. Today `getGAChain` runs from launch, so a jump in time reaches back only to the nearest fix.
  - **`calculated.fixes` checkpoints** (`cumKm`, `cumDvKms`) for odometer and delta-v readouts.
- **A leg's `model`** (later, with the E1–E3 physics upgrades) names a force model other than two-body Lambert (e.g. `"integrated:planets+srp"`). Absent means two-body Lambert, which is what v1 draws. Legs with another model are excluded from v1/v2 parity, since v1 can't draw them.
- **The v2 data build** puts `sources`, `fixes` and `calculated` into a lazy per-flight **provenance** file (`prov/`), loaded only for power users or when the engine needs a fix velocity. They never go in the startup index.

## Planet fixes (`bodies/planet_fixes.json`; PL1, engine 0.7.0; barycentres since PL1c, engine 0.8.0)
**Close, not definitive.** Every value here is within a stated bound of JPL Horizons, which is the definitive source: use Horizons (https://ssd.jpl.nasa.gov/horizons/) where exact values matter. Accuracy: each system barycentre within 1e-5 of its distance from the Sun (`bodies.<Name>.bound`; Mercury ≤ 545 km … Pluto ≤ 38,000 km); planet centres add their moons' offset, ≤ 28.5 km (Earth) and ≤ 3 km elsewhere off Horizons' centres. Horizons targets 1–9 (system barycentres; 1 and 2 are Mercury's and Venus's centres, 3 the Earth–Moon barycentre), centre 500@10 (the Sun), ephemeris DE441 (per `sources[].ephemeris`).
Planets are treated like craft: where the analytic model (JPL approximate elements) breaks plan §7.1, Horizons fixes anchor it. Same two layers as schema 2:
- **Source layer:** `sources` (one per body: `id` `hz-<target>`, `type` `horizons`, `target`, `fetched`, the exact `query` with `TIME_TYPE=UT`, `sha256` of the responses), and `bodies.<Name>.fixes`. For size, fixes are rows, not objects: `fixColumns` = `["jdUt", "x", "y", "z", "vx", "vy", "vz"]` (AU, AU/day, Sun-centred ecliptic J2000, the system barycentre since PL1c). Values are Horizons' own, unaltered. Each body also gives `target`, `source` (the source id) and `method` (`hermite` or `kepler`, how the engine interpolates between fixes).
- **Calculated layer:** `calculated` with `engine` (version), `tool` (`fit_planet_fixes.py@<commit>`), `generated`, `model`, `tolerances` and a per-body summary (`fixes`, `meanSpacingDays`, `maxKm`, `maxRel`, `maxTimingS` on the dense truth grid, `baseMaxKm` without fixes, `twoBodyHorizonDays`, `method`).
- **Fix placement:** the fewest fixes that keep every truth sample (Mercury 1 d, Venus/Earth/Mars 2 d, outer 10 d, Pluto 20 d) within 0.85 × the bound: greedy, worst sample first, then thinned. The span is 1954-12-01 to 2041-02-01, so the app's 1955–2040 range lies inside it.
- **Regenerate:** `tools/.venv/bin/python tools/fit_planet_fixes.py --write` (refuses with uncommitted engine/ or tools/ changes). Check: `tools/check_planets_horizons.py --fixes`.
- **Apps:** v1 ignores the file. The v2 build splits it by decade into `planets/<decade>.<hash>.json` (fixes unaltered, plus the nearest fix beyond each edge; the first and last chunks are open-ended) and `planets/meta.<hash>.json` (`sources` and `calculated`, never fetched at boot). `index.planets` = `{meta, chunks: [{id, from, to, file}]}`, with from/to in days since J2000 (UT). The view asks for the chunks within ±365 days of its date, and the loader fetches them. **Exact planet states (PL1b):** each path file carries `planetStates` (`{"<planet>@<t>": [dx, dy, dz(, dvx, dvy, dvz)]}`: the fix-corrected state minus the analytic model's, AU and AU/day, t in days since J2000 as the engine computes it from the leg's date; velocity only where the legs read it) and `planetStatesFrom` (`{engine, planetFixes}` stamp), computed by the build (`tools/v2_planet_states.py`) from these fixes; flat-schema flights, which have no path file, carry `planetStates` in their index record. The loader hands them to the engine before the legs, so a flight's Lambert endpoints and flyby states are exact without the chunks of its years.


## Moon fixes (`bodies/moon_fixes.json`; PL1c, engine 0.8.0)
**Close, not definitive.** Each drawn moon is within its bound of JPL Horizons, the definitive source (https://ssd.jpl.nasa.gov/horizons/). Bound: max(1e-5 × the moon's distance from the planet's centre, 10 km) (`moons.<Name>.bound`, with the largest error found, `maxKm`; 10 km is half a pixel at the system view's closest zoom; accepted 2026-12-13). Horizons target, centre (the planet's centre, 500@x99) and ephemeris (DE441 for the Moon, mar099, jup365, sat441, ura184, nep098, plu060) in `moons.<Name>.horizons`; one source per moon and decade in `sources` (query, pull date, sha256).
- **Stored:** a correction to the engine's moon model per moon and decade (`chunks.<decade>.pieces`): cubic B-splines times a few frequencies in the model's radial/along-track/normal frame (see `model`). Derived data, stamped in `calculated` (engine, tool commit, date, tolerances); each piece gives `maxKm`, `maxRel`, `maxOfBound` and `beforeMaxKm` (the model alone).
- **Regenerate:** `tools/.venv/bin/python tools/fit_moon_fixes.py --write` (clean tree; `--only Saturn[:Titan]`, `--decades`). Check: `tools/check_moon_fixes.py` (independent Horizons grid; `--cassini` for Cassini's flybys and Huygens).
- **Apps:** the v2 build splits it into `planets/moons/<system>/<decade>` chunks (`index.moons`), loaded by that system's view.

## Checks

- `tools/check_horizons.py`: rendered positions against Horizons.
- `tools/fit_horizons_path.py`: the fit report and (H2) writes fixes in this schema.
- `tools/audit_images.py`: image credits and terms.
- `tools/refresh_check.py`: the data-pull status.
