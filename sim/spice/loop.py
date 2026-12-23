#!/usr/bin/env python3
"""loop.py - the MAX2871's loop: bandwidth, phase margin and settling, the filter's parts from the netlist, over tolerance and N.
   python3 sim/spice/loop.py

Data sheet: charge pump 1.63 V / RSET x (1 + code), VCO 100 MHz/V (typical, no limits). est.: the VCO's gain 60 to 150 MHz/V over its bands, charge
pump +-15 %, TUNE's own capacitance 5 pF. The firmware uses code 3 and a 25 MHz phase detector; N is 120 to 240."""
import numpy as np

import deck as DK

CODE, PFD = 3, 25e6
F = np.logspace(3, 7, 400)


def filt(tol=None, values=None):
    """Volts at TUNE for one ampere of the charge pump, from the netlist, with the tracks' capacitance."""
    d = DK.Deck("loop", values=values, tol=tol)
    d.parts("CP", "LF", "TUNE")
    d.add("I1 0 CP AC 1", "Rleak CP 0 1e8", "Ctune TUNE 0 %g" % (5e-12 + d.lumped("TUNE")), "Ccp CP 0 %g" % (d.lumped("CP") + 1e-12))
    r = d.ac("dec 100 1e3 1e7", ["tune"])
    return np.interp(F, r["f"], np.abs(r["tune"])) * np.exp(1j * np.interp(F, r["f"], np.unwrap(np.angle(r["tune"]))))


def margins(z, icp, kv, n):
    L = icp * kv / (n * 1j * 2 * np.pi * F) * z                          # amperes a cycle x hertz a volt: the 2 pi cancel
    k = np.argmax(np.abs(L) < 1)
    return F[k], 180 + np.degrees(np.angle(L[k])), L


def settle(z_parts, icp, kv, n, step, to):
    """Seconds until a step of the output by `step` hertz has come within `to` hertz: the filter in state form, no cycle slips."""
    r1, r2, c1, c2, c3 = z_parts                         # R654 with C662; R655 with C663; C661 at the pump
    # states: v1 (CP), v2 (C662), v3 (TUNE), phase error in cycles
    A = np.array([[-(1 / r1 + 1 / r2) / c1, 1 / (r1 * c1), 1 / (r2 * c1), icp / c1],
                  [1 / (r1 * c2), -1 / (r1 * c2), 0, 0],
                  [1 / (r2 * c3), 0, -1 / (r2 * c3), 0],
                  [0, 0, -kv / n, 0]])
    w, V = np.linalg.eig(A)
    x0 = np.linalg.solve(V, np.array([-step / kv, -step / kv, -step / kv, 0], complex))
    t = np.linspace(0, 400e-6, 8001)
    e = np.abs((V[2] * x0 * np.exp(np.outer(t, w))).sum(1).real) * kv
    peak_phase = np.max(np.abs((V[3] * x0 * np.exp(np.outer(t, w))).sum(1).real))
    over = np.nonzero(e > to)[0]
    return t[min(over[-1] + 1, len(t) - 1)] if len(over) else 0.0, peak_phase


def main():
    d = DK.Deck("")
    rset = DK.ohms(d.comps["RSET" if "RSET" in d.comps else [r for r, p in d.nets["RSET"] if r[0] == "R"][0]]["value"])
    icp = 1.63 / rset * (1 + CODE)
    val = lambda r: DK.ohms(d.comps[r]["value"]) if r[0] == "R" else DK.C_MODEL[d.comps[r]["value"]][0]
    names = ("R654", "R655", "C661", "C662", "C663")
    nom = [val(r) for r in names]
    print("Filter from the netlist: " + ", ".join("%s %s" % (r, d.comps[r]["value"]) for r in names) + "; charge pump %.2f mA" % (icp * 1e3))
    z = filt()
    for n in (120, 180, 240):
        f, pm, L = margins(z, icp, 100e6, n)
        s = [settle(nom, icp, 100e6, n, st, 1e3) for st in (1e6, 30e6)]
        ref = 20 * np.log10(abs(np.interp(PFD, F, np.abs(L)))) if PFD <= F[-1] else 20 * np.log10(np.abs(L[-1])) - 40 * np.log10(PFD / F[-1])
        print("  N %d: crosses at %.0f kHz with %.0f degrees; within 1 kHz of a 1 MHz step after %.0f us, of 30 MHz after %.0f us (phase error %.1f cycles%s); the reference is %.0f dB down" % (
            n, f / 1e3, pm, s[0][0] * 1e6, s[1][0] * 1e6, s[1][1], ": it slips cycles, slower" if s[1][1] > 1 else "", -ref))
    rng = np.random.default_rng(1)
    rows = []
    for k in range(300):
        tol = {r: 1 + (.01 if r[0] == "R" else .1 if r == "C662" else .05) * rng.uniform(-1, 1) for r in names}
        kv, i, n = rng.uniform(60e6, 150e6), icp * rng.uniform(.85, 1.15), rng.uniform(120, 240)
        f, pm, L = margins(filt(tol), i, kv, n)
        t, ph = settle([v * tol[r] for v, r in zip(nom, names)], i, kv, n, 30e6, 1e3)
        rows.append((f, pm, t, kv, n))
    a = np.array(rows)
    print("  300 boards, all N (R 1 %%, C661 and C663 5 %%, C662 10 %%, pump 15 %%, VCO 60 to 150 MHz/V): %.0f to %.0f kHz, %.0f to %.0f degrees, 30 MHz step within 1 kHz after %.0f us at most" % (
        a[:, 0].min() / 1e3, a[:, 0].max() / 1e3, a[:, 1].min(), a[:, 1].max(), a[:, 2].max() * 1e6))
    w = a[np.argmin(a[:, 1])]
    print("  the least margin: %.0f degrees at %.0f kHz, VCO %.0f MHz/V, N %.0f" % (w[1], w[0] / 1e3, w[3] / 1e6, w[4]))


if __name__ == "__main__":
    main()
