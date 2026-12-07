"""Measure the Optics workspace capture with real browsers and a deterministic app update."""
import asyncio
import base64
import json
import re
import subprocess
import sys
import time
from pathlib import Path


checkout, browser, label, batch = sys.argv[1:]
checkout = Path(checkout).resolve()
sys.path.insert(0, str(checkout))
out = Path(__file__).resolve().parent

from optics_framework.api.verifier import Verifier
from optics_framework.common import expose_api
from optics_framework.optics import Optics

counts = {"reads": 0, "settles": 0}
if browser == "playwright":
    from playwright.async_api import Page
    from optics_framework.engines.drivers.playwright import Playwright
    from optics_framework.engines.elementsources.playwright_page_source import PAGE_HTML_JS
    evaluate = Page.evaluate
    settle = Playwright.wait_for_page_settled

    async def count_read(self, expression, *args, **kwargs):
        if expression == PAGE_HTML_JS:
            counts["reads"] += 1
        return await evaluate(self, expression, *args, **kwargs)

    def count_settle(self):
        counts["settles"] += 1
        return settle(self)

    Page.evaluate = count_read
    Playwright.wait_for_page_settled = count_settle
    config = {"capabilities": {"headless": True, "channel": "chrome", "browser": "chromium"}}
else:
    from selenium.webdriver.remote.webdriver import WebDriver
    from selenium.webdriver.remote.command import Command
    execute = WebDriver.execute

    def count_read(self, command, params=None):
        if command == Command.GET_PAGE_SOURCE:
            counts["reads"] += 1
        return execute(self, command, params)

    WebDriver.execute = count_read
    config = {"url": "http://127.0.0.1:9518", "capabilities": {
        "browserName": "chrome", "goog:chromeOptions": {"args": ["--headless=new", "--window-size=1280,900"]},
    }}

optics = Optics()
optics.setup(config={"driver_sources": [{browser: {"enabled": True, **config}}],
                     "elements_sources": [{browser + "_" + source: {"enabled": True}}
                                          for source in ("page_source", "find_element", "screenshot")]})
optics.launch_app((out / "checkout.html").as_uri())
session = optics.session_manager.get_session(optics.session_id)
driver = session.driver.current_instance

def set_order(number):
    script = f"document.getElementById('revision').textContent = 'Order {number}'"
    if browser == "playwright":
        driver.run(driver.page.evaluate(script))
    else:
        driver.require_webdriver().execute_script(script)

collect = Verifier._collect_interactive_elements

def collect_then_update(self, *args, **kwargs):
    elements = collect(self, *args, **kwargs)
    set_order(1043)
    return elements

async def capture():
    return await expose_api._gather_workspace_data(session, include_source=True)

async def run():
    results = []
    for iteration in range(12):
        set_order(1042)
        Verifier._collect_interactive_elements = collect_then_update
        try:
            counts.update(reads=0, settles=0)
            started = time.perf_counter()
            snapshot = await capture()
            elapsed = (time.perf_counter() - started) * 1000
        finally:
            Verifier._collect_interactive_elements = collect
        listed = re.search(r"Order 10\d\d", json.dumps(snapshot["elements"])).group()
        source = re.search(r"Order 10\d\d", snapshot[expose_api.KEY_SOURCE]).group()
        assert listed == "Order 1042" and snapshot["screenshot"], snapshot.keys()
        results.append(dict(counts, elapsed_ms=round(elapsed, 2), elements=listed, source=source))
        if iteration == 2:
            (out / f"{browser}-{label}-{batch}-browser.png").write_bytes(base64.b64decode(snapshot["screenshot"]))
            (out / f"{browser}-{label}-{batch}-workspace.json").write_text(json.dumps({
                "elements": snapshot["elements"], "page_source": snapshot[expose_api.KEY_SOURCE],
            }, indent=2))
    return results[2:]

try:
    samples = asyncio.run(run())
finally:
    optics.quit()
report = {"driver": browser, "label": label, "checkout": checkout.name,
          "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip(),
          "samples": samples}
(out / f"{browser}-{label}-{batch}.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
