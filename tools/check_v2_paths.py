#!/usr/bin/env python3
"""Paths worked out in the background (v2/src/data/pathsolver.js, pathworker.js).

Opens the source of /v2/ in headless Chromium at phone size, several pages side by side, and checks:
  - each craft's stretches come from the worker, every one of them, and are the
    same to the last digit as those the page works out itself;
  - the stretch the craft is on comes first, and the selected craft before the others;
  - "Acquiring signal from ..." is up while a mission loads and gone after;
  - with a worker that can't start or stops, the page works the paths out itself.

    tools/.venv/bin/python tools/check_v2_paths.py
"""
import concurrent.futures
import functools
import http.server
import os
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRAFT = ["psp", "stereo_a", "new_horizons", "hayabusa2", "dawn", "bepicolombo", "osiris_rex", "lucy", "psyche", "hayabusa", "deep_space_1", "stereo_b"]
DATE = "2026-12-31"

SETUP = """const E = await import('/engine/index.js'), st = await import('/v2/src/state.js'), S = await import('/v2/src/data/pathsolver.js');
  const L = await import('/v2/src/data/loader.js');
  const until = async (ok, ms = 40000) => { const t0 = performance.now(); while (!ok()) { if (performance.now() - t0 > ms) return false; await new Promise((r) => setTimeout(r, 10)); } return true; };
  const coasts = (k) => E.getRaw(k).legs.map((l, i) => i).filter((i) => E.isNbodyLeg(E.getRaw(k).legs[i]));
  const days = (s) => E.daysSinceJ2000(E.parseFlightDate(s));"""

# One mission selected. The solved legs are read before the page is allowed to solve any itself.
ONE = "async (key) => {" + SETUP + """
  const got = [], box = document.getElementById('signal');
  let label = '';
  S.onSolved((k) => got.push(k));
  const watch = setInterval(() => { if (!box.hidden) label = box.textContent; }, 10);
  st.set({ selectedFlight: key, mode: 'mission' });
  const ok = await until(() => E.hasPart(key, 'path') && E.coastsReady(key));
  await until(() => box.hidden, 5000);
  clearInterval(watch);
  const raw = E.getRaw(key), idx = coasts(key);
  let differ = 0;
  for (const i of idx) {
    const { ms: a, ...mine } = E.solveCoast(raw.legs[i], E.coastForces(raw, raw.legs[i])), { ms: b, ...theirs } = E.getNbodyLeg(key, i);
    if (JSON.stringify(mine) !== JSON.stringify(theirs)) differ++;
  }
  return { ok, coasts: idx.length, fromWorker: got.filter((k) => k === key).length, differ, label, gone: box.hidden };
}"""

# All paths asked for, with one craft selected: in what order do the stretches come?
ORDER = "async (key) => {" + SETUP + """
  const active = ['psp', 'new_horizons', 'stereo_a', 'hayabusa2', 'lucy', 'psyche'], t = st.get().days, log = [];
  await Promise.all(active.map((k) => L.loadPath(k)));
  const on = (k) => { const i = coasts(k).find((j) => { const l = E.getRaw(k).legs[j]; return t >= days(l.departDate) && t <= days(l.arrivalDate); }); return i; };
  const ready = new Map(active.map((k) => [k, new Set()]));
  // Which one came: the leg that is in now and wasn't. installNbodyLeg has run when this is called.
  E.setCoastSolver(null); S.startSolver();
  const real = [], first = {};
  // Noted as each stretch comes in: a look a moment later can find the next one in as well.
  S.onSolved((k) => { real.push([k]); for (const [q, i] of asked) if (!(q in first) && E.readyNbodyLeg(q, i)) first[q] = real.length; });
  const asked = active.map((k) => [k, on(k)]).filter(([, i]) => i !== undefined);
  st.set({ selectedFlight: key, mode: 'mission' });
  // The two kinds of request, all at once: every coast of three craft, then where each is now.
  for (const k of ['stereo_a', 'lucy', key]) E.coastsReady(k);
  for (const [k, i] of asked) E.readyNbodyLeg(k, i);
  await until(() => Object.keys(first).length === asked.length);
  const n = coasts(key).length;
  return { n, asked: asked.length, own: real.slice(0, n).every(([k]) => k === key), current: first, next: real.slice(n, n + asked.length - 1).map(([k]) => k) };
}"""

# The worker fails: paths still come, and the label still goes.
FAIL = "async (key) => {" + SETUP + """
  const box = document.getElementById('signal');
  st.set({ selectedFlight: key, mode: 'mission' });
  const ok = await until(() => window.__v2.view.renderedBodies.some((b) => b.flightKey === key && !b.provisional) && box.hidden);
  return { ok, left: S.solving().size, pos: E.flightPositionAt(key, st.get().days) };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def run(port, js, arg, worker=None):
    """A page of its own. worker: what the worker's file answers instead of its code."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(**p.devices["iPhone 13"], service_workers="block")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if worker is not None:
            context.route("**/pathworker.js", lambda r: r.fulfill(status=200, content_type="text/javascript", body=worker) if worker else r.abort())
        page.goto(f"http://127.0.0.1:{port}/v2/?nosw=1&date={DATE}")
        page.wait_for_function("window.__v2 && !document.querySelector('#boot')", timeout=30000)
        out = page.evaluate(js, arg)
        browser.close()
        return {**out, "errors": errors}


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    bad = 0

    def check(name, ok, detail=""):
        nonlocal bad
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name} {detail}".rstrip(), flush=True)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = {k: pool.submit(run, srv.server_port, ONE, k) for k in CRAFT}
        order = pool.submit(run, srv.server_port, ORDER, "psyche")
        fails = {"can't be fetched": pool.submit(run, srv.server_port, FAIL, "psp", ""),
                 "stops with an error": pool.submit(run, srv.server_port, FAIL, "psp", "self.onmessage = ({ data }) => { if (data.id) self.postMessage({ id: data.id, error: 'made up' }); };")}
        for k, j in jobs.items():
            r = j.result()
            check(f"{k}: every stretch from the worker, the same to the last digit",
                  r["ok"] and r["coasts"] > 0 and r["fromWorker"] == r["coasts"] and r["differ"] == 0 and not r["errors"],
                  f"{r['fromWorker']} of {r['coasts']}, {r['differ']} differ {' | '.join(r['errors'][:2])}")
            check(f"{k}: the label is gone", r["gone"], r["label"])
        check("the label names the craft", "Acquiring signal from" in jobs["psp"].result()["label"], jobs["psp"].result()["label"])
        r = order.result()
        check("the selected craft first, and first where it is now", r["own"] and r["current"].get("psyche") == 1, str(r))
        check("then where each other craft is now", r["asked"] > 2 and all(v <= r["n"] + r["asked"] - 1 for v in r["current"].values()), str(r["next"]))
        for why, j in fails.items():
            r = j.result()
            check(f"a worker that {why}: the page works the path out itself", r["ok"] and r["pos"] and not r["left"] and not r["errors"], " | ".join(r["errors"][:2]))
    srv.shutdown()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
