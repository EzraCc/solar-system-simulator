#!/usr/bin/env python3
"""Event points for a flight's encounters (docs/flight-audit-checklist.md §3,
"Event points"), straight from JPL Horizons.

For each body the craft meets, from daily, then hourly, then one-minute
Horizons vectors (Sun-centred, ecliptic J2000, TDB):
- **closest approach**: time (to the minute, refined by a parabola through
  the three closest one-minute samples) and distance from the body's
  centre; altitude where a mean radius is known;
- **sphere of influence** entry and exit (Laplace: r_SOI = d_sun *
  (GM_body / GM_sun)^(2/5), with d_sun the body's distance from the Sun at
  that moment);
- **"gravity starts to matter"** entry and exit: where the body's pull on
  the craft reaches a set fraction of the Sun's (default 1%, the audit's
  §0 starting value): GM_b / d_b^2 = f * GM_sun / d_s^2;
- v-infinity in and out, measured at the SOI edges (relative speed there);
- at every event time, the craft's and the body's own Horizons states:
  the body gets a precise fix at each event even when it is within its
  usual bound.
Bodies too light to matter (asteroids) get the closest approach only.
Moons of the flown planet are listed with their own closest approach
inside the encounter window.

    tools/.venv/bin/python tools/event_points.py lucy --json staging/lucy/events.json

Report only: nothing under data/ is written. Responses are archived in
sources/horizons/event_points/ (git-ignored), never fetched twice.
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
import fit_horizons_path as h1  # noqa: E402
from source_store import horizons_dir  # noqa: E402
from arc_fit import vectors, jd_iso, AU_KM, IDS, J2000_JD  # noqa: E402
from check_nbody_horizons import GM  # noqa: E402

h1.CACHE = horizons_dir("event_points")
DAY = 86400.0
# Mean radii (km), IAU WGCCRE 2015 (Archinal et al. 2018); GM: DE440
# (planet alone for Earth; Moon separately).
RADIUS = {"Earth": 6371.0084, "Moon": 1737.4, "Venus": 6051.8, "Mars": 3389.5, "Jupiter": 69911.0}
PLANET_GM = {"Earth": GM["Earth"], "Venus": GM["Venus"], "Mars": GM["Mars"], "Jupiter": GM["Jupiter"]}
HZ_PLANET = {"Earth": "399", "Venus": "299", "Mars": "499", "Jupiter": "599", "Moon": "301"}
MOONS = {"Earth": ["Moon"]}

# Per-flight encounter list: (label, body key, Horizons id, mean radius km or
# None). Small bodies use the Horizons small-body form "<number>;".
FLIGHTS = {
    "lucy": [
        ("Earth gravity assist 1", "Earth", "399", None),
        ("Dinkinesh flyby", "dinkinesh", "152830;", None),
        ("Earth gravity assist 2", "Earth", "399", None),
        ("Donaldjohanson flyby", "donaldjohanson", "52246;", None),
        ("Eurybates flyby", "eurybates", "3548;", None),
        ("Polymele flyby", "polymele", "15094;", None),
        ("Leucus flyby", "leucus", "11351;", None),
        ("Orus flyby", "orus", "21900;", None),
        ("Earth gravity assist 3", "Earth", "399", None),
        ("Patroclus flyby", "patroclus", "617;", None),
    ],
}


def iso_min(jd):
    d = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - J2000_JD)
    return d.strftime("%Y-%m-%d %H:%M:%S")


CENTRE = "500@10"   # Sun-centred throughout: see the DE430/DE441 note in tools/arc_fit.py main()


def window(target, jd0, jd1, step):
    a = iso_min(jd0)[:16]
    b = iso_min(jd1)[:16]
    return vectors(target, a, b, step, centre=CENTRE)


def states_at(target, jds):
    """States at given TDB JDs (TLIST)."""
    params = {"COMMAND": f"'{target}'", "EPHEM_TYPE": "VECTORS", "CENTER": f"'{CENTRE}'", "REF_PLANE": "ECLIPTIC",
              "REF_SYSTEM": "J2000", "VEC_TABLE": "2", "OUT_UNITS": "AU-D", "CSV_FORMAT": "YES", "OBJ_DATA": "NO",
              "TLIST": " ".join(f"'{j:.9f}'" for j in jds), "TLIST_TYPE": "JD", "TIME_TYPE": "TDB"}
    text = h1.hz_get(params)
    rows = []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        rows.append([float(v) for v in p[2:8]])
    return rows


def refine_min(craft, body, jd_guess):
    """Closest approach: hourly over +-1.5 d, minute-step over +-90 min,
    then a parabola through the three closest samples."""
    jd, cp, _ = window(craft, jd_guess - 1.5, jd_guess + 1.5, "1 h")
    _, bp, _ = window(body, jd_guess - 1.5, jd_guess + 1.5, "1 h")
    n = min(len(jd), len(bp))
    k = int(np.argmin(np.linalg.norm(cp[:n] - bp[:n], axis=1)))
    jdm = jd[k]
    jd, cp, cv = window(craft, jdm - 1.5 / 24, jdm + 1.5 / 24, "1 m")
    _, bp, bv = window(body, jdm - 1.5 / 24, jdm + 1.5 / 24, "1 m")
    n = min(len(jd), len(bp))
    d = np.linalg.norm(cp[:n] - bp[:n], axis=1)
    k = int(np.argmin(d))
    if 0 < k < n - 1:
        y0, y1, y2 = d[k - 1] ** 2, d[k] ** 2, d[k + 1] ** 2          # d^2 is smooth near the minimum
        den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if den > 0 else 0.0
        jdc = jd[k] + off * (jd[1] - jd[0])
        dmin = math.sqrt(max(y1 - 0.25 * (y0 - y2) * off, 0.0))
    else:
        jdc, dmin = jd[k], d[k]
    vrel = float(np.linalg.norm(cv[k] - bv[k])) * AU_KM / DAY
    return jdc, dmin * AU_KM, vrel


def crossings(jd, dist, radius_fn):
    """Times where dist crosses radius_fn (in then out), linear in between."""
    f = dist - radius_fn
    out = []
    for i in range(len(f) - 1):
        if f[i] == 0 or f[i] * f[i + 1] < 0:
            t = jd[i] + (jd[i + 1] - jd[i]) * f[i] / (f[i] - f[i + 1])
            out.append(("in" if f[i] > 0 else "out", float(t)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("flight")
    ap.add_argument("--fraction", type=float, default=0.01, help="gravity-matters fraction of the Sun's pull")
    ap.add_argument("--json")
    args = ap.parse_args()
    craft = IDS[args.flight]["id"]
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731
    jd, cp, cv, text = vectors(craft, "2000-01-01", "2100-01-01", "1 d", header=True, centre=CENTRE)
    hd = h1.parse_header(text)
    events, used = [], {}
    for label, key, hid, _r in FLIGHTS[args.flight]:
        bjd, bp, _ = vectors(hid, jd_iso(jd[0])[:10], jd_iso(jd[-1] + 1)[:10], "1 d", centre=CENTRE)
        bmap = dict(zip(np.round(bjd, 6), bp))
        sel = [i for i, j in enumerate(jd) if round(j, 6) in bmap]
        bpos = np.array([bmap[round(jd[i], 6)] for i in sel])
        d = np.linalg.norm(cp[sel] - bpos, axis=1)
        # local minima; take the n-th unused one for repeated bodies (Earth x3)
        mins = [k for k in range(1, len(d) - 1) if d[k] < d[k - 1] and d[k] <= d[k + 1] and d[k] * AU_KM < 2e6]
        mins = [k for k in mins if k not in used.get(hid, [])]
        if not mins:
            log(f"{label}: no close pass found"); continue
        k = mins[0]
        used.setdefault(hid, []).append(k)
        jdc, dmin, vrel = refine_min(craft, hid, jd[sel[k]])
        planet = key in PLANET_GM
        ev = {"label": label, "body": key, "horizonsId": hid, "closestApproach": {
            "tdb": iso_min(jdc), "jdTdb": round(jdc, 7), "fromCentreKm": round(dmin, 1), "relSpeedKms": round(vrel, 3)}}
        if planet:
            ev["closestApproach"]["altitudeKm"] = round(dmin - RADIUS[key], 1)
            # hourly over +-60 d for the SOI and gravity spheres
            wj, wc, wcv = window(craft, jdc - 60, jdc + 60, "1 h")
            _, wb, wbv = window(hid, jdc - 60, jdc + 60, "1 h")
            n = min(len(wj), len(wb))
            wj, wc, wcv, wb, wbv = wj[:n], wc[:n], wcv[:n], wb[:n], wbv[:n]
            ws = np.zeros_like(wc)                                   # the Sun is the origin
            db = np.linalg.norm(wc - wb, axis=1) * AU_KM
            ds_body = np.linalg.norm(wb - ws, axis=1) * AU_KM
            ds_craft = np.linalg.norm(wc - ws, axis=1) * AU_KM
            gmr = PLANET_GM[key] / GM["Sun"]
            soi = ds_body * gmr ** 0.4
            grav = ds_craft * math.sqrt(gmr / args.fraction)      # pull ratio = fraction
            sx = crossings(wj, db, soi)
            gx = crossings(wj, db, grav)
            ev["soi"] = [{"edge": e, "tdb": iso_min(t), "jdTdb": round(t, 6),
                          "radiusKm": round(float(np.interp(t, wj, soi)), 0),
                          "vRelKms": round(float(np.interp(t, wj, np.linalg.norm(wcv - wbv, axis=1))) * AU_KM / DAY, 3)}
                         for e, t in sx]
            ev["gravityMatters"] = {"fraction": args.fraction, "crossings": [
                {"edge": e, "tdb": iso_min(t), "jdTdb": round(t, 6), "radiusKm": round(float(np.interp(t, wj, grav)), 0)}
                for e, t in gx]}
            vin = [s["vRelKms"] for s in ev["soi"] if s["edge"] == "in"]
            vout = [s["vRelKms"] for s in ev["soi"] if s["edge"] == "out"]
            ev["vInfKms"] = {"in": vin[0] if vin else None, "out": vout[-1] if vout else None,
                             "note": "relative speed at the SOI edges (not at closest approach)"}
            # heliocentric speed change across the SOI
            for m in MOONS.get(key, []):
                mid = HZ_PLANET[m]
                mj, mc, _ = window(craft, jdc - 3, jdc + 3, "1 h")
                _, mb, _ = window(mid, jdc - 3, jdc + 3, "1 h")
                nn = min(len(mj), len(mb))
                dm = np.linalg.norm(mc[:nn] - mb[:nn], axis=1) * AU_KM
                q = int(np.argmin(dm))
                ev.setdefault("moons", []).append({"body": m, "closestInWindowTdb": iso_min(mj[q]),
                                                   "distanceKm": round(float(dm[q]), 0), "note": "hourly, +-3 d of the planet's closest approach"})
        # precise fixes of craft and body at every event time
        times = [("closestApproach", jdc)]
        for s in ev.get("soi", []):
            times.append(("soi-" + s["edge"], s["jdTdb"]))
        for g in ev.get("gravityMatters", {}).get("crossings", []):
            times.append(("gravity-" + g["edge"], g["jdTdb"]))
        cs = states_at(craft, [t for _, t in times])
        bs = states_at(hid, [t for _, t in times])
        ev["fixes"] = [{"at": a, "jdTdb": round(t, 7), "craft": c, "body": b} for (a, t), c, b in zip(times, cs, bs)]
        events.append(ev)
        ca = ev["closestApproach"]
        log(f"{label}: {ca['tdb']} TDB, {ca['fromCentreKm']:,.1f} km from centre"
            + (f" ({ca['altitudeKm']:,.1f} km alt)" if "altitudeKm" in ca else "")
            + f", {ca['relSpeedKms']:.2f} km/s"
            + (f"; SOI {[s['tdb'][:10] for s in ev['soi']]}, 1% {[g['tdb'][:10] for g in ev['gravityMatters']['crossings']]}"
               if planet else ""))
    out = {"flight": args.flight, "craft": craft, "tool": "tools/event_points.py",
           "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "horizons": {"revised": hd["revised"], "fitThrough": hd["fitThrough"], "centre": CENTRE,
                        "frame": "ecliptic J2000", "units": "AU, AU/day", "timeScale": "TDB"},
           "gravityFraction": args.fraction,
           "soiRule": "Laplace r = d_sun (GM/GM_sun)^0.4, d_sun the body's distance from the Sun",
           "events": events}
    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        log(f"wrote {args.json}")


if __name__ == "__main__":
    main()
