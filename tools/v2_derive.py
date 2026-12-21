#!/usr/bin/env python3
"""Computes the v2 index's `derived` fields by running the v2 JS core
headless (v2/dev/derive.html, Playwright + Chromium from tools/.venv) on
v1's full flight files -- never re-implemented in Python
(docs/v2-port-plan.md 1.2). Writes {key: derived} as JSON.

build_v2_data.py calls derive() itself; this CLI is for inspecting the
result or precomputing a file for `build_v2_data.py --derived`.

    tools/.venv/bin/python tools/v2_derive.py -o derived.json
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve_flights_from(page, flights_dir):
    """Serve data/flights/<key>.json from flights_dir where the file exists there
    (a staged flight file checked without copying it into data/)."""
    if not flights_dir:
        return

    def handler(route, request):
        name = request.url.split("/data/flights/")[-1].split("?")[0]
        path = os.path.join(flights_dir, name)
        if os.path.isfile(path) and not name.startswith("manifest"):
            route.fulfill(path=path, content_type="application/json")
        else:
            route.continue_()
    page.route("**/data/flights/*.json*", handler)


def derive(timeout_ms=180000, flights_dir=None):
    """-> {key: derived} from v2/dev/derive.html. Raises on a page error.
    flights_dir: staged flight files that replace data/flights/<key>.json."""
    from playwright.sync_api import sync_playwright

    port = _free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=REPO_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/v2/dev/derive.html", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            serve_flights_from(page, flights_dir)
            page.goto(base + "/v2/dev/derive.html")
            page.wait_for_function("window.__DERIVED__ || window.__DERIVED_ERROR__ || null", timeout=timeout_ms)
            res = page.evaluate("[window.__DERIVED__ || null, window.__DERIVED_ERROR__ || null]")
            browser.close()
    finally:
        srv.terminate()
        srv.wait()
    if res[1] or errors or not res[0]:
        raise RuntimeError("v2_derive: derive.html failed: " + (res[1] or "; ".join(errors) or "no result"))
    return res[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", required=True, help="output JSON file")
    ap.add_argument("--flights-dir", help="staged flight files <key>.json that replace data/flights/<key>.json")
    args = ap.parse_args()
    d = derive(flights_dir=os.path.abspath(args.flights_dir) if args.flights_dir else None)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    print(f"derived fields for {len(d)} flights -> {args.out}")


if __name__ == "__main__":
    sys.exit(main())
