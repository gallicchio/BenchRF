"""The copper: the RF lines and launches from gen/rfplan.py, the switches' small tracks, the ground's vias, then the router
for everything slow. Called by gen/board.py inside KiCad's Python.

    F.Cu    RF lines that run north-south, parts, ground pour
    In1     ground, whole
    In2     control lines; ground pour where there are none
    In3     the RF side's 3.3 V as a pour; control lines where they must cross
    In4     ground, whole
    B.Cu    RF lines that run east-west, ground pour
"""
import json
import math
import os
import sys

import pcbnew

import board as BD
import circuit as CI
import launch_geom as LG
import place as PL
import rfplan as RP
import router as GR
import routing as RT
import silk
import stack

HERE = os.path.dirname(os.path.abspath(__file__))
F, IN2, BK, IN3 = 0, 1, 2, 3
W, H = RP.W, RP.H
mm = pcbnew.FromMM
RF_CLEAR = stack.LINE_GAP
STRIP = stack.LINE_GAP + 0.2 + stack.LINE_GAP + 0.075        # from a line's edge to a track's middle, with 0.2 mm of ground between them: the pour keeps the gap from both
VIA = (stack.VIA_D, stack.VIA_DRILL)
FENCE = 2.4                                             # mm between a line's ground vias: a tenth of a wave at 6 GHz
FENCE_OFF = stack.LINE_W / 2 + stack.LINE_GAP + stack.VIA_D / 2 + 0.03
SYNTH_BOX = (57.8, 24.5, 97.0, 46.8)                    # the synthesizer's corner has its own 3.3 V on In3
LOGIC_BOX = (-99.0, 1.0, -73.4, 57.0)                   # and the controller's

TEXTS = silk.reserved()                                 # the largest labels' places on the top
COUNT = {}
OPENINGS = []                                           # what In1 has open under the jacks' parts: no via's copper in it


def bump(k, n=1):
    COUNT[k] = COUNT.get(k, 0) + n


def net_of(ln):
    return RP.NET_OF.get(ln.net, ln.net)


# ---- RF
def rf_lines(R):
    for ln in RP.LINES:
        net = net_of(ln)
        for layer, pts in ln.segs:
            L = F if layer == "F.Cu" else BK
            for a, b in zip(pts, pts[1:]):
                R.track(net, L, a, b, stack.LINE_W, stamp=False)
                q = ("seg", a[0], a[1], b[0], b[1], stack.LINE_W / 2)
                R._item(net, q, [L], clear=RF_CLEAR, what="track")
                for k in R.g.shape_cells(q, STRIP):
                    R.g.near[L][k] = 1
        for v in ln.vias:
            R.via(net, *v, size=VIA)
            R._item(net, ("disc", v[0], v[1], VIA[0] / 2), [IN2, IN3], clear=0.2, what="via")


def poly(board, layer, net, pts):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_POLY)
    o = pcbnew.SHAPE_POLY_SET()
    o.NewOutline()
    for x, y in pts:
        o.Append(BD.P(x, y))
    s.SetPolyShape(o)
    s.SetFilled(True)
    s.SetWidth(0)
    s.SetLayer(layer)
    s.SetNet(board.FindNet(net))
    board.Add(s)


def rule_area(board, layers, pts, tracks=True, vias=True, fills=True, name=""):
    """No copper of the ticked kinds inside pts."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    for l in layers:
        ls.AddLayer(board.GetLayerID(l))
    z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(tracks)
    z.SetDoNotAllowVias(vias)
    z.SetDoNotAllowZoneFills(fills)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    if name:
        z.SetZoneName(name)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        o.Append(BD.P(x, y))
    board.Add(z)


def launches(R, board):
    """Each RF jack's taper, its voids, and the ground vias down its pads. The trigger jacks get none: they are slow."""
    hw = LG.VOID_W / 2
    for name, ref in CI.JACK.items():
        north = name[0] == "B"
        x = RP.PORT_X[int(name[1:])] if north else RP.SOUTH_X[name]
        Y = (lambda d: d) if north else (lambda d: H - d)
        net = CI.JACK_NETS[name][0]
        a, b = LG.PAD_LEN - 0.01, LG.PAD_LEN + LG.TAPER
        poly(board, pcbnew.F_Cu, net, [(x - LG.PAD_W / 2, Y(a)), (x + LG.PAD_W / 2, Y(a)), (x + stack.LINE_W / 2, Y(b)),
                                       (x - stack.LINE_W / 2, Y(b))])
        R._item(net, ("seg", x, Y(a - 0.2), x, Y(b + 0.1), stack.LINE_W / 2), [F], clear=RF_CLEAR, what="track")
        for l in LG.VOID_LAYERS:
            y0 = LG.STRIP_TO.get(l, 0)
            rule_area(board, [l], [(x - hw, Y(y0)), (x + hw, Y(y0)), (x + hw, Y(LG.VOID_LEN)), (x - hw, Y(LG.VOID_LEN))], name="launch " + name)
        g0, g1 = LG.PAD_W / 2 + LG.GAP_PAD, stack.LINE_W / 2 + stack.LINE_GAP      # the top pour stands back as in the solve
        rule_area(board, ["F.Cu"], [(x - g0, Y(0)), (x + g0, Y(0)), (x + g0, Y(LG.PAD_LEN)), (x + g1, Y(b)), (x - g1, Y(b)),
                                    (x - g0, Y(LG.PAD_LEN))], tracks=False, vias=True, name="pour back " + name)
        m = 0.2                                         # a track's half width and the grid's step past the void's edge
        y0, y1 = sorted((Y(0), Y(LG.VOID_LEN + m)))
        R.keepout(x - hw - m, y0, x + hw + m, y1, [IN2, IN3], via=True)
        y2, y3 = sorted((Y(LG.PAD_LEN), Y(b + 0.1)))    # no via where the top pour stands back round the taper
        R.keepout(x - g0 - 0.25, y2, x + g0 + 0.25, y3, [], via=True)
        R.keepout(x - hw - m, y0, x + hw + m, y1, [BK], via=False)
        ground_pads(R, [(x + s * LG.PITCH, Y(d)) for s in (-1, 1) for d in LG.GND_VIAS_X])
        for x0, d0, x1, d1 in LG.group(name):
            y0, y1 = sorted((Y(d0), Y(d1)))
            rule_area(board, ["In1.Cu"], [(x + x0, y0), (x + x1, y0), (x + x1, y1), (x + x0, y1)], name="group " + name)
            R.keepout(x + x0 - m, y0 - m, x + x1 + m, y1 + m, [IN2], via=True)
            OPENINGS.append((x + x0, y0, x + x1, y1))
    for ref in ("J41", "J42"):
        jx, jy, _ = PL.P[ref]
        ground_pads(R, [(jx + d, jy + s * LG.PITCH) for s in (-1, 1) for d in LG.GND_VIAS_X])


def ground_pads(R, pts):
    for x, y in pts:
        R.via("GND", x, y)
        bump("launch vias")


# ---- the switches' own small copper
def pad_at(fps, ref, num):
    for p in fps[ref].Pads():
        if p.GetNumber() == str(num):
            return BD.B(p.GetPosition())
    raise KeyError((ref, num))


def near_pads(fps, a, an, b, bn):
    return pad_at(fps, a, an), pad_at(fps, b, bn)


def loc(sw, lx, ly):
    x, y, a = RP.PLACE[sw]
    dx, dy = RP.rot((lx, ly), a)
    return x + dx, y + dy


def switch_copper(R, fps):
    for sw, thr in RP.THROWS.items():
        n = CI.REF[sw][1:]
        u = CI.REF[sw]
        for k in range(1, 5):                           # V1..V4 straight to the array, a via on each, in two rows
            lx = -0.25 + 0.5 * (k - 1)
            net = "%s_V%d" % (sw, k)
            R.polyline(net, F, [loc(sw, lx, 1.9), loc(sw, lx, 3.3)], 0.15)
            R.via(net, *loc(sw, lx, 2.42 if k % 2 else 2.80), size=VIA)
        c1, c2 = "C%s1" % n, "C%s2" % n
        p2 = pad_at(fps, c2, 1)
        R.polyline("3V3_RF", F, [loc(sw, -0.75, 1.9), loc(sw, -0.75, 2.47), p2], 0.2)
        R.via("3V3_RF", *p2, size=VIA)                  # vias in the capacitors' pads: filled and capped on six layers
        p1 = pad_at(fps, c1, 1)
        R.via("3V3_RF", *p1, size=VIA)
        if not (sw[0] == "E" and int(sw[1]) % 2 == 0):
            R.track("3V3_RF", F, p2, p1, 0.3)
        for c in (c1, c2):
            R.via("GND", *pad_at(fps, c, 2), size=VIA)
        a8 = pad_at(fps, "RN" + n, 8)
        R.via("3V3_RF", *loc(sw, 1.30, 4.3), size=VIA)   # in the end pads: farther out they would meet the bus's end lines
        g5, g7 = pad_at(fps, "RN" + n, 5), pad_at(fps, "RN" + n, 7)
        R.track("GND", F, g5, g7, 0.3)
        R.via("GND", *g5, size=VIA)
        # each ground pin into the paddle
        for num in (3, 5, 7, 14, 16, 18, 20, 21, 23, 1):
            lx, ly = RP.SW_PIN[num]
            q = (lx * 0.6, ly) if abs(lx) > 1.6 else (lx, ly * 0.6)
            R.track("GND", F, loc(sw, lx, ly), loc(sw, *q), 0.2)
        for t, w in thr.items():                        # the shorts are pins grounded the same way; the standards' lines
            lx, ly = RP.SW_PIN[RP.SW_RF[t]]
            if w in ("SHORT", "SHORT2"):
                q = (lx * 0.6, ly) if abs(lx) > 1.6 else (lx, ly * 0.6)
                R.track("GND", F, loc(sw, lx, ly), loc(sw, *q), 0.3)
            elif w in ("LOAD", "R100", "R25"):
                r = "R%s%d" % (n, {"LOAD": 1, "R100": 2, "R25": 3}[w])
                a, b = pad_at(fps, u, RP.SW_RF[t]), pad_at(fps, r, 1)
                net = "%s_%s" % (sw, w)
                R.track(net, F, a, b, 0.3, stamp=False)
                R._item(net, ("seg", a[0], a[1], b[0], b[1], 0.15), [F], clear=RF_CLEAR - 0.03, what="track")
                g = pad_at(fps, r, 2)
                R.via("GND", *g, size=VIA)              # the resistor's far end straight to the planes
    # the attenuators' ground pins into their paddles
    for a in ("A1", "A2"):
        x, y, _ = RP.PLACE[a]
        for num in (1, 4, 6, 7, 8, 9, 10, 11, 12, 13, 15, 19, 20, 21, 22, 23, 24):
            lx, ly = RP.SW_PIN[num]
            q = (lx * 0.6, ly) if abs(lx) > 1.6 else (lx, ly * 0.6)
            R.track("GND", F, (x + lx, y + ly), (x + q[0], y + q[1]), 0.2)


def register_copper(R, fps, c):
    """Each shift register's pins out to vias in two staggered rows, so that its lines leave on the inner layers."""
    for ref, _, _ in CI.PINS.CHAIN:
        x0, y0, a = PL.P[ref]
        for num in list(range(2, 8)) + list(range(10, 16)):
            net = c.parts[ref].net[str(num)]
            if net in ("GND", "3V3_RF"):
                continue
            s = -1 if num < 8 else 1
            ly = -1.25 + 0.5 * (num - 2) if num < 8 else 1.25 - 0.5 * (num - 10)
            r = 1.98 if num % 2 else 2.40
            pts = [(s * 1.3, ly), (s * r, ly)]
            if ref in ("U80", "U82") and abs(ly) > 1.2:     # an RF line on the bottom passes just beyond the end pins
                r = 2.40 if num % 2 == 0 else 2.82
                pts = [(s * 1.3, ly), (s * (r - 0.2), ly), (s * r, math.copysign(1.05, ly))]
            pts = [(x0 + u, y0 + v) for u, v in (RP.rot(q, a) for q in pts)]
            R.polyline(net, F, pts, 0.15)
            R.via(net, *pts[-1], size=SMALL if ref in ("U80", "U82") else VIA)
        if int(ref[1:]) >= 79:                          # Q7S, at the end; between the port columns an RF line is too near
            p, q = RP.rot((0.25, 1.8), a), RP.rot((0.25, 2.55), a)
            net = c.parts[ref].net["9"]
            R.track(net, F, (x0 + p[0], y0 + p[1]), (x0 + q[0], y0 + q[1]), 0.15)
            R.via(net, x0 + q[0], y0 + q[1], size=VIA)


def tap_copper(R, fps, c):
    """The jacks' DC dividers and the source's enable: vias in their pads (filled and capped), a way to the inner layers that
    nothing can close."""
    for name, ref in CI.JACK.items():
        if name[0] in "BI":
            n = "8" + ref[1:].zfill(2)
            for r, num in (("R%s2" % n, 1), ("R%s3" % n, 2), ("C%s1" % n, 1), ("C%s1" % n, 2)):
                R.via(c.parts[r].net[str(num)], *pad_at(fps, r, num), size=VIA)
            # The divider's first pad to the capacitor's, straight across: 0.4 mm. Left to the router it went 1.5 mm round by the launch's pad,
            # a stub that resonates a little above 8 GHz (sim/field/NOTES.md)
            a, xj = pad_at(fps, "R%s1" % n, 1), (RP.PORT_X[int(name[1:])] if name[0] == "B" else RP.SOUTH_X[name])
            R.track(c.parts["R%s1" % n].net["1"], F, *((xj + math.copysign(d, a[0] - xj), a[1]) for d in (0.6, 0.2)), 0.15)
            if name in CI.BLEED:                        # 10 k from the line to ground, laid as sim/field solved it: In1 open under its first pad,
                r, px = "R%s4" % n, RP.PORT_X[int(name[1:])]            # nothing on In2 there, the ground via in the outer half of the other pad
                e, (x0, y0, x1, y1) = LG.bleed(int(name[1:]))
                rule_area(R.board, ["In1.Cu"], [(px + x0, y0), (px + x1, y0), (px + x1, y1), (px + x0, y1)], name="bleed " + name)
                R.keepout(px + x0 - 0.2, y0 - 0.2, px + x1 + 0.2, y1 + 0.2, [IN2], via=True)
                k0, k1 = sorted((px + e * 2.2, px + e * 4.6))
                R.keepout(k0, 10.4, k1, 12.2, [F], via=False)
                g = pad_at(fps, r, 2)
                R.via("GND", g[0] + e * 0.1, g[1], size=VIA)
                SOLID.add(r)
    R.via(c.parts["R675"].net["2"], *pad_at(fps, "R675", 2), size=VIA)
    for k in range(1, len(CI.LED_ORDER) + 1):           # the LEDs stand between a jack and the edge: the same
        for ref, num in (("D1%02d" % k, 1), ("D1%02d" % k, 2), ("D1%02d" % k, 3), ("C10%02d" % k, 2)):
            net = c.parts[ref].net.get(str(num))
            if net:
                R.via(net, *pad_at(fps, ref, num), size=VIA)


def slow_chip_copper(R, fps, c):
    """The ADCs' and the attenuators' control pins out to vias, and the attenuators' supplies to their capacitors."""
    for ref in ["U91", "U92"] + list(CI.BUFFERS):       # TSSOP-16 and -14
        x0, y0, a = PL.P[ref]
        half = len(c.parts[ref].type.pins) // 2
        for num in range(1, 2 * half + 1):
            net = c.parts[ref].net[str(num)]
            if net in ("GND", "3V3_RF"):
                continue
            s = -1 if num <= half else 1
            top = -0.325 * (half - 1)
            ly = top + 0.65 * (num - 1) if num <= half else -top - 0.65 * (num - half - 1)
            if ref in CI.BUFFERS and num in (2, 6, 9, 13):          # IN- on OUT, the pin beside it: no way of its own
                p, q = RP.rot((s * 2.9, ly), a), RP.rot((s * 2.9, ly + (-0.65 if num in (2, 13) else 0.65)), a)
                R.track(net, F, (x0 + p[0], y0 + p[1]), (x0 + q[0], y0 + q[1]), 0.15)
                continue
            p, q = RP.rot((s * 2.9, ly), a), RP.rot((s * 3.98, ly), a)
            if ref in CI.BUFFERS:                       # in the pad (filled and capped): an RF line passes just beyond the pins
                R.via(net, x0 + p[0], y0 + p[1], size=VIA)
                continue
            R.track(net, F, (x0 + p[0], y0 + p[1]), (x0 + q[0], y0 + q[1]), 0.15)
            R.via(net, x0 + q[0], y0 + q[1], size=VIA)
    for a, ref, r0, r1 in (("A1", "U61", 2.65, 3.15), ("A2", "U62", 2.45, 2.85)):
        x, y, _ = RP.PLACE[a]
        for num in (16, 17, 18):
            lx, ly = RP.SW_PIN[num]
            r = r1 if num == 17 else r0
            net = c.parts[ref].net[str(num)]
            R.track(net, F, (x + lx, y + ly), (x + r, y + ly), 0.15)
            R.via(net, x + r, y + ly, size=VIA)
        v, ps = (x + RP.SW_PIN[2][0], y + RP.SW_PIN[2][1]), (x + RP.SW_PIN[3][0], y + RP.SW_PIN[3][1])
        cap = pad_at(fps, "C%s2" % ref[1:], 1)
        xl = x - 2.5
        R.polyline("3V3_RF", F, [ps, (xl, ps[1]), (xl, v[1]), cap] if a == "A2" else [ps, (xl, ps[1]), (xl, v[1])], 0.2)
        R.track("3V3_RF", F, v, cap if a == "A1" else (xl, v[1]), 0.2)
        for k in (1, 2):
            n = "C%s%d" % (ref[1:], k)
            R.via("3V3_RF", *pad_at(fps, n, 1), size=VIA)
            R.via("GND", *pad_at(fps, n, 2), size=VIA)


SUPPLY_PINS = [("U65", 6, "C651"), ("U65", 10, "C652"), ("U65", 16, "C653"), ("U65", 17, "C654"), ("U65", 28, "C655"),
               ("U65", 32, "C656"), ("U64", 7, "C645"), ("U63", 7, "C635")]


# RF to ground through one part, outside the standards (which have theirs): the detectors' pads and cold inputs, the source's load
SHUNTS = ["R631", "R633", "R641", "R643", "C632", "C642", "R659"]
STRAIGHT = [("U65", 7, "C661", 1), ("U65", 19, "C658", 1), ("U65", 20, "C663", 1), ("U65", 22, "R653", 1), ("U65", 23, "C659", 1),
            ("U65", 24, "C660", 1), ("U65", 29, "C665", 2), ("U65", 26, "R675", 2), ("U65", 25, "R676", 2)]
WAY = {("U65", 24): [(71.0, 36.25), (71.0, 35.3)], ("U65", 25): [(69.75, 35.0), (70.5, 34.6)]}   # round a neighbour's pad


# ground vias in the paddles of the chips whose footprints have none (filled and capped)
PADDLE_VIAS = {"U65": [(dx, dy) for dx in (-1.0, 0.0, 1.0) for dy in (-1.0, 0.0, 1.0)],
               "U63": [(0.0, 0.1), (0.0, 0.8)], "U64": [(-0.75, 0.0), (0.0, 0.0), (0.75, 0.0)]}
for _r, _, _ in CI.PINS.CHAIN:
    PADDLE_VIAS[_r] = [(-0.5, 0.0), (0.5, 0.0)] if PL.P[_r][2] % 180 else [(0.0, -0.4), (0.0, 0.4)]


def supply_copper(R, fps, c):
    """The analogue chips' supply pins straight to their capacitors, before anything else takes the room."""
    def leave(u, num, net, to, w):
        """Straight out past the pin's end, then to the part: a slanted track would close on the next pin."""
        x, y = pad_at(fps, u, num)
        cx, cy, _ = PL.P[u]
        d = 0.62
        q = (x + math.copysign(d, x - cx), y) if abs(x - cx) > abs(y - cy) else (x, y + math.copysign(d, y - cy))
        if u != "U65":                                  # the detectors' supply pins are in the middle of a side of four
            q = (x + math.copysign(d, x - cx), y) if PL.P[u][2] % 180 == 0 else (x, y + math.copysign(d, y - cy))
        R.polyline(net, F, [(x, y)] + WAY.get((u, num), [q]) + [to], w)
    for u, cs in PADDLE_VIAS.items():
        for dx, dy in cs:
            R.via("GND", PL.P[u][0] + dx, PL.P[u][1] + dy, size=VIA)
    for u, num, cap in SUPPLY_PINS:
        net = c.parts[u].net[str(num)]
        leave(u, num, net, pad_at(fps, cap, 1), 0.2)
        x, y = pad_at(fps, cap, 1)
        R.via(net, x, y - (0.13 if cap == "C645" else 0.0), size=VIA)      # in the pads: filled and capped
        g = pad_at(fps, cap, 2)
        if R.clear_of(*g, VIA[0] / 2, "GND"):           # else a line of the bus is under the pad: the fan-out finds a place
            R.via("GND", *g, size=VIA)
    for r in SHUNTS:                                    # in the ground pad itself: a third of a millimetre more is 0.2 nH, 7 ohm at 6 GHz
        g = pad_at(fps, r, 2)
        near = sorted(((0.05 * i, 0.05 * j) for i in range(-4, 5) for j in range(-4, 5)), key=lambda q: math.hypot(*q))
        for size, (dx, dy) in ((s, q) for s in (VIA, SMALL) for q in near if math.hypot(*q) < 0.21):      # off its middle where a line runs under it
            if R.clear_of(g[0] + dx, g[1] + dy, size[0] / 2 + 0.01, "GND"):
                R.via("GND", g[0] + dx, g[1] + dy, size=size)
                break
        else:
            print("   %s: no room for a ground via in its pad" % r)
    for u, num, r, k in STRAIGHT:
        leave(u, num, c.parts[u].net[str(num)], pad_at(fps, r, k), 0.15)
    for num in ("18", "21", "27", "31"):                # the synthesizer's ground pins: its data sheet wants more than the paddle's way
        x, y = pad_at(fps, "U65", num)
        cx, cy = PL.P["U65"][:2]
        for d in (0.55, 0.65, 0.75, 0.85, 1.0, 1.15, 1.3):
            q = (x + math.copysign(d, x - cx), y) if abs(x - cx) > abs(y - cy) else (x, y + math.copysign(d, y - cy))
            if R.clear_of(*q, SMALL[0] / 2 + 0.03, "GND"):
                R.track("GND", F, (x, y), q, 0.2)
                R.via("GND", *q, size=SMALL)
                break
        else:
            print("   U65 pin %s: no room for its own ground via" % num)
    a, b = pad_at(fps, "U65", 14), pad_at(fps, "U65", 16)
    R.polyline("3V3_S", F, [a, (a[0], a[1] + 0.35), (b[0], b[1] + 0.35), b], 0.2)


# ---- ground vias
class lifted:
    """The ground net's own copper out of the router's grid while a batch of its vias is tried."""
    def __init__(self, R):
        self.R = R

    def __enter__(self):
        self.R.lift("GND")

    def __exit__(self, *a):
        self.R.drop("GND")


def try_via(R, x, y, what="stitch", block=False):
    """A ground via at (x, y) if every layer has room for it. Only inside lifted(R). block: between the title block's lines too."""
    if not (-W / 2 + 0.7 < x < W / 2 - 0.7 and 0.7 < y < H - 0.7):
        return False
    k = R.g.k(x, y)
    if any(a - 0.25 < x < c + 0.25 and b - 0.25 < y < d + 0.25 for a, b, c, d in (TEXTS[len(silk.BLOCK):] if block else TEXTS)) or not silk.between_lines(x, y):
        return False
    if any(R.g.keep[L][k] for L in range(GR.NL)):
        return False
    if any(math.hypot(max(a - x, 0, x - c), max(b - y, 0, y - d)) < VIA[0] / 2 + 0.02 for a, b, c, d in OPENINGS):
        return False
    b = LOGIC_BOX                                       # the controller's copper has shapes that only the grid knows
    if b[0] < x < b[2] and b[1] < y < b[3] and (R.g.novia[k] or any(R.g.g[(L, "via")][k] for L in range(GR.NL))):
        return False
    if not R.clear_of(x, y, VIA[0] / 2, "GND") or not hole_room(R, x, y):
        return False
    R.via("GND", x, y, size=VIA)
    R.g.sub(R.items[-1].stamp)                          # lifted like the rest
    bump(what)
    return True


def hole_room(R, x, y):
    """0.25 mm between drills, and no via in or against a ground pad of a part (solder would run off into it)."""
    for i in (int((x - 0.6) // 2), int((x + 0.6) // 2)):
        for j in (int((y - 0.6) // 2), int((y + 0.6) // 2)):
            for it in R.tiles.get((i, j), ()):
                s = it.shape
                if it.net != "GND" and it.what != "npth":
                    continue
                if it.what == "via" and math.hypot(x - s[1], y - s[2]) < 0.27 + VIA[1]:
                    return False
                if it.what not in ("via", "track") and s[0] == "rect":
                    ca, sa = math.cos(math.radians(s[5])), math.sin(math.radians(s[5]))
                    ux, uy = (x - s[1]) * ca + (y - s[2]) * sa, -(x - s[1]) * sa + (y - s[2]) * ca
                    if math.hypot(max(0.0, abs(ux) - s[3]), max(0.0, abs(uy) - s[4])) < VIA[0] / 2 + 0.05:
                        return False
                if it.what not in ("via", "track") and s[0] != "rect" and math.hypot(x - s[1], y - s[2]) < s[3 if s[0] == "disc" else 5] + VIA[0] / 2 + 0.2:
                    return False
    return True


def via_rings(R):
    """Ground vias round every RF via that is not on the bus's grid: up to four, spread round it, as near as the line lets them."""
    for ln in RP.LINES:
        for vx, vy in ln.vias:
            got = [(it.shape[1], it.shape[2]) for it in R.items if it.net == "GND" and it.plane and it.shape
                   and math.hypot(it.shape[1] - vx, it.shape[2] - vy) < 1.15]
            for r in (0.8, 0.9, 1.0, 1.1):
                for k in range(16):
                    if len(got) >= 4:
                        break
                    a = math.radians(45 + 22.5 * k)
                    x, y = vx + r * math.cos(a), vy + r * math.sin(a)
                    if all(math.hypot(x - p, y - q) > 0.75 for p, q in got) and try_via(R, x, y, what="ring"):
                        got.append((x, y))


def bus_vias(R):
    """In the bus every ground via stands in the middle of a cell of the grid the lines run on (0.7 mm from a line on the
    top, 0.65 mm from one on the bottom): at all four corners round a signal via, else on every other cell along a line."""
    import busplan as BP
    n = RP.BUS["tracks"]
    sig = {(round(v[0], 2), round(v[1], 2)) for ln in RP.LINES for v in ln.vias}
    done = set()

    def cell(i, j):
        if (i, j) not in done:
            done.add((i, j))
            try_via(R, (i + 0.5) * BP.PX, RP.Y_TRACK0 + (j + 0.5) * BP.PY, what="bus")
    for x, y in sorted(sig):
        i, j = round(x / BP.PX), round((y - RP.Y_TRACK0) / BP.PY)
        if -1 <= j <= n and abs(x - i * BP.PX) < 0.01:
            for a in (i - 1, i):
                for b in (j - 1, j):
                    cell(a, b)
    for ln in RP.LINES:
        if ln.what != "bus":
            continue
        for layer, pts in ln.segs:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if layer == "B.Cu" and abs(y1 - y0) < 1e-6:
                    j = round((y0 - RP.Y_TRACK0) / BP.PY)
                    for i in range(math.floor(min(x0, x1) / BP.PX), math.ceil(max(x0, x1) / BP.PX)):
                        for b in (j - 1, j):
                            if (i + b) % 2 == 0:
                                cell(i, b)
                elif layer == "F.Cu" and abs(x1 - x0) < 1e-6 and abs(y1 - y0) > 1.3:
                    i = round(x0 / BP.PX)
                    for j in range(math.floor((min(y0, y1) - RP.Y_TRACK0) / BP.PY), math.ceil((max(y0, y1) - RP.Y_TRACK0) / BP.PY)):
                        for a in (i - 1, i):
                            if (a + j) % 2 == 0 and -1 <= j <= n:
                                cell(a, j)


def fences(R):
    """Ground vias down both sides of every other line, FENCE apart, wherever one fits."""
    placed = []

    def near(x, y, d=FENCE * 0.6):
        return any(abs(a - x) < d and abs(b - y) < d and math.hypot(a - x, b - y) < d for a, b in placed)
    for ln in RP.LINES:
        for layer, pts in ln.segs:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                L = math.hypot(x1 - x0, y1 - y0)
                if L < 0.8:
                    continue
                ux, uy = (x1 - x0) / L, (y1 - y0) / L
                m = max(1, round(L / FENCE))
                for s in (-1, 1):
                    for k in range(m):
                        t = L * (k + 0.5) / m
                        for dt, off in ((0, 0), (0.3, 0), (-0.3, 0), (0, 0.2), (0.6, 0), (-0.6, 0), (0, 0.4)):
                            u, o = t + dt, FENCE_OFF + off
                            x, y = x0 + ux * u - uy * s * o, y0 + uy * u + ux * s * o
                            if near(x, y):
                                break
                            if try_via(R, x, y, what="fence"):
                                placed.append((x, y))
                                break


def in_the_way(R, L, x, y):
    """Whether another net's copper keeps the ground off (x, y) on layer L."""
    for it in R.tiles.get((int(x // 2), int(y // 2)), ()):
        if it.net == "GND" or L not in it.cells:
            continue
        s = it.shape
        if s[0] == "disc":
            d = math.hypot(x - s[1], y - s[2]) - s[3]
        elif s[0] == "seg":
            dx, dy = s[3] - s[1], s[4] - s[2]
            t = min(1.0, max(0.0, ((x - s[1]) * dx + (y - s[2]) * dy) / max(dx * dx + dy * dy, 1e-12)))
            d = math.hypot(x - s[1] - t * dx, y - s[2] - t * dy) - s[5]
        else:
            ca, sa = math.cos(math.radians(s[5])), math.sin(math.radians(s[5]))
            ux, uy = (x - s[1]) * ca + (y - s[2]) * sa, -(x - s[1]) * sa + (y - s[2]) * ca
            d = math.hypot(max(0.0, abs(ux) - s[3]), max(0.0, abs(uy) - s[4]))
        if d < it.clear - 0.02:
            return True
    return False


CORNERS = ("T4_P5",)                                    # lines whose corner stands among a switch's control tracks


def corners(R, room=0.85):
    """No signal's via within `room` of the short diagonals of these lines: two, one on each side, took 14 % of the plane that the line's field stands on."""
    for ln in RP.LINES:
        if ln.net not in CORNERS:
            continue
        for _, pts in ln.segs:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                L = math.hypot(x1 - x0, y1 - y0)
                if L > 1.2 or abs(x1 - x0) < 0.1 or abs(y1 - y0) < 0.1:
                    continue
                for n in range(9):
                    for k in R.g._disc(x0 + (x1 - x0) * n / 8, y0 + (y1 - y0) * n / 8, room):
                        R.g.novia[k] = 1


def sides(R, limit):
    """The ground beside an RF line hangs on vias of its own: from every place along a line, on each side, one within `limit` that the copper there leads to.
    A via across the line does nothing for it. A strip between two lines with 19 mm between its vias rang at 4.1 GHz (half a wave), took 12 % of the
    power and coupled the lines at -22 dB; with vias each 4 mm nothing was left of it (sim/field/NOTES.md). 8 mm between two vias is half a wave at 9.7 GHz."""
    G = {}
    for it in R.items:
        if it.net == "GND" and it.plane and it.shape:
            G.setdefault((int(it.shape[1] // 4), int(it.shape[2] // 4)), []).append((it.shape[1], it.shape[2]))
    seen = lambda L, ax, ay, bx, by: not any(                                                                # noqa: E731
        in_the_way(R, L, ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for n in (max(1, int(math.hypot(bx - ax, by - ay) / 0.15)),) for k in range(n))
    bare, off = 0, stack.LINE_W / 2 + stack.LINE_GAP + 0.08
    for ln in RP.LINES:
        for layer, pts in ln.segs:
            L = F if layer == "F.Cu" else BK
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                D = math.hypot(x1 - x0, y1 - y0)
                if D < 0.3:
                    continue
                ux, uy, m = (x1 - x0) / D, (y1 - y0) / D, max(1, round(D))
                for s in (-1, 1):
                    at = lambda t, o: (x0 + ux * t - uy * s * o, y0 + uy * t + ux * s * o)                   # noqa: E731,B023
                    for k in range(m):
                        t = D * (k + 0.5) / m
                        px, py = at(t, off)
                        if in_the_way(R, L, px, py):
                            continue                    # no ground here: a neighbour's line or a pad
                        i, j = int(px // 4), int(py // 4)
                        near = sorted((math.hypot(a - px, b - py), a, b) for u in (i - 1, i, i + 1) for v in (j - 1, j, j + 1) for a, b in G.get((u, v), ()))
                        if any(d <= limit and seen(L, px, py, a, b) for d, a, b in near):
                            continue
                        for dt, o in sorted(((dt, o) for dt in (0, 0.3, -0.3, 0.6, -0.6, 1, -1, 1.5, -1.5, 2, -2, 2.5, -2.5) for o in (0, 0.06, 0.12, 0.2, 0.3, 0.45, 0.6, 0.8, 1.1)),
                                            key=lambda q: abs(q[0]) + 2 * q[1]):
                            x, y = at(t + dt, FENCE_OFF + o)
                            if math.hypot(x - px, y - py) <= limit and seen(L, px, py, x, y) and try_via(R, x, y, what="sides"):
                                G.setdefault((int(x // 4), int(y // 4)), []).append((x, y))
                                break
                        else:
                            bare += 1
    print("beside the lines: %d mm with no ground via of their own within %.1f mm" % (bare, limit), flush=True)


def sparse(R, limit=3.2):
    """No place on an RF line further than `limit` from its second nearest ground via (an eighth of a wave at 6 GHz is 3.5)."""
    G = [(it.shape[1], it.shape[2]) for it in R.items if it.net == "GND" and it.plane and it.shape]
    for ln in RP.LINES:
        for _, pts in ln.segs:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                n = max(1, round(math.hypot(x1 - x0, y1 - y0) / 0.5))
                for k in range(n + 1):
                    px, py = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
                    if sum(math.hypot(a - px, b - py) < limit for a, b in G) >= 2:
                        continue
                    for r, a in ((r, a) for r in (0.8, 1.0, 1.25, 1.5, 1.75, 2.0, 2.3, 2.6, 2.9, 3.1) for a in range(0, 360, 15)):
                        x, y = px + r * math.cos(math.radians(a)), py + r * math.sin(math.radians(a))
                        if all(math.hypot(x - a, y - b) > 1.0 for a, b in G) and try_via(R, x, y, what="sparse"):
                            G.append((x, y))
                            if sum(math.hypot(a - px, b - py) < limit for a, b in G) >= 2:
                                break


def stitch(R, step=4.0, apart=3.2):
    """The rest of the ground: a via wherever none is within `apart`, so that no plane pair or pour is left loose."""
    cell = {}
    for it in R.items:
        if it.net == "GND" and it.plane:
            x, y = R.g.pos(next(iter(next(iter(it.cells.values())))))
            cell.setdefault((int(x // 4), int(y // 4)), []).append((x, y))
    y = 2.5
    while y < H:
        x = -W / 2 + 2.5
        while x < W / 2:
            for dx, dy in ((0, 0), (0.8, 0), (-0.8, 0), (0, 0.8), (0, -0.8), (1.6, 0), (0, 1.6), (-1.6, 0), (0, -1.6)):
                a, b = x + dx, y + dy
                i, j = int(a // 4), int(b // 4)
                if any(math.hypot(a - p, b - q) < apart for u in (i - 1, i, i + 1) for v in (j - 1, j, j + 1)
                       for p, q in cell.get((u, v), ())):
                    continue
                if try_via(R, a, b, what="stitch"):
                    cell.setdefault((i, j), []).append((a, b))
                    break
            x += step
        y += step


# ---- the controller: Raspberry Pi's core regulator, as GPiBridge built it
def controller(R, fps, board):
    d = json.load(open(os.path.join(HERE, "rpi_minimal", "regulator.json")))
    c = CI.build()
    ux, uy, _ = PL.P["U1"]
    names = {}
    u1 = c.parts["U1"]
    for f in d["footprints"]:
        if f["ref"] == "U1":
            for num, theirs in f["pads"].items():
                if u1.net.get(num):
                    names[theirs] = u1.net[num]

    def T(p):                                           # their frame to ours: U1 stands turned half round
        return round(ux - p[0], 4), round(uy - p[1], 4)
    for ref in ("C11", "C12", "C13", "L1", "R11"):
        for pad in fps[ref].Pads():
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    for z in d["zones"]:
        for lname in z["layers"]:
            R.zone(names[z["net"]], pcbnew.F_Cu if lname == "F.Cu" else pcbnew.B_Cu, [T(p) for p in z["outline"]],
                   priority=z["priority"] + 10, clearance=z["clearance"], min_width=z["min_width"],
                   connect="solid" if z["pad_connection"] == 2 else "thermal")
    for t in d["tracks"]:
        R.track(names[t["net"]], F if t["layer"] == "F.Cu" else BK, T(t["start"]), T(t["end"]), t["width"])
    for v in d["vias"]:
        R.via(names[v["net"]], *T(v["at"]), size=(v["diameter"], v["drill"]))
    # Raspberry Pi's figure 27 (RP2350 data sheet, 6.3.8.1): no ground on the second layer under the switching node, its inductor and
    # the output capacitor. Read off the figure, from pin 48's centre at (2.0, -3.44) in their frame
    rule_area(board, ["In1.Cu"], [T((2.0 + dx, -3.4375 + dy)) for dx, dy in (
        (-0.84, 0.235), (0.326, 0.235), (0.326, -1.795), (1.22, -2.68), (1.22, -4.62), (-1.22, -4.62), (-1.22, -2.61), (-1.52, -2.61),
        (-1.8, -2.49), (-1.92, -2.21), (-1.92, -1.55), (-1.8, -1.27), (-1.52, -1.15), (-0.84, -1.15))], tracks=False, vias=False, fills=True,
        name="no ground under VREG_LX")
    for num, pts in (("52", [(0.4, -3.438), (0.4, -4.0), (-1.1, -5.5), (-1.1, -6.92)]),
                     ("51", [(0.8, -3.438), (0.775, -3.463), (0.775, -4.101), (-0.1, -4.976), (-0.1, -6.92)])):
        R.polyline(u1.net[num], F, [T(p) for p in pts], 0.15)
    rings(R, u1, ux, uy, T)
    escape(R, u1, ux, uy)


# the controller's pins, upright: number -> (x, y) of the pad's centre (3.45 mm out, 0.4 mm apart)
QFN60 = {}
for _k in range(15):
    QFN60[1 + _k] = (-3.45, -2.8 + 0.4 * _k)
    QFN60[16 + _k] = (-2.8 + 0.4 * _k, 3.45)
    QFN60[31 + _k] = (3.45, 2.8 - 0.4 * _k)
    QFN60[46 + _k] = (2.8 - 0.4 * _k, -3.45)
SMALL = (0.35, 0.2)


def rings(R, u1, cx, cy, T):
    """GPiBridge's two copper rings under the chip, round its ground pad: 1.1 V inside (to 2.2 mm from the centre), 3.3 V
    outside it (to 2.8). The 1.1 V stubs cut the outer ring into three arcs; each has its own way to the 3.3 V pour."""
    pt = {n: (cx - x, cy - y) for n, (x, y) in QFN60.items()}

    def sq(r):
        return [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    R.zone("1V1", pcbnew.F_Cu, sq(2.2), priority=13, clearance=0.15, min_width=0.2, connect="solid", item=False)
    R.zone("3V3_D", pcbnew.F_Cu, sq(2.8), priority=11, clearance=0.15, min_width=0.15, connect="solid", item=False)

    def rect_(net, x0, y0, x1, y1):
        R._poly_item(net, F, [(cx + x0, cy + y0), (cx + x1, cy + y0), (cx + x1, cy + y1), (cx + x0, cy + y1)])
    a, b = 1.85, 2.2
    for q in ((-b, -b, b, -a), (-b, a, b, b), (-b, -b, -a, b), (a, -b, b, b)):
        rect_("1V1", *q)
    a, b, h = 2.35, 2.8, 0.25                           # h: half the cut a 0.2 mm stub makes, with its clearance
    c6, c23, c39 = pt[6][1] - cy, pt[23][0] - cx, pt[39][1] - cy
    for q in ((c23 + h, -b, b, -a), (a, -b, b, c6 - h), (a, c6 + h, b, b), (-b, a, b, b), (-b, c39 + h, -a, b),
              (-b, -b, -a, c39 - h), (-b, -b, c23 - h, -a)):
        rect_("3V3_D", *q)
    for sx, sy in ((1, -1), (-1, -1), (1, 1)):
        R.via("3V3_D", cx + 2.5 * sx, cy + 2.5 * sy, size=VIA)
    for p in ((0.488, -2.15), (-2.15, -0.8)):
        R.via("1V1", *T(p), size=(0.6, 0.25))

    def inward(n, r):
        x, y = pt[n]
        if abs(x - cx) > abs(y - cy):
            return cx + math.copysign(r, x - cx), y
        return x, cy + math.copysign(r, y - cy)
    for n in (1, 11, 20, 30, 38, 44, 45):
        R.track("3V3_D", F, pt[n], inward(n, 2.575), 0.2)
    for n in (6, 23, 39):
        R.track("1V1", F, pt[n], inward(n, 2.025), 0.2)


def escape(R, u1, cx, cy):
    """The signal pins straight out to small vias in two rows, 0.4 mm apart, so that every line leaves on an inner layer."""
    for n, (x, y) in QFN60.items():
        net = u1.net.get(str(n))
        if not net or net in ("GND", "3V3_D", "1V1", "XIN", "XOUT") or 46 <= n or n in (40, 41):
            continue
        r = 4.18 if n % 2 else 4.58
        q = (math.copysign(r, x), y) if abs(x) > 3.4 else (x, math.copysign(r, y))
        a, b = (cx - x, cy - y), (cx - q[0], cy - q[1])
        R.track(net, F, a, b, 0.15)
        R.via(net, *b, size=SMALL)
    for r in ("C14", "C15", "C16"):                     # the 1.1 V capacitors' own vias, in their pads
        x, y, a = PL.P[r]
        dx, dy = RP.rot((-0.48, 0.0), a)
        R.via("1V1", x + dx, y + dy, size=VIA)
    # pins 40 and 41 (the buttons) leave between the capacitors
    for n, ys in ((40, 0.825), (41, 1.875)):
        x, y = QFN60[n]
        p = [(cx - x, cy - y), (cx - 4.1, cy - y), (cx - 4.1, cy + ys), (cx - 6.6, cy + ys)]
        net = u1.net[str(n)]
        R.polyline(net, F, p, 0.15)
        R.via(net, *p[-1], size=SMALL)


# ---- planes and pours
# In3 is ground, not 3.3 V, so far in from the two long edges (mm). A plane of 3.3 V that runs from one jack's launch to the next carries 6 GHz
# between them, and ground vias pass it by. Between two instruments' jacks (south) -47 dB with it, -56 without; between two board ports (north) it
# makes no difference, -50 dB, most of it through the air (sim/field/NOTES.md, item 17). North: C911 has its 3.3 V via at 5.1.
EDGE_GROUND = {"north": 4.7, "south": 6.5}


def supply_planes(R):
    """In3: the RF side's 3.3 V over the whole board but two corners, which have the controller's and the synthesizer's, and the strips under
    the jacks, which are ground. The router does not know of the strips: a 3.3 V via that it set there would be a loose piece to heal()."""
    whole = [(-W / 2 + 0.5, 0.5), (W / 2 - 0.5, 0.5), (W / 2 - 0.5, H - 0.5), (-W / 2 + 0.5, H - 0.5)]
    R.pours = [("3V3_RF", pcbnew.In3_Cu, whole, 1), ("3V3_S", pcbnew.In3_Cu, rect(SYNTH_BOX), 3),
               ("3V3_D", pcbnew.In3_Cu, rect(LOGIC_BOX), 3),
               ("GND", pcbnew.In3_Cu, rect((-60.0, 0.5, 60.0, EDGE_GROUND["north"])), 4),
               ("GND", pcbnew.In3_Cu, rect((-W / 2 + 0.5, H - EDGE_GROUND["south"], W / 2 - 0.5, H - 0.5)), 4)]
    RT.PLANES.clear()
    RT.PLANES["GND"] = None
    RT.PLANES["3V3_S"] = rect(SYNTH_BOX, 0.4)
    RT.PLANES["3V3_D"] = rect(LOGIC_BOX, 0.4)
    RT.PLANES["3V3_RF"] = minus(whole)


def rect(b, inset=0.0):
    x0, y0, x1, y1 = b[0] + inset, b[1] + inset, b[2] - inset, b[3] - inset
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def minus(whole):
    """The outline of the 3V3_RF pour less the two corners (both boxes reach the board's sides)."""
    a, b = LOGIC_BOX, SYNTH_BOX
    x0, y0, x1, y1 = whole[0][0], whole[0][1], whole[2][0], whole[2][1]
    m = 0.4
    return [(a[2] + m, y0), (x1, y0), (x1, b[1] - m), (b[0] - m, b[1] - m), (b[0] - m, b[3] + m), (x1, b[3] + m), (x1, y1),
            (x0, y1), (x0, a[3] + m), (a[2] + m, a[3] + m)]


def synth_grounds(board):
    """The synthesizer's ground pins go to the ground plane by their own vias and not across to its paddle: MAX2871 data sheet,
    pin descriptions (Astra 37). Pin 18 has no room for a via and keeps the paddle's way."""
    cx, cy = PL.P["U65"][:2]
    for p in board.FindFootprintByReference("U65").Pads():
        if p.GetNumber() in ("8", "9", "11", "21", "27", "31"):
            x, y = BD.B(p.GetPosition())
            ew = abs(x - cx) > abs(y - cy)
            a, b = 1.60, 1.98                           # from the paddle's edge to the pin's inner end
            s = math.copysign(1, x - cx if ew else y - cy)
            q = [(cx + s * a, y - 0.22), (cx + s * b, y - 0.22), (cx + s * b, y + 0.22), (cx + s * a, y + 0.22)] if ew else \
                [(x - 0.22, cy + s * a), (x + 0.22, cy + s * a), (x + 0.22, cy + s * b), (x - 0.22, cy + s * b)]
            rule_area(board, ["F.Cu"], q, tracks=False, vias=False, name="U65 pin %s not to the paddle" % p.GetNumber())


def ground_areas(board, layers=stack.FILLS):
    """Every filled piece of ground on `layers`: (zone, layer, outline's number, polygon, its vias' places, whether a part's pad or
    a track joins it)."""
    ids = [board.GetLayerID(l) for l in layers]
    box_ = lambda b: (b.GetLeft(), b.GetTop(), b.GetRight(), b.GetBottom())      # noqa: E731
    holes, flat = [], {L: [] for L in ids}              # read out of KiCad once: its getters are slow
    for t in board.GetTracks():
        if t.GetNetname() == "GND":
            if t.GetClass() == "PCB_VIA":
                holes.append((t.GetPosition(), mm(0.24)))
            elif t.GetLayer() in flat:
                flat[t.GetLayer()].append((box_(t.GetBoundingBox()), t.GetEffectiveShape(t.GetLayer())))
    for f in board.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == "GND":
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    holes.append((p.GetPosition(), max(p.GetSizeX(), p.GetSizeY()) // 2))
                else:
                    for L in ids:
                        if p.IsOnLayer(L):
                            flat[L].append((box_(p.GetBoundingBox()), p.GetEffectiveShape(L)))
    holes = [(p.x, p.y, p, r) for p, r in holes]
    out = []
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND":
            continue
        for L in ids:
            if not z.IsOnLayer(L):
                continue
            fill_ = z.GetFilledPolysList(L)
            for k in range(fill_.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(fill_.Outline(k))
                for h in range(fill_.HoleCount(k)):
                    one.AddHole(fill_.Hole(k, h))
                a, b, c, d = box_(one.BBox())
                vs = [p for x, y, p, r in holes if a - r < x < c + r and b - r < y < d + r and one.Collide(p, r)]
                smd = any(q[0] < c and q[2] > a and q[1] < d and q[3] > b and one.Collide(s, 1000) for q, s in flat[L])
                out.append((z, L, k, one, vs, smd))
    return out


def second_vias(board, fill, least=1.0):
    """A second ground via, as far from the first as there is room, for every piece of ground over `least` mm2 that hangs on one."""
    R, made, alone = lay.R, 0, []
    with lifted(R):
        for z, L, k, one, vs, smd in ground_areas(board):
            area = one.Area() / 1e12
            if len(vs) != 1 or area < least:
                continue
            b, first = one.BBox(), BD.B(vs[0])
            x0, y0, x1, y1 = *BD.B(b.GetOrigin()), *BD.B(b.GetEnd())
            step = 0.2 if area < 12 else 0.3
            inner = pcbnew.SHAPE_POLY_SET(one)
            inner.Deflate(mm(VIA[0] / 2 - 0.05), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, mm(0.01))
            spots = [(x0 + i * step, y0 + j * step) for i in range(int((x1 - x0) / step) + 1) for j in range(int((y1 - y0) / step) + 1)]
            spots = sorted((q for q in spots if inner.Contains(BD.P(*q))), key=lambda q: -math.dist(q, first))
            if any(math.dist(q, first) > 0.6 and try_via(R, *q, what="second") for q in spots):
                made += 1
            else:
                alone.append((board.GetLayerName(L), round(area, 1), [round(v, 1) for v in first]))
    if made:
        fill(board)
    print("ground pieces on one via: %d given a second; %d have no room: %s" % (made, len(alone), alone))


def loosen(board, fill, limit=3.0, step=0.5):
    """No place of the two outer pours farther than `limit` from a ground via, where there is room for one: a patch that hangs loose over
    its plane is a resonator. Until 2026-12-26 the title block, kept free of vias for its print, left 8.9 mm, which rings near 6 GHz."""
    R, cell, pts = lay.R, {}, set()
    for it in R.items:
        if it.net == "GND" and it.plane and it.shape:
            cell.setdefault((int(it.shape[1] // 4), int(it.shape[2] // 4)), []).append((it.shape[1], it.shape[2]))

    def far(x, y):
        i, j = int(x // 4), int(y // 4)
        return min((math.hypot(x - p, y - q) for u in range(i - 2, i + 3) for v in range(j - 2, j + 3) for p, q in cell.get((u, v), ())), default=9.0)
    rows = {}                                           # where each outline of the filled pours crosses the sample's rows
    for z, L, k, one, vs, smd in ground_areas(board, ("F.Cu", "B.Cu")):
        cross = {}
        for line in [one.Outline(0)] + [one.Hole(0, h) for h in range(one.HoleCount(0))]:
            p = [BD.B(line.CPoint(i)) for i in range(line.PointCount())]
            for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]):
                lo, hi = sorted((y0, y1))
                for r in range(math.ceil(lo / step - 0.5), math.ceil(hi / step - 0.5)):
                    cross.setdefault(r, []).append(x0 + (x1 - x0) * ((r + 0.5) * step - y0) / (y1 - y0))
        for r, xs in cross.items():
            xs.sort()
            for a, b in zip(xs[::2], xs[1::2]):
                pts.update((i, r) for i in range(math.ceil(a / step - 0.5), math.ceil(b / step - 0.5)))
    todo = sorted(((far((i + 0.5) * step, (r + 0.5) * step), i, r) for i, r in pts), reverse=True)
    made, left = 0, []
    with lifted(R):
        for d, i, r in todo:
            if d <= limit:
                break
            x, y = (i + 0.5) * step, (r + 0.5) * step
            if far(x, y) <= limit:
                continue
            for q, a in ((0.25 * n, a) for n in range(int(limit * 4)) for a in range(0, 360, 360 if n == 0 else 30)):
                u, v = x + q * math.cos(math.radians(a)), y + q * math.sin(math.radians(a))
                if far(u, v) > 1.5 and try_via(R, u, v, what="loose", block=True):
                    cell.setdefault((int(u // 4), int(v // 4)), []).append((u, v))
                    made += 1
                    break
            else:
                left.append((x, y))
    if made:
        fill(board)
    left = [q for q in ((round(far(x, y), 1), round(x, 1), round(y, 1)) for x, y in left) if q[0] > limit]
    print("pours farther than %.1f mm from a ground via: %d vias more; no room at %d of the sampled places, the farthest %s" % (limit, made, len(left), sorted(left, reverse=True)[:6]))


def drop_orphans(board):
    """Ground copper that no via, plated hole, pad or track joins: KiCad's own island removal leaves slivers. Taken out of the fill."""
    gone = []
    left = {}
    for z, L, k, one, vs, smd in ground_areas(board):
        if vs or smd:
            left.setdefault((z.GetZoneName(), L), (z, []))[1].append(k)
        else:
            left.setdefault((z.GetZoneName(), L), (z, []))
            gone.append((board.GetLayerName(L), round(one.Area() / 1e12, 3)))
    if gone:
        for (name, L), (z, keep) in left.items():
            old = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(L))
            for k in reversed(range(old.OutlineCount())):
                if k not in keep:
                    old.DeletePolygon(k)
            z.SetFilledPolysList(L, old)
    print("ground slivers joined to nothing, taken out: %s" % (gone or "none"))


def pours(board):
    R = lay.R
    synth_grounds(board)
    whole = [(-W / 2, 0), (W / 2, 0), (W / 2, H), (-W / 2, H)]
    for net, layer, pts, prio in R.pours:
        R.zone(net, layer, pts, priority=prio, clearance=0.2, min_width=0.2, item=False, connect="solid", name=net if net != "GND" else "GND edge %d" % (pts[0][1] > H / 2))
    for layer, clear, mw in ((pcbnew.In1_Cu, 0.2, 0.2), (pcbnew.In4_Cu, 0.2, 0.2), (pcbnew.In2_Cu, 0.2, 0.2),
                             (pcbnew.F_Cu, stack.LINE_GAP, 0.15), (pcbnew.B_Cu, stack.LINE_GAP, 0.15)):
        z = R.zone("GND", layer, whole, priority=0, clearance=clear, min_width=mw, item=False, name="GND " + board.GetLayerName(layer))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    for fp in board.GetFootprints():                    # RF grounds join the pour solidly; the slow parts' pads get spokes
        ref = fp.GetReference()
        if ref in SOLID or ref[0] == "J" or ref == "Y1" or ref[:2] in ("U1", "U2", "U3", "U4", "U5", "U6") and len(ref) == 3:
            for p in fp.Pads():
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)


SOLID = set()


def heal(board, fill):
    """Pieces of a supply or of the ground that the pours leave loose (a control line on the pour's layer can ring a few vias):
    joined to the rest by a track, and the pours filled again."""
    R = lay.R
    for turn in range(4):
        fill(board)
        todo = [(n, RT.pieces(board, n)) for n in ("GND", "3V3_RF", "3V3_S", "3V3_D", "1V1")]
        todo = [(n, p) for n, p in todo if len(p) > 1]
        if not todo:
            return 0
        for net, ps in todo:
            def ids(group):
                at = {tuple(round(v, 2) for v in BD.B(i.GetPosition())) for i in group if i.GetClass() in ("PCB_VIA", "PAD")}
                return [i for i in R.by_net[net] if R.items[i].shape and R.items[i].what != "track"
                        and tuple(round(v, 2) for v in R.items[i].shape[1:3]) in at]
            for small in ps[1:]:
                a, b = ids(small), ids(ps[0])
                ok = bool(a and b)
                if ok:
                    R.lift(net)
                    try:
                        path = R.g.route(R.cells_of(a, inner=True), R.cells_of(b, inner=True), GR.width_class(0.2), layers=(0, 1, 2, 3),
                                         layer_cost={0: 1.0, 1: 1.2, 2: 1.2, 3: 3.0})
                    finally:
                        R.drop(net)
                    ok = path is not None
                if ok:
                    old = len(R.items)
                    R.lay(net, path, 0.2)
                    for L, k in (path[0], path[-1]):
                        R.snap(net, L, k, 0.2, old)
                x, y = BD.B(small[0].GetPosition())
                print("   %s: a loose piece of %d items at (%.1f, %.1f) %s" % (net, len(small), x, y, "joined" if ok else "NOT JOINED"))
    fill(board)
    return sum(len(RT.pieces(board, n)) - 1 for n in ("GND", "3V3_RF", "3V3_S", "3V3_D", "1V1"))


def widths(net):
    if net in ("USB_5V", "VBUS", "5V_REG", "VLED"):
        return 0.4
    if net in ("3V3_D", "3V3_RF", "3V3_S", "1V1"):
        return 0.3
    return 0.15


TOP = {0: 1.0, 1: 1.6, 2: 2.0, 3: 2.2}                   # local nets: on the top where they can be
FIRST = ["XIN", "XOUT", "XO_12", "VREG_AVDD", "1V1", "QSPI_SS", "USB_CP", "USB_CM", "CC1", "CC2", "CP", "LF", "TUNE", "REFIN", "XO_R", "XO",
         "RSET", "NF", "BF", "VREG"]


FIRST_FILE = os.path.join(HERE, "route_first.json")     # nets that found no way in an earlier build and go before the rest:
EARLY = json.load(open(FIRST_FILE)) if os.path.exists(FIRST_FILE) else []       # gen/board.py adds to it and builds again


def route_one(R, n, w, cost, local=False):
    ok = R.route_net(n, w, layer_cost=cost, bbox_margin=12.0)
    if not ok and w > 0.15:
        R.failed.pop()
        ok = R.route_net(n, 0.2 if w > 0.2 else 0.15, layer_cost=cost, bbox_margin=12.0)
    if not ok and not local:
        R.failed.pop()
        ok = R.route_net(n, 0.15, layer_cost=cost)
    if not ok:
        print("   UNROUTED %s: %s" % R.failed[-1], flush=True)
    return ok


def plan(R, c):
    """The nets the router lays: local ones (short, and those of FIRST) before the ground's and supplies' fan-out takes the
    room round their pins; then the rest, supplies first, then by length."""
    rf = {net_of(l) for l in RP.LINES}
    local, rest = [], []
    for n in c.nets:
        if n == "GND" or len(c.nets[n]) < 2 or (n in rf and R.unrouted(n) == 0):
            continue
        pts = [PL.P[r] for r, _ in c.nets[n]]
        span = max(p[0] for p in pts) - min(p[0] for p in pts) + max(p[1] for p in pts) - min(p[1] for p in pts)
        supply = n in ("USB_5V", "VBUS", "5V_REG", "VLED", "3V3_D", "3V3_RF", "3V3_S")
        if supply:
            rest.append((0, span, n))
        elif n in FIRST or span < 11.0 or n in rf:
            local.append((FIRST.index(n) if n in FIRST else 100 + span, n))
        else:
            rest.append((1, EARLY.index(n) - 1000 if n in EARLY else span, n))
    return [n for _, n in sorted(local)], [n for _, _, n in sorted(rest)]


def lay(board, fps, c, args):
    import time
    t0 = time.time()
    R = lay.R = RT.Router(board, BD.P, BD.B, W, H, x0=-W / 2, y0=0.0)
    supply_planes(R)
    for x, y in PL.HOLES:                               # nothing under a screw's head or a standoff but the planes' ground
        r = PL.HOLE_KEEP
        for L in (F, IN2, BK, IN3):
            for k in R.g._disc(x, y, r):
                R.g.keep[L][k] = 1
                R.g.novia[k] = 1
    for x, y in PL.FIDUCIALS:                           # only the ground's planes and slow lines pass below an assembler's mark
        for k in R.g._disc(x, y, PL.FID_KEEP / 2 + 0.25):
            R.g.keep[F][k] = 1
            R.g.novia[k] = 1
    R.load_pads()
    for x0, y0, x1, y1 in TEXTS:
        for i in range(math.floor(x0 * 10), math.ceil(x1 * 10) + 1):
            for j in range(math.floor(y0 * 10), math.ceil(y1 * 10) + 1):
                if -W / 2 < i / 10 < W / 2 and 0 < j / 10 < H:
                    R.g.novia[R.g.k(i / 10, j / 10)] = 1
    rf_lines(R)
    launches(R, board)
    for r in list(CI.JACK.values()) + ["U61", "U62", "U63", "U64", "U65"]:
        SOLID.add(r)
    for i in c.parts.values():
        if i.block in ("ports", "trunk", "link", "source") or i.ref[:2] in ("R8", "C8"):
            SOLID.add(i.ref)
    switch_copper(R, fps)
    controller(R, fps, board)
    register_copper(R, fps, c)
    supply_copper(R, fps, c)
    slow_chip_copper(R, fps, c)
    tap_copper(R, fps, c)
    print("planned: %d tracks, %d vias, %.0f s" % (R.n_tracks, R.n_vias, time.time() - t0))
    with lifted(R):
        via_rings(R)
        bus_vias(R)
        sides(R, 4.0)                                   # before the tracks take the room
    corners(R)
    local, rest = plan(R, c)
    if "--planned" not in args:
        for n in local:
            route_one(R, n, widths(n), TOP if widths(n) < 0.2 else stack.RAILS, local=True)
        print("local nets: %d, %.0f s" % (len(local), time.time() - t0), flush=True)
    for net in ("GND", "3V3_RF", "3V3_D", "3V3_S"):
        n = R.fanout(net, width=0.2 if net == "GND" else 0.25, reach=1.8)
        print("fan-out %s: %d vias" % (net, n))
    if "--planned" not in args:
        R.g.weight = 1.4
        for n in rest:
            t1 = time.time()
            route_one(R, n, widths(n), stack.RAILS if widths(n) > 0.2 else stack.ANY)
            if time.time() - t1 > 8:
                print("      %s took %.0f s" % (n, time.time() - t1), flush=True)
        print("routed: %d tracks, %d vias, %.0f s" % (R.n_tracks, R.n_vias, time.time() - t0))
    with lifted(R):
        fences(R)
        sides(R, 3.0)
        sparse(R)
        stitch(R)
    print("ground vias: %s; all vias %d; %.0f s" % (COUNT, R.n_vias, time.time() - t0))
    left = {n: R.unrouted(n) for n in R.by_net if not n.startswith("<") and R.unrouted(n) and n != "GND"}
    print("nets with unjoined pieces: %d %s" % (len(left), left))
    if "--planned" not in args:
        json.dump(sorted(left), open(os.path.join(os.path.dirname(HERE), "build", "unrouted.json"), "w"))
    return len(left) if "--planned" not in args else 0
