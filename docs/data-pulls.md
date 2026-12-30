# Data pulls

A log of every data pull: re-checking in-flight missions against JPL
Horizons and agency news, and scanning for new launches. Newest first.

Pulls are done by hand, not on a schedule. Once the last one is more than 10
days old, the board of the to-do folder (`tools/work.py board`) shows "Data
pull due"; `tools/refresh_check.py --due` says it too.

**How to do a pull:** follow `docs/project-transfer.md` §3.4. In short:

1. `tools/.venv/bin/python tools/refresh_check.py --out report.md` and
   work through the report.
2. Scan for new launches (Wikipedia's `List of spaceflight launches in
   <months> <year>` page, then agency pages).
3. Re-fit or extend anything that changed; verify with
   `check_horizons.py` / `check_orbit_phases.py`.
   Low priority, a quick look each pull: has a freely licensed image
   appeared for any link-only gallery tile (assets with `imagePage`, no
   `localImage`; currently Kamoʻoalewa from Tianwen-2)? Usually it comes
   through an open-access (CC BY) paper by the mission team. If so, add
   it with `tools/audit_images.py`'s `MANUAL`.
4. Record it:
   `tools/.venv/bin/python tools/refresh_check.py --update-baseline --log "what changed" --pr "#N"`.
   This adds a row below and resets the Horizons baseline.

**At every pull, also:**
- Recheck each `operatingAsOf` and the `ongoing` timeline bars; record a
  `lastContact` when a craft dies.
- Extend working craft whose paths end at Horizons' published trajectory
  (`tools/extend_path.py`), and the Mars orbiters' fitted orbits
  (`build_orbit_phases.py --append`) before they run out.
- Look for a trajectory of craft that have none in Horizons (Tianwen-2), and
  replace estimated arrivals once a trajectory reaches them (MMX).
- Refresh the mission list (`build_mission_list.py --refresh --report`) and
  review the report; rerun `check_nssdca.py` to see if missing records are back.

<!-- log:start -->
| Date | What changed | PR |
|---|---|---|
| 2026-12-30 | Mars orbiters (MRO, Mars Express, TGO, Hope) extended to 2027-03-01; Roman's L2 insertion as NASA gives it (2026-12-08); Tianwen-2's first sample (2026-12-05); Hera's survey phase; Europa Clipper, ESCAPADE, and Mars Odyssey revisions checked, no refit; no new in-scope launches | #176 |
| 2026-12-19 | Lucy audit: Horizons revision 2026-12-01 (fit through 2026-11-22), 120 fixes, mission text; small-body fixes for Lucy's 7 targets (new data/bodies/small_body_fixes.json) | #68 |
| 2026-12-10 | BepiColombo refit to as-flown Horizons orbit, MPO/Mio separation milestone (2026-12-09, ESA MPO / JAXA Mio; Mio not in Horizons); Mars Odyssey ended 2026-12-07 (NASA), path cut; Europa Clipper Earth flyby recorded as flown; Roman at L2 with first images released 2026-12-07 (NASA Roman gallery linked); no new in-scope launches | #49 |
| 2026-12-02 | Voyager 1 one light-day milestone (2026-11-18) and heliosphere path solid to 2026-12-02; Europa Clipper Earth flyby to Horizons 2026-12-01 revision (20:15 TDB, 3,228 km); Lucy, Europa Clipper, Juno revisions checked, no refit; no new in-scope launches | #47 |
| 2026-11-25 | Added refresh_check.py. Mars orbiters extended to 2027-01-15; Juno tour to 2028-09-01; Europa Clipper, Solar Orbiter and JUICE flyby numbers from Horizons; Roman and BepiColombo re-checked. No new launches. | #3 |
| 2026-11-17 | Full pass: Hera, ESCAPADE and MMX dates pinned from Horizons; placeholders recorded for MMX arrival, Roman L2, Clipper and JUICE Earth flybys, Solar Orbiter Venus flyby, BepiColombo insertion. | (pushed to main) |
<!-- log:end -->
