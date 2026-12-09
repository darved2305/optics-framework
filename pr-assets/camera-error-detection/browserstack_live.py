"""Stream a live BrowserStack device screenshot into camera_screenshot over localhost."""
import argparse
import base64
from getpass import getpass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
import json
from pathlib import Path
from threading import Thread
from time import perf_counter
from urllib.parse import quote

import cv2
import numpy as np
import requests

from repro_compare import run_variant
from cli_matrix import execute, project

API = "https://api-cloud.browserstack.com/app-automate"
HUB = "https://hub-cloud.browserstack.com/wd/hub"
PHONES = [
    ("Android", "Chrome", "UiAutomator2", "Google Pixel 7", "13.0"),
    ("iOS", "Safari", "XCUITest", "iPhone 15", "17"),
]
HTML = """<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Checkout fixture</title><main style="font: 26px system-ui; padding: 25px"><h1>Checkout</h1>
<p role="alert">{message}</p></main>"""


def command(client, method, path, data=None):
    response = client.request(method, HUB + path, json=data, timeout=120)
    value = response.json().get("value")
    if not response.ok:
        issue = value.get("message", "") if isinstance(value, dict) else ""
        masked = issue.replace(client.auth[1], "[redacted]").replace(client.auth[0], "[redacted]")
        raise RuntimeError(f"BrowserStack {method} {path} HTTP {response.status_code}: {masked[:1000]}")
    return value


def check(text, report, expected_status):
    rows = [(row.get("name"), row.get("status")) for row in report.iter("testcase")]
    assert rows[0][1] == "PASS", rows
    assert (("on-screen-error-detection", "FAIL") in rows) is expected_status, rows
    assert any(kw.get("name") == "Assert Presence" and kw.get("status") == "PASS" for kw in report.iter("kw"))
    if expected_status:
        fail = report.find(".//testcase[@name='on-screen-error-detection']/failure")
        assert fail.get("code") == "ERR_SESSION"
    print(f"Device OCR assertion passed for {text!r}", flush=True)


def run_phone(client, out, repos, phone):
    platform, browser, automation, device, version = phone
    plan = client.get(API + "/plan.json", timeout=20)
    plan.raise_for_status()
    limits = plan.json()
    if limits["queued_sessions"] or limits["parallel_sessions_running"] >= limits["parallel_sessions_max_allowed"]:
        raise RuntimeError("Shared BrowserStack plan has no free session")
    caps = {
        "platformName": platform, "browserName": browser,
        "appium:automationName": automation,
        "bstack:options": {
            "deviceName": device, "osVersion": version, "realMobile": True,
            "buildName": "Optics camera OCR final-screen verification",
            "sessionName": f"{device} live display as camera input",
            "video": True, "networkLogs": False,
        },
    }
    started = command(client, "POST", "/session", {"capabilities": {"alwaysMatch": caps}})
    session_id = started["sessionId"]
    session = "/session/" + session_id
    folder = out / platform.lower()
    folder.mkdir(parents=True, exist_ok=True)
    print(f"{platform} session is ready: {session_id}", flush=True)
    (folder / "session.json").write_text(json.dumps({"device": device, "os": version, "session": session_id}, indent=2) + "\n")
    active = {"variant": "initial", "frames": 0}
    results = []

    class LiveScreen(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/live.jpg":
                return super().do_GET()
            raw = base64.b64decode(command(client, "GET", session + "/screenshot"))
            frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            ok, jpeg = cv2.imencode(".jpg", frame)
            if not ok:
                raise RuntimeError("Could not convert cloud screenshot to JPEG")
            active["frames"] += 1
            base = folder / f'{active["variant"]}-frame-{active["frames"]}'
            base.with_suffix(".png").write_bytes(raw)
            base.with_suffix(".jpg").write_bytes(jpeg.tobytes())
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(jpeg.nbytes))
            self.end_headers()
            self.wfile.write(jpeg.tobytes())

    fixture = folder / "fixture"
    fixture.mkdir(exist_ok=True)
    try:
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(LiveScreen, directory=fixture)) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"
            camera = {"camera_screenshot": {"enabled": True, "capabilities": {"url": origin + "/live.jpg"}}}
            try:
                for page, message in [("expired", "Session expired"), ("ready", "Home is ready")]:
                    html = HTML.format(message=message)
                    (fixture / f"{page}.html").write_text(html)
                    if platform == "iOS":
                        command(client, "POST", session + "/url", {"url": "https://example.com/"})
                        command(client, "POST", session + "/execute/sync", {
                            "script": "document.open(); document.write(arguments[0]); document.close();",
                            "args": [html],
                        })
                    else:
                        command(client, "POST", session + "/url", {"url": "data:text/html;charset=utf-8," + quote(html)})
                    body = command(client, "POST", session + "/execute/sync", {"script": "return document.body.innerText", "args": []})
                    assert message in body, body
                    for name, repo in repos.items():
                        variant = f"{name}-{page}"
                        active.update(variant=variant, frames=0)
                        start = perf_counter()
                        status, report = run_variant(folder, variant, origin, camera, ocr=True,
                                                     healthy_only=page == "ready", pythonpath=repo)
                        expected = name == "branch" and page == "expired"
                        results.append({"variant": variant, "exit": status, "frames": active["frames"],
                                        "elapsed_s": round(perf_counter() - start, 3)})
                        (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
                        check(message, report, expected)
                        assert status == int(expected), status
                (fixture / "ready.html").write_text(HTML.format(message="Home is ready"))
                if platform == "Android":
                    command(client, "POST", session + "/url", {"url": "data:text/html;charset=utf-8," + quote(HTML.format(message="Session expired"))})
                    for name, repo in repos.items():
                        variant = f"{name}-mixed"
                        active.update(variant=variant, frames=0)
                        project(origin, folder / variant, True, True, "mixed", image_override="live.jpg")
                        result = execute(folder / variant, repo)
                        result.update(variant=variant, frames=active["frames"])
                        results.append(result)
                        (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
                        assert active["frames"] == 1 and result["exit"] == int(name == "branch"), result
                        assert result["rows"][1] == {"name": "Home", "status": "PASS", "diagnostics": []}, result
                        if name == "branch":
                            [failure] = result["rows"][-1]["diagnostics"]
                            assert (failure["device"], failure["code"]) == ("CheckoutCamera", "ERR_SESSION"), result
                        print(variant, "exit", result["exit"], [(row["name"], row["status"]) for row in result["rows"]], flush=True)
            finally:
                server.shutdown()
                thread.join()
    finally:
        command(client, "DELETE", session)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("main")
    parser.add_argument("branch")
    parser.add_argument("--platform", choices=["Android", "iOS"])
    args = parser.parse_args()
    client = requests.Session()
    client.auth = (getpass("BrowserStack username: "), getpass("BrowserStack access key: "))
    errors = []
    for phone in PHONES:
        if args.platform and phone[0] != args.platform:
            continue
        try:
            run_phone(client, args.output.resolve(), {"main": args.main, "branch": args.branch}, phone)
        except Exception as error:
            message = str(error).replace(client.auth[1], "[redacted]").replace(client.auth[0], "[redacted]")
            errors.append(f"{phone[0]}: {message}")
            print(errors[-1], flush=True)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
