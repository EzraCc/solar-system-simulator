#!/usr/bin/env python3
"""Writes each flight's "category" (maintainer, 2026-11-28).

Craft that stay near Earth are listed apart from the other flights and
hidden from the Solar System view unless the user switches them on:

  lagrange    missions at a Sun-Earth Lagrange point
  near-earth  solar orbits within 0.1 AU of Earth's orbit for their working
              life, with no other destination ("If it's basically moving
              along Earth's orbit within .1AU, let's not display them unless
              the user asks to see them. It adds too much noise to things.")

Craft whose orbits take them well away from Earth's (Parker Solar Probe,
Pioneer 6, 7 and 9 at 0.75-1.12 AU) stay ordinary flights, as do missions
with a destination of their own even when the trip stays near 1 AU (DART,
ISEE-3's comet flyby, Chang'e 2's asteroid flyby).

    python3 tools/flight_categories.py           # write the table below
    python3 tools/flight_categories.py --check   # measure every flight in the app

--check samples each flight's drawn path over its working life (launch to
last contact or path end) in headless Chromium and prints, for the ones
that stay close, the share of time at a Lagrange point, within 0.1 AU of
Earth's orbit, and farther away, plus the largest distance from Earth's
orbit. Use it to review candidates; the decision stays in CATEGORIES.
"""
import json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# key -> (category, why)
CATEGORIES = {
    "stereo_a": ("near-earth", "drifts ahead of Earth; its drawn path stays within 0.07 AU of Earth's orbit (--check)"),
    "stereo_b": ("near-earth", "drifted behind Earth; its drawn path stayed within 0.08 AU of Earth's orbit (--check)"),
    "pioneer_8": ("near-earth", "0.99 x 1.09 AU solar orbit (NSSDCA); its drawn path stayed within 0.08 AU of Earth's orbit (--check)"),
    "kepler": ("near-earth", "Earth-trailing solar orbit of 0.97 x 1.041 AU (Siddiqi); exoplanet survey with no other destination"),
    "spitzer": ("near-earth", "Earth-trailing solar orbit of 0.996 x 1.019 AU (Siddiqi); infrared observatory with no other destination"),
    "aditya_l1": ("lagrange", "halo orbit at Sun-Earth L1"),
    "roman": ("lagrange", "halo orbit at Sun-Earth L2"),
    "genesis": ("lagrange", "collected solar wind at Sun-Earth L1, 2001-2004"),
}

CHECK_JS = r"""() => { const V = window.__VERIFY__; const out = [];
  const rE = (x, y) => { const lam = Math.atan2(y, x), w = 102.94719 * Math.PI / 180, e = 0.01671022;
    return (1 - e * e) / (1 + e * Math.cos(lam - w)); };
  for (const k of Object.keys(V.FLIGHTS_RAW)) { const r = V.FLIGHTS_RAW[k];
    if (!r.legs || r.heliospherePath) continue;
    const b = V.getLegBoundaries(k);
    const t0 = Math.min(...b.map((x) => x.dDays ?? 1e9)); let t1 = Math.max(...b.map((x) => x.aDays ?? -1e9));
    const lc = V.lastContactDays(k); if (lc !== null) t1 = Math.min(t1, lc);
    const c = { L: 0, other: 0, near: 0, far: 0 }; let maxd = 0;
    for (let i = 0; i <= 400; i++) { const t = t0 + (t1 - t0) * i / 400; const bb = V.boundBodyAt(k, t);
      if (bb) { if (/_L\d/.test(bb)) c.L++; else if (bb === 'Earth') c.near++; else c.other++; continue; }
      const p = V.computeMultiLegPosition(k, t); if (!p) continue;
      const d = Math.hypot(Math.hypot(p[0], p[1]) - rE(p[0], p[1]), p[2]);
      if (d <= 0.1) c.near++; else c.far++; maxd = Math.max(maxd, d); }
    const n = c.L + c.other + c.near + c.far;
    out.push([k, c.L / n, c.near / n, c.far / n, c.other / n, maxd, r.category || '']); }
  return out; }"""


def check():
    import mimetypes
    from playwright.sync_api import sync_playwright

    def handle(route):
        p = route.request.url.split("://app/")[1].split("?")[0] or "index.html"
        f = os.path.join(ROOT, p)
        if os.path.isfile(f):
            route.fulfill(body=open(f, "rb").read(), content_type=mimetypes.guess_type(f)[0] or "application/octet-stream")
        else:
            route.fulfill(status=404, body="")

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        pg.route("http://app/**", handle)
        pg.goto("http://app/index.html")
        pg.wait_for_function("() => window.__VERIFY__ && Object.keys(window.__VERIFY__.FLIGHTS_RAW).length > 50")
        rows = pg.evaluate(CHECK_JS)
        b.close()
    print(f"{'flight':20} {'L-pt':>5} {'near':>5} {'far':>5} {'body':>5} {'max AU':>7}  category")
    for k, L, near, far, other, maxd, cat in sorted(rows, key=lambda r: r[3] + r[4]):
        if far + other < 0.4 or cat:
            print(f"{k:20} {L:5.2f} {near:5.2f} {far:5.2f} {other:5.2f} {maxd:7.2f}  {cat}")
    print("\n(near = within 0.1 AU of Earth's orbit or in Earth's neighbourhood; craft lost soon after"
          " launch also look 'near' -- check the destination before adding one)")


def write():
    for key, (cat, _why) in CATEGORIES.items():
        path = os.path.join(ROOT, "data", "flights", key + ".json")
        text = open(path, encoding="utf-8").read()
        text = re.sub(r'\n  "category": "[^"]*",', "", text)
        text = text.replace("{", "{\n  \"category\": " + json.dumps(cat) + ",", 1)
        json.loads(text)
        open(path, "w", encoding="utf-8").write(text)
    print(f"{len(CATEGORIES)} flights categorised")


if __name__ == "__main__":
    check() if "--check" in sys.argv else write()
