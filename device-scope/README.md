# Isolate only the browsers used by a case

PR [#2077](https://github.com/mozarkai/optics-framework/pull/2077) originally rotated all browser sessions in the selected devices block before each case. A failed session creation on an unused device made the cases on the healthy device fail during setup. The updated runner rotates the devices used by the case and both of its hooks.

## Outage replay

The integration test uses real Chrome sessions for the primary browser and the hooks browser. The fixture's HTTP server rejects WebDriver session requests for the backup device. Both the default runner and the pytest runner produce the same verdicts.

| Case | Original PR | Updated PR |
| --- | --- | --- |
| Write receipt | Setup ERROR, case and teardown NOT_RUN | Setup, case and teardown PASS |
| Use backup | Setup ERROR, case and teardown NOT_RUN | Setup ERROR with JUnit `device="Backup"`, case and teardown NOT_RUN |
| Check fresh browser | Setup ERROR, case and teardown NOT_RUN | Setup, case and teardown PASS |

The final healthy case checks for an empty checkout. Its earlier browser session had already written a receipt.

Reproduce with Chrome, ChromeDriver on PATH or in the Selenium Manager cache, and the Optics browser and test dependencies installed. From the release worktree, run:

```bash
python -m pytest -o addopts='' -q tests/integration/test_browser_case_isolation.py -k unavailable_browser
```

The reports in [junit/](junit/) are the Optics reports from those runs.

## Benchmark

Four paired runs of eight healthy cases across four named Selenium devices. Each case uses one device, in round-robin order. The order of the two revisions alternates between pairs. The benchmark times the CLI and counts ChromeDriver's `InitSession` commands. It verifies eight PASS verdicts and exit code 0 in every sample.

- **32 → 8 session starts** in every pair.
- **12.50 s → 3.74 s median wall time** on the same local Mac, using Chrome 158 and ChromeDriver 158.

The compared revisions were the original PR at `fa1022f5` and the device scope fix at `4c26f736`. The subsequent commit adds device attribution to startup errors.

```bash
python benchmark.py /path/to/original-worktree /path/to/updated-worktree /path/to/chromedriver
```

Copy `benchmark.py` to an empty directory before running it. The script writes the case projects, CLI logs, ChromeDriver log and [raw benchmark samples](benchmark.json) beside it. The [screenshot](../screenshots/device-scope.png) comes from opening a report built from the JUnit files and samples in Chrome with `python render.py`.
