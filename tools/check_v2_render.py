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
System scope (P3.1, ?scope=system:<P>; SYSTEM_CASES):
  - onNeedParts fires for the selected flight's 'sys' legs (or a fitted
    orbiter's orbit year) and the data loads (registry hasPart);
  - the moons and the craft are drawn; pick() at a moon returns it first,
    at the craft the flight; a mouse hover over a moon highlights it;
  - setInsets moves the primary to the visible centre, and frameBody(moon)
    centres the moon there;
  - mission mode changes the rendering (other flights dimmed), in the
    system and in the solar scope;
  - leaving the scope keeps the selection and restores the solar camera.
Earth system (P3.1b, EARTH_CASES; v1 has no Earth view, so no v1 shots):
  - Earth, the Moon and the craft's near-Earth path drawn; pick() returns
    the Moon, Sun-Earth L1/L2 (after zooming out) and the craft; a craft
    parked at L1/L2 sits on the point; frameFlight and frameBody('Earth_L1').
Screenshots go to debug/screenshots/v2/ (render-*.png), with v1's
index.html at the same date and camera (v1-*.png) for a visual comparison.

    tools/.venv/bin/python tools/check_v2_render.py
"""
import argparse, concurrent.futures, json, os, socket, subprocess, sys, time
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


# name, v2 query, v1 query, primary, moons expected, craft key (None: none at that date)
SYSTEM_CASES = [
    ("sys-jupiter-juno-2026-12-11", "date=2026-12-11&flight=juno&scope=system:Jupiter", "date=2026-12-11&system=Jupiter",
     "Jupiter", ["Io", "Europa", "Ganymede", "Callisto"], "juno"),
    ("sys-jupiter-voyager1-1979-03-05", "date=1979-03-05&flight=voyager_1&scope=system:Jupiter", "date=1979-03-05&system=Jupiter",
     "Jupiter", ["Io", "Europa", "Ganymede", "Callisto"], "voyager_1"),
    ("sys-saturn-cassini-2005-02-15", "date=2005-02-15&flight=cassini&scope=system:Saturn", "date=2005-02-15&system=Saturn",
     "Saturn", ["Enceladus", "Tethys", "Dione", "Rhea", "Titan", "Iapetus"], "cassini"),
    ("sys-mars-mro-2010-06-01", "date=2010-06-01&flight=mro&scope=system:Mars", "date=2010-06-01&system=Mars",
     "Mars", ["Phobos", "Deimos"], "mro"),
]


# Earth system (P3.1b): name, v2 query, craft, expected craft state label, zoom-out factor for the L-point check
EARTH_CASES = [
    ("sys-earth-aditya-2024-03-01", "date=2024-03-01&flight=aditya_l1&scope=system:Earth", "aditya_l1", "at L1", 4),
    ("sys-earth-roman-2026-12-11", "date=2026-12-11&flight=roman&scope=system:Earth", "roman", "at L2", 4),
    ("sys-earth-mom-2013-11-10", "date=2013-11-10&flight=mom_mangalyaan&scope=system:Earth", "mom_mangalyaan", "km up", 1),
    ("sys-earth-isee3-1983-03-25", "date=1983-03-25&flight=isee3&scope=system:Earth", "isee3", "thousand km", 1),
]


def earth_case(page, w, h, name, craft, where, zoom_out, check, shots):
    """Checks of one Earth-system case on a settled render-test page."""
    rt = page.evaluate("({parts: __RT__.partsLog.filter((r) => r.part !== 'planets'), need: __RT__.needLog, loaded: __RT__.loaded})")
    check(craft in rt["need"] and craft in rt["loaded"], f"onNeedData fired for {craft} and its path loaded")
    # PL1c: the Earth view loads its moon-fix chunk ('moons'); no sys/orbit parts.
    check(not [p for p in rt["parts"] if p.get("part") != "moons"], f"no sys/orbit parts for the Earth system ({rt['parts'][:3]})")
    drawn = page.evaluate("() => __RT__.view.renderedBodies.map((b) => b.flightKey || b.name)")
    check("Earth" in drawn and "Moon" in drawn, f"Earth and the Moon drawn ({drawn})")
    mp = page.evaluate("() => __RT__.bodyAt('Moon')")
    hits = page.evaluate("([x, y]) => __RT__.view.pick(x, y, {touch: false})", [mp["x"], mp["y"]])
    check(any(x["kind"] == "body" and x["key"] == "Moon" and x["distPx"] == 0 for x in hits)
          and [x for x in hits if x["kind"] == "body"][0]["key"] == "Moon", f"pick() at the Moon returns it ({hits[:3]})")
    paths = page.evaluate("(k) => __RT__.view.renderedPaths.filter((p) => p.flightKey === k).map((p) => p.segments.reduce((n, s) => n + s.length, 0))", craft)
    check(paths and paths[0] > 10, f"{craft}'s near-Earth path drawn ({paths} points)")
    if zoom_out > 1:
        page.evaluate("(f) => { __RT__.view.camera.state.sys.kmPerPx *= f; }", zoom_out)
        page.evaluate("__RT__.settle()")
        path = os.path.join(OUT, f"render-{name}-{w}x{h}-zoomout.png")
        page.screenshot(path=path); shots.append(path)
        lp = page.evaluate("() => __RT__.view.renderedBodies.filter((b) => b.lpoint).map((b) => ({k: b.name, x: b.sx, y: b.sy}))")
        check(sorted(x["k"] for x in lp) == ["Earth_L1", "Earth_L2"], f"Sun-Earth L1 and L2 drawn after zooming out x{zoom_out} ({lp})")
        for x in lp:
            hits = page.evaluate("([x, y]) => __RT__.view.pick(x, y, {touch: true})", [x["x"], x["y"]])
            check(any(hh["kind"] == "body" and hh["key"] == x["k"] for hh in hits), f"pick() at {x['k']} returns it ({hits[:3]})")
    cp = page.evaluate("(k) => __RT__.bodyAt(k)", craft)
    check(cp is not None, f"{craft} craft drawn at {cp}")
    if cp:
        hits = page.evaluate("([x, y]) => __RT__.view.pick(x, y, {touch: true})", [cp["x"], cp["y"]])
        check(hits and hits[0]["kind"] == "flight" and hits[0]["key"] == craft, f"pick() at the craft returns {craft} first ({hits[:2]})")
    # The craft's state, as the label shows it (L-point stays sit exactly on the point).
    st = page.evaluate("""(k) => {
      const v = __RT__.view, b = v.renderedBodies.find((o) => o.flightKey === k);
      const L = v.renderedBodies.filter((o) => o.lpoint);
      return { b: b && [b.sx, b.sy], L: L.map((o) => [o.name, o.sx, o.sy]) };
    }""", craft)
    if where.startswith("at L"):
        lk = "Earth_" + where[3:]
        lpt = [x for x in st["L"] if x[0] == lk]
        check(st["b"] and lpt and abs(st["b"][0] - lpt[0][1]) < 0.5 and abs(st["b"][1] - lpt[0][2]) < 0.5,
              f"{craft} sits on {lk} ({st})")
    # frameFlight fits the craft's near-Earth path; frameBody('Earth_L1') follows L1.
    f = page.evaluate("""async (k) => {
      const v = __RT__.view; v.camera.reset(); await __RT__.settle();
      v.camera.frameFlight(k); await __RT__.settle();
      const c = v.camera.state, m = __RT__.bodyAt(k);
      const out = { hold: c.hold, km: c.sys.kmPerPx, m };
      v.camera.frameBody('Earth_L1'); await __RT__.settle();
      out.l1 = v.renderedBodies.filter((o) => o.lpoint && o.name === 'Earth_L1').map((o) => [o.sx, o.sy])[0];
      out.cx = c.centerX(); out.cy = c.centerY();
      v.camera.reset(); await __RT__.settle();
      return out;
    }""", craft)
    m = f["m"]
    check(f["hold"] and (m is None or (0 <= m["x"] <= w and 0 <= m["y"] <= h)), f"frameFlight({craft}) in the Earth system ({f['km']:.0f} km/px, craft {m and (round(m['x']), round(m['y']))})")
    check(f["l1"] and abs(f["l1"][0] - f["cx"]) < 1 and abs(f["l1"][1] - f["cy"]) < 1, f"frameBody('Earth_L1') centres L1 ({f['l1']})")


# Earth departures (P3.1c): flight, expected model kind, expected site case,
# expected time case. Kinds: geo (ends where geocentric_orbit legs start),
# lpoint (arc to Sun-Earth L1/L2, held there to the leg's arrival), fix
# (arc through a near-Earth first fix), soi (arc to the path at the SOI),
# direct (one climb to a published injection, no parking orbit).
DEPARTURE_CASES = [
    ("aditya_l1", "geo", "assumed", "inferred"),
    ("mom_mangalyaan", "geo", "assumed", "inferred"),
    ("roman", "lpoint", "given", "inferred"),
    ("isee3", "lpoint", "given", "inferred"),
    ("psp", "fix", "assumed", "given"),
    ("juno", "soi", "assumed", "inferred"),
    ("mariner_4", "soi", "given", "given"),
    ("kepler", "fix", "given", "given"),
    ("genesis", "fix", "assumed", "inferred"),
    ("bepicolombo", "direct", "assumed", "given"),
]
# Screenshots of launches: name, v2 query (svkm = km per px).
DEPARTURE_SHOTS = [
    ("dep-psp-launch", "date=2018-08-12T13:40Z&flight=psp&scope=system:Earth&svkm=40"),
    ("dep-bepicolombo-launch", "date=2018-10-20T02:12Z&flight=bepicolombo&scope=system:Earth&svkm=60"),
    ("dep-roman-launch", "date=2026-08-30T16:40Z&flight=roman&scope=system:Earth&svkm=40"),
    ("dep-roman-to-l2", "date=2026-09-25&flight=roman&scope=system:Earth&svkm=3000"),
    ("dep-mariner4-parking", "date=1964-11-28T14:40Z&flight=mariner_4&scope=system:Earth&svkm=30"),
    ("dep-mom-ascent", "date=2013-11-05T13:42Z&flight=mom_mangalyaan&scope=system:Earth&svkm=10"),
    ("dep-genesis-fix", "date=2001-08-20&flight=genesis&scope=system:Earth&svkm=2500"),
]
# What the Earth view strokes bright in a craft's colour (phone size; the
# selected flight's faint whole path is on layers of its own): name, v2 query,
# flight, calculated. Calculated: every stroke dashed. Tracked: solid but the
# climb. Either way the line runs unbroken from the pad to the craft.
LINE_CASES = [
    ("line-hayabusa-climbed", "date=2003-05-09T05:00Z&flight=hayabusa&scope=system:Earth&svkm=60", "hayabusa", True),
    ("line-hayabusa-out", "date=2003-05-11&flight=hayabusa&scope=system:Earth&svkm=3000", "hayabusa", True),
    ("line-mariner4-out", "date=1964-11-29&flight=mariner_4&scope=system:Earth&svkm=3000", "mariner_4", True),
    ("line-juno-out", "date=2011-08-07&flight=juno&scope=system:Earth&svkm=3000", "juno", False),
]
# The craft's own place in the Earth view's line: name, v2 query, flight. It is
# drawn to the samples either side of it and to nothing else: a run that stops
# at a break in the path, however near in time, isn't joined to it (that drew a
# second line out of Earth for New Horizons). `flight=` in the query selects it.
CRAFT_LINE_CASES = [
    ("craft-nh-climb", "date=2006-01-19T19:37Z&flight=new_horizons&scope=system:Earth&svkm=60", "new_horizons"),
    ("craft-nh-unselected", "date=2006-01-19T19:37Z&scope=system:Earth&svkm=60", "new_horizons"),
    ("craft-voyager2-out", "date=1977-08-20T16:00Z&flight=voyager_2&scope=system:Earth&svkm=600", "voyager_2"),
    ("craft-voyager2-unselected", "date=1977-08-20T16:00Z&scope=system:Earth&svkm=600", "voyager_2"),
    ("craft-mom-orbit", "date=2013-11-07T12:00Z&flight=mom_mangalyaan&scope=system:Earth&svkm=250", "mom_mangalyaan"),
    ("craft-mom-unselected", "date=2013-11-07T12:00Z&scope=system:Earth&svkm=250", "mom_mangalyaan"),
]
# Where the drawn line goes straight from the craft: how many places, and the
# farthest of them on screen, px.
CRAFT_LINE_JS = """(k) => {
  const m = __RT__.bodyAt(k), d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const to = [];
  for (const s of (__RT__.view.renderedPaths.find((p) => p.flightKey === k) || { segments: [] }).segments) {
    s.forEach((p, i) => {
      if (d(p, [m.x, m.y]) > 0.01) return;
      for (const q of [s[i - 1], s[i + 1]]) if (q && d(q, p) > 0.01 && !to.some((o) => d(o, q) < 0.01)) to.push(q);
    });
  }
  return { sides: to.length, far: Math.max(0, ...to.map((q) => d(q, [m.x, m.y]))) };
}"""
LINE_JS = """async (k) => {
  const P = CanvasRenderingContext2D.prototype, stroke = P.stroke, seen = [];
  const hex = __RT__.engine.flightColor(k).toLowerCase();
  const rgb = 'rgba(' + [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(', ') + ',';
  P.stroke = function (...a) {
    const c = String(this.strokeStyle);
    if (this.canvas.id === 'scene' && (c === hex || c.startsWith(rgb))) seen.push(this.getLineDash().join(' '));
    return stroke.apply(this, a);
  };
  await __RT__.settle();
  P.stroke = stroke;
  const segs = (__RT__.view.renderedPaths.find((p) => p.flightKey === k) || { segments: [] }).segments;
  const m = __RT__.bodyAt(k), near = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) < 1;
  // Segments joined end to end, from the climb (the first).
  const reached = new Set(segs.length ? [0] : []);
  for (let grew = true; grew;) {
    grew = false;
    segs.forEach((s, i) => {
      if (reached.has(i)) return;
      for (const j of reached) {
        if ([s[0], s[s.length - 1]].some((a) => [segs[j][0], segs[j][segs[j].length - 1]].some((b) => near(a, b)))) { reached.add(i); grew = true; return; }
      }
    });
  }
  const atCraft = segs.some((s, i) => reached.has(i) && s.some((a) => near(a, [m.x, m.y])));
  const solid = [...reached].filter((i) => !segs[i].estimate).length;
  return { dashes: [...new Set(seen)], reached: reached.size, atCraft, solid };
}"""
DEPARTURE_JS = """async (cases) => {
  const E = __RT__.engine, S = await import('../src/render/system.js');
  const table = await (await fetch('../../data/catalog/launch_sites.json')).json();
  const all = E.listFlights();
  await Promise.all(all.map((k) => __RT__.loader.loadPath(k).catch(() => null)));
  // PL1b: every flight's departure at its own launch date, where the app's
  // Earth view has that date's planet chunk: load them all.
  const pf = E.planetFixesInfo().chunks.declared;
  if (pf.length) await __RT__.loader.loadPlanetFixes(pf);
  const RE = E.PLANET_META.Earth.radiusKm;
  const ex = (k, t) => { const p = E.flightPositionAt(k, t), e = E.getBodyPositionAtDays('Earth', t);
    return p && e ? [0, 1, 2].map((j) => (p[j] - e[j]) * E.AU_KM) : null; };
  const d3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const counts = {}, kinds = {}, none = [], errors = [], per = {};
  for (const k of all) {
    let m = null;
    try { m = E.getDepartureModel(k, { table }); } catch (err) { errors.push(k + ': ' + err); continue; }
    if (!m) { none.push(k); continue; }
    counts[m.siteCase + '/' + m.timeCase] = (counts[m.siteCase + '/' + m.timeCase] || 0) + 1;
    kinds[m.kind] = (kinds[m.kind] || 0) + 1;
    const sm = m.samples(), pts = sm.ascent.concat(sm.flight).filter(Boolean);
    const r0 = Math.hypot(...sm.ascent[0].slice(1));
    const ll = E.earthLatLon(sm.ascent[0].slice(1), m.tL);
    let minR = Infinity; pts.forEach((p) => { minR = Math.min(minR, Math.hypot(p[1], p[2], p[3])); });
    // densely too, between samples
    for (let j = 0; j <= 2000; j++) { const p = m.posKm(m.tL + (j / 2000) * (m.tEnd - m.tL)); if (p) minR = Math.min(minR, Math.hypot(...p)); }
    const end = m.posKm(m.tEnd), x = ex(k, m.tEnd);
    const jumpEnd = m.kind === 'geo' ? d3(end, E.computeGeocentricOffsetKm(E.geocentricLegElements(E.getRaw(k).legs[0], RE), m.tEnd, E.PLANET_META.Earth.gmKm3S2 * 86400 * 86400)) : (x ? d3(end, x) : null);
    // largest step between consecutive samples (continuity of what's drawn)
    // the drawn polyline follows the model: each chord's midpoint vs the
    // model at the mid time, relative to the radius there
    let maxStep = 0; for (let i = 1; i < sm.flight.length; i++) if (sm.flight[i] && sm.flight[i - 1]) {
      const a = sm.flight[i - 1], b = sm.flight[i], mid = m.posKm((a[0] + b[0]) / 2);
      maxStep = Math.max(maxStep, d3(mid, [0, 1, 2].map((j) => (a[j + 1] + b[j + 1]) / 2)) / Math.hypot(...mid));
    }
    const ascJoin = sm.flight.length ? d3(sm.ascent[sm.ascent.length - 1].slice(1), sm.flight[0].slice(1)) : 0;
    const r = { kind: m.kind, siteCase: m.siteCase, timeCase: m.timeCase, site: m.site.name, r0, lat: ll.lat, lon: ll.lon,
      siteLat: m.site.lat, siteLon: m.site.lon, minR, jumpEnd, ascJoin, maxStep,
      fixMiss: m.fix ? d3(m.posKm(m.fix.t), m.fix.km) : null, fixR: m.fix ? Math.hypot(...m.fix.km) : null,
      launch: E.dateFromDaysSinceJ2000(m.tL).toISOString(), notes: m.notes };
    if (cases.includes(k)) per[k] = r;
    if (minR < RE - 0.5) errors.push(k + ' dips inside Earth: ' + minR.toFixed(1) + ' km');
    if (Math.abs(r0 - RE) > 0.5) errors.push(k + ' starts at r=' + r0.toFixed(1));
    if (jumpEnd !== null && jumpEnd > 1) errors.push(k + ' jumps ' + jumpEnd.toFixed(1) + ' km at the hand-off');
    if (r.fixMiss !== null && r.fixMiss > 1) errors.push(k + ' misses its first fix by ' + r.fixMiss.toFixed(1) + ' km');
  }
  // The Earth view's own path and craft use the model.
  S.setLaunchSites(table);
  const view = {};
  for (const k of cases) {
    const m = S.departureOf(k), ep = S.earthPath(k);
    const c = S.earthCraftKm(k, m.tL + 0.3 * (m.tEnd - m.tL)), mp = m.posKm(m.tL + 0.3 * (m.tEnd - m.tL));
    view[k] = { ascent: ep.ascent ? ep.ascent.length : 0, first: !!ep.pts[0] && ep.pts[0][0] - m.tI > -1e-9 && ep.pts[0][0] - m.tI < (m.kind === 'geo' ? 1 / 24 : 1e-9), craftMiss: d3(c, mp) };
  }
  // Every departure's line in the Earth view: it runs on into the flight's own
  // path, and it is marked calculated exactly where the Solar System view
  // dashes (an `estimate` leg or flight) or the departure itself is calculated.
  const breaks = [], marks = [];
  let calcFlights = 0;
  for (const k of all) {
    const m = S.departureOf(k);
    if (!m) continue;
    const raw = E.getRaw(k), multi = E.isMultiLeg(raw), ep = S.earthPath(k).pts, end = m.posKm(m.tEnd);
    const bs = multi ? E.getLegBoundaries(k).filter((b) => b.type === 'lambert' || b.type === 'geocentric_orbit') : [];
    const goesOn = multi ? bs.some((b) => b.dDays <= m.tEnd && b.aDays > m.tEnd + 1e-3) : E.getFlightDates(k).arrivalDays > m.tEnd + 1e-3;
    const j = ep.findIndex((p) => p && Math.abs(p[0] - m.tEnd) < 1e-9 && d3(p.slice(1), end) < 1);
    // (past 1.5 x EARTH_NEAR_KM the view keeps no points to run on to)
    if (goesOn && Math.hypot(...end) <= 1.5 * S.EARTH_NEAR_KM && !(j >= 0 && ep[j + 1])) breaks.push(k);
    const inLeg = (t) => multi ? E.getLegBoundaries(k).some((b) => raw.legs[b.index].estimate && t >= b.dDays && t <= b.aDays) : !!raw.estimate;
    let n = 0, wrong = 0;
    for (let i = 1; i < ep.length; i++) {
      const p = ep[i - 1], q = ep[i];
      if (!p || !q) continue;
      const t = (p[0] + q[0]) / 2;
      const want = inLeg(t) || (!!m.calculated && t >= m.tL && t <= m.tEnd);
      if (want) n++;
      // (a departure that starts before its calculated first leg counts with it)
      if (!!q.calc !== want && !(q.calc && inLeg(m.tEnd) && t < m.tEnd)) wrong++;
    }
    if (n) calcFlights++;
    if (wrong) marks.push(k + ' ' + wrong);
  }
  S.setLaunchSites(null);
  return { counts, kinds, none, errors, per, view, breaks, marks, calcFlights, total: all.length };
}"""


def departure_checks(page, check):
    """P3.1c: physical Earth departures, every flight plus the named cases."""
    d = page.evaluate(DEPARTURE_JS, [c[0] for c in DEPARTURE_CASES])
    print(f"  departure cases over {d['total']} flights: {d['counts']}; kinds {d['kinds']}; none {d['none']}")
    check(not d["errors"], f"every departure starts on the surface, stays above it, meets its hand-off and fix ({d['errors'][:4]})")
    check(sum(d["counts"].values()) + len(d["none"]) == d["total"], "every flight counted once")
    check(not d["breaks"], f"the Earth view's line runs from every departure into the flight's path (breaks: {d['breaks'][:6]}, {len(d['breaks'])})")
    check(d["calcFlights"] > 20 and not d["marks"], f"the Earth view marks calculated stretches as the Solar System view does ({d['calcFlights']} flights have some; wrong: {d['marks'][:6]})")
    for key, kind, site_case, time_case in DEPARTURE_CASES:
        r = d["per"].get(key)
        if not check(r is not None, f"{key} has a departure model"):
            continue
        check(r["kind"] == kind and r["siteCase"] == site_case and r["timeCase"] == time_case,
              f"{key}: {r['kind']} {r['siteCase']}/{r['timeCase']} (expected {kind} {site_case}/{time_case}); launch {r['launch']} from {r['site']}")
        dlon = (r["lon"] - r["siteLon"] + 540) % 360 - 180
        check(abs(r["r0"] - 6371) < 0.5 and abs(r["lat"] - r["siteLat"]) < 0.01 and abs(dlon) < 0.01,
              f"{key} starts on the surface at the site (r {r['r0']:.2f} km, lat {r['lat']:.4f}/{r['siteLat']}, lon {r['lon']:.4f}/{r['siteLon']})")
        check(r["minR"] >= 6371 - 0.5, f"{key} never inside Earth (min r {r['minR']:.1f} km)")
        check(r["ascJoin"] < 0.01 and r["maxStep"] < 0.01, f"{key} continuous: ascent joins the coast ({r['ascJoin']:.4f} km); drawn line within {r['maxStep']:.4f} r of the model")
        if r["jumpEnd"] is not None:
            check(r["jumpEnd"] < 1, f"{key} continuous at the hand-off ({r['jumpEnd']:.4f} km)")
        if kind in ("fix", "direct"):
            check(r["fixMiss"] is not None and r["fixMiss"] < 1, f"{key} passes through its first near-Earth fix ({r['fixMiss']} km off, fix at {r['fixR']:.0f} km)")
        v = d["view"][key]
        check(v["ascent"] > 2 and v["first"] and v["craftMiss"] < 1e-6, f"{key}: the Earth view draws the dashed ascent and the model's path, and the craft follows it ({v})")


# Engine velocity (P4a): getCraftVelocity / getCraftState vs a +-60 s
# central difference of flightPositionAt, 41 dates per flight across its
# active span (3000 days past launch if open-ended), first with planet
# stays as placeholders, then with every flight's planet-centred legs
# loaded. Held positions: a fixedPos waypoint must give 0; a Lagrange
# point (cached once per day for position) is compared with the exact point.
VELOCITY_JS = """async (pass) => {
  const E = __RT__.engine, L = __RT__.loader, all = E.listFlights();
  await Promise.all(all.map((k) => L.loadPath(k).catch(() => null)));
  if (pass === 'sys') {
    const reqs = [];
    for (const k of all) for (const b of (E.isMultiLeg(E.getRaw(k)) ? E.getLegBoundaries(k) : []))
      if (b.type === 'planet_stay') reqs.push(L.loadSystem(k, b.primary).catch(() => null));
    await Promise.all(reqs);
  }
  const h = 60 / 86400, types = {}, bad = [];
  let n = 0, nulls = 0, stateMiss = 0;
  for (const k of all) {
    const raw = E.getRaw(k), multi = E.isMultiLeg(raw);
    const bs = multi ? E.getLegBoundaries(k) : [];
    const [a, b] = E.flightActiveSpan(k), hi = Number.isFinite(b) ? b : a + 3000;
    for (let i = 0; i <= 40; i++) {
      const t = a + (hi - a) * (i + 0.37) / 41.3;
      if (bs.some((x) => Math.abs(x.dDays - t) < 2 * h || Math.abs(x.aDays - t) < 2 * h)) continue;
      const st = E.getCraftState(k, t), v0 = E.getCraftVelocity(k, t);
      const p1 = E.flightPositionAt(k, t - h), p2 = E.flightPositionAt(k, t + h);
      if (!st || !p1 || !p2) { nulls++; continue; }
      const p0 = E.flightPositionAt(k, t);
      if (st.pos.some((x, j) => x !== p0[j]) || st.vel.au.some((x, j) => x !== v0.au[j])) stateMiss++;
      const bb = bs.find((x) => t >= x.dDays && t <= x.aDays && x.type !== 'gravity_assist');
      let typ = multi ? (bb ? bb.type : 'between legs') : 'single leg';
      let fd = [0, 1, 2].map((j) => (p2[j] - p1[j]) / (2 * h));
      const v = st.vel.au;
      if (Math.hypot(...fd) === 0) {
        if (Math.hypot(...v) === 0) { typ += ' (fixed point)'; fd = v; }
        else {
          const which = ['L1', 'L2'].find((l) => { const c = E.getBodyPositionAtDays('Earth_' + l, t); return Math.hypot(c[0] - st.pos[0], c[1] - st.pos[1], c[2] - st.pos[2]) < 1e-12; });
          const Lx = (tt) => E.getLagrangePositions(E.computeStateVector(E.PLANET_ELEMENTS.Earth, tt).pos, E.PLANET_META.Earth.hillRadiusAU)[which];
          const a1 = Lx(t - h), a2 = Lx(t + h);
          fd = [0, 1, 2].map((j) => (a2[j] - a1[j]) / (2 * h)); typ += ' (Lagrange point)';
        }
      }
      const vm = Math.hypot(...v), err = vm ? Math.hypot(fd[0] - v[0], fd[1] - v[1], fd[2] - v[2]) / vm : 0;
      const kmsOk = Math.abs(st.vel.speedKms - vm * E.AU_KM / 86400) < 1e-9 * Math.max(1, st.vel.speedKms);
      const T = (types[typ] = types[typ] || { n: 0, max: 0 }); T.n++; T.max = Math.max(T.max, err);
      n++;
      if (!(err <= 1e-6) || !kmsOk) bad.push(k + ' ' + typ + ' t=' + t.toFixed(2) + ' err ' + err.toExponential(2) + (kmsOk ? '' : ' km/s mismatch'));
    }
  }
  return { n, nulls, stateMiss, types, bad: bad.slice(0, 10), nbad: bad.length };
}"""


# Planet fixes (PL1): Saturn against JPL Horizons at four flyby dates
# (Voyager 1 and 2, Cassini's arrival and Grand Finale), body centre 699,
# Sun-centred ecliptic J2000, TIME_TYPE=UT, fetched 2026-12-12. With the
# fixes the position must be within the planet bound (1,000 km); planetVelocityAtDays must match a +-60 s difference of
# the position to 1e-6 and Horizons' velocity to 1e-4.
SATURN_HZ = [
    (2444556.490277778, [-9.500990876075774, -0.3649656801095077, 0.3838457427726181], [-8.547414931046677e-05, -0.005593832358081067, 0.0001013142272999414]),
    (2444842.641666667, [-9.392286807074742, -1.952917706798374, 0.4072499682585586], [0.0008400626319245302, -0.005480734170148755, 6.259540078589986e-05]),
    (2453187.616666667, [-2.567646209532655, 8.669996832007287, -0.04871406561621683], [-0.005649460450207163, -0.001601449314200271, 0.0002523115405859505]),
    (2458011.938888889, [-0.5213563397883566, -10.0465801427451, 0.1953727574130149], [0.005269858226788882, -0.000312188518273028, -0.0002039862867264914]),
]
PLANET_FIX_JS = """(cases) => {
  const E = __RT__.engine, info = E.planetFixesInfo(), h = 60 / 86400, out = [];
  for (const [jd, hp, hv] of cases) {
    const t = jd - 2451545.0, s = E.computeStateVector(E.PLANET_ELEMENTS.Saturn, t);
    const a = E.computeStateVector(E.PLANET_ELEMENTS.Saturn, t - h).pos, b = E.computeStateVector(E.PLANET_ELEMENTS.Saturn, t + h).pos;
    const fd = [0, 1, 2].map((j) => (b[j] - a[j]) / (2 * h)), v = E.planetVelocityAtDays('Saturn', t);
    const d = [0, 1, 2].map((j) => (s.pos[j] - hp[j]) * E.AU_KM), sp = Math.hypot(...hv);
    const along = (d[0] * hv[0] + d[1] * hv[1] + d[2] * hv[2]) / sp;
    out.push({ t, km: Math.hypot(...d), rel: Math.hypot(...d) / (Math.hypot(...hp) * E.AU_KM),
               timingS: along / (sp * E.AU_KM / 86400),
               fdRel: Math.hypot(fd[0] - v[0], fd[1] - v[1], fd[2] - v[2]) / Math.hypot(...v),
               stateVelRel: Math.hypot(s.vel[0] - v[0], s.vel[1] - v[1], s.vel[2] - v[2]) / Math.hypot(...v),
               hzVelRel: Math.hypot(v[0] - hv[0], v[1] - hv[1], v[2] - hv[2]) / sp });
  }
  return { enabled: info.enabled, saturn: info.bodies.Saturn || null, out };
}"""


# Chunked planet fixes (lazy, by decade) against the whole file: for each
# chunk alone, then all chunks, every planet's position at the chunk's
# edges (and just inside them) must equal the single-file engine's to
# 1e-9 AU (velocity 1e-9 AU/day); a date no loaded chunk covers must be
# the analytic model exactly.
CHUNK_EQ_JS = """async () => {
  const E = await import('/engine/index.js');
  const man = await (await fetch('/v2/data/manifest.json')).json();
  const index = await (await fetch('/v2/data/' + man.index)).json();
  const table = index.planets.chunks;
  const chunks = await Promise.all(table.map(async (c) => (await (await fetch('/v2/data/' + c.file)).json())));
  const whole = await (await fetch('/data/bodies/planet_fixes.json')).json();
  const names = E.PLANET_FIX_BODIES;
  const st = (n, t) => n === 'Pluto' ? E.computeSmallBodyState(E.SMALL_BODIES.pluto.elements, t) : E.computeStateVector(E.PLANET_ELEMENTS[n], t);
  const an = (n, t) => n === 'Pluto' ? E.computeSmallBodyStateAnalytic(E.SMALL_BODIES.pluto.elements, t) : E.computeStateVectorAnalytic(E.PLANET_ELEMENTS[n], t);
  const datesOf = (c) => { const d = []; const lo = c.from, hi = c.to;
    if (lo != null) d.push(lo, lo + 1e-3, lo + 0.5, lo + 40); if (hi != null) d.push(hi - 1e-3, hi - 0.5, hi - 40);
    if (lo == null) d.push(hi - 4000, -20000); if (hi == null) d.push(lo + 4000, 16000); return d; };
  const ref = {};
  E.setPlanetFixes(whole);
  for (const c of table) for (const t of datesOf(c)) for (const n of names) ref[n + '|' + t] = st(n, t);
  let worstP = 0, worstV = 0, n = 0, analyticOff = 0;
  const cmp = (c) => { for (const t of datesOf(c)) for (const nm of names) { const a = st(nm, t), b = ref[nm + '|' + t]; n++;
    worstP = Math.max(worstP, Math.hypot(a.pos[0] - b.pos[0], a.pos[1] - b.pos[1], a.pos[2] - b.pos[2]));
    worstV = Math.max(worstV, Math.hypot(a.vel[0] - b.vel[0], a.vel[1] - b.vel[1], a.vel[2] - b.vel[2])); } };
  for (let k = 0; k < table.length; k++) {
    E.declarePlanetFixChunks(table); E.addPlanetFixChunk(chunks[k]); cmp(table[k]);
    // a date in another chunk: analytic, exactly
    const other = table[(k + 2) % table.length], t = other.from != null ? other.from + 100 : other.to - 100;
    for (const nm of names) { const a = st(nm, t), b = an(nm, t); analyticOff = Math.max(analyticOff, Math.hypot(a.pos[0] - b.pos[0], a.pos[1] - b.pos[1], a.pos[2] - b.pos[2])); }
  }
  E.declarePlanetFixChunks(table); for (const c of chunks) E.addPlanetFixChunk(c);
  for (const c of table) cmp(c);
  E.setPlanetFixes(null);
  return { chunks: table.length, n, worstP, worstV, analyticOff };
}"""


def planet_fix_checks(page, check):
    # a loaded flight with coasts brings the chunks they are flown on (index coastPlanets: Hayabusa's reach 2010)
    rt = page.evaluate("""async () => {
      const E = window.__RT__.engine, get = async (f) => (await fetch('/v2/data/' + f)).json();
      const index = await get((await get('manifest.json')).index);
      return { asked: window.__RT__.partsLog.filter((r) => r.part === 'planets').map((r) => r.years),
               coasts: index.order.filter((k) => index.flights[k].coastPlanets && E.getRaw(k) && !E.pathPending(E.getRaw(k))).flatMap((k) => index.flights[k].coastPlanets),
               info: E.planetFixesInfo().chunks }; }""")
    want = sorted({"2000", *rt["coasts"]})
    check(sorted(rt["info"]["loaded"]) == want and rt["asked"] == [["2000"]],
          f"the view asked for only the planet chunk covering its date ±365 d, and only its flights' coasts brought others (2004-07-01: asked {rt['asked']}, loaded {rt['info']['loaded']}, wanted {want}, of {len(rt['info']['declared'])})")
    # The Horizons dates below fall in other decades: load them like the app would.
    page.evaluate("async () => { await window.__RT__.loader.loadPlanetFixes(['1980', '2010']); }")
    d = page.evaluate(PLANET_FIX_JS, SATURN_HZ)
    if not check(d["enabled"] and d["saturn"], f"planet fixes loaded by the loader ({d['saturn']})"):
        return
    for r in d["out"]:
        # Planets: position bound only (user, 2026-12-13: the 60 s timing bound is dropped for planets).
        check(r["km"] <= 1000,
              f"Saturn at JD {r['t'] + 2451545.0:.2f} within the planet position bound of Horizons ({r['km']:,.0f} km, {r['rel']:.1e} r, {r['timingS']:.1f} s)")
        check(r["fdRel"] <= 1e-6 and r["stateVelRel"] <= 1e-6 and r["hzVelRel"] <= 1e-4,
              f"Saturn velocity consistent: vs +-60 s difference {r['fdRel']:.1e}, computeStateVector vel {r['stateVelRel']:.1e}, vs Horizons {r['hzVelRel']:.1e}")


PATHCACHE_JS = r"""async () => {
  const C = await import('/v2/src/render/pathcache.js');
  const out = {};
  // a sliding grid after a random walk (forward, back, jumps, new key) equals a fresh build
  let calls = 0;
  const f = (s) => { calls++; return [Math.sin(s), Math.cos(3 * s), s]; };
  const g = C.slidingGrid();
  let seed = 7, bad = 0, total = 0, steps = 0;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  let t = 100, key = 'a';
  for (let i = 0; i < 2000; i++) {
    const r = rnd();
    t += r < 0.85 ? 0.03 : r < 0.93 ? -0.05 : r < 0.98 ? (rnd() - 0.5) * 40 : 0;
    if (r >= 0.98) key = key === 'a' ? 'b' : 'a';
    const step = key === 'a' ? 0.1 : 0.07, w = 12;
    const got = g(key, step, t, t + w, f).map((p) => p.join());
    const want = [];
    for (let k = Math.ceil(t / step); k <= Math.floor((t + w) / step); k++) want.push(f(k * step).join());
    total++; if (got.join('|') !== want.join('|')) bad++;
    steps++;
  }
  out.walkBad = bad; out.walkTotal = total;
  // forward-only sliding computes only the new samples
  const g2 = C.slidingGrid(); calls = 0;
  g2('k', 0.125, 0, 12, f); const first = calls; calls = 0;   // exact binary steps
  for (let i = 1; i <= 100; i++) g2('k', 0.125, i * 0.0625, 12 + i * 0.0625, f);
  out.firstBuild = first; out.slideCalls = calls;            // 97, then 6.25 / 0.125 = 50
  // a slice is the samples strictly inside plus the exact ends
  const s = { t: [0, 1, 2, 3, 4, 5], p: [[0], [1], [2], [3], [4], [5]] };
  const sl = (a, b) => C.sliceSamples(s, a, b, (x) => ['@' + x]).map((q) => q[0]).join();
  out.slices = [sl(0, 5), sl(1.5, 3.5), sl(2, 3), sl(4.2, 4.8)];
  // samples are kept per owner and kind
  const o = {}; let built = 0;
  C.legSamples(o, 'x', () => (built++, { t: [], p: [] })); C.legSamples(o, 'x', () => (built++, { t: [], p: [] }));
  C.legSamples(o, 'y', () => (built++, { t: [], p: [] }));
  out.built = built;
  return out;
}"""


def pathcache_checks(page, check):
    d = page.evaluate(PATHCACHE_JS)
    check(d["walkBad"] == 0, f"pathcache: a sliding grid after a random walk (forward, back, jumps, key changes) equals a fresh build "
          f"({d['walkTotal'] - d['walkBad']}/{d['walkTotal']} frames)")
    check(d["firstBuild"] == 97 and d["slideCalls"] == 50,
          f"pathcache: sliding forward computes only the new samples (build {d['firstBuild']}, then {d['slideCalls']} for 6.25 units at 0.125)")
    check(d["slices"] == ["@0,1,2,3,4,@5", "@1.5,2,3,@3.5", "@2,@3", "@4.2,@4.8"],
          f"pathcache: a slice is the samples inside plus exact ends ({d['slices']})")
    check(d["built"] == 2, f"pathcache: leg samples built once per owner and kind ({d['built']} builds for 2 kinds)")


# The selected craft's orbits in three strengths (render/pathcache.js).
ORBITS_JS = r"""async () => {
  const C = await import('/v2/src/render/pathcache.js');
  // turns of an ellipse (a = 1, e) starting at periapsis, as samples
  const path = (turns, e, from = 0) => {
    const out = [];
    for (let i = 0; i <= turns * 360; i += 3) {
      const nu = (i + from) * Math.PI / 180, r = (1 - e * e) / (1 + e * Math.cos(nu));
      out.push([i / 360, r * Math.cos(nu), r * Math.sin(nu), 0]);
    }
    return out;
  };
  const round = (a) => a.map((x) => Math.round(x * 10) / 10);
  return {
    ellipse: round(C.orbitStarts(path(3.6, 0.3))),        // at each apoapsis
    circle: round(C.orbitStarts(path(2.8, 0))),           // no apoapsis: each full turn
    transfer: C.orbitStarts(path(0.55, 0.3)),             // just past apoapsis: one orbit
    away: C.orbitStarts(path(0.3, 1.5)),                  // leaving: one orbit
    broken: C.orbitStarts([...path(0.3, 0), null, ...path(0.3, 0).map((p) => [p[0] + 5, ...p.slice(1)])], { breakDays: 1 }),
    seam: C.orbitStarts([...path(0.3, 0), null, ...path(0.3, 0).map((p) => [p[0] + 5, ...p.slice(1)])], { breakDays: 30 }),
    before: C.orbitWindows([1, 2, 3], 0), mid: C.orbitWindows([1, 2, 3], 2.5), after: C.orbitWindows([1, 2, 3], 9),
    only: C.orbitWindows([1, 2, 3], 2.5, true),
  };
}"""

# name, query, "Current orbit only", the strengths drawn (0 current, 1 previous, 2 older or later)
ORBIT_CASES = [
    ("Parker among its orbits", "date=2023-05-01&flight=psp", False, {0, 1, 2}),
    ("Parker before launch: the first orbit", "date=2018-01-01&flight=psp", False, {0, 2}),
    ("Parker, current orbit only", "date=2023-05-01&flight=psp", True, {0}),
    ("Parker before launch, current orbit only", "date=2018-01-01&flight=psp", True, {0}),
    ("Voyager 1 on its way out: one orbit", "date=1990-06-01&flight=voyager_1", False, {0}),
    ("Voyager 1 on its way out, current orbit only", "date=1990-06-01&flight=voyager_1", True, {0}),
    ("Juno at Jupiter, Sun view", "date=2019-06-01&flight=juno", False, {0, 1}),
    ("Dawn at Vesta, current orbit only", "date=2011-09-01&flight=dawn", True, {0}),
    ("Juno at Jupiter: no older orbits", "date=2019-06-01&flight=juno&scope=system:Jupiter", False, {0, 1}),
    ("Juno at Jupiter, current orbit only", "date=2019-06-01&flight=juno&scope=system:Jupiter", True, {0}),
    ("Cassini before arrival: no later orbits", "date=2003-01-01&flight=cassini&scope=system:Saturn", False, {0}),
    ("Cassini after its end: no older orbits", "date=2020-01-01&flight=cassini&scope=system:Saturn", False, {0, 1}),
    ("Mangalyaan raising its orbit: no older or later ones", "date=2013-11-20&flight=mom_mangalyaan&scope=system:Earth", False, {0, 1}),
    ("MRO at Mars: its ring", "date=2010-06-01&flight=mro&scope=system:Mars", False, {0}),
    ("Juno at its Earth flyby: one visit, the departure before it", "date=2013-10-09&flight=juno&scope=system:Earth", False, {0, 1}),
    ("Lucy two weeks before an Earth flyby: the approach and the visit before", "date=2030-12-13&flight=lucy&scope=system:Earth", False, {0, 1}),
    ("Juno at its Earth flyby, current orbit only", "date=2013-10-09&flight=juno&scope=system:Earth", True, {0}),
]


def orbit_checks(b, base, check):
    page = b.new_page(viewport={"width": 412, "height": 915}, device_scale_factor=1)
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(f"{base}/v2/dev/render-test.html?date=2023-05-01")
    page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
    d = page.evaluate(ORBITS_JS)
    check(d["ellipse"] == [0.5, 1.5, 2.5] and d["circle"] == [1, 2] and d["transfer"] == [] and d["away"] == [] and d["broken"] == [4] and d["seam"] == [],
          f"orbits start at apoapsis, or each turn without one; a transfer or an escape is one ({d['ellipse']}, {d['circle']}, {d['transfer']}, {d['away']}, {d['broken']}, {d['seam']})")
    levels = {k: [w[2] for w in d[k]] for k in ("before", "mid", "after", "only")}
    check(levels == {"before": [2, 0], "mid": [2, 2, 1, 0], "after": [2, 1, 0], "only": [0]},
          f"orbit strengths before, during and after, faintest first ({levels})")
    for name, query, only, want in ORBIT_CASES:
        key = query.split("flight=")[1].split("&")[0]
        page.goto(f"{base}/v2/dev/render-test.html?{query}")
        page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
        if only:
            page.evaluate("__RT__.state.set({ display: 'custom', displayOpts: { orbits: true, labels: true, currentOrbitOnly: true } })")
        page.evaluate("window.__RT__.settle()")
        page.wait_for_timeout(300); page.evaluate("window.__RT__.settle()")
        got = page.evaluate("""(key) => {
          const segs = __RT__.view.renderedPaths.filter((p) => p.flightKey === key).flatMap((p) => p.segments);
          return [...new Set(segs.filter((s) => s.length > 1).map((s) => s.level))];
        }""", key)
        check(set(got) == want, f"{name}: strengths {sorted(want)} drawn (got {got})")
    # A stay at a body between two stretches of flight is drawn along the body's orbit, joined to the path at both ends.
    for key, body, date in (("dawn", "vesta", "2013-06-01"), ("hayabusa", "itokawa", "2007-08-01"), ("hayabusa2", "ryugu", "2020-03-01"), ("osiris_rex", "bennu", "2022-01-01")):
        page.goto(f"{base}/v2/dev/render-test.html?flight={key}&date={date}")
        page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
        page.evaluate("window.__RT__.settle()")
        page.wait_for_timeout(300); page.evaluate("window.__RT__.settle()")
        got = page.evaluate("""(key) => {
          const segs = __RT__.view.renderedPaths.filter((p) => p.flightKey === key).flatMap((p) => p.segments).filter((s) => s && s.length > 1);
          const stays = segs.filter((s) => s.stay), path = segs.filter((s) => !s.stay).flatMap((s) => [s[0], s[s.length - 1]]);
          const gap = (p) => Math.min(...path.map((q) => Math.hypot(p[0] - q[0], p[1] - q[1])));
          return { bodies: [...new Set(stays.map((s) => s.stay))], own: stays.every((s) => s.color !== __RT__.engine.flightColor(key)),
                   gap: stays.length ? Math.max(gap(stays[0][0]), gap(stays[stays.length - 1].slice(-1)[0])) : null };
        }""", key)
        check(got["bodies"] == [body] and got["own"] and got["gap"] is not None and got["gap"] < 1.5, f"{key}: its stay at {body} is drawn in the body's color and leaves no gap ({got})")
    check(not errs, f"no page errors ({errs[:3]})")
    page.close()


def velocity_checks(page, check, pass_name):
    d = page.evaluate(VELOCITY_JS, pass_name)
    summary = ", ".join(f"{k} {v['n']} (max {v['max']:.1e})" for k, v in sorted(d["types"].items()))
    check(d["n"] > 3000 and d["nbad"] == 0,
          f"getCraftVelocity matches a +-60 s difference of the position to 1e-6 ({pass_name}): {d['n']} samples, {d['nbad']} off {d['bad'][:3]}; {summary}")
    check(d["stateMiss"] == 0, f"getCraftState = flightPositionAt + getCraftVelocity ({pass_name}; {d['stateMiss']} differ)")
    if pass_name == "sys":
        check("planetocentric" in d["types"], f"planet-centred legs sampled ({sorted(d['types'])})")


# Display toggles (P4a): render's layerOptions vs the UI's displayOptions,
# and what each layer switch removes from the solar view.
LAYER_JS = """async () => {
  const V = await import('../src/render/visibility.js'), D = await import('../src/ui/display.js');
  const out = [];
  for (const display of ['simple', 'explorer', 'power', 'custom', 'bogus']) {
    for (const opts of [null, { orbits: false, labels: false, moons: true, smallBodies: true }, { moons: true }]) {
      const s = { display, displayOpts: display === 'custom' ? opts : null };
      const a = V.layerOptions(s), b = D.displayOptions(s);
      for (const k of ['orbits', 'labels', 'moons', 'smallBodies', 'currentOrbitOnly']) if (!!a[k] !== !!b[k]) out.push(display + ' ' + JSON.stringify(opts) + ' ' + k);
    }
  }
  return out;
}"""


def layer_state(page, display, opts):
    page.evaluate("([d, o]) => __RT__.state.set({ display: d, displayOpts: o })", [display, opts])
    page.evaluate("__RT__.settle()")
    return page.evaluate("""() => {
      const v = __RT__.view, P = ['Mercury','Venus','Earth','Mars','Jupiter','Saturn','Uranus','Neptune'];
      return { planetOrbits: v.renderedPaths.filter((p) => P.includes(p.name)).length,
               moons: v.renderedBodies.filter((b) => b.primary && b.primary !== 'Sol' && !b.isFlight && !b.lpoint).map((b) => b.name),
               moonOrbits: v.renderedPaths.filter((p) => ['Moon', 'Phobos', 'Io', 'Titan'].includes(p.name)).length,
               small: v.renderedBodies.filter((b) => b.smallBodyKey).length,
               keys: v.renderedBodies.filter((b) => b.smallBodyKey).map((b) => b.smallBodyKey),
               smallOrbits: v.renderedPaths.filter((p) => !p.flightKey && !P.includes(p.name)).length };
    }""")


def display_checks(page, check, w, h):
    diff = page.evaluate(LAYER_JS)
    check(not diff, f"render's layerOptions agrees with ui/display.js displayOptions for every preset and custom set ({diff[:4]})")
    simple = layer_state(page, "simple", None)
    shot_simple = canvas_hash(page)
    page.screenshot(path=os.path.join(OUT, f"render-layers-simple-{w}x{h}.png"))
    power = layer_state(page, "power", None)
    page.screenshot(path=os.path.join(OUT, f"render-layers-power-{w}x{h}.png"))
    # Asteroids and comets only around their missions, on or off (engine
    # 0.35.0); the switch adds the dwarf planets at any date, and the orbits.
    dwarfs = {"ceres", "pluto", "eris", "makemake", "haumea"}
    check(simple["planetOrbits"] == 8 and not simple["moons"] and simple["smallOrbits"] == 0 and simple["small"] < power["small"],
          f"Simple: 8 planet orbits, no moons, small bodies near their missions only ({simple['planetOrbits']}, {simple['moons'][:3]}, {simple['small']} dots, {simple['smallOrbits']} orbits)")
    check(len(power["moons"]) >= 10 and power["moonOrbits"] >= 4 and dwarfs <= set(power["keys"]) and set(power["keys"]) - dwarfs == set(simple["keys"]) - dwarfs and power["smallOrbits"] >= 10,
          f"Power: moons with orbits, all five dwarf planets, and no asteroid Simple doesn't show ({len(power['moons'])} moons, {power['moonOrbits']} of 4 sample moon orbits, {power['small']} small bodies, {power['smallOrbits']} orbits)")
    off = layer_state(page, "custom", {"orbits": False, "labels": True, "moons": False, "smallBodies": False})
    check(off["planetOrbits"] == 0, f"orbits off: no planet orbits ({off['planetOrbits']})")
    lab_on = canvas_hash(page)
    layer_state(page, "custom", {"orbits": False, "labels": False, "moons": False, "smallBodies": False})
    lab_off = canvas_hash(page)
    check(lab_on != lab_off, "labels off changes the frame (no names drawn)")
    page.evaluate("() => __RT__.state.set({ scope: 'system:Jupiter' })"); page.evaluate("__RT__.settle()")
    sys_off = canvas_hash(page)
    layer_state(page, "custom", {"orbits": False, "labels": True, "moons": False, "smallBodies": False})
    sys_on = canvas_hash(page)
    check(sys_on != sys_off, "labels toggle applies in the system view too")
    page.evaluate("() => __RT__.state.set({ scope: 'solar', display: 'simple', displayOpts: null })"); page.evaluate("__RT__.settle()")
    check(canvas_hash(page) == shot_simple, "back to Simple redraws the same frame")


def canvas_hash(page):
    return page.evaluate("""() => {
      const c = document.getElementById('scene');
      const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      let h = 0, lit = 0;
      for (let i = 0; i < d.length; i += 4) { h = (h * 31 + d[i] + 3 * d[i + 1] + 7 * d[i + 2]) | 0; lit += d[i] + d[i + 1] + d[i + 2]; }
      return { h, lit };
    }""")


def system_case(page, w, h, name, primary, moons, craft, check):
    """Checks of one system-scope case on a settled render-test page."""
    rt = page.evaluate("({parts: __RT__.partsLog, partsLoaded: __RT__.partsLoaded, need: __RT__.needLog})")
    print(f"  parts {len(rt['parts'])}: {[(r['key'], r['part'], r.get('years')) for r in rt['parts']][:8]}")
    want = [r for r in rt["parts"] if r["key"] == craft]
    check(len(want) > 0, f"onNeedParts fired for {craft} ({[(r['part'], r.get('years')) for r in want]})")
    check(len(rt["partsLoaded"]) == len(rt["parts"]), f"every requested part loaded ({len(rt['partsLoaded'])}/{len(rt['parts'])})")
    part = want[0]["part"] if want else "sys"
    has = page.evaluate("([k, p]) => __RT__.engine.hasPart(k, p)", [craft, "sys" if part == "sys" else "orbit:" + primary])
    check(has, f"registry hasPart({craft}, {part}) after loading")
    dup = len(rt["parts"]) != len({(r['key'], r['part'], tuple(r.get('years') or [])) for r in rt['parts']})
    check(not dup, "each part requested once")
    drawn = page.evaluate("() => __RT__.view.renderedBodies.map((b) => b.flightKey || b.name)")
    check(all(m in drawn for m in moons) and primary in drawn, f"{primary} and its moons drawn ({drawn})")
    check(craft in drawn, f"{craft} craft drawn in the system")
    # pick: a moon (the first one clear of the others and the craft) and the craft.
    picked = page.evaluate("""(moons) => {
      const v = __RT__.view, out = {};
      for (const m of moons) {
        const b = __RT__.bodyAt(m); if (!b) continue;
        if (b.x < 0 || b.y < 0 || b.x > innerWidth || b.y > innerHeight) continue;
        const hits = v.pick(b.x, b.y, { touch: false });
        if (hits[0] && hits[0].key === m) { out.moon = m; out.at = b; out.hits = hits.slice(0, 3); break; }
        out.fail = out.fail || { m, hits: hits.slice(0, 3) };
      }
      return out;
    }""", moons)
    check("moon" in picked, f"pick() at a moon returns the moon first ({picked.get('moon')} {picked.get('hits') or picked.get('fail')})")
    cp = page.evaluate("(k) => __RT__.bodyAt(k)", craft)
    if cp:
        hits = page.evaluate("([x, y]) => __RT__.view.pick(x, y, {touch: true})", [cp["x"], cp["y"]])
        check(hits and hits[0]["kind"] == "flight" and hits[0]["key"] == craft, f"pick() at the craft returns {craft} first ({hits[:2]})")
    # Hover (mouse, no buttons): the moon is highlighted, no state change.
    if "moon" in picked:
        before = page.evaluate("JSON.stringify([__RT__.state.get().selectedFlight, __RT__.state.get().lockedBody])")
        page.mouse.move(picked["at"]["x"], picked["at"]["y"])
        page.evaluate("__RT__.settle()")
        hv = page.evaluate("__RT__.view.hovered")
        after = page.evaluate("JSON.stringify([__RT__.state.get().selectedFlight, __RT__.state.get().lockedBody])")
        check(hv and hv["key"] == picked["moon"] and before == after, f"hover highlights {picked['moon']} without a state change ({hv})")
        page.mouse.move(2, 2); page.evaluate("__RT__.settle()")
    # Mission dimming: same frame in 'mission' mode differs from 'explore'.
    h0 = canvas_hash(page)
    page.evaluate("__RT__.state.set({mode: 'mission'})"); page.evaluate("__RT__.settle()")
    h1 = canvas_hash(page)
    page.evaluate("__RT__.state.set({mode: 'explore'})"); page.evaluate("__RT__.settle()")
    others = page.evaluate("(k) => __RT__.view.renderedBodies.filter((b) => b.isFlight && b.flightKey !== k).length", craft)
    if others:
        # (Total brightness isn't a measure: a dimmed path in front of the
        # planet loses its dark halo, so the disc can get brighter.)
        check(h1["h"] != h0["h"], f"mission mode changes the rendering: {others} other mission(s) dimmed (lit {h0['lit']} -> {h1['lit']})")
    else:
        print(f"  (no other mission in the system at this date: lit {h0['lit']} -> {h1['lit']})")
    # Insets: the primary moves to the centre of the visible rectangle.
    ins = page.evaluate("""async (P) => {
      const v = __RT__.view;
      v.camera.reset(); await __RT__.settle();
      const a = __RT__.bodyAt(P);
      v.setInsets({ top: 40, right: 0, bottom: Math.round(innerHeight * 0.45), left: 0 }); await __RT__.settle();
      const b = __RT__.bodyAt(P);
      v.setInsets({}); await __RT__.settle();
      return { a, b };
    }""", primary)
    exp_y = (40 + (h - round(h * 0.45))) / 2
    check(abs(ins["a"]["y"] - h / 2) < 1 and abs(ins["b"]["y"] - exp_y) < 1,
          f"insets move {primary} to the visible centre (y {ins['a']['y']:.0f} -> {ins['b']['y']:.0f}, expected {exp_y:.0f})")
    if "moon" in picked:
        fm = page.evaluate("""async (m) => {
          const v = __RT__.view;
          v.setInsets({ top: 0, right: 0, bottom: Math.round(innerHeight * 0.45), left: 0 });
          v.camera.frameBody(m); await __RT__.settle();
          const b = __RT__.bodyAt(m), c = v.camera.state;
          const out = { b, cx: c.centerX(), cy: c.centerY(), kmPerPx: c.sys.kmPerPx };
          v.setInsets({}); v.camera.reset(); await __RT__.settle();
          return out;
        }""", picked["moon"])
        check(fm["b"] and abs(fm["b"]["x"] - fm["cx"]) < 1 and abs(fm["b"]["y"] - fm["cy"]) < 1,
              f"frameBody({picked['moon']}) follows it at the visible centre ({fm['b']}, centre {fm['cx']:.0f},{fm['cy']:.0f}, {fm['kmPerPx']:.0f} km/px)")
    # Leaving the scope: selection kept, solar camera back (planets drawn).
    lv = page.evaluate("""async () => {
      const s = __RT__.state, c = __RT__.view.camera.state;
      const sel = s.get().selectedFlight;
      c.yaw += 0.3; // a rotation inside the system...
      s.set({ scope: 'solar' }); await __RT__.settle();
      const out = { sel: s.get().selectedFlight === sel, scope: c.scope, yaw: c.yaw,
                    planets: __RT__.view.renderedBodies.filter((b) => b.primary === 'Sol').length };
      return out;
    }""")
    check(lv["sel"] and lv["scope"] == "solar" and abs(lv["yaw"]) < 1e-9 and lv["planets"] >= 8,
          f"leaving the scope keeps the selection and restores the solar camera ({lv})")
    # Mission dimming in the solar scope too (other in-transit flights).
    page.mouse.move(2, 2)
    s0 = canvas_hash(page)
    page.evaluate("__RT__.state.set({mode: 'mission'})"); page.evaluate("__RT__.settle()")
    s1 = canvas_hash(page)
    page.evaluate("__RT__.state.set({mode: 'explore'})"); page.evaluate("__RT__.settle()")
    n_other = page.evaluate("(k) => __RT__.view.renderedPaths.filter((p) => p.flightKey && p.flightKey !== k).length", craft)
    if n_other:
        check(s1["h"] != s0["h"] and s1["lit"] < s0["lit"], f"solar scope: mission mode dims {n_other} other flight path(s) (lit {s0['lit']} -> {s1['lit']})")
    else:
        print("  (no other flight in the solar view at this date)")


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


# The parts are independent and run side by side, each in its own process and browser.
PARTS = [f"{k}-{w}" for k in ("solar", "system") for (w, h) in VIEWPORTS] + ["earth", "rest"]


def run_all(jobs):
    def one(part):
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "--part", part], capture_output=True, text=True)
        return part, r
    bad = []
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for part, r in pool.map(one, PARTS):
            print(f"==== {part}\n{r.stdout}{r.stderr}", end="", flush=True)
            fails = [ln for ln in r.stdout.splitlines() if ln.startswith("  FAIL ")]
            if r.returncode and not fails:
                fails = [f"  FAIL {part} stopped early (exit {r.returncode})"]
            bad += fails
    print(f"\nall parts: {len(bad)} failures")
    print("\n".join(bad))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="Headless check of the v2 solar view")
    ap.add_argument("--part", choices=PARTS, help="run one part (default: all, side by side)")
    ap.add_argument("--jobs", type=int, default=min(len(PARTS), max(1, (os.cpu_count() or 2) // 4)))
    args = ap.parse_args()
    if not args.part:
        sys.exit(run_all(max(1, args.jobs)))
    kind = args.part.split("-")[0]
    views = [v for v in VIEWPORTS if kind == "earth" or args.part.endswith(f"-{v[0]}")]
    os.makedirs(OUT, exist_ok=True)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=REPO,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failures, shots = [], []

    def check(ok, msg):
        print(("  ok   " if ok else "  FAIL ") + msg)
        if not ok: failures.append(msg)
        return ok

    def finish():
        print("screenshots:\n  " + "\n  ".join(os.path.relpath(x, REPO) for x in shots))
        print(f"failures: {len(failures)}")
        for f in failures: print("  -", f)
        sys.exit(1 if failures else 0)

    try:
        time.sleep(1.0)
        base = f"http://127.0.0.1:{port}"
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
            for (w, h) in (views if kind == "solar" else []):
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
                    check(st["drawn"] > 1200 and st["colours"] > 20, f"canvas not blank (drawn samples {st['drawn']}, colours {st['colours']})")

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
            # ---- system scope (P3.1)
            for (w, h) in (views if kind == "system" else []):
                for name, q2, q1, primary, moons, craft in SYSTEM_CASES:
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
                    page.wait_for_timeout(300); page.evaluate("window.__RT__.settle()")
                    print(f"  ready in {time.time() - t0:.1f}s")
                    path = os.path.join(OUT, f"render-{tag}.png")
                    page.screenshot(path=path); shots.append(path)
                    st = canvas_stats(page)
                    check(st["drawn"] > 1200 and st["colours"] > 20, f"canvas not blank (drawn samples {st['drawn']}, colours {st['colours']})")
                    system_case(page, w, h, name, primary, moons, craft, check)
                    rt_err = page.evaluate("__RT__.errors")
                    check(not errs and not rt_err, f"no console/page errors ({errs[:3]} {rt_err[:3]})")
                    page.close()
                    if q1:
                        v1 = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                        v1.goto(f"{base}/index.html?{q1}")
                        v1.wait_for_function("window.__VERIFY__ && Object.keys(window.__VERIFY__.FLIGHTS_RAW).length > 50", timeout=120000)
                        v1.wait_for_timeout(2500)
                        path = os.path.join(OUT, f"v1-{tag}.png")
                        v1.screenshot(path=path); shots.append(path)
                        v1.close()
            # ---- Earth system (P3.1b): no v1 counterpart
            for (w, h) in (views if kind == "earth" else []):
                for name, q2, craft, where, zoom_out in EARTH_CASES:
                    tag = f"{name}-{w}x{h}"
                    print(f"[{tag}]")
                    page = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                    errs = []
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.goto(f"{base}/v2/dev/render-test.html?{q2}")
                    page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                    page.evaluate("window.__RT__.settle()")
                    page.wait_for_timeout(300); page.evaluate("window.__RT__.settle()")
                    path = os.path.join(OUT, f"render-{tag}.png")
                    page.screenshot(path=path); shots.append(path)
                    st = canvas_stats(page)
                    check(st["drawn"] > 1200 and st["colours"] > 20, f"canvas not blank (drawn samples {st['drawn']}, colours {st['colours']})")
                    earth_case(page, w, h, name, craft, where, zoom_out, check, shots)
                    rt_err = page.evaluate("__RT__.errors")
                    check(not errs and not rt_err, f"no console/page errors ({errs[:3]} {rt_err[:3]})")
                    page.close()
            if kind != "rest":
                b.close()
                return finish()
            # ---- Display toggles and engine velocity (P4a)
            print("[display toggles]")
            page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page.goto(f"{base}/v2/dev/render-test.html?date=2026-12-11&desk=1")
            page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
            page.evaluate("window.__RT__.settle()")
            display_checks(page, check, 1440, 900)
            page.close()
            print("[planet fixes]")
            page = b.new_page(viewport={"width": 800, "height": 600}, device_scale_factor=1)
            page.goto(f"{base}/v2/dev/render-test.html?date=2004-07-01")
            page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
            planet_fix_checks(page, check)
            page.close()
            page = b.new_page()
            page.goto(f"{base}/engine/README.md")
            e = page.evaluate(CHUNK_EQ_JS)
            check(e["worstP"] <= 1e-9 and e["worstV"] <= 1e-9,
                  f"planet chunks equal the single file at chunk edges ({e['chunks']} chunks, alone and all together, {e['n']} states: "
                  f"max {e['worstP']:.1e} AU, {e['worstV']:.1e} AU/day)")
            check(e["analyticOff"] == 0, f"dates no loaded chunk covers use the analytic planets (max diff {e['analyticOff']:.1e} AU)")
            page.close()
            # ---- F21: heliosphere scope; no parked craft in the solar view
            print("[heliosphere]")
            HELIO_JS = """async () => {
              const E = __RT__.engine, t = __RT__.state.get().days;
              await __RT__.loader.loadHelio(); await __RT__.settle();
              const v1 = __RT__.view.renderedBodies.filter((b) => b.flightKey).map((b) => [b.flightKey, b.r]);
              const ref = {};
              for (const k of ['voyager_1', 'voyager_2', 'new_horizons', 'pioneer_10']) { const p = E.helioPositionAt(k, t); ref[k] = p && Math.hypot(...p); }
              const v = E.getCraftVelocity('voyager_1', t);
              return { drawn: v1, ref, speed: v && v.speedKms };
            }"""
            for w, h, tag in ((1280, 800, "desktop"), (412, 915, "phone")):
                page = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                errs = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(f"{base}/v2/dev/render-test.html?date=2026-12-11&scope=heliosphere&flight=voyager_1")
                page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                d = page.evaluate(HELIO_JS)
                drawn = dict(d["drawn"])
                v1r = drawn.get("voyager_1")
                check(v1r is not None and 160 <= v1r <= 175, f"heliosphere ({tag}): Voyager 1 drawn at {v1r} AU (160-175)")
                check(all(k in drawn and abs(drawn[k] - d["ref"][k]) < 1e-9 for k in ("voyager_1", "voyager_2", "new_horizons")),
                      f"heliosphere ({tag}): Voyager 1, 2 and New Horizons at their heliosphere-path radii {drawn} (Pioneer 10 silent since 2003: {d['ref']['pioneer_10']})")
                check(d["speed"] is not None and 15 < d["speed"] < 19, f"heliosphere: Voyager 1 speed from getCraftVelocity {d['speed']} km/s (~17)")
                check(any(r.get("part") == "helio" for r in page.evaluate("__RT__.partsLog")), "heliosphere scope asked for the helio tier (onNeedParts)")
                path = os.path.join(OUT, f"render-helio-{tag}.png")
                page.screenshot(path=path); shots.append(path)
                check(not errs, f"heliosphere ({tag}): no page errors {errs[:2]}")
                page.close()
            page = b.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
            page.goto(f"{base}/v2/dev/render-test.html?date=2026-12-11&flight=voyager_1")
            page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
            d = page.evaluate("""async () => { await __RT__.loader.loadHelio(); await __RT__.settle();
              return __RT__.view.renderedBodies.filter((b) => b.flightKey === 'voyager_1').map((b) => ({ ghost: !!b.ghost, r: b.r })); }""")
            check(all(x["ghost"] for x in d), f"solar view: Voyager 1 not drawn past its Sol-view cutoff (2026-12-11: {d})")
            page.close()
            print("[pathcache]")
            page = b.new_page(viewport={"width": 800, "height": 600}, device_scale_factor=1)
            page.goto(f"{base}/v2/dev/render-test.html?date=2018-08-12")
            page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
            pathcache_checks(page, check)
            page.close()
            print("[orbits]")
            orbit_checks(b, base, check)
            print("[velocity]")
            for pass_name in ("placeholders", "sys"):
                page = b.new_page(viewport={"width": 800, "height": 600}, device_scale_factor=1)
                page.goto(f"{base}/v2/dev/render-test.html?date=2018-08-12")
                page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                velocity_checks(page, check, pass_name)
                page.close()
            # ---- Earth departures (P3.1c)
            print("[departures]")
            page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page.goto(f"{base}/v2/dev/render-test.html?date=2018-08-12&scope=system:Earth")
            page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
            departure_checks(page, check)
            page.close()
            for name, q2 in DEPARTURE_SHOTS:
                page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
                errs = []
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(f"{base}/v2/dev/render-test.html?{q2}")
                page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                page.evaluate("window.__RT__.settle()")
                path = os.path.join(OUT, f"render-{name}.png")
                page.screenshot(path=path); shots.append(path)
                key = q2.split("flight=")[1].split("&")[0]
                n, total, legs = page.evaluate("""(k) => {
                  const segs = (__RT__.view.renderedPaths.find((p) => p.flightKey === k) || {segments: []}).segments;
                  return [segs.filter((s) => s.estimate).length, segs.length, (__RT__.engine.getRaw(k).legs || []).filter((l) => l.estimate).length];
                }""", key)
                if legs:   # Mariner 4: every leg calculated
                    check(n == total > 1, f"{name}: the ascent and {key}'s calculated path dashed ({n} of {total} segments)")
                else:
                    check(n == 1, f"{name}: one dashed (estimated) ascent segment in {key}'s drawn path ({n})")
                check(not errs, f"{name}: no console/page errors ({errs[:2]})")
                page.close()
            for name, q2, key, calculated in LINE_CASES:
                page = b.new_page(viewport={"width": 412, "height": 915}, device_scale_factor=1)
                errs = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(f"{base}/v2/dev/render-test.html?{q2}")
                page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                page.evaluate("window.__RT__.settle()")
                page.wait_for_timeout(300)
                r = page.evaluate(LINE_JS, key)
                path = os.path.join(OUT, f"render-{name}.png")
                page.screenshot(path=path); shots.append(path)
                # "6 5" calculated stretches, "4 3" the climb, "" solid.
                want = {"6 5", "4 3"} if calculated else {"", "4 3"}
                check(r["dashes"] and set(r["dashes"]) <= want and ("6 5" in r["dashes"]) == calculated,
                      f"{name}: {key} stroked {'dashed' if calculated else 'solid but for the climb'} (dash patterns {r['dashes']})")
                check(r["solid"] == 0 if calculated else r["solid"] > 0, f"{name}: the hover glow gets the same styles ({r['solid']} of {r['reached']} segments from the pad solid)")
                check(r["reached"] > 1 and r["atCraft"], f"{name}: the line runs unbroken from the pad to the craft ({r})")
                check(not errs, f"{name}: no page errors ({errs[:2]})")
                page.close()
            for name, q2, key in CRAFT_LINE_CASES:
                page = b.new_page(viewport={"width": 412, "height": 915}, device_scale_factor=1)
                errs = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(f"{base}/v2/dev/render-test.html?{q2}")
                page.wait_for_function("window.__RT__ && window.__RT__.ready", timeout=120000)
                page.evaluate("window.__RT__.settle()")
                page.wait_for_timeout(300); page.evaluate("window.__RT__.settle()")
                r = page.evaluate(CRAFT_LINE_JS, key)
                path = os.path.join(OUT, f"render-{name}.png")
                page.screenshot(path=path); shots.append(path)
                check(r["sides"] == 2 and r["far"] < 20,
                      f"{name}: the line goes through {key}, to its neighbours only ({r['sides']} ways, the farthest {r['far']:.1f} px)")
                check(not errs, f"{name}: no page errors ({errs[:2]})")
                page.close()
            b.close()
    finally:
        srv.terminate(); srv.wait()
    finish()


if __name__ == "__main__":
    main()
