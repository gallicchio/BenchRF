#!/usr/bin/env python3
"""Gives a running queue the cores that nobody else is using. Every ten minutes it writes build/field/THREADS, which run.py reads before
each run, from the machine's load of the last five minutes: 2 threads while the machine is busy, up to 12 when it is not, one core always
left free. It ends when the queue's log says that the queue is through, or after two days.

    nice -n 19 python3 sim/field/threads.py build/field/rest.log > build/field/threads.log 2>&1 &
"""
import os
import sys
import time

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "build", "field")
FILE = os.path.join(BASE, "THREADS")
LOG = sys.argv[1]
LEAST, MOST = 2, 12

end = time.time() + 2 * 86400
while time.time() < end and "the queue is through" not in open(LOG, errors="replace").read():
    try:
        own = int(open(FILE).read())                                    # about what the queue's solve is using now
    except (OSError, ValueError):
        own = 0
    load = os.getloadavg()[1]
    others = max(0.0, load - own)
    n = max(LEAST, min(MOST, int(os.cpu_count() - 1 - others)))
    with open(FILE + ".new", "w") as f:
        f.write("%d\n" % n)
    os.replace(FILE + ".new", FILE)
    print("%s load %.0f, of others %.0f: %d threads" % (time.strftime("%H:%M"), load, others, n), flush=True)
    time.sleep(600)
