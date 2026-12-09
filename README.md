# Optics browser case isolation evidence

I fetched upstream main on 9 December 2026 and reproduced the failure at
`bc51195f1f1fb4e68158667348e5cce4175062fc`. The fixed CLI matrix and the benchmark ran
against `fa1022f55a66a7ad7fed896827fa451daecb6a66`. [Research brief](research.md)

The demo checkout creates receipt `DEMO-1042` only on the healthy route. A broken
payment explicitly refuses the order while the page still renders any old
receipt in localStorage. The same checkout source is used by the PR's integration
test. Its SHA-256 is `232b8528994f790d4ae389dc78c9f1967d7a88abc982b9e67b846d642578fe86`.
[Checkout fixture](checkout.html) · [Project and command generator](run_checkout.py)

[Recorded JUnit verdicts and exit codes](VERDICTS.md) · [Browser screenshots](screenshots) ·
[Raw performance samples](benchmark.json)

## Replay

I used an Apple M6 MacBook Pro with 16 GiB RAM on macOS 27.2.1 (26B7131), Python
3.13.18, pytest 9.2.0, Playwright 1.63.0, Selenium 4.51.0, Chrome 158.0.8127.108 and
ChromeDriver 158.0.8127.107. These are headless Chrome runs. Install the repository's
test and web dependencies, and use the Optics executable from that environment.
The harness drives the checkout using the installed CLI and chooses the source
checkout via `PYTHONPATH`. Set `BASE`, `FIX` and `EVIDENCE` to absolute directory
paths for the upstream checkout, PR checkout and this evidence checkout.

```bash
export OPTICS_CLI=/path/to/optics-venv/bin/optics
python_bin=/path/to/optics-venv/bin/python
chromedriver --port=19515 &
chrome_driver_pid=$!

PYTHONPATH="$BASE" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-checkout-before
PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-checkout-after --isolate
PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-healthy --isolate --healthy --orders full
PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-legacy --orders full
PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-repeat --isolate --repeat 3 --orders full
PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-pool --isolate --pool --runners test_runner --orders full
PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/run_checkout.py" /tmp/optics-pool-repeat --isolate --pool --repeat 4 --runners test_runner --orders full

PYTHONPATH="$FIX" "$python_bin" "$EVIDENCE/check_worker_cleanup.py" /tmp/optics-worker-stop
"$python_bin" "$EVIDENCE/bench_checkout.py" "$BASE" "$FIX" /tmp/optics-checkout-bench \
  --samples 10 --chromedriver-pid "$chrome_driver_pid"

kill "$chrome_driver_pid"
```

The project generator uses `optics execute PROJECT --runner test_runner --output
plain` and the corresponding `--runner pytest` command. Selected runs add
`--include 'Broken checkout'`. Reversed runs swap the two case rows in the CSV.
Pool runs add `--on ChromeA ChromeB`. Isolated configs set
`browser_case_isolation: true`. The harness writes each config and CSV alongside
its CLI exit code and report. The retained JUnit files redact local path prefixes
and preserve case results.

The cleanup probe pauses the ChromeDriver New Session reply after Chrome is
running, signals the pool, and returns the reply. The worker issues Delete
Session, ChromeDriver reports zero live sessions, and the CLI exits 143.
[Cleanup probe](check_worker_cleanup.py) · [Observed session counts and exit code](worker-stop.json) ·
[Interrupted JUnit report](worker-stop-junit.xml)

## Measurements

Ten runs per driver and mode, 40 CLI processes in total. Before and after order
alternated between pairs. Each sample ran the same two healthy checkout cases with
the default runner and captures disabled. Every case passed. Timing instrumentation
wraps the actual Optics driver startup methods. The sampled peak sums resident
memory across the CLI and browser process tree, with ChromeDriver included for
Selenium. A sample is taken about every 50 ms and shared pages may be counted
more than once.

| Driver | Browser or session startup before → after | Context + page before → after | Suite median before → after | Peak summed RSS median before → after |
| --- | --- | --- | --- | --- |
| Playwright | 197 → 189 ms (one launch each) | 200 → 195 + 63 ms | 1.757 → 1.829 s (+4%) | 972.1 → 972.8 MiB |
| Selenium | 302 → 294 + 307 ms | Included in New Session | 1.062 → 1.439 s (+36%) | 831.7 → 807.6 MiB |

Playwright adds one warm context. Selenium starts a second Chrome process. The
observed RSS ranges overlap for each driver. Playwright measured 928.0–974.6 MiB
before and 946.0–974.8 MiB after. Selenium measured 787.8–838.3 MiB before and
781.6–851.5 MiB after. [Benchmark harness](bench_checkout.py) · [All samples](benchmark.json)
