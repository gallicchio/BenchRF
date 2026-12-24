#!/usr/bin/env python3
"""What goes from one jack to the next, 14 mm away: two jacks with their launches, capacitors, taps and lines in one window, the first
one's coax driven. A window of windows.py holds one jack; this one draws the maker's body twice.

    PY=~/.local/micromamba/envs/em/bin/python
    $PY sim/field/two_jacks.py B3 B4 [--threads 7] [--dry]       solves unless it is solved, then prints; the same for I1 I2
"""
import os
import sys

import numpy as np

import windows as W                                                     # sets the paths
import model as FM
import rfplan as RP

REF = {"B%d" % k: ("J%d" % k, "B", "BP%d" % k) for k in range(1, 9)}
REF.update({"I%d" % k: ("J1%d" % k, "S", "IP%d" % k) for k in range(1, 5)})


class TwoJacks(FM.Window):
    def _all(self):
        return [p for p in self.P.values() if p["kind"] == "coax"]

    def _jack(self, CSX, pec, j, s, e):
        return [z for p in self._all() for z in FM.Window._jack(self, CSX, pec, p, s, e)]

    def _jack_lines(self, j, s, e):
        got = [FM.Window._jack_lines(self, p, s, e) for p in self._all()]
        return [x for fx, _ in got for x in fx], got[0][1]


def window(a, b):
    B, V = W.board()
    rects = W.rects()
    one, two = (rects[("jackB%s" if n[0] == "B" else "jackS1%s") % n[1]][0] for n in (a, b))
    rect = (min(one[0], two[0]), min(one[1], two[1]), max(one[2], two[2]), max(one[3], two[3]))
    ports, lens = {}, {}
    for k, n in enumerate((a, b)):
        ref, side, net = REF[n]
        ports[k + 1] = ("coax", ref, side)
        edge = "y1" if side == "B" else "y0"
        ports[k + 3] = ("line", net, edge)
        lens[(net, edge)] = 0.32 if side == "B" else 0.5
    w = TwoJacks(B, "two%s%s" % (a, b), rect, ports, parts=V, floor=None, lens=lens)
    y = lambda d: d if a[0] == "B" else RP.H - d                        # noqa: E731
    w.more = ([], [y(W.LG_STRIP - w.res[1] / 6), y(W.LG_STRIP + w.res[1] * 5 / 6)])
    return w


def main(a):
    thr = int(a[a.index("--threads") + 1]) if "--threads" in a else 7
    names = [q for q in a if q in REF]
    w = window(*names)
    if "--dry" in a:
        print(w.name, w.key(), w.run(1, dry=True), w.ports)
        return
    if not os.path.exists(w.file(1)):
        print(w.run(1, threads=thr), flush=True)
    d = np.load(w.file(1))
    z = lambda n: float(np.median(np.real(d["z%d" % n])[9:60]))         # noqa: E731
    wave = lambda n, s: (d["v%d" % n] + s * z(n) * d["i%d" % n]) / 2 / np.sqrt(z(n))                       # noqa: E731
    db = lambda q: 20 * np.log10(np.abs(q) + 1e-12)                     # noqa: E731
    a1 = wave(1, 1)
    print("%s driven at its coax, dB; impedances of the four ports %s" % (names[0], ["%.1f" % z(n) for n in range(1, 5)]))
    print("%5s %12s %12s %14s %14s %8s" % ("GHz", "own line", "back", names[1] + "'s coax", names[1] + "'s line", "sum"))
    for f in (0.5, 1, 2, 3, 4, 5, 6, 7, 8):
        i = int(round(f * 10)) - 1
        s = [wave(n, -1)[i] / a1[i] for n in range(1, 5)]
        print("%5.1f %12.2f %12.1f %14.1f %14.1f %8.3f" % (f, db(s[2]), db(s[0]), db(s[1]), db(s[3]), sum(abs(q) ** 2 for q in s)))


if __name__ == "__main__":
    main(sys.argv[1:])
