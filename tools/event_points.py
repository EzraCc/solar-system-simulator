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
inside the encounter window. The Moon itself is a flyby body (STEREO-A's
2006 swingby): its spheres are taken against Earth, not the Sun
(Laplace r = d_EM (GM_Moon/GM_Earth)^(2/5); pull ratio Moon : Earth).

    tools/.venv/bin/python tools/event_points.py lucy --json staging/lucy/events.json

An encounter may carry an expected date ("YYYY-MM-DD", the fifth item): the
closest-approach minimum nearest it is taken. Without one, the first
minimum not already used for that body is taken (fails for a craft that
meets the same body several times with other minima between: Mercury,
or a phasing pass of the Moon, so give the date there).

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
import horizons_fit as hf  # noqa: E402
from source_store import horizons_dir  # noqa: E402
from arc_fit import vectors, jd_iso_tdb, AU_KM, IDS, J2000_JD  # noqa: E402
from check_nbody_horizons import GM  # noqa: E402

h1.CACHE = horizons_dir("event_points")
DAY = 86400.0
# Mean radii (km), IAU WGCCRE 2015 (Archinal et al. 2018); GM: DE440
# (planet alone for Earth; Moon separately).
RADIUS = {"Earth": 6371.0084, "Moon": 1737.4, "Mercury": 2439.4, "Venus": 6051.8, "Mars": 3389.5, "Jupiter": 69911.0}
PLANET_GM = {"Mercury": GM["Mercury"], "Earth": GM["Earth"], "Moon": GM["Moon"], "Venus": GM["Venus"],
             "Mars": GM["Mars"], "Jupiter": GM["Jupiter"]}
HZ_PLANET = {"Mercury": "199", "Earth": "399", "Venus": "299", "Mars": "499", "Jupiter": "599", "Moon": "301"}
MOONS = {"Earth": ["Moon"]}
# The body a flyby body's spheres are measured against (default: the Sun).
PRIMARY = {"Moon": "Earth"}
# Half-width (days) of the hourly window for the sphere crossings (default 60):
# narrower where neighbouring encounters are close (Mercury flybys 38 d apart)
# or the record is short (STEREO-A starts 2006-10-26, Moon pass 2006-12-15).
WINDOW_DAYS = {"Mercury": 20, "Moon": 45}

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
    # The first Moon minimum on the daily grid is a phasing pass: take the swingby.
    "stereo_a": [("Moon gravity assist", "Moon", "301", None, "2006-12-15")],
    "stereo_b": [("Moon gravity assist 1", "Moon", "301", None, "2006-12-15"), ("Moon gravity assist 2", "Moon", "301", None, "2007-01-21")],
    "psyche": [("Mars gravity assist", "Mars", "499", None, "2026-05-15")],
    "dawn": [("Mars gravity assist", "Mars", "499", None, "2009-02-18")],
    # Seven assists, then the distant pass of 2026-02-02 (1.51 million km: outside
    # Venus' SOI, inside the 1% gravity sphere, so it gets event points but is not
    # an assist) and the 2032 pass of the planning trajectory.
    "psp": [(f"Venus gravity assist {i}", "Venus", "299", None) for i in range(1, 8)]
           + [("Venus distant pass (not an assist)", "Venus", "299", None, "2026-02-02"),
              # In the planning trajectory (kernel spp_nom_..._PostV7): 340,000 km, inside the SOI.
              ("Venus pass 2032 (planning trajectory)", "Venus", "299", None, "2032-11-07")],
    "bepicolombo": [
        ("Earth gravity assist", "Earth", "399", None, "2020-04-10"),
        ("Venus gravity assist 1", "Venus", "299", None, "2020-10-15"),
        ("Venus gravity assist 2", "Venus", "299", None, "2021-08-10"),
        ("Mercury flyby 1", "Mercury", "199", None, "2021-10-01"),
        ("Mercury flyby 2", "Mercury", "199", None, "2022-06-23"),
        ("Mercury flyby 3", "Mercury", "199", None, "2023-06-19"),
        ("Mercury flyby 4", "Mercury", "199", None, "2024-09-04"),
        ("Mercury flyby 5", "Mercury", "199", None, "2024-12-01"),
        ("Mercury flyby 6", "Mercury", "199", None, "2025-01-08"),
    ],
}


def jd_of_date(s):
    """TDB JD at 00:00 of 'YYYY-MM-DD'."""
    return (dt.datetime.fromisoformat(s) - dt.datetime(2000, 1, 1, 12)).total_seconds() / DAY + J2000_JD


def utc_s(jd):
    """A TDB JD as 'YYYY-MM-DD HH:MM:SS' UTC: the times this tool records
    (user, 2026-12-20: UTC going forward; jdTdb kept for provenance)."""
    return (hf.utc_of_tdb_jd(jd) + dt.timedelta(milliseconds=500)).strftime("%Y-%m-%d %H:%M:%S")


def iso_min(jd):
    """A TDB JD as a TDB string, for Horizons queries only."""
    d = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jd - J2000_JD)
    return d.strftime("%Y-%m-%d %H:%M:%S")


CENTRE = "500@10"   # Sun-centred throughout: see the DE430/DE441 note in tools/arc_fit.py main()


RECORD = [None]   # [first jd, last jd] of the craft's record, set by main()


def window(target, jd0, jd1, step):
    """Vectors over [jd0, jd1], clamped to the craft's record when it is known,
    so the craft's and a body's windows share one grid (a window that starts
    before the record is clipped by Horizons to a different grid than the
    body's, and the arrays then misalign: Parker's assist 1, 60 d before
    2018-10-03, starts before the 2018-08-12 record)."""
    if RECORD[0]:
        jd0, jd1 = max(jd0, RECORD[0][0]), min(jd1, RECORD[0][1])
    a = iso_min(jd0)[:16]
    b = iso_min(jd1)[:16]
    return vectors(target, a, b, step, centre=CENTRE)


def aligned(*wins):
    """Trim windows (each a (jd, pos, vel) tuple) to the epochs all share, by
    jd to 1e-5 d. Raises if nothing is shared: a grid mismatch must not pass
    silently."""
    idx = [{round(float(j), 5): i for i, j in enumerate(w[0])} for w in wins]
    common = sorted(set(idx[0]).intersection(*idx[1:]))
    if not common:
        raise SystemExit("event_points: windows share no epochs")
    return [tuple(np.asarray(part)[[ix[c] for c in common]] for part in w) for w, ix in zip(wins, idx)]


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
    (jd, cp, _), (_, bp, _) = aligned(window(craft, jd_guess - 1.5, jd_guess + 1.5, "1 h"),
                                      window(body, jd_guess - 1.5, jd_guess + 1.5, "1 h"))
    k = int(np.argmin(np.linalg.norm(cp - bp, axis=1)))
    jdm = jd[k]
    (jd, cp, cv), (_, bp, bv) = aligned(window(craft, jdm - 1.5 / 24, jdm + 1.5 / 24, "1 m"),
                                        window(body, jdm - 1.5 / 24, jdm + 1.5 / 24, "1 m"))
    n = len(jd)
    d = np.linalg.norm(cp - bp, axis=1)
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
    RECORD[0] = [float(jd[0]), float(jd[-1])]
    events, used = [], {}
    for label, key, hid, _r, *rest in FLIGHTS[args.flight]:
        guess = rest[0] if rest else None
        bjd, bp, _ = vectors(hid, jd_iso_tdb(jd[0])[:10], jd_iso_tdb(jd[-1] + 1)[:10], "1 d", centre=CENTRE)
        bmap = dict(zip(np.round(bjd, 6), bp))
        sel = [i for i, j in enumerate(jd) if round(j, 6) in bmap]
        bpos = np.array([bmap[round(jd[i], 6)] for i in sel])
        d = np.linalg.norm(cp[sel] - bpos, axis=1)
        # local minima; take the n-th unused one for repeated bodies (Earth x3)
        # With an expected date any daily minimum within 5e7 km is a candidate
        # (Mercury is 2e6 km away on a daily sample of a fast flyby); without one,
        # only close passes (< 2e6 km).
        lim = 5e7 if guess else 2e6
        mins = [k for k in range(1, len(d) - 1) if d[k] < d[k - 1] and d[k] <= d[k + 1] and d[k] * AU_KM < lim]
        mins = [k for k in mins if k not in used.get(hid, [])]
        if not mins:
            log(f"{label}: no close pass found"); continue
        if guess:
            gj = jd_of_date(guess)
            k = min(mins, key=lambda m: abs(jd[sel[m]] - gj))
        else:
            k = mins[0]
        used.setdefault(hid, []).append(k)
        jdc, dmin, vrel = refine_min(craft, hid, jd[sel[k]])
        planet = key in PLANET_GM
        ev = {"label": label, "body": key, "horizonsId": hid, "closestApproach": {
            "utc": utc_s(jdc), "jdTdb": round(jdc, 7), "fromCentreKm": round(dmin, 1), "relSpeedKms": round(vrel, 3)}}
        if planet:
            ev["closestApproach"]["altitudeKm"] = round(dmin - RADIUS[key], 1)
            # hourly over +-60 d for the SOI and gravity spheres
            half = WINDOW_DAYS.get(key, 60)
            wins = [window(craft, jdc - half, jdc + half, "1 h"), window(hid, jdc - half, jdc + half, "1 h")]
            prim = PRIMARY.get(key)
            if prim:                                              # spheres about the primary (Moon: Earth)
                wins.append(window(HZ_PLANET[prim], jdc - half, jdc + half, "1 h"))
            wins = aligned(*wins)
            (wj, wc, wcv), (_, wb, wbv) = wins[0], wins[1]
            ws = wins[2][1] if prim else np.zeros_like(wc)        # the Sun is the origin
            db = np.linalg.norm(wc - wb, axis=1) * AU_KM
            ds_body = np.linalg.norm(wb - ws, axis=1) * AU_KM
            ds_craft = np.linalg.norm(wc - ws, axis=1) * AU_KM
            gmr = PLANET_GM[key] / (PLANET_GM[prim] if prim else GM["Sun"])
            soi = ds_body * gmr ** 0.4
            grav = ds_craft * math.sqrt(gmr / args.fraction)      # pull ratio = fraction
            sx = crossings(wj, db, soi)
            gx = crossings(wj, db, grav)
            ev["soi"] = [{"edge": e, "utc": utc_s(t), "jdTdb": round(t, 6),
                          "radiusKm": round(float(np.interp(t, wj, soi)), 0),
                          "vRelKms": round(float(np.interp(t, wj, np.linalg.norm(wcv - wbv, axis=1))) * AU_KM / DAY, 3)}
                         for e, t in sx]
            ev["gravityMatters"] = {"fraction": args.fraction, "crossings": [
                {"edge": e, "utc": utc_s(t), "jdTdb": round(t, 6), "radiusKm": round(float(np.interp(t, wj, grav)), 0)}
                for e, t in gx]}
            vin = [s["vRelKms"] for s in ev["soi"] if s["edge"] == "in"]
            vout = [s["vRelKms"] for s in ev["soi"] if s["edge"] == "out"]
            ev["vInfKms"] = {"in": vin[0] if vin else None, "out": vout[-1] if vout else None,
                             "note": "relative speed at the SOI edges (not at closest approach)"}
            # heliocentric speed change across the SOI
            for m in MOONS.get(key, []):
                mid = HZ_PLANET[m]
                (mj, mc, _), (_, mb, _) = aligned(window(craft, jdc - 3, jdc + 3, "1 h"),
                                                  window(mid, jdc - 3, jdc + 3, "1 h"))
                dm = np.linalg.norm(mc - mb, axis=1) * AU_KM
                q = int(np.argmin(dm))
                ev.setdefault("moons", []).append({"body": m, "closestInWindowUtc": utc_s(mj[q]),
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
        log(f"{label}: {ca['utc']} UTC, {ca['fromCentreKm']:,.1f} km from centre"
            + (f" ({ca['altitudeKm']:,.1f} km alt)" if "altitudeKm" in ca else "")
            + f", {ca['relSpeedKms']:.2f} km/s"
            + (f"; SOI {[s['utc'][:10] for s in ev['soi']]}, 1% {[g['utc'][:10] for g in ev['gravityMatters']['crossings']]}"
               if planet else ""))
    out = {"flight": args.flight, "craft": craft, "tool": "tools/event_points.py",
           "run": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "horizons": {"revised": hd["revised"], "fitThrough": hd["fitThrough"], "centre": CENTRE,
                        "frame": "ecliptic J2000", "units": "AU, AU/day", "timeScale": "times UTC; jdTdb and the fixes' epochs TDB (Horizons)"},
           "gravityFraction": args.fraction,
           "soiRule": "Laplace r = d_sun (GM/GM_sun)^0.4, d_sun the body's distance from the Sun"
                      + (" (the Moon: its distance from Earth and GM_earth, pull ratio against Earth)"
                         if any(e["body"] in PRIMARY for e in events) else ""),
           "events": events}
    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        log(f"wrote {args.json}")


if __name__ == "__main__":
    main()
