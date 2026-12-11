# v2/src/render: the solar-system view

**Progress (P2.1, agent "render", 2026-12-11)**
- Done: camera, gestures (pointer events), visibility rules, every frame() pass (stars, orbits, moons, small bodies, flight arcs with the `planet_stay` case, current-orbit mode, Lagrange markers, SOI circles, Sol overlay, bodies with Saturn's rings, labels), pick(), onNeedData, onTap, the lazy WebGL sphere renderer, dev page `v2/dev/render-test.html`, check `tools/check_v2_render.py` (passes at 412×915 and 1440×900).
- Not done: hover glow (v1 desktop hover preview), the locked-panel connector line, system/heliosphere scopes (P3), light theme (v2 is dark only).
- Known gaps: see the end of this file.

**Progress (P3.1, agent "render3", 2026-12-11)**
- Done: system scope (`state.scope === 'system:<P>'`, `system.js`, v1's PLANET SYSTEM VIEW + `drawSystemFrame` with Saturn/narrow rings, moons + labels, tours, fitted orbiters, flyby markers, Sun marker, scale bar), `onNeedParts`, `setInsets`, mission dimming, desktop hover glow (`onHover`), `pick()` in both scopes, scope-aware `frameBody`/`frameFlight`/`reset`, gestures zoom/pan per scope.
- Checked: `tools/check_v2_render.py` (204 checks, 0 failures; system cases Jupiter/juno 2026-12-11, Jupiter/voyager_1 1979-03-05, Saturn/cassini 2005-02-15, Mars/mro 2010-06-01, each beside a v1 `?system=P` screenshot).
- Not done: v1's system panel (moon/mission rows, jump-to-event, follow rows, true-size comparison), the info card and the scale readout line are shell work; heliosphere scope.

## Files

| File | From v1 `src/js/app.js` | Contents |
|---|---|---|
| `solar.js` | 10400–10992 (frame), 5529–5620 (hit test) | `createSolarView`: the frame split into passes, follow camera, pick, camera API |
| `camera.js` | 3647–3975, 8728 | orthographic yaw/pitch camera, `rotateWorld`, `worldToScreen`, `viewBasisRows`, URL params |
| `gestures.js` | 3780–3940 | pointer-event gestures: drag rotate, right/shift-drag pan, wheel zoom, pinch zoom + two-finger pan, tap |
| `visibility.js` | 5257–5276, 5849–5966 | `isFlightVisible`, `isSatelliteVisible`, `isSmallBodyVisible`, `isSmallBodyOrbitVisible`, categories; state passed in |
| `draw.js` | 3048–3456, 8207–8596, 8663–8681, 8964–9010, 10995–11102 | 2D drawing: orbits, flight arcs, `drawMultiLegArcs`, markers, overlays, stars, `drawBody`, atmospheres, Saturn's rings |
| `system.js` | 8925–8962, 9236–9239, 9715–9724, 9922–9937, 9955–10398 | system scope: `drawSystemFrame`, `systemNeeds` (data requests), `fitSystemFlight`, `defaultKmPerPx`, `NARROW_RINGS`, Sun marker, scale bar |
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
view.onNeedParts((reqs) => ...)  // P3.1: [{key, part:'sys', primary} | {key, part:'orbit', primary, years:[Y]}]
view.onHover((h) => ...)         // P3.1: {kind, key, via, x, y} | null when the mouse-hovered hit changes
view.hovered                     // P3.1: the current hover hit, or null
view.setInsets({top, right, bottom, left}) // P3.1: CSS px covered by the shell
view.destroy();
```

### System scope (P3.1)

- `state.scope = 'system:<P>'` (P in engine `SYSTEM_VIEW_PRIMARIES`) draws P's system; anything else is the solar view. Entering saves the solar rotation, follow and hold; leaving restores them (v1 `closeSystemView`). The selection is never touched. Zoom/pan of the solar view are separate fields and survive.
- Starting zoom: v1 `openSystemView` (`SYSTEM_DEFAULT_EXTENT_KM`, else the outermost moon, ×1.15 over half the visible short side). Camera: `camera.state.sys = {primary, kmPerPx, panX, panY}`; gestures zoom/pan it (clamped 20–2e5 km/px as v1); rotation shared.
- Drawn as v1: the active tours and fitted orbiters at `days` (v1's rule), plus **the selected flight's whole tour (faint) even when it isn't there at that date** (v2). `displayOpts.svShowAll` / `displayOpts.svFullOrbit` are v1's "Show other missions' paths" / "Current orbit only" off (the Display menu may set them; nothing reads them yet otherwise).
- `frameBody(P or a moon of P)`: the primary centres at the starting zoom; a moon is followed (v1 setSystemFollow) zoomed to ~5% of the short side. Other names act on the (hidden) solar camera. `frameFlight(key)`: fits the primary plus the flight's current revolution (tour apoapsis-to-apoapsis window, or the orbiter's orbit) and holds; pending until the flight's sys/orbit data arrives. `camera.reset()`: back to the starting system view.
- Data: each frame `systemNeeds(P, t, selected)` asks for: the path of any flight with sys files at P whose `derived.span` covers t (or the selected one) — via `onNeedData`; then `'sys'` for flights whose `planet_stay` at P covers t (or the selected one); and the orbit-year file for year(t) of every fitted orbiter at P — via `onNeedParts`. Deduped per request id, re-asked after 10 s while still missing. The engine's `onFlightChange` redraws when data merges.
- `pick()` in the system: the primary (key = `systemBodyKey(P)`, Pluto → `SMALL_BODIES.pluto.name`), moons and craft markers (kind `'body'`/`'flight'`), plus moon orbits and craft paths (`via:'path'`). Radii as the solar view.

### Mission mode and hover (P3.1)

- `state.mode === 'mission'`: every other flight's path and marker at `MISSION_DIM` (0.3) opacity, in both scopes (no flyby labels for dimmed tours in a system); asteroids/comets (dots and orbits) only when locked or the selected flight's target.
- Hover (mouse only, pointer move with no button): the nearest `pick()` hit glows (a path: v1's 6 px translucent stroke; a body/craft: a ring). No state change; `onHover` for a tooltip.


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
- Insets (P3.1) move the projection centre to the middle of the visible rectangle, so `camx`/`camy` URL params (hold mode) are offsets from that centre, not the canvas centre.
- System scope: the Sun marker avoids the inset bands instead of v1's DOM panels; with a small visible area it can sit on craft labels (v1 does the same at small sizes). The scale bar text can clip at the right edge (as v1).
- The system scope asks for the paths of every flight with system files whose span covers the date (e.g. both Voyagers at Jupiter in 2026) before it can tell from the `planet_stay` windows that they aren't there; those paths are needed by the solar view anyway.
