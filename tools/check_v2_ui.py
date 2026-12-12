#!/usr/bin/env python3
"""Headless UI check of the v2 shell (v2/index.html + v2/src/ui/): Playwright
+ Chromium from tools/.venv, no Node.

Starts its own http.server on a free port at the repo root. For each
viewport (375x667, 412x915, 1440x900 and an 844x390 landscape phone) it
loads /v2/?date=2026-12-11 and checks:
  - no console errors or page errors;
  - the Now tab's active count (and the list and tab badge) equals an
    independent count computed here from the index's derived spans;
  - a tab switch pushes the URL, and Back restores the previous tab;
  - a date preset and the exact YYYY-MM-DD field change the state and URL;
  - tapping an active row puts flight=<key> in the URL (Back clears it);
  - sheet snap points (tap, keyboard, drag) on a portrait phone; docked
    sheet on desktop; side drawer in landscape;
  - viewer mini / closed, and the reopen FAB when closed;
  - visible controls are at least 44 px (touch targets).
Phase 3 (P3.2), per viewport in a fresh context (run_p3):
  - Mission mode: canvas taps (real and synthetic hits) never change the
    selection; a hit on a route body opens the "go to chapter / open card"
    popover; other taps show the lock hint;
  - the disambiguation picker for several hits (explore mode), and choosing;
  - chapter bar: chips built, a chip jump sets days, chapter and scope (and
    the URL); Back restores the previous chapter; Back exits Mission mode;
  - scope chip menu; Missions search and filter chips narrow the list (counts
    checked against the index here); a row selects;
  - Display menu: presets, a toggle makes 'custom', persists across reload;
    readout cards show for the selected craft;
  - speed long-press slider; landscape drawer closes on an outside tap.
P4b (run_p4b): Missions search by aka (Mariner IV, MASCOT); the mission card
(info file) with image credits; the Bodies tab lists the Sun and planets; the
Saturn card has "Missions here" with Cassini and opens the Saturn system
view; chapter captions; Learn and More content; no console errors.
Screenshots go to debug/screenshots/v2/ui-<viewport>-<state>.png. The boot
transfer (all responses until the load event) is printed, raw and as a
gzip -9 estimate of the same files.

    tools/.venv/bin/python tools/check_v2_ui.py
"""

import datetime
import gzip
import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SHOTS = os.path.join(REPO, "debug", "screenshots", "v2")
J2000 = datetime.datetime(2000, 1, 1, 12, tzinfo=datetime.timezone.utc)
BOOT_DATE = "2026-12-11"

VIEWPORTS = [
    ("375x667", dict(viewport={"width": 375, "height": 667}, device_scale_factor=2, is_mobile=True, has_touch=True), "phone"),
    ("412x915", dict(viewport={"width": 412, "height": 915}, device_scale_factor=2, is_mobile=True, has_touch=True), "phone"),
    ("1440x900", dict(viewport={"width": 1440, "height": 900}), "desktop"),
    ("844x390-landscape", dict(viewport={"width": 844, "height": 390}, device_scale_factor=2, is_mobile=True, has_touch=True), "landscape"),
]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def sim_days(date_str):
    d = datetime.datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    return (d - J2000).total_seconds() / 86400


def load_index():
    data = os.path.join(REPO, "v2", "data")
    with open(os.path.join(data, "manifest.json")) as f:
        man = json.load(f)
    with open(os.path.join(data, man["index"])) as f:
        return json.load(f)


def expected_active(index, date_str):
    """Independent count: flights whose derived span contains 00:00 UTC."""
    t = sim_days(date_str)
    n = 0
    for k in index["order"]:
        a, b = index["flights"][k]["derived"]["span"]
        if a <= t and (b is None or t <= b):
            n += 1
    return n


class Checker:
    def __init__(self):
        self.results = []

    def check(self, vp, name, ok, detail=""):
        self.results.append((vp, name, bool(ok), detail))
        print(f"  {'PASS' if ok else 'FAIL'} {name} {detail}".rstrip())
        return ok


def qs(page):
    return urllib.parse.parse_qs(urllib.parse.urlparse(page.url).query)


def state(page):
    return page.evaluate("(() => { const s = window.__v2.state(); return {...s}; })()")


def url_date(page):
    return qs(page).get("date", [None])[0]


def touch_target_audit(page):
    """Visible interactive elements smaller than 44x44 CSS px."""
    return page.evaluate("""() => {
      const bad = [];
      for (const e of document.querySelectorAll('button, a, input, [role=tab]')) {
        const r = e.getBoundingClientRect();
        if (!r.width || !r.height) continue;
        const cs = getComputedStyle(e);
        if (cs.visibility === 'hidden' || e.closest('[hidden]')) continue;
        // Inline text links in captions and credits (WCAG 2.5.8 inline exception).
        if (e.closest('figcaption, .tl-label, .acc-body p')) continue;
        if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
        // The sheet handle's hit strip is extended to 44 px by ::before.
        const minH = e.classList.contains('sheet-handle') ? 28 : 44;
        if (r.width < 43.5 || r.height < minH - 0.5) bad.push(`${e.id || e.className || e.tagName}:${Math.round(r.width)}x${Math.round(r.height)}`);
      }
      return bad;
    }""")


def run_viewport(p, base, vp, ctx_opts, kind, index, ck, boot_report):
    print(f"[{vp}]")
    ctx = p.chromium.launch().new_context(**ctx_opts)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))

    # Boot transfer: every response until the load event (CDP sizes).
    cdp = ctx.new_cdp_session(page)
    cdp.send("Network.enable")
    cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
    sizes, urls, loaded = {}, {}, {"done": False}
    cdp.on("Network.responseReceived", lambda e: urls.__setitem__(e["requestId"], e["response"]["url"]))
    cdp.on("Network.loadingFinished", lambda e: None if loaded["done"] else sizes.__setitem__(e["requestId"], e["encodedDataLength"]))
    page.goto(f"{base}/v2/?date={BOOT_DATE}", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    page.wait_for_load_state("networkidle")
    loaded["done"] = True
    if not boot_report:
        raw = sum(sizes.values())
        gz = 0
        files = []
        for rid, n in sizes.items():
            u = urllib.parse.urlparse(urls.get(rid, ""))
            path = os.path.join(REPO, urllib.parse.unquote(u.path).lstrip("/"))
            if os.path.isdir(path):
                path = os.path.join(path, "index.html")
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    g = len(gzip.compress(f.read(), 9))
                gz += g
                files.append((u.path, n, g))
        boot_report.update(raw=raw, gz=gz, files=sorted(files, key=lambda x: -x[2]), n=len(sizes))

    # Active count against the independent count.
    exp = expected_active(index, BOOT_DATE)
    got = int(page.get_attribute("#now-count", "data-count"))
    rows = page.locator("#active-list [data-flight]").count()
    badge = page.text_content("#badge-now").strip()
    ck.check(vp, "active count", got == exp == rows == int(badge), f"ui={got} list={rows} badge={badge} python={exp}")
    ck.check(vp, "boot paused at URL date", state(page)["playing"] is False and url_date(page) == BOOT_DATE, f"date={url_date(page)}")
    ck.check(vp, "phase chips present", page.locator("#active-list .phase").count() == rows)
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-boot.png"))
    small = touch_target_audit(page)
    ck.check(vp, "touch targets >= 44px (boot)", not small, ", ".join(small))

    # Layout specifics.
    sheet_box = page.locator("#sheet").bounding_box()
    vw, vh = ctx_opts["viewport"]["width"], ctx_opts["viewport"]["height"]
    if kind == "desktop":
        tabs_box = page.locator("#tabs").bounding_box()
        ck.check(vp, "desktop: docked 360px sheet beside a left rail",
                 abs(sheet_box["width"] - 360) < 2 and tabs_box["x"] == 0 and tabs_box["height"] == vh and sheet_box["height"] == vh,
                 f"sheet={sheet_box['width']:.0f}x{sheet_box['height']:.0f} rail={tabs_box['width']:.0f}x{tabs_box['height']:.0f}")
        vbox = page.locator("#viewer").bounding_box()
        ck.check(vp, "desktop: viewer fills the rest", abs(vbox["x"] - (sheet_box["x"] + 360)) < 2 and abs(vbox["x"] + vbox["width"] - vw) < 2)
    elif kind == "landscape":
        ck.check(vp, "landscape: drawer hidden at peek", not page.locator("#sheet").is_visible() or sheet_box["x"] + sheet_box["width"] <= 0)
        vbox = page.locator("#viewer").bounding_box()
        ck.check(vp, "landscape: viewer fills beside the rail", vbox["height"] > vh * 0.8 and vbox["width"] > vw * 0.85, f"viewer={vbox['width']:.0f}x{vbox['height']:.0f}")

    # Tab switch pushes the URL; Back restores the previous tab.
    page.click("#tab-missions")
    if kind == "phone":
        ck.check(vp, "tab tap opens the sheet: peek -> half", state(page)["sheet"] == "half")
    ck.check(vp, "tab switch -> URL", qs(page).get("tab") == ["missions"] and page.locator("#panel-missions").is_visible(), page.url.split("?")[1])
    if kind == "landscape":
        page.wait_for_timeout(350)
        ck.check(vp, "landscape: tab opens the drawer", state(page)["sheet"] == "half" and page.locator("#sheet").bounding_box()["x"] >= 0)
        page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-drawer.png"))
    page.go_back()
    page.wait_for_function("document.getElementById('tab-now').getAttribute('aria-selected') === 'true'", timeout=3000)
    ck.check(vp, "Back restores the Now tab", "tab" not in qs(page) and state(page)["tab"] == "now" and page.locator("#panel-now").is_visible())

    # Open the sheet to half (phone) so presets and the list are visible.
    if kind == "phone":
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-half.png"))
    elif kind == "landscape":
        ck.check(vp, "landscape: drawer stays open after Back", state(page)["sheet"] == "half")

    # Date preset.
    page.click('#presets [data-date="1977-09-05"]')
    s = state(page)
    exp77 = expected_active(index, "1977-09-05")
    got77 = int(page.get_attribute("#now-count", "data-count"))
    ck.check(vp, "date preset -> state + URL", url_date(page) == "1977-09-05" and abs(s["days"] - sim_days("1977-09-05")) < 1e-6 and not s["playing"],
             f"date={url_date(page)} count={got77} python={exp77}")
    ck.check(vp, "active count 1977-09-05", got77 == exp77)

    # Exact entry back to the boot date (via the big date chip).
    page.click("#now-date")
    page.fill("#date-text", "1977-13-40")
    page.press("#date-text", "Enter")
    ck.check(vp, "bad date rejected", page.locator("#date-err").is_visible() and url_date(page) == "1977-09-05")
    page.fill("#date-text", BOOT_DATE)
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-date.png"))
    page.press("#date-text", "Enter")
    ck.check(vp, "exact YYYY-MM-DD entry", url_date(page) == BOOT_DATE and int(page.get_attribute("#now-count", "data-count")) == exp)

    # Tap an active row -> flight in the URL; Back clears it.
    row = page.locator("#active-list [data-flight]").nth(1)
    key = row.get_attribute("data-flight")
    row.click()
    s = state(page)
    ck.check(vp, "row tap -> flight in URL", qs(page).get("flight") == [key] and s["selectedFlight"] == key and s["mode"] == "mission", key)
    ck.check(vp, "selection strip shown", page.locator("#sheet-sel").is_visible())
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-selected.png"))
    page.go_back()
    page.wait_for_function("window.__v2.state().selectedFlight === null", timeout=3000)
    ck.check(vp, "Back clears the flight", "flight" not in qs(page) and state(page)["mode"] == "explore")

    # Sheet snap points (portrait phone).
    if kind == "phone":
        hh = lambda: page.locator("#sheet").bounding_box()["height"]
        page.focus("#sheet-handle")
        page.keyboard.press("Home")
        ck.check(vp, "keyboard Home: -> peek", state(page)["sheet"] == "peek")
        page.click("#sheet-handle")
        ck.check(vp, "handle tap: peek -> half", state(page)["sheet"] == "half")
        page.wait_for_timeout(300)
        h_half = hh()
        page.click("#sheet-handle")
        page.wait_for_timeout(300)
        h_full = hh()
        ck.check(vp, "handle tap: half -> full", state(page)["sheet"] == "full" and h_full > h_half, f"{h_half:.0f} -> {h_full:.0f}px")
        page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-full.png"))
        page.click("#sheet-handle")
        page.wait_for_timeout(300)
        h_peek = hh()
        ck.check(vp, "handle tap: full -> peek", state(page)["sheet"] == "peek" and h_peek < h_half, f"{h_peek:.0f}px")
        page.focus("#sheet-handle")
        page.keyboard.press("ArrowUp")
        ck.check(vp, "keyboard ArrowUp: peek -> half", state(page)["sheet"] == "half")
        page.keyboard.press("ArrowDown")
        ck.check(vp, "keyboard ArrowDown: half -> peek", state(page)["sheet"] == "peek")
        page.wait_for_timeout(300)
        b = page.locator("#sheet-handle").bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        dist = h_half - h_peek  # land on the half snap point
        for i in range(1, 21):
            page.mouse.move(x, y - dist * i / 20)
            page.wait_for_timeout(16)
        page.wait_for_timeout(200)  # let the "flick" velocity decay
        page.mouse.up()
        page.wait_for_timeout(300)
        ck.check(vp, "drag up snaps to half", state(page)["sheet"] == "half", state(page)["sheet"])
        b = page.locator("#sheet-handle").bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        for i in range(1, 6):
            page.mouse.move(x, y + 300 * i / 5)
            page.wait_for_timeout(8)
        page.mouse.up()
        page.wait_for_timeout(300)
        ck.check(vp, "flick down snaps to peek", state(page)["sheet"] == "peek", state(page)["sheet"])

        # Viewer mini.
        page.click("#viewer-size")
        page.wait_for_timeout(300)
        vb = page.locator("#viewer").bounding_box()
        ck.check(vp, "viewer mini (~30vh) -> URL", qs(page).get("viewer") == ["mini"] and abs(vb["height"] - 0.3 * vh) < 3, f"{vb['height']:.0f}px")
        page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-mini.png"))

    # Viewer closed -> FAB.
    page.click("#viewer-close")
    page.wait_for_timeout(300)
    ck.check(vp, "viewer closed -> FAB visible", qs(page).get("viewer") == ["closed"] and page.locator("#viewer-fab").is_visible() and not page.locator("#viewer").is_visible())
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-closed.png"))
    small = touch_target_audit(page)
    ck.check(vp, "touch targets >= 44px (closed)", not small, ", ".join(small))
    page.go_back()
    page.wait_for_function("window.__v2.state().viewer !== 'closed'", timeout=3000)
    ck.check(vp, "Back reopens the viewer", page.locator("#viewer").is_visible() and not page.locator("#viewer-fab").is_visible())
    page.click("#viewer-close")
    page.click("#viewer-fab")
    ck.check(vp, "FAB reopens the viewer", state(page)["viewer"] == "full" and page.locator("#viewer").is_visible())

    # Speed chip cycles; play toggles.
    sp0 = page.text_content("#hud-speed")
    page.click("#hud-speed")
    sp1 = page.text_content("#hud-speed")
    page.click("#hud-play")
    ck.check(vp, "speed chip cycles, play toggles", sp0 != sp1 and state(page)["playing"] is True, f"{sp0} -> {sp1}")
    page.click("#hud-play")

    ck.check(vp, "no console errors", not errors, " | ".join(errors[:3]))
    ctx.browser.close()


def run_p3(p, base, vp, ctx_opts, kind, index, ck):
    """Phase 3 shell: mission lock, picker, chapters, scope, Missions, Display."""
    print(f"[{vp} P3]")
    browser = p.chromium.launch()
    ctx = browser.new_context(**ctx_opts)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    shot = lambda name: page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-{name}.png"))

    page.goto(f"{base}/v2/?nosw=1&date=1979-02-20&flight=voyager_1", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    page.wait_for_timeout(400)
    s = state(page)
    titles = page.evaluate("window.__v2.chapters().map(c => c.title)")
    ck.check(vp, "P3 boot in mission mode with chapters", s["mode"] == "mission" and s["selectedFlight"] == "voyager_1"
             and "Jupiter flyby" in titles and "Saturn flyby" in titles and titles[0] == "Launch", " | ".join(titles))
    ck.check(vp, "HUD scope chip shows the lock", "locked" in (page.get_attribute("#hud-scope", "class") or ""))
    shot("mission")

    # Taps in mission mode never change the selection.
    vb = page.locator("#viewer").bounding_box()
    page.mouse.click(vb["x"] + vb["width"] * 0.5, vb["y"] + vb["height"] * 0.35)
    page.wait_for_timeout(150)
    ck.check(vp, "mission: real canvas tap keeps the selection", state(page)["selectedFlight"] == "voyager_1")
    page.evaluate("window.__v2.tap({x: 1, y: 1, hits: []})")  # dismiss whatever the real tap opened
    r = page.evaluate("window.__v2.tap({x: 120, y: 160, hits: [{kind: 'flight', key: 'pioneer_10', distPx: 2}, {kind: 'body', key: 'Mars', distPx: 5}]})")
    s = state(page)
    ck.check(vp, "mission: taps keep the selection", s["selectedFlight"] == "voyager_1" and s["mode"] == "mission" and r == "locked"
             and page.locator("#lock-hint").is_visible(), f"result={r}")
    shot("lock-hint")
    r = page.evaluate("window.__v2.tap({x: 140, y: 180, hits: [{kind: 'body', key: 'Jupiter', distPx: 1}]})")
    ck.check(vp, "mission: route body opens the popover", r == "route" and page.locator("#tap-pop").is_visible()
             and "chapter" in page.text_content("#tap-pop").lower() and state(page)["selectedFlight"] == "voyager_1")
    shot("route-popover")
    page.locator("#tap-pop button", has_text="Go to chapter").click()
    s = state(page)
    chs = page.evaluate("window.__v2.chapters()")
    c = chs[s["chapter"]] if s["chapter"] is not None else {}
    ck.check(vp, "popover: go to chapter -> Jupiter flyby, system scope", c.get("title") == "Jupiter flyby"
             and s["scope"] == "system:Jupiter" and c["start"] <= s["days"] <= c["end"] and qs(page).get("scope") == ["Jupiter"],
             f"chapter={c.get('title')} scope={s['scope']}")
    page.wait_for_timeout(500)
    shot("chapter-jupiter")

    # Chapter chip jump: Saturn flyby, then Launch (solar scope).
    sat = titles.index("Saturn flyby")
    page.click(f'#chap-chips [data-ch="{sat}"]')
    s = state(page)
    c = chs[sat]
    ck.check(vp, "chapter chip jump: date + chapter + scope", s["chapter"] == sat and c["start"] <= s["days"] <= c["end"]
             and s["scope"] == "system:Saturn" and qs(page).get("chapter") == [str(sat)] and url_date(page)[:4] == "1980",
             f"date={url_date(page)} scope={s['scope']}")
    page.click('#chap-chips [data-ch="0"]')
    s = state(page)
    ck.check(vp, "chapter jump to Launch -> solar scope", s["chapter"] == 0 and s["scope"] == "solar" and url_date(page) == "1977-09-05",
             f"date={url_date(page)}")
    page.click("#chap-next")
    ck.check(vp, "next chapter button", state(page)["chapter"] == 1)
    page.go_back()
    page.wait_for_function("window.__v2.state().chapter === 0", timeout=3000)
    page.go_back()
    page.wait_for_function(f"window.__v2.state().chapter === {sat}", timeout=3000)
    s = state(page)
    ck.check(vp, "Back restores chapter, its date and scope", s["scope"] == "system:Saturn" and url_date(page)[:4] == "1980",
             f"date={url_date(page)} scope={s['scope']}")

    # Scope chip menu: back to the Solar System, then exit the mission.
    page.click("#hud-scope")
    items = page.locator("#scope-menu [data-value]").all_text_contents()
    ck.check(vp, "scope menu lists exit, solar and the flight's systems",
             any("Exit mission" in t for t in items) and "Solar System" in items and "Jupiter system" in items and "Saturn system" in items, " | ".join(items))
    shot("scope-menu")
    page.click('#scope-menu [data-value="solar"]')
    ck.check(vp, "scope menu -> Solar System", state(page)["scope"] == "solar" and "scope" not in qs(page))
    page.click("#hud-scope")
    page.click('#scope-menu [data-value="exit"]')
    s = state(page)
    ck.check(vp, "exit mission (scope menu)", s["mode"] == "explore" and s["selectedFlight"] is None and "flight" not in qs(page)
             and not page.locator("#chapbar").is_visible())

    # Explore: several hits -> picker; one hit -> selects directly.
    r = page.evaluate("window.__v2.tap({x: 150, y: 200, hits: [{kind: 'flight', key: 'voyager_2', distPx: 3}, {kind: 'body', key: 'Jupiter', distPx: 6}, {kind: 'flight', key: 'voyager_1', distPx: 9}]})")
    n = page.locator("#pick [data-i]").count()
    ck.check(vp, "explore: several hits -> picker, no selection yet", r == "picker" and n == 3 and page.locator("#pick").is_visible()
             and state(page)["selectedFlight"] is None, f"items={n}")
    shot("picker")
    page.click('#pick [data-i="1"]')
    s = state(page)
    ck.check(vp, "picker choice selects it", s["lockedBody"] == "Jupiter" and s["mode"] == "body" and not page.locator("#pick").is_visible())
    r = page.evaluate("window.__v2.tap({x: 150, y: 200, hits: [{kind: 'flight', key: 'voyager_2', distPx: 3}]})")
    s = state(page)
    ck.check(vp, "explore: one hit selects directly", r == "select" and s["selectedFlight"] == "voyager_2" and s["mode"] == "mission")
    page.go_back()
    page.wait_for_function("window.__v2.state().selectedFlight === null", timeout=3000)
    ck.check(vp, "Back exits mission mode", state(page)["mode"] != "mission" and "flight" not in qs(page))

    # Missions tab: search and filter chips narrow the list.
    page.click("#tab-missions")
    page.wait_for_timeout(300)
    total = len(index["order"])
    n0 = int(page.get_attribute("#ms-list", "data-count"))
    page.fill("#ms-q", "voyager")
    n1 = int(page.get_attribute("#ms-list", "data-count"))
    names = page.locator("#ms-list .row-name").all_text_contents()
    ck.check(vp, "missions: search narrows", n0 == total and 0 < n1 < n0 and all("Voyager" in x for x in names), f"{n0} -> {n1}")
    page.fill("#ms-q", "")
    exp_esa = sum(1 for k in index["order"] if "ESA" in index["flights"][k].get("agencies", []))
    page.click('#ms-filters [data-group="agency"][data-value="ESA"]')
    n2 = int(page.get_attribute("#ms-list", "data-count"))
    ck.check(vp, "missions: agency chip filters", n2 == exp_esa, f"ui={n2} python={exp_esa}")
    page.click('#ms-filters [data-group="decade"][data-value="2010"]')
    exp_esa10 = sum(1 for k in index["order"] if "ESA" in index["flights"][k].get("agencies", [])
                    and 2010 <= (J2000 + datetime.timedelta(days=index["flights"][k]["derived"]["launchDays"])).year < 2020)
    n3 = int(page.get_attribute("#ms-list", "data-count"))
    ck.check(vp, "missions: agency + decade", n3 == exp_esa10, f"ui={n3} python={exp_esa10}")
    shot("missions")
    first = page.locator("#ms-list [data-flight]").first
    key = first.get_attribute("data-flight")
    first.click()
    s = state(page)
    ck.check(vp, "missions: row tap selects (mission mode)", s["selectedFlight"] == key and s["mode"] == "mission", key)
    page.click('#ms-filters [data-group="agency"][data-value="ESA"]')
    page.click('#ms-filters [data-group="decade"][data-value="2010"]')
    page.click("#ms-sort")
    first_launch = page.locator("#ms-list .row-name").first.text_content()
    ck.check(vp, "missions: sort by launch", first_launch.startswith("Pioneer 5") or first_launch.startswith("Venera") or first_launch.startswith("Mariner"), first_launch)
    page.click("#tab-now")

    # Display menu: preset, toggle -> custom, persists across reload.
    page.wait_for_timeout(300)
    page.click("#hud-display")
    ck.check(vp, "display menu opens", page.locator("#display-menu").is_visible())
    page.click('#dm-presets [data-preset="explorer"]')
    ck.check(vp, "display preset Explorer", state(page)["display"] == "explorer" and page.locator('[data-ro="lightTime"]').is_visible(),
             "light-time card visible" if page.locator('[data-ro="lightTime"]').is_visible() else "no light-time card")
    page.wait_for_timeout(350)  # switch transitions
    shot("display")
    small = touch_target_audit(page)
    ck.check(vp, "touch targets >= 44px (display menu)", not small, ", ".join(small))
    page.locator('#dm-groups input[data-key="labels"]').click()
    s = state(page)
    ck.check(vp, "toggle -> custom", s["display"] == "custom" and s["displayOpts"] and s["displayOpts"]["labels"] is False)
    page.keyboard.press("Escape")
    page.reload(wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    s = state(page)
    ck.check(vp, "display choice persists across reload", s["display"] == "custom" and s["displayOpts"]["labels"] is False
             and s["displayOpts"]["lightTime"] is True)
    ro = page.locator("#readouts .ro-card:not([hidden]) .ro-val").all_text_contents()
    ck.check(vp, "readouts for the selected craft", any("km/s" in t for t in ro) and any("AU" in t for t in ro)
             and any(("min" in t or " s" in t or " h " in t) for t in ro), " | ".join(ro))
    small = touch_target_audit(page)
    ck.check(vp, "touch targets >= 44px (mission)", not small, ", ".join(small))

    # Speed long-press opens the slider.
    b = page.locator("#hud-speed").bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.mouse.down()
    page.wait_for_timeout(700)
    page.mouse.up()
    vis = page.locator("#speed-pop").is_visible()
    sp0 = state(page)["speed"]
    page.evaluate("(() => { const r = document.getElementById('speed-range'); r.value = 300; r.dispatchEvent(new Event('input', {bubbles: true})); })()")
    ck.check(vp, "speed long-press -> slider", vis and state(page)["speed"] != sp0, f"{sp0:.4g} -> {state(page)['speed']:.4g}")
    shot("speed")
    page.keyboard.press("Escape")
    page.mouse.click(5, vb["y"] + vb["height"] - 5) if kind == "desktop" else None

    if kind == "landscape":
        sel0 = state(page)["selectedFlight"]
        page.click("#tab-missions")
        page.wait_for_timeout(350)
        opened = state(page)["sheet"] == "half"
        page.mouse.click(vb["x"] + vb["width"] - 60, vb["y"] + vb["height"] * 0.4)
        page.wait_for_timeout(350)
        ck.check(vp, "landscape: drawer closes on an outside tap", opened and state(page)["sheet"] == "peek", f"opened={opened} sheet={state(page)['sheet']} sel={state(page)['selectedFlight']}")
        ck.check(vp, "landscape: that tap only closes the drawer", state(page)["selectedFlight"] == sel0, f"sel={state(page)['selectedFlight']}")

    ck.check(vp, "P3 no console errors", not errors, " | ".join(errors[:3]))
    browser.close()


def run_p4b(p, base, vp, ctx_opts, kind, index, ck):
    """P4b: aka search, mission card, Bodies tab and body card, captions."""
    print(f"[{vp} P4b]")
    browser = p.chromium.launch()
    page = browser.new_context(**ctx_opts).new_page()
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    shot = lambda name: page.screenshot(path=os.path.join(SHOTS, f"p4b-{vp}-{name}.png"))
    page.goto(f"{base}/v2/?nosw=1&date=1979-02-20&flight=voyager_1", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)

    # Chapter captions.
    caps = page.evaluate("window.__v2.chapters().map(c => c.caption)")
    cap_line = page.text_content("#chap-cap") or ""
    titles = page.evaluate("window.__v2.chapters().map(c => c.title)")
    jup = caps[titles.index("Jupiter flyby")]
    ck.check(vp, "chapter captions", all(caps) and page.locator("#chap-cap").is_visible() and "Titan IIIE" in caps[0] and "1979-03" in jup
             and any("Heliopause at 121.6 AU" in c for c in caps),
             f"now: {cap_line} | launch: {caps[0]} | flyby: {jup}")

    # Missions search by aka.
    page.click("#tab-missions")
    page.wait_for_timeout(300)
    for q, key in (("Mariner IV", "mariner_4"), ("MASCOT", "hayabusa2")):
        page.fill("#ms-q", q)
        first = page.locator("#ms-list [data-flight]").first.get_attribute("data-flight")
        akas = page.locator("#ms-list .row-aka").first.text_content() if page.locator("#ms-list .row-aka").count() else ""
        ck.check(vp, f"missions: aka search '{q}' -> {key} first", first == key, f"first={first} {akas}")
    shot("aka-search")

    # Mission card from the row's info button.
    page.click('#ms-list [data-info="hayabusa2"]')
    page.wait_for_selector('#card[data-ready="1"][data-id="hayabusa2"]', timeout=10000)
    ck.check(vp, "mission card opens (info file)", page.locator("#card").is_visible() and not page.locator("#panel-missions").is_visible()
             and len(page.text_content("#card .card-summary")) > 40 and "MASCOT" in page.text_content("#card .card-aka"))
    page.locator("#card summary", has_text="Images").click()
    figs = page.locator("#card figure").count()
    credits = page.locator("#card figure .credit").all_text_contents()
    links = page.locator("#card figure .credit a").count()
    ck.check(vp, "mission card: images with credits and source links", figs >= 1 and len(credits) == figs
             and all("Credit:" in c and "unknown" not in c for c in credits) and links >= figs, f"figs={figs} links={links} {credits[:1]}")
    page.locator("#card summary", has_text="Sources").click()
    ck.check(vp, "mission card: sources", page.locator("#card .links a[href^='http']").count() >= 1)
    page.wait_for_timeout(300)
    shot("mission-card")
    page.keyboard.press("Escape")
    ck.check(vp, "Escape closes the card", not page.locator("#card").is_visible() and page.locator("#panel-missions").is_visible())

    # Selection strip info button -> mission card of the selected flight.
    page.click("#sel-info")
    page.wait_for_selector('#card[data-ready="1"][data-id="voyager_1"]', timeout=10000)
    ck.check(vp, "selection strip opens the mission card", page.locator("#card summary", has_text="Chapters").count() == 1)

    # Bodies tab.
    page.click("#tab-bodies")
    page.wait_for_selector("#bodies-list[data-count]", timeout=10000)
    names = page.locator("#bodies-list .row-name").all_text_contents()
    planets = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"]
    order_ok = all(n in names for n in planets) and names[0] == "Sun" and [n for n in names if n in planets] == planets \
        and names.index("Titan") > names.index("Saturn") and names.index("Titan") < names.index("Uranus")
    ck.check(vp, "Bodies tab: Sun, planets with their moons, small bodies", order_ok and "Pluto" in names, f"{len(names)} bodies")
    shot("bodies")
    page.click('#bodies-list [data-body="Saturn"]')
    page.wait_for_selector('#card[data-ready="1"][data-id="Saturn"]', timeout=10000)
    here = page.locator("#card .missions-here [data-flight]")
    keys = [here.nth(i).get_attribute("data-flight") for i in range(here.count())]
    exp = [k for k in index["order"] if "Saturn" in index["flights"][k]["derived"]["destinations"] or "Saturn" in index["flights"][k]["derived"]["primaries"]]
    ck.check(vp, "Saturn card: Missions here incl. cassini", "cassini" in keys and sorted(keys) == sorted(exp), f"{keys}")
    page.locator("#card summary", has_text="Images").click()
    ck.check(vp, "Saturn card: image with credit", page.locator("#card figure .credit").count() == 1)
    page.wait_for_timeout(300)
    shot("saturn-card")
    small = touch_target_audit(page)
    ck.check(vp, "touch targets >= 44px (body card)", not small, ", ".join(small))
    page.click('#card [data-system="Saturn"]')
    ck.check(vp, "Saturn card opens the system view", state(page)["scope"] == "system:Saturn" and qs(page).get("scope") == ["Saturn"])
    page.wait_for_timeout(600)
    shot("saturn-system")
    # Earth has a system view too.
    page.evaluate("window.__v2.cards.openBody('Earth')")
    page.wait_for_selector('#card[data-ready="1"][data-id="Earth"]', timeout=10000)
    ck.check(vp, "Earth card offers the Earth system view", page.locator('#card [data-system="Earth"]').count() == 1)

    # Route popover "open card" -> body card.
    r = page.evaluate("window.__v2.tap({x: 140, y: 180, hits: [{kind: 'body', key: 'Jupiter', distPx: 1}]})")
    page.locator("#tap-pop button", has_text="card").click()
    page.wait_for_selector('#card[data-ready="1"][data-id="Jupiter"]', timeout=10000)
    ck.check(vp, "route popover opens the body card", r == "route" and state(page)["selectedFlight"] == "voyager_1")

    # Learn and More.
    page.click("#tab-learn")
    ck.check(vp, "Learn: planned lessons marked coming", page.locator(".lessons li").count() == 8 and page.locator(".lessons em").first.text_content() == "coming")
    page.click("#tab-more")
    ck.check(vp, "More: sources link, Display button, About", page.locator('#panel-more a[href="../sources.html"]').count() == 1
             and "orbital mechanics" in page.text_content("#panel-more .about"))
    page.click("#more-display")
    ck.check(vp, "More: Display options opens the menu", page.locator("#display-menu").is_visible())
    shot("more")
    ck.check(vp, "P4b no console errors", not errors, " | ".join(errors[:3]))
    browser.close()


def run_plain_boot(p, base, ck):
    """/v2/ with no parameters: boots at today, playing; URL gets a date."""
    print("[plain /v2/]")
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 412, "height": 915})
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    d0 = state(page)["days"]
    page.wait_for_timeout(1500)
    s = state(page)
    ck.check("plain", "boots playing at today", s["playing"] and s["days"] > d0, f"advanced {s['days'] - d0:.2f} d")
    ck.check("plain", "URL carries the date while playing", url_date(page) is not None, url_date(page) or "")
    ck.check("plain", "no console errors", not errors, " | ".join(errors[:3]))
    b.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    index = load_index()
    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ck = Checker()
    boot = {}
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/v2/data/manifest.json", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        with sync_playwright() as p:
            try:
                run_plain_boot(p, base, ck)
            except Exception as e:
                ck.check("plain", "ran without exceptions", False, repr(e)[:300])
            for vp, opts, kind in VIEWPORTS:
                try:
                    run_viewport(p, base, vp, opts, kind, index, ck, boot)
                except Exception as e:  # keep going: report the other viewports
                    ck.check(vp, "ran without exceptions", False, repr(e)[:300])
                try:
                    run_p3(p, base, vp, opts, kind, index, ck)
                except Exception as e:
                    ck.check(vp, "P3 ran without exceptions", False, repr(e)[:300])
                try:
                    run_p4b(p, base, vp, opts, kind, index, ck)
                except Exception as e:
                    ck.check(vp, "P4b ran without exceptions", False, repr(e)[:300])
    finally:
        srv.terminate()
        srv.wait()

    if boot:
        print(f"\nBoot transfer until load: {boot['n']} responses, {boot['raw'] / 1024:.1f} KB raw "
              f"(http.server sends no gzip); gzip -9 estimate {boot['gz'] / 1024:.1f} KB")
        for path, n, g in boot["files"]:
            print(f"  {g / 1024:6.1f} KB gz  {n / 1024:7.1f} KB raw  {path}")
    failed = [r for r in ck.results if not r[2]]
    print(f"\n{len(ck.results) - len(failed)}/{len(ck.results)} checks passed; screenshots in {os.path.relpath(SHOTS, REPO)}/")
    for vp, name, _, d in failed:
        print(f"FAIL [{vp}] {name} {d}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
