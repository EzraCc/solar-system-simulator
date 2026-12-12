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

### Planet-centred fixes, sub-craft and craft (added with the first writer, H2', 2026-12-12)

- **A source in another frame** carries its own `frame` block, which overrides the top-level `frame` for its fixes. Planet-centred Horizons pulls (`CENTER` `500@699` for Saturn, `500@606` for Titan) are stored as received in km and km/s:
  `{ "id": "hz-82-saturn-…", "type": "horizons", "target": "-82", …, "frame": { "centre": "Saturn", "plane": "ecliptic", "epoch": "J2000", "posUnit": "km", "velUnit": "km/s", "time": "UTC" } }`.
- **Planetocentric legs** reference their fixes the same way: `{ "relPos": [km], "fix": "s001" }`, where `relPos` equals the fix's `pos` exactly and the fix's source is centred on the leg's `primaryBody`. The engine draws these around its own analytic planet, so a planet-centred fix is exact in the planet's frame; the planet's own ephemeris error is reported in the flight's fit report.
- **Sub-craft fixes** (a probe's own Horizons trajectory, e.g. Huygens `-150`) carry `"craft": "<craft key>"` and live in the same `fixes` list. Path legs between them go on the sub-craft's `craft[]` entry, not in the flight's `legs`.
- **`source` on events:** `milestones[]`, `timeline[]` and `craft[]` entries (and their `events[]`) may name a `sources[]` id, or a list of ids, in `source`; the check tool resolves them.
- **`calculated.fixes[id]`** may add `centre` (planet-centred fixes), `cumKmInFrame`, and `impliedDvMs` (the velocity jump between the two Lambert arcs meeting at the fix). **`calculated.legs[i].err`** adds `maxRel` (max |Δr|/r), `n` (truth samples scored), `ratio` (worst bound ratio; ≤ 1 meets every bound) and `speedRelaxed` where the speed bound was not applied (planet zones, burns, launch).

**`craft[]`** — *first case (Cassini > Huygens only); to be finalized in the full catalog audit.* Additive: v1 ignores it, the v2 build puts it in the info tier, `engine/subcraft.js` (engine 0.6.1) reads it. Only Cassini has it; no other flight gets one until that audit.

```jsonc
"craft": [
  { "key": "cassini", "name": "Cassini", "role": "primary",       // drawn from the flight's legs
    "agencies": [ { "name": "NASA/JPL", "role": "…" }, { "name": "ASI", "role": "…" } ], "source": ["…"] },
  { "key": "huygens", "name": "Huygens", "role": "sub-craft", "parent": "cassini",
    "agencies": [ { "name": "ESA", "role": "…" } ],
    "separation": { "t": "2004-12-25T02:00:00Z", "body": "Saturn", "source": "…" },   // a phase on the v2 phase bar
    "path": [ /* planetocentric-shape legs between its own fixes (h###), Saturn- then Titan-centred;
                 written by pull_horizons.py */ ],
    "landed": { "body": "Titan", "t": "2005-01-14T11:38:11Z", "latDeg": -10.573, "lonDegW": 192.335, "source": "…" },
    "end": { "lastSignal": "…", "note": "…", "source": ["…"] } }
]
```

- Before `separation` the sub-craft rides with its primary (no own position). From then on it follows `path` (Lambert arcs about the leg's `primaryBody`, a planet or a moon); between the last path fix (at the atmosphere interface) and `landed.t` its position is a straight blend in the moon's frame, flagged an estimate (the descent is not two-body); from `landed.t` it sits at `latDeg`/`lonDegW` (planetographic, west longitude) in the moon's drawn body-fixed axes, so it moves with the moon.
- The flight's `timeline[]` landing/entry/ground entries at the moon become sub-craft phases ("Huygens lands on Titan"); `check_subcraft.py` checks the landed position, that the primary's positions are unchanged, and that the phases include separation and landing.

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

## Checks

- `tools/check_horizons.py`: rendered positions against Horizons.
- `tools/fit_horizons_path.py`: the H1 fit report.
- `tools/pull_horizons.py`: the schema-2 writer (H2'): Horizons pull on UTC, error-driven fixes, legs on them, `calculated`.
- `tools/check_schema2.py`: schema-2 rules (fixedPos/relPos equal their fix, dates equal fix `t`, unique ids, sources resolve).
- `tools/audit_images.py`: image credits and terms.
- `tools/refresh_check.py`: the data-pull status.
