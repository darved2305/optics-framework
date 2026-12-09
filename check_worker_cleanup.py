"""Stop a real Selenium pool worker while ChromeDriver is returning New Session."""
import argparse
from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import subprocess
from threading import Event, Thread
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from run_checkout import HERE, project, verdicts

DRIVER = 'http://127.0.0.1:19515'
ready = Event()
release = Event()


class DriverProxy(BaseHTTPRequestHandler):
    def forward(self):
        length = int(self.headers.get('Content-Length', '0'))
        data = self.rfile.read(length) if length else None
        request = Request(DRIVER + self.path, data=data, method=self.command,
                          headers={'Content-Type': 'application/json'})
        try:
            response = urlopen(request, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            if self.command == 'POST' and self.path == '/session':
                ready.set()
                if not release.wait(20):
                    raise TimeoutError('New Session reply was never released')
            self.send_response(response.code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    do_GET = do_POST = do_DELETE = forward


def active_sessions():
    with urlopen(f'{DRIVER}/sessions', timeout=5) as response:
        return len(json.load(response)['value'])


def run(output, optics):
    output = output.resolve()
    handler = partial(SimpleHTTPRequestHandler, directory=HERE)
    with (ThreadingHTTPServer(('127.0.0.1', 0), DriverProxy) as proxy,
          ThreadingHTTPServer(('127.0.0.1', 0), handler) as site):
        for server in (proxy, site):
            Thread(target=server.serve_forever, daemon=True).start()
        try:
            project(output, f'http://127.0.0.1:{site.server_port}', 'selenium', 'full',
                    isolate=True, pool=True, healthy=True)
            config = output / 'config.yaml'
            config.write_text(config.read_text().replace(':19515', f':{proxy.server_port}'))
            before = active_sessions()
            with (output / 'cli.log').open('w') as log, subprocess.Popen(
                [optics, 'execute', str(output), '--on', 'ChromeA', '--output', 'plain'],
                stdout=log, stderr=subprocess.STDOUT,
            ) as cli:
                if not ready.wait(20):
                    cli.kill()
                    raise RuntimeError('The worker did not start a Chrome session')
                during = active_sessions()
                cli.send_signal(signal.SIGTERM)
                time.sleep(0.25)
                waiting = cli.poll() is None
                release.set()
                exit_code = cli.wait(timeout=20)
            after = active_sessions()
            results = {'before': before, 'during': during, 'after': after,
                       'waited_for_start': waiting, 'exit_code': exit_code,
                       'junit': list(verdicts(output / 'execution_output/junit_output.xml'))}
            (output / 'cleanup.json').write_text(json.dumps(results, indent=2) + '\n')
            print(results)
            assert (before, during, after, waiting, exit_code) == (0, 1, 0, True, 143)
        finally:
            release.set()
            proxy.shutdown()
            site.shutdown()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--optics', default=os.getenv('OPTICS_CLI', 'optics'))
    args = parser.parse_args()
    run(args.output, args.optics)
