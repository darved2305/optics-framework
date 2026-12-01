"""How fast, and whether at all, a stop reaches a spawned worker whose main thread is blocked.

Mirrors optics execute --on: the parent spawns a child with multiprocessing's spawn context and talks to it over pipes.
The child installs a stop handler as run_until_stopped does (raise KeyboardInterrupt, ignore further stops), blocks its
main thread in one way a keyword can, and reports when the handler ran and whether its `finally` (the cleanup that
writes the report and ends the driver session) ran. Prints one JSON line per (delivery, block) pair.
"""
import asyncio
import json
import multiprocessing
import os
import platform
import signal
import socket
import subprocess
import sys
import threading
import time
import _thread

BLOCK_S = 8.0
WAIT_S = 12.0


def _block(kind: str, ready) -> None:
    if kind == "time.sleep":
        ready()
        time.sleep(BLOCK_S)
    elif kind == "asyncio idle":  # the worker waiting for the pool's answer: to_thread(link.recv)
        async def idle():
            loop = asyncio.get_running_loop()
            ready()
            await loop.run_in_executor(None, time.sleep, BLOCK_S)
        asyncio.run(idle())
    elif kind == "asyncio + time.sleep":  # a keyword: sync code inside the runner's coroutine
        async def step():
            ready()
            time.sleep(BLOCK_S)
        asyncio.run(step())
    elif kind == "socket recv":  # a driver call to a server that has not answered yet
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        client = socket.create_connection(server.getsockname())
        ready()
        client.settimeout(BLOCK_S)
        try:
            client.recv(1)
        except socket.timeout:
            pass
    elif kind == "subprocess wait":  # adb, a shell keyword
        child = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({BLOCK_S})"])
        ready()
        child.wait()
    elif kind == "lock wait":  # waiting on another thread
        event = threading.Event()
        ready()
        event.wait(BLOCK_S)
    elif kind == "python loop":
        ready()
        end = time.monotonic() + BLOCK_S
        while time.monotonic() < end:
            pass


def child(link, stop_link, kind: str, delivery: str, signum: int) -> None:
    state = {"handled": None, "cleanup": False, "error": None}

    def handler(num, _frame):
        for stop in (signal.SIGINT, signal.SIGTERM):
            signal.signal(stop, signal.SIG_IGN)
        state["handled"] = time.perf_counter()
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)

    def listen():
        try:
            message = stop_link.recv()
        except EOFError:
            return
        sent = time.perf_counter()
        state["received"] = sent
        if delivery == "pipe+interrupt_main":
            _thread.interrupt_main(message)
        elif delivery == "pipe+raise_signal":
            signal.raise_signal(message)
        elif delivery == "pipe+pthread_kill":
            signal.pthread_kill(threading.main_thread().ident, message)

    if delivery.startswith("pipe"):
        threading.Thread(target=listen, daemon=True).start()
    started = None
    try:
        def ready():
            nonlocal started
            started = time.perf_counter()
            link.send(("ready", started))
        _block(kind, ready)
        link.send(("done", {"outcome": "not stopped"}))
        return
    except KeyboardInterrupt:
        pass
    except BaseException as error:  # noqa: BLE001 - reported, not hidden
        state["error"] = repr(error)
    finally:
        state["cleanup"] = True
    link.send(("done", {"outcome": "stopped", "handled_at": state["handled"], "received_at": state.get("received"),
                        "error": state["error"], "cleanup": state["cleanup"]}))


def trial(context, kind: str, delivery: str, signum: int) -> dict:
    ours, theirs = context.Pipe()
    stop_ours, stop_theirs = context.Pipe()
    process = context.Process(target=child, args=(theirs, stop_theirs, kind, delivery, signum))
    process.start()
    theirs.close()
    stop_theirs.close()
    result = {"os": platform.system(), "python": platform.python_version(), "block": kind, "delivery": delivery,
              "signal": signal.Signals(signum).name}
    if not ours.poll(30):
        process.kill()
        return {**result, "outcome": "child never ready"}
    ours.recv()
    time.sleep(0.3)  # let the child settle into its block
    sent = time.perf_counter()  # perf_counter is system-wide on Linux, macOS and Windows: comparable across processes
    if delivery == "os.kill":
        os.kill(process.pid, signum)
    else:
        stop_ours.send(signum)
    if ours.poll(WAIT_S):
        try:
            _, body = ours.recv()
        except EOFError:
            body = {"outcome": "ended without a word"}
    else:
        body = {"outcome": f"no answer in {WAIT_S:g} s"}
    ended = time.perf_counter()
    process.join(5)
    if process.is_alive():
        process.kill()
        process.join()
    result.update(outcome=body.get("outcome"), exitcode=process.exitcode, cleanup=body.get("cleanup"),
                  error=body.get("error"))
    if body.get("handled_at"):
        result["stop_to_handler_ms"] = round((body["handled_at"] - sent) * 1000, 3)
    if body.get("received_at"):
        result["stop_to_listener_ms"] = round((body["received_at"] - sent) * 1000, 3)
    if result["outcome"] != "stopped":
        result["wall_ms"] = round((ended - sent) * 1000, 1)
    return result


def main() -> None:
    context = multiprocessing.get_context("spawn")
    deliveries = ["os.kill", "pipe+interrupt_main", "pipe+raise_signal"]
    if hasattr(signal, "pthread_kill"):
        deliveries.append("pipe+pthread_kill")
    blocks = ["python loop", "time.sleep", "asyncio idle", "asyncio + time.sleep", "socket recv", "subprocess wait",
              "lock wait"]
    signums = [signal.SIGINT, signal.SIGTERM]
    only = sys.argv[1:]
    for delivery in deliveries:
        for signum in signums:
            for kind in blocks:
                if only and delivery not in only:
                    continue
                print(json.dumps(trial(context, kind, delivery, signum)), flush=True)


if __name__ == "__main__":
    main()
