# Hosted failure evidence reproduction

The scripts drive real `optics serve` and `optics mcp` CLI processes on free loopback ports against a disposable checkout fixture. The REST client is HTTPX, the MCP client is FastMCP 4.0.3, and the target driver is Playwright Chromium. No external accounts are needed. The captured run used macOS on arm64, Python 3.13.18 and Chromium 153.0.8010.12. Chrome screenshots in the draft are local files. The before/after screenshots render actual captured replies and the checkout screenshot comes from the live Optics browser.

Run from this directory with the same Optics development environment for both revisions. From the feature worktree, `poetry install --with dev,test -E playwright -E mcp` and `poetry run playwright install chromium` install the backend and client if needed. Set `OPTICS_PYTHON` to that environment's Python executable.

```sh
feature=../../wt-hosted-failure-evidence-pr
baseline=/tmp/optics-hosted-evidence-main
# Create the baseline only if it does not already exist:
# git -C ../../optics-framework worktree add --detach "$baseline" d99226bd7541415b09615b10296e280478f4f05e

"$OPTICS_PYTHON" journey.py "$baseline" > before.jsonl
"$OPTICS_PYTHON" journey.py "$feature" after > after.jsonl
"$OPTICS_PYTHON" journey.py "$feature" mcp-off > mcp-off.jsonl
"$OPTICS_PYTHON" journey.py "$feature" legacy > legacy.jsonl
"$OPTICS_PYTHON" journey.py "$feature" cancellation > cancellation.jsonl
"$OPTICS_PYTHON" journey.py "$feature" screenshot > checkout.jsonl
"$OPTICS_PYTHON" benchmark.py "$baseline" "$feature" > benchmark.jsonl
"$OPTICS_PYTHON" render.py
```

The launcher sets the operator flag, provides two named synthetic callers, and selects the source tree with `PYTHONPATH`. The bounds run injects a short-lived store inside the child process and uses the production HTTP routes. The benchmark rotates the order of three configurations, discards five warm-up calls in each block, and measures 80 successful `Assert Presence` round trips per block.

From the feature worktree:

```sh
PYTHONPATH=. "$OPTICS_PYTHON" -m pytest -o addopts=''   tests/integration/test_hosted_failure_evidence.py tests/units -q

"$OPTICS_PYTHON" -m pre_commit run --files CLAUDE.md Docker/deployment.md   scripts/check_layers.py optics_framework/common/failure_evidence.py   optics_framework/common/expose_api.py optics_framework/common/keyword_outcome.py   optics_framework/common/session_manager.py optics_framework/helper/mcp_server.py   tests/units/common/test_failure_evidence.py tests/integration/test_hosted_failure_evidence.py
```

Run the branch's REST regression against main with `PYTHONPATH=.` from the baseline checkout and pass the absolute path to the branch's test file to `pytest -o addopts='' --import-mode=importlib -q`. Both cases fail on the missing `failure_evidence_ref`.

The benchmark measures REST client round-trip time on this machine with the same synthetic checkout. It does not characterize remote network latency or other drivers. The before and after transcripts include the old immediate error replies so the change in what survives teardown is reviewable.

The comparisons follow the proof used in [#907](https://github.com/mozarkai/optics-framework/pull/907) for owner isolation and [#853](https://github.com/mozarkai/optics-framework/pull/853) for real Chromium and FastMCP runs. The scoring entries are in the docs repository at `225346b:content/leaderboard/reviews.json`.
