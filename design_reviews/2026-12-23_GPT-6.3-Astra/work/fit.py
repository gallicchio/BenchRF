"""Nominal mechanical and order checks against extracted PCB coordinates."""
import csv
import importlib.util
import math
from collections import Counter
from itertools import combinations

from shapely import Point

from physical import arg, kid, kids, load, parse, root, val, xy

values, pins, pcb, tracks, vias, zones = load()
spec = importlib.util.spec_from_file_location("case", root / "mech/build.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def centre(ref):
    return pcb[ref]["x"], pcb[ref]["y"]


print("routed widths", Counter(w for n, l, w, a, b in tracks))
print("standalone via sizes", Counter((s, h) for n, s, h, p in vias))
print("drilled lands", Counter((a["drill"], tuple(a["size"]))
                              for part in pcb.values() for a in part["pads"] if a["drill"]))
lands = [(min(100-abs(x)-w/2, 37-abs(y-37)-h/2), ref, a["pin"])
         for ref, f in pcb.items() for a in f["pads"]
         if "F.Cu" in a["layers"] or a["kind"] == "thru_hole"
         for x, y in [a["xy"]] for w, h in [a["size"]]]
print("closest non-J land and closest USB or debug land to straight edge",
      min(v for v in lands if not v[1].startswith("J")), min(v for v in lands if v[1] in ("J51", "J52")))
print("status to USB", math.dist(centre("D123"), centre("J51")))

board = parse((root / "hardware/BenchRF.kicad_pcb").read_text())[0]
labels = {(arg(g, "layer"), val(g)): xy(kid(g, "at")) for g in kids(board, "gr_text")}
print("trigger text", [labels["F.SilkS", t] for t in ("TRIG IN", "TRIG OUT")])
for face in ("F.SilkS", "B.SilkS"):
    offsets = []
    for name, ref in m.CI.JACK.items():
        x, y = labels[face, name]
        jx, jy = centre(ref)
        assert min(m.CI.JACK.values(), key=lambda r: math.dist((x, y), centre(r))) == ref
        offsets.append((round(x-jx, 2), round(y-jy, 2)))
    print(face, "RF labels nearest intended jack", len(offsets), "offsets", Counter(offsets))
print("centre errors: SMA", max(math.dist((x, y), centre(r)) for label, r, x, y, d in m.jacks()),
      "mounts", max(math.dist(h, centre("H"+str(i))) for i, h in enumerate(m.PL.HOLES, 1)))
for group in (m.LEDS, ("SW1", "SW2", "SW3")):
    top = m.lid()[3][2]
    print("apertures", len(group), "min radius from actual component",
          min(Point(centre(r)).distance(top) for r in group),
          "worst centre error", max(math.dist(centre(r), m.PL.P[r][:2]) for r in group))
print("ceiling above J52", m.CEIL-m.HEIGHT["JST_SH"], "lid material at its centre",
      m.lid()[3][2].covers(Point(centre("J52"))))
print("vent areas", sum(v.area for v in m.vents(-50, 88, 38, 50)), m.OUT.area-m.base()[0][-1].area)
print("nominal plug radius", 8/math.sqrt(3))
objects, unknown = m.parts()
assert not unknown
plugs = [v for v in objects if "plug" in v[0]]
gaps = [(round(a.distance(b), 4), n, x)
        for (n, a, z0, z1), (x, b, y0, y1) in combinations(plugs, 2) if y0 < z1 and y1 > z0]
print("min SMA/SMA, SMA/USB and max coaxial tool radii on adjacent SMA side", min(
    g for g in gaps if "USB" not in g[2]), min(g for g in gaps if "USB" in g[2]),
    14-4.62, 15-6.175)
print("inner screw to part courtyard", min((round(a.distance(b), 3), n, x)
      for n, a, z0, z1 in objects if "screw" in n for x, b, y0, y1 in objects
      if x in values and y0 < z1 and y1 > z0))

with (root / "mfg/release/cost_estimate.csv").open() as f:
    cost = list(csv.DictReader(f))
print("codes, per-board parts, sum of rounded extended prices", len(cost),
      sum(int(q["a board"]) for q in cost), round(sum(float(q["US$"]) for q in cost), 2))
print("least coverage", sorted((round(int(q["free stock"])/int(q["to buy for 3"]), 2),
      q["LCSC"], q["free stock"], q["to buy for 3"]) for q in cost)[:3])
print("most expensive", sorted(((float(q["US$"]), q["LCSC"]) for q in cost), reverse=True)[:6])
