#!/usr/bin/env python3
"""The published copy of v2 (tools/build_site.py, tools/bundle_v2.py) against the source.

Builds the site in a temporary folder and opens both copies in headless
Chromium. The joined copy must start without errors from one code file, give
every module the same exports, and put every flight at exactly the same place
on its dates, with its path loaded. A page kept from before must repair itself.

    tools/.venv/bin/python tools/check_bundle.py
"""
import functools
import http.server
import os
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXPORTS = """async (paths) => Object.fromEntries(await Promise.all(paths.map(async (p) =>
  [p, Object.keys(await import('/' + p)).sort().join(' ')])))"""
# Every flight, 25 dates across its span, after its path is in. Exact numbers.
POSITIONS = """async () => {
  const E = await import('/engine/index.js'), L = await import('/v2/src/data/loader.js');
  const index = window.__v2.index, out = {};
  await Promise.all(index.order.map((k) => L.loadPath(k)));
  E.setCoastSolver(null); // every position now, worked out here
  const today = window.__v2.state().days, t0 = performance.now();
  for (const k of index.order) {
    const [a, b] = index.flights[k].derived.span, end = b ?? today;
    out[k] = Array.from({ length: 25 }, (_, i) => {
      try { return JSON.stringify(E.computeMultiLegPosition(k, a + (end - a) * (i + 0.5) / 25)); }
      catch (e) { return String(e); }
    });
  }
  return { out, ms: performance.now() - t0 };
}"""

# One mission's path, worked out by the worker, in this copy: how many of its stretches came from there.
WORKER = """async () => {
  const E = await import('/engine/index.js'), S = await import('/v2/src/data/pathsolver.js'), st = await import('/v2/src/state.js');
  let n = 0;
  const legs = () => E.getRaw('psyche').legs.map((l, i) => i).filter((i) => E.isNbodyLeg(E.getRaw('psyche').legs[i]));
  // A page may have asked for some before now: count from here.
  const had = E.hasPart('psyche', 'path') ? legs().filter((i) => E.readyNbodyLeg('psyche', i)).length : 0;
  S.onSolved((k) => { if (k === 'psyche') n++; });
  st.set({ selectedFlight: 'psyche', mode: 'mission' });
  for (const t0 = performance.now(); performance.now() - t0 < 20000 && !(E.hasPart('psyche', 'path') && E.coastsReady('psyche'));) await new Promise((r) => setTimeout(r, 20));
  const want = legs().length - had;
  st.set({ selectedFlight: null, mode: 'explore' });
  return [n, want];
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(root):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def old_page(p, site, kept):
    """A browser that kept an unjoined page, and the files `kept`, from an earlier visit."""
    srv = serve(site)
    browser = p.chromium.launch()
    page = browser.new_page()
    held = {"v2/": "v2/index.html", **{f: f for f in kept}}

    def answer(route):
        path = route.request.url.split("/", 3)[3]
        # "Past the cache" (fetch with cache: 'reload') and the reload after it get the new page.
        if path in held and not route.request.headers.get("cache-control"):
            name = held.pop(path)
            kind = "text/html" if name.endswith(".html") else "text/javascript"
            return route.fulfill(path=os.path.join(ROOT, name), content_type=kind)
        held.pop(path, None)
        return route.continue_()
    page.route("**/*", answer)
    page.goto(f"http://127.0.0.1:{srv.server_port}/v2/")
    try:
        page.wait_for_function("window.__v2 && document.documentElement.dataset.build && !document.querySelector('#boot')", timeout=15000)
        ok = True
    except Exception:
        ok = False
    browser.close()
    srv.shutdown()
    return ok


def look(p, root, paths):
    srv = serve(root)
    browser = p.chromium.launch()
    page = browser.new_page()
    errors, code = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("request", lambda r: r.url.split("?")[0].endswith(".js") and code.append(r.url.split("?")[0].split("/", 3)[3]))
    page.goto(f"http://127.0.0.1:{srv.server_port}/v2/?nosw=1&date=2026-12-11")
    page.wait_for_function("window.__v2 && !document.querySelector('#boot')", timeout=30000)
    at_start = sorted(set(code))  # before a check imports a stand-in
    got = {"code": at_start, "worker": page.evaluate(WORKER), "exports": page.evaluate(EXPORTS, paths), "errors": errors, **page.evaluate(POSITIONS)}
    browser.close()
    srv.shutdown()
    return got


def main():
    bad = 0

    def check(name, ok, detail=""):
        nonlocal bad
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name} {detail}".rstrip())

    with tempfile.TemporaryDirectory() as tmp:
        site = os.path.join(tmp, "site")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_site.py"), "--out", site], capture_output=True, text=True)
        check("the site builds", r.returncode == 0, (r.stdout + r.stderr).strip().replace(site, "SITE"))
        if r.returncode:
            return 1
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import v2_preloads
        paths = [os.path.relpath(m, ROOT) for m in v2_preloads.modules()]
        paths.remove("v2/src/main.js")
        with sync_playwright() as p:
            src, joined = look(p, ROOT, paths), look(p, site, paths)
            check("an old page with the new code starts over and opens", old_page(p, site, []))
            check("an old page with old and new code mixed starts over and opens",
                  old_page(p, site, ["v2/src/main.js", "v2/src/render/solar.js", "v2/src/ui/hud.js"]))
    check("no errors in either copy", not src["errors"] and not joined["errors"], " | ".join((src["errors"] + joined["errors"])[:3]))
    check("the joined copy starts from one code file", joined["code"] == ["v2/src/main.js"],
          f"{len(joined['code'])}, the source {len(src['code'])}")
    check("the worker solves a path in both copies", all(c["worker"][0] == c["worker"][1] > 0 for c in (src, joined)), f"{src['worker']} {joined['worker']}")
    diff = [m for m in paths if src["exports"][m] != joined["exports"][m]]
    check("every module has the same exports", not diff, f"{len(paths)} modules {' '.join(diff[:5])}".rstrip())
    diff = [k for k in src["out"] if src["out"][k] != joined["out"].get(k)]
    good = sum(1 for v in src["out"].values() for x in v if x and x[0] in "{[")
    check("every flight is at the same place", not diff and good > 1000,
          f"{len(src['out'])} flights, {good} positions; {src['ms']:.0f} ms in the source, {joined['ms']:.0f} ms joined {' '.join(diff[:5])}".rstrip())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
