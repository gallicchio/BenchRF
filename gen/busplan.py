#!/usr/bin/env python3
"""The bus between the trunk switches and the port switches: which throw serves which port, and on which track.

    python3 gen/busplan.py [--iters 150000] [--seeds 16]    searches, and writes gen/busplan.json (committed)
    python3 gen/busplan.py --order                          keeps the throws and slots, and only orders the tracks again

The lines run north-south on F.Cu on a grid of 1.4 mm (the 14 mm of the jacks is ten slots) and east-west on B.Cu on
tracks 1.3 mm apart, with one through via where a line turns. The ground vias stand at the centres of the grid's cells,
so one via fences the lines of both layers, and every signal via has four of them 0.96 mm away.

28 lines cross the bus: trunks 1 and 2 to ports 2 to 8, trunks 3 and 4 to ports 1 to 7. (Trunks 1 and 2 reach port 1,
and trunks 3 and 4 port 8, through their extras switches, whose lines go up outside the bus.)

A riser (from a trunk switch, south) covers its slot from the south edge of the bus to its track; a drop (from a port
switch, north) covers its slot from the north to its track. Two lines that share a slot need the riser's track south of
the drop's. Two lines on one track need their ends two slots apart. The total of the vertical lengths does not depend on
the tracks, so what is minimised is the number of tracks, then the horizontal length, then the longest line.

Then the order of the tracks (order()). Two lines of different instruments and different ports can carry signals at once,
and what leaks between them where they run side by side passes no switch: as laid, 0.00144 a mm at 6 GHz at the far end
(sim/aslaid/windows.py, "side"), -26 dB over the 35 mm of the first order. Lines of one instrument, or of one port, are
never both on. So the tracks are put in the order that keeps lines that can be on together apart; no length changes.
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


# slots and tracks between two signal vias: what they couple, as mm of lines side by side. The first is solved (1.3 mm apart:
# -35 dB at 6 GHz, windows.py "via_pair"); the others are est. from it by the square of the distance
VIA_MM = {(0, 1): 12.0, (1, 0): 10.0, (1, 1): 5.5, (0, 2): 3.0, (1, 2): 2.4, (2, 0): 2.6, (2, 1): 2.1}


def together(a, b):
    return a[0] != b[0] and a[1] != b[1]


def side_by_side(r, d, t):
    """{(net, net): mm} for lines that can be on together: on neighbouring tracks, two tracks apart (est. an eighth of the
    coupling), or a riser in the slot beside a drop; and their vias."""
    N = sorted(r)
    p = {}
    for x, a in enumerate(N):
        for b in N[x + 1:]:
            if not together(a, b):
                continue
            o = max(0, min(max(r[a], d[a]), max(r[b], d[b])) - max(min(r[a], d[a]), min(r[b], d[b]))) * PX
            v = {1: o, 2: 0.12 * o}.get(abs(t[a] - t[b]), 0.0)
            if abs(r[a] - d[b]) == 1:
                v += max(0, t[b] - t[a]) * PY
            if abs(r[b] - d[a]) == 1:
                v += max(0, t[a] - t[b]) * PY
            for sa in (r[a], d[a]):                     # two signal vias near each other, as millimetres of line
                for sb in (r[b], d[b]):
                    v += VIA_MM.get((abs(sa - sb), abs(t[a] - t[b])), 0.0)
            if v:
                p[(a, b)] = v
    return p


def broken(r, d, t):
    n = 0
    for a in t:
        for b in t:
            if a != b and d[b] == r[a] and t[b] >= t[a]:
                n += 1
            if a < b and t[a] == t[b] and max(min(r[a], d[a]), min(r[b], d[b])) < min(max(r[a], d[a]), max(r[b], d[b])) + END_GAP:
                n += 1
    return n


def order_once(job):
    r, d, t, count, iters, seed = job
    rnd = random.Random(seed)
    N = sorted(r)

    def cost2(t):
        v = side_by_side(r, d, t).values()
        return 400 * broken(r, d, t) + 8 * max(v, default=0) + sum(x * x for x in v) / 20
    c = cost2(t)
    best = (c, dict(t))
    for k in range(iters):
        T = 60.0 * (0.3 / 60.0) ** (k / iters)
        u, q = dict(t), rnd.random()
        if q < 0.5:
            u[rnd.choice(N)] = rnd.randrange(count)
        elif q < 0.75:
            a, b = rnd.sample(N, 2)
            u[a], u[b] = u[b], u[a]
        else:
            a, b = rnd.sample(range(count), 2)
            u = {n: {a: b, b: a}.get(x, x) for n, x in u.items()}
        c2 = cost2(u)
        if c2 < c or rnd.random() < math.exp((c - c2) / T):
            t, c = u, c2
            if c < best[0] - 1e-9 and not broken(r, d, t):
                best = (c, dict(t))
    return best


def order(r, d, t, ex, iters=60000, seeds=16):
    count = max(t.values()) + 1
    best = min(ex.map(order_once, [(r, d, t, count, iters, s) for s in range(seeds)]), key=lambda b: b[0])[1]
    assert not broken(r, d, best)
    for name, x in (("before", t), ("after", best)):
        v = sorted(((round(mm, 1), "T%d_P%d" % a, "T%d_P%d" % b) for (a, b), mm in side_by_side(r, d, x).items()), reverse=True)
        print("side by side and on together, %s: %.0f mm in all, longest %s" % (name, sum(q[0] for q in v), v[:3]))
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--order", action="store_true")
    ap.add_argument("--iters", type=int, default=150000)
    ap.add_argument("--seeds", type=int, default=16)
    a = ap.parse_args()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(8) as ex:
        if a.order:
            old = json.load(open(OUT))["lines"]
            r, d, t = ({(x["trunk"], x["port"]): x[k] for x in old} for k in ("riser", "drop", "track"))
        else:
            res = list(ex.map(search, [a.iters] * a.seeds, range(a.seeds)))
            c, r, d, t = min(res, key=lambda b: b[0])
            print("costs:", " ".join("%.0f" % b[0] for b in sorted(res, key=lambda b: b[0])))
        t = order(r, d, t, ex)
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
