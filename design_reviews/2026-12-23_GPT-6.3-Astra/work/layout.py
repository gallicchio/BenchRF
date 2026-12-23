"""Geometry screens on already-filled copper. No pcbnew, no calls to the board generator."""
from collections import Counter, defaultdict
import csv
from math import ceil, dist, hypot
import re

import numpy as np
from scipy.spatial import cKDTree
import shapely as sh
from shapely import Point, Polygon, LineString, box

from physical import key, load, work

values, nets, parts, tracks, vias, zones = load()
G = "GND"
F, B = "F.Cu", "B.Cu"
I1, I2, I3, I4 = [f"In{i}.Cu" for i in range(1, 5)]
rails = ["3V3_D", "3V3_RF", "3V3_S"]
rf = {n for n, l, w, a, b in tracks if w == .32}
barrels = defaultdict(list)
for n, diameter, drill, xy in vias:
    barrels[n].append((xy, diameter))
for r, f in parts.items():
    for p in f["pads"]:
        if p["kind"] == "thru_hole" and p["drill"] != "oval":
            barrels[p["net"]].append((p["xy"], p["size"][0]))
trees = {n: cKDTree([xy for xy, d in points]) for n, points in barrels.items()}
fills = defaultdict(list)
for n, l, pts in zones:
    poly = Polygon(pts)
    repaired = poly.buffer(0)
    assert abs(poly.area-repaired.area) < 1e-5
    fills[n, l].append(repaired)


def regions(geom):
    return sorted((g for g in sh.get_parts(geom) if g.area > 1e-5), key=lambda p: -p.area)


def padbox(p):
    x, y = p["xy"]
    w, h = p["size"]
    return box(x-w/2, y-h/2, x+w/2, y+h/2)


def pad(r, n):
    return next(p for p in parts[r]["pads"] if p["pin"] == str(n) and p["kind"] == "smd")


def copper(n, l):
    # Land boxes approximate the occasional rounded/chamfered corner. Use fills alone on the reference planes.
    pieces = fills[n, l].copy()
    pieces += [padbox(p) for f in parts.values() for p in f["pads"]
               if p["net"] == n and l in p["layers"]]
    pieces += [Point(xy).buffer(d/2) for xy, d in barrels[n]]
    pieces += [LineString([a, b]).buffer(w/2) for net, layer, w, a, b in tracks if net == n and layer == l]
    geom = sh.union_all(pieces)
    sh.prepare(geom)
    return geom


def nearby(n, xy):
    if n not in trees:
        return None, None
    d, i = trees[n].query(xy)
    return round(float(d), 4), barrels[n][i][0]


ground = {l: copper(G, l) for l in (F, B, I2)}
for l in (I1, I4):
    ground[l] = sh.union_all(fills[G, l])
    sh.prepare(ground[l])
gxy = np.array([p for p, d in barrels[G]])
ground_tree = sh.STRtree(sh.points(gxy))
for l in (F, B, I2):
    singles = []
    grouped = Counter()
    for g in regions(ground[l]):
        ix = ground_tree.query(g, predicate="covers")
        grouped[min(2, len(ix))] += 1
        if len(ix) == 1:
            singles.append((round(g.area, 2), np.round(g.bounds, 3).tolist(), gxy[ix[0]].tolist()))
    print("GND components, 0/1/2+ barrels", l, grouped, "largest single", singles[:3])

for n in rails:
    pl = copper(n, I3)
    vv = np.array([pt for pt, d in barrels[n]])
    print(n, "In3 plane pieces (mm2, connected via centres)")
    for p in regions(pl):
        ix = sh.contains_xy(p, vv[:, 0], vv[:, 1])
        if p.area > .5 or sum(ix) > 1:
            print(" ", round(p.area, 2), int(ix.sum()), np.round(p.bounds, 2).tolist())
            if p.area < 100:
                print("  at", vv[ix][:6].tolist())
    for radius in (.10, .15, .25):
        # Morphological screening, *not* ampacity. Remove narrower necks; count via centres in restored cores.
        blobs = regions(pl.buffer(-radius, quad_segs=2))
        covered = [int(sh.contains_xy(g.buffer(radius+.005, quad_segs=2), vv[:, 0], vv[:, 1]).sum())
                   for g in blobs if g.area > .25]
        print("  opening", 2*radius, sorted((m for m in covered if m), reverse=True)[:10], "of", len(vv))

for layer in (F, I1):
    lx = sh.union_all(fills["VREG_LX", F])
    print("LX zone", round(lx.area, 5), "underlying G", layer, round(lx.intersection(ground[layer]).area, 5))

for edge, a, b in [("N", (-98, 0), (98, 0)), ("S", (-98, 74), (98, 74)),
                   ("W", (-100, 2), (-100, 72)), ("E", (100, 2), (100, 72))]:
    positions = np.linspace(a, b, round(dist(a, b)*10)+1)
    d, indices = trees[G].query(positions)
    print(edge, "max distance to grounded barrel", round(d.max(), 3), "at", positions[d.argmax()])

for r in sorted(nets, key=key):
    if values[r] in ("PE42482", "PE43711"):
        cells = [p for p in parts[r]["pads"] if p["kind"] == "thru_hole" and p["pin"] == "25"]
        assert len(cells) == 9 and all(p["net"] == G and p["drill"] == "0.25" for p in cells)
        assert all(g.covers(Point(p["xy"])) for g in [ground[I1], ground[I4]] for p in cells)
print("9 grounded holes to both planes", sum(values[r] in ("PE42482", "PE43711") for r in nets))


wire = defaultdict(list)
for n, l, w, a, b in tracks:
    wire[n].append((l, w, a, b))


def shunts():
    out = []
    for ref in sorted(nets, key=key):
        if not ref.startswith(("R", "C", "D")):
            continue
        for p in parts[ref]["pads"]:
            if p["net"] != G:
                continue
            d, pt = nearby(G, p["xy"])
            inside = padbox(p).buffer(.0001).covers(Point(pt))
            out.append([ref, p["pin"], values[ref], *p["xy"], d, *pt, inside])
    with (work/"shunts.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("ref pin value x y nearest_mm barrel_x barrel_y in_pad_box".split())
        w.writerows(out)
    for pat in ("R[2345][0-9][123]", "D[1-8]", "D4[12]", "R6[34][13]|R659|C6[34]2",
                "C[1-5][0-9][12]|C6[12][12]", "C6[34][45]|C65[1-6]", "C7[1-9]1|C8[0-3]1", "C10[0-2][0-9]"):
        items = [a for a in out if re.fullmatch(pat, a[0])]
        print("shunt", pat, "count", len(items), "no GND via centre in land",
              [(a[0], a[5]) for a in items if not a[-1]])
    print("ground pads over 1mm from nearest GND barrel", [(a[0], a[1], a[5]) for a in out if a[5] > 1])


shunts()
power = {n: regions(copper(n, F)) for n in [*rails, "VBUS", "1V1", "VLED", "VREG_AVDD"]}


def direct(n, xy, ab):
    return any(c.covers(Point(xy)) and c.covers(Point(ab)) for c in power[n])


def pinverts():
    for ref in sorted(nets, key=key):
        if ref.startswith(("U", "Y")) or (ref.startswith("D") and len(ref) == 4 and ref != "D100"):
            for k, n in sorted(nets[ref].items(), key=lambda x: int(x[0])):
                if n in power:
                    yield ref, k, n, pad(ref, k)["xy"]


ic = list(pinverts())
bypass = [(r, p["net"], p["xy"]) for r in parts if r.startswith("C")
          for p in parts[r]["pads"] if p["net"] in power]
with (work/"bypass.csv").open("w") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow("primary IC pin rail cap value distance_mm pin_barrel cap_barrel ground_barrel F_join".split())
    results = []
    for r, k, n, a in ic:
        d, c, b = min((dist(a, b), c, b) for c, m, b in bypass if n == m)
        results.append(("pin", r, k, n, c, values[c], round(d, 3), nearby(n, a)[0], nearby(n, b)[0],
                        nearby(G, pad(c, 2)["xy"])[0], direct(n, a, b)))
    for c, n, b in sorted(bypass):
        d, r, k, a = min((dist(a, b), r, k, a) for r, k, m, a in ic if m == n)
        results.append(("cap", r, k, n, c, values[c], round(d, 3), nearby(n, a)[0], nearby(n, b)[0],
                        nearby(G, pad(c, 2)["xy"])[0], direct(n, a, b)))
    writer.writerows(results)
    for tag in ("pin", "cap"):
        print("nearest, F joins", tag, Counter((a[3], a[-1]) for a in results if a[0] == tag))
        print("over 2.5 mm", [(f"{a[1]}.{a[2]}", a[4], a[6]) for a in results if a[0] == tag and a[6] > 2.5])

for n in sorted(["CP", "TUNE", "LF", "XO", "XO_R", "REFIN", "RSET", "RFA_P", "RFA_N", "VREG_AVDD",
                 "XIN", "XOUT", "XO_12", "SR_OE_N", "SR_CLK", "SR_LATCH", "SCL", "SDA",
                 "USB_DP", "USB_DM", "USB_CP", "USB_CM", "VLED", "VBUS"]):
    total = sum(dist(a, b) for l, w, a, b in wire[n])
    print(n, "mm", round(total, 3), "vias", len(barrels[n]), "layers", sorted(set(l for l, *_ in wire[n])))

for k in (8, 9, 11, 18, 21, 27, 31):
    q = pad("U65", k)
    d, pt = nearby(G, q["xy"])
    a = q["xy"]
    direction = 0 if abs(a[0]-68) > abs(a[1]-38) else 1
    b = list(a)
    b[direction] = (68, 38)[direction]
    path = LineString([a, b])
    print("U65", k, "nearest barrel", d, pt, "straight G gap to EP", round(path.difference(sh.union_all(fills[G, F])).length, 4))

q = Point(-8.15, 59.325)
for end in (-14.15, -2.15):
    section = LineString([q, (end, q.y)])
    facing = section.intersection(sh.union_all(fills[G, F]))
    print("IP2", q, "to", end, "edge-pour", round(facing.distance(q)-.16, 4))

for n in ("CP", "TUNE", "RFA_P", "RFA_N", "REFIN", "SYN_CLK_R"):
    n0 = defaultdict(lambda: 100)
    for l, w, a, b in wire[n]:
        s = LineString([a, b])
        for m, lv, wt, x, y in tracks:
            if n != m and lv == l and m != G and abs(a[0]-x[0]) < 30:
                n0[m] = min(n0[m], s.distance(LineString([x, y]))-(w+wt)/2)
    print(n, "nearby non-G traces on own layers <0.5 gap", sorted((round(d, 3), m) for m, d in n0.items() if d < .5))


holes = []
for n in sorted(rf):
    for xy, d in barrels[n]:
        ends = set(l for l, w, a, b in wire[n] if min(dist(a, xy), dist(b, xy)) < .001)
        assert ends == {F, B} and d == .45
        indices = trees[G].query_ball_point(xy, 1.15)
        angle = np.sort(np.angle((gxy[indices, 0]-xy[0]) + 1j*(gxy[indices, 1]-xy[1])))
        empty = np.rad2deg(np.diff(angle, append=angle[0]+2*np.pi)).max()
        holes.append((n, *xy, len(indices), round(float(empty), 2), round(float(trees[G].query(xy)[0]), 3)))
print("RF vias F-B", len(holes), "return count", Counter(h[3] for h in holes), "widest empty sectors",
      sorted(holes, key=lambda a: -a[4])[:6])
with (work/"rfvias.csv").open("w") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow("net x y grounds_within_1.15 empty_sector_deg nearest_ground_mm".split())
    writer.writerows(holes)

groups = []
launches = []
for r, value in values.items():
    if value != "SMA":
        continue
    num = int(r[1:])
    x, y = parts[r]["x"], parts[r]["y"]
    dx, dy = (1, 0) if num > 40 else (0, 1 if num <= 8 else -1)
    for side in (1, -1):
        for distance in (.9, 2.1, 3.3):
            a = (x+distance*dx+side*dy*2.77, y+distance*dy+side*dx*2.77)
            assert nearby(G, a)[0] < .001
    if num > 40:
        continue
    launches.append(box(x-1.5, min(y, y+4.25*dy), x+1.5, max(y, y+4.25*dy)))
    shapes = [(-.35, 4.9, .35, 6.5)]
    if num <= 8:
        shapes = [(-.9, 4.7, 1.05, 6.6), (-.9, 6.6, .3, 7.9) if num % 2 else (-.3, 6.6, .9, 7.9)]
    elif num <= 14:
        shapes = [(-.45, 4.9, 1.05, 6.5)]
    for xmin, lo, xmax, hi in shapes:
        groups.append((r, box(x+xmin, min(y+lo*dy, y+hi*dy), x+xmax, max(y+lo*dy, y+hi*dy))))
edges = sh.union_all(launches)
group_geom = sh.union_all([p for r, p in groups])
print("launch window overlaps with inner fills", [(n, l, round(sum(edges.intersection(p).area for p in pieces), 4))
                                                   for (n, l), pieces in fills.items() if l not in (F, B)])
print("bottom void under launch x +/-1.5, >0.31 from edge",
      round(edges.intersection(box(-100, .31, 100, 73.69)).difference(ground[B]).area, 5))
print("missing ground under pad only >0.31 from edge",
      round(sh.union_all([padbox(pad(f'J{num}', 1)) for num in
                          [*range(1, 9), *range(11, 15), *range(21, 29), 31, 32]])
            .intersection(box(-100, .31, 100, 73.69)).difference(ground[B]).area, 5))
print("group In1 G mm2, In2 G mm2 / needed", round(group_geom.intersection(ground[I1]).area, 4),
      round(group_geom.intersection(ground[I2]).area, 4), round(group_geom.area, 4))
print("group In2 partial", [(r, round(p.difference(ground[I2]).area, 4)) for r, p in groups
                            if p.difference(ground[I2]).area > .0001])
for l in (I2, I3, B):
    print("non-G tracks crossing launches (or under group on In2)", l,
          sorted({n for n, lay, w, a, b in tracks if lay == l and n != G and
                  LineString([a, b]).buffer(w/2).intersects(edges.union(group_geom) if l == I2 else edges)}))


def sample_traces():
    rows = []
    for index, (n, l, w, a, b) in enumerate(tracks):
        if w != .32:
            continue
        length = dist(a, b)
        steps = ceil(length/.10)
        norm = np.array([a[1]-b[1], b[0]-a[0]])/length
        for k in range(steps):
            point = np.array(a) + (np.array(b)-a)*((k+.5)/steps)
            rows.append((index, n, l, length/steps, *point, *norm))
    return rows


rows = sample_traces()
for layer, ref in [(F, I1), (B, I4)]:
    idx, net, _, step, x, y, u, v = (np.asarray(arr) for arr in zip(*(r for r in rows if r[2] == layer)))
    own = np.array([n in trees and trees[n].query((a, b))[0] <= .6 for n, a, b in zip(net, x, y)])
    good = ~own & ~sh.intersects_xy(group_geom.buffer(.01), x, y)
    print(layer, "length, sampled outside groups and own transitions", round(sum(step), 2), round(sum(step[good]), 2))
    for off in [0, -.15, .15]:
        holes = good & ~sh.intersects_xy(ground[ref], x+u*off, y+v*off)
        print("  missed ground at", off, round(sum(step[holes]), 3), "nets", sorted(set(net[holes]))[:12])
    nearest = np.zeros((2, len(step)), dtype=float) + 2
    for d in (.20, .23, .26, .30, .35, .40, .50, .60, .70, .85, 1., 1.2, 1.5):
        for i, sign in enumerate([-1, 1]):
            hit = sh.intersects_xy(ground[layer], x+sign*u*(.16+d), y+sign*v*(.16+d))
            nearest[i, hit] = np.minimum(d, nearest[i, hit])
    maxgap = nearest.max(axis=0)
    for d in (.26, .40, .60):
        bad = good & (maxgap > d)
        sub = np.where(bad)[0]
        runs = np.split(sub, np.where((np.diff(sub) > 1) | (np.diff(idx[sub]) != 0))[0]+1)
        runs = sorted([(round(float(sum(step[j])), 3), str(net[j[0]]), float(round(x[j[0]], 2)), float(round(y[j[0]], 2)))
                       for j in runs if len(j)], reverse=True)
        print("  one/both sides no ground within", d, "mm", round(sum(step[bad]), 3), "longest by segment", runs[:3])
    print("  behind reference plane: In3 power fill under centreline, mm",
          [(n, round(sum(step[good & sh.intersects_xy(sh.union_all(fills[n, I3]), x, y)]), 1)) for n in rails])
    control = defaultdict(int)
    for n, l, w, a, b in tracks:
        if l in (I2, I3) and n != G:
            x0, y0 = a
            x1, y1 = b
            dx, dy = x1-x0, y1-y0
            t = np.clip(((x-x0)*dx+(y-y0)*dy)/(dx**2+dy**2), 0, 1)
            hits = ((x-x0-t*dx)**2+(y-y0-t*dy)**2 <= (.16+w/2)**2)
            if any(hits & good):
                control[n] += 1
    print("  distinct inner nets projected onto line envelopes", len(control), "incl",
          sorted(n for n in control if n.startswith(("SR", "SYN", "LED", "VBUS", "VLED", "SC", "SD"))))
