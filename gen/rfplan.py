#!/usr/bin/env python3
"""The RF half of the board, by hand: where every RF part stands and where every 50 ohm line runs.

    python3 gen/rfplan.py            prints every route's length and loss and draws build/rfplan.svg

Everything is computed from the pins' coordinates, so a part that moves takes its lines with it. gen/board.py draws the
copper from LINES; sim/cascade reads the same list. Millimetres; x to the right, y DOWN; x = 0 is the board's middle and
y = 0 its north edge, where the eight board jacks are. The other fourteen jacks are on the south edge, y = H.

    y =  0        board jacks J1..J8, on 14 mm
        14.4      end switches E1..E8, on their heads: the common to the south, the jack's throw to the north
        22.0      port switches P1..P8, upright: the common to the north, facing E's
        27..46.5  the bus (gen/busplan.py)
        51.4      trunk switches T1..T4, on their heads; the extras switches X1..X4 beside them, lying down
        59.0      mode switches M1 and M4 (instruments 1 and 4); the attenuator link between them
        H         instruments, expansion and AUX

Which way each standard faces: a switch's standards are seen from its common pin. E's common faces the instruments, so
E's standards calibrate a route's far end. P's common faces the board jacks, so P's standards are what a board can be
loaded with. X's and M's commons face the trunk switches.
"""
import collections
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import busplan as BP                                                    # noqa: E402
import launch_geom as LG                                                # noqa: E402
import stack                                                            # noqa: E402

ROOT = os.path.dirname(HERE)
W, H = 200.0, 74.0                                      # the board
YE, YP, YT, YX, YM = 14.4, 22.0, 51.4, 54.85, 59.0      # rows
Y_TRACK0 = 27.0
F, B = "F.Cu", "B.Cu"
CAP_S = 5.7                                             # the blocking capacitor's centre, from the board's edge
CAP_HALF = 0.48                                         # to an 0402's pad centre
CH = 0.6                                                # a corner's chamfer

# ---- the PE42482's pins, upright: (x, y) of each pad's centre, on the maker's land (Figure 24: 0.30 x 0.60, 4.40 over)
_P = 1.90
_s = [-1.25, -0.75, -0.25, 0.25, 0.75, 1.25]
SW_PIN = {}
for _k in range(6):
    SW_PIN[1 + _k] = (-_P, _s[_k])                      # left, top to bottom
    SW_PIN[7 + _k] = (_s[_k], _P)                       # bottom, left to right
    SW_PIN[13 + _k] = (_P, -_s[_k])                     # right, bottom to top
    SW_PIN[19 + _k] = (-_s[_k], -_P)                    # top, right to left
SW_RF = {"RFC": 22, "RF1": 24, "RF2": 2, "RF3": 4, "RF4": 6, "RF5": 13, "RF6": 15, "RF7": 17, "RF8": 19}

PORT_X = {j: BP.PORT_K[j] * BP.PX for j in range(1, 9)}
TRUNK_X = {i: BP.TRUNK_K[i] * BP.PX for i in range(1, 5)}
X_X = {1: -55.0, 2: -41.0, 3: 41.0, 4: 55.0}
SOUTH = ["E1B", "E1A", "E2B", "E2A", "AUX1", "I1", "I2", "I3", "I4", "AUX2", "E3A", "E3B", "E4A", "E4B"]
SOUTH_X = {n: -91.0 + 14.0 * k for k, n in enumerate(SOUTH)}

# ---- what each throw is for. A table per switch family; the firmware's and the schematic's come from here.
#      GND: the pin itself is grounded (the best short there is); None: left open (an open standard, or a spare)
ODD = (1, 3, 5, 7)                                      # these ports' partner (j + 1) is to the right


def p_throws(j):
    return {"RF1": "LOAD", "RF2": "T1", "RF3": "SHORT", "RF4": "T2", "RF5": "T3", "RF6": "OPEN", "RF7": "T4",
            "RF8": "OPEN2"}


def e_throws(j):
    t = {"RF1": "LOAD", "RF3": "SHORT", "RF6": "OPEN", "RF8": "R100"}
    if j in ODD:
        t.update({"RF5": "JACK", "RF2": "THRU", "RF7": "R25", "RF4": "OPEN2"})
    else:
        t.update({"RF4": "JACK", "RF7": "THRU", "RF2": "R25", "RF5": "OPEN2"})
    return t


def t_throws(i):
    t = {}
    for ln in BUS["lines"]:
        if ln["trunk"] == i:
            t[ln["t_throw"]] = "P%d" % ln["port"]
    rest = [r for r in SW_RF if r != "RFC" and r not in t]
    assert len(rest) == 1
    t[rest[0]] = "X"
    return t


def x_throws(i):
    if i in (1, 2):                                     # common to the right
        return {"RF1": "LOAD", "RF2": "OPEN2", "RF3": "OPEN", "RF4": "P1", "RF5": "EXPB", "RF6": "SHORT",
                "RF7": "EXPA", "RF8": "R100"}
    return {"RF1": "LOAD", "RF2": "EXPA", "RF3": "SHORT", "RF4": "EXPB", "RF5": "P8", "RF6": "OPEN", "RF7": "OPEN2",
            "RF8": "R100"}


def m_throws(i):
    if i == 1:
        return {"RF1": "METER", "RF2": "OPEN2", "RF3": "AUX", "RF4": "SHORT", "RF5": "JACK", "RF6": "SHORT2",
                "RF7": "LINK", "RF8": "LOAD"}
    return {"RF1": "LOAD", "RF2": "LINK", "RF3": "SHORT2", "RF4": "JACK", "RF5": "SHORT", "RF6": "AUX", "RF7": "OPEN2",
            "RF8": "SOURCE"}


BUS = json.load(open(BP.OUT))
THROWS = {}
for _j in range(1, 9):
    THROWS["P%d" % _j] = p_throws(_j)
    THROWS["E%d" % _j] = e_throws(_j)
for _i in range(1, 5):
    THROWS["T%d" % _i] = t_throws(_i)
    THROWS["X%d" % _i] = x_throws(_i)
for _i in (1, 4):
    THROWS["M%d" % _i] = m_throws(_i)


# ---- placement: ref -> (x, y, rotation), rotation counter-clockwise in degrees as KiCad has it
PLACE = collections.OrderedDict()
for _j in range(1, 9):
    PLACE["E%d" % _j] = (PORT_X[_j], YE, 180)
    PLACE["P%d" % _j] = (PORT_X[_j], YP, 0)
for _i in range(1, 5):
    PLACE["T%d" % _i] = (TRUNK_X[_i], YT, 180)
    PLACE["X%d" % _i] = (X_X[_i], YX, 270 if _i < 3 else 90)
PLACE["M1"] = (TRUNK_X[1], YM, 0)
PLACE["M4"] = (TRUNK_X[4], YM, 0)
ATT_Y = YM - 1.5
PLACE["A1"] = (-3.3, ATT_Y, 0)                          # the link's attenuators: RF1 (pin 5) left, RF2 (pin 14) right
PLACE["A2"] = (3.3, ATT_Y, 0)


METER_Y = YM - 1.3                                      # the meter detector's line, a little south of M1's corner pins
STAR = (33.4, YM - 1.9)                                 # the source's splitter, beside M4 (gen/place.py: reflectometer)
SRC_CAP = (67.2, 43.08)                                 # the synthesizer's blocking capacitor, its outer pad


def rot(p, a):
    x, y = p
    for _ in range((a // 90) % 4):                      # a quarter turn counter-clockwise, y down: (x, y) -> (y, -x)
        x, y = y, -x
    return x, y


def pin(ref, num):
    x, y, a = PLACE[ref]
    dx, dy = rot(SW_PIN[num], a)
    return round(x + dx, 4), round(y + dy, 4)


def rf(ref, name):
    return pin(ref, SW_RF[name])


# ---- lines
Line = collections.namedtuple("Line", "net segs vias what")
LINES = []


def chamfer(pts, c=CH):
    """Cut every right-angled corner of a polyline by c (less where a leg is short)."""
    out = [pts[0]]
    for a, b, d in zip(pts, pts[1:], pts[2:]):
        u = (b[0] - a[0], b[1] - a[1])
        v = (d[0] - b[0], d[1] - b[1])
        lu, lv = math.hypot(*u), math.hypot(*v)
        if abs(u[0] * v[0] + u[1] * v[1]) > 1e-6 or not lu or not lv:       # not a right angle: leave it
            out.append(b)
            continue
        k = min(c, lu * 0.5, lv * 0.5)
        out.append((b[0] - u[0] / lu * k, b[1] - u[1] / lu * k))
        out.append((b[0] + v[0] / lv * k, b[1] + v[1] / lv * k))
    out.append(pts[-1])
    return [(round(x, 4), round(y, 4)) for x, y in out]


def line(net, *segs, what="", c=CH):
    """segs: (layer, [points]), consecutive ones joined by a through via at the shared point."""
    out, vias = [], []
    for k, (layer, pts) in enumerate(segs):
        out.append((layer, chamfer(pts, c)))
        if k:
            assert math.dist(segs[k - 1][1][-1], pts[0]) < 1e-6, (net, segs[k - 1][1][-1], pts[0])
            vias.append(tuple(round(v, 4) for v in pts[0]))
    LINES.append(Line(net, out, vias, what))


def cap_pads(jack):
    """The jack's blocking capacitor: ((x, y) of its centre, the pad on the jack's side, the pad on the switch's)."""
    if jack.startswith("B"):
        x, s = PORT_X[int(jack[1:])], 1
        y = CAP_S
    else:
        x, s = SOUTH_X[jack], -1
        y = H - CAP_S
    return (x, y), (x, y - s * CAP_HALF), (x, y + s * CAP_HALF)


def jack_stub(jack, net):
    """From the launch's pad through its taper to the capacitor. The taper itself is the footprint's or the copper's."""
    (x, y), a, _ = cap_pads(jack)
    e = LG.PAD_LEN + LG.TAPER if jack.startswith("B") else H - LG.PAD_LEN - LG.TAPER
    line(net, (F, [(x, e), a]), what="jack")


def build():
    ty = {n: Y_TRACK0 + BP.PY * n for n in range(BUS["tracks"])}
    # the bus
    for ln in BUS["lines"]:
        i, j = ln["trunk"], ln["port"]
        xr, xd, y = ln["riser"] * BP.PX, ln["drop"] * BP.PX, ty[ln["track"]]
        a, d = rf("T%d" % i, ln["t_throw"]), rf("P%d" % j, ln["p_throw"])
        if ln["t_throw"] in ("RF1", "RF8"):             # the corner pins, on the south side: down, out and up
            up = [a, (a[0], a[1] + 0.95), (xr, a[1] + 0.95), (xr, y)]
        else:
            up = [a, (xr, a[1]), (xr, y)]
        dn = [(xd, y), (xd, d[1]), d]
        line("T%d_P%d" % (i, j), (F, up), (B, [(xr, y), (xd, y)]), (F, dn), what="bus")
    # ports 1 and 8, by way of the extras switches
    for i, j, thr in ((1, 1, "RF4"), (2, 1, "RF4"), (3, 8, "RF5"), (4, 8, "RF5")):
        a = rf("X%d" % i, thr)
        d = rf("P%d" % j, {1: "RF2", 2: "RF4", 3: "RF5", 4: "RF7"}[i])
        s = -1 if j == 1 else 1
        xd = PORT_X[j] + s * (4.2 if i in (1, 4) else 2.8)
        yk = 50.2 if i in (2, 3) else 48.0
        line("X%d_P%d" % (i, j), (F, [a, (a[0], yk), (xd, yk), (xd, d[1]), d]), what="extras to port")
    # trunk switch to its extras switch: on the bottom, under the row of trunk switches
    for i in (1, 2, 3, 4):
        s = -1 if i < 3 else 1
        a = rf("T%d" % i, "RF8" if i < 3 else "RF1")
        c = rf("X%d" % i, "RFC")
        if i in (2, 3):
            y1, xv = 55.0, X_X[i] - s * 5.0
            line("T%d_X%d" % (i, i), (F, [a, (a[0], y1)]), (B, [(a[0], y1), (xv, y1)]),
                 (F, [(xv, y1), (xv - s * -0.8, c[1]), c]), what="trunk to extras")
        else:
            y1, xv = 56.3, X_X[i] - s * 5.0
            xa = a[0] + s * 2.2
            yb = YX + 4.2                               # past the inner extras switch, south of its paddle's vias; 1.3 mm from SRC_A, a ground via between
            xq = X_X[2 if i == 1 else 3] - s * 7.2
            line("T%d_X%d" % (i, i), (F, [a, (a[0], a[1] + 0.95), (xa, a[1] + 0.95), (xa, y1)]),
                 (B, [(xa, y1), (xq, y1), (xq + s * (yb - y1), yb), (xv - s * (yb - c[1]), yb), (xv, c[1])]),
                 (F, [(xv, c[1]), c]), what="trunk to extras")
    # commons face to face
    for j in range(1, 9):
        a, b = rf("E%d" % j, "RFC"), rf("P%d" % j, "RFC")
        ym = (a[1] + b[1]) / 2
        line("EP%d" % j, (F, [a, (a[0], ym - 0.25), (b[0], ym + 0.25), b]), what="common")
    for i in (1, 4):
        a, b = rf("T%d" % i, "RFC"), rf("M%d" % i, "RFC")
        ym = (a[1] + b[1]) / 2
        line("TM%d" % i, (F, [a, (a[0], ym - 0.25), (b[0], ym + 0.25), b]), what="common")
    # the board jacks
    for j in range(1, 9):
        jack_stub("B%d" % j, "BJ%d" % j)
        _, _, c = cap_pads("B%d" % j)
        thr = [t for t, w in THROWS["E%d" % j].items() if w == "JACK"][0]
        a = rf("E%d" % j, thr)
        s = 1 if a[0] > PORT_X[j] else -1
        xk = PORT_X[j] + s * 2.9
        line("BP%d" % j, (F, [c, (c[0], 7.9), (xk, 7.9 + 2.9), (xk, a[1]), a]), what="board jack")
        if j in ODD:
            line("THRU%d%d" % (j, j + 1), (F, [rf("E%d" % j, "RF2"), rf("E%d" % (j + 1), "RF7")]), what="thru")
    # the instruments' jacks
    for i in (1, 2, 3, 4):
        n = "I%d" % i
        jack_stub(n, "IJ%d" % i)
        _, _, c = cap_pads(n)
        if i in (2, 3):
            t = rf("T%d" % i, "RFC")
            dx = t[0] - c[0]
            y0 = 66.5
            line("IP%d" % i, (F, [c, (c[0], y0), (t[0], y0 - abs(dx)), t]), what="instrument")
        else:
            a = rf("M%d" % i, "RF5" if i == 1 else "RF4")
            s = 1 if i == 1 else -1
            xk = TRUNK_X[i] + s * 2.9
            dx = xk - c[0]
            line("IP%d" % i, (F, [c, (c[0], 66.6), (xk, 66.6 - abs(dx)), (xk, a[1]), a]), what="instrument")
    # AUX
    for i, n in ((1, "AUX1"), (4, "AUX2")):
        jack_stub(n, "AJ%d" % i)
        _, _, c = cap_pads(n)
        a = rf("M%d" % i, "RF3" if i == 1 else "RF6")
        line("AP%d" % i, (F, [a, (c[0], a[1]), c]), what="aux", c=1.5)
    # expansion: nested, the outer switch's lines leaving above the inner's
    for i, thr, n, yk in ((1, "RF5", "E1B", 58.1), (1, "RF7", "E1A", 59.4), (2, "RF5", "E2B", 60.7), (2, "RF7", "E2A", 62.0),
                          (4, "RF4", "E4B", 58.1), (4, "RF2", "E4A", 59.4), (3, "RF4", "E3B", 60.7), (3, "RF2", "E3A", 62.0)):
        jack_stub(n, "XJ" + n[1:])
        _, _, c = cap_pads(n)
        a = rf("X%d" % i, thr)
        line("XP" + n[1:], (F, [a, (a[0], yk), (c[0], yk), c]), what="expansion")
    # the link: under the lines of instruments 2 and 3
    for i, att, p, s in ((1, "A1", 5, 1), (4, "A2", 14, -1)):
        a = rf("M%d" % i, "RF7" if i == 1 else "RF2")
        b = pin(att, p)
        x1, x2 = a[0] + s * 3.4, b[0] - s * 1.3
        line("LINK%d" % i, (F, [a, (x1, a[1])]), (B, [(x1, a[1]), (x2, a[1])]), (F, [(x2, a[1]), b]), what="link")
    line("LINKM", (F, [pin("A1", 14), pin("A2", 5)]), what="link")
    # the meter's detector: M1's corner throw, straight west through the 12 dB pad
    y = METER_Y
    a = rf("M1", "RF1")
    line("METER", (F, [a, (a[0] - 1.4, a[1]), (a[0] - 1.4 - (y - a[1]), y), (-28.0, y)]), what="meter")
    line("METER_PAD", (F, [(-28.96, y), (-30.52, y)]), what="meter")
    line("METER_IN", (F, [(-31.48, y), (-32.66, y)]), what="meter")
    # the source: M4's other corner throw, the splitter, and up to the reflectometer's detector
    x, y = STAR
    line("SOURCE", (F, [rf("M4", "RF8"), (x - 1.44, y)]), what="source")
    line("SRC_STAR", (F, [(x - 0.48, y), (x + 0.48, y)]), what="source")
    line("SRC_STAR2", (F, [(x, y), (x, y - 0.80)]), what="source")
    line("REFL", (F, [(x, y - 1.76), (x, y - 3.42)]), what="source")
    line("REFL_PAD", (F, [(x, y - 4.38), (x, y - 5.94)]), what="source")
    line("REFL_IN", (F, [(x, y - 6.90), (x, y - 7.96)]), what="source")
    cx, cy = SRC_CAP
    line("SRC_A", (F, [(x + 1.44, y), (36.55, y), (37.2, y + 0.65)]), (B, [(37.2, y + 0.65), (46.7, y + 0.65), (46.7, 49.1), (57.2, 49.1)]),
         (F, [(57.2, 49.1), (cx, 49.1), (cx, cy)]), what="source")


build()
NET_OF = {"SRC_STAR2": "SRC_STAR"}                      # a second line of a net: its net's own name


def length(ln):
    return sum(math.dist(p, q) for _, pts in ln.segs for p, q in zip(pts, pts[1:]))


def by_net():
    out = {}
    for ln in LINES:
        assert ln.net not in out, ln.net
        out[ln.net] = ln
    return out


# ---- routes and their loss
SW_LOSS = {                                             # PE42482 data sheet, typical: 0.1-1, 1-2, 2-4, 4-6 GHz by throw pair
    1e9: {"RF1": 0.8, "RF8": 0.8, "RF2": 0.9, "RF7": 0.9, "RF3": 0.9, "RF6": 0.9, "RF4": 1.1, "RF5": 1.1},
    6e9: {"RF1": 1.1, "RF8": 1.1, "RF2": 1.3, "RF7": 1.3, "RF3": 1.2, "RF6": 1.2, "RF4": 1.4, "RF5": 1.4}}
VIA_LOSS = {1e9: 0.01, 6e9: 0.05}                       # est: a transition's own loss beside its mismatch
CAP_LOSS = {1e9: 0.03, 6e9: 0.12}                       # est: 10 nF 0402
JACK_LOSS = {1e9: 0.03, 6e9: 0.12}                      # est: the end launch and half its mated pair


def route(i, j):
    """The nets and the switches of instrument i to board port j."""
    nets = ["IJ%d" % i, "IP%d" % i]
    sw = []
    if i in (1, 4):
        sw.append(("M%d" % i, "JACK"))
        nets.append("TM%d" % i)
    if (i in (1, 2) and j == 1) or (i in (3, 4) and j == 8):
        sw += [("T%d" % i, "X"), ("X%d" % i, "P%d" % j)]
        nets += ["T%d_X%d" % (i, i), "X%d_P%d" % (i, j)]
    else:
        sw.append(("T%d" % i, "P%d" % j))
        nets.append("T%d_P%d" % (i, j))
    sw += [("P%d" % j, "T%d" % i), ("E%d" % j, "JACK")]
    nets += ["EP%d" % j, "BP%d" % j, "BJ%d" % j]
    return nets, sw


def throw_of(sw, what):
    return [t for t, w in THROWS[sw].items() if w == what][0]


def loss(i, j, f):
    N = by_net()
    nets, sw = route(i, j)
    L = sum(length(N[n]) for n in nets)
    v = sum(len(N[n].vias) for n in nets)
    a = L * stack.LINE_LOSS[f] + sum(SW_LOSS[f][throw_of(s, w)] for s, w in sw)
    return L, v, a + v * VIA_LOSS[f] + 2 * CAP_LOSS[f] + 2 * JACK_LOSS[f]


def svg(path):
    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="%g -12 %g %g" width="%d" height="%d">' % (-W / 2 - 3, W + 6, H + 24, 20 * (W + 6), 20 * (H + 24)),
         '<rect x="%g" y="0" width="%g" height="%g" fill="#12331f"/>' % (-W / 2, W, H)]
    for ref, (x, y, a) in PLACE.items():
        s.append('<rect x="%g" y="%g" width="4" height="4" fill="#555" stroke="#aaa" stroke-width=".1"/>' % (x - 2, y - 2))
        s.append('<text x="%g" y="%g" font-size="1.5" fill="#fff" text-anchor="middle">%s</text>' % (x, y + .5, ref))
    for layer, col in ((B, "#4f8cff"), (F, "#ff6b57")):
        for ln in LINES:
            for l, pts in ln.segs:
                if l == layer:
                    s.append('<polyline points="%s" fill="none" stroke="%s" stroke-width=".32"/>' % (
                        " ".join("%g,%g" % p for p in pts), col))
    for ln in LINES:
        for x, y in ln.vias:
            s.append('<circle cx="%g" cy="%g" r=".225" fill="#ffd54a"/>' % (x, y))
    for j in range(1, 9):
        s.append('<text x="%g" y="-2" font-size="2.4" text-anchor="middle">B%d</text>' % (PORT_X[j], j))
    for n, x in SOUTH_X.items():
        s.append('<text x="%g" y="%g" font-size="2.4" text-anchor="middle">%s</text>' % (x, H + 4, n))
    s.append("</svg>")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write("\n".join(s))


def main():
    svg(os.path.join(ROOT, "build", "rfplan.svg"))
    print("route   line mm  vias   loss at 1 GHz   at 6 GHz (typical, est. for caps and launches)")
    for i in range(1, 5):
        for j in range(1, 9):
            L, v, a1 = loss(i, j, 1e9)
            a6 = loss(i, j, 6e9)[2]
            print("I%d-B%d  %6.1f   %d     %5.2f dB        %5.2f dB" % (i, j, L, v, a1, a6))
    print("lines: %d nets, %.0f mm, %d signal vias" % (len(LINES), sum(length(l) for l in LINES), sum(len(l.vias) for l in LINES)))


if __name__ == "__main__":
    main()
