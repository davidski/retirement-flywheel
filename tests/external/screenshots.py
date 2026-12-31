"""Refresh the README screenshots (docs/images) from the shipped example.

Starts the app on an empty scenarios folder, so the example is the shipped "Example couple",
then captures Results and Setup in light mode at 1400x1000, 2x. Run with `just screenshots`.
Uses the installed Google Chrome; nothing is downloaded beyond the playwright package.
"""

import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = 8799
BASE = f"http://127.0.0.1:{PORT}"
OUT = Path(__file__).resolve().parents[2] / "docs" / "images"


def wait_up(proc):
    for _ in range(100):
        if proc.poll() is not None:
            sys.exit(f"the app exited with {proc.returncode}")
        try:
            urllib.request.urlopen(BASE + "/")  # the first visit writes the example
            return
        except OSError:
            time.sleep(0.2)
    sys.exit("the app did not start")


with tempfile.TemporaryDirectory() as folder:
    env = {**os.environ, "FLYWHEEL_SCENARIOS": folder}
    app = subprocess.Popen(["flywheel", "--port", str(PORT), "--no-browser"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_up(app)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            ctx = browser.new_context(viewport={"width": 1400, "height": 1000}, device_scale_factor=2, color_scheme="light")
            ctx.add_cookies([{"name": "flywheel_notice", "value": "1", "url": BASE}])  # hide the first-run notice
            page = ctx.new_page()
            for tab in ("results", "setup"):
                page.goto(f"{BASE}/s/example_couple/{tab}")
                page.wait_for_load_state("networkidle")
                page.screenshot(path=OUT / f"{tab}.png")
                print(f"wrote docs/images/{tab}.png")
            browser.close()
    finally:
        app.terminate()
        app.wait()
