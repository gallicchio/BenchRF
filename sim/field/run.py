#!/usr/bin/env python3
"""The queue: solves the windows of windows.py that are not solved yet, one run at a time (one run with 12 threads is faster on bell
than several side by side: 299 million cells a second against 184 for four of three threads and 156 for six of two).

    PY=~/.local/micromamba/envs/em/bin/python
    setsid nohup $PY sim/field/run.py col3 col4 [--threads 12] [--ports drive|all|1,5] > build/field/queue.log 2>&1 &
    setsid nohup $PY sim/field/run.py serve > build/field/queue.log 2>&1 &         takes the first unsolved window named in
                                                    build/field/todo.txt, again and again, so the order can change while it runs
    $PY sim/field/run.py stop                       ends the queue and its solve, nothing else (build/field/queue.pid)

A window is solved again only when its copper, parts or mesh changed: a result's name holds the hash of all of them. "drive" (the
default) drives the chips' pads and the coax; a line's own reflection follows from those (chain.py). A run whose field energy climbs
22 dB over the least since its peak is stopped: it is unstable. build/field/THREADS, if there is one, gives the number of threads.
"""
import os
import re
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "build", "field")
PID = os.path.join(BASE, "queue.pid")


def threads(default):
    try:
        return int(open(os.path.join(BASE, "THREADS")).read())
    except (OSError, ValueError):
        return default


def one(name, port, thr):
    """A child process: openEMS prints its energy as it goes, the parent reads it."""
    log = os.path.join(BASE, "log", "%s_p%s.txt" % (name.replace(":", "_"), port))
    os.makedirs(os.path.dirname(log), exist_ok=True)
    c = subprocess.Popen(["nice", "-n", "19", sys.executable, "-u", os.path.abspath(__file__), "child", name, str(port), str(thr)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    open(PID, "w").write("%d %d\n" % (os.getpid(), c.pid))
    peak, least, why = -1.0, None, ""
    with open(log, "w") as f:
        for line in c.stdout:
            f.write(line)
            f.flush()
            m = re.search(r"Energy: ~([\d.e+-]+)", line)
            if m:
                e = float(m.group(1))
                if e > peak and least is None:
                    peak = e
                elif e < peak / 2:
                    least = min(e, least or e)
                if least and e > least * 160 or e != e:
                    why = "unstable: energy %.2g after %.2g" % (e, least or 0)
                    os.killpg(c.pid, signal.SIGKILL)
                    break
    c.wait()
    last = [l for l in open(log) if l.startswith("{")]
    return (last[-1].strip() if last and not c.returncode else "FAILED %s %s" % (c.returncode, why or open(log).read()[-600:]))


def serve():
    import windows as W
    bad = os.path.join(BASE, "failed.txt")                              # windows and runs not to be tried again: delete it to try them
    failed, idle = {tuple(l.split()) for l in open(bad)} if os.path.exists(bad) else set(), 0

    def fail(*what):
        failed.add(what)
        open(bad, "a").write(" ".join(what) + "\n")
    while idle < 1200:                                                  # it waits 100 minutes for more, then ends
        try:
            names = open(os.path.join(BASE, "todo.txt")).read().split()
        except OSError:
            names = []
        job = None
        for name in names:
            try:
                w = W.window(name)
            except Exception as e:
                if (name,) not in failed:
                    print(name, "cannot be built:", e, flush=True)
                    fail(name)
                continue
            job = next(((name, w, n) for n in w.drive if not os.path.exists(w.file(n)) and (w.key(), str(n)) not in failed), None)
            if job:
                break
        if not job:
            idle += 1
            time.sleep(5)
            continue
        idle = 0
        name, w, n = job
        t = time.time()
        r = one(name, n, threads(12))
        if r.startswith("FAILED") or not os.path.exists(w.file(n)):
            fail(w.key(), str(n))
        print("%s %s p%s %s: %.0f s %s" % (time.strftime("%H:%M"), name, n, W.label(w, n), time.time() - t, r if r.startswith("FAILED") else ""), flush=True)
        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), "serve"])         # so that changed windows are read again


def main(a):
    import windows as W
    thr, ports = 12, "drive"
    if "--threads" in a:
        k = a.index("--threads")
        thr = int(a[k + 1])
        del a[k:k + 2]
    if "--ports" in a:
        k = a.index("--ports")
        ports = a[k + 1]
        del a[k:k + 2]
    for name in a:
        w = W.window(name)
        todo = [n for n, s in w.ports.items() if ports == "all" or ports == "drive" and n in w.drive or str(n) in ports.split(",")]
        for n in todo:
            if os.path.exists(w.file(n)):
                print(name, n, "is solved", flush=True)
                continue
            t = time.time()
            r = one(name, n, threads(thr))
            print("%s %s p%s %s: %.0f s %s" % (time.strftime("%H:%M"), name, n, W.label(w, n), time.time() - t, r if r.startswith("FAILED") else ""), flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]:
        import json
        import windows as W
        print("\n" + json.dumps(W.window(sys.argv[2]).run(int(sys.argv[3]), threads=int(sys.argv[4]))), flush=True)
    elif sys.argv[1:2] == ["stop"]:
        q, c = map(int, open(PID).read().split())
        for p, f in ((q, os.kill), (c, os.killpg)):
            try:
                f(p, signal.SIGTERM)
            except ProcessLookupError:
                pass
    elif sys.argv[1:2] == ["serve"]:
        serve()
    else:
        os.makedirs(BASE, exist_ok=True)
        main(sys.argv[1:])
