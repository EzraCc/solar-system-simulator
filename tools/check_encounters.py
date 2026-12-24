#!/usr/bin/env python3
"""Planets in the right place when a craft meets them, and flybys flown by
physics (engine 0.26.0).

1. **Mission waypoints:** every meeting in the catalog
   (tools/planet_encounters.py) has its own marked fixes just before and
   after closest approach in
   data/bodies/planet_fixes.json, and no fix is marked that isn't there.
   Fails when a refit or a new flight leaves one out: rerun
   tools/fit_planet_fixes.py --write.
2. **Flybys:** the coast engine flies straight through real flybys (1.5 days
   before closest approach to 1.5 after, one Horizons state at the start, no
   fixes between) and is compared with Horizons at every archived sample.
   Each craft is flown with its own sunlight law (physical.srp). Until
   2026-12-24 it was flown without, and most of the miss was that: 278 km
   at worst at Mercury, now 15; 80 km at Venus, now 14.
   (Far from the Sun, for New Horizons, it changes nothing.)
   Needs the local archive (sources/horizons, no network); skipped without it.

    tools/.venv/bin/python tools/check_encounters.py [--fixes FILE] [--waypoints-only]
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import planet_encounters as pe  # noqa: E402
import horizons_fit as hf  # noqa: E402
import source_store  # noqa: E402
from check_planets_horizons import run_engine_js  # noqa: E402

HALF_DAYS = 1.5
# craft, Horizons id, body, closest approach (UTC, to the hour). Closest approaches: the flights' own flyby legs.
LIMIT_KM = {"Venus": 30, "Earth": 15, "Mercury": 30, "Jupiter": 30, "Pluto": 30, "Mars": 15}     # about twice the worst measured with each flight's own sunlight (2026-12-24)
PASSES = [("psp", "-96", "Venus", d) for d in ("2018-10-03T08", "2019-12-26T18", "2020-07-11T03", "2021-02-20T20",
                                                   "2021-10-16T09", "2023-08-21T12", "2024-11-06T18")] + [
          ("psp", "-96", "Venus", "2026-02-02T12")] + [
          ("bepicolombo", "-121", b, d) for b, d in (("Earth", "2020-04-10T04"), ("Venus", "2020-10-15T04"), ("Venus", "2021-08-10T14"),
                                                        ("Mercury", "2021-10-01T23"), ("Mercury", "2022-06-23T09"), ("Mercury", "2023-06-19T19"),
                                                        ("Mercury", "2024-09-04T21"), ("Mercury", "2024-12-01T14"), ("Mercury", "2025-01-08T06"))] + [
          ("new_horizons", "-98", b, d) for b, d in (("Jupiter", "2007-02-28T06"), ("Pluto", "2015-07-14T12"))] + [
          ("psyche", "-255", "Mars", "2026-05-15T19")] + [
          ("osiris_rex", "-64", "Earth", d) for d in ("2017-09-22T17", "2025-09-23T17")]     # not 2023: a burn 3.5 hours before
EPOCH = dt.datetime(2000, 1, 1, 12)

JS = r"""async ({ fixes, runs }) => {
  const E = await import('/engine/index.js');
  E.setPlanetFixes(fixes);
  return runs.map((r) => {
    const s = r.rows[0], end = r.rows[r.rows.length - 1];
    const seg = E.integrateCoast({ t0: s[0], pos: s[1], vel: s[2], t1: end[0], srp: r.flight ? E.coastForces(r.flight, { forces: { thrust: false } }).srp : null });
    let worst = 0, last = 0;
    for (const q of r.rows) {
      const p = E.coastSample(seg, q[0]).pos;
      last = Math.hypot(p[0] - q[1][0], p[1] - q[1][1], p[2] - q[1][2]) * E.AU_KM;
      worst = Math.max(worst, last);
    }
    return { worst, last };
  });
}"""


def archive(targets):
    """{target: {TT days: (pos, vel)}}: archived Sun-centred states (AU, AU/day), hourly tables or finer."""
    out = {t: {} for t in targets}
    bases = [os.path.join(source_store.HORIZONS, d) for d in ("event_points", "arc_fit")]   # the first one that has a sample wins
    for path in [os.path.join(b, f) for b in bases if os.path.isdir(b) for f in sorted(os.listdir(b)) if f.endswith(".txt")]:
        with open(path, errors="replace") as fh:
            text = fh.read()
        head = text.split("$$SOE")[0]
        t = re.search(r"Target body name:.*?\((-?\d+)\)", head)
        if "$$SOE" not in text or not t or t.group(1) not in out or not re.search(r"Center body name: Sun \(10\)", head):
            continue
        scale = re.search(r"Start time.*(UT|TDB)\s*$", head, re.M)
        if not scale or "AU-D" not in head or not re.search(r"Step-size\s*:\s*(60|1) minutes", head):
            continue
        for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            d = dt.datetime.strptime(p[1].replace("A.D. ", "").split(".")[0], "%Y-%b-%d %H:%M:%S")
            v = [float(x) for x in p[2:8]]
            tt = (d - EPOCH).total_seconds() / 86400 if scale.group(1) == "TDB" else hf.tdb_jd(d.replace(tzinfo=dt.timezone.utc)) - 2451545.0
            out[t.group(1)].setdefault(round(tt, 7), (v[:3], v[3:]))
    return out


def sunlight(craft):
    """The flight's own sunlight law and mass (what its coasts are flown with), or None."""
    with open(os.path.join(ROOT, "data", "flights", craft + ".json")) as f:
        phys = json.load(f).get("physical") or {}
    return {"physical": {k: phys[k] for k in ("srp", "mass") if k in phys}} if phys.get("srp") else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixes", default=os.path.join(ROOT, "data", "bodies", "planet_fixes.json"))
    ap.add_argument("--waypoints-only", action="store_true")
    a = ap.parse_args()
    with open(a.fixes) as f:
        data = json.load(f)
    fails = 0

    enc = pe.encounters()
    for planet, rows in enc.items():
        b = data["bodies"][planet]
        have = {repr(float(r[0])) for r in b["fixes"]}
        marked = b.get("missionFixes") or {}
        stray = [j for j in marked if j not in have]
        ts = sorted(float(j) - 2451545.0 for j in have)
        rows = [e for e in rows if ts[0] <= e["at"] <= ts[-1]]
        grid = {"Mercury": 1, "Venus": 2, "Earth": 2, "Mars": 2, "Pluto": 20}.get(planet, 10)
        def bracketed(e):
            own = [float(j) - 2451545.0 for j, who in marked.items() if any(w.split(" ")[0] == e["flight"] for w in who)]
            return (any(e["at"] - grid - 0.01 <= t <= e["at"] + 0.01 for t in own)
                    and any(e["at"] + e["day"] - 0.01 <= t <= e["at"] + e["day"] + grid + 0.01 for t in own))
        lost = [e for e in rows if not bracketed(e)]
        ok = not stray and not lost
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {planet}: {len(rows)} encounters, {len(marked)} mission waypoints of {len(have)}"
              + (f"; without one at closest approach: {[(e['flight'], pe.iso(e['at'])) for e in lost[:6]]}" if lost else "")
              + (f"; marked but missing: {stray[:4]}" if stray else ""))

    if not a.waypoints_only:
        held = archive({p[1] for p in PASSES})
        runs, names = [], []
        for craft, hid, body, at in PASSES:
            lim = LIMIT_KM[body]
            t = (dt.datetime.strptime(at, "%Y-%m-%dT%H") - EPOCH).total_seconds() / 86400
            rows = [[k, *v] for k, v in sorted(held[hid].items()) if abs(k - t) <= HALF_DAYS]
            if len(rows) < 24 or rows[-1][0] - rows[0][0] < 2 * HALF_DAYS - 0.2:
                print(f"skip  {craft} at {body} {at[:10]}: {len(rows)} archived samples")
                continue
            runs.append({"rows": rows, "flight": sunlight(craft)}); names.append((craft, body, at, lim, len(rows)))
        for (craft, body, at, lim, n), r in zip(names, run_engine_js(JS, {"fixes": data, "runs": runs}) if runs else []):
            ok = r["worst"] <= lim
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {craft} flown through {body} {at[:10]}: worst {r['worst']:,.1f} km, "
                  f"{r['last']:,.1f} at the end ({n} samples; limit {lim})")
    print(f"failed: {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
