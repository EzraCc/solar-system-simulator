# v2/src/render: the solar-system view

**Progress (P2.1, agent "render", 2026-12-11)**
- Done: camera, gestures (pointer events), visibility rules, every frame() pass (stars, orbits, moons, small bodies, flight arcs with the `planet_stay` case, current-orbit mode, Lagrange markers, SOI circles, Sol overlay, bodies with Saturn's rings, labels), pick(), onNeedData, onTap, the lazy WebGL sphere renderer, dev page `v2/dev/render-test.html`, check `tools/check_v2_render.py` (passes at 412×915 and 1440×900).
- Not done: hover glow (v1 desktop hover preview), the locked-panel connector line, system/heliosphere scopes (P3), light theme (v2 is dark only).
- Known gaps: see the end of this file.

## Files

| File | From v1 `src/js/app.js` | Contents |
|---|---|---|
| `solar.js` | 10400–10992 (frame), 5529–5620 (hit test) | `createSolarView`: the frame split into passes, follow camera, pick, camera API |
| `camera.js` | 3647–3975, 8728 | orthographic yaw/pitch camera, `rotateWorld`, `worldToScreen`, `viewBasisRows`, URL params |
| `gestures.js` | 3780–3940 | pointer-event gestures: drag rotate, right/shift-drag pan, wheel zoom, pinch zoom + two-finger pan, tap |
| `visibility.js` | 5257–5276, 5849–5966 | `isFlightVisible`, `isSatelliteVisible`, `isSmallBodyVisible`, `isSmallBodyOrbitVisible`, categories; state passed in |
| `draw.js` | 3048–3456, 8207–8596, 8663–8681, 8964–9010, 10995–11102 | 2D drawing: orbits, flight arcs, `drawMultiLegArcs`, markers, overlays, stars, `drawBody`, atmospheres, Saturn's rings |
| `sphere.js` | 8597–8925 | WebGL lit/textured spheres; loaded with `import()` only when a body is drawn at ≥ `sphereMinPx` |

Port rules as in `engine/`: v1 bodies and comments copied, every change marked `// v2:`. Physics come only from `engine/index.js`.

## API

```js
import { createSolarView } from './render/solar.js';
const view = createSolarView(canvas, { engine, state, assets, sphereMinPx = 16, labels = true });
view.resize(w, h, dpr);     // CSS px; sets the canvas backing size
view.render();              // one frame; call from clock.js onFrame()
view.pick(x, y, {touch})    // -> [{kind:'flight'|'body', key, distPx, via:'marker'|'path'}], nearest first
view.camera.reset() / frameBody(name) / frameFlight(key) / setFromURL(params) / toURLParams()
view.onNeedData((keys) => ...)   // flight keys whose path the view needs; returns an unsubscribe
view.onTap(({x, y, hits}) => ...) // a tap on the canvas, with pick() hits; returns an unsubscribe
view.destroy();
```

- `state` is `v2/src/state.js`. Read: `days`, `playing`, `selectedFlight`, `lockedBody`; optional (not in the store yet): `sceneVisibilityMode`, `showFlightCategory`, `orbitViewMode`.
- `assets.textureSrc(name) -> url | null`: surface maps for the sphere renderer (the dev page maps v1's `data/images/textures/manifest.json`).
- Render never fetches. A visible flight with no path loaded is skipped and its key goes to `onNeedData` (deduped; asked again after 10 s if still missing). When the loader merges data, the engine's `onFlightChange` triggers `requestRedraw()`.
- Camera follow: `camera.frameBody/frameFlight` target, else `state.lockedBody`, else the selected flight's craft (v1 locked the camera onto the craft). A pan turns on hold-frame (v1 `enableFreeCameraFromPan`); a change of `selectedFlight`/`lockedBody` clears hold and the target.
- Taps never change the selection: the shell decides what a tap means.
- `pick` distances: to a body's disc edge (0 inside) or to a line. Radii as v1: touch 24 px markers / 28 px lines, mouse 8 / 10. Ties: flight before body, marker before line.

## planet_stay

Without tier-2 data a run of planet-centred legs is one `planet_stay` placeholder. `drawMultiLegArcs` draws only `lambert` legs, so a placeholder is never drawn (and never as a Lambert arc), the same as v1 skips the planetocentric legs it stands for. The marker sits at the primary's centre (`computeMultiLegPosition`); stays of 30 days or more count as bound (`boundBodyAt`), so no marker then.

## Known gaps / deviations

- `SPHERE_MIN_PX = 16`: in the solar view bodies are at most ~14 px, so by default the WebGL module isn't loaded and bodies use v1's gradient disc. v1 uses spheres from 4 px; pass `sphereMinPx: 4` for v1's look.
- Labels are new (v1 had only hover tooltips).
- Pending (path-not-loaded) flights use a coarser visibility window (launch to max(arrival, derived span end)), so a few paths are requested that turn out hidden once loaded.
- No viewport insets: the shell's sheet covers the bottom of the canvas; `frameBody`/`frameFlight` centre on the full canvas.
