"""Record CLI verdicts, frame requests, and paired end-of-run durations."""
import argparse
from collections import Counter
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from threading import Thread
from xml.etree import ElementTree as ET

from repro_compare import write_csv


DRIVER = [{"playwright": {"enabled": True, "capabilities": {"channel": "chrome", "headless": True}}}]
VISION = [{"apple_vision": {"enabled": True}}]
RULES = [
    ("error_code", "match_string", "description", "severity"),
    ("ERR_SESSION", "Session expired", "The checkout session expired", "critical"),
]
TIMED_CLI = """
from time import perf_counter
import sys
from optics_framework.common.runner.test_runnner import TestRunner
from optics_framework.helper.cli import main

check = TestRunner._capture_end_of_run_artifacts
async def timed(self):
    start = perf_counter()
    try:
        await check(self)
    finally:
        print(f'FINAL_SCREEN_MS {(perf_counter() - start) * 1000:.2f}', file=sys.stderr)

TestRunner._capture_end_of_run_artifacts = timed
main()
"""


def project(origin, path, save, rules, mode, image_override=None):
    folder = path
    folder.mkdir(parents=True)
    image = "camera_healthy.jpg" if mode == "healthy" else "camera.jpg"
    if mode == "bad-frame":
        image = "bad.jpg"
    image = image_override or image
    camera = {
        "driver_sources": DRIVER,
        "elements_sources": [{"camera_screenshot": {"enabled": True, "capabilities": {"url": f"{origin}/{image}"}}}],
        "text_detection": VISION if mode != "bad-ocr" else [{"remote_ocr": {"enabled": True, "url": origin + "/ocr"}}],
    }
    cases = [("test_case", "test_step"), ("Checkout", "Open")]
    steps = [("module_name", "module_step", "param_1"), ("Open", "Launch App", origin + "/expired.html")]
    config = {"halt_duration": 0, "save_captures": save}
    if mode == "mixed":
        tree = {"driver_sources": DRIVER, "elements_sources": [
            {"playwright_page_source": {"enabled": True}}, {"playwright_screenshot": {"enabled": True}},
        ]}
        config["devices"] = {"CheckoutCamera": camera, "HealthyBrowser": tree}
        cases = [("test_case", "test_step", "device"), ("Checkout", "Open", "CheckoutCamera"),
                 ("Home", "Ready", "HealthyBrowser"), ("Suite Teardown", "Close", "CheckoutCamera"),
                 ("Suite Teardown", "Close", "HealthyBrowser")]
        steps.extend([("Ready", "Launch App", origin + "/ready.html"), ("Close", "Close And Terminate App", "")])
    else:
        config.update(camera)
        if mode == "healthy":
            steps[1] = ("Open", "Launch App", origin + "/ready.html")
            cases[1] = ("Home", "Open")
    (folder / "config.yaml").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    write_csv(folder, "test_cases.csv", cases)
    write_csv(folder, "modules.csv", steps)
    if rules:
        write_csv(folder, "error_definitions.csv", RULES)
    return image


def execute(folder, pythonpath):
    result = subprocess.run(
        [sys.executable, "-c", TIMED_CLI, "execute", str(folder), "--output", "jsonl"],
        cwd=folder, env={**os.environ, "PYTHONPATH": pythonpath, "OPTICS_NO_UPDATE_CHECK": "1"},
        capture_output=True, text=True, check=False,
    )
    (folder / "stdout.jsonl").write_text(result.stdout, encoding="utf-8")
    (folder / "stderr.log").write_text(result.stderr, encoding="utf-8")
    (folder / "exit-code.txt").write_text(f"{result.returncode}\n", encoding="utf-8")
    report = ET.parse(folder / "execution_output" / "junit_output.xml")
    final_ms = next(float(line.split()[1]) for line in result.stderr.splitlines() if line.startswith("FINAL_SCREEN_MS "))
    rows = [{"name": row.get("name"), "status": row.get("status"), "diagnostics": [
        {"tag": child.tag, **child.attrib} for child in row if child.tag in {"error", "failure"}
    ]} for row in report.iter("testcase")]
    return {"exit": result.returncode, "rows": rows, "end_of_run_ms": round(final_ms, 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("main")
    parser.add_argument("branch")
    parser.add_argument("--pairs", type=int, default=8)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True)
    fixture = out / "fixture"
    shutil.copytree(Path(__file__).parent / "main-recheck" / "fixture", fixture)
    (fixture / "bad.jpg").write_bytes(b"unreadable JPEG")
    requests = Counter()

    class Site(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requests[self.path] += 1
            return super().do_GET()

        def do_POST(self):
            requests[self.path] += 1
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_error(503, "OCR unavailable")

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Site, directory=fixture)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        all_rows = {}
        backends = {"main": args.main, "branch": args.branch}

        def run(variant, backend, mode="healthy", save=True, rules=True):
            folder = out / variant
            requests.clear()
            image = project(origin, folder, save, rules, mode)
            row = execute(folder, backends[backend])
            row.update(frames=requests["/" + image], ocr_http_requests=requests["/ocr/detect-text"],
                       captures=sorted(p.name for p in (folder / "execution_output").glob("*-end_of_run*.jpg")))
            all_rows[variant] = row
            print(variant, row["exit"], row["frames"], row["end_of_run_ms"], flush=True)
            return row

        try:
            for backend in backends:
                run(f"{backend}-mixed", backend, "mixed")
                run(f"{backend}-capture-off", backend, "expired", save=False)
                run(f"{backend}-bad-frame", backend, "bad-frame")
                run(f"{backend}-bad-ocr", backend, "bad-ocr")
                run(f"{backend}-no-rules", backend, "expired", rules=False)
                run(f"{backend}-no-rules-or-captures", backend, "expired", save=False, rules=False)

            pairs = []
            for i in range(args.pairs):
                order = list(backends) if i % 2 == 0 else list(reversed(backends))
                pair = {backend: run(f"pair-{i + 1:02}-{backend}", backend) for backend in order}
                pairs.append({backend: pair[backend]["end_of_run_ms"] for backend in backends})
            summary = {backend: median(pair[backend] for pair in pairs) for backend in backends}
            summary["paired_delta_ms"] = median(pair["branch"] - pair["main"] for pair in pairs)
            (out / "summary.json").write_text(json.dumps({"medians_ms": summary, "runs": all_rows}, indent=2) + "\n")
            print("Median", summary, flush=True)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
