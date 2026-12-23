#!/usr/bin/env python3
"""The method against what is known, before anything is believed: a plain line in the same mesh against the 2D solution (sim/lines).

    PY=~/.local/micromamba/envs/em/bin/python; $PY sim/field/proof.py [threads]
"""
import json
import os
import sys

import numpy as np

import model as FM
import board_geom
from shapely.geometry import box


def line(layer, L=12.0, res=(0.09, 0.15, 0.4), floor="In2.Cu", name=None):
    """A line of the board's own width and gap (0.32, 0.25), masked, stitched every 1.5 mm, along x."""
    B = board_geom.SynthBoard()
    W, h = 0.32, 5.0
    B.track(layer, "S", (-L / 2 - 9, 0), (L / 2 + 9, 0), W)
    for l in FM.ORDER:
        if l != layer:
            B.fill(l, "GND", box(-L, -h, L, h))
    g = W / 2 + 0.25
    B.fill(layer, "GND", box(-L, g, L, h))
    B.fill(layer, "GND", box(-L, -h, L, -g))
    for k in range(-4, 5):
        for s in (-1, 1):
            B.via((k * 1.5 + 0.4, s * (g + 0.35)), "GND")
    return FM.Window(B, name or "line_%s" % layer[0], (-L / 2, -2.5, L / 2, 2.5), {1: ("line", "S", "x0"), 2: ("line", "S", "x1")}, floor=floor, res=res, line_len=1.0)


def launch(y1=9.0, **kw):
    """The end launch of sim/launch/endlaunch.py on a plain board: its voids, taper and pads, no parts."""
    import launch_geom as LG
    from shapely.geometry import Polygon
    B = board_geom.SynthBoard()
    B.track("F.Cu", "S", (0, LG.PAD_LEN + LG.TAPER - 0.1), (0, 30), 0.32)
    B.pad("J1", "1", "S", ("F.Cu",), box(-LG.PAD_W / 2, 0, LG.PAD_W / 2, LG.PAD_LEN), (0, 2.1))
    a, b, h, l = LG.PAD_LEN, LG.PAD_LEN + LG.TAPER, LG.PAD_W / 2, 0.16
    B.fill("F.Cu", "S", Polygon([(-h, a - 0.05), (h, a - 0.05), (h, a), (l, b), (-l, b), (-h, a)]))
    void = box(-LG.VOID_W / 2, 0, LG.VOID_W / 2, LG.VOID_LEN)
    g0, g1 = h + LG.GAP_PAD, l + 0.25
    whole = box(-30, 0.3, 30, 30)
    for q in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"):
        B.fill(q, "GND", whole.difference(void))
    B.fill("B.Cu", "GND", whole)
    B.fill("F.Cu", "GND", whole.difference(Polygon([(-g0, 0), (g0, 0), (g0, a), (g1, b), (g1, 31), (-g1, 31), (-g1, b), (-g0, a)])))
    for s in (-1, 1):
        for y in LG.GND_VIAS_X:
            B.via((s * LG.PITCH, y), "GND")
        for k in range(12):
            B.via((s * 0.85, b + 0.6 + 1.2 * k), "GND")
    return FM.Window(B, "launch", (-5.0, 0.0, 5.0, y1), {1: ("coax", "J1", "B"), 2: ("line", "S", "y1")}, floor=None, **kw)


def report(w, L):
    f, S, z, d = FM.solved(w)
    r = dict(np.load(w.file(1)))
    ref = {q["name"]: q for q in json.load(open(os.path.join(FM.ROOT, "sim", "lines", "line_study.json")))} if False else None
    ph = np.unwrap(np.angle(S[:, 1, 0]))
    path = L - 2.0                                                      # plane to plane
    out = []
    for g in (1, 3, 6):
        k = int(round(g * 10)) - 1
        ee = (-ph[k] / (2 * np.pi * f[k]) * 299.792458e9 / path) ** 2
        out.append("%d GHz: z %.2f, eeff %.3f, S11 %.1f dB, S21 %.3f dB, power %.4f" % (
            g, z[k, 0], ee, 20 * np.log10(abs(S[k, 0, 0])), 20 * np.log10(abs(S[k, 1, 0])), (abs(S[k, :, 0]) ** 2).sum()))
    return out


if __name__ == "__main__":
    thr = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    if sys.argv[2:3] == ["launch"]:                                     # against sim/launch: 0.026, 0.018, 0.008, 0.018, 0.044, 0.075 at 1 to 6 GHz
        res = tuple(float(v) for v in sys.argv[3].split(",")) if sys.argv[3:] else (0.09, 0.15, 0.4)
        w = launch(res=res)
        if not os.path.exists(w.file(1)):
            w.run(1, threads=thr)
        f, S, z, _ = FM.solved(w)
        print("PROOF launch", res, "|S11| at 1 to 8 GHz:", " ".join("%.3f<%.0f" % (abs(S[g * 10 - 1, 0, 0]), np.degrees(np.angle(S[g * 10 - 1, 0, 0]))) for g in range(1, 9)), "z", z[0])
        raise SystemExit
    for tag, kw in (("top", dict(layer="F.Cu")), ("top, half the step", dict(layer="F.Cu", res=(0.045, 0.1, 0.4), name="line_F2")),
                    ("top, no floor", dict(layer="F.Cu", floor=None, name="line_F3")), ("bottom", dict(layer="B.Cu", floor=None))):
        w = line(**kw)
        for n in (1, 2):
            if not os.path.exists(w.file(n)):
                w.run(n, threads=thr)
        print("PROOF", tag, "|", "\nPROOF     ".join(report(w, 12.0)), flush=True)
