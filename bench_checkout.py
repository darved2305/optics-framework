"""Time the Optics CLI on a healthy checkout suite and sample browser-tree RSS."""
import argparse
from functools import partial, wraps
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
from threading import Thread
import time

from run_checkout import HERE, project, verdicts


def instrument_cli(engine, trace_path):
    def record(name, started):
        with open(trace_path, 'a') as trace:
            trace.write(json.dumps({'operation': name, 'seconds': time.perf_counter() - started}) + '\n')

    if engine == 'playwright':
        from optics_framework.engines.drivers.playwright import Playwright

        def clock(method):
            @wraps(method)
            async def timed(self, *args, **kwargs):
                started = time.perf_counter()
                try:
                    return await method(self, *args, **kwargs)
                finally:
                    record(method.__name__, started)
            return timed

        Playwright._launch_browser = clock(Playwright._launch_browser)
        Playwright._open_new_context = clock(Playwright._open_new_context)
    else:
        from optics_framework.engines.drivers.selenium import SeleniumDriver
        original = SeleniumDriver.start_session

        @wraps(original)
        def start_session(self, *args, **kwargs):
            new = self.driver is None
            started = time.perf_counter()
            try:
                return original(self, *args, **kwargs)
            finally:
                if new:
                    record('start_session', started)

        SeleniumDriver.start_session = start_session

    from optics_framework.helper.cli import main
    sys.argv = ['optics', *sys.argv[4:]]
    main()


def tree_rss(roots):
    rows = [tuple(map(int, line.split())) for line in subprocess.check_output(
        ['ps', '-axo', 'pid=,ppid=,rss='], text=True).splitlines()]
    included = set(roots)
    while True:
        descendants = {pid for pid, parent, _ in rows if parent in included}
        if descendants <= included:
            break
        included.update(descendants)
    return sum(rss for pid, _, rss in rows if pid in included) / 1024


class SilentHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def bench(args):
    args.output.mkdir(parents=True, exist_ok=True)
    raw = []
    handler = partial(SilentHandler, directory=HERE)
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for engine in ('playwright', 'selenium'):
                for sample in range(1, args.samples + 1):
                    modes = ('before', 'after') if sample % 2 else ('after', 'before')
                    for mode in modes:
                        repo = args.baseline if mode == 'before' else args.fixed
                        path = args.output.resolve() / f'{engine}-{mode}-{sample}'
                        project(path, f'http://127.0.0.1:{server.server_port}', engine, 'full',
                                isolate=mode == 'after', healthy=True)
                        config = path / 'config.yaml'
                        config.write_text(config.read_text().replace('save_captures: true', 'save_captures: false'))
                        trace = path / 'starts.jsonl'
                        trace.unlink(missing_ok=True)
                        wall_start = time.perf_counter()
                        with (path / 'cli.log').open('w') as log, subprocess.Popen(
                            [sys.executable, __file__, 'instrument', engine, str(trace),
                             'execute', str(path), '--output', 'none'],
                            cwd=repo, env={**os.environ, 'PYTHONPATH': str(repo.resolve())},
                            stdout=log, stderr=subprocess.STDOUT,
                        ) as process:
                            roots = [process.pid]
                            if engine == 'selenium':
                                roots.append(args.chromedriver_pid)
                            peak = 0
                            while process.poll() is None:
                                peak = max(peak, tree_rss(roots))
                                try:
                                    process.wait(timeout=0.05)
                                except subprocess.TimeoutExpired:
                                    pass
                            wall = time.perf_counter() - wall_start
                            if process.returncode:
                                raise RuntimeError(f'Suite exited {process.returncode}. See {log.name}')
                        row = {'engine': engine, 'mode': mode, 'sample': sample, 'suite_s': wall,
                               'peak_rss_mib': peak, 'starts': [json.loads(line) for line in trace.read_text().splitlines()],
                               'junit': list(verdicts(path / 'execution_output/junit_output.xml'))}
                        raw.append(row)
                        (args.output / 'benchmark.json').write_text(json.dumps(raw, indent=2) + '\n')
                        print(engine, mode, sample, f'{wall:.3f}s', f'{peak:.1f} MiB', flush=True)
        finally:
            server.shutdown()

    for engine in ('playwright', 'selenium'):
        for mode in ('before', 'after'):
            rows = [row for row in raw if row['engine'] == engine and row['mode'] == mode]
            summary = {key: round(statistics.median(row[key] for row in rows), 3)
                       for key in ('suite_s', 'peak_rss_mib')}
            names = sorted({start['operation'] for row in rows for start in row['starts']})
            for name in names:
                times = [[start['seconds'] for start in row['starts'] if start['operation'] == name] for row in rows]
                summary[name] = [round(statistics.median(slot), 3) for slot in zip(*times)]
            print(engine, mode, summary)


if __name__ == '__main__':
    if sys.argv[1] == 'instrument':
        instrument_cli(sys.argv[2], sys.argv[3])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('baseline', type=Path)
        parser.add_argument('fixed', type=Path)
        parser.add_argument('output', type=Path)
        parser.add_argument('--samples', type=int, default=10)
        parser.add_argument('--chromedriver-pid', type=int, required=True)
        bench(parser.parse_args())
