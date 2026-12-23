#!/usr/bin/env python3
"""Windows of the routed board, solved as laid (openEMS, sim/em_lib/em3d.py): the RF via, the crosstalk of the bus's lines
and vias, and the jack's network of capacitor, diode and tap.

    ~/.local/micromamba/envs/em/bin/python sim/aslaid/windows.py list | dry NAME | run NAME [PORT] | show NAME

A window's results go to sim/em_lib/data/em3d/ (ignored by git); `show` prints the summary that README.md keeps.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "sim", "em_lib"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("EM_SCRATCH", os.path.join(ROOT, "build", "em"))
PCB = os.environ.get("EM_BOARD") or os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb")       # EM_BOARD: a frozen copy, while the board is being rebuilt

# name: window, the fine mesh's places, ports {n: (net, edge)}, parts
CASES = {
    # one RF via as built, its four ground vias round it: T1_P7 from the bottom to the top at (30.8, 41.3)
    "via": dict(rect=(26.6, 37.2, 33.4, 43.2), focus=[(30.3, 40.8, 31.3, 41.8)], ports={1: ("T1_P7", "x0"), 2: ("T1_P7", "y0")}),
    # the two nearest signal vias of different nets, one above the other
    "via_pair": dict(rect=(-1.4, 28.2, 6.0, 37.4), focus=[(2.3, 31.7, 3.3, 34.0)],
                     ports={1: ("T1_P5", "x0"), 2: ("T1_P5", "y0"), 3: ("T3_P2", "x0"), 4: ("T3_P2", "y1")}),
    # two neighbours on the bottom, side by side for 35 mm on the board: 12 mm of them
    "side": dict(rect=(-6.0, 38.0, 6.0, 43.3), focus=[(-6.0, 39.6, 6.0, 41.7)],
                 ports={1: ("T1_P7", "x0"), 2: ("T1_P7", "x1"), 3: ("T4_P3", "x0"), 4: ("T4_P3", "x1")}),
}


def model(name):
    import board_geom
    import em3d
    c = CASES[name]
    B = board_geom.Board(PCB)
    M = em3d.Model(B, c["rect"], focus=c["focus"], nets_only=sorted({n for n, _ in c["ports"].values()}), res_fine=0.06, res_mid=0.15)
    for n, (net, edge) in c["ports"].items():
        M.line_port(n, net, edge)
    return M


def far(name, a1, b_near, b_far, b_thru, mm):
    """Two lines side by side. The solver runs both on into its absorbing walls, still coupled, so the near port reads the
    pair's coupling coefficient k at every frequency (the most a near end can ever see) and the far port reads k as well as
    its own part, in quadrature, which grows with length and frequency: that is what the board's far end gets."""
    import numpy as np
    d = np.load(os.path.join(ROOT, "sim", "em_lib", "data", "em3d", "%s_p%d.npz" % (name, a1)), allow_pickle=True)
    for g in (1, 3, 6):
        k = int(np.argmin(abs(d["f"] - g * 1e9)))
        n, q = abs(d["b%d" % b_near][k] / d["a%d" % a1][k]), abs((d["b%d" % b_far][k] / d["b%d" % b_thru][k]).imag)
        print("  %d GHz: near end at most %.1f dB; far end %.5f a mm: %s" % (g, 20 * np.log10(n), q / mm, ", ".join(
            "%.1f dB over %d mm" % (20 * np.log10(q / mm * L), L) for L in (10, 20, 35, 46))))


def show(name):
    import em3d
    import numpy as np
    ports = sorted(CASES[name]["ports"])
    if name == "side":
        far(name, 1, 3, 4, 2, 12 - 2 * 1.2)
        return
    f, S = em3d.smatrix(name, ports)
    db = lambda x: 20 * np.log10(np.abs(x) + 1e-9)                       # noqa: E731
    print("%s, dB:  " % name + "  ".join("S%d%d" % (i, j) for i in ports for j in ports if i >= j))
    for g in (0.5, 1, 2, 3, 4, 5, 6, 8):
        k = int(np.argmin(abs(f - g * 1e9)))
        print("  %4.1f GHz " % g + "  ".join("%6.1f" % db(S[k, a, b]) for a in range(len(ports)) for b in range(len(ports)) if a >= b))


if __name__ == "__main__":
    if sys.argv[1] == "list":
        print("\n".join(CASES))
    elif sys.argv[1] == "show":
        show(sys.argv[2])
    else:
        M = model(sys.argv[2])
        for p in ([int(sys.argv[3])] if len(sys.argv) > 3 else sorted(M.ports)):
            info = M.run(sys.argv[2], excite=p, dry=sys.argv[1] == "dry", threads=int(os.environ.get("EM_THREADS", "8")))
            print("port", p, "cells", info["cells"], "seconds", info.get("seconds"), flush=True)
