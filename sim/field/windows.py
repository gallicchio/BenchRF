#!/usr/bin/env python3
"""Which windows of the board are solved, from the plan (gen/rfplan.py) and the board file. Ports are found, not typed: every pad of a
switch or an attenuator that is on an RF net, and every RF line where it crosses the window's edge.

    ~/.local/micromamba/envs/em/bin/python sim/field/windows.py            the list: ports, cells, hash, which are solved
"""
import copy
import os
import re
import sys

import model as FM                                                      # noqa: E402  (sets the paths)
import board_frame
import board_geom
import rfplan as RP
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = FM.ROOT
LG_STRIP = 0.55
PCB = os.environ.get("EM_BOARD") or os.path.join(ROOT, "build", "field", "board", "BenchRF_58cd335.kicad_pcb")
CHIPS = ["U1%d" % k for k in range(1, 5)] + ["U2%d" % k for k in range(1, 5)] + ["U31", "U34"] + ["U4%d" % k for k in range(1, 9)] + [
    "U5%d" % k for k in range(1, 9)] + ["U61", "U62"]
SHORTS_OPENS = ["U2%d" % k for k in range(1, 5)] + ["U4%d" % k for k in range(1, 9)] + ["U5%d" % k for k in range(1, 9)]
DETS = {("U63", "1"), ("U64", "1"), ("U65", "12"), ("U65", "13")}         # the detectors' inputs, the synthesizer's outputs
RF_PINS = {"22", "24", "2", "4", "6", "13", "15", "17", "19"}
NETS = {RP.NET_OF.get(l.net, l.net) for l in RP.LINES}
STD = re.compile(r"[EPXM]\d_(LOAD|R100|R25)$")


def values(pcb):
    """{ref: (kind, value)} of the two-ended parts, from the board file's Value fields."""
    out = {}
    for m in re.finditer(r'\n\t\(footprint "[^"]+"(.*?)\n\t\)', open(pcb).read(), re.S):
        r, v = re.search(r'"Reference" "([^"]+)"', m.group(1)), re.search(r'"Value" "([^"]+)"', m.group(1))
        if not r or not v:
            continue
        r, v = r.group(1), v.group(1).split()[0]
        if re.match(r"R\d", r):
            q = re.match(r"([\d.]+)([RkM]?)(\d*)$", v)
            if q:
                out[r] = ("R", float(q.group(1) + ("." + q.group(3) if q.group(3) else "")) * {"R": 1, "k": 1e3, "M": 1e6, "": 1}[q.group(2)])
        elif re.match(r"C\d", r):
            q = re.match(r"([\d.]+)([pnu])(\d*)$", v)
            if q:
                out[r] = ("C", float(q.group(1) + ("." + q.group(3) if q.group(3) else "")) * {"p": 1e-12, "n": 1e-9, "u": 1e-6}[q.group(2)])
        elif re.match(r"D[1-8]$", r):
            out[r] = ("D", 0.13e-12)                                    # ESD103-B1-02EL, typical; 0.2 at most
    return out


def drawn(pcb):
    """Copper drawn as polygons with a net (the jacks' tapers), which sim/em_lib/board_geom.py does not read."""
    out, (ox, oy) = [], board_frame.shift(pcb)
    for m in re.finditer(r"\n\t\(gr_poly(.*?)\n\t\)", open(pcb).read(), re.S):
        l, n = re.search(r'\(layer "([^"]+\.Cu)"\)', m.group(1)), re.search(r'\(net "([^"]+)"\)', m.group(1))
        if l and n:
            out.append((l.group(1), n.group(1), Polygon([(float(a) - ox, float(b) - oy) for a, b in re.findall(r"\(xy (\S+) (\S+?)\)", m.group(1))])))
    return out


_B = {}


def board(pcb=PCB):
    if pcb not in _B:
        B = board_geom.Board(pcb)
        B.items["fills"] = list(B.items["fills"]) + drawn(pcb)
        _B[pcb] = (B, values(pcb))
    return _B[pcb]


ON_LINE = {"0402": dict(kind="R", pad=(0.54, 0.64), pitch=1.02, hole=(-0.32, 0.70, 0.45)),          # pads along and across the part; its In1 opening:
           "0201": dict(kind="r", pad=(0.46, 0.40), pitch=0.64, hole=(-0.25, 0.45, 0.30))}          # from, to along the part from the line's middle; half across


def with_10k(B, V, jack, size, dy=11.3, dx=2.9):
    """What if: 10 k to ground on the switches' side of a board jack's capacitor, its first pad on the line itself, where that runs
    straight again after its slant: dx from the jack's axis, dy from the board's edge, the part pointing away from the port's switches.
    The top pour stands 0.25 mm off the first pad, a ground via is in the second, In1 is open under the first."""
    q = ON_LINE[size]
    j = int(jack[1:])
    s = -1 if j % 2 else 1
    x, y, net, ref = RP.PORT_X[j] + s * dx, dy, "BP%d" % j, "R8%02d4" % j
    N = copy.copy(B)
    it = N.items = {k: list(v) for k, v in B.items.items()}
    span = lambda a, b, h: box(min(x + s * a, x + s * b), y - h, max(x + s * a, x + s * b), y + h)      # noqa: E731
    P1 = span(-q["pad"][0] / 2, q["pad"][0] / 2, q["pad"][1] / 2)
    P2 = span(q["pitch"] - q["pad"][0] / 2, q["pitch"] + q["pad"][0] / 2, q["pad"][1] / 2)
    keep = span(-0.3, q["pitch"] + 0.5, 0.6)
    gone = {t[1] for t in it["tracks"] if t[0] == "F.Cu" and t[1] not in ("GND", net) and LineString([(t[2], t[3]), (t[4], t[5])]).intersects(keep)}
    if gone:
        print("with_10k: tracks in the way are left out:", gone)
    it["tracks"] = [t for t in it["tracks"] if not (t[1] in gone and t[0] == "F.Cu" and LineString([(t[2], t[3]), (t[4], t[5])]).distance(keep) < 1)]
    hot, hole = P1.buffer(0.25), span(q["hole"][0], q["hole"][1], q["hole"][2])
    it["fills"] = [(l, n, g.difference(hot) if l == "F.Cu" and n == "GND" and g.intersects(hot) else g.difference(hole) if l == "In1.Cu" and g.intersects(hole) else g)
                   for l, n, g in it["fills"]]
    a = next(p for p in B.items["pads"] if p[0] == "R8%02d1" % j and p[1] == "1")
    for num, nn, shp, at in (("1", net, P1, x), ("2", "GND", P2, x + s * q["pitch"])):
        it["pads"].append((ref, num, nn, a[3], shp, a[5], a[6], (at, y)) + tuple(a[8:]))
    it["vias"].append((x + s * (q["pitch"] + 0.1), y, 0.45, 0.2, "GND") + tuple(it["vias"][0][5:]))
    return N, dict(V, **{ref: (q["kind"], 1e4)})


def with_strip(B, x, y1, y0=0.3, half=1.5):
    """What if: In1's void under a jack's pad starts y1 from the board's edge, so that a strip of ground lies across it at the edge."""
    N = copy.copy(B)
    N.items = {k: list(v) for k, v in B.items.items()}
    N.items["fills"].append(("In1.Cu", "GND", box(x - half - 0.1, y0, x + half + 0.1, y1)))
    return N


def with_bridge(B, V, jack):
    """What if: the DC tap's resistor joined to the capacitor's pad straight across, 0.15 mm wide, and no other track of the jack's net but the line."""
    ref = "R8%02d1" % int(jack[1:])
    p = next(q for q in B.items["pads"] if q[0] == ref and q[1] == "1")
    net, c = p[2], next(q for q in B.items["pads"] if q[2] == p[2] and q[0].startswith("C1"))
    N = copy.copy(B)
    N.items = {k: list(v) for k, v in B.items.items()}
    N.items["tracks"] = [t for t in N.items["tracks"] if not (t[1] == net and t[6] < 0.25)]
    a, b = p[4].centroid, c[4].centroid
    s = 1 if a.x > b.x else -1
    old = next(t for t in B.items["tracks"] if t[1] == net)
    N.items["tracks"].append(tuple(old[:2]) + (a.x - s * 0.15, 5.1, b.x + s * 0.2, 5.1, 0.15) + tuple(old[7:]))
    return N, V


def with_vias(B, places):
    """What if: ground vias (0.45 mm on 0.25) at these places; on every layer the ground round them is as it was, the via's own pad is added."""
    N = copy.copy(B)
    N.items = {k: list(v) for k, v in B.items.items()}
    a = next(v for v in B.items["vias"] if v[4] == "GND" and abs(v[2] - 0.45) < 1e-6 and abs(v[3] - 0.25) < 1e-6)
    for x, y in places:
        N.items["vias"].append((x, y) + tuple(a[2:]))
        N.items["fills"] = [(l, n, g.difference(Point(x, y).buffer(0.4)) if n != "GND" and g.distance(Point(x, y)) < 0.4 else g) for l, n, g in N.items["fills"]]
    return N


def with_in3_ground(B, deep):
    """What if: within `deep` mm of both long edges In3 is ground and not the 3.3 V plane, joined by the ground vias that stand there; all its openings stay."""
    N = copy.copy(B)
    N.items = {k: list(v) for k, v in B.items.items()}
    strip = unary_union([box(-RP.W, -1, RP.W, deep), box(-RP.W, RP.H - deep, RP.W, RP.H + 1)])
    pads = unary_union([Point(v[0], v[1]).buffer(0.6) for v in B.items["vias"] if v[4] == "GND"])
    out = []
    for l, n, g in N.items["fills"]:
        if l == "In3.Cu" and n == "3V3_RF" and g.intersects(strip):
            ours = g.intersection(strip.buffer(-0.15, join_style=2))
            out += [(l, n, q) for q in FM.em3d.polys(g.difference(strip.buffer(0.15, join_style=2)))]
            out += [(l, "GND", q) for q in FM.em3d.polys(unary_union([ours, pads.intersection(ours.buffer(0.45))]))]
        else:
            out.append((l, n, g))
    N.items["fills"] = out
    return N


def without(B, nets):
    """What if: these nets' tracks and vias are not there, and the pour of their layer closes over the place."""
    N = copy.copy(B)
    N.items = {k: list(v) for k, v in B.items.items()}
    gone = [t for t in N.items["tracks"] if t[1] in nets]
    N.items["tracks"] = [t for t in N.items["tracks"] if t[1] not in nets]
    N.items["vias"] = [v for v in N.items["vias"] if v[4] not in nets]
    for l, net, xa, ya, xb, yb, w in gone:
        if (xa, ya) == (xb, yb):
            continue
        slit = LineString([(xa, ya), (xb, yb)]).buffer(w / 2 + 0.26)
        near = [(g.intersection(slit.buffer(0.1)).area, n) for ll, n, g in N.items["fills"] if ll == l and g.distance(slit) < 0.1]
        if near:
            other = unary_union([Point(v[0], v[1]).buffer(0.44) for v in N.items["vias"] if v[4] != max(near)[1] and slit.distance(Point(v[0], v[1])) < 1])
            N.items["fills"] += [(l, max(near)[1], q) for q in FM.em3d.polys(slit.difference(other))]
    return N


def ports_in(B, rect, coax=None, floor=None, leave=()):
    """{n: spec} of all the ports in a rectangle, chips' pads first: those are driven."""
    r = box(*rect)
    x0, y0, x1, y1 = rect
    out = []
    if coax:
        out.append(("coax", coax, "B" if coax in ["J%d" % k for k in range(1, 9)] else "S"))
    for p in sorted(B.items["pads"], key=lambda p: (p[0], int(p[1]) if p[1].isdigit() else 0)):
        if (p[0], p[1]) in DETS and r.contains(p[4]):
            out.append(("pad", p[0], p[1]))
        if p[0] in SHORTS_OPENS and p[1] in RF_PINS and (p[2] == "GND" or (p[2] or "").startswith("unconnected")) and r.contains(p[4]):
            out.append(("pad", p[0], p[1]))                             # the SHORT and the OPEN standards, and throws that go nowhere
        if p[0] in CHIPS and p[2] and p[2] != "GND" and (p[2] in NETS or STD.match(p[2])) and r.contains(p[4]) and p[4].area < 0.5:
            out.append(("pad", p[0], p[1]))
    edges = {"x0": ((x0, y0), (x0, y1)), "x1": ((x1, y0), (x1, y1)), "y0": ((x0, y0), (x1, y0)), "y1": ((x0, y1), (x1, y1))}
    for (l, net, xa, ya, xb, yb, w) in B.items["tracks"]:
        if net in NETS and w > 0.25 and (xa, ya) != (xb, yb) and net not in leave and not (floor and l == "B.Cu"):
            for e, seg in edges.items():
                if LineString([(xa, ya), (xb, yb)]).intersects(LineString(seg)) and ("line", net, e) not in out:
                    out.append(("line", net, e))
    return {n + 1: s for n, s in enumerate(out)}


def rects():
    """{name: (rect, keywords)}. Two windows that share a line meet in the middle of a straight piece of it: both ports' planes are at
    the same place, so nothing of the line is left out or counted twice."""
    out = {}
    U = "In2.Cu"                                                        # In1 is whole: over it, a floor at In2 changes nothing (proof.py)
    for j in range(1, 9):                                               # a port's two switches: E, P, their standards, the way in and the bus's ends
        X = RP.PORT_X[j]
        out["col%d" % j] = ((X - 5.6, 11.84, X + 5.6, 26.0), dict(lens={("BP%d" % j, "y0"): 0.44}, floor=U))         # past the opening in In1 under the 10 k (y 11.75)
        out["jackB%d" % j] = ((X - 5.0, 0.0, X + 5.0, 12.6), dict(coax="J%d" % j, lens={("BP%d" % j, "y1"): 0.32}))
    # the trunks' switches; at the outer two the switch of the link, the meter and the source with them (4 mm away)
    out["T1M1"] = ((-29.7, 47.3, -14.4, 62.3), dict(cut=[(-30.0, 56.6, -25.9, 58.75)], leave=("METER", "METER_PAD")))      # the meter's line is cut here: "meter" has it
    out["T4M4"] = ((14.4, 47.3, 29.7, 62.3), {})
    out["T2"] = ((-14.9, 47.3, -0.45, 57.4), {})
    out["T3"] = ((0.45, 47.3, 14.9, 57.4), {})
    # the switches of the expansion jacks
    out["X1"] = ((-59.5, 46.2, -44.6, 60.1), {})
    out["X4"] = ((44.6, 46.2, 59.5, 60.1), dict(leave=("SRC_A",)))
    out["X2"] = ((-45.2, 49.2, -33.1, 60.0), dict(lens={("T1_X1", "x1"): 0.4, ("T1_X1", "x0"): 0.5}, leave=("AP1",)))
    out["X3S"] = ((28.5, 47.2, 45.2, 60.0), dict(lens={("T4_X4", "x1"): 0.5}, leave=("AP4",)))                      # with the source's star and the reflectometer's detector
    out["meter"] = ((-37.5, 54.3, -19.6, 61.4), dict(floor=U, leave=("AP1", "IP1", "TM1", "LINK1", "T1_X1")))
    out["link"] = ((-7.7, 54.8, 7.7, 61.6), {})
    out["vco"] = ((61.5, 37.0, 71.5, 50.6), dict(floor=None))           # all layers: the pull-ups' supply is joined to its capacitors by In3's area only
    # the south jacks
    for ref, net, x, y0 in (("J11", "IP1", -21, 61.2), ("J12", "IP2", -7, 63.3), ("J13", "IP3", 7, 63.3), ("J14", "IP4", 21, 61.2), ("J31", "AP1", -35, 63.3),
                            ("J32", "AP4", 35, 63.3), ("J21", "XP1A", -77, 63.3), ("J22", "XP1B", -91, 63.3), ("J23", "XP2A", -49, 63.3), ("J24", "XP2B", -63, 63.3),
                            ("J25", "XP3A", 49, 63.3), ("J26", "XP3B", 63, 63.3), ("J27", "XP4A", 77, 63.3), ("J28", "XP4B", 91, 63.3)):
        out["jackS" + ref[1:]] = ((x - 5.0, y0, x + 5.0, RP.H), dict(coax=ref, lens={(net, "y0"): 0.5}))
    # every via of the bus and the other lines that no window above has, with what is round it
    n = 0
    for ln in RP.LINES:
        for v in ln.vias:
            x, y = v
            if any(r[0] + 0.5 < x < r[2] - 0.5 and r[1] + 0.5 < y < r[3] - 0.5 and not k.get("floor") for r, k in out.values()):
                continue
            n += 1
            out["via%d_%s" % (ln.vias.index(v) + 1, ln.net)] = ((x - 2.3, max(y - 2.3, 24.8), x + 2.3, min(y + 2.3, 48.5) if y < 48 else y + 2.3), dict(own=ln.net))      # no further than the switches' windows' planes
    # a jack all the way to the switch's pin: an odd and an even board port, instrument 2
    r = {j: (RP.PORT_X[j] - (5.6 if j % 2 else 4.0), 0.0, RP.PORT_X[j] + (4.0 if j % 2 else 5.6), 14.65) for j in (3, 4)}
    out["boardB3"], out["boardB4"] = (r[3], dict(coax="J3", whole=True)), (r[4], dict(coax="J4", whole=True))
    out["boardB3+bridge"] = (r[3], dict(coax="J3", whole=True, bridge="J3"))
    out["boardI2"] = ((-7 - 5.2, 52.2, -7 + 4.4, RP.H), dict(coax="J12", whole=True))
    # instrument 3's jack with the whole island of In2 ground that lies under its capacitor; ground vias added in the island
    out["islandI3"] = ((-5.0, 63.3, 13.0, RP.H), dict(coax="J13", whole=True))
    # two of the bus's lines with 20 mm of top ground between them that has no via for 9 mm
    out["pairX4_P8"] = ((49.7, 28.6, 55.3, 48.4), dict(own="X4_P8", floor=None))
    out["pairX1_P1"] = ((-55.3, 28.6, -49.7, 48.4), dict(own="X1_P1", floor=None))
    # one line from switch to switch in a single piece, to prove that windows joined by plain line come to the same
    out["wholeT2_P4"] = ((-13.4, 22.2, -7.6, 51.2), dict(own="T2_P4", floor=None))
    if "0f6db4b" in PCB:                                                # what if, on the board before the 10 k and the strip
        k = out["boardB3"][1]
        out["boardB3+0402"], out["boardB3+0201"] = (r[3], dict(k, add=("J3", "0402"))), (r[3], dict(k, add=("J3", "0201")))
        out["boardB3+0402+strip"] = (r[3], dict(k, add=("J3", "0402"), strip=0.55))
    return out


def window(name, pcb=PCB, **over):
    if name.startswith(("launch", "line")):                             # proof.py's: launch, or launch:0.07,0.1,0.35 with another mesh
        import proof
        q = name.split(":")
        kw = dict(v.split("=") for v in q[3].split(",")) if len(q) > 3 and q[3] else {}       # launch:::void_w=2.4,voids=123,er=4.4_4.6
        er = kw.pop("er", None)
        kw = {k: v if k in ("voids", "strip") else float(v) for k, v in kw.items()}
        if len(q) > 1 and q[1]:
            kw["res"] = tuple(float(v) for v in q[1].split(","))
        w = proof.launch(**kw)
        if er:
            w.er = dict(zip(("prepreg", "core"), map(float, er.split("_"))))
        w.fat = float(q[2]) if len(q) > 2 and q[2] else 0.0                      # launch::0.45, ground barrels 0.45 mm square, as sim/launch has them
        w.drive = [1]
        return w
    B, V = board(pcb)
    if name.count("+bare"):                                             # boardI2+bare-8.95,56.9,-8.45,62.4: no top ground in this box
        name, q = name.split("+bare")
        B = copy.copy(B)
        q = box(*(float(v) for v in q.split(",")))
        B.items = dict(B.items, fills=[(l, n, g.difference(q) if l == "F.Cu" and n == "GND" and g.intersects(q) else g) for l, n, g in B.items["fills"]])
        full = name + "+bare"
    elif name.count("+via"):                                              # islandI3+via7.9,68.5+via5.4,67.5
        name, *at = name.split("+via")
        B = with_vias(B, [tuple(float(q) for q in a.split(",")) for a in at])
        full = name + "+vias"
    else:
        full = name
    rect, kw = rects()[name]
    kw = dict(kw, **over)
    if "add" in kw:
        B, V = with_10k(B, V, *kw.pop("add"))
    if "bridge" in kw:
        B, V = with_bridge(B, V, kw.pop("bridge"))
    strip = kw.pop("strip", None)
    if strip:
        B = with_strip(B, RP.PORT_X[int(kw["coax"][1:])], strip)
    coax, leave, own = kw.pop("coax", None), kw.pop("leave", ()), kw.pop("own", None)
    kw.setdefault("floor", None)
    ports = ports_in(B, rect, coax, kw["floor"], leave)
    if kw.pop("whole", False):
        coax = None
        ports = {k + 1: s for k, s in enumerate(sorted(ports.values(), key=lambda s: s[0] != "coax"))}
        whole = True
    else:
        whole = False
    if coax:                                                            # the plan numbers the jacks: this one's line is what crosses the edge
        assert len(ports) == 2, (name, ports)
        kw["lens"] = {(ports[2][1], ports[2][2]): list(kw["lens"].values())[0]}
    if own:                                                             # a via's own line first: those two ports are driven
        ports = {k + 1: s for k, s in enumerate(sorted(ports.values(), key=lambda s: s[1] != own))}
    while True:
        try:
            w = FM.Window(B, full, rect, ports, parts=V, **kw)
            break
        except ValueError as e:                                         # a neighbour's bend or via is at the edge: its copper stays, without a port
            bad = [n for n, s in ports.items() if own and s[1] != own and (s[1] in str(e).split() or "port %d's" % n in str(e))]
            if not bad:
                raise
            ports = {k + 1: s for k, s in enumerate(s for n, s in ports.items() if n not in bad)}
    w.drive = [n for n, s in ports.items() if s[0] != "line" or own and s[1] == own]
    # what routes go through first. The standards, shorts, opens and dead throws are alike everywhere: solved at one port and one X switch
    def on_route(n):
        net = w.P[n]["net"]
        return net in NETS and not net.startswith("THRU") or name == "vco"          # the synthesizer's two outputs
    j = next((p for p in w.P.values() if p["kind"] == "coax"), None)
    if j:                                                               # In1's strip under the pad at the edge: mesh lines for it
        y = lambda d: d if j["side"] == "B" else RP.H - d               # noqa: E731
        if any(l == "In1.Cu" and net == "GND" and g.distance(Point(j["x"], y(0.42))) < 1e-3 for l, g, net in w.shapes()):
            w.more = ([], [y(LG_STRIP - w.res[1] / 6), y(LG_STRIP + w.res[1] * 5 / 6)])
    if whole:
        w.drive = w.need = [1]                                          # from the jack only
        return w
    w.need = list(w.drive)                                              # chain.py can use the window when these are solved
    if not own and not coax:
        w.need = [n for n in w.drive if on_route(n)]
        rest = [n for n in w.drive if not on_route(n)]
        w.drive = [n for n in w.drive if on_route(n)] + (rest if name == "col3" else [n for n in rest if ports[n][2] in ("15", "19", "24")] if name == "X1" else [])
    return w


def label(w, n):
    s = w.ports[n]
    return "%s.%s %s" % (s[1], s[2], w.P[n]["net"]) if s[0] != "line" else "%s@%s" % (s[1], s[2])


if __name__ == "__main__":
    for name in (sys.argv[1:] or rects()):
        w = window(name)
        i = w.run(1, dry=True)
        done = [n for n in w.ports if os.path.exists(w.file(n))]
        print("%-8s %s  %.2f M cells %s, least %s, ratio %s, ports %d, solved %s" % (name, w.key(), i["cells"] / 1e6, i["grid"], i["least"], i["ratio"], len(w.ports), done))
        print("         ", "  ".join("%d:%s" % (n, label(w, n)) for n in w.ports))
        print("          bodies:", " ".join("%s=%g" % (b[0], b[2]) for b in w.bodies))
