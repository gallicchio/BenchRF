#!/usr/bin/env python3
"""i2c.py - the I2C lines as laid, by pull-up. Fast mode: 300 ns at most from 0.3 to 0.7 of the supply, 0.4 V at most at 3 mA.
   python3 sim/spice/i2c.py"""
import numpy as np

import deck as DK

# input and output capacitance: ADS7828's data sheet gives none, TMP117's none, RP2350's none: est. 5 pF usual, 10 at most (the bus standard's limit)
PIN = {"usual": 5e-12, "most": 10e-12}
SINK = {"usual": 50, "weakest": 133}                    # 0.4 V at 3 mA, the least that the data sheets promise


def run(net, ohm, cpin, ron, leak):
    d = DK.Deck("i2c")
    d.copper(net, longest=10)
    r = d.ref_of(net, "R")[0][0]
    d.comps[r]["value"] = ohm
    d.part(r)
    n = 0
    for u, p in d.ref_of(net, "U"):
        d.add("C_%s_%s %s 0 %g" % (u, p, d.pin(u, p), cpin), "I_%s_%s %s 0 %g" % (u, p, d.pin(u, p), leak))
        n += 1
    d.add("Vr 3V3_RF 0 3.3").level(net, 3.3 - n * leak * DK.ohms(ohm))
    mcu = d.pin("U1", [p for u, p in d.nets[net] if u == "U1"][0])
    d.model(".model SWD SW(Vt=0.5 Vh=0.1 Ron=%g Roff=1e9)" % ron)
    d.add("Sd %s 0 g 0 SWD" % mcu, "Vg g 0 PULSE(1 0 0.1u 5n 5n 1.2u 2.5u)")
    far = [d.pin(u, p).lower() for u, p in d.ref_of(net, "U")]
    o = d.tran(1e-9, 2.6e-6, most=5e-9, want=far, options="method=trap reltol=3e-3 trtol=7")
    t = o["time"]
    rise = max(DK.crossing(t, o[f], .7 * 3.3) - DK.crossing(t, o[f], .3 * 3.3) for f in far)
    k = t < 1.3e-6
    return rise, max(o[f][0] for f in far), min(max(o[f][k]) for f in far), min(min(o[f][(t > 1.3e-6)]) for f in far), n


print("I2C at 400 kHz (limits: 300 ns; low under 0.4 V; high over 2.31 V at 1.2 us of high):")
for net in ("SCL", "SDA"):
    print("  %s: %.0f mm of copper, %.0f pF" % (net, sum(t["length"] for t in DK.copper().nets[net]["tracks"]), DK.copper() and DK.Deck("").lumped(net) * 1e12))
    for ohm in ("4k7", "3k3", "2k2", "1k5"):
        out = []
        for name, c, ron, leak in (("usual", PIN["usual"], SINK["usual"], 0), ("worst", PIN["most"], SINK["weakest"], 10e-6)):
            rise, low, high, under, n = run(net, ohm, c, ron, leak)
            out.append("%s parts: rises in %3.0f ns, low %.2f V, high %.2f V" % (name, rise * 1e9, low, high))
        print("    %s: %s" % (ohm, ";  ".join(out)))
