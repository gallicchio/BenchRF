"""Check the specific KiCad release (metric, 4.6, positive primitives). Not a general Gerber reader."""
import csv
import json
import re
from collections import Counter, defaultdict
from math import dist
from zipfile import ZipFile

import numpy as np
import shapely as sh
from shapely import Point, Polygon, box
from shapely.affinity import translate

from physical import arg, kid, kids, load, parse, root, xy as coord

values, pins, parts, tracks, vias, zones = load()
r = root / "mfg/release"
z = ZipFile(r/"BenchRF_gerbers.zip")
assert set(z.namelist()) == {f.name for f in (r/"gerbers").iterdir()}
assert all(z.read(n) == (r/"gerbers"/n).read_bytes() for n in z.namelist())
j = json.loads(z.read("BenchRF-job.gbrjob"))
print(len(z.namelist()), "files match upload, job", j["GeneralSpecs"])
print("Job layers", [(l["Name"], l["Thickness"]) for l in j["MaterialStackup"] if "Thickness" in l])


def file(s):
    return z.read("BenchRF-"+s).decode().splitlines()


def pos(a):
    return round(a[0]+100, 6), round(74-a[1], 6)


def diff(what, want, got):
    miss, extra = want-got, got-want
    print(what, want.total(), got.total(), "missing, extra", miss.total(), extra.total(), list(miss)[:2], list(extra)[:2])


holes = []
for kind in ["PTH", "NPTH"]:
    sizes = {}
    drilled = Counter()
    for line in file(kind+".drl"):
        if m := re.fullmatch(r"T(\d+)C([.\d]+)", line):
            sizes[m[1]] = float(m[2])
        elif m := re.fullmatch(r"T(\d+)", line):
            d = sizes[m[1]]
        elif line.startswith("X"):
            v = [float(x) for x in re.findall(r"[XY]([.\d]+)", line)]
            if "G85" in line:
                print("slot", *v, "tool", d, "finished outline length before plating adjustment", round(dist(v[:2], v[2:])+d, 4))
                holes.append((tuple(v[:2]), d))
                holes.append((tuple(v[2:]), d))
                x, y = (v[0]+v[2])/2, (v[1]+v[3])/2
                drilled[round(x, 4), round(y, 4), "oval"] += 1
            else:
                holes.append((tuple(v), d))
                drilled[*v, d] += 1
    # Compare positions to the nearest micrometre, allowing either rounding at half a micron.
    want = [(pos(xy), h) for _, _, h, xy in vias] if kind == "PTH" else []
    for f in parts.values():
        for p in f["pads"]:
            if p["kind"] == ("thru_hole" if kind == "PTH" else "np_thru_hole"):
                want.append((pos(p["xy"]), float(p["drill"]) if p["drill"] != "oval" else "oval"))
    by_size = defaultdict(list)
    for x, y, d in drilled.elements():
        by_size[d].append((x, y))
    err = []
    for a, d in want:
        q = min(by_size[d], key=lambda pt: dist(pt, a))
        by_size[d].remove(q)
        err.append(max(abs(a[i]-q[i]) for i in (0, 1)))
    print(kind, len(want), drilled.total(), "max per-axis mm", round(max(err), 6))
    assert max(err) <= .000501 and not any(by_size.values())

from scipy.spatial import cKDTree
xy = np.array([a for a, d in holes])
near = cKDTree(xy).query_pairs(4)
print("smallest round drill web (excluding slots)", min((round(dist(xy[i], xy[k])-(holes[i][1]+holes[k][1])/2, 6),
      xy[i].tolist(), xy[k].tolist()) for i, k in near if .6 not in (holes[i][1], holes[k][1])))


def shape(form, v, polys):
    x = v[0]/2
    if form == "C":
        return Point(0, 0).buffer(x, 48)
    if form.startswith("FreePoly"):
        assert v[0] == 0
        return polys[form]
    if form == "RoundRect":
        assert not v[-1]
        return Polygon(np.reshape(v[1:9], (-1, 2))).buffer(v[0], 48)
    y = v[1]/2
    if form == "R":
        return box(-x, -y, x, y)
    assert form == "O"
    d = min(x, y)
    return sh.LineString([(d-x, d-y), (x-d, y-d)]).buffer(d, 48)


def artwork(layer):
    lines = file(layer+".gbr")
    assert "%FSLAX46Y46*%" in lines and "%MOMM*%" in lines and "%LPC*%" not in lines
    aperture, macro, geometry, strokes = {}, {}, [], []
    reg = None
    ref = net = ""
    for i, line in enumerate(lines):
        if line.startswith("%AMFreePoly"):
            v = [float(x) for x in lines[i+1].split(",")[3:-1]]
            macro[line[3:-1]] = Polygon(np.reshape(v, (-1, 2)))
        elif m := re.fullmatch(r"%ADD(\d+)(\w+),([\d.X-]+)\*%", line):
            v = [float(x) for x in m[3].split("X")]
            aperture[m[1]] = (v[0], shape(m[2], v, macro))
        elif m := re.fullmatch(r"D(\d+)\*", line):
            width, flash = aperture[m[1]]
        elif line.startswith("%TO.N,"):
            net = line[6:-2]
        elif line.startswith(("%TO.C,", "%TO.P,")):
            ref = line[6:-2].split(",")[0]
        elif line == "%TD*%":
            ref = net = ""
        elif line == "G36*":
            reg = []
        elif line == "G37*":
            geometry.append((ref, net, None, Polygon(reg).buffer(0)))
            reg = None
        elif line.startswith("X"):
            vals = [int(x)*1e-6 for x in re.findall(r"[XYIJ](-?\d+)", line)]
            pt = tuple(round(p, 6) for p in vals[:2])
            if reg is not None:
                assert len(vals) == 2
                reg.append(pt)
            elif line.endswith("D03*"):
                geometry.append((ref, net, pt, translate(flash, *pt)))
            elif len(vals) > 2:
                # The four full circles are drawn as pairs of semicircles.
                assert layer == "F_Paste" and ref in ("D41", "D42") and width == .128 and abs(vals[2]) == .064
                if vals[2] < 0:
                    geometry.append((ref, net, None, Point(prev[0]+vals[2], prev[1]).buffer(.128, 48)))
            elif line.endswith("D01*"):
                strokes.append((net, width, prev, pt))
            else:
                assert line.endswith("D02*")
            prev = pt
    return geometry, strokes


board = parse((root/"hardware/BenchRF.kicad_pcb").read_text())[0]
via_layers = {}
for v in kids(board, "via"):
    assert arg(v, "remove_unused_layers") == "yes" and arg(v, "keep_end_layers") == "yes"
    via_layers[coord(kid(v, "at"))] = {k[1] for k in kid(v, "zone_layer_connections")[1:]}
tapers = [(arg(g, "net"), arg(g, "layer"), [coord(a) for a in kids(kid(g, "pts"), "xy")])
          for g in kids(board, "gr_poly") if arg(g, "layer") == "F.Cu"]
print("board graphics", len(tapers), "netted tapers", Counter(round(Polygon(p).area, 5) for _, _, p in tapers))
del board
for layer in ("F", "In1", "In2", "In3", "In4", "B"):
    name = layer+".Cu"
    art, strokes = artwork(layer+"_Cu")
    pads = Counter((p["net"], pos(p["xy"])) for f in parts.values() for p in f["pads"]
                   if (name in p["layers"] or p["kind"] == "thru_hole"))
    wires = defaultdict(list)
    for n, l, w, a, b in tracks:
        if l == name:
            wires[n].append((sh.LineString((a, b)), w))
    for n, size, drill, a in vias:
        if layer in ("F", "B") or name in via_layers[tuple(a)] or any(
                seg.distance(Point(a)) < (size+w)/2 for seg, w in wires[n]):
            pads[n, pos(a)] += 1
    diff(name+" flash centres", pads, Counter((n, pt) for ref, n, pt, g in art if pt))
    diff(name+" tracks", Counter((n, w, pos(a), pos(b)) for n, l, w, a, b in tracks if l == name),
         Counter(strokes))
    areas = Counter((n, round(Polygon([pos(p) for p in pts]).area, 4)) for n, l, pts in zones+tapers if l == name)
    diff(name+" filled areas incl tapers", areas, Counter((n, round(g.area, 4)) for ref, n, pt, g in art if not pt))
    copper = [(n, g) for _, n, _, g in art]
    copper += [(n, sh.LineString([a, b]).buffer(w/2, quad_segs=32)) for n, w, a, b in strokes]
    # Skip unioning the pours into the spatial index: their bounding boxes span the whole board.
    copper = [(n, g) for n, g in copper if g.area < 100]
    shapes = [g for n, g in copper]
    ij = sh.STRtree(shapes).query(shapes, predicate="dwithin", distance=.205).T
    gaps = [(round(shapes[i].distance(shapes[k]), 5), copper[i][0], copper[k][0], np.round(shapes[i].bounds, 3).tolist())
            for i, k in ij if i < k and copper[i][0] != copper[k][0]]
    print(name, "different-net gaps (excl large pours)", min(gaps, default=None), "under .126", sum(g[0] < .126 for g in gaps))
    if layer not in ("F", "B"):
        continue
    a, _ = artwork(layer+"_Mask")
    b, _ = artwork(layer+"_Paste")
    mask = sh.union_all([g for *_, g in a])
    paste = sh.union_all([g for *_, g in b])
    p = sh.get_parts(mask)
    pairs = sh.STRtree(p).query(p, predicate="dwithin", distance=.3)
    dams = sorted((round(p[i].distance(p[k]), 5), np.round(p[i].bounds, 4).tolist(),
                   np.round(p[k].bounds, 4).tolist()) for i, k in pairs.T if i < k)
    print(layer, "min mask webs", dams[:3], "below .10", sum(d[0]<.1 for d in dams))
    print("mask, paste openings", len(p), len(sh.get_parts(paste)),
          "paste not in mask mm2", round(paste.difference(mask).area, 5))
    holes_on_land = [(n, pos(pt)) for n, _, _, pt in vias if mask.covers(Point(pos(pt)))]
    print("via centres inside mask openings", len(holes_on_land), Counter(n for n, _ in holes_on_land).most_common(5))
    missing = [(ref, q["pin"]) for ref, f in parts.items() for q in f["pads"]
               if name in q["layers"] and q["pin"] and not mask.covers(Point(pos(q["xy"])))]
    print("land centres not in mask", missing[:8], len(missing))
    if layer == "F":
        for ref, pin in [("U1", 1), ("U1", 61), ("U11", 25), ("U61", 25), ("U63", 9), ("U65", 33),
                         ("U71", 17), ("U93", 7), ("D41", 1)]:
            q = next(q for q in parts[ref]["pads"] if q["pin"] == str(pin) and q["kind"] == "smd")
            x, y = pos(q["xy"])
            w, h = q["size"]
            window = box(x-w/2, y-h/2, x+w/2, y+h/2)
            pm = paste.intersection(window)
            print(ref, pin, w, h, "area, mask, paste, windows, % nominal",
                  *[round(g.area, 4) for g in (window, mask.intersection(window), pm)],
                  len(sh.get_parts(pm)), round(100*pm.area/window.area, 2))
        print("U1 pin 1 Gerber aperture extents on paste",
              [np.round(g.bounds, 4).tolist() for ref, _, _, g in b if ref == "U1" and g.covers(Point(18.45, 37.2))])
        print("U1 perimeter two paste shapes", sum(
            sum(ref == "U1" and g.covers(Point(pos(q["xy"]))) for ref, _, _, g in b) == 2
            for q in parts["U1"]["pads"] if q["pin"] != "61"))
    else:
        print("bottom stencil refs", Counter(ref for ref, *rest in b))


def read(name):
    with (r/name).open() as f:
        return list(csv.DictReader(f))


codes = {}
cache = json.loads((root/"tools/jlc_cache.json").read_text())
cost = {line["LCSC"]: line for line in read("cost_estimate.csv") if line["LCSC"].startswith("C")}
for line in read("BenchRF_bom.csv"):
    code = line["LCSC Part #"]
    model = next(p for c in cache.values() for p in c["list"] if p["componentCode"] == code)
    refs = line["Designator"].split(",")
    assert model["componentModelEn"] == cost[code]["part"]
    assert len(refs) == int(cost[code]["a board"])
    for ref in refs:
        assert ref not in codes and values[ref] in line["Comment"].split("/")
        codes[ref] = code
    print("part", code, len(refs), line["Comment"], model["componentModelEn"], model["componentSpecificationEn"],
          model["describe"][:96].encode("ascii", "replace").decode())
print("not ordered", sorted(set(values)-set(codes)))
mech = json.loads((root/"build/placement.json").read_text())
assert set(mech) == set(parts)
for ref, f in parts.items():
    assert Counter((a["n"], tuple(round(v, 5) for v in a["at"])) for a in mech[ref]["pads"]) == Counter(
        (p["pin"], tuple(round(v, 5) for v in p["xy"])) for p in f["pads"])
print("matched case input pad positions for", len(parts), "footprints")
for version in ("kicad_native", "jlcpcb_upload"):
    moves = []
    rot = defaultdict(list)
    entries = read("BenchRF_cpl_"+version+".csv")
    assert len(entries) == len(codes) and {p["Designator"] for p in entries} == set(codes)
    for part in entries:
        ref = part["Designator"]
        q = parts[ref]
        assert part["Layer"] == "Top"
        x, y = pos((q["x"], q["y"]))
        dx, dy = float(part["Mid X"][:-2])-x, float(part["Mid Y"][:-2])-y
        if max(abs(dx), abs(dy)) > .000501:
            moves.append((ref, round(dx, 3), round(dy, 3)))
        deg = (float(part["Rotation"])-q["angle"]) % 360
        if deg:
            rot[deg].append(ref)
    print(version, len(entries), "position corrections", moves, "rotation deltas", dict(rot))
