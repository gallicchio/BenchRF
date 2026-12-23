#!/usr/bin/env python3
"""lines.py - inductance, capacitance and resistance a millimetre of every track width and layer that the decks use, by the 2D
field solver of sim/em_lib. Writes lines.json; laid.py reads it. Computed, not measured.

    ~/.local/micromamba/envs/em/bin/python sim/spice/lines.py
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[k] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "em_lib"))

REFS = {"F.Cu": ["In1.Cu"], "In2.Cu": ["In1.Cu", "In3.Cu"], "In3.Cu": ["In2.Cu", "In4.Cu"], "B.Cu": ["In4.Cu"]}
# the pour stands 0.2 mm from a control line (board rules), 0.25 mm from an RF line
CASES = [(l, w, 0.20) for l in REFS for w in (0.15, 0.20, 0.40)] + [("F.Cu", 0.32, 0.25), ("B.Cu", 0.32, 0.25)]
PAIRS = [("In2.Cu", 0.15, g) for g in (0.15, 0.20, 0.30, 0.45)]     # two control lines side by side: their coupling


def one(c):
    import xsec
    layer, w, s = c[:3]
    pair = len(c) == 4
    X = xsec.Section(mask=layer in ("F.Cu", "B.Cu"), half_width=3.5)
    e = w / 2
    if pair:
        X.trace(layer, -s / 2 - w, -s / 2, "S1").trace(layer, s / 2, s / 2 + w, "S2")
        e = s / 2 + w
        s = 0.20
    else:
        X.trace(layer, -w / 2, w / 2, "S1")
    X.trace(layer, -3.4, -e - s, "GND").trace(layer, e + s, 3.4, "GND")
    for r in REFS[layer]:
        X.plane(r)
    r = X.solve(h_cu=0.006)
    import numpy as np
    k = int(np.argmin(abs(r.f - 1e8)))
    L, C, R = r.d["L"][k], r.d["C"][k], r.d["R"][k]
    out = dict(layer=layer, w=w, L_nH_mm=float(L[0, 0]) * 1e6, C_pF_mm=float(C[0, 0]) * 1e9, R_100M_ohm_mm=float(R[0, 0]) * 1e-3,
               f=[float(x) for x in r.f[::4]], R_f=[float(x) * 1e-3 for x in r.d["R"][::4, 0, 0]], G_f=[float(x) * 1e-3 for x in r.d["G"][::4, 0, 0]])
    if pair:
        out.update(gap=c[2], Lm_nH_mm=float(L[0, 1]) * 1e6, Cm_pF_mm=-float(C[0, 1]) * 1e9)
    out["z0"] = (out["L_nH_mm"] * 1e3 / out["C_pF_mm"]) ** 0.5
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(2) as p:
        R = list(p.map(one, CASES + [c + (1,) for c in PAIRS]))
    json.dump(R, open(os.path.join(HERE, "lines.json"), "w"), indent=1)
    for r in R:
        print("%-6s w %.2f  L %.4f nH/mm  C %.4f pF/mm  Z0 %.1f  %s" % (r["layer"], r["w"], r["L_nH_mm"], r["C_pF_mm"], r["z0"],
              "gap %.2f Lm %.4f Cm %.4f" % (r["gap"], r["Lm_nH_mm"], r["Cm_pF_mm"]) if "gap" in r else ""))
