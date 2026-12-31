#!/usr/bin/env python3
"""Every switch between views, for every mission, while playing: the app must keep running.

Headless (Playwright + Chromium from tools/.venv, an iPhone 13's screen). For each mission it goes to a date in the
flight, presses play, opens every view in the view menu (its planets, the heliosphere) and goes back to the Solar System
after each. After each switch:
  - one animation loop, not several (a second one never ends while playing; ten of them froze a phone, 2026-12-31);
  - the view asked for is the one open, its code is here, and the date moves on;
  - no page errors.
It also makes one frame throw and expects the clock to go on. The longest wait for a frame is printed, not judged: it
depends on the machine.

    tools/.venv/bin/python tools/check_v2_views.py
    tools/.venv/bin/python tools/check_v2_views.py --only stereo_a,psp
    tools/.venv/bin/python tools/check_v2_views.py --root DIR   # a built site (tools/build_site.py), or another checkout
"""
import argparse
import concurrent.futures
import functools
import http.server
import json
import os
import sys
import threading
import time

from playwright.sync_api import sync_playwright

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Counts the frames one function (the app's clock) has asked for and not yet had, whatever the build calls it: one loop
# has one. (Not calls per timestamp: a busy browser can give two frames the same one.)
COUNT_LOOPS = """(() => {
  const raf = window.requestAnimationFrame.bind(window), asked = new Map(); let at = 0;
  window.__loops = { most: 0, gap: 0 };
  window.requestAnimationFrame = (f) => {
    asked.set(f, (asked.get(f) || 0) + 1); __loops.most = Math.max(__loops.most, asked.get(f));
    return raf((ms) => {
      if (at) __loops.gap = Math.max(__loops.gap, ms - at);
      at = ms;
      const left = asked.get(f) - 1;
      if (left) asked.set(f, left); else asked.delete(f);
      f(ms);
    });
  };
})()"""

# One mission: every view in its menu, with the Solar System after each. Returns what went wrong.
VISIT = """async ([key, days]) => {
  const v2 = window.__v2, bad = [], wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const menu = () => { const m = document.getElementById('scope-menu'); if (m.hidden) document.getElementById('hud-scope').click(); return m; };
  const pick = (v) => menu().querySelector(`[data-value="${v}"]`).click();
  const until = async (ok) => { for (let i = 0; i < 300; i++) { if (ok()) return true; await wait(20); } return false; };
  v2.setState({ playing: false, selectedFlight: key, mode: 'mission', scope: 'solar', days, chapter: null });
  document.getElementById('hud-play').click();
  const views = [...menu().querySelectorAll('[data-value]')].map((b) => b.dataset.value).filter((v) => v !== 'exit' && v !== 'solar');
  document.getElementById('hud-scope').click();
  let switches = 0, worst = 0;
  for (const to of views.flatMap((v) => [v, 'solar'])) {
    __loops.most = 0; __loops.gap = 0;
    pick(to); switches++;
    const d0 = v2.state().days;
    if (!await until(() => v2.state().days > d0 && !v2.view.viewLoading)) bad.push(`${to}: the date stands still, or the view never came`);
    await wait(120);
    if (v2.state().scope !== to) bad.push(`${to}: shows ${v2.state().scope}`);
    if (__loops.most > 1) bad.push(`${to}: ${__loops.most} animation loops at once`);
    worst = Math.max(worst, __loops.gap);
  }
  return { bad, switches, worst };
}"""

THROW_ONCE = """async () => {
  const v2 = window.__v2, wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const p = CanvasRenderingContext2D.prototype, real = p.clearRect;
  p.clearRect = function () { p.clearRect = real; throw new Error('check: one bad frame'); };
  v2.setState({ playing: true }); await wait(400);
  const d = v2.state().days; await wait(400);
  return p.clearRect === real && v2.state().days > d;
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def visit(base, missions, throw):
    """[(mission, [problems], switches, longest wait in ms)] for one browser's share."""
    out = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(**p.devices["iPhone 13"]).new_page()
        page.add_init_script(COUNT_LOOPS)
        page.add_init_script("localStorage.setItem('v2.launch', 'auto')")  # past the opening screen
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        page.goto(f"{base}/v2/?nosw=1&hints=0")
        page.wait_for_function("window.__v2 && window.__v2.view.renderedBodies.length", timeout=30000)
        for key, days in missions:
            del errors[:]
            try:
                r = page.evaluate(VISIT, [key, days])
            except Exception as e:  # noqa: BLE001 - a dead page is a finding
                r = {"bad": [f"the page gave up: {str(e)[:200]}"], "switches": 0, "worst": 0}
            out.append((key, r["bad"] + errors, r["switches"], r["worst"]))
        if throw:
            ok = page.evaluate(THROW_ONCE)
            out.append(("a frame that throws", [] if ok else ["the clock stopped for good"], 0, 0))
        browser.close()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=REPO, help="folder to serve (default: the repo)")
    ap.add_argument("--only", help="comma-separated flight keys")
    ap.add_argument("--jobs", type=int, default=min(6, max(1, (os.cpu_count() or 2) // 2)), help="browsers at the same time")
    a = ap.parse_args()
    with open(os.path.join(a.root, "v2", "data", "manifest.json")) as f:
        man = json.load(f)
    index_file = man["index"] if isinstance(man.get("index"), str) else man["index"]["file"]
    with open(os.path.join(a.root, "v2", "data", os.path.basename(index_file))) as f:
        index = json.load(f)
    today = time.time() / 86400 - 10957.5
    missions = []
    for key in a.only.split(",") if a.only else index["order"]:
        t0, t1 = index["flights"][key]["derived"]["span"]
        t1 = max(t0, min(today, t1)) if t1 is not None else max(t0, today)
        missions.append((key, t0 + min(30, (t1 - t0) / 2)))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=a.root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, t = f"http://127.0.0.1:{srv.server_port}", time.time()
    jobs = max(1, min(a.jobs, len(missions)))
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        parts = [pool.submit(visit, base, missions[i::jobs], i == 0) for i in range(jobs)]
        rows = [r for f in parts for r in f.result()]
    failed = [r for r in rows if r[1]]
    for key, bad, _, _ in failed:
        print(f"FAIL {key}: " + "; ".join(bad[:4]))
    slow = max(rows, key=lambda r: r[3])
    print(f"{len(rows) - len(failed)}/{len(rows)} passed: {len(missions)} missions, {sum(r[2] for r in rows)} switches, "
          f"longest wait for a frame {slow[3]:.0f} ms ({slow[0]}), {time.time() - t:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
