# Camera final-screen verification

Main is `3723a7ca57082fe7888e2c209ea8c85e28546860`. Branch is `feat/camera-error-detection` at `6612573b`. The initial reproduction used main at `bc51195f`. The scripts bind loopback on an OS-assigned port. Output includes original screenshots, CLI exit codes, JUnit XML and logs.

## Requirements

Use Python 3.12+, the locked Optics test dependencies, Google Chrome and macOS with the Apple Vision extra installed. Run the commands below from this directory. If Apple Vision is installed into the environment, `APPLE_VISION_DEPS` can be empty. The scripts use `PYTHONPATH` to select an explicit checkout for each child process. The unit runs used the `airhand` 0.2.1 version pinned in `poetry.lock`.

```sh
export OPTICS_MAIN=/path/to/clean-main
export OPTICS_BRANCH=/path/to/feature-checkout

python repro_compare.py ./local-main --pythonpath "$OPTICS_MAIN:$APPLE_VISION_DEPS"
python repro_compare.py ./local-branch --pythonpath "$OPTICS_BRANCH:$APPLE_VISION_DEPS"
python cli_matrix.py ./paired-runs "$OPTICS_MAIN:$APPLE_VISION_DEPS" "$OPTICS_BRANCH:$APPLE_VISION_DEPS"
python browserstack_live.py ./live-runs "$OPTICS_MAIN:$APPLE_VISION_DEPS" "$OPTICS_BRANCH:$APPLE_VISION_DEPS"
```

The comparison opens the checkout page in Google Chrome and saves genuine browser screenshots as fixtures. The paired runner takes its input JPEGs from `main-recheck/fixture` beside the script. It wraps the existing final-screen function to measure elapsed time with `perf_counter` around the real call, then alternates which checkout runs first. The fixture counts camera requests directly. The failure controls serve a malformed JPEG or respond with HTTP 503 to the configured remote OCR request. Those controls run independently of the Apple Vision timing.

The BrowserStack script prompts for the username and access key without storing them. It uses one physical device session at a time and releases it on exit. Each HTTP request for the camera JPEG triggers a new Appium screenshot on the phone. The original PNG and JPEG sent to Optics are both saved. BrowserStack provides the display pixels, so this exercises the camera HTTP source with real Android and iOS screens. The Android mixed run also uses a local Chrome device with a page-source provider.

## Repository checks

```sh
cd "$OPTICS_BRANCH"
python -m pytest -o addopts= -q tests/units
python -m pytest -o addopts= -q tests/integration/test_final_screen_ocr.py tests/integration/test_devices_run.py
SONAR_LINT_BASE=upstream/main pre-commit run --files CLAUDE.md optics_framework/common/runner/test_runnner.py optics_framework/common/strategies.py tests/integration/test_final_screen_ocr.py
poetry build
cz check --rev-range upstream/main..HEAD
git diff --check upstream/main...HEAD
```

[Paired and edge-case runs](latest-matrix/summary.json) · [Main reproduction](latest-main.log) · [Branch reproduction](latest-branch.log)

To reproduce the regression through the integration test against main, run from the main worktree.

```sh
PYTHONPATH="$OPTICS_MAIN" python -m pytest --import-mode=importlib -o addopts= -q \
  "$OPTICS_BRANCH/tests/integration/test_final_screen_ocr.py" -k 'verdict_and_acquisitions and transient'
```

The assertion fails on main because the CLI returned `0` for the visible error with captures disabled.
