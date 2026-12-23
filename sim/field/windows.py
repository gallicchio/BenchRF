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

ROOT = FM.ROOT
PCB = os.environ.get("EM_BOARD") or os.path.join(ROOT, "build", "field", "board", "BenchRF_0f6db4b.kicad_pcb")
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


def with_10k(B, V, jack, on_line=None):
    """What if: 10 k 0402 to ground on the switches' side of a jack's capacitor, drawn into a board that has none (R8xx4 of the next
    board): centre 1.26 mm from the line, level with the capacitor's second pad, a 0.2 mm track to it, the top pour 0.2 mm away.
    on_line: mm from the board's edge: instead of that, its first pad is on the line itself there, and In1 is open under it."""
    c = next(p for p in B.items["pads"] if p[1] == "2" and p[0] == "C12%02d" % int(jack[1:]))
    x, y, net = c[7][0], c[7][1], c[2]
    ref = "R8%02d4" % int(jack[1:])
    if any(p[0] == ref for p in B.items["pads"]):
        return B, V                                                     # this board has it
    N = copy.copy(B)
    it = N.items = {k: list(v) for k, v in B.items.items()}
    if on_line:
        y = on_line if y < RP.H / 2 else RP.H - on_line
    pad = lambda cx: box(cx - 0.27, y - 0.32, cx + 0.27, y + 0.32)      # noqa: E731
    near = 0.0 if on_line else 0.75
    P1, P2 = pad(x - near), pad(x - near - 1.02)
    keep = box(x - 2.2, y - 0.6, x - 0.3, y + 0.6)
    gone = {v[4] for v in it["vias"] if v[4] != "GND" and keep.contains(Point(v[0], v[1]))} | {
        t[1] for t in it["tracks"] if t[0] == "F.Cu" and t[1] not in ("GND", net) and LineString([(t[2], t[3]), (t[4], t[5])]).intersects(keep)}
    it["tracks"] = [t for t in it["tracks"] if not (t[1] in gone and LineString([(t[2], t[3]), (t[4], t[5])]).distance(keep) < 2)]
    it["vias"] = [v for v in it["vias"] if not (v[4] in gone and Point(v[0], v[1]).distance(keep) < 2)]
    if not on_line:
        it["tracks"].append(("F.Cu", net, x, y, x - near, y, 0.2))
    hot = P1.union(box(x - near, y - 0.1, x, y + 0.1)).buffer(0.2, join_style=2)
    it["fills"] = [(l, n, g.difference(hot) if l == "F.Cu" and n == "GND" and g.intersects(hot) else g) for l, n, g in it["fills"]]
    if on_line:
        hole = box(x - 0.9, y - 0.45, x + 0.4, y + 0.45)
        it["fills"] = [(l, n, g.difference(hole) if l == "In1.Cu" and g.intersects(hole) else g) for l, n, g in it["fills"]]
    a = c
    for num, nn, s, cx in (("1", net, P1, x - near), ("2", "GND", P2, x - near - 1.02)):
        it["pads"].append((ref, num, nn, a[3], s, a[5], a[6], (cx, y)) + tuple(a[8:]))
    return N, dict(V, **{ref: ("R", 1e4)})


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
        out["col%d" % j] = ((X - 5.6, 11.0, X + 5.6, 26.0), dict(lens={("BP%d" % j, "y0"): 0.5}, floor=U))
        out["jackB%d" % j] = ((X - 5.0, 0.0, X + 5.0, 12.1), dict(coax="J%d" % j, lens={("BP%d" % j, "y1"): 0.6}))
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
    out["vco"] = ((61.5, 37.0, 71.5, 50.6), dict(floor=U))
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
    for n, ref in (("jackB3", "J3"), ("jackS12", "J12")):
        out[n + "+10k"] = (out[n][0], dict(out[n][1], add=(ref,)))
        out[n + "+10kline"] = (out[n][0], dict(out[n][1], add=(ref, 7.15 if ref == "J3" else 6.95)))
    return out


def window(name, pcb=PCB, **over):
    if name.startswith(("launch", "line")):                             # proof.py's: launch, or launch:0.07,0.1,0.35 with another mesh
        import proof
        w = proof.launch(res=tuple(float(v) for v in name.split(":")[1].split(","))) if ":" in name else proof.launch()
        w.drive = [1]
        return w
    B, V = board(pcb)
    rect, kw = rects()[name]
    kw = dict(kw, **over)
    if "add" in kw:
        B, V = with_10k(B, V, *kw.pop("add"))
    coax, leave, own = kw.pop("coax", None), kw.pop("leave", ()), kw.pop("own", None)
    kw.setdefault("floor", None)
    ports = ports_in(B, rect, coax, kw["floor"], leave)
    if coax:                                                            # the plan numbers the jacks: this one's line is what crosses the edge
        assert len(ports) == 2, (name, ports)
        kw["lens"] = {(ports[2][1], ports[2][2]): list(kw["lens"].values())[0]}
    if own:                                                             # a via's own line first: those two ports are driven
        ports = {k + 1: s for k, s in enumerate(sorted(ports.values(), key=lambda s: s[1] != own))}
    while True:
        try:
            w = FM.Window(B, name, rect, ports, parts=V, **kw)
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
        return net in NETS and not net.startswith("THRU")
    w.need = list(w.drive)                                              # chain.py can use the window when these are solved
    if not own and not coax:
        w.need = [n for n in w.drive if on_route(n)]
        rest = [n for n in w.drive if not on_route(n)]
        w.drive = [n for n in w.drive if on_route(n)] + (rest if name in ("col3", "X1") else [])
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
