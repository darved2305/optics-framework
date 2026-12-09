# Reproduce the large-suite measurements

The runs used an Apple M6 Mac18,1 with 16 GiB RAM, macOS 27.2.1, CPython 3.12.16, Playwright 1.63.0 and installed Google Chrome 158.0.8127.108. The same Python environment served all revisions via `PYTHONPATH`. The dependency snapshot is in [raw/dependencies.txt](raw/dependencies.txt). The measurement harness separately used psutil 7.2.2. For headed runs, use an active desktop session with Google Chrome installed.

## Worktrees and environment

Clone the upstream repo and create the worktrees from its checkout. Set `evidence` to the absolute path of this directory and `branch` to the PR checkout. `$python` is any CPython 3.12 virtual environment with the recorded dependencies. For a standard project install use `poetry install --with dev,test --extras playwright`, then install psutil in the measurement environment.

```sh
base=bc51195f1f1fb4e68158667348e5cce4175062fc
git fetch origin main
git worktree add --detach ../scale-main "$base"
git worktree add --detach ../scale-indexes "$base"
git worktree add --detach ../scale-retention "$base"
git worktree add --detach ../scale-runner-only "$base"
git worktree add --detach ../scale-junit-only "$base"
git -C ../scale-indexes apply --unidiff-zero "$evidence/raw/indexes.patch"
git -C ../scale-retention apply --unidiff-zero "$evidence/raw/retention.patch"
git -C ../scale-runner-only apply --unidiff-zero --include=optics_framework/common/runner/test_runnner.py "$evidence/raw/indexes.patch"
git -C ../scale-junit-only apply --unidiff-zero --include=optics_framework/common/Junit_eventhandler.py "$evidence/raw/indexes.patch"
```

## Profile and measure

`bench.py` writes the CSV project and invokes the normal Optics CLI's `main()` with `execute <project> --output none`. The interrupted run uses `--output plain` and sends SIGINT once the Sleep keyword starts on both workers. Chrome fixtures use `--on ChromeA ChromeB` for pooled runs, adding `--split` for split scheduling. All non-interruption runs use an event drain timeout of 15 seconds, fresh output directories and disabled update checks.

```sh
out=$(mktemp -d)
run() {
    track=$1
    shift
    "$python" "$evidence/bench.py" --run "$out/$track" "$@"
}
pair() {
    track=$1
    shift
    run "$track" --source main=../scale-main --source branch="$branch" "$@"
}
run profile-main-light --source main=../scale-main --kind light --size 15000 --profile
run profile-main-pool --source main=../scale-main --kind pool --size 180 --profile
run independent-baseline --source main=../scale-main --kind light --size 15000 --samples 2
run light-15000 --source main=../scale-main --source indexes=../scale-indexes \
    --source retention=../scale-retention --source branch="$branch" --kind light --size 15000 --samples 4
pair light-2000 --kind light --size 2000 --samples 3
pair light-json-5000 --kind light --size 5000 --samples 3 --json-log
pair repeat-20 --kind light --size 20 --repeat 3
pair stop-pool --kind pool --size 8 --stop
pair browser-9 --kind browser --size 9 --samples 3
pair pool-6 --kind pool --size 6 --samples 3 --json-log
pair pool-24 --kind pool --size 24 --samples 3
pair split-pool-18 --kind pool --size 18 --split
pair pool-light-8000 --kind pool-light --size 8000 --samples 3 --timeout 240
pair profile-branch-15000 --kind light --size 15000 --profile
run individual-indexes --source main=../scale-main --source runner=../scale-runner-only \
    --source junit=../scale-junit-only --kind light --size 15000 --samples 3
OPTICS_BENCH_WORKER_PROFILE=1 run profile-worker-pool --source main=../scale-main --kind pool --size 24 --profile
"$python" "$evidence/summarize.py" "$out"/light-15000 "$out"/individual-indexes "$out"/light-2000 \
    "$out"/light-json-5000 "$out"/browser-9 "$out"/pool-6 "$out"/pool-24 "$out"/pool-light-8000
"$python" -m pstats "$out/profile-main-light/01-main/phases.prof"
```

Planning times cover construction of the parent project, pool plan and runner result state, plus the normal runner's plan registration. The JUnit/JSON and HTML columns measure close and pool HTML generation in the parent. Execution is the remainder within the launcher. It includes child plans, browser startup, event handling, waits, and worker report finalization in pooled runs. CLI wall also includes starting Python and process exit. Medians of separate phases need not add exactly to the median wall.

Parent RSS is the macOS high-water mark for the CLI process from `getrusage(RUSAGE_SELF)`. The tree column uses the maximum simultaneous sum sampled every 40 ms via psutil for the parent and descendants, including Python workers, Playwright, and Chrome. Shared pages are counted in each process and peaks between samples can be missed.

## Compare and open reports

```sh
for track in light-15000 light-2000 light-json-5000 repeat-20 stop-pool browser-9 pool-6 pool-24 pool-light-8000; do
    "$python" "$evidence/parity.py" "$out/$track"
done
"$python" "$evidence/split_parity.py" "$out/split-pool-18" 18
"$python" "$evidence/capture_report.py" "$out/pool-24/01-main/project/execution_output/report.html" main.png
"$python" "$evidence/capture_report.py" "$out/pool-24/01-branch/project/execution_output/report.html" branch.png
```

The exact comparison normalizes generated UUIDs via first occurrence, timestamps, durations, lookup timing values and the remaining assertion timeout in log messages. Fixed IDs, test cases, repeat identity, steps, verdicts, messages, codes, device columns, and event relationships and ordering are compared. HTML attachment checks open the referenced page source, check its fixture marker, and verify that embedded JPEG bytes correspond to the correct case and device. The split check independently validates assignment attribution and per-device order for each revision, then compares the logical case and step results across the two assignments.
