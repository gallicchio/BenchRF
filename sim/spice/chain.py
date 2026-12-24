#!/usr/bin/env python3
"""chain.py - the shift registers' lines as laid, from the controller's 3V3_D into parts on 3V3_RF.
   python3 sim/spice/chain.py [rails dead talk skew edges [SR_CLK ...]]"""
import math
import re
import sys

import numpy as np

import deck as DK

# the controller's output, 4 mA drive and slow slew as the SDK leaves them: 0.5 V at most at 4 mA is 125 ohm; typical and fast est.
DRIVE = {"fast": (25, 1e-9), "usual": (45, 2.5e-9), "slow": (110, 5e-9)}
CI = 3.5e-12                                        # 74HC595: typical; no maximum given
FAST = "method=trap reltol=3e-3 trtol=7"            # ten times quicker than the default, the same within 0.01 V
# PE43711 (U61, U62): low under 0.6 V, high over 1.17 V, -0.3 to 3.6 V at most at a pin; its capacitance is not given: est. 5 pF, no clamps assumed
ATT = ("RF_CLK", "RF_DAT", "ATT1_LE", "ATT2_LE")
LINES = ("SR_CLK", "SR_LATCH", "SR_OE_N")


def series_of(d, net):
    """The resistor between the controller and this net, from the netlist: its name, or None."""
    for r, p in d.nets[net]:
        if re.match(r"R\d", r):
            o = [n for n in d.comps[r]["pins"].values() if n != net]
            if o and any(q == "U1" for q, _ in d.nets[o[0]]) and o[0] not in ("GND", "3V3_D", "3V3_RF"):
                return r
    return None


def loads(d, net, c=CI, skip=()):
    """Every input on the net: its capacitance and its diodes to its own supply."""
    d.model(".model DCL D(Is=1e-14 N=1.05 Rs=25)")
    out = []
    for r, p in d.nets[net]:
        if r[0] == "U" and r not in ("U1",) + tuple(skip):
            n = d.pin(r, p)
            if d.comps[r]["value"] == "PE43711":
                d.add("Ci_%s_%s %s 0 5p" % (r, p, n))
                out.append((r, p, n.lower()))
                continue
            d.add("Ci_%s_%s %s 0 %g" % (r, p, n, c), "Dh_%s_%s %s 3V3_RF DCL" % (r, p, n), "Dl_%s_%s 0 %s DCL" % (r, p, n))
            out.append((r, p, n.lower()))
    return out


def line(net, corner, rs=None, c=CI, fall=False):
    d = DK.Deck("%s %s" % (net, corner), values=None)
    ron, tr = DRIVE[corner]
    r = series_of(d, net)
    mcu = [n for n in d.comps[r]["pins"].values() if n != net][0] if r else net
    d.copper(net, longest=8)
    if r:
        d.copper(mcu)
        if rs is not None:
            d.done.add(r)
            d.add("R%s %s %s %g" % (r, d.pin(r, 1), d.pin(r, 2), max(rs, 0.1)))      # ngspice makes 0 a milliohm, and rounding a current of 0.7 mA
        else:
            d.part(r)
    if net == "SR_OE_N":
        d.part("R701")
    pin = [p for q, p in d.nets[mcu] if q == "U1"][0]
    src = d.pin("U1", pin)
    if not r and rs:
        d.add("Rx src2 %s %g" % (src, rs))
        src = "src2"
    a, b = (3.3, 0) if fall else (0, 3.3)
    d.add("Vrf 3V3_RF 0 3.3", "Vs s 0 PWL(0 %g 5n %g %g %g)" % (a, a, 5e-9 + tr / .8, b), "Rs s %s %g" % (src, ron), "Cp %s 0 3p" % src)
    L = loads(d, net, c)
    low = 3.3 * (ron + (rs or 0)) / (4700 + ron + (rs or 0)) if net == "SR_OE_N" else 0      # R701 pulls it up
    return d.level(net, a or low, tol=.03), L


def judge(t, v, fall, lo=.99, hi=2.31, near=(1.45, 1.85)):
    """-> delay through 1.65 V; time between the guaranteed levels (lo and hi); the largest step back between them, whatever the input's
    threshold is; the same within near, where the thresholds of usual parts lie (74HC595: 0.47 to 0.53 of the supply, +-0.1 V); how long that
    lasts; how far beyond the rail it goes."""
    w = 3.3 - v if fall else v
    if fall:
        lo, hi, near = 3.3 - hi, 3.3 - lo, (3.3 - near[1], 3.3 - near[0])
    out = [DK.crossing(t, w, 1.65) - 5e-9, DK.crossing(t, w, hi) - DK.crossing(t, w, lo)]
    for a, b in ((lo, hi), near):
        c = np.clip(w, a, b)
        back = np.maximum.accumulate(c) - c
        out.append(np.max(back))
    k = back > .05
    out.append(np.sum(np.diff(t)[k[1:]]))
    return out + [np.max(w) - 3.3]


def edges(nets=LINES + ATT + ("SR_DAT",)):
    print("Every load of each line, both edges, the worst of them (74HC595: high from 2.31 V, low to 0.99 V, at most 139 ns a volt between; PE43711: 1.17 and 0.6 V, at most 3.6 V):")
    for net in nets:
        for corner, values in (("fast", (0, 33, 47, 68, 100, 150, 220, 330)), ("usual", (0, 33, 100, 220, 330)), ("slow", (33, 100, 330))):
            for rs in values:
                res = []
                for fall in (False, True):
                    d, L = line(net, corner, rs, fall=fall)
                    r = d.tran(2e-10, 60e-9 + 1.2e-9 * rs, most=2e-10, want=[n for _, _, n in L], options=FAST)
                    band = dict(lo=.6, hi=1.17, near=(.6, 1.17)) if net in ATT else {}
                    res += [[u] + judge(r["time"], r[n], fall, **band) for u, _, n in L]
                w = lambda k, f: f(x[k] for x in res)
                print("  %-8s %-5s driver, %3d ohm: arrives %4.1f to %4.1f ns, passes the band in %4.1f ns at most; steps back in it %.2f V, near the usual threshold %.2f V for %.1f ns; %.2f V beyond the rail%s%s" % (
                    net, corner, rs, 1e9 * w(1, min), 1e9 * w(1, max), 1e9 * w(2, max), w(3, max), w(4, max), 1e9 * w(5, max), w(6, max),
                    "   MAY CLOCK TWICE: %d of %d" % (sum(x[4] > .1 for x in res), len(res)) if w(4, max) > .1 else "",
                    "   OVER 3.6 V" if net in ATT and w(6, max) > .3 else ""), flush=True)


def skew():
    """The data of one register is clocked into the next by the same edge: the next one's clock may come later by the first one's delay,
    less the hold time. 74HC595 at 3.3 V, est. from its 4.5 V figures: Q7S 19 ns typical; the least is not given, so a quarter of it: 5 ns;
    hold 3 ns at most, -2 typical."""
    import json
    sys.path.insert(0, DK.ROOT + "/gen")
    import pins
    order = [u for u, _, _ in pins.CHAIN]
    for corner, rs in (("fast", 33), ("usual", 33), ("fast", 100), ("usual", 100), ("fast", 330), ("usual", 330)):
        d, L = line("SR_CLK", corner, rs)
        r = d.tran(1e-10, 60e-9 + 6e-10 * rs, most=1e-10, want=[n for _, _, n in L], options=FAST)
        at = lambda v: {u: DK.crossing(r["time"], r[n], v) for u, _, n in L}
        same, lo, hi = at(1.65), at(1.55), at(1.75)
        lag = max((same[b] - same[a], a, b) for a, b in zip(order, order[1:]))
        far = max(hi[b] - lo[a] for a, b in zip(order, order[1:]))
        print("  %-5s driver, %3d ohm: the next register is clocked at most %.1f ns later (%s to %s); %.1f with thresholds 0.2 V apart; it has 21 ns usually, est. 2 at worst" % (
            corner, rs, 1e9 * lag[0], lag[1], lag[2], 1e9 * far), flush=True)


def beside():
    """Every pair of long control nets that run side by side on one layer: -> {(a, b): {gap: mm}}"""
    C = DK.copper()
    want = [n for n in C.nets if re.match(r"SR_(CLK|LATCH|OE_N|DAT|RD|\d+)$|SCL|SDA|RF_CLK|RF_DAT|ATT\d_LE|LED_\w+$|SYN_|DET_|CP$|TUNE|DC_|REF_9|CP|TRIG|FL_|LINKM$", n)]
    seg = [(n, t["layer"], t["a"], t["b"], t["w"]) for n in want for t in C.nets[n]["tracks"] if math.dist(t["a"], t["b"]) > .3]
    out = {}
    for i, (n, l, a, b, w) in enumerate(seg):
        L = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        for m, k, p, q, v in seg[i + 1:]:
            if m == n or k != l:
                continue
            M = math.dist(p, q)
            if abs(ux * (q[1] - p[1]) - uy * (q[0] - p[0])) / M > .02:
                continue
            gap = abs(-(p[0] - a[0]) * uy + (p[1] - a[1]) * ux) - (w + v) / 2
            if not 0 < gap < .6:
                continue
            s0, s1 = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy, (q[0] - a[0]) * ux + (q[1] - a[1]) * uy))
            o = min(s1, L) - max(s0, 0)
            if o > .2:
                key = tuple(sorted((n, m)))
                g = round(gap, 2)
                out.setdefault(key, {})[g] = out.get(key, {}).get(g, 0) + o
    return out


def talk():
    """Backward crosstalk of two lines, saturated or by length: Kb = (Cm/C + Lm/L)/4, times the edge, times 2 T/tr where the run is short."""
    P = sorted(DK.copper().pairs, key=lambda r: r["gap"])
    g = [r["gap"] for r in P]
    k = [math.log((r["Cm_pF_mm"] / r["C_pF_mm"] + r["Lm_nH_mm"] / r["L_nH_mm"]) / 4) for r in P]
    kf = [abs(r["Cm_pF_mm"] / r["C_pF_mm"] - r["Lm_nH_mm"] / r["L_nH_mm"]) / 2 for r in P]
    rows = []
    for (a, b), runs in beside().items():
        mm = sum(runs.values())
        vb = sum(math.exp(np.interp(x, g, k)) * n for x, n in runs.items()) * 2 * 7.3e-12 / 1.5e-9 * 3.3     # 7.3 ps/mm, 1.5 ns edge
        top = max(math.exp(np.interp(x, g, k)) for x in runs) * 3.3
        rows.append((min(vb, top), a, b, mm, min(runs)))
    print("Side by side on one layer (a 3.3 V edge of 1.5 ns, the lines matched; an open far end doubles it; est. from the solved pairs):")
    for v, a, b, mm, gap in sorted(rows, reverse=True)[:16]:
        print("  %-10s %-10s %5.1f mm, %.2f mm apart at the nearest: %.2f V" % (a, b, mm, gap, v))
    print("  forward coupling factor at most %.3f" % max(kf))


def rails():
    """Every line between the controller and a chip on another supply: what stands in it."""
    d = DK.Deck("")
    sup = {}
    for r, c in d.comps.items():
        if re.match(r"U\d", r):
            k = [n for n in c["pins"].values() if n in ("3V3_D", "3V3_RF", "3V3_S", "VBUS", "VLED", "VSW")]
            sup[r] = max(set(k), key=k.count) if k else "?"
    print("The controller's lines to parts on another supply, and what is in series (U1 is on %s):" % sup["U1"])
    for p, n in sorted(d.comps["U1"]["pins"].items(), key=lambda x: int(x[0])):
        if n in ("GND", "3V3_D") or n.startswith("unconnected"):
            continue
        seen = [(n, 0)]
        for ref, q in d.nets[n]:                       # one resistor further
            if re.match(r"R\d", ref):
                o = [x for x in d.comps[ref]["pins"].values() if x != n]
                if o and o[0] not in ("GND", "3V3_D", "3V3_RF", "3V3_S", "VBUS", "5V_REG"):
                    seen.append((o[0], DK.ohms(d.comps[ref]["value"])))
        for m, ohm in seen:
            far = [(r, q) for r, q in d.nets[m] if re.match(r"U\d", r) and r != "U1" and sup[r] != sup["U1"]]
            if far:
                print("  pin %-3s %-14s %5g ohm  to %d input%s on %s: %s" % (p, m, ohm, len(far), "s" * (len(far) > 1), sup[far[0][0]], " ".join("%s.%s" % x for x in far[:4])))


def dead():
    """One rail without the other. The controller's lines at 3.3 V into registers whose supply is shorted, or has nothing but its load."""
    print("3V3_D up, 3V3_RF not; the controller holds clock, latch, data and OE high through 25 ohm (HC595: 20 mA a pin at most):")
    d0 = DK.Deck("")
    built = {n: (DK.ohms(d0.comps[series_of(d0, n)]["value"]) if series_of(d0, n) else 0) for n in list(LINES) + ["SR_DAT"]}
    for what, series in (("as in the netlist", built), ("100 ohm, SR_DAT 330", dict.fromkeys(built, 100) | {"SR_DAT": 330}), ("330 ohm in all four", dict.fromkeys(built, 330))):
        for name, rail in (("open, its load 5 mA at 3.3 V", "Rl 3V3_RF 0 660"), ("shorted", "Rl 3V3_RF 0 0.1")):
            d = DK.Deck("dead")
            d.add(rail, "Vd d 0 3.3")
            d.model(".model DCL D(Is=1e-14 N=1.05 Rs=25)")
            text = []
            for net, rs in series.items():
                node = DK.san(net)
                d.add("Vi_%s d i_%s 0" % (net, net), "R_%s i_%s %s %g" % (net, net, node, 25 + rs))
                pins = [(u, p) for u, p in d.nets[net] if u[0] == "U" and u != "U1"]
                for u, p in pins:
                    d.add("D_%s_%s %s 3V3_RF DCL" % (u, p, node))
                text.append((net, len(pins)))
            o = d.op()
            i = lambda n: 1e3 * abs(o["vi_%s.i" % n.lower()])
            print("  %-20s rail %-29s stands at %.2f V; " % (what, name, o["3v3_rf"]) + ", ".join("%s %.0f mA, %.1f a pin" % (n, i(n), i(n) / k) for n, k in text))


if __name__ == "__main__":
    for f in (rails, dead, talk, skew, edges):
        if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]:
            f(*([[n for n in sys.argv if n in DK.Deck('').nets]] if f is edges and any(n in DK.Deck('').nets for n in sys.argv) else []))
