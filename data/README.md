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
  // Fixes are rows (compact, 2026-12-12): one array per fix under fixColumns.
  "fixColumns": ["id", "t", "tdbJd", "x", "y", "z", "vx", "vy", "vz", "source", "kind"],
  "fixes": [
    // t: UTC, the catalog's time scale; tdbJd: the same instant in TDB (Horizons' native
    // scale); x..vz: full precision, as received, in the source's frame; kind: tracked |
    // predicted (from the source's fitThrough) | approximate (from a file not fitted to
    // tracking; the legs that end there have `estimate: true` and are drawn dashed)
    ["f042", "2021-11-23T18:00:00Z", 2459542.2508, -0.0484559267, -0.1381960143, 0.0008595079,
     0.01, -0.02, 0.0003, "hz-2026-12-08", "tracked"]
  ],
  "fixExtras": {                            // only fixes that have more than the columns
    "f042": { "history": [                  // replaced values, newest first (incremental pulls)
      { "pos": [], "vel": [], "source": "hz-2026-11-28", "replaced": "2026-12-11" } ] }
  },

  // ---- DERIVED LAYER: calculated by us, stamped with how ----
  "calculated": {
    "engine": "0.1.0",                      // engine/VERSION used
    "tool": "pull_horizons.py@<git commit>",
    "generated": "2026-12-11T18:00:00Z",
    "forceModel": "two-body",               // two-body | two-body+planets | +srp(…)
    "tolerances": { "relPos": 1e-5, "timingS": 60, "relVel": 1e-3, "floor": "source" },
    "fixColumns": ["id", "why", "horizonDays"],   // why: flyby | burn | drift | seam | launch | start | end | fit
                                            //   | perihelion | soi | gravity | encounter | provisional
    "fixes": [["f042", "fit", 41.2]],       // horizonDays: forward horizon from this fix (plan §7.2)
    "burns": [ { "fixes": ["f101", "f102"], "dvMs": 450.2, "from": "…Z", "to": "…Z" } ],
    "legColumns": ["leg", "maxKm", "timingS", "ratio"],   // leg index; worst error vs the source;
    "legs": [[20, 36.0, 0.3, 0.42]],                      // ratio <= 1 meets every bound
    // pull_horizons.py --coast: fixes at events, n-body coast legs between them. A midway fix
    // the physics could not do without is why "provisional" and listed here, with the miss of
    // the coast it splits and the engine that needed it; tools/check_provisional_fixes.py
    // retests each at every engine minor version and says when it can go.
    "provisional": [ { "fix": "f117", "reason": "the n-body coast from f116 to f118 misses …",
                       "missKm": 1191.1, "alongKm": -1190.0, "crossKm": 12.0, "timingS": -56.3,
                       "ofBound": 1.09, "engine": "0.21.0", "retestWhen": "each engine minor version …",
                       "noForce": "…" } ],                // why no unknown force could stand in for it
    // Pushes the record shows and no source explains, flown in place of midway fixes
    // (tools/unknown_force.py): each push with its ranges and evidence. "cause" is always "not known".
    "unknownForces": [ { "coast": ["f026", "f027"], "replaced": 1, "numbers": 5, "missKmBefore": 1098.0,
                         "missKmAfter": 127.0, "engine": "0.42.1", "pushes": [ { … } ] } ],
    // Where the path stops and starts again: a jump of the record ("break") or time with no path
    // ("gap"). No leg crosses one, and no burn stands there.
    "breaks": [ { "kind": "break", "fixes": ["f004", "f005"], "from": "…Z", "to": "…Z", "km": 443708.9,
                  "ms": 44.151, "why": "a plan of January 2009 meets one of December 2009" } ],
    // tools/assemble_flight.py: what the file was put together from. legs: [first, last].
    "pieces": [ { "kind": "calculated", "from": "…Z", "to": "…Z", "legs": [0, 2], "tool": "anchor_path.py@…" },
                { "kind": "stay", "body": "itokawa", "from": "…Z", "to": "…Z", "legs": [3, 3] },
                { "kind": "horizons", "from": "…Z", "to": "…Z", "legs": [5, 12], "tool": "pull_horizons.py@…" } ]
    // Summary only: per-leg radial/along/cross/speed detail, cumulative distance and implied
    // speed changes are regenerated by re-running the tool (no --write).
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
- **Source values are never overwritten.** A newer pull replaces a fix's position, velocity, `source` and `kind`, and moves the old values into its `fixExtras` `history` with the date they were replaced.
- **Times:**
  - `t` is UTC (Horizons queried with `TIME_TYPE=UT`; a source with `TIME_TYPE: "TDB"` holds rows received on that scale, their `t` converted to UTC); `tdbJd` keeps the native scale.
  - Every `fixedPos` leg endpoint must reference a fix (`fix`), and its date must equal that fix's `t`. The check tool enforces both.
- **Precision:** numbers are stored as received, never rounded.
- **Anything in `calculated` can be regenerated** from the source layer with the stated engine version and tool (`tools/reproduce.py`, WP D3). A change in engine or tool that alters it bumps `engine/VERSION` or is reviewed as a data change.
- **Code first, then data, in separate commits (maintainer, 2026-12-11).** Changes to the physics engine or the data tools are committed on their own first. Data pulls and fits run afterwards from that committed code, and their output goes in a later, separate commit.
  - `calculated.tool` and `calculated.engine` therefore name code that exists in the history, and anyone can check it out and reproduce the data.
  - Writing tools refuse to `--write` when `engine/` or `tools/` has uncommitted changes, and record the HEAD commit they ran from.
  - Never mix a physics or tool change and a data refresh in one commit.
- **Without a source:** flights or spans with no Horizons data (calculated from published orbit figures) have no fixes. Their legs keep `"estimate": true` (drawn dashed) and cite a `publication` source.
- **Size:** fixes are rows (about 0.2 KB each), and the flight file is written with every scalar array on one line (`horizons_fit.write_json`); `calculated` keeps a per-fix and per-leg summary only. The dense Horizons download used for fitting is not stored, only its `sha256` and revision.
- **Pulls** (plan §8.2):
  - A **routine pull** refreshes fixes from the previous `fitThrough` onward and spot-checks a few older tracked fixes.
  - A **full audit** re-fetches the whole record.

### Planet-centred fixes, sub-craft and craft (added with the first writer, H2', 2026-12-12)

- **A source in another frame** carries its own `frame` block, which overrides the top-level `frame` for its fixes. Planet-centred Horizons pulls (`CENTER` `500@699` for Saturn, `500@606` for Titan) are stored as received in km and km/s:
  `{ "id": "hz-82-saturn-…", "type": "horizons", "target": "-82", …, "frame": { "centre": "Saturn", "plane": "ecliptic", "epoch": "J2000", "posUnit": "km", "velUnit": "km/s", "time": "UTC" } }`.
- **Planetocentric legs** reference their fixes the same way: `{ "relPos": [km], "fix": "s001" }`, where `relPos` equals the fix's `pos` exactly and the fix's source is centred on the leg's `primaryBody`. The engine draws these around its own analytic planet, so a planet-centred fix is exact in the planet's frame; the planet's own ephemeris error is reported in the flight's fit report.
- **Sub-craft fixes** (a probe's own Horizons trajectory, e.g. Huygens `-150`) live in the same `fixes` rows; their source carries `"craft": "<craft key>"`. Path legs between them go on the sub-craft's `craft[]` entry, not in the flight's `legs`.
- **`source` on events:** `milestones[]`, `timeline[]` and `craft[]` entries (and their `events[]`) may name a `sources[]` id, or a list of ids, in `source`; the check tool resolves them.
- **Flyby markers:** a fix-to-fix flight keeps its flybys as `gravity_assist` legs between the two fix legs that meet at the closest-approach fix: `{ "type": "gravity_assist", "body", "date" (closest approach, UTC, from the source), "periapsisKm" (altitude above the mean radius), "fix", "source" }`. The engine (0.6.2; v1 in step) treats a flyby followed by a fix leg as a marker only: it names the flyby (targets, timeline, orbit labels, flyby speeds) and the drawn path is the fix legs' own Lambert solves.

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

- **Short labels:** `craft[].shortName` (optional, up to 24 characters: "MPO", "Mio", "Transfer module", "Sunshield") is what phase titles and map markers show; `name` is the full name, spelled out in captions and longer text. Without it `name` is shown.
- **`separation.status`** (optional): `flown` (the default), `planned` or `failed`. A planned or failed release is titled as such, not as a separation, and `tools/craft_mass.py` takes no mass step for it.
- Before `separation` the sub-craft rides with its primary (no own position). From then on it follows `path` (Lambert arcs about the leg's `primaryBody`, a planet or a moon); between the last path fix (at the atmosphere interface) and `landed.t` its position is a straight blend in the moon's frame, flagged an estimate (the descent is not two-body); from `landed.t` it sits at `latDeg`/`lonDegW` (planetographic, west longitude) in the moon's drawn body-fixed axes, so it moves with the moon.
- The flight's `timeline[]` landing/entry/ground entries at the moon become sub-craft phases ("Huygens lands on Titan"); `check_subcraft.py` checks the landed position, that the primary's positions are unchanged, and that the phases include separation (and landing when a sub-craft lands).
- **Sub-craft orbit phases** (engine 0.22.0): a sub-craft that orbits from its separation carries its own `planetOrbit` block, the same shape as a flight's (`primaryBody`, `timeScale`, `phases` from `tools/build_orbit_phases.py`), starting at `separation.t`. BepiColombo: the flight-level block is the composite's and ends at the 2026-12-09 separation; `craft[mpo].planetOrbit` (fitted to Horizons -121) and `craft[mio].planetOrbit` go on from there. `"calculated": true` marks a track we computed rather than fitted to tracking data (Mio, from the separation state by `tools/subcraft_track.py`); the system view draws it dashed and labels it "(calculated)". `build_v2_data.py` keeps these blocks in the info tier with `craft[]` and names each one's span in the index (`files.sys.<Primary>.subcraft`).
- **Mass per craft** (engine 0.22.0): the flight's `physical.mass` is the primary's; a sub-craft's is its own `craft[k].physical.mass`, the same `[{t, kg, kind, source | how}]` points (two at one time are a step). The primary steps down where a module leaves while it flies on and ends at the separation that ends it; each sub-craft's series starts there with its share (`tools/craft_mass.py`). `check_subcraft.py` checks that mass is kept at each separation; `check_schema2.py` checks the points.

### Schema 2 for sources other than Horizons (pre-Horizons, foreign, other datasets)

Many flights have no Horizons trajectory: most launched before about 1990, Soviet and Chinese missions, and some ESA/JAXA spans. Schema 2 covers them by what their source actually gives.

| Source gives | Source layer (as received) | Derived layer (ours) |
|---|---|---|
| **States** (position + velocity): Horizons, an agency's SPICE kernels (e.g. ESA/JAXA), NASA SPDF (Helios) | `sources[]` (`type`: `horizons` / `spice` / `dataset`, with file name, URL, checksum) + `fixes[]` | legs between fixes |
| **Orbital elements** (NSSDCA perihelion/aphelion/inclination/period; Siddiqi) | `sources[]` with `type: "publication"` and `values.elements` (e.g. `{ "q": 0.806, "Q": 0.995, "i": 3.35, "period": 311.6, "epoch": "…" }`) + citation/page | `calculated.waypoints[]`, calculated from the elements |
| **Events** (launch time, flyby date and distance, landing, last contact, perihelion dates) | `sources[]` with `values.events` (`[{ "type": "flyby", "body": "Venus", "t": "…", "distanceKm": 7600 }]`) + citation | constraints for calculated paths; check 4 for fitted ones |

- **`sources[]` of `type: "spice"`** (`spk<target>-sun-<date>`): fixes read from the mission's own trajectory files, the ones JPL Horizons merges, for a craft whose record has been checked. `files` (name, `url`, `sha256`, `accessed`) and `planets` (the planet file used where a file is relative to Earth); `check` (the flags file that says which stretches are safe to read) and `how`; `fitThrough` (the last day of tracking in what was read) and `recordFitThrough` (Horizons' own at that `revision`; `refresh_check.py` compares it). Fixes at dates no file covers cite an `hz…` source as before.
- **`calculated.waypoints[]`:** positions we calculated, never presented as measurements. Each is `{ "id": "w07", "t", "pos", "vel"?, "generator": "build_solar_orbit.py@<commit>", "inputs": ["nssdc-1960-001A"] }`. Legs reference them with `"wp": "w07"` (a measured fix uses `"fix"`). Legs built on waypoints keep `"estimate": true` (drawn dashed). Anchors from `tools/anchor_path.py` add `kind` (launch, flyby, stay, state), `body`, `publishedKm`, `marginKm`, `marginS`, and `side: "best guess"` where the side wasn't published. A coast leg or a flyby marker may name a `wp` in place of a `fix`; its `fixedPos`, `fixedVel`, and date are then the waypoint's (checked).
- **The same rules apply as for Horizons:** source values are never overwritten, every derived value names its generator and engine version, and code is committed before the data it produces.
- **A source with nothing to draw** (launch failures, craft lost in Earth orbit) stays in `catalog/missions.json` only.

### How the engine and the apps use schema 2
- **Legs (schema 1) are what both apps draw;** v1 ignores everything new.
- **The engine (v2) additionally uses:**
  - **The last fix's `vel`** to coast past the end of a path. Today it uses the last Lambert leg's end velocity, which is wrong after a burn there.
  - **Fixes as restart points** for the gravity-assist chain. Today `getGAChain` runs from launch, so a jump in time reaches back only to the nearest fix.
  - **`calculated.fixes` checkpoints** (`cumKm`, `cumDvKms`) for odometer and delta-v readouts.
- **A leg's `model`** (later, with the E1–E3 physics upgrades) names a force model other than two-body Lambert (e.g. `"integrated:planets+srp"`). Absent means two-body Lambert, which is what v1 draws. Legs with another model are excluded from v1/v2 parity, since v1 can't draw them.
- **Coast legs (engine 0.18.0):** a leg with `"model": "nbody"` is drawn by the engine's n-body physics instead of a two-body Lambert arc (below). v1 draws its Lambert fallback; v1/v2 parity leaves such legs out.
- **The v2 data build** puts `sources`, `fixes` and `calculated` into a lazy per-flight **provenance** file (`prov/`), loaded only for power users or when the engine needs a fix velocity. They never go in the startup index.

### Coast legs and craft properties (engine 0.18.0; thrust 0.19.0)

A coast between event fixes (launch, burns, gravity-sphere crossings, the end) is drawn by physics instead of dense "drift" fixes. The leg stays a schema-1 `lambert` leg, so everything that reads leg types, dates and end points works unchanged:

```jsonc
{ "type": "lambert", "model": "nbody",
  "fromBody": { "fixedPos": [], "fixedVel": [], "fix": "f041" },   // fixedVel == fixes[f041].vel (checked)
  "toBody":   { "fixedPos": [], "fixedVel": [], "fix": "f060" },
  "departDate": "…Z", "arrivalDate": "…Z",
  "forces": { "planets": true, "relativity": true, "srp": true, "thermal": false, "thrust": true },  // absent keys: these defaults
  "join": "blend" }         // blend (default): exact at both fixes | forward: from the start fix only
```

- The engine integrates the craft from the start fix with the Sun (1PN), the eight planets and the terms switched on, and (with `blend`) back from the end fix, blending the two. `srp: true` uses the flight's `physical.srp`; an object overrides it for the leg (`{"beta": …}` from a fit, or `{"cr", "areaM2", "massKg"}`). `thermal: true` uses `physical.thermal`; it is off unless a leg turns it on or the flight has `physical.thermal.own` (engine 0.29.0: the craft's own heat, an acceleration in m/s^2 along R, T, and N that doesn't depend on sunlight, each value held until the next). `thrust` (engine 0.19.0) is on when the flight has `physical.thrust` and off with `"thrust": false`; a leg carries no thrust list of its own.
- **Earth and the Moon** (engine 0.23.0) are two bodies in a coast (the Moon from `engine/lunar.js`), and `"moon": false` in `forces` makes them one point at the barycentre again (for comparisons). The planets are the drawn ones, from `data/bodies/planet_fixes.json` (engine 0.26.0): within 2 km of Horizons around every meeting with a catalog craft (its mission waypoints, `bodies[name].missionFixes`: `{"<jdUt>": ["<flight> <event> <date>", …]}`, never dropped by a refit), within 1e-5 of the distance from the Sun elsewhere. A flight file carries no planet positions of its own.
- `tools/pull_horizons.py` still ends coasts at a flyby's gravity sphere (the 1% sphere) and keeps fixes inside it. The engine no longer needs that: it flies Parker and BepiColombo through their flybys to within 78 km at Venus and Earth and 265 km at Mercury (`tools/check_encounters.py`). Chemical burns stay fixes too. Ion thrust arcs no longer stop a coast once the flight has `physical.thrust`.
- **Craft properties**, flight level:

```jsonc
"physical": {
  "mass": [ { "t": "2018-10-20T01:45:28Z", "kg": 4074, "kind": "known", "source": "airbus-fact-2018" },
            { "t": "2026-06-15T13:24:00Z", "kg": 3684, "kind": "calculated", "how": "xenon from thrust-span delta-v, Isp 4,300 s" },
            { "t": "2026-09-03T12:00:00Z", "kg": 3684, "kind": "calculated" },
            { "t": "2026-09-03T12:00:00Z", "kg": 2238, "kind": "known" } ],      // two points at one time: a step
  "srp": { "cr": 1.3, "areaM2": 30.2 },          // or "areaM2": [ { "t", "m2" }, … ]
  // engine 0.21.0, real craft: "areaM2": { "byR": [ [ 0.05, 4.4 ], [ 0.25, 5.1 ], [ 0.7, 5.9 ] ] }  (effective area by distance from the Sun, AU)
  //   or { "rPoly": [ c0, c1, … ] }; and/or flat plates (with physical.mass):
  //   "plates": [ { "areaM2": 21, "specular": 0.05, "diffuse": 0.2, "tiltDeg": [ { "t", "deg" }, … ] or { "byR": … }, "axis": "N", "mirror": true }, … ],
  //   "shadow": true
  "thermal": { "absorptance": 1, "emitFront": 1, "emitBack": 0, "k": [0, 0, 0],     // optional; and/or, engine 0.29.0, the craft's own heat:
               "own": [ { "t": "2006-01-19T19:00:00Z", "accMs2": [ -1.23e-9, 0, 0 ], "kind": "calculated" } ] },
  "thrust": { "frame": "rtn",                    // or "inertial" (ecliptic J2000 axes)
              "arcs": [ { "tRef": "2025-08-21T11:58:51Z",                       // the physics: one engine arc
                          "on": [ [ "2025-08-21T16:01:00Z", "2025-10-09T17:27:00Z" ], … ],   // firing intervals; the gaps are pauses
                          "thrustMn": [ 174.2, -0.16 ],                          // mN: level, drift per day, … (days from tRef)
                          "alphaDeg": [ -9.07, 1.83, -0.065 ], "betaDeg": [ -0.27, -0.008 ] }, … ],
              "kicks": [ { "t": "2024-07-31T21:47:00Z", "dvMs": [ 0.4, -30.9, 1.2 ], "kind": "chemical" },
                         // fitted by pull_horizons.py --coast (tools/coast_kicks.py): where the time comes from and how well it fits
                         { "t": "2021-05-15T18:00:20Z", "dvMs": [ 0.2663, 0.1372, 0.8399 ], "kind": "manoeuvre",
                           "timeFrom": "published", "name": "TCM-20", "src": "vaquero-2023", "fitKm": 0.03 }, … ],
              "kickFit": { "tool": "pull_horizons.py --coast (tools/coast_kicks.py)", "commit": "…", "engine": "0.21.0",
                           "source": "hz-96-sun-…", "count": 16, "how": "…", "windowDays": 10, "tolKm": 2, "tolOfBound": 0.25 },
              // engine 0.20.0, a power-limited engine: "power": { "fmaxMn": 92, "f1Mn": 345, "n": 1.9 },
              //   then each arc gives "throttle": [ 0.99 ] (a fraction of min(fmaxMn, f1Mn r^-n), r in AU) in place of thrustMn
              // or "rows": [ [ from, to, dvR, dvT, dvN ], … ]  (tools/thrust_fit.py's per-day pushes; not with arcs)
              "source": "derived", "tool": "tools/thrust_model.py", "commit": "…", "engine": "0.19.0",
              "isp": 4300, "how": "…", "command": "…" },
  "smallBodies": [ "vesta", "ceres" ]            // engine 0.32.0: asteroids whose gravity pulls on the craft
}
```

  Mass and area are linear between points and held beyond the ends. `kind` is `known` (published; cite `source`) or `calculated` (ours; say `how`). SRP is the cannonball area form, beta = cr A(t) / m(t) x 7.65e-4 kg/m^2. From engine 0.21.0 the area may follow the distance from the Sun (`byR`, a smooth monotone curve through the points, or `rPoly`, a power series in AU): arrays that fold or tilt with distance and stay symmetric. `plates` are flat plates on a Sun-pointed craft, each turned `tiltDeg` from facing the Sun about the craft's N axis (normal leaning toward the motion) or T axis (toward N), with specular and diffuse reflectivity (the rest absorbed); `mirror` makes a symmetric pair whose sideways pushes cancel. A plate facing the Sun equals cr = 1 + specular + 2 diffuse / 3. `shadow` dims the light inside a planet's shadow (no effect in a coast leg, whose planets carry no radius). `thermal` is a Sun-facing plate re-emitting what it absorbs (`absorptance`, front and back emissivities) and/or `k`, accelerations along the radial, transverse and normal axes as fractions of the Sun's pull (engine/nbody.js).
  `thrust` (engine 0.19.0): **arcs** are the physics of an electric (ion) engine: on over its `on` intervals, a thrust `thrustMn` (mN, a polynomial in days from `tRef`: the throttle level and its drift as the arrays' power changes), pointed `alphaDeg` from T toward R and `betaDeg` out of the orbit plane toward N (polynomials likewise); acceleration F / m with m from `physical.mass` (which the same thrust burns, at `isp`). With `power` (engine 0.20.0; solar-electric engines), an arc gives `throttle` in place of `thrustMn`: the engine gives throttle x min(fmaxMn, f1Mn r^-n) at the craft's distance r (AU) from the Sun, so thrust fades with sunlight as the physics says. **kicks** are instantaneous delta-v (m/s along R, T, N just before), the way agencies' trajectory files carry chemical burns. `tools/thrust_model.py --physical` fits both to Horizons states. `tools/pull_horizons.py --coast` fits every burn it would otherwise bracket with fixes as a kick against the engine's own coast and keeps the kicks that hold the coast inside the bound: `kind` (`manoeuvre`, `unload`, `step`), `timeFrom` (`list`: an operator's list to the minute; `list-day`: its date, the time from the residuals; `published`: a published manoeuvre table, `name` and `src`; `residuals`: a step found in the data), `n` (the list's number), `listT` (the listed time where the data put the step elsewhere), `fitKm` (the fit's largest miss at the Horizons samples within `kickFit.windowDays`), optional `isp` (s; the mass step is then in `physical.mass`); `takenOut` lists the fitted kicks removed because they stood on a position jump of the record; `kickFit` names the tool, commit, engine and Horizons source, and in `list` the source id of the operator's list the times came from (never a file path). A kick with `kind: "unknown force"` is a step the record shows and no source explains (`calculated.unknownForces`); a steady push of that kind is a stretch of `thermal.own`, where `ownMs2` keeps the craft's own heat under it. `--coast` takes both out and looks for them again. **rows**, the older form, are tools/thrust_fit.py's detector output: each row is a constant push over its own time, given as the delta-v it adds (m/s) along R (from the Sun), T (N x R, roughly along the motion) and N (along r x v). Rows are in time order and don't overlap; the integration stops at each edge. `tools/thrust_fit.py --physical` writes the rows (one per day, from Horizons states) and the `calculated` mass points that the same thrust burns, so radiation pressure sees that mass. A file put together from pieces keeps in `parts[]` each stretch's own tool, commit, and `isp`, and lists in `ispBy` (`{from, isp}`) where the `isp` differs.
  `smallBodies` (engine 0.32.0): keys of `SMALL_BODIES` with a `gravity` (GM, J2, radius, pole). Each pulls from its own fixes, so each needs a window for this flight in `bodies/small_body_fixes.json`; without the list no asteroid pulls.
  **A stay at an asteroid** (Dawn at Vesta and Ceres): the flight's `timeline[]` entry has `kind: "orbit"` with `start` (capture) and `end` (escape). In `bodies/small_body_fixes.json` it is one window with `event: "stay"` and `stay: [arrive, leave]`: the bound follows the craft's distance on the way in and out, and is 1e-5 of the distance from the Sun during the stay. The path ends about 3 days before capture and starts again about 3 days after escape; plain legs to and from the body, by name, join them, and the craft is drawn at the body in between. In a file from `tools/assemble_flight.py` a stay is a `loiter` leg with the asteroid as `location`, held until its `departure`.
- Checked by `tools/check_schema2.py` (fixedVel equals the fix, both ends on fixes, `join`, no thrust list on a leg, mass points, thrust rows, arcs and kicks) and `tools/check_coast_legs.py`.
- **Planned stretches:** the v2 build turns the fixes' `kind` into `planned` in the flight's index record (`[[from, to], ...]`, UTC): legs that end on a `predicted` fix, from the end of the source's `fitThrough` day where that falls inside the leg.
- **`plannedStated`** (optional, top level of a flight file): the same `[[from, to], ...]`, UTC, written by hand for planned stretches that have no fixes, such as a moon tour built from a flyby schedule. The app draws both the same way.

## Planet fixes (`bodies/planet_fixes.json`; PL1, engine 0.7.0; barycentres since PL1c, engine 0.8.0)
**Close, not definitive.** Every value here is within a stated bound of JPL Horizons, which is the definitive source: use Horizons (https://ssd.jpl.nasa.gov/horizons/) where exact values matter. Accuracy: each system barycentre within 1,000 km (`bodies.<Name>.bound`), and within a few km around every craft's meeting with it. Against Horizons' planet *centres*, Uranus is up to 3,600 km off and Neptune 1,400 km: Horizons takes those centres from newer moon solutions (ura184, nep098) that disagree with DE441, which our barycentres follow, by up to 3,040 km and 660 km (measured 2026-12-22); planet centres add their moons' offset, ≤ 28.5 km (Earth) and ≤ 3 km elsewhere off Horizons' centres. Horizons targets 1–9 (system barycentres; 1 and 2 are Mercury's and Venus's centres, 3 the Earth–Moon barycentre), centre 500@10 (the Sun), ephemeris DE441 (per `sources[].ephemeris`).
Planets are treated like craft: where the analytic model (JPL approximate elements) breaks plan §7.1, Horizons fixes anchor it. Same two layers as schema 2:
- **Source layer:** `sources` (one per body: `id` `hz-<target>`, `type` `horizons`, `target`, `fetched`, the exact `query` with `TIME_TYPE=UT`, `sha256` of the responses), and `bodies.<Name>.fixes`. For size, fixes are rows, not objects: `fixColumns` = `["jdUt", "x", "y", "z", "vx", "vy", "vz"]` (AU, AU/day, Sun-centred ecliptic J2000, the system barycentre since PL1c). Values are Horizons' own, unaltered. Each body also gives `target`, `source` (the source id) and `method` (`hermite` or `kepler`, how the engine interpolates between fixes).
- **Calculated layer:** `calculated` with `engine` (version), `tool` (`fit_planet_fixes.py@<commit>`), `generated`, `model`, `tolerances` and a per-body summary (`fixes`, `meanSpacingDays`, `maxKm`, `maxRel`, `maxTimingS` on the dense truth grid, `baseMaxKm` without fixes, `twoBodyHorizonDays`, `method`).
- **Fix placement:** the fewest fixes that keep every truth sample (Mercury 1 d, Venus/Earth/Mars 2 d, outer 10 d, Pluto 20 d) within 0.85 × the bound: greedy, worst sample first, then thinned. The span is 1954-12-01 to 2041-02-01, so the app's 1955–2040 range lies inside it.
- **Regenerate:** `tools/.venv/bin/python tools/fit_planet_fixes.py --write` (refuses with uncommitted engine/ or tools/ changes). Check: `tools/check_planets_horizons.py --fixes`.
- **Apps:** v1 ignores the file. The v2 build splits it by decade into `planets/<decade>.<hash>.json` (fixes unaltered, plus the nearest fix beyond each edge; the first and last chunks are open-ended) and `planets/meta.<hash>.json` (`sources` and `calculated`, never fetched at boot). `index.planets` = `{meta, chunks: [{id, from, to, file}]}`, with from/to in days since J2000 (UT). The view asks for the chunks within ±365 days of its date, and the loader fetches them. **Exact planet states (PL1b):** each path file carries `planetStates` (`{"<planet>@<t>": [dx, dy, dz(, dvx, dvy, dvz)]}`: the fix-corrected state minus the analytic model's, AU and AU/day, t in days since J2000 as the engine computes it from the leg's date; velocity only where the legs read it) and `planetStatesFrom` (`{engine, planetFixes}` stamp), computed by the build (`tools/v2_planet_states.py`) from these fixes; flat-schema flights, which have no path file, carry `planetStates` in their index record. The loader hands them to the engine before the legs, so a flight's Lambert endpoints and flyby states are exact without the chunks of its years.

`fit_planet_fixes.py --only X --write` refits X alone and keeps every other planet as it is; a kept planet's summary then
carries the stamp it was fitted under, `calculated.bodies[name].fittedWith`.


## Moon fixes (`bodies/moon_fixes.json`; PL1c, engine 0.8.0)
**Close, not definitive.** Each drawn moon is within its bound of JPL Horizons, the definitive source (https://ssd.jpl.nasa.gov/horizons/). Bound: max(1e-5 × the moon's distance from the planet's centre, 10 km) (`moons.<Name>.bound`, with the largest error found, `maxKm`; 10 km is half a pixel at the system view's closest zoom; accepted 2026-12-13). Horizons target, centre (the planet's centre, 500@x99) and ephemeris (DE441 for the Moon, mar099, jup365, sat441, ura184, nep098, plu060) in `moons.<Name>.horizons`; one source per moon and decade in `sources` (query, pull date, sha256).
- **Stored:** a correction to the engine's moon model per moon and decade (`chunks.<decade>.pieces`): cubic B-splines times a few frequencies in the model's radial/along-track/normal frame (see `model`). Derived data, stamped in `calculated` (engine, tool commit, date, tolerances); each piece gives `maxKm`, `maxRel`, `maxOfBound` and `beforeMaxKm` (the model alone).
- **Regenerate:** `tools/.venv/bin/python tools/fit_moon_fixes.py --write` (clean tree; `--only Saturn[:Titan]`, `--decades`). Check: `tools/check_moon_fixes.py` (independent Horizons grid; `--cassini` for Cassini's flybys and Huygens).
- **Apps:** the v2 build splits it into `planets/moons/<system>/<decade>` chunks (`index.moons`), loaded by that system's view.

## Checks

- `tools/check_horizons.py`: rendered positions against Horizons.
- `tools/fit_horizons_path.py`: the H1 fit report.
- `tools/pull_horizons.py`: the schema-2 writer (H2'): Horizons pull on UTC, error-driven fixes, legs on them, `calculated`.
- `tools/check_schema2.py`: schema-2 rules (fixedPos/relPos equal their fix, dates equal fix `t`, unique ids, sources resolve).
- `tools/audit_images.py`: image credits and terms.
- `tools/refresh_check.py`: the data-pull status.
