#!/usr/bin/env python3
"""The parts behind each RF jack, solved (openEMS, sim/em_lib/em3d.py): the blocking capacitor, the board ports' ESD
diode and the 1 M DC tap, with the real copper around them and a plain line on both sides in place of the launch and the
bend. The opening in In1 under the parts is a parameter; In2 is solid ground, as the board has it under the opening.

    ~/.local/micromamba/envs/em/bin/python sim/aslaid/jack_group.py run NAME [dry] [back] | show | keep NAMES   (back: driven from the switches' side)

Names: board (B3, diode and tap), even (B2: the diode on the other side), inst (I1, tap), aux (AUX1, neither; the expansion jacks are the same), each with _none, _a, _b ... for the opening (OPEN below).
After an independent review, design_reviews/2026-12-23_Claude-Opus-5.6_values/, finding 7, whose model this follows.
"""
import os
import sys

import numpy as np
from shapely.geometry import Point, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for d in ("gen", "tools", "sim/em_lib"):
    sys.path.insert(0, os.path.join(ROOT, d))
os.environ.setdefault("EM_SCRATCH", os.path.join(ROOT, "build", "em"))
PCB = os.environ.get("EM_BOARD") or os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb")
OUT = os.path.join(ROOT, "sim", "em_lib", "data", "em3d")

C_DIODE = 0.13e-12              # F, ESD103-B1-02EL typical (datasheets/esd103_C535146.pdf); 0.2 at most
# x from the line's middle (the DC tap is on +x), y from the board's edge, both in mm: x0, y0, x1, y1 of In1's opening
OPEN = {"none": None,
        "a": (-0.45, 4.90, 1.05, 6.50),         # the review's
        "b": (-0.45, 4.80, 0.45, 6.60),         # under the capacitor only
        "c": (-0.60, 4.80, 1.05, 6.60),
        "d": (-0.35, 4.90, 0.35, 6.50),
        # the next also under the diode's signal pad and the line there, not under its ground pad with the via
        "e": [(-0.60, 4.80, 1.05, 6.60), (-0.60, 6.60, 0.30, 7.70)],
        "f": [(-0.60, 4.80, 1.05, 6.60), (-0.90, 6.60, 0.30, 7.90)],
        "g": [(-0.90, 4.70, 1.05, 6.60), (-0.90, 6.60, 0.30, 7.90)],
        "h": [(-0.90, 4.70, 1.05, 6.60), (-0.30, 6.60, 0.90, 7.90)]}       # g for an even port
SIDE = {"board": ("BJ3", "BP3", "C1203", "R8031", "D3", "DC_B3"), "even": ("BJ2", "BP2", "C1202", "R8021", "D2", "DC_B2"),
        "inst": ("IJ1", "IP1", "C1211", "R8111", None, "DC_I1"),
        "aux": ("AJ1", "AP1", "C1231", None, None, None)}


# From the board's edge: the real copper is kept between these, a plain line runs outside them. An instrument's line bends at 7.4.
Y0, END = 4.72, {"board": 7.9, "even": 7.9, "inst": 7.3, "aux": 8.2}
RECT = (-2.6, 2.3, 3.0, 10.2)


def model(name):
    import board_geom
    import em3d
    import rfplan as RP
    import stack
    side, o = name.split("_")
    Y1 = END[side]
    jn, pn, cap, tap, diode, dc = SIDE[side]
    B = board_geom.Board(PCB)
    it = B.items
    em3d.BODY.setdefault("0201", (0.6, 0.3, 0.3, 0.12))
    X = next(p for p in it["pads"] if p[0] == cap)[7][0]
    up = side in ("board", "even")
    Y = (lambda d: d) if up else (lambda d: RP.H - d)
    bx = lambda x0, y0, x1, y1: box(X + x0, min(Y(y0), Y(y1)), X + x1, max(Y(y0), Y(y1)))       # noqa: E731
    w, gap = stack.LINE_W, stack.LINE_W / 2 + stack.LINE_GAP
    real, plain = bx(-20, Y0, 20, Y1), [(-10, Y0 + 0.001), (Y1 - 0.001, 25)]
    pads = [p for p in it["pads"] if p[0] and p[0] in (cap, tap, diode) and p[1]]
    a, b = (next(abs(p[7][1] - Y(0)) for p in pads if p[0] == cap and p[1] == k) for k in "12")
    tracks = [("F.Cu", jn, X, Y(-6), X, Y(a), w), ("F.Cu", pn, X, Y(b), X, Y(20), w)]
    tracks += [t for t in it["tracks"] if t[0] == "F.Cu" and t[1] in (jn, pn) and t[6] < 0.2 and real.contains(box(*sorted_box(t)))]
    top, in1, hole = [], [], None
    for layer, net, g in it["fills"]:
        if net == "GND" and layer in ("F.Cu", "In1.Cu"):
            (top if layer == "F.Cu" else in1).extend(em3d.polys(g.intersection(real)))
    for y0, y1 in plain:
        top += [bx(-20, y0, -gap, y1), bx(gap, y0, 20, y1)]
        in1.append(bx(-20, y0, 20, y1))
    if o == "line":
        pads, tracks = [], [("F.Cu", jn, X, Y(-6), X, Y(20), w)]
        top, in1 = [bx(-20, -10, -gap, 25), bx(gap, -10, 20, 25)], [bx(-20, -10, 20, 25)]
    elif OPEN[o]:
        hole = unary_union([bx(*q) for q in (OPEN[o] if isinstance(OPEN[o], list) else [OPEN[o]])])
        in1 = [q for g in in1 for q in em3d.polys(g.difference(hole))]
    vias = [v for v in it["vias"] if v[4] == "GND" and real.contains(Point(v[0], v[1])) and o != "line"
            and not (hole and hole.buffer(0.1).contains(Point(v[0], v[1])))]
    for y in list(np.arange(-1, 4.6, 0.8)) + list(np.arange(Y1 + 0.4, 14, 0.8)):
        vias += [(X + s * 0.75, Y(float(y)), 0.45, 0.25, "GND", ("F.Cu", "B.Cu")) for s in (-1, 1)]
    B.items = dict(tracks=tracks, vias=vias, pads=pads, fills=[("F.Cu", "GND", g) for g in top] + [("In1.Cu", "GND", g) for g in in1]
                   + [("In2.Cu", "GND", bx(-20, -10, 20, 25))])
    r = bx(*RECT).bounds
    f = (bx(-1.0, 4.8, 1.0, 7.6) if side == "even" else bx(-0.5, 4.8, 1.0, 7.6)).bounds
    M = em3d.Model(B, r, z_floor="In2.Cu", focus=[f], res_fine=0.06, res_mid=0.15, nets_only=[n for n in (jn, pn, dc) if n])
    if o != "line":
        M.part(cap, "R", 0.1)
        if tap:
            M.part(tap, "R", 1e6)
        if diode and "nod" not in sys.argv:
            M.part(diode, "C", C_DIODE, size="0201")
    M.line_port(1, jn, "y0" if up else "y1")
    M.line_port(2, jn if o == "line" else pn, "y1" if up else "y0")
    return M


def sorted_box(t):
    return min(t[2], t[4]) - 1e-3, min(t[3], t[5]) - 1e-3, max(t[2], t[4]) + 1e-3, max(t[3], t[5]) + 1e-3


def group(name):
    """S11 and S21 of the group between the two ports' planes, in the line's own impedance."""
    d = np.load(os.path.join(OUT, "jack_%s_p1.npz" % name), allow_pickle=True)
    z = np.real(-d["v2"] / d["i2"])
    a1, b1, b2 = (d["v1"] + z * d["i1"]) / 2, (d["v1"] - z * d["i1"]) / 2, (d["v2"] - z * d["i2"]) / 2
    return d["f"], b1 / a1, b2 / a1, float(np.median(z))


def keep(names):
    """The groups the board has, for cascade.py: both ways, planes at the capacitor's pads (5.22 and 6.18 mm from the edge)."""
    import json
    import em3d
    g = [0.3, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6, 7, 8]
    out = {"f": [q * 1e9 for q in g], "what": "s11: from the jack; the capacitor as 0.1 ohm, the diode as 0.13 pF; solved, not measured"}
    for n in names:
        f, S = em3d.smatrix("jack_" + n, [1, 2], deembed={1: 5.22 - RECT[1] - 1.2, 2: RECT[3] - 1.2 - 6.18})
        at = lambda c: [round(float(v), 5) for v in np.interp([q * 1e9 for q in g], f, c)]      # noqa: E731
        d = out[n.split("_")[0]] = {"opening": n.split("_")[1]}
        for k, a, b in (("s11", 0, 0), ("s21", 1, 0), ("s22", 1, 1)):
            d[k + "_re"], d[k + "_im"] = at(S[:, a, b].real), at(S[:, a, b].imag)
        for q in (1, 3, 6):
            k = int(np.argmin(abs(f - q * 1e9)))
            print("  %-8s %d GHz: S11 %.1f dB, S22 %.1f dB, S21 %.2f dB at %.0f degrees" % (n, q, *(20 * np.log10(abs(S[k, a, b]))
                  for a, b in ((0, 0), (1, 1), (1, 0))), np.degrees(np.angle(S[k, 1, 0]))))
    json.dump(out, open(os.path.join(HERE, "jack.json"), "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        print(model(sys.argv[2]).run("jack_" + sys.argv[2], excite=2 if "back" in sys.argv else 1, dry="dry" in sys.argv, threads=4, f_max=10e9))
    elif sys.argv[1] == "keep":
        keep(sys.argv[2:])
    elif sys.argv[1] == "show":
        for n in sorted(x[5:-7] for x in os.listdir(OUT) if x.startswith("jack_") and x.endswith("_p1.npz")):
            f, s11, s21, z = group(n)
            print("%-12s line %.1f ohm; return loss, dB: %s; S21 at 6 GHz %.2f dB" % (n, z, ", ".join(
                "%d GHz %.1f" % (g, -20 * np.log10(abs(s11[np.argmin(abs(f - g * 1e9))]))) for g in (1, 2, 3, 4, 5, 6)),
                20 * np.log10(abs(s21[np.argmin(abs(f - 6e9))]))))
