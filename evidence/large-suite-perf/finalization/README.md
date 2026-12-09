# Report finalization follow-up

The original PR head was `72bd22b91a917d924eec1390c7da27a64738c96c`. The updated head is `168112b362c87e3d3fd908a5446c8318ede6d8a1`. Both ran on the same Apple M6 with CPython 3.12.16, using the fixture generator and phase instrumentation from the [original benchmark](../REPRODUCE.md).

## 15,000 passing cases with JSON logging enabled

Each median covers three trials per revision with alternating run order. Peak RSS is the parent process maximum. Wall-time ranges are in parentheses.

| Measure | Original PR | Updated PR |
| --- | ---: | ---: |
| Wall time | 6.619 s (6.614–6.792) | **5.883 s (5.856–6.155)** |
| JUnit and JSON finalization | 1.520 s | **0.841 s** |
| Parent peak RSS | 708.8 MiB | **372.6 MiB** |
| JUnit report size | 6.581 MiB | 6.581 MiB |
| JSON event log size | 41.238 MiB | 41.238 MiB |

All three paired runs produced matching normalized JUnit and JSON. The normalizer removes run-specific UUIDs and timestamps and compares names, verdicts, order, and event relationships. [Per-trial measurements](15k-json.json)

## Two headed Chrome workers

The fixture had six selected cases per worker with JSON logging enabled. The before and after runs had **32 passing and 8 failing result rows**, including setup and teardown. The intentional failure was an expression that divides by zero. Both revisions produced matching normalized JUnit, JSON and HTML. Chrome opened Case 00001 on ChromeA, decoded the failure JPEG, and followed its page-source link to the fixture. The browser comparison checks report behavior. [Per-run measurements](chrome-pool.json)

| Original PR | Updated PR |
| --- | --- |
| ![Original pool report with Case 00001 expanded](screenshots/original-pr.png) | ![Updated pool report with Case 00001 expanded](screenshots/updated-pr.png) |

## Reproduce

Use `ORIGINAL_PR` and `UPDATED_PR` for checkout paths and set `PYTHON` to the benchmark environment's interpreter. From this directory, run the original harness.

```sh
"$PYTHON" ../bench.py --run /tmp/optics-log-15k --kind light --size 15000 --json-log \
  --samples 3 --source "published=$ORIGINAL_PR" --source "candidate=$UPDATED_PR"
"$PYTHON" ../parity.py /tmp/optics-log-15k

"$PYTHON" ../bench.py --run /tmp/optics-report-chrome --kind pool --size 6 --json-log \
  --source "published=$ORIGINAL_PR" --source "candidate=$UPDATED_PR"
"$PYTHON" ../parity.py /tmp/optics-report-chrome
```

The export regression runs through the session's report registry. On the original head, an unencodable event truncated the previous complete log to zero bytes. On the updated head, the file stayed byte-for-byte intact. A separate instrumented project run observed **two report writes → one** and verified that both artifacts were readable before session teardown.
