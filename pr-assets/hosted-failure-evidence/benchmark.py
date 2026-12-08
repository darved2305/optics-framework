"""Same machine, clients and Chromium fixture for each warmed REST sample block."""
import sys
from pathlib import Path

import httpx

from journey import HEAD, benchmark, fixture, server

main, branch = map(lambda value: Path(value).resolve(), sys.argv[1:3])
modes = [(main, False, False, "main"), (branch, False, False, "branch off"),
         (branch, True, True, "branch opted in")]
with fixture() as url:
    for offset in range(len(modes)):
        for repo, enabled, opt, label in modes[offset:] + modes[:offset]:
            with server(repo, "serve", "bench", enabled) as (base, _):
                with httpx.Client(base_url=base, headers=HEAD, timeout=30) as client:
                    benchmark(client, url, opt, label)
