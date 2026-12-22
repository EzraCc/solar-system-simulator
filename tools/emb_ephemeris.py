#!/usr/bin/env python3
"""Horizons' Earth-Moon barycentre for coast legs near Earth (engine 0.23.0).

A coast leg models Earth and the Moon apart (engine/coastlegs.js, lunar.js),
on the analytic barycentre, which is 1,000-6,000 km off Horizons'. A flight
that comes near Earth carries Horizons' correction to it, flight level:

  "ephemeris": {"emb": {"source": "...", "points": [[iso, dx, dy, dz (km), dvx, dvy, dvz (km/s)], ...]}}

Horizons' barycentre (body 3, Sun-centred, ecliptic J2000) minus the
engine's analytic elements, every STEP_DAYS over each stretch the craft
spends within NEAR_AU of Earth (plus one step either side). The engine reads
it as a cubic Hermite and holds the end values outside.

Local data first (CLAUDE.md, "Source archives": don't re-poll data we hold):
held responses for body 3 about the Sun in any sources/horizons folder are
found by their headers (an index in tools/.cache/emb_index.json, rescanned
for new files only) and used; Horizons is asked only for days they don't
cover, at 1 d, into the caller's archive folder.

    import emb_ephemeris as ee
    block = ee.emb_block(craft_ds, craft_pos_au)     # {"source", "points"} or None
"""
import datetime as dt
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import horizons_fit as hf  # noqa: E402
from source_store import horizons_dir  # noqa: E402

STEP_DAYS = 5           # 10 days apart leave < 0.3 km in 2006-07 (docs/fit-reports/earth-moon-coasts.md)
NEAR_AU = 0.05          # about three times Earth's 1% gravity sphere (0.0174 AU)
INDEX = os.path.join(HERE, ".cache", "emb_index.json")   # {"files": {path: is body 3 about the Sun}}
HEAD = re.compile(r"Target body name: Earth-Moon Barycenter \(3\).*?Center body name: Sun \(10\).*?Output units\s*:\s*AU-D"
                  r".*?Reference frame\s*:\s*Ecliptic of J2000\.0", re.S)


def _held_files():
    """Paths of held Horizons responses for body 3 about the Sun (AU-D, ecliptic J2000)."""
    root = os.path.dirname(horizons_dir("fit_horizons_path"))
    idx = {}
    if os.path.exists(INDEX):
        with open(INDEX) as f:
            idx = json.load(f)
    seen, changed = idx.get("files", {}), False
    for p in glob.glob(os.path.join(root, "*", "*.txt")):
        rel = os.path.relpath(p, root)
        if rel in seen:
            continue
        with open(p, errors="replace") as f:
            head = f.read(1024)
            ok = bool(re.search(r"Revised:.*Earth Barycenter\s+3\s*$", head, re.M))
            if ok:      # the full header (debug lines can come before it)
                head += f.read().split("$$SOE")[0]
                ok = bool(HEAD.search(head))
        seen[rel] = ok
        changed = True
    if changed:
        os.makedirs(os.path.dirname(INDEX), exist_ok=True)
        with open(INDEX, "w") as f:
            json.dump({"files": seen}, f)
    return [os.path.join(root, r) for r, ok in seen.items() if ok]


def _rows_from(text):
    """(datetime UTC, pos AU, vel AU/day) rows of a cached vector table (UT times only)."""
    if "$$SOE" not in text or "UT" not in text.split("$$SOE")[0].split("Start time")[1].splitlines()[0]:
        return []
    out = []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        st = [float(v) for v in p[2:8]]
        cal = p[1].replace("A.D. ", "").strip()
        d = dt.datetime.strptime(cal.split(".")[0], "%Y-%b-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
        out.append((d, st[:3], st[3:]))
    return out


def held_rows(t0, t1):
    """Held body-3 rows in [t0, t1], by time."""
    rows = {}
    for p in _held_files():
        with open(p, errors="replace") as f:
            for d, pos, vel in _rows_from(f.read()):
                if t0 <= d <= t1:
                    rows[d] = (pos, vel)
    return rows


def emb_rows(t0, t1, log=print):
    """Body-3 rows covering [t0, t1] at least daily: held ones, then 1 d fetches for the gaps."""
    rows = held_rows(t0, t1)
    have = sorted(rows)
    gaps, cur = [], t0
    for d in have + [t1 + dt.timedelta(days=2)]:
        if (d - cur).total_seconds() > 86400 * 1.01:
            gaps.append((cur, min(d, t1)))
        cur = max(cur, d)
    if gaps:
        p = hf.Pull("3", "500@10", "AU-D")
        for a, b in gaps:
            a = a.replace(hour=0, minute=0, second=0, microsecond=0)
            b = (b + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            log(f"  Earth-Moon barycentre: fetching {a:%Y-%m-%d} .. {b:%Y-%m-%d} at 1 d (not held)")
            p.fetch(a, b, "1 d")
        ds, _, P, V = p.arrays()
        for d, pos, vel in zip(ds, P, V):
            rows.setdefault(d, (list(pos), list(vel)))
    log(f"  Earth-Moon barycentre {t0:%Y-%m-%d} .. {t1:%Y-%m-%d}: {len(rows)} rows, {len(gaps)} gaps fetched")
    return rows


def near_spans(ds, pos_au, emb_au, near_au=NEAR_AU):
    """[(first, last)] datetimes of the stretches where the craft is within near_au of the barycentre."""
    close = np.linalg.norm(np.asarray(pos_au) - np.asarray(emb_au), axis=1) <= near_au
    spans, k = [], 0
    while k < len(ds):
        if close[k]:
            j = k
            while j + 1 < len(ds) and close[j + 1]:
                j += 1
            spans.append((ds[k], ds[j]))
            k = j + 1
        else:
            k += 1
    return spans


ANALYTIC = r"""async (isos) => {
  const K = await import('/engine/kepler.js');
  const B = await import('/engine/bodies.js');
  const T = await import('/engine/time.js');
  return isos.map((s) => K.computeStateVectorAnalytic(B.PLANET_ELEMENTS.Earth, T.daysSinceJ2000(T.parseFlightDate(s))).pos);
}"""


JS = r"""async (pts) => {
  const K = await import('/engine/kepler.js');
  const B = await import('/engine/bodies.js');
  const T = await import('/engine/time.js');
  const P = await import('/engine/planetfixes.js');
  const AU = 149597870.7;
  const an = (t) => K.computeStateVectorAnalytic(B.PLANET_ELEMENTS.Earth, t).pos;
  return pts.map((q) => {
    const u = T.daysSinceJ2000(T.parseFlightDate(q.iso)), t = u + P.ttMinusUtcSeconds(u) / 86400;
    const h = 0.01, p = an(t), m = an(t - h), n = an(t + h);
    return [q.iso, ...[0, 1, 2].map((j) => Math.round((q.pos[j] - p[j]) * AU * 1e3) / 1e3),
            ...[0, 1, 2].map((j) => Math.round((q.vel[j] - (n[j] - m[j]) / (2 * h)) * AU / 86400 * 1e9) / 1e9)];
  });
}"""


def emb_block(ds, pos_au, near_au=NEAR_AU, step_days=STEP_DAYS, log=print):
    """The flight's ephemeris.emb block for craft samples (UTC datetimes, heliocentric AU), or None.
    Nearness is judged on the analytic barycentre (thousands of km off: nothing against near_au)."""
    from check_planets_horizons import run_engine_js
    emb = run_engine_js(ANALYTIC, [hf.iso(d) for d in ds])
    spans = near_spans(ds, pos_au, emb, near_au)
    if not spans:
        return None
    pts = []
    for a, b in spans:
        a = (a - dt.timedelta(days=step_days)).replace(hour=0, minute=0, second=0, microsecond=0)
        b = b + dt.timedelta(days=2 * step_days)
        rows = emb_rows(a, b, log)
        t = a
        while t <= b:
            if t in rows:
                pts.append({"iso": hf.iso(t), "pos": rows[t][0], "vel": rows[t][1]})
            t += dt.timedelta(days=step_days)
        log(f"  near Earth (within {near_au} AU) {hf.iso(a)[:10]} .. {hf.iso(b)[:10]}: barycentre correction every {step_days} d")
    pts = sorted({q["iso"]: q for q in pts}.values(), key=lambda q: q["iso"])
    return {"source": f"JPL Horizons body 3 (Earth-Moon barycentre, DE441) minus the engine's analytic elements, "
                      f"every {step_days} d within {near_au} AU of Earth (tools/emb_ephemeris.py)",
            "points": run_engine_js(JS, pts)}
