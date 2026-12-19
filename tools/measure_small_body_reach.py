#!/usr/bin/env python3
"""How far past the outer small-body fixes a calculated path stays within a
bound (docs/fit-reports/audit-bounds.md §3; the evidence for the `reach`
rule in tools/fit_small_body_fixes.py).
Models from the outermost fix of each window, outward:
  A two-body about the Sun (what smallbodyfixes.js does now);
  B n-body (Sun, planets, Moon; engine nbody.js, rkf78), as arc_fit.
Truth: Horizons daily, CA +- 3 years. Also the rule t = sqrt(2 B / a_p),
a_p = the planets' perturbing pull on the body (heliocentric) at the fix.
Days from the outer fix until the error passes 1e-5, 1e-4 and 1e-3 r.

    tools/.venv/bin/python tools/measure_small_body_reach.py [out.json]
"""
import json, os, sys, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import arc_fit as af
import fit_small_body_fixes as sb

AU = 149597870.7
J2000 = 2451545.0
data = json.load(open("data/bodies/small_body_fixes.json"))
YEARS = 3
SPAN = ("2020-09-01", "2036-04-01")
model = af.Model(*SPAN)
rows = []
with af.Engine() as eng:
    for key, b in data["bodies"].items():
        hid = sb.horizons_id(key, sb.small_bodies()[key]["name"])
        w = b["windows"][0]
        ca = w["ca"] + J2000
        fx = sorted(b["fixes"])
        first, last = fx[0], fx[-1]
        d0 = (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=ca - J2000 - 365.25 * YEARS)).strftime("%Y-%m-%d")
        d1 = (dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=ca - J2000 + 365.25 * YEARS)).strftime("%Y-%m-%d")
        jdH, pH, vH = af.vectors(hid, d0, d1, centre="500@10")     # heliocentric truth
        jdB, pB, vB = af.vectors(hid, d0, d1, centre="500@0")      # barycentric (n-body start)
        out = {"body": key}
        for side, fix in (("before", first), ("after", last)):
            # start at the daily grid point nearest the outer fix (TDB grid, 00:00)
            k = int(np.argmin(np.abs(jdH - (fix[0] + 69.184 / 86400))))
            sel = np.arange(k, -1, -1) if side == "before" else np.arange(k, len(jdH))
            t = jdH[sel]
            # A: two-body
            pa = np.array([sb.hf.propagate(pH[k], vH[k], np.array([tt - jdH[k]]), sb.GM_SUN)[0][0] for tt in t])
            ea = np.linalg.norm(pa - pH[sel], axis=1) * AU
            # B: n-body from the barycentric state
            arg = dict(model.scene(jdB[k]), parts=[{"pos": pB[k].tolist(), "vel": vB[k].tolist(), "beta": 0}],
                       times=[tt - J2000 for tt in t], tol=1e-12)
            pn = np.array(eng.run(arg)["pos"])[:, 0, :]
            eb = np.linalg.norm(pn - pB[sel], axis=1) * AU
            r = np.linalg.norm(pH[sel], axis=1) * AU
            # perturbing pull at the fix (AU/d^2), heliocentric
            sun = np.array(model.states["Sun"][round(jdB[k], 6)][0])
            ap = np.zeros(3)
            for name, _ in af.BODIES:
                rp = np.array(model.states[name][round(jdB[k], 6)][0]) - sun
                d = rp - pH[k]
                ap += af.GM_AU[name] * (d / np.linalg.norm(d) ** 3 - rp / np.linalg.norm(rp) ** 3)
            res = {}
            for lab, rel in (("1e-5", 1e-5), ("1e-4", 1e-4), ("1e-3", 1e-3)):
                B = rel * r
                for m, e in (("2body", ea), ("nbody", eb)):
                    over = np.where(e > B)[0]
                    res[f"{m}@{lab}"] = int(over[0]) if len(over) else f">{len(e) - 1}"
                Bk = rel * r[0] / AU
                res[f"rule@{lab}"] = int(np.sqrt(2 * Bk / np.linalg.norm(ap)))
            res["apUm_s2"] = round(np.linalg.norm(ap) * AU * 1e3 / 86400 ** 2 * 1e6, 3)   # micro m/s^2
            res["r_AU"] = round(r[0] / AU, 2)
            res["nbodyMaxKm"] = round(float(eb.max()), 1)
            out[side] = res
        rows.append(out)
        print(json.dumps(out), flush=True)
if len(sys.argv) > 1:
    json.dump(rows, open(sys.argv[1], "w"), indent=1)
