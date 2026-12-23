#!/usr/bin/env python3
"""rfchain.py - the 32 routes and the standards at circuit level, 10 MHz to 6 GHz, with what sim/aslaid/cascade.py holds fixed let loose:
the blocking capacitor's own C, ESL and ESR, the ESD diode's spread, the board's impedance, and the switches' loss between typical and largest.
   python3 sim/spice/rfchain.py

The launches, vias, pads behind the jacks, line lengths, switch figures: from cascade.py (solved, or pSemi's). est.: the capacitor (10 nF X7R 0402):
6 to 11 nF, 0 to 0.3 nH beyond its solved pads, 0.03 to 0.3 ohm; lines 45 to 55 ohm (a board maker's usual +-10 %), one figure a board;
the 0402 resistors 0.3 to 0.6 nH and 0.03 to 0.06 pF; an open throw 0.02 to 0.08 pF, a short 0.05 to 0.15 nH to the plane."""
import math
import os
import sys

import numpy as np

import deck as DK

sys.path.insert(0, os.path.join(DK.ROOT, "sim", "aslaid"))
import cascade as CA                                                    # noqa: E402

N = CA.DRAWS
FREQS = (10e6, 100e6, 1e9, 3e9, 6e9)
db = lambda x: 20 * np.log10(np.abs(x) + 1e-12)                         # noqa: E731


def two(s11, s12, s21, s22):
    S = np.empty((N, 2, 2), complex)
    S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1] = s11, s12, s21, s22
    return S


def series(z):
    return two(z / (z + 100), 100 / (z + 100), 100 / (z + 100), z / (z + 100))


def shunt(y):
    y = y * 50
    return two(-y / (2 + y), 2 / (2 + y), 2 / (2 + y), -y / (2 + y))


def line(mm, f, z, scale=1.0):
    k = sorted(CA.stack.LINE_LOSS)
    a = np.interp(f, k, [CA.stack.LINE_LOSS[x] for x in k]) * scale / 8.686
    g = a + 2j * math.pi * f * math.sqrt(CA.stack.LINE_EEFF) / 2.998e11
    r, e = (z - 50) / (z + 50), np.exp(-g * mm)
    d = 1 - r * r * e * e
    return two(r * (1 - e * e) / d, e * (1 - r * r) / d, e * (1 - r * r) / d, r * (1 - e * e) / d)


def switch(rf, f, rng, common_first, il_at):
    k = next(i for i, b in enumerate(CA.BANDS) if f <= b)
    t = CA.SWITCH[rf]
    il = t[0][k] + il_at * (t[1][k] - t[0][k])
    r1, r2 = 10 ** (-t[2][k] / 20), 10 ** (-t[3][k] / 20)
    if common_first:
        r1, r2 = r2, r1
    p = lambda: np.exp(2j * math.pi * rng.random(N))                    # noqa: E731
    a = 10 ** (-il / 20) * p()
    return two(r1 * p(), a, a, r2 * p())


def spread(rng):
    return dict(c=rng.uniform(6e-9, 11e-9, (2, N)), esl=rng.uniform(0, .3e-9, (2, N)), esr=rng.uniform(.03, .3, (2, N)), cd=rng.uniform(.10e-12, .20e-12, N),
                z=rng.uniform(45, 55, N), il=rng.uniform(0, 1, N))


def route(i, j, f, lens, rng, p):
    nets, sw = CA.RP.route(i, j)
    by = CA.RP.by_net()
    w = 2j * math.pi * f
    cap = lambda k: series(p["esr"][k] + w * p["esl"][k] + 1 / (w * p["c"][k]))          # noqa: E731
    ch = [CA.launch(f), line(lens[nets[0]], f, p["z"]), CA.group("inst", f), cap(0)]
    for k, net in enumerate(nets[1:-1]):
        seg = [line(lens[net] / (len(by[net].vias) + 1), f, p["z"])]
        for _ in by[net].vias:
            seg += [CA.via(f), seg[0]]
        ch += seg
        if k < len(sw):
            s, what = sw[k]
            ch.append(switch(CA.RP.throw_of(s, what), f, rng, CA.COMMON_FIRST[s[0]], p["il"]))
    ch += [shunt(w * (p["cd"] - CA.C_DIODE[0])), cap(1), CA.group("board", f)[:, ::-1, ::-1], line(lens[nets[-1]], f, p["z"]), CA.launch(f)]
    T = CA.to_t(ch[0])
    for c in ch[1:]:
        T = T @ CA.to_t(c)
    return CA.of_t(T)


def standards():
    print("The standards at the switch's own pin (est. parasitics), reflection against the ideal one:")
    rng = np.random.default_rng(2)
    U = lambda a, b: rng.uniform(a, b, N)                                # noqa: E731
    for name, r in (("LOAD 49R9 0.1 %", 49.9), ("R100", 100.0), ("R25", 24.9), ("OPEN", None), ("SHORT", 0.0)):
        out = []
        for f in FREQS[2:]:
            w = 2j * math.pi * f
            if name == "OPEN":
                g, ideal = (1 - w * 50 * U(.02e-12, .08e-12)), 1
                g = g / (2 - g)
            elif name == "SHORT":
                z = w * U(.05e-9, .15e-9) + .01
                g, ideal = (z - 50) / (z + 50), -1
            else:
                y = 1 / (r * U(.999, 1.001) + w * U(.3e-9, .6e-9)) + w * U(.03e-12, .06e-12)
                g, ideal = (1 / y - 50) / (1 / y + 50), (r - 50) / (r + 50)
            out.append("%.0f GHz off by %.3f to %.3f" % (f / 1e9, min(abs(g - ideal)), max(abs(g - ideal))) + (" (%.0f to %.0f dB)" % (db(max(abs(g))), db(min(abs(g)))) if name.startswith("LOAD") else ""))
        print("  %-16s %s" % (name, ";  ".join(out)))


def main():
    CA.board_geom.Board
    B = CA.board_geom.Board(DK.BOARD)
    lens, _, _ = CA.audit(B)
    rng = np.random.default_rng(1)
    base = {f: [] for f in FREQS}
    wide = {f: [] for f in FREQS}
    for i in range(1, 5):
        for j in range(1, 9):
            for f in FREQS:
                S = CA.route_s(i, j, f, lens, False, rng)
                base[f].append((np.median(-db(S[:, 1, 0])), np.percentile(-db(S[:, 1, 0]), 95), np.percentile(-db(S[:, 1, 1]), 5)))
                W = route(i, j, f, lens, rng, spread(rng))
                wide[f].append((np.median(-db(W[:, 1, 0])), np.percentile(-db(W[:, 1, 0]), 95), np.percentile(-db(W[:, 1, 1]), 5), "I%d-B%d" % (i, j)))
    print("32 routes: loss (middle; worst twentieth of the worst route) and return loss at the board's jack (worst twentieth of the worst route):")
    for f in FREQS:
        b, w = np.array([x[:3] for x in base[f]]), np.array([x[:3] for x in wide[f]])
        k = int(np.argmin(w[:, 2]))
        print("  %5.0f MHz  the cascade %5.2f to %5.2f dB, worst %5.2f, match %4.1f dB   |  all let loose %5.2f to %5.2f, worst %5.2f, match %4.1f dB (%s)" % (
            f / 1e6, b[:, 0].min(), b[:, 0].max(), b[:, 1].max(), b[:, 2].min(), w[:, 0].min(), w[:, 0].max(), w[:, 1].max(), w[:, 2].min(), wide[f][k][3]))
    print("What one thing alone does to the worst twentieth, at 6 GHz (all routes together):")
    fixed = dict(c=np.full((2, N), 1e-8), esl=np.zeros((2, N)), esr=np.full((2, N), .1), cd=np.full(N, .13e-12), z=np.full(N, 50.0), il=np.zeros(N))
    for name, keys in (("nothing", ()), ("the capacitors' ESL and ESR", ("esl", "esr", "c")), ("the diode", ("cd",)), ("the board, 45 to 55 ohm", ("z",)), ("the switches' loss", ("il",))):
        L, M = [], []
        for i in range(1, 5):
            for j in range(1, 9):
                p = dict(fixed, **{k: spread(rng)[k] for k in keys})
                S = route(i, j, 6e9, lens, rng, p)
                L.append(-db(S[:, 1, 0])), M.append(-db(S[:, 1, 1]))
        print("  %-28s loss %.2f dB in the middle, %.2f in the worst twentieth; match %.1f dB in the worst twentieth" % (name, np.median(L), np.percentile(L, 95), np.percentile(M, 5)))
    standards()


if __name__ == "__main__":
    main()
