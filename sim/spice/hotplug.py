#!/usr/bin/env python3
"""hotplug.py - DC on a jack: what the 10 nF blocking capacitor lets through to the switch, plugged in live or switched on slowly.
   python3 sim/spice/hotplug.py

Limits (PE42482, figure 2, at 10 MHz, as peak volts in 50 ohm): 7.9 V recommended and 12.6 V absolute through the switch; 2.7 and 3.3 V into
a terminated port. How long a pulse the chip stands above them pSemi does not say; its ESD rating is 1000 V HBM (0.67 A for 150 ns)."""
import numpy as np

import deck as DK

ABS_THRU, ABS_TERM = 12.6, 3.35
SOURCES = {"lab supply, 1 m of coax": ("T", 0.05), "50 ohm source behind a bias tee, 1 m of coax": ("T", 50), "supply on 30 cm of wire": ("L", 0.05)}


def run(volts, source, load, diode="ESD103-B1", ramp=None, bleed=None):
    d = DK.Deck("hot")
    if diode not in ("ESD103-B1",):
        d.comps["D1"]["value"] = diode
    d.part("C1201")                                     # BJ1 to the switches' side
    inner = [n for n in d.comps["C1201"]["pins"].values() if n != "BJ1"][0]
    esd = [r for r, p in d.nets[inner] if r[0] == "D"][0]
    d.part(esd)
    d.parts("BJ1", d.comps["R8011"]["pins"]["2"], simple=True, but=("C1201",))      # the tap, without which the jack floats up before the plug
    d.add("Vref REF_91 0 2.5", "Rin %s 0 1e10" % inner, "Csw %s 0 1p" % inner)
    if bleed:
        d.add("Rbl %s 0 %g" % (inner, bleed))
    kind, rs = SOURCES[source]
    if ramp:
        d.add("Vs s 0 PWL(0 0 1u 0 %g %g)" % (1e-6 + ramp, volts), "Rs s BJ1 %g" % max(rs, 1))
    else:
        d.model(".model SWP SW(Vt=0.5 Vh=0.1 Ron=0.05 Roff=1e13)")
        d.add("Vs s 0 %g" % volts, "Rs s c0 %g" % rs, "Vg g 0 PULSE(0 1 20n 0.3n 1n 1)", "Sp c1 BJ1 g 0 SWP")
        if kind == "T":                                 # a metre of coax, 5 ns and 0.1 ohm, as ten sections: ngspice's own line never ends
            for i in range(10):                         # inductance at both ends: a capacitor at the plug would hit the jack without the 50 ohm
                a, b = "c0" if i == 0 else "k%d" % i, "c1" if i == 9 else "k%d" % (i + 1)
                d.add("Lc%d %s m%d 12.5n" % (i, a, i), "Cc%d m%d 0 10p" % (i, i), "Ld%d m%d n%d 12.5n" % (i, i, i), "Rc%d n%d %s 0.01" % (i, i, b))
        else:
            d.add("Lc c0 c1 0.3u")
        d.add("Rcc c1 0 1e9")
    if load == "terminated":
        d.add("Rl %s 0 50" % inner)
    elif load == "OPEN standard":
        d.add("Cl %s 0 2p" % inner)
    elif load == "route to another jack, open":        # the other jack's own capacitor and its tap
        d.add("Rsw %s i2 3" % inner, "C2 i2 j2 10n", "Rt j2 t2 1.1meg", "Vt t2 0 1.25", "Cj j2 0 3p")
    elif load == "route to a 50 ohm instrument":
        d.add("Rsw %s i2 3" % inner, "C2 i2 j2 10n", "Rl2 j2 0 50")
    r = d.tran(1e-10 if not ramp else ramp / 500, 6e-6 if not ramp else ramp * 3, most=2e-9 if not ramp else ramp / 200, options="method=trap reltol=3e-3 trtol=7")
    t, v = r["time"], np.abs(r[inner.lower()])
    over = lambda x: float(np.sum(np.diff(t)[v[1:] > x]))
    return max(v), over(ABS_THRU), over(ABS_TERM), np.trapezoid(v ** 2 / 50, t) * 1e6 if load == "terminated" else None


def main():
    print("Plugged in live: peak at the switch, how long over its 12.6 V (through) and 3.35 V (terminated) absolute ratings:")
    for diode in ("ESD103-B1", "PESD5V0R1BSF"):
        print(" diode %s" % diode)
        for volts in (5, 12, 25):
            for source in SOURCES:
                out = []
                for load in ("terminated", "OPEN standard", "route to another jack, open", "route to a 50 ohm instrument"):
                    p, a, b, e = run(volts, source, load, diode)
                    out.append("%s %.1f V (%.0f, %.0f ns)" % (load, p, a * 1e9, b * 1e9) + (" %.1f uJ" % e if e else ""))
                print("  %2d V, %-46s %s" % (volts, source, ";  ".join(out)))
    print("Connected first, then switched on, by how fast the supply rises; and with a resistor from the switches' side to ground:")
    for bleed in (None, 47e3, 10e3):
        for ramp in (1e-5, 1e-3, 2e-2):
            print("  %-9s 25 V in %5.2f ms: %s" % ("%d k:" % (bleed / 1e3) if bleed else "as built:", ramp * 1e3, ";  ".join("%s %.2f V" % (
                l, run(25, "lab supply, 1 m of coax", l, ramp=ramp, bleed=bleed)[0]) for l in ("terminated", "OPEN standard", "route to another jack, open", "route to a 50 ohm instrument"))))


if __name__ == "__main__":
    main()
