#!/usr/bin/env python3
"""Headless check of the v2 solar view (v2/src/render/, work package P2.1).

Serves the repo with its own http.server, opens v2/dev/render-test.html in
headless Chromium (Playwright from tools/.venv; no Node) at fixed dates and
cameras, at 412x915 (phone) and 1440x900 (desktop), and checks:
  - no console errors or page errors, and no errors in the page's log;
  - the canvas isn't blank (drawn pixels and colours);
  - pick() at the screen position of a known body returns that body, a
    craft marker returns its flight, and an empty corner returns nothing;
  - a tap goes through pick() and doesn't change the store's selection;
  - onNeedData fires for the flights the date needs (and for the selected
    flight), and with ?noload=1 nothing is drawn for them;
  - a drag rotates the camera.
Screenshots go to debug/screenshots/v2/ (render-*.png), with v1's
index.html at the same date and camera (v1-*.png) for a visual comparison.

    tools/.venv/bin/python tools/check_v2_render.py
"""
import json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(REPO, "debug", "screenshots", "v2")
VIEWPORTS = [(412, 915), (1440, 900)]
# name, v2 query, v1 query (None: no v1 shot), checks
CASES = [
    ("voyager1-1979-03-05", "date=1979-03-05&flight=voyager_1", "date=1979-03-05&flight=voyager_1&info=manual",
     {"body": "Jupiter", "craft": "voyager_1", "need": ["voyager_1"]}),
    ("default-2026-12-11", "date=2026-12-11", "date=2026-12-11",
     {"body": "Earth", "need_any": True}),
    ("spheres-2026-12-11", "date=2026-12-11&sphere=4&yaw=30&pitch=-60&zoom=40", "date=2026-12-11&yaw=30&pitch=-60&zoom=40",
     {"body": ["Saturn", "Jupiter", "Sol"]}),
    ("noload-1979-03-05", "date=1979-03-05&flight=voyager_1&noload=1", None,
     {"need": ["voyager_1"], "noload": "voyager_1"}),
]


def canvas_stats(page):
    return page.evaluate("""() => {
      const c = document.getElementById('scene');
      const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      let drawn = 0; const cols = new Set();
      for (let i = 0; i < d.length; i += 16) {
        if (d[i + 3] > 8) { drawn++; cols.add((d[i] >> 4) << 8 | (d[i + 1] >> 4) << 4 | (d[i + 2] >> 4)); }
      }
      return { drawn, colours: cols.size, w: c.width, h: c.height };
    }""")


def main():
    os.makedirs(OUT, exist_ok=True)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=REPO,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failures, shots = [], []

    def check(ok, msg):
        print(("  ok   " if ok else "  FAIL ") + msg)
        if not ok: failures.append(msg)

    try:
        time.sleep(1.0)
        base = f"http://127.0.0.1:{port}"
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
            for (w, h) in VIEWPORTS:
                for name, q2, q1, chk in CASES:
                    tag = f"{name}-{w}x{h}"
                    print(f"[{tag}]")
                    page = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                    errs = []
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    t0 = time.time()
                    page.goto(f"{base}/v2/dev/render-test.html?{q2}")
                    page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                    page.evaluate("window.__RT__.settle()")
                    rt = page.evaluate("({needLog: __RT__.needLog, loaded: __RT__.loaded, errors: __RT__.errors, frames: __RT__.frames})")
                    print(f"  ready in {time.time() - t0:.1f}s, frames {rt['frames']}, need {len(rt['needLog'])}: {rt['needLog'][:8]}")
                    path = os.path.join(OUT, f"render-{tag}.png")
                    page.screenshot(path=path); shots.append(path)
                    check(not errs and not rt["errors"], f"no console/page errors ({errs[:3]} {rt['errors'][:3]})")
                    st = canvas_stats(page)
                    check(st["drawn"] > 2000 and st["colours"] > 20, f"canvas not blank (drawn samples {st['drawn']}, colours {st['colours']})")

                    if chk.get("need"):
                        check(all(k in rt["needLog"] for k in chk["need"]), f"onNeedData fired for {chk['need']}")
                    if chk.get("need_any"):
                        check(len(rt["needLog"]) > 0, f"onNeedData fired ({len(rt['needLog'])} keys)")
                    if chk.get("noload"):
                        k = chk["noload"]
                        drawn = page.evaluate("(k) => __RT__.view.renderedPaths.some((p) => p.flightKey === k) || !!__RT__.bodyAt(k)", k)
                        check(not drawn, f"nothing drawn for {k} while its path isn't loaded")
                        # Asked once, not every frame (the retry waits 10 s).
                        check(rt["needLog"].count(k) == 1, f"{k} requested once ({rt['needLog'].count(k)})")
                    else:
                        loaded_all = all(k in rt["loaded"] for k in rt["needLog"])
                        check(loaded_all, "every requested path loaded")

                    if chk.get("body"):
                        # The first candidate that's on screen at this size.
                        names = chk["body"] if isinstance(chk["body"], list) else [chk["body"]]
                        for nm in names:
                            bp = page.evaluate("(n) => __RT__.bodyAt(n)", nm)
                            if bp and 0 <= bp["x"] < w and 0 <= bp["y"] < h: break
                        chk = dict(chk, body=nm)
                        check(bp is not None, f"{chk['body']} rendered at {bp}")
                        if bp:
                            hits = page.evaluate("([x, y]) => __RT__.view.pick(x, y, {touch: true})", [bp["x"], bp["y"]])
                            print(f"  pick at {chk['body']}: {hits[:4]}")
                            check(any(hh["kind"] == "body" and hh["key"] == chk["body"] and hh["distPx"] == 0 for hh in hits),
                                  f"pick() at {chk['body']} returns it at distance 0")
                            if not chk.get("craft"):
                                check(hits and hits[0]["key"] == chk["body"], f"{chk['body']} is the nearest hit")
                            # A tap reports through pick() and never changes the selection.
                            before = page.evaluate("JSON.stringify([__RT__.state.get().selectedFlight, __RT__.state.get().lockedBody])")
                            page.mouse.click(bp["x"], bp["y"])
                            page.wait_for_timeout(50)
                            tap = page.evaluate("__RT__.lastTap")
                            after = page.evaluate("JSON.stringify([__RT__.state.get().selectedFlight, __RT__.state.get().lockedBody])")
                            check(tap and any(hh["key"] == chk["body"] for hh in tap["hits"]), "tap -> onTap with pick() hits")
                            check(before == after, "tap doesn't change the selection")
                    if chk.get("craft"):
                        cp = page.evaluate("(n) => __RT__.bodyAt(n)", chk["craft"])
                        check(cp is not None, f"{chk['craft']} marker rendered at {cp}")
                        if cp:
                            hits = page.evaluate("([x, y]) => __RT__.view.pick(x, y, {touch: false})", [cp["x"], cp["y"]])
                            check(hits and hits[0]["kind"] == "flight" and hits[0]["key"] == chk["craft"],
                                  f"pick() at the craft returns the flight first ({hits[:2]})")
                    if name.startswith("voyager1"):
                        f = page.evaluate("""async () => {
                          const v = __RT__.view; v.camera.frameFlight('voyager_1'); await __RT__.settle();
                          const c = v.camera.state, m = __RT__.bodyAt('voyager_1');
                          const out = { hold: c.hold, zoom: c.pxPerAU, marker: m };
                          v.camera.frameBody('Mars'); await __RT__.settle();
                          out.mars = __RT__.bodyAt('Mars'); out.zoom2 = c.pxPerAU;
                          v.camera.frameBody('Io'); await __RT__.settle();
                          out.io = __RT__.bodyAt('Io'); out.zoom3 = c.pxPerAU;
                          v.camera.reset(); await __RT__.settle();
                          return out;
                        }""")
                        mk = f["marker"]
                        check(f["hold"] and mk and 0 <= mk["x"] <= w and 0 <= mk["y"] <= h,
                              f"frameFlight fits the path (zoom {f['zoom']:.1f} px/AU, craft at {mk and (round(mk['x']), round(mk['y']))})")
                        ms = f["mars"]
                        check(ms and abs(ms["x"] - w / 2) < 1 and abs(ms["y"] - h / 2) < 1, f"frameBody('Mars') centres Mars (zoom {f['zoom2']:.1f})")
                        # Io is drawn only when Jupiter or Io is locked (isSatelliteVisible), so
                        # framing it centres the camera on its position without drawing it.
                        check(f["io"] is None and f["zoom3"] > 1000, f"frameBody('Io') zooms in to the moon (zoom {f['zoom3']:.0f})")
                    # Some empty spot (a corner no orbit crosses) returns nothing.
                    empty = page.evaluate("""() => [[3, 3], [innerWidth - 3, 3], [3, innerHeight - 3], [innerWidth - 3, innerHeight - 3]]
                      .map(([x, y]) => __RT__.view.pick(x, y, {touch: false}))""")
                    check(any(e == [] for e in empty), f"pick() in an empty corner returns [] ({[e[:1] for e in empty]})")

                    if name.startswith("default") and w == VIEWPORTS[0][0]:
                        yaw0 = page.evaluate("__RT__.view.camera.state.yaw")
                        page.mouse.move(w * 0.5, h * 0.3); page.mouse.down()
                        page.mouse.move(w * 0.5 + 80, h * 0.3 + 30, steps=5); page.mouse.up()
                        page.wait_for_timeout(50)
                        yaw1 = page.evaluate("__RT__.view.camera.state.yaw")
                        check(abs(yaw1 - yaw0 - 80 * 0.006) < 1e-6, f"drag rotates the camera (yaw {yaw0:.3f} -> {yaw1:.3f})")
                        page.mouse.wheel(0, -300); page.wait_for_timeout(50)
                        z = page.evaluate("__RT__.view.camera.state.pxPerAU")
                        check(z > 70, f"wheel zooms in (pxPerAU {z:.1f})")
                        # Two touch pointers (synthetic): spread = pinch zoom, then a
                        # shared move = two-finger pan, which turns on hold-frame.
                        g = page.evaluate("""() => {
                          const c = document.getElementById('scene'), cam = __RT__.view.camera.state;
                          const ev = (type, id, x, y) => c.dispatchEvent(new PointerEvent(type,
                            { pointerId: id, pointerType: 'touch', clientX: x, clientY: y, isPrimary: id === 1, bubbles: true }));
                          const z0 = cam.pxPerAU;
                          ev('pointerdown', 1, 150, 400); ev('pointerdown', 2, 250, 400);
                          ev('pointermove', 1, 100, 400); ev('pointermove', 2, 300, 400);
                          const z1 = cam.pxPerAU, x1 = cam.camX;
                          ev('pointermove', 1, 140, 460); ev('pointermove', 2, 340, 460);
                          const x2 = cam.camX, y2 = cam.camY, hold = cam.hold;
                          ev('pointerup', 1, 140, 460); ev('pointerup', 2, 340, 460);
                          return { ratio: z1 / z0, panX: x2 - x1, y2, hold };
                        }""")
                        check(abs(g["ratio"] - 2.0) < 1e-9, f"pinch zooms by the finger-distance ratio ({g['ratio']:.3f})")
                        check(g["panX"] > 30 and g["hold"], f"two-finger move pans and holds the frame ({g})")
                    page.close()

                    if q1:
                        v1 = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                        v1.goto(f"{base}/index.html?{q1}")
                        v1.wait_for_function("window.__VERIFY__ && Object.keys(window.__VERIFY__.FLIGHTS_RAW).length > 50", timeout=120000)
                        v1.wait_for_timeout(1500)
                        path = os.path.join(OUT, f"v1-{tag}.png")
                        v1.screenshot(path=path); shots.append(path)
                        v1.close()
            b.close()
    finally:
        srv.terminate(); srv.wait()
    print("screenshots:\n  " + "\n  ".join(os.path.relpath(x, REPO) for x in shots))
    print(f"failures: {len(failures)}")
    for f in failures: print("  -", f)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
