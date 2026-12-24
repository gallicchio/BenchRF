#!/usr/bin/env python3
"""The ground's own check of the built board, on the filled copper: what KiCad's rule check does not ask.

    ~/.local/micromamba/envs/em/bin/python tools/ground_check.py [board]      exits 1 on a fault

1. No ground copper stands alone: every filled piece has a via, a plated hole, a pad or a track on it.
2. A piece over AREA hangs on two vias or more, or is named in the list this prints.
3. Every part that ends or shunts RF to ground has a ground via at its own pad, within REACH of the pad's middle.
4. Beside every 50 ohm line ground stands at the solved gap on both sides; no stretch longer than BARE without it.
5. At every RF jack the strip of In1 at the board's edge is there and as wide as it was solved (LG.STRIP_TO), the other inner planes open:
   a strip under the zone's least width is left out of the fill without a word.
6. That ground hangs on vias of its own: from any place beside a line, on each side, one within OWN along the copper that stands there. A via across
   the line does not count: such a strip rang at 4.1 GHz with 19 mm between its vias (sim/field/NOTES.md).
From the reviews of 2026-12-23 (Astra 24, 26, 35, 36; Kimi LAY-01, LAY-02).
"""
import collections
import math
import os
import sys

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "gen"), os.path.join(ROOT, "sim", "em_lib"), HERE]
import board_geom                                                       # noqa: E402
import circuit as CI                                                    # noqa: E402
import launch_geom as LG                                                # noqa: E402
import rfplan as RP                                                     # noqa: E402
import stack                                                            # noqa: E402

AREA, SINGLE = 1.0, 30                                  # mm2; how many pieces may hang on one via (no room for a second)
REACH = {"R": 0.35, "C": 0.35, "D": 0.60}               # mm from the ground pad's middle to its via's: in the pad, or beside a diode's
BARE = 3.0                                              # mm: a sixteenth of a wave at 6 GHz is 1.8, an eighth 3.5
OWN = 4.0                                               # mm: 8 between two vias are half a wave at 9.7 GHz
SHUNTS = ("R631", "R633", "R641", "R643", "C632", "C642", "R659")       # gen/copper.py: the detectors' and the source's


def pieces(B):
    """[(layer, polygon, vias and plated holes on it, whether an SMD pad or a track is)] of the ground's fills off the planes."""
    holes = [Point(v[0], v[1]) for v in B.items["vias"] if v[4] == "GND"] + [Point(p[7]) for p in B.items["pads"] if p[2] == "GND" and p[5]]
    ht = STRtree(holes)
    out = []
    for layer in stack.FILLS:
        flat = [p[4] for p in B.items["pads"] if p[2] == "GND" and not p[5] and layer in p[3]] + \
               [LineString([(t[2], t[3]), (t[4], t[5])]).buffer(t[6] / 2) for t in B.items["tracks"] if t[0] == layer and t[1] == "GND"]
        ft = STRtree(flat)
        for l, n, g in B.items["fills"]:
            if l == layer and n == "GND":
                for q in getattr(g, "geoms", [g]):
                    near = q.buffer(0.24)
                    out.append((layer, q, [holes[i] for i in ht.query(near) if near.contains(holes[i])], any(q.intersects(flat[i]) for i in ft.query(q))))
    return out


def shunts(C):
    """Every two-pin part from an RF net to ground, but the DC taps' and the jacks' own."""
    rf = {RP.NET_OF.get(l.net, l.net) for l in RP.LINES}
    for ref, p in C.parts.items():
        if p.type.value == "PE42482":
            rf |= {p.net.get(q.num) for q in p.type.pins if q.name.startswith("RF")}
    for ref, p in C.parts.items():
        nets = list(p.net.values())
        if len(p.type.pins) == 2 and ref[0] in "RCD" and "GND" in nets:
            other = next((n for n in nets if n != "GND"), None)
            if ref in SHUNTS or other in rf:
                yield ref


def beside(B):
    """{net: [(longest stretch, whole length) without ground at the gap, one side at a time]} for the 50 ohm lines."""
    gnd = {l: unary_union([g for (L, n, g) in B.items["fills"] if L == l and n == "GND"]
                          + [p[4] for p in B.items["pads"] if p[2] == "GND" and l in p[3]]) for l in ("F.Cu", "B.Cu")}
    ends = [Point(v[0], v[1]).buffer(0.9) for v in B.items["vias"] if v[4] in {RP.NET_OF.get(k.net, k.net) for k in RP.LINES}]
    pads = [p[4].buffer(0.5) for p in B.items["pads"] if p[2] != "GND" and any(x in p[3] for x in ("F.Cu", "B.Cu"))]
    mouth = []
    for x, Y in [(x, lambda d: d) for x in RP.PORT_X.values()] + [(x, lambda d: RP.H - d) for x in RP.SOUTH_X.values()]:
        mouth.append(box(x - LG.VOID_W / 2, min(Y(-1), Y(LG.VOID_LEN + 0.5)), x + LG.VOID_W / 2, max(Y(-1), Y(LG.VOID_LEN + 0.5))))
    free = unary_union(ends + pads + mouth)             # a line's ends: solved with their via, pad or launch
    out = collections.defaultdict(list)
    for (lay, net, xa, ya, xb, yb, w) in B.items["tracks"]:
        if abs(w - stack.LINE_W) > 1e-3 or net == "GND":
            continue
        L = math.hypot(xb - xa, yb - ya)
        ux, uy = ((xb - xa) / L, (yb - ya) / L) if L else (0, 0)
        for s in (-1, 1):
            d = s * (w / 2 + stack.LINE_GAP + 0.06)
            q = LineString([(xa - d * uy, ya + d * ux), (xb - d * uy, yb + d * ux)])
            bare = q.difference(gnd[lay]).difference(free)
            ls = [g.length for g in getattr(bare, "geoms", [bare])]
            if ls and max(ls) > 0:
                out[net].append((max(ls), sum(ls), lay, [round(v, 1) for v in max(getattr(bare, "geoms", [bare]), key=lambda g: g.length).centroid.coords[0]]))
    return out


def strips(B):
    """What is not as solved at the jacks' mouths, read off the filled planes on the pad's axis and on both sides of it."""
    planes = {l: unary_union([g for (L, n, g) in B.items["fills"] if L == l and n == "GND"]) for l in LG.VOID_LAYERS}
    jacks = [("B%d" % j, x, lambda d: d) for j, x in RP.PORT_X.items()] + [(n, x, lambda d: RP.H - d) for n, x in RP.SOUTH_X.items()]
    for name, x, Y in jacks:
        for l in LG.VOID_LAYERS:
            for dx in (-1.2, 0.0, 1.2):
                g = LineString([(x + dx, Y(0)), (x + dx, Y(LG.VOID_LEN - 0.1))]).intersection(planes[l])
                got = sorted(round(abs(v - Y(0)), 2) for v in (g.bounds[1], g.bounds[3])) if not g.is_empty else None
                want = [0.30, LG.STRIP_TO[l]] if l in LG.STRIP_TO else None
                if (got is None) != (want is None) or got and max(abs(a - b) for a, b in zip(got, want)) > 0.015:
                    yield "%s: %s has ground from %s mm at the edge, %s wanted" % (name, l, got, want)


def own_vias(B, far=6.5):
    """[(mm to the nearest ground via on the ground's own copper, at most `far`, net, layer, place)]: the worst place on each side of each RF line."""
    vias = [Point(v[0], v[1]) for v in B.items["vias"] if v[4] == "GND"] + [Point(p[7]) for p in B.items["pads"] if p[2] == "GND" and p[5]]
    vt, worst = STRtree(vias), {}
    for lay in ("F.Cu", "B.Cu"):
        ps = [q for (L, n, g) in B.items["fills"] if L == lay and n == "GND" for q in getattr(g, "geoms", [g])]
        pt = STRtree(ps)
        for (l, net, xa, ya, xb, yb, w) in B.items["tracks"]:
            L = math.hypot(xb - xa, yb - ya)
            if l != lay or net == "GND" or abs(w - stack.LINE_W) > 1e-3 or L < 0.3:
                continue
            ux, uy = (xb - xa) / L, (yb - ya) / L
            for s in (-1, 1):
                d = s * (w / 2 + stack.LINE_GAP + 0.08)
                for k in range(int(L) + 1):
                    a = min(L, 0.5 + k)
                    p = Point(xa + ux * a - d * uy, ya + uy * a + d * ux)
                    on = next((ps[i] for i in pt.query(p) if ps[i].contains(p)), None)
                    if on is None:
                        continue
                    here = on.intersection(p.buffer(far, 8))
                    here = next((g for g in getattr(here, "geoms", [here]) if g.contains(p)), here)
                    m = min([vias[i].distance(p) for i in vt.query(p.buffer(far)) if here.distance(vias[i]) < 0.24] + [far])
                    if m > worst.get((net, lay, s), (0,))[0]:
                        worst[(net, lay, s)] = (m, net, lay, [round(p.x, 1), round(p.y, 1)])
    return sorted(worst.values(), reverse=True)


def main(argv):
    B = board_geom.Board(argv[0] if argv else os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb"))
    bad = []
    ps = pieces(B)
    alone = [(l, round(q.area, 3), [round(v, 2) for v in q.centroid.coords[0]]) for l, q, h, s in ps if not h and not s]
    bad += ["ground copper joined to nothing: %s, %.3f mm2 at %s" % a for a in alone]
    one = [(l, round(q.area, 1), [round(v, 1) for v in h[0].coords[0]]) for l, q, h, s in ps if len(h) == 1 and q.area > AREA]
    print("ground: %d pieces off the planes; %d joined to nothing; %d over %.0f mm2 on one via" % (len(ps), len(alone), len(one), AREA))
    for o in sorted(one, key=lambda t: -t[1]):
        print("   one via: %s, %.1f mm2, via at %s" % o)
    if len(one) > SINGLE or any(o[1] > 15 for o in one):
        bad.append("%d pieces of ground on one via, the largest %.0f mm2" % (len(one), max(o[1] for o in one)))
    vias = [(v[0], v[1]) for v in B.items["vias"] if v[4] == "GND"] + [p[7] for p in B.items["pads"] if p[2] == "GND" and p[5]]
    C, far, n = CI.build(), [], 0
    for ref in shunts(C):
        g = next(p for p in B.items["pads"] if p[0] == ref and p[2] == "GND")
        d = min(math.dist(g[7], v) for v in vias)
        n += 1
        far.append((d, ref))
        if d > REACH[ref[0]]:
            bad.append("%s: its ground via is %.2f mm from its pad" % (ref, d))
    print("shunts: %d parts from RF to ground, the farthest from its via %s" % (n, ", ".join("%s %.2f mm" % (r, d) for d, r in sorted(far, reverse=True)[:4])))
    side = beside(B)
    worst = sorted(((m, net, lay, at) for net, v in side.items() for m, t, lay, at in v), reverse=True)
    print("beside the lines: the longest stretches with no ground at the gap on one side: %s"
          % ("; ".join("%s %.1f mm %s at %s" % (net, m, lay, at) for m, net, lay, at in worst[:6]) or "none"))
    bad += ["%s: %.1f mm with no ground beside it, %s, at %s" % (net, m, lay, at) for m, net, lay, at in worst if m > BARE]
    own = own_vias(B)
    print("the ground beside the lines is farthest from a via of its own: %s" % "; ".join("%s %.1f mm %s at %s" % (n, m, l, at) for m, n, l, at in own[:5]))
    bad += ["%s: the ground beside it has no via of its own within %.1f mm, %s, at %s" % (n, m, l, at) for m, n, l, at in own if m > OWN]
    odd = list(strips(B))
    print("launches: %d faults at the mouths of %d jacks" % (len(odd), len(RP.PORT_X) + len(RP.SOUTH_X)))
    bad += odd
    for b in bad:
        print("  FAULT " + b)
    print("ground check: %d faults" % len(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
