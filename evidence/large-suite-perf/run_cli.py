"""Time phase boundaries around the real Optics execute command."""
import cProfile
import json
import os
import resource
from collections import defaultdict
from functools import wraps
from pathlib import Path
from time import perf_counter

start = perf_counter()
from optics_framework.common.Junit_eventhandler import JUnitEventHandler  # noqa: E402
from optics_framework.common.runner.test_runnner import TestRunner  # noqa: E402
from optics_framework.helper import cli, device_pool, execute  # noqa: E402

phases = defaultdict(float)
depth = defaultdict(int)
phases["startup"] = perf_counter() - start


def measure(owner, method, phase):
    original = getattr(owner, method)

    @wraps(original)
    def timed(*args, **kwargs):
        started = perf_counter()
        depth[phase] += 1
        try:
            return original(*args, **kwargs)
        finally:
            depth[phase] -= 1
            if depth[phase] == 0:
                phases[phase] += perf_counter() - started

    setattr(owner, method, timed)


measure(execute.BaseRunner, "__init__", "planning")
measure(device_pool._Pool, "__init__", "planning")
measure(TestRunner, "_initialize_test_state", "planning")
measure(TestRunner, "_start_run", "planning")
measure(JUnitEventHandler, "close", "junit_json")
measure(device_pool, "write_report", "html")


if os.getenv("OPTICS_BENCH_WORKER_PROFILE"):
    worker_entry = device_pool.work

    def profile_worker(*args):
        started = perf_counter()
        profile = cProfile.Profile()
        try:
            return profile.runcall(worker_entry, *args)
        finally:
            target = Path(os.environ["OPTICS_BENCH_PHASES"]).with_suffix(f".worker-{os.getpid()}.prof")
            profile.dump_stats(str(target))
            phases["worker_elapsed"] = perf_counter() - started
            phases["process_peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            target.with_suffix(".json").write_text(json.dumps(dict(phases)))

    device_pool.work = profile_worker


if __name__ == "__main__":
    profile = cProfile.Profile() if os.getenv("OPTICS_BENCH_PROFILE") else None
    phase_path = Path(os.environ["OPTICS_BENCH_PHASES"])
    try:
        if profile:
            profile.enable()
        cli.main()
    finally:
        if profile:
            profile.disable()
            profile.dump_stats(str(phase_path.with_suffix(".prof")))
        phases["launcher_elapsed"] = perf_counter() - start
        phases["process_peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        phase_path.write_text(json.dumps(dict(phases)))
