#!/usr/bin/env python3
"""Schema-2 checks for flight files (data/README.md "Flight file schema 2").

For every flight with `schemaVersion: 2` (or any of sources / fixes /
calculated), checks:
  - fixes are rows under `fixColumns` (hf.FIX_COLUMNS), with `fixExtras`
    keys naming fixes; fix ids are unique; source ids are unique;
  - every fix's `source` resolves to a `sources[]` entry, and every
    `history[].source` too;
  - every fix has t (UTC ISO, ending Z), tdbJd within 2 s of t's TDB
    (leap-second table), pos and vel of 3 numbers, kind tracked|predicted|approximate (no fit to tracking);
  - every leg endpoint with `fixedPos` (Sun-centred) or `relPos`
    (planet-centred) that names a `fix`: the fix exists, its source's frame
    matches (Sun for fixedPos; the leg's primaryBody for relPos), the
    position is exactly the fix's pos, and the leg date at that end equals
    the fix's t (as an instant);
  - every `fixedPos` endpoint in a schema-2 flight names a fix (the rule:
    measured points are fixes; calculated ones use `wp` into
    calculated.waypoints), and one that names a waypoint has its position,
    velocity and date;
  - calculated.fixes rows (under calculated.fixColumns) name fixes;
    calculated.legs rows (under legColumns) name lambert/planetocentric
    legs; calculated.burns name fixes; calculated has engine, tool
    (name@commit), forceModel, tolerances;
  - a gravity_assist leg (a flyby marker) followed by a fix leg names the
    fix the legs meet at, and its source resolves;
  - any `src`/`source` id named in events (milestones[].source,
    craft[].events[].source, timeline[].source) resolves;
  - coast legs (engine 0.18.0, `model: "nbody"`): both ends carry
    fixedPos, fixedVel (equal to the fix's vel) and a fix (or a calculated
    waypoint); join is blend
    or forward; no thrust list on a leg; physical.mass points have t, kg > 0;
    physical.thrust rows [from, to, dv1, dv2, dv3] in order, or arcs (laws:
    tRef, on intervals not overlapping, thrustMn (or throttle with
    power {f1Mn, fmaxMn, n})/alphaDeg/betaDeg polynomials) and kicks (t,
    dvMs, isp > 0 if given; in time order); kicks fitted by pull_horizons.py
    --coast carry timeFrom (list | list-day | published | residuals), fitKm,
    name and src for a published one, and physical.thrust.kickFit names the
    tool, commit, engine and Horizons source (in sources[]) with their count,
    and the operator's list it took times from, by source id (`list`);
    derived ones
    with tool and commit
    and kind known | calculated.
  - engine 0.22.0: mass points (the flight's and each craft[].physical.mass)
    in time order with a source (known) or how (calculated); a sub-craft's
    planetOrbit has primaryBody, contiguous phases with elements, starts at
    its separation, and `calculated` (if given) is a boolean.
  - physical.smallBodies (asteroids that pull, engine 0.32.0) each have a window for the flight in small_body_fixes.json.
  - craft[].shortName (if given) is 1-24 characters; separation.status (if
    given) is flown, planned or failed.

    tools/.venv/bin/python tools/check_schema2.py            # every flight
    tools/.venv/bin/python tools/check_schema2.py cassini psp
    tools/.venv/bin/python tools/check_schema2.py --file staging/bepicolombo/bepicolombo-subcraft.json

Exit 1 on any failure.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_fit as hf  # noqa: E402

FLIGHTS = os.path.join(hf.ROOT, "data", "flights")
KICK_TIME_FROM = ("list", "list-day", "published", "residuals")   # tools/coast_kicks.py
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


def to_dt(s):
    import datetime as dt
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def small_body_windows():
    """{body: its windows} of data/bodies/small_body_fixes.json."""
    with open(os.path.join(hf.ROOT, "data", "bodies", "small_body_fixes.json")) as f:
        return {k: b["windows"] for k, b in json.load(f)["bodies"].items()}


def is_vec(v):
    return isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)


def check(key, raw):
    errs = []
    sources = raw.get("sources", [])
    sids = [s.get("id") for s in sources]
    src_by = {s.get("id"): s for s in sources}
    if len(set(sids)) != len(sids):
        errs.append("duplicate source ids")
    fx = raw.get("fixes", [])
    if fx and not isinstance(fx[0], list):
        errs.append("fixes must be rows under fixColumns (compact form)")
    elif fx and raw.get("fixColumns") != hf.FIX_COLUMNS:
        errs.append(f"fixColumns {raw.get('fixColumns')} != {hf.FIX_COLUMNS}")
    for r in fx if fx and isinstance(fx[0], list) else []:
        if len(r) != len(hf.FIX_COLUMNS):
            errs.append(f"fix row {r[:1]} has {len(r)} values")
    try:
        fixes = hf.unpack_fixes(raw)
    except (ValueError, IndexError) as e:
        errs.append(f"fixes: {e}")
        fixes = []
    fids = [f.get("id") for f in fixes]
    if len(set(fids)) != len(fids):
        dup = sorted({x for x in fids if fids.count(x) > 1})
        errs.append(f"duplicate fix ids: {dup[:5]}")
    fix_by = {f.get("id"): f for f in fixes}
    for fid in raw.get("fixExtras") or {}:
        if fid not in fix_by:
            errs.append(f"fixExtras[{fid}] names no fix")
    for f in fixes:
        fid = f.get("id")
        if f.get("source") not in src_by:
            errs.append(f"fix {fid}: source {f.get('source')!r} not in sources")
        for h in f.get("history", []):
            if h.get("source") not in src_by:
                errs.append(f"fix {fid}: history source {h.get('source')!r} not in sources")
        if not ISO_Z.match(str(f.get("t", ""))):
            errs.append(f"fix {fid}: t {f.get('t')!r} is not UTC ISO ...Z")
            continue
        if not (is_vec(f.get("pos")) and is_vec(f.get("vel"))):
            errs.append(f"fix {fid}: pos/vel must be 3 numbers each")
        if f.get("kind") not in ("tracked", "predicted", "approximate"):
            errs.append(f"fix {fid}: kind {f.get('kind')!r}")
        try:
            want = hf.tdb_jd(hf.utc(f["t"]))
            if abs(want - f.get("tdbJd", 0)) * 86400 > 2:
                errs.append(f"fix {fid}: tdbJd {f.get('tdbJd')} is {(f.get('tdbJd', 0) - want) * 86400:+.1f} s from t")
        except ValueError as e:
            errs.append(f"fix {fid}: {e}")

    def frame_of(fix):
        s = src_by.get(fix.get("source"), {})
        return (s.get("frame") or raw.get("frame") or {}).get("centre", "Sun")

    way_by = {w.get("id"): w for w in (raw.get("calculated") or {}).get("waypoints", [])}
    all_legs = [(f"leg {i}", leg) for i, leg in enumerate(raw.get("legs", []))]
    for c in raw.get("craft", []):
        all_legs += [(f"craft {c.get('key')} path {i}", leg) for i, leg in enumerate(c.get("path", []))]
    for i, leg in all_legs:
        for end, dkey in (("fromBody", "departDate"), ("toBody", "arrivalDate")):
            ep = leg.get(end)
            if not isinstance(ep, dict):
                continue
            pkey = "fixedPos" if "fixedPos" in ep else ("relPos" if "relPos" in ep else None)
            if pkey is None:
                continue
            fid = ep.get("fix")
            if fid is None and pkey == "fixedPos" and "wp" in ep:
                w = way_by.get(ep["wp"])
                if w is None:
                    errs.append(f"{i} {end}: waypoint {ep['wp']!r} not found")
                    continue
                if ep["fixedPos"] != w.get("pos"):
                    errs.append(f"{i} {end}: fixedPos != waypoints[{ep['wp']}].pos")
                if "fixedVel" in ep and ep["fixedVel"] != w.get("vel"):
                    errs.append(f"{i} {end}: fixedVel != waypoints[{ep['wp']}].vel")
                try:
                    if hf.utc(leg[dkey]) != hf.utc(w["t"]):
                        errs.append(f"{i} {end}: {dkey} {leg[dkey]} != waypoint {ep['wp']} t {w['t']}")
                except (KeyError, ValueError) as e:
                    errs.append(f"{i} {end}: bad date ({e})")
                continue
            if fid is None:
                if pkey == "fixedPos":
                    errs.append(f"{i} {end}: fixedPos without a fix (or wp) reference")
                continue
            f = fix_by.get(fid)
            if f is None:
                errs.append(f"{i} {end}: fix {fid!r} not found")
                continue
            want_frame = "Sun" if pkey == "fixedPos" else leg.get("primaryBody")
            if frame_of(f) != want_frame:
                errs.append(f"{i} {end}: fix {fid} is {frame_of(f)}-centred, leg wants {want_frame}")
            if ep[pkey] != f["pos"]:
                errs.append(f"{i} {end}: {pkey} != fixes[{fid}].pos")
            if "fixedVel" in ep and ep["fixedVel"] != f.get("vel"):
                errs.append(f"{i} {end}: fixedVel != fixes[{fid}].vel")
            try:
                if hf.utc(leg[dkey]) != hf.utc(f["t"]):
                    errs.append(f"{i} {end}: {dkey} {leg[dkey]} != fix {fid} t {f['t']}")
            except (KeyError, ValueError) as e:
                errs.append(f"{i} {end}: bad date ({e})")

    # coast legs (engine 0.18.0): integrated from a fix with its velocity
    for i, leg in all_legs:
        if leg.get("model") is None:
            continue
        if leg.get("model") != "nbody":
            errs.append(f"{i}: model {leg.get('model')!r} (only 'nbody' is known)")
            continue
        for end in ("fromBody", "toBody"):
            ep = leg.get(end)
            if not (isinstance(ep, dict) and "fixedPos" in ep and is_vec(ep.get("fixedVel")) and (ep.get("fix") or ep.get("wp"))):
                errs.append(f"{i} {end}: an nbody leg needs fixedPos, fixedVel and a fix (or a calculated waypoint)")
        if leg.get("join", "blend") not in ("blend", "forward"):
            errs.append(f"{i}: join must be blend or forward")
        if leg.get("thrust"):
            errs.append(f"{i}: a leg carries no thrust list (give it in physical.thrust)")
    if "ephemeris" in raw:   # engine 0.23.0-0.25.0
        errs.append("ephemeris: a flight carries no planet positions; they are mission waypoints in planet_fixes.json (engine 0.26.0)")
    phys = raw.get("physical")

    def mass_points(series, what):   # engine 0.22.0: the flight's (primary's) and each sub-craft's own
        last = None
        for p in series:
            if not (isinstance(p.get("kg"), (int, float)) and p["kg"] > 0 and isinstance(p.get("t"), str)
                    and p.get("kind") in ("known", "calculated")):
                errs.append(f"{what}: {p} needs t, kg > 0 and kind known | calculated")
                continue
            if not (p.get("source") if p["kind"] == "known" else (p.get("how") or p.get("source"))):
                errs.append(f"{what}: {p['t']} needs a source (known) or how (calculated)")
            if last and to_dt(p["t"]) < to_dt(last):
                errs.append(f"{what}: {p['t']} before {last} (points in time order)")
            last = p["t"]
    if phys is not None:
        mass_points(phys.get("mass", []), "physical.mass")
        for b in phys.get("smallBodies", []):    # engine 0.32.0: an asteroid pulls from its fixes, so the flight needs them
            if not any(w["flight"] == raw.get("key") for w in small_body_windows().get(b, [])):
                errs.append(f"physical.smallBodies: {b} has no window for this flight in data/bodies/small_body_fixes.json")
        th = phys.get("thrust")
        if th is not None:   # engine 0.19.0: rows [from, to, dv1, dv2, dv3], in time order, not overlapping
            if th.get("frame", "rtn") not in ("rtn", "inertial"):
                errs.append(f"physical.thrust.frame {th.get('frame')!r} (rtn | inertial)")
            if th.get("source") == "derived" and not (th.get("tool") and th.get("commit")):
                errs.append("physical.thrust: derived rows need tool and commit")
            prev = None
            for r in th.get("rows", []):
                ok = (isinstance(r, list) and len(r) == 5 and all(isinstance(q, str) for q in r[:2])
                      and all(isinstance(q, (int, float)) for q in r[2:]))
                if not ok:
                    errs.append(f"physical.thrust row {r}: [from, to, dv1, dv2, dv3]")
                    continue
                if not r[0] < r[1] or (prev and r[0] < prev):
                    errs.append(f"physical.thrust row {r[:2]}: out of order or overlapping")
                prev = r[1]
            if th.get("arcs") is not None and th.get("rows") is not None:
                errs.append("physical.thrust: arcs (laws) or rows, not both")
            if th.get("arcs") is not None and not phys.get("mass"):
                errs.append("physical.thrust: arcs need physical.mass (a = F / m)")
            ivs = []
            pw = th.get("power")
            if pw is not None and not (isinstance(pw, dict) and all(isinstance(pw.get(k), (int, float)) for k in ("f1Mn", "fmaxMn", "n"))
                                       and pw["f1Mn"] > 0 and pw["fmaxMn"] > 0):
                errs.append("physical.thrust.power: {f1Mn > 0, fmaxMn > 0, n}")
            for a in th.get("arcs", []):
                if (a.get("throttle") is None) == (a.get("thrustMn") is None):
                    errs.append(f"physical.thrust arc {a.get('tRef')}: thrustMn, or throttle with physical.thrust.power")
                    continue
                if a.get("throttle") is not None and pw is None:
                    errs.append(f"physical.thrust arc {a.get('tRef')}: a throttle needs physical.thrust.power")
                polys = [a.get("thrustMn", a.get("throttle")), a.get("alphaDeg"), a.get("betaDeg")]
                if not (isinstance(a.get("tRef"), str) and isinstance(a.get("on"), list) and a["on"]
                        and all(isinstance(c, list) and c and all(isinstance(q, (int, float)) for q in c) for c in polys[:1])
                        and all(c is None or (isinstance(c, list) and all(isinstance(q, (int, float)) for q in c)) for c in polys[1:])):
                    errs.append(f"physical.thrust arc {a.get('tRef')}: tRef, on [[from, to], ...], thrustMn or throttle [...], alphaDeg, betaDeg")
                    continue
                for iv in a["on"]:
                    if not (isinstance(iv, list) and len(iv) == 2 and all(isinstance(q, str) for q in iv) and iv[0] < iv[1]):
                        errs.append(f"physical.thrust arc {a['tRef']}: on interval {iv} is [from, to] with from < to")
                    else:
                        ivs.append(iv)
            ivs.sort()
            for x, y in zip(ivs, ivs[1:]):
                if y[0] < x[1]:
                    errs.append(f"physical.thrust arcs: on intervals {x} and {y} overlap")
            fitted = 0
            for q in th.get("kicks", []):
                if not (isinstance(q.get("t"), str) and isinstance(q.get("dvMs"), list) and len(q["dvMs"]) == 3
                        and all(isinstance(x, (int, float)) for x in q["dvMs"])):
                    errs.append(f"physical.thrust kick {q}: t, dvMs [dR, dT, dN]")
                    continue
                if q.get("isp") is not None and not (isinstance(q["isp"], (int, float)) and q["isp"] > 0):
                    errs.append(f"physical.thrust kick {q['t']}: isp > 0 (s)")
                if "timeFrom" in q:     # fitted to Horizons by pull_horizons.py --coast (tools/coast_kicks.py)
                    fitted += 1
                    if q["timeFrom"] not in KICK_TIME_FROM:
                        errs.append(f"physical.thrust kick {q['t']}: timeFrom {q['timeFrom']!r} ({' | '.join(KICK_TIME_FROM)})")
                    if q["timeFrom"] == "published" and not (q.get("name") and q.get("src")):
                        errs.append(f"physical.thrust kick {q['t']}: a published manoeuvre names itself (name) and its source (src)")
                    if q.get("src") and q["src"] not in src_by:
                        errs.append(f"physical.thrust kick {q['t']}: src {q['src']!r} is not in sources[]")
                    if not isinstance(q.get("fitKm"), (int, float)):
                        errs.append(f"physical.thrust kick {q['t']}: fitKm (the fit's largest miss, km)")
            kicks_t = [q.get("t") for q in th.get("kicks", []) if isinstance(q.get("t"), str)]
            if kicks_t != sorted(kicks_t):
                errs.append("physical.thrust.kicks: not in time order")
            kf = th.get("kickFit")
            if fitted and not (isinstance(kf, dict) and kf.get("tool") and kf.get("commit") and kf.get("source") and kf.get("engine")):
                errs.append("physical.thrust: fitted kicks need kickFit {tool, commit, source (the Horizons source), engine}")
            elif kf and kf.get("source") not in src_by:
                errs.append(f"physical.thrust.kickFit.source {kf.get('source')!r} is not in sources[]")
            elif kf and kf.get("list") is not None and kf["list"] not in src_by:
                errs.append(f"physical.thrust.kickFit.list {kf['list']!r} is not a source id in sources[] (cite the list, "
                            "not a file)")
            elif kf and kf.get("count") != fitted:
                errs.append(f"physical.thrust.kickFit.count {kf.get('count')} but {fitted} fitted kicks")
    calc = raw.get("calculated")
    if calc is not None:
        for k in ("engine", "tool", "forceModel", "tolerances", "generated"):
            if k not in calc:
                errs.append(f"calculated.{k} missing")
        if "tool" in calc and not re.match(r"^[\w.\-]+@[0-9a-f]{7,40}$", str(calc["tool"])):
            errs.append(f"calculated.tool {calc['tool']!r} is not name@commit")
        if calc.get("fixColumns") != ["id", "why", "horizonDays"]:
            errs.append(f"calculated.fixColumns {calc.get('fixColumns')}")
        for r in calc.get("fixes") or []:
            if r[0] not in fix_by:
                errs.append(f"calculated.fixes row {r[0]} names no fix")
        # Every fix has its reason (a writer once recorded only the last fix: ba05200).
        if calc.get("fixes") is not None:
            have = {r[0] for r in calc["fixes"]}
            missing = [fid for fid in fix_by if fid not in have]
            if missing:
                errs.append(f"calculated.fixes: no row for {len(missing)} of {len(fix_by)} fixes (first {missing[0]})")
        legs_all = raw.get("legs", [])
        if calc.get("legs") and calc.get("legColumns") != ["leg", "maxKm", "timingS", "ratio"]:
            errs.append(f"calculated.legColumns {calc.get('legColumns')}")
        for r in calc.get("legs") or []:
            li = r[0]
            if not (isinstance(li, int) and 0 <= li < len(legs_all) and legs_all[li].get("type") in ("lambert", "planetocentric")):
                errs.append(f"calculated.legs row {li} is not a lambert/planetocentric leg")
        for b in calc.get("burns") or []:
            for fid in b.get("fixes", []):
                if fid not in fix_by:
                    errs.append(f"calculated.burns {b.get('from')}: fix {fid} not found")
        # Provisional midway fixes (pull_horizons.py --coast): each listed entry names a
        # fix whose why is "provisional", with its miss and the engine that needed it;
        # every provisional fix is listed (tools/check_provisional_fixes.py retests them).
        prov = calc.get("provisional") or []
        why_of = {r[0]: r[1] for r in calc.get("fixes") or []}
        for q in prov:
            if q.get("fix") not in fix_by or why_of.get(q.get("fix")) != "provisional":
                errs.append(f"calculated.provisional {q.get('fix')}: not a fix with why 'provisional'")
            if not (isinstance(q.get("missKm"), (int, float)) and q.get("engine") and q.get("reason")):
                errs.append(f"calculated.provisional {q.get('fix')}: needs reason, missKm and engine")
        listed = {q.get("fix") for q in prov}
        for fid, w in why_of.items():
            if w == "provisional" and fid not in listed:
                errs.append(f"calculated.fixes {fid}: why 'provisional' but not in calculated.provisional")
        for w in calc.get("waypoints", []):
            if not w.get("generator"):
                errs.append(f"calculated.waypoints[{w.get('id')}]: no generator")

    # Flyby markers.
    legs_all = raw.get("legs", [])
    for i, leg in enumerate(legs_all):
        if leg.get("type") != "gravity_assist" or i + 1 >= len(legs_all):
            continue
        nxt = legs_all[i + 1].get("fromBody")
        if isinstance(nxt, dict) and nxt.get("fix"):
            if leg.get("fix") != nxt["fix"]:
                errs.append(f"leg {i}: flyby marker fix {leg.get('fix')!r} != next leg's start fix {nxt['fix']!r}")
            for sid in ([leg["source"]] if isinstance(leg.get("source"), str) else leg.get("source") or []):
                if sid not in src_by:
                    errs.append(f"leg {i}: source {sid!r} not in sources")

    # Event sources resolve.
    def need(sid, where):
        for s in ([sid] if isinstance(sid, str) else (sid or [])):
            if s not in src_by:
                errs.append(f"{where}: source {s!r} not in sources")
    for m in raw.get("milestones", []):
        if "source" in m:
            need(m["source"], f"milestone {m.get('date')}")
    for e in raw.get("timeline", []):
        if "source" in e:
            need(e["source"], f"timeline {e.get('start')}")
    for c in raw.get("craft", []):
        # craft[].shortName: the label titles and map markers use
        if "shortName" in c and not (isinstance(c["shortName"], str) and 0 < len(c["shortName"]) <= 24):
            errs.append(f"craft {c.get('key')} shortName: a label of 1-24 characters")
        st = (c.get("separation") or {}).get("status")
        if st not in (None, "flown", "planned", "failed"):
            errs.append(f"craft {c.get('key')} separation status {st!r} (flown | planned | failed)")
        for part in ("separation", "landed", "end"):
            if isinstance(c.get(part), dict) and "source" in c[part]:
                need(c[part]["source"], f"craft {c.get('key')} {part}")
        if "source" in c:
            need(c["source"], f"craft {c.get('key')}")
        for e in c.get("events", []):
            need(e.get("source"), f"craft {c.get('key')} event {e.get('type')}")
        # engine 0.22.0: a sub-craft's own mass history and orbit phases
        if (c.get("physical") or {}).get("mass") is not None:
            mass_points(c["physical"]["mass"], f"craft {c.get('key')} physical.mass")
        po = c.get("planetOrbit")
        if po is not None:
            ph = po.get("phases") or []
            if c.get("role") != "sub-craft" or not po.get("primaryBody") or not ph:
                errs.append(f"craft {c.get('key')} planetOrbit: a sub-craft's, with primaryBody and phases")
            if "calculated" in po and not isinstance(po["calculated"], bool):
                errs.append(f"craft {c.get('key')} planetOrbit: calculated is true or false")
            for k, q in enumerate(ph):
                el = q.get("elements") or {}
                if not all(isinstance(el.get(f), (int, float)) for f in ("aKm", "e", "iDeg", "OmDeg0", "wDeg0", "M0Deg", "periodSiderealDays")) \
                        or not isinstance(q.get("epochDays"), (int, float)) or to_dt(q["end"]) < to_dt(q["start"]):
                    errs.append(f"craft {c.get('key')} planetOrbit phase {k}: start <= end, epochDays and elements")
                if k and q["start"] != ph[k - 1]["end"] and abs((to_dt(q["start"]) - to_dt(ph[k - 1]["end"])).total_seconds()) > 1:
                    errs.append(f"craft {c.get('key')} planetOrbit phase {k}: starts {q['start']}, the last ended {ph[k - 1]['end']}")
            sep = (c.get("separation") or {}).get("t")
            if ph and sep and abs((to_dt(ph[0]["start"]) - to_dt(sep)).total_seconds()) > 1:
                errs.append(f"craft {c.get('key')} planetOrbit starts {ph[0]['start']}, not at the separation {sep}")
    for s in sources:
        if s.get("type") == "publication" and not (s.get("citation") or s.get("url")):
            errs.append(f"source {s.get('id')}: publication without citation or url")
    return errs


def main():
    args = sys.argv[1:]
    files = {}
    while "--file" in args:   # a staged flight file (audit staging) in place of data/flights/<key>.json
        i = args.index("--file")
        files[json.load(open(args[i + 1], encoding="utf-8"))["key"]] = args[i + 1]
        del args[i:i + 2]
    keys = args + [k for k in files if k not in args]
    keys = keys or sorted(f[:-5] for f in os.listdir(FLIGHTS) if f.endswith(".json") and f != "manifest.json")
    bad = 0
    n = 0
    for key in keys:
        with open(files.get(key) or os.path.join(FLIGHTS, key + ".json"), encoding="utf-8") as f:
            raw = json.load(f)
        if not (raw.get("schemaVersion") == 2 or any(k in raw for k in ("sources", "fixes", "calculated"))):
            if args or files:
                print(f"{key}: not schema 2 (skipped)")
            continue
        n += 1
        errs = check(key, raw)
        if errs:
            bad += 1
            print(f"{key}: {len(errs)} problem(s)")
            for e in errs[:40]:
                print("   ", e)
        else:
            print(f"{key}: ok ({len(raw.get('fixes', []))} fixes, {len(raw.get('sources', []))} sources)")
    print(f"{n} schema-2 flight(s), {bad} with problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
