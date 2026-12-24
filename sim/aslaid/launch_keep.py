#!/usr/bin/env python3
"""Keep the solved end launch for cascade.py: writes launch.json from sim/field's solve of it, with the strip of In1 at the edge that
gen/launch_geom.py lays (STRIP_TO). The finer of its two meshes, which is the worse by 1.6 dB. Port 1 is the jack, port 2 the line; 50 ohm.

    ~/.local/micromamba/envs/em/bin/python sim/aslaid/launch_keep.py
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "sim", "field"), os.path.join(ROOT, "sim", "em_lib"), os.path.join(ROOT, "gen")]
import launch_geom as LG                                                # noqa: E402
import model as FM                                                      # noqa: E402
import windows                                                          # noqa: E402

NAME = "launch:0.07,0.1,0.35::strip=1,strip_to=%g" % LG.STRIP_TO["In1.Cu"]
f, S, z, _ = FM.solved(windows.window(NAME))
# the solve's own references are its coax (48.3 ohm on this mesh) and its line; everything in the cascade is in 50 ohm
q = np.sqrt(z)[:, :, None] * np.eye(2)
Z = q @ np.linalg.solve(np.eye(2) - S, np.eye(2) + S) @ q
S = np.linalg.solve((Z + 50 * np.eye(2)).transpose(0, 2, 1), (Z - 50 * np.eye(2)).transpose(0, 2, 1)).transpose(0, 2, 1)
k = f <= 8.05e9
out = dict(source="sim/field, " + NAME, ohm=50, f=[float(v) for v in f[k]])
for n, (i, j) in dict(s11=(0, 0), s21=(1, 0), s22=(1, 1)).items():
    out[n + "_re"], out[n + "_im"] = [round(float(v), 5) for v in S[k, i, j].real], [round(float(v), 5) for v in S[k, i, j].imag]
json.dump(out, open(os.path.join(HERE, "launch.json"), "w"), indent=1)
for g in (1, 2, 3, 4, 5, 6):
    n = int(np.argmin(abs(f - g * 1e9)))
    print("%d GHz: |S11| %.3f, |S22| %.3f, |S21| %.4f, power out %.4f" % (g, abs(S[n, 0, 0]), abs(S[n, 1, 1]), abs(S[n, 1, 0]), abs(S[n, 0, 0]) ** 2 + abs(S[n, 1, 0]) ** 2))
w = 20 * np.log10(np.abs(S[(f > 0.95e9) & (f < 6.05e9), 0, 0]).max())
print("worst from 1 to 6 GHz: %.1f dB, in 50 ohm" % w)
