#!/usr/bin/env python3
"""Per-craft mass histories with steps at separations (engine 0.22.0;
docs/TODO.md §0 "Mass changes at events per craft"; user, 2026-12-21).

The primary craft's mass is the flight's `physical.mass`; a sub-craft's is
its own `craft[k].physical.mass` (engine/subcraft.js craftMassSeries,
coastlegs.js massSchedule). Two points at one time are a step. This tool
builds them from:

  1. the derived cruise history (`--mass-from`: a thrust model's physical
     block, tools/thrust_model.py --physical: `mass` and `massSummary`);
  2. each sub-craft that leaves while the primary flies on (a transfer
     module): the primary steps down by that craft's mass then, its launch
     mass (`craft[k].massKg.launch`) less the propellant it burned
     (`--burned-by KEY=xenon`: the summary's xenonKg, the module's own ion
     engines' xenon). A cruise history that already has the step
     (tools/thrust_refit.py --module-left) keeps it: the module's own mass
     is read from the step, and it must agree with that sum to 1 kg;
  3. burns in planet orbit after the cruise history ends, found in the
     archived Horizons states (`--orbit-target`, `--orbit-centre`; no
     network: sources/horizons/check_horizons/, the responses
     tools/build_orbit_phases.py saved): each step between samples that two-body
     propagation about the centre does not explain, merged into burns
     (rate over 0.02 m/s a minute, inside 20,000 km, at least 5 m/s), and
     their delta-v turned into propellant by the rocket equation at the
     chemical Isp of the summary (ispChem);
  4. the separation where the primary ends: each sub-craft's share is its
     sourced mass (`craft[k].massKg.launch`, e.g. Mio 255 kg from JAXA) and
     the craft named by `--remainder KEY` takes the rest, then its own orbit
     burns as in 3. A release marked planned or failed (BepiColombo's
     sunshield MOSIF, still on MPO) takes no step: its mass stays with the
     remainder.

    tools/.venv/bin/python tools/craft_mass.py staging/bepicolombo/bepicolombo-mio.json \\
        --mass-from staging/bepicolombo/thrust-model-physical.json --burned-by mtm=xenon \\
        --orbit-target -121 --orbit-centre 199 --fetched-after 2026-12-15 --remainder mpo \\
        --out staging/bepicolombo/bepicolombo-subcraft.json --report staging/bepicolombo/craft-mass.json

The impulsive delta-v between samples leaves out gravity losses of a
finite burn (a few percent for MPO's 20-180 minute burns): the propellant
is a lower bound in that sense. Isp is the main uncertainty (the summary's
ispChemRange is reported).
"""

import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from source_store import horizons_dir  # noqa: E402

G0 = 9.80665
J2000_JD = 2451545.0
GM = {199: 22031.868551, 299: 324858.592, 499: 42828.375816}   # DE440, as build_orbit_phases.py
TT_MINUS_UTC_S = 69.184


def utc_jd(s):
    return J2000_JD + (dt.datetime.fromisoformat(s.replace("Z", "")) - dt.datetime(2000, 1, 1, 12)).total_seconds() / 86400


def iso(jd_utc):
    return (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd_utc - J2000_JD)).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetched_on(head):
    """The request date in a Horizons response header ("Ephemeris / API_USER Sun Dec 20 14:09:57 2026")."""
    try:
        w = head.split("Ephemeris / ")[1].split("\n")[0].split()
        return dt.datetime.strptime(" ".join(w[2:6]), "%b %d %H:%M:%S %Y")
    except (IndexError, ValueError):
        return None


def archived_states(target, centre, jd0, jd1, fetched_after=None):
    """Horizons vector rows (TDB JD, km, km/s) for target about centre held in
    the check_horizons archive (ecliptic J2000), merged and sorted. Only
    responses requested after `fetched_after` (a datetime): the archive keeps
    older revisions of the same record, and mixing two would fake burns."""
    d = horizons_dir("check_horizons")
    rows = {}
    for name in os.listdir(d):
        if not name.startswith("orb_"):
            continue
        with open(os.path.join(d, name), encoding="utf-8", errors="replace") as f:
            head = f.read(6000)
            if "Target body name:" not in head or "Center body name:" not in head:
                continue
            tline = head.split("Target body name:")[1].split("\n")[0]
            cline = head.split("Center body name:")[1].split("\n")[0]
            if f"({target})" not in tline or f"({centre})" not in cline:
                continue
            if fetched_after and not ((fetched_on(head) or dt.datetime.min) >= fetched_after):
                continue
            text = head + f.read()
        if "$$SOE" not in text or "Ecliptic of J2000" not in text:
            continue
        for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            jd = float(p[0])
            if jd0 <= jd <= jd1:
                rows[round(jd, 8)] = [float(v) for v in p[2:8]]
    return np.array([[k] + rows[k] for k in sorted(rows)])


def kepler(r, v, dt_s, gm):
    """Universal-variable two-body propagation (km, km/s)."""
    r0, v0 = np.linalg.norm(r), np.linalg.norm(v)
    alpha, vr, sg = 2 / r0 - v0 * v0 / gm, np.dot(r, v) / r0, math.sqrt(gm)
    x = sg * abs(alpha) * dt_s
    for _ in range(60):
        z = alpha * x * x
        if z > 1e-8:
            C, S = (1 - math.cos(math.sqrt(z))) / z, (math.sqrt(z) - math.sin(math.sqrt(z))) / z ** 1.5
        elif z < -1e-8:
            C, S = (math.cosh(math.sqrt(-z)) - 1) / -z, (math.sinh(math.sqrt(-z)) - math.sqrt(-z)) / (-z) ** 1.5
        else:
            C, S = 0.5, 1 / 6
        F = r0 * vr / sg * x * x * C + (1 - alpha * r0) * x ** 3 * S + r0 * x - sg * dt_s
        dF = r0 * vr / sg * x * (1 - alpha * x * x * S) + (1 - alpha * r0) * x * x * C + r0
        dx = F / dF
        x -= dx
        if abs(dx) < 1e-10:
            break
    z = alpha * x * x
    f, g = 1 - x * x / r0 * C, dt_s - x ** 3 / sg * S
    rn = f * r + g * v
    rr = np.linalg.norm(rn)
    fd, gd = sg / (rr * r0) * (alpha * x ** 3 * S - x), 1 - x * x / rr * C
    return rn, fd * r + gd * v


def find_burns(rows, gm, rate_min=0.02, r_max=20000, dv_min=5.0, merge_min=30):
    steps = []
    for i in range(len(rows) - 1):
        dts = (rows[i + 1, 0] - rows[i, 0]) * 86400
        if dts > 4400:
            continue
        _, vp = kepler(rows[i, 1:4], rows[i, 4:7], dts, gm)
        dv = float(np.linalg.norm(rows[i + 1, 4:7] - vp)) * 1000
        r = float(np.linalg.norm(rows[i, 1:4]))
        if dv / (dts / 60) > rate_min and r < r_max:
            steps.append((rows[i, 0], rows[i + 1, 0], dv, r))
    burns = []
    for s in steps:
        if burns and s[0] - burns[-1]["jd1"] < merge_min / 1440:
            b = burns[-1]
            b["jd1"], b["dvMs"], b["rMin"] = s[1], b["dvMs"] + s[2], min(b["rMin"], s[3])
        else:
            burns.append({"jd0": s[0], "jd1": s[1], "dvMs": s[2], "rMin": s[3]})
    return [b for b in burns if b["dvMs"] >= dv_min]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("flight_file")
    ap.add_argument("--mass-from", required=True)
    ap.add_argument("--burned-by", action="append", default=[], help="KEY=xenon: the propellant a leaving module burned")
    ap.add_argument("--orbit-target")
    ap.add_argument("--orbit-centre", type=int)
    ap.add_argument("--fetched-after", help="use only archived responses requested after this UTC date (the record's revision date)")
    ap.add_argument("--remainder", help="the sub-craft that takes the primary's mass less the others' at the final separation")
    ap.add_argument("--isp-chem-range", help="LO,HI: the chemical Isp's spread, if the summary has none")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report")
    args = ap.parse_args()

    raw = json.load(open(args.flight_file, encoding="utf-8"))
    phys = json.load(open(args.mass_from, encoding="utf-8"))
    summ = phys["massSummary"]
    if summ.get("ispChem") is None:        # thrust_refit.py keeps it with the thrust
        summ["ispChem"] = phys["thrust"]["ispChem"]
    if args.isp_chem_range:
        summ["ispChemRange"] = [float(x) for x in args.isp_chem_range.split(",")]
    isp = summ["ispChem"]
    ve = isp * G0
    series = [dict(p) for p in phys["mass"]]
    craft = {c["key"]: c for c in raw["craft"]}
    prim = next(c for c in raw["craft"] if c["role"] == "primary")
    t_end = prim["end"]["t"]
    burned = dict(kv.split("=") for kv in args.burned_by)
    report = {"tool": "tools/craft_mass.py", "flight": raw["key"], "ispChem": isp, "ispChemRange": summ.get("ispChemRange"),
              "ispChemSource": summ.get("ispChemSource"), "cruise": {"from": os.path.basename(args.mass_from),
              "startKg": summ["startKg"], "endKg": series[-1]["kg"], "endAt": series[-1]["t"], "xenonKg": summ["xenonKg"],
              "chemicalKg": summ["chemicalKg"]}, "steps": [], "burns": {}}
    for c in raw["craft"]:
        c.get("physical", {}).pop("mass", None)

    def burn_points(jd_from, jd_to, m0, who):
        if not args.orbit_target:
            return [], m0
        hz = archived_states(args.orbit_target, args.orbit_centre, jd_from + TT_MINUS_UTC_S / 86400, jd_to + TT_MINUS_UTC_S / 86400,
                             dt.datetime.fromisoformat(args.fetched_after) if args.fetched_after else None)
        report.setdefault("orbitStates", []).append({"from": iso(jd_from), "to": iso(jd_to), "samples": len(hz),
                                                    "fetchedAfter": args.fetched_after})
        bs = find_burns(hz, GM[args.orbit_centre])
        pts, m = [], m0
        out = []
        for b in bs:
            a, z = b["jd0"] - TT_MINUS_UTC_S / 86400, b["jd1"] - TT_MINUS_UTC_S / 86400
            m1 = m * math.exp(-b["dvMs"] / ve)
            how = (f"burn {iso(a)[:16]}-{iso(z)[11:16]} UTC, {b['dvMs']:.1f} m/s found in the archived Horizons {args.orbit_target} states "
                   f"(two-body residuals about {args.orbit_centre}); rocket equation at Isp {isp:g} s: {m - m1:.1f} kg")
            pts += [{"t": iso(a), "kg": round(m, 1), "kind": "calculated", "how": how},
                    {"t": iso(z), "kg": round(m1, 1), "kind": "calculated", "how": how}]
            lo = m * (1 - math.exp(-b["dvMs"] / (summ["ispChemRange"][1] * G0))) if summ.get("ispChemRange") else None
            hi = m * (1 - math.exp(-b["dvMs"] / (summ["ispChemRange"][0] * G0))) if summ.get("ispChemRange") else None
            out.append({"start": iso(a), "end": iso(z), "dvMs": round(b["dvMs"], 2), "rMinKm": round(b["rMin"]),
                        "kgBefore": round(m, 1), "propellantKg": round(m - m1, 1),
                        "propellantRangeKg": [round(lo, 1), round(hi, 1)] if lo else None})
            m = m1
        report["burns"][who] = out
        return pts, m

    # 2. modules leaving while the primary flies on
    m, last_t = series[-1]["kg"], series[-1]["t"]
    for c in raw["craft"]:
        sep = c.get("separation") or {}
        if c["role"] != "sub-craft" or not sep.get("t") or sep["t"] == t_end or sep.get("status") in ("planned", "failed"):
            continue
        launch = c["massKg"]["launch"]
        used = summ["xenonKg"] if burned.get(c["key"]) == "xenon" else 0.0
        share = round(launch - used, 1)
        how = (f"{c['key']} leaves: its launch mass {launch} kg ({c['massKg'].get('source')}) less the "
               f"{used} kg of xenon its ion engines burned ({os.path.basename(args.mass_from)} massSummary)")
        at = [p for p in series if p["t"] == sep["t"]]
        if len(at) == 2:                   # the step is in the history already
            step = round(at[0]["kg"] - at[1]["kg"], 1)
            if abs(step - share) > 1:
                raise SystemExit(f"craft_mass: {c['key']} takes {step} kg in the cruise history but {share} kg by its launch mass and propellant")
            for p, w in zip(at, ("before ", "")):
                p["how"] = w + how
            c.setdefault("physical", {})["mass"] = [{"t": sep["t"], "kg": step, "kind": "calculated", "how": how}]
            report["steps"].append({"t": sep["t"], "leaves": c["key"], "kg": step, "primaryBefore": round(at[0]["kg"], 1), "primaryAfter": round(at[1]["kg"], 1), "inHistory": True})
            continue
        if sep["t"] < series[-1]["t"]:
            raise SystemExit(f"craft_mass: {c['key']} leaves inside the cruise history, which has no step there; split that history first")
        series += [{"t": sep["t"], "kg": round(m, 1), "kind": "calculated", "how": "before " + how},
                   {"t": sep["t"], "kg": round(m - share, 1), "kind": "calculated", "how": how}]
        c.setdefault("physical", {})["mass"] = [{"t": sep["t"], "kg": share, "kind": "calculated", "how": how}]
        report["steps"].append({"t": sep["t"], "leaves": c["key"], "kg": share, "primaryBefore": round(m, 1), "primaryAfter": round(m - share, 1)})
        m = round(m - share, 1)
        last_t = sep["t"]
    # 3. orbit burns to the primary's end
    pts, m = burn_points(utc_jd(last_t), utc_jd(t_end), m, prim["key"])
    series += pts
    series.append({"t": t_end, "kg": round(m, 1), "kind": "calculated", "how": "at the separation (the primary ends)"})
    # 4. the split
    subs = [c for c in raw["craft"] if c["role"] == "sub-craft" and (c.get("separation") or {}).get("t") == t_end]
    fixed = {c["key"]: c["massKg"]["launch"] for c in subs if c["key"] != args.remainder}
    rest = round(m - sum(fixed.values()), 1)
    report["split"] = {"t": t_end, "primaryKg": round(m, 1), "shares": dict(fixed, **{args.remainder: rest})}
    held = "".join(f"; {c['key']} ({c['massKg']['launch']} kg) is still attached "
                   f"(release {c['separation']['status']}, {c['separation']['t'][:10]}): no step"
                   for c in raw["craft"] if (c.get("separation") or {}).get("status") in ("planned", "failed")
                   and c["key"] != args.remainder)
    for c in subs:
        if c["key"] == args.remainder:
            p0 = {"t": t_end, "kg": rest, "kind": "calculated",
                  "how": f"the stack's about {m:.1f} kg at the separation less " + ", ".join(f"{k} about {v} kg" for k, v in fixed.items())
                         + held}
            pts, m_end = burn_points(utc_jd(t_end), utc_jd(c["planetOrbit"]["phases"][-1]["end"]) if c.get("planetOrbit") else utc_jd(t_end), rest, c["key"])
            c.setdefault("physical", {})["mass"] = [p0] + pts
            report["remainderEndKg"] = round(m_end, 1)
            report["remainderEndKgIfMosifReleased"] = round((rest - craft["mosif"]["massKg"]["launch"]) * (m_end / rest), 1) if "mosif" in craft else None
        else:
            src = c["massKg"].get("source")
            c.setdefault("physical", {})["mass"] = [{"t": t_end, "kg": c["massKg"]["launch"], "kind": "known", "source": src}]
    raw.setdefault("physical", {})["mass"] = series
    json.dump(raw, open(args.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    open(args.out, "a").write("\n")
    if args.report:
        json.dump(report, open(args.report, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({k: report[k] for k in ("cruise", "steps", "split")}, indent=1))
    for who, bs in report["burns"].items():
        print(f"{who}: {len(bs)} burns, {sum(b['dvMs'] for b in bs):.1f} m/s, {sum(b['propellantKg'] for b in bs):.1f} kg")
        for b in bs:
            print(f"   {b['start'][:16]}  {b['dvMs']:6.1f} m/s  {b['propellantKg']:6.1f} kg  (range {b['propellantRangeKg']})")
    print("remainder at its last phase:", report.get("remainderEndKg"), "kg; if the sunshield was released:", report.get("remainderEndKgIfMosifReleased"))


if __name__ == "__main__":
    main()
