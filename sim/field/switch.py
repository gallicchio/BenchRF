#!/usr/bin/env python3
"""The PE42482 as a circuit, fitted to its data sheet's table. pSemi has S-parameters for it, behind terms that a person has to accept: put
the file in datasheets/ and chain.py should read it instead (README.md). Until then this circuit stands in for it. It is a model, not a
measurement: it is passive and reciprocal at every frequency, has the table's typical loss, reflections and isolation at the ends of
its bands, and the table's phase between the throws. The table gives no phase of a reflection: those are the circuit's own.

    common pin - Cc - Lc - node (Cn) - throw k:  on:  Ron, a lossy line, Lk, Ck - pin
                                                 off: Coff from the node to the line's inner end, Rt to ground there; the line, Lk, Ck - pin

    ~/.local/micromamba/envs/em/bin/python sim/field/switch.py        fits it, writes switch.json, prints it beside the table
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "switch.json")
F = np.array([0.1, 1, 2, 4, 6]) * 1e9                                    # the bands' upper ends (0.01, 0.1, 1, 2, 4 to 6 GHz)
# by throw: RF1/8, RF2/7, RF3/6, RF4/5. PE42482 data sheet DOC-75785-5, table 3
IL_TYP = np.array([[.7, .8, .9, .9, 1.1], [.8, .9, .9, 1.0, 1.3], [.8, .9, 1.0, 1.1, 1.2], [.9, 1.1, 1.2, 1.3, 1.4]])
IL_MAX = np.array([[.9, 1.0, 1.2, 1.5, 1.9], [1.0, 1.1, 1.3, 1.6, 2.3], [1.0, 1.1, 1.3, 1.7, 2.2], [1.1, 1.3, 1.6, 1.9, 2.2]])
ISO = np.array([[65, 47, 41, 36, 32], [67, 53, 47, 41, 34], [68, 53, 48, 40, 35], [85, 62, 56, 48, 41]])
RL_ON = np.array([[25, 24, 24, 21, 26], [24, 23, 20, 18, 15], [24, 23, 18, 15, 12], [24, 23, 17, 15, 16]])
RL_COM = np.array([[25, 23, 24, 23, 24], [24, 23, 21, 19, 20], [24, 23, 19, 16, 13], [24, 22, 18, 16, 17]])
RL_OFF = np.array([[16, 15, 15, 15, 18], [16, 15, 15, 15, 18], [16, 15, 15, 15, 16], [16, 15, 15, 16, 23]])
PHASE = np.array([[0, 0, 0, 0], [-1.3, -2.4, -3.4, -2.8], [-2.1, -4.0, -5.6, -5.7], [-5.6, -10.7, -18.9, -26.3]])      # against RF1, at F[1:]
CLASS = {"RF1": 0, "RF8": 0, "RF2": 1, "RF7": 1, "RF3": 2, "RF6": 2, "RF4": 3, "RF5": 3}
THROWS = ["RF%d" % k for k in range(1, 9)]
# shared: Lc nH, Cc pF, Cn pF. by class: Ron ohm, line Z ohm, delay ps, loss dB at 6 GHz (as root f), Lk nH, Ck pF, Coff fF, Rt ohm
X0 = np.array([0.15, 0.05, 0.10] + [7, 50, 5, 0.3, 0.15, 0.05, 15, 65] * 4)
LO = np.array([0.0, 0.0, 0.0] + [3, 25, 0, 0.0, 0.0, 0.0, 0.1, 25] * 4)
HI = np.array([1.0, 0.4, 0.6] + [12, 90, 40, 1.5, 0.8, 0.4, 60, 90] * 4)


def smatrix(x, f, on, extra=None):
    """S[k, 9, 9] over the pins RFC, RF1..RF8 in 50 ohm, with the throw `on` ("RF1".. or None) through. Nodal analysis."""
    w = 2j * np.pi * np.asarray(f)
    nf = len(w)
    N = 1 + 8 + 1 + 8 + 8                                               # pins; the node; each throw's inner end and the line's outer end
    Y = np.zeros((nf, N, N), complex)

    def ser(a, b, y):
        Y[:, a, a] += y
        Y[:, b, b] += y
        Y[:, a, b] -= y
        Y[:, b, a] -= y
    Lc, Cc, Cn = x[0] * 1e-9, x[1] * 1e-12, x[2] * 1e-12
    n = 9
    Y[:, 0, 0] += w * Cc
    ser(0, n, 1 / (w * Lc + 1e-3))
    Y[:, n, n] += w * Cn
    for k, name in enumerate(THROWS):
        p = x[3 + 8 * CLASS[name]:11 + 8 * CLASS[name]]
        ron, z, tau, dB, L, C, coff, rt = p
        if extra is not None and name == on:
            ron, dB = ron + extra[0], dB + extra[1]
        i, o = 10 + k, 18 + k
        if name == on:
            ser(n, i, 1 / ron + 0 * w)
        else:
            ser(n, i, w * coff * 1e-15)
            Y[:, i, i] += 1 / rt
        g = w * tau * 1e-12 + dB / 8.686 * np.sqrt(np.asarray(f) / 6e9) + 1e-9
        a, b = 1 / np.tanh(g) / z, 1 / np.sinh(g) / z
        Y[:, i, i] += a
        Y[:, o, o] += a
        Y[:, i, o] -= b
        Y[:, o, i] -= b
        ser(o, 1 + k, 1 / (w * L * 1e-9 + 1e-3))
        Y[:, 1 + k, 1 + k] += w * C * 1e-12
    p, q = slice(0, 9), slice(9, N)
    Yp = Y[:, p, p] - Y[:, p, q] @ np.linalg.solve(Y[:, q, q], Y[:, q, p])
    I = np.eye(9)
    return np.linalg.solve(I + 50 * Yp, I - 50 * Yp)


def table(x, extra=None):
    """The data sheet's figures from the model, by class: loss, isolation, reflections on, common and off, phase against RF1."""
    il, iso, on, com, off, ph = [], [], [], [], [], []
    ref = None
    db = lambda v: -20 * np.log10(np.abs(v))                            # noqa: E731
    other = smatrix(x, F, "RF8")
    for c in range(4):
        S = smatrix(x, F, "RF%d" % (c + 1), None if extra is None else extra[c])
        k = c + 1
        il.append(db(S[:, k, 0]))
        on.append(db(S[:, k, k]))
        com.append(db(S[:, 0, 0]))
        O = other if c else smatrix(x, F, "RF4")
        iso.append(db(O[:, k, 0]))
        off.append(db(O[:, k, k]))
        a = np.unwrap(np.angle(S[:, k, 0]))
        ref = a if ref is None else ref
        ph.append(np.degrees(a - ref)[1:])
    return [np.array(v) for v in (il, iso, on, com, off, ph)]


def fit():
    from scipy.optimize import least_squares

    def res(x):
        il, iso, on, com, off, ph = table(x)
        g = lambda d: 10 ** (-d / 20)                                   # noqa: E731
        return np.concatenate([((il - IL_TYP) / 0.07).ravel(), ((iso - ISO) / 3).ravel(), ((g(on) - g(RL_ON)) / 0.03).ravel(),
                               ((g(com) - g(RL_COM)) / 0.03).ravel(), ((g(off) - g(RL_OFF)) / 0.04).ravel(), ((ph - PHASE) / 2.0).ravel(), 0.05 * (x - X0) / (HI - LO)])
    best = None
    rng = np.random.default_rng(1)
    for k in range(12):
        x0 = X0 if k == 0 else np.clip(X0 + (rng.random(len(X0)) - 0.5) * (HI - LO) * 0.5, LO + 1e-6, HI - 1e-6)
        r = least_squares(res, x0, bounds=(LO, HI), x_scale=HI - LO)
        if best is None or r.cost < best.cost:
            best = r
    x = best.x
    # the most the table allows: more resistance and more loss in the way through, nothing else changed
    ext = []
    for c in range(4):
        def rm(e):
            q = [(0, 0)] * 4
            q[c] = tuple(e)
            return (table(x, q)[0][c] - IL_MAX[c]) / 0.1
        ext.append(list(least_squares(rm, [2.0, 0.4], bounds=([0, 0], [15, 3])).x))
    return x, ext, best.cost


def load():
    d = json.load(open(FILE))
    return np.array(d["x"]), d["extra_max"]


if __name__ == "__main__":
    x, ext, cost = fit()
    json.dump(dict(x=[round(float(v), 4) for v in x], extra_max=[[round(float(v), 3) for v in e] for e in ext], source="PE42482 data sheet DOC-75785-5, table 3; a fit, see switch.py"),
              open(FILE, "w"), indent=1)
    print("cost %.1f" % cost, "Lc %.2f nH Cc %.2f pF Cn %.2f pF" % tuple(x[:3]))
    for c in range(4):
        print("RF%d/%d: Ron %.1f, line %.0f ohm %.0f ps %.2f dB, L %.2f nH, C %.2f pF, Coff %.1f fF, Rt %.0f" % ((c + 1, 8 - c) + tuple(x[3 + 8 * c:11 + 8 * c])), "max:", np.round(ext[c], 2))
    names = ("loss", "isolation", "RL on", "RL common", "RL off", "phase")
    for n, m, d in zip(names, table(x), (IL_TYP, ISO, RL_ON, RL_COM, RL_OFF, PHASE)):
        for c in range(4):
            print("%-10s RF%d/%d " % (n, c + 1, 8 - c), "  ".join("%6.1f (%5.1f)" % (a, b) for a, b in zip(m[c], d[c])))
    m = table(x, ext)[0]
    for c in range(4):
        print("loss, most  RF%d/%d " % (c + 1, 8 - c), "  ".join("%6.2f (%5.2f)" % (a, b) for a, b in zip(m[c], IL_MAX[c])))
    S = smatrix(x, np.arange(0.1e9, 8e9, 0.1e9), "RF2")
    print("largest eigenvalue of S'S: %.5f; |S - S^T| %.1e" % (np.linalg.eigvalsh(np.conj(S).transpose(0, 2, 1) @ S).max(), np.abs(S - S.transpose(0, 2, 1)).max()))
