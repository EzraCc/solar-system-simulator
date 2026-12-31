# Solar System Simulator v2 (mobile-first)

An interactive solar-system simulator for phones and desktops. It follows real spacecraft (probes, orbiters, landers) along their interplanetary trajectories, with their gravity assists (flybys, slingshots) and planet tours. The orbital mechanics (astrodynamics) are computed in the browser and checked against NASA/JPL Horizons ephemerides.

v2 is the current app. v1 (`/index.html`) is a deprecated early prototype that is no longer updated; it stays online beside v2.

## Run it

```
python3 -m http.server 8000      # from the repo root
# open http://localhost:8000/v2/
```

There is no build step for the app: plain ES modules, no framework, no Node.

## Layout

| Path | What it is |
|---|---|
| `../engine/` | The physics engine: Kepler propagation, Lambert solver, patched-conic gravity assists, planet/moon ephemerides, multi-leg flights. Pure ES modules; it imports nothing outside itself. See `engine/README.md`. |
| `src/state.js`, `src/clock.js` | App store (get / set / subscribe) and the single animation loop. |
| `src/data/pathsolver.js`, `pathworker.js` | Works paths out in a worker, one stretch at a time: the selected craft first, and first where it is now. |
| `src/data/loader.js` | Tiered, lazy data loading: index first, flight paths when visible, planet-system detail when entered. |
| `src/render/` | Canvas solar view ported from v1: camera, gestures, orbits, flight arcs, pick, lazy WebGL spheres. |
| `src/ui/` | Shell: HUD, viewer (full / mini / closed), bottom sheet, tabs, URL router, Now tab. |
| `data/` | **Generated** by `tools/build_v2_data.py` from `../data/` (the canonical mission data set). Content-hashed files; never edit by hand. |
| `dev/` | Dev and test pages driven by the `tools/check_v2_*.py` checks. |

## Checks (Python + headless Chromium via Playwright, from `tools/.venv`)

| Tool | Checks |
|---|---|
| `tools/check_v2_budget.py --strict` | Download size of each data tier |
| `tools/check_v2_loader.py` | Loader: dedupe, path/system/orbit splicing back to v1's legs |
| `tools/check_v2_core.py` | Engine smoke test plus v1 vs v2 positions |
| `tools/check_v2_parity.py` | Full parity with v1, every flight and body (currently 0 km on 117 flights) |
| `tools/check_v2_render.py` | Solar view: drawing, pick, gestures, on-demand data; screenshots against v1 |
| `tools/check_v2_ui.py` | Shell and Now tab on phone, landscape and desktop sizes; URL and Back |
| `tools/check_v2_paths.py` | Paths from the worker: the same to the last digit, in the right order, and without a worker |
| `tools/check_v2_views.py` | Every view of every mission opened while playing: one animation loop, no errors, the clock keeps going |

## Plans

- Product and UX: `docs/ux-plan.md` (personas, design, data tiers, findability).
- Work tracker, status and next steps: `docs/v2-port-plan.md`.
