# v2/src/render: the solar-system view

**Progress (P2.1, agent "render", 2026-12-11)**
- Done: camera, gestures (pointer events), visibility rules, every frame() pass (stars, orbits, moons, small bodies, flight arcs with the `planet_stay` case, current-orbit mode, Lagrange markers, SOI circles, Sol overlay, bodies with Saturn's rings, labels), pick(), onNeedData, onTap, the lazy WebGL sphere renderer, dev page `v2/dev/render-test.html`, check `tools/check_v2_render.py` (passes at 412×915 and 1440×900).
- Not done: hover glow (v1 desktop hover preview), the locked-panel connector line, system/heliosphere scopes (P3), light theme (v2 is dark only).
- Known gaps: see the end of this file.

**Progress (P3.1, agent "render3", 2026-12-11)**
- Done: system scope (`state.scope === 'system:<P>'`, `system.js`, v1's PLANET SYSTEM VIEW + `drawSystemFrame` with Saturn/narrow rings, moons + labels, tours, fitted orbiters, flyby markers, Sun marker, scale bar), `onNeedParts`, `setInsets`, mission dimming, desktop hover glow (`onHover`), `pick()` in both scopes, scope-aware `frameBody`/`frameFlight`/`reset`, gestures zoom/pan per scope.
- Checked: `tools/check_v2_render.py` (204 checks, 0 failures; system cases Jupiter/juno 2026-12-11, Jupiter/voyager_1 1979-03-05, Saturn/cassini 2005-02-15, Mars/mro 2010-06-01, each beside a v1 `?system=P` screenshot).
- Flyby diamonds and the Sun marker (system scope): a diamond carries only the body's name, the Sun marker only `Sun`; `pick()` returns them as kinds `'flyby'` (`{key, body, t, altKm}`) and `'sun'`. The shell (`ui/taps.js`) opens a popover for the first and calls `view.toggleSunStats()` for the second. The marker is placed for its name alone, so it doesn't move when the numbers open.
- P3.1b (Earth system, `scope: 'system:Earth'`, new; v1 had none): the Moon and its orbit, Sun-Earth L1/L2 (diamonds, or edge markers "L1 · 1.50M km" when off screen), Earth-Moon L1/L2/L4/L5 once the Moon's orbit is over 90 px across, and every craft within `EARTH_NEAR_KM` (2 × engine `EARTH_SYSTEM_AU`, ~3.3 million km): geocentric_orbit legs, stays at Earth_L1/L2, the near-Earth stretch of any leg. Default extent 450,000 km (the Moon's orbit fills the view; L1/L2 are inside after two 2x zoom-outs). Checked with aditya_l1 2024-03-01 (at L1), roman 2026-12-11 (at L2), mom_mangalyaan 2013-11-10 (parking orbits), isee3 1983-03-25 (geotail): `check_v2_render.py` 308 checks, 0 failures.
- Not done: v1's system panel (moon/mission rows, jump-to-event, follow rows, true-size comparison), the info card and the scale readout line are shell work; heliosphere scope.

## Files

| File | From v1 `src/js/app.js` | Contents |
|---|---|---|
| `solar.js` | 10400–10992 (frame), 5529–5620 (hit test) | `createSolarView`: the frame split into passes, follow camera, pick, camera API |
| `camera.js` | 3647–3975, 8728 | orthographic yaw/pitch camera, `rotateWorld`, `worldToScreen`, `viewBasisRows`, URL params |
| `gestures.js` | 3780–3940 | pointer-event gestures: drag rotate, right/shift-drag pan, wheel zoom, pinch zoom + two-finger pan, tap |
| `visibility.js` | 5257–5276, 5849–5966 | `isFlightVisible`, `isSatelliteVisible`, `isSmallBodyVisible`, `isSmallBodyOrbitVisible`, categories; state passed in |
| `draw.js` | 3048–3456, 8207–8596, 8663–8681, 8964–9010, 10995–11102 | 2D drawing: orbits, flight arcs, `drawMultiLegArcs`, markers, overlays, stars, `drawBody`, atmospheres, Saturn's rings |
| `system.js` | 8925–8962, 9236–9239, 9715–9724, 9922–9937, 9955–10398 | system scope: `drawSystemFrame`, `systemNeeds` (data requests), `fitSystemFlight`, `NARROW_RINGS`, Sun marker, scale bar |
| `helio.js` | 9358–9628 | heliosphere scope: `drawHelioFrame`, `helioNeeds` (data requests) |
| `scopes.js` | parts of the two above | the light part of both views, loaded at the start: names, starting zoom, default speeds. `system.js` and `helio.js` load with `import()` when a view is first opened (`wantView` in `solar.js`) |
| `stays.js` | new (v2) | a stay of 30 days or more at a body between two stretches around the Sun (Dawn at Vesta): drawn along the body's orbit, in its color, with long dashes |
| `pathcache.js` | new (v2) | paths kept between frames: `legSamples`/`sliceSamples` (a solved leg sampled once, in a WeakMap on the engine's memoized object; a window is a slice with exact ends), `slidingGrid` (moon orbit lines, orbiter rings: samples on a fixed grid, only the ones entering the window computed as the date moves; a jump or new data rebuilds). Paths match the per-frame sampling to 0.14 px; at a 4x CPU slowdown, frames went from 42 to 20 ms (Voyager 1 selected) and 20 to 12 ms (Saturn system) (2026-12-14) |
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
                                 // PL1: | {key:'', part:'planets', years:[chunk ids]} (engine.planetFixesMissing(t), both scopes)
view.onHover((h) => ...)         // P3.1: {kind, key, via, x, y} | null when the mouse-hovered hit changes
view.hovered                     // P3.1: the current hover hit, or null
view.setInsets({top, right, bottom, left}) // P3.1: CSS px covered by the shell
view.destroy();
```

### System scope (P3.1)

- `state.scope = 'system:<P>'` (P in engine `SYSTEM_VIEW_PRIMARIES`) draws P's system; anything else is the solar view. Entering saves the solar rotation, follow and hold; leaving restores them (v1 `closeSystemView`). The selection is never touched. Zoom/pan of the solar view are separate fields and survive.
- Starting zoom: v1 `openSystemView` (`SYSTEM_DEFAULT_EXTENT_KM`, else the outermost moon, ×1.15 over half the visible short side). Camera: `camera.state.sys = {primary, kmPerPx, panX, panY}`; gestures zoom/pan it (clamped 20–2e5 km/px as v1); rotation shared.
- Drawn as v1: the active tours and fitted orbiters at `days` (v1's rule), plus **the selected flight's orbit (see Selected craft below) even when it isn't there at that date** (v2). `displayOpts.svShowAll` / `displayOpts.svFullOrbit` are v1's "Show other missions' paths" / "Current orbit only" off for the craft not selected (the Display menu has no switch for either).
- `frameBody(P or a moon of P)`: the primary centres at the starting zoom; a moon is followed (v1 setSystemFollow) zoomed to ~5% of the short side. Other names act on the (hidden) solar camera. `frameFlight(key)`: fits the primary plus the flight's current revolution (tour apoapsis-to-apoapsis window, or the orbiter's orbit) and holds; pending until the flight's sys/orbit data arrives. `camera.reset()`: back to the starting system view.
- Data: each frame `systemNeeds(P, t, selected)` asks for: the path of any flight with sys files at P whose `derived.span` covers t (or the selected one) — via `onNeedData`; then `'sys'` for flights whose `planet_stay` at P covers t (or the selected one); and the orbit-year file for year(t) of every fitted orbiter at P — via `onNeedParts`. Deduped per request id, re-asked after 10 s while still missing. The engine's `onFlightChange` redraws when data merges.
- `pick()` in the system: the primary (key = `systemBodyKey(P)`, Pluto → `SMALL_BODIES.pluto.name`), moons and craft markers (kind `'body'`/`'flight'`), plus moon orbits and craft paths (`via:'path'`). Radii as the solar view.

### Earth system (P3.1b)

- Positions are the engine's: `flightPositionAt(key, t)` minus Earth's heliocentric position, in km. While a craft is parked at Sun-Earth L1/L2 (a loiter there, or held there between/after legs; `earthStateAt` reads the leg boundaries) its position is engine `sunPlanetLagrangeKm('Earth', t)` instead, since `getBodyPositionAtDays('Earth_L2', t)` caches the L-point once per day and is off by up to ~2.6 million km in Earth's frame.
- Paths (`earthPath(key)`, cached per registry version): each lambert / geocentric_orbit leg sampled (parking orbits every 30 min) and bisected near Earth as v1's tours; only points within 1.5 × `EARTH_NEAR_KM` kept. Stays aren't traced (in this inertial frame L1/L2 circle Earth once a year): the craft sits on the point.
- Drawn: each craft in the neighbourhood now, its last 30 days bright and next 30 dimmer (v1's tour window); the selected flight's whole near-Earth history faint, wherever it is now. Labels: "N km up" under 4 R⊕ (no height below the ground), "N.N R⊕" under 100 R⊕, else "N thousand km"; "at L1"/"at L2" when parked.
- `pick()`: Moon, Sun-Earth L1/L2 (kind `'body'`, keys `'Earth_L1'`/`'Earth_L2'`, only when on screen), craft. `frameBody('Earth_L1'|'Earth_L2')` follows the point (~400,000 km across); `frameFlight(key)` fits the craft's near-Earth path within ±30 days (else all of it).
- No sys/orbit parts: Earth legs stay in the path tier, so the Earth scope only asks `onNeedData` for the paths of flights in flight at the date (and the selected one).
- Known: ISEE-3's geotail legs (2-day heliocentric Lambert arcs between SSCWeb waypoints) show kinks at each waypoint in Earth's frame.

### Selected craft: orbit strengths

`pathcache.js` `orbitStarts` splits a path into orbits (at apoapsis; a near-circular path at each full turn; in the Earth view also after a break of more than 30 days, that visit being current from 30 days before it), worked out once; `orbitWindows` looks up the date each frame. Strengths: `ORBIT_ALPHA` / `ORBIT_WIDTH`.

- Solar System view: the current orbit strong, the one before duller, all older and later ones duller still.
- Planet and Earth views: only the current orbit and the one before it.
- Before launch the first orbit is the current one, after the end the last. A path that never comes back round (a transfer, a craft leaving) is one orbit.
- Display "Current orbit only" (`currentOrbitOnly`): the current one alone. In the Solar System view that is v1's loop from the orbit's elements where there is one (`drawCurrentOrbitEllipse`).

### Display layers (P4a)

- `visibility.js` `layerOptions(state)` follows the same rule as `ui/display.js` `displayOptions(state)`: the preset, or `displayOpts` over Simple when `display === 'custom'`. Render doesn't import the UI, and `check_v2_render.py` compares the two for every preset. `visStateFrom` puts the result in `vs.layers`; redraws happen on `display` and `displayOpts` changes.
- Paths are asked for only for the selected craft, for all active ones when `flightPaths` is on, and for markers on dates outside the startup file or at a zoom where its rounding shows (`fromStartup` in `solar.js`). They are worked out one craft a frame (`mayWork`), so taps get in between; one craft alone can still take seconds on a slow phone.
- `orbits`: planet orbit ellipses in the solar view.
- `labels`: canvas names, in both the solar and system views.
- `moons` on: every moon and its orbit are shown. Off: v1's rule, a planet's moons only while it or one of them is locked. System views always show their moons, since that's what the view is for.
- `smallBodies` on: every asteroid, comet and dwarf planet, with its orbit. Off: v1's rule, dots for targets of missions in flight (window widened by a year), orbits only when locked or targeted by the selected flight.

### Earth departures (P3.1c)

- From launch to hand-off, `earthPath(key)` and `earthCraftKm(key, t)` use engine `getDepartureModel` (`departureOf(key)` here): the path starts on Earth's surface at the launch site, rotated with Earth to the launch instant, instead of at Earth's centre. `earthPath(key).ascent` is the estimated ascent, drawn dashed (its projected segment carries `estimate: true` in `renderedPaths`); the coast and the departure arc join the flight's own samples after the hand-off. Since engine 0.43.0 the departure goes on through the known points near Earth, under Earth's pull, for the first days.
- Launch sites: `data/catalog/launch_sites.json`, passed in as `assets.launchSites` (render never fetches; the dev page loads it, `sites=0` turns it off). Without a table every flight launches from the equator (`siteCase: 'equator'`). `setLaunchSites(table)` sets it outside `render()`.
- Cases over the 117 flights (with the table): site given / time given 22, site assumed / time given 14, assumed / inferred 75, given / inferred 5; Hayabusa has no model (its first leg doesn't leave Earth in the engine).
- Not modelled: the trans-Mars injection from Mangalyaan's last geocentric orbit (the Earth→Mars leg still starts at Earth's centre, the faint line across Earth in its history), and departures that aren't the first leg (Earth flybys).
- Dev page: `svkm=<km/px>` sets the system-scope zoom.

### Mission mode and hover (P3.1)

- `state.mode === 'mission'`: every other flight's path and marker at `MISSION_DIM` (0.3) opacity, in both scopes (no flyby labels for dimmed tours in a system); asteroids/comets (dots and orbits) only when locked or the selected flight's target.
- Hover (mouse only, pointer move with no button): the nearest `pick()` hit glows (a path: v1's 6 px translucent stroke; a body/craft: a ring). No state change; `onHover` for a tooltip.


- `state` is `v2/src/state.js`. Read: `days`, `playing`, `selectedFlight`, `lockedBody`; optional (not in the store yet): `sceneVisibilityMode`, `showFlightCategory`.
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
