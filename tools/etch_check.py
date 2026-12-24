#!/usr/bin/env python3
"""Joints that hold by a touch: every net must stay in one piece when all copper is etched back a little. And no two nets may touch.

    ~/.local/micromamba/envs/em/bin/python tools/etch_check.py [BOARD] [--back 0.04]

KiCad calls two tracks connected that overlap by a micrometre; a fab's etch need not. This takes `--back` mm off every edge on every layer (0.04 of a
track of 0.15) and asks whether a net that was whole comes apart. Two nets that touch are looked for here too, without KiCad's own idea of
what is connected. Exit 1 if either is found. What this cannot see: a via that KiCad gave to another net because that net's track touched it. The pours
then draw back from it and the file is sound, but its first net has lost a via; ground_check.py and cascade.py count the vias that are left. The RF jacks' pads are left out: their tapers are polygons, which
sim/em_lib/board_geom.py does not read; tools/ground_check.py looks at them."""
import argparse
import collections
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "gen"), os.path.join(HERE, "..", "sim", "em_lib")]
import board_geom                                                                                          # noqa: E402
from shapely.geometry import LineString, Point                                                             # noqa: E402
from shapely.ops import unary_union                                                                        # noqa: E402
from shapely.strtree import STRtree                                                                        # noqa: E402

ALL = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")


def shapes(B):
    """{net: [(layers, polygon, name)]}"""
    nets = collections.defaultdict(list)
    for t in B.items["tracks"]:
        nets[t[1]].append(((t[0],), LineString([(t[2], t[3]), (t[4], t[5])]).buffer(t[6] / 2), "track"))
    for v in B.items["vias"]:
        nets[v[4]].append((ALL, Point(v[0], v[1]).buffer(v[2] / 2), "via"))
    for p in B.items["pads"]:
        nets[p[2]].append((ALL if p[5] else p[3], p[4], "%s.%s" % (p[0], p[1])))
    for f in B.items["fills"]:
        nets[f[1]] += [((f[0],), g, "fill") for g in getattr(f[2], "geoms", [f[2]])]
    return nets


def pieces(items, back):
    """[[(layer, polygon)]]: what hangs together with every edge moved in by `back`."""
    polys = []
    for L in ALL:
        g = [i[1] for i in items if L in i[0]]
        if g:
            u = unary_union(g).buffer(-back)
            polys += [(L, q) for q in getattr(u, "geoms", [u]) if not q.is_empty]
    par = list(range(len(polys)))

    def of(i):
        while par[i] != i:
            i = par[i]
        return i
    tree = STRtree([q for _, q in polys])
    for layers, g, _ in items:
        if len(layers) == 6:                            # a hole joins all layers in its middle
            hit = [k for k in tree.query(g.centroid.buffer(0.01)) if polys[k][1].distance(g.centroid) < 0.01]
            for k in hit[1:]:
                par[of(k)] = of(hit[0])
    out = collections.defaultdict(list)
    for k, p in enumerate(polys):
        out[of(k)].append(p)
    return list(out.values())


def touching(nets):
    """["A and B touch on L at ..."]: copper of two nets nearer than 0.01 mm, a via's ring counted on every layer."""
    out = []
    for L in ALL:
        it = [(net or "no net", g) for net, items in nets.items() for layers, g, _ in items if L in layers]
        t = STRtree([g for _, g in it])
        for i, (net, g) in enumerate(it):
            for j in t.query(g):
                if j > i and it[j][0] != net and g.distance(it[j][1]) < 0.01:
                    c = g.buffer(0.01).intersection(it[j][1].buffer(0.01)).centroid
                    out.append("%s and %s touch on %s at (%.2f, %.2f)" % (net, it[j][0], L, c.x, c.y))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board", nargs="?", default=os.path.join(HERE, "..", "hardware", "BenchRF.kicad_pcb"))
    ap.add_argument("--back", type=float, default=0.04)
    a = ap.parse_args()
    nets = shapes(board_geom.Board(a.board))
    bad, jacks, n = touching(nets), [], 0
    for net, items in sorted((k, v) for k, v in nets.items() if k):
        n += 1
        if len(pieces(items, 0.001)) > 1:
            (jacks if any(i[2].startswith("J") for i in items) else bad).append("%s is not in one piece as drawn" % net)
            continue
        parts = sorted(pieces(items, a.back), key=lambda v: -sum(q.area for _, q in v))
        for v in parts[1:]:
            pads = [i[2] for i in items if "." in i[2] and any(L in i[0] and q.intersects(i[1].buffer(-a.back)) for L, q in v)]
            if pads or sum(q.area for _, q in v) > 0.05:
                c = v[0][1].centroid
                bad.append("%s comes apart at %s (%.2f, %.2f), with %s" % (net, v[0][0], c.x, c.y, ", ".join(pads[:4]) or "no pad"))
    for b in bad:
        print("  FAULT " + b)
    print("etch check: %d nets, %.2f mm off every edge: %d faults; %d jack nets not looked at" % (n, a.back, len(bad), len(jacks)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
