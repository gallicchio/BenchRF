#!/usr/bin/env python3
"""The bus between the trunk switches and the port switches: which throw serves which port, and on which track.

    python3 gen/busplan.py [--iters 400000] [--seed 1]      searches, and writes gen/busplan.json (committed)

The lines run north-south on F.Cu on a grid of 1.4 mm (the 14 mm of the jacks is ten slots) and east-west on B.Cu on
tracks 1.3 mm apart, with one through via where a line turns. The ground vias stand at the centres of the grid's cells,
so one via fences the lines of both layers, and every signal via has four of them 0.96 mm away.

28 lines cross the bus: trunks 1 and 2 to ports 2 to 8, trunks 3 and 4 to ports 1 to 7. (Trunks 1 and 2 reach port 1,
and trunks 3 and 4 port 8, through their extras switches, whose lines go up outside the bus.)

A riser (from a trunk switch, south) covers its slot from the south edge of the bus to its track; a drop (from a port
switch, north) covers its slot from the north to its track. Two lines that share a slot need the riser's track south of
the drop's. Two lines on one track need their ends two slots apart. The total of the vertical lengths does not depend on
the tracks, so what is minimised is the number of tracks, then the horizontal length, then the longest line.
"""
import argparse
import json
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "busplan.json")
PX, PY = 1.4, 1.3                                       # mm: the slot's and the track's pitch
PORT_K = {j: -35 + 10 * (j - 1) for j in range(1, 9)}   # slot of each port's column: x = -49 ... 49
TRUNK_K = {1: -16, 2: -6, 3: 6, 4: 16}                  # slot of each trunk switch: x = -22.4, -8.4, 8.4, 22.4
# the switch pin that each riser or drop slot (relative to the switch) belongs to. A trunk switch stands on its head
# (common to the south), so its pins 2-3-4 (RF1..RF4) are on the right; a port switch stands upright
RISER = {-2: "RF5", -3: "RF6", -4: "RF7", -5: "RF8", 2: "RF4", 3: "RF3", 4: "RF2", 5: "RF1"}
DROP = {-2: "RF4", -3: "RF2", 2: "RF5", 3: "RF7"}
X_THROW = {1: -5, 2: -5, 3: 5, 4: 5}                    # the throw that leads to the extras switch: the outer one, south
PORTS_OF = {1: range(2, 9), 2: range(2, 9), 3: range(1, 8), 4: range(1, 8)}
END_GAP = 2


def nets():
    return [(i, j) for i in (1, 2, 3, 4) for j in PORTS_OF[i]]


def start():
    """A sensible first assignment: sorted, so that lines going one way leave on that side."""
    r, d = {}, {}
    for i in TRUNK_K:
        slots = sorted(k for k in RISER if k != X_THROW[i])
        for s, j in zip(slots, PORTS_OF[i]):
            r[(i, j)] = TRUNK_K[i] + s
    for j in PORT_K:
        tr = [i for i in (1, 2, 3, 4) if j in PORTS_OF[i]]
        slots = sorted(DROP)
        if j == 1:
            slots = [2, 3]                              # the left pair takes the lines from X1 and X2
        if j == 8:
            slots = [-3, -2]
        for s, i in zip(slots, tr):
            d[(i, j)] = PORT_K[j] + s
    return r, d


def assign(r, d):
    """Tracks by the left-edge rule under the vertical constraints, north to south. Returns {net: track} or None."""
    N = list(r)
    span = {n: (min(r[n], d[n]), max(r[n], d[n])) for n in N}
    below = {n: set() for n in N}                       # below[n]: the nets that must lie north of n
    at = {}
    for n in N:
        at.setdefault(d[n], []).append(n)
    for n in N:
        for m in at.get(r[n], ()):
            if m != n:
                below[n].add(m)                         # n rises where m drops: m's track is north of n's
    left = set(N)
    tracks, t = {}, 0
    while left:
        ready = sorted((n for n in left if not (below[n] & left)), key=lambda n: span[n])
        if not ready:
            return None
        # longest chains first: weight a net by how much waits on it
        last = -999
        placed = []
        for n in ready:
            if span[n][0] >= last + END_GAP:
                placed.append(n)
                last = span[n][1]
        for n in placed:
            tracks[n] = t
            left.discard(n)
        t += 1
        if t > 40:
            return None
    return tracks


def density(r, d):
    ev = []
    for n in r:
        a, b = sorted((r[n], d[n]))
        ev += [(a, 1), (b + END_GAP, -1)]
    c = m = 0
    for _, s in sorted(ev, key=lambda e: (e[0], e[1])):
        c += s
        m = max(m, c)
    return m


def cost(r, d):
    t = assign(r, d)
    if t is None:
        return 1e9, None
    L = [abs(r[n] - d[n]) * PX for n in r]
    n = max(t.values()) + 1
    return 60.0 * n + sum(L) + 2.0 * max(L), t


def search(iters, seed):
    rnd = random.Random(seed)
    r, d = start()
    c, t = cost(r, d)
    best = (c, dict(r), dict(d), t)
    N = nets()
    T0, T1 = 60.0, 1.0
    for it in range(iters):
        T = T0 * (T1 / T0) ** (it / iters)
        if rnd.random() < 0.5:
            i = rnd.choice((1, 2, 3, 4))
            a, b = rnd.sample([n for n in N if n[0] == i], 2)
            r[a], r[b] = r[b], r[a]
            undo = (r, a, b)
        else:
            j = rnd.randint(1, 8)
            a, b = rnd.sample([n for n in N if n[1] == j], 2)
            d[a], d[b] = d[b], d[a]
            undo = (d, a, b)
        c2, t2 = cost(r, d)
        if c2 < c or rnd.random() < math.exp(-(c2 - c) / T):
            c = c2
            if c < best[0] - 1e-9:
                best = (c, dict(r), dict(d), t2)
        else:
            q, a, b = undo
            q[a], q[b] = q[b], q[a]
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iters", type=int, default=150000)
    ap.add_argument("--seeds", type=int, default=16)
    a = ap.parse_args()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(search, [a.iters] * a.seeds, range(a.seeds)))
    best = min(res, key=lambda b: b[0])
    c, r, d, t = best
    print("costs:", " ".join("%.0f" % b[0] for b in sorted(res, key=lambda b: b[0])))
    print("tracks %d (density %d), horizontal %.0f mm in all, longest %.1f mm" % (
        max(t.values()) + 1, density(r, d), sum(abs(r[n] - d[n]) for n in r) * PX, max(abs(r[n] - d[n]) for n in r) * PX))
    lines = []
    for n in sorted(r):
        i, j = n
        lines.append(dict(trunk=i, port=j, riser=r[n], t_throw=RISER[r[n] - TRUNK_K[i]], drop=d[n],
                          p_throw=DROP[d[n] - PORT_K[j]], track=t[n]))
        print("  T%d %s -> P%d %s  track %2d  %5.1f mm" % (i, lines[-1]["t_throw"], j, lines[-1]["p_throw"], t[n],
                                                          abs(r[n] - d[n]) * PX))
    json.dump(dict(tracks=max(t.values()) + 1, lines=lines), open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
