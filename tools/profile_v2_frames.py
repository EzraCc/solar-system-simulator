#!/usr/bin/env python3
"""Frame-cost profile of the v2 views (main thread), at a CPU slowdown.

Serves the repo with its own http.server, opens /v2/ in headless Chromium
(Playwright from tools/.venv; no Node) at 1280x800, 2x pixel ratio, for each
scope given (a system primary such as Saturn, or "helio" for the Solar
System), renders FRAMES frames with the date stepping STEP days each, under
CDP CPU throttling (--cpu, default 4x), and prints:
  - render() time per frame (median, p90, max), main thread only;
  - the sphere sprite cache's hits and renders over the run
    (view.sphereStats(), sphere.js SPRITE CACHE);
  - the top functions by self time (CDP sampling profiler), with ms/frame.

Headless Chromium here has software GL only (SwiftShader), and drawImage of
a WebGL canvas is only queued on the main thread, so the GPU's share of a
sphere is not in these numbers: check that on real hardware.

    tools/.venv/bin/python tools/profile_v2_frames.py                 # Saturn Jupiter Mars helio
    tools/.venv/bin/python tools/profile_v2_frames.py Saturn --zoom 4 --step 0.0005
"""

import argparse
import collections
import os
import socket
import statistics
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

JS_LOOP = """async ([n, step]) => {
  const st = await import('/v2/src/state.js');
  const v = window.__v2.view;
  const times = [];
  for (let k = 0; k < n; k++) {
    st.set({ days: st.get().days + step });
    const t0 = performance.now();
    v.render();
    times.push(performance.now() - t0);
    await new Promise((r) => setTimeout(r, 0));
  }
  return times;
}"""
STATS = "window.__v2.view.sphereStats && window.__v2.view.sphereStats()"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("scopes", nargs="*", default=["Saturn", "Jupiter", "Mars", "helio"])
    ap.add_argument("--date", default="2026-12-11")
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--step", type=float, default=0.05, help="sim days per frame (default 0.05)")
    ap.add_argument("--zoom", type=float, default=1, help="system scope: zoom in by this factor")
    ap.add_argument("--cpu", type=float, default=4, help="CPU throttling rate (default 4)")
    ap.add_argument("--top", type=int, default=12)
    a = ap.parse_args()

    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=REPO_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            page = br.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=2).new_page()
            page.add_init_script("localStorage.setItem('v2.launch', 'auto')")  # past the opening screen
            for sc in a.scopes:
                q = "" if sc == "helio" else f"&scope={sc}"
                page.goto(f"http://127.0.0.1:{port}/v2/?nosw=1&date={a.date}&viewer=open{q}", wait_until="load")
                page.wait_for_timeout(4000)  # data, textures, sphere module
                if a.zoom != 1 and sc != "helio":
                    page.evaluate("z => { const c = window.__v2.view.camera.state; c.sys.kmPerPx /= z; c.hold = true; }", a.zoom)
                page.evaluate(JS_LOOP, [20, a.step])  # warm-up (JIT, textures)
                page.wait_for_timeout(1500)
                page.evaluate(JS_LOOP, [10, a.step])
                cdp = page.context.new_cdp_session(page)
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": a.cpu})
                cdp.send("Profiler.enable"); cdp.send("Profiler.setSamplingInterval", {"interval": 200})
                cdp.send("Profiler.start")
                st0 = page.evaluate(STATS)
                times = page.evaluate(JS_LOOP, [a.frames, a.step])
                st1 = page.evaluate(STATS)
                prof = cdp.send("Profiler.stop")["profile"]
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
                cdp.detach()

                nodes = {n["id"]: n for n in prof["nodes"]}
                per_node = collections.Counter()
                for sid, d in zip(prof["samples"], prof["timeDeltas"]):
                    per_node[sid] += d
                self_t = collections.Counter()
                for nid, d in per_node.items():
                    cf = nodes[nid]["callFrame"]
                    name = cf["functionName"] or "(anon)"
                    url = cf["url"].rsplit("/", 1)[-1]
                    self_t[f"{name} {url}:{cf['lineNumber'] + 1}" if url else name] += d
                for k in ("(idle)", "(program)"):
                    self_t.pop(k, None)
                tot = sum(self_t.values()) or 1
                ts = sorted(times)
                print(f"\n== {sc}  zoom {a.zoom:g}, step {a.step:g} d, {a.cpu:g}x CPU, {a.frames} frames: render ms "
                      f"median {statistics.median(ts):.1f}  p90 {ts[int(.9 * len(ts))]:.1f}  max {ts[-1]:.1f}")
                if st0 and st1:
                    print(f"  sphere sprites: {st1['hits'] - st0['hits']} reused, {st1['renders'] - st0['renders']} rendered")
                for k, v in self_t.most_common(a.top):
                    print(f"  {100 * v / tot:5.1f}%  {v / 1000 / a.frames:6.2f} ms/f  {k}")
            br.close()
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
