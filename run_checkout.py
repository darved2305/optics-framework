"""Exercise the installed Optics CLI against the local demo checkout."""
import argparse
import csv
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import threading
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
STACKS = {
    'playwright': '''\
driver_sources:
  - playwright:
      enabled: true
      capabilities: {channel: chrome, headless: true}
elements_sources:
  - playwright_find_element: {enabled: true}
  - playwright_screenshot: {enabled: true}
  - playwright_page_source: {enabled: true}
''',
    'selenium': '''\
driver_sources:
  - selenium:
      enabled: true
      url: http://127.0.0.1:19515
      capabilities:
        browserName: chrome
        goog:chromeOptions:
          args: ["--headless=new", "--window-size=1280,800"]
elements_sources:
  - selenium_find_element: {enabled: true}
  - selenium_screenshot: {enabled: true}
  - selenium_page_source: {enabled: true}
''',
}


def csv_file(path, header, rows):
    with path.open('w', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(header)
        writer.writerows(rows)


def project(path, site, engine, order, isolate=False, pool=False, healthy=False):
    path.mkdir(parents=True, exist_ok=True)
    config = 'save_captures: true\nhalt_duration: 0\n'
    if isolate:
        config += 'browser_case_isolation: true\n'
    stack = STACKS[engine]
    if pool:
        stack = 'devices:\n' + ''.join(
            f'  {name}:\n' + ''.join(f'    {line}\n' for line in stack.splitlines())
            for name in ('ChromeA', 'ChromeB')
        )
    (path / 'config.yaml').write_text(config + stack)
    cases = [('Place order', 'Healthy'), ('Broken checkout', 'Broken')]
    if order == 'reverse':
        cases.reverse()
    csv_file(path / 'cases.csv', ('test_case', 'test_step'),
             [('Test Setup', 'Open'), *cases, ('Test Teardown', 'After')])
    csv_file(path / 'modules.csv',
             ('module_name', 'module_step', 'param_1', 'param_2'), [
        ('Open', 'Launch App', site + '/checkout.html'),
        ('Healthy', 'Press Element', 'css=#checkout'),
        ('Healthy', 'Assert Presence', 'css=#receipt:not([hidden])', '0'),
        ('Broken', 'Launch App', site + '/checkout.html' + ('' if healthy else '?broken=1')),
        ('Broken', 'Press Element', 'css=#checkout'),
        ('Broken', 'Assert Presence', 'css=#receipt:not([hidden])', '0'),
        ('After', 'Assert Presence', 'css=#checkout', '0'),
    ])


def verdicts(report):
    for case in ET.parse(report).iter('testcase'):
        status = case.get('status')
        if status is None:
            status = 'FAIL' if case.find('failure') is not None else 'ERROR' if case.find('error') is not None else 'PASS'
        yield (case.get('name'), status)


def run(args):
    handler = functools.partial(SimpleHTTPRequestHandler, directory=HERE)
    with ThreadingHTTPServer(('127.0.0.1', 19514), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for engine in args.engines:
                for runner in args.runners:
                    for order in args.orders:
                        path = args.output.resolve() / f'{engine}-{runner}-{order}'
                        project(path, 'http://127.0.0.1:19514', engine, order, args.isolate, args.pool, args.healthy)
                        command = [args.optics, 'execute', str(path), '--runner', runner, '--output', 'plain']
                        if order == 'selected':
                            command += ['--include', 'Broken checkout']
                        if args.pool:
                            command += ['--on', 'ChromeA', 'ChromeB']
                        if args.repeat > 1:
                            command += ['--repeat', str(args.repeat)]
                        with (path / 'cli.log').open('w') as log:
                            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=False)
                        print(f'{path.name} exit={result.returncode} {list(verdicts(path / "execution_output/junit_output.xml"))}', flush=True)
                        (path / 'exit-code.txt').write_text(f'{result.returncode}\n')
        finally:
            server.shutdown()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--optics', default=os.getenv('OPTICS_CLI', 'optics'))
    parser.add_argument('--engines', nargs='+', default=list(STACKS))
    parser.add_argument('--runners', nargs='+', default=['test_runner', 'pytest'])
    parser.add_argument('--orders', nargs='+', default=['full', 'selected', 'reverse'])
    parser.add_argument('--isolate', action='store_true')
    parser.add_argument('--pool', action='store_true')
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--healthy', action='store_true')
    run(parser.parse_args())
