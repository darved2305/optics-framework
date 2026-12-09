import argparse
import csv
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread
from xml.etree import ElementTree as ET

from playwright.sync_api import sync_playwright


def write_csv(folder: Path, name: str, rows: list[tuple[str, ...]]) -> None:
    with (folder / name).open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(rows)


def run_variant(
    out_root: Path,
    variant: str,
    origin: str,
    source: dict,
    *,
    ocr: bool = False,
    healthy_only: bool = False,
    add_healthy_case: bool = False,
    pythonpath: str | None = None,
):
    project = out_root / variant
    if project.exists():
        shutil.rmtree(project)
    project.mkdir(parents=True)
    config = {
        "driver_sources": [{"playwright": {"enabled": True, "capabilities": {
            "channel": "chrome", "headless": True,
        }}}],
        "elements_sources": [source],
        "save_captures": True,
        "halt_duration": 0,
    }
    if ocr:
        config["text_detection"] = [{"apple_vision": {"enabled": True}}]
    (project / "config.yaml").write_text(json.dumps(config), encoding="utf-8")

    if healthy_only:
        cases = [("test_case", "test_step"), ("Home", "Open home")]
        steps = [
            ("module_name", "module_step", "param_1", "param_2"),
            ("Open home", "Launch App", f"{origin}/ready.html", ""),
        ]
        if ocr:
            steps.append(("Open home", "Assert Presence", "Home is ready", "2"))
    else:
        cases = [("test_case", "test_step"), ("Checkout", "Open checkout")]
        steps = [
            ("module_name", "module_step", "param_1", "param_2"),
            ("Open checkout", "Launch App", f"{origin}/expired.html", ""),
        ]
        if ocr:
            steps.append(("Open checkout", "Assert Presence", "Session expired", "2"))
        if add_healthy_case:
            cases.append(("Home", "Open home"))
            steps.append(("Open home", "Launch App", f"{origin}/ready.html", ""))

    write_csv(project, "cases.csv", cases)
    write_csv(project, "modules.csv", steps)
    write_csv(project, "error_definitions.csv", [
        ("error_code", "match_string", "description", "severity"),
        ("ERR_SESSION", "Session expired", "The checkout session expired", "critical"),
    ])

    env = dict(os.environ)
    if pythonpath:
        env["PYTHONPATH"] = pythonpath
    else:
        env.pop("PYTHONPATH", None)

    proc = subprocess.run(
        [sys.executable, "-c", "import optics_framework, sys; print('PKG:', optics_framework.__file__, file=sys.stderr); from optics_framework.helper.cli import main; main()",
         "execute", str(project), "--output", "jsonl"],
        cwd=project, env=env, check=False, text=True, capture_output=True,
    )
    (project / "cli.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    report = project / "execution_output" / "junit_output.xml"
    if not report.is_file():
        raise RuntimeError(f"{variant} missing junit_output.xml:\n{proc.stdout}\n{proc.stderr}")
    root_xml = ET.parse(report)
    summary = [(case.get("name"), case.get("status")) for case in root_xml.iter("testcase")]
    print(variant, "exit", proc.returncode, summary, flush=True)
    return proc.returncode, root_xml


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pythonpath", default=None)
    args = parser.parse_args()

    out_root = args.out_dir.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    fixture = out_root / "fixture"
    fixture.mkdir(exist_ok=True)
    (fixture / "expired.html").write_text(
        "<!doctype html><title>Checkout fixture</title>"
        "<main style='font: 34px system-ui; padding: 44px'>"
        "<h1>Checkout</h1><p role='alert'>Session expired</p></main>",
        encoding="utf-8",
    )
    (fixture / "ready.html").write_text(
        "<!doctype html><title>Home fixture</title>"
        "<main style='font: 34px system-ui; padding: 44px'>"
        "<h1>Home is ready</h1></main>",
        encoding="utf-8",
    )

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=fixture)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as api:
                browser = api.chromium.launch(channel="chrome")
                page = browser.new_page(viewport={"width": 1024, "height": 600})
                page.goto(f"{origin}/expired.html")
                assert page.get_by_role("alert").inner_text() == "Session expired"
                page.screenshot(path=fixture / "camera.jpg")
                page.goto(f"{origin}/ready.html")
                assert page.locator("h1").inner_text() == "Home is ready"
                page.screenshot(path=fixture / "camera_healthy.jpg")
                browser.close()

            tree = {"playwright_page_source": {"enabled": True}}
            camera_broken = {"camera_screenshot": {"enabled": True, "capabilities": {"url": f"{origin}/camera.jpg"}}}
            camera_healthy = {"camera_screenshot": {"enabled": True, "capabilities": {"url": f"{origin}/camera_healthy.jpg"}}}

            tree_exit, _ = run_variant(out_root, "page-source-control", origin, tree, pythonpath=args.pythonpath)
            camera_exit, camera_xml = run_variant(out_root, "camera-with-real-ocr", origin, camera_broken, ocr=True, pythonpath=args.pythonpath)
            healthy_exit, _ = run_variant(out_root, "camera-healthy", origin, camera_healthy, ocr=True, healthy_only=True, pythonpath=args.pythonpath)
            early_exit, _ = run_variant(out_root, "error-in-earlier-case", origin, tree, add_healthy_case=True, pythonpath=args.pythonpath)
            print("SUMMARY:", {"tree_exit": tree_exit, "camera_exit": camera_exit, "healthy_exit": healthy_exit, "early_exit": early_exit})
            ocr_check = next(
                step for case in camera_xml.iter("testcase") for step in case.iter("kw")
                if step.get("name") == "Assert Presence"
            )
            assert ocr_check.get("status") == "PASS"
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
