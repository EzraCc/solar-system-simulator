# To-do

Open work by area. The order to work in is in `docs/NOW.md` ("Next actions"). Move an item to `CHANGELOG.md`
when it ships. Plans for big items live in their own docs and are linked
from here.

## 0. Next: mission-by-mission audit (user, 2026-12-18)

Plan, scope and order: `docs/flight-audit-checklist.md`. Decisions: memory note `project_mission-audit-plan`.
- [x] **Pilot: Lucy**, run 2026-12-18/19: staged in `staging/lucy/`, record `docs/audits/lucy.md`, bounds `docs/fit-reports/audit-bounds.md`. **Waiting on the user's review** (decisions listed at the end of the record).
- [x] Lucy data PR (#70) (move `staging/lucy/lucy.json` into `data/flights/` and `staging/lucy/small_body_fixes.json` into `data/bodies/`, run `check_v2_parity.py` and the v2 build) once accepted.
- [x] Small-body fixes in the engine (0.16.0, `engine/smallbodyfixes.js`, `tools/fit_small_body_fixes.py`), 2026-12-19: Lucy's targets within 0.2 km of Horizons at every flyby (staged). Now a standard audit step (checklist §3).
- [x] Optional SRP term in the engine (0.16.0, particle `srp`), 2026-12-19: the arc fit uses it; Lucy records `forces.srp` with a recheck command (`arc_fit.py --list-srp`).
- [x] Small-body reach (2026-12-19): a fixed body is shown past its window only while the two-body coast stays within 1e-5 r (rule 0.85 √(2B/a_p), two numbers per window) and hidden beyond. Evidence: `tools/measure_small_body_reach.py`, `audit-bounds.md` §3.
- [x] N-body extension of small bodies in the browser (engine 0.17.0, 2026-12-19): shown from the flight's previous event to its next, checked daily against Horizons; fixes ride in the flight's path file.
- [x] v1: the same small-body fixes and n-body extension (#71) (v1 doesn't use engine/), on a v1 branch.
- [x] SRP model upgrades (engine 0.21.0, 2026-12-21, branch `engine/srp-plates`; user: "We want the physics to be solid so we don't have to redo them again later"): area by distance (`{byR}`, `{rPoly}`), flat plates with a tilt law, shadow; `tools/srp_fit.py` fits one law per craft; report `docs/fit-reports/srp-arrays.md`. Parker: 4.174 + 1.046 r m^2 (33 arcs vs 36 with the sphere); BepiColombo stack: 3.45 + 38.0 r m^2 with the derived mass (34.9 m^2 as one area).
  - [ ] Each audit records its law (Parker `rPoly`, BepiColombo stack `rPoly` with the derived mass history; STEREO-A, Psyche and Dawn keep the sphere in cruise) and reruns `srp_fit.py` from the committed tools for its data PR. Lucy (the one `--list-srp` flight in data/) keeps the sphere: no change.
  - [ ] Parker's momentum dumps (autonomous, inside 0.25 AU; Jones et al. 2017: about [1.5, 0, 9.6] mm/s each): the four Parker arcs that fail with any light law miss by up to ~1,000 km; model as kicks with the thrust tools.
  - [ ] BepiColombo MPO after 2026-09-03: one wing as a tilted plate, Mercury's shadow in the orbit phase (engine ready); Dawn at Vesta and Ceres: shadow.
- [ ] arc_fit.py: a cadence rule (evenly spaced breaks of similar size are missing physics, as STEREO-A's), and a burn-epoch search inside a broken arc.
- [ ] §0 left: Nereid window; Cassini cruise from the archived pulls (no re-poll of ended craft).
- [ ] Then the other active interplanetary craft (this covers the data pull for them), then ended craft with Horizons data, then backwards. Moon and Lagrange-point missions deferred. **Suspended for the audit (user, 2026-12-21):** craft that test a piece of physics go first whatever their status (ion thrust: Dawn, Deep Space 1, Psyche, Hayabusa2); restore the order after the audit.

### Near-term: local review pipeline (user, 2026-12-20; LOCAL ONLY until the user says otherwise)
- [ ] A URL parameter (for example `?review=<batch>`) that opens a numbered list of the views the user has to look at, each a saved permalink (pane, date, camera, flight), so the numbers match the numbered decision list in the conversation. Goal: close the gap between what the user sees in the app and the text in the terminal. Local only: don't push or open a PR until the user says so (CLAUDE.md: new prototype areas default to LOCAL ONLY). It doesn't change the address-bar rule (only pane choices write the URL); the review list is read from the parameter, not written to it.

### First batch: STEREO-A, Parker, BepiColombo (run 2026-12-19/20; staged, user decisions 2026-12-20)
Staged in `staging/{stereo_a,psp,bepicolombo}/`, each with `audit-record.md` (draft of `docs/audits/<key>.md`). Nothing in `data/` yet.
- [x] **Code PR (tools), before any data** (Sonnet; done 2026-12-20, branch `tools/first-batch`, awaiting review and merge; sub-items below say what was built and what stays for the data PRs):
  - `pull_horizons.py`: PLANS entries for `stereo_a`, `psp`, `bepicolombo` (prototypes in each `staging/<key>/scratch/`); Moon and Mercury in `horizons_fit.py` (`HZ_BODY`, `RADIUS_KM`, Mercury GM); `parse_header` kernels for -234; skip the gravity-assist marker for a pass that isn't one, but keep event points for any pass inside the 1% sphere (Parker's 2026-02-02 Venus pass, 1.51 million km, inside the ~1.69 million km sphere); map to the Horizons end with `predicted` fixes labelled projected. **Done:** plans for all three (Parker's has its own archive folder `pull_horizons_psp`, `"cache"` key); no marker for a pass outside the SOI (`soi_km`), event points kept; date-only kernel rows parsed (STEREO-A: 38 seams, so its pull now has 266 fixes, not 235); `predicted` stays the schema kind, the log and source note call it projected (no field renamed).
  - `event_points.py`: entries for the three; the Moon's spheres taken against Earth; Mercury; first-minimum detection; fix `window()` misaligning arrays when a window starts before the record (Parker assist 1). **Done** (events.json of Lucy, STEREO-A, BepiColombo and Parker's seven assists reproduce; first-minimum detection is an expected date as fifth tuple item; Parker also lists the 2026-02-02 and the 2032 passes).
  - `arc_fit.py`: fixed beta from `--srp-spec CR,A,M`; a mass history (`calculated` mass points from burns, each with epoch, dv, Isp source and dm; `known` when published); thrust-span reports; the cadence rule (STEREO-A unloads) with a list of known impulses; a screen for bad single-sample velocities; sub-daily samples near close flybys (Parker Venus 3 break). **Done:** `--srp-spec`, `--mass-history`, `--thrust-spans`, `--cadence`, `--impulses`, `--screen-velocity`, `--fine-around`, `--fine-events` (header of `tools/arc_fit.py`); fixed-spec runs reproduce the staged arcs for Parker, STEREO-A and BepiColombo. Not done: the cadence rule does not yet fit the unload delta-v (it reports the cadence and applies a given list); a mass history changes beta only at an arc's start, not inside an arc.
  - `check_v2_parity.py` and `build_v2_data.py`: `--flights-dir` so a staged file can be checked (**done**; with `build_v2_data.py --out SCRATCH`); drop the `stereo_a` and `bepicolombo` allowances when their data lands (**in the data PRs**).
  - `build_orbit_phases.py --out` (and read `--start`/`--stop` as UTC, or say TDB); `refresh_check.py` regex for Parker's "Fit to post-launch tracking data through". **Done** (also `--start`/`--stop` are now read as UTC).
  - `check_subcraft.py`: don't require a landing for every sub-craft (orbiters such as MPO and Mio have none). **Done.**
  - `sources/pdfs/CITATIONS.md` rows for the PDFs archived in the batch (Parker: Jones 2017, Vaquero 2023, NASA press kit; BepiColombo: ESA BR-335, Jehn 2011, Snyder 2010, JAXA MMO fact sheet; STEREO-A: the papers read and the 1,139 MOC weekly status reports in `sources/pdfs/stereo-moc-status/`), plus `tools/source_store.py --citations` for the new Horizons files. **Done** (the Airbus fact-sheet file is a bot-block page, flagged in its row).
- [ ] **Mio: a calculated track from the real separation state** (user, 2026-12-20, option b), labelled calculated. Checked against JAXA's planned orbit in ESA's SPICE archive: same orbit to 1-2 km in periapsis and apoapsis and 0.003° in the plane, but 1.55 h behind in timing; matched in phase, 14 km and 1.6 m/s apart (`staging/bepicolombo/audit-record.md`). Replace it with a flown trajectory if JAXA publishes one.
- [ ] **Engine and both apps: sub-craft orbit phases** (before BepiColombo's data PR): read `craft[].planetOrbit`, not only the flight-level block, so MPO keeps being drawn after the 2026-12-09 separation (staged: the stack ends there, MPO and Mio start from the same Horizons state).
- [x] **Engine: draw coasts with physics, not dense fixes** (done 2026-12-20: PR #80, engine 0.18.0, `lambert` legs with `model: "nbody"`; Parker 29 coasts replace 64 of 131 drift fixes, BepiColombo 13 replace 29 of 358 until thrust is modelled; demo in `staging/coast_legs/`) (user: "we want good physics rather than constant data polling"; Opus, own PR): a leg type that integrates an n-body arc with SRP between event fixes (BepiColombo ~30 arcs in place of most of 358 drift fixes; Parker's SRP drift is 3,660 km in 42 days near perihelion, now hidden by fixes). With it: SRP from a mass history and a time-varying area, and thermal re-radiation as an optional term (Parker's navigation team names it a dominant force).
- [ ] **Ion engines: thrust and mass loss** (user, 2026-12-20; BepiColombo first, then other low-thrust craft): thrust per span from the residuals, mass loss from thrust and a sourced Isp, mass feeding the SRP beta. Plan: `staging/bepicolombo/ion-thrust-plan.md`. Report: `docs/fit-reports/ion-thrust.md`.
  - [x] Engine 0.19.0 (branch `engine/ion-thrust`, 2026-12-21): `nbody.js` particle `thrust` (RTN or inertial spans, acceleration or force with mass from Isp, stops at every edge; checks 26-27); coast legs read `physical.thrust` rows (check 8); `check_schema2.py` checks the rows.
  - [x] `tools/thrust_fit.py`: thrust per day from Horizons (n-body + SRP, Newton-refined), flyby days and impulses left out, mass by the rocket equation, spans, `--validate`, `--physical`. BepiColombo staged: `staging/bepicolombo/thrust-fit.json`, `thrust-physical.json`.
  - [x] Thrust as physics (user, 2026-12-21): engine laws (thrust and steering polynomials over on-intervals) and kicks (checks 28-29, coast-leg check 9, schema); `tools/thrust_model.py` fits arcs and kicks per span (BepiColombo: 813 numbers vs 2,433, worst 0.10 of bound). Staged: `staging/bepicolombo/thrust-model.json`, `thrust-model-physical.json`.
  - [ ] Fix placement against the app's coast legs flying the model (with the `pull_horizons.py` item below): tools' count is 64 fixes.
  - [x] Mass history from the model (2026-12-21): xenon per arc exact, chemical kicks at 300 s (derived from Jehn 2011, spread 290-330 s), spans fitted at the model's own mass; BepiColombo 4,074 to 3,726 kg.
  - [ ] A source for the 2024-07-31 burn; the engine behind the short kicks (24.9 m/s).
  - [x] Psyche and Dawn (2026-12-21, user: "get Hall thrusters in the engine early"): power-limited law `powerN` in the engine and coast legs (checks 30, 10), `thrust_model.py --power --throttle-const --short-kick-isp`; report `docs/fit-reports/electric-thrust-psyche-dawn.md`. Open: Dawn after 2011-05 (Vesta and Ceres gravity), Psyche's array-power curve, Dawn's kicks' engine.
  - [ ] **Queued (user, 2026-12-21): the full audits of Psyche and Dawn, first in the next batch** (`docs/flight-audit-checklist.md`): only the thrust physics is done. Still to do: §1 identity, §2 launch, §5 narrative (database and story), §6 chapters, §8 provenance, §9 checks, and the rest of §3 (event points, Mars flybys, Dawn's Vesta and Ceres orbits, fix placement), then a data PR each.
  - [ ] Other low-thrust craft in the next audit batch: **Deep Space 1 and Hayabusa2** (active-first rule suspended for the audit; no daily data held for any yet); later Hayabusa, DART (a short NEXT-C test). Same tools, each with its own sourced Isp and thrust cap.
  - [x] SRP re-fit on the coasting arcs with the derived mass (2026-12-21, `tools/srp_fit.py`, staged `staging/srp_plates/bepi-law-*.json`): 34.9 m^2 at cr 1.3 (was 30.2; +16%), or the distance law 3.45 + 38.0 r m^2 (15 m^2 near Mercury's distance, 41.5 m^2 at 1 AU against ESA's 42 m^2 face-on). Rerun from committed tools in the data PR.
- [ ] **Provisional fixes, flagged and retested** (user, 2026-12-20): where a coast can't meet the bound, add a midway fix for now and flag it on the fix: `provisional: {reason, missKm, engine, retestWhen}` (e.g. "SRP model with Parker's solar panels"). First two: Parker 2020-07-19 to 2021-02-19 and 2026-06-08 to 2026-09-02 (sourced SRP, over 1e-5 r and 60 s). A tool `check_provisional_fixes.py [--flights-dir]` drops each flagged fix, integrates the joined coast with the current engine, compares to the held Horizons samples (no new pulls) and says "still needed" or "physics covers it now". **Re-examination policy (proposed):** run it over every audited flight at each engine minor version bump; a fix the physics now covers is removed in that flight's next data PR (old fix into `history`), so audited missions aren't re-audited by hand for physics updates.
- [ ] **`pull_horizons.py` places fixes against coast legs** (user, 2026-12-20: "lock down the physics and use the engine as much as possible, with event dates as anchors, and then added waypoints in between only when needed"): fixes at events (launch, flybys, burns, separations, arrival) as anchors; between them a physics coast; a midway fix only where the coast misses the bound, and then flagged provisional (item above). Needs #79 and #80 merged.
- [ ] **Mass changes at events, per craft** (user, 2026-12-20): #80 has a flight-level `physical.mass` history with steps (two points at one time), used for BepiColombo's module jettison; sub-craft have none yet. Add `craft[].physical` (mass, area, cr) starting at separation, and drop the parent's mass by the sub-craft's mass at the separation event (`known` when published, else `calculated` with how). Same for any orbiter that releases a lander or rover. Before BepiColombo's data PR (MPO, Mio).
- [ ] **v2: predicted paths drawn dotted** (user, 2026-12-20; after the engine coast-leg PR, which also touches `v2/src/render/draw.js`): three line styles, colour kept for the flight: solid = tracked (flown, fit to tracking), dashed = calculated (our physics, no data behind it, as now), dotted = predicted (the mission's planned trajectory past Horizons' fit-to-tracking date, kind `predicted`). The build carries each flight's tracked-through date; legs, helio paths and the hover glow split there. Dots need round caps and a gap clearly unlike the dash at phone widths; add a small key (three sample lines with words) and say "predicted (mission plan)" in the hover and info text, since line style alone isn't self-explaining. Parker's 2032-11-07 Venus pass stays, as a predicted event.
- [ ] **Rerun the three audits from the committed tools**, then one data PR per mission once accepted (user, 2026-12-20: finish the fixes first, then move staged to data) (CREDITS.md and `sources/pdfs/CITATIONS.md` entries in each). Parker: end 2033-01-01, predicted fixes labelled projected; the 2026-02-02 Venus pass with event points.
- [ ] **Plan the process for the remaining missions** so each audit runs the same way: one template run per mission (pull, arc fit with and without SRP, area form from sourced specs, event points, citations checked to tier, staged parity), the decisions it leaves for the user listed in one place, and batch size.
- [x] **Checklist wording** (PR #78) (`docs/flight-audit-checklist.md`): drop "time UTC to the second" (minute is enough, user 2026-12-20); add source tiers (navigation > primary > secondary) and "fix every citation in the audit itself; document what can't be verified".
- [ ] **Public register of errors in outside sources** (user, 2026-12-20; one page that emails refer to, instead of one email per finding): a draft is committed on the local, unpushed branch `docs/data-issues` (`docs/data-issues.md`, entries H1-H3: STEREO-A velocities and launch time, BepiColombo separation altitude; evidence CSV). Ask before pushing: the repo is public. The email in `contacts/stereo_a-horizons/email.md` links to it.
- [ ] **Outside contacts** (git-ignored `contacts/`, index in `contacts/README.md`): STEREO-A Horizons velocity glitches confirmed in the 2026-12-08 revision; email and CSV drafted in `contacts/stereo_a-horizons/`, **waiting on the user to send**. Wikipedia errors stay in `docs/wikipedia-errors.md`.

## 1. Data refresh: current missions now, then on a schedule

**Last full pass: 2026-11-25** (process: `docs/project-transfer.md` §3.4;
start with `tools/refresh_check.py`).

**Held, not to be spot-fixed (user, 2026-12-13): fix after the n-body engine and the W1 consistency checker (docs/v2-port-plan.md), which decide physics vs. waypoint vs. bad point:**
- [ ] STEREO-A: add Horizons waypoints with `tools/split_leg_horizons.py`, as was done for STEREO-B in PR #54. A routine pull won't move these legs (they're between fixed waypoints, and Horizons' STEREO data isn't revised), so they need waypoints added by hand. `check_horizons stereo_a` (2026-12-13):
  - leg 2 (Moon flyby 2006-12-15 to 2007-11-15): 0.046 AU max, about 6.9M km;
  - leg 20 (2023-06-19 to 2024-05-19): 0.073 AU;
  - leg 4 (2008-10 to 2009-09): 0.060 AU;
  - leg 3: 0.036 AU.
  Fix in v1 (own branch, PR), then rebuild v2 data.
- [ ] Sweep all flights with `check_horizons.py` for other legs over about 0.02 AU and give them the same treatment.

Done in the 2026-11-25 pass:
- [x] `tools/refresh_check.py`: read-only staleness report (Horizons
  revisions vs `tools/horizons_baseline.json`, dated placeholders,
  ongoing timeline entries). Baseline recorded.
- [x] New launches since 2026-11-17: none in scope (MMX, launched
  2026-10-19, is the latest and already in the catalog).
- [x] Europa Clipper Earth flyby: Horizons (revised 2026-11-20) gives
  2026-12-03 20:15 TDB at 3,228 km (2026-12-01 revision; was 3,231 km).
- [x] Solar Orbiter Venus flyby: Horizons gives 2026-12-24 22:59 UTC at
  945 km.
- [x] Roman: the newer Horizons trajectory still puts the innermost halo
  point on 2026-12-08.
- [x] JUICE 2029 Earth flyby: Horizons gives 2029-01-17 18:34 UTC at
  4,634 km (was a 2029-01-18 / ~5,000 km placeholder).
- [x] Juno: still operating (NASA APOD, 2026-11-22). Tour extended to
  2028-09-01, the end of JPL's reference trajectory.
- [x] Mars orbiters (Odyssey, MRO, Mars Express, TGO, Hope): fitted
  orbits extended from 2026-11-16 to 2027-01-15 with the new
  `build_orbit_phases.py --append`, so they show in the Mars view today.
- [x] BepiColombo: rechecked. Horizons' newer kernel (bc_mpo_fcp_00243)
  still carries the planned post-insertion orbits; status note updated
  with ESA's account of the short burn.

Still open:
- [x] **BepiColombo** refit 2026-12-10 to Horizons' as-flown trajectory
  (bc_mpo_fcp_00250): ~75-hour capture orbit, lowered to Mio's orbit,
  MPO/Mio separation 2026-12-09 (milestone), then MPO's predicted descent.
- [ ] **Mio has no track of its own:** Horizons publishes only MPO (-121).
  Add Mio as a sub-craft (v2 data model, `docs/ux-plan.md`) once Horizons
  or JAXA publishes its trajectory. MOSIF ejection 2026-12-16 (planned).
- [x] Europa Clipper Earth flyby (12-03) recorded as flown (2026-12-10).
- [x] Mars Odyssey: mission ended 2026-12-07 (NASA, 2026-12-08); path cut.
- [x] Roman at L2, first images 2026-12-07 (NASA gives no insertion date;
  modelled at 12-08). Gallery linked.
- [ ] **Record as-flown values:** Solar Orbiter Venus flyby (12-24), Hera arrival.
- [ ] **MMX Mars arrival 2027-08-31** is still an estimate (Horizons
  publishes MMX only through 2026-12-21).
- [ ] **Tianwen-2** has no Horizons ID yet (name search finds nothing).
- [ ] **Recurring pull, every 10 days or so.** No scheduler: pulls are
  done by hand and logged in `docs/data-pulls.md`; fetched responses go
  into `sources/horizons/` (fetch only for active and new craft). The block below is
  regenerated by `tools/refresh_check.py --todo` (CLAUDE.md asks for it
  at the start of each session) and shows a "data pull due" item once
  the last pull is more than 10 days old. Each pull: positions and
  status of in-flight missions, new launches, placeholders, end-of-
  mission events. Extend the Mars orbiters' fits again before 2027-01-15.
  At each pull, extend working craft whose paths end at Horizons' published
  trajectory (STEREO-A 2027-02-26, Hayabusa2 2027-02-19; PSP, OSIRIS-APEX
  2029-12) with `tools/extend_path.py`.

<!-- pulls:start -->
**Last data pull: 2026-12-19** (2 days ago; log: `docs/data-pulls.md`).
Next pull due after 2026-12-29.
<!-- pulls:end -->

## 2. Image attribution audit

Done 2026-11-25: all 130 gallery images verified, with creator and
licence under each tile (`tools/audit_images.py`, `docs/CREDITS.md`).

- [ ] When adding images, prefer the NASA Image and Video Library for
  NASA material and record the source in `MANUAL` (`nasa_id` or `file`).

## 3. Spacecraft instruments and data feeds (plan only)

What's on board each spacecraft, what it measures, what that tells us,
and where its public data lives, from raw data to analyzed products.
In the app: lightweight previews only, linking to the full-quality data.
**Plan: `docs/instruments-plan.md`.** Not started.

## 4. Rendering (textured-spheres branch)

- [ ] Real-browser check of the sphere renderer on a GPU (testing so far
  was headless Chrome with software WebGL), then merge to `main` when
  told to push.
- [ ] Maps for Ceres and Vesta (Dawn), Triton, and Uranus' major moons
  (Voyager 2, partial coverage).
- [ ] Saturn ring texture: a radial brightness profile from Cassini in
  place of four flat bands.
- [ ] Optional: a Venus radar-surface toggle. Venus is drawn as its
  featureless cloud deck by design.

## 5. Catalog and views

- Bodies missions interacted with but we don't draw: **moved into the full
  mission audit** (user, 2026-12-16), which goes mission by mission and
  makes sure every body each craft interacted with is drawn
  (`docs/flight-audit-checklist.md` §3 "Bodies the craft interacted with";
  rule in `docs/satellite-addition-spec.md` §0).
- [ ] **View options: bodies shown** (docs/ux-plan.md §3.1 "Bodies shown",
  user 2026-12-16): toggles per kind (planets, dwarf planets, moons,
  asteroids, comets, ...) with a minimum-diameter slider and number field,
  adapting between the Sol view and planet views; a **"Mission bodies
  only"** toggle (only bodies the selected mission(s) interacted with,
  with a one-line explanation). Hiding a body changes the display only:
  the physics keeps using every body.
- [ ] **Phone cost of computing hidden bodies** (test later, user
  2026-12-16): measure at 4x CPU throttling and on a real phone what it
  costs to keep every body's position current when many are hidden. If it
  is too much, give hidden bodies a simplified model (e.g. the analytic
  ellipse without fixes, or updates only when the date jumps), while
  anything the physics or a shown path depends on keeps full accuracy.

- [ ] **Mission list, all years: built 2026-11-28** (`docs/mission-list.md`,
  `data/catalog/missions.json`, page `sources.html`). Scope: everything that
  left Earth orbit or tried to, including the Moon and the Sun–Earth and
  Earth–Moon Lagrange points; Earth orbit is out. 248 in scope, 117 mapped
  (2026-11-29: Ranger 3 in; Explorer 33 and Chimera-1 out; 2026-12-11:
  Kepler, Spitzer, MarCO-A/B added). Still to map,
  with data and effort per mission in `docs/missing-flights.md`:
  - [ ] 9 solar-orbit craft, drawable now (Kepler, Spitzer, MarCO-A/B done
    2026-12-11): BioSentinel, Lunar Flashlight (Horizons); IKAROS, PROCYON, Shin'en 2,
    DESPATCH, Luna 1, Pioneer 4, Ranger 3 (calculated). Plus LICIACube
    (listed under DART; Horizons -210).
  - [ ] 15 Sun–Earth L1/L2 missions (SOHO, ACE, Wind, Webb, Gaia, ...):
    list entries now; full display needs the Earth–Moon system view.
  - [ ] 100 lunar missions: need the Earth–Moon system view (deferred).
  - 7 lost before leaving Earth's neighbourhood (CONTOUR, NEA Scout, ...):
    nothing to draw; mission list only.
  - [ ] Dates and details: audit later.
  - [ ] Refresh the list (`build_mission_list.py --refresh --report`) at
    each data pull and review the report.
- [ ] **Pre-1988 flights:** all 55 that reached interplanetary space are
  in (finished 2026-11-27).
  - Dates checked 2026-11-27. NSSDCA (`tools/check_nssdca.py`) served
    5 records (Viking 1/2, Pioneer Venus 1/2, ISEE-3), all matching. Its
    catalog no longer has the other 17 (Helios, Venera 9–16, Vega,
    Sakigake, Giotto, Suisei; even its own search finds no Giotto), so
    those were checked against Siddiqi's *Beyond Earth*
    (`tools/check_siddiqi.py`). Fixed: Helios 1/2 launch times, Giotto's
    Grigg–Skjellerup time. At each data pull, rerun `check_nssdca.py` to
    see whether the missing records are back.
  - [ ] **Venera 16 orbit insertion:** 1983-10-11 (PDS/NSSDCA text, with a
    copy error) or 1983-10-14 06:22 UT (Siddiqi). Needs a primary source
    (Lavochkin, IKI).
  - Halley's Comet is added with the 1985 chunk.
- [ ] **Beyond Pluto and grand tours:** plan in `docs/outer-missions-plan.md`.
  - [x] Heliosphere zoom layer above the Sol view; craft past Pluto's
    orbit hand over to it. Done 2026-11-27 (outer-missions plan §1): enter
    by zooming out past the Solar System view, the "Heliosphere view"
    button, or `?system=Heliosphere`.
  - [x] Uranus and Neptune planet views (Voyager 2). Done 2026-11-27:
    moons refitted to Horizons (Miranda fitted for the 1986 encounter, so it
    drifts ~13,000 km by 2030), narrow rings, Nereid added. Still plain
    colour spheres (no Uranus/Neptune maps; see §4).
  - [x] Voyager 1/2 and Pioneer 10/11: every flyby, with planet-view tours.
    Done 2026-11-27: Voyager 1 and 2 (Jupiter, Saturn, Uranus, Neptune
    tours), Pioneer 10 (Jupiter) and Pioneer 11 (Jupiter, Saturn), with every
    passed moon listed (tools/moon_passes.py). Paths stop at 1.1 x Pluto's
    aphelion (54.514 AU): Voyager 1 on 1994-01-06, Voyager 2 on 1998-04-09,
    Pioneer 10 on 1992-06-07, Pioneer 11 on 2000-01-07 (dashed after its
    last contact, 1995-09-30).
  - [x] The heliosphere layer resumes the Voyagers and Pioneers past the
    cutoff (`heliospherePath`, Horizons, to 2050), with the four termination
    shock and heliopause crossings. Solid to the last tracking (Voyagers:
    2026-11-27, still in contact; Pioneer 10: last signal 2003-01-22;
    Pioneer 11: all dashed, contact ended before the cutoff).
  - [x] New Horizons: Sol-view path past Arrokoth to 54.514 AU
    (2022-11-06), heliosphere path from there (done 2026-11-28).
  - [ ] Per-flyby image galleries, with discoveries as understood at
    the time.
  - [ ] A "coast" leg for craft that continue after their encounter
    (Venera buses, the Voyagers), drawn dashed when it's an estimate.
  - [ ] ISEE-3/ICE (L1 pause, lunar flybys, comets) and Helios 1/2
    (SPDF trajectory data).
- [ ] **Earth system view.** Deferred because of the Lagrange-point
  missions. Now needed: since 2026-11-28 the Solar System view hides craft
  while they're bound to a body (maintainer: "All missions around a
  planet/body should disappear in the solar view... That is the same for
  Earth and Lagrange missions."), so Earth parking orbits, lunar phasing
  loops and L1/L2 stays (ISEE-3, Genesis, Aditya-L1, Roman, Chang'e 2,
  ESCAPADE, STEREO's first weeks) show in no view until this exists.
  `drawMultiLegArcs(key, { includeBoundStays: true })` still draws loiters
  and held stays for it to reuse. The same goes for stays at small bodies
  with no system view (Dawn at Vesta).
- [x] **Missions run until last contact** (2026-11-28,
  `tools/mission_status_data.py`): 32 ended craft got their real last
  contact (Pioneer 6 to 2000, Ulysses to 2009, Sakigake's beacon to 1999,
  ...), mostly from Siddiqi; 10 craft still working got `operatingAsOf`
  with a source (New Horizons, Parker Solar Probe, STEREO-A, Aditya-L1,
  Hayabusa2, OSIRIS-APEX, Hera, Tianwen-2, Roman, Mars Odyssey).
  - [ ] At each data pull, recheck every `operatingAsOf` and the
    `ongoing` timeline bars; record a `lastContact` when a craft dies.
    Watch: Mars Odyssey (late Nov 2026: second reaction wheel stopped,
    1-2 months of thruster fuel), Perseverance (UHF radio fault, science
    paused), New Horizons (instrument funding), Parker Solar Probe
    (extension under review).
  - [x] Tracks drawn to last contact (2026-11-28, `tools/extend_path.py`):
    30 craft, solid from Horizons, dashed where calculated.
  - [ ] Venera 13 and 14 buses: their paths still stop at Venus (worked to
    April 1983). Not in Horizons; NSSDCA's records for Venera 9-16 are gone
    from its live catalog; Siddiqi gives only the flyby range (36,000 km).
    Wikipedia's uncited infobox orbits (0.70/0.71 x 0.99 AU) match our
    Earth-to-Venus cruise arc (0.708 x 0.994 AU), so they likely describe
    the cruise, not the bus after the flyby, and aren't used. Leads: the
    archived NSSDCA trajectory pages (Wayback snapshots of
    displayTrajectory.action?id=1981-106A / 1981-110A, 2025), IKI or
    Lavochkin publications, Ulivi & Harland, *Robotic Exploration of the
    Solar System* Part I, p. 289 (bus burns 1982-06-10 and 1982-11-14).
  - [x] Silences (2026-11-28): `silentPeriods` in `tools/mission_status_data.py`.
    Unplanned ones dashed (STEREO-B 2014-2016, Voyager 2 July-Aug 2023,
    Mariner 5 1967-1968, Hayabusa 2005-2006, Nozomi 2002), planned ones solid
    (Mariner 4 1965-1967, ISEE-3 1997-2014).
  - [x] Working craft past their published trajectory continue on their
    last orbit, dashed, until marked finished (`coastAfterPath`: STEREO-A,
    Hayabusa2, PSP, OSIRIS-APEX). Hayabusa2's 2027-2028 Earth swing-bys
    aren't in it; replace with Horizons when it publishes them.
  - [ ] Sakigake after 1992 and ISEE-3 1986-2014 are rough (the fits miss
    their dated checks by 18-32 million km and 1-2 km/s).
- [ ] **Hayabusa's and Nozomi's resonant Earth-to-Earth legs solve onto
  Earth's own orbit** (Hayabusa legs 0-1, 2003-05-09 to 2004-05-19; Nozomi
  leg 19, 2002-12-21 to 2003-06-19): each leg's endpoints are at Earth, so
  the zero-revolution Lambert arc is Earth's orbit and the craft is drawn
  sitting on Earth for months. They need Horizons waypoints
  (`split_leg_horizons.py`). Found 2026-11-28.
- [ ] **System view polish:**
  - Mars' spacecraft labels crowd each other.
  - The velocity dashboard doesn't support planetocentric legs.
  - JUICE needs a Ganymede orbit phase.
- [ ] **Unmodelled close passes that bend trajectories.** A pass near a
  massive body (Jupiter, Earth, the Moon...) changes a craft's path even
  when it isn't a planned gravity assist. The app only models the flybys
  written in as `gravity_assist` legs; everywhere else it draws two-body
  arcs between waypoints, so paths drift after such a pass. Most at risk:
  orbits built from published elements and propagated for years
  (Pioneer 6–9, Helios 1's projected years, Zond 3), date-to-date arcs, and
  projections after contact ended. Plan (maintainer, 2026-11-27):
  1. Map where these passes happen: scan each flight's path (Horizons
     where it exists, our drawn path otherwise) for close approaches to
     planets and large moons, and estimate how much each one changes the
     path (e.g. inside the body's sphere of influence, or a velocity change
     above a threshold).
  2. Split paths at those points: two-body arcs where the physics holds,
     and a change-of-path point (a flyby node or a waypoint) at each pass.
  3. Re-check against Horizons with `tools/check_horizons.py`, and dash
     whatever stays calculated.
- [x] **Dead craft end at last contact** (maintainer, 2026-11-27; rule in
  `docs/outer-missions-plan.md` §3a). Reviewed all flights 2026-11-27: paths
  cut at last contact for Venera 1, Mars 1, Zond 1, Zond 2, Venera 3, Phobos 1,
  Mariner 3, Helios 2, Pioneer 11 and Pioneer 10 (heliosphere path);
  `lastContact` recorded for those and for Pioneer 5, Mars Observer, Mars
  Climate Orbiter, Mars Polar Lander and Phobos 2, whose paths already ended
  there. Open: `lastContact` for the remaining dead craft whose paths end
  before contact did (no effect on the map, but it frees their colours at the
  right date), and Venera 2's last session before its flyby (unsourced).
- [x] **Near-Earth craft listed apart** (2026-11-29): "Lagrange points" and
  "Near Earth's orbit" legend sections, hidden from the map unless switched
  on (`tools/flight_categories.py`). New Kepler/Spitzer flights go in
  near-earth, the L1/L2 missions in lagrange.
- [ ] **Flight list: search, filtering and ordering.** At 78 flights and
  growing, the left-hand list needs a search box and filters (agency,
  destination, decade, status) plus other orderings. Alphabetical stays
  the default (maintainer, 2026-11-27).
  Planned for v2 (Missions tab: search + filter chips; `docs/ux-plan.md` §3.5).
- [ ] **`#bottom-right-controls`:** this wrapper blocks canvas clicks
  behind it.

## 5a. v2: mobile-first rebuild (in progress)

Separate app in `v2/`; v1 stays untouched. Personas, feature mapping,
design, data tiers and phases: **`docs/ux-plan.md`**; status and next
steps: `docs/v2-port-plan.md`, `docs/NOW.md`. Live at `/v2/` since
2026-12-16 (PRs #56, #57; `v2/*` branches now push and merge by PR).
- [ ] **Phone test of the live v2** (user), with the textured-spheres GPU check, after the physics and speed-up work (order: `docs/NOW.md`); then fix what it finds.
- [ ] **Tabled 2026-12-18 (user: UI, display later; phone speed fine for now):**
  - Shading bug (user, phone, 12-17): in the Solar System view Jupiter and Saturn show the side away from the Sun lit. Not reproduced headless from the default camera (pre- and post-#64 identical; there they are 2D discs, `drawBody`, ~14 px < `SPHERE_MIN_PX` 16, so not the sprite cache). Likely cause: `drawBody` takes only the Sun's on-screen direction and ignores whether the Sun is behind the planet (rz), so a tilted camera seeing the night side still shows a lit half. Next: the user shares a permalink (Display menu > Share this view, PR #65) of a broken view; fix by a phase-correct 2D disc (crescent/gibbous) or by WebGL spheres for planets in that view (cheap now with the sprite cache).
  - Drawing speed-ups part 2: the Solar System view's path strokes (`strokeWorld`, 7.5 ms a frame at 4x CPU; drop sub-pixel points, no per-point arrays). Profile with `tools/profile_v2_frames.py`.
  - Real-GPU/phone measure of the sphere sprite cache (#64).
- [x] Phase 0: plan doc (2026-12-10).
- [ ] Phase 1: ported physics core + `tools/build_v2_data.py` (data tiers).
- [ ] Phases 2–8: shell, mission mode, story, browse, learn,
  rockets/agencies, onboarding.
- [ ] **Physics education layer** (user, 2026-12-17): walk a student new
  to astrophysics through our physics engine, one term at a time.
  - **Path:** start with gravity between two point masses (mass and
    distance only), then add terms and concepts one by one, each adding
    accuracy: the n-body pull of other bodies, a planet's shape (J2 and
    the other zonal harmonics Jn, then the rotating tesseral field, e.g.
    Mars's for Phobos), the pole and its motion, tides and tidal lag,
    relativity (1PN / EIH), rings and small bodies. The engine's own
    check results (docs/fit-reports/nbody*.md) show how much each term
    buys, e.g. Phobos 623 km -> 2.9 km over 60 days with Mars's field.
  - **"Unbox" the notation:** maths is usually written book-style, dense
    with symbols. Each symbol and concept in an equation can be opened
    in place when the learner needs it (what J2 is, why there's an R/r
    factor, what the Legendre polynomial does), with animations (a
    flattened planet tilting a moon's orbit; the node swinging round).
  - **First look, then build:** survey what already exists (interactive
    equation explainers, explorable explanations, existing astrodynamics
    teaching tools) before building our own; build only if nothing fits.
  - **Flexible:** our physics is the baseline and first content, but the
    format should carry other maths too (not tied to orbital mechanics).
  - Relates to the Learn tab's 8 lessons (docs/ux-plan.md §3.6).

## 5b. Sources

- Local archives (git-ignored, 2026-12-16): raw Horizons responses in
  `sources/horizons/`, PDFs in `sources/pdfs/`, each with a tracked
  `CITATIONS.md` (citation, URL, date accessed). Add a row when saving a
  PDF; run `tools/source_store.py --citations` after a Horizons fetch.
  Horizons is fetched only for active and new craft, adding files only.

- [ ] **Wikipedia errors to report** (`docs/wikipedia-errors.md`): four
  found 2026-12-02 (Europa Clipper flyby time, ISEE-3's COSPAR ID, Luna 11's
  launch date, Venera 14's flyby distance), with evidence, the edits that
  introduced them and drafted messages. Not sent yet. Before sending the
  Luna 11 note, check what Siddiqi's 2002 *Deep Space Chronicle* says.
- How conflicting sources are settled, and the register of decisions:
  `docs/source-conflicts.md`. Add to it whenever sources disagree.
- [ ] **How NASA's Eyes on the Solar System gets its positions** (user,
  2026-12-17): does it read JPL ephemerides (Horizons / SPICE kernels,
  pre-built position tables) or run a physics engine of its own? Look at
  its published docs and what it downloads (data files, kernel names,
  update cadence), and compare with our split (Horizons-fitted fixes for
  drawing, the n-body core checked against Horizons). Note anything worth
  borrowing (data tiers, how it handles craft without published tracks).

## 6. Story view (plan only)

First piece planned in v2 as mission chapters + flyby narrative, Voyager 1
first (`docs/ux-plan.md` §3.3).

The app reads like an encyclopedia of facts so far. Keep that, and add a
**story view**: what would this look like with a master storyteller
guiding someone who doesn't know much about space, and getting them
excited? Facts alone don't do that.
- Narrated journeys: a mission or discovery told as a story, with the
  camera, clock and panels driven by the narrative.
- Audio narration comes later (audio files); write for the ear from the
  start.
- Needs its own plan doc before any build: audience, tone, structure of
  a story, and how it drives the existing views.
