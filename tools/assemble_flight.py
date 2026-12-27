#!/usr/bin/env python3
"""One flight file from its pieces, in time order: calculated stretches, stays at a body, and Horizons stretches.

    assemble_flight.py pieces.json --out staging/pipeline/X/path/X.json
        [--text text.json --sources sources.json ... [--old data/flights/X.json] [--record docs/audits/X.md]]

pieces.json:

    {"key": "X", "flight": "data/flights/X.json",                    whose other fields are kept (default: this path)
     "modelNote": "...",                                             optional, written into the file
     "smallBodyFixes": "staging/.../small_body_fixes.json",          default data/bodies/small_body_fixes.json
     "pieces": [
       {"kind": "calculated", "file": "anchor_out.json"},            tools/anchor_path.py --out
       {"kind": "stay", "body": "itokawa", "from": UTC, "to": UTC},  the craft moves with the body
       {"kind": "horizons", "file": "placed.json"}, ...],            tools/pull_horizons.py --out (or any flight file on fixes)
     "gaps":   [{"from": UTC, "to": UTC, "why": "..."}],             no path there, and none is drawn
     "breaks": [{"t": UTC, "why": "..."}]}                           two pieces meet in time, not in place

Each piece keeps its own craft: its mass, light pressure, and thrust hold for its own stretch only ("physical": FILE on a
piece takes them from another file). Its legs are flown before and after, and must come out the same.

It stops when two pieces overlap, when they leave a gap or a jump nobody declared (or a declared one isn't there), when a
fix-to-fix leg runs across a jump of the record (put it in the plan's breaks: pull_horizons.py --plan), when a calculated
leg doesn't meet its far end, and when two pieces' craft properties have no place in one file. Nothing is moved to fit.
The text goes in as audit_text.py apply does it. Never written into data/ from uncommitted code.
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import anchor_path as ap  # noqa: E402
import audit_text  # noqa: E402
import coast_kicks as ck  # noqa: E402
import horizons_fit as hf  # noqa: E402

PATH_FIELDS = ("legs", "fixes", "fixColumns", "fixExtras", "frame", "calculated", "physical", "schemaVersion", "sources")
SAME_S = 1.0                    # files hold whole seconds: two pieces this near in time meet
MEET_KM = ap.MEET_KM            # and this near in place, past what the craft does in that second
JUMP_KM = 1000.0                # a fix-to-fix leg this far from the way its own fixes move runs across a jump (the paths' shape bound)
SAME_FLIGHT_KM = 1.0            # a leg's miss may change by this much between its own file and the whole one
WHERE_JS = r"""async ({ small, asks }) => {
  const E = await import('/engine/index.js');
  E.setSmallBodyFixes(small);
  return asks.map(([b, t]) => (E.SMALL_BODIES[b] ? E.missionSmallBodyState(b, t).pos : E.getBodyPositionAtDays(b, t)));
}"""


def stop(text):
    raise SystemExit("assemble_flight: " + text)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def swap(x, names):
    """x with ids replaced, in keys and running text too."""
    if isinstance(x, dict):
        return {swap(k, names): swap(v, names) for k, v in x.items()}
    if isinstance(x, list):
        return [swap(v, names) for v in x]
    if not isinstance(x, str) or not names:
        return x
    return names[x] if x in names else re.sub(r"\b[a-z]+\d{3,}\b", lambda m: names.get(m[0], m[0]), x)


# ------------------------------------------------------------------ the pieces
def calculated_piece(d):
    if not d.get("met"):
        stop(f"{d['name']} is not a path (anchor_path.py: its halves or legs don't meet)")
    at = {w["id"]: w for w in d["waypoints"]}
    legs = []
    for leg in d["legs"]:
        w = at[leg["fromBody"]["wp"]]
        if w["kind"] == "flyby" and legs:           # a marker, as at a fix: the legs either side draw the path
            legs.append({"type": "gravity_assist", "body": w["body"], "date": w["t"],
                         "periapsisKm": round(w["distanceKm"] - hf.RADIUS_KM[w["body"]], 1), "wp": w["id"], **({"source": w["source"]} if w.get("source") else {})})
        legs.append({**leg, "estimate": True})
    return {**d, "legs": legs, "calculated": {"waypoints": d["waypoints"]}, "fixes": [], "sources": [],
            "about": {k: d[k] for k in ("tool", "legsMissKm", "ionSpeedMs", "xenonKg", "mostThrustShare", "checks", "otherPaths") if k in d}}


def horizons_piece(d):
    if not d.get("fixes"):
        stop(f"{d['name']} has no fixes")
    return {**d, "about": {k: d.get("calculated", {}).get(k) for k in ("tool", "engine", "generated")}}


def read(spec):
    out = []
    for n, p in enumerate(spec["pieces"]):
        name = f"piece {n + 1} ({p.get('file') or 'stay at ' + str(p.get('body'))})"
        if p["kind"] == "stay":
            q = {"legs": [], "from": p["from"], "to": p["to"], "about": {"body": p["body"], **({"source": p["source"]} if p.get("source") else {})}}
        elif p["kind"] in ("calculated", "horizons"):
            q = {**load(p["file"]), "name": name}
            if p.get("physical"):
                own = load(p["physical"])
                q["physical"] = own.get("physical", own)
            q = calculated_piece(q) if p["kind"] == "calculated" else horizons_piece(q)
            q["from"], q["to"] = q["legs"][0]["departDate"], q["legs"][-1].get("arrivalDate") or stop(f"{name} doesn't end on a leg")
        else:
            stop(f"{name}: kind {p['kind']!r} (calculated, stay, horizons)")
        q.update(kind=p["kind"], name=name, body=p.get("body"))
        if not hf.utc(q["from"]) < hf.utc(q["to"]):
            stop(f"{name} ends before it starts")
        out.append(q)
    return out


# ------------------------------------------------------------------ do they meet?
def ends(eng, small, pieces):
    """Where each piece starts and ends: [(position AU, velocity AU/day or None)] x 2."""
    asks, out = [], []
    for p in pieces:
        for t, body in ((p["from"], p["body"] or p["legs"][0]["fromBody"]), (p["to"], p["body"] or p["legs"][-1]["toBody"])):
            asks.append((body, hf.engine_days(hf.utc(t))))
    named = [q for q in asks if isinstance(q[0], str)]
    at = iter(eng.page.evaluate(WHERE_JS, {"small": small, "asks": named}) if named else [])
    fixed = {}
    for p in pieces:
        if p["kind"] == "horizons":
            fixed.update({(p["name"], f["id"]): f["vel"] for f in hf.unpack_fixes(p)})
    for k, (body, _) in enumerate(asks):
        p = pieces[k // 2]
        out.append((next(at), None) if isinstance(body, str) else (body["fixedPos"], body.get("fixedVel") or fixed.get((p["name"], body.get("fix")))))
    return list(zip(out[::2], out[1::2]))


def joins(pieces, where, gaps, breaks):
    """Stops at an overlap, and at a gap or a jump that isn't declared. Returns the breaks and gaps found."""
    found, used = [], set()
    for (p, (_, a)), (q, (b, _)) in zip(zip(pieces, where), zip(pieces[1:], where[1:])):
        t0, t1 = hf.utc(p["to"]), hf.utc(q["from"])
        s = (t1 - t0).total_seconds()
        if s < -SAME_S:
            stop(f"{p['name']} runs to {p['to']}, and {q['name']} starts at {q['from']}: they overlap by {-s / 86400:,.3f} days")
        if s > SAME_S:
            g = next((k for k, x in enumerate(gaps) if hf.utc(x["from"]) <= t0 + dt.timedelta(seconds=SAME_S) and hf.utc(x["to"]) >= t1 - dt.timedelta(seconds=SAME_S)), None)
            if g is None:
                stop(f"nothing between {p['to']} ({p['name']}) and {q['from']} ({q['name']}), {s / 86400:,.3f} days: declare it in gaps")
            used.add(("gap", g))
            found.append({"kind": "gap", "from": p["to"], "to": q["from"], "why": gaps[g]["why"]})
            continue
        v = b[1] or a[1]
        move = [x * s / 86400 for x in v] if v else [0, 0, 0]
        km = math.dist([x + m for x, m in zip(a[0], move)], b[0]) * hf.AU_KM
        slack = MEET_KM + (math.hypot(*v) * hf.AU_KM / 86400 * SAME_S if v else 0)
        k = next((k for k, x in enumerate(breaks) if abs((hf.utc(x["t"]) - t0).total_seconds()) <= 60), None)
        if km > slack:
            if k is None:
                stop(f"{p['name']} and {q['name']} meet at {p['to']} but are {km:,.0f} km apart: declare it in breaks, or solve one of them again")
            used.add(("break", k))
            found.append({"kind": "break", "from": p["to"], "to": q["from"], "km": round(km, 1), "why": breaks[k]["why"]})
    for what, rows in (("gap", gaps), ("break", breaks)):
        for k, x in enumerate(rows):
            if (what, k) not in used:
                stop(f"the declared {what} at {x.get('t') or x['from']} isn't there")
    return found


def inside(p):
    """A Horizons piece's own legs: no hole that its plan didn't declare, no leg drawn across a jump."""
    vel = {f["id"]: f["vel"] for f in hf.unpack_fixes(p)}
    known = [(b["from"], b["to"]) for b in p.get("calculated", {}).get("breaks", [])]
    timed = [g for g in p["legs"] if g["type"] != "gravity_assist"]
    for a, b in zip(timed, timed[1:]):
        if a["type"] == b["type"] == "lambert" and a["arrivalDate"] != b["departDate"] and (a["arrivalDate"], b["departDate"]) not in known \
                and not (isinstance(a["toBody"], str) and a["toBody"] == b["fromBody"]):
            stop(f"{p['name']} has a hole from {a['arrivalDate']} to {b['departDate']} that its plan doesn't declare")
    for g in timed:
        if g["type"] != "lambert" or g.get("model") or isinstance(g["fromBody"], str) or isinstance(g["toBody"], str):
            continue
        va, vb = (g[e].get("fixedVel") or vel.get(g[e].get("fix")) for e in ("fromBody", "toBody"))
        days = (hf.utc(g["arrivalDate"]) - hf.utc(g["departDate"])).total_seconds() / 86400
        if not (va and vb) or days > 1:         # over longer legs the straight step says nothing
            continue
        off = math.dist([x + (u + w) / 2 * days for x, u, w in zip(g["fromBody"]["fixedPos"], va, vb)], g["toBody"]["fixedPos"]) * hf.AU_KM
        if off > JUMP_KM:
            stop(f"{p['name']}: the leg from {g['departDate']} to {g['arrivalDate']} runs across a jump of {off:,.0f} km: put it in the plan's breaks")


# ------------------------------------------------------------------ one craft from several
def by_time(rows, t="t"):
    return sorted(rows, key=lambda q: hf.utc(q[t]))


def masses(series, a, b):
    """The mass points of one piece from its start to its end, both included: past its own points a mass holds."""
    rows = by_time(series)
    ta, tb = hf.utc(a), hf.utc(b)

    def value(t):
        before, after = [q for q in rows if hf.utc(q["t"]) <= t], [q for q in rows if hf.utc(q["t"]) > t]
        if not before or not after:
            return (before or after)[-1 if before else 0]["kg"]
        p, q = before[-1], after[0]
        u = (t - hf.utc(p["t"])) / (hf.utc(q["t"]) - hf.utc(p["t"]))
        return p["kg"] + u * (q["kg"] - p["kg"])
    out = [q for q in rows if ta <= hf.utc(q["t"]) <= tb]
    edge = lambda t, d: {"t": t, "kg": round(value(d), 3), "kind": "calculated", "how": "this stretch's own mass, held to its edge"}  # noqa: E731
    if not out or hf.utc(out[0]["t"]) != ta:
        out.insert(0, edge(a, ta))
    if hf.utc(out[-1]["t"]) != tb:
        out.append(edge(b, tb))
    return out


def light(parts):
    """One physical.srp for pieces that each have their own: the area steps where they meet."""
    laws = [p["physical"]["srp"] for p in parts]
    if all(s == laws[0] for s in laws):
        return laws[0]
    if any(set(s) != {"cr", "areaM2"} or isinstance(s["areaM2"], dict) for s in laws):
        stop("the pieces' light pressure differs, and only cr with an area (or areas by date) can change from one to the next in one file")
    cr, area = laws[0]["cr"], []
    for p, s in zip(parts, laws):
        k = s["cr"] / cr             # only cr x area pushes: one cr for the file, the areas scaled to it
        rows = [{"t": q["t"], "kg": q["m2"]} for q in s["areaM2"]] if isinstance(s["areaM2"], list) else [{"t": p["since"], "kg": s["areaM2"]}]
        area += [{"t": q["t"], "m2": round(q["kg"] * k, 6)} for q in masses(rows, p["since"], p["to"])]
    return {"cr": cr, "areaM2": area}


def thrusts(parts, commit):
    """One physical.thrust. Every push must lie in its own piece."""
    parts = [p for p in parts if (p.get("physical") or {}).get("thrust")]
    if not parts:
        return None
    all_ = [p["physical"]["thrust"] for p in parts]
    one = lambda what, vals: vals[0] if all(v == vals[0] for v in vals) else stop(f"the pieces' thrust has different {what}, and one file takes one")  # noqa: E731
    out = {"frame": one("axes (frame)", [t.get("frame", "rtn") for t in all_])}
    power = [t["power"] for t in all_ if t.get("power")]
    if power:
        out["power"] = one("engine power laws (power)", power)
    if any(t.get("rows") for t in all_) and any(t.get("arcs") for t in all_):
        stop("one piece's thrust is in rows and another's in arcs: fit the rows with tools/thrust_model.py")
    second = dt.timedelta(seconds=SAME_S)
    for p, t in zip(parts, all_):
        a, b = hf.utc(p["from"]) - second, hf.utc(p["to"]) + second
        for u, v in [o for x in t.get("arcs", []) for o in x["on"]] + [r[:2] for r in t.get("rows", [])] + [(k["t"], k["t"]) for k in t.get("kicks", [])]:
            if hf.utc(u) < a or hf.utc(v) > b:
                stop(f"{p['name']} has thrust from {u} to {v}, outside its own stretch")
    arcs = sorted([x for t in all_ for x in t.get("arcs", [])], key=lambda x: hf.utc(x["on"][0][0]))
    rows = sorted([r for t in all_ for r in t.get("rows", [])], key=lambda r: hf.utc(r[0]))
    if arcs or not rows:
        out["arcs"] = arcs
    if rows:
        out["rows"] = rows
    out["kicks"] = by_time([k for t in all_ for k in t.get("kicks", [])])
    isp = [(p["from"], t["isp"]) for p, t in zip(parts, all_) if t.get("isp")]
    if isp:
        out["isp"] = isp[0][1]
        if len({i for _, i in isp}) > 1:
            out["ispBy"] = [{"from": a, "isp": i} for a, i in isp]
    refitted = [q for t in all_ for q in t.get("refitted", [])]
    if refitted:
        out["refitted"] = refitted
    fits = [t["kickFit"] for t in all_ if t.get("kickFit")]
    if fits:
        out["kickFit"] = {**fits[0], "count": sum(f["count"] for f in fits), **({"others": fits[1:]} if fits[1:] else {})}
    own = ("source", "tool", "commit", "engine", "how", "command", "isp", "ispChem")
    out.update(source="calculated", tool="tools/assemble_flight.py", commit=commit,
               parts=[{"from": p["from"], "to": p["to"], **{k: t[k] for k in own if t.get(k) is not None}} for p, t in zip(parts, all_)])
    return out


def craft(pieces, commit):
    """(physical, a warning per mass that goes up). A leg of a piece without a force the others have switches it off."""
    for q, p in zip([None, *pieces], pieces):       # files may differ by a part of a second where they meet: the earlier one's end counts
        p["since"] = max(q["to"], p["from"], key=hf.utc) if q else p["from"]
    parts = [p for p in pieces if p.get("physical")]
    out, said = {}, []
    massed = [p for p in parts if p["physical"].get("mass")]
    for p in massed:
        rows = masses(p["physical"]["mass"], p["since"], p["to"])
        old = out.get("mass", [])
        if old and rows[0]["kg"] > old[-1]["kg"]:
            said.append(f"the mass goes up from {old[-1]['kg']} to {rows[0]['kg']} kg at {p['since']}: each piece has its own estimate")
        out["mass"] = old + rows
    lit = [p for p in parts if p["physical"].get("srp")]
    if lit:
        out["srp"] = light(lit)
    warm = [p["physical"]["thermal"] for p in parts if p["physical"].get("thermal")]
    if warm:
        out["thermal"] = warm[0]
    bodies = [b for p in parts for b in p["physical"].get("smallBodies", [])]
    if bodies:
        out["smallBodies"] = list(dict.fromkeys(bodies))
    push = thrusts(parts, commit)
    if push:
        out["thrust"] = push
    known = {"mass", "massSummary", "srp", "thermal", "smallBodies", "thrust"}
    for p in parts:
        odd = set(p["physical"]) - known
        if odd:
            stop(f"{p['name']}: physical.{', '.join(sorted(odd))} has no rule here")
    for p in pieces:
        own = p.get("physical") or {}
        off = {}
        if lit and not own.get("srp"):
            off["srp"] = False
        if warm and own.get("thermal") != warm[0]:
            off["thermal"] = own.get("thermal") or False
        for g in p["legs"]:
            if off and g.get("model") == "nbody":
                g["forces"] = {**off, **g.get("forces", {})}
    return out, said


# ------------------------------------------------------------------ the file
def fly(eng, small, legs, physical):
    """{index: the larger miss, km} of the coast legs, as the app flies them."""
    at = [i for i, g in enumerate(legs) if g.get("model") == "nbody"]
    miss = eng.page.evaluate(ap.LEGS_JS, {"legs": [legs[i] for i in at], "phys": physical, "small": small}) if at else []
    return {i: max(m) for i, m in zip(at, miss)}


def unique(pieces):
    """Fix and source ids that two pieces both use get a new name in the later one; the same source twice stays one."""
    sources, fixes = {}, set()
    for p in pieces:
        names = {}
        for s in p.get("sources", []):
            i, n = s["id"], 2
            while i in sources and sources[i] != {**s, "id": i}:
                i, n = f"{s['id']}-{n}", n + 1
            if i != s["id"]:
                names[s["id"]] = i
            sources[i] = {**s, "id": i}
        mine = [r[0] for r in p.get("fixes", [])]
        taken = fixes | set(mine)
        for i in mine:
            if i in fixes:
                m, n = re.fullmatch(r"([a-z]+)(\d+)", i), 1
                while f"{m[1]}{n:03d}" in taken:
                    n += 1
                names[i] = f"{m[1]}{n:03d}"
                taken.add(names[i])
        fixes = taken if not fixes else fixes | {names.get(i, i) for i in mine}
        if names:
            for k in ("legs", "fixes", "fixExtras", "calculated", "physical", "craft"):
                if k in p:
                    p[k] = swap(p[k], names)
    return list(sources.values())


def assemble(spec, commit, engine=None, now=None):
    """(the flight file, lines to print)"""
    pieces = read(spec)
    small = load(spec.get("smallBodyFixes") or os.path.join(hf.ROOT, "data", "bodies", "small_body_fixes.json"))
    base = load(spec.get("flight") or os.path.join(hf.ROOT, "data", "flights", spec["key"] + ".json"))
    lines, now = [], now or dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    for p in pieces:
        if p["kind"] == "horizons":
            inside(p)
    sources = unique([{"sources": base.get("sources", []), "fixes": []}, *pieces])
    with ck.Engine() if engine is None else engine as eng:
        where = ends(eng, small, pieces)
        found = joins(pieces, where, spec.get("gaps", []), spec.get("breaks", []))
        before = [fly(eng, small, p["legs"], p.get("physical")) for p in pieces]
        physical, said = craft(pieces, commit)
        lines += said
        legs, starts = [], []
        for p in pieces:
            starts.append(len(legs))
            legs += [{"type": "loiter", "location": p["body"], "departure": p["to"]}] if p["kind"] == "stay" else p["legs"]
        after = fly(eng, small, legs, physical)
    for p, n, own in zip(pieces, starts, before):
        for i, km in own.items():
            leg = legs[n + i]
            if abs(after[n + i] - km) > SAME_FLIGHT_KM:
                stop(f"{p['name']}: the leg from {leg['departDate']} misses by {after[n + i]:,.1f} km here and {km:,.1f} in its own file: the pieces' craft don't fit in one")
            if p["kind"] == "calculated" and after[n + i] > ap.MET_KM:
                stop(f"{p['name']}: the leg from {leg['departDate']} misses its far end by {after[n + i]:,.0f} km")
        if own:
            lines.append(f"{p['name']}: {len(own)} coast legs, flown whole they miss their far ends by {max(after[n + i] for i in own):,.1f} km at most")
    calc = {"engine": hf.engine_version(), "tool": f"assemble_flight.py@{commit}", "generated": hf.iso(now), "forceModel": None, "tolerances": None,
            "note": "Put together from the pieces listed; each keeps the tool that made it.", "fixColumns": ["id", "why", "horizonDays"], "fixes": []}
    placed = [p["calculated"] for p in pieces if p["kind"] == "horizons"]
    models = list(dict.fromkeys(c.get("forceModel") for c in placed)) + (["n-body coast legs between calculated waypoints"] if any(p["kind"] == "calculated" for p in pieces) else [])
    calc["forceModel"] = "; ".join(m for m in models if m)
    limits = [c.get("tolerances") for c in placed]
    calc["tolerances"] = limits[0] if limits else {"calculated": "no record to measure against"}
    if any(t != limits[0] for t in limits):
        calc["tolerances"] = {"byPiece": limits}
    way = [w for p in pieces for w in p.get("calculated", {}).get("waypoints", [])]
    twice = sorted({w["id"] for w in way if [q["id"] for q in way].count(w["id"]) > 1})
    if twice:
        stop(f"waypoint {', '.join(twice)} is in two pieces: rename it in one anchor file")
    if way:
        calc["waypoints"] = way
    rows = {}
    for p, n in zip(pieces, starts):
        c = p.get("calculated", {})
        calc["fixes"] += c.get("fixes") or []
        for k in ("burns", "provisional", "predictedCoastMisses"):
            if c.get(k):
                rows.setdefault(k, []).extend(c[k])
        if c.get("legs"):
            calc["legColumns"] = c["legColumns"]
            rows.setdefault("legs", []).extend([r[0] + n, *r[1:]] for r in c["legs"])
    calc.update(rows)
    holes = by_time([{"kind": "break", **b} for p in pieces for b in p.get("calculated", {}).get("breaks", [])] + found, "from")
    if holes:
        calc["breaks"] = holes
    calc["pieces"] = [{"kind": p["kind"], "from": p["from"], "to": p["to"], "legs": [n, n + max(1, len(p["legs"])) - 1],
                       **{k: v for k, v in p["about"].items() if v not in (None, [])}} for p, n in zip(pieces, starts)]
    out = {k: v for k, v in base.items() if k not in PATH_FIELDS}
    if spec.get("modelNote"):
        out["modelNote"] = spec["modelNote"]
    out.update(key=spec["key"], schemaVersion=2, sources=sources, legs=legs, **({"physical": physical} if physical else {}))
    fixes, extras = [r for p in pieces for r in p.get("fixes", [])], {k: v for p in pieces for k, v in (p.get("fixExtras") or {}).items()}
    if fixes:
        frame = next(p["frame"] for p in pieces if p.get("fixes"))
        out.update(frame=frame, fixColumns=hf.FIX_COLUMNS, fixes=fixes, **({"fixExtras": extras} if extras else {}))
    out["calculated"] = calc
    for p, n in zip(pieces, starts):
        lines.append(f"  {p['from']} to {p['to']}: {p['kind']}{' at ' + p['body'] if p['body'] else ''}, {len(p['legs']) or 1} legs")
    lines += [f"  {h['kind']} {h['from']} to {h['to']}" + (f", {h['km']:,} km" if "km" in h else "") + f": {h['why']}" for h in holes]
    return out, lines


def main():
    ap_ = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap_.add_argument("pieces")
    ap_.add_argument("--out", required=True)
    ap_.add_argument("--text", help="the mission's text (audit_text.py)")
    ap_.add_argument("--sources", nargs="+", default=[], help="with --text: its sources")
    ap_.add_argument("--old", help="with --text: the live flight file, whose replaced fields go to history")
    ap_.add_argument("--record", help="with --text: the audit record")
    a = ap_.parse_args()
    head, dirty = hf.git_head_and_clean()
    if dirty and os.path.realpath(a.out).startswith(os.path.join(os.path.realpath(hf.ROOT), "data") + os.sep):
        stop("refusing to write into data/: uncommitted changes under engine/ or tools/")
    out, lines = assemble(load(a.pieces), head + ("-dirty" if dirty else ""))
    print("\n".join(lines))
    if a.text:
        text, sources = load(a.text), audit_text.load_sources(a.sources)
        must = [w for level, w in audit_text.check(text, sources) if level == "must"]
        if must:
            stop("the text isn't ready:\n  " + "\n  ".join(must))
        out = audit_text.apply(text, sources, out, load(a.old) if a.old else None, a.record, dt.date.today().isoformat())
    have = {s["id"] for s in out["sources"]}
    lost = sorted({str(w["source"]) for w in out["calculated"].get("waypoints", []) if w.get("source") and not set([w["source"]] if isinstance(w["source"], str) else w["source"]) <= have})
    if lost:
        print(f"waypoints cite {', '.join(lost)}, not in sources[]" + ("" if a.text else " (they come with --text)"))
    hf.write_json(a.out, out)
    print(a.out)


if __name__ == "__main__":
    main()
