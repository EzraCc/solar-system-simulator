#!/usr/bin/env python3
"""Runs v2/dev/loader-test.html headless (Playwright + Chromium from
tools/.venv) against the generated v2/data/, and checks the v2 data loader
(v2/src/data/loader.js):
  - init() dedupe;
  - voyager_2's legs restored exactly to v1's;
  - Mars Odyssey's orbit years matching v1's phases;
  - info, helio, bodies and credits loading.

Starts its own http.server on a free port at the repo root and stops it
afterwards. Prints PASS/FAIL per check; exits 1 on any failure. Until
v2/src/core/registry.js exists it uses the test stub (v2/dev/registry-stub.js);
--real uses the core registry.

    tools/.venv/bin/python tools/check_v2_loader.py
    tools/.venv/bin/python tools/check_v2_loader.py --real
"""

import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--real", action="store_true", help="use v2/src/core/registry.js, not the stub")
    args = ap.parse_args()
    if not args.real and os.path.exists(os.path.join(REPO_ROOT, "v2", "src", "core", "registry.js")):
        print("note: v2/src/core/registry.js exists; testing against the stub (pass --real to use it)")

    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=REPO_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):  # wait for the server
            try:
                urllib.request.urlopen(base + "/v2/data/manifest.json", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        url = f"{base}/v2/dev/loader-test.html" + ("" if args.real else "?stub=1")
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.on("pageerror", lambda e: print("page error:", e))
            page.goto(url)
            page.wait_for_function("window.testResults", timeout=60000)
            results = page.evaluate("window.testResults")
            browser.close()
    finally:
        srv.terminate()
        srv.wait()

    for r in results:
        print(f"{'PASS' if r['ok'] else 'FAIL'} {r['name']} {r['detail']}".rstrip())
    failed = sum(not r["ok"] for r in results)
    print(f"{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
