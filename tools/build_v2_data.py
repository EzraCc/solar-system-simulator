#!/usr/bin/env python3
"""Builds v2/data/ -- the v2 app's lazily loaded, content-hashed data -- from
v1's data/ files. The contract is docs/v2-port-plan.md section 1.2; this
script is the only thing that writes v2/data/ (never hand-edit it; the
output is committed).

Tiers (what the v2 app fetches, and when):

  tier 0   manifest.json (unhashed, tiny) -> index.<h>.json: every flight's
           light record (raw top-level fields minus legs, planetOrbit,
           heliospherePath and the text/asset fields), a `files` map naming
           its other files, and `derived` (filled by the headless JS core,
           see derive_hook below). Loaded at boot.
  tier 0b  paths/<key>.<h>.json: the heliocentric legs, with each maximal
           run of consecutive `planetocentric` legs (same primaryBody)
           replaced by one placeholder
             {"type":"planet_stay","primaryBody":P,"departDate":..,
              "arrivalDate":..,"legRange":[i0,i1]}   (i1 inclusive)
           Fetched when the flight is visible or selected. Flat-schema
           flights (no `legs`) have no path file.
  tier 1   info/<key>.<h>.json: v1 text verbatim -- significance, statusNote,
           payload, assets, dataSources, timeline, milestones, *Source --
           and the audit's mission text (summary, goals, route, findings,
           surprises, modelNote, story, history, chapters, ...).
  tier 2   sys/<Primary>/<key>.<h>.json: {key, primaryBody, runs:[{legRange,
           legs}]} -- the original planetocentric legs; splicing each run
           back at its legRange restores v1's legs array exactly.
           sys/<Primary>/<key>.orbit.<YYYY>.<h>.json: one UTC year of a
           planetOrbit (meta = every key but phases; phases whose
           [start, end) overlaps the year -- a phase across New Year goes
           in both files).
  tier 3   helio.<h>.json: {key: heliospherePath}.
  other    bodies.<h>.json (= data/bodies/info.json), credits.<h>.json
           (= data/images/credits.json).

<h> is the first 10 hex chars of SHA-256 of the written bytes. JSON is
minified, UTF-8, ensure_ascii off; output is deterministic (the generation
time lives only in manifest.json). Values are copied unchanged (no
rounding: see FIXEDPOS_DECIMALS). Files in v2/data/ the new build doesn't reference
are deleted. Before writing, the build checks that every flight's legs
rebuild exactly from path + sys runs and that every planetOrbit phase lands
in a year file, and fails loudly otherwise.

    tools/.venv/bin/python tools/build_v2_data.py
    tools/.venv/bin/python tools/build_v2_data.py --derived derived.json   # precomputed derived fields instead
    tools/.venv/bin/python tools/build_v2_data.py --no-derive              # skip derive: derived = null
    tools/.venv/bin/python tools/check_v2_budget.py                        # then check the size budgets
"""

import argparse
import copy
import datetime as dt
import gzip
import hashlib
import json
import os
import sys

import build_v2_startup
import v2_preloads

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
SRC_FLIGHTS = os.path.join(REPO_ROOT, "data", "flights")
FLIGHTS_DIR = [None]    # --flights-dir: staged <key>.json files read in place of data/flights/<key>.json
SRC_BODIES = os.path.join(REPO_ROOT, "data", "bodies", "info.json")
SRC_PLANET_FIXES = os.path.join(REPO_ROOT, "data", "bodies", "planet_fixes.json")  # PL1; optional
SRC_MOON_FIXES = os.path.join(REPO_ROOT, "data", "bodies", "moon_fixes.json")  # PL1c system layer; optional
SRC_SMALL_BODY_FIXES = os.path.join(REPO_ROOT, "data", "bodies", "small_body_fixes.json")  # engine 0.16.0; optional
SRC_DWARF_FIXES = os.path.join(REPO_ROOT, "data", "bodies", "dwarf_planet_fixes.json")  # engine 0.35.0; tools/fit_dwarf_fixes.py
SRC_CREDITS = os.path.join(REPO_ROOT, "data", "images", "credits.json")
OUT_DIR = os.path.join(REPO_ROOT, "v2", "data")

SCHEMA = 1
HASH_LEN = 10
# Was 9. Any rounding of fixedPos breaks parity with v1: the Lambert and
# gravity-assist fits amplify it (tools/check_v2_parity.py measured 30 km at
# 9 decimals and still 1.7 km at 12), while keeping full precision costs
# only ~6 KB gzip over all path files. None = no rounding.
FIXEDPOS_DECIMALS = None
COAST_PLANET_MARGIN_DAYS = 4   # engine/planetfixes.js

# Top-level flight fields that leave the index record for their own tier.
TIERED_FIELDS = {"legs", "planetOrbit", "heliospherePath",
                 "physical",    # engine 0.18.0: craft mass/area for coast legs, in the path file with the legs
                 }
# Schema 2 provenance (data/README.md): source states, published values and
# our derived fit values. Never in the boot index; one lazy file per flight.
PROV_FIELDS = ("sources", "fixColumns", "fixes", "fixExtras", "calculated", "frame",
               "forces")   # forces: e.g. forces.srp, where solar pressure matters (audit, engine 0.16.0)
# `craft` (docs/ux-plan.md §3.9: primary + sub-craft, agencies with roles)
# is mission text, so it rides in the info tier, not the boot index.
INFO_FIELDS = ["significance", "statusNote", "payload", "assets",
               "dataSources", "timeline", "milestones", "craft",
               # mission-audit text (docs/flight-audit-checklist.md §5-6; Lucy first): lazy, never at boot
               "summary", "goals", "route", "findings", "surprises", "modelNote", "story",
               "history", "chapters", "statusDetail", "related", "auditRecord"]
NOTE_FIELDS = {"_designNote"}   # notes to ourselves in data/flights: not shipped
# Text and records inside `physical` that say where a number came from. The
# engine doesn't read them, so the path file goes without; the provenance
# file has `physical` whole (physicalRecord).
PHYSICAL_NOTES = {"how", "source", "src", "note", "about", "kickFit", "command", "tool", "commit", "massSummary", "timeFrom", "fitKm", "name", "file"}


def without_notes(obj):
    if isinstance(obj, dict):
        return {k: without_notes(v) for k, v in obj.items() if k not in PHYSICAL_NOTES}
    return [without_notes(v) for v in obj] if isinstance(obj, list) else obj


def is_info_field(name):
    return name in INFO_FIELDS or name.endswith("Source")


# ---------------------------------------------------------------- helpers

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def round_fixed_pos(obj):
    """Copy of obj with every `fixedPos` list rounded to FIXEDPOS_DECIMALS
    (unchanged when that is None)."""
    if FIXEDPOS_DECIMALS is None:
        return obj
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "fixedPos" and isinstance(v, list):
                out[k] = [round(x, FIXEDPOS_DECIMALS) for x in v]
            else:
                out[k] = round_fixed_pos(v)
        return out
    if isinstance(obj, list):
        return [round_fixed_pos(v) for v in obj]
    return obj


def parse_utc(s):
    """ISO date or datetime (with or without Z) -> aware UTC datetime."""
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = dt.datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc)


def planned_spans(raw):
    """[[from, to], ...]: when the drawn path follows a plan and not tracking. A leg is planned when it ends on a
    fix of kind 'predicted' (or starts on one and ends on none). Where tracking stops inside such a leg, at the end of
    its source's fitThrough day, the plan starts there. Legs that meet are one span; calculated legs are left out."""
    cols = raw.get("fixColumns")
    if not cols or "kind" not in cols:
        return []
    fixes = {f["id"]: f for f in (dict(zip(cols, row)) for row in raw["fixes"])}
    through = {s["id"]: s.get("fitThrough") for s in raw.get("sources", [])}
    out = []
    for leg in raw.get("legs", []):
        a, b = (fixes.get(leg[k].get("fix")) if isinstance(leg.get(k), dict) else None for k in ("fromBody", "toBody"))
        end = b or a
        if leg.get("estimate") or not end or end["kind"] != "predicted":
            continue
        t0, t1 = leg["departDate"], leg["arrivalDate"]
        last = through.get(end["source"])
        if last and not (a and a["kind"] == "predicted"):
            stop = (parse_utc(last) + dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            if parse_utc(stop) == parse_utc(t1):
                continue            # tracked all the way to the first planned fix
            if parse_utc(t0) < parse_utc(stop) < parse_utc(t1):
                t0 = stop
        if out and parse_utc(out[-1][1]) == parse_utc(t0):
            out[-1][1] = t1
        else:
            out.append([t0, t1])
    return out


def launch_waypoint(raw):
    """{id, body, liftoff} of the calculated launch waypoint the first leg starts at, or None: the engine's departure and
    timeline need to know it is a launch, and `calculated` stays in the provenance file."""
    first = next((leg for leg in raw.get("legs") or [] if leg.get("type") != "gravity_assist"), None)
    start = first.get("fromBody") if first and first.get("type") == "lambert" else None
    wp = start.get("wp") if isinstance(start, dict) else None
    for w in (raw.get("calculated") or {}).get("waypoints") or []:
        if wp and w["id"] == wp and w.get("kind") == "launch" and w.get("body"):
            return {"id": wp, "body": w["body"], **({"liftoff": w["liftoff"]} if w.get("liftoff") else {})}
    return None


class Writer:
    """Collects output files (relative path -> bytes) with hashed names."""

    def __init__(self):
        self.files = {}

    def add(self, stem, obj, hashed=True):
        """stem like 'paths/voyager_1' -> 'paths/voyager_1.<h>.json'."""
        data = dump_bytes(obj)
        if hashed:
            h = hashlib.sha256(data).hexdigest()[:HASH_LEN]
            rel = f"{stem}.{h}.json"
        else:
            rel = f"{stem}.json"
        if rel in self.files and self.files[rel] != data:
            raise SystemExit(f"build_v2_data: two different files named {rel}")
        self.files[rel] = data
        return rel


# ---------------------------------------------------------------- splitting

PLANET_CHUNK_YEARS = list(range(1960, 2040, 10))  # chunk edges; first and last chunks are open-ended


def split_planet_fixes(w, src):
    """data/bodies/planet_fixes.json -> planets/meta (sources, calculated:
    provenance, never fetched at boot) and one planets/<decade> file per
    decade, fixes rounded to 1e-11 AU (2 m) and 1e-13 AU/day. Each chunk covers [from, to) in days since
    J2000 (UT; null = open) and carries every fix inside plus the nearest
    one beyond each edge, so the engine interpolates there exactly as from
    the whole file (both methods use only the two bracketing fixes)."""
    edges = [(dt.date(y, 1, 1) - dt.date(2000, 1, 1)).days - 0.5 for y in PLANET_CHUNK_YEARS]
    bounds = list(zip([None] + edges, edges + [None]))
    ids = [str(PLANET_CHUNK_YEARS[0] - 10)] + [str(y) for y in PLANET_CHUNK_YEARS]
    meta = {k: v for k, v in src.items() if k != "bodies"}
    meta["bodies"] = {n: {k: v for k, v in b.items() if k != "fixes"} for n, b in src["bodies"].items()}
    out = {"meta": w.add("planets/meta", meta), "chunks": []}
    for cid, (lo, hi) in zip(ids, bounds):
        bodies = {}
        for name, b in src["bodies"].items():
            rows = sorted(b["fixes"], key=lambda r: r[0])
            ts = [r[0] - 2451545.0 for r in rows]
            i0 = 0 if lo is None else max(0, max([i for i, t in enumerate(ts) if t < lo], default=0))
            i1 = len(rows) - 1 if hi is None else min(len(rows) - 1, min([i for i, t in enumerate(ts) if t >= hi], default=len(rows) - 1))
            bodies[name] = {"method": b.get("method", "hermite"), **({"hermiteDays": b["hermiteDays"]} if b.get("hermiteDays") else {}),
                            "fixes": [[r[0], *(round(x, 11) for x in r[1:4]), *(round(x, 13) for x in r[4:7])] for r in rows[i0:i1 + 1]]}
        chunk = {"id": cid, "from": lo, "to": hi, "fixColumns": src["fixColumns"], "bodies": bodies}
        out["chunks"].append({"id": cid, "from": lo, "to": hi, "file": w.add(f"planets/{cid}", chunk)})
    return out


def planet_chunks_for(t0, t1):
    """Ids of the planet chunks a coast between two ISO times needs (engine planetFixChunksFor, same margin)."""
    a, b = ((parse_utc(t).replace(tzinfo=None) - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400 for t in (t0, t1))
    edges = [(dt.date(y, 1, 1) - dt.date(2000, 1, 1)).days - 0.5 for y in PLANET_CHUNK_YEARS]
    ids = [str(PLANET_CHUNK_YEARS[0] - 10)] + [str(y) for y in PLANET_CHUNK_YEARS]
    lo, hi = [None] + edges, edges + [None]
    return [i for i, p, q in zip(ids, lo, hi)
            if (q is None or q > a - COAST_PLANET_MARGIN_DAYS) and (p is None or p <= b + COAST_PLANET_MARGIN_DAYS)]


def small_body_parts(src):
    """data/bodies/small_body_fixes.json split by flight: {flight: {body:
    {fixes, windows, push}}}, each flight's windows and the fixes inside them
    (engine smallbodyfixes.js). A flight's bodies matter only while it is
    shown, so they ride in its path file (fetched then; no request of
    their own, no bytes for flights never opened); a body two flights met
    comes with each."""
    parts = {}
    for name, b in src["bodies"].items():
        for wnd in b["windows"]:
            fx = [r for r in b["fixes"] if wnd["from"] - 1e-6 <= r[0] - 2451545.0 <= wnd["to"] + 1e-6]
            part = parts.setdefault(wnd["flight"], {}).setdefault(name, {"fixes": [], "windows": []})
            part["fixes"] = sorted({r[0]: r for r in part["fixes"] + fx}.values())
            part["windows"].append(wnd)
            if b.get("push"):   # a comet's own gas: what the engine flies, without the notes
                part["push"] = {k: v for k, v in b["push"].items() if k in ("accel", "sun", "delay")}
    return parts


def small_body_meta(w, src):
    """Sources, bounds and provenance: small_bodies/meta, never fetched by the app."""
    meta = {k: v for k, v in src.items() if k != "bodies"}
    meta["bodies"] = {n: {k: v for k, v in b.items() if k not in ("fixColumns", "fixes", "windows")} for n, b in src["bodies"].items()}
    return {"meta": w.add("small_bodies/meta", meta)}


def split_moon_fixes(w, src):
    """data/bodies/moon_fixes.json -> planets/moons/meta (sources and
    per-chunk errors, never fetched by the app) and one
    planets/moons/<system>/<decade> file per system and decade, holding
    every moon's fit for that decade (engine moonfixes.js). Each fit covers
    its own [from, to); chunks never need a neighbour's data."""
    keep = ("from", "to", "T0", "dk", "nb", "f", "c",            # spline form
            "form", "centre", "mu", "t", "s")                  # 'kepler' form (two-body arcs, Nereid)
    meta = {k: v for k, v in src.items() if k != "moons"}
    meta["moons"] = {n: {**{k: v for k, v in m.items() if k != "chunks"},
                         "chunks": {cid: {**{k: v for k, v in ch.items() if k != "pieces"},
                                          "pieces": [{k: v for k, v in p.items() if k not in ("c", "t", "s")} for p in ch["pieces"]]}
                                    for cid, ch in m["chunks"].items()}}
                     for n, m in src["moons"].items()}
    out = {"meta": w.add("planets/moons/meta", meta), "chunks": {}}
    by_sys = {}
    for name, m in src["moons"].items():
        for cid, ch in m["chunks"].items():
            by_sys.setdefault(m["system"], {}).setdefault(cid, {})[name] = [{k: p[k] for k in keep if k in p} for p in ch["pieces"]]
    for system in sorted(by_sys):
        table = []
        for cid in sorted(by_sys[system]):
            moons = by_sys[system][cid]
            lo = min(p["from"] for ps in moons.values() for p in ps)
            hi = max(p["to"] for ps in moons.values() for p in ps)
            chunk = {"system": system, "id": cid, "from": lo, "to": hi, "moons": moons}
            table.append({"id": cid, "from": lo, "to": hi, "file": w.add(f"planets/moons/{system}/{cid}", chunk)})
        out["chunks"][system] = table
    return out


def planet_runs(legs):
    """Maximal runs of consecutive planetocentric legs with one primary:
    list of (i0, i1 inclusive, primaryBody)."""
    runs = []
    i = 0
    while i < len(legs):
        leg = legs[i]
        if leg.get("type") != "planetocentric":
            i += 1
            continue
        prim = leg.get("primaryBody")
        j = i
        while (j + 1 < len(legs) and legs[j + 1].get("type") == "planetocentric"
               and legs[j + 1].get("primaryBody") == prim):
            j += 1
        runs.append((i, j, prim))
        i = j + 1
    return runs


def split_legs(legs):
    """-> (path_legs, {primary: [ {legRange, legs}, ... ]})"""
    runs = planet_runs(legs)
    path_legs, sys_runs = [], {}
    pos = 0
    for i0, i1, prim in runs:
        path_legs.extend(legs[pos:i0])
        path_legs.append({
            "type": "planet_stay",
            "primaryBody": prim,
            "departDate": legs[i0]["departDate"],
            "arrivalDate": legs[i1]["arrivalDate"],
            "legRange": [i0, i1],
        })
        sys_runs.setdefault(prim, []).append({"legRange": [i0, i1], "legs": legs[i0:i1 + 1]})
        pos = i1 + 1
    path_legs.extend(legs[pos:])
    return path_legs, sys_runs


def rebuild_legs(path_legs, sys_runs):
    """Inverse of split_legs, the way the v2 loader does it: splice each run
    back in place of its placeholder."""
    by_start = {}
    for prim, runs in sys_runs.items():
        for run in runs:
            by_start[run["legRange"][0]] = (prim, run)
    out = []
    for leg in path_legs:
        if leg.get("type") == "planet_stay":
            i0, i1 = leg["legRange"]
            prim, run = by_start.pop(i0)
            assert prim == leg["primaryBody"] and run["legRange"] == [i0, i1], leg
            assert len(out) == i0, f"placeholder at wrong index {len(out)} != {i0}"
            out.extend(run["legs"])
            assert len(out) == i1 + 1
        else:
            out.append(leg)
    assert not by_start, f"unused sys runs: {sorted(by_start)}"
    return out


def split_orbit_years(planet_orbit):
    """-> (meta, {year: [phases]}) with each phase in every UTC year its
    [start, end) overlaps."""
    meta = {k: v for k, v in planet_orbit.items() if k != "phases"}
    years = {}
    for n, ph in enumerate(planet_orbit.get("phases", [])):
        start, end = parse_utc(ph["start"]), parse_utc(ph["end"])
        if end <= start:  # degenerate window: keep it in its start year
            ys = [start.year]
        else:
            last = (end - dt.timedelta(microseconds=1)).year  # end is exclusive
            ys = range(start.year, last + 1)
        for y in ys:
            years.setdefault(y, []).append(ph)
        assert ys, f"phase {n} lands in no year"
    return meta, years


# ---------------------------------------------------------------- derived

def derive_hook(index):
    """Return {key: derived_dict} for every flight in the built index.

    Runs the v2 JS core headless on v1's full flight files (tools/v2_derive.py
    -> v2/dev/derive.html): launchDays, arrivalDays, span, colorIndex,
    primaries, destinations, endpoints. Never re-implemented in Python."""
    from v2_derive import derive
    derived = derive(flights_dir=FLIGHTS_DIR[0])
    missing = sorted(set(index) - set(derived))
    if missing:
        raise SystemExit(f"build_v2_data: derive gave no fields for {missing}")
    return derived


def planet_states_hook(variants):
    """-> ({key: {"<planet>@<t>": [x, y, z, vx, vy, vz]}}, stamp), from the
    committed planet fixes with the v2 engine (tools/v2_planet_states.py).
    No fixes file: no states."""
    if not os.path.exists(SRC_PLANET_FIXES):
        return {}, None
    from v2_planet_states import planet_states
    out, version = planet_states(variants)
    gen = load_json(SRC_PLANET_FIXES).get("calculated", {}).get("generated")
    # Full precision: the engine must reproduce the chunked fixes exactly.
    return out, {"engine": version, "planetFixes": gen}


# ---------------------------------------------------------------- build

# Agencies per flight, from the mission list (data/catalog/missions.json,
# whose `agency` strings come from its sources as written: "(USSR)",
# "NASA/ DOD", "SAS"). Light normalization for display only; the full
# agencies catalog (roles per craft, e.g. ESA MPO / JAXA Mio) is phase 7
# (v2/content/agencies.json) and replaces this table.
AGENCY_ALIASES = {
    "(USSR)": "USSR", "SAS": "USSR",       # SAS: Soviet Academy of Sciences
    "Lavochkin": "USSR",                   # Lavochkin bureau (Zond 3)
    "NASA-JPL": "NASA", "APL-JHU": "NASA",  # NASA missions run by JPL / APL
    "PRC": "CNSA", "RKA": "Roscosmos", "DFVLR": "DFVLR (West Germany)",
}
AGENCY_FALLBACK = {"marco_a": "NASA", "marco_b": "NASA"}  # blank in the list's source


def flight_aka():
    """key -> alternate names from the mission list (for search), plus the
    list entry's own name when it differs from the flight name."""
    path = os.path.join(REPO_ROOT, "data", "catalog", "missions.json")
    out = {}
    for m in load_json(path)["missions"]:
        names = [n for n in ([m.get("name")] + list(m.get("aka") or [])) if n]
        for key in m.get("flights") or []:
            out.setdefault(key, [])
            for n in names:
                if n not in out[key]:
                    out[key].append(n)
    return out


def flight_agencies():
    """key -> list of normalized agency names, from the mission list."""
    path = os.path.join(REPO_ROOT, "data", "catalog", "missions.json")
    out = {}
    for m in load_json(path)["missions"]:
        names = []
        for part in (m.get("agency") or "").split("/"):
            part = AGENCY_ALIASES.get(part.strip(), part.strip())
            if part and part not in names:
                names.append(part)
        for key in m.get("flights") or []:
            out[key] = names
    return out


def flight_file(key):
    """data/flights/<key>.json, or the staged copy in --flights-dir."""
    if FLIGHTS_DIR[0]:
        staged = os.path.join(FLIGHTS_DIR[0], key + ".json")
        if os.path.isfile(staged):
            return staged
    return os.path.join(SRC_FLIGHTS, key + ".json")


def build(derived_override=None, run_derive=True):
    manifest_src = load_json(os.path.join(SRC_FLIGHTS, "manifest.json"))
    order = manifest_src["order"]
    w = Writer()
    records = {}
    helio = {}
    stats = {"runs": 0, "orbit_years": 0, "phases": 0}

    agencies = flight_agencies()
    akas = flight_aka()
    pending_paths, state_variants = {}, {}
    orbit_files = {}   # {primary: {flight: {year: file}}}: one list per system, fetched by its view
    sb_src = load_json(SRC_SMALL_BODY_FIXES) if os.path.exists(SRC_SMALL_BODY_FIXES) else None
    sb_parts = small_body_parts(sb_src) if sb_src else {}
    for key in order:
        raw = load_json(flight_file(key))
        if raw.get("key", key) != key:
            raise SystemExit(f"build_v2_data: {key}.json has key {raw.get('key')!r}")
        record = {k: v for k, v in raw.items()
                  if k not in TIERED_FIELDS and k not in PROV_FIELDS and k != "schemaVersion" and k not in NOTE_FIELDS
                  and not is_info_field(k)}
        names = agencies.get(key) or ([AGENCY_FALLBACK[key]] if key in AGENCY_FALLBACK else [])
        if not names:
            raise SystemExit(f"build_v2_data: no agency for {key} in data/catalog/missions.json")
        record["agencies"] = names
        aka = [n for n in akas.get(key, []) if n != raw.get("name")]
        if aka:
            record["aka"] = aka  # search only; from data/catalog/missions.json
        # The info timeline's spans without their label text, so phases
        # (engine getFlightTimeline) and the Now list's row labels are exact
        # without fetching info files at boot. The info file's full timeline
        # replaces this on merge (registry Object.assign). ~2.8 KB gz total.
        tl = [{k: e[k] for k in ("body", "kind", "start", "end", "ongoing") if k in e}
              for e in (raw.get("timeline") or [])]
        record["timeline"] = tl  # [] = info has no timeline (rows needn't wait)
        planned = planned_spans(raw)
        if planned:
            record["planned"] = planned  # drawn as a plan, not as tracked; from the fixes' kind, which stays in prov
        launch = launch_waypoint(raw)
        if launch:
            record["launchWaypoint"] = launch   # a calculated flight's start (engine flights.js launchWaypoint)
        files = {}

        # tier 0b + tier 2 legs
        sys_files = {}
        if "legs" in raw:
            legs = round_fixed_pos(raw["legs"])
            path_legs, sys_runs = split_legs(legs)
            if rebuild_legs(copy.deepcopy(path_legs), copy.deepcopy(sys_runs)) != legs:
                raise SystemExit(f"build_v2_data: SELF-CHECK FAILED, {key} legs don't rebuild")
            pending_paths[key] = {"key": key, "legs": path_legs}  # written after the planet states (PL1b)
            if "physical" in raw:   # coast legs (engine 0.18.0) read it when they are solved
                pending_paths[key]["physical"] = without_notes(raw["physical"])
            coasts = [lg for lg in legs if lg.get("model") == "nbody"]
            if coasts:              # ... and need the planet chunks of their dates (engine 0.26.0)
                record["coastPlanets"] = planet_chunks_for(min(lg["departDate"] for lg in coasts), max(lg["arrivalDate"] for lg in coasts))
            state_variants[key] = [dict(raw, legs=path_legs), raw]
            for prim, runs in sys_runs.items():
                rel = w.add(f"sys/{prim}/{key}", {"key": key, "primaryBody": prim, "runs": runs})
                sys_files.setdefault(prim, {})["legs"] = rel
                stats["runs"] += len(runs)

        # tier 1
        info = {"key": key}
        for k in INFO_FIELDS:
            if k in raw:
                info[k] = raw[k]
        for k, v in raw.items():
            if k.endswith("Source"):
                info[k] = v
        # engine 0.22.0: a sub-craft's own orbit phases (craft[].planetOrbit,
        # BepiColombo's MPO and Mio after the separation) are a sys file of
        # their own, for the system view; the index names each one's span so
        # it knows to fetch it when the sub-craft is flying.
        sub_orbits = {}
        for c in raw.get("craft") or []:
            po = c.get("planetOrbit")
            if c.get("role") != "sub-craft" or not po or not po.get("phases"):
                continue
            ph = po["phases"]
            if any(parse_utc(p["end"]) < parse_utc(p["start"]) for p in ph):
                raise SystemExit(f"build_v2_data: {key} craft {c.get('key')} has a phase ending before it starts")
            sub_orbits.setdefault(po["primaryBody"], {})[c["key"]] = po
        if sub_orbits:
            info["craft"] = [{k: v for k, v in c.items() if k != "planetOrbit" or c["key"] not in sub_orbits.get(v.get("primaryBody"), {})}
                             for c in raw["craft"]]
        for prim, crafts in sub_orbits.items():
            sys_files.setdefault(prim, {})["subcraft"] = {k: [po["phases"][0]["start"], po["phases"][-1]["end"]] for k, po in crafts.items()}
            sys_files[prim]["subcraftFile"] = w.add(f"sys/{prim}/{key}.craft", {"key": key, "primaryBody": prim, "craft": crafts})
        files["info"] = w.add(f"info/{key}", info)

        # provenance tier (schema 2): only for flights that have it
        prov = {k: raw[k] for k in PROV_FIELDS if k in raw}
        if "physical" in raw:
            prov["physicalRecord"] = raw["physical"]
        if prov:
            prov["key"] = key
            prov["schemaVersion"] = raw.get("schemaVersion", 2)
            files["prov"] = w.add(f"prov/{key}", prov)

        # tier 2 orbit years
        if "planetOrbit" in raw:
            po = raw["planetOrbit"]
            prim = po["primaryBody"]
            meta, years = split_orbit_years(po)
            placed = {id(p) for ps in years.values() for p in ps}
            missing = [n for n, p in enumerate(po.get("phases", [])) if id(p) not in placed]
            if missing:
                raise SystemExit(f"build_v2_data: SELF-CHECK FAILED, {key} phases {missing} in no year")
            orbit = {}
            for y in sorted(years):
                orbit[str(y)] = w.add(f"sys/{prim}/{key}.orbit.{y}", {
                    "key": key, "primaryBody": prim, "year": y,
                    "meta": meta, "phases": years[y]})
            ys = sorted(years)
            if ys != list(range(ys[0], ys[-1] + 1)):
                raise SystemExit(f"build_v2_data: {key} has no orbit phases in some year of {ys[0]} to {ys[-1]}")
            sys_files.setdefault(prim, {})["orbit"] = [ys[0], ys[-1]]
            orbit_files.setdefault(prim, {})[key] = orbit
            stats["orbit_years"] += len(orbit)
            stats["phases"] += len(po.get("phases", []))

        if sys_files:
            files["sys"] = sys_files
        if "heliospherePath" in raw:
            helio[key] = raw["heliospherePath"]
            files["helio"] = True
            # F21: the Sol-view cutoff (where the legs end and the
            # heliosphere path starts), so the app knows without the helio
            # tier when the craft leaves the solar view.
            record["solViewEnd"] = raw["heliospherePath"]["points"][0][0]

        record["files"] = files
        record["derived"] = None
        records[key] = record
        if "legs" not in raw:
            state_variants[key] = [raw]

    # PL1b: the exact (fix-corrected) planet states each flight's legs use,
    # so its path is right at any view date without the planet chunks of
    # its flyby years: in the path file, or for flat-schema flights (no
    # path file) in the index record.
    pstates, pstamp = planet_states_hook(state_variants)
    for key in order:
        st = pstates.get(key) or {}
        if key in pending_paths:
            obj = pending_paths[key]
            if st:
                obj["planetStates"] = st
                obj["planetStatesFrom"] = pstamp
            if key in sb_parts:   # small-body fixes come with the path; the index names the bodies
                obj["smallBodyFixes"] = sb_parts[key]
                records[key]["smallBodyFixes"] = sorted(sb_parts[key])
            records[key]["files"]["path"] = w.add(f"paths/{key}", obj)
        elif st:
            records[key]["planetStates"] = st
        if key in sb_parts and key not in pending_paths:
            raise SystemExit(f"build_v2_data: {key} has small-body fixes but no path file to carry them")
    stats["planet_states"] = sum(len(v) for v in pstates.values())

    derived = derive_hook(records) if run_derive and derived_override is None else {}
    derived.update(derived_override or {})
    unknown = sorted(set(derived) - set(records))
    if unknown:
        raise SystemExit(f"build_v2_data: derived fields for unknown flights {unknown}")
    for key, d in derived.items():
        # engine 0.35.0: asteroids and comets still without fixes are drawn
        # only around their missions; those with fixes carry their own spans.
        rough = {b: s for b, s in (d.pop("bodyWindows", None) or {}).items() if b not in sb_parts.get(key, {})}
        if rough:
            records[key]["smallBodyWindows"] = rough
        records[key]["derived"] = d

    index = {
        "schema": SCHEMA,
        "order": order,
        "flights": records,
        "bodies": w.add("bodies", load_json(SRC_BODIES)),
        "credits": w.add("credits", load_json(SRC_CREDITS)),
        "helio": w.add("helio", helio),
    }
    index["orbitFiles"] = {prim: w.add(f"sys/{prim}/orbit-files", t) for prim, t in orbit_files.items()}
    # PL1: planet fixes, lazily by decade (tier 0 stays small). Absent
    # file: no key, v1's analytic planets.
    if os.path.exists(SRC_PLANET_FIXES):
        index["planets"] = split_planet_fixes(w, load_json(SRC_PLANET_FIXES))
    # PL1c: moon fixes, lazily by system and decade (loaded by system views).
    if os.path.exists(SRC_MOON_FIXES):
        index["moons"] = split_moon_fixes(w, load_json(SRC_MOON_FIXES))
    # Small-body fixes: asteroids and comets placed at craft interactions
    # (the fixes themselves ride in each flight's path file; this is meta).
    if os.path.exists(SRC_SMALL_BODY_FIXES):
        index["smallBodies"] = small_body_meta(w, load_json(SRC_SMALL_BODY_FIXES))
    # Dwarf planets for all years, fetched when one is to be drawn.
    if os.path.exists(SRC_DWARF_FIXES):
        index["dwarfs"] = w.add("small_bodies/dwarfs", {n: {"fixes": b["fixes"]} for n, b in load_json(SRC_DWARF_FIXES)["bodies"].items()})
    index_rel = w.add("index", index)
    generated = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    w.add("manifest", {"schema": SCHEMA, "generated": generated, "index": index_rel}, hashed=False)
    return w.files, stats


def write_out(files):
    os.makedirs(OUT_DIR, exist_ok=True)
    for rel, data in files.items():
        path = os.path.join(OUT_DIR, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(path, "rb") as f:
                if f.read() == data:
                    continue
        except FileNotFoundError:
            pass
        with open(path, "wb") as f:
            f.write(data)
    # Delete stale files (only inside v2/data/), then empty directories.
    keep = {os.path.normpath(os.path.join(OUT_DIR, rel)) for rel in files}
    removed = 0
    for root, dirs, names in os.walk(OUT_DIR, topdown=False):
        for name in names:
            path = os.path.normpath(os.path.join(root, name))
            if path not in keep:
                os.remove(path)
                removed += 1
        if root != OUT_DIR and not os.listdir(root):
            os.rmdir(root)
    return removed


def category(rel):
    if rel.startswith("paths/"):
        return "path"
    if rel.startswith("info/"):
        return "info"
    if rel.startswith("prov/"):
        return "provenance"
    if rel.startswith("sys/"):
        return "orbit-year" if ".orbit." in rel else "sys legs"
    if rel.startswith(("index.", "manifest.")):
        return "manifest+index"
    return rel.split(".")[0]  # bodies, credits, helio


def gz_len(data):
    return len(gzip.compress(data, compresslevel=9, mtime=0))


def print_summary(files):
    cats = {}
    for rel, data in files.items():
        cats.setdefault(category(rel), []).append((rel, len(data), gz_len(data)))
    print(f"{'category':<16}{'files':>6}{'raw KB':>10}{'gzip KB':>10}")
    tot_raw = tot_gz = 0
    for cat in sorted(cats):
        items = cats[cat]
        raw = sum(i[1] for i in items)
        gz = sum(i[2] for i in items)
        tot_raw += raw
        tot_gz += gz
        print(f"{cat:<16}{len(items):>6}{raw / 1024:>10.1f}{gz / 1024:>10.1f}")
    print(f"{'total':<16}{len(files):>6}{tot_raw / 1024:>10.1f}{tot_gz / 1024:>10.1f}")
    for cat in sorted(cats):
        items = cats[cat]
        if len(items) < 2:
            continue
        print(f"\nlargest {cat} (gzip KB / raw KB):")
        for rel, raw, gz in sorted(items, key=lambda i: -i[2])[:5]:
            print(f"  {gz / 1024:7.1f} {raw / 1024:8.1f}  {rel}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--derived", help="JSON file {key: derived fields} to use instead of running the derive step")
    ap.add_argument("--no-derive", action="store_true", help="skip the headless derive step (derived = null)")
    ap.add_argument("--dry-run", action="store_true", help="build and self-check, write nothing")
    ap.add_argument("--flights-dir", help="staged flight files <key>.json read in place of data/flights/<key>.json "
                    "(the derive step too); use with --out so v2/data is not overwritten")
    ap.add_argument("--out", help="write the built data here instead of v2/data (a scratch folder under the repo, "
                    "so the dev server can serve it for tools/check_v2_parity.py --data)")
    args = ap.parse_args()
    global OUT_DIR
    if args.flights_dir:
        FLIGHTS_DIR[0] = os.path.abspath(args.flights_dir)
    if args.out:
        OUT_DIR = os.path.abspath(args.out)
    override = load_json(args.derived) if args.derived else None
    files, stats = build(override, run_derive=not args.no_derive)
    print(f"self-check OK: {len(files)} files, {stats['runs']} planet_stay runs rebuild exactly, "
          f"{stats['phases']} orbit phases in {stats['orbit_years']} year files")
    if not args.dry_run:
        removed = write_out(files)
        if not args.out:
            build_v2_startup.write()   # sampled from the data just written
            v2_preloads.write()    # v2/index.html preloads the index by name
        print(f"wrote {os.path.relpath(OUT_DIR, REPO_ROOT)}/ ({removed} stale files removed)")
    print()
    print_summary(files)


if __name__ == "__main__":
    sys.exit(main())
