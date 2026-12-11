# v2/src/ui: the app shell (P2.2, P2.3, P3.2)

Mobile-first shell for the v2 solar system simulator, a spacecraft tracker built on
orbital mechanics. Plain ES modules, no framework, no build step. Contract:
`docs/v2-port-plan.md` §5 and §9; layout: `docs/ux-plan.md` §3.1–3.5, §3.8.

| File | Does |
|---|---|
| `../../index.html` | All shell markup: HUD (+ scope menu, speed slider, Display menu), viewer + canvas (+ readouts, tap popover, picker, lock hint), chapter bar, FAB, sheet with tab panels, tab bar |
| `style.css` | Dark theme on CSS custom properties. Phone portrait is the base; landscape phone (side drawer) and desktop ≥ 900 px (rail + docked 360 px sheet) override it. `#app[data-viewer/-sheet/-tab/-chapbar]` drive the layout; `--sheet-px` is the sheet's live height (the phone chapter bar rides on it) |
| `layout.js` | `layout()` → `'phone' \| 'landscape' \| 'desktop'` (media queries mirror style.css) |
| `router.js` | URL ↔ state: `date`, `flight`, `body`, `tab`, `viewer`, `chapter`, `scope`. pushState for tab/flight/body/viewer/scope and for a chapter jump (chapter + days in one `set()`); replaceState for date (≤ 1/s while playing) and for the playhead moving into the next chapter. popstate restores navigation, never the date, except when the chapter changes: then it restores that entry's exact sim time (`history.state.days`). A `date=` at boot pauses (v1 rule). Also `parseDate`/`formatDate` |
| `hud.js` | Play/pause; date chip; speed chip (tap cycles `SPEEDS`; long-press or ArrowUp/Down opens a log slider with named stops); scope chip (shows the scope, 🔒 icon in Mission mode, opens a menu: Exit mission, Solar System, relevant systems) |
| `display.js` | ⚙ Display menu (presets Simple / Explorer / Power, grouped toggles, Custom), `displayOptions(state)`, localStorage `v2.display`; readout cards (UTC date, speed, distance from the Sun, light time to Earth) |
| `taps.js` | Canvas tap handler (`view.onTap`): Mission lock, route popover, lock hint, disambiguation picker; `selectFlight`, `exitMission`, `routeBodies` |
| `chapters.js` | `buildChapters(key)`, `chapterAt`, `jumpPatch`; the chapter bar (chips, ◀ ▶, track with ticks and playhead, tap the track to scrub) |
| `missions.js` | Missions tab: search, filter chips (agency, target, decade, status), A–Z / launch sort, row tap selects |
| `insets.js` | `watchInsets(fn)`: the part of the viewer covered by the sheet, chapter bar or drawer, for `view.setInsets` |
| `viewer.js` | full / mini (30 dvh) / closed + reopen FAB; canvas device-pixel sizing; `onResize(fn)` |
| `sheet.js` | Snap points peek/half/full; handle tap cycles, keys, drag with flick; landscape drawer closes on an outside tap (`drawerClosedAt()` lets taps.js ignore that tap) |
| `tabs.js` | ARIA tabs (arrow keys), opens the sheet from peek, `setBadge(tab, n)` |
| `now.js` | Now tab: date chip + form, presets, active list with phase chips, entry cards, selection strip (✕ = Exit mission), landscape peek pill |

`main.js` mounts all of these and the render view. `window.__v2 = {state, index, view, tap, chapters}`
is a test hook: `tap({x, y, hits})` feeds synthetic pick hits to the shell's tap handler.

## Behaviour (P3.2)

- **Mission mode.** Selecting a flight (Now row, Missions row, canvas tap, picker) sets `mode: 'mission'`.
  A canvas tap never changes the selection: a hit on a body on the route (`getFlightDestinations` + `derived.primaries`)
  opens "‹chapter title›: Go to chapter / Open ‹Body› card" (the card is a stub: it opens the Bodies tab);
  anything else shows "Locked to ‹flight›. Exit to explore" for ~2 s. Exit: scope menu "Exit mission", the ✕ on the
  selection strip, or Back. Exiting resets `chapter` and `scope: 'solar'`.
- **Picker** (explore/body mode): more than one hit lists them (colour dot, name, kind: spacecraft / planet / moon /
  dwarf planet …); one hit selects directly. Escape or a tap elsewhere closes it.
- **Chapters** need the path and info files: selecting a flight loads both (main.js `ensure`), and until then the bar
  says "Loading chapters…" so indices in the URL stay stable. Built from `getFlightTimeline` (gravity assists, planet
  stays/tours, explicit info-timeline events, final arrival) plus `HELIO_CROSSINGS`: Launch, "Cruise → X" for gaps
  over 3 days, "X flyby", "At X" (arrival merged with the orbit after it), "On X" / "Landing: X" / "X entry" /
  "X impact", "Termination shock" / "Interstellar space", and an end chapter "Ongoing" (at today) / "Last contact" /
  "End of mission". Moon flybys inside a tour are left out (Earth's Moon kept); a GA leg and its planet stay within
  5 days are one flyby. A jump sets `days` (flyby: 1 day before closest approach), `chapter`, `scope`, pauses, and
  frames the view (`frameBody(P)` in a system scope, else `frameFlight`). Flyby/orbit chapters at a primary with
  system data (`files.sys[P]` or `derived.primaries`) set `scope: 'system:P'`. While playing, `chapter` follows the
  playhead (replaceState) but the scope does not switch on its own.
- **Missions tab.** Search folds case and accents over name, `aka` (when the index has it), agencies, targets,
  destinations and rocket. Status groups: Active (span open or past today and no lastContact, or "En Route"),
  Success, Partial, Failed. A row whose flight isn't active on the sim date jumps to its launch.
- **Display.** Presets Simple (date, speed, distance from the Sun, orbits, labels), Explorer (+ light time, moons,
  small bodies), Power (all). Any toggle that doesn't match a preset makes it Custom (`displayOpts` holds every key).
  Stored in localStorage only (no `hud=` URL key yet).
- **Readouts** for the selected craft: speed = central difference of `flightPositionAt` over ±1 h; distance from
  the Sun = |pos| in AU (km in the tooltip); light time = |pos − Earth| / c. "not flying" outside the path.

## For render: Display toggles to support

Read them with `displayOptions(state.get())` from `ui/display.js` (or the same rule: `PRESETS[display]`, or
`displayOpts` when `display === 'custom'`); re-read when `display`/`displayOpts` change:
`orbits` (planet orbit ellipses), `labels` (body and craft labels), `moons` (moons and their orbits in the solar
view), `smallBodies` (asteroids/comets/dwarf planets and their orbits). Later: `waypoints` (Data group, disabled in
the menu now), plus the ux-plan list not in the menu yet (Lagrange points, other flights all/active/selected,
current-orbit-only, true sizes).

## Status (2026-12-11)

Done: P2.2, P2.3, P3.2. `tools/check_v2_ui.py`: 231/231 checks at 375×667, 412×915, 1440×900, 844×390 landscape
and a plain `/v2/` boot (P3 checks in `run_p3`; screenshots `debug/screenshots/v2/p3-*.png`).

Gaps:
- Body cards don't exist: "Open card" only switches to the Bodies tab (still a stub). Mission cards (Overview,
  Chapters, Findings …) are not built either.
- Chapters have no captions/findings and no hand-authored stories; no "play chapter" button; no gravity-well gauge.
- The scope doesn't switch automatically when the playhead enters a flyby chapter (only on a jump or from the menu).
- The Display menu has no "i" glossary links, no Lagrange/other-flights/true-size toggles, no `hud=` share key; the
  readouts don't grey out per scope (speed relative to the primary in a system view is not done).
- Readout speed uses a finite difference; swap for an engine velocity helper when one exists.
- `view.onNeedParts` is left for the main agent to wire (`loader.loadSystem` / `loadOrbitYears`).
- The index has no `aka` field yet, so search can't match alternate names; agencies are in the index now.
- No coach-mark tour (§3.8), no "entry cards seen" memory; the landscape drawer has no swipe-to-close.
- The boot JS/CSS budget is still over (see P2.5); P3 adds ~16 KB gz of shell code.
