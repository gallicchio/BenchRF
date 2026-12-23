"""Read the exported netlist and board independently of the design tables.

Reuse only the project's S-expression tokenizer/reader. XY: mm, centre of
north edge = (0,0), +Y south. All fitted parts must be on top.
"""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import json
import math
import re
import sys

work = Path(__file__).resolve().parent
root = work.parent / "project"
sys.path.insert(0, str(root / "tools"))
from sexp import kid, kids, val, num, parse


def arg(n, key, default=""):
    d = kid(n, key)
    return val(d) if d else default


def xy(n, origin=True):
    return (round(num(n, 1) - (150 if origin else 0), 6),
            round(num(n, 2) - (60 if origin else 0), 6))


def key(ref):
    return re.sub(r"\d+", lambda m: m.group().zfill(5), ref)


def netlist():
    d = parse((root / "hardware/checks/netlist.net").read_text())[0]
    values = {arg(p, "ref"): arg(p, "value") for p in kids(kid(d, "components"), "comp")}
    pins = defaultdict(dict)
    for net in kids(kid(d, "nets"), "net"):
        for node in kids(net, "node"):
            pins[arg(node, "ref")][arg(node, "pin")] = arg(net, "name")
    return values, pins


def extract():
    values, pins = netlist()
    d = parse((root / "hardware/BenchRF.kicad_pcb").read_text())[0]
    parts, vias, traces, zones = {}, [], [], []
    diff = []
    for f in kids(d, "footprint"):
        props = {val(p): val(p, 2) for p in kids(f, "property")}
        ref = props["Reference"]
        at = kid(f, "at")
        x, y = xy(at)
        deg = num(at, 3) if len(at) > 3 else 0
        c = math.cos(math.radians(deg))
        s = math.sin(math.radians(deg))
        assert arg(f, "layer") == "F.Cu"
        pads = []
        for p in kids(f, "pad"):
            at = kid(p, "at")
            u, v = xy(at, False)
            point = [round(x + c*u + s*v, 6), round(y + c*v - s*u, 6)]
            size = xy(kid(p, "size"), False)
            angle = num(at, 3) if len(at) > 3 else 0
            if angle % 180 == 90:
                size = size[::-1]
            layers = [k[1] for k in kid(p, "layers")[1:]]
            pin, net = val(p), arg(p, "net")
            if ref in pins and pin and pins[ref].get(pin) != net:
                diff.append((ref, pin, pins[ref].get(pin), net))
            pads.append(dict(pin=pin, net=net, xy=point, size=size, layers=layers,
                             shape=val(p, 3), kind=val(p, 2), drill=arg(p, "drill")))
        parts[ref] = dict(x=x, y=y, angle=deg, value=props["Value"], fp=val(f), pads=pads)
    for t in kids(d, "segment"):
        traces.append([arg(t, "net"), arg(t, "layer"), float(arg(t, "width")),
                       xy(kid(t, "start")), xy(kid(t, "end"))])
    for v in kids(d, "via"):
        vias.append([arg(v, "net"), float(arg(v, "size")), float(arg(v, "drill")), xy(kid(v, "at"))])
    for z in kids(d, "zone"):
        for poly in kids(z, "filled_polygon"):
            zones.append([arg(z, "net"), arg(poly, "layer"), [xy(q) for q in kids(kid(poly, "pts"), "xy")]])
    print("schematic", len(values), "board", len(parts), "board-only", sorted(parts.keys()-values.keys()))
    print("named pad differences (incl NC/empty)", len(diff), diff[:6])
    print("arcs", len(kids(d, "arc")), "tracks", len(traces), "via types", Counter((a,b) for _,a,b,_ in vias))
    print("zones", Counter((n,l) for n,l,_ in zones))
    with (work / "big/physical.json").open("w") as out:
        json.dump([values, pins, parts, traces, vias, zones], out)
    with (work / "placed.csv").open("w") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow("ref value pad net x y w h layers".split())
        for r in sorted(parts, key=key):
            for p in parts[r]["pads"]:
                w.writerow([r, parts[r]["value"], p["pin"], p["net"], *p["xy"], *p["size"], "/".join(p["layers"])])
    print("pad totals", sum(len(f["pads"]) for f in parts.values()))
    printed = set()
    for r in sorted(pins, key=key):
        if r.startswith(("U", "J", "Y", "D", "L", "SW")):
            f = parts[r]
            pin1 = [p for p in f["pads"] if p["pin"] in {"1", "A1"}]
            print(r, f["angle"], (f["x"], f["y"]), [p["xy"] for p in pin1], end=" ")
            if values[r] not in printed or r in ("U12", "U31", "U34", "U51", "U52", "U92"):
                print(" ".join(p + ":" + pins[r][p].split("unconnected")[0] for p in sorted(pins[r],key=key)))
                printed.add(values[r])
            else:
                print()


def load():
    return json.loads((work / "big/physical.json").read_text())


if __name__ == "__main__":
    extract()
