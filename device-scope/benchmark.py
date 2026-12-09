import csv
import functools
import http.server
import json
import os
from pathlib import Path
import re
import socket
import statistics
import subprocess
import sys
import threading
import time
from xml.etree import ElementTree

before, after, chromedriver = map(Path, sys.argv[1:])
output = Path(__file__).parent
fixture = after / "tests/integration/web_fixture"
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=fixture)
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as app, socket.socket() as listener:
    thread = threading.Thread(target=app.serve_forever, daemon=True)
    thread.start()
    page = f"http://127.0.0.1:{app.server_port}/isolation_checkout.html"
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.close()
    driver_log = output / "chromedriver.log"
    endpoint = f"http://127.0.0.1:{port}"
    samples = []
    with subprocess.Popen([chromedriver, f"--port={port}", f"--log-path={driver_log}"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as driver:
        try:
            for _ in range(100):
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("ChromeDriver did not open its port")
            devices = {
                f"Chrome{i}": {"driver_sources": [{"selenium": {
                    "enabled": True, "url": endpoint,
                    "capabilities": {"browserName": "chrome", "goog:chromeOptions": {"args": ["--headless=new"]}},
                }}]}
                for i in range(4)
            }
            for index in range(4):
                order = [("before", before), ("after", after)]
                if index % 2:
                    order.reverse()
                for label, checkout in order:
                    project = output / f"{index + 1}-{label}"
                    project.mkdir()
                    config = {"browser_case_isolation": True, "save_captures": False, "halt_duration": 0,
                              "elements_sources": [{"selenium_find_element": {"enabled": True}}], "devices": devices}
                    (project / "config.yaml").write_text(json.dumps(config))
                    with (project / "test_cases.csv").open("w", newline="") as handle:
                        csv.writer(handle).writerows([("test_case", "test_step", "device"), *[
                            (f"Case {i+1:02}", "Checkout", f"Chrome{i%4}") for i in range(8)]])
                    with (project / "modules.csv").open("w", newline="") as handle:
                        csv.writer(handle).writerows([
                            ("module_name", "module_step", "param_1", "param_2"),
                            ("Checkout", "Launch App", page),
                            ("Checkout", "Assert Presence", "css=#empty:not([hidden])", "0"),
                        ])
                    offset = driver_log.stat().st_size
                    env = {**os.environ, "PYTHONPATH": str(checkout)}
                    with (project / "cli.log").open("w") as log:
                        began = time.perf_counter()
                        run = subprocess.run([sys.executable, "-c",
                                              "from optics_framework.helper.cli import main; main()",
                                              "execute", str(project)], cwd=checkout, env=env,
                                             stdout=log, stderr=subprocess.STDOUT, timeout=120)
                        elapsed = time.perf_counter() - began
                    with driver_log.open("rb") as log:
                        log.seek(offset)
                        commands = len(re.findall(rb"COMMAND InitSession\b", log.read()))
                    cases = list(ElementTree.parse(project / "execution_output/junit_output.xml").iter("testcase"))
                    assert run.returncode == 0 and len(cases) == 8 and all(case.get("status") == "PASS" for case in cases)
                    sample = {"pair": index + 1, "revision": label, "seconds": elapsed, "sessions": commands,
                              "passed": len(cases), "exit_code": run.returncode}
                    samples.append(sample)
                    print(json.dumps(sample), flush=True)
        finally:
            driver.terminate()
            app.shutdown()
            thread.join()
    (output / "benchmark.json").write_text(json.dumps(samples, indent=2) + "\n")
    for mode in ("before", "after"):
        subset = [s for s in samples if s["revision"] == mode]
        print(mode, "median seconds", statistics.median(s["seconds"] for s in subset),
              "sessions", [s["sessions"] for s in subset], flush=True)
