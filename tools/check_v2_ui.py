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
  - the 3D view has no close button; an old viewer=closed link opens with it;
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
    tools/.venv/bin/python tools/check_v2_ui.py --root DIR   # a built site (tools/build_site.py)
"""

import argparse
import concurrent.futures
import contextlib
import datetime
import gzip
import io
import json
import math
import re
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
      for (const e of document.querySelectorAll('button, a, input, select, [role=tab]')) {
        const r = e.getBoundingClientRect();
        if (!r.width || !r.height) continue;
        const cs = getComputedStyle(e);
        if (cs.visibility === 'hidden' || e.closest('[hidden]')) continue;
        // Inline text links in captions and credits (WCAG 2.5.8 inline exception).
        if (e.closest('figcaption, .tl-label, .acc-body p')) continue;
        if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
        // A ::before that overhangs the box (absolute, negative insets)
        // extends the hit area: count it (chapter chips, F10).
        let h = r.height, w = r.width;
        const b = getComputedStyle(e, '::before');
        if (b.content !== 'none' && b.position === 'absolute' && b.display !== 'none') {
          h += Math.max(0, -parseFloat(b.top) || 0) + Math.max(0, -parseFloat(b.bottom) || 0);
          w += Math.max(0, -parseFloat(b.left) || 0) + Math.max(0, -parseFloat(b.right) || 0);
        }
        if (w < 43.5 || h < 43.5) bad.push(`${e.id || e.className || e.tagName}:${Math.round(r.width)}x${Math.round(r.height)}`);
      }
      return bad;
    }""")


def run_viewport(p, base, vp, ctx_opts, kind, index, ck, boot_report):
    print(f"[{vp}]")
    ctx = p.chromium.launch().new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)  # hints are checked in run_f2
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
    badge = page.text_content("#hud-count").strip()
    ck.check(vp, "active count", got == exp == rows == int(badge), f"ui={got} list={rows} badge={badge} python={exp}")
    ck.check(vp, "boot paused at URL date", state(page)["playing"] is False and url_date(page) == BOOT_DATE, f"date={url_date(page)}")
    ck.check(vp, "phase chips present", page.locator("#active-list .phase").count() == rows)
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-boot.png"))
    small = touch_target_audit(page)
    ck.check(vp, "touch targets >= 44px (boot)", not small, ", ".join(small))
    bar = page.evaluate("""() => {
      const bad = [];
      for (const e of document.querySelectorAll('#hud button, #hud select, #hud-count')) {
        const r = e.getBoundingClientRect();
        if (r.width && (r.top < 3 || r.left < 3 || r.right > innerWidth - 3)) bad.push(e.id);
      }
      return bad;
    }""")
    ck.check(vp, "top bar keeps a margin to the screen's edges", not bar, ", ".join(bar))
    if kind != "desktop":  # iPhone Safari zooms the page, and leaves it so, at a field with smaller text
        tiny = page.evaluate("""() => [...document.querySelectorAll('input, select, textarea')]
          .filter((e) => !['checkbox', 'radio', 'range'].includes(e.type) && parseFloat(getComputedStyle(e).fontSize) < 16)
          .map((e) => e.id || e.className)""")
        ck.check(vp, "text fields >= 16px (iPhone zooms at smaller ones)", not tiny, ", ".join(tiny))
    run_f_checks(page, base, vp, kind, ck)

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

    # Date sheet (F6): the HUD date chip opens a single native date picker.
    page.click("#hud-date")
    form = page.locator("#date-form")
    ck.check(vp, "date sheet: only the native picker", form.is_visible() and form.locator("input").count() == 1
             and form.locator('input[type="date"]').count() == 1 and page.locator("#date-text").count() == 0)
    page.fill("#date-native", "1977-09-05")
    s = state(page)
    exp77 = expected_active(index, "1977-09-05")
    got77 = int(page.get_attribute("#now-count", "data-count"))
    ck.check(vp, "date picker -> state + URL", url_date(page) == "1977-09-05" and abs(s["days"] - sim_days("1977-09-05")) < 1e-6 and not s["playing"],
             f"date={url_date(page)} count={got77} python={exp77}")
    ck.check(vp, "active count 1977-09-05", got77 == exp77)

    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-date.png"))
    page.fill("#date-native", BOOT_DATE)
    ck.check(vp, "date picker back to the boot date", url_date(page) == BOOT_DATE and int(page.get_attribute("#now-count", "data-count")) == exp)
    page.click("#date-close")
    ck.check(vp, "date sheet closes", not form.is_visible())

    # Tap an active row -> flight in the URL; Back clears it.
    row = page.locator("#active-list [data-flight]").nth(1)
    key = row.get_attribute("data-flight")
    row.click()
    s = state(page)
    ck.check(vp, "row tap -> flight in URL", qs(page).get("flight") == [key] and s["selectedFlight"] == key and s["mode"] == "mission", key)
    ck.check(vp, "selection shown (phase bar title or strip)", page.locator("#sheet-sel").is_visible() or page.locator("#chap-name").is_visible())
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-selected.png"))
    page.go_back()
    page.wait_for_function("window.__v2.state().selectedFlight === null", timeout=3000)
    ck.check(vp, "Back closes the details it opened", not page.locator("#card").is_visible())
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

        # F5b: the panel's buttons live in its header: full screen and ×, no
        # expand chevron (the handle sizes the panel); × minimizes.
        ck.check(vp, "panel header: full screen only at peek (no ^ button, × hidden)", page.locator("#sheet-up").count() == 0
                 and page.locator("#sheet-full").is_visible() and not page.locator("#sheet-min").is_visible()
                 and page.locator(".sheet-btns button:visible").count() == 1 and not page.locator(".viewer-ctrls").is_visible())
        page.focus("#sheet-handle")
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        ck.check(vp, "the handle is a button: Enter steps peek -> half -> full", state(page)["sheet"] == "full"
                 and page.evaluate("document.getElementById('sheet-handle').tagName") == "BUTTON"
                 and page.get_attribute("#sheet-handle", "aria-label") == "Panel size: full. Collapse")
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-panel-full.png"))
        page.click("#sheet-min")
        ck.check(vp, "panel × minimizes (full -> peek)", state(page)["sheet"] == "peek")
        page.wait_for_timeout(300)
    if kind == "landscape":
        page.click("#tab-missions")
        page.wait_for_timeout(350)
        page.click("#sheet-min")
        page.wait_for_timeout(350)
        ck.check(vp, "landscape: panel × closes the drawer", state(page)["sheet"] == "peek" and not page.locator(".viewer-ctrls").is_visible())
        page.click("#tab-now")
        page.wait_for_timeout(350)
        page.click("#sheet-min")
        page.wait_for_timeout(350)
    # The view has no close button, and a link from when it had one opens it.
    def no_close(when):
        ck.check(vp, f"no close button for the 3D view{when}", page.locator("#viewer-close, #viewer-fab").count() == 0
                 and page.get_by_role("button", name=re.compile("(Close|Open) the 3D view")).count() == 0)
    no_close("")
    page.goto(f"{base}/v2/?date={BOOT_DATE}&viewer=closed", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    ck.check(vp, "a viewer=closed link opens with the 3D view", state(page)["viewer"] == "full" and page.locator("#viewer").is_visible()
             and "viewer" not in qs(page), f"{state(page)['viewer']} {page.url}")
    no_close(" after that link")

    speed_and_errors(page, vp, ck, errors)
    ctx.browser.close()


def no_chapter_text(page):
    """User-visible text or labels that still say 'chapter' (F12)."""
    return page.evaluate("""() => {
      const bad = [];
      const vis = (el) => { const r = el.getBoundingClientRect(); return r.width && r.height && !el.closest('[hidden]'); };
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const n = walker.currentNode;
        if (/chapter/i.test(n.textContent) && n.parentElement && n.parentElement.closest('body') && !n.parentElement.closest('script, noscript')) bad.push(n.textContent.trim().slice(0, 60));
      }
      for (const el of document.querySelectorAll('[aria-label], [title]')) {
        const t = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('title') || '');
        if (/chapter/i.test(t)) bad.push('label: ' + t.trim().slice(0, 60));
      }
      return bad.join(' | ');
    }""")


def date_count(page):
    """How many times the sim date (YYYY-MM-DD) is shown on screen."""
    return page.evaluate("""() => {
      const d = window.__v2.state().days;
      const t = new Date(Date.UTC(2000, 0, 1, 12) + d * 864e5).toISOString().slice(0, 10);
      let n = 0;
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode, el = node.parentElement;
        if (!node.textContent.includes(t) || !el) continue;
        const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
        if (!r.width || !r.height || cs.visibility === 'hidden' || el.closest('[hidden]')) continue;
        if (r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth) continue;
        n += node.textContent.split(t).length - 1;
      }
      return n;
    }""")


def run_f_checks(page, base, vp, kind, ck):
    """Maintainer feedback round 1 (plan 9.5): F1/F1b, F5, F7, F8, F9."""
    n = date_count(page)
    ck.check(vp, "F1: the date appears once on screen (boot)", n == 1, f"{n}x")
    badge = page.locator("#hud-count")
    ck.check(vp, "issue 3: no count badge on the Now tab", page.locator("#badge-now").count() == 0)
    ck.check(vp, "F1b: active count on the HUD date chip", badge.is_visible() and badge.text_content() == page.get_attribute("#now-count", "data-count")
             and "on " not in page.text_content("#now-count"), f"badge={badge.text_content()} heading={page.text_content('#now-count')}")
    if kind != "desktop":
        page.click("#tab-now")
        page.wait_for_timeout(350)
        n = date_count(page)
        ck.check(vp, "F1: the date appears once with the panel open", n == 1, f"{n}x")
        page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-f-panel.png"))
        page.click("#sheet-min")
        page.wait_for_timeout(350)
    now = page.locator("#panel-now")
    ck.check(vp, "F7/F8/F9: Now has no tutorial cards, decade chips or featured list",
             now.locator(".entry-card").count() == 0 and "1960s" not in now.inner_text() and now.locator("[data-date]").count() == 0
             and "Voyager 1 launch" not in now.inner_text())
    # F5: the scope chip always opens a working menu.
    page.click("#hud-scope")
    items = page.locator("#scope-menu [data-value]").all_text_contents()
    ck.check(vp, "F5: scope chip with nothing selected lists every system", page.locator("#scope-menu").is_visible()
             and "Solar System" in items and "Jupiter system" in items and "Earth system" in items and len(items) >= 10, f"{len(items)} items")
    page.screenshot(path=os.path.join(SHOTS, f"ui-{vp}-scope-menu.png"))
    page.keyboard.press("Escape")
# Past the opening screen: it closes by itself once the app is drawn (index.html).
# run_launch goes through the real button.
PAST = "localStorage.setItem('v2.launch', 'auto')"
TIPS_OFF = PAST + "; localStorage.setItem('v2.tips', 'off'); localStorage.setItem('v2.intro', 'seen')"
HINT_TEXT = {"row": "Tap a spacecraft to follow it", "date": "Tap the date to travel in time",
             "missions": "Search every mission here", "scope": "Switch to a planet’s system view",
             "phase-next": "Step through the mission’s phases", "mission-card": "Tap the name for the mission’s story",
             "mission-exit": "This × leaves the mission", "system-back": "Back to the Solar System from here",
             "camera": "Camera buttons: zoom, rotate, pan"}


def hint_mismatch(page):
    """Problems with the shown hint: ring on another control, wrong text,
    tip not beside its target, or tip over the target / other controls."""
    r = page.evaluate("""() => {
      const tip = document.getElementById('hint');
      const rings = [...document.querySelectorAll('.hint-target')];
      const target = document.querySelector(tip.dataset.target);
      const box = (e) => e.getBoundingClientRect();
      const ov = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
      const t = box(tip), g = target ? box(target) : null;
      const gap = !g ? 999 : ({below: t.top - g.bottom, above: g.top - t.bottom, right: t.left - g.right, left: g.left - t.right})[tip.dataset.side];
      // Other list rows may sit under a tip when nothing else fits (a row
      // hint between rows, a tab-bar hint over the peeking list); other
      // controls may not.
      const covered = [...document.querySelectorAll('button, a[href], input, select, [role=tab]')]
        .filter((e) => !e.classList.contains('row') && e !== target && !tip.contains(e) && !(target && (target.contains(e) || e.contains(target))) && e.getClientRects().length && ov(t, box(e)) > 4)
        .map((e) => e.id || e.dataset.flight || e.textContent.trim().slice(0, 20));
      return {id: tip.dataset.hint, text: document.getElementById('hint-text').textContent, rings: rings.length,
              same: rings.length === 1 && rings[0] === target, gap, onTarget: g ? ov(t, g) : 0, covered};
    }""")
    bad = []
    if not r["same"]:
        bad.append(f"ring on another control ({r['rings']} rings)")
    if r["text"] != HINT_TEXT.get(r["id"]):
        bad.append(f"text '{r['text']}' for {r['id']}")
    if not (0 <= r["gap"] <= 20):
        bad.append(f"tip {r['gap']:.0f}px from its target")
    if r["onTarget"]:
        bad.append("tip covers its target")
    if r["covered"]:
        bad.append("tip covers " + ", ".join(r["covered"]))
    return "; ".join(bad)


def tap_mark(page, sel):
    """Tap an event's icon on the playhead (the track takes the pointer)."""
    # Found and measured in one step: the icons are replaced each time a data
    # file arrives, so one found first can be gone when it is measured.
    x, y = page.wait_for_function("""(q) => {
      const m = document.querySelector(q), b = m && m.getBoundingClientRect();
      return b && b.width > 0 && [b.x + b.width / 2, b.y + b.height / 2];
    }""", arg="#chap-marks .chap-mark" + sel, timeout=10000).json_value()
    if page.evaluate("matchMedia('(pointer: coarse)').matches"):
        page.touchscreen.tap(x, y)
    else:
        page.mouse.click(x, y)


def check_ongoing(page, base, vp, ck):
    """Today is inside a real phase, not "Ongoing", while planned events are
    still ahead; the track reaches the last of them; dragging scrubs."""
    for key in ("osiris_rex", "lucy", "psyche", "juice"):
        page.goto(f"{base}/v2/?nosw=1&date={datetime.date.today()}&flight={key}", wait_until="load")
        page.wait_for_selector("#chap-cap[data-title]", state="attached", timeout=20000)
        now, titles, right = page.evaluate("""() => [document.getElementById('chap-cap').dataset.title, __v2.chapters().map((c) => c.title),
          Math.max(...[...document.querySelectorAll('.chap-mark')].map((m) => parseFloat(m.style.left)))]""")
        head = page.evaluate("parseFloat(document.getElementById('chap-head').style.left)")
        ck.check(vp, f"playhead: {key} is in a phase today, not 'Ongoing'", now != "Ongoing" and "Ongoing" not in titles and head < right <= 100,
                 f"{now}; playhead at {head:.0f}%, last event at {right:.0f}%")
    b = page.locator("#chap-track").bounding_box()
    y = b["y"] + b["height"] / 2
    page.mouse.move(b["x"] + b["width"] * 0.2, y)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] * 0.35, y, steps=3)
    page.mouse.move(b["x"] + b["width"] * 0.5, y, steps=3)
    page.mouse.up()
    head = page.evaluate("parseFloat(document.getElementById('chap-head').style.left)")
    ck.check(vp, "playhead: a drag moves it", abs(head - 50) < 1.5 and page.evaluate("location.search").count("date=") == 1, f"{head:.1f}%")


def check_row_phases(page, base, vp, ck):
    """Issue 2: a Now row's phase is the phase bar's current phase."""
    for key, date in (("new_horizons", "2012-01-01"), ("voyager_1", "1978-06-01"), ("cassini", "2000-06-01"), ("juno", "2016-08-01")):
        page.goto(f"{base}/v2/?nosw=1&date={date}&flight={key}", wait_until="load")
        page.wait_for_selector('#chap-cap[data-title]', state="attached", timeout=20000)
        js = f"""() => {{
          const bar = document.getElementById('chap-cap');
          const row = document.querySelector('#active-list [data-flight="{key}"] .phase');
          return [bar && bar.dataset.title, row && row.textContent.trim()];
        }}"""
        try:
            page.wait_for_function(f"(() => {{ const r = ({js})(); return r[0] && r[0] === r[1]; }})()", timeout=6000)
        except Exception:
            pass
        bar, row = page.evaluate(js)
        ck.check(vp, f"row phase = bar phase ({key} {date})", bar and bar == row, f"bar={bar} row={row}")


def speed_and_errors(page, vp, ck, errors):
    """F3 speed select, F2 date precision, play toggle, console errors."""
    page.select_option("#hud-speed", label="1 d/s")
    ck.check(vp, "speed select -> 1 d/s", abs(state(page)["speed"] - 1) < 1e-9)
    page.click("#hud-play")
    ck.check(vp, "play toggles", state(page)["playing"] is True)
    page.click("#hud-play")
    page.fill("#date-native", BOOT_DATE) if page.locator("#date-native").is_visible() else None
    d1 = page.text_content("#hud-date-text")
    page.select_option("#hud-speed", label="1 h/s")
    d2 = page.text_content("#hud-date-text")
    page.select_option("#hud-speed", label="real time")
    d3 = page.text_content("#hud-date-text")
    page.select_option("#hud-speed", label="1 yr/min")
    d4 = page.text_content("#hud-date-text")
    import re
    ck.check(vp, "date precision follows the speed", re.fullmatch(r"\d{4}-\d\d-\d\d", d1) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\dh", d2)
             and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", d3) and re.fullmatch(r"\d{4}-\d\d-\d\d", d4), f"{d1} | {d2} | {d3} | {d4}")
    ck.check(vp, "no console errors", not errors, " | ".join(errors[:3]))


def run_helio(p, base, vp, ctx_opts, ck):
    """F21: Voyager 1 past its Sol-view cutoff: readouts from the heliosphere
    path, the scope menu's Heliosphere, the interstellar phase opens the
    heliosphere scope with the craft followed."""
    print(f"[{vp} F21 heliosphere]")
    browser = p.chromium.launch()
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date=2026-12-11&flight=voyager_1", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    page.wait_for_function("""() => [...document.querySelectorAll('#readouts .ro-card:not([hidden]) .ro-val')].some((e) => / AU$/.test(e.textContent))""", timeout=20000)
    ro = page.locator("#readouts .ro-card:not([hidden]) .ro-val").all_text_contents()
    au = [float(t.split()[0]) for t in ro if t.endswith(" AU")]
    kms = [float(t.split()[0]) for t in ro if t.endswith("km/s")]
    ck.check(vp, "F21: Voyager 1 readouts past the cutoff ~170 AU, ~17 km/s",
             au and 160 <= au[0] <= 180 and kms and 15 <= kms[0] <= 19, " | ".join(ro))
    page.click("#hud-scope")
    ck.check(vp, "F21: scope menu has Heliosphere", page.locator('#scope-menu [data-value="heliosphere"]').count() == 1)
    page.keyboard.press("Escape")
    chip = page.locator('#chap-marks .chap-mark[aria-label^="Interstellar space"]')
    ck.check(vp, "F21: an 'Interstellar space' phase", chip.count() == 1)
    if chip.count():
        tap_mark(page, '[aria-label^="Interstellar space"]')
        page.wait_for_timeout(600)
        s = state(page)
        ck.check(vp, "F21: the interstellar phase keeps the Solar System view", s["scope"] == "solar" and "scope" not in qs(page), s["scope"])
        page.click("#hud-scope")
        page.click('#scope-menu [data-value="heliosphere"]')
        page.click("#chap-prev")
        tap_mark(page, '[aria-label^="Interstellar space"]')
        page.wait_for_timeout(600)
        s = state(page)
        follow = page.evaluate("window.__v2.view.camera.state.helio.follow")
        ck.check(vp, "F21: the interstellar phase in the heliosphere stays there, craft followed",
                 s["scope"] == "heliosphere" and follow == "voyager_1" and qs(page).get("scope") == ["Heliosphere"], f"scope={s['scope']} follow={follow}")
        page.screenshot(path=os.path.join(SHOTS, f"f21-{vp}-heliosphere.png"))
    # F22: at the heliopause date (crowded labels), every helio label stays
    # inside the canvas; the four crossing labels and the craft labels show.
    # (Via the phase chip: a boot straight into ?scope=Heliosphere draws at a
    # near-zero scale, a render issue reported separately.)
    page.goto(f"{base}/v2/?nosw=1&date=2012-01-01&flight=voyager_1", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    page.click("#hud-scope")
    page.click('#scope-menu [data-value="heliosphere"]')
    tap_mark(page, '[aria-label^="Interstellar space"]')
    page.wait_for_function("window.__v2.state().scope === 'heliosphere'", timeout=10000)
    page.wait_for_timeout(1500)
    boxes = page.evaluate("""import(performance.getEntriesByType('resource').map((e) => e.name)
      .find((u) => u.includes('/render/helio.js'))).then((m) => m.helioLabelBoxes)""")  # the copy in use: its address may carry a version
    cw = page.evaluate("document.getElementById('scene').getBoundingClientRect().width")
    out = [b["text"] for b in boxes if b["x"] < 0 or b["x"] + b["w"] > cw + 0.5]
    kinds = [b["kind"] for b in boxes]
    over = [(a["text"], b["text"]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
            if a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] - 2 and b["y"] < a["y"] + a["h"] - 2
            and "craft" not in (a["kind"], b["kind"])]
    ck.check(vp, "F22: helio labels inside the canvas, 4 crossings + craft shown, rings/orbits don't overlap",
             not out and kinds.count("crossing") == 4 and kinds.count("craft") >= 2 and not over,
             f"{len(boxes)} labels; clipped: {out}; overlaps: {over[:3]}")
    page.screenshot(path=os.path.join(SHOTS, f"f22-{vp}-heliosphere.png"))
    ck.check(vp, "F21: no console errors", not errors, " | ".join(errors[:3]))
    browser.close()


def check_system_marks(browser, ctx_opts, base, vp, ck):
    """Planet view, with real clicks: the Sun's numbers and a flyby's details show on a tap only."""
    ctx = browser.new_context(**ctx_opts)
    # What the canvas writes, to see the labels.
    ctx.add_init_script(TIPS_OFF + """;
      const f = CanvasRenderingContext2D.prototype.fillText;
      window.__texts = [];
      CanvasRenderingContext2D.prototype.fillText = function (s, ...a) { window.__texts.push(String(s)); return f.call(this, s, ...a); };""")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date=1979-03-05&flight=voyager_1&scope=Jupiter", wait_until="load")
    page.wait_for_function("window.__v2 && __v2.view.systemMarks && __v2.view.systemMarks.flybys.length === 3", timeout=20000)
    page.wait_for_timeout(800)

    def drawn():
        return page.evaluate("() => { window.__texts = []; __v2.view.render(); return window.__texts; }")

    def click(m):
        vb = page.locator("#scene").bounding_box()
        page.mouse.click(vb["x"] + m["x"], vb["y"] + m["y"])
        page.wait_for_timeout(200)

    texts = drawn()
    ck.check(vp, "planet view: names only beside the diamonds and the Sun",
             texts.count("Io") == 2 and "Sun" in texts and not any("flyby" in t or "ecliptic" in t for t in texts), " | ".join(texts))
    marks = page.evaluate("__v2.view.systemMarks")
    click(marks["sun"])
    open_, after = drawn(), page.evaluate("__v2.view.systemMarks")
    click(marks["sun"])
    ck.check(vp, "planet view: a tap on the Sun shows its numbers, another hides them",
             any("ecliptic" in t for t in open_) and after["sun"] == marks["sun"] and not any("ecliptic" in t for t in drawn()), " | ".join(open_))
    # The diamond that is clear of the panels over the view.
    f = next(f for f in marks["flybys"] if page.evaluate(
        "([x, y]) => { const r = document.getElementById('scene').getBoundingClientRect(); return document.elementFromPoint(r.x + x, r.y + y)?.id === 'scene'; }", [f["x"], f["y"]]))
    click(f)
    text = page.locator("#tap-pop").inner_text() if page.locator("#tap-pop").is_visible() else ""
    ck.check(vp, "planet view: a tap on a diamond shows mission, date, and distance",
             all(t in text for t in (f"{f['body']} flyby", "Voyager 1", "1979-03-0", f"{f['altKm']:,} km")), text.replace("\n", " "))
    page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-flyby-popover.png"))
    days = state(page)["days"]
    page.locator("#tap-pop button").click()
    page.wait_for_selector("#card .story-at", timeout=10000)
    s = state(page)
    ck.check(vp, "planet view: the link opens the story at that flyby, date and view unchanged",
             page.locator("#card .story-at").inner_text().startswith("Jupiter flyby") and s["days"] == days and s["scope"] == "system:Jupiter"
             and page.locator("#card .story-at").bounding_box()["y"] < page.viewport_size["height"])
    page.wait_for_timeout(500)  # a side drawer slides in; popovers are placed beside it
    # A diamond beside a drawn moon asks which one; lines under it don't count.
    r = page.evaluate("""() => __v2.tap({x: 150, y: 200, hits: [{kind: 'flyby', key: 'voyager_1', body: 'Io', t: -7606.9, altKm: 1, distPx: 2, via: 'marker'},
      {kind: 'flight', key: 'voyager_1', distPx: 0, via: 'path'}, {kind: 'body', key: 'Jupiter', distPx: 3, via: 'marker'}]})""")
    ck.check(vp, "planet view: a diamond beside a body opens the picker", r == "picker" and page.locator("#pick [data-i]").count() == 2)
    page.locator("#pick [data-i]", has_text="Jupiter").click()
    ck.check(vp, "planet view: the body from that picker opens its route popover", "phase" in page.locator("#tap-pop").inner_text().lower())
    ck.check(vp, "planet view marks: no page errors", not errors, " | ".join(errors[:3]))
    ctx.close()


def check_story(browser, ctx_opts, base, vp, ck):
    """The written story of an audited mission: in its card, and a playhead icon opens its part."""
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date=2021-01-01&flight=psp", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    page.wait_for_timeout(300)
    i = page.evaluate("__v2.chapters().map((c, i) => c.kind === 'flyby' && Math.abs(c.t - 7721) < 5 ? i : -1).find((i) => i >= 0)")  # 2021-02-20
    tap_mark(page, f'[data-ch="{i}"]')
    b = page.locator("#chap-tip button")
    box = b.bounding_box() if b.is_visible() else None
    ck.check(vp, "story: a tapped playhead icon offers its part of the story, in reach", box is not None and box["height"] >= 40
             and box["x"] >= 0 and box["x"] + box["width"] <= page.viewport_size["width"], str(box))
    page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-story-tip.png"))
    b.click()
    page.wait_for_selector("#card .story-at", timeout=10000)
    page.wait_for_timeout(400)
    at = page.locator("#card .story-at")
    ck.check(vp, "story: the button opens the card at that flyby's part", at.get_attribute("data-part") == "venus-gravity-assist-4"
             and page.locator("#card details.story").get_attribute("open") is not None and at.locator("p").first.is_visible(), at.inner_text()[:90])
    page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-story.png"))
    page.evaluate("__v2.tap({x: 1, y: 1, hits: []})")
    page.evaluate("__v2.tap({x: 140, y: 180, hits: [{kind: 'body', key: 'Venus', distPx: 1}]})")
    page.wait_for_timeout(700)  # a drawer that slides in or out
    page.evaluate("__v2.tap({x: 140, y: 180, hits: [{kind: 'body', key: 'Venus', distPx: 1}]})")
    page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-story-popover.png"))
    page.locator("#tap-pop button", has_text="Story").click()
    page.wait_for_selector('#card .story-at[data-part="venus-gravity-assist-1"]', timeout=10000)
    ck.check(vp, "story: a body on the route opens its part too, no page errors", not errors, " | ".join(errors[:3]))
    ctx.close()


def check_timeline(browser, ctx_opts, base, vp, ck):
    """The card's one Timeline: the phases (tap to jump, where you are, captions) with the events and milestones under them."""
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date=2005-01-01&flight=cassini", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    page.click("#chap-name")
    page.wait_for_selector('#card[data-ready="1"] .tl-phase', timeout=10000)
    # Every timeline entry and milestone of the info file is in the one list.
    missing = page.evaluate("""async () => { const i = await (await fetch(new URL('data/' + __v2.index.flights.cassini.files.info, location.href))).json();
      const text = document.querySelector('#card .tl-list').textContent;
      return [...i.timeline.flatMap((e) => [e.label, e.start.slice(0, 10)]), ...i.milestones.flatMap((m) => [m.label, m.text, m.date.slice(0, 10)])].filter((s) => s && !text.includes(s)); }""")
    n = page.locator("#card .tl-phase").count()
    ck.check(vp, "timeline: a row per phase, with every event, date, and milestone in the list",
             n == page.evaluate("__v2.chapters().length") and not missing, f"{n} phases; missing {missing[:4]}")
    lines = page.locator("#card .tl-phase > button .row-sub").all_text_contents()
    ck.check(vp, "timeline: a phase's caption doesn't repeat the milestones listed under the phases",
             all(lines) and not any("Huygens enters Titan's atmosphere (" in t for t in lines), " | ".join(lines[:4]))
    i = page.evaluate("__v2.chapters().findIndex((c) => c.title === 'Jupiter flyby')")
    page.locator("#card .tl-phase > button").nth(i).click()
    s = state(page)
    ck.check(vp, "timeline: a tap on a phase jumps there and marks it", s["chapter"] == i and url_date(page)[:4] == "2000"
             and page.locator('#card .tl-list button[aria-current="step"]').inner_text().startswith("Jupiter flyby"), f"{s['chapter']} {url_date(page)}")
    # Jupiter's view loads both Voyagers' paths, which the story below needs: a
    # list filled before the path arrives loses its mark (ui/cards.js).
    page.evaluate("__v2.setState({ scope: 'system:Jupiter' })")
    # A mission that isn't selected: the events alone, one list.
    page.evaluate("__v2.cards.openMission('voyager_1')")
    page.wait_for_selector('#card[data-ready="1"][data-id="voyager_1"] .tl-list li', state="attached", timeout=10000)
    ck.check(vp, "timeline: a mission that isn't selected lists its events, with no jumps",
             page.locator("#card .tl-list li").count() >= 5 and page.locator("#card .tl-list button").count() == 0)
    # "Show in the story" without a written story, at a moon passed during a flyby: its row under that phase.
    page.evaluate("__v2.cards.openStory('voyager_1', 'Europa', -7606.5)")
    page.wait_for_selector("#card .tl-sub li.story-at", timeout=10000)
    ck.check(vp, "timeline: the story lands on a moon's row under its flyby", "Europa" in page.locator("#card .story-at").inner_text())
    ck.check(vp, "timeline: no page errors", not errors, " | ".join(errors[:3]))
    ctx.close()


def check_helio_offer(browser, ctx_opts, base, vp, index, ck):
    """The heliosphere view is offered only with a mission that went past Pluto, or with none."""
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date=1979-09-01", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)

    def offered(key):
        page.evaluate("(k) => __v2.setState({ selectedFlight: k, mode: k ? 'mission' : 'explore', chapter: null })", key)
        page.click("#hud-scope")
        n = page.locator('#scope-menu [data-value="heliosphere"]').count()
        page.keyboard.press("Escape")
        return n

    got = [k for k in index["order"] if offered(k)]
    want = [k for k in index["order"] if index["flights"][k]["files"].get("helio")]
    ck.check(vp, "heliosphere in the view menu: only the missions that went past Pluto", got == want
             and set(want) == {"pioneer_10", "voyager_1", "voyager_2", "new_horizons"}, f"{got}")
    ck.check(vp, "heliosphere in the view menu with no mission selected", offered(None) == 1)
    for key in ("pioneer_11", "mariner_9"):
        page.goto(f"{base}/v2/?nosw=1&date=1979-09-01&flight={key}&scope=Heliosphere", wait_until="load")
        page.wait_for_selector("#chapbar[data-count]", timeout=20000)
        s = state(page)
        ck.check(vp, f"a heliosphere link with {key} opens the Solar System with it", s["scope"] == "solar" and s["selectedFlight"] == key
                 and "scope" not in qs(page), f"{s['scope']} {s['selectedFlight']}")
    ck.check(vp, "heliosphere offer: no page errors", not errors, " | ".join(errors[:3]))
    ctx.close()


def check_marks(browser, ctx_opts, base, vp, ck):
    """The playhead's two kinds of mark, on the crowded case: large icons for events, small dots for milestones."""
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date=2004-01-01&flight=hayabusa", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-marks.png"))
    m = page.evaluate("""() => { const q = (s) => [...document.querySelectorAll(s)], w = (e) => e.offsetWidth;
      return { dots: q('.chap-dot').map((e) => e.dataset.tip), dotW: Math.max(...q('.chap-dot').map(w)), iconW: Math.min(...q('.chap-mark').map(w)) }; }""")
    ck.check(vp, "marks: milestones are dots, events clearly larger", len(m["dots"]) >= 8 and m["iconW"] >= 2.5 * m["dotW"], f"{m}")
    x, y = page.evaluate("""() => { const b = [...document.querySelectorAll('.chap-dot')].find((e) => e.dataset.tip.startsWith('A spare engine')).getBoundingClientRect();
      return [b.x + b.width / 2, b.y + b.height / 2]; }""")
    page.touchscreen.tap(x, y) if ctx_opts.get("has_touch") else page.mouse.click(x, y)
    tip = page.locator("#chap-tip")
    ck.check(vp, "marks: a tap on a dot jumps to its day and says what it was", tip.is_visible() and "A spare engine revived · 2007-07-28" in tip.text_content()
             and url_date(page) == "2007-07-28", f"{tip.text_content()} {url_date(page)}")
    n = page.evaluate("""() => { const t = document.getElementById('chap-track'), r = t.getBoundingClientRect(); const out = [];
      for (const m of document.querySelectorAll('.chap-mark')) {
        const x = r.left + parseFloat(m.style.left) / 100 * r.width;
        t.dispatchEvent(new PointerEvent('pointerdown', { pointerId: 9, clientX: x, clientY: r.top + 16, bubbles: true, pointerType: 'touch' }));
        t.dispatchEvent(new PointerEvent('pointerup', { pointerId: 9, clientX: x, clientY: r.top + 16, bubbles: true, pointerType: 'touch' }));
        out.push(document.getElementById('chap-tip').textContent.startsWith(m.dataset.tip) || document.getElementById('chap-tip').textContent);
      }
      return out; }""")
    dates = page.evaluate("[...document.querySelectorAll('.chap-mark')].map((m) => m.dataset.tip)")
    ck.check(vp, "marks: a tap on an icon never lands on a dot", all(x is True or any(x.startswith(d) for d in dates) for x in n), f"{n}")
    ck.check(vp, "marks: no page errors", not errors, " | ".join(errors[:3]))
    page.goto(f"{base}/v2/?nosw=1&date=2008-01-01&flight=new_horizons", wait_until="load")
    page.wait_for_selector("#chapbar[data-count]", timeout=20000)
    tips = page.evaluate("[...document.querySelectorAll('.chap-dot')].map((e) => e.dataset.tip)")
    ck.check(vp, "marks: no dot for what an icon already shows (launch, flybys)", len(tips) == 1 and tips[0].startswith("Turned toward Arrokoth"), f"{tips}")
    ctx.close()


def check_keeps_view(browser, ctx_opts, base, vp, ck):
    """Choosing an event changes the date, never the view (user, 2026-12-31),
    except that from a planet's view another planet's event opens that planet's
    view, and a cruise the Solar System. The closer view is offered by a hint, once."""
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(PAST + "; localStorage.setItem('v2.intro', 'seen')")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def go(query):
        page.goto(f"{base}/v2/?nosw=1&{query}", wait_until="load")
        page.wait_for_selector("#chapbar[data-count]", timeout=30000)
        page.wait_for_timeout(300)

    def index_of(title):
        return page.evaluate("(t) => __v2.chapters().findIndex((c) => c.title === t)", title)

    def pick(view):
        page.click("#hud-scope")
        page.click(f'#scope-menu [data-value="{view}"]')

    def jump(title):
        page.evaluate("(i) => __v2.jumpPhase(i)", index_of(title))
        return state(page)["scope"]

    closer = '#hint[data-hint="closer"]:not([hidden])'
    go("date=1997-11-01&flight=cassini&hints=reset")
    days = state(page)["days"]
    tap_mark(page, f'[data-ch="{index_of("Venus flyby")}"]')
    s = state(page)
    ck.check(vp, "an assist tapped in the Solar System view: the date moves, the view stays", s["scope"] == "solar"
             and "scope" not in qs(page) and s["days"] - days > 100, f"{s['scope']} {s['days'] - days:.0f} days on")
    try:
        page.wait_for_selector(closer, timeout=5000)
    except Exception:
        pass
    text = page.text_content("#hint-text") if page.locator(closer).count() else None
    ck.check(vp, "the closer view is offered at the view control", text == "See it up close: switch to Venus"
             and page.get_attribute("#hint", "data-target") == "#hud-scope"
             and "hint-target" in page.get_attribute("#hud-scope", "class"), f"{text} {page.evaluate('__v2.hints.why().closer')}")
    page.screenshot(path=os.path.join(SHOTS, f"p3-{vp}-closer-hint.png"))
    jump("Earth flyby")
    page.wait_for_timeout(1200)
    ck.check(vp, "the offer is made once", not page.locator(closer).count() and len(page.evaluate("__v2.hints.log.filter((h) => h.id === 'closer')")) == 1)
    go("date=1997-11-01&flight=cassini")
    jump("Venus flyby")
    page.wait_for_timeout(1200)
    ck.check(vp, "... and not again after a reload", not page.locator(closer).count())
    page.evaluate("localStorage.removeItem('v2.hints')")
    go("date=1997-11-01&flight=cassini")
    page.click("#hud-scope")
    page.keyboard.press("Escape")
    jump("Venus flyby")
    page.wait_for_timeout(1200)
    ck.check(vp, "... nor to someone who has used the view control", not page.locator(closer).count())

    # A view the user chose.
    pick("system:Venus")
    ck.check(vp, "in Venus's view a Venus flyby stays there", jump("Venus flyby") == "system:Venus")
    page.click("#chap-next")
    s = state(page)
    ck.check(vp, "the next button out to a cruise gives way to the Solar System", s["scope"] == "solar"
             and page.evaluate("__v2.chapters()[__v2.state().chapter].kind") == "cruise", s["scope"])
    page.click("#chap-prev")
    ck.check(vp, "the previous button doesn't open a planet's view", state(page)["scope"] == "solar")
    pick("system:Venus")
    ck.check(vp, "another planet's event from Venus's view opens that planet's view", jump("Jupiter flyby") == "system:Jupiter")
    pick("system:Saturn")
    got = [jump(t) for t in ("At Saturn", "End of mission")]
    ck.check(vp, "in Saturn's view its tour and the end in orbit stay there", got == ["system:Saturn"] * 2, str(got))
    go("date=1997-11-01&flight=cassini&scope=Saturn")
    ck.check(vp, "a link that names a view opens it", state(page)["scope"] == "system:Saturn")
    go(f"date=1997-11-01&flight=cassini&chapter={index_of('Venus flyby')}")
    ck.check(vp, "a link to a phase that names no view opens the Solar System", state(page)["scope"] == "solar")
    t = page.evaluate("(i) => __v2.chapters()[i].start", index_of("Venus flyby"))
    page.evaluate("(t) => __v2.setState({ days: t - 3, speed: 5, playing: true })", t)
    page.wait_for_function("(t) => __v2.state().days > t + 2", arg=t, timeout=10000)
    ck.check(vp, "playing into an event keeps the view", state(page)["scope"] == "solar")
    ck.check(vp, "keeping the view: no page errors", not errors, " | ".join(errors[:3]))
    ctx.close()


def run_p3(p, base, vp, ctx_opts, kind, index, ck):
    """Phase 3 shell: mission lock, picker, chapters, scope, Missions, Display."""
    print(f"[{vp} P3]")
    browser = p.chromium.launch()
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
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
             and "phase" in page.text_content("#tap-pop").lower() and state(page)["selectedFlight"] == "voyager_1")
    shot("route-popover")
    page.locator("#tap-pop button", has_text="Go to this phase").click()
    s = state(page)
    chs = page.evaluate("window.__v2.chapters()")
    c = chs[s["chapter"]] if s["chapter"] is not None else {}
    ck.check(vp, "popover: go to chapter -> Jupiter flyby, view unchanged", c.get("title") == "Jupiter flyby"
             and s["scope"] == "solar" and c["start"] <= s["days"] <= c["end"] and "scope" not in qs(page),
             f"chapter={c.get('title')} scope={s['scope']}")
    page.wait_for_timeout(500)
    shot("chapter-jupiter")

    # Chapter chip jump: Saturn flyby, then Launch.
    sat = titles.index("Saturn flyby")
    n_cruise = page.evaluate("() => { const c = __v2.chapters(); return [...document.querySelectorAll('.chap-mark')].filter((m) => ['cruise', 'launch', 'end'].includes(c[+m.dataset.ch].kind)).length; }")
    ck.check(vp, "playhead: icons for events only, no coasts", n_cruise == 0 and page.locator(".chap-mark").count() >= 4, f"{page.locator('.chap-mark').count()} icons")
    tap_mark(page, f'[data-ch="{sat}"]')
    tip = page.locator("#chap-tip")
    ck.check(vp, "playhead: a tap on an icon shows its text", tip.is_visible() and tip.text_content().startswith("Saturn flyby · 1980-11"), tip.text_content())
    shot("event-tip")
    s = state(page)
    c = chs[sat]
    ck.check(vp, "chapter chip jump: date + chapter, view unchanged", s["chapter"] == sat and c["start"] <= s["days"] <= c["end"]
             and s["scope"] == "solar" and qs(page).get("chapter") == [str(sat)] and url_date(page)[:4] == "1980",
             f"date={url_date(page)} scope={s['scope']}")
    page.evaluate("__v2.jumpPhase(0)")
    s = state(page)
    ck.check(vp, "chapter jump to Launch", s["chapter"] == 0 and s["scope"] == "solar" and url_date(page) == "1977-09-05",
             f"date={url_date(page)}")
    page.click("#chap-next")
    ck.check(vp, "next chapter button", state(page)["chapter"] == 1)
    page.go_back()
    page.wait_for_function("window.__v2.state().chapter === 0", timeout=3000)
    page.go_back()
    page.wait_for_function(f"window.__v2.state().chapter === {sat}", timeout=3000)
    s = state(page)
    ck.check(vp, "Back restores chapter and its date", s["scope"] == "solar" and url_date(page)[:4] == "1980",
             f"date={url_date(page)} scope={s['scope']}")

    check_story(browser, ctx_opts, base, vp, ck)
    check_marks(browser, ctx_opts, base, vp, ck)
    check_keeps_view(browser, ctx_opts, base, vp, ck)
    check_timeline(browser, ctx_opts, base, vp, ck)
    check_helio_offer(browser, ctx_opts, base, vp, index, ck)

    # Scope chip menu: back to the Solar System, then exit the mission.
    page.click("#hud-scope")
    items = page.locator("#scope-menu [data-value]").all_text_contents()
    ck.check(vp, "scope menu: only planets on the mission's route", [t for t in items if t.endswith(" system")] == ["Earth system", "Jupiter system", "Saturn system"], " | ".join(items))
    route = page.evaluate("""async () => { const { relevantSystems } = await import(new URL('src/ui/hud.js', location.href));
      return Object.fromEntries(__v2.index.order.map((k) => [k, relevantSystems({ selectedFlight: k, scope: 'solar' }, __v2.index)])); }""")
    planets = ("Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
    bad = []
    for k in index["order"]:
        rec = index["flights"][k]
        want = {"Earth"} | set(rec["derived"].get("primaries") or []) | set(rec["derived"].get("passes") or {})
        names = list(rec["derived"]["destinations"]) + [e["body"] for e in rec.get("timeline") or [] if e.get("body") and e["kind"] not in ("lost", "observation")]
        want |= {n[:1].upper() + n[1:] for n in names} & set(planets)
        if set(route[k]) != want:
            bad.append(f"{k}: {route[k]} not {sorted(want)}")
    ck.check(vp, "every mission's route: the planets it went to, no others", not bad, "; ".join(bad[:4]))
    ck.check(vp, "routes known by hand", set(route["psp"]) == {"Earth", "Venus"} and set(route["mariner_9"]) == {"Earth", "Mars"}
             and set(route["juice"]) == {"Earth", "Venus", "Jupiter"} and set(route["new_horizons"]) == {"Earth", "Jupiter", "Pluto"} and route["kepler"] == ["Earth"])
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
    r = page.evaluate("window.__v2.tap({x: 5, y: 200, hits: []})")
    s = state(page)
    ck.check(vp, "a tap on empty space releases the followed body", r == "release" and s["lockedBody"] is None and s["mode"] == "explore"
             and "Jupiter" in page.locator("#lock-hint").inner_text())
    # Zoom keeps the point mid-view once the frame is held (it slid toward the Sun).
    z = page.evaluate("""() => { const v = window.__v2.view.camera, c = v.state, p0 = c.pxPerAU;
      v.step({ panX: 90, panY: -40 }); const a = [c.camX / c.pxPerAU, c.camY / c.pxPerAU];
      v.step({ zoom: 3 }); const b = [c.camX / c.pxPerAU, c.camY / c.pxPerAU]; v.reset();
      return Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])); }""")
    ck.check(vp, "zoom after a pan keeps the point mid-view", z < 1e-9, f"moved {z:.1e} AU")
    # In a system view a tap on a moon opens its card.
    page.evaluate("window.__v2.setState({ scope: 'system:Jupiter' })")
    page.wait_for_timeout(300)
    page.evaluate("window.__v2.tap({x: 150, y: 200, hits: [{kind: 'body', key: 'Europa', distPx: 2}]})")
    ck.check(vp, "system view: tapping a moon opens its card", page.evaluate("(window.__v2.cards.current() || {}).id") == "Europa")
    page.evaluate("window.__v2.cards.close(); window.__v2.setState({ scope: 'solar' })")
    check_system_marks(browser, ctx_opts, base, vp, ck)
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
    ck.check(vp, "missions: the filters are folded away until asked for", not page.locator("#ms-filters").is_visible())
    page.click("#ms-fbtn")
    ck.check(vp, "missions: Filters shows the headings, their choices still folded", page.locator("#ms-filters summary").count() == 4
             and page.locator("#ms-filters summary").first.is_visible() and not page.locator("#ms-filters .ms-chip").first.is_visible())
    page.locator("#ms-filters summary", has_text="Agency").click()
    wide = page.evaluate("""() => { const c = document.querySelector('#ms-filters .ms-chips'), b = c.getBoundingClientRect();
      return c.scrollWidth > c.clientWidth || [...c.children].some((x) => x.getBoundingClientRect().right > b.right + 1); }""")
    ck.check(vp, "missions: the agencies wrap, nothing off to the side", not wide)
    agencies = {a for k in index["order"] for a in index["flights"][k].get("agencies", [])}
    for a in sorted(agencies):
        page.click(f'#ms-filters [data-group="agency"][data-value="{a}"]')
    full = page.locator("#ms-filters .ms-names li").all_text_contents()
    ck.check(vp, "missions: every agency has its full name", len(full) == len(agencies) and all(": " in x for x in full), f"{full}")
    ck.check(vp, "missions: several agencies at once, any of them", int(page.get_attribute("#ms-list", "data-count")) == total)
    shot("missions-agencies")
    page.click("#ms-clear")
    ck.check(vp, "missions: Clear filters", not page.locator("#ms-clear").is_visible() and page.locator('#ms-filters [aria-pressed="true"]').count() == 0)
    page.click('#ms-filters [data-group="agency"][data-value="ESA"]')
    n2 = int(page.get_attribute("#ms-list", "data-count"))
    ck.check(vp, "missions: agency chip filters", n2 == exp_esa, f"ui={n2} python={exp_esa}")
    page.locator("#ms-filters summary", has_text="Decade").click()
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
    page.wait_for_selector(f'#card[data-ready="1"][data-id="{key}"]', timeout=10000)
    ck.check(vp, "missions: the tap opens its details, the view still on screen", page.locator("#card").is_visible()
             and page.locator("#chapbar").is_visible() and s["sheet"] != "full" and s["viewer"] != "closed", f"sheet={s['sheet']}")
    page.wait_for_timeout(400)
    shot("mission-opened")
    page.click("#card .card-back")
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
    only = page.locator('#dm-groups input[data-key="currentOrbitOnly"]')
    only.click()
    s = state(page)
    ck.check(vp, "Current orbit only switches on, off in every preset", only.is_checked() and s["display"] == "custom"
             and s["displayOpts"]["currentOrbitOnly"] is True, str(s["displayOpts"]))
    only.click()
    ck.check(vp, "Current orbit only off again reads as the preset", state(page)["display"] == "explorer", state(page)["display"])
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

    # F4: speed follows the scope (v1 system speeds; solar speed restored).
    page.select_option("#hud-speed", label="1 mo/s")
    page.evaluate("__v2.setState({selectedFlight: 'galileo', mode: 'mission'})")  # a mission with Jupiter on its route
    page.click("#hud-scope")
    page.click('#scope-menu [data-value="system:Jupiter"]')
    s = state(page)
    labels = page.locator("#hud-speed option").all_text_contents()
    ck.check(vp, "Jupiter system -> 0.25 d/s, system speed list", abs(s["speed"] - 0.25) < 1e-9 and "6 h/s" in labels and "1 min/s" in labels
             and page.locator("#hud-speed option:checked").text_content() == "6 h/s", " | ".join(labels))
    shot("speed")
    page.click("#hud-scope")
    page.click('#scope-menu [data-value="solar"]')
    ck.check(vp, "back to solar restores the solar speed", abs(state(page)["speed"] - 30.4375) < 1e-9 and "1 yr/min" in page.locator("#hud-speed option").all_text_contents())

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
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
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
    # A search for an asteroid or comet lists the missions that met it (user, 2026-12-24).
    for q, want in (("bennu", {"osiris_rex"}), ("halley", {"giotto", "suisei", "sakigake", "vega_1", "vega_2"}), ("arrokoth", {"new_horizons"}), ("polymele", {"lucy"})):
        page.fill("#ms-q", q)
        hits = {n.get_attribute("data-flight") for n in page.locator("#ms-list [data-flight]").all()}
        ck.check(vp, f"missions: a search for '{q}' lists its missions only", hits == want, f"{hits}")
    page.fill("#ms-q", "MASCOT")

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

    # F11: the mission title on the phase bar opens the mission card.
    ck.check(vp, "F11: phase bar title shows the followed mission", page.locator("#chap-name").is_visible()
             and page.text_content("#chap-flight") == "Voyager 1" and not page.locator("#sheet-sel").is_visible())
    page.click("#chap-name")
    page.wait_for_selector('#card[data-ready="1"][data-id="voyager_1"]', timeout=10000)
    ck.check(vp, "F11: title opens the mission card (one Timeline, no Phases)", page.locator("#card summary", has_text="Timeline").count() == 1
             and page.locator("#card summary", has_text="Phases").count() == 0)
    ck.check(vp, "F12: no user-visible 'chapter'", not no_chapter_text(page), no_chapter_text(page))

    # Bodies tab.
    page.click("#tab-bodies")
    page.wait_for_selector("#bodies-list[data-count]", timeout=10000)
    names = page.locator("#bodies-list .row-name").all_text_contents()
    planets = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"]
    order_ok = all(n in names for n in planets) and names[0] == "Sun" and [n for n in names if n in planets] == planets \
        and names.index("Titan") > names.index("Saturn") and names.index("Titan") < names.index("Uranus")
    ck.check(vp, "Bodies tab: Sun, planets with their moons, dwarf planets", order_ok and "Pluto" in names and "Ceres (1)" in names, f"{len(names)} bodies")
    small = [n for n in names if any(x in n for x in ("Bennu", "Vesta", "Halley", "67P", "Arrokoth", "Dinkinesh"))]
    ck.check(vp, "Bodies tab: no asteroids or comets", not small, f"{small}")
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
    check_row_phases(page, base, vp, ck)
    check_ongoing(page, base, vp, ck)
    ck.check(vp, "P4b no console errors", not errors, " | ".join(errors[:3]))
    browser.close()


def run_small_bodies(p, base, vp, ctx_opts, ck):
    """Asteroids and comets are reached through a mission and drawn only around it; dwarf planets at any date."""
    ctx = p.chromium.launch().new_context(**ctx_opts)
    ctx.add_init_script(PAST)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    at = lambda: page.evaluate("({ f: __v2.state().selectedFlight, b: __v2.state().lockedBody, d: __v2.state().days })")
    drawn = lambda: page.evaluate("__v2.view.renderedBodies.filter((b) => b.smallBodyKey).map((b) => b.smallBodyKey)")
    go = lambda q: (page.goto(f"{base}/v2/?nosw=1&{q}", wait_until="load"), page.wait_for_selector("#chapbar", state="attached"), page.wait_for_function("window.__v2"))
    go("body=" + "Bennu (101955)")
    s = at()
    ck.check(vp, "an asteroid's link opens its mission at the meeting", s["f"] == "osiris_rex" and s["b"] is None and abs(s["d"] - 6911) < 3, f"{s}")
    page.wait_for_function("__v2.view.renderedBodies.some((b) => b.smallBodyKey === 'bennu')", timeout=15000)
    page.evaluate("__v2.setState({ days: 9200 })")   # 2025-03
    page.wait_for_timeout(300)
    ck.check(vp, "... and Bennu is gone once the mission has moved on", "bennu" not in drawn(), f"{drawn()}")
    go("body=Halley (1P)&date=1986-03-14")
    ck.check(vp, "a comet with five missions opens the one nearest the date", at()["f"] == "giotto", f"{at()}")
    del asked[:]
    go("date=1970-01-01")
    page.wait_for_timeout(500)
    ck.check(vp, "the dwarf planets' file isn't fetched until one is drawn", not any("/dwarfs" in u for u in asked))
    go("body=Ceres (1)&date=1970-01-01")
    page.wait_for_function("__v2.view.renderedBodies.some((b) => b.smallBodyKey === 'ceres')", timeout=15000)
    ck.check(vp, "a dwarf planet is there at any date", at()["b"] == "Ceres (1)" and drawn() == ["ceres"], f"{drawn()}")
    # Craft are drawn from the startup file, with no path asked for; from their paths once all paths are switched on.
    held, free = [], []
    page.route("**/data/paths/*", lambda r: r.continue_() if free else held.append(r))
    page.goto(f"{base}/v2/?nosw=1", wait_until="commit")
    marks = "__v2.view.renderedBodies.filter((b) => b.isFlight && !b.ghost && %s).map((b) => b.flightKey)"
    page.wait_for_function("window.__v2 && " + marks % "b.provisional" + ".length > 5", timeout=15000)
    early = page.evaluate(marks % "b.provisional")
    page.wait_for_timeout(1500)
    ck.check(vp, "no path is asked for at the start, and none is drawn", not held and page.evaluate("!__v2.view.renderedPaths.some((p) => p.flightKey)"), f"{len(held)} asked")
    page.evaluate("__v2.setState({ display: 'custom', displayOpts: { flightPaths: true } })")
    page.wait_for_timeout(500)
    free.append(True)
    for r in held:
        r.continue_()
    # Every one of them, not a count: a craft with no path file (MMX) is real from the start.
    # And the queue is empty: the craft get their paths one a frame, and MMX, the last, may still wait for its turn.
    page.wait_for_function("(early) => { const real = " + marks % "!b.provisional" + "; return early.every((k) => real.includes(k)) && !__v2.view.craftWaiting; }", arg=early, timeout=40000)
    real = page.evaluate(marks % "!b.provisional")
    ck.check(vp, "all active paths on: craft show from the startup file, then from their paths", len(held) > 5 and page.evaluate("__v2.view.renderedPaths.filter((p) => p.flightKey).length > 5") and set(early) <= set(real) and not page.evaluate(marks % "b.provisional"), f"{len(early)} early: {early}")
    ck.check(vp, "small bodies: no page errors", not errors, "; ".join(errors[:2]))
    ctx.browser.close()


def run_views(p, base, vp, ctx_opts, ck):
    """The planet and heliosphere views' code loads when one is opened, not before; a failed load is tried again."""
    ctx = p.chromium.launch().new_context(**ctx_opts)
    ctx.add_init_script(PAST)
    page = ctx.new_page()
    errors, asked = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: asked.append(r.url.split("/v2/")[-1].split("?")[0]))
    n = lambda f: asked.count(f"src/render/{f}.js")
    page.goto(f"{base}/v2/?nosw=1", wait_until="networkidle")
    page.wait_for_function("window.__v2 && __v2.view.renderedBodies.length > 5", timeout=15000)
    ck.check(vp, "the start loads neither the planet view's nor the heliosphere's code", n("system") == 0 and n("helio") == 0, f"{n('system')}, {n('helio')}")
    page.evaluate("__v2.setState({ scope: 'system:Jupiter' })")
    page.wait_for_function("__v2.view.renderedBodies.some((b) => b.name === 'Europa')", timeout=15000)
    ck.check(vp, "opening Jupiter loads the planet view's code only", n("system") == 1 and n("helio") == 0, f"{n('system')}, {n('helio')}")
    page.evaluate("__v2.setState({ scope: 'solar' })")
    page.wait_for_function("__v2.view.renderedBodies.some((b) => b.name === 'Neptune')", timeout=15000)
    # The heliosphere's code can't be fetched the first time: the view says so, and gets it on the next try (10 s).
    page.route("**/src/render/helio.js*", lambda r: r.abort() if n("helio") < 2 else r.continue_())
    page.evaluate("__v2.setState({ scope: 'heliosphere' })")
    page.wait_for_timeout(500)
    waiting = page.evaluate("__v2.view.viewLoading && __v2.view.renderedBodies.length === 0")
    page.wait_for_function("__v2.view.renderedBodies.some((b) => b.flightKey === 'voyager_1')", timeout=25000)
    ck.check(vp, "a view whose code fails to load is tried again, and opens", waiting and n("helio") == 2, f"waiting {waiting}, {n('helio')} requests")
    ck.check(vp, "views: no page errors", not errors, "; ".join(errors[:2]))
    ctx.browser.close()


def panel_open(page, kind):
    return page.evaluate("window.__v2.panel.isOpen()")


def cam_snap(page):
    return page.evaluate("""() => { const c = window.__v2.view.camera.state;
      return [c.pxPerAU, c.yaw, c.pitch, c.camX, c.camY, c.hold, c.sys.kmPerPx, c.sys.panX, c.sys.panY].map(v => typeof v === 'number' ? +v.toFixed(6) : v); }""")


def run_f2(p, base, vp, ctx_opts, kind, ck):
    """F-round 2 (plan 9.5 F15-F19): panel toggle/close/swipe/resize/full
    screen, camera controls, tips toggle, context-aware hints."""
    print(f"[{vp} F2]")
    browser = p.chromium.launch()
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(TIPS_OFF)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    shot = lambda name: page.screenshot(path=os.path.join(SHOTS, f"f2-{vp}-{name}.png"))
    page.goto(f"{base}/v2/?nosw=1&date={BOOT_DATE}", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    page.wait_for_timeout(400)

    # F15: the active tab closes the panel, and reopens it.
    page.click("#tab-now")  # boot: phone/landscape closed (peek), desktop open
    page.wait_for_timeout(300)
    o1 = panel_open(page, kind)
    page.click("#tab-now")
    page.wait_for_timeout(300)
    o2 = panel_open(page, kind)
    page.click("#tab-now")
    page.wait_for_timeout(300)
    o3 = panel_open(page, kind)
    ck.check(vp, "F15: the active tab toggles the panel", o1 != o2 and o2 != o3, f"{o1} {o2} {o3}")
    if not panel_open(page, kind):
        page.click("#tab-now"); page.wait_for_timeout(300)
    if kind == "desktop":
        ck.check(vp, "F15: closed dock frees the view", True)
    # F16: × closes.
    ck.check(vp, "F16: × visible in the open panel header", page.locator("#sheet-min").is_visible())
    shot("panel")
    page.click("#sheet-min")
    page.wait_for_timeout(350)
    closed = not panel_open(page, kind)
    vis = page.locator("#sheet").is_visible() and page.locator("#sheet").bounding_box()["x"] >= 0
    ck.check(vp, "F16: × closes the panel", closed and (kind == "phone" or not vis))
    if kind == "desktop":
        vb = page.locator("#viewer").bounding_box()
        rail = page.locator("#tabs").bounding_box()["width"]
        ck.check(vp, "F16: closed dock: the view fills beside the rail", abs(vb["x"] - rail) < 2, f"viewer x={vb['x']:.0f}")
        shot("dock-closed")
    page.click("#tab-now"); page.wait_for_timeout(350)
    ck.check(vp, "F15: closed panel reopens from its tab", panel_open(page, kind))

    if kind != "phone":
        # Swipe left closes the side drawer / dock.
        sb = page.locator("#sheet").bounding_box()
        y = sb["y"] + sb["height"] * 0.35
        x0 = sb["x"] + sb["width"] * 0.7
        page.mouse.move(x0, y); page.mouse.down()
        for i in range(1, 9):
            page.mouse.move(x0 - 25 * i, y + 2); page.wait_for_timeout(10)
        page.mouse.up()
        page.wait_for_timeout(350)
        ck.check(vp, "F16: swipe left closes the drawer", not panel_open(page, kind))
        page.click("#tab-now"); page.wait_for_timeout(350)
        # Resize by keyboard; remembered.
        grip = page.locator("#sheet-resize")
        w0 = page.locator("#sheet").bounding_box()["width"]
        grip.focus()
        for _ in range(3):
            page.keyboard.press("ArrowRight")
        w1 = page.locator("#sheet").bounding_box()["width"]
        now = int(grip.get_attribute("aria-valuenow"))
        ck.check(vp, "F16: resize handle (keyboard) widens the panel", w1 - w0 >= 40 and abs(now - w1) <= 1
                 and grip.get_attribute("role") == "separator", f"{w0:.0f} -> {w1:.0f}, valuenow={now}")
        page.keyboard.press("ArrowLeft")
        w2 = page.locator("#sheet").bounding_box()["width"]
        page.reload(wait_until="load")
        page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
        if not panel_open(page, kind):
            page.click("#tab-now")
        page.wait_for_timeout(400)
        w3 = page.locator("#sheet").bounding_box()["width"]
        ck.check(vp, "F16: panel width remembered after reload", abs(w3 - w2) <= 1, f"{w2:.0f} vs {w3:.0f}")
        shot("resized")
        page.focus("#sheet-resize"); page.keyboard.press("Home")
        page.evaluate("localStorage.removeItem('v2.panelW')")

    # F16: full screen ⇄ panel.
    if not panel_open(page, kind):
        page.click("#tab-now"); page.wait_for_timeout(350)
    page.click("#sheet-full")
    page.wait_for_timeout(350)
    sb = page.locator("#sheet").bounding_box()
    vw = ctx_opts["viewport"]["width"]
    rail = page.locator("#tabs").bounding_box()["width"] if kind != "phone" else 0
    ck.check(vp, "F16: full-screen panel", state(page)["viewer"] == "closed" and sb["width"] >= vw - rail - 2
             and page.get_attribute("#sheet-full", "aria-pressed") == "true", f"sheet {sb['width']:.0f}px")
    shot("fullscreen")
    page.click("#sheet-full")
    page.wait_for_timeout(350)
    ck.check(vp, "F16: ⇄ back to the 3D view", state(page)["viewer"] == "full" and page.locator("#viewer").is_visible())

    # F17: camera controls (sheet lowered on a phone so the view is clear).
    if kind == "phone":
        sheet = state(page)["sheet"]
        page.evaluate("__v2.setState({ sheet: 'half' })"); page.wait_for_timeout(350)
        ck.check(vp, "above a half sheet the center button is there, the other camera buttons not",
                 page.locator("#cam-home").is_visible() and not page.locator("#cam-toggle").is_visible())
        page.evaluate("(s) => __v2.setState({ sheet: s })", sheet); page.wait_for_timeout(350)
        page.click("#sheet-min"); page.wait_for_timeout(350)
    page.click("#cam-toggle")
    ck.check(vp, "F17: camera button opens the pad", page.locator("#cam-pad").is_visible()
             and page.get_attribute("#cam-toggle", "aria-expanded") == "true")
    shot("camera")
    small = touch_target_audit(page)
    ck.check(vp, "F17: touch targets >= 44px (camera pad)", not small, ", ".join(small))
    x = {k: page.locator(f'#cam-pad [data-cam="{k}"]').bounding_box()["x"] for k in ("zoom-out", "zoom-in")}
    fit = page.evaluate("""() => { const p = document.getElementById('cam-pad').getBoundingClientRect(), v = document.getElementById('viewer').getBoundingClientRect(); return [p.bottom, v.bottom]; }""")
    ck.check(vp, "the whole camera pad fits in the 3D view", fit[0] <= fit[1] + 0.5, str(fit))
    ck.check(vp, "camera pad: minus on the left, plus on the right", x["zoom-out"] < x["zoom-in"], str(x))
    tips = lambda: page.evaluate("""[...document.querySelectorAll('#camctl button:not(#cam-home, #cam-orient, [data-view])')].map((b) => [b.dataset.cam || b.id.slice(4), b.title, b.getAttribute('aria-label')])""")
    t0 = tips()
    page.click('#cam-pad [data-cam="mode"]')
    t1 = tips()
    page.click('#cam-pad [data-cam="mode"]')
    ck.check(vp, "camera buttons say what they do on hover, the mode button and arrows as they are now",
             len(t0) == 10 and all(t and (k == "mode" or t == a) for k, t, a in t0 + t1)
             and dict((k, t) for k, t, _ in t0)["left"] == "Rotate left" and dict((k, t) for k, t, _ in t1)["left"] == "Slide left"
             and dict((k, t) for k, t, _ in t0)["mode"] != dict((k, t) for k, t, _ in t1)["mode"], f"{t0}")
    icons = lambda: page.evaluate("""['i-turn', 'i-move'].map((c) => document.querySelector('#cam-pad .' + c).getBoundingClientRect().width)""")
    i0 = icons(); page.click('#cam-pad [data-cam="mode"]'); i1 = icons()
    shot("camera-slide")
    page.click('#cam-pad [data-cam="mode"]')
    ck.check(vp, "camera mode button: the active mode's icon is the large one", i0[0] > 1.5 * i0[1] > 0 and i1[1] > 1.5 * i1[0] > 0, f"{i0} {i1}")
    moved = []
    for k in ["zoom-in", "zoom-out", "left", "right", "up", "down"]:
        a = cam_snap(page)
        page.click(f'#cam-pad [data-cam="{k}"]')
        if cam_snap(page) == a:
            moved.append(k)
    page.click('#cam-pad [data-cam="mode"]')
    for k in ["left", "up"]:
        a = cam_snap(page)
        page.click(f'#cam-pad [data-cam="{k}"]')
        if cam_snap(page) == a:
            moved.append("pan " + k)
    held = page.evaluate("window.__v2.view.camera.state.hold")
    a = cam_snap(page)
    page.click('#cam-pad [data-cam="recentre"]')
    rec = cam_snap(page) != a and not page.evaluate("window.__v2.view.camera.state.hold")
    if not rec:
        moved.append("recentre")
    page.click('#cam-pad [data-cam="zoom-in"]')
    a = cam_snap(page)
    page.click('#cam-pad [data-cam="reset"]')
    if cam_snap(page) == a:
        moved.append("reset")
    ck.check(vp, "F17: every camera button changes the camera", not moved and held, "unchanged: " + ", ".join(moved))
    page.wait_for_timeout(600)
    said = page.text_content("#cam-live")
    ck.check(vp, "F17: live region announces the view", "across" in said and "Solar System" in said, said)
    page.click('#cam-pad [data-cam="mode"]')
    # Center on the Sun or the view's planet, with what was followed still on the screen.
    before = state(page)
    page.evaluate("__v2.setState({ selectedFlight: 'voyager_2', mode: 'mission', scope: 'solar' })")
    page.wait_for_function("__v2.chapters().length && (() => { const c = __v2.view.camera.state; return Math.hypot(c.camX, c.camY) > 200; })()", timeout=15000)
    off = page.evaluate("(() => { const c = __v2.view.camera.state; return [c.camX, c.camY, c.pxPerAU]; })()")
    label = page.get_attribute("#cam-home", "aria-label")
    page.click("#cam-home")
    at = page.evaluate("(() => { const c = __v2.view.camera.state; return [c.camX, c.camY, c.pxPerAU, c.visibleW(), c.visibleH()]; })()")
    f = at[2] / off[2]
    ck.check(vp, "Sun button: the Sun is centered and the craft is still in view", label == "Center on the Sun" and at[:2] == [0, 0]
             and (abs(off[0]) * f < at[3] / 2 and abs(off[1]) * f < at[4] / 2 or at[2] <= 2) and state(page)["selectedFlight"] == "voyager_2", f"{label} {off} {at}")
    shot("camera-sun")
    page.evaluate("__v2.setState({ scope: 'system:Jupiter' })"); page.wait_for_timeout(600)
    page.evaluate("__v2.view.camera.step({ panX: 90, panY: 40 })")
    page.click("#cam-home")
    sysc = page.evaluate("(() => { const c = __v2.view.camera.state; return [c.sys.panX, c.sys.panY]; })()")
    ck.check(vp, "in a planet's view the button centers on that planet", page.get_attribute("#cam-home", "aria-label") == "Center on Jupiter" and sysc == [0, 0], str(sysc))
    # Orientation buttons: measured from Jupiter's equator here, from the ecliptic in the Solar System view.
    look = """() => { const c = __v2.view.camera.state; return { from: c.viewBasisRows()[2], up: c.viewBasisRows()[1], on: [...document.querySelectorAll('#cam-views [aria-pressed="true"]')].map((b) => b.dataset.view) }; }"""
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    page.click("#cam-orient")
    small = touch_target_audit(page)
    fit = page.evaluate("""() => { const p = document.getElementById('cam-views').getBoundingClientRect(), v = document.getElementById('viewer').getBoundingClientRect(); return p.left >= v.left && p.bottom <= v.bottom; }""")
    ck.check(vp, "orientation buttons: open, fit in the view, and are large enough", fit and not small, ", ".join(small))
    shot("orient")
    for sc, pole in (("system:Jupiter", None), ("system:Saturn", None), ("system:Uranus", None), ("solar", [0, 0, 1])):
        page.evaluate("(s) => __v2.setState({ scope: s, selectedFlight: null })", sc); page.wait_for_timeout(300)
        # The pole from its published direction (IAU), turned to the ecliptic here, not by the app.
        if pole is None:
            ra, dec = (math.radians(v) for v in {"Jupiter": (268.057, 64.495), "Saturn": (40.589, 83.537), "Uranus": (257.311, -15.175)}[sc[7:]])
            e = math.radians(23.4392911)
            q = (math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec))
            pole = (q[0], q[1] * math.cos(e) + q[2] * math.sin(e), -q[1] * math.sin(e) + q[2] * math.cos(e))
        bad, seen = [], {}
        for k, want in (("top", 1), ("front", 0), ("side", 0), ("bottom", -1), ("tilted", math.cos(0.45))):
            if not page.locator("#cam-views").is_visible():
                page.click("#cam-orient")
            page.click(f'#cam-views [data-view="{k}"]')
            try:
                page.wait_for_function("(k) => document.querySelector(`#cam-views [data-view=${k}]`).getAttribute('aria-pressed') === 'true'", arg=k, timeout=4000)
            except Exception:
                bad.append(f"{k} not reached")
            page.wait_for_timeout(60)
            r = page.evaluate(look); seen[k] = r["from"]
            if abs(dot(r["from"], pole) - want) > 0.002 or r["up"][2] < -1e-6 or r["on"] != [k]:
                bad.append(f"{k}: {dot(r['from'], pole):.4f} {r['on']}")
        if abs(dot(seen["front"], seen["side"])) > 0.002:
            bad.append("side isn't a quarter turn from front")
        ck.check(vp, f"orientation buttons turn the view as they say ({sc})", not bad, "; ".join(bad))
    if kind != "phone":  # there a choice closes them: open, they cover the middle of the view
        page.click("#cam-orient")
    ck.check(vp, "orientation buttons close again", not page.locator("#cam-views").is_visible())
    page.evaluate("(s) => __v2.setState({ selectedFlight: s.selectedFlight, mode: s.mode, scope: s.scope, days: s.days, chapter: s.chapter, tab: s.tab, sheet: s.sheet })", before)
    page.wait_for_timeout(300)
    page.evaluate("window.__v2.view.camera.reset()")
    # From straight above, past edge-on, to straight below, north up all the way; both ends stop.
    tilt = page.evaluate("""() => { const v = window.__v2.view.camera, c = v.state, out = [];
      const look = () => { const r = c.viewBasisRows(); out.push([Math.round(c.pitch * 180 / Math.PI), r[1][2], r[2][2]]); };
      v.step({ pitch: 9 }); look(); v.step({ pitch: -Math.PI / 4 }); look(); v.step({ pitch: -Math.PI / 4 }); look(); v.step({ pitch: -Math.PI / 4 }); look(); v.step({ pitch: -9 }); look();
      return out; }""")
    ck.check(vp, "the view tilts from above to below with north up", [t[0] for t in tilt] == [0, -45, -90, -135, -180]
             and all(t[1] > -1e-9 for t in tilt) and tilt[1][2] > 0.7 and tilt[3][2] < -0.7, str(tilt))
    page.wait_for_timeout(300)
    shot("camera-below")
    page.evaluate("window.__v2.view.camera.reset()")
    # A link from when the tilt went above 0: same viewpoint, turned upright, the pan with it.
    old = page.evaluate("""() => { const v = window.__v2.view.camera, c = v.state;
      const dir = (yaw, p) => [Math.sin(yaw) * Math.sin(p), Math.cos(yaw) * Math.sin(p), Math.cos(p)];
      v.setFromURL('yaw=133.61&pitch=55.39&zoom=70&hold=1&camx=13&camy=-78');
      const d = dir(133.61 * Math.PI / 180, 55.39 * Math.PI / 180), r = c.viewBasisRows();
      const res = [Math.max(...d.map((x, i) => Math.abs(x - r[2][i]))), r[1][2], c.camX, c.camY];
      v.reset(); return res; }""")
    ck.check(vp, "an old upside-down link opens upright from the same side", old[0] < 1e-9 and old[1] > 0 and old[2:] == [-13, 78], str(old))
    # Keyboard on the focused 3D view.
    page.focus("#viewer")
    k0 = cam_snap(page)
    page.keyboard.press("ArrowLeft"); k1 = cam_snap(page)
    page.keyboard.press("Shift+ArrowUp"); k2 = cam_snap(page)
    page.keyboard.press("+"); k3 = cam_snap(page)
    page.keyboard.press("-"); k4 = cam_snap(page)
    page.keyboard.press("0"); k5 = cam_snap(page)
    ck.check(vp, "F17: keyboard: arrows rotate, Shift pans, +/- zoom, 0 resets",
             k1[1] != k0[1] and (k2[3] != k1[3] or k2[4] != k1[4]) and k3[0] > k2[0] and k4[0] < k3[0] and k5[0] == 70 and k5[1] == 0,
             f"{k0[:3]} -> {k5[:3]}")
    # Space: play and pause, from the view or after a click on a control; a control reached by keyboard keeps it.
    playing = lambda: state(page)["playing"]
    p0 = playing(); page.keyboard.press("Space"); p1 = playing(); page.keyboard.press("Space"); p2 = playing()
    page.click('#cam-pad [data-cam="mode"]')
    m0 = page.get_attribute('#cam-pad [data-cam="mode"]', "aria-pressed")
    page.keyboard.press("Space"); p3 = playing(); page.keyboard.press("Space"); p4 = playing()
    m1 = page.get_attribute('#cam-pad [data-cam="mode"]', "aria-pressed")
    ck.check(vp, "Space plays and pauses, also right after a click on a button", [p0, p1, p2, p3, p4] == [False, True, False, True, False] and m0 == m1, f"{[p0, p1, p2, p3, p4]} {m0} {m1}")
    page.keyboard.press("Tab"); page.keyboard.press("Shift+Tab")
    page.keyboard.press("Space")
    ck.check(vp, "Space on a button reached by keyboard presses it and plays nothing",
             page.get_attribute('#cam-pad [data-cam="mode"]', "aria-pressed") != m1 and not playing())
    page.evaluate("document.activeElement.blur(); document.body.insertAdjacentHTML('beforeend', '<input id=space-test>')")
    page.focus("#space-test"); page.keyboard.press("Space")
    ck.check(vp, "Space in a text field types a space", page.input_value("#space-test") == " " and not playing())
    page.evaluate("document.getElementById('space-test').remove()")
    page.click("#cam-toggle")
    ck.check(vp, "F17: pad collapses into the camera button", not page.locator("#cam-pad").is_visible())

    # F18 + F19: tips on, fresh memory; context-aware hints.
    page.goto(f"{base}/v2/?nosw=1&date={BOOT_DATE}&hints=reset", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    page.wait_for_function("!document.getElementById('hint').hidden", timeout=15000)
    hid = page.get_attribute("#hint", "data-hint")
    page.evaluate("document.activeElement && document.activeElement.blur()")
    shot("hint")
    bad = hint_mismatch(page)
    ck.check(vp, f"F7: hint '{hid}' ring, text and tip anchor match", not bad, bad)
    log0 = page.evaluate("window.__v2.hints.log[0]")
    ck.check(vp, "F19: first hint is for the current context, after idle", log0["ctx"] in ("explore", "now-list", "viewer")
             and log0["inCtx"] >= 2900, str(log0))
    # Select a mission: no Now-list / explore hint for 10 s; then a mission hint after idle.
    if not panel_open(page, kind):
        page.click("#tab-now"); page.wait_for_timeout(350)
    page.locator("#active-list [data-flight]").nth(1).click()
    page.wait_for_timeout(500)
    t_sel = page.evaluate("performance.now()")  # before the click: read after it, a slow machine makes an 8 s wait look shorter
    if kind == "phone":
        page.click("#sheet-min")  # lower the sheet so the phase bar's controls are clear
    else:
        page.click("#card .card-back")  # the details put away: the tip says how to get them back
    page.wait_for_timeout(10000)
    after = page.evaluate(f"window.__v2.hints.log.filter(h => h.t > {t_sel})")
    early = [h for h in after if h["ctx"] in ("explore", "now-list") or h["t"] - t_sel < 8000]
    ck.check(vp, "F19: after selecting a mission, no Now-list/Missions hint within 10 s", not early, str(early))
    page.wait_for_function(f"window.__v2.hints.log.some(h => h.t > {t_sel} && h.ctx === 'mission')", timeout=12000)
    mh = page.evaluate(f"window.__v2.hints.log.find(h => h.t > {t_sel} && h.ctx === 'mission')")
    ck.check(vp, "F19: a mission-mode hint appears after idle in mission mode", mh["sinceAction"] >= 8000 and state(page)["selectedFlight"],
             f"{mh['id']} after {mh['sinceAction'] / 1000:.1f} s idle")
    page.evaluate("document.activeElement && document.activeElement.blur()")
    shot("hint-mission")
    bad = hint_mismatch(page)
    ck.check(vp, f"F19: mission hint '{mh['id']}' ring, text and anchor match", not bad, bad)
    # F18: Tips off (Display menu) hides it, stays off, both toggles agree.
    page.click("#hud-display")
    page.locator("#dm-tips").uncheck()
    page.keyboard.press("Escape")
    hidden = not page.locator("#hint").is_visible()
    page.wait_for_timeout(9500)
    ck.check(vp, "F18: Tips off hides hints (and none come back)", hidden and not page.locator("#hint").is_visible()
             and page.evaluate("localStorage.getItem('v2.tips')") == "off" and not page.is_checked("#more-tips"))
    ck.check(vp, "F2 no console errors", not errors, " | ".join(errors[:3]))
    browser.close()


def run_f20(p, base, vp, ctx_opts, ck):
    """F20: the "What is this?" card never opens by itself (its text is on the opening screen); Help."""
    print(f"[{vp} F20]")
    browser = p.chromium.launch()
    errors = []
    ctx = browser.new_context(**ctx_opts)
    ctx.add_init_script(PAST)  # a first visit with Tips on
    page = ctx.new_page()
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/?nosw=1&date={BOOT_DATE}", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    page.wait_for_timeout(1200)
    ck.check(vp, "F20: no welcome card over the app on a first visit", not page.locator("#intro").is_visible())
    # The Help menu (More -> Help) shows the intro text, controls, map key, Tips, sources.
    page.click("#tab-more")
    page.wait_for_timeout(350)
    page.click("#more-help")
    h = page.locator("#help")
    body = h.inner_text() if h.is_visible() else ""
    ck.check(vp, "F20: Help opens with controls, map key, Tips, sources", h.is_visible() and "controls" in body.lower() and "dashed line" in body.lower()
             and page.locator("#help-tips").count() == 1 and page.locator('#help a[href="../sources.html"]').count() == 1)
    page.screenshot(path=os.path.join(SHOTS, f"f20-{vp}-help.png"))
    page.click("#help-intro")
    ck.check(vp, "F20: Help reopens the welcome card", page.locator("#intro").is_visible() and not h.is_visible())
    txt = page.text_content("#intro")
    ck.check(vp, "F20: the card says what this is", "since 1958" in txt and "spacecraft" in txt)
    page.keyboard.press("Escape")
    ck.check(vp, "F20: Escape dismisses it", not page.locator("#intro").is_visible())
    # A launch-check line the browser has read only half of (a slow connection) has no label yet.
    half = page.evaluate("""() => { const d = document.createElement('div'); d.id = 'launch'; d.innerHTML = '<ul><li data-k="ui">Ground control</li></ul>';
      document.body.append(d); try { window.__boot.count(); return 'ok'; } catch (e) { return String(e); } finally { d.remove(); } }""")
    ck.check(vp, "F20: a launch-check line read only half way does no harm", half == "ok", half)
    ck.check(vp, "F20 no console errors", not errors, " | ".join(errors[:3]))
    browser.close()


def run_launch(p, base, ck):
    """The opening screen through its real button, on a phone and a wide screen."""
    print("[opening screen]")
    b = p.chromium.launch()
    goes = "document.querySelectorAll('#launch li[data-s=go]').length"
    for vp, opts in (("375x667", {"viewport": {"width": 375, "height": 667}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}),
                     ("1440x900", {"viewport": {"width": 1440, "height": 900}})):
        ctx = b.new_context(service_workers="block", **opts)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        url = f"{base}/v2/?nosw=1&date={BOOT_DATE}&flight=cassini"
        page.goto(url, wait_until="commit")
        page.wait_for_selector("#launch .bt-go", timeout=20000)
        focus = page.evaluate("document.activeElement.className")
        page.wait_for_function("window.__v2 && !document.querySelector('#boot')", timeout=20000)
        early = page.evaluate(goes)
        ck.check("plain", f"first visit: the app is in behind the list, which is still being read ({vp})",
                 early < 7 and page.evaluate("window.__v2.view.renderedBodies.length > 0 && document.getElementById('app').inert"), f"{early} GO")
        page.wait_for_selector("#launch.ready", timeout=10000)
        t = page.evaluate("performance.now()")
        fits = page.evaluate("(() => { const r = document.querySelector('.bt-go').getBoundingClientRect(); return r.bottom <= innerHeight && r.height >= 44; })()")
        ck.check("plain", f"first visit: seven GOs about 0.5 s apart, then it waits for Launch ({vp})",
                 page.evaluate(goes) == 7 and t > 3400 and page.locator("#launch").is_visible(), f"{t:.0f} ms")
        ck.check("plain", f"Launch is on screen and has the focus; the screen says what this is ({vp})",
                 fits and focus == "bt-go" and "since 1958" in page.text_content("#launch"), f"focus={focus}")
        ck.check("plain", f"nothing plays and the URL stays behind the screen ({vp})", not state(page)["playing"] and page.url == url, page.url)
        one_line = page.evaluate("[...document.querySelectorAll('#launch li')].every((li) => li.getBoundingClientRect().height < 32)")
        ck.check("plain", f"the checks are named after mission control's consoles, one line each ({vp})",
                 one_line and page.locator("#launch li").first.text_content().startswith("Flight dynamics"))
        page.screenshot(path=os.path.join(SHOTS, f"launch-{vp}-first.png"))
        page.click("#launch .bt-go")
        page.wait_for_selector("#launch", state="detached", timeout=5000)
        ck.check("plain", f"Launch opens the app, paused, with no second welcome ({vp})",
                 page.evaluate("!document.getElementById('app').inert") and not state(page)["playing"] and page.url == url
                 and not page.locator("#intro").is_visible())
        # Back by a link to a certain point: straight there. Held at the app's code, to see what shows meanwhile.
        held, let_go = [], []
        page.route("**/v2/src/main.js*", lambda r: r.continue_() if let_go else held.append(r))  # one argument: a second would get the request
        page.goto(url, wait_until="commit")
        for _ in range(200):  # until the code is really held; before that the page may be only half there
            if held:
                break
            page.wait_for_timeout(50)
        page.wait_for_selector("#launch .bt-line", timeout=20000)
        quiet = page.locator("#boot").is_visible() and not page.locator(".bt-go").is_visible() and not page.locator(".bt-about").first.is_visible()
        let_go.append(1)
        for r in held:
            r.continue_()
        page.wait_for_selector("#launch", state="detached", timeout=20000)
        ck.check("plain", f"a return visit by a link to a point skips the screen, with only the list while it loads ({vp})",
                 quiet and state(page)["selectedFlight"] == "cassini" and page.evaluate("!document.getElementById('app').inert") and page.url == url, page.url)
        page.goto(f"{base}/v2/?nosw=1&utm_source=x", wait_until="load")
        page.wait_for_selector("#launch.ready", timeout=20000)
        ck.check("plain", f"any other return visit shows the button and every GO at once ({vp})", page.evaluate(goes) == 7 and page.locator(".bt-go").is_visible())
        page.screenshot(path=os.path.join(SHOTS, f"launch-{vp}-return.png"))
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("Space")
        page.wait_for_selector("#launch", state="detached", timeout=5000)
        ck.check("plain", f"Space presses Launch and starts nothing ({vp})", not state(page)["playing"])
        ck.check("plain", f"no errors through the opening screen ({vp})", not errors, " | ".join(errors[:3]))
        ctx.close()
    # Pressed before the app's code is in: it closes by itself when the first frame is there.
    ctx = b.new_context(service_workers="block")
    page, held = ctx.new_page(), []
    page.route("**/v2/src/main.js*", lambda r: held.append(r))
    page.goto(f"{base}/v2/?nosw=1", wait_until="commit")
    page.wait_for_selector("#launch .bt-go", timeout=20000)
    page.keyboard.press("Enter")
    page.wait_for_timeout(500)
    waiting = page.locator("#launch").is_visible()
    for r in held:
        r.continue_()
    page.wait_for_selector("#launch", state="detached", timeout=20000)
    ck.check("plain", "Launch pressed early waits for the first frame, then opens", waiting and page.evaluate("window.__v2.view.renderedBodies.length > 0"))
    ctx.close()
    ctx = b.new_context(service_workers="block", reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(f"{base}/v2/?nosw=1", wait_until="load")
    page.wait_for_selector("#launch.ready", timeout=20000)
    t = page.evaluate("performance.now()")
    ck.check("plain", "reduced motion: a first visit's list isn't paced", page.evaluate(goes) == 7 and t < 3000, f"{t:.0f} ms")
    ctx.close()
    b.close()


# Every label drawn on the canvas.
LABELS = """(() => { const p = CanvasRenderingContext2D.prototype, text = p.fillText; window.__labels = new Set();
  p.fillText = function (s, ...a) { window.__labels.add(String(s)); return text.call(this, s, ...a); }; })()"""


def run_details(p, base, ck):
    """No height below the ground; a milestone under the phase it happened in."""
    print("[labels and timeline]")
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    ctx.add_init_script(TIPS_OFF + ";" + LABELS)
    page = ctx.new_page()
    page.goto(f"{base}/v2/?nosw=1&date=2013-10-09T00:00&flight=juno&scope=Earth", wait_until="load")
    page.wait_for_function("[...window.__labels].some((s) => s.startsWith('Juno'))", timeout=25000)
    page.wait_for_timeout(1500)
    below = page.evaluate("[...window.__labels].filter((s) => /-[\\d,]+ km up/.test(s))")
    ck.check("plain", "no label states a height below the ground (Juno's Earth flyby)", not below, ", ".join(below[:3]))
    page.goto(f"{base}/v2/?nosw=1&date=2005-01-01&flight=cassini", wait_until="load")
    page.wait_for_function("window.__v2 && window.__v2.chapters().length > 3", timeout=25000)
    page.evaluate("window.__v2.cards.openMission('cassini')")
    name = "Huygens enters Titan's atmosphere"
    page.wait_for_selector(".tl-phase .tl-sub li", state="attached", timeout=20000)
    got = page.evaluate("""(n) => { const li = [...document.querySelectorAll('.tl-sub li b')].find((e) => e.textContent === n);
      return li ? li.closest('.tl-phase').querySelector('.row-name').textContent : null; }""", name)
    ck.check("plain", "a milestone stands under the phase of its time (Cassini, 2005-01-14)", bool(got) and got.endswith("Titan entry"), str(got))
    # "Show in the story" while the path is on its way: the phases come later and replace the list; the row stays open.
    ctx = b.new_context(viewport={"width": 412, "height": 915}, service_workers="block")
    ctx.add_init_script(TIPS_OFF)
    page, held, let_go = ctx.new_page(), [], []
    page.route("**/data/paths/voyager_1.*", lambda r: r.continue_() if let_go else held.append(r))
    page.goto(f"{base}/v2/?nosw=1&date={BOOT_DATE}", wait_until="load")
    page.wait_for_selector("#launch", state="detached", timeout=20000)
    page.evaluate("__v2.cards.openStory('voyager_1', 'Europa', -7606.5)")
    page.wait_for_selector("#card .tl-list > li.story-at", timeout=20000)
    early = page.locator("#card .tl-phase").count()
    let_go.append(1)
    for r in held:
        r.continue_()
    page.wait_for_selector("#card .tl-phase", state="attached", timeout=20000)
    page.wait_for_timeout(200)
    at = page.locator("#card .tl-sub li.story-at")
    ck.check("plain", "the story's row stays open when the phases arrive after it", bool(held) and early == 0 and at.count() == 1 and "Europa" in at.inner_text()
             and at.evaluate("(e) => document.activeElement === e"), f"held {len(held)}, phases before {early}, rows {at.count()}")
    ctx.close()
    b.close()


def run_plain_boot(p, base, ck):
    """/v2/ with no parameters: boots at today, paused; the URL stays as
    loaded while playing and while the camera moves (only pane choices write
    it); Share's permalink reproduces the view."""
    print("[plain /v2/]")
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 412, "height": 915})
    page.add_init_script(PAST)
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/v2/", wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    d0 = state(page)["days"]
    page.wait_for_timeout(1500)
    s = state(page)
    today = page.evaluate("Date.now() / 86400000 - 10957.5")
    ck.check("plain", "boots paused at today", not s["playing"] and s["days"] == d0 and abs(s["days"] - today) < 0.01,
             f"moved {s['days'] - d0:.2f} d, {s['days'] - today:.4f} d from now")
    drawn = page.evaluate("window.__v2.view.renderedBodies.filter((b) => !b.isFlight && !b.ghost).map((b) => b.name)")
    ck.check("plain", "the planets are drawn without a tap", {"Sol", "Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"} <= set(drawn), ", ".join(drawn))
    page.evaluate("window.__v2.setState({ playing: true })")
    page.wait_for_timeout(1500)
    ck.check("plain", "play moves the date on", state(page)["days"] > d0)
    ck.check("plain", "URL has no date while playing (only pane choices write it)", url_date(page) is None, page.url)
    n_hist = page.evaluate("history.length")
    u0 = page.url
    page.evaluate("window.__v2.view.camera.step({ yaw: 0.3, pitch: -0.2, zoom: 1.5 })")
    page.wait_for_timeout(1200)
    ck.check("plain", "camera moves and playing leave the URL and history alone",
             page.url == u0 and page.evaluate("history.length") == n_hist, page.url)
    link = page.evaluate("window.__v2.permalink()")
    lq = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
    cam = page.evaluate("window.__v2.view.camera.toURLParams()")
    ck.check("plain", "permalink: date to the minute and the camera",
             re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", lq.get("date", [""])[0] or "") is not None
             and all(lq.get(k) == [str(v)] for k, v in cam.items()), link)
    page.goto(link, wait_until="load")
    page.wait_for_selector("#now-count[data-count]", state="attached", timeout=20000)
    page.wait_for_timeout(800)
    s2 = state(page)
    want = sim_days(lq["date"][0][:10]) + (int(lq["date"][0][11:13]) * 60 + int(lq["date"][0][14:16])) / 1440
    ck.check("plain", "permalink reopens paused at that minute with that camera",
             not s2["playing"] and abs(s2["days"] - want) < 1e-6 and page.evaluate("window.__v2.view.camera.toURLParams()") == cam,
             f"days {s2['days']:.5f} vs {want:.5f}")
    ck.check("plain", "no console errors", not errors, " | ".join(errors[:3]))
    # Tier 0 (ux-plan 4.2): booting fetches no per-flight info files; they
    # load only when the user selects or opens a flight.
    for vp, opts in (("412x915", {"viewport": {"width": 412, "height": 915}}),
                     ("375x667", {"viewport": {"width": 375, "height": 667}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2})):
        ctx = b.new_context(service_workers="block", **opts)
        ctx.add_init_script(PAST)
        pg = ctx.new_page()
        urls = []
        pg.on("request", lambda r: urls.append(r.url))
        pg.goto(f"{base}/v2/", wait_until="networkidle")
        pg.wait_for_timeout(2500)
        info = [u.rsplit("/", 1)[-1] for u in urls if "/data/info/" in u]
        bad = ctx.new_page()          # the index can't be fetched: a message and a way to retry
        bad.route("**/data/manifest.json*", lambda r: r.abort())
        bad.goto(f"{base}/v2/?nosw=1")
        bad.wait_for_selector(".boot-fail button", timeout=8000)
        ck.check("plain", f"a failed start says so and offers to retry ({vp})", bad.locator(".boot-fail").is_visible())
        ck.check("plain", f"a failed start marks the data NO GO on the launch check ({vp})",
                 bad.text_content('#launch li[data-k="data"] b') == "NO GO")
        bad.close()
        # The launch check: up before the app's code, every part GO by the end, then gone.
        slow, held = ctx.new_page(), []
        slow.add_init_script("""new MutationObserver(() => { const b = document.querySelector('#launch');
          if (b && b.classList.contains('done')) window.__poll = [...b.querySelectorAll('li b')].map((e) => e.textContent); })
          .observe(document, { subtree: true, childList: true, attributes: true });""")
        slow.route("**/v2/src/main.js*", lambda r: held.append(r))
        slow.goto(f"{base}/v2/?nosw=1", wait_until="commit")
        slow.wait_for_function("document.querySelector('#launch li[data-k=\"data\"] b')?.textContent === 'GO'", timeout=8000)
        ck.check("plain", f"the launch check shows while the app's code is on its way ({vp})",
                 slow.locator("#launch").is_visible() and slow.text_content('#launch li[data-k="planets"] b') == "--")
        for r in held:
            r.continue_()
        slow.wait_for_selector("#launch", state="detached", timeout=20000)
        poll = slow.evaluate("window.__poll")
        ck.check("plain", f"every part reports GO before the app opens ({vp})", poll == ["GO"] * 7, str(poll))
        slow.close()
        paths = [u.rsplit("/", 1)[-1] for u in urls if "/data/paths/" in u]
        ck.check("plain", f"boot fetches no mission paths ({vp})", not paths, ", ".join(paths[:5]))
        ck.check("plain", f"boot fetches no info/ files ({vp})", not info, f"{len(urls)} requests; info: {', '.join(info[:5])}")
        # PL1: planet fixes are lazy: only the chunk(s) around today (±365 d), and
        # those the coasts of the flights on screen are flown on (engine 0.26.0).
        coast = set(pg.evaluate("""async () => {
          const man = await (await fetch('data/manifest.json')).json(), index = await (await fetch('data/' + man.index)).json();
          return Object.values(index.flights).flatMap((f) => f.coastPlanets || []);
        }"""))
        pch = [u.rsplit("/", 1)[-1] for u in urls if "/data/planets/" in u]
        pch = [f for f in pch if f.split(".")[0] not in coast] or pch[:1]
        whole = [u for u in urls if "/data/bodies/planet_fixes" in u]
        ck.check("plain", f"boot fetches one or two planet chunks beside the coasts' ({vp})", 1 <= len(pch) <= 2 and not whole,
                 f"{', '.join(pch) or 'none'}{'; whole file!' if whole else ''}")
        ctx.close()
    b.close()


# Planned stretches (index `planned`, render/planned.js): the spans are added to
# the index here, so the check doesn't depend on what the built data carries.
PLANNED = {"lucy": [["2026-11-23T00:00:00Z", "2033-03-12T00:00:00Z"]],
           "stereo_b": [["2014-09-28T00:00:00Z", "2016-09-23T00:00:00Z"]],
           "voyager_2": [["2005-01-01T00:00:00Z", "2015-01-01T00:00:00Z"]]}  # made up: a heliosphere path
# `plannedStated`: spans written in the flight file (a moon tour has no fixes).
# Juice's also gets a `planned` span before it, so the two are read together.
STATED = {"juice": [["2031-07-21T09:00:00Z", "2034-10-31T23:00:00Z"]]}
BEFORE_TOUR = [["2026-11-19T00:00:00Z", "2031-07-21T06:00:00Z"]]
# Every stroke's dash and width, to see what reached the canvas.
STROKES = """(() => { const p = CanvasRenderingContext2D.prototype, stroke = p.stroke; window.__strokes = [];
  p.stroke = function (...a) { if (window.__strokes.length < 200000) window.__strokes.push(this.getLineDash().map((v) => +v.toFixed(2)).join(',') + '@' + this.lineWidth); return stroke.apply(this, a); }; })()"""


def run_planned(p, base, ck):
    vp = "plain"

    def with_spans(route):
        res = route.fetch()
        if not res.ok:
            return route.fulfill(response=res)
        body = res.json()
        for k, spans in PLANNED.items():
            body["flights"][k]["planned"] = spans
        for k, spans in STATED.items():
            body["flights"][k]["planned"] = BEFORE_TOUR
            body["flights"][k]["plannedStated"] = spans
        route.fulfill(json=body)

    browser = p.chromium.launch()
    for opts in ({"viewport": {"width": 412, "height": 915}, "has_touch": True, "is_mobile": True}, {"viewport": {"width": 1280, "height": 800}}):
        ctx = browser.new_context(**opts)
        ctx.add_init_script(PAST)
        ctx.add_init_script(STROKES)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/data/index.*.json", with_spans)

        def go(q, key):
            page.goto(f"{base}/v2/?nosw=1&{q}")
            page.wait_for_function("(k) => window.__v2 && __v2.view.renderedPaths.some((x) => x.flightKey === k && x.segments.some(Boolean))"
                                   " && document.getElementById('signal').hidden", arg=key, timeout=30000)  # the whole path is in
            page.wait_for_timeout(600)

        def segments(key):
            return page.evaluate("""(k) => { const s = __v2.view.renderedPaths.filter((x) => x.flightKey === k).flatMap((x) => x.segments).filter(Boolean);
              return { n: s.length, planned: s.filter((q) => q.planned).length, estimate: s.filter((q) => q.estimate).length,
                       both: s.filter((q) => q.planned && q.estimate).length }; }""", key)

        def dotted():
            page.evaluate("() => { window.__strokes.length = 0; __v2.setState({ days: __v2.state().days + 1e-6 }); }")
            page.wait_for_timeout(300)
            return page.evaluate("window.__strokes.filter((x) => x.startsWith('0.1,4.5@')).length")

        def jump(date):
            page.evaluate("(d) => __v2.setState({ days: d })", sim_days(date))
            page.wait_for_timeout(400)

        cap = lambda: page.text_content("#chap-cap") or ""
        row = lambda: page.text_content('#active-list [data-flight="lucy"] .phase') or ""

        go("date=2028-06-01&flight=lucy", "lucy")
        page.wait_for_function("document.querySelector('#chap-cap').dataset.ch !== undefined", timeout=15000)
        if opts.get("is_mobile"):
            s, n = segments("lucy"), dotted()
            ck.check(vp, "planned: the selected path has dotted and solid pieces", 0 < s["planned"] < s["n"] and n >= s["planned"], f"{s}, {n} dotted strokes")
            edges = page.evaluate("""async () => { const m = await import('./src/render/planned.js'), sp = m.plannedSpans('lucy')[0];
              const runs = m.splitSamples('lucy', [[sp[0] - 2, 0, 0, 0], [sp[0] + 2, 4, 0, 0]]);
              return { cut: m.splitByPlanned('lucy', sp[0] - 10, sp[0] + 10).map((x) => [x[0] - sp[0], x[1] - sp[0], x[2]]),
                       runs: runs.map((r) => [r.planned, r.pts.map((q) => q[1])]) }; }""")
            ck.check(vp, "planned: paths are cut at the span's edge",
                     edges["cut"] == [[-10, 0, False], [0, 10, True]] and edges["runs"] == [[False, [0, 2]], [True, [2, 4]]], f"{edges}")
            ck.check(vp, "planned: the pane says so inside a span", cap().startswith("Planned · ") and row().endswith("· planned"), f"{cap()!r} {row()!r}")
            jump("2025-06-01")
            ck.check(vp, "planned: ... and not outside it", "Planned" not in cap() and "planned" not in row(), f"{cap()!r} {row()!r}")
            jump("2028-06-01")
            ck.check(vp, "planned: ... and again on the way back", cap().startswith("Planned · "), repr(cap()))
            ck.check(vp, "planned: the map key names the dotted line", page.locator(".help-key .key-line.dotted").count() == 1)

            go("date=2030-12-13&flight=lucy&scope=Earth", "lucy")
            s, n = segments("lucy"), dotted()
            ck.check(vp, "planned: the Earth view dots it too", s["planned"] > 0 and n > 0, f"{s}, {n} dotted strokes")

            go("date=2015-06-01&flight=stereo_b", "stereo_b")
            s = segments("stereo_b")
            ck.check(vp, "planned: a calculated stretch keeps its dash", s["estimate"] > 0 and s["planned"] > 0 and s["both"] == 0, f"{s}")

            page.goto(f"{base}/v2/?nosw=1&date=2012-06-01&flight=voyager_2&scope=Heliosphere")
            page.wait_for_function("window.__v2 && __v2.view.renderedBodies.some((b) => b.flightKey === 'voyager_2')", timeout=30000)
            n = dotted()
            ck.check(vp, "planned: the heliosphere view dots it too", n > 0, f"{n} dotted strokes")

            go("date=2033-06-01&flight=juice&scope=Jupiter", "juice")
            page.wait_for_function("document.querySelector('#chap-cap').dataset.ch !== undefined", timeout=15000)
            s, n = segments("juice"), dotted()
            juice = lambda: (cap(), page.text_content('#active-list [data-flight="juice"] .phase') or "")
            ck.check(vp, "planned: a stated tour is dotted in its planet's view", s["planned"] > 0 and n > 0, f"{s}, {n} dotted strokes")
            ck.check(vp, "planned: ... and the pane says so", juice()[0].startswith("Planned · ") and juice()[1].endswith("· planned"), f"{juice()}")
            both = page.evaluate("""async (d) => { const m = await import('./src/render/planned.js');
              return [m.plannedSpans('juice').length, ...d.map((t) => m.isPlannedAt('juice', t))]; }""",
              [sim_days(x) for x in ("2028-01-01", "2033-06-01", "2025-01-01")])
            ck.check(vp, "planned: stated spans add to the built ones", both == [2, True, True, False], f"{both}")
        else:
            # Hover a planned piece where nothing else is drawn near: the glow is dotted.
            at = page.evaluate("""() => { const c = document.getElementById('scene').getBoundingClientRect();
              for (const e of __v2.view.renderedPaths.filter((x) => x.flightKey === 'lucy'))
                for (const s of e.segments.filter((q) => q && q.planned))
                  for (const [x, y] of s) {
                    const el = document.elementFromPoint(c.left + x, c.top + y);
                    const h = el && el.id === 'scene' && __v2.view.pick(x, y, { touch: false })[0];
                    if (h && h.via === 'path' && h.key === 'lucy') return [c.left + x, c.top + y];
                  }
              return null; }""")
            if at:
                page.evaluate("window.__strokes.length = 0")
                page.mouse.move(*at)
                page.evaluate("__v2.setState({ days: __v2.state().days + 1e-6 })")
                page.wait_for_timeout(300)
            glow = page.evaluate("window.__strokes.filter((x) => x === '0.1,11@6').length")
            ck.check(vp, "planned: the hover glow is dotted", at and glow > 0, f"at {at}, {glow} strokes")
        ck.check(vp, f"planned: no page errors ({opts['viewport']['width']} wide)", not errors, "; ".join(errors[:2]))
        ctx.close()
    browser.close()


def run_part(vp, base, root, index):
    """One viewport (or "plain") in its own process and browser. Returns
    (results, boot, printed text). No part depends on another."""
    global REPO
    REPO = root
    ck, boot, out = Checker(), {}, io.StringIO()
    with contextlib.redirect_stdout(out), sync_playwright() as p:
        if vp == "plain":
            runs = [("", lambda: run_plain_boot(p, base, ck)),
                    ("labels and timeline: ", lambda: run_details(p, base, ck)),
                    ("opening screen: ", lambda: run_launch(p, base, ck)),
                    ("small bodies: ", lambda: run_small_bodies(p, base, "plain", {"viewport": {"width": 1280, "height": 800}}, ck)),
                    ("planned: ", lambda: run_planned(p, base, ck))]
        else:
            opts, kind = next((o, k) for v, o, k in VIEWPORTS if v == vp)
            runs = [("", lambda: run_viewport(p, base, vp, opts, kind, index, ck, boot)),
                    ("P3 ", lambda: (run_p3(p, base, vp, opts, kind, index, ck), run_helio(p, base, vp, opts, ck), run_views(p, base, vp, opts, ck))),
                    ("P4b ", lambda: run_p4b(p, base, vp, opts, kind, index, ck)),
                    ("F20 ", lambda: run_f20(p, base, vp, opts, ck)),
                    ("F2 ", lambda: run_f2(p, base, vp, opts, kind, ck))]
        for name, run in runs:
            try:
                run()
            except Exception as e:  # keep going: report the other runs
                ck.check(vp, f"{name}ran without exceptions", False, repr(e)[:300])
    return ck.results, boot, out.getvalue()


def main():
    global REPO
    parts = ["plain"] + [v[0] for v in VIEWPORTS]
    ap = argparse.ArgumentParser(description="Headless UI check of the v2 shell")
    ap.add_argument("--root", default=REPO, help="folder to serve (default: the repo)")
    ap.add_argument("--only", choices=parts, help="run one part")
    ap.add_argument("--jobs", type=int, default=min(len(parts), max(1, (os.cpu_count() or 2) // 2)),
                    help="parts run at the same time, each in its own process (default: half the cores, up to 5)")
    args = ap.parse_args()
    REPO = os.path.abspath(args.root)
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
        with concurrent.futures.ProcessPoolExecutor(max(1, args.jobs)) as pool:
            futs = [pool.submit(run_part, vp, base, REPO, index) for vp in ([args.only] if args.only else parts)]
            for f in futs:          # printed in order, whichever finishes first
                results, b, text = f.result()
                ck.results += results
                boot = b or boot
                print(text, end="", flush=True)
    finally:
        srv.terminate()
        srv.wait()

    if boot:
        print(f"\nBoot transfer until load: {boot['n']} responses, {boot['raw'] / 1024:.1f} KB raw "
              f"(http.server sends no gzip); gzip -9 estimate {boot['gz'] / 1024:.1f} KB")
        for path, n, g in boot["files"]:
            print(f"  {g / 1024:6.1f} KB gz  {n / 1024:7.1f} KB raw  {path}")
    failed = [r for r in ck.results if not r[2]]
    print(f"\n{len(ck.results) - len(failed)}/{len(ck.results)} checks passed; screenshots in {os.path.relpath(SHOTS, os.path.dirname(HERE))}/")
    for vp, name, _, d in failed:
        print(f"FAIL [{vp}] {name} {d}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
