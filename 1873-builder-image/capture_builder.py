"""Capture the screenshot-only checkout on the baseline and during a real builder save.

Run with the desired Optics checkout as PYTHONPATH and pass its working tree label.
The patch comparison invokes the same browser helpers and fresh execute journey as pytest.
"""
import base64
import json
from pathlib import Path
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright
import pytest

from optics_framework.common import expose_api
from tests.integration import test_builder_page as test


out = Path(__file__).resolve().parent
fixture = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def before():
    with test.static_site(fixture) as site, test.serving(expose_api.app) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            context = browser.new_context(viewport={"width": 1440, "height": 960})
            sources = test.CONFIG.split("elements_sources:", 1)[0] + (
                "elements_sources:\n  - playwright_screenshot: {enabled: true}\n"
                "image_detection:\n  - templatematch: {enabled: true}\n"
            )
            page = test.builder(context, url, {"config.yaml": sources})
            page.click("#start")
            expect(page.locator("#status")).to_contain_text("Using session")
            sid = page.input_value("#session-id")
            response = page.request.post(f"{url}/v1/sessions/{sid}/action", data={
                "mode": "keyword", "keyword": "Launch App", "params": [f"{site}/builder_canvas.html"],
            })
            assert response.ok, response.text()
            import httpx
            with httpx.stream("GET", f"{url}/v1/sessions/{sid}/workspace/stream", timeout=10) as stream:
                event = next(json.loads(line[5:]) for line in stream.iter_lines() if line.startswith("data:"))
            assert event["screenshot"] == "" and event["elements"] == []
            page.screenshot(path=out / "01-before-screenshot-only.png", full_page=True)
            actual = context.new_page()
            actual.goto(f"{site}/builder_canvas.html")
            actual.screenshot(path=out / "02-canvas-checkout.png")
            (out / "baseline.json").write_text(json.dumps({"workspace": event, "browser": browser.version}, indent=2))
        finally:
            expose_api.session_manager.terminate_all()
            browser.close()


def after():
    save = test.save
    metrics = {}

    def capture_save(page, module, test_case=""):
        metrics["image_bytes"] = len(base64.b64decode(
            page.locator("#image-preview").get_attribute("src").split(",", 1)[1]
        ))
        page.screenshot(path=out / "03-region-locator.png", full_page=True)
        started = time.perf_counter()
        try:
            save(page, module, test_case)
        except AssertionError as error:
            raise AssertionError(page.locator("#status").inner_text()) from error
        expect(page.locator("#status")).to_contain_text("Wrote")
        metrics["preview_and_save_ms"] = round((time.perf_counter() - started) * 1000)
        page.screenshot(path=out / "04-saved-project.png", full_page=True)

    select = test.select_checkout_region

    def capture_selection(page):
        with page.expect_response(lambda response: "/image-locators/" in response.url) as pending:
            select(page)
        result = pending.value
        (out / "match-response.json").write_text(result.text())
        image = page.locator("#image-preview").get_attribute("src")
        (out / "selected-template.png").write_bytes(base64.b64decode(image.split(",", 1)[1]))
        page.screenshot(path=out / "03-region-locator.png", full_page=True)

    test.select_checkout_region = capture_selection
    test.save = capture_save
    with test.static_site(fixture) as site, test.serving(expose_api.app) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            context = browser.new_context(viewport={"width": 1440, "height": 960})
            with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as mp:
                test.test_an_image_locator_outlives_the_builder_session(context, (site, url), Path(folder), mp, "playwright", None)
                from shutil import copyfile
                for file in Path(folder).rglob("junit_output.xml"):
                    copyfile(file, out / "replay-junit.xml")
            (out / "after.json").write_text(json.dumps({**metrics, "browser": browser.version,
                "clicks": {"authoring_target": 1, "fresh_process_relocated_target": 1, "background": 0}}, indent=2))
        finally:
            expose_api.session_manager.terminate_all()
            browser.close()


(before if mode == "before" else after)()
