# Flight audit checklist: what to verify for each flight

The plan for the **full audit** (maintainer, 2026-12-11; scope and order set 2026-12-18): a research pass over every flight, after which each flight file is complete and every value is sourced. **This file is the checklist, not the work.** v2 is running and the engine is stable, so the audit is the current mission work.

## Scope and order (maintainer, 2026-12-18)

**First pass covers two things:**
- the narrative (§5): what the mission is, its goals, findings, and surprises, in a database version and a story version;
- the physics (§3): when and where the craft is.

Identity (§1), launch (§2), bodies (§3), chapters (§6) and provenance (§8) come along, since the narrative and physics need them. **Deferred to a later pass:** instruments (§4) and new images (§7; existing images stay).

**Order:**
1. **One pilot mission first**, start to finish, to learn what doing everything takes and to confirm with the maintainer that the result is what they want. Missions run in parallel only after that.
2. **Active interplanetary craft** (this replaces the routine data pull for them).
3. **Ended missions with Horizons data.**
4. **Then backwards:** missions without Horizons data, from the existing mission lists (docs/missing-flights.md, `data/catalog/missions.json`).

**Deferred missions:** Moon missions and Lagrange-point missions (Earth-Moon works well already; interplanetary first). Those include Aditya-L1 and Roman. STEREO-A is an ordinary mission in the audit, with no separate fix-up.

**Goal:** a good overview and reference source, not everything. Where a mission has more depth than we carry (rovers, instrument teams), give a summary and link out to a full-quality external source.

## Rules that apply throughout
- Source values are never overwritten; replaced values go to history (data/README.md, schema 2).
- Engine and tool changes are committed before the data they produce, in separate commits and PRs.
- **Citations are structured data**, so any citation style can be rendered later: authors, year, title, venue, DOI / ADS bibcode, URL, accessed date, as separate fields. No rendering work now (F14 rendering stays on hold). Every value has a citation, in the flight file and in docs/CREDITS.md.
- **Source tiers** settle conflicts without asking: navigation (Horizons and SPICE kernels, mission navigation papers) > primary (agency and team documents, peer-reviewed papers) > secondary (press kits' rounded figures, news, encyclopedias). A specific value from a higher tier beats an "about" figure from a lower one; note the conflict in the record.
- **Fix every citation in the audit itself**, so no audit needs a later audit: correct wrong ones, fill unverified ones, and document what can't be verified (and why) in the audit record.
- Borrowed material keeps its owner's terms. Images are small previews with credit and a link; a text-only link where reuse isn't permitted.
- Findings are reported as findings of their time (what was learned then, and when).
- **Staging:** audit output goes to `staging/<flight>/` (git-ignored) and is moved into `data/` once the maintainer accepts it. Nothing is a report only: what is staged is what will ship, so nothing is redone.

---

## 0. Once, before the pilot: calibrate and record the bounds

This is a v1 and won't be perfect; what matters is that each choice is tested, recorded and reproducible. Results go in `docs/fit-reports/audit-bounds.md` with the script that made them.
- [ ] **Arc-fit bounds** (position and along-track timing for "this arc fits"): test candidates on craft at different distances from the Sun. Start with STEREO-A (near 1 AU, including its 2023 pass near Earth), Cassini's cruise (burns and flybys), and one clean coast as a control. Record the residuals for each candidate and the reason for the choice.
- [ ] **"Gravity starts to matter":** the point where a body's pull, relative to the Sun's, passes a set fraction (1% to start). Test on a few flybys and record where it falls and what it changes.
- [ ] **Small-body window rule** (§3, small bodies): how far before and after an interaction a body is modelled before its error passes the bound. Test on Nereid (Voyager 2).

## 1. Identity and catalog
- [ ] Name, with every alternate name (`aka`): earlier names, native-script names (はやぶさ2, Венера-9, 天问一号), and common abbreviations.
- [ ] COSPAR / NSSDCA ID; JPL Horizons ID(s) (`tools/horizons_ids.json`); other trajectory sources (ESA/JAXA SPICE kernels, NASA SPDF).
- [ ] The mission-list entry (`data/catalog/missions.json`) links to the flight; its scope note is correct.
- [ ] **Agencies with roles, per craft** (e.g. BepiColombo: ESA builds and operates MPO; JAXA operates Mio; ESA launched both). Partner institutions, prime contractor.
- [ ] **Sub-craft** (landers, probes, rovers, cubesats, impactors): each with its own name, agency/role, separation date and fate (Huygens, Philae, Mio, MASCOT/MINERVA-II, LICIACube). The planned `craft[]` structure applies (docs/ux-plan.md §3.9).
- [ ] **Related missions** (`related[]`): follow-ups, predecessors, sister craft, missions whose results shaped this one's route or design (e.g. Hera follows DART; Pioneer 11's Saturn ring-plane crossing informed Voyager 2), each with a source.
- [ ] Category (`tools/flight_categories.py`).
- [ ] **Status** (operating / ended / lost) with a dated source (`tools/mission_status_data.py`). As of 2026-12-18 only 9 craft are listed as operating, and 66 of 118 flight files have neither a last contact nor an operating date (Juno, Lucy, Psyche and Voyager 1 among them, but also Venera 4 and Viking 1). Fix each one as it's audited.

## 2. Launch
- [ ] Launch date and **time UTC to the minute** (NSSDCA; Siddiqi cross-check). Minute precision is enough: the first waypoint corrects the path, so don't chase or flag the launch second (user, 2026-12-20). The pre-audit file uses an inferred time; flag it until replaced (plan D4).
- [ ] **Launch site and pad** (`data/catalog/launch_sites.json`; site case given, not assumed).
- [ ] Rocket: family, variant and upper stage, normalized (planned rockets catalog, phase 7); launch provider.
- [ ] Mass at launch (wet / dry), with propellant if published.
- [ ] **How it left Earth** (maintainer, 2026-12-27: a wait in orbit that nobody checked is a beginner's error). Find out from a source whether it went straight out or by way of a parking orbit (a circle around Earth, then another burn), how long it coasted, and when it was injected. Put it beside what the app shows: `tools/launch_report.py <flight>`. The engine's default is a 200 km parking orbit until the craft is at the right point to leave, which can be a whole turn that never happened. A coast that no source supports isn't accepted: file an engine request with the published times. If it went straight out, put the published end of the last burn in the flight file as `launch.directInjection` (`t`, `source`): the app then draws no parking orbit.
- [ ] Parking orbit altitude and inclination where published.

## 3. Trajectory and physics: when and where the craft is
**Source states**
- [ ] Horizons coverage: revision, kernels, tracked span ("fit to tracking through") vs predicted span; screen for frozen or zero rows and kernel seams (H1 found both for Parker). Record the ephemeris header and its date range as each fix's quality tier.
- [ ] Fixes stored with position **and velocity**, UTC and TDB, `tracked` / `predicted`, source ID (schema 2).
- [ ] **The record is checked before any use** (`tools/horizons_data_check.py`): jumps, planned stretches, and dated real events against it. An engine that was off while the record thrusts means a plan.
- [ ] **Planet table (maintainer, 2026-12-28):** every trajectory file has `madeWith` in `files.json`: the planet table it was made with, its axes, and its distance scale, read from the file's comments or measured (`tools/planet_tables.py measure`). Planets stay on DE440, today's best estimate; craft data on an older table is converted, never the planets. An unknown table passes only where the worst case is 10 km or less; any other is a question for the maintainer, then listed by name with its reason. `check_planet_tables.py` passes for the craft. After placement `check_handovers.py` finds no jump for it, and its lines are off that check's list.
  - **Without a trajectory file** (1960s Mariner, Venera, Mars, Zond; Pioneer 5, 7, and 9; Helios): record the same three for the published numbers. 1950 axes are about 0.7 degrees from 2000 axes, about 1.8 million km at Earth's distance from the Sun if missed.
- [ ] **Unknown forces before midway waypoints (maintainer, 2026-12-28):** where something moved the craft, account for it when and where it happened, as a step or a steady push, labeled "unknown force". Name a cause only with a source. A midway waypoint is for a miss no push explains. No push on or beside a position jump.
- [ ] **No path data (maintainer, 2026-12-25): calculate it from anchors** (`tools/anchor_path.py`), marked calculated and drawn dashed.
  - **Anchors** are where the craft met a body: the body's real position plus the published distance and time. Moons passed on the same flyby are anchors too. Each carries its margin and, where the side isn't published, says it is a best guess.
  - **Checks** are published facts that aren't anchors (distance from Earth or the Sun on a date, perihelion, aphelion). Gather them: two different paths can meet the same anchors, and these tell them apart. List how far the path misses each.
  - **Fitting a published fact (maintainer, 2026-12-26):** where data is limited, fill in what we can and be honest about it. A fact may shape the path if the input marks it `"fit": true` with its margin, which comes from how the figure was published (half its last digit; for a distance with no hour, half a day of its change too), never from what makes a path fit. Fit a published ion speed change first, by period where published; xenon only with a specific impulse for the same stretch; distances together with a total, not instead of it. Always hold some facts back: only those show how good the path is. The mission's text and record say which facts were fitted, what is assumed, and how far the path still misses.
  - **State the error to expect:** about 0.03% of the distance from the Sun for a coasting craft, a few percent for one with ion thrust (`docs/fit-reports/anchor-paths.md`).
- [ ] Without Horizons: the best available source. Agency SPICE kernels first, then published state vectors, then published elements (perihelion, aphelion, inclination, period, epoch) and events, recorded as source values. Calculated waypoints are marked as such.

**Whole-trajectory arc fit (W1, run per mission)** (docs/v2-port-plan.md "Waypoint policy"; waypoints are evidence, not truth)
- [ ] Dense Horizons samples (daily, cached in `sources/horizons/`; new files only).
- [ ] Fit coasting arcs with the n-body engine over windows of many samples, with a robust loss; grow each arc until it stops fitting within the §0 bounds.
- [ ] Classify each break:
  - **burn**: two arcs fit cleanly on either side of one time. Record time and Δv; match it to the mission's documented manoeuvres or flag it. Compare the total with the published Δv budget.
  - **missing physics**: a smooth residual that grows with time near a body. Note what's missing.
  - **anomalous point**: flagged for review, never corrected. Check Horizons' trajectory-file boundaries too.
- [ ] Waypoints come out of the fit: one per arc boundary, with the fitted state.
- [ ] `tools/check_horizons.py` stays as a quick screen; the arc fit is the real test.
- [ ] **Solar radiation pressure** (engine 0.16.0: particle `srp: {beta}` or `{cr, areaM2, massKg}`; Lucy pilot, user 2026-12-19): run the arc fit with and without `--srp`. If SRP changes the result (fewer arcs, smaller residuals, betas that hold steady between burns), record the flight as SRP-sensitive in its file: `forces.srp` with `matters: true`, the model, the fitted beta per arc, the evidence (arcs with and without), and the engine and tool stamp. Any later change to the engine's SRP model (shadow, attitude, a box-wing shape) means rechecking every flight that has `forces.srp.matters` (`tools/arc_fit.py --list-srp`).
- [ ] **Ion and other low-thrust craft:** record that the craft uses them and mark the thrusting spans from the residuals. Keep the current physics and waypoints for now. Deriving the thrust from Horizons data (no specs needed) comes later, as its own step.
- [ ] The predicted part is fitted coarsely and marked; the refit date is recorded.

**Event points: stored whether or not the physics is already close**
- [ ] Coast placement (`tools/pull_horizons.py --coast`, since 2026-12-22) finds every encounter itself, by mass, and stores the craft fix at closest approach only: the coast flies the rest, and the planet's mission waypoints cover the whole encounter. The sphere edges below are for display and for flights placed without coasts.
- [ ] At each encounter (flyby, gravity assist, arrival), store a craft fix **and** a precise fix of the body at:
  - where the body's gravity starts to matter (§0);
  - sphere-of-influence entry;
  - closest approach;
  - sphere-of-influence exit.
  
  The body gets its own precise fix at these times even when it is within its usual bound (Voyager 1 at Jupiter needs Jupiter exactly where it was).
- [ ] Moons passed during a planet flyby get the same fixes.
- [ ] **Between milestones** (maintainer, 2026-12-18): the event points anchor the path. In each stretch between them, test our physics against the dense Horizons samples and add waypoints only when and where needed to keep the simulator within the §0 bounds. These come out of the arc fit above (arc boundaries), not as spot fixes.

**Events** (each with a source)
- [ ] **Flybys / gravity assists:** time of closest approach (to the minute), distance (**say whether it's from the centre or altitude above the surface**), v∞ in/out (measured at the sphere-of-influence edges, not at closest approach), deflection, and the moons passed.
- [ ] **Course corrections and deep-space manoeuvres:** date, Δv, source.
- [ ] Orbit insertion, orbit changes (periapsis lowering, plane changes) and fitted orbit phases (`tools/check_orbit_phases.py`).
- [ ] **Landing / impact / entry:** time, site **coordinates** (lat/lon with source, where published), outcome. Rovers and landers: landing and end-of-mission events, a findings summary (§5), and a link to an external source for full details. Body maps with sites marked may come later.
- [ ] Perihelia and aphelia where they matter (Parker, Solar Orbiter, Helios).
- [ ] **End:** last contact (date and source), end type (planned end, lost, impact, deorbit, retired), and the "dead craft disappear" rule applied.
- [ ] Heliosphere crossings for the outer-system craft (termination shock, heliopause) with sources.

**Bodies the craft interacted with** (inclusion rule, docs/satellite-addition-spec.md §0, user 2026-12-16)
- [ ] List every body the craft (and each sub-craft) flew by, orbited, landed on, hit, used for a gravity assist or observed as a target (imaged or measured on purpose, at any distance), including the moons passed during a planet flyby and the moons of target asteroids (Dactyl, Dimorphos). Each one as a `timeline[].body` (or leg/craft-event body) entry with a source, so the "Mission bodies only" view option can read it from the data.
- [ ] Check each against the drawn bodies (`engine/bodies.js`: planets, moons, `SMALL_BODIES`). For each missing one, record its size, Horizons ID and the missions that interacted with it, then add it whatever its size. Engine/body changes go in the code PR, the fitted data in the data PR.
- [ ] Seed list to confirm (from memory, not yet checked against the data): Proteus, Larissa, Puck (Voyager 2); Mimas, Hyperion, Phoebe, Janus, Epimetheus and other small Saturn moons (Voyager, Cassini); Amalthea (Galileo); Nix, Hydra, Arrokoth (New Horizons); Dactyl (Galileo); Dimorphos as a drawn moon (DART, Hera); Juno's and JUICE's moon flybys.

**Small bodies: in the right place at the right time** (standard step; user 2026-12-19: "find dates where craft interact with bodies, then fill in the waypoints for the bodies so they are in the right place at the right time ... physics as much as possible")
- [ ] Every asteroid or comet in the flight's `timeline[]` gets small-body fixes around each interaction: `tools/fit_small_body_fixes.py <flight>` (staged with `--out staging/<flight>/small_body_fixes.json`, then `--write` into `data/bodies/small_body_fixes.json` in the data PR). It finds closest approach from Horizons, reads every archived Horizons response for that body first (`sources/horizons/**`), fetches only the missing times, places the fewest fixes that hold the bound, and checks the engine reproduces them.
- [ ] Between fixes the engine moves the body by physics (`engine/smallbodyfixes.js`: two-body arcs about the Sun from both neighbouring fixes, blended), never by straight-line interpolation. Its orbit line is drawn through the nearest fix.
- [ ] An orbit at an asteroid is one window over the whole stay (timeline `kind: "orbit"`), and the craft follows the asteroid (user, 2026-12-23): no orbit phases. The plan in `tools/pull_horizons.py` names it (`stays`, `arrive`), with capture and escape at the minute the track crosses the asteroid's escape speed. Landings, releases, and sightings between its start and end belong to it; the tool refuses an entry for the same body that reaches outside.
- [ ] Bound: 2% of the craft's distance from the body, at least 10 km, at most 1e-5 of the body's distance from the Sun; window ±60 days of closest approach. Past the window the body is shown over its `show` interval, the flight's previous event to its next (while the mission is heading to it), moved by the engine's n-body integration from the outer fixes; the tool checks that against Horizons daily and cuts the interval where it would pass 1e-5 r. Hidden beyond. The body's own mass and shape don't enter; its place in the solar system does. Record the drawn craft-to-body distance at each closest approach against Horizons in the audit record.
- [ ] **Planets: mission waypoints** (user, 2026-12-22). Every launch, flyby, arrival, and close pass gets Horizons waypoints for the planet, marked with the missions they serve so a refit never drops them: run `tools/planet_encounters.py <flight>` to list the meetings, then `tools/fit_planet_fixes.py --write` in the data commit (it reads the local archive). General waypoints are placed only where the gaps between need them. `tools/check_encounters.py` fails if a meeting has none, and flies Parker's and BepiColombo's flybys against Horizons; add the audited flight's flybys to its list.
- [ ] A moon's positions at interactions are still the moon fixes' job (`moon_fixes.json`); check them at each encounter the same way.

**Small bodies: model them only around the interaction** (maintainer, 2026-12-18)
- [ ] Don't raise a small body's sample rate everywhere to hold it in place (Nereid needed dense fixes after physics fixes failed). Instead, fix it densely inside a **window** around each craft interaction, at the rate that models the pass cleanly.
- [ ] Extend the window before and after only until the error passes the bound (§0), then stop: modelling past the bound is making things up.
- [ ] **Accuracy tier for body positions**, reusing the craft `calculated` idea:
  - `pinned`: inside a Horizons-fixed window;
  - `approximate`: outside one, and **always for future dates**.
- [ ] The body's file states its data span (the interaction windows). Optional: a small default file plus a larger one the user loads by hand, only if anyone needs it. Display of the tier is UI work for later; only the data flag now.

## 4. Instruments (payload): deferred to a later pass
- [ ] Every instrument: name, acronym, type (camera, spectrometer, magnetometer, radar, ...), what it measures, PI or institution, and the providing agency or country. NSSDCA experiment lists are the starting source.
- [ ] Per-instrument status over time (failed, switched off, extended mission).
- [ ] Sub-craft instruments listed under the sub-craft.

## 5. Narrative
**Problem (Lucy, 2026-12-18):** `significance` and `statusNote` each retell the mission, so they repeat each other and drift apart: one says eight bodies, the other seven; one calls Dinkinesh main-belt, the other near-Earth.

**Database version: one field per subject, and each fact in one field only.**

| Field | Holds |
|---|---|
| `summary` | what the mission is, in one or two sentences (also used by static pages, link previews and llms.txt) |
| `goals` | what it set out to do |
| `route` | how it gets there: launch loop, gravity assists, arrivals |
| `findings[]` | each dated and cited, tied to a body and phase, reported as a finding of its time; later revisions noted, not overwritten |
| `surprises[]` | what nobody expected (Dinkinesh's moon Selam), dated and cited |
| `modelNote` | short: how the simulator models it and what's simplified |

- [ ] Each field works on its own, but together they read as one story worth reading on. A field may refer to another's fact; it doesn't restate it. No field opens with another's opening sentences.
- [ ] Records and firsts, cited, in `findings[]` or `surprises[]`.
- [ ] **Every flyby the app highlights is in the story** (maintainer, 2026-12-30: "The story about the path through the system should mention anything they're clicking on, and a snippet of what interesting discoveries there"). That is each icon on the playhead and each diamond in a planet view (every leg with a `flybyAltKm`: Cassini has 170).
  - The body is named in the `story` section about that part of the path, with what was found there.
  - Each diamond has its own `timeline[]` entry: `body`, `kind: "flyby"`, `start` at closest approach, and a `label` with a short snippet of what that pass found. "Show in the story" opens this line. Without it, a tap ends at the whole stay ("At Jupiter").
  - A finding needs a source that was read, in `findings[]`. A pass with nothing published about it says what it was for. A pass still ahead says what is planned, never a result.
- [ ] Dated claims carry dates and sources; no stale "planned" or "estimated" left.
- [ ] **Findability:** natural synonyms where they read well (orbital mechanics / astrodynamics, flyby / gravity assist / swing-by, probe / orbiter / lander, the agency's full name and abbreviation, native-script names); no keyword stuffing (docs/ux-plan.md §3.11).
- [ ] `significance` and `statusNote` are removed (retired by the user, 2026-12-19): their old text goes under `history`, and both apps read `summary` + `goals` ("Why it matters") and `modelNote` ("Notes") in their place. `modelNote` is current: it names what the engine now models (SRP, small-body fixes) and what it doesn't.

**Story version: theatrical, for presentation.**
- [ ] One story per mission, with subheadings for its chapters (§6). It draws on the database fields, but it's written as a story, not stitched together from them.

## 6. Chapters (data layer only; the UI is changed later)
Today the v2 UI generates chapters itself (`v2/src/ui/chapters.js`), including a "Cruise -> X" chapter for every coast. v1 marked only gravity assists, which read more cleanly.
- [ ] Each flight gets an authored `chapters[]` list in its file. The app uses it to find the part of the `story` a tap belongs to (since 2026-12-30: the mission card shows the story). The playhead still makes its own list; the maintainer will switch that over later.
- [ ] **Is a chapter:** gravity assist, orbit insertion, landing / lander or probe release / impact / entry, Lagrange-point linger, observation of a body (keep or add).
- [ ] **Is not a chapter:** coasts, launch and mission end (already in the mission data). Detail inside a chapter goes in subheadings.
- [ ] Each chapter: title, start / end, the body, its findings (from §5), and its story subheading.

## 7. Images and media: existing images stay; new images in a later pass
- [ ] Every image: owner, terms (licence or usage policy), credit line, link to the full-quality original (`data/images/credits.json`, docs/CREDITS.md); `tools/audit_images.py` at 100%.
- [ ] Reuse not permitted → a text-only link, no copy stored.
- [ ] Small previews only (about 20–75 KB); gallery links use permanent URLs (e.g. an agency's mission image catalog).
- [ ] Captions state what, when and which instrument.

## 8. Provenance and reproducibility
- [ ] Schema 2 blocks present (`sources`, `fixes`, `calculated`, `frame`); `calculated` stamped with the engine version, tool commit, tolerances and force model.
- [ ] The definitive Horizons data is stored; how it was simplified for our engine is documented; `tools/reproduce.py <flight>` regenerates the calculated layer from it, so anyone can rebuild with a newer engine (plan D3).
- [ ] `docs/data-pulls.md` records the Horizons revision used.

## 9. Checks to run per flight
- The arc fit (§3) with the §0 bounds, with and without `--srp`; `tools/check_horizons.py` as a quick screen
- `tools/fit_small_body_fixes.py` for every asteroid or comet the craft met (§3)
- `tools/fit_horizons_path.py --report`
- `tools/check_orbit_phases.py` (orbiters)
- `tools/check_nssdca.py`, `tools/check_siddiqi.py`
- `tools/audit_images.py`
- `tools/refresh_check.py`
- `tools/check_v2_parity.py` and the v2 build, after the data PR

## 10. Process
- **Per mission:** a code PR first if tools or the engine need changes, then a data PR. Staged output (`staging/<flight>/`) moves into `data/` in the data PR once accepted.
- **Each flight gets an audit record** (`docs/audits/<key>.md`):
  - audit date and **the engine version the physics was checked against**, so a later physics fix triggers only a recheck of the affected missions, not a re-audit;
  - the sections done, and the sections deferred (instruments, solar radiation pressure, low thrust) with reasons;
  - sources consulted;
  - what changed;
  - what is still unverified, with reasons (e.g. "no published TCM list").
- **Unverifiable values:** keep them, mark them unverified with the reason, and say so in the power-user Data layer.
