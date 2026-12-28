#!/usr/bin/env python3
"""inout.py - the trigger jacks with a metre of cable, the flash's lines, the detectors' outputs into the ADC, the crystal's load.
   python3 sim/spice/inout.py [trigger_in trigger_out flash detectors crystal]"""
import sys

import numpy as np

import deck as DK
from chain import DRIVE, FAST                                        # noqa: E402

# SN74LVC2G17 at 3.3 V: input -0.5 to 6.5 V absolute, no diode to its supply; thresholds 1.3 to 2.0 V up, 0.8 to 1.3 down; 4 pF (est.). Its output: 24 mA at 0.55 V, so about 20 ohm; 1.5 ns edges (est.)
def coax(d, a, b, name="k", n=10):
    """A metre of 50 ohm cable, 5 ns, in ten sections with inductance at both ends."""
    for i in range(n):
        p, q = a if i == 0 else "%s%d" % (name, i), b if i == n - 1 else "%s%d" % (name, i + 1)
        d.add("L%sa%d %s %sm%d 12.5n" % (name, i, p, name, i), "C%s%d %sm%d 0 10p" % (name, i, name, i), "L%sb%d %sm%d %s 12.5n" % (name, i, name, i, q))


def trigger_in():
    print("TRIG IN through a metre of cable (74LVC2G17's input: 6.5 V absolute, up at 1.3 to 2.0 V, down at 0.8 to 1.3; D41 begins at 6 V at the least):")
    for vcc, what in ((3.3, "3.3 V"), (5.0, "5 V")):
        for rs, edge, name in ((50, 1e-9, "50 ohm generator"), (10, 1e-9, "10 ohm logic, 1 ns"), (25, 3e-9, "25 ohm logic, 3 ns")):
            for extra in (0, 22e-12):
                d = DK.Deck("trig")
                d.parts("TRIG_J", "TRIG_B", simple=True)
                d.add("Vs s 0 PULSE(0 %g 10n %g %g 100n 1)" % (vcc, edge, edge), "Rs s a %g" % rs)
                coax(d, "a", "TRIG_J")
                d.add("Cin TRIG_B 0 %g" % (4e-12 + extra + d.lumped("TRIG_B")), "Cj TRIG_J 0 %g" % (1e-12 + d.lumped("TRIG_J")))
                r = d.tran(2e-10, 250e-9, most=5e-10, options=FAST)
                t, j, b = r["time"], r["trig_j"], r["trig_b"]
                ups = np.sum((b[:-1] < 1.6) & (b[1:] >= 1.6))
                k = (t > 40e-9) & (t < 108e-9)
                # after the rising edge: does it fall back to the lower threshold?
                first = np.argmax(b > 2.0)
                dip = min(b[first:np.argmax(t > 108e-9)])
                k2 = np.argmax(t > 112e-9) + np.argmax(b[np.argmax(t > 112e-9):] < 0.8)
                bump = max(b[k2:]) if k2 < len(b) else 0
                print("  %s%-5s from %-20s jack %+.1f to %+.1f V, buffer's pin %+.2f to %+.2f V; counts %d edge%s; after the edges it returns to %.2f and %.2f V%s" % (
                    "with 22 pF at the pin: " if extra else "", what, name, min(j), max(j), min(b), max(b), ups, "s" * int(ups != 1), dip, bump, "   OVER 6.5 V" if max(b) > 6.5 else ""))


def trigger_out():
    print("TRIG OUT through a metre of cable:")
    for name, load in (("50 ohm", "Rl e 0 50"), ("scope, 1 Mohm 15 pF", "Rl e 0 1e6\nCl e 0 15p"), ("nothing", "Rl e 0 1e9"), ("shorted", "Rl e 0 0.01")):
        d = DK.Deck("trigo")
        d.parts("TRIG_O", simple=True)
        d.add("Vs s 0 PULSE(0 3.3 10n 1.5n 1.5n 100n 1)", "Rs s TRIG_Y 20", load, "Cj TRIG_O 0 1p", "Vm TRIG_O jm 0")
        coax(d, "jm", "e")
        r = d.tran(2e-10, 250e-9, most=5e-10, options=FAST)
        e, t = r["e"], r["time"]
        k = (t > 60e-9) & (t < 105e-9)
        print("  into %-20s far end %.2f V, at most %.2f, at least %.2f; jack %.2f V; %.0f mA at most" % (name, np.median(e[k]), max(e), min(e), max(r["trig_o"]), 1e3 * max(abs(r["vm.i"]))))
    # 5 V put on TRIG OUT by mistake, with the board on and off
    for v in (5, -5, 12):
        d = DK.Deck("trigo5")
        d.parts("TRIG_O", simple=True)
        d.add("Vx x 0 %g" % v, "Rx x TRIG_O 0.1", "Rs TRIG_Y 0 20")
        o = d.op()
        print("  %+d V on TRIG OUT by mistake, output low: %.0f mA into the buffer (50 at most), %.0f mW in R904 (its size: 63 to 100)" % (
            v, 1e3 * abs(o["trig_y"]) / 20, 1e3 * (o["trig_o"] - o["trig_y"]) ** 2 / 49.9))


def flash():
    print("The flash's lines at 18.75 MHz (W25Q128JV: 0.7 and 0.3 of the supply; -0.6 to 3.7 V, for under 20 ns -2 to 5.3 V; pins 6 pF at most):")
    for net, src, far in (("FL_SCK", "U1", "U94"), ("FL_MOSI", "U1", "U94"), ("FL_CS_N", "U1", "U94"), ("FL_MISO", "U94", "U1")):
        out = []
        for corner in ("fast", "usual"):
            ron, tr = DRIVE[corner]
            d = DK.Deck(net)
            d.copper(net, longest=3)
            p = {u: q for u, q in d.nets[net]}
            d.add("Vs s 0 PULSE(0 3.3 5n %g %g 26n 53n)" % (tr / .8, tr / .8), "Rs s %s %g" % (d.pin(src, p[src]), ron),
                  "Cf %s 0 6p" % d.pin(far, p[far]), "Cs %s 0 5p" % d.pin(src, p[src]))
            r = d.tran(1e-10, 60e-9, most=2e-10, options=FAST, want=[d.pin(far, p[far])])
            v, t = r[d.pin(far, p[far]).lower()], r["time"]
            out.append("%s driver %.2f to %.2f V, delay %.1f ns" % (corner, min(v), max(v), 1e9 * (DK.crossing(t, v, 1.65) - 5e-9 - tr / 1.6)))
        print("  %-8s %3.0f mm: %s" % (net, sum(x["length"] for x in DK.copper().nets[net]["tracks"]), ";  ".join(out)))


def detectors():
    print("The detectors into the ADC (1 k and 10 nF, no buffer; the ADC's 25 pF emptied before each of 64 conversions, 118 us apart):")
    for net in ("DET_METER", "DET_SOURCE", "V_SYN", "V_USB"):
        for v in (0.5, 1.4) if net.startswith("DET") else (1.65,):
            d = DK.Deck(net)
            d.parts(net, simple=True)
            for r, p in d.nets[net]:
                if r[0] == "R":
                    o = [n for n in d.comps[r]["pins"].values() if n != net][0]
                    if o != "GND" and "V%s" % o not in d.done:
                        d.done.add("V%s" % o)
                        k = {"V_SYN": 3.3, "V_USB": 5.0}.get(net, v)
                        d.add("Vsrc%s %s 0 %g" % (r, DK.san(o), k))
            d.model(".model SWS SW(Vt=0.5 Vh=0.1 Ron=500 Roff=1e11)")
            d.add("Sa %s cs p1 0 SWS" % net, "Cs_ cs 0 25p", "Sb cs 0 p2 0 SWS", "Vp1 p1 0 PULSE(0 1 100u 10n 10n 2.5u 118u)", "Vp2 p2 0 PULSE(0 1 50u 10n 10n 5u 118u)")
            r = d.tran(2e-7, 8e-3, most=5e-7)
            t, cap, p1 = r["time"], r["cs"], r["p1"]
            ends = [i for i in range(1, len(t)) if p1[i - 1] > .9 and p1[i] <= .9]
            true = r[net.lower()][0]
            e = [1e3 * (cap[i] - true) for i in ends]
            print("  %-10s at %.2f V: reads %.1f mV low the first time, %.1f the fourth, %.1f the 64th%s" % (
                net, true, -e[0], -e[3], -e[63], " = %.2f dB at 22 mV/dB" % (-e[63] / 22) if net.startswith("DET") else " (%.0f mV of the supply)" % (-e[63] * {"V_SYN": 2, "V_USB": 3}[net])))
    d = DK.Deck("det")
    d.parts("DET_METER", simple=True)
    src = [n for r, p in d.nets["DET_METER"] if r[0] == "R" for n in d.comps[r]["pins"].values() if n != "DET_METER"][0]
    d.add("Vs %s 0 PWL(0 0.5 1u 0.5 1.02u 1.4)" % src)
    r = d.tran(1e-7, 2e-4, most=2e-7)
    v = r["det_meter"]
    print("  a step of 40 dB is within 0.1 dB (2 mV) after %.0f us; 1 MHz ripple goes down %.0f dB" % (1e6 * (r["time"][np.nonzero(abs(v - 1.4) > 2e-3)[0][-1]] - 1e-6), 20 * np.log10(2 * np.pi * 1e6 * 1e3 * 1e-8)))


# name, R1 at most, C0 at most, the load it is made for, the power it stands: the makers' data sheets, read 2026-12-27
CRYSTALS = (("Starwave X322541201210A, on the board", 65, 1.3e-12, 12e-12, 100), ("Abracon ABM8-272-T3, Raspberry Pi's", 50, 3e-12, 10e-12, 200),     # Starwave: C0 and the power are typical
            ("JWT CF4012M00010", 80, 3e-12, 10e-12, 300), ("Yajingxin TXM12M...22CBCDO, 9 pF", 60, 3e-12, 9e-12, 100))


def crystal():
    """What each crystal asks of the RP2350's amplifier, on this board's copper. The loop is solved linearly: pin, 1 k, load, crystal, load."""
    d = DK.Deck("")
    c1 = 15e-12 + d.lumped("XIN") + 3e-12                 # a pin's 3 pF: est.
    c2 = 15e-12 + d.lumped("XO_12") + 1e-12
    cl = c1 * c2 / (c1 + c2)
    print("The crystal: %.1f pF at XIN, %.1f at the other end, so %.1f pF of load; 10 pF asked. RP2350's data sheet gives no transconductance and no gain,\n"
          "  so only the comparison with Raspberry Pi's own crystal in the same circuit says something." % (c1 * 1e12, c2 * 1e12, cl * 1e12))

    def loop(r1, c0, made, ro, cm=4e-15):                 # cm: est. for a 12 MHz crystal of this size
        fs = 12e6 / np.sqrt(1 + cm / (c0 + made))
        f = np.linspace(12e6 * (1 - 3e-4), 12e6 * (1 + 6e-4), 900001)
        w = 2 * np.pi * f
        zm = r1 + 1j * (w / (cm * (2 * np.pi * fs) ** 2) - 1 / (w * cm))
        zin, zout = 1 / (1j * w * c1), 1 / (1j * w * c2)
        arm = 1 / (1 / zm + 1j * w * c0) + zin
        z = zout * arm / (zout + arm)
        h1 = z / (z + 1e3 + ro)
        h = h1 * zin / arm
        k = np.nonzero((h.imag[:-1] * h.imag[1:] <= 0) & (h.real[:-1] < 0))[0]
        k = k[np.argmax(abs(h[k]))]
        i = abs(h1[k] * (1 - zin[k] / arm[k]) / zm[k]) * 3.3 * 2 / np.pi          # the pin swings from rail to rail, a square wave: the most it can
        return 1 / abs(h[k]), 1e6 * (f[k] / 12e6 - 1), 1e6 * i ** 2 / 2 * r1

    w = 2 * np.pi * 12e6
    first = None
    for name, r1, c0, made, stands in CRYSTALS:
        gm = 1e3 * r1 * (1 + c0 / cl) ** 2 * w ** 2 * c1 * c2
        a, b = loop(r1, c0, made, 0), loop(r1, c0, made, 3e3)
        print("  %-37s %.2f mA/V to start, or a gain of %.2f to %.2f through the 1 k (amplifier of 0 to 3 k); %+.0f ppm; at most %.0f uW of the %d it stands; an average one (a third of the resistance) %.0f"
              % (name + ":", gm, a[0], b[0], a[1], max(a[2], b[2]), stands, loop(r1 / 3, 1.5e-12, made, 0)[2]))
        first = first or (gm, a[0], b[0], a[2] / stands)
        if name.startswith("Abracon"):
            print("    so the one on the board asks for %+.0f %% of transconductance and %+.0f to %+.0f %% of gain, and is driven to %.2f of its limit where this one is to %.2f"
                  % (100 * (first[0] / gm - 1), 100 * (first[1] / a[0] - 1), 100 * (first[2] / b[0] - 1), first[3], a[2] / stands))


if __name__ == "__main__":
    for f in (trigger_in, trigger_out, flash, detectors, crystal):
        if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]:
            f()
