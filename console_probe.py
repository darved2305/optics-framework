"""Windows only: which console events reach a pool and its spawn workers, and as which Python signal.

The outer process starts a 'pool' in a new process group (as a CI runner or a test does), the pool spawns one worker
with multiprocessing, and the outer process sends CTRL_BREAK_EVENT to the group. Each of the two reports which
handler ran. Prints JSON lines.
"""
import json
import multiprocessing
import os
import signal
import subprocess
import sys
import time

HERE = os.path.abspath(__file__)


def _report(who: str, out) -> None:
    seen = []

    def handler(signum, _frame):
        seen.append(signal.Signals(signum).name)

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        signal.signal(getattr(signal, name), handler)
    out(("ready", who))
    end = time.monotonic() + 6
    while time.monotonic() < end:
        time.sleep(0.05)
    out(("seen", who, seen))


def worker(link) -> None:
    _report("worker", link.send)


def pool() -> None:
    context = multiprocessing.get_context("spawn")
    ours, theirs = context.Pipe()
    process = context.Process(target=worker, args=(theirs,))
    process.start()
    theirs.close()
    print(json.dumps(ours.recv()), flush=True)
    _report("pool", lambda message: print(json.dumps(message), flush=True))
    print(json.dumps(ours.recv()), flush=True)
    process.join()


def main() -> None:
    if sys.argv[1:] == ["pool"]:
        pool()
        return
    run = subprocess.Popen([sys.executable, "-I", HERE, "pool"], stdout=subprocess.PIPE, text=True,
                           creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    ready = 0
    for line in run.stdout:
        print("outer got", line.strip(), flush=True)
        if '"ready"' in line:
            ready += 1
            if ready == 2:
                time.sleep(0.5)
                os.kill(run.pid, signal.CTRL_BREAK_EVENT)
                print(json.dumps({"sent": "CTRL_BREAK_EVENT to the pool's group"}), flush=True)
    print(json.dumps({"pool_exit": run.wait(20)}), flush=True)


if __name__ == "__main__":
    main()
