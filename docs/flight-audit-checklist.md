# Flight audit checklist: what to verify for each flight

The plan for the **full audit** (maintainer, 2026-12-11): a deeper research pass over every flight covering instruments, findings, physics and waypoints, after which each flight file is complete and every value is sourced. **This file is the checklist, not the work.** It runs after v2 is running and the engine is stable (docs/v2-port-plan.md, Next steps).

Rules that apply throughout:
- Source values are never overwritten; replaced values go to history (data/README.md, schema 2).
- Engine and tool changes are committed before the data they produce, in separate commits and PRs.
- Every value has a source: cited in the flight file and in docs/CREDITS.md, as structured fields (authors, year, title, venue, DOI / ADS bibcode, URL, accessed date) rendered in AAS style (plan §9.5 F14).
- Borrowed material keeps its owner's terms. Images are small previews with credit and a link; a text-only link where reuse isn't permitted.
- Findings are reported as findings of their time (what was learned then, and when).

---

## 1. Identity and catalog
- [ ] Name, with every alternate name (`aka`): earlier names, native-script names (はやぶさ2, Венера-9, 天问一号), and common abbreviations.
- [ ] COSPAR / NSSDCA ID; JPL Horizons ID(s) (`tools/horizons_ids.json`); other trajectory sources (ESA/JAXA SPICE kernels, NASA SPDF).
- [ ] The mission-list entry (`data/catalog/missions.json`) links to the flight; its scope note is correct.
- [ ] **Agencies with roles, per craft** (e.g. BepiColombo: ESA builds and operates MPO; JAXA operates Mio; ESA launched both). Partner institutions, prime contractor.
- [ ] **Sub-craft** (landers, probes, rovers, cubesats, impactors): each with its own name, agency/role, separation date and fate (Huygens, Philae, Mio, MASCOT/MINERVA-II, LICIACube). The planned `craft[]` structure applies (docs/ux-plan.md §3.9).
- [ ] **Related missions** (`related[]`): follow-ups, predecessors, sister craft, missions whose results shaped this one's route or design (e.g. Hera follows DART; Pioneer 11's Saturn ring-plane crossing informed Voyager 2), each with a source.
- [ ] Category (`tools/flight_categories.py`); status (operating / ended / lost) with a dated source (`tools/mission_status_data.py`).

## 2. Launch
- [ ] Launch date and **time UTC to the second** (NSSDCA; Siddiqi cross-check). The pre-audit file uses an inferred time; flag it until replaced (plan D4).
- [ ] **Launch site and pad** (`data/catalog/launch_sites.json`; site case given, not assumed).
- [ ] Rocket: family, variant and upper stage, normalized (planned rockets catalog, phase 7); launch provider.
- [ ] Mass at launch (wet / dry), with propellant if published.
- [ ] Parking orbit (altitude, inclination) and departure-burn time where published; this replaces the launch model's defaults.

## 3. Trajectory and physics
**Source states**
- [ ] Horizons coverage: revision, kernels, tracked span ("fit to tracking through") vs predicted span; screen for frozen or zero rows and kernel seams (H1 found both for Parker).
- [ ] Fixes stored with position **and velocity**, UTC and TDB, `tracked` / `predicted`, source ID (schema 2).
- [ ] Without Horizons: the best available source. Agency SPICE kernels first, then published state vectors, then published elements (perihelion, aphelion, inclination, period, epoch) and events, recorded as source values. Calculated waypoints are marked as such.

**Fit and physics checks** (`tools/fit_horizons_path.py`, plan §7)
- [ ] Bounds met on tracked spans: position 1e-5·r, along-track timing 60 s, speed as tuned (§7.1); worst legs listed.
- [ ] A forward horizon for every fix; short horizons explained (burn, flyby, sunlight pressure).
- [ ] Implied speed changes at waypoints matched to documented manoeuvres, or flagged as artefacts. The total compared with the published delta-v budget.
- [ ] No multi-orbit patched legs left (H1: Parker's Venus legs); zero-revolution Lambert limits respected.
- [ ] The predicted part is fitted coarsely and marked; the refit date is recorded.

**Events** (each with a source; check 4)
- [ ] **Flybys / gravity assists:** time of closest approach (to the minute), distance (**say whether it's from the centre or altitude above the surface**), v∞ in/out, deflection, and the moons passed.
- [ ] **Course corrections and deep-space manoeuvres:** date, delta-v, source.
- [ ] Orbit insertion, orbit changes (periapsis lowering, plane changes) and fitted orbit phases (`tools/check_orbit_phases.py`).
- [ ] Landing / impact / entry: time, site (lat/lon), outcome.
- [ ] Perihelia and aphelia where they matter (Parker, Solar Orbiter, Helios).
- [ ] **End:** last contact (date and source), end type (planned end, lost, impact, deorbit, retired), and the "dead craft disappear" rule applied.
- [ ] Heliosphere crossings for the outer-system craft (termination shock, heliopause) with sources.

**Bodies the craft interacted with** (inclusion rule, docs/satellite-addition-spec.md §0, user 2026-12-16; moved into the audit 2026-12-16)
- [ ] List every body the craft (and each sub-craft) flew by, orbited, landed on, hit, used for a gravity assist or observed as a target (imaged or measured on purpose, at any distance), including the moons passed during a planet flyby and the moons of target asteroids (Dactyl, Dimorphos). Each one as a `timeline[].body` (or leg/craft-event body) entry with a source, so the "Mission bodies only" view option can read it from the data.
- [ ] Check each against the drawn bodies (`engine/bodies.js`: planets, moons, `SMALL_BODIES`). For each missing one record its size, Horizons ID and the missions that interacted with it, then add it whatever its size: elements first (`tools/fit_moon_elements.py` or SBDB), then fixes to its own bound as for the other drawn moons. Engine/body changes go in the batch's code PR, the fitted data in its data PR.
- [ ] Seed list to confirm (from memory, not yet checked against the data): Proteus, Larissa, Puck (Voyager 2); Mimas, Hyperion, Phoebe, Janus, Epimetheus and other small Saturn moons (Voyager, Cassini); Amalthea (Galileo); Nix, Hydra, Arrokoth (New Horizons); Dactyl (Galileo); Dimorphos as a drawn moon (DART, Hera); Juno's and JUICE's moon flybys.

## 4. Instruments (payload)
- [ ] Every instrument: name, acronym, type (camera, spectrometer, magnetometer, radar, ...), what it measures, PI or institution, and the providing agency or country. NSSDCA experiment lists are the starting source.
- [ ] Per-instrument status over time (failed, switched off, extended mission).
- [ ] Sub-craft instruments listed under the sub-craft.

## 5. Findings and discoveries
- [ ] Per body visited and per mission phase: key findings, each **dated and cited** (a peer-reviewed paper or the agency's release). Reported as findings of their time; later revisions are noted, not overwritten.
- [ ] Each finding tied to the instrument(s) that made it, and to an image where one exists and its terms allow.
- [ ] Records and firsts ("first image from another planet's surface"), cited.
- [ ] Each finding linked to its chapter (the chapter bar shows findings at the matching flyby or phase).

## 6. Text
- [ ] `significance` (why it matters) and `statusNote` (how it's modelled) are accurate and current; no stale "planned" or "estimated" left.
- [ ] Dated claims carry dates and sources.
- [ ] **Findability:** natural synonyms where they read well (orbital mechanics / astrodynamics, flyby / gravity assist / swing-by, probe / orbiter / lander, the agency's full name and abbreviation, native-script names); no keyword stuffing (docs/ux-plan.md §3.11).
- [ ] Short summary sentence first (used by static pages, link previews and llms.txt).

## 7. Images and media
- [ ] Every image: owner, terms (licence or usage policy), credit line, link to the full-quality original (`data/images/credits.json`, docs/CREDITS.md); `tools/audit_images.py` at 100%.
- [ ] Reuse not permitted → a text-only link, no copy stored.
- [ ] Small previews only (about 20–75 KB); gallery links use permanent URLs (e.g. an agency's mission image catalog).
- [ ] Captions state what, when and which instrument.

## 8. Timeline and chapters
- [ ] Timeline and milestones complete against the events in §3 (`tools/timeline_data.py`).
- [ ] Chapter captions are correct; flyby chapters open the right system view; the story text (when authored) agrees with the data.

## 9. Provenance and reproducibility
- [ ] Schema 2 blocks present (`sources`, `fixes`, `calculated`, `frame`); `calculated` stamped with the engine version, tool commit, tolerances and force model.
- [ ] `tools/reproduce.py <flight>` reproduces the calculated layer exactly (plan D3).
- [ ] `docs/data-pulls.md` records the Horizons revision used.

## 10. Checks to run per flight
- `tools/check_horizons.py` (with the §7.1 bounds, plan §7.6 item 8)
- `tools/fit_horizons_path.py --report`
- `tools/check_orbit_phases.py` (orbiters)
- `tools/check_nssdca.py`, `tools/check_siddiqi.py`
- `tools/audit_images.py`
- `tools/refresh_check.py`
- `tools/check_v2_parity.py` and the v2 build, after the data PR

## 11. Process
- **Order:** batches of 3–5 flights, worst first from the fit reports. Active missions take priority, since their predicted spans go stale.
- **Per batch:** a code PR first if any tool changes are needed, then a data PR.
- **Each flight gets an audit record** (in the flight file's `calculated` block or `docs/audits/<key>.md`):
  - audit date;
  - the sections done;
  - sources consulted;
  - what changed;
  - what is still unverified, with reasons (e.g. "no published TCM list").
- **Unverifiable values:** keep them, mark them unverified with the reason, and say so in the power-user Data layer.
