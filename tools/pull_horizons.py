#!/usr/bin/env python3
"""Schema-2 writer (work package H2', docs/v2-port-plan.md §7.6 and §8):
pull JPL Horizons states on UTC, place error-driven fixes under the §7.1
bounds, and write them into a flight file as a source layer (`sources`,
`fixes`), legs built on them (fixedPos -> fixedPos Lambert arcs, each end
naming its fix), and a derived layer (`calculated`). Spec: data/README.md.

## Parts (per flight, see PLANS below)

    cruise        heliocentric span (Sun-centred fixes, AU and AU/day):
                  the legs between --from and --to are replaced
    tour-measure  measure existing planet-centred legs against Horizons
                  (report only; never writes)
    subcraft      a released craft's own Horizons trajectory (e.g. Huygens):
                  fixes only, no legs (drawing a sub-craft track is not
                  supported by the apps yet)

## How fixes are placed (§7.1, §7.2)

1. Truth: for a craft whose record has been checked (data/horizons-check/),
   the mission's own files with the flagged steps left out
   (tools/clean_record.py); otherwise Horizons vectors. TIME_TYPE=UT, 6-hourly, hourly inside a
   planet's zone, 10-minute within a day of closest approach and around
   detected burns, 2-minute within hours of a close approach and launch.
2. Burns: the residual of two-body propagation between consecutive states
   (fit_horizons_path.detect_burns); impulsive steps over --burn-anchor-ms
   are bracketed by fixes (`why: burn`).
3. Anchors: path ends, kernel seams, planet-zone edges and closest
   approaches, burn brackets.
4. Seed by forward horizon (next fix no later than the time two-body from
   the true state at the previous fix breaks a bound), refine any arc over
   a bound at its worst sample, thin fixes whose merged arc stays inside.
5. Verify with the engine itself (headless, the call the apps draw with),
   add fixes where an engine leg still breaks a bound, and record per-leg
   errors in `calculated.legs`.

The speed bound is relaxed inside planet zones, around burns and at launch
(where the velocity turns faster than any sparse fix chain can follow); the
position and timing bounds apply everywhere.

## A mission's own plan (--plan FILE)

The plan is one entry of PLANS as JSON: {"target": "-130", "sourceNote": "...", "cruise": {...}}. A new mission brings its
own, so it needs no change here. Beside what PLANS shows, `cruise` takes:

    "predicted": [["2009-01-26T04:20Z", "2009-12-04T06:00Z"], ...]   the record is a plan there, though in the past
    "breaks": [{"t": "2009-12-04T06:00Z", "why": "..."}, ...]        the record jumps there: a fix either side, and between
                                                                     them no burn, no coast, and no leg at all

A break is looked for in the record itself, within an hour of its date (headers give dates in TDB): the step two-body
motion misses by most. None there stops the run. The end of a predicted stretch at a break is the break. The jumps the
data check flagged are used as ever, in the plan or not. Without `launch` the plan starts in mid-flight: no launch leg.
A checked craft with no public file is read from the Horizons rows we hold (clean_record.HeldPull).

## Coast placement (--coast, --physical FILE)

Fixes at events only (launch, ends, kernel seams, flyby zones and their
closest approaches, event points, burns that aren't kicks) and the engine's
n-body coast legs between them (engine 0.18.0+: planets, 1PN, the flight's
light law, thrust and mass from `--physical`). A coast that misses the position
or timing bound gets a midway fix at its worst sample, `why: provisional`
(dropped again at the end of the run if the other fixes leave it unneeded),
listed in `calculated.provisional` with its miss and the engine version, so
tools/check_provisional_fixes.py can drop it once the physics covers it.
The launch window and bracketed burns keep two-body fix chains.
A coast over the bound that crosses a position jump of the record breaks there
(a fix either side, `why: seam`) before any midway fix is tried.

Unknown forces before midway fixes (--no-forces for the old placement; user, 2026-12-28): each run of
midway fixes is tested for a push that explains the miss (tools/unknown_force.py: what is tried, and when it
counts). One that does is flown, labelled "unknown force", and its fixes go; the push, its ranges, and its evidence are in
calculated.unknownForces. Where none does the fix stays, with the reason in calculated.provisional ("noForce").

Encounters are found from the track (--encounters auto, the default with
--coast): every closest approach to a planet within the distance where 1,000 km
of error in the planet's position would push the craft by 1e-9 m/s^2 (by mass:
planet_encounters.closest_passes), and to the Moon within its sphere of
influence. Each closest approach is a fix and the coasts fly through the
rest; the burn detector skips the 1.5 days either side of a flyby, and an arrival from the
planet's 1% sphere on (it knows the Sun's pull only). The data check's burns are fitted there too, up to 1.5 days
before the record's end (JUICE, 2030-06-24: 13 months before Jupiter). A pass
inside the sphere of influence, not in orbit about the body, gets the
gravity_assist marker. The plan's hand-typed zones, passes, and sphere edges
are used with --encounters typed, and without --coast.

Burns as kicks (default with --coast; --no-kicks for the old brackets; user
2026-12-21, "model burns as physics"): every burn (the detector's impulsive
steps, the plan's published manoeuvres `burnsAt`, the entries of
--kick-list, an operator's dated list such as STEREO-A's MOC dump list, cited
by its source id with --kick-list-source; --sources brings in an audited
flight's sources[]) is
fitted as an instantaneous delta-v against the engine's own coast
(tools/coast_kicks.py: time from the list or the residuals, dv by least
squares on the Horizons positions either side) and written to
physical.thrust.kicks with its provenance (kind, timeFrom, name/src or list
number, fitKm) and physical.thrust.kickFit (tool, commit, engine, Horizons
source). A burn needs no fixes when its kick fits within max(--kick-tol-km,
--kick-tol of the bound) and the coast legs across it pass the engine pass;
otherwise it keeps a fix either side (a coast over the bound gives back the
kick in it whose fit left the largest miss, if at least --kick-demote of the
bound). A step the engine's coast explains (fitted under --kick-min-ms) is
no burn: no kick, no fixes. Kernel seams are not burns (the detector marks
steps within 6 h of one). Burns already in physical.thrust (another tool's
kicks or arcs, e.g. tools/thrust_model.py for BepiColombo's ion arcs) are
left to it. --kick-isp adds the mass step at each kick to physical.mass.

## Writing

    tools/.venv/bin/python tools/pull_horizons.py cassini --part cruise --report
    tools/.venv/bin/python tools/pull_horizons.py cassini --part cruise --write
    tools/.venv/bin/python tools/pull_horizons.py cassini --part subcraft --write
    tools/.venv/bin/python tools/pull_horizons.py cassini --part tour-measure

--write refuses to run when engine/ or tools/ has uncommitted changes, and
records the HEAD commit in calculated.tool (data/README.md: code first,
then data, in separate commits). --draft FILE writes a trial copy from uncommitted code: its stamp ends in -dirty,
which tools/check_schema2.py refuses, so it can't pass for data.

## Incremental pulls (D2)

Fixes are matched to existing ones by source target and time. When a fix
already exists, its old pos/vel/source/kind move into `history` (newest
first, with the date replaced) and the new values take their place; old
fixes this run did not place again are kept as they are and spot-checked
(--spot-check N) against the new pull: a tracked fix that moved more than 1 km
is reported as needing a full audit. A known fix keeps its id, a new one gets a
free id, and the legs follow. A first pull (no
existing fixes) just writes.
"""

import argparse
import datetime as dt
import json
import math
import os
import re
import sys

import numpy as np

import fit_horizons_path as h1
import horizons_fit as hf
import clean_record as cr
import planet_encounters as pe
import unknown_force as uf
from source_store import horizons_dir

ROOT = hf.ROOT
UTC = dt.timezone.utc
CAND_DIR = os.path.join(hf.HERE, ".cache", "candidate")

# Per-flight plans. Times are UTC. Every value that is a published fact
# (launch time) carries its source id; the flight file's `sources` list
# resolves it.
PLANS = {
    "cassini": {
        "target": "-82",
        # The -82 header has no fit-to-tracking line: the mission ended in
        # 2017 and the record is the navigation team's post-mission
        # reconstruction, so every fix is "tracked" (see the source note).
        "sourceNote": ("No fit-to-tracking line in the header; the cruise segments are Cassini Navigation Team "
                       "deliveries concatenated by Horizons (see kernels). Fix kind 'tracked' is inferred from the "
                       "header ('Trajectories provided by the Navigation Team'), not stated per segment."),
        "speedRelaxedIn": "planet zones (Venus/Earth 0.05 AU, Jupiter 0.5 AU, Saturn 0.4 AU), burn windows, first 3 days after launch",
        "cruise": {
            # Launch 1997-10-15 08:43:00 UTC, Titan IVB/Centaur, Cape
            # Canaveral LC-40 (NASA Science, Cassini-Huygens mission page).
            "launchBody": "Earth", "launch": "1997-10-15T08:43:00Z", "launchSrc": "nasa-cassini-mission",
            # Horizons' -82 record starts 1997-Oct-15 09:28 TDB (Centaur
            # separation); the first fix is the first 2-minute sample.
            "start": "1997-10-15T09:28:00Z",
            # The Saturn tour (planetocentric legs) starts here; its first
            # leg is kept, so the cruise ends on a fix at the same instant.
            "stop": "2004-07-01T00:00:00Z",
            # Every leg before the tour (first planet-centred leg departing at or
            # after `stop`) is replaced, so a re-run on a written file works.
            "zones": {"Venus": 0.05, "Earth": 0.05, "Jupiter": 0.5},
            # Hand over to Saturn-centred (planetocentric) legs at Saturn's
            # sphere of influence (engine/bodies.js computeSOIAU): inside
            # it the heliocentric arcs can't follow the approach, and the
            # engine's Lambert solver can't bracket the strongly hyperbolic
            # short heliocentric arcs near Saturn. The planetocentric legs
            # are drawn around the engine's analytic Saturn, so the
            # handover carries that planet's ephemeris error (see report).
            "handover": {"body": "Saturn", "au": 9.53707032 * (hf.GM_KM3_S2["Saturn"] / hf.GM_KM3_S2["Sun"]) ** 0.4},
        },
        "subcraft": [
            {"key": "huygens", "target": "-150",
             # Saturn-centred until within titanKm of Titan, then
             # Titan-centred to the entry interface (1270 km altitude).
             "start": "2004-12-25T02:00:00Z", "stop": "2005-01-14T09:06:00Z",
             "switchBody": "Titan", "switchKm": 60000.0, "frames": ["Saturn", "Titan"]},
        ],
        "tour": {"primary": "Saturn", "start": "2004-07-01T00:00:00Z", "stop": "2017-09-15T10:00:00Z"},
    },
    "lucy": {
        "target": "-49",
        "sourceNote": ("Horizons record 'Lucy_merged_DE430': one merged reference trajectory (kernel "
                       "lcy_211016_330313_260731_OD100-R-DSM3-P-TCM37a-P_v3), reconstructed through the header's "
                       "fit-through date and predicted after it; fixes after fitThrough are kind 'predicted'. "
                       "Asked Sun-centred: the record sits on DE430's barycentre, ~70 km from DE441's "
                       "(tools/arc_fit.py)."),
        "speedRelaxedIn": "Earth zone (0.02 AU, outside the 1% gravity sphere), burn windows, first 3 days after launch",
        "cruise": {
            # Manoeuvres of 0.2 m/s or more in the Horizons object page (data/horizons-check/lucy/listed.json); smaller ones
            # come from the detector if they show.
            "burnsAt": [{"t": t, "name": n, "src": "horizons-49-page"} for t, n in [
                ("2022-03-02T17:00:00Z", "TCM-02a"), ("2022-06-07T17:00:00Z", "TCM-03"), ("2022-06-21T17:00:00Z", "TCM-04"),
                ("2022-08-03T17:00:00Z", "TCM-04a"), ("2023-05-09T17:00:00Z", "TCM-08a"), ("2024-01-31T17:00:00Z", "DSM-2A/TCM-09A"),
                ("2024-02-03T22:00:00Z", "DSM-2B/TCM-09B"), ("2024-02-24T17:00:00Z", "TCM-10"), ("2024-03-19T16:00:00Z", "TCM-10a"),
                ("2024-05-14T17:00:00Z", "TCM-10b"), ("2025-01-24T17:00:00Z", "MEF-1"), ("2026-03-02T17:00:00Z", "MEF-2"),
                ("2027-04-03T23:30:00Z", "DSM-3/TCM-18"), ("2027-09-28T17:00:00Z", "DSM-4/TCM-24"),
                ("2028-07-01T17:00:00Z", "DSM-5/TCM-29"), ("2028-11-25T21:00:00Z", "TCM-33"), ("2031-06-26T17:00:00Z", "TCM-37a")]],
            # Launch 2021-10-16 09:34 UT, Atlas V 401, Cape Canaveral SLC-41
            # (NSSDCA 2021-093A; NASA, 2021-10-16). Seconds not published there.
            "launchBody": "Earth", "launch": "2021-10-16T09:34:00Z", "launchSrc": "nssdca-lucy",
            # Horizons' -49 record starts 2021-Oct-16 10:31:59 UT (after separation).
            "start": "2021-10-16T10:34:00Z",
            "stop": "2033-03-12T00:00:00Z",
            "zones": {"Earth": 0.02},
            # Event points (docs/flight-audit-checklist.md §3) from
            # tools/event_points.py lucy (Horizons revised 2026-12-01), TDB - 69.184 s:
            # asteroid closest approaches, Earth SOI and 1% gravity-sphere edges.
            # Earth closest approaches are the zones' own flyby fixes.
            "anchorsAt": [
                {"t": "2022-10-14T13:36:50Z", "why": "soi"},  # Earth gravity assist 1: SOI in
                {"t": "2022-10-18T08:29:16Z", "why": "soi"},  # Earth gravity assist 1: SOI out
                {"t": "2022-10-11T02:15:35Z", "why": "gravity"},  # Earth gravity assist 1: 1% sphere in
                {"t": "2022-10-21T23:04:17Z", "why": "gravity"},  # Earth gravity assist 1: 1% sphere out
                {"t": "2023-11-01T16:54:34Z", "why": "encounter"},  # Dinkinesh flyby, 421.6 km
                {"t": "2024-12-12T04:55:46Z", "why": "soi"},  # Earth gravity assist 2: SOI in
                {"t": "2024-12-14T03:35:39Z", "why": "soi"},  # Earth gravity assist 2: SOI out
                {"t": "2024-12-10T11:19:11Z", "why": "gravity"},  # Earth gravity assist 2: 1% sphere in
                {"t": "2024-12-15T22:57:48Z", "why": "gravity"},  # Earth gravity assist 2: 1% sphere out
                {"t": "2025-04-20T17:51:15Z", "why": "encounter"},  # Donaldjohanson flyby, 966.2 km
                {"t": "2027-08-11T19:41:17Z", "why": "encounter"},  # Eurybates flyby, 750.2 km
                {"t": "2027-09-15T03:12:02Z", "why": "encounter"},  # Polymele flyby, 440.7 km
                {"t": "2028-04-18T19:33:06Z", "why": "encounter"},  # Leucus flyby, 540.4 km
                {"t": "2028-11-11T20:49:46Z", "why": "encounter"},  # Orus flyby, 750.2 km
                {"t": "2030-12-25T11:39:42Z", "why": "soi"},  # Earth gravity assist 3: SOI in
                {"t": "2030-12-27T03:47:43Z", "why": "soi"},  # Earth gravity assist 3: SOI out
                {"t": "2030-12-23T23:47:55Z", "why": "gravity"},  # Earth gravity assist 3: 1% sphere in
                {"t": "2030-12-28T16:56:06Z", "why": "gravity"},  # Earth gravity assist 3: 1% sphere out
                {"t": "2033-02-27T18:39:22Z", "why": "encounter"},  # Patroclus flyby, 1,326.4 km
            ],
        },
    },
    # ---- first audit batch (2026-12-20): STEREO-A, Parker Solar Probe, BepiColombo ----
    "new_horizons": {
        "target": "-98",
        "sourceNote": ("Horizons record 'New Horizons Spacecraft' (-98), revised 2026-09-01: nine navigation-team trajectory files "
                       "(KinetX) joined by Horizons, tracking data to 2026-07-20, prediction after; fixes after fitThrough are kind "
                       "'predicted' (drawn as projected). The joins of 2007-01-01 and 2021-10-01 move the craft 1,205 and 4,719 km in "
                       "one step; the path is read from the mission's reconstructions instead, "
                       "to 2025-04-18. The header gives the second file's start as 2007-Dec-31, after its own stop: read as 2006-Dec-31, "
                       "where the first file ends and the track jumps. Asked Sun-centred."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2006-01-19T19:00:00Z", "launchSrc": "guo2008",
            "start": "2006-01-19T19:52:00Z",      # Horizons' record starts at 19:52
            "stop": "2026-12-01T00:00:00Z",
            "zones": {},
            "anchorsAt": [
                {"t": "2006-06-13T04:05:00Z", "why": "encounter"},  # asteroid 132524 APL (2002 JF56), 102,171 km; the header's 04:06 CT is coordinate time
                {"t": "2019-01-01T05:33:00Z", "why": "encounter"},  # Arrokoth, Horizons header
            ],
        },
    },
    "stereo_a": {
        "target": "-234",
        "sourceNote": ("Horizons record 'STEREO-A_merged' (Sun-centred, source DE441): navigation-team reference trajectory "
                       "segments ahead_*.depm, fit to tracking through the header's date, planning prediction after it "
                       "(the last segment is an .epm). Asked Sun-centred (tools/arc_fit.py DE430/DE441 note). "
                       "Fixes after fitThrough are kind 'predicted' (drawn as projected)."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            # Launch 2006-10-26 00:52 UTC (APL release of 2006-10-25, 8:52 p.m. EDT; the flight file's
            # launch.source also lists NASA HQ, the STEREO Science Center and the NASA launch status
            # report). The audit record explains the conflict with the Horizons header time.
            "launchBody": "Earth", "launch": "2006-10-26T00:52:00Z", "launchSrc": "apl-launch-2006",
            "start": "2006-10-26T01:00:00Z",
            "stop": "2027-03-31T00:00:00Z",
            # No Moon zone (user, 2026-12-22): with Earth and the Moon apart in coast legs (engine 0.23.0)
            # the swing-by is a coast; where a coast near a body misses, the pull adds fixes. The Moon is a
            # pass: its closest approach keeps its fix and gravity_assist marker.
            "zones": {},
            "passes": {"Moon": 0.0008},
            # Published manoeuvres of the 2006-07 phasing loops (the mission's weekly operations status
            # reports, Ahead; days only, the time comes from the residuals): with Earth and the Moon apart
            # in coast legs (engine 0.23.0) they are fitted as kicks (docs/fit-reports/earth-moon-coasts.md).
            # The momentum dumps of 2006-12-13 and 2007-01-18 come from --kick-list. A4+, S1+, and A5+ are STEREO-B's
            # (the reports' Behind section only; listed for A by mistake until 2026-12-22).
            "burnsAt": [{"t": f"{d}T12:00:00Z", "name": n, "src": "stereo-moc-status"} for d, n in [
                ("2006-10-28", "engineering burn 1"), ("2006-10-30", "A1 perigee raising"), ("2006-11-02", "engineering burn 2"),
                ("2006-11-14", "A2+"), ("2006-11-17", "P2")]],
            "anchorsAt": [
                {"t": "2006-12-15T03:39:38Z", "why": "soi"},        # Moon SOI in (Laplace about Earth)
                {"t": "2006-12-16T15:05:04Z", "why": "soi"},        # Moon SOI out
                {"t": "2006-12-13T09:44:47Z", "why": "gravity"},    # Moon 1% sphere in (last crossing, relative to Earth's pull)
                {"t": "2006-12-26T06:22:36Z", "why": "gravity"},    # 1% sphere out
                {"t": "2015-05-19T06:13:00Z", "why": "encounter"},  # far side of the Sun from Earth (equal longitude +180 deg)
                {"t": "2015-07-05T00:00:00Z", "why": "encounter"},  # greatest distance from Earth 1.98 AU
                {"t": "2023-08-12T10:27:00Z", "why": "encounter"},  # crosses the Sun-Earth line (lap of Earth)
                {"t": "2023-08-16T23:59:00Z", "why": "encounter"},  # closest to Earth, 0.0554 AU
            ],
        },
    },
    "psp": {
        "target": "-96",
        # The fitted responses live in their own archive folder: the default one holds the
        # 2026-12-08 revision under identical query keys and must not be read back.
        "cache": "pull_horizons_psp",
        "sourceNote": ("Horizons record -96 (Parker Solar Probe), revised 2026-12-11: fit to post-launch tracking data through "
                       "2026-11-15, reference planning trajectory after; nine kernel segments (spp_nom_20180812_20251001_v041_RO8 "
                       "to 2025-06-25, then od242 ... od267 prediction segments and spp_nom_20260924_20330101_v45_PostV7 from "
                       "2026-09-24). Asked Sun-centred. Mapped to the record's end (2033-01-01); fixes after fitThrough are kind "
                       "'predicted' (drawn as projected). Earlier revision 2026-12-08 had a frozen state 2026-11-16..22 and "
                       "all-zero rows to 2027-04-05; the 2026-12-11 revision has neither."),
        "speedRelaxedIn": "Venus zone (0.02 AU, outside the 1% gravity sphere), burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2018-08-12T07:31:00Z", "launchSrc": "nssdca-psp",
            "start": "2018-08-12T08:20:00Z",
            "stop": "2033-01-01T00:00:00Z",       # Horizons' record ends 2033-01-01 (the pull clips to coverage)
            "zones": {"Venus": 0.02},
            # Each perihelion (solar encounter) is an event fix: coasts span one orbit. Coasts across two
            # or more perihelia drift along-track past the bound (69 km at 0.046 AU) with the fitted light
            # law (staging/psp/pull-coast1.log, 2026-12-21); one-orbit coasts pass.
            "perihelia": {"maxAU": 0.3},
            # Executed manoeuvres, navigation team's table (Vaquero et al. 2023, SpaceOps-2023 ID 147,
            # Table 5, through 2022; staging/psp/audit-record.md). Later steps come from the detector.
            "burnsAt": [{"t": f"{d}T12:00:00Z", "name": n, "src": "vaquero-2023"} for d, n in [
                ("2018-08-19", "TCM-01"), ("2018-08-31", "TCM-02"), ("2018-09-29", "TCM-04c"), ("2018-12-09", "TCM-06"),
                ("2019-12-08", "TCM-09a/b"), ("2020-01-10", "TCM-11"), ("2020-06-22", "TCM-13"), ("2020-07-19", "TCM-15"),
                ("2020-12-28", "TCM-16"), ("2021-02-15", "TCM-18"), ("2021-05-15", "TCM-20"), ("2021-09-29", "TCM-22"),
                ("2022-03-12", "TCM-25")]],
            # tools/event_points.py psp: seven Venus assists (SOI and 1% sphere edges) and the
            # distant pass of 2026-02-02 (1.51 million km: inside the 1% sphere, outside the SOI;
            # not an assist, so no gravity_assist marker, but event points) and the 2032 pass of the
            # planning trajectory (340,000 km), TDB - 69.184 s.
            "anchorsAt": [
                {"t": "2018-10-02T11:53:22Z", "why": "gravity"},  # Venus gravity assist 1: 1% sphere in
                {"t": "2018-10-03T01:16:10Z", "why": "soi"},  # Venus gravity assist 1: SOI in
                {"t": "2018-10-03T16:12:40Z", "why": "soi"},  # Venus gravity assist 1: SOI out
                {"t": "2018-10-04T05:02:25Z", "why": "gravity"},  # Venus gravity assist 1: 1% sphere out
                {"t": "2019-12-25T21:25:02Z", "why": "gravity"},  # Venus gravity assist 2: 1% sphere in
                {"t": "2019-12-26T10:46:33Z", "why": "soi"},  # Venus gravity assist 2: SOI in
                {"t": "2019-12-27T01:42:53Z", "why": "soi"},  # Venus gravity assist 2: SOI out
                {"t": "2019-12-27T14:33:56Z", "why": "gravity"},  # Venus gravity assist 2: 1% sphere out
                {"t": "2020-07-10T07:03:28Z", "why": "gravity"},  # Venus gravity assist 3: 1% sphere in
                {"t": "2020-07-10T19:55:15Z", "why": "soi"},  # Venus gravity assist 3: SOI in
                {"t": "2020-07-11T10:52:03Z", "why": "soi"},  # Venus gravity assist 3: SOI out
                {"t": "2020-07-12T00:10:17Z", "why": "gravity"},  # Venus gravity assist 3: 1% sphere out
                {"t": "2021-02-19T23:43:10Z", "why": "gravity"},  # Venus gravity assist 4: 1% sphere in
                {"t": "2021-02-20T12:37:16Z", "why": "soi"},  # Venus gravity assist 4: SOI in
                {"t": "2021-02-21T03:34:12Z", "why": "soi"},  # Venus gravity assist 4: SOI out
                {"t": "2021-02-21T16:50:17Z", "why": "gravity"},  # Venus gravity assist 4: 1% sphere out
                {"t": "2021-10-15T12:46:21Z", "why": "gravity"},  # Venus gravity assist 5: 1% sphere in
                {"t": "2021-10-16T02:02:17Z", "why": "soi"},  # Venus gravity assist 5: SOI in
                {"t": "2021-10-16T16:59:19Z", "why": "soi"},  # Venus gravity assist 5: SOI out
                {"t": "2021-10-17T05:57:21Z", "why": "gravity"},  # Venus gravity assist 5: 1% sphere out
                {"t": "2023-08-20T15:20:28Z", "why": "gravity"},  # Venus gravity assist 6: 1% sphere in
                {"t": "2023-08-21T04:34:21Z", "why": "soi"},  # Venus gravity assist 6: SOI in
                {"t": "2023-08-21T19:31:23Z", "why": "soi"},  # Venus gravity assist 6: SOI out
                {"t": "2023-08-22T08:31:29Z", "why": "gravity"},  # Venus gravity assist 6: 1% sphere out
                {"t": "2024-11-05T22:15:15Z", "why": "gravity"},  # Venus gravity assist 7: 1% sphere in
                {"t": "2024-11-06T11:15:23Z", "why": "soi"},  # Venus gravity assist 7: SOI in
                {"t": "2024-11-07T02:11:54Z", "why": "soi"},  # Venus gravity assist 7: SOI out
                {"t": "2024-11-07T15:20:19Z", "why": "gravity"},  # Venus gravity assist 7: 1% sphere out
                {"t": "2026-02-02T09:35:12Z", "why": "gravity"},  # Venus distant pass (not an assist): 1% sphere in
                {"t": "2026-02-03T02:49:06Z", "why": "gravity"},  # Venus distant pass (not an assist): 1% sphere out
                {"t": "2032-11-06T19:29:28Z", "why": "gravity"},  # Venus pass 2032 (planning trajectory): 1% sphere in
                {"t": "2032-11-07T09:34:02Z", "why": "soi"},  # Venus pass 2032 (planning trajectory): SOI in
                {"t": "2032-11-07T22:09:00Z", "why": "soi"},  # Venus pass 2032 (planning trajectory): SOI out
                {"t": "2032-11-08T12:11:15Z", "why": "gravity"},  # Venus pass 2032 (planning trajectory): 1% sphere out
            ],
        },
    },
    "bepicolombo": {
        "target": "-121",
        "sourceNote": ("Horizons record 'MPO-BepiColombo' (-121): ESA's trajectory for the MPO / transfer-module stack, kernel "
                       "bc_mpo_fcp_00253_20181020_20270411_v02, reconstructed through the header's fit-through date and "
                       "predicted after it; fixes after fitThrough are kind 'predicted' (drawn as projected). Asked "
                       "Sun-centred (500@10). Covers the cruise through 2026-11-14; the Mercury orbit is drawn from "
                       "planetOrbit phases."),
        "speedRelaxedIn": "Earth zone (0.02 AU), Venus zone (0.012 AU), Mercury zone (0.0016 AU, the 1% gravity sphere), burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2018-10-20T01:45:28Z", "launchSrc": "esa-fact-sheet",
            "start": "2018-10-20T02:14:00Z",
            "stop": "2026-11-15T00:00:00Z",
            "zones": {"Earth": 0.02, "Venus": 0.012, "Mercury": 0.0016},
            # tools/event_points.py bepicolombo: SOI and 1% sphere edges of the Earth, two Venus
            # and six Mercury encounters, TDB - 69.184 s.
            "anchorsAt": [
                {"t": "2020-04-03T02:29:01Z", "why": "gravity"},  # Earth gravity assist: 1% sphere in
                {"t": "2020-04-07T16:50:30Z", "why": "soi"},  # Earth gravity assist: SOI in
                {"t": "2020-04-12T16:09:51Z", "why": "soi"},  # Earth gravity assist: SOI out
                {"t": "2020-04-17T12:19:49Z", "why": "gravity"},  # Earth gravity assist: 1% sphere out
                {"t": "2020-10-12T18:53:00Z", "why": "gravity"},  # Venus gravity assist 1: 1% sphere in
                {"t": "2020-10-14T07:08:56Z", "why": "soi"},  # Venus gravity assist 1: SOI in
                {"t": "2020-10-16T00:47:53Z", "why": "soi"},  # Venus gravity assist 1: SOI out
                {"t": "2020-10-17T14:46:56Z", "why": "gravity"},  # Venus gravity assist 1: 1% sphere out
                {"t": "2021-08-08T03:06:11Z", "why": "gravity"},  # Venus gravity assist 2: 1% sphere in
                {"t": "2021-08-09T17:06:43Z", "why": "soi"},  # Venus gravity assist 2: SOI in
                {"t": "2021-08-11T10:37:44Z", "why": "soi"},  # Venus gravity assist 2: SOI out
                {"t": "2021-08-12T23:28:57Z", "why": "gravity"},  # Venus gravity assist 2: 1% sphere out
                {"t": "2021-10-01T13:50:40Z", "why": "gravity"},  # Mercury flyby 1: 1% sphere in
                {"t": "2021-10-01T18:59:47Z", "why": "soi"},  # Mercury flyby 1: SOI in
                {"t": "2021-10-02T04:07:57Z", "why": "soi"},  # Mercury flyby 1: SOI out
                {"t": "2021-10-02T09:08:25Z", "why": "gravity"},  # Mercury flyby 1: 1% sphere out
                {"t": "2022-06-22T23:37:38Z", "why": "gravity"},  # Mercury flyby 2: 1% sphere in
                {"t": "2022-06-23T04:59:12Z", "why": "soi"},  # Mercury flyby 2: SOI in
                {"t": "2022-06-23T14:27:45Z", "why": "soi"},  # Mercury flyby 2: SOI out
                {"t": "2022-06-23T19:39:10Z", "why": "gravity"},  # Mercury flyby 2: 1% sphere out
                {"t": "2023-06-19T04:41:27Z", "why": "gravity"},  # Mercury flyby 3: 1% sphere in
                {"t": "2023-06-19T12:40:13Z", "why": "soi"},  # Mercury flyby 3: SOI in
                {"t": "2023-06-20T02:25:15Z", "why": "soi"},  # Mercury flyby 3: SOI out
                {"t": "2023-06-20T10:09:11Z", "why": "gravity"},  # Mercury flyby 3: 1% sphere out
                {"t": "2024-09-04T03:27:43Z", "why": "gravity"},  # Mercury flyby 4: 1% sphere in
                {"t": "2024-09-04T13:24:50Z", "why": "soi"},  # Mercury flyby 4: SOI in
                {"t": "2024-09-05T06:09:23Z", "why": "soi"},  # Mercury flyby 4: SOI out
                {"t": "2024-09-05T15:52:17Z", "why": "gravity"},  # Mercury flyby 4: 1% sphere out
                {"t": "2024-11-30T19:03:22Z", "why": "gravity"},  # Mercury flyby 5: 1% sphere in
                {"t": "2024-12-01T06:01:58Z", "why": "soi"},  # Mercury flyby 5: SOI in
                {"t": "2024-12-01T22:41:11Z", "why": "soi"},  # Mercury flyby 5: SOI out
                {"t": "2024-12-02T09:24:26Z", "why": "gravity"},  # Mercury flyby 5: 1% sphere out
                {"t": "2025-01-06T16:34:45Z", "why": "gravity"},  # Mercury flyby 6: 1% sphere in
                {"t": "2025-01-07T12:57:46Z", "why": "soi"},  # Mercury flyby 6: SOI in
                {"t": "2025-01-08T23:09:49Z", "why": "soi"},  # Mercury flyby 6: SOI out
                {"t": "2025-01-09T19:54:00Z", "why": "gravity"},  # Mercury flyby 6: 1% sphere out
            ],
        },
    },
    # ---- second audit batch (2026-12-22): STEREO-B, Psyche, Dawn ----
    "stereo_b": {
        "target": "-235",
        "sourceNote": ("Horizons record 'STEREO-B_merged' (-235), revised 2023-02-08: navigation-team trajectory segments joined by "
                       "Horizons, tracked to the loss of contact (2014-10-01) and again over the 2016 recovery (behind_2016_256_01, "
                       "2016-08-21 to 09-12); the segments between and after are predictions. Asked Sun-centred."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            # Same launch as STEREO-A (one Delta II); Horizons' header gives 1:53, outside the launch window (docs/audits/stereo_a.md).
            "launchBody": "Earth", "launch": "2006-10-26T00:52:00Z", "launchSrc": "apl-launch-2006",
            "start": "2006-10-26T01:02:00Z",      # the record starts at 01:00:00 (01:01:05.18 TDB), a hair late for that instant
            "stop": "2016-09-23T00:00:00Z",       # last contact 2016-09-23
            "zones": {},
            "passes": {"Moon": 0.0008},
            # The Behind section of the mission's weekly operations status reports (days only; A2+ is printed "DOY 218" in the
            # report for days 317-323: read as 318). Published sizes: 0.2, 11.7, -, 28, -, 0.201, 11.065, 0.786 m/s. The momentum
            # dumps come from --kick-list (staging/stereo_b/dumps.json).
            "burnsAt": [{"t": f"{d}T12:00:00Z", "name": n, "src": "stereo-moc-status"} for d, n in [
                ("2006-10-28", "engineering burn 1"), ("2006-10-30", "A1 perigee raising"), ("2006-11-02", "engineering burn 2"),
                ("2006-11-14", "A2+"), ("2006-11-17", "P2"), ("2006-12-06", "A4+"), ("2006-12-21", "S1+"), ("2007-01-08", "A5+")]],
            # The header's files from 2014-09-28 are predictions, but for behind_2016_256_01, made from the 2016 recovery's
            # tracking. The header starts that one 2016-08-21; the track joins it between 23:50 on 08-29 and 00:00.
            "predicted": [["2014-09-28T00:00:00Z", "2016-08-30T00:00:00Z"], ["2016-09-12T23:21:00Z", "2100-01-01T00:00:00Z"]],
        },
    },
    "psyche": {
        "target": "-255",
        "sourceNote": ("Horizons record 'psyche_merged' (-255), revised 2026-12-10: sixteen trajectory files from JPL navigation joined by "
                       "Horizons, data through 2026-12-10, prediction after; fixes after fitThrough are kind 'predicted' (drawn as "
                       "projected). Ends 2029-02-27, in the approach to the asteroid. Asked Sun-centred."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2023-10-13T14:19:00Z", "launchSrc": "jpl-press-kit-quick-facts",
            "start": "2023-10-13T15:21:00Z",      # the record starts 15:21 TDB, at separation
            "stop": "2029-02-26T00:00:00Z",
            "zones": {},
        },
    },
    "dawn": {
        "target": "-203",
        "sourceNote": ("Horizons record 'dawn_final' (-203), revised 2019-01-03: JPL navigation's final reconstruction from tracking "
                       "data, 2007-09-27 to 2018-10-31. Asked Sun-centred. The orbits of Vesta and "
                       "Ceres are not placed: the craft stands at the asteroid from capture to departure."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2007-09-27T11:34:00Z", "launchSrc": "horizons-203-header",
            "start": "2007-09-27T12:40:00Z",      # the record starts 12:40:50 TDB
            "stop": "2015-03-03T12:00:00Z",
            "zones": {},
            # At an asteroid the craft follows the body (user, 2026-12-23). Its path ends about 3 days before capture and starts
            # again about 3 days after departure (both at the minute the craft's speed crosses the asteroid's escape speed in the mission's files); a plain leg to or from the body joins them (Vesta: 26,000 km at most, Ceres: 52,000).
            "stays": [{"body": "vesta", "last": "2011-07-13T06:00:00Z", "arrive": "2011-07-16T04:52:00Z",
                       "leave": "2012-09-05T06:21:00Z", "first": "2012-09-08T00:00:00Z"}],
            "arrive": {"body": "ceres", "t": "2015-03-06T12:47:00Z"},
        },
    },
    "osiris_rex": {
        "target": "-64",
        "sourceNote": ("Horizons record 'OSIRIS-REx/APEX, merged' (-64), revised 2025-09-18: 46 trajectory files from KinetX's navigation "
                       "joined by Horizons, tracking data to 2025-01-27, prediction after; fixes after fitThrough are kind 'predicted' "
                       "(drawn as projected). Asked Sun-centred. The time at Bennu and at Apophis is not placed: the craft stands at the "
                       "asteroid from arrival to departure."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2016-09-08T23:05:00Z", "launchSrc": "nssdca-osiris-rex",
            "start": "2016-09-09T00:10:00Z",      # the record starts at liftoff; free flight after the separation from the Centaur
            "stop": "2029-06-01T00:00:00Z",
            "zones": {},
            # Published manoeuvres (data/horizons-check/osiris_rex/listed.json); dates only, the time comes from the residuals.
            "burnsAt": [{"t": f"{d}T12:00:00Z", "name": n, "src": s} for d, n, s in [
                ("2016-12-28", "DSM-1", "getzandanner2021"), ("2018-06-28", "DSM-2", "antreasian2019"), ("2018-10-01", "AAM-1", "antreasian2019"),
                ("2018-10-15", "AAM-2", "antreasian2019"), ("2018-10-29", "AAM-3", "antreasian2019"), ("2018-11-05", "AAM-3a", "antreasian2019"),
                ("2018-11-12", "AAM-4", "antreasian2019"), ("2022-09-21", "TCM-9", "wibben2024"), ("2023-07-26", "TCM-10", "wibben2024"),
                ("2023-09-10", "TCM-11", "wibben2024"), ("2023-09-24", "divert after the capsule's release", "wibben2024")]],
            # Bennu holds the craft too weakly for escape speed to mark capture (it is crossed 50 times). Arrival is the published
            # one, 2018-12-03 17:00, 18.6 km out (Antreasian et al. 2019); departure is the start of the burn of 2021-05-10.
            # Apophis: the plan's first moment within the same 18.6 km.
            "stays": [{"body": "bennu", "last": "2018-11-30T00:00:00Z", "arrive": "2018-12-03T17:00:00Z",
                       "leave": "2021-05-10T20:00:00Z", "first": "2021-05-12T00:00:00Z"}],
            "arrive": {"body": "apophis", "t": "2029-06-04T01:10:00Z"},
        },
    },
    "hayabusa2": {
        "target": "-37",
        "sourceNote": ("Horizons record 'hayabusa-2_merged' (-37), revised 2026-12-08: a chain of short solutions from JAXA, tracking data to "
                       "2026-12-01, prediction after; fixes after fitThrough are kind 'predicted' (drawn as projected). Used only where JAXA's own "
                       "reconstructions (NAIF's Hayabusa2 archive, 2014-12-03 to 2023-09-05) have no usable path. Asked Sun-centred. The stay at "
                       "Ryugu is not placed: the craft stands at the asteroid from arrival to departure."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "2014-12-03T04:22:04Z", "launchSrc": "jaxa-timeline",
            "start": "2014-12-03T07:00:00Z",      # JAXA's file starts 06:58:53, after the separation of 06:09:25
            "stop": "2027-03-04T23:58:00Z",       # Horizons' path ends 2027-03-05 00:00 TDB
            "zones": {},
            # Published chemical burns (data/horizons-check/hayabusa2/listed.json). The approach to Ryugu is part of the stay.
            "burnsAt": [{"t": t, "name": n, "src": s} for t, n, s in [
                ("2015-11-03T05:00:00Z", "TCM1 for the Earth flyby", "jaxa-timeline"), ("2015-11-26T00:45:00Z", "TCM2 for the Earth flyby", "jaxa-timeline"),
                ("2020-10-22T09:30:00Z", "TCM-1", "jaxa-timeline"), ("2020-11-12T07:15:00Z", "TCM-2", "jaxa-timeline"),
                ("2020-11-26T07:30:00Z", "TCM-3", "jaxa-briefing-2020-11-30"), ("2020-12-01T07:00:00Z", "TCM-4", "jaxa-timeline"),
                ("2020-12-05T07:00:00Z", "TCM-5, leaving the capsule's path", "jaxa-timeline")]],
            "anchorsAt": [{"t": "2026-07-05T09:30:00Z", "why": "encounter"}],      # Torifune, Horizons header
            # Arrival at the home position 20 km out and departure: the published ones (JAXA's mission event timeline).
            "stays": [{"body": "ryugu", "last": "2018-06-23T18:00:00Z", "arrive": "2018-06-27T00:35:00Z",
                       "leave": "2019-11-13T01:05:00Z", "first": "2019-11-16T00:00:00Z"}],
        },
    },
    "deep_space_1": {
        "target": "-30",
        "sourceNote": ("Horizons record 'ds1-final.020114' (-30), revised 2002-01-14: the navigation team's radio solutions, 25 merged, read from "
                       "NAIF's archive copy (ds1_radionav.bsp); tracking data to 2001-12-15, prediction after. Asked Sun-centred."),
        "speedRelaxedIn": "burn windows, first 3 days after launch",
        "cruise": {
            "launchBody": "Earth", "launch": "1998-10-24T12:08:00Z", "launchSrc": "rayman-2000",
            "start": "1998-10-24T18:00:00Z",      # the record starts 17:58:57
            "stop": "2001-12-18T20:00:00Z",       # the day the engine was turned off and the mission ended
            "zones": {},
            # Published hydrazine burns (data/horizons-check/deep_space_1/listed.json); all others were made with the ion engine.
            "burnsAt": [{"t": t, "name": n, "src": "riedel-2000"} for t, n in [
                ("1999-07-13T13:35:00Z", "encounter rehearsal, first correction"), ("1999-07-13T16:32:00Z", "encounter rehearsal, second correction"),
                ("1999-07-27T19:45:00Z", "correction one day before Braille")]],
            "anchorsAt": [{"t": "1999-07-29T04:46:00Z", "why": "encounter"},       # Braille
                          {"t": "2001-09-22T22:29:33Z", "why": "encounter"}],      # Borrelly (the optical file's closest approach)
        },
    },
}


def log(*a):
    print(*a, file=sys.stderr)


PLAN_KEYS = {"target", "cache", "sourceNote", "speedRelaxedIn", "cruise", "subcraft", "tour"}
CRUISE_KEYS = {"launchBody", "launch", "launchSrc", "start", "stop", "zones", "passes", "handover", "burnsAt", "anchorsAt", "perihelia",
               "predicted", "breaks", "stays", "arrive"}


def plan_for(flight, path=None):
    """The flight's plan: the mission's own file (--plan), or its entry in PLANS."""
    if not path:
        if flight not in PLANS:
            raise SystemExit(f"no plan for {flight!r} in PLANS, and no --plan FILE")
        return PLANS[flight]
    with open(path, encoding="utf-8") as f:
        plan = json.load(f)
    c = plan.get("cruise", {})
    odd = sorted(set(plan) - PLAN_KEYS) + sorted(f"cruise.{k}" for k in set(c) - CRUISE_KEYS)
    if odd:
        raise SystemExit(f"{path}: unknown {', '.join(odd)}")
    if not plan.get("target") or c and not (c.get("start") and c.get("stop")):
        raise SystemExit(f"{path}: a plan needs target, and its cruise start and stop")
    if bool(c.get("launch")) != bool(c.get("launchBody")):
        raise SystemExit(f"{path}: launch and launchBody go together")
    if c:
        c.setdefault("zones", {})
    return plan


NEAR_BREAK_H = 1.0       # a break's date is a header's, in TDB and to the hour or minute: the jump is looked for this near
BREAKS = []              # the plan's breaks as found in the record: {"i0", "i1", "from", "to", "km", "ms", "why"}


def find_breaks(c, ds, jd, pos, vel):
    """Each of the plan's breaks as the pair of samples either side of the jump."""
    mu = hf.GM_KM3_S2["Sun"] * hf.SEC_PER_DAY ** 2 / hf.AU_KM ** 3
    out = []
    for b in c.get("breaks", []):
        t = hf.jd_utc(hf.utc(b["t"]))
        near = [i for i in range(len(jd) - 1) if jd[i + 1] >= t - NEAR_BREAK_H / 24 and jd[i] <= t + NEAR_BREAK_H / 24]
        steps = []
        for i in near:
            p, v = hf.propagate(pos[i], vel[i], [jd[i + 1] - jd[i]], mu)
            steps.append((float(np.linalg.norm(pos[i + 1] - p[0])) * hf.AU_KM, float(np.linalg.norm(vel[i + 1] - v[0])) * hf.AU_KM / hf.SEC_PER_DAY * 1000, i))
        km, ms, i = max(steps, default=(0, 0, 0))
        rest = max([q[0] for q in steps if q[2] != i], default=0)
        if km < 1 or km < 10 * rest:
            raise SystemExit(f"pull_horizons: the plan has a break at {b['t']}, and the record has no jump within {NEAR_BREAK_H:g} h of it "
                             f"(largest step {km:,.3f} km)")
        out.append({"i0": i, "i1": i + 1, "from": ds[i], "to": ds[i + 1], "km": km, "ms": ms, "t": hf.utc(b["t"]), "why": b.get("why", "")})
    return out


def predicted_spans(c, breaks):
    """The plan's predicted stretches; an edge at a break is the first sample after it."""
    at = lambda t: next((b["to"] for b in breaks if abs(b["t"] - t) <= dt.timedelta(hours=NEAR_BREAK_H)), t)  # noqa: E731
    return [(at(hf.utc(a)), at(hf.utc(b))) for a, b in c.get("predicted", [])]


def all_jumps(flight):
    """clean_record.jumps, and the plan's own breaks."""
    return sorted(cr.jumps(flight) + [(hf.jd_utc(b["from"]), hf.jd_utc(b["to"]), b["km"], b["ms"]) for b in BREAKS])


# ------------------------------------------------------------------ truth
def daily_planet(body, t0, t1):
    p = hf.Pull(hf.HZ_BODY[body], "500@10", "AU-D")
    cur = t0
    while cur < t1:
        nxt = min(t1, cur + dt.timedelta(days=1500))
        p.fetch(cur, nxt, "1 d")
        cur = nxt
    ds, jd, pos, vel = p.arrays()
    return jd, pos, vel


def fetch_chunked(pull, t0, t1, step, days):
    cur = t0
    while cur < t1:
        nxt = min(t1, cur + dt.timedelta(days=days))
        pull.fetch(cur, nxt, step)
        cur = nxt


def across_gap(craft, t0, t1):
    """Stops a placement that would run over a stretch left to our own flown path: it has no rows, and what is on either side
    of it are two records. Each side is placed on its own; the path between them joins the two states."""
    for a, b in cr.calculated_gaps(craft) if craft else []:
        if t0 < b and t1 > a:
            raise SystemExit(f"pull_horizons: nothing is recorded from {hf.iso(a)} to {hf.iso(b)} (files.json: calculated). End the plan's cruise before it or "
                             "start it after it, fly the stretch with tools/anchor_path.py (a state anchor at each end), and put them together with "
                             "tools/assemble_flight.py")


def cruise_truth(plan, target, auto=False, craft=None):
    """auto: encounters found from the track itself (planet_encounters.closest_passes), every one a pass;
    otherwise the plan's hand-typed zones and passes.
    craft: read it from the mission's checked files (tools/clean_record.py), Horizons only where they end."""
    c = plan
    t0, t1 = hf.utc(c["start"]), hf.utc(c["stop"])
    across_gap(craft, t0, t1)
    pull = cr.record_pull(craft, target) if craft else hf.Pull(target, "500@10", "AU-D")
    log(f"{'Horizons' if not craft else 'Held Horizons rows' if isinstance(pull, cr.HeldPull) else 'Checked files'} {target}: 6 h {t0:%Y-%m-%d} .. {t1:%Y-%m-%d} (UTC)")
    g0 = dt.datetime(t0.year, t0.month, t0.day, tzinfo=UTC) + dt.timedelta(hours=12) if c.get("launch") else t0
    fetch_chunked(pull, g0, t1, "6 h", 366)
    # Launch: 2-minute for 6 h, 10-minute for 3 days (Earth escape).
    if c.get("launch"):
        pull.fetch(t0, t0 + dt.timedelta(hours=6), "2 m")
        pull.fetch(t0, t0 + dt.timedelta(days=3), "10 m")
    ds, jd, pos, _ = pull.arrays()
    ho = c.get("handover")
    t_h = t1
    if ho:
        pj, pp, _ = daily_planet(ho["body"], t0 - dt.timedelta(days=2), t1 + dt.timedelta(days=2))
        ppi = np.stack([np.interp(jd, pj, pp[:, k]) for k in range(3)], axis=1)
        inside = np.nonzero(np.linalg.norm(pos - ppi, axis=1) < ho["au"])[0]
        if len(inside):
            t_h = ds[int(inside[0])]
            log(f"  handover to {ho['body']}-centred legs at {t_h:%Y-%m-%d %H:%M} (SOI {ho['au']:.4f} AU)")
    ds, jd, pos, _ = pull.arrays(until=t_h)
    zones = []
    # "passes" (user, 2026-12-22): a body's closest approach found and refined as a zone's is (its fix,
    # the gravity_assist marker, the encounter bound nearby), but coasts run through it: where one
    # misses near the body, the pull adds fixes.
    broken = {i for b in find_breaks(c, *pull.arrays(until=t_h)) for i in (b["i0"], b["i1"])}
    if auto:
        for e in pe.closest_passes([hf.engine_days(d) for d in ds], pos):
            if ho and e["body"] == ho["body"]:
                continue          # flown in that planet's own frame from the handover on
            t = ds[e["i"]]
            if e["i"] in broken:          # a jump away from a body the craft is closing on: no closest approach
                log(f"  no {e['body']} encounter {t:%Y-%m-%d %H:%M}: the record's break is there")
                continue
            if t < t0 + dt.timedelta(days=3):
                continue          # the launch itself (its own window below)
            log(f"  found {e['body']} {t:%Y-%m-%d}: {e['km']:,.0f} km (counts within {e['radiusKm']:,.0f} km)")
            zones.append({"body": e["body"], "d0": max(ds[0], t - dt.timedelta(days=1.5)), "d1": min(ds[-1], t + dt.timedelta(days=1.5)),
                          "caGuess": t, "zoneAU": e["radiusKm"] / hf.AU_KM, "pass": True})
    for body, zau, is_pass in [] if auto else [(b, z, False) for b, z in c["zones"].items()] + [(b, z, True) for b, z in c.get("passes", {}).items()]:
        pj, pp, _ = daily_planet(body, t0 - dt.timedelta(days=2), t1 + dt.timedelta(days=2))
        ppi = np.stack([np.interp(jd, pj, pp[:, k]) for k in range(3)], axis=1)
        dist = np.linalg.norm(pos - ppi, axis=1)
        near = dist < zau
        k = 0
        while k < len(near):
            if near[k]:
                s = k
                while k + 1 < len(near) and near[k + 1]:
                    k += 1
                kmin = s + int(np.argmin(dist[s:k + 1]))
                zones.append({"body": body, "d0": ds[max(s - 1, 0)], "d1": ds[min(k + 1, len(ds) - 1)],
                              "caGuess": ds[kmin], "zoneAU": zau, "pass": is_pass})
            k += 1
    # Plan anchors (asteroid encounters, sphere edges from
    # tools/event_points.py): 10-minute for +-6 h, 2-minute for +-20 min.
    for a in plan_anchors(c, auto):
        t = hf.utc(a["t"])
        pull.fetch((t - dt.timedelta(hours=6)).replace(second=0, minute=(t.minute // 10) * 10), t + dt.timedelta(hours=6), "10 m")
        pull.fetch((t - dt.timedelta(minutes=20)).replace(second=0), t + dt.timedelta(minutes=20), "2 m")
    for z in zones:
        log(f"  {'pass' if z['pass'] else 'zone'} {z['body']}: {z['d0']:%Y-%m-%d %H:%M} .. {z['d1']:%Y-%m-%d %H:%M}")
        if not auto:
            pull.fetch(z["d0"], z["d1"], "1 h")
        ca = z["caGuess"]
        pull.fetch(ca - dt.timedelta(days=1.5), ca + dt.timedelta(days=1.5), "10 m")
    # Refine closest approach on the 10-minute grid, then 2-minute around it.
    ds, jd, pos, vel = pull.arrays(until=t_h)
    planet_fine = {}
    for z in zones:
        a, b = z["caGuess"] - dt.timedelta(days=1.5), z["caGuess"] + dt.timedelta(days=1.5)
        pp = hf.Pull(hf.HZ_BODY[z["body"]], "500@10", "AU-D")
        pp.fetch(a, b, "10 m")
        pds, pjd, ppos, pvel = pp.arrays()
        sel = [i for i, d in enumerate(ds) if a <= d <= b]
        pidx = {d: k for k, d in enumerate(pds)}
        best = min((np.linalg.norm(pos[i] - ppos[pidx[ds[i]]]), ds[i]) for i in sel if ds[i] in pidx)
        span = 6 if z["body"] in ("Venus", "Earth") else 2
        pull.fetch(best[1] - dt.timedelta(hours=span), best[1] + dt.timedelta(hours=span), "2 m")
        pp.fetch(best[1] - dt.timedelta(hours=span), best[1] + dt.timedelta(hours=span), "2 m")
        planet_fine[z["body"] + z["d0"].isoformat()] = pp
        z["planetPull"] = pp
    # A zone that holds the launch (an Earth zone) fetches around its closest approach,
    # the first sample, so before the plan's start: Horizons' record can begin before the
    # launch (STEREO-A: 00:02 against launch 00:52), and a fix there would put the first
    # leg's arrival before its departure. The truth starts at the plan's start.
    for k in [k for k, row in pull.rows.items() if row[0] < t0]:
        del pull.rows[k]
    for a, b in stay_gaps(c):
        for k in [k for k, row in pull.rows.items() if a < row[0] < b]:
            del pull.rows[k]
            if hasattr(pull, "from_file"):
                pull.from_file.discard(k)
    zones = [z for z in zones if not any(a < z["caGuess"] < b for a, b in stay_gaps(c))]
    return pull, zones, t_h


def stay_gaps(c):
    """[(last sample before, first after)] of the plan's stays: the craft is at the body, and nothing is placed."""
    return [(hf.utc(s["last"]), hf.utc(s["first"])) for s in c.get("stays", [])]


def plan_anchors(c, auto):
    """The plan's dated events. With automatic encounters the sphere edges (soi, gravity) are left out: they are
    for display, and a coast needs no fix there."""
    return [a for a in c.get("anchorsAt", []) if not (auto and a["why"] in ("soi", "gravity"))]


def closest_approaches(ds, pos, zones, vel=None):
    """True closest approach per zone on the finest grid (2 min), with the
    distance from the planet's centre (km) and the altitude above its mean
    radius. Then refined to the second by a two-body (planet-centred)
    parabola through the three samples around the minimum."""
    out = []
    for z in zones:
        pds, _, ppos, pvel = z["planetPull"].arrays()
        pidx = {d: k for k, d in enumerate(pds)}
        cand = [(float(np.linalg.norm(pos[i] - ppos[pidx[d]])) * hf.AU_KM, i) for i, d in enumerate(ds)
                if d in pidx and z["d0"] <= d <= z["d1"]]
        dmin, i = min(cand)
        # Parabolic refinement of the minimum (samples 2 min apart).
        k = [c for c in cand if abs(c[1] - i) <= 1]
        k.sort(key=lambda c: c[1])
        tmin = ds[i]
        if len(k) == 3:
            y0, y1, y2 = (c[0] for c in k)
            den = y0 - 2 * y1 + y2
            if den > 0:
                off = 0.5 * (y0 - y2) / den
                step = (ds[k[2][1]] - ds[k[0][1]]).total_seconds() / 2
                tmin = ds[i] + dt.timedelta(seconds=off * step)
                dmin = y1 - 0.25 * (y0 - y2) * off
        # In orbit about the body (STEREO-A's phasing loops, an arrival spiralling in): a perigee, not a flyby.
        k = pidx[ds[i]]
        gm = hf.GM_KM3_S2[z["body"]]
        v2 = None if vel is None else (np.linalg.norm(np.subtract(vel[i], pvel[k])) * hf.AU_KM / hf.SEC_PER_DAY) ** 2   # at closest approach
        bound = v2 is not None and v2 / 2 < gm / dmin
        # how much the body turned the craft: 2 v_inf / e, e = 1 + r v_inf^2 / GM
        inf2 = 0 if v2 is None or bound else v2 - 2 * gm / dmin
        turned = None if v2 is None or bound else 2000 * math.sqrt(inf2) / (1 + dmin * inf2 / gm)
        out.append({"body": z["body"], "bound": bool(bound), "turnedMs": turned, "idx": i, "t": tmin, "tGrid": ds[i], "distKm": dmin,
                    "altKm": dmin - hf.RADIUS_KM[z["body"]], "zone": z,
                    "soiKm": hf.soi_km(z["body"], float(np.linalg.norm(ppos[pidx[ds[i]]])) * hf.AU_KM)})
    return out


def tour_start(flight, plan):
    """Index of the first tour leg: the first planet-centred leg departing
    at or after the cruise `stop` (the legs before it are rewritten). A
    plan without a tour (Lucy) rewrites every leg."""
    if "tour" not in plan:
        return len(flight["legs"])
    stop = hf.utc(plan["cruise"]["stop"])
    for i, lg in enumerate(flight["legs"]):
        if lg.get("type") == "planetocentric" and hf.utc(lg["departDate"]) >= stop:
            return i
    raise SystemExit("pull_horizons: no tour leg after the cruise stop")


def arrival_from(ds, jd, pos, kicks=False):
    """The first row left out where a record ends coming down on a planet (len(ds) if it doesn't): from the planet's 1% sphere
    on for the burn detector, which knows the Sun's pull only; for the kicks, fitted against the engine's coast, the last 1.5
    days, as at a flyby."""
    k = pe.arrival([hf.engine_days(d) for d in ds], pos)
    return max(k, int(np.searchsorted(jd, jd[-1] - 1.5))) if kicks else k


# ------------------------------------------------------------------ cruise
def cruise(args, plan, flight):
    c = plan["cruise"]
    bounds = make_bounds(args)
    auto = args.coast and args.encounters == "auto"
    pull, zones, t_h = cruise_truth(c, plan["target"], auto, args.flight if args.checked else None)
    PULL_ROWS["cruise"] = pull
    ds, jd, pos, vel = pull.arrays(until=t_h)
    tr = hf.Track(ds, pos, vel, "AU-D", "Sun")
    cas = closest_approaches(ds, pos, zones, vel)
    zone_mask = np.zeros(tr.n, bool)
    for z in zones:
        if not z["pass"]:
            zone_mask |= np.array([z["d0"] <= d <= z["d1"] for d in ds])
    launch_win = np.array([bool(c.get("launch")) and d <= hf.utc(c["start"]) + dt.timedelta(days=3) for d in ds])

    # The burn detector knows the Sun's pull only, so a planet's reads as a burn (Parker at Venus: two real
    # burns fitted days off, one invented). It skips the days around each automatic flyby, which the coast still
    # flies through: a burn in there shows as a coast that misses. Loops about a body stay in: STEREO-A burned there.
    # arrival: for the detector, the whole stretch in the planet's 1% sphere. The kicks are fitted against the engine's
    # coast, which flies the planet, so they are barred from the last days only, as at a flyby.
    def flyby_mask(arrival=True):
        m = np.zeros(tr.n, bool)
        for ca in cas if auto else []:
            if not ca["bound"]:
                m |= np.array([ca["zone"]["d0"] <= d <= ca["zone"]["d1"] for d in ds])
        if auto and not c.get("handover"):          # the record ends coming down on a planet
            m[arrival_from(ds, jd, pos, kicks=not arrival):] = True
        return m
    burn_mask = zone_mask | flyby_mask()

    # Burns in Horizons' own track (outside zones and launch).
    seams = [s for s in pull.seams() if not any(a < s < b for a, b in stay_gaps(c))
             and not any(abs(s - hf.utc(b["t"])) <= dt.timedelta(hours=NEAR_BREAK_H) for b in c.get("breaks", []))]      # the same join
    BREAKS[:] = find_breaks(c, ds, jd, pos, vel)
    seams_jd = [hf.jd_utc(s) for s in seams + [b["from"] for b in BREAKS]]
    quiet = ~(burn_mask | launch_win)
    near_dist = np.where(zone_mask, 0.0, 1.0)
    burns, floor_ms, thr_ms = hf.detect_burns(jd, pos, vel, quiet, args.burn_min_ms, seams_jd, burn_mask)
    big = [b for b in burns if b["kind"] == "impulsive" and b["dv_ms"] >= args.burn_anchor_ms]
    for b in big:
        a = hf.dt_of_jd_utc(b["jd0"]) - dt.timedelta(hours=6)
        e = hf.dt_of_jd_utc(b["jd1"]) + dt.timedelta(hours=6)
        a = a.replace(minute=a.minute - a.minute % 10, second=0, microsecond=0)
        pull.fetch(a, e, "10 m")
    if big:
        ds, jd, pos, vel = pull.arrays(until=t_h)
        tr = hf.Track(ds, pos, vel, "AU-D", "Sun")
        zone_mask = np.zeros(tr.n, bool)
        for z in zones:
            if not z["pass"]:
                zone_mask |= np.array([z["d0"] <= d <= z["d1"] for d in ds])
        launch_win = np.array([bool(c.get("launch")) and d <= hf.utc(c["start"]) + dt.timedelta(days=3) for d in ds])
        cas = closest_approaches(ds, pos, zones, vel)
        burn_mask = zone_mask | flyby_mask()
        quiet = ~(burn_mask | launch_win)
        near_dist = np.where(zone_mask, 0.0, 1.0)
        burns, floor_ms, thr_ms = hf.detect_burns(jd, pos, vel, quiet, args.burn_min_ms, seams_jd, burn_mask)
        big = [b for b in burns if b["kind"] == "impulsive" and b["dv_ms"] >= args.burn_anchor_ms]

    BREAKS[:] = find_breaks(c, ds, jd, pos, vel)       # their samples' places, now that no more are fetched
    idx_of = {d: i for i, d in enumerate(ds)}
    speed_on = ~(zone_mask | launch_win)
    if bounds.mode == "event":       # distance to the zone's body at each zone sample (inf elsewhere)
        enc = np.full(tr.n, np.inf)
        for z in zones:
            pds, _, ppos, _ = z["planetPull"].arrays()
            pt = np.array([hf.engine_days(d) for d in pds])
            for i in np.nonzero([z["d0"] <= d <= z["d1"] for d in ds])[0]:
                q = np.array([np.interp(tr.t[i], pt, ppos[:, j]) for j in range(3)]) * hf.AU_KM
                enc[i] = min(enc[i], float(np.linalg.norm(tr.p[i] - q)))
        tr.enc_km = enc
    anchors = {0: "launch" if c.get("launch") else "start", tr.n - 1: "end"}
    why = {}
    for s in seams:
        if not (ds[0] < s < ds[-1]):
            continue
        k = int(np.argmin(np.abs(tr.t - hf.engine_days(s))))
        anchors.setdefault(k, "seam")
    for z in zones:
        if z["pass"]:
            continue          # a pass keeps its closest approach only (below), no fix chain edges
        for d in (z["d0"], z["d1"]):
            anchors.setdefault(idx_of[d], "flyby")
    for ca in cas:
        if ca["idx"] > 0:          # the Earth zone at launch is not a flyby
            anchors[ca["idx"]] = "flyby"
    for a in plan_anchors(c, auto):
        k = int(np.argmin(np.abs(tr.t - hf.engine_days(hf.utc(a["t"])))))
        anchors[k] = a["why"]
    # Perihelia as events (plan "perihelia": {"maxAU": ...}): each local minimum of
    # the Sun distance inside maxAU (Parker's numbered solar encounters). Sample
    # nearest the minimum; outside flyby zones and the launch window.
    if c.get("perihelia"):
        r = np.linalg.norm(tr.p, axis=1)
        lim = c["perihelia"]["maxAU"] * hf.AU_KM
        for k in range(1, tr.n - 1):
            if r[k] < lim and r[k] <= r[k - 1] and r[k] < r[k + 1] and not zone_mask[k] and not launch_win[k]:
                anchors.setdefault(k, "perihelion")
    # Kernel seams with a jump (detect_burns kind 'seam'): both samples either
    # side are fixes, and no coast crosses the jump.
    seam_fix = []
    for b in burns:
        if b["kind"] == "seam":
            i0 = int(np.searchsorted(jd, b["jd0"] - 1e-9))
            i1 = int(np.searchsorted(jd, b["jd1"] - 1e-9))
            for k in (i0, i1):
                anchors.setdefault(k, "seam")
            seam_fix.append((i0, i1))
    # A stay: the last sample before it and the first after are fixes, and nothing flies between them.
    for a, b in stay_gaps(c):
        i0, i1 = idx_of[a], idx_of[b]
        if i1 != i0 + 1:
            raise SystemExit(f"pull_horizons: samples left inside the stay {a:%Y-%m-%d} .. {b:%Y-%m-%d}")
        anchors[i0], anchors[i1] = "arrival", "departure"
        seam_fix.append((i0, i1))
    # The plan's breaks: the same (build_cruise_flight leaves the leg between the two out).
    for b in BREAKS:
        anchors[b["i0"]] = anchors[b["i1"]] = "seam"
        speed_on[b["i0"]:b["i1"] + 1] = False
        seam_fix.append((b["i0"], b["i1"]))
    burn_fix = []
    kicks, kick_fail = [], []
    use_kicks = getattr(args, "coast", False) and getattr(args, "kicks", True)
    for b in ([] if use_kicks else big):
        i0 = int(np.searchsorted(jd, b["jd0"] - 1e-9))
        i1 = int(np.searchsorted(jd, b["jd1"] - 1e-9))
        for k in (i0, i1):
            anchors[k] = "burn"
        speed_on[i0:i1 + 1] = False
        burn_fix.append((i0, i1, b))
    # Coast mode with kicks (default; user 2026-12-21: "model burns as physics"):
    # every burn is fitted as an instantaneous kick against the engine's own coast
    # (tools/coast_kicks.py); one that fits needs no fixes, one that doesn't keeps
    # its bracket below.
    if use_kicks:
        kicks, kick_fail = burn_kicks(args, c, tr, pull, ds, jd, burns, thr_ms, floor_ms, zone_mask | flyby_mask(arrival=False), launch_win,
                                      seam_fix, bounds)
        for f in kick_fail:
            i0, i1 = f["i0"], f["i1"]
            if f.get("jump"):       # the path breaks at a jump only where a coast misses because of it (the engine loop, below)
                speed_on[i0:i1 + 1] = False
                continue
            for k in (i0, i1):
                anchors[k] = "seam" if f["join"] else "burn"
            speed_on[i0:i1 + 1] = False
            if f["join"]:
                seam_fix.append((i0, i1))
            else:
                burn_fix.append((i0, i1, f["b"]))
        for q in kicks:
            speed_on[q["_i0"]:q["_i1"] + 1] = False
    # Coast mode: a coast cannot absorb a burn it does not model, so every burn is an
    # event. Detected impulsive steps over the detector's threshold (no finer refetch
    # below --burn-anchor-ms), and published manoeuvre dates (plan "burnsAt": [{t, src,
    # name}]) bracketed by the detected step of any kind within a day, or +-6 h.
    if getattr(args, "coast", False) and not use_kicks:
        spans = [(b["jd0"], b["jd1"], b) for b in burns if b["kind"] == "impulsive" and thr_ms <= b["dv_ms"] < args.burn_anchor_ms]
        for m in c.get("burnsAt", []):
            j = hf.jd_utc(hf.utc(m["t"]))
            near = [b for b in burns if b["kind"] != "seam" and b["jd0"] - 1 <= j <= b["jd1"] + 1]
            j0, j1 = (min(b["jd0"] for b in near), max(b["jd1"] for b in near)) if near else (j - 0.25, j + 0.25)
            spans.append((j0, j1, {"kind": "published", **m, "jd0": j0, "jd1": j1,
                                   "dv_ms": float(sum(b["dv_ms"] for b in near)), "detected": len(near)}))
        for j0, j1, b in spans:
            i0 = max(0, int(np.searchsorted(jd, j0 - 1e-9)) - (0 if b["kind"] == "impulsive" else 1))
            i1 = min(tr.n - 1, int(np.searchsorted(jd, j1 - 1e-9)) + (0 if b["kind"] == "impulsive" else 1))
            if any(a0 <= i0 and i1 <= a1 for a0, a1, _ in burn_fix):
                continue
            for k in (i0, i1):
                anchors[k] = "burn"
            speed_on[i0:i1 + 1] = False
            burn_fix.append((i0, i1, b))
        log(f"coast mode: {len(spans)} more burns bracketed ({len(c.get('burnsAt', []))} published dates)")
    log(f"cruise: {tr.n} samples, {len(zones)} zones, {len(big)} burns >= {args.burn_anchor_ms} m/s, {len(seams)} seams")
    pts, hz = hf.place_fixes(tr, anchors.keys(), bounds, speed_on, log=log)

    # Coast placement (--coast; TODO §0, user 2026-12-20: "lock down the physics
    # and use the engine as much as possible, with event dates as anchors, and
    # then added waypoints in between only when needed"): between anchors, where
    # no flyby zone, launch window or bracketed burn lies, the engine's n-body
    # coast legs (light law, thrust, mass from the flight's `physical`) replace
    # the two-body fix chain; a coast over the bound gets a midway fix at its
    # worst sample, flagged provisional (retested at each engine bump by
    # tools/check_provisional_fixes.py).
    blocked = zone_mask | launch_win
    for i0, i1, _b in burn_fix:
        blocked[i0 + 1:i1] = True
    seam_cut = np.zeros(tr.n, bool)      # a coast may not span (i0, i1) of a seam jump
    for i0, i1 in seam_fix:
        seam_cut[i0 + 1:i1 + 1] = True
    coast = set()
    provisional = {}
    predicted_miss = []
    fit_thru = (pull.header or {}).get("fitThrough")
    # Bound mode "event": a planning prediction gets event fixes only; its coast misses are reported.
    fit_end = hf.utc(fit_thru) + dt.timedelta(days=1) if (fit_thru and bounds.mode == "event") else None
    if getattr(args, "coast", False):
        def free(a, b):        # the open stretch a..b touches no zone, launch window, burn or seam jump
            return not blocked[a + 1:b].any() and not (blocked[a] and blocked[b]) and not seam_cut[a + 1:b + 1].any()
        keep = sorted(set(anchors) | {i for k, i in enumerate(pts) if
                      (k > 0 and not free(pts[k - 1], i)) or (k + 1 < len(pts) and not free(i, pts[k + 1]))})
        log(f"coast placement: {len(pts)} two-body fixes -> {len(keep)} kept (anchors and zone/burn chains)")
        cause = np.where(zone_mask, "zone", np.where(launch_win, "launch", np.where(blocked, "burn", "")))
        k = 0
        while k < tr.n:
            if cause[k]:
                j = k
                while j + 1 < tr.n and cause[j + 1] == cause[k]:
                    j += 1
                log(f"  no coast {hf.iso(ds[k])} .. {hf.iso(ds[j])} ({cause[k]})")
                k = j + 1
            else:
                k += 1
        pts = keep
        coast = {(a, b) for a, b in zip(pts, pts[1:]) if free(a, b)}

    # the record's position jumps as sample pairs either side (the data check), for coasts that miss
    jump_at = []
    for j0, j1, km, ms in all_jumps(args.flight) if coast else []:
        i0, i1 = int(np.searchsorted(jd, j0 + 1e-9, "right")) - 1, int(np.searchsorted(jd, j1 - 1e-9))
        if j0 == j1:
            i0, i1 = int(np.searchsorted(jd, j0 - 1e-9)) - 1, int(np.searchsorted(jd, j0 - 1e-9))
        if 0 <= i0 < i1 < tr.n and not blocked[i0:i1 + 1].any() and not seam_cut[i0 + 1:i1 + 1].any():
            jump_at.append((km, ms, i0, i1))

    # Engine verification loop: write the candidate, run the engine at every
    # truth time, add a fix at the worst sample of any leg over a bound.
    legs_after = flight["legs"][tour_start(flight, plan):]
    res = None
    # A pass that only gives kicks their fixes back or break at jumps doesn't count against --max-engine-iter (up to 5x it).
    it = spent = 0
    while spent < args.max_engine_iter and it < 5 * args.max_engine_iter:
        cand = build_cruise_flight(flight, plan, tr, pts, ds, legs_after, anchors, cas=cas, coast=coast)
        res = engine_errors(args.flight, cand, tr, bounds, speed_on, pts)
        over = [lg for lg in res["legs"] if lg["ratio"] > 1 and lg["kind"] != "launch"
                and not any(m["from"] == lg["from"] for m in predicted_miss)]
        it += 1
        log(f"engine pass {it}: {len(pts)} fixes ({len(coast)} coast legs), {len(over)} legs over a bound")
        if not over:
            break
        spent += 0 if all(lg["kind"] == "coast" and (any(
            lg["pair"][0] <= q["_i0"] and q["_i1"] <= lg["pair"][1] and q["fitKm"] >= args.kick_demote * q["_lb"]
            for q in kicks) or any(lg["pair"][0] <= i0 and i1 <= lg["pair"][1] for _, _, i0, i1 in jump_at)) for lg in over) else 1
        for lg in over:
            k = lg["worstIdx"]
            if k in pts:
                continue
            # A coast over the bound that crosses a position jump of the record: break the path there (the largest jump
            # first), before any midway fix, predictions included. Each coast then stays inside one orbit solution.
            if lg["kind"] == "coast":
                a, b = lg["pair"]
                # what the jump can be to this coast: its own size, and its velocity step carried to the farther end
                inside = [(km + ms * 86.4 * max(tr.t[i0] - tr.t[a], tr.t[b] - tr.t[i1]), km, i0, i1)
                          for km, ms, i0, i1 in jump_at if a <= i0 and i1 <= b and (i0, i1) != (a, b)]
                inside = [q for q in inside if q[0] >= JUMP_SHARE * lg["maxKm"]]
                if inside:
                    _, km, i0, i1 = max(inside)
                    anchors.setdefault(i0, "seam")
                    anchors.setdefault(i1, "seam")
                    seam_fix.append((i0, i1))
                    pts += [i for i in (i0, i1) if i not in pts]
                    coast.discard((a, b))
                    coast |= {(u, v) for u, v in ((a, i0), (i1, b)) if u < v}
                    log(f"  break at the {km:,.1f} km jump {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}: coast {hf.iso(ds[a])} .. "
                        f"{hf.iso(ds[b])} missed by {lg['maxKm']:,.1f} km ({lg['ratioPosTiming']:.2f} of the bound)")
                    continue
            # a planning prediction keeps its event fixes only: the miss is reported, no fix added
            if lg["kind"] == "coast" and fit_end is not None and ds[k] >= fit_end:
                predicted_miss.append({"from": lg["from"], "to": lg["to"], "maxKm": round(lg["maxKm"], 1),
                                       "timingS": round(lg["timingS"], 1), "ofBound": round(lg["ratioPosTiming"], 3)})
                log(f"  predicted coast {lg['from']} .. {lg['to']} misses by {lg['maxKm']:,.1f} km "
                    f"({lg['ratioPosTiming']:.2f} of the bound, timing {lg['timingS']:+.1f} s): kept, no fix (planning prediction)")
                continue
            # A coast over the bound with a kick in it whose fit left a miss of at least --kick-demote
            # of the bound: that burn is not modelled within the bound, so it gets its fixes back
            # (the kick with the largest miss first; other causes get a provisional fix as before).
            if lg["kind"] == "coast" and kicks:
                a, b = lg["pair"]
                kin = [q for q in kicks if a <= q["_i0"] and q["_i1"] <= b and q["fitKm"] >= args.kick_demote * q["_lb"]]
                if kin:
                    grp = max(kin, key=lambda q: q["fitKm"])["_grp"]
                    qs = [q for q in kicks if q["_grp"] == grp]
                    i0, i1 = min(q["_i0"] for q in qs), max(q["_i1"] for q in qs)
                    for q in qs:
                        kicks.remove(q)
                    gone = {q["t"] for q in qs}
                    th = PHYSICAL["thrust"]
                    th["kicks"] = [q for q in th["kicks"] if q["t"] not in gone]
                    th["kickFit"]["count"] = sum(1 for q in th["kicks"] if "timeFrom" in q)
                    q = qs[0]
                    kick_fail.append({"i0": i0, "i1": i1, "b": q["_b"], "kind": q["kind"], "name": q.get("name"), "n": q.get("n"),
                                      "why": f"the coast {hf.iso(ds[a])} .. {hf.iso(ds[b])} misses by {lg['maxKm']:,.1f} km "
                                             f"({lg['ratioPosTiming']:.2f} of the bound) with it; its fit left {q['fitKm']:,.1f} km"})
                    log(f"  kick {', '.join(sorted(gone))} back to fixes: coast {hf.iso(ds[a])} .. {hf.iso(ds[b])} missed by "
                        f"{lg['maxKm']:,.1f} km ({lg['ratioPosTiming']:.2f} of the bound); the kick's fit left {q['fitKm']:,.1f} km")
                    anchors[i0] = anchors[i1] = "burn"
                    burn_fix.append((i0, i1, q["_b"]))
                    blocked[i0 + 1:i1] = True
                    pts += [i for i in (i0, i1) if i not in pts]
                    coast.discard((a, b))
                    coast |= {(u, v) for u, v in ((a, i0), (i1, b)) if u < v}
                    continue
            pts.append(k)
            hz[k] = tr.horizon(k, bounds, speed_on)[1]
            if lg["kind"] == "coast":
                coast.discard((a, b))
                coast |= {(a, k), (k, b)}
                provisional[k] = {"missKm": round(lg["maxKm"], 1), "alongKm": round(lg["alongKm"], 1),
                                  "crossKm": round(lg["crossKm"], 1), "timingS": round(lg["timingS"], 1),
                                  "ratio": round(lg["ratioPosTiming"], 3), "coast": [a, b]}
                log(f"  provisional fix {hf.iso(ds[k])}: coast {hf.iso(ds[a])} .. {hf.iso(ds[b])} missed by "
                    f"{lg['maxKm']:,.1f} km ({lg['ratioPosTiming']:.2f} of the bound, timing {lg['timingS']:+.1f} s)")
        pts = sorted(pts)
    else:
        log(f"STOPPED after {it} passes with {len(over)} legs still over the bound at the last one: rerun with a larger --max-engine-iter")

    # Midway fixes are added one at a time and never taken back, so a later fix, or a kick given back
    # its fixes, can leave an earlier one unneeded: drop each in turn (join its two coasts) and keep it
    # out when no leg goes over the bound, until nothing changes. The kept ones record the miss of the
    # joined coast, which is what tools/check_provisional_fixes.py retests.
    def over_legs(r):
        return {(lg["from"], lg["to"]) for lg in r["legs"] if lg["ratio"] > 1 and lg["kind"] != "launch"}

    changed = bool(provisional)
    while changed:
        changed = False
        base = over_legs(engine_errors(args.flight, build_cruise_flight(
            flight, plan, tr, pts, ds, legs_after, anchors, cas=cas, coast=coast), tr, bounds, speed_on, pts))
        for k in sorted(provisional):
            a = next((u for u, v in coast if v == k), None)
            b = next((v for u, v in coast if u == k), None)
            if a is None or b is None:
                continue
            t_pts = [i for i in pts if i != k]
            t_coast = (coast - {(a, k), (k, b)}) | {(a, b)}
            r = engine_errors(args.flight, build_cruise_flight(
                flight, plan, tr, t_pts, ds, legs_after, anchors, cas=cas, coast=t_coast), tr, bounds, speed_on, t_pts)
            lg = next(lg for lg in r["legs"] if lg["kind"] == "coast" and tuple(lg["pair"]) == (a, b))
            joined = (lg["from"], lg["to"])
            if lg["ratio"] <= 1 and not (over_legs(r) - base):
                log(f"  provisional fix {hf.iso(ds[k])} no longer needed: coast {hf.iso(ds[a])} .. {hf.iso(ds[b])} "
                    f"is {lg['ratioPosTiming']:.2f} of the bound without it")
                pts, coast, changed = t_pts, t_coast, True
                del provisional[k]
                base -= {joined}
            else:
                provisional[k] = {"missKm": round(lg["maxKm"], 1), "alongKm": round(lg["alongKm"], 1),
                                  "crossKm": round(lg["crossKm"], 1), "timingS": round(lg["timingS"], 1),
                                  "ratio": round(lg["ratioPosTiming"], 3), "coast": [a, b]}
    forces = []
    if provisional and getattr(args, "forces", False):
        pts, coast, forces = push_not_fix(args, tr, pts, coast, provisional, jump_steps=all_jumps(args.flight), bounds=bounds, fly=lambda p, c: engine_errors(
            args.flight, build_cruise_flight(flight, plan, tr, p, ds, legs_after, anchors, cas=cas, coast=c), tr, bounds, speed_on, p), over=over_legs)
    for i in pts:
        if i not in anchors:
            why[i] = "provisional" if i in provisional else ("drift" if hz.get(i, 0) < 60 else "fit")
    for i, w in anchors.items():
        why[i] = w
    return {"pull": pull, "track": tr, "pts": pts, "horizons": hz, "why": why, "zones": zones, "cas": cas, "tH": t_h,
            "burns": burns, "bigBurns": burn_fix, "floorMs": floor_ms, "thrMs": thr_ms, "engine": res,
            "candidate": cand, "bounds": bounds, "speedOn": speed_on, "ds": ds, "coast": coast, "provisional": provisional,
            "predictedMiss": predicted_miss, "kicks": kicks, "kickFail": kick_fail, "forces": forces}


def push_not_fix(args, tr, pts, coast, provisional, jump_steps, bounds, fly, over):
    """Each run of midway fixes, replaced by a push that explains the miss where there is one (tools/unknown_force.py).
    fly(pts, coast): engine_errors of that placement; over: its legs over the bound. Returns (pts, coast, forces); `provisional`
    loses the fixes replaced, the others get the reason ("noForce"). PHYSICAL gets the pushes."""
    import coast_kicks as ck
    ends, runs = dict(coast), []
    for a in sorted(ends):
        if a not in provisional and ends[a] in provisional:
            run = [a, ends[a]]
            while run[-1] in provisional and run[-1] in ends:
                run.append(ends[run[-1]])
            if run[-1] not in provisional:
                runs.append(run)
    forces = []
    base = over(fly(pts, coast))
    for run in runs:
        def attempt(i, j, lo, hi):
            a, b = run[lo + 1], run[hi + 1]  # noqa: B023
            pull = PULL_ROWS["cruise"]
            with ck.Engine() as eng:       # closed before `fly`, which opens its own
                c = uf.Coast(eng.page, json.loads(json.dumps(PHYSICAL)), tr.ds[a:b + 1], [raw_pos(pull, d) for d in tr.ds[a:b + 1]],
                             [raw_vel(pull, d) for d in tr.ds[a:b + 1]], bounds, jump_steps,
                             None if tr.enc_km is None else tr.enc_km[a:b + 1])
                r = c.explain(uf.FIX_NUMBERS * (j - i + 1) - 1)
                if eng.errors:
                    raise RuntimeError("engine page errors: " + "; ".join(eng.errors))
            what = f"{hf.iso(tr.ds[a])} .. {hf.iso(tr.ds[b])}, {j - i + 1} midway fix{'es' if j > i else ''}"
            if not r["explained"]:
                log(f"  no unknown force: {what}: {r['why']}")
                if i == j:
                    provisional[run[i + 1]]["noForce"] = r["why"]  # noqa: B023
                return r
            # the whole flight with it, at every row: the pushes, and the fixes out
            nonlocal pts, coast
            was = json.loads(json.dumps(PHYSICAL))
            new = uf.add(was, r["pushes"], c.path, {"fitKm": r["missKmAfter"]})
            th = new.get("thrust")
            if th and any(p["form"] == "step" for p in r["pushes"]):
                kf = th.setdefault("kickFit", {"tool": "pull_horizons.py --coast (tools/unknown_force.py)", "engine": hf.engine_version(),
                                               "how": "steps found where a coast misses the record (calculated.unknownForces)"})
                kf["count"] = sum(1 for q in th["kicks"] if "timeFrom" in q)
            PHYSICAL.clear()
            PHYSICAL.update(new)
            mid = run[i + 1:j + 2]  # noqa: B023
            t_pts = [k for k in pts if k not in mid]
            t_coast = {(u, v) for u, v in coast if u not in mid and v not in mid} | {(a, b)}
            now = over(fly(t_pts, t_coast)) - base  # noqa: B023
            if now:
                PHYSICAL.clear()
                PHYSICAL.update(was)
                r = {**r, "explained": False, "why": "with it the whole flight's check has a leg over the bound"}
                log(f"  no unknown force: {what}: {r['why']} ({', '.join(' .. '.join(q) for q in sorted(now))})")
                if i == j:
                    provisional[mid[0]]["noForce"] = r["why"]
                return r
            pts, coast = t_pts, t_coast
            for k in mid:
                del provisional[k]
            forces.append({"coast": [a, b], "replaced": len(mid), **{k: r[k] for k in ("numbers", "missKmBefore", "missKmAfter", "ofBoundBefore", "ofBoundAfter",
                                                                                     "ofBoundLeftOut", "cut")}, "pushes": r["records"]})
            log(f"  unknown force in place of {what}: misses {r['missKmBefore']:,.1f} -> {r['missKmAfter']:,.1f} km ({r['ofBoundAfter']:.2f} of the bound)")
            for q in r["records"]:
                log("    " + uf.say(q))
            return r
        uf.replace_run(len(run) - 2, attempt)
    # a fix replaced lengthens its neighbours' coasts
    before, after = {b: a for a, b in coast}, dict(coast)
    for f in forces:
        f["coast"] = [max(k for k in pts if k <= f["coast"][0]), min(k for k in pts if k >= f["coast"][1])]
    for k, v in provisional.items():
        a, b = before[k], after[k]
        if v["coast"] != [a, b]:
            r = fly([q for q in pts if q != k], (coast - {(a, k), (k, b)}) | {(a, b)})
            lg = next(lg for lg in r["legs"] if lg["kind"] == "coast" and tuple(lg["pair"]) == (a, b))
            v.update(missKm=round(lg["maxKm"], 1), alongKm=round(lg["alongKm"], 1), crossKm=round(lg["crossKm"], 1),
                     timingS=round(lg["timingS"], 1), ratio=round(lg["ratioPosTiming"], 3), coast=[a, b])
    return pts, coast, forces


NOSTEP = []      # burns the engine's coast explains (no step left to fit): reported, no kick, no fixes


def fix_kind(d, fit_end, predicted):
    """'predicted' inside a plan's predicted stretch, or after the header's fit-through date. Up to the end of the last
    listed stretch the plan's list decides alone, so tracking that came back after that date stays 'tracked' (STEREO-B's
    2016 recovery, two years after its fit-through date)."""
    if any(a <= d < b for a, b in predicted):
        return "predicted"
    listed = bool(predicted) and d < max(b for _, b in predicted)
    return "predicted" if fit_end and d >= fit_end and not listed else "tracked"


def mark_approximate(legs, pull):
    """Legs that end in a file not fitted to tracking are drawn dashed, as an estimate (files.json: "approximate")."""
    for g in legs:
        if g.get("type") == "lambert" and isinstance(g.get("toBody"), dict) and g["toBody"].get("fix") and g.get("arrivalDate") and pull.is_approximate(hf.utc(g["arrivalDate"])):
            g["estimate"] = True


def is_join(kick, seconds):
    """A position jump across the bracket larger than its whole velocity step could make in that time: two trajectory
    files joined, not a burn (STEREO-B, 2014-02-05: 671 km across 0.14 m/s and 6 h, which moves a craft 3 km at most)."""
    return kick["gapKm"] > max(1.0, math.hypot(*kick.get("dvMsStep", kick["dvMs"])) * seconds / 1000)


def record_jumps(flight, folder=None):
    """[(from, to)] JD UTC where the Horizons data check found the craft's position jumping: solution jumps inside a file,
    and file joins that move it by over 10 m (data/horizons-check/<flight>/flags.json; [] if the craft isn't checked yet).
    No burn is ever fitted there, published or not (user, 2026-12-22: "don't do burns on position jumps ... We can't fill in
    gaps we don't have data to support")."""
    return [(a, b) for a, b, *_ in cr.jumps(flight, folder)]


def in_refit(stretches, j0, j1, gone=()):
    """Whether a burn between two dates (JD) lies in a stretch tools/thrust_refit.py fitted from one end to the other
    (physical.thrust.refitted). Its arcs and kicks carry every push in there, small steps too: another kick counts twice.
    Not within a day of a kick taken out of it (gone: UTC times, physical.thrust.takenOut): a real burn beside a position
    jump was in that kick, and went with it (BepiColombo, 2023-05-19: 3.4 m/s, three hours before a jump)."""
    if any(j0 - 1 <= hf.jd_utc(hf.utc(t)) <= j1 + 1 for t in gone or []):
        return False
    return any(hf.jd_utc(hf.utc(a)) <= j0 and j1 <= hf.jd_utc(hf.utc(b)) for a, b in stretches or [])


def kicks_on_jumps(kicks, jumps, days=0.5, share=1 / 3, same=0.1):
    """The times of another tool's kicks that are, in a third or more, the velocity step of a position jump within half a
    day. The path breaks there, so the kick would count the step twice; a real burn beside the jump is fitted afresh.
    Up to twice as far, a kick of the jump's own size (within a tenth) is its step too: daily fits put it up to a day off
    (Deep Space 1, 1999-11-04: 5.80 m/s, a day after a jump of 5.75)."""
    out = []
    for q in kicks:
        j = hf.jd_utc(hf.utc(q["t"]))
        v = math.hypot(*q["dvMs"])
        if any(a - days <= j <= b + days and ms >= share * v or a - 2 * days <= j <= b + 2 * days and abs(ms - v) <= same * v for a, b, _, ms in jumps):
            out.append(q["t"])
    return out


def on_jump(jumps, j0, j1):
    """True where the bracket j0..j1 (JD UTC) holds a position jump of the record."""
    return any(a < j1 and b > j0 or a == b and j0 <= a <= j1 for a, b in jumps)


def burn_window(steps, share=0.1, along=0.9):
    """(first, last) of the intervals a burn fills: the largest velocity step and its neighbours that push the same way
    (cosine over `along`) with at least `share` of it. None when it doesn't stand out: its net push is under 3 times the
    largest step outside it. steps: [[r, t, n] m/s] over consecutive intervals."""
    a = np.asarray(steps, float)
    size = np.linalg.norm(a, axis=1)
    k = int(np.argmax(size))
    same = lambda i: size[i] >= share * size[k] and a[i] @ a[k] >= along * size[i] * size[k]
    lo = hi = k
    while lo > 0 and same(lo - 1):
        lo -= 1
    while hi + 1 < len(a) and same(hi + 1):
        hi += 1
    rest = np.concatenate([size[:lo], size[hi + 1:]])
    net = float(np.linalg.norm(a[lo:hi + 1].sum(axis=0)))
    return (lo, hi) if net > 0 and (not len(rest) or net > 3 * rest.max()) else None


def burn_kicks(args, c, tr, pull, ds, jd, burns, thr_ms, floor_ms, zone_mask, launch_win, seam_fix, bounds):
    """Every burn the coast placement would bracket, fitted as a kick (tools/coast_kicks.py).

    Candidates: the detector's impulsive steps (any size over its threshold), the plan's
    published manoeuvres (burnsAt: they name the step within a day, or get a span of their
    own), and the entries of --kick-list (an operator's dated list: they name the step they
    fall on, or get a span of their own when the data show a step there). A burn already
    modelled by physical.thrust (a kick or arc from another tool, e.g. tools/thrust_model.py)
    is left to it. Returns (kicks, failures); the kicks go into PHYSICAL["thrust"]["kicks"]
    with provenance, the failures keep their fixes."""
    import copy
    import coast_kicks as ck
    n = tr.n
    blocked = zone_mask | launch_win
    th0 = PHYSICAL.get("thrust")
    if th0 and th0.get("frame", "rtn") != "rtn":
        sys.exit("pull_horizons: kicks are fitted in the rtn frame; physical.thrust.frame is " + th0["frame"])
    if th0:     # kicks a previous run of this tool fitted are fitted again; others (another tool's) are kept
        th0["kicks"] = [q for q in th0.get("kicks", []) if "timeFrom" not in q]
        off = kicks_on_jumps(th0["kicks"], all_jumps(args.flight))
        if off:             # a thrust model fitted to the served record: the break carries that step now
            th0["kicks"] = [q for q in th0["kicks"] if q["t"] not in off]
            th0["takenOut"] = sorted({*th0.get("takenOut", []), *off})
            th0["how"] = th0.get("how", "") + "; kicks on position jumps of the record taken out: " + ", ".join(off)
            log(f"  {len(off)} modelled kicks are the record's own position jumps: taken out ({', '.join(off)})")
        if not (th0["kicks"] or th0.get("arcs") or th0.get("rows")):
            th0 = PHYSICAL.pop("thrust") and None       # nothing but this tool's own: the engine takes no empty thrust
    phys_in = copy.deepcopy(PHYSICAL)
    t_jd = lambda iso: hf.jd_utc(hf.utc(iso))
    have = [t_jd(q["t"]) for q in (th0 or {}).get("kicks", [])]
    # half a day wider: arcs are fitted to daily positions, so a last short firing hours past an arc's end is in it already
    have_arcs = [(t_jd(a) - 0.5, t_jd(b) + 0.5) for arc in (th0 or {}).get("arcs", []) for a, b in arc["on"]]
    idx = lambda j: int(np.searchsorted(jd, j - 1e-9))

    cands = [{"i0": idx(b["jd0"]), "i1": idx(b["jd1"]), "b": b, "kind": "step", "timeFrom": "residuals"}
             for b in burns if b["kind"] == "impulsive" and b["dv_ms"] >= thr_ms]
    pub_jd = [t_jd(m["t"]) for m in c.get("burnsAt", [])]
    for m in c.get("burnsAt", []):
        j = t_jd(m["t"])
        # a detected step near the date takes its name; another published manoeuvre's candidate never does
        near = [x for x in cands if x["b"]["jd0"] - 1 <= j <= x["b"]["jd1"] + 1 and x["kind"] != "manoeuvre"]
        for x in near:
            x.update(kind="manoeuvre", name=m["name"], src=m["src"], timeFrom="published", pubT=m["t"])
        if near:
            continue
        other = [b for b in burns if b["kind"] not in ("seam", "impulsive") and b["jd0"] - 1 <= j <= b["jd1"] + 1]
        # A detected span over 2 days brackets nothing (the two-body residuals read a craft in Earth's well
        # as one "continuous" burn for weeks: STEREO-A, 2006-10-29 .. 12-14): the published day is the bracket,
        # half a day wider either side (a published date can be a local one: Parker's TCM-01, "2018-08-19",
        # burned 2018-08-20 06:09 UTC), less where another published date is within 2 days (STEREO-A's
        # engineering burn 1 and A1, two days apart), so no two brackets meet.
        wide = [b for b in other if b["jd1"] - b["jd0"] > 2.0]
        other = [b for b in other if b["jd1"] - b["jd0"] <= 2.0]
        if other:
            j0, j1 = min(b["jd0"] for b in other), max(b["jd1"] for b in other)
        elif wide:
            d0 = dt.datetime.combine(hf.utc(m["t"]).date(), dt.time(), UTC)
            gap = min([abs(q - j) for q in pub_jd if abs(q - j) > 1e-6] + [9.0])
            w = max(0.0, min(0.5, (gap - 1) / 2 - 0.25))
            j0, j1 = hf.jd_utc(d0) - w, hf.jd_utc(d0 + dt.timedelta(days=1)) + w
        else:
            j0, j1 = j - 0.25, j + 0.25
        cands.append({"i0": max(0, idx(j0) - 1), "i1": min(n - 1, idx(j1) + 1), "kind": "manoeuvre", "name": m["name"],
                      "src": m["src"], "timeFrom": "published", "day": hf.utc(m["t"]).date() if other or wide else None,
                      "b": {"kind": "published", **m, "jd0": j0, "jd1": j1, "dv_ms": float(sum(b["dv_ms"] for b in other)),
                            "detected": len(other)}})
    # The detector knows the Sun's pull only, so a burn soon after a flyby is lost in the planet's (Lucy, 2024-12-23,
    # 4.05 m/s, ten days after Earth). The data check flies the planets too: its burns the detector lacks go in here.
    for e in cr.burns(args.flight) if getattr(args, "checked", False) else []:
        i0, i1 = max(0, int(np.searchsorted(jd, e["jd0"] + 1e-9, "right")) - 1), idx(e["jd1"])
        if i1 <= i0:
            i1 = i0 + 1
        if i1 >= n or blocked[i0:i1 + 1].any() or any(jd[x["i0"]] - 0.25 <= jd[i1] and jd[i0] <= jd[x["i1"]] + 0.25 for x in cands):
            continue
        cands.append({"i0": i0, "i1": i1, "kind": "step", "timeFrom": "residuals",
                      "b": {"kind": "checked", "jd0": float(jd[i0]), "jd1": float(jd[i1]), "dv_ms": e["dvMs"]}})
        log(f"  burn from the data check, not seen by the detector: {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}, {e['dvMs']:.3f} m/s")
    # bad[k]: the interval (k, k+1) can't be crossed by a check (zone, launch, seam jump, a burn)
    bad = np.zeros(max(n - 1, 0), bool)
    bad |= blocked[:-1] | blocked[1:]
    for s0, s1 in seam_fix:
        bad[s0:max(s1, s0 + 1)] = True
    for x in cands:
        bad[x["i0"]:max(x["i1"], x["i0"] + 1)] = True
    jump_steps = all_jumps(args.flight)
    jumps = [q[:2] for q in jump_steps]
    for a, b in jumps:          # nothing is fitted or checked across a position jump
        bad[max(0, int(np.searchsorted(jd, a, "right")) - 1):min(n - 1, idx(b))] = True
    listed = ck.read_list(args.kick_list) if getattr(args, "kick_list", None) else []
    list_min = args.kick_min_ms if args.kick_min_ms is not None else max(0.01, 3 * floor_ms)
    for e in listed:
        j = hf.jd_utc(e["t"])
        near = [x for x in cands if jd[x["i0"]] - 1 <= j <= jd[x["i1"]] + 1 and x["kind"] != "manoeuvre" and "n" not in x]
        if near:
            x = min(near, key=lambda x: abs(j - 0.5 * (jd[x["i0"]] + jd[x["i1"]])))
            inside = e["minute"] and jd[x["i0"]] <= j <= jd[x["i1"]]
            x.update(kind="unload", n=e["n"], timeFrom="list" if inside else ("list-day" if not e["minute"] else "residuals"))
            if inside:
                x["hint"] = hf.iso(e["t"])
            elif e["minute"]:
                x["listT"] = hf.iso(e["t"])
            continue
        if e["minute"]:
            i0 = int(np.searchsorted(jd, j, "right")) - 1
            i1 = i0 + 1
        else:
            d0 = e["t"].replace(hour=0, minute=0)
            i0 = int(np.searchsorted(jd, hf.jd_utc(d0), "right")) - 1
            i1 = idx(hf.jd_utc(d0 + dt.timedelta(days=1)))
        if i0 < 0 or i1 >= n or blocked[i0:i1 + 1].any() or bad[i0:i1].any():
            log(f"  listed burn {hf.iso(e['t'])} (n {e['n']}): no quiet span around it (zone, launch, seam or another burn); skipped")
            continue
        x = {"i0": i0, "i1": i1, "kind": "unload", "n": e["n"], "timeFrom": "list" if e["minute"] else "list-day",
             "listOnly": True, "b": {"kind": "listed", "jd0": float(jd[i0]), "jd1": float(jd[i1]), "dv_ms": 0.0}}
        if e["minute"]:
            x["hint"] = hf.iso(e["t"])
        cands.append(x)
        bad[i0:i1] = True
    cands.sort(key=lambda x: x["i0"])

    def state(i):
        return {"t": hf.iso(ds[i]), "pos": raw_pos(pull, ds[i]), "vel": raw_vel(pull, ds[i])}

    def checks(i0, i1, own=None):
        W, out, bd = args.kick_window, [], bad
        if own:          # a try inside the candidate's own span: its other intervals may be crossed
            bd = bad.copy()
            bd[own[0]:own[1]] = False
            bd[i0:i1] = True
        j = i1 + 1
        while j < n and tr.t[j] - tr.t[i1] <= W and not bd[j - 1]:
            out.append(j)
            j += 1
        j = i0 - 1
        while j >= 0 and tr.t[i0] - tr.t[j] <= W and not bd[j]:
            out.append(j)
            j -= 1
        # at most 12 a side, evenly spread, the farthest kept (6-hourly grids, 10-minute ones around big burns)
        fw, bw = sorted(k for k in out if k > i1), sorted((k for k in out if k < i0), reverse=True)
        thin = lambda s: s if len(s) <= 12 else [s[round(q * (len(s) - 1) / 11)] for q in range(12)]
        return [{"t": hf.iso(ds[k]), "pos": raw_pos(pull, ds[k])} for k in thin(fw) + thin(bw)]

    def local_bound(i):      # km: the smaller of the shape (or position) bound and the timing bound at sample i
        v = float(np.linalg.norm(tr.v[i]))
        return (min(bounds.shape_km, bounds.timing_s * v) if bounds.mode == "event"
                else min(max(bounds.rel_pos * float(np.linalg.norm(tr.p[i])), bounds.floor_km), bounds.timing_s * v))

    def local_tol(i):
        return max(args.kick_tol_km, args.kick_tol * local_bound(i))

    kicks, fails, skipped, nostep = [], [], 0, []
    if not jumps:
        log("  no data check for this craft (tools/horizons_data_check.py): joins are told from burns by the fit alone")
    queue = []
    for x in cands:
        if x["b"]["kind"] != "published" and on_jump(jumps, jd[x["i0"]], jd[x["i1"]]):
            if not x.get("listOnly"):
                fails.append({**x, "join": True, "jump": True, "why": "the record's position jumps here (data check): not flown as a burn"})
            continue
        queue.append(x)
    log(f"  {len(cands) - len(queue)} of {len(cands)} burn candidates sit on a position jump of the record: no kick, "
        f"{len(fails)} breaks")
    with ck.Engine() as eng:
        while queue:
            x = queue.pop(0)
            i0, i1 = x["i0"], x["i1"]
            if in_refit((th0 or {}).get("refitted"), jd[i0], jd[i1], (th0 or {}).get("takenOut")):
                skipped += 1
                log(f"  burn {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}: inside a stretch fitted end to end, its push is in the thrust already")
                continue
            if any(jd[i0] - 0.25 <= h <= jd[i1] + 0.25 for h in have) or any(a < jd[i1] and jd[i0] < b for a, b in have_arcs):
                skipped += 1
                log(f"  burn {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}: modelled by physical.thrust already")
                continue
            chk = checks(i0, i1, own=x.get("own"))
            tol = local_tol(i0)
            tries = [([(i0, i1, x.get("hint"))], chk)]
            if x["kind"] == "manoeuvre" and i1 - i0 > args.kick_max_steps and not x.get("hint"):
                # A published day is a wide bracket: near a perigee the fit can slide along it (STEREO-B's P2, fired
                # 10:03, fitted 11:51 on the far side of perigee, at twice its size). Look at each sample interval first.
                firm = [k for k in range(i0, i1 + 1) if k in (i0, i1) or not (hasattr(pull, "is_rough") and pull.is_rough(ds[k]))]
                st = eng.fit({"physical": phys_in, "checks": [], "lsq": 0,
                              "pairs": [{"A": state(k), "B": state(q)} for k, q in zip(firm, firm[1:])]})
                # an interval the record jumps in shows the jump's step, not the burn's
                w = burn_window([[0, 0, 0] if on_jump(jumps, jd[firm[n]], jd[firm[n + 1]]) else k["dvMs"] for n, k in enumerate(st["kicks"])])
                if w:
                    a, b = firm[w[0]], firm[w[1] + 1]
                    tries.insert(0, ([(a, b, None)], checks(a, b, own=(i0, i1))))
            if 1 < i1 - i0 <= args.kick_max_steps:
                tries.append(([(k, k + 1, None) for k in range(i0, i1)], chk))
            if x.get("day"):     # a published date inside a wider detected span: one kick on that day
                d0 = dt.datetime.combine(x["day"], dt.time(), UTC)
                a = max(i0, int(np.searchsorted(jd, hf.jd_utc(d0), "right")) - 1)
                b = min(i1, idx(hf.jd_utc(d0 + dt.timedelta(days=1))))
                if a < b and (a, b) != (i0, i1):
                    tries.append(([(a, b, None)], checks(a, b, own=(i0, i1))))
            res, why, best, join = None, None, None, False
            for pairs, chk in tries:
                r = eng.fit({"physical": phys_in, "checks": chk, "lsq": args.kick_lsq,
                             "pairs": [{"A": state(a), "B": state(b), "tHint": h} for a, b, h in pairs]})
                win = max([e for _, e in r["fwd"] + r["bwd"]], default=None)
                gap = max(k["gapKm"] for k in r["kicks"])
                r["windowKm"], r["gapKm"], r["pairs"] = win, gap, pairs
                if len(pairs) == 1 and pairs[0][:2] == (i0, i1) and x["b"]["kind"] in ("impulsive", "listed"):
                    join = is_join(r["kicks"][0], (jd[i1] - jd[i0]) * hf.SEC_PER_DAY)
                if win is None:
                    why = "no quiet samples either side to check it"
                elif max(win, gap) <= tol:
                    res = r
                    break
                elif best is None or max(win, gap) < best:
                    best = max(win, gap)
                    why = (f"a kick misses by {max(win, gap):,.1f} km (gap {gap:,.1f}, window {win:,.1f}), tolerance {tol:,.1f} km"
                           + (f"; {len(pairs)} kicks, one per interval" if len(pairs) > 1 else ""))
            # a real burn is in the velocity either side of it; a kick that isn't was made up to close the path
            if res is not None and x["kind"] == "manoeuvre" and any(
                    math.dist(k["dvMs"], k["dvMsStep"]) > 0.5 * math.hypot(*k["dvMs"]) for k in res["kicks"]):
                res, why = None, "the kick that closes the path isn't in the velocity"
                if any(a <= jd[i1] and b >= jd[i0] and ms >= 0.05 for a, b, _, ms in jump_steps):
                    fails.append({**x, "join": True, "jump": True, "why": "its step comes with a position jump of the record (data check): not flown as a burn"})
                    log(f"  {x['kind']} {x.get('name')} {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}: {fails[-1]['why']}")
                    continue
            label = x["kind"] + (f" {x['name']}" if x.get("name") else "") + (f" #{x['n']}" if x.get("n") else "")
            if res is not None:
                dv = max(math.hypot(*k["dvMs"]) for k in res["kicks"])
                if dv < list_min:
                    nostep.append({**x, "dvMs": dv})
                    log(f"  {label} {hf.iso(ds[i0])} .. {hf.iso(ds[i1])} ({x['b'].get('dv_ms', 0):.3f} m/s detected): no step "
                        f"against the engine's coast ({dv * 1000:.1f} mm/s < {list_min * 1000:.0f}); no kick, no fixes")
                    # a published manoeuvre named a step the engine explains: look for it over its whole day
                    if x.get("pubT") and not x.get("dayTry"):
                        d0 = dt.datetime.combine(hf.utc(x["pubT"]).date(), dt.time(), UTC)
                        a = int(np.searchsorted(jd, hf.jd_utc(d0), "right")) - 1
                        b = idx(hf.jd_utc(d0 + dt.timedelta(days=1)))
                        if 0 <= a < b < n and (a, b) != (i0, i1) and not blocked[a:b + 1].any():
                            nostep.pop()
                            queue.insert(0, {**x, "i0": a, "i1": b, "dayTry": True, "hint": None, "own": (a, b),
                                             "b": {**x["b"], "kind": "published", "jd0": float(jd[a]), "jd1": float(jd[b])}})
                    continue
            # a published date is a wide bracket, so it is judged by where its kick lands
            # (or beside it: a step the record takes together with a jump is the jump's, whatever minute the fit gives it)
            if res is not None and (kicks_on_jumps(res["kicks"], jump_steps, days=0.05) or any(
                    on_jump(jumps, hf.jd_utc(hf.utc(k["t"])) - 1e-4, hf.jd_utc(hf.utc(k["t"])) + 1e-4) for k in res["kicks"])):
                fails.append({**x, "join": True, "jump": True, "why": "the record's position jumps where the burn falls (data check): not flown as a burn"})
                log(f"  {label} {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}: the step comes with a position jump of the record; not flown as a burn")
                continue
            # a published burn found days off its date is another burn (STEREO's first engineering burn found A1 again)
            when = x.get("pubT") or (x["b"].get("t") if x["kind"] == "manoeuvre" else None)
            if res is not None and when and not all(-0.5 <= hf.jd_utc(hf.utc(k["t"])) - np.floor(t_jd(when) - 0.5) - 0.5 <= 1.5 for k in res["kicks"]):
                nostep.append({**x, "dvMs": 0.0})
                log(f"  {label} {hf.iso(ds[i0])} .. {hf.iso(ds[i1])}: no step of its own near its date; no kick, no fixes")
                continue
            if res is None:
                fails.append({**x, "why": why, "join": join})
                log(f"  {'a join in the record, not a burn' if join else 'burn NOT a kick'}: {label} {hf.iso(ds[i0])} .. {hf.iso(ds[i1])} ({x['b'].get('dv_ms', 0):.3f} m/s "
                    f"detected): {why}; keeps its fixes")
                continue
            for (a, b, _h), k in zip(res["pairs"], res["kicks"]):
                q = {"t": k["t"], "dvMs": [round(v, 4) for v in k["dvMs"]], "kind": x["kind"], "timeFrom": x["timeFrom"]}
                for f in ("name", "src", "n", "listT"):
                    if x.get(f) is not None:
                        q[f] = x[f]
                q["fitKm"] = round(max(res["windowKm"], k["gapKm"]), 2)
                q["_i0"], q["_i1"], q["_tol"], q["_det"] = a, b, tol, x["b"].get("dv_ms", 0.0)
                q["_lb"], q["_grp"], q["_b"] = local_bound(i0), id(x), x["b"]
                kicks.append(q)
                log(f"  kick {k['t']} {label} ({x['timeFrom']}): dv R {k['dvMs'][0]:+.4f} T {k['dvMs'][1]:+.4f} "
                    f"N {k['dvMs'][2]:+.4f} = {math.hypot(*k['dvMs']):.4f} m/s (detected {x['b'].get('dv_ms', 0):.3f}); "
                    f"gap {k['gapKm']:.2f} km, window {res['windowKm']:.2f} km (tol {tol:.1f}); velocity step alone "
                    f"{math.hypot(*k['dvMsStep']):.4f} m/s"
                    + ("; time at the interval's end" if k["clamped"] else ""))
        if eng.errors:
            raise RuntimeError("engine page errors: " + "; ".join(eng.errors))
    log(f"kicks: {len(kicks)} fitted from {len(cands)} burns ({skipped} modelled already, {len(nostep)} no step against "
        f"the engine's coast, {len(fails)} keep fixes)")
    NOSTEP[:] = [{"from": hf.iso(ds[x["i0"]]), "to": hf.iso(ds[x["i1"]]), "kind": x["kind"], "name": x.get("name"),
                  "n": x.get("n"), "detectedMs": x["b"].get("dv_ms"), "fittedMs": round(x["dvMs"], 5)} for x in nostep]
    if kicks:
        th = PHYSICAL.setdefault("thrust", {"frame": "rtn"})
        new = [{k: v for k, v in q.items() if not k.startswith("_")} for q in kicks]
        if getattr(args, "kick_isp", None):
            for q in new:
                q["isp"] = args.kick_isp
            if PHYSICAL.get("mass"):
                PHYSICAL["mass"] = ck.mass_steps(PHYSICAL["mass"], new, args.kick_isp,
                                                 f"kick at Isp {args.kick_isp:g} s ({args.kick_isp_src})")
        th["kicks"] = sorted(th.get("kicks", []) + new, key=lambda q: q["t"])
        th["kickFit"] = {
            "tool": "pull_horizons.py --coast (tools/coast_kicks.py)", "engine": hf.engine_version(),
            "how": ("each burn an instantaneous delta-v (R, T, N just before) fitted to the Horizons states either side "
                    "against the engine's n-body coast (planets, 1PN, physical.srp and mass); time from timeFrom (list: "
                    "an operator's list to the minute; list-day and published: the date from it, the time from the "
                    "residuals; residuals: a detected step); checked from both sides over the samples within "
                    f"{args.kick_window:g} d, within max({args.kick_tol_km:g} km, {args.kick_tol:g} of the bound) "
                    "(fitKm: the largest miss)"),
            "windowDays": args.kick_window, "tolKm": args.kick_tol_km, "tolOfBound": args.kick_tol, "count": len(new),
            **({"list": args.kick_list_source} if getattr(args, "kick_list", None) else {}),
            **({"isp": args.kick_isp, "ispSrc": args.kick_isp_src} if getattr(args, "kick_isp", None) else
               {"mass": "no step at kicks (no Isp given): physical.mass as it is"})}
    return kicks, fails


def fix_id(prefix, n):
    """This run's own id for a fix. The ~ keeps it apart from the ids already in the file until final_ids settles it."""
    return f"{prefix}{n:03d}~"


def final_ids(old, new):
    """{run id: id to write}: a fix that is already in the file (same target and time) keeps its id; a new one takes
    its own number, or the next free one when an old fix holds it."""
    held = {(f.get("_target"), f["t"]): f["id"] for f in old}
    taken, out = {f["id"] for f in old}, {}
    for f in new:
        fid = held.get((f.get("_target"), f["t"]))
        if fid is None:
            fid = f["id"].rstrip("~")
            m = re.fullmatch(r"([a-z]+)(\d+)", fid)
            n = int(m[2])
            while fid in taken:
                n += 1
                fid = f"{m[1]}{n:03d}"
            taken.add(fid)
        out[f["id"]] = fid
    return out


def with_ids(x, ids):
    """x (any JSON value) with every run id replaced, dictionary keys and running text included."""
    if isinstance(x, dict):
        return {with_ids(k, ids): with_ids(v, ids) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [with_ids(v, ids) for v in x]
    return re.sub(r"\b[a-z]+\d+~", lambda m: ids[m[0]], x) if isinstance(x, str) and "~" in x else x


def spot_check(old, new, target, pull, n, floor_km):
    """Up to n tracked fixes this run did not re-place, against the new pull at the same instant (Sun-centred).
    One that moved more than the floor means the record changed under the kept fixes: a full audit."""
    placed = {f["t"] for f in new}
    row = lambda f: pull.rows.get(round((hf.utc(f["t"]) - hf.EPOCH).total_seconds() * 1000))
    can = [f for f in old if f.get("_target") == target and f.get("kind") == "tracked" and f["t"] not in placed and row(f)]
    pick = [can[i] for i in sorted({round(k * (len(can) - 1) / max(1, n - 1)) for k in range(min(n, len(can)))})]
    moved = [{"id": f["id"], "t": f["t"], "movedKm": round(math.dist(f["pos"], row(f)[2]) * hf.AU_KM, 2)} for f in pick]
    return {"checked": len(pick), "of": len(can), "moved": [m for m in moved if m["movedKm"] > floor_km]}


def build_cruise_flight(flight, plan, tr, pts, ds, legs_after, anchors, ids=None, cas=None, sid=None, coast=()):
    """Launch leg + fix-to-fix Lambert legs, with a gravity_assist marker
    after the leg that ends at each flyby's closest-approach fix: date is
    Horizons' closest approach (to the second), periapsisKm the altitude
    above the mean radius. The engine treats a flyby followed by a fix leg
    as a marker (engine 0.6.2): it names the flyby (destinations, timeline,
    orbit labels) and leaves the drawn path to the fix legs."""
    c = plan["cruise"]
    out = json.loads(json.dumps(flight))
    legs = []
    ids = ids or {i: fix_id("f", n + 1) for n, i in enumerate(pts)}
    pos_au = lambda i: [float(x) for x in (tr.p[i] / hf.AU_KM)]
    raw = PULL_ROWS.get("cruise")
    first = pts[0]
    if c.get("launch"):
        legs.append({"type": "lambert", "fromBody": c["launchBody"],
                     "toBody": {"fixedPos": raw_pos(raw, ds[first]), "fix": ids[first]},
                     "departDate": c["launch"], "arrivalDate": hf.iso(ds[first])})
    ca_at = {ca["idx"]: ca for ca in (cas or []) if ca["idx"] > 0}
    stays = {hf.utc(s["last"]): s for s in c.get("stays", [])}
    fixed = lambda i: {"fixedPos": raw_pos(raw, ds[i]), "fix": ids[i]}  # noqa: E731
    end = lambda i, body, t: {"type": "lambert", "fromBody": fixed(i), "toBody": body, "departDate": hf.iso(ds[i]), "arrivalDate": t}  # noqa: E731
    broken = {(b["from"], b["to"]) for b in BREAKS}
    for a, b in zip(pts, pts[1:]):
        if (ds[a], ds[b]) in broken:
            continue
        if ds[a] in stays:       # to the body, a gap in which the engine holds the craft at it, and away again
            s = stays[ds[a]]
            legs += [end(a, s["body"], s["arrive"]),
                     {"type": "lambert", "fromBody": s["body"], "toBody": fixed(b), "departDate": s["leave"], "arrivalDate": hf.iso(ds[b])}]
            continue
        # A pass that stays outside the body's sphere of influence is not a gravity
        # assist (Parker's 2026-02-02 Venus pass, 1.51 million km, SOI 0.6 million):
        # no marker, though its 1% sphere still gets event points (anchorsAt).
        if a in ca_at and ca_at[a]["distKm"] > ca_at[a].get("soiKm", math.inf):
            log(f"  no gravity_assist marker: {ca_at[a]['body']} pass at {hf.iso(ca_at[a]['t'])} "
                f"is {ca_at[a]['distKm']:,.0f} km out, beyond its {ca_at[a]['soiKm']:,.0f} km SOI")
        elif a in ca_at and (ca_at[a].get("turnedMs") or math.inf) < ASSIST_MIN_MS:
            log(f"  no gravity_assist marker: {ca_at[a]['body']} at {hf.iso(ca_at[a]['t'])} turned the craft by {ca_at[a]['turnedMs']:.0f} m/s only (a flyby)")
        elif a in ca_at and ca_at[a].get("bound"):
            log(f"  no gravity_assist marker: in orbit about {ca_at[a]['body']} at {hf.iso(ca_at[a]['t'])}")
        elif a in ca_at:
            ca = ca_at[a]
            ga = {"type": "gravity_assist", "body": ca["body"], "date": hf.iso((ca["t"] + dt.timedelta(microseconds=500000)).replace(microsecond=0)),
                  "periapsisKm": round(ca["altKm"], 1), "fix": ids[a]}
            if sid:
                ga["source"] = sid
            legs.append(ga)
        if (a, b) in coast:      # an engine n-body coast between two fixes with their velocity (engine 0.18.0)
            legs.append({"type": "lambert", "model": "nbody",
                         "fromBody": {"fixedPos": raw_pos(raw, ds[a]), "fixedVel": raw_vel(raw, ds[a]), "fix": ids[a]},
                         "toBody": {"fixedPos": raw_pos(raw, ds[b]), "fixedVel": raw_vel(raw, ds[b]), "fix": ids[b]},
                         "departDate": hf.iso(ds[a]), "arrivalDate": hf.iso(ds[b]), "join": "blend"})
            continue
        legs.append({"type": "lambert",
                     "fromBody": {"fixedPos": raw_pos(raw, ds[a]), "fix": ids[a]},
                     "toBody": {"fixedPos": raw_pos(raw, ds[b]), "fix": ids[b]},
                     "departDate": hf.iso(ds[a]), "arrivalDate": hf.iso(ds[b])})
    if c.get("arrive"):
        legs.append(end(pts[-1], c["arrive"]["body"], c["arrive"]["t"]))
    out["legs"] = legs + legs_after
    if PHYSICAL:
        out["physical"] = PHYSICAL
    return out


JUMP_SHARE = 0.1     # a position jump is where a missing coast breaks if it can account for this much of the miss
ASSIST_MIN_MS = 50   # a pass that changes the velocity by less is a flyby, not a gravity assist (New Horizons at Pluto: about 10)
PHYSICAL = {}     # --physical: the flight's craft properties for coast legs (srp law, mass, thrust)


PULL_ROWS = {}


def raw_pos(pull, d):
    """The position exactly as parsed from Horizons for instant d."""
    return list(pull.rows[round((d - hf.EPOCH).total_seconds() * 1000)][2])


def raw_vel(pull, d):
    return list(pull.rows[round((d - hf.EPOCH).total_seconds() * 1000)][3])


def merged_sources(own, files):
    """The flight's sources[] plus those of the audited flight files (--sources), except their Horizons
    pulls (this run records its own). An id the flight already has keeps the flight's entry."""
    out = list(own)
    for path in files:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        have = {s.get("id") for s in out}
        out += [s for s in doc.get("sources", []) if s.get("type") not in ("horizons", "spice") and s.get("id") not in have]
    return out


def source_kept(sid, sources):
    """The source to cite for `sid`, this run's own ("spk-96-sun-2026-12-31"): when every fix came out as before, its entry
    is dropped and the fixes keep the pull they were first taken from, so the newest one of that kind."""
    ids = sorted(s["id"] for s in sources if s["id"][:-10] == sid[:-10])
    return sid if sid in ids or not ids else ids[-1]


def make_bounds(args):
    if getattr(args, "bound", "event") == "event":
        return hf.Bounds(rel_vel=args.rel_vel, mode="event", shape_km=args.shape_km)
    return hf.Bounds(rel_vel=args.rel_vel)


def engine_errors(key, cand, tr, bounds, speed_on, pts):
    """Run the engine on a candidate flight; per-leg errors (km) over the
    lambert legs that cover the truth samples."""
    os.makedirs(CAND_DIR, exist_ok=True)
    path = os.path.join(CAND_DIR, f"{key}-{os.getpid()}.json")   # per process: runs of one flight in parallel
    hf.write_json(path, cand)
    rel = "/" + os.path.relpath(path, ROOT).replace(os.sep, "/")
    eng = h1.run_engine(key, tr.t, [], flight_url=rel)
    leg_of = np.array(eng["leg"])
    ok = np.array([p is not None and v is not None for p, v in zip(eng["pos"], eng["vel"])])
    mp = np.array([p if o else [np.nan] * 3 for p, o in zip(eng["pos"], ok)]) * hf.AU_KM
    mv = np.array([v if o else [np.nan] * 3 for v, o in zip(eng["vel"], ok)]) * hf.AU_KM / hf.SEC_PER_DAY
    idx = np.nonzero(ok)[0]
    # At a fix the velocity jumps by design (the implied speed change, e.g. a
    # burn), and the engine assigns that instant to the earlier leg: score
    # position and timing there, not speed.
    speed_on = speed_on.copy()
    speed_on[list(pts)] = False
    e = hf.errors(tr.p[idx], tr.v[idx], mp[idx], mv[idx])
    enc = None if tr.enc_km is None else tr.enc_km[idx]
    rr = hf.ratio(e, tr.r[idx], bounds, speed_on[idx], enc)
    rr_nov = hf.ratio(e, tr.r[idx], bounds, np.zeros(len(idx), bool), enc)
    legs = []
    for li in [i for i, lg in enumerate(cand["legs"]) if lg["type"] == "lambert"]:
        m = leg_of[idx] == li
        if not m.any():
            continue
        sel = np.nonzero(m)[0]
        w = sel[np.argmax(rr[m])]
        pick = lambda a: float(a[sel][np.argmax(np.abs(a[sel]))])
        lg_ = cand["legs"][li]
        is_coast = lg_.get("model") == "nbody"
        legs.append({"leg": li, "kind": "launch" if li == 0 and isinstance(lg_["fromBody"], str) else ("coast" if is_coast else "fix"), "n": int(m.sum()),
                     "maxKm": float(e["tot"][sel].max()), "radialKm": pick(e["radial"]), "alongKm": pick(e["along"]),
                     "crossKm": pick(e["cross"]), "timingS": pick(e["timing"]), "speedMs": pick(e["dspeed"]) * 1000,
                     "dvMs": float(e["dv"][sel].max() * 1000), "maxRel": float((e["tot"][sel] / tr.r[idx][sel]).max()),
                     "ratio": float(rr_nov[m].max() if is_coast else rr[m].max()), "ratioPosTiming": float(rr_nov[m].max()),
                     "worstIdx": int(idx[sel[np.argmax(rr_nov[m])]] if is_coast else idx[w]),
                     "speedRelaxed": bool((~speed_on[idx][sel]).any())})
        legs[-1]["from"] = lg_.get("departDate")
        legs[-1]["to"] = lg_.get("arrivalDate")
        if is_coast:
            at = getattr(tr, "_iso_idx", None)
            if at is None:
                at = tr._iso_idx = {hf.iso(d): i for i, d in enumerate(tr.ds)}
            legs[-1]["pair"] = (at[lg_["departDate"]], at[lg_["arrivalDate"]])
    return {"legs": legs, "covered": int(ok.sum()), "samples": int(tr.n),
            "uncovered": [hf.iso(tr.ds[i]) for i in np.nonzero(~ok)[0][:5]]}


# ------------------------------------------------------------------ approach (planet-centred)
def approach(args, plan, t_h):
    """Saturn-centred fixes from the SOI handover to the tour start, placed
    on the planet-centred bounds (r from the planet)."""
    c = plan["cruise"]
    body = c["handover"]["body"]
    t1 = hf.utc(c["stop"])
    pull = hf.Pull(plan["target"], hf.HZ_CENTRE[body], "KM-S")
    # 1 h throughout, so every leg has interior samples for the engine check
    # (a 6 h grid left short legs with none).
    fetch_chunked(pull, t_h, t1, "1 h", 60)
    pull.fetch(t1 - dt.timedelta(days=1), t1, "10 m")
    pull.fetch(t1 - dt.timedelta(hours=3), t1, "2 m")
    PULL_ROWS["approach"] = pull
    # Burns (approach TCMs) are found in the heliocentric track at 1 h, where
    # two-body residuals are quiet (Saturn-centred far out, the solar tide is
    # not), and the Saturn-centred pull is densified to 10 min around each.
    hp = hf.Pull(plan["target"], "500@10", "AU-D")
    fetch_chunked(hp, t_h, t1, "1 h", 60)
    hds, hjd, hpos, hvel = hp.arrays(since=t_h, until=t1)
    far = np.array([d < t1 - dt.timedelta(days=3) for d in hds])   # Saturn's pull dominates the last days
    burns, floor_ms, thr_ms = hf.detect_burns(hjd, hpos, hvel, far, args.burn_min_ms, [], np.zeros(len(hds), bool))
    big = [b for b in burns if b["kind"] == "impulsive" and b["dv_ms"] >= args.burn_anchor_ms]
    for b in big:
        a = hf.dt_of_jd_utc(b["jd0"]) - dt.timedelta(hours=2)
        e = hf.dt_of_jd_utc(b["jd1"]) + dt.timedelta(hours=2)
        a = a.replace(minute=a.minute - a.minute % 10, second=0, microsecond=0)
        pull.fetch(a, e, "10 m")
        hp.fetch(a, e, "10 m")
    if big:
        hds, hjd, hpos, hvel = hp.arrays(since=t_h, until=t1)
        far = np.array([d < t1 - dt.timedelta(days=3) for d in hds])
        burns, floor_ms, thr_ms = hf.detect_burns(hjd, hpos, hvel, far, args.burn_min_ms, [], np.zeros(len(hds), bool))
        big = [b for b in burns if b["kind"] == "impulsive" and b["dv_ms"] >= args.burn_anchor_ms]
    ds, jd, pos, vel = pull.arrays(since=t_h, until=t1)
    tr = hf.Track(ds, pos, vel, "KM-S", body)
    bounds = hf.Bounds(rel_vel=args.rel_vel)
    on = np.ones(tr.n, bool)
    anchors = {0: "seam", tr.n - 1: "seam"}
    for b in big:
        i0 = int(np.searchsorted(jd, b["jd0"] - 1e-9))
        i1 = int(np.searchsorted(jd, b["jd1"] - 1e-9))
        anchors[i0] = anchors[i1] = "burn"
        on[i0:i1 + 1] = False
    log(f"approach: {len(big)} burns >= {args.burn_anchor_ms} m/s (floor {floor_ms * 1000:.1f} mm/s, threshold {thr_ms:.3f} m/s)")
    pts, hz = hf.place_fixes(tr, sorted(anchors), bounds, on, max_sweep=170.0, log=log)
    return {"pull": pull, "track": tr, "pts": pts, "horizons": hz, "why": anchors, "body": body, "bounds": bounds,
            "speedOn": on, "ds": ds, "burns": big}


def build_approach_legs(A, ids):
    pull, ds, pts = A["pull"], A["ds"], A["pts"]
    legs = []
    for a, b in zip(pts, pts[1:]):
        legs.append({"type": "planetocentric", "primaryBody": A["body"],
                     "fromBody": {"relPos": raw_pos(pull, ds[a]), "fix": ids[a]},
                     "toBody": {"relPos": raw_pos(pull, ds[b]), "fix": ids[b]},
                     "departDate": hf.iso(ds[a]), "arrivalDate": hf.iso(ds[b])})
    return legs


def engine_planeto_errors(key, cand, tr, bounds, speed_on, pts):
    """Planet-centred legs of a candidate, measured in the planet's frame
    (speed not scored at the fixes themselves, as in engine_errors)."""
    speed_on = speed_on.copy()
    speed_on[list(pts)] = False
    os.makedirs(CAND_DIR, exist_ok=True)
    path = os.path.join(CAND_DIR, f"{key}-{os.getpid()}.json")   # per process: runs of one flight in parallel
    hf.write_json(path, cand)
    rel = "/" + os.path.relpath(path, ROOT).replace(os.sep, "/")
    res = run_tour_js(key, rel, tr.t)
    ok = np.array([r is not None for r in res])
    idx = np.nonzero(ok)[0]
    arr = np.array([res[i] for i in idx])
    li = arr[:, 0].astype(int)
    e = hf.errors(tr.p[idx], tr.v[idx], arr[:, 1:4], arr[:, 4:7])
    rr = hf.ratio(e, tr.r[idx], bounds, speed_on[idx])
    rr_pt = hf.ratio(e, tr.r[idx], bounds, np.zeros(len(idx), bool))
    legs = []
    for L in sorted(set(li.tolist())):
        sel = np.nonzero(li == L)[0]
        w = sel[np.argmax(rr[sel])]
        pick = lambda a: float(a[sel][np.argmax(np.abs(a[sel]))])
        legs.append({"leg": int(L), "kind": "planeto", "n": int(len(sel)), "maxKm": float(e["tot"][sel].max()),
                     "radialKm": pick(e["radial"]), "alongKm": pick(e["along"]), "crossKm": pick(e["cross"]),
                     "timingS": pick(e["timing"]), "speedMs": pick(e["dspeed"]) * 1000,
                     "dvMs": float(e["dv"][sel].max() * 1000), "maxRel": float((e["tot"][sel] / tr.r[idx][sel]).max()),
                     "ratio": float(rr[sel].max()), "ratioPosTiming": float(rr_pt[sel].max()),
                     "worstIdx": int(idx[w]), "speedRelaxed": False})
    return {"legs": legs, "covered": int(ok.sum()), "samples": int(tr.n)}


def run_tour_js(key, flight_url, ts):
    from playwright.sync_api import sync_playwright
    import subprocess
    import time as _t
    port = h1.free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _t.sleep(1.0)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/engine/README.md")
            res = page.evaluate(TOUR_JS, {"flightUrl": flight_url, "key": key, "ts": [float(x) for x in ts]})
            b.close()
        if errs:
            raise RuntimeError("engine page errors: " + "; ".join(errs))
        return res
    finally:
        srv.terminate()
        srv.wait(timeout=5)


# ------------------------------------------------------------------ sub-craft
def subcraft(args, sc, flight):
    bounds = hf.Bounds(rel_vel=args.rel_vel)
    t0, t1 = hf.utc(sc["start"]), hf.utc(sc["stop"])
    # Titan's Saturn-centred track for the frame switch.
    titan = hf.Pull(hf.HZ_BODY[sc["switchBody"]], "500@699", "KM-S")
    titan.fetch(t0, t1, "10 m")
    sat = hf.Pull(sc["target"], "500@699", "KM-S")
    sat.fetch(t0, t1, "10 m")
    sat.fetch(t0, t0 + dt.timedelta(hours=2), "2 m")
    sds, _, spos, svel = sat.arrays()
    tds, _, tpos, _ = titan.arrays()
    tidx = {d: k for k, d in enumerate(tds)}
    dist = np.array([np.linalg.norm(spos[i] - tpos[tidx[d]]) if d in tidx else np.inf for i, d in enumerate(sds)])
    inside = np.nonzero(dist < sc["switchKm"])[0]
    sw = sds[inside[0]] if len(inside) else t1
    out = []
    # Saturn-centred part.
    keep = [i for i, d in enumerate(sds) if d <= sw]
    trS = hf.Track([sds[i] for i in keep], spos[keep], svel[keep], "KM-S", "Saturn", branch="truth")
    son = np.ones(trS.n, bool)
    ptsS, hzS = hf.place_fixes(trS, [0, trS.n - 1], bounds, son, log=log)
    out.append({"centre": "Saturn", "pull": sat, "track": trS, "pts": ptsS, "horizons": hzS,
                "why": {0: "separation", trS.n - 1: "seam"}})
    # Titan-centred part, from the switch to the entry interface.
    tit = hf.Pull(sc["target"], "500@606", "KM-S")
    tit.fetch(sw, t1, "2 m")
    cds, _, cpos, cvel = tit.arrays()
    trT = hf.Track(cds, cpos, cvel, "KM-S", "Titan", branch="truth")
    ptsT, hzT = hf.place_fixes(trT, [0, trT.n - 1], bounds, np.ones(trT.n, bool), log=log)
    out.append({"centre": "Titan", "pull": tit, "track": trT, "pts": ptsT, "horizons": hzT,
                "why": {0: "seam", trT.n - 1: "entry"}})
    return out


# ------------------------------------------------------------------ tour measurement
TOUR_JS = """async ({ flightUrl, key, ts }) => {
  const core = await import('/engine/index.js');
  const raw = await (await fetch(flightUrl)).json();
  core.registerFlight(key, raw);
  return ts.map((t) => { const s = core.planetocentricStateAt(key, t);
    if (!s) return null;
    const v = core.planetocentricVelocityKmDay(s.solved, t);
    return [s.legIndex, ...s.offsetKm, ...v.map((x) => x / 86400)]; });
}"""


def tour_measure(args, plan, flight):
    tp = plan["tour"]
    t0, t1 = hf.utc(tp["start"]), hf.utc(tp["stop"])
    pull = hf.Pull(plan["target"], hf.HZ_CENTRE[tp["primary"]], "KM-S")
    fetch_chunked(pull, t0, t1, f"{args.tour_step_min} m", 60 if args.tour_step_min < 30 else 366)
    ds, _, pos, vel = pull.arrays()
    tr = hf.Track(ds, pos, vel, "KM-S", tp["primary"])
    res = run_tour_js(args.flight, f"/data/flights/{args.flight}.json", tr.t)
    ok = np.array([r is not None for r in res])
    idx = np.nonzero(ok)[0]
    arr = np.array([res[i] for i in idx])
    legs_i = arr[:, 0].astype(int)
    e = hf.errors(tr.p[idx], tr.v[idx], arr[:, 1:4], arr[:, 4:7])
    bounds = hf.Bounds(rel_vel=args.rel_vel)
    rr = hf.ratio(e, tr.r[idx], bounds, np.ones(len(idx), bool))
    rr_pt = hf.ratio(e, tr.r[idx], bounds, np.zeros(len(idx), bool))
    per = {}
    for k, li in enumerate(legs_i):
        d = per.setdefault(int(li), {"n": 0, "maxKm": 0.0, "maxRatio": 0.0, "maxRatioPT": 0.0, "maxTimingS": 0.0,
                                     "maxRel": 0.0})
        d["n"] += 1
        d["maxKm"] = max(d["maxKm"], float(e["tot"][k]))
        d["maxRatio"] = max(d["maxRatio"], float(rr[k]))
        d["maxRatioPT"] = max(d["maxRatioPT"], float(rr_pt[k]))
        d["maxTimingS"] = max(d["maxTimingS"], abs(float(e["timing"][k])))
        d["maxRel"] = max(d["maxRel"], float(e["tot"][k] / tr.r[idx][k]))
    meets = sum(1 for d in per.values() if d["maxRatioPT"] <= 1)
    # Refit cost estimate on a sample year (two-body arcs about Saturn
    # between Horizons states on this grid; a lower bound, since the grid
    # is coarser than a periapsis pass needs).
    y0 = hf.utc(args.tour_sample_year + "-01-01T00:00:00Z")
    y1 = y0 + dt.timedelta(days=365)
    sel = [i for i, d in enumerate(ds) if y0 <= d < y1]
    est = None
    if sel:
        sub = hf.Track([ds[i] for i in sel], pos[sel], vel[sel], "KM-S", tp["primary"])
        on = np.zeros(sub.n, bool)
        pts, _ = hf.place_fixes(sub, [0, sub.n - 1], bounds, on, max_sweep=170.0, log=log)
        cur = sum(1 for lg in flight["legs"] if lg.get("type") == "planetocentric"
                  and y0 <= hf.utc(lg["departDate"]) < y1)
        est = {"year": args.tour_sample_year, "fixes": len(pts), "currentLegsThatYear": cur,
               "stepMin": args.tour_step_min}
    return {"samples": int(tr.n), "covered": int(ok.sum()), "legs": per, "meets": meets,
            "medianKm": float(np.median(e["tot"])), "maxKm": float(e["tot"].max()),
            "medianRel": float(np.median(e["tot"] / tr.r[idx])), "fracOverPT": float((rr_pt > 1).mean()),
            "estimate": est, "pull": pull}


# ------------------------------------------------------------------ assembling schema 2
def source_block(sid, pull, centre):
    hdr = pull.header or {}
    q = hf.vector_query(pull.target, pull.centre, hf.utc("2000-01-01"), hf.utc("2000-01-02"), "1 h", pull.units)
    q["TIME_TYPE"] = getattr(pull, "time_type", q["TIME_TYPE"])
    for k in ("START_TIME", "STOP_TIME", "STEP_SIZE", "OBJ_DATA", "CSV_FORMAT"):
        q.pop(k, None)
    blk = {"id": sid, "type": "horizons", "target": pull.target.strip("'"), "revision": hdr.get("revised"),
           "fitThrough": hdr.get("fitThrough"), "kernels": pull.kernels(),
           "fetched": hf.iso(pull.fetched), "query": {k: v.strip("'") for k, v in q.items()},
           "sha256": pull.sha256(), "responses": len(pull.texts)}
    if centre != "Sun":
        blk["frame"] = {"centre": centre, "plane": "ecliptic", "epoch": "J2000", "posUnit": "km",
                        "velUnit": "km/s", "time": "UTC"}
    return blk


def make_fix(fid, pull, d, sid, kind):
    return {"id": fid, "t": hf.iso(d), "tdbJd": hf.tdb_jd(d), "pos": raw_pos(pull, d), "vel": raw_vel(pull, d),
            "source": sid, "kind": kind}


def merge_fixes(old, new, today):
    """D2 merge. Returns (merged list, report). Fixes match on (target of
    their source, t). A matched fix whose values changed gets the old
    pos/vel/source/kind pushed onto `history`."""
    by_t = {(f.get("_target"), f["t"]): f for f in old}
    merged, moved, kept = [], [], 0
    for f in new:
        o = by_t.pop((f.get("_target"), f["t"]), None)
        if o is None:
            merged.append(f)
            continue
        if o["pos"] == f["pos"] and o["vel"] == f["vel"]:
            # Unchanged: the fix keeps its id and the source it was first
            # taken from (a re-fetch confirming it adds no new source).
            f["history"] = o.get("history", [])
            f["id"] = o["id"]
            f["source"] = o["source"]
            f["kind"] = o.get("kind", f["kind"])
            merged.append(f)
            kept += 1
            continue
        d = math.dist(o["pos"], f["pos"])
        moved.append({"id": o["id"], "t": f["t"], "moved": d, "kind": o.get("kind")})
        f["id"] = o["id"]
        f["history"] = [{"pos": o["pos"], "vel": o["vel"], "source": o["source"], "kind": o.get("kind"),
                         "replaced": today}] + o.get("history", [])
        merged.append(f)
    # Old fixes this run did not re-place (another part, or a placement
    # that moved) are kept: source values are never dropped by a pull.
    merged += list(by_t.values())
    merged.sort(key=lambda f: (f["id"][0], f["t"]))
    return merged, {"kept": kept, "moved": moved, "unmatchedOld": len(by_t)}


def cum_km(track, idxs):
    """Path length at each fix (km), integrating the truth speed."""
    sp = np.linalg.norm(track.v, axis=1)
    seg = 0.5 * (sp[1:] + sp[:-1]) * np.diff(track.ts)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    return {i: float(cum[i]) for i in idxs}


def implied_dv(track, pts):
    """|v_out - v_in| (km/s) at each interior fix, from the Lambert arcs."""
    out = {pts[0]: 0.0, pts[-1]: 0.0}
    vin = {}
    vout = {}
    for a, b in zip(pts, pts[1:]):
        if (a, b) in {(q["i0"], q["i1"]) for q in BREAKS}:
            vout[a], vin[b] = track.v[a], track.v[b]        # no arc between: nothing implied by the jump
            continue
        v1, v2, _, _ = track.arc(a, b)
        vout[a] = v1
        vin[b] = v2
    for k in pts[1:-1]:
        out[k] = float(np.linalg.norm(vout[k] - vin[k]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("flight")
    ap.add_argument("--part", choices=["cruise", "subcraft", "tour-measure", "all"], default="all")
    ap.add_argument("--report", action="store_true", help="print the report only (default)")
    ap.add_argument("--write", action="store_true", help="write the flight file (refuses a dirty engine/ or tools/)")
    ap.add_argument("--draft", metavar="FILE", help="write a trial copy here from uncommitted code, outside data/ (its stamp ends in -dirty: "
                    "check_schema2.py refuses it)")
    ap.add_argument("--plan", metavar="FILE", help="the mission's own plan: one entry of PLANS as JSON (see above)")
    ap.add_argument("--rel-vel", type=float, default=1e-3)
    ap.add_argument("--burn-min-ms", type=float, default=0.05)
    ap.add_argument("--burn-anchor-ms", type=float, default=1.0)
    ap.add_argument("--max-engine-iter", type=int, default=4)
    ap.add_argument("--tour-step-min", type=int, default=60)
    ap.add_argument("--tour-sample-year", default="2005")
    ap.add_argument("--spot-check", type=int, default=5)
    ap.add_argument("--json", default=None, help="write the run's numbers here")
    ap.add_argument("--out", default=None, help="with --write: write the flight file here instead of data/flights "
                    "(audit staging, e.g. staging/lucy/lucy.json)")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--coast", action="store_true",
                    help="place fixes against the engine's n-body coast legs: fixes at events only, coasts between, "
                         "a midway fix (flagged provisional) only where a coast misses the bound")
    ap.add_argument("--encounters", choices=["auto", "typed"], default="auto",
                    help="with --coast: auto (default) finds every planet and Moon encounter from the track, by mass, and coasts "
                         "through it with a fix at closest approach; typed uses the plan's zones, passes, and sphere edges")
    ap.add_argument("--bound", choices=["rel", "event"], default="event",
                    help="event (default, beta since 2026-12-21): timing 60 s, shape --shape-km, encounters 2%% of "
                         "the body distance (>= 10 km), predictions get event fixes only; rel: the earlier "
                         "position 1e-5 r + timing 60 s")
    ap.add_argument("--shape-km", type=float, default=1000.0)
    ap.add_argument("--served", dest="checked", action="store_false",
                    help="read Horizons' own rows even where the craft's record has been checked (default: the mission's "
                         "files behind it, tools/clean_record.py)")
    ap.add_argument("--no-kicks", dest="kicks", action="store_false",
                    help="with --coast: bracket every burn with fixes instead of fitting it as a kick (the old placement)")
    ap.add_argument("--no-forces", dest="forces", action="store_false",
                    help="with --coast: midway fixes without looking for an unknown force first (the old placement)")
    ap.add_argument("--kick-list", metavar="FILE",
                    help="an operator's dated burn list (e.g. staging/stereo_a/dumps.json: date, hhmm, n): times for the "
                         "kicks it names, and kicks of its own where the data show a step")
    ap.add_argument("--kick-list-source", metavar="KEY",
                    help="with --kick-list: the sources[] id that cites the list (e.g. stereo-moc-status); written as "
                         "physical.thrust.kickFit.list")
    ap.add_argument("--sources", metavar="FILE", action="append", default=[],
                    help="the audited flight file (e.g. staging/psp/psp.json) whose sources[] the output keeps: every "
                         "entry but its Horizons pulls, added to the flight's own (repeatable)")
    ap.add_argument("--kick-window", type=float, default=10.0,
                    help="days of samples either side a kick is fitted (least squares on positions) and checked over")
    ap.add_argument("--kick-lsq", type=int, default=3, help="Gauss-Newton iterations of a kick's delta-v (0: the velocity step only)")
    ap.add_argument("--kick-tol-km", type=float, default=2.0, help="a kick's check passes within this (km) ...")
    ap.add_argument("--kick-tol", type=float, default=0.25, help="... or this fraction of the local bound, if larger")
    ap.add_argument("--kick-demote", type=float, default=0.1,
                    help="a coast over the bound gives its kick its fixes back when the kick's fit left a miss of at least "
                         "this fraction of the bound (otherwise a provisional fix, as before)")
    ap.add_argument("--kick-max-steps", type=int, default=4,
                    help="a burn over at most this many sample intervals may be one kick per interval")
    ap.add_argument("--kick-min-ms", type=float, default=None,
                    help="a fitted kick below this (m/s) is no burn: the engine's coast explains the step (default max(0.01, "
                         "3 x the detector's residual floor))")
    ap.add_argument("--small-body-fixes", metavar="FILE", default=os.path.join(ROOT, "data", "bodies", "small_body_fixes.json"),
                    help="where the asteroids of physical.smallBodies and of the plan's stays are (tools/fit_small_body_fixes.py --out)")
    ap.add_argument("--kick-isp", type=float, help="Isp (s) of the kicks' thrusters: the mass steps at each kick")
    ap.add_argument("--kick-isp-src", default="", help="where --kick-isp comes from (written with it)")
    ap.add_argument("--physical", metavar="FILE",
                    help="the flight's craft properties for coast legs: a JSON `physical` block (srp law, mass, thrust; "
                         "or a file with a top-level `physical`), written into the flight")
    args = ap.parse_args()
    if bool(args.kick_list) != bool(args.kick_list_source):
        ap.error("--kick-list and --kick-list-source go together: the flight file cites the list by its source id")
    if args.physical:
        doc = json.load(open(args.physical))
        PHYSICAL.update(uf.without(doc.get("physical", doc)))        # an earlier run's unknown forces are looked for again
        log(f"craft properties for coast legs from {args.physical}: {', '.join(sorted(PHYSICAL))}")
    h1.REFRESH[0] = args.refresh
    plan = plan_for(args.flight, args.plan)
    if args.draft and (args.write or os.path.realpath(args.draft).startswith(os.path.join(os.path.realpath(ROOT), "data") + os.sep)):
        ap.error("--draft goes without --write, and never into data/")
    if PHYSICAL.get("smallBodies") or plan.get("cruise", {}).get("stays"):
        h1.SMALL_BODY_FIXES = "/" + os.path.relpath(os.path.abspath(args.small_body_fixes), ROOT).replace(os.sep, "/")
    if plan.get("cache"):
        h1.CACHE = horizons_dir(plan["cache"])      # archive folder for this plan's responses
    args.checked = args.checked and args.coast and cr.checked(args.flight) is not None
    from_files = args.checked and cr.has_files(args.flight)
    head, dirty = hf.git_head_and_clean()
    if args.draft:
        head += "-dirty" if dirty else ""
        args.write, args.out = True, args.draft
    if args.write and dirty and not args.draft:
        sys.exit("refusing --write: uncommitted changes under engine/ or tools/:\n  " + "\n  ".join(dirty))
    path = os.path.join(ROOT, "data", "flights", args.flight + ".json")
    with open(path, encoding="utf-8") as f:
        flight = json.load(f)
    report = {"flight": args.flight, "head": head, "engine": hf.engine_version()}
    has = {"cruise": "cruise" in plan, "subcraft": bool(plan.get("subcraft")), "tour-measure": "tour" in plan}
    parts = [p for p in has if has[p]] if args.part == "all" else [args.part]
    if not all(has[p] for p in parts):
        sys.exit(f"{args.flight}'s plan has no {args.part}")
    out = json.loads(json.dumps(flight))
    now = dt.datetime.now(UTC).replace(microsecond=0)
    sources = merged_sources(out.get("sources", []), args.sources)
    if args.coast and args.kicks and "cruise" in parts:     # before the long run: every id a kick cites must resolve
        cited = [m["src"] for m in plan.get("cruise", {}).get("burnsAt", []) if m.get("src")]
        cited += [args.kick_list_source] if args.kick_list_source else []
        missing = sorted(set(cited) - {s.get("id") for s in sources})
        if missing and args.write:
            sys.exit(f"refusing --write: kicks cite {', '.join(missing)}, not in sources[] (give the audited flight "
                     "file with --sources)")
    fixes_old = hf.unpack_fixes(out)
    # `calculated` is rewritten whole: it is derived, and reproducible.
    calc = {}
    calc_fixes = {}
    calc_burns = []
    new_fixes = []
    sub_paths = {}
    A = None

    if "cruise" in parts:
        R = cruise(args, plan, flight)
        pull, tr, pts = R["pull"], R["track"], R["pts"]
        PULL_ROWS["cruise"] = pull
        sid = f"hz{plan['target']}-sun-{now:%Y-%m-%d}"
        fsid = f"spk{plan['target']}-sun-{now:%Y-%m-%d}"
        ids = {i: fix_id("f", n + 1) for n, i in enumerate(pts)}
        cand = build_cruise_flight(flight, plan, tr, pts, R["ds"], flight["legs"][tour_start(flight, plan):],
                                   R["why"], ids, cas=R["cas"], sid=fsid if from_files else sid, coast=R["coast"])
        if from_files:
            mark_approximate(cand["legs"], pull)
        # Re-verify the exact legs written (ids/raw positions) with the engine.
        res = engine_errors(args.flight, cand, tr, R["bounds"], R["speedOn"], pts)
        R["engine"] = res
        src = source_block(sid, pull, "Sun")
        if plan.get("sourceNote"):
            src["note"] = plan["sourceNote"]
        sid_of = lambda d: fsid if from_files and pull.is_file(d) else sid
        blocks = ([pull.file_source(fsid)] if from_files else []) + ([src] if pull.texts else [])
        sources = [s for s in sources if s.get("id") not in (sid, fsid)] + blocks
        kf = (PHYSICAL.get("thrust") or {}).get("kickFit")
        if kf is not None:
            kf.update(source=fsid if from_files else sid, commit=head)
        if R["kicks"] or R["kickFail"]:
            dvs = sorted(math.hypot(*q["dvMs"]) for q in R["kicks"])
            report["kicks"] = {
                "count": len(R["kicks"]),
                "byKind": {k: sum(1 for q in R["kicks"] if q["kind"] == k) for k in sorted({q["kind"] for q in R["kicks"]})},
                "byTimeFrom": {k: sum(1 for q in R["kicks"] if q["timeFrom"] == k) for k in sorted({q["timeFrom"] for q in R["kicks"]})},
                "dvMs": {"min": dvs[0], "median": dvs[len(dvs) // 2], "max": dvs[-1], "total": sum(dvs)} if dvs else None,
                "fitKmMax": max((q["fitKm"] for q in R["kicks"]), default=None),
                "kicks": [{k: v for k, v in q.items() if not k.startswith("_")} | {"detectedMs": q["_det"], "tolKm": q["_tol"]}
                          for q in R["kicks"]],
                "notKicks": [{"from": hf.iso(R["ds"][f["i0"]]), "to": hf.iso(R["ds"][f["i1"]]), "kind": f["kind"],
                              "name": f.get("name"), "n": f.get("n"), "detectedMs": f["b"].get("dv_ms"), "why": f["why"]}
                             for f in R["kickFail"]],
                "noStep": NOSTEP}
        cumk = cum_km(tr, pts)
        idv = implied_dv(tr, pts)
        cum_dv = 0.0
        burn_of = {}
        for i0, i1, b in R["bigBurns"]:
            burn_of[i0] = b
            burn_of[i1] = b
        # Kind from the header's fit-to-tracking date where there is one
        # (Lucy: "Data fit through 2026-Nov-22, prediction thereafter").
        fit_thru = (pull.header or {}).get("fitThrough")
        fit_end = hf.utc(fit_thru) + dt.timedelta(days=1) if fit_thru else None
        spans = predicted_spans(plan["cruise"], BREAKS)
        for i in pts:
            kind = "approximate" if from_files and pull.is_approximate(R["ds"][i]) else fix_kind(R["ds"][i], fit_end, spans)
            f = make_fix(ids[i], pull, R["ds"][i], sid_of(R["ds"][i]), kind)
            f["_target"] = plan["target"]
            new_fixes.append(f)
            cum_dv += idv.get(i, 0.0)
            cf = {"why": R["why"].get(i, "fit"), "horizonDays": round(R["horizons"].get(i, 0.0), 4),
                  "cumKm": round(cumk[i], 1), "cumDvKms": round(cum_dv, 6), "impliedDvMs": round(idv.get(i, 0.0) * 1000, 3)}
            calc_fixes[ids[i]] = cf
        n_proj = sum(1 for f in new_fixes if f.get("kind") == "predicted")
        if n_proj:
            log(f"{n_proj} of {len(new_fixes)} fixes are after the fit-through date {fit_thru} or in a predicted stretch: "
                f"kind 'predicted', projected (planning prediction, not tracking)")
        for i0, i1, b in R["bigBurns"]:
            calc_burns.append({"fixes": [ids.get(i0), ids.get(i1)], "dvMs": round(b["dv_ms"], 3),
                               "from": hf.iso(hf.dt_of_jd_utc(b["jd0"])), "to": hf.iso(hf.dt_of_jd_utc(b["jd1"]))})
        # Saturn-centred approach: SOI handover -> tour start.
        A = approach(args, plan, R["tH"]) if plan["cruise"].get("handover") else None
        if R["coast"] or R["provisional"]:
            if PHYSICAL:
                out["physical"] = PHYSICAL
            ev = hf.engine_version()
            calc["provisional"] = [
                {"fix": ids[k], "reason": "the n-body coast from " + ids[v["coast"][0]] + " to " + ids[v["coast"][1]]
                 + " misses the bound without it (light law, thrust and mass as in physical)",
                 "missKm": v["missKm"], "alongKm": v["alongKm"], "crossKm": v["crossKm"], "timingS": v["timingS"],
                 "ofBound": v["ratio"], "engine": ev, "retestWhen": "each engine minor version (tools/check_provisional_fixes.py)",
                 **({"noForce": v["noForce"]} if v.get("noForce") else {})}
                for k, v in sorted(R["provisional"].items())]
            if R["forces"]:
                calc["unknownForces"] = [{**q, "coast": [ids[k] for k in q["coast"]], "engine": ev} for q in R["forces"]]
            if R["predictedMiss"]:
                calc["predictedCoastMisses"] = R["predictedMiss"]
        if BREAKS:
            at = {b[k]: b["i" + n] for b in BREAKS for k, n in (("from", "0"), ("to", "1"))}
            calc["breaks"] = [{"fixes": [ids[at[b["from"]]], ids[at[b["to"]]]], "from": hf.iso(b["from"]), "to": hf.iso(b["to"]),
                               "km": round(b["km"], 1), "ms": round(b["ms"], 3), "why": b["why"]} for b in BREAKS]
        if R["coast"] or R["provisional"]:
            report["coast"] = {"legs": len(R["coast"]), "provisional": len(R["provisional"]), "fixes": len(pts), "unknownForces": len(R["forces"]),
                               "predictedMisses": len(R["predictedMiss"]), "bound": make_bounds(args).as_json()}
        if A is None:
            out["legs"] = cand["legs"]
            calc["legColumns"] = ["leg", "maxKm", "timingS", "ratio"]
            calc["legs"] = [[lg["leg"], round(lg["maxKm"], 1), round(lg["timingS"], 1), round(lg["ratio"], 3)]
                            for lg in sorted(res["legs"], key=lambda lg: lg["leg"])]
    if "cruise" in parts and A is not None:
        # launch leg + (n-1) fix legs + flyby markers
        nhelio = len(cand["legs"]) - (len(flight["legs"]) - tour_start(flight, plan))
        legs_after = [json.loads(json.dumps(lg)) for lg in flight["legs"][tour_start(flight, plan):]]
        for it in range(args.max_engine_iter):
            aids = {i: fix_id("s", n + 1) for n, i in enumerate(A["pts"])}
            alegs = build_approach_legs(A, aids)
            last = A["pts"][-1]
            first_tour = legs_after[0]
            first_tour["fromBody"] = {"relPos": raw_pos(A["pull"], A["ds"][last]), "fix": aids[last]}
            first_tour["departDate"] = hf.iso(A["ds"][last])
            cand["legs"] = cand["legs"][:nhelio] + alegs + legs_after
            ares = engine_planeto_errors(args.flight, cand, A["track"], A["bounds"], A["speedOn"], A["pts"])
            aleg_idx = set(range(nhelio, nhelio + len(alegs)))
            over = [lg for lg in ares["legs"] if lg["leg"] in aleg_idx and lg["ratio"] > 1]
            log(f"approach engine pass {it + 1}: {len(A['pts'])} fixes, {len(over)} legs over a bound")
            if not over:
                break
            for lg in over:
                if lg["worstIdx"] not in A["pts"]:
                    A["pts"].append(lg["worstIdx"])
                    A["horizons"][lg["worstIdx"]] = A["track"].horizon(lg["worstIdx"], A["bounds"], A["speedOn"])[1]
            A["pts"] = sorted(A["pts"])
        asid = f"hz{plan['target']}-{A['body'].lower()}-{now:%Y-%m-%d}"
        asrc = source_block(asid, A["pull"], A["body"])
        asrc["note"] = src["note"]
        sources = [s for s in sources if s.get("id") != asid] + [asrc]
        acum = cum_km(A["track"], A["pts"])
        for i in A["pts"]:
            f = make_fix(aids[i], A["pull"], A["ds"][i], asid, "tracked")
            f["_target"] = plan["target"] + A["body"]
            new_fixes.append(f)
            calc_fixes[aids[i]] = {"why": A["why"].get(i, "fit"), "horizonDays": round(A["horizons"].get(i, 0.0), 4),
                                   "centre": A["body"], "cumKmInFrame": round(acum[i], 1)}
        res["legs"] += [lg for lg in ares["legs"] if lg["leg"] in aleg_idx]
        report["approach"] = {"handover": hf.iso(R["tH"]), "samples": A["track"].n, "fixes": len(A["pts"]),
                              "legs": [lg for lg in ares["legs"] if lg["leg"] in aleg_idx], "source": asrc,
                              "burns": [b | {"from": hf.iso(hf.dt_of_jd_utc(b["jd0"])), "to": hf.iso(hf.dt_of_jd_utc(b["jd1"]))}
                                        for b in A["burns"]]}
        out["legs"] = cand["legs"]
        calc["legColumns"] = ["leg", "maxKm", "timingS", "ratio"]
        calc["legs"] = [[lg["leg"], round(lg["maxKm"], 1), round(lg["timingS"], 1), round(lg["ratio"], 3)]
                        for lg in sorted(res["legs"], key=lambda lg: lg["leg"])]
        for b in A["burns"]:
            i0 = int(np.searchsorted(A["track"].t, hf.engine_days(hf.dt_of_jd_utc(b["jd0"])) - 1e-9))
            i1 = int(np.searchsorted(A["track"].t, hf.engine_days(hf.dt_of_jd_utc(b["jd1"])) - 1e-9))
            calc_burns.append({"fixes": [aids.get(i0), aids.get(i1)], "dvMs": round(b["dv_ms"], 3),
                               "from": hf.iso(hf.dt_of_jd_utc(b["jd0"])), "to": hf.iso(hf.dt_of_jd_utc(b["jd1"]))})
    if "cruise" in parts:
        report["cruise"] = {"samples": tr.n, "fixes": len(pts), "legs": res["legs"], "covered": res["covered"],
                            "cas": [{"body": c["body"], "t": hf.iso(c["t"]), "tGrid": hf.iso(c["tGrid"]),
                                     "distKm": c["distKm"], "altKm": c["altKm"]} for c in R["cas"]],
                            "burns": [b | {"from": hf.iso(hf.dt_of_jd_utc(b["jd0"])), "to": hf.iso(hf.dt_of_jd_utc(b["jd1"]))}
                                      for b in R["burns"]],
                            "burnFloorMs": R["floorMs"], "burnThrMs": R["thrMs"],
                            "seams": [hf.iso(s) for s in pull.seams()], "zeroRows": len(pull.zero),
                            "fixWhy": {w: sum(1 for i in pts if R["why"].get(i) == w) for w in set(R["why"].values())},
                            "source": src}

    if "subcraft" in parts:
        for sc in plan.get("subcraft", []):
            pieces = subcraft(args, sc, flight)
            n = 0
            report.setdefault("subcraft", {})[sc["key"]] = []
            for pc in pieces:
                sid = f"hz{sc['target']}-{pc['centre'].lower()}-{now:%Y-%m-%d}"
                src = source_block(sid, pc["pull"], pc["centre"])
                src["craft"] = sc["key"]
                src["note"] = ("Horizons labels this record the PREDICTED descent trajectory (ESA/JPL, valid as of "
                               "2005-01-06), not the reconstructed one; fixes are therefore kind 'predicted'.")
                sources = [s for s in sources if s.get("id") != sid] + [src]
                tr = pc["track"]
                cumk = cum_km(tr, pc["pts"])
                for i in pc["pts"]:
                    n += 1
                    fid = fix_id("h", n)
                    f = make_fix(fid, pc["pull"], tr.ds[i], sid, "predicted")
                    f["_target"] = sc["target"] + pc["centre"]
                    new_fixes.append(f)
                    calc_fixes[fid] = {"why": pc["why"].get(i, "fit"), "horizonDays": round(pc["horizons"].get(i, 0.0), 5),
                                       "centre": pc["centre"], "cumKmInFrame": round(cumk[i], 1)}
                # Path legs (planetocentric-leg shape) for engine/subcraft.js.
                ids_here = {i: fix_id("h", n - len(pc["pts"]) + k + 1) for k, i in enumerate(pc["pts"])}
                for a, b in zip(pc["pts"], pc["pts"][1:]):
                    pa, pb = np.array(tr.p[a]), np.array(tr.p[b])
                    along = float(np.cross(pa, pb) @ np.cross(pa, tr.v[a]))
                    leg = {"type": "planetocentric", "primaryBody": pc["centre"],
                           "fromBody": {"relPos": raw_pos(pc["pull"], tr.ds[a]), "fix": ids_here[a]},
                           "toBody": {"relPos": raw_pos(pc["pull"], tr.ds[b]), "fix": ids_here[b]},
                           "departDate": hf.iso(tr.ds[a]), "arrivalDate": hf.iso(tr.ds[b])}
                    if along < 0:
                        leg["longWay"] = True
                    sub_paths.setdefault(sc["key"], []).append(leg)
                report["subcraft"][sc["key"]].append({"centre": pc["centre"], "samples": tr.n, "fixes": len(pc["pts"]),
                                                      "source": src})

    if "tour-measure" in parts:
        T = tour_measure(args, plan, flight)
        T.pop("pull")
        report["tour"] = T

    for f in fixes_old:
        f["_target"] = next((s.get("target") + (s.get("frame", {}).get("centre", "") if s.get("frame") else "")
                             for s in sources if s.get("id") == f["source"]), None)
    ids = final_ids(fixes_old, new_fixes)
    new_fixes, calc, calc_fixes, calc_burns, sub_paths = (with_ids(x, ids) for x in (new_fixes, calc, calc_fixes, calc_burns, sub_paths))
    out["legs"] = with_ids(out["legs"], ids)
    if "physical" in out:
        out["physical"] = with_ids(out["physical"], ids)
    gone = []
    if args.checked and "cruise" in parts:
        # The whole cruise was placed afresh from the checked files: an old Sun-centred fix it didn't place again is on no
        # leg, and may be one of the rows the check turned down.
        placed = {f["t"] for f in new_fixes}
        gone = [f["id"] for f in fixes_old if f["_target"] == plan["target"] and f["t"] not in placed]
        fixes_old = [f for f in fixes_old if f["id"] not in gone]
    merged, mrep = merge_fixes(fixes_old, new_fixes, now.date().isoformat())
    if "cruise" in parts and args.spot_check:
        mrep["spotCheck"] = spot_check(fixes_old, new_fixes, plan["target"], PULL_ROWS["cruise"], args.spot_check, 1.0)
        for m in mrep["spotCheck"]["moved"]:
            log(f"  WARNING kept fix {m['id']} ({m['t']}) moved {m['movedKm']:,.1f} km in Horizons' record: needs a full audit")
    mrep["dropped"] = gone
    report["merge"] = mrep
    for f in merged:
        f.pop("_target", None)

    if args.json:
        with open(args.json, "w") as fh:
            json.dump(report, fh, indent=1, default=lambda o: o.isoformat() if hasattr(o, "isoformat") else float(o))
    print_report(report)

    if args.write and ("cruise" in parts or "subcraft" in parts):
        out["schemaVersion"] = 2
        out["sources"] = sources
        out["frame"] = {"centre": "Sun", "plane": "ecliptic", "epoch": "J2000", "posUnit": "AU",
                        "velUnit": "AU/day", "time": "UTC",
                        "note": "default for fixes; a source with its own `frame` overrides it for its fixes"}
        # Sources this run added but no fix uses (every fix confirmed) are
        # dropped; flyby markers cite the source of the fix they sit on.
        used = {f["source"] for f in merged} | {h.get("source") for f in merged for h in f.get("history", [])}
        fsrc = {f["id"]: f["source"] for f in merged}
        for lg in out["legs"]:
            if lg.get("type") == "gravity_assist" and lg.get("fix") in fsrc:
                lg["source"] = fsrc[lg["fix"]]
        new_ids = {s["id"] for s in sources if s.get("type") in ("horizons", "spice") and s["id"].endswith(f"{now:%Y-%m-%d}")}
        sources = [s for s in sources if s["id"] not in new_ids or s["id"] in used]
        out["sources"] = sources
        kf = ((out.get("physical") or {}).get("thrust") or {}).get("kickFit")
        if kf and kf.get("source"):
            kf["source"] = source_kept(kf["source"], sources)
        rows, extras = hf.pack_fixes(merged)
        out.pop("fixes", None); out.pop("fixColumns", None); out.pop("fixExtras", None)
        out["fixColumns"] = hf.FIX_COLUMNS
        out["fixes"] = rows
        if extras:
            out["fixExtras"] = extras
        # A run of one part keeps what the others calculated (their fixes carry their own id letters: h for sub-craft).
        was = flight.get("calculated") or {}
        mine = lambda fid: fid[0] in {"cruise": "fs", "subcraft": "h"}.get(args.part, "fsh")
        have = {f["id"] for f in merged}
        kept_rows = [r for r in was.get("fixes", []) if r[0] in have and r[0] not in calc_fixes and not mine(r[0])]
        carried = {k: was[k] for k in ("legColumns", "legs", "provisional", "unknownForces", "predictedCoastMisses", "breaks") if k in was} if "cruise" not in parts else {}
        if "cruise" not in parts:
            calc_burns = was.get("burns", [])
        out["calculated"] = {
            "engine": hf.engine_version(), "tool": f"pull_horizons.py@{head}",
            "generated": hf.iso(now),
            "forceModel": ("two-body between fixes; n-body coast legs (planets, 1PN, physical.srp/thrust/mass) "
                           "between event fixes" if "provisional" in {**carried, **calc} else "two-body"),
            "tolerances": make_bounds(args).as_json() |
            {"speedRelaxedIn": plan.get("speedRelaxedIn", "planet zones, burn windows, first 3 days after launch")},
            "note": "Summary only. Per-leg radial/along/cross/speed errors, cumulative distance and implied "
                    "speed changes are regenerated by re-running the tool (--part ... --json, no --write).",
            "fixColumns": ["id", "why", "horizonDays"],
            "fixes": [[fid, c["why"], c["horizonDays"]] for fid, c in calc_fixes.items()] + kept_rows,
            "burns": calc_burns,
            **carried, **{k: calc[k] for k in ("legColumns", "legs", "provisional", "unknownForces", "predictedCoastMisses", "breaks") if k in calc}}
        # Sub-craft paths go on their craft[] entry (created minimal if absent;
        # names, agencies, events and the landed state are curated there).
        for ck, path_legs in sub_paths.items():
            crafts = out.setdefault("craft", [])
            entry = next((c for c in crafts if c.get("key") == ck), None)
            if entry is None:
                entry = {"key": ck, "role": "sub-craft", "parent": args.flight}
                crafts.append(entry)
            entry["path"] = path_legs
            entry["track"] = "path"
        # Key order: keep the existing fields first, schema-2 blocks after.
        dest = os.path.abspath(args.out) if args.out else path
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        hf.write_json(dest, out)
        log(f"wrote {os.path.relpath(dest, ROOT)}")
    return 0


def print_report(R):
    print(f"# pull_horizons {R['flight']} (HEAD {R['head']}, engine {R['engine']})")
    if "cruise" in R:
        c = R["cruise"]
        print(f"\n## Cruise: {c['samples']} truth samples, {c['fixes']} fixes, engine covered {c['covered']}")
        print("fix reasons:", c["fixWhy"])
        for x in c["cas"]:
            print(f"  CA {x['body']}: {x['t']} (grid {x['tGrid']}), {x['distKm']:,.1f} km from centre, alt {x['altKm']:,.1f} km")
        imp = [b for b in c["burns"] if b["kind"] == "impulsive"]
        print(f"burn residual floor {c['burnFloorMs'] * 1000:.2f} mm/s, threshold {c['burnThrMs']:.3f} m/s; impulsive {len(imp)}:")
        for b in imp:
            print(f"  {b['from']} .. {b['to']}  {b['dv_ms']:.3f} m/s (along {b['along_ms']:+.3f})")
        others = [b for b in c["burns"] if b["kind"] != "impulsive"]
        for b in others:
            print(f"  [{b['kind']}] {b['from']} .. {b['to']}  {b['dv_ms']:.3f} m/s")
        worst = sorted(c["legs"], key=lambda lg: -lg["ratio"])[:8]
        print("worst legs (engine): leg n maxKm maxRel timingS dvMs ratio ratioPosTiming")
        for lg in worst:
            print(f"  {lg['leg']:4d} {lg['n']:5d} {lg['maxKm']:12,.1f} {lg['maxRel']:.2e} {lg['timingS']:+8.1f} "
                  f"{lg['dvMs']:9.2f} {lg['ratio']:.2f} {lg['ratioPosTiming']:.2f}{' (speed relaxed)' if lg['speedRelaxed'] else ''}")
        fx = [lg for lg in c["legs"] if lg["kind"] == "fix"]
        if fx:
            print(f"fix legs: max {max(lg['maxKm'] for lg in fx):,.1f} km, max pos/timing ratio "
                  f"{max(lg['ratioPosTiming'] for lg in fx):.2f}")
        cl = [lg for lg in c["legs"] if lg["kind"] == "coast"]
        if cl:
            print(f"coast legs: {len(cl)}, max {max(lg['maxKm'] for lg in cl):,.1f} km, max pos/timing ratio "
                  f"{max(lg['ratioPosTiming'] for lg in cl):.2f}")
    if "coast" in R:
        print(f"coast placement: {R['coast']['fixes']} fixes, {R['coast']['legs']} coast legs, {R['coast']['provisional']} provisional midway fixes, "
              f"{R['coast']['unknownForces']} coasts with an unknown force in place of them, "
              f"{R['coast']['predictedMisses']} predicted coasts over the bound (kept); bound {R['coast']['bound']}")
    if "kicks" in R:
        k = R["kicks"]
        d = k["dvMs"] or {}
        print(f"kicks: {k['count']} ({k['byKind']}; time from {k['byTimeFrom']}); |dv| "
              + (f"min {d['min']:.4f}, median {d['median']:.4f}, max {d['max']:.4f}, total {d['total']:.3f} m/s; " if d else "")
              + f"largest check miss {k['fitKmMax']} km; {len(k['notKicks'])} burns keep fixes")
        for f in k["notKicks"]:
            print(f"  not a kick: {f['from']} .. {f['to']} {f['kind']} {f['name'] or ''}{f['n'] or ''}: {f['why']}")
    if "approach" in R:
        a = R["approach"]
        print(f"\n## Approach (Saturn-centred) from {a['handover']}: {a['samples']} samples, {a['fixes']} fixes")
        for b in a.get("burns", []):
            print(f"  burn {b['from']} .. {b['to']}  {b['dv_ms']:.3f} m/s (along {b['along_ms']:+.3f})")
        for lg in sorted(a["legs"], key=lambda lg: -lg["ratio"])[:5]:
            print(f"  leg {lg['leg']}: max {lg['maxKm']:,.2f} km, rel {lg['maxRel']:.2e}, timing {lg['timingS']:+.1f} s, ratio {lg['ratio']:.2f}")
    for k, pcs in R.get("subcraft", {}).items():
        for pc in pcs:
            print(f"\n## Sub-craft {k} ({pc['centre']}-centred): {pc['samples']} samples, {pc['fixes']} fixes")
    if "tour" in R:
        T = R["tour"]
        print(f"\n## Tour measurement: {T['covered']}/{T['samples']} samples; median {T['medianKm']:.1f} km, "
              f"max {T['maxKm']:,.1f} km, median rel {T['medianRel']:.1e}; {100 * T['fracOverPT']:.1f}% of samples over "
              f"the position/timing bounds; legs meeting them: {T['meets']}/{len(T['legs'])}")
        if T["estimate"]:
            print("refit estimate:", T["estimate"])
    if "merge" in R:
        print("\nmerge:", {k: (v if not isinstance(v, list) else len(v)) for k, v in R["merge"].items()})


if __name__ == "__main__":
    sys.exit(main())
