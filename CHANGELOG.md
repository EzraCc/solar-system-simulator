# Changelog

All notable changes to this project, grouped by day. This project has no
version numbers (it's a continuously-deployed single-page app, not a
published package), so entries are dated instead.

## 2027-01-01

- **No more gap while a craft stays at a body.** Dawn's 14 months at Vesta are now drawn
  along Vesta's orbit, in Vesta's color with long dashes; so are Hayabusa at Itokawa,
  Hayabusa2 at Ryugu, and OSIRIS-REx at Bennu.
- **Top, front, side.** A new button in the 3D view shows which way is up, and turns the
  view to top, front, side, bottom, or tilted, as in CAD programs. In a planet's view they
  follow its equator, where its rings and most of its moons are.
- **The top bar stays on the screen.** Its speed menu had small text, at which an iPhone
  zooms the whole page; the settings button and the mission count then slid off the edges.
  The bar also has more room above its buttons.
- **Center on the Sun or the planet.** A new button in the 3D view. It zooms out as far as
  needed to keep what you follow in sight, so you can see where Voyager 2's path leads.
- **Events keep you close.** In a planet's view, tapping another planet's event opens that
  planet's view instead of jumping out to the Solar System.
- **Look from below.** The view now tilts all the way from straight above to straight
  below, with north up throughout. It used to stop at the planets' plane and turn
  upside down the other way, which made near planets look far and lit on the wrong side.
- **The far half of a planet's orbit is fainter,** so you can tell near from far.
- **Space plays and pauses.** It works anywhere except in a text field, or on a control
  reached with the keyboard.
- **The camera arrows' switch shows both modes.** Circling arrows rotate the view, the
  four-way arrows slide it; the active one is large, the other small in the corner.

## 2026-12-31

- **Launches bend the way they really did.** In the Earth view a craft used to stop feeling
  Earth's gravity at its first known point, up to 2,600 km off JPL's record. Now it feels it
  all the way out, within a few kilometers of the record, and leaves its parking orbit
  during the published burn, or within a minute of it.
- **Tapping an event keeps your view.** A gravity assist tapped in the Solar System view
  used to switch to the planet's view. Now only the date moves, and a one-time hint
  points to the control that switches views.
- **No more X on the 3D view.** It closed the view and left a button to find again.
- **Deep Space 1 needs 6 waypoints between its flybys, was 13.** One small steady push,
  cause unknown, explains its eight months without the ion engine in 1999 and 2000. A
  burn that never happened is gone: it was a jump between two of JPL's solutions.
- **"Show in the story" keeps its place** when a mission's path is still loading: the
  list was rebuilt as the path arrived, and the event's row was lost.
- **A false second line out of Earth is gone.** Just after launch, New Horizons had a
  straight line to a later part of its path; Mars Orbiter Mission had one from its
  Earth orbit.
- **The launch check polls mission control.** Its seven lines are named after consoles
  in NASA's mission control: Flight Dynamics, Ground Control, Navigation, and so on.
- **A "Launch" button opens the app.** The first screen says what the app is and reads
  out the launch check, one GO at a time, while everything loads behind it. On later
  visits it is quick, and a link to a mission, date, or view goes straight there.
- **No more heights below the ground.** Juno was labelled "-6,371 km up" at its Earth
  flyby, because missions not checked yet are drawn through the planet's center.
- **Cassini's milestones stand under the right phase** when several share a day.
- **Something pushed a craft, and nobody knows what? Now we say so.** When a calculated path
  drifts off the record, the placement tool first looks for one push that explains it (a
  single nudge, or a steady one with a start and an end) and flies that, labelled
  "unknown force", instead of pulling the path back at a point halfway. It has to hold
  on parts of the record it never saw, and it is never placed on a jump in the record or
  close to a planet. Lucy now needs 1 waypoint between
  its flybys, was 4, and New Horizons 2, was 6, with paths as close as before
  (`tools/unknown_force.py`).
- **Burns planned in a craft's last months before arrival are now flown.** The tool
  stopped looking when the craft came near the planet, 13 months early for Juice, whose
  10 m/s burn of June 2030 was left out.
- **Older orbits fade when a spacecraft is selected.** Its current orbit is strong,
  the one before it duller, and all others faint. Around a planet, only the current
  orbit and the one before it are drawn.
- **"Current orbit only" is back,** under Display, from version 1.
- **One "Timeline" on a mission's card,** where "Phases" and "Timeline" were two.
  Tap a phase to jump there; its events and milestones are listed under it.
- **Camera buttons:** minus is on the left and plus on the right, and each button
  says what it does when the mouse is over it.
- **One button makes the panel bigger,** not two. The handle still steps through
  the sizes.
- **The heliosphere view is offered only for missions that flew past Pluto.**
- **Interstellar comet 3I/ATLAS** is drawn around the weeks in November 2025 when Juice
  watched it.
- **Phobos and Deimos have better orbits of their own** (engine 0.42.2), used until their
  detailed positions load: 26 and 86 km off at worst from 2001 to 2027, were 277 and 286.
- **JUICE's path can be worked out again** (engine 0.42.1). A trial path went through
  the Earth, where our gravity maps, made for outside a planet, pulled without limit.
  Inside a planet they now fade toward the centre. No path in the app moves by more
  than 0.2 m.
- **Sunlight also drags a little on a moving spacecraft, and now ours feel it** (engine
  0.42.0). The light comes slightly from ahead, which moves Parker Solar Probe by
  14 seconds in half a year, and the others hardly at all.
- **Parker Solar Probe's path is closer to the mission's own record:** 86 km off on
  average between its points, was 259 km. The sunlight on it is fitted again, with
  the same number of points on the path.
- **The planets' masses are JPL's latest** (DE440). Ours for Mercury was 6 parts in
  a million too heavy, which put BepiColombo 75 km off two months after a pass.
- **When a spacecraft drops a module,** the calculated path no longer uses the new
  mass a moment too early. On the drawn missions that was under half a kilometer.
- **Opening a mission no longer stalls the app.** Paths are worked out in the
  background, one stretch at a time: first the one the spacecraft is on now, then
  the rest, and the mission you picked before any other. On a slowed-down phone
  profile, Parker Solar Probe used to block the app for 3 seconds and now does for
  about 0.1; "All active paths" went from 5.6 seconds to 1.1, in short pieces. The
  paths are the same to the last digit (`tools/check_v2_paths.py`). A browser that
  can't do this works them out as before.
- **"Acquiring signal from Parker Solar Probe…"** shows above the playhead while a
  mission loads or its path is being worked out, and goes away when it is in.

- **The app no longer freezes when you go from a planet's view to the Solar
  System** while playing. Drawing the other craft one by one started a new
  animation loop each time, and none of them ended: about ten after one switch,
  over thirty after a few, each drawing the whole view again on every frame. Now
  there is only ever one, and a frame that fails no longer stops the clock. A new
  check opens every view of every mission (`tools/check_v2_views.py`).
- **Venus, Earth, and Mars pull as they really are, close up** (engine 0.40.0).
  A craft that passes them now feels their uneven gravity (to degree 8), turning
  with the planet, and not only their flattening. Checked against NASA's GMAT on
  four real passes: within 0.1 km.
- **Mars's pole was 1.6 degrees off**, for its pull and on its globe and map.
  Fixed. Two small engine burns we had worked out from the record right after
  Mars, for Dawn (2009) and Psyche (2026), were only making up for these two
  errors. They are gone, and Dawn needs one waypoint less.
- **Paths beside an ion engine's switch are drawn right** (engine 0.39.2). For a
  few days around each time an ion engine went on or off, the craft was drawn up
  to 550 km off its calculated path (Dawn, Psyche, Deep Space 1, and Hayabusa2
  the most). Found by the comparison with NASA's GMAT, where the difference on
  Psyche's test flight went from 684 km to 0.02 km. No waypoint changed.

## 2026-12-30

- **Our physics agrees with NASA's.** The engine now flies eight real stretches of
  audited missions beside GMAT, NASA Goddard's mission tool, one force at a time.
  With the same inputs the two agree to within 20 m, but for one tiny force at
  the Sun that we leave out (88 m). It is checked again whenever the engine
  changes. Results and what we leave out: `docs/physics-tests/`.
- **A tap on a mission opens its story.** Picking a mission in a list, or its
  spacecraft in the view, now opens its details below the playhead, with the
  written story unfolded where there is one. The view stays on screen.
- **Playhead: larger icons for events, small dots for milestones.** Flybys,
  arrivals, and landings have larger icons over the track. Milestones (a failed
  reaction wheel, a fuel leak) are small dots on it; a tap shows the name and
  the date and goes there.
- **Mission filters are folded away** under one Filters button, in groups that
  open and wrap. Several choices can be on at once, and each chosen space
  agency shows its full name, with the country where the name doesn't say it.
- **With a mission selected, the view menu lists only the planets it went to.**
  The list now also has the destinations it was missing (Mars for Mariner 9 and
  Curiosity, Venus for Magellan), and Earth.
- **The written stories are in the app.** The mission card of each of the
  twelve audited missions has a Story section, with a part for each flyby. A
  tap on an event of the playhead, or on a body the mission visits, offers a
  button that opens its part. Missions not audited yet open at their timeline
  or list of phases.
- **Planet view: flyby labels are just the body's name.** Dates and distances
  beside every diamond were too long and too small on a phone. A tap on a
  diamond now shows the mission, the date, the distance, and a link to that
  part of the mission's story.
- **Planet view: the Sun's numbers are hidden until you tap it.** The Sun
  still shows which way it is; a tap shows its distance, the planet's height
  over the ecliptic, and the tilt, and another tap hides them.
- **Data pull.** Five craft had a new trajectory in JPL Horizons since
  2026-12-19 (Europa Clipper, Roman, ESCAPADE, Mars Odyssey, and Mars
  Reconnaissance Orbiter); no new launches in scope.
  - The four working Mars orbiters with a fitted orbit (Mars Reconnaissance
    Orbiter, Mars Express, ExoMars Trace Gas Orbiter, and Hope) now run to
    2027-03-01 instead of 2027-01-15. What was drawn since October is within
    250 km of today's Horizons data.
  - **Roman** arrived at L2 on 2026-12-08, now with NASA's own time and burn.
  - **Tianwen-2** took its first sample of Kamoʻoalewa on 2026-12-05.
  - **Hera** is surveying Didymos and Dimorphos from 13 to 25 km.

## 2026-12-29

- **The mission playhead shows events only.** The scrolling row of phases is
  gone: gravity assists, arrivals, landings, separations, and the edge of the
  heliosphere are icons on the track, in the colour of the body, with a stay
  shaded for as long as it lasted. A tap or hover shows the name and date, a
  tap also jumps there, and the playhead can be dragged. The full list of
  phases, cruises included, is in the mission card with the current one marked.
- **"Ongoing" no longer hides the cruise a craft is on.** For a craft with
  planned events ahead (OSIRIS-REx, Lucy, Psyche, JUICE), today is now the
  phase it is really in, and the track runs to the last planned event.
- **Loading is a launch status check.** Instead of a dark, empty page, the app
  opens with a mission control list: physics, interface, data, missions,
  spacecraft, tutorial, and planets. Each one counts its files as they arrive
  and turns to a green GO when it is really ready; no waits were added. On a
  slowed-down test phone something is on screen after 0.3 seconds instead of
  1.3. If a part can't load, it says NO GO, with a button to try again.
- **The published app starts from one code file instead of 58.** They are
  joined when the site is built (`tools/bundle_v2.py`), next to the step that
  strips comments; the source stays as it is. On the slowed-down test phone
  the planets appear after 1.5 seconds instead of 2.4.
- **A dead page on phones that had opened an earlier version.** Such a phone
  could keep old copies of some code files beside new ones. If they didn't fit
  together, the page showed but nothing in it worked. The code is now one file
  with its version in the address, a page that doesn't belong to its code is
  fetched again, and saved copies are checked with the server at every visit.
- **The app opens without freezing on a phone.** It used to download the path
  of every active mission at the start and work them all out in one go: on a
  slowed-down test phone the page didn't answer for 10 seconds. Now it opens
  paused on today's date with the planets and a marker for each spacecraft,
  and loads a mission's path when you select it. "All active paths" in the
  Display menu shows them all, one after another; on a slow phone that takes
  a while.

## 2026-12-27

- **Asteroids near the Sun stay in place for longer** (engine 0.39.1). Outside
  the dates we hold data for, an asteroid's path is calculated and kept as one
  point every 16 days. Close to the Sun that was too far apart: the curve
  between points was up to 9 times over the limit, so Bennu, Ryugu, Torifune,
  and Itokawa were hidden days after their missions left. The points are now
  closer together the nearer the asteroid is to the Sun.
- **Hayabusa has its whole flight** (`docs/audits/hayabusa.md`). Only its last
  17 months are in JPL Horizons, and most of that is a plan. The way out to
  Itokawa and most of the way home are now calculated between published dates
  and distances, and drawn dashed: from the launch pad in Japan, past Earth in
  May 2004, to the asteroid and back. The weakest part is the week before arrival, up to
  430 km off. New text, checked against its sources, and two more
  waypoints for Earth.
- **Audited missions can be checked again** (`tools/pipeline.py`, job
  `verify`). A fresh reviewer tests the live file against its sources, starting
  with the launch. Every audit from now on also checks how the craft really
  left Earth, straight out or by way of a parking orbit, against what the app
  shows (`tools/launch_report.py`).
- **Calculated flights leave from their launch site** (engine 0.38.0). A
  flight with no path data used to begin 200 km up, over the wrong part of the
  world, at the minute of liftoff. Its path is now solved to leave from the
  real pad in the published direction (`tools/anchor_path.py`), and the engine
  draws the climb from the pad to where that path begins, marked calculated.
  Hayabusa's rocket went straight onto its way out, with no parking orbit. The
  result puts it above NASA's Goldstone station when Goldstone first heard it,
  23 minutes after liftoff. No flight now in the app moves; Hayabusa will be
  the first to use it.
- **How the 11 audited missions left Earth is checked** against published
  launch timelines (the "Launch" part of each record in `docs/audits/`). Ten
  circled Earth first, as the app shows, and leave within about 13 minutes of
  the real burn. BepiColombo went straight out; the app showed it waiting
  in orbit for 8 minutes, fixed below.
- **BepiColombo leaves Earth the way it did** (engine 0.39.0): one climb from
  Kourou to the end of its rocket's only upper-stage burn, 24.6 minutes after
  liftoff, then its tracked path. The speed there is the published 10.99 km/s.
  Any mission can now say its rocket went straight out. No other flight moves.
- **Calculated paths look calculated in the Earth view too** (v2). They are
  dashed there, as in the Solar System view, and a flight's line now runs
  unbroken from the launch site into its path and up to the craft. Before, it
  broke after the departure on 114 of 117 flights. Tracked paths stay solid.

## 2026-12-26

- **Published facts can shape a calculated path** (`tools/anchor_path.py`).
  Where a craft has no path data, a published speed change, amount of xenon,
  or distance can now be fitted, as hard as its published precision allows.
  Tested on Hayabusa2 against its real path, which the solver never sees: the
  way to Ryugu is at most 1.2 million km off, where it was 14.1. The output
  says which facts were fitted and which were held back as checks.

- **A stay at an asteroid can be placed from Horizons alone**
  (`tools/fit_small_body_fixes.py`), with landings inside it. Before, the
  mission had to have its own file of the asteroid, and Hayabusa has none we
  can use that way. The stays already in the app come out the same.

- **Calculated ion-engine paths use the least thrust that works**
  (`tools/anchor_path.py`). The solver used to stop with the engine at full
  power: Hayabusa's way to Itokawa needed 2,707 m/s, and now 785. The real
  craft used 1,400, so a calculated path's thrust is usually too low. Times are
  written to the nearest second, leap seconds included, and a published speed
  change or amount of xenon can be listed as a check.

- **A mission can be put together from different kinds of path**
  (`tools/assemble_flight.py`): calculated stretches, a stay at an asteroid,
  and Horizons stretches, each with its own mass and thrust. It stops at any
  gap or jump that nobody declared. A new mission now brings its own plan as a
  file (`--plan`), which can mark stretches as planned and name the places
  where the record jumps. Needed for Hayabusa, whose record starts in 2009.

- **Planned stretches look planned** (v2). Where a craft's path follows the
  mission's published plan and not tracking, the line is fainter and dotted,
  and the pane says "planned" while the date is in that stretch. Nine flights
  have one: Deep Space 1, Hayabusa2, Lucy, New Horizons, OSIRIS-REx, Parker,
  Psyche, STEREO-A, and STEREO-B. The help's map key names the new line.

- **STEREO-B's 2016 recovery counts as tracked.** Two of its path points were
  marked as planned, though they come from the tracking done after contact
  returned.

## 2026-12-25

- **Comets are pushed by their own gas** (engine 0.37.0). Ice turning to gas on
  the sunlit side moves a comet off the path gravity alone gives it: Borrelly
  by 820 km in 60 days near the Sun. Borrelly now follows its real path from
  Deep Space 1's Braille flyby on. The same model covers the gas felt by a
  craft near a comet, with jets that turn with the comet.
- **Deep Space 1 audited.** Its path is flown with physics from the navigation
  team's own file, with three years of ion thrust fitted to the record. It
  used to be 11 plain curves. New text, chapters, and story.
- **Comet Borrelly and asteroid Braille are where Deep Space 1 met them.**
  Borrelly's place comes from the mission's own file: today's orbit of the
  comet does not reach back to 2001.
- **Deep Space 1's Horizons record checked** (`data/horizons-check/deep_space_1/`).
  It is the navigation team's final file, 25 orbit solutions end to end. The
  check finds all 22 jumps its archive lists, and 5 more it doesn't, the
  largest 5,861 km on 2001-05-23.

- **Hayabusa's Horizons record checked** (`data/horizons-check/hayabusa/`).
  Horizons has its path only from January 2009, and nearly all of that is
  plans made beforehand: one ends 443,700 km from the next. Only the last 4.3
  days come from tracking. No public file has the way out to Itokawa.
- **Paths for missions with no trajectory data** (`tools/anchor_path.py`). The
  craft is placed where it met a planet or asteroid, from the body's real
  position and the published distance, and our physics fills in between.
  Tested with the real data hidden: New Horizons comes out within 0.03% of its
  distance from the Sun, Hayabusa2 (ion engine) within 7%
  (`docs/fit-reports/anchor-paths.md`). No mission uses it yet.
- **Mission audits can be run by agents** (`tools/pipeline.py`,
  `.claude/agents/`): one gathers the sources and data, others branch from it
  for text, bodies, and path, and a fresh one reviews. Mission agents can
  write only their own mission's data; changes to the engine or the app go
  through requests to a coordinator, and agents of their own make them.

## 2026-12-24

- **Hayabusa2 audited.** Its path is flown with physics from JAXA's own files,
  with the push of its ion engines and of sunlight fitted to the record. It
  used to follow Horizons, which is up to 895,000 km off before September
  2023. New text, chapters, and story.
- **Torifune is new:** the snowman-shaped asteroid Hayabusa2 flew past on 5
  July 2026. Ryugu is now where it really was while Hayabusa2 was there.
- **Fixed: the placement tool counted some pushes twice** where the thrust had
  already been fitted from end to end. No other drawn path is affected.
- **Hayabusa2's Horizons record checked** (`data/horizons-check/hayabusa2/`).
  Horizons' path is a chain of short solutions and predictions that jumps by
  up to 846,000 km, because some left out the ion engines. JAXA's own
  after-the-fact files, public at NAIF, replace it from launch to September
  2023; all 18 published burns were found in them.
- **Asteroids and comets appear only around the missions that met them.** The
  Bodies tab now lists the Sun, planets, moons, and dwarf planets. Searching
  for an asteroid or comet lists its missions, and tapping one, or opening a
  link to one, goes to its mission.
- **Dwarf planets are there at any date.** Ceres, Eris, Makemake, and Haumea
  have positions for 1955 to 2039, checked against JPL Horizons.
- **Craft are on screen as soon as the app is up,** drawn from a 3 KB file of
  points until their full paths have loaded.
- **Faster start:** the browser is told about every file it needs at once, so
  the app is up about half a second sooner on a slow phone.
- **Orbit data loads only in that planet's view.** BepiColombo's two orbiters
  and the lists of orbit files no longer come with the mission text or at the
  start.
- **OSIRIS-REx audited, and its second mission is drawn.** The path is flown
  with physics from the navigation team's own files, from launch to Bennu,
  back to Earth, and on to the planned arrival at the asteroid Apophis in June
  2029: 32 points, with 24 burns and the push of sunlight fitted to the
  record. New text, chapters, and story.
- **Five passes of Earth, not one:** 2017, 2023, 2025, and the planned ones of
  2027 and 2029.
- **Apophis is new**, shown from December 2028. It follows the mission's own
  file through its close pass of Earth on 13 April 2029. Bennu is now where it
  really was while OSIRIS-REx was there.
- **Fixed: planet files read past their last date** gave made-up positions
  without an error. No drawn path was affected.
- **The flyby check now includes sunlight**, and its limits are three to ten
  times tighter at Venus and Mercury.

## 2026-12-23

- **Dawn audited.** The path is flown with physics from the navigation team's
  own files, from launch to Vesta and on to Ceres: 45 points, with the ion
  thrust fitted to the record and both asteroids pulling. At Vesta and Ceres
  the craft follows the asteroid. New text, chapters, and story.
- **Vesta and Ceres are where they really were while Dawn flew there**, within
  about 4,500 km; before, they were 1 to 10 million km off. Outside the years
  around its visits they are hidden, like every minor body a mission meets.
- **Four false flybys gone** from the chapters and timelines of Dawn (Vesta),
  Hayabusa (Itokawa), Hayabusa2 (Ryugu), and OSIRIS-REx (Bennu): each was the
  start of an orbit.
- **Engine 0.32.0: Vesta and Ceres pull on a craft (no path change yet).** A
  coast can now feel an asteroid's gravity: its mass and its flattening.
  Checked against Dawn's record: a day's flight 3,000 km from Vesta ends within
  0.5 km of where Dawn was, instead of 6,280 km off without the pull. Dawn's
  own path comes next.
- **OSIRIS-REx's Horizons record checked** (`data/horizons-check/osiris_rex/`).
  All 12 published burns were found. Three jumps of 939 to 2,574 km sit where
  one prediction hands over to the next. The drawn path is unchanged for now.
- **Psyche audited.** The path is flown with physics from the navigation
  team's own files: 25 points where there were legs between bodies, with the
  electric thrust fitted to the record and the Mars gravity assist of May 2026
  at 4,611 km. New text, chapters, and story. The guessed last leg to the
  asteroid is gone: no trajectory is published past February 2029.
- **New Horizons flies on its navigation team's reconstructions.** JPL
  Horizons still serves old predictions for 2006, for March 2007 to May 2012,
  and for December 2019 to October 2021, up to about 4,800 km from where the
  craft was found to be. The jumps of 1,205 km and 4,719 km this caused in the
  drawn path are gone.
- **Mission text checked for the five missions flying on their own files.**
  Parker Solar Probe's status now covers its 30th pass of the Sun and the
  signal after it; BepiColombo's stuck sunshield follows ESA's own page;
  STEREO-A's status is current to December 2026.
- **Five missions now fly on the missions' own trajectory files.** STEREO-A,
  STEREO-B, Parker Solar Probe, BepiColombo, and Lucy are drawn from the
  files JPL Horizons merges, read only where our data check found them
  sound. Where a record jumps from one orbit solution to the next, the path
  breaks there instead of inventing an engine burn.
- **Parker Solar Probe: up to 237,000 km closer to where it really was.**
  From October 2024 to September 2026 Horizons still serves a plan made in
  advance; we now use the mission's reconstructed trajectory. It puts the
  record pass of the Sun on 24 December 2024 at 11:53:48 UTC, the published
  time to the second.
- **Lucy flies on physics.** Its path needs 27 fixed points instead of 120:
  the engine flies the coasts and the burns between them, with sunlight
  pressure on its large arrays.

## 2026-12-21

- **Engine 0.19.0: ion engines in the physics (no app or data change yet).**
  The engine can now push a craft with an engine: thrust in spans, steered
  along the craft's radial, along-track and normal directions, with the
  mass falling as the propellant is used (the rocket equation from the
  engine's specific impulse). A new tool, `tools/thrust_fit.py`, recovers a
  craft's thrust day by day from JPL Horizons states, works out the xenon
  used and checks the result by flying each thrust span with it. First
  target: BepiColombo, whose path is today held on course by 358 extra
  Horizons fixes during its thrust arcs.
- **Solar-powered engines: thrust set by sunlight.** Electric engines
  (ion and Hall thrusters) run on solar power, which fades as a craft
  moves away from the Sun. The engine can now model that: an engine
  gives at most what its arrays allow at the craft's distance, and the
  operators' throttle sits below that. Fitted to two more craft from JPL
  Horizons: Dawn's thrust follows its arrays' power to within 0.6 mN,
  and Psyche's xenon use matches NASA's "about one third" of its supply
  by October 2026.
- **Thrust as physics, not tables.** Thrust can now be written as a
  law: when the engine fires, how strong it is and how that drifts, and
  where it points, as a few numbers per arc; chemical burns are
  instantaneous kicks. A new tool, `tools/thrust_model.py`, fits these
  to Horizons. For BepiColombo, 37 engine arcs and 32 kicks reproduce
  the path within a tenth of the allowed error, with a third of the
  numbers the day-by-day table needed.

## 2026-12-20

- **Engine 0.18.0: coasts drawn by physics.** A flight leg can now be a
  coast integrated with the engine's n-body physics (the Sun with its
  relativistic term, the planets, sunlight pressure from the craft's own
  area and mass history, and optionally its thermal re-radiation) between
  event fixes, instead of many dense JPL Horizons fixes. Nothing in the
  data uses it yet; every flight draws as before. Tried on staged
  BepiColombo and Parker Solar Probe data (not live).

- **Tools (no app or data change).** `tools/` can now pull, fit and check STEREO-A,
  Parker Solar Probe and BepiColombo: Horizons plans and event points (with the
  Moon and Mercury), `arc_fit.py` with a fixed solar-pressure specification, a
  mass history, thrust spans, an unload cadence with known impulses, a velocity
  screen and sub-daily samples near close flybys, `--flights-dir` for checking a
  staged flight file, `build_orbit_phases.py --out`. Behind the first audit batch
  (docs/TODO.md section 0).
- **Tools record times in UTC.** `event_points.py` writes `utc` times (was
  `tdb`; `jdTdb` kept), `arc_fit.py` labels and `--start`/`--stop` are UTC,
  and `build_orbit_phases.py --start`/`--stop` are UTC. Physics still runs on
  TDB; Lucy's event points come out identical apart from the labels.

## 2026-12-02

- **Date field works like a date field.** The date box is now masked: it
  always reads YYYY-MM-DD, with separate year, month and day parts. Click
  or tap a part to select it; digits fill it and move on; Up/Down step it;
  Left/Right, Tab, "-" and "/" move between parts; Backspace blanks it.
  Months stay 01-12 and days within the month. Pasting a date sets the
  whole field. (A native date field can't be given a format: browsers show
  it in the device's locale.)

- **Data pull.** Voyager 1 passed one light-day from Earth on 2026-11-18
  (10:16 UTC; NASA, EarthSky, JPL Horizons): added as a milestone in its
  flight profile, and its heliosphere path is solid to 2026-12-02 (still in
  contact). Europa Clipper's Earth flyby (2026-12-03) updated to Horizons'
  2026-12-01 revision: 20:15 TDB, 3,228 km. Lucy, Europa Clipper and Juno
  trajectory revisions checked against our paths (within 0.06 AU; tours
  within 2%): no refit needed. No new in-scope launches (Chang'e 7 and Blue
  Ghost Mission 2 slipped to 2027). Milestones after a flight's drawn path
  no longer pile up at the end of its scrubber.

- **Current orbit for escaping craft.** "Current orbit only" drew nothing
  once a craft was on an open (hyperbolic) path, such as Voyager 1 after
  Jupiter and again after Saturn. It now draws that path forward from the
  craft, as if nothing else intervened, out to the edge of the Solar System
  view (54.5 AU). Closed orbits keep the full ellipse.
- **Hodograph for open orbits.** The velocity hodograph draws only the arc
  the craft really travels on an open orbit, marks v-infinity (the speed it
  settles to far away; Voyager 1: 16.6 km/s after Saturn), and the
  subtitle says "escaping Sol" (or "flying past" a planet) instead of
  "orbiting". The readout labels the two speeds ("speed now", "far-away
  limit v∞") so they can't be mixed up.
- **Dates are always YYYY-MM-DD.** The date box showed the device's locale
  format (11/28/2026 in the US); it's now a text field that always shows
  YYYY-MM-DD (a typed date must be valid, or the box turns red), with a
  calendar button for the native picker. Timeline month ticks read
  YYYY-MM.
- **Dashboard help.** A "?" button on the dashboard opens a short guide to
  everything on it: what the hodograph is and how to read it (v = 0, the
  speed line, rings, closed circle vs open arc, axes), and the numbers
  (speed now, e, peri, apo, far-away limit v∞), with why each matters.

## 2026-11-29

- **Near-Earth craft listed apart and hidden by default.** Two new sections
  under Flights: "Lagrange points" (Aditya-L1, Roman, Genesis) and "Near
  Earth's orbit" (solar orbits within 0.1 AU of Earth's with no other
  destination: STEREO-A, STEREO-B, Pioneer 8). Their craft stay off the map
  unless the section's "Show" switch is on (saved in the URL as
  `show=lagrange,near-earth`) or the flight is selected. Set per flight by
  `tools/flight_categories.py`.
- **Fix (mobile):** the legend drawer was sized to the full screen height
  with the browser bars hidden, so while they showed, its bottom (the Small
  Bodies list, pushed down by the new sections) sat behind the toolbar and
  couldn't be scrolled to. It now follows the visible height (`100dvh`) and
  has bottom padding.
- **Mobile panels collapse.** The time and date controls fold into a small
  bar (play/pause, the date, "Time" to open them); the planet-view and
  heliosphere panels start collapsed to their header row (tap the title or
  the arrow). The flight scrubber sits just above whatever is open, and the
  size comparisons stay on screen with a reachable close button (the
  settings menu closes when one opens).
- **Desktop panel stacking.** Info panels sit above the flight scrubber and
  the dashboard, and whichever floating panel you click comes to the front
  (the scrubber's playhead used to draw over an info panel).

## 2026-11-28

- **Solar System view shows craft only in solar orbit.** While a craft is
  bound to a body, the Solar System view no longer draws it: orbiting a
  planet (Juno, Cassini, Galileo tours), staying at an asteroid between
  legs (Dawn at Vesta), in an Earth parking orbit, at a Lagrange point, or
  on a leg that never leaves Earth's neighbourhood (to L1/L2, lunar
  phasing). Flybys stay visible. A selected flight keeps its solar-orbit
  path but has no marker while bound; its info panel points at the body.
- **Active flights include ongoing science.** The collapsed Flights list
  (and the highlighted rows) now shows every mission at work on the date,
  not just those in transit: orbiters, rovers on a surface, Voyager. It
  uses the span each flight holds its colour for (launch to the end of its
  timeline, or last contact).
- **Missions run until last contact.** 32 craft that kept working long
  after their planned missions now stay active until their real last
  contact (Pioneer 6 until 2000, Ulysses until 2009, Sakigake's beacon until
  1999), and 10 craft still working are marked "Still operating" with a
  dated source (New Horizons, Parker Solar Probe, STEREO-A, Aditya-L1,
  Hayabusa2, OSIRIS-APEX, Hera, Tianwen-2, Roman, Mars Odyssey).
- **Tracks drawn to last contact.** 30 craft listed as active but drawn
  only part of the way now have paths for their whole active span; after
  last contact they disappear. From JPL Horizons (solid): New Horizons past
  Arrokoth to the heliosphere layer, Hayabusa2 and OSIRIS-REx back to Earth
  and on to their extended missions, Parker Solar Probe to 2029, STEREO-A
  and -B, Ulysses, Stardust, Deep Impact/EPOXI, Deep Space 1, Hayabusa's
  2009-2010 return (JAXA's dates for the cruise before it). Calculated
  (dashed): Pioneer 6, 7 and 8 to 1995-2000 and Mariner 2, 4 and 5 after
  their flybys from published JPL orbital elements; Mariner 6 and 7 and the
  Venera 11 and 12 buses bent by their flybys onto their published solar
  orbits; ISEE-3/ICE 1986-2014; Zond 3's solar orbit fitted to its reported
  Earth distances; Sakigake through its 1992 Earth swing-by; Vega 1 and 2,
  Suisei, Giotto, Mariner 10, Chang'e 2. New tool: `tools/extend_path.py`.

- **Silences drawn honestly.** A stretch when a craft was unexpectedly out
  of contact is dashed (STEREO-B 2014-2016, Voyager 2 in July-August 2023,
  Mariner 5, Hayabusa, Nozomi); planned silences stay solid. The info panel
  lists them.
- **Working craft keep going.** STEREO-A, Hayabusa2, Parker Solar Probe and
  OSIRIS-APEX continue on a dashed calculated orbit after their published
  trajectories end, until they are marked finished.
- **Fix:** selecting Hayabusa, Hayabusa2 or OSIRIS-REx during its asteroid
  stay threw an error.

## Unreleased (branch `textured-spheres`, local only)

- **Lit, textured spheres.** Planets, moons and small bodies are drawn as
  spheres lit by Sol (WebGL, copied into the 2D canvas in the same depth
  order as before), with an exact terminator for any Sun/camera geometry:
  crescents and gibbous phases instead of a gradient that always faced
  the Sun. Jupiter and Saturn are oblate. Jupiter, Io, Europa, Ganymede
  and Callisto carry public-domain surface maps (`tools/build_textures.py`);
  Jupiter turns at its IAU System III rate with its real pole, and the
  moons keep their planet-facing side toward Jupiter. The system view's
  "Compare true sizes" chart uses the same renderer. Without WebGL the old
  gradient discs are drawn.
- **Surface maps for 21 bodies.** Mercury, Earth, the Moon, Mars, Phobos,
  Deimos, Jupiter and the four Galilean moons, Saturn, Titan, Mimas,
  Enceladus, Tethys, Dione, Rhea, Iapetus, Pluto and Charon, all from
  NASA/JPL/USGS sources (public domain or NASA media). Cassini's
  enhanced-colour moon maps are toned down toward the moons' near-grey
  look; Venus stays a featureless cloud deck by design. Moons in the
  Solar System view are oriented too (planet-facing side toward the
  planet). Longitudes checked against known features on every Jupiter-
  system map.
- **Saturn's rings and shadows.** The rings cast their shadow on Saturn,
  Saturn's shadow falls across the rings, and the rings dim when seen from
  their unlit side or when the Sun is low over them.
- **Limb darkening and atmospheres.** The giants darken toward the limb;
  Venus, Earth, Titan and Mars get a thin atmosphere halo.
- **Sources and credits.** `docs/CREDITS.md` lists every map, dataset and
  reference with its credit and licence; each map's credit and source link
  is shown in its body's info panel. `tools/build_textures.py` keeps the
  manifest and the CREDITS table in sync. An audit of the older gallery
  images (167, credits not yet recorded) is on `docs/TODO.md`.
- **To-do and plans.** `docs/TODO.md` (data refresh and a refresh
  schedule, image audit, rendering, catalog) and
  `docs/instruments-plan.md` (spacecraft instruments and public data
  feeds, plan only).
- **Fixed: depth order was mirror-imaged.** Positions were drawn as seen
  from ecliptic north, but every overlap test assumed a viewer on the
  south side, so which body (or which half of Saturn's rings) passed in
  front was backwards. One sign in `rotateWorld`; the earlier "Mercury in
  front of Sol" fix had checked against Earth's viewpoint, not the
  camera's.

## Unreleased (local prototype, not yet pushed) — planet system views

- **Classification in info panels.** Every info panel and system view
  card shows what the thing is under its title: "Spacecraft", "Planet ·
  gas giant", "Moon of Jupiter", "Asteroid · Jupiter trojan, binary",
  "Jupiter-family comet", "Dwarf planet · Kuiper belt".
- **Selectable panel titles.** The info panel's title and classification
  can be selected and copied again. Dragging now starts from the grip
  (⠿) or the header's empty space, not from text or buttons, using
  pointer events with pointer capture.
- **Draggable timeline.** The mission timeline can be moved by its grip
  or header, sharing the info panel's drag code; its title stays
  selectable, and a moved timeline reopens where it was left.
- **Mission timelines.** A body's info panel (planets, moons, small
  bodies, and the system view's info card) now dates each mission in
  "Missions here", lists flybys and gravity assists separately, and has a
  "See timeline" button. The timeline has one row per mission: transit,
  orbit and surface time as color-coded bars; landings, flybys, arrivals,
  atmospheric entries, impacts and losses as fixed-size marks, so an
  instant (or a lander that lasted an hour) never shrinks out of sight.
  Planned phases are drawn hollow or dashed past today. Scroll to zoom,
  drag to pan, click a mark to jump the clock there, click a mission to
  select it.
  - Built from each flight's legs plus a new `timeline` block (orbit end
    dates, landings, surface operations, losses) for 42 flights, written
    by tools/timeline_data.py.
  - Moons now list their missions, with flyby counts (Titan: Cassini,
    124 flybys plus Huygens' landing; Europa: Galileo, Juno, JUICE,
    Europa Clipper).
- **System view: click a body or spacecraft** for an info card: size,
  live distance, orbit, why it matters, missions, timeline. Clicks used
  to fall through to the Solar System view's stale hit list.
- **System view: "Compare true sizes"** shows the planet and its moons
  side by side at true relative diameter. In the view itself, a moon (or
  the planet, zoomed far out) too small to see is drawn as a true-size dot
  inside a ring, so it stays visible and clickable without being drawn
  bigger than it is.
- **docs/pre-1988-missions.md:** the backlog of earlier interplanetary
  missions (Earth–Moon-only excluded). 55 reached interplanetary space and
  can be mapped; 22 more never left Earth orbit.

- **System views for Mercury, Venus, Mars, Saturn and Pluto**, alongside
  Jupiter. Open them from the planet's panel (Pluto's from "Pluto and
  Charon") or from a mission's "View … orbit/tour" button. Earth is left
  for later because of its Lagrange-point missions. Uranus and Neptune have
  no missions in the catalog.
  - Saturn draws its main rings (C, B, Cassini Division, A) in its
    equatorial plane, depth-sorted against the planet.
  - Paths that pass in front of a planet (low orbits, perijoves) are
    redrawn over its disc.
  - Spacecraft labels step aside instead of overlapping.
  - New 10 min/s speed. Each system opens at a speed suited to it.
- **Missions:** MESSENGER and BepiColombo (Mercury); Venus Express and
  Akatsuki (Venus); Mars Odyssey, Mars Express, MRO, MAVEN, MOM, TGO and
  Hope (Mars); Cassini's full 2004–2017 tour (Saturn); New Horizons' flyby
  (Pluto). Magellan, Mars Global Surveyor and Tianwen-1's orbit have no
  Horizons ephemeris and aren't modeled.
- **BepiColombo is in Mercury orbit** (inserted 2026-11-21): status set to
  Success and its description updated. The insertion burn was cut short by a
  software issue, and Horizons still carries ESA's pre-arrival prediction
  (fit through 2026-11-10), so the modeled orbit is that prediction until
  Horizons updates; the flight's statusNote says to refit then.
- **New `planetOrbit` block for orbiters** (tools/build_orbit_phases.py):
  windows of mean elements fitted to Horizons, because a Mars orbiter's
  ~12 revolutions a day for decades are too many to draw arc by arc. The
  view shows the current orbit and the spacecraft, with altitude when
  close in. Checked against Horizons with the new
  tools/check_orbit_phases.py: median error 3–42 km for every
  orbiter except Akatsuki (311 km, Sun-perturbed 10-day orbit); worst single
  samples run from 29 km (Odyssey) to 1,700 km (Akatsuki). The current orbit
  is sampled in eccentric anomaly, so highly eccentric ones (Akatsuki,
  capture orbits) stay smooth through periapsis. Each phase is written on
  one line, about 30% smaller, since every flight file loads at startup.
- **Cassini and New Horizons** use the existing arc-by-arc tours.
  New Horizons matches Horizons to within 255 km through the Pluto and
  Charon passes. Cassini: 2,028 legs, median error 57 km, 95th percentile
  1,256 km; the worst is 59,000 km (0.7% of its distance) on the first
  8-day apoapsis leg in 2004, where the Sun tugs at the far end.
- **Moon fixes:**
  - Saturn's six moons, Phobos, Deimos and Charon are fitted to Horizons;
    they were hand-entered.
  - The moon model takes an optional equatorial reference plane
    (`refPoleRaDec`), so moons that precess about their planet's equator
    have linear rates.
  - Max errors: Titan 730 km, Rhea 420, Phobos 275, Deimos 285, Charon
    7 km; Enceladus and Tethys ~1° because of resonance librations.
  - Charon had been tens of degrees out of place: its elements were
    osculating values at a 2026 epoch, read as if at J2000.
  - All fitted moons now use the app's UTC clock. Horizons times are TDB,
    ~67 s off, which was ~0.9° for Phobos and ~0.16° for Io.
- **Tools:**
  - fit_moon_elements.py: fits in the e·cos ω / e·sin ω form, so a
    small eccentricity no longer sticks at 0 (Titan's had); new `--pole`,
    `--nodal-guess` and `--apsidal-guess` options.
  - build_planet_tour.py: Saturn and Pluto; `--merge-min`; flyby refinement
    only near real passes; backs off when Horizons is busy.
  - check_horizons.py: knows every system primary.
  - After the venv rebuild, Playwright needed its own browser build
    (`playwright install chromium-headless-shell`). The checkers couldn't
    launch without it.

- **Sun orientation marker in the system view.** A small Sun icon sits at
  the edge of the view along the true direction from the planet to the
  Sun, through the current camera rotation, and slides clear of the
  panels. Ecliptic J2000 X/Y/Z axes are drawn around it (X toward the
  vernal equinox, Z toward ecliptic north). Its label gives the Sun's
  distance, how far the planet sits north or south of the ecliptic, and
  how far the Sun lies behind or toward the viewer. The marker and any
  axis pointing away are dimmed.
- **Tour paths drawn as true arcs.** Each tour leg used to be drawn from 16
  points evenly spaced in time, so legs that leave a perijove fast (e.g.
  Juno 2024-04-09, 4 RJ to 68 RJ in 8 days) showed long straight chords,
  up to 6° off the real arc. Legs are now subdivided until every segment
  is within ~0.2°. The upcoming-path highlight also starts at the
  spacecraft instead of at the next sample point; before, the stretch
  just ahead of the spacecraft vanished while it flew through it.
- **System-view clock.** The Jupiter panel shows the simulation time in
  UTC to the minute. The shared date field shows whole days only, so at
  system-view speeds (hours per second) it looked stuck while Juno moved.
- **Galilean moon positions fixed.** The hand-entered phases had Io,
  Europa, Ganymede and Callisto 50–160° out of place (400,000 to 2.8
  million km). They now use least-squares fits to JPL Horizons over
  1990–2040, from the new `tools/fit_moon_elements.py`, in exactly the
  app's own moon model. Verified in-app from 1996 to 2034: Ganymede and
  Callisto within ~2,000 km, Io within ~3,000 km, Europa within ~13,000 km.
- **New `planetocentric` leg type**: a Lambert arc in a planet's own frame.
  Endpoints are Horizons waypoints (`{relPos}`) or moon flybys
  (`{moon, offsetKm}`), and flybys are pinned to the moon as drawn. It
  reuses the existing solver by rescaling length so the planet's GM equals
  the Sun's.
- **Four Jupiter tours**:
  - **Juno**: 2016–2026, 90 orbits, 7 flybys, built from Horizons. Median
    error against Horizons is 217 km.
  - **Galileo**: 1995–2003, 34 orbits, 35 flybys, from Horizons; median
    error 326 km.
  - **Europa Clipper**: 2030–2034, 79 orbits, 69 flybys, from Horizons'
    predicted tour; median error 138 km.
  - **JUICE**: 2031–2034, 36 flybys, ending at Ganymede orbit insertion.
    It's a model built from ESA's published flyby schedule, because
    Horizons has no JUICE tour. Orbit counts and flyby times of day are
    chosen so each gravity assist conserves the spacecraft's speed relative
    to the moon.
- **Separate Jupiter system view**, opened from Jupiter's info panel or a
  touring flight's "View Jupiter tour" button. It shows Jupiter, the moons
  and the mission tours, with time presets, jump-to-flyby buttons,
  follow-a-moon or follow-a-spacecraft, a scale bar, and Esc to exit.
- **New tools**:
  - `tools/build_planet_tour.py` builds a tour from Horizons ephemeris.
  - `tools/build_tour_from_flybys.py` builds one from a published schedule.
  - `tools/check_horizons.py` now verifies planetocentric legs in km.
- **Tooling environment fixed**: the `tools/.venv` numpy (1.26, which
  predates Python 3.14) silently corrupted large-array results, its scipy
  optimizer did nothing, and matplotlib 3.7 hit a recursion bug. The venv
  is rebuilt from a pinned `tools/requirements.txt`: numpy 2.5.5, scipy
  1.18.1, numba 0.68.1, and matplotlib 3.11.2, which overrides hapsira's
  old pin. `validate_trajectories.py` still passes, and the new tools
  reproduce identical results.

## 2026-11-17 — Every trajectory checked against JPL Horizons; 25 wrong legs fixed; catalog refreshed

- **New real-ephemeris verifier, `tools/check_horizons.py`.** The 2026-08-03
  sweep left 53 flagged legs to check by hand. Rather than checking them one
  at a time, this script compares the position the app actually *renders*
  (`computeMultiLegPosition`, newly exposed on `window.__VERIFY__` along with
  `getSolvedFlight`) against JPL Horizons, for every leg of all 27 flights
  that have a Horizons ID (`tools/horizons_ids.json`). That changed the
  picture in two ways:
  - For any leg after a gravity assist, the sweep had been measuring the
    wrong thing: the plain Lambert solve, which isn't what gets drawn (the
    patched-conic propagation is). Many of its alarming ratios (e≈1.0 on
    Venus→Venus legs) belonged to legs that render correctly. Most of
    Lucy's, Ulysses', JUICE's and Rosetta's flagged legs match Horizons to
    under 0.02 AU.
  - It also found real errors the sweep missed or under-ranked. 25 legs were
    off by more than 0.15 AU, several by 1–3 AU:
    - PSP's 2021–2024 Venus legs
    - MESSENGER's four Mercury-approach legs
    - Solar Orbiter's 2025–2030 legs
    - Rosetta's 2007–2009 Earth→Earth leg (3.1 AU)
    - Nozomi's 1998–2002 Earth→Earth leg
    - Hayabusa2's Earth→Ryugu leg (4.8 AU)
    - Psyche's post-Mars leg (2.9 AU)
    - plus smaller misses on Lucy, Dawn, Cassini and BepiColombo
- **Fixed all of them with a new `tools/split_leg_horizons.py`**, which
  automates the established fix (split through real Horizons `fixedPos`
  waypoints, ≤90° of sweep per piece, 6-hour sampling so PSP's perihelion
  passes are resolved). 29 legs were split, including four borderline ones
  (Akatsuki, Psyche's 2024–25 cruise, MESSENGER's first Earth→Venus leg, and
  a Solar Orbiter leg that drifted once an earlier flyby's incoming velocity
  changed). Result: every one of the 466 legs with Horizons coverage is now
  under 0.15 AU, and 446 are under 0.05 AU. The remaining 0.05–0.10 AU legs
  are ion-thrust cruises and Jupiter-distance coasts.
- **Flight-profile timeline merges waypoint chains** (`buildLegEntries`), so
  a split coast still reads as one "Venus → Venus" entry. PSP shows 7 coast
  rows, not ~60.
- **Tianwen-2** has no published ephemeris, and its single arc dipped to
  0.57 AU (inside Venus's orbit) en route to quasi-satellite Kamo'oalewa,
  which never leaves 0.90–1.10 AU. Replaced with 7 **synthetic, clearly
  labeled** waypoints that blend from Earth's position to Kamo'oalewa's. The
  path now stays between 0.96 and 1.10 AU. Hayabusa can't be checked
  (Horizons only has it from 2009).
- **Catalog update (2026-08-30 → 2026-11-17).** No new in-scope launches
  besides MMX, which was already a placeholder. Refreshed in-flight
  missions, mostly from Horizons' predicted trajectories:
  - **MMX** launched 2026-10-19 19:41 UTC (H3 F10). Mars arrival is now
    2027-08-31, estimated by coast-propagating Horizons' published cruise
    trajectory; CNES says August 2027.
  - **Roman** L2 insertion moved to 2026-12-08 (NASA: ~100 days after
    launch; Horizons' halo orbit has its innermost point that day).
  - **Hera** reached Didymos on 2026-10-29, within ~100 km per Horizons
    (was a 2027-01-15 placeholder).
  - **ESCAPADE** now follows Blue's real trajectory: L2 arrival ~2025-12-04,
    departure ~2026-10-20, Earth flyby 2026-11-07 at 1,609 km, Mars
    2027-09-09.
  - **JUICE**'s 2026-09-29 Earth flyby altitude is now the real 8,641 km.
  - **Europa Clipper**'s Earth flyby uses NASA's current ~3,200 km target.
- **Psyche (backlog item 3):** besides the waypoint fix, Horizons' predicted
  trajectory runs to 2029-02-24 (~50,000 km from the asteroid). NASA still
  says capture July 2029 and orbit operations August 2029, so the
  2029-07-31 arrival stays.
- `BUILD_VERSION` 26 → 27; `app.js?v=` 78 → 79.

## 2026-08-30 — Added Nancy Grace Roman Space Telescope; documented the catalog update cycle

- Roman launched today (2026-08-30, Falcon Heavy from KSC) on a direct
  Earth-to-Sun–Earth-L2 transfer. Added as a single-Lambert-leg flight
  (`data/flights/roman.json`) targeting the already-supported `Earth_L2`
  point (same mechanism ESCAPADE's own L2 leg uses), with an *estimated*
  2026-11-28 L2 arrival date sourced from NASA's own post-launch
  "three-month journey to its final orbit" statement — not yet a
  confirmed trajectory value, flagged as such in the flight's own
  `statusNote`, to be replaced with real numbers once public (same
  placeholder-pending-actuals pattern already used for MMX).
- This is the first flight added under a deliberately broadened scope:
  previously only missions leaving Earth's SOI for another body were
  catalog-worthy; Sun-Earth L1/L2 station-keeping observatories are now
  in scope too, since the underlying trajectory (and this simulator's
  `Earth_L2` modeling) is real orbital mechanics, not just an Earth-orbit
  satellite.
- Checked for other launches between ESCAPADE (2025-11-13, the previous
  addition) and today — nothing else in the broadened scope was found
  (Pandora, SMILE, and the Swift boost mission are Earth-orbit only;
  Venus Life Finder and MMX haven't launched yet).
- Documented the catalog update cycle itself in `docs/project-transfer.md`
  section 3.4 — how to find the cutoff (manifest.json's launch-date
  ordering), where to check for new launches, current scope, and how to
  handle a just-launched mission's estimated dates — so a future update
  knows exactly how far back to look instead of re-deriving it from
  scratch.
- `BUILD_VERSION` 25 → 26 (data-only change).

## 2026-08-03 (continued) — Trajectory-bug prevention: a permanent verify hook, a catalog-wide screening tool, and a real Dawn path gap fixed

- After finding the same class of bug twice in one session (Solar Orbiter,
  then NEAR Shoemaker below), asked directly: what stops this from being
  a recurring manual spot-check? Root cause: `solveLambertUniversal`
  (`app.js`) only ever solves a ZERO-revolution transfer -- given two
  positions and a time of flight, it always finds *some* orbit assuming
  less than one full lap around the Sun. If the real spacecraft took
  more than one lap, the solver doesn't error, it silently returns a
  different, wrong orbit that still satisfies the same endpoints and
  time-of-flight. Nothing about the math signals this happened; only
  the shape is wrong.
- Added a small, permanent `window.__VERIFY__` hook (`app.js`, end of
  `bootstrap()`) exposing the handful of pure functions verification
  tooling needs (`getSolvedLeg`, `getGAChain`, `computeFlightPosition`,
  etc.) -- replaces the fragile, repeated-all-session pattern of hand-
  copying `app.js` and regex-injecting a throwaway debug hook before
  every check. Read-only, no side effects, not reachable without
  deliberately scripting against the page.
- New `tools/check_lambert_sweep.py`: scans every Lambert leg in the
  full 57-mission catalog, flags any where the transfer duration
  approaches or exceeds the solved orbit's own natural period -- the
  regime where a zero-revolution assumption becomes doubtful. Flagged
  55 of 161 legs at first pass. Important limitation documented in the
  script itself: this is a screening heuristic, not a verifier -- many
  real multi-gravity-assist missions (PSP, BepiColombo, JUICE, Rosetta,
  Solar Orbiter) legitimately fly long, resonant, near-one-lap coast
  legs by design, and look identical to a genuine bug from inside the
  app. Confirming one requires cross-checking against real ephemeris,
  same as the two bugs below were found. Documented in `tools/README.md`
  as a required step when adding/editing multi-leg Lambert data going
  forward; the other 53 flagged legs remain an open backlog to check
  incrementally rather than a claim they're all bugs.
- **Fixed a real, distinct issue this surfaced while investigating**:
  Dawn's path looked visibly "separated" -- two disconnected loops with
  a gap between them. Verified this was NOT the zero-revolution bug
  (each of Dawn's own legs is individually a correct, smoothly-growing
  shape). The real cause: Dawn genuinely held position in orbit around
  Vesta for ~14 months (2011-07-16 to 2012-09-05) before departing for
  Ceres -- an extended stay that isn't its own leg type in this
  catalog's schema. `computeMultiLegPosition` already had a correct
  fallback for the moving marker during a gap like this ("wherever the
  most recently-reached body still is," tracking its real ongoing
  motion), but the drawn preview path had no equivalent and simply
  skipped that span, leaving a real ~3.9 AU gap (exactly how far Vesta
  itself travels along its own orbit in 14 months) with no connecting
  line. Generalized the existing Lagrange-loiter arc-drawing logic
  (added for the same reason -- "there's no reason to hide an exactly
  computable position") to also cover any gap between two Lambert legs
  where the held body is a real, trackable object -- fixes this for any
  other flight with a similar "extended stay at an intermediate target"
  pattern, not just Dawn.

## 2026-08-03 (continued) — Fixed NEAR Shoemaker's post-Earth-flyby arc ballooning to 3.2 AU

- Flagged directly: NEAR Shoemaker's path looked wrong after its Earth
  gravity assist. Root cause matched the Solar Orbiter first-leg bug
  fixed earlier this session: real NEAR Shoemaker (JPL Horizons, target
  -93) sweeps ~467 degrees around the Sun between the 1998-01-23 Earth
  flyby and 2000-02-14 Eros orbit insertion -- more than a full
  revolution, since NEAR spent over a year in a near-Eros-like orbit
  working through the real 1998-12-20 rendezvous-burn abort and
  1999-01-03 recovery burn. A single 2-point Lambert solve across that
  whole span can't distinguish a >360deg sweep from a much shorter one,
  and picked a badly wrong orbit shape -- ballooning out to ~3.2 AU
  (past Mars) instead of tracking Eros's own orbit (max ~1.78 AU).
  Fixed the same way: split into three legs through two real Horizons
  waypoints (1998-09-20, 1999-07-17). Verified against the real
  ephemeris across the whole span -- was off by 1.5+ AU at points,
  now matches to within 0.01 AU throughout.

## 2026-08-03 (continued) — Hodograph: sphere-of-influence-relative frames during gravity assists and body orbits

- The hodograph dashboard always showed one Sol-relative circle, even
  during a real gravity-assist flyby -- the exact moment a Sphere of
  Influence (SOI) is physically doing something interesting (the
  spacecraft's velocity relative to the flyby body is a second, genuinely
  real two-body problem, distinct from its heliocentric cruise). Added
  real SOI-transit windows (`computeGaSoiWindow`): entry/exit time
  bounds derived from each flyby's own local hyperbolic geometry
  (`flybyGeometry` now also returns `eHyp`/`rPeriKm`), not an arbitrary
  distance heuristic.
- **During a real flyby SOI transit**, a second hodograph widget card
  now appears alongside the first, showing the flyby body's own local
  (planetocentric, hyperbolic) circle live -- both visible at once,
  since forcing a single view is wrong right when comparing both is
  most interesting. Fully derived from the current date each frame, no
  stored selection state. Verified against BepiColombo's real Venus/
  Mercury encounters and Lucy's real Earth flybys; confirmed Nozomi's
  lunar swingbys correctly produce no SOI window (the Moon has no
  modeled sphere of influence) rather than crashing.
- **During a body-orbit leg** (a real `geocentric_orbit` parking/
  apogee-raising phase, e.g. Mangalyaan's real pre-TMI orbit-raising
  campaign), the primary widget now offers a small toggle between the
  existing planet-relative view and a new Sol-relative one -- the
  spacecraft's local planetocentric velocity combined with its primary
  planet's own heliocentric state, refit into instantaneous heliocentric
  orbital elements the same way a post-flyby heliocentric orbit is
  already derived elsewhere in this file. A toggle fits this case better
  than a second card: the leg is long and mostly static, not a brief
  moment worth comparing side by side.
- Some real SOI transits are very short (several of BepiColombo's real
  Mercury flybys last under an hour of sim time) -- at the default 1
  yr/min playback speed the second widget would have appeared and
  vanished in a fraction of a real second, easy to miss entirely. Added
  a speed-aware lead-in/hold-after pad around the real window so it
  stays visible for at least ~4 real seconds regardless of current
  playback speed (capped so an extreme typed speed can't balloon it
  into an adjacent leg); no padding while paused, since the real window
  is already exact and the user controls dwell time themselves. Measured
  live: previously flashed for well under a real second at 1 yr/min, now
  holds for ~4 seconds.
- That padding fix wasn't enough on its own -- flagged directly: the
  point "sits on (0,+) for a moment then jumps to (0,-) and
  disappears." Numerically confirmed why: a flyby's SOI radius is
  usually far bigger than its periapsis passage, so the spacecraft's
  velocity direction is already nearly at its asymptotic v-infinity by
  the time it geometrically crosses the SOI boundary -- mean anomaly is
  already huge there, so stretching the SAME mean-anomaly range across
  more calendar time (the first fix) just left the point sitting still
  for longer, not moving more smoothly. Re-parametrized by TRUE anomaly
  instead, which has no such saturation -- the hodograph's circle angle
  is exactly affine in true anomaly (verified numerically against this
  file's own hyperbolic sign convention), so sweeping it linearly
  across the full padded window gives a genuinely smooth, watchable
  turn instead of a near-instant jump. Only applies during active
  playback; a paused/manually-scrubbed date still shows the exact real,
  undilated physics.

## 2026-08-03 — Hodograph: added a real velocity scale, fixed text overlapping the circle

- The hodograph circle was auto-fit to the widget every time, which made
  every body's circle come out roughly the same on-screen diameter
  regardless of its real speed -- flagged directly: Mercury's and
  Saturn's hodographs looked like the same magnitude despite a real ~6x
  speed difference, and the only way to tell them apart was to watch how
  fast the dot moved. Standard hodograph diagrams solve this with a
  labeled velocity scale rather than a shared/fixed pixel-per-km/s ratio
  across every diagram (which would make small-body circles too tiny to
  read); added that: concentric tick rings centered on the origin (v=0,
  since distance from there is speed) at a "nice" round km/s spacing
  chosen per body, each labeled, plus a readout line stating the ring
  spacing. Mercury now reads "rings every 20 km/s", Saturn "rings every
  5 km/s" -- same circle size, correctly different real scale, readable
  directly from the picture instead of requiring you to watch it.
- Fixed the speed/eccentricity readout text overlapping the circle: it
  was an absolutely-positioned overlay chip on top of the canvas, which
  collided with the circle once the circle got big enough to matter.
  Moved to normal document flow below the canvas instead, and made the
  widget card taller (not square) to fit that without shrinking the
  circle further. Also left a bit more empty margin around the circle
  itself so it no longer runs edge-to-edge.

## 2026-08-02 — Fixed a real body-occlusion depth bug; added a velocity-hodograph dashboard

- **Fixed a real, longstanding depth-sorting bug**: near edge-on camera
  angles, bodies that should occlude Sol (sitting between it and the
  viewer) were rendering hidden behind it, and bodies that should be
  hidden behind Sol were rendering in front of it -- backwards in both
  directions. Root cause: `bodies.sort((a,b) => a.rz - b.rz)` drew
  ascending-`rz` last (on top), but `rz`'s actual sign (from
  `rotateWorld`'s pitch rotation) means the OPPOSITE -- smaller `rz` is
  closer to the viewer. This wasn't visible in every view because the
  bug was internally self-consistent (the sort always matched its own,
  backwards, stated convention), so a superficial check couldn't catch
  it -- it only became visible once real astronomical fact was used as
  ground truth. Confirmed and fixed against two independent real
  repro cases the user provided (camera yaw=4.13/pitch=78.72, dates
  2022-05-31 and 2024-03-18): both were backwards before the fix,
  correct after. Verified via direct pixel sampling at each body's exact
  predicted screen position (not just re-reading the same sort's own
  output), and re-checked across a full 88-day Mercury orbital cycle at
  a second camera angle with no remaining discrepancy.
- **Added a velocity-hodograph dashboard**: for a locked body or selected
  flight (desktop/laptop only for now -- mobile needs a different
  treatment, deferred), a "Dashboard" button in the camera-controls row
  slides up a small panel alongside the still-visible, still-interactive
  scene (not a takeover) showing the classic orbital-mechanics plot of
  the velocity vector's tip, which traces a perfect circle for any
  2-body Keplerian orbit no matter how eccentric the position-space path
  is. Shows the body this orbit's velocity is measured relative to
  ("orbiting Sol" today for almost everything; a moon's is relative to
  its planet) -- designed for that reference body to eventually be
  switchable once a flyby's own local (planetocentric) sphere-of-
  influence hodograph is supported, not implemented yet. For a flight,
  the scrubber shifts up to stay usable alongside the open dashboard, so
  gravity-assist reshaping of the circle can be watched live while
  scrubbing through a flyby. Along the way, fixed a real pre-existing
  bug this surfaced: `getCurrentOrbitElements`'s `geocentric_orbit`
  branch read a variable local to `frame()`'s own body from a sibling
  top-level function, throwing a `ReferenceError` any time it was
  reached outside an active frame() call (e.g. Mangalyaan/Aditya-L1's
  real parking-orbit phase via the "Current orbit only" toggle).
- This directly supersedes an earlier same-day attempt at a full-
  viewport takeover version of this dashboard, corrected after direct
  user feedback that it covered too much of the view and its toggle
  button was buried inside the info panel rather than always reachable.

## 2026-08-01 (continued) — Fixed Solar Orbiter's first leg flying the wrong way

- Fixed Solar Orbiter's Earth->Venus first leg (2020-02-10 to 2020-12-27),
  which was rendering as a huge, wrong-shaped balloon out past 1.9 AU
  (beyond Mars) instead of diving toward the Sun. Root cause: the real
  trajectory on this leg sweeps just over 360 degrees of true anomaly (a
  real perihelion dip to ~0.52 AU around 2020-06-10, then back out to
  ~0.99 AU around 2020-08-09, confirmed against JPL Horizons target -144),
  but this catalog's Lambert solver only ever finds the 0-revolution
  solution -- given only the two endpoint positions and dates, it can't
  tell a >360deg real sweep from that same angle minus 360, and silently
  solved for the wrong (~83deg short-way) orbit instead. Same root cause
  already diagnosed for other multi-flyby missions in this catalog
  (BepiColombo's own leg 0 carries an identical fix and comment). Fixed
  by splitting the single leg into three, through two real JPL Horizons
  waypoints (2020-05-11 and 2020-08-09) as `fixedPos` boundaries, so each
  piece's real sweep stays safely under 360 degrees. Verified all three
  sub-legs reconstruct their real endpoints to ~1e-12 AU and produce
  self-consistent orbital elements (a~0.752 AU, e~0.314 across all
  three, as expected since it's physically one continuous real orbit),
  and that the resulting r(t) profile now matches the real ~0.52 AU/
  ~0.99 AU dip-and-rise instead of the wrong ~1.9 AU balloon.
  Found via user report ("bad arc... first leg from earth to venus").

## 2026-08-01 — Fixed a reintroduced mobile scrubber-marker centering bug; updated design docs

- Fixed `.scrubber-marker`'s mobile-only CSS rule
  (`body.mobile .scrubber-marker`), which had reintroduced the exact
  centering bug already fixed for desktop: `padding: 14px; margin: -14px;`
  under this sheet's global `box-sizing: border-box` clamps the real
  rendered box to 36x36 (padding can't fit inside an 8px box), and
  `transform: translate(-50%, -50%)` alone already centers that real box
  correctly -- the extra `margin: -14px` double-corrected, shifting every
  gravity-assist/orbit-insertion/loiter marker on the mobile scrubber
  14px off its true event date. Verified via direct measurement (Chromium,
  390px viewport, BepiColombo's flybys): rendered marker center was 14.0px
  off the marker's own `left` anchor before the fix, 0.0px off after.
  Caught while auditing `docs/` against the current codebase, not reported
  by the user.
- Reviewed all three `docs/*.md` design specs plus `debug/checklist.md`
  against the current codebase and marked them up to date: added status
  banners to `docs/project-transfer.md` (now archival/historical -- its
  backlog section is fully superseded, since every listed expansion
  category and direct-transfer mission has since been added; removed two
  sections of content unrelated to this project), `docs/gravigram-spec.md`
  (now fully implemented -- Tier 1 chained-Lambert-arc and Tier 2
  SOI-patched hyperbolic flybys are both live, plus Lagrange points and
  the multi-leg schema), and `docs/satellite-addition-spec.md` (still a
  living reference doc; its one remaining "not yet added" row, Charon, is
  now done too). Updated `debug/checklist.md`'s stale mission count
  (38 -> 57) and flagged its untested sections as since-exercised through
  later development rather than through that specific checklist. Fixed a
  real README.md inconsistency found in the process (intro paragraph said
  57 missions, the Features bullet still said 53).

## 2026-07-31 (continued) — Simplified the speed control to one field

- Replaced the two clickable "Nx"/"N (yr/min)" speed chips with a single
  "N yr/min" field. They were always the same underlying number anyway
  (this app defines a year as exactly 365.25 days), so having two
  separately-editable copies of it added UI clutter and interaction
  complexity (field-switching, exclusion rules for the click-away
  handler) without adding anything a user could actually do differently.
  Considerably simplified the underlying JS as a result -- no more
  per-field state tracking, just one editable chip.

## 2026-07-31 (continued) — Clicking a body no longer shows its flights; mobile controls consolidated further

- Clicking a plain body or small body (as opposed to clicking a flight,
  or a "Missions here"/"Destinations" link) no longer affects which
  flight paths show on canvas at all. The rule is now simply: a flight
  shows if it's explicitly selected, or (Broad mode only) if it's
  currently in transit for the simulated date -- Focused mode shows only
  what's explicitly selected, full stop. This replaces a change from
  earlier the same day that made locking a body narrow (Broad) or reveal
  (Focused, pre-existing before that change) related flight paths --
  discovering and selecting a relevant mission is still fully possible
  via the "Missions here"/"Destinations" links in a body's info panel,
  it just no longer happens as an automatic side effect of merely
  clicking the body itself. Removed the now-unused getFlightRelevantBodies.
- Folded "Reset view"/"Stop tracking" into the same row as the speed
  selector on mobile, removing their own separate stacked block entirely
  and letting the flight scrubber (moved into the bottom column earlier
  today) drop further toward the true bottom edge, freeing up more
  viewing space still. Caught a real, easy-to-miss CSS gotcha before it
  shipped: nesting #camera-controls directly in the markup broke its
  desktop floating position, because `.panel`'s `backdrop-filter` creates
  a new containing block for `position:fixed` descendants -- its
  position:fixed started resolving against the small speed-row panel
  instead of the viewport. Fixed by actually moving the DOM node via JS
  at the mobile breakpoint (and back on return to desktop) instead of
  relying on CSS alone, verified robust to repeated resize toggling
  (exactly one node, correctly restored each time, zero console errors).

## 2026-07-31 (continued) — Mobile flight scrubber moved out of the main view

- The flight scrubber (playhead) was top-anchored on mobile, sitting
  directly over the main 3D view for the entire time a flight was
  selected -- right when the view is most likely to actually be in use.
  Moved it into the bottom control column instead, stacked above "Reset
  view"/"Stop tracking": since selecting a flight always locks its
  spacecraft too, that column is reliably in its full 2-button height
  whenever the scrubber can be visible at all, so no extra state handling
  was needed to stack them correctly. Net effect is a LARGER clear
  viewing area than before, not just a relocated block, since the old top
  band is now fully reclaimed rather than just traded for a bottom one.
- Phone-landscape specifically (~390px tall) didn't have room to also
  stack the scrubber above that column without colliding with the top
  toggle buttons -- confirmed live via Playwright before landing a fix,
  not assumed. Landscape has the opposite problem portrait does (lots of
  spare width, little height), so there specifically the scrubber sits to
  the LEFT of the button column instead of above it, using a plain
  `max-height` media query to distinguish phone-landscape from
  tablet-landscape (which has plenty of room and keeps the stacked-above
  layout).
- Verified across all 5 of this project's standard mobile breakpoints
  (iPhone SE, modern phone portrait/landscape, iPad Air portrait/
  landscape): no overlaps between the scrubber and any other UI element,
  fully within the viewport at each size. Also re-verified that an
  earlier fix (touch gestures starting on the scrubber's own dead space
  correctly passing through to the canvas underneath) still holds at the
  new position. Full mobile_verify.py suite passes.

## 2026-07-31 (continued) — Coordinate reference planes + galactic-motion arrow at Sol

- Added a new overlay shown only while Sol itself is locked: the three
  XY/XZ/YZ reference planes of this app's own heliocentric ecliptic J2000
  coordinate frame (colored by the conventional X=red/Y=green/Z=blue axis
  scheme), plus a static arrow showing the real direction the solar
  system orbits the Milky Way's center (~220 km/s). The arrow's direction
  is external astronomical data, not something derived from the sim's own
  physics — Sol sits fixed at the origin with exactly zero velocity in a
  heliocentric model, so there's no in-model motion to compute an arrow
  from. Direction verified via the standard IAU galactic-coordinate
  conversion (RA ~21h12m, Dec ~+48.3°, near Deneb in Cygnus — matching
  the commonly-cited description of this direction), landing at +59.6°
  ecliptic latitude, consistent with the well-known ~60° tilt between the
  galactic plane and the ecliptic.
- Documented the coordinate system itself in the README (origin, axis
  directions, what "J2000" freezes) — this overlay is the visual answer
  to "what is 0 along each axis."

## 2026-07-31 (continued) — Four more real missions: Venus Express, Solar Orbiter, STEREO-A/B

- Audited the mission catalog for gaps against real spaceflight history back
  to 1988 (the earliest mission already in the catalog) and added four
  confirmed real missions that were missing: **Venus Express** (ESA, 2005,
  Venus polar orbiter), **Solar Orbiter** (ESA/NASA, 2020, a chain of Venus
  gravity assists progressively tilting its orbit out of the ecliptic to
  image the Sun's poles — the same kind of trajectory story as Ulysses'),
  and **STEREO-A/B** (NASA, 2006, twin solar observatories split by a lunar
  gravity assist into heliocentric orbits leading and trailing Earth,
  modeled as two separate flights since they diverged onto different real
  trajectories from the same launch).
- STEREO's near-1-year orbital period (347/387 days) turned out to be
  right at the edge of a real trap: naive yearly-spaced position waypoints
  would have swept just PAST a full revolution each leg, which the
  sweep-angle-only geometry check this catalog's Lambert solver uses can't
  tell apart from a much shorter, wrong-shaped hop (it's inherently
  ambiguous mod 360 degrees). Verified empirically before committing to the
  data: real JPL Horizons waypoints spaced safely under one orbital period
  apart reproduce the real, published orbital periods to within ~0.6%.
- Considered several more missions found during the audit (CONTOUR, a
  failed 2002 comet mission; long-duration Sun-Earth L1 observatories
  WIND/SOHO) and left them out as a deliberate scope call, not an omission.
  Lunar-only missions (Chang'e, Chandrayaan, Clementine, etc.) remain
  entirely out of scope for now, planned as a future expansion once
  planet-level zoom exists.
- Sourced real spacecraft photos (official ESA/NASA renderings, since
  none of these four were ever photographed in flight) for all four new
  missions, closing the gap this audit found: every mission in the
  catalog now has both a spacecraft and a launch-vehicle image, with no
  broken image references anywhere in the data.

## 2026-07-31 — Locking a body now actually filters flight paths; fixed a stale hover glow

- Fixed locking a body (e.g. clicking Earth) doing nothing to narrow
  which flight paths show in Broad mode — every currently-in-transit
  mission kept showing regardless of what was clicked, since only an
  actual flight click (not a body click) narrowed anything. The obvious
  fix (reuse the existing "ever touches this body" relevance check) didn't
  actually help for Earth specifically once measured — nearly every real
  mission launches from Earth, so that definition still matched all of
  them. Added a genuinely narrower relevance check (gravity-assist
  flybys, orbit-insertion/loiter stops, and the flight's true final
  destination — deliberately excluding the launch body) so "launched from
  Earth years ago, now cruising to Jupiter" no longer counts as "relevant
  to Earth."
- Fixed the hover preview glow (the widened stroke over whichever path
  the mouse is nearest) freezing at a stale screen position once the
  camera started auto-following a tracked body — hover state only
  recomputes on an actual mousemove event, but the camera (and thus every
  path's actual screen position) can keep moving on its own. The glow now
  re-finds its target's live position every frame instead of drawing a
  cached one from whenever the mouse last actually moved.
- Manually dragging to pan while a body is tracked and "Hold camera
  frame" is off now auto-enables hold-frame (the same effect as clicking
  its toggle switch) instead of being silently blocked — dragging the
  screen is an unambiguous "let me control the view now" signal. Rotating
  is unaffected (it already worked fine while tracking, orbiting around
  the tracked body).

## 2026-07-29 — Scene Framing, keyboard speed input, multi-tag small bodies, Ulysses' comets

- Added a README and CHANGELOG (this file) — no top-level project
  documentation existed before.
- Redesigned the playback-speed control: instead of a separate text
  field that needed an extra Play click to actually take effect (a real
  blur/click race), the "Nx"/"N (yr/min)" readout itself is now
  click-to-edit, with a Go button while editing and a click-away-to-cancel
  fallback.
- Added Ulysses' three comet tail crossings (Hyakutake, McNaught-Hartley,
  McNaught) as flight **milestones**: diamond markers on the scrubber plus
  a plain-English paragraph in the Flight Profile section, so a viewer can
  learn these happened without digging through the Small Bodies legend.
- Fixed the info panel silently dropping a selected flight when dismissed
  by clicking empty canvas space (only the panel's own X button preserved
  selection before); the scrubber's "Show info" reopen button now appears
  in both auto and manual info-panel modes, not just manual.
- Mapped the three comets Ulysses actually flew through the tail of —
  Hyakutake (1996), McNaught-Hartley (2000), McNaught (2007) — as real,
  physically-derived paths (JPL Horizons state vectors converted to
  orbital elements, verified to ~1e-13 AU), replacing what Wikipedia's own
  flattened 2D trajectory GIF can only show as static labels. Two of the
  three are genuinely hyperbolic, which required extending the small-body
  orbit propagator (`computeSmallBodyState`) with a proper hyperbolic
  branch it didn't have before.
- Fixed a flight-scrubber click-through bug (clicks on the scrubber could
  register on canvas objects behind it) and a mobile bug where rotating
  the camera stopped working entirely once a flight was selected (a touch
  drag starting anywhere on the scrubber panel — not just its track — got
  permanently stuck there instead of reaching the canvas).
- Added a **Scene Framing** panel: a live camera-state readout (zoom,
  yaw/pitch, tracking, date) plus a "Hold camera frame" toggle that stops
  the camera auto-following the tracked body, for lining up a specific
  shot.
- Small bodies can now carry more than one classification (`types`
  array) instead of a single fixed category — e.g. Ceres is both an
  asteroid and a dwarf planet.
- Playback speed became keyboard-enterable (typed values like `2` or
  `-0.5`), not slider-only.
- Fixed the flight-scrubber's event markers rendering with their visible
  center offset from the actual event date (a CSS box-model bug: a
  redundant negative margin was double-correcting for padding already
  handled by the marker's own centering transform).

## 2026-07-28 — Trajectory accuracy pass, auto/manual info panel

- Fixed several missions' trajectories where a single 0-revolution Lambert
  solve misread a long or multi-revolution real coast as a short, wrong-
  shaped hop: Magellan (hand-derived, no telemetry exists for it),
  Ulysses' post-Jupiter-flyby coast, Rosetta/Juno/Psyche's leg 0, Dawn's
  ion-thrust leg, Stardust/NEAR Shoemaker/MESSENGER's Earth-Earth (and
  Venus-Venus) loops, and Deep Space 1's ion-thrust legs — the last of
  which also exposed stale orbital-element epochs for its two flyby
  targets (Braille, Borrelly), re-epoched from real Horizons state
  vectors at the actual encounter dates.
- Added real path rendering for loiter legs (Chang'e 2, ESCAPADE's
  Lagrange-point stay).
- Added an Auto/Manual info-box mode (selecting a flight can open its
  info panel immediately or leave it closed until asked), with a mobile
  settings drawer to hold the new toggle.
- Fixed the info panel's first-open position being wrong in manual mode,
  and disabled mobile browsers' automatic text-size-adjust (was producing
  tiny/inconsistent info-panel font sizes).

## 2026-07-27 — Flight scrubber, gravity-assist path fixes

- Added a video-style flight scrubber: drag through a selected mission's
  own timeline, with markers for gravity assists and other events, hover
  tooltips, and a click-title-to-reopen affordance for the info panel.
- Redid the "current orbit only" view: fades the trailing 90°, extends
  solid 300° ahead of the current position.
- Fixed misleading gap/jump rendering artifacts on legs immediately after
  a gravity assist (JUICE, Lucy, and others), and JUICE's third
  Earth-Earth loop incorrectly bulging in toward Mercury's orbit.

## 2026-07-26 — Mission catalog expansion, path math validation, URL permalinks

- Added the first 20 pre-2001/pre-1998 missions: Nozomi, Deep Space 1,
  Mars Climate Orbiter, Mars Polar Lander, Stardust, Phobos 1/2, Magellan,
  Galileo, Ulysses, Mars Observer, NEAR Shoemaker, Mars Global Surveyor,
  Mars Pathfinder, Cassini-Huygens.
- Fixed OSIRIS-REx's and Hayabusa's near-parabolic, sun-grazing
  Earth→Earth legs.
- Mapped Akatsuki's real failed-then-recovered Venus orbit insertion, and
  added real Moon flybys to Nozomi's trajectory.
- Added independent validation tooling (`tools/validate_trajectories.py`)
  cross-checking the Lambert solver and gravity-assist geometry against a
  third-party orbital mechanics library.
- Made orbit/flight path lines directly clickable (with a hover-glow
  disambiguator for near-overlapping paths), added URL permalinks for
  bodies/flights/focus-mode/dates, and added a "Current orbit only"
  toggle.

## 2026-07-25 — Mobile support, educational content

- Built out full mobile support in phases: touch input parity, the legend
  becoming a slide-out drawer, the locked info panel becoming a
  full-screen modal (after an intermediate bottom-sheet/sidebar design),
  and repositioning persistent controls out of the modal's way.
- Added a Focused/Broad scene-visibility toggle.
- Added the educational layer: per-mission flight profiles (a plain-
  English, auto-generated breakdown of every leg/flyby/maneuver) and a
  gravity-assist glossary with animated "Watch it happen" demos.
- Fixed wildly wrong trajectory arcs for gravity-assist fits the solver
  should have rejected, and stopped drawing a fictional straight line for
  those rejected legs.
- Added real physical sizes to the info panel; modeled Dimorphos as its
  own object (not just an offset from Didymos).

## 2026-07-24 — Initial build

- Initial commit: the core orbital-mechanics simulator — real Keplerian
  planet/moon motion, a universal-variable Lambert solver for
  interplanetary transfers, and the first batch of missions.
- Added the MMX mission and moon image/significance content.
- Fixed early locked-panel bugs found in first browser testing, made the
  locked panel fully event-based (root fix for a class of broken
  navigation-link bugs), and added cache-busting for `app.js`/`style.css`/
  `data/*.json` so updates aren't served stale.
- Replaced several placeholder rocket logos with real launch photography,
  added per-flight colors, and decluttered flight trajectory rendering.

---

For the full commit-by-commit history, see `git log`. For longer-range
design decisions and direction, see `docs/project-transfer.md`.
