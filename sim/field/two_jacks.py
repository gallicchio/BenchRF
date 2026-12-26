#!/usr/bin/env python3
"""What goes from one jack to the next, 14 mm away: two jacks with their launches, capacitors, taps and lines in one window, the first
one's coax driven. A window of windows.py holds one jack; this one draws the maker's body twice.

    PY=~/.local/micromamba/envs/em/bin/python
    $PY sim/field/two_jacks.py B3 B4 [--threads 7] [--dry]       solves unless it is solved, then prints; the same for I1 I2
    $PY sim/field/two_jacks.py I1 I2 --vias -14,73 -14,72        what if: ground vias at these places (mm, the board's own x and y)
    $PY sim/field/two_jacks.py I1 I2 --wall leg8                 what if: a grounded sheet between them (WALLS)
    $PY sim/field/two_jacks.py I1 I2 --in3 6.5                   what if: the inner layer In3 is ground, not 3.3 V, within so many mm of the edge
    $PY sim/field/two_jacks.py B3 B4 --without SDA,REF_91        what if: these nets' tracks are not there
    $PY sim/field/two_jacks.py I1 I3                             two jacks further apart: the ones between them are drawn too, each with its own two ports

leak() gives chain.py what goes into the neighbour's line: chain.py holds each jack in a window of its own, where it has no neighbour.
"""
import os
import sys

import numpy as np

import windows as W                                                     # sets the paths
import model as FM
import rfplan as RP

# The board that the pairs are taken from. It differs from windows.py's, 58cd335, in one thing: In3 is ground along the two edges with jacks
# (gen/copper.py, EDGE_GROUND). For the single jack that is 0.02 dB of loss and 0.5 dB of a reflection 25 dB down, so the other windows are not solved again.
PCB = os.environ.get("EM_BOARD") or os.path.join(FM.ROOT, "build", "field", "board", "BenchRF_in3edge.kicad_pcb")

REF = {"B%d" % k: ("J%d" % k, "B", "BP%d" % k) for k in range(1, 9)}
REF.update({"I%d" % k: ("J1%d" % k, "S", "IP%d" % k) for k in range(1, 5)})


# Sheet metal 0.3 mm thick that somebody could add by hand to the finished board, as boxes (mm): u along the edge from the second jack's axis
# towards the first, d inwards from the board's edge, h up from the board's top. The jack's upper legs lie at u = +-2.77, 4.25 long, 0.3 high here.
LEG, SHEET, UP = 2.77, 0.3, 3.5                                         # UP: as high as the jack's flange, 3.56
WALLS = {
    "leg4": [(LEG, 0, 4.2, 0.2, UP)],                                   # a strip stood on the leg beside the neighbour, soldered to leg and flange, as long as the leg
    "leg8": [(LEG, 0, 4.2, 0.2, UP), (LEG, 4.2, 8.0, 0.25, UP)],        # the same, 8 mm long: past the leg it stands 0.25 mm clear of the board
    "tape": [(4.9, 0.5, 8.0, 0.4, UP)],                                 # touches nothing: copper tape on a rib of the case's lid
    "hat": [(LEG, 0, 4.2, 0.2, 2.5), (-LEG, 0, 4.2, 0.2, 2.5), ("roof", 0, 6.5, 2.2, 2.5)],              # over the pin and the capacitor of the second jack, on both its legs
}

# not to be built: a barrier half way between the jacks, to see which way the leak goes. FAR is past the window's end; T: under the board
FAR, T = 25, FM.ZF1 - FM.ZB0
WALLS["over"] = [(7, -FAR, FAR, 0, FAR)]                                # all of the air above the board's top
WALLS["round"] = WALLS["over"] + [(7, -FAR, FAR, -FAR, -T), (7, -FAR, 0, -FAR, FAR)]       # and all below it and outside its edge: only the board itself is left
WALLS["split"] = [(7, -FAR, FAR, -FAR, FAR)]                            # everything: what still comes over is the solve's own floor


class TwoJacks(FM.Window):
    wall = None                                                         # (which of WALLS, the second jack's x, the sign of u, on the north edge?)

    def _sheets(self):
        name, x, sign, north = self.wall
        for u, d0, d1, h0, h1 in WALLS[name]:
            xs = (x - LEG - SHEET / 2, x + LEG + SHEET / 2) if u == "roof" else sorted((x + sign * u - SHEET / 2, x + sign * u + SHEET / 2))
            ys = (d0, d1) if north else (RP.H - d1, RP.H - d0)
            yield [xs[0], ys[0], FM.ZF1 + h0], [xs[1], ys[1], FM.ZF1 + h1]

    def _all(self):
        return [p for p in self.P.values() if p["kind"] == "coax"]

    def _jack(self, CSX, pec, j, s, e):
        zs = [z for p in self._all() for z in FM.Window._jack(self, CSX, pec, p, s, e)]
        for a, b in self._sheets() if self.wall else ():
            pec.AddBox(a, b, priority=36)
            zs += [a[2], b[2]]
        return zs

    def _jack_lines(self, j, s, e):
        got = [FM.Window._jack_lines(self, p, s, e) for p in self._all()]
        return [x for fx, _ in got for x in fx], got[0][1]


def between(a, b):
    """The jacks that stand between these two on their edge."""
    x = (lambda n: RP.PORT_X[int(n[1:])]) if a[0] == "B" else RP.SOUTH_X.get
    lo, hi = sorted((x(a), x(b)))
    return [n for n in REF if n[0] == a[0] and lo < x(n) < hi]


def window(a, b, vias=(), wall=None, in3=0, gone=()):
    B, V = W.board(PCB)
    if gone:
        B = W.without(B, gone)
    if in3:
        B = W.with_in3_ground(B, in3)
    if vias:
        B = W.with_vias(B, vias)
    rects = W.rects()
    one, two = (rects[("jackB%s" if n[0] == "B" else "jackS1%s") % n[1]][0] for n in (a, b))
    rect = (min(one[0], two[0]), min(one[1], two[1]), max(one[2], two[2]), max(one[3], two[3]))
    ports, lens = {}, {}
    for k, n in enumerate([a, b] + between(a, b)):                      # ports 1 to 4 are the pair's; a jack between them has 5 and 6, and so on
        ref, side, net = REF[n]
        edge = "y1" if side == "B" else "y0"
        ports[k + 1 if k < 2 else 2 * k + 1] = ("coax", ref, side)
        ports[k + 3 if k < 2 else 2 * k + 2] = ("line", net, edge)
        lens[(net, edge)] = 0.32 if side == "B" else 0.5
    w = TwoJacks(B, "two%s%s%s%s%s%s" % (a, b, "-" + "-".join(gone) if gone else "", "+vias" if vias else "", "+in3" if in3 else "", "+" + wall if wall else ""), rect, ports, parts=V, floor=None, lens=lens)
    y = lambda d: d if a[0] == "B" else RP.H - d                        # noqa: E731
    w.more = ([], [y(W.LG_STRIP - w.res[1] / 6), y(W.LG_STRIP + w.res[1] * 5 / 6)])
    if wall:                                                            # its shape is in the result's name only through this name: a changed shape wants a new one
        x = [w.P[k]["x"] for k in (1, 2)]
        w.wall = (wall, x[1], 1 if x[0] > x[1] else -1, a[0] == "B")
        for p, q in w._sheets():
            w.more[0].extend((p[0], q[0]))
    return w


def waves(a, b, vias=(), wall=None, in3=0, gone=()):
    """(Hz, [back, into b's coax, along a's own line, into b's line, then what goes into the coax and the line of each jack between them],
    the ports' impedances) as amplitudes against what goes in at a's coax; None if it is not solved."""
    w = window(a, b, vias, wall, in3, gone)
    if not os.path.exists(w.file(1)):
        return None
    d = np.load(w.file(1))
    z = lambda n: float(np.median(np.real(d["z%d" % n])[9:60]))         # noqa: E731
    wave = lambda n, s: (d["v%d" % n] + s * z(n) * d["i%d" % n]) / 2 / np.sqrt(z(n))                       # noqa: E731
    ns = range(1, len(w.ports) + 1)
    return d["f"], [wave(n, -1) / wave(1, 1) for n in ns], [z(n) for n in ns]


PAIR = {("I", 1): ("I1", "I2"), ("B", 1): ("B3", "B4"), ("I", 2): ("I1", "I3"), ("B", 2): ("B3", "B5")}    # the pairs that are solved, for all others


def leak(kind, hz, to="line", apart=1):
    """|amplitude| that goes from a jack's coax into the line of the jack beside it (or, to="coax", out of that jack's coax), at these
    frequencies: the instruments' by I1 and I2, the board ports' by B3 and B4. apart=2: of the next but one, 28 mm away, by I1 and I3 and
    by B3 and B5, with the jack between them in the window. By reciprocity "line" is also what goes from a jack's line out of the other
    jack's coax. None if that pair is not solved."""
    got = waves(*PAIR[kind, apart])
    return None if got is None else np.interp(hz, got[0], np.abs(got[1][3 if to == "line" else 1]))


def main(a):
    thr = int(a[a.index("--threads") + 1]) if "--threads" in a else 7
    names = [q for q in a if q in REF]
    vias = [tuple(float(v) for v in q.split(",")) for q in a[a.index("--vias") + 1:] if "," in q] if "--vias" in a else []
    wall = a[a.index("--wall") + 1] if "--wall" in a else None
    in3 = float(a[a.index("--in3") + 1]) if "--in3" in a else 0
    gone = tuple(a[a.index("--without") + 1].split(",")) if "--without" in a else ()
    w = window(*names, vias, wall, in3, gone)
    if "--dry" in a:
        print(w.name, w.key(), w.run(1, dry=True), w.ports)
        return
    if not os.path.exists(w.file(1)):
        print(w.run(1, threads=thr), flush=True)
    hz, sw, z = waves(*names, vias, wall, in3, gone)
    db = lambda q: 20 * np.log10(np.abs(q) + 1e-12)                     # noqa: E731
    print("%s driven at its coax, dB; impedances of the ports %s%s" % (names[0], ["%.1f" % q for q in z],
                                                                       "; between them, with two ports each: %s" % between(*names) if between(*names) else ""))
    print("%5s %12s %12s %14s %14s %8s" % ("GHz", "own line", "back", names[1] + "'s coax", names[1] + "'s line", "sum"))
    for f in (0.5, 1, 2, 3, 4, 5, 6, 7, 8):
        i = int(np.argmin(abs(hz - f * 1e9)))
        s = [q[i] for q in sw]
        print("%5.1f %12.2f %12.1f %14.1f %14.1f %8.3f" % (f, db(s[2]), db(s[0]), db(s[1]), db(s[3]), sum(abs(q) ** 2 for q in s)))


if __name__ == "__main__":
    main(sys.argv[1:])
