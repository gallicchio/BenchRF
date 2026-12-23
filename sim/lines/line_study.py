#!/usr/bin/env python3
"""Which 50 ohm line on JLC06161H-7628 costs least: 0.21 mm above In1, or a wider one over a deeper plane.

    ~/.local/micromamba/envs/em/bin/python sim/lines/line_study.py      # writes sim/lines/line_study.json

xsec.py is DroneChirp-TXR's 2D solver (sim/em_lib, copied 2026-12-23): causal dielectrics at tan d 0.020 and er 4.40
(7628) and 4.36 (core) at 1 GHz, JLCPCB's mask, roughness Rq 1.0 um. "deep" voids In1 under the line and its gaps, so the
reference is In2 made ground there: 0.6256 mm down. Quasi-TEM; nothing here is measured.
"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[k] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "em_lib"))
F = [1e8, 1e9, 3e9, 6e9]
NOMASK = False

def one(c):
    import numpy as np, xsec
    kind, w, s, mask = c
    X = xsec.Section(mask=mask, half_width=4.0)
    X.trace("F.Cu", -w / 2, w / 2, "S1")
    X.trace("F.Cu", -3.9, -w / 2 - s, "GND"); X.trace("F.Cu", w / 2 + s, 3.9, "GND")
    if kind == "deep":
        v = w / 2 + s + 0.3                       # the void's half width: the gap and 0.3 mm more
        X.trace("In1.Cu", -3.9, -v, "GND"); X.trace("In1.Cu", v, 3.9, "GND")
        X.plane("In2.Cu")
    else:
        X.plane("In1.Cu")
    r = X.solve(h_cu=0.006)
    A = [r.at(f) for f in F]
    g = lambda k: [round(float(a[k]), 5) for a in A]
    return dict(kind=kind, w=w, s=s, mask=mask, f=F, z0=g("z0"), eeff=g("eeff"), db_mm=g("a_db_mm"),
                cond_db_mm=g("ac_db_mm"), diel_db_mm=g("ad_db_mm"))

if __name__ == "__main__":
    C = [("std", w, s, True) for w in (0.29, 0.32, 0.35) for s in (0.20, 0.25)]
    C += [("std", 0.32, 0.25, False)]
    C += [("deep", w, s, True) for w in (0.70, 0.90, 1.10) for s in (0.25, 0.50)]
    with ProcessPoolExecutor(12) as p:
        R = list(p.map(one, C))
    json.dump(R, open(os.path.join(HERE, "line_study.json"), "w"), indent=1)
    print("kind  w     gap   mask   Z0@6G   eeff@6G  dB/mm at 1, 3, 6 GHz    of which cond, diel at 6")
    for r in R:
        print("%-5s %.2f  %.2f  %-5s  %5.1f   %.2f     %.4f  %.4f  %.4f   %.4f %.4f" % (r["kind"], r["w"], r["s"], r["mask"], r["z0"][3],
              r["eeff"][3], r["db_mm"][1], r["db_mm"][2], r["db_mm"][3],
              r["cond_db_mm"][3], r["diel_db_mm"][3]))
