#!/usr/bin/env python3
"""Burns as kicks: fit each burn in a JPL Horizons track as an instantaneous
delta-v against the engine's own n-body coast (engine/coastlegs.js, the
call the apps draw coast legs with), so the coast across it needs no fixes.

User, 2026-12-21: model burns as physics. A burn that fits as a kick (a
time, a delta-v in R, T, N, optionally an Isp for the mass step) inside the
bound needs no fixes; a burn the data can't model keeps a fix either side.
tools/pull_horizons.py --coast calls this for every burn it would have
bracketed, and writes the kicks it accepts into the flight's
physical.thrust.kicks (engine 0.19.0 flies them inside coast legs).

## The fit (one burn between Horizons samples A, before, and B, after)

1. From A forward and from B backward with the engine's coast forces (the
   Sun with 1PN, the analytic planets as a per-leg table, the craft's light
   law and mass from `physical`, any thrust already in physical.thrust),
   each to a trial kick time tk.
2. An impulse keeps the position and steps the velocity, so past the true
   time t* the two arcs part as gap(t) = dv (t - t*): t* = tk - gap.dv /
   |dv|^2, iterated to the second, inside [A, B]. A listed time to the
   minute (an unload list) is used as it is.
3. dv = v_B(t*) - v_A(t*), in the R, T, N frame of the state before the
   kick (as nbody.js applies it). The position gap left at t* is what an
   impulse can't explain (`gapKm`).
4. Then dv by least squares (Gauss-Newton) on the positions at the quiet
   Horizons samples within --kick-window days either side (no zone, launch
   window, seam or other burn in between): forward from A through the kick
   for the samples after it, backward from B through it for those before.
   For a clean impulse this is the dv of step 3 to the mm/s; where the
   record joins two orbit-determination arcs with a position jump (STEREO-A
   at its unloads: 10-1,000 km), a kick that only matched the velocity
   would drift along-track from the jump (about 19 x the jump a year at
   1 AU), and this one stays nearest both arcs.
5. Check: the largest miss at those samples (`windowKm`) must be within
   --kick-tol-km, or the fraction --kick-tol of the local bound where that
   is larger. The coast legs across the kicks are then checked against
   every sample by the pull's engine pass, as any coast.
6. Not a single kick? Each sample interval of the burn gets its own kick
   (detected steps a few hours apart), checked together the same way.
   Still outside: the burn keeps its fixes.

## Where the times come from (`timeFrom` on each kick)

    list        an operator's dated list with the time to the minute
                (STEREO-A: MOC weekly reports, staging/stereo_a/dumps.json)
    list-day    the same list, date only: the time from the residuals
    published   a published manoeuvre table (day precision; Parker: Vaquero
                et al. 2023 via the plan's burnsAt): time from the residuals
    residuals   a step found by the burn detector, no list entry

The delta-v is always fitted to Horizons (the source named in
physical.thrust.kickFit).
"""
import contextlib
import datetime as dt
import math
import os
import socket
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fit_horizons_path as h1  # noqa: E402
G0 = 9.80665

FIT_JS = r"""
async (a) => {
  const C = await import('/engine/coastlegs.js');
  const T = await import('/engine/time.js');
  const PF = await import('/engine/planetfixes.js');
  const AU_KM = 149597870.7, MS = AU_KM * 1000 / 86400;
  const utc = (iso) => T.daysSinceJ2000(T.parseFlightDate(iso));
  const toTT = (t) => t + PF.ttMinusUtcSeconds(t) / 86400;
  const toUTC = (tt) => tt - PF.ttMinusUtcSeconds(tt - 69.184 / 86400) / 86400;
  const isoOf = (d) => new Date(Date.UTC(2000, 0, 1, 12) + Math.round(d * 86400) * 1000).toISOString().replace('.000Z', 'Z');
  const sub = (p, q) => [p[0] - q[0], p[1] - q[1], p[2] - q[2]];
  const dot = (p, q) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
  const cross = (p, q) => [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];
  const unit = (p) => { const n = Math.hypot(...p); return p.map((x) => x / n); };
  const dot2 = (u, w) => { let s = 0; for (let i = 0; i < u.length; i++) s += u[i] * w[i]; return s; };
  const solve = (M, g) => {    // Gaussian elimination with partial pivoting (3k x 3k)
    const n = g.length, A = M.map((row, i) => [...row, g[i]]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let i = c + 1; i < n; i++) if (Math.abs(A[i][c]) > Math.abs(A[p][c])) p = i;
      [A[c], A[p]] = [A[p], A[c]];
      if (!(Math.abs(A[c][c]) > 0)) return new Array(n).fill(0);
      for (let i = c + 1; i < n; i++) { const f = A[i][c] / A[c][c]; for (let k = c; k <= n; k++) A[i][k] -= f * A[c][k]; }
    }
    const x = new Array(n).fill(0);
    for (let i = n - 1; i >= 0; i--) { let s = A[i][n]; for (let k = i + 1; k < n; k++) s -= A[i][k] * x[k]; x[i] = s / A[i][i]; }
    return x;
  };
  const phys = a.physical || {};
  const base = C.coastForces({ physical: phys }, { type: 'lambert', model: 'nbody' });
  const mass = C.massSchedule({ physical: phys });
  const forcesWith = (extra) => {
    if (!extra.length) return base;
    const old = (phys.thrust && phys.thrust.kicks) || [];
    const kicks = [...old, ...extra].sort((p, q) => utc(p.t) - utc(q.t));
    return { ...base, thrust: C.thrustSpec({ ...(phys.thrust || {}), kicks }, mass) };
  };
  const st = (s) => ({ t: toTT(utc(s.t)), pos: s.pos, vel: s.vel });
  const pairs = a.pairs.map((p) => ({ A: st(p.A), B: st(p.B), hint: p.tHint || null }));
  const checks = (a.checks || []).map((c) => ({ iso: c.t, t: toTT(utc(c.t)), pos: c.pos }));
  const all = [...pairs.flatMap((p) => [p.A.t, p.B.t]), ...checks.map((c) => c.t)];
  const table = base.planets ? C.planetTable(Math.min(...all) - 1, Math.max(...all) + 1, C.PLANET_TABLE_DAYS, true, base.bodies) : null;
  const at = (S, t, F) => {
    if (t === S.t) return { pos: S.pos, vel: S.vel };
    const r = C.integrateCoast({ ...F, t0: S.t, pos: S.pos, vel: S.vel, t1: t, table });
    const k = t > S.t ? r.ts.length - 1 : 0;
    return { pos: r.P[k], vel: r.V[k] };
  };
  const kicks = [];
  for (const p of pairs) {
    const { A, B } = p;
    let tk = p.hint ? toTT(utc(p.hint)) : (A.t + B.t) / 2, iters = 0;
    if (!p.hint) {
      for (; iters < 8; iters++) {
        const f = at(A, tk, base), b = at(B, tk, base);
        const g = sub(b.pos, f.pos), dv = sub(b.vel, f.vel), dv2 = dot(dv, dv);
        if (!(dv2 > 0)) break;
        const tn = Math.min(B.t, Math.max(A.t, tk - dot(g, dv) / dv2));
        const done = Math.abs(tn - tk) < 0.5 / 86400;
        tk = tn;
        if (done) break;
      }
    }
    const iso = isoOf(toUTC(tk));
    tk = toTT(utc(iso));
    const f = at(A, tk, base), b = at(B, tk, base);
    const dvI = sub(b.vel, f.vel), R = unit(f.pos), N = unit(cross(f.pos, f.vel)), Tt = cross(N, R);
    kicks.push({ t: iso, dvMs: [dot(dvI, R) * MS, dot(dvI, Tt) * MS, dot(dvI, N) * MS],
                 gapKm: Math.hypot(...sub(b.pos, f.pos)) * AU_KM, iters,
                 clamped: !p.hint && (tk <= A.t + 1e-9 || tk >= B.t - 1e-9) });
  }
  // through every kick: forward from the first A, backward from the last B
  const A0 = pairs[0].A, Bn = pairs[pairs.length - 1].B;
  const cf = checks.filter((c) => c.t > A0.t).sort((p, q) => p.t - q.t);
  const cb = checks.filter((c) => c.t < Bn.t).sort((p, q) => q.t - p.t);
  const run = (dvs) => {      // position misses (AU vectors) at every check, forward then backward
    const F = forcesWith(kicks.map((k, i) => ({ t: k.t, dvMs: dvs[i] })));
    const out = [];
    for (const [S, ts] of [[A0, cf], [Bn, cb]]) {
      let s = S;
      for (const c of ts) { const x = at(s, c.t, F); out.push(sub(x.pos, c.pos)); s = { t: c.t, ...x }; }
    }
    return out;
  };
  let dvs = kicks.map((k) => k.dvMs.slice());
  // Least squares (Gauss-Newton, finite differences of 1 mm/s): the delta-v that keeps the coast
  // through the kick on the Horizons positions either side, not only the velocity step across it.
  // Where the record joins two orbit-determination arcs (a position jump no impulse can make), this
  // is the kick whose arc stays nearest both, instead of drifting along-track from the jump.
  const lsq = [];
  if (a.lsq && cf.length + cb.length >= 2) {
    const flat = (r) => r.flat().map((x) => x * AU_KM);
    for (let it = 0; it < a.lsq; it++) {
      const r0 = flat(run(dvs)), m = 3 * dvs.length, h = 1e-3, J = [];
      for (let j = 0; j < m; j++) {
        const d = dvs.map((v) => v.slice()); d[Math.floor(j / 3)][j % 3] += h;
        J.push(flat(run(d)).map((x, i) => (x - r0[i]) / h));
      }
      const M = J.map((u) => J.map((w) => dot2(u, w))), g = J.map((u) => -dot2(u, r0));
      const step = solve(M, g);
      dvs = dvs.map((v, i) => v.map((x, k) => x + step[3 * i + k]));
      lsq.push(Math.hypot(...step));
      if (Math.hypot(...step) < 1e-5) break;
    }
  }
  const r = run(dvs).map((d) => Math.hypot(...d) * AU_KM);
  kicks.forEach((k, i) => { k.dvMsStep = k.dvMs; k.dvMs = dvs[i]; });
  const fwd = cf.map((c, i) => [c.iso, r[i]]), bwd = cb.map((c, i) => [c.iso, r[cf.length + i]]);
  return { kicks, fwd, bwd, lsq };
}
"""


class Engine:
    """One headless Chromium page with the repo served, kept open for every fit."""

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                                    cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(headless=True)
        self.page = self.browser.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"http://127.0.0.1:{port}/engine/README.md")
        # coasts fly on the planet fixes, as in the app (engine 0.26.0)
        self.page.evaluate("async () => { const E = await import('/engine/index.js'); E.setPlanetFixes(await (await fetch('/data/bodies/planet_fixes.json')).json()); }")
        if h1.SMALL_BODY_FIXES:
            self.page.evaluate(h1.LOAD_SMALL_JS, h1.SMALL_BODY_FIXES)
        return self

    def __exit__(self, *exc):
        with contextlib.suppress(Exception):
            self.browser.close()
            self.pw.stop()
        self.srv.terminate()
        self.srv.wait(timeout=5)

    def fit(self, arg):
        return self.page.evaluate(FIT_JS, arg)


def mass_steps(mass, kicks, isp, how):
    """physical.mass with a step at every kick (rocket equation at isp s): two
    `calculated` points at the kick's time, before and after. Points already
    there are kept; the mass before the first kick is the series' own."""
    pts = sorted(mass, key=lambda p: p["t"])
    if not pts:
        return pts
    out = list(pts)
    for q in sorted(kicks, key=lambda q: q["t"]):
        before = [p for p in out if p["t"] <= q["t"]]
        m0 = (before[-1] if before else out[0])["kg"]
        m1 = m0 * math.exp(-math.hypot(*q["dvMs"]) / (isp * G0))
        out += [{"t": q["t"], "kg": round(m0, 4), "kind": "calculated", "how": how},
                {"t": q["t"], "kg": round(m1, 4), "kind": "calculated", "how": how}]
        out.sort(key=lambda p: p["t"])
    return out


def read_list(path):
    """A dated burn list -> [{t (UTC datetime), minute: bool, n, dvMs, src}]. Accepts
    the MOC dump list (staging/stereo_a/dumps.json: date, hhmm, n, dvMs, files)
    or entries with an ISO `t`."""
    import json
    doc = json.load(open(path))
    rows = doc.get("steps", doc.get("burns", doc)) if isinstance(doc, dict) else doc
    out = []
    for r in rows:
        if r.get("t"):
            t = dt.datetime.fromisoformat(r["t"].rstrip("Z")).replace(tzinfo=dt.timezone.utc)
            minute = "T" in r["t"]
        elif r.get("date"):
            d = dt.datetime.fromisoformat(r["date"]).replace(tzinfo=dt.timezone.utc)
            hm = r.get("hhmm")
            minute = bool(hm)
            t = d + (dt.timedelta(hours=int(hm[:2]), minutes=int(hm[2:])) if hm else dt.timedelta(hours=12))
        else:
            continue
        out.append({"t": t, "minute": minute, "n": r.get("n"), "dvMs": r.get("dvMs"),
                    "src": (r.get("files") or [None])[0]})
    return sorted(out, key=lambda r: r["t"])
