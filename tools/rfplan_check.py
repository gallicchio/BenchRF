#!/usr/bin/env python3
"""The RF plan against itself: no two lines of one layer closer than the ground strip between them needs, none under
another chip's pads or its paddle's vias, none through a chip it does not belong to.

    python3 tools/rfplan_check.py        (needs shapely)      exits 1 on a finding
"""
import itertools
import os
import sys

from shapely.geometry import LineString, Point, box
from shapely.ops import nearest_points

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import rfplan as R                                                      # noqa: E402
import stack                                                            # noqa: E402

GROUND_BETWEEN = 0.40           # mm of ground copper wanted between two lines' gaps
WANT = stack.LINE_W + 2 * stack.LINE_GAP + GROUND_BETWEEN              # centre to centre
CLEAR = stack.LINE_W + stack.LINE_GAP                                  # the least that leaves the 0.25 mm gap at all


def main():
    segs = []
    for ln in R.LINES:
        for layer, pts in ln.segs:
            segs.append((ln, layer, LineString(pts)))
    bad = tight = 0
    for (a, la, ga), (b, lb, gb) in itertools.combinations(segs, 2):
        if a.net == b.net or la != lb or a.net[0] + a.net[2:] == b.net[0] + b.net[2:]:   # (a jack's two sides of its capacitor)
            continue
        if a.what == b.what and a.what in ("meter", "source"):          # one chain of series parts
            continue
        d = ga.distance(gb)
        if d < CLEAR:
            bad += 1
            p = ga.intersection(gb) if d == 0 else ga
            print("CROSS %s and %s on %s: %.2f mm at (%.1f, %.1f)" % (a.net, b.net, la, d, p.centroid.x, p.centroid.y))
        elif d < WANT - 1e-6:
            q = nearest_points(ga, gb)[0]
            far = [r for r, (x, y, _) in R.PLACE.items() if abs(q.x - x) < 4.4 and abs(q.y - y) < 4.4]
            if not far:                                 # near a chip its pins' pitch sets the distance
                tight += 1
                print("tight %s and %s on %s: %.2f mm near (%.1f, %.1f)" % (a.net, b.net, la, d, q.x, q.y))
    for ln, layer, g in segs:                           # chips and their paddles
        for ref, (x, y, _) in R.PLACE.items():
            if layer == "F.Cu":
                if g.length and g.intersection(box(x - 1.6, y - 1.6, x + 1.6, y + 1.6)).length > 0.05:
                    bad += 1
                    print("CHIP %s runs under %s" % (ln.net, ref))
            elif g.distance(box(x - 1.38, y - 1.38, x + 1.38, y + 1.38)) < 0.45:
                bad += 1
                print("PADDLE %s on the bottom passes %s's paddle vias" % (ln.net, ref))
        for other in R.LINES:                           # its line against every other line's signal vias
            if other.net != ln.net:
                for v in other.vias:
                    d = g.distance(Point(v))
                    if d < stack.LINE_W / 2 + stack.VIA_D / 2 + stack.LINE_GAP:
                        bad += 1
                        print("VIA %s passes a via of %s at (%.1f, %.1f): %.2f mm" % (ln.net, other.net, v[0], v[1], d))
    print("%d crossings or shorts, %d tight places" % (bad, tight))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
