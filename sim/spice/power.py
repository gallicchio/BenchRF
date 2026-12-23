#!/usr/bin/env python3
"""power.py - the USB's 5 V: plug-in, unplugging and shorts, the three regulators, the LEDs' rail.
   python3 sim/spice/power.py [ldo leds inrush collapse margin steps]"""
import re
import sys

import numpy as np

import deck as DK
from parts_ic import tps7a20

RAILS = ("VBUS", "VLED", "3V3_D", "3V3_RF", "3V3_S")
# amperes: gen/circuit.py's sum for a self-test is 254 mA in all; how they divide: MAX2871 126 (its data sheet), LEDs 34.5 (24/255 dimmed),
# RF side 45 (two AD8317 at 20 each), the rest the controller. RP2354A at 150 MHz: est.
LOAD = {"3V3_D": 0.045, "3V3_RF": 0.048, "3V3_S": 0.0, "VLED": 0.0345}


def new():
    """Does the netlist have the resistor and the Schottky diode that these simulations asked for?"""
    return "USB_5V" in DK.Deck("").nets


def jack5():
    """The net at the USB connector."""
    return "USB_5V" if new() else "VBUS"


def board(title, load=None, syn=False, bleed=None, c906=None, left=None, discharge=False, m7=1.0, schottky=False):
    """Every capacitor, resistor and diode between the 5 V and 3.3 V rails from the netlist, the three regulators, and what each rail draws."""
    load = dict(LOAD, **(load or {}))
    if syn:
        load["3V3_S"] = 0.126
    d = DK.Deck(title, values={"C906": c906} if c906 else None)
    if schottky:                                        # a change that is not in the netlist: a Schottky diode before the three regulators
        for r in ("U2", "U3", "U4", "C21", "C31", "C41"):
            d.comps[r]["pins"] = {p: ("VIN" if n == "VBUS" else n) for p, n in d.comps[r]["pins"].items()}
        d.add(".model DSCH D(Is=1e-6 N=1.05 Rs=0.12 Cjo=100p)", "Dsch VBUS VIN DSCH", "Cvin VIN 0 1n")      # 0.36 V at 0.3 A: an SS14's class, est.
    old = dict(DK.C_MODEL)
    if left:
        for k, v in DK.C_MODEL.items():
            DK.C_MODEL[k] = v[:3] + (left,) if v[0] >= 9e-8 else v
    if m7 != 1:
        DK.D_MODEL["M7"] = (".model DM7 D(Is=%g N=1.9 Rs=0.03 Cjo=30p Tt=4u BV=1000)" % (6e-9 * m7), "DM7")
    rails = set(RAILS) | {"GND", "VIN", "USB_5V", "5V_REG"}
    for ref, c in d.comps.items():
        if re.match(r"(C|R|D)\d", ref) and len(c["pins"]) == 2 and set(c["pins"].values()) <= rails:
            d.part(ref, simple=True)
    DK.C_MODEL.update(old)
    DK.D_MODEL["M7"] = (".model DM7 D(Is=6e-9 N=1.9 Rs=0.03 Cjo=30p Tt=4u BV=1000)", "DM7")
    for u in ("U2", "U3"):
        tps7a20(d, u, discharge=discharge)
    d.add("Ven SYN_PWR_EN 0 %g" % (3.3 if syn else 0))
    tps7a20(d, "U4", discharge=discharge)
    for r, i in load.items():
        n = DK.san(r)                                   # a chip's current falls away below about 2 V
        d.add("B_load_%s %s 0 I=%g*min(max(V(%s)-0.7,0)/1.3,1)" % (r, n, i, n), "Rl_%s %s 0 1e6" % (r, n))
    if bleed:
        d.add("Rbleed VLED 0 %g" % bleed)
    return d


def ldo():
    print("The regulator's model against its data sheet:")
    for i, vin in ((1e-3, 5), (.3, 5), (.3, 3.3)):
        d = DK.Deck("ldo")
        d.add("Vb %s 0 %g" % (d.pin("U2", 1), vin), "Ve en 0 5", "Co 3V3_D 0 8u", "Bl 3V3_D 0 I=%g*min(max(V(3V3_D)/2,0),1)" % i)
        tps7a20(d, "U2", en="en")
        r = d.tran(5e-6, 6e-3)
        o = r["3v3_d"][-1]
        print("  IN %.1f V, %3.0f mA: OUT %.3f V%s" % (vin, i * 1e3, o, "  (dropout %.0f mV; data sheet 145 at most at 300 mA)" % (1e3 * (vin - o)) if vin < 3.5 else ""))


def leds():
    print("VLED behind D100, no light, 23 LEDs at 0 to 1 uA each; the diode's current at a voltage 1/10, 1 and 10 times the usual, 0 to 85 C:")
    for bleed in ("R1000",) if new() else (None, 10e3, 4700, 2200, 1000):
        out = []
        for idark in (0.1e-6, 23e-6):
            for k in (.1, 1, 10):
                for temp in (0, 25, 60, 85):
                    d = DK.Deck("leds")
                    d.add("Vb VBUS 0 5.5", "Id VLED 0 %g" % idark)
                    DK.D_MODEL["M7"] = (".model DM7 D(Is=%g N=1.9 Rs=0.03 XTI=3 EG=1.11)" % (6e-9 * k), "DM7")
                    d.part("D100")
                    if bleed == "R1000":
                        d.part("R1000")
                    elif bleed:
                        d.add("Rb VLED 0 %g" % bleed)
                    d.add(".temp %d" % temp)
                    out.append((d.op()["vled"], idark, k, temp))
        w = max(out)
        print("  bleed %-6s VLED at most %.2f V (limit 5.30) at %g uA, diode x%g, %d C; usual diode at 25 C %.2f V" % (
            bleed or "none", w[0], w[1] * 1e6, w[2], w[3], [o[0] for o in out if o[1] > 1e-6 and o[2] == 1 and o[3] == 25][0]))
    for vb, i in ((4.5, .078), (4.5, .0345), (4.75, .078)):
        d = DK.Deck("low")
        d.add("Vb VBUS 0 %g" % vb, "Id VLED 0 %g" % i)
        DK.D_MODEL["M7"] = (".model DM7 D(Is=6e-10 N=1.9 Rs=0.03)", "DM7")
        d.part("D100")
        v = d.op()["vled"]
        L = sum(t["length"] / t["w"] for t in DK.copper().nets["VLED"]["tracks"] if t["layer"] == "In2.Cu")
        print("  VBUS %.2f V, %.0f mA of light: VLED %.2f V, less %.0f mV at most along its track (limit 3.3)" % (vb, i * 1e3, v, 1e3 * i * L * 1.72e-5 / .0152))


def plug(kw, volts=5.25, rc=0.15, lc=0.6e-6, series=0, tvs=True, stop=60e-6, damp=None):
    d = board("inrush", **kw)
    d.add("Vh h 0 %g" % volts, "Rh h h1 0.05", "Ch h1 0 120u IC=%g" % volts, "Sp h1 c1 on 0 SWP", ".model SWP SW(Vt=0.5 Vh=0.1 Ron=0.02 Roff=1e9)",
          "Von on 0 PULSE(0 1 10u 0.1u 1u 1)", "Rc c1 c2 %g" % (rc + series), "Lc c2 c3 %g" % lc, "Vm c3 %s 0" % jack5(), "Rv VBUS 0 1e5")
    if tvs:                                             # D51, USBLC6-2: 6 V at least at 1 mA, 12 V at most at 1 A: est. 6.5 V and 3 ohm
        d.add(".model DTVS D(Is=1e-14 BV=6.5 IBV=1m Rs=3)", "Dtvs 0 VBUS DTVS")
    if damp:
        d.add("Rda VBUS da %g" % damp[0], "Cda da 0 %g" % damp[1])
    return d.tran(2e-7, stop, most=5e-8 if stop < 1e-4 else 5e-7, uic=True)


def inrush():
    print("Plugging in: a hub's 120 uF, a metre of cable (0.15 ohm there and back, 0.6 uH, est.), 5.25 V:")
    for what, kw, series in (("as in the netlist, as marked", dict(left=1), 0), ("as in the netlist, as at 5 V", {}, 0)) if new() else (("as built, capacitors as marked", dict(left=1), 0), ("as built, as they are at 5 V", {}, 0),
                             ("C906 1 uF in place of 4.7", dict(c906="1u", left=1), 0), ("as built, 1 ohm in the 5 V", dict(left=1), 1)):
        r = plug(kw, series=series, stop=4e-3)
        t, i = r["time"], r["vm.i"]
        q = lambda b: np.trapezoid(i[t < b], t[t < b])
        print("  %-34s peak %4.1f A, %.0f uC in the first 50 us (= %.1f uF; USB allows 10 uF, 50 uC); then at most %.0f mA while the regulators start" % (
            what, max(i), 1e6 * q(60e-6), 1e6 * q(60e-6) / 5.25, 1e3 * max(i[t > 150e-6])))
    print("How high VBUS rings (TPS7A20 IN 6.5 V absolute, LEDs 5.3 V), by cable, capacitors as they are at 5 V:")
    for volts, rc, lc, name in ((5.25, .15, .6e-6, "1 m"), (5.5, .15, .6e-6, "1 m, 5.5 V"), (5.5, .08, .3e-6, "0.5 m, thick, 5.5 V"), (5.5, .25, 1.2e-6, "2 m, 5.5 V")):
        print("  %-20s" % name, end="")
        for what, kw in (("as in the netlist", {}),) if new() else (("as built", {}), ("1 ohm in series", dict(series=1)), ("0.47 ohm in series", dict(series=.47)), ("22 uF + 0.33 ohm beside", dict(damp=(.33, 22e-6)))):
            r = plug({}, volts, rc, lc, stop=100e-6, **kw)
            print("  %s: %.2f V, VLED %.2f" % (what, max(r["vbus"]), max(r["vled"])), end="")
            if new():
                print(", regulators' input %.2f" % max(r["5v_reg"]), end="")
        print()


def collapse():
    print("VBUS goes away: how far OUT stands above IN (limit 0.3 V) and what flows back (TI: brief, 5 %% of 300 mA = 15 mA):")
    cases = [("unplugged", "Vh h 0 5", "Sp h VBUS on 0 SWP"),
             ("host switches off, 100 ohm to ground", "Vh h 0 5", "Sp h VBUS on 0 SWP\nVof of 0 PULSE(0 1 1m 1u 1u 1)\nSq VBUS q of 0 SWP\nRq q 0 100"),
             ("falls to 0 in 10 ms", "Vh h 0 PWL(0 5 1m 5 11m 0)", "Rh h VBUS 0.1"),
             ("falls to 0 in 1 ms", "Vh h 0 PWL(0 5 1m 5 2m 0)", "Rh h VBUS 0.1"),
             ("shorted at the far end of a cable", "Vh h 0 PWL(0 5 1m 5 1.001m 0)", "Rh h h2 0.2\nLh h2 VBUS 0.6u"),
             ("shorted at the jack", "Vh h 0 PWL(0 5 1m 5 1.001m 0)", "Rh h VBUS 0.03")]
    for syn, sch in ((False, False), (True, False)) if new() else ((False, False), (True, False), (True, True)):
        if sch:
            print("  with a Schottky diode in the 5 V before the three regulators:")
        for name, a, b in cases:
            d = board("collapse", syn=syn, schottky=sch)
            a, b = (x.replace("VBUS", jack5()) for x in (a, b))
            d.add(a, b, ".model SWP SW(Vt=0.5 Vh=0.1 Ron=0.1 Roff=1e9)", "Von on 0 PULSE(1 0 1m 1u 1u 1)")
            r = d.tran(1e-6, 40e-3, most=5e-6)
            t = r["time"]
            print("  synthesizer %-3s %-37s" % ("on" if syn else "off", name), end="")
            for u, o in (("U2", "3v3_d"), ("U3", "3v3_rf"), ("U4", "3v3_s")):
                if o == "3v3_s" and not syn:
                    continue
                v = r[o] - r["vin" if sch else "5v_reg" if new() else "vbus"]
                k = t > 1e-3
                back = np.where(v > .55, (v - .6) / .15, 0)
                print("  %s %+.2f V" % (u, max(v[k])), end="")
                if max(v[k]) > .3:
                    print(" for %.2f ms" % (1e3 * np.sum(np.diff(t)[(v[1:] > .3) & k[1:]])), end="")
                ir = np.where(v > 0, r[u.lower() + "_h"] * v / .45, 0) + np.maximum(back, 0)
                print(", back %.0f mA" % (1e3 * max(ir[k])), end="")
            print()


def margin():
    """The least voltage at which everything still works: 4.5 V at the connector (USB 2.0: 4.4 at a hub's low-power port), all loads."""
    if not new():
        return
    print("The regulators' margin (limit: 3.35 + 0.145 V at IN; the diode typical, or at its data sheet's 0.6 V at 1 A):")
    for v in (5.0, 4.5, 4.4):
        for bad in (0, .1):
            old = DK.D_MODEL["B5819W"]
            if bad:                                     # 0.6 V at 1 A
                DK.D_MODEL["B5819W"] = (old[0].replace("Rs=0.08", "Rs=0.23"), old[1])
            d = board("margin", syn=True, load={"VLED": .078})
            DK.D_MODEL["B5819W"] = old
            d.add("Vh USB_5V 0 %g" % v)
            r = d.tran(5e-6, 8e-3)
            print("  %.1f V at the connector%s: VBUS %.2f, IN %.2f, 3V3_D %.3f, 3V3_RF %.3f, 3V3_S %.3f V, VLED %.2f, %.0f mA in all" % (
                v, ", diode at its limit" if bad else "", r["vbus"][-1], r["5v_reg"][-1], r["3v3_d"][-1], r["3v3_rf"][-1], r["3v3_s"][-1], r["vled"][-1], -1e3 * r["vh.i"][-1]))


def steps():
    print("A load comes on: the 3.3 V rails' dip (est. loop of 100 kHz; the capacitors as the netlist has them, with what is left at 3.3 V):")
    for rail, i0, i1, what in (("3V3_D", .02, .12, "controller wakes, 100 mA"), ("3V3_RF", .005, .053, "detectors"), ("3V3_S", .01, .136, "synthesizer's VCO and outputs")):
        d = board("step", syn=True, load={rail: i0})
        d.add("Vh %s 0 5" % jack5(), "Is %s 0 PULSE(0 %g 6m 50n 50n 1)" % (DK.san(rail), i1 - i0))
        r = d.tran(1e-6, 8e-3, most=1e-6)
        k = r["time"] > 5.9e-3
        v = r[DK.san(rail).lower()]
        print("  %-7s %-34s dip %.0f mV, then %.3f V" % (rail, what, 1e3 * (v[k][0] - min(v[k])), v[-1]))


if __name__ == "__main__":
    for f in (ldo, leds, inrush, collapse, margin, steps):
        if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]:
            f()
