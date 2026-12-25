"""cap.py <pid> <cores>: hold a gunicorn to so many cores of this machine, by stopping and
continuing its workers. For the load test only (README.md); needs psutil."""

import contextlib
import sys
import time

import psutil

root = psutil.Process(int(sys.argv[1]))
cap = float(sys.argv[2])
seen = {}


def procs():
    try:
        return [
            p
            for p in root.children(recursive=True)
            if "python" in p.name().lower() or "gunicorn" in p.name().lower()
        ]
    except psutil.Error:
        return []


def used():
    for p in procs():
        try:
            t = p.cpu_times()
            seen[p.pid] = t.user + t.system
        except psutil.Error:
            pass
    return sum(seen.values())


budget = 0
last = time.monotonic()
u0 = used()
while root.is_running() and root.status() != "zombie":
    time.sleep(0.02)
    now = time.monotonic()
    u = used()
    budget = min(budget + (now - last) * cap, 0.1 * cap) - (u - u0)
    last = now
    u0 = u
    if budget < 0:
        ps = procs()
        for p in ps:
            with contextlib.suppress(psutil.Error):
                p.suspend()
        time.sleep(min(0.2, -budget / cap))
        for p in ps:
            with contextlib.suppress(psutil.Error):
                p.resume()
