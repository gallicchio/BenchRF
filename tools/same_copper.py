#!/usr/bin/env python3
"""Whether two board files have the same copper in a window: a field solve on the one then holds for the other.

    ~/.local/micromamba/envs/em/bin/python tools/same_copper.py ONE.kicad_pcb OTHER.kicad_pcb NAME=x0,y0,x1,y1[:F.Cu,In1.Cu] ...

Board coordinates in mm, as in gen/. Without layers, all six. It compares what is there, not how it was drawn: the union of tracks, pads, vias and
fills, by net kind (ground, or anything else). Prints the area that differs a layer and where; exit 1 if any window differs by more than 0.01 mm2 a layer."""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "gen"), os.path.join(HERE, "..", "sim", "em_lib")]
import board_geom                                                                                          # noqa: E402
from shapely.geometry import LineString, Point, box                                                        # noqa: E402
from shapely.ops import unary_union                                                                        # noqa: E402

LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu")
LEAST = 0.01


def copper(B, w, L, ground):
    """The copper of layer L in box w: ground's, or all other nets'."""
    mine = lambda net: (net == "GND") == ground                                                            # noqa: E731
    g = [f[2] for f in B.items["fills"] if f[0] == L and mine(f[1]) and f[2].intersects(w)]
    for t in B.items["tracks"]:
        if t[0] == L and mine(t[1]):
            s = LineString([(t[2], t[3]), (t[4], t[5])]).buffer(t[6] / 2)
            if s.intersects(w):
                g.append(s)
    g += [p[4] for p in B.items["pads"] if (L in p[3] or p[5]) and mine(p[2]) and p[4].intersects(w)]
    g += [Point(v[0], v[1]).buffer(v[2] / 2) for v in B.items["vias"] if mine(v[4]) and w.distance(Point(v[0], v[1])) < v[2]]
    return unary_union(g).intersection(w)


def main(argv):
    A, C = (board_geom.Board(p) for p in argv[:2])
    odd = 0
    for a in argv[2:]:
        name, r = a.split("=")
        r, _, ls = r.partition(":")
        w, diff = box(*(float(v) for v in r.split(","))), []
        for L in ls.split(",") if ls else LAYERS:
            for ground in (True, False):
                d = copper(A, w, L, ground).symmetric_difference(copper(C, w, L, ground)).buffer(-0.005).buffer(0.005)
                if d.area > LEAST:
                    far = max(getattr(d, "geoms", [d]), key=lambda g: g.area)
                    diff.append("%s %s %.2f mm2, most at (%.1f, %.1f)" % (L, "ground" if ground else "others", d.area, far.centroid.x, far.centroid.y))
        print("%-14s %s" % (name, "the same copper" if not diff else "; ".join(diff)))
        odd += bool(diff)
    return 1 if odd else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
