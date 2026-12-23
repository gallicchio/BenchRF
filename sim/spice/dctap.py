#!/usr/bin/env python3
"""dctap.py - the DC taps: as the board has them, and with 1.1 M and a buffer before each ADC channel.
   python3 sim/spice/dctap.py        about 20 s"""
import itertools
import sys

import numpy as np

import deck as DK
from parts_ic import opamp

TAPS = ["8%02d" % k for k in range(1, 9)]           # U91's: R8011 (1M), R8012 (to REF), R8013, C8011 ... in the netlist
JACKS = [DK.Deck("").comps["R%s1" % t]["pins"]["1"] for t in TAPS]
NODES = [DK.Deck("").comps["R%s3" % t]["pins"]["1"] for t in TAPS]
RAIL_R = 3.3 / 5e-3                                 # what the 3V3_RF rail draws at rest: 26 switches at 0.12 mA, the rest est.: 5 mA


def deck(title, new, volts, tol=None, leak=0.0, ib=0.0, vos=0.0, rail="Vrail 3V3_RF 0 3.3", ref=True, vref=2.5, c=None, load=(100, 0)):
    val = {}
    if new:
        val.update({"R%s1" % t: "1M1" for t in TAPS})
    if c:
        val.update({"C%s1" % t: c for t in TAPS})
    d = DK.Deck(title, values=val, tol=tol)
    d.add(rail)
    d.parts("REF_91", *NODES, simple=True)
    # the reference: 2.5 V behind 110 ohm when on, 1 G when off (data sheet, p. 3); it has no output without its supply
    d.add("Bref vref 0 V=V(3V3_RF)>2.7 ? %g : 0" % vref, "Rref vref REF_91 %g" % (110 if ref else 1e9))
    for k, (j, n) in enumerate(zip(JACKS, NODES)):
        if volts[k] is not None:
            d.add("Vj%d jx%d 0 %s" % (k, k, volts[k]), "Rj%d jx%d %s 1" % (k, k, j))
        else:
            d.add("Rj%d %s 0 1e12" % (k, j))
        if new:
            opamp(d, "U%d" % k, n, "b%d" % k, "b%d" % k, "3V3_RF", ib=ib, vos=vos)
            d.add("Rs%d b%d a%d %g" % (k, k, k, load[0]), "Cs%d a%d 0 %g" % (k, k, max(load[1], 2e-12)))
        else:
            d.add("Vz%d %s a%d 0" % (k, n, k))
        d.model(".model DADC D(Is=1e-14 N=1.05 Rs=100)")
        d.add("Da%dh a%d 3V3_RF DADC" % (k, k), "Da%dl 0 a%d DADC" % (k, k), "Il%d a%d 0 %g" % (k, k, leak))
    return d


def jack(v, new, vref=2.5):
    """What the firmware makes of it, by ratio to the reference pin (the ADC's full scale)."""
    r = 1.1e6 if new else 1e6
    return (v / vref * 2.5 * (1 / r + 2e-5) - 2.5e-5) * r


def corners():
    print("DC corners, U91's eight taps, everything within its data sheet (resistors 1 %, or R to REF and to ground 0.1 %)")
    for new, leak, ib, vos, t23, name in ((False, 1e-6, 0, 0, .01, "as built, the ADC's +-1 uA (typical, no maximum)"),
                                          (True, 1e-6, 1e-9, 2e-3, .01, "1.1 M and buffer, 1 nA, 2 mV, all 1 %"),
                                          (True, 1e-6, 1e-9, 2e-3, .001, "the same, 0.1 % for the two 100 k")):
        lo, hi = {}, {}
        for vj in (None, 0, 3.3, 25, -25):
            for s in itertools.product((-1, 1), repeat=4):
                tol = {}
                for t in TAPS:
                    tol.update({"R%s1" % t: 1 + .01 * s[0], "R%s2" % t: 1 + t23 * s[1], "R%s3" % t: 1 + t23 * s[2]})
                o = deck("c", new, ["DC %g" % vj if vj is not None else None] * 8, tol, leak * s[3], ib * s[3], vos * s[3]).op()
                a = jack(o["a0"], new, o["ref_91"])
                lo[vj], hi[vj] = min(lo.get(vj, 1e9), a), max(hi.get(vj, -1e9), a)
                if o["a0"] <= 0.0006 or o["a0"] >= o["ref_91"]:
                    hi[vj] = max(hi[vj], 99)
        print("  %-58s" % name, "  ".join("%s: %+.2f %+.2f%s" % ("open" if v is None else "%g V" % v, lo[v] - (1.25 if v is None else v),
              (hi[v] if hi[v] < 99 else float("nan")) - (1.25 if v is None else v), " CLIPS" if hi[v] >= 99 else "") for v in lo))


def powered_off():
    print("25 V at all eight jacks, by supply (rail draws %.0f ohm):" % RAIL_R)
    for new in (False, True):
        for v in (25, -25):
            for what, rail, ref in (("on, reference on", "Vrail 3V3_RF 0 3.3", True), ("on, reference off", "Vrail 3V3_RF 0 3.3", False),
                                    ("unplugged", "Rrail 3V3_RF 0 %g" % RAIL_R, False), ("unplugged, rail draws nothing", "Rrail 3V3_RF 0 1e6", False)):
                o = deck("off", new, ["DC %d" % v] * 8, rail=rail, ref=ref).op()
                n = NODES[0].lower()
                i = (v - o[n]) / (1.1e6 if new else 1e6) - (o[n] - o["ref_91"]) / 1e5 - o[n] / 1e5
                print("  %-9s %+3d V, %-30s tap %+.2f V, ADC pin %+.2f V, into the protection %+.1f uA a jack, rail %.2f V" % (
                    "buffered" if new else "as built", v, what, o[n], o["a0"], i * 1e6, o["3v3_rf"]))


def settling():
    print("A jack goes from open to a level; the firmware's check after 0.5 ms, limit 0.5 V, open 0.95 to 1.55 V:")
    for new, c in ((False, None), (True, None), (True, "10n")):
        for v in (3.3, 12, -5, 25):
            d = deck("s", new, ["PWL(0 1.25 1m 1.25 1.001m %g)" % v] + [None] * 7, c=c)
            r = d.tran(5e-6, 40e-3)
            t, a = r["time"], np.array([jack(x, new, y) for x, y in zip(r["a0"], r["ref_91"])])
            late = [i for i in range(len(t)) if t[i] > 1.001e-3]
            calm = [t[i] for i in late if abs(a[i] - 1.25) < .3 or abs(a[i]) < .5]
            done = [t[i] for i in late if abs(a[i] - v) > .02 * abs(v)]
            print("  %-9s C %-5s to %+5.1f V: taken for empty or harmless until %.2f ms, within 2 %% after %.1f ms" % (
                "buffered" if new else "as built", c or "100n", v, (max(calm) - 1e-3) * 1e3 if calm else 0, (max(done) - 1e-3) * 1e3 if done else 0))


def sampling():
    """The ADC's 25 pF, emptied (est.: to 0 V, the worst) before each sample, closed 2.5 us (est.: one clock) of every 118 us, a frame of
    five bytes at 400 kHz."""
    print("The error the ADC's own sampling makes at an empty jack, conversions one after another:")
    for new, rs, cs in ((False, 0, 0), (True, 100, 1e-9), (True, 100, 0), (True, 1000, 0), (True, 1000, 1e-8), (True, 1000, 1e-7), (True, 2200, 1e-7)):
        d = deck("k", new, [None] * 8, load=(rs, cs))
        d.model(".model SWS SW(Vt=0.5 Vh=0.1 Ron=500 Roff=1e11)")
        d.add("Sa a0 cs p1 0 SWS", "Cs_ cs 0 25p", "Sb cs 0 p2 0 SWS", "Vp1 p1 0 PULSE(0 1 100u 10n 10n 2.5u 118u)",
              "Vp2 p2 0 PULSE(0 1 50u 10n 10n 5u 118u)")
        r = d.tran(2e-7, 8e-3, most=2e-7)
        t, cap, p1, ref = r["time"], r["cs"], r["p1"], r["ref_91"]
        ends = [i for i in range(1, len(t)) if p1[i - 1] > .9 and p1[i] <= .9]
        e = [jack(cap[i], new, ref[i]) - 1.25 for i in ends]
        k = [i for i in range(len(t)) if t[ends[20]] - 2.6e-6 < t[i] < t[ends[20]]]
        w = np.array([jack(cap[i], new, ref[i]) for i in k])
        bad = np.array([t[i] - t[k[0]] for i in k])[abs(w - w[-1]) > .012]
        print("  %-28s at the jack: 1st %+.3f V, 4th %+.3f, 64th %+.3f; sample steady within %.1f us" % (
            "buffer, %d ohm, %g nF" % (rs, cs * 1e9) if new else "as built", e[0], e[3], e[63], max(bad) * 1e6 if len(bad) else 0))


def stability():
    print("The buffer's overshoot to a 0.5 V step, by what hangs on it:")
    for rs, cs in ((0, 0), (0, 25e-12), (0, 1e-9), (100, 1e-9), (1000, 1e-9), (1000, 1e-8), (1000, 1e-7), (2200, 1e-7)):
        d = DK.Deck("st")
        d.add("Vr v 0 3.3", "Vi i 0 PULSE(1 1.05 5u 10n 10n 1)")
        opamp(d, "X", "i", "o", "o", "v")
        d.add("Rs o a %g" % max(rs, 1e-3), "Cl a 0 %g" % max(cs, 1e-15))
        r = d.tran(2e-8, 600e-6 if cs > 1e-8 else 60e-6)
        print("  %4d ohm, %6.0f pF: %.0f %%" % (rs, cs * 1e12, 100 * (max(r["o"]) - 1.05) / .05))


if __name__ == "__main__":
    for f in (corners, powered_off, settling, sampling, stability):
        if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]:
            f()
