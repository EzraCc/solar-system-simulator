# v2/src/data: the data loader

`loader.js` fetches `v2/data/`, which `tools/build_v2_data.py` writes (the
contract is `docs/v2-port-plan.md` §1.2), and feeds it into the core registry
(`../core/registry.js`). It needs nothing from the DOM except `fetch`.

## API

Every function is async. Each URL is fetched once: concurrent calls share one
promise, and the result stays cached in memory.

| Call | Does |
|---|---|
| `init(baseUrl?)` | Fetches `manifest.json` (`cache: 'no-cache'`), then the hashed index. Calls `registerFlight(key, record)` for each flight in index order and returns the index. `baseUrl` defaults to `v2/data/`. |
| `loadPath(key)` | Fetches `paths/<key>`, then calls `mergeFlightPart(key, 'path', {legs})`. The legs still hold the placeholders. Does nothing for flat-schema flights. |
| `loadSystem(key, P)` | Fetches **every** `sys/*/<key>` legs file of the flight (all primaries, in parallel) and makes sure the path is loaded. Splices all runs back in, then calls `mergeFlightPart(key, 'sys', {legs})` once. `P` must be one of the flight's primaries that has legs; anything else throws. |
| `loadOrbitYears(key, P, years)` | Fetches those orbit-year files and merges their phases into one list, sorted by `start` with no duplicates. Then calls `mergeFlightPart(key, 'orbit:'+P, {planetOrbit: {...meta, phases}})`. Calling it again with more years extends the list. |
| `loadPlanetFixes(ids)` | Fetches those planet-fix chunks (`index.planets.chunks`, one per decade, PL1) and installs each with `addPlanetFixChunk`, which clears the engine caches. `init()` only declares the chunk table (`declarePlanetFixChunks`; skipped with `init(url, {planetFixes: false})`); the view names what it needs via `planetFixesMissing(t)` (current date ±365 d) and `onNeedParts` (`{part: 'planets', years: [ids]}`). Until a chunk lands its dates use the analytic planets. PL1b: `init()` and `loadPath()` also pass a flight's `planetStates` (index record / path file) to `addPlanetStates` before registering its legs (not with `planetFixes: false`). |
| small-body fixes | Each flight's asteroid and comet fixes (engine `smallbodyfixes.js`, 0.17.0) ride in its path file as `smallBodyFixes` and are installed by `loadPath()` with `addSmallBodyFixes`: they matter only while the flight is shown, so no request of their own and no bytes for flights never opened. `init()` declares the bodies an index record names (`smallBodyFixes: [keys]`, `declareSmallBodyFixes`) so the engine hides them until the path lands. Skipped with `planetFixes: false`. `index.smallBodies.meta` (sources, bounds, provenance) is never fetched. |
| `loadProv(key)` | Schema-2 provenance (sources, fixes with velocities, calculated fit values; `data/README.md`), merged as part `prov`; null for flights without it. |
| `loadInfo(key)` | Returns the info object (v1 text, assets, timeline, milestones, sources) and merges it into the registry as part `info`. |
| `loadSubcraft(key, P)` | Fetches a flight's sub-craft orbits at P (`sys/<P>/<key>.craft`, BepiColombo's MPO and Mio) and puts them back into `craft[]`, which comes with the info file. Asked for by P's system view. |
| `loadStartup()` | The startup file (`manifest.startup`, `startup.js`): a few points per craft from a week before the build to a year after, within 0.002 AU, for markers without their paths: at the start no path is loaded. Written by `tools/build_v2_startup.py`, the build's last step; `--check` compares it with the paths. |
| `loadDwarfs()` | The dwarf planets' positions for all years (`index.dwarfs`), once one is to be drawn. |
| orbit-year names | The index gives only `files.sys[P].orbit = [first year, last year]`; the file names are in `index.orbitFiles[P]`, one list per system, fetched by `loadOrbitYears`. |
| `loadHelio()` | Returns `{key: heliospherePath}` and merges each into the registry as part `helio`. |

## What the core sees (the guarantee)

| After | `legs` | `planetOrbit` |
|---|---|---|
| `init` | absent. Multi-leg flights have no legs yet; flat-schema flights keep their fields in the record. | absent |
| `loadPath` | v1's legs, with each run of `planetocentric` legs at one primary replaced by one placeholder: `{type:'planet_stay', primaryBody, departDate, arrivalDate, legRange:[i0,i1]}` (`i1` inclusive). | absent |
| `loadSystem(key, any P)` | **Equal to v1's legs**, with the same leg indices. `hasPart(key, 'sys')` is true. | — |
| `loadOrbitYears(key, P, years)` | — | v1's `planetOrbit`, but only the phases of the years loaded so far (part `'orbit:'+P`) |

Legs are only ever in one of two states: path only, with every run as a
placeholder, or exactly v1. They're never partly spliced, so leg indices
never shift: in the path state `legRange` gives each placeholder's v1
indices, and after `loadSystem` array position equals v1 index.

- Inside a `planet_stay` span, the core puts the craft at the primary's
  centre (port plan §1.1, Laziness). When `hasPart(key, 'sys')` is false,
  the UI should call `loadSystem`.
- The splice mirrors `rebuild_legs()` in `tools/build_v2_data.py`, which the
  build runs as its own self-check.

## Test

`v2/dev/loader-test.html` (add `?stub=1` to use `v2/dev/registry-stub.js`
until the core registry exists). Run it headless with
`tools/.venv/bin/python tools/check_v2_loader.py`, or serve the repo root
and open the page. `window.testResults` lists PASS/FAIL. The
tests:
- check that one `loadSystem` call restores voyager_2's legs (4 primaries) exactly;
- check the Mars Odyssey 2001–2002 orbit phases against v1;
- check the init and fetch dedupe.
