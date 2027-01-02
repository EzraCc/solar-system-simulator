# v2/src/ui: the app shell (P2.2, P2.3, P3.2, P4b)

Mobile-first shell for the v2 solar system simulator, a spacecraft tracker built on
orbital mechanics. Plain ES modules, no framework, no build step. Contract:
`docs/v2-port-plan.md` §5 and §9; layout: `docs/ux-plan.md` §3.1–3.5, §3.8.

| File | Does |
|---|---|
| `../../index.html` | All shell markup: HUD (+ scope menu, speed slider, Display menu), viewer + canvas (+ readouts, tap popover, picker, lock hint), chapter bar, sheet with tab panels, tab bar |
| `style.css` | Dark theme on CSS custom properties. Phone portrait is the base; landscape phone (side drawer) and desktop ≥ 900 px (rail + docked 360 px sheet) override it. `#app[data-viewer/-sheet/-tab/-chapbar]` drive the layout; `--sheet-px` is the sheet's live height (the phone chapter bar rides on it) |
| `layout.js` | `layout()` → `'phone' \| 'landscape' \| 'desktop'` (media queries mirror style.css) |
| `router.js` | URL ↔ state: `date` (`YYYY-MM-DD[THH:MM]`, UTC), `flight`, `body`, `tab`, `viewer`, `chapter`, `scope`; camera keys (`yaw`, `pitch`, `zoom`, `hold`, `camx`, `camy`, `skm`, `spx`, `spy`) read at boot. The URL changes only on pane choices (user, 2026-12-17): pushState for tab/flight/body/viewer/scope and for a chapter jump (chapter + days in one `set()`); the date picker and chapter track write the date (`noteDateChosen`, replace). Playing, the playhead and the camera never write it; `permalink(camera)` builds the full link for Share. popstate restores navigation, never the date, except when the chapter changes: then it restores that entry's exact sim time (`history.state.days`). A `date=` at boot pauses (v1 rule). Also `parseDate`/`formatDate`/`formatDateMinute` |
| `share.js` | Share this view (Display menu, More tab): `router.permalink` with the camera; the system share sheet on touch devices, else copy to the clipboard ("Link copied" for 2 s) |
| `hud.js` | Play/pause; date chip; speed chip (tap cycles `SPEEDS`; long-press or ArrowUp/Down opens a log slider with named stops); scope chip (shows the scope, 🔒 icon in Mission mode, opens a menu: Exit mission, Solar System, the planets on the mission's route, or every planet with none selected) |
| `display.js` | ⚙ Display menu (presets Simple / Explorer / Power, grouped toggles, Custom), `displayOptions(state)`, localStorage `v2.display`; readout cards (UTC date, speed, distance from the Sun, light time to Earth) |
| `taps.js` | Canvas tap handler (`view.onTap`): Mission lock, route popover, lock hint, disambiguation picker; `selectFlight`, `exitMission`, `routeBodies` |
| `signal.js` | "Acquiring signal from ...": the label above the playhead while a mission's files or path are on their way (`data/pathsolver.js`) |
| `chapters.js` | `buildChapters(key)`, `chapterAt`, `jumpPatch`; the chapter bar: ◀ ▶ and a track with the playhead and an icon per event, and a small dot per milestone (no coasts; the text on tap or hover), tap or drag the track to scrub |
| `missions.js` | Missions tab: search, folded filters (agency, target, decade, status; several at once), A–Z / launch sort, row tap selects and opens the card (`cards.follow`) |
| `cards.js` | Mission card (index + info file: summary, Why it matters, Mission notes, Chapters, Timeline, Images with credits, Sources) and body card (bodies catalog + engine facts + Missions here + Open system view), shown in the sheet over the panels; `plain()` turns data text (entities, inline tags) into plain text |
| `bodies.js` | Bodies tab (Sun, planets each followed by its moons, then dwarf planets / asteroids / comets with their moons), `bodyFacts`, `missionsAt`, `systemFor` |
| `insets.js` | `watchInsets(fn)`: the part of the viewer covered by the sheet, chapter bar or drawer, for `view.setInsets` |
| `viewer.js` | full / mini (30 dvh) / closed (only behind the full-screen panel; a link with `viewer=closed` opens the view); canvas device-pixel sizing; `onResize(fn)` |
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
  "X impact", "Termination shock" / "Interstellar space", and an end chapter "Ongoing" (at today; left out while planned events are still ahead) / "Last contact" /
  "End of mission". Moon flybys inside a tour are left out (Earth's Moon kept); a GA leg and its planet stay within
  5 days are one flyby. A jump sets `days` (flyby: 1 day before closest approach) and `chapter`, keeps the view the user is in
  (`keptView`; a planet's view the event doesn't belong to gives way to the Solar System), pauses, and
  frames the view (`frameBody(P)` in a system scope, else `frameFlight`). Flyby/orbit chapters at a primary with
  system data (`files.sys[P]` or `derived.primaries`) carry `scope: 'system:P'`, which a hint offers once. While playing, `chapter` follows the
  playhead (replaceState) but the scope does not switch on its own.
- **Missions tab.** Search folds case and accents over name, `aka` (when the index has it), agencies, targets,
  destinations and rocket. Status groups: Active (span open or past today and no lastContact, or "En Route"),
  Success, Partial, Failed. A row whose flight isn't active on the sim date jumps to its launch.
- **Display.** Presets Simple (date, speed, distance from the Sun, orbits, labels), Explorer (+ light time, moons,
  small bodies), Power (all). Any toggle that doesn't match a preset makes it Custom (`displayOpts` holds every key).
  Stored in localStorage only (no `hud=` URL key yet).
- **Readouts** for the selected craft: speed = central difference of `flightPositionAt` over ±1 h; distance from
  the Sun = |pos| in AU (km in the tooltip); light time = |pos − Earth| / c. "not flying" outside the path.

## Behaviour (P4b)

- **Search** also matches `aka` (alternate names and sub-craft, e.g. MASCOT → Hayabusa2). With a query, name/aka
  matches rank first (whole phrase, then prefix, then contains); a matching aka shows under the row name.
- **Mission card**: from a Missions row's ⓘ button, the selection strip's ⓘ, or a body card's "Missions here".
  Summary = first two sentences of `significance`; accordions: Why it matters, Mission notes (payload,
  statusNote), Chapters (selected flight only; each row jumps), Timeline (info timeline + milestones), Images
  (each `assets.*.localImage` as a figure with title link, credit, licence link and source link from the credits
  catalog; `galleryLinks` as links), Sources (`dataSources`, last-contact / operating sources; no URL = plain text).
  Escape, the ‹ button or any tab tap closes it.
- **Body card**: from a Bodies row (outside Mission mode the row also locks the body) or the route popover's
  "Open ‹Body› card". Summary + facts (radius, distance, year or moon orbit, from the engine tables), "Open ‹P›
  system view" (planets incl. Earth, Pluto, and moons → their planet), Overview, Missions here (index:
  destinations/primaries; Earth: flights that stay near Earth; Sun: "solar orbit" destinations), Images with credit.
- **Chapter captions** (`caption` on each chapter, shown beside the mission's name after the chapter's title, and in the mission card's Timeline, which lists the phases with their events and milestones): launch
  date + rocket; cruise dates + length; the event's timeline label (explicit info labels such as "Closest
  approach at 4.89 RJ", or the gravity-assist periapsis "Gravity assist · 284 km") + date; orbit spans; crossing
  distances; end date / operatingAsOf; milestones inside the chapter. When a GA leg and a planet stay describe the
  same flyby, the entry with a distance wins, with its date.
- **Learn**: the 8 planned lessons, marked "coming". **More**: Sources and credits, Display options, About.

## Behaviour (F-round 1, plan §9.5)

"Chapter" is the code name for a **mission phase** (state key `chapter`, URL `chapter=`, `chapters.js`). All
user-visible text says "phase(s)" (F12).

- **One date (F1, F1b, F2).** The HUD date chip is the only date on screen; the UTC readout card is gone. Its
  precision follows the speed: ≥1 d/s date only, ≥1 h/s date + hour, slower date + hh:mm, seconds only at min/s
  scales or slower (`precisionFor` in `hud.js`). The active count is a badge on the chip (Now dispatches
  `v2:active`); the Now heading is "N spacecraft active" and the landscape pill "N active ›", with no date.
- **Speed select (F3).** `#hud-speed` is a native `<select>` with the presets for the scope (solar: real time,
  1 h/s, 1 d/s, 1 yr/min, 1 mo/s, 1 yr/s; systems: real time, 1/10 min/s, 1/6 h/s, 1 d/s, 1 wk/s). A non-preset
  speed (URL) shows as an extra option. The long-press slider is gone.
- **Speed follows scope (F4).** Entering a system (menu, URL) sets v1's `SYSTEM_DEFAULT_SPEED`
  (render/system.js, read-only); returning to solar restores the solar speed the user had.
- **Scope chip (F5)** always opens a menu: Solar System, the systems on the followed route ("On this route"), then
  every planet system.
- **Panel buttons (F5b).** Phone/landscape: ^ (expand one step) and × (minimize to peek) sit in the sheet header;
  the view itself has no close button (user, 2026-12-31). `viewer=mini` still works from the URL.
- **Date sheet (F6)** is only a native `<input type="date">` (+ Close). This supersedes the earlier ISO exact-entry
  rule for v2: the native picker is the entry; a typed ISO date still works via `?date=`.
- **Hints (F7, `hints.js`).** First-run tips replace the tutorial cards: one at a time, a pulse ring on an unused
  control (follow a spacecraft, date chip, Missions tab, scope chip), non-blocking, dismissible, static ring under
  reduced motion. Used/dismissed ids live in `localStorage['v2.hints']`; `?hints=reset` clears them.
- **Hint placement.** The ring and the tip always belong to the same hint (`#hint[data-target]` names its control).
  The target must be wholly on screen and uncovered (a row half under the tab bar doesn't count). The tip sits beside
  it (below / above / right / left, with an arrow at the target) where it covers no other control; other list rows
  may sit under it when nothing else fits. If no side is clear, that hint waits and the next one is tried.
- **Now (F7–F9):** no entry cards, no featured list; decade chips are behind `SHOW_DECADES` (false) in `now.js`.
  The count shows on the HUD date chip and in the heading only (no Now-tab badge).
- **Row phases.** A row's phase chip is the phase bar's current phase (`phasesFor` / `chapterAt` in `chapters.js`,
  cached per flight) once the flight's path and info are loaded, which happens only when the user selects or opens
  the flight (tier 0: the list never fetches info files; a check asserts boot fetches none). Other rows show the
  index-only guess (`phaseOf`). Phases from the path alone differ for 79 of 117 flights (the info `timeline` adds
  orbits, landings, explicit flybys), so they are not used. Two refinements: the closing "Ongoing" / "Last
  contact" span gives way to the phase it closes, and a bare "Cruise" (no target) shows the index wording when it
  says more ("Heliosheath", "Solar orbit near Earth"). Targeted phases, flybys and orbits match the bar exactly.
- **Phase bar (F10, F11).** Chips are 30 px rectangles (6 px corners) whose `::before` extends the hit area to
  44 px; the bar is 66 px tall at 375×667 and 844×390 (was 88). A one-line title row (colour dot + flight name,
  ellipsis; current phase caption beside it; ×) heads the bar; the name opens the Mission card. The sheet's
  selection strip hides while the bar shows the title (it returns with the viewer closed).

## Behaviour (F-round 2, plan §9.5 F15–F19)

- **Panel (F15, F16, `panel.js`).** Tapping the open tab closes the panel and tapping it again reopens it (phone:
  sheet peek ↔ half; landscape: drawer; desktop: the dock gets `#app[data-panel="closed"]`, not stored in state or
  the URL). Every open panel header has × (close) and ⇄ (full-screen panel = `viewer: 'closed'`, and back); a
  full-screen panel's × returns to the 3D view. Swipe left on the drawer/dock closes it. The drawer/dock width has a
  drag handle on its right edge (`role="separator"`, arrow keys ±16 px, Shift ±64, Home/End), clamped per layout and
  remembered in `localStorage['v2.panelW']`.
- **Orientation buttons (`orient.js`).** The tilt button draws how the view is turned now (plane and north) and opens Top,
  Front, Side, Bottom, and Tilted. They are measured from the ecliptic, or from the planet's equator in its own view.
- **Camera controls (F17, `camctl.js`).** A camera button in the view opens a 3×3 pad (zoom +/−, arrows, recentre,
  reset, and a toggle between rotating and sliding with the arrows: the active mode's icon is large, the other small in the corner). The focused 3D view (`#viewer`, tabindex 0) takes arrows (rotate),
  Shift+arrows (pan), +/− and 0. Space plays and pauses anywhere (`hud.js`), except in a field or on a control reached by keyboard. A polite live region (`#cam-live`) says the scope, the width across, what is
  followed and the tilt after each use. Moves go through render's `view.camera.step({zoom, yaw, pitch, panX, panY})`
  and `view.camera.recentre()` (added to render/solar.js for this); in mission mode the follow keeps the craft
  centred, so zoom and rotate act around it, and a pan holds the frame like the gesture does. The pad's open state
  is remembered (`v2.camPad`); on a phone the camera button shows only while the sheet is lowered.
- **Tips (F18).** A Tips switch in More and in the Display menu (`hints.bindToggle`); off is `v2.tips = 'off'` and
  hides every hint. `?hints=reset` clears the memory and turns tips back on.
- **Context-aware hints (F19, `hints.js`).** Each hint has a context (`now-list`, `explore`, `mission`, `system`,
  `viewer`) and an idle time. It shows only while its context holds, after that many seconds there, and never within
  8 s of any input (pointer, key, wheel). Leaving the context hides it (not done). Mission hints (phase ›, the title
  for the card, the × to exit) exist only in mission mode. `hints.log` and `hints.why()` expose what showed and why
  the others are waiting (for checks).

## Behaviour (F20, F22)

- **Opening screen (`index.html`, inline).** What the app is, the launch check and a Launch button: always on a first visit (shared
  links too), and on a return visit unless the link opens a certain point (`flight`, `date`, a camera view...). On a first visit (`v2.intro` not `seen`, motion not reduced) the list is read one line per 0.5 s; loading never
  waits. The list keeps `id="boot"` until the app is drawn behind the screen; `#app` is inert until Launch. Checks set
  `v2.launch = 'auto'` to close it by itself.
- **The launch check's names** are consoles in NASA's mission control: flight dynamics (the engine: it works out
  trajectories), ground control (the app's own code and styles), navigation (the position data), flight activities (the
  mission list), communications (word from the spacecraft: the startup file), public affairs (the tutorial and Help), and
  science (the planets drawn). From NASA's "Artemis I Mission Control at a Glance"; science was added for Artemis II
  ("Meet NASA's New Artemis II Science Officers").
- **Welcome card and Help (F20, `help.js`).** The "What is this?" card opens only from Help; Escape or a tap outside it
  dismisses it. Hints wait while it or Help is open. Help opens from More ("Help: controls and map key")
  and from the Display menu's Help group: the intro again (and a button to show the card), controls (gestures, camera
  buttons, keys), the map key (per-flight colours, solid = tracking data, dashed = estimate, Lagrange diamonds,
  heliosphere crossings and log rings), the Tips switch, Sources and v1 links.
- **Heliosphere labels (F22, render/helio.js).** Labels are collected and placed after the strokes: crossings and
  craft first (each tries its own side, the other side, above, below, then a line up/down; crossings also a short
  form "TS · V1 · 94 AU"); planet, ring and orbit labels after, hidden when they'd collide or leave the visible area.
  `helioLabelBoxes` (exported) holds the last frame's placed labels for checks.

## For render: Display toggles to support

Read them with `displayOptions(state.get())` from `ui/display.js` (or the same rule: `PRESETS[display]`, or
`displayOpts` when `display === 'custom'`); re-read when `display`/`displayOpts` change:
`flightPaths` (the path of every active craft; off: only the selected one's, and no other path is loaded), `orbits` (planet orbit ellipses), `labels` (body and craft labels), `moons` (moons and their orbits in the solar
view), `smallBodies` (asteroids/comets/dwarf planets and their orbits). Later: `waypoints` (Data group, disabled in
the menu now), plus the ux-plan list not in the menu yet (Lagrange points, other flights all/active/selected,
current-orbit-only, true sizes).

## Status (2026-12-11)

Done: P2.2, P2.3, P3.2, P4b, F-round 1 (F1–F12). `tools/check_v2_ui.py`: 383/383 checks at 375×667, 412×915, 1440×900, 844×390 landscape
and a plain `/v2/` boot (P3 checks in `run_p3`, P4b in `run_p4b`; screenshots `debug/screenshots/v2/p3-*.png`, `p4b-*.png`).

Gaps:
- Cards are not in the URL or the Back stack (Back leaves the view, not the card).
- "Show in the story" (a flyby diamond's popover) (also the button in a tapped playhead icon's tip, and in a route body's popover) opens the mission card at the part of the written `story` about that body (audited missions; the authored `chapters[]` tie the parts to dates), else at the flyby's own timeline line, or at the phase it falls in: most moon flybys of a tour have no line of their own.
- Moons have almost no "Missions here" from the index (flybys inside tours need the info timelines of every flight).
- Chapters have no findings or hand-authored stories; no "play chapter" button; no gravity-well gauge.
- The scope doesn't switch automatically when the playhead enters a flyby chapter (only from the menu or a link).
- The Display menu has no "i" glossary links, no Lagrange/other-flights/true-size toggles, no `hud=` share key; the
  readouts don't grey out per scope (speed relative to the primary in a system view is not done).
- Readout speed uses a finite difference; swap for an engine velocity helper when one exists.
- `view.onNeedParts` is left for the main agent to wire (`loader.loadSystem` / `loadOrbitYears`).
- Hints cover four controls only (no full coach-mark tour, §3.8); the landscape drawer has no swipe-to-close.
- The touch audit counts an overhanging absolute `::before` as hit area (phase chips, title row).
- The boot JS/CSS budget is still over (see P2.5); P3 adds ~16 KB gz of shell code.
