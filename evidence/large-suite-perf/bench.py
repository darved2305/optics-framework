"""Generate Optics suites and alternate measured CLI invocations."""
import argparse
import csv
import json
import os
from pathlib import Path
import re
import signal
import subprocess  # nosec B404
import sys
from time import monotonic, sleep
import xml.etree.ElementTree as ET  # nosec B405

import psutil

VERIFY_FIXTURE = "Verify Fixture"
HERE = Path(__file__).resolve().parent
SOURCES = """elements_sources:
  - playwright_find_element: {enabled: true}
  - playwright_page_source: {enabled: true}
  - playwright_screenshot: {enabled: true}
"""
CHROME = "  - playwright: {enabled: true, capabilities: {channel: chrome, headless: false}}\n"


def generate(folder, size, kind, json_log, fixture, stop=False):  # NOSONAR
    folder.mkdir(parents=True)
    browser = kind != "light"
    pooled = kind.startswith("pool")
    mixed = kind in ("browser", "pool")
    config = f"json_log: {str(json_log).lower()}\nsave_captures: {str(mixed).lower()}\n"
    if pooled:
        config += SOURCES + "devices:\n"
        for device in ("ChromeA", "ChromeB"):
            config += f"  {device}:\n    driver_sources:\n" + "    " + CHROME
    elif browser:
        config += SOURCES + "driver_sources:\n" + CHROME
    else:
        config += "driver_sources: []\nelements_sources: []\n"

    good = ("Evaluate", "${fixture_result}", "1 + 2")
    bad = ("Evaluate", "${fixture_result}", "1 / 0")
    modules = [("Pass", *good), ("Intentional Failure", *bad), ("After Failure", *good)]
    if browser:
        modules += [
            ("Open Fixture", "Launch App", fixture.as_uri(), ""),
            (VERIFY_FIXTURE, "Assert Presence", "Fixture Marker", "1"),
            ("Close Fixture", "Close And Terminate App", "", ""),
        ]
    rows = [("Suite Setup", "Open Fixture" if browser else "Pass")]
    if kind == "pool-light":
        rows.append(("Suite Setup", VERIFY_FIXTURE))
    if mixed or stop:
        rows.append(("Setup", "Pass"))
    for index in range(1, size + 1):
        name = f"Case {index:05}"
        if mixed:
            rows.append((name, VERIFY_FIXTURE))
        fails = mixed and index % 3 != 0
        rows.append((name, "Intentional Failure" if fails else "Pass"))
        if fails:
            rows.append((name, "After Failure"))
    if stop:
        rows[2:2] = [("Hold", "Hold"), ("Hold Two", "Hold")]
        modules.append(("Hold", "Sleep", "60", ""))
    if mixed or stop:
        rows.append(("Teardown", "Pass"))
    rows.append(("Suite Teardown", "Close Fixture" if browser else "Pass"))
    if not browser and not stop:
        rows = rows[1:-1]
    (folder / "config.yaml").write_text(config)
    for name, header, values in (
        ("test_cases.csv", ("test_case", "test_step"), rows),
        ("modules.csv", ("module_name", "module_step", "param_1", "param_2"), modules),
    ):
        with (folder / name).open("w", newline="") as stream:
            csv.writer(stream).writerows([header, *values])


def sample(root, label, folder, args):  # NOSONAR
    env = {**os.environ, "PYTHONPATH": str(root), "OPTICS_NO_UPDATE_CHECK": "1",
           "OPTICS_EVENT_DRAIN_TIMEOUT_S": "15", "OPTICS_BENCH_PHASES": str(folder / "phases.json")}
    if args.profile:
        env["OPTICS_BENCH_PROFILE"] = "1"
    command = [sys.executable, str(HERE / "run_cli.py"), "execute", str(folder / "project"),
               "--output", "plain" if args.stop else "none"]
    if args.kind.startswith("pool"):
        command += ["--on", "ChromeA", "ChromeB"]
        if args.split:
            command += ["--split"]
    if args.repeat > 1:
        command += ["--repeat", str(args.repeat)]
    (folder / "command.json").write_text(json.dumps({"argv": command, "source": str(root)}))
    peak_tree = 0
    stop_sent = False
    started = monotonic()
    with (folder / "console.log").open("w") as log:
        run = subprocess.Popen(command, env=env, cwd=root, stdout=log, stderr=subprocess.STDOUT)  # nosec B603
        parent = psutil.Process(run.pid)
        while run.poll() is None:
            try:
                processes = [parent, *parent.children(recursive=True)]
            except psutil.NoSuchProcess:
                processes = []
            resident = 0
            for process in processes:
                try:
                    resident += process.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            peak_tree = max(peak_tree, resident)
            if args.stop and not stop_sent:
                output = (folder / "console.log").read_text()
                running = re.findall(r'RUNNING\s+keyword "Sleep"', output)
                if len(running) >= (2 if args.kind == "pool" and not args.split else 1):
                    run.send_signal(signal.SIGINT)
                    stop_sent = True
            if monotonic() - started > args.timeout:
                for process in reversed(processes):
                    try:
                        process.kill()
                    except psutil.NoSuchProcess:
                        pass
                raise RuntimeError(f"timed out: {folder}")
            sleep(0.04)
        wall = monotonic() - started
    expected = 0 if args.kind in ("light", "pool-light") else 1
    if args.stop:
        expected = 130
    output = folder / "project" / "execution_output"
    report = output / "junit_output.xml"
    if run.returncode != expected or not report.is_file():
        raise RuntimeError(f"expected {expected}, received {run.returncode}: {folder}")
    cases = list(ET.parse(report).getroot().iter("testcase"))  # nosec B314
    verdicts = {status: sum(case.get("status") == status for case in cases)
                for status in ("PASS", "FAIL", "ERROR", "NOT_RUN")}
    if args.stop:
        assert verdicts["ERROR"], verdicts  # nosec B101
        assert verdicts["NOT_RUN"], verdicts  # nosec B101
    elif args.kind in ("browser", "pool"):
        assert verdicts["PASS"], verdicts  # nosec B101
        assert verdicts["FAIL"], verdicts  # nosec B101
        assert not verdicts["ERROR"], verdicts  # nosec B101
    else:
        planned = args.size * args.repeat
        if args.kind == "pool-light":
            planned = 2 * planned + 4
        assert len(cases) == planned, verdicts  # nosec B101
        assert verdicts["PASS"] == len(cases), verdicts  # nosec B101
    phases = json.loads((folder / "phases.json").read_text())
    execution = phases["launcher_elapsed"] - sum(phases.get(key, 0) for key in
                                                  ("startup", "planning", "junit_json", "html"))
    artifact_names = {"xml": "*.xml", "json": "logs.json", "report": "report.html", "jpg": "*.jpg"}
    return {"label": label, "folder": str(folder), "wall": wall, "execution": execution, **phases,
            "sampled_tree_rss_bytes": peak_tree, "verdicts": verdicts,
            "bytes": {key: sum(path.stat().st_size for path in output.rglob(pattern))
                      for key, pattern in artifact_names.items()}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--source", action="append", required=True, help="label=/path/to/worktree")
    parser.add_argument("--kind", choices=["light", "browser", "pool", "pool-light"], required=True)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--json-log", action="store_true")
    parser.add_argument("--split", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    args.run = args.run.resolve()
    args.run.mkdir(parents=True)
    sources = [(label, Path(path).resolve()) for label, path in (item.split("=", 1) for item in args.source)]
    fixture = HERE / "fixture.html"
    records = []
    for number in range(1, args.samples + 1):
        rotation = (number - 1) % len(sources)
        for label, root in sources[rotation:] + sources[:rotation]:
            folder = args.run / f"{number:02}-{label}"
            generate(folder / "project", args.size, args.kind, args.json_log, fixture, args.stop)
            result = sample(root, label, folder, args)
            records.append(result)
            print(json.dumps(result), flush=True)
            (args.run / "results.json").write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
