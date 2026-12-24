#!/usr/bin/env python3
"""Writes what the firmware knows about the board, from the same tables the copper and the schematic are made from.

    python3 gen/firmware_tables.py            writes the files below; prints the self-test's reach
    python3 gen/firmware_tables.py --check    writes nothing; fails if a file is not what the tables say now

    firmware/src/board_pins.h       which GPIO does what, the I2C addresses           (gen/pins.py, gen/circuit.py)
    firmware/src/board_tables.h/.c  every switch's throws, the chain, the routes, the LEDs' order, the ADCs' channels
                                    and their scaling, the detectors, the self-test's plan
                                                                       (gen/rfplan.py, gen/pins.py, gen/circuit.py)
    firmware/test/sim_tables.h      the simulated board's wiring, read pin by pin from the circuit's NETLIST and not
                                    from the tables above, so that a table that disagrees with the circuit fails a test

The self-test's plan is worked out here. From the self-test source every path through the switches is walked, each
switch used once, to an end that can be told from "nothing got through": a short, an open, a resistor, an empty jack
(all seen by the reflectometer) or the power meter. Every throw on some such path gets a step; the rest is reported as
out of reach. Standard library only.
"""
import cmath
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import circuit as CI                                                    # noqa: E402
import model                                                            # noqa: E402
import pins as PINS                                                     # noqa: E402
import rfplan as RP                                                     # noqa: E402
import stack                                                            # noqa: E402

ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "firmware", "src")
TEST = os.path.join(ROOT, "firmware", "test")
NOTE = "WRITTEN BY gen/firmware_tables.py: change the tables it reads (or it), not this."

RF = ["RF%d" % k for k in range(1, 9)]
SWITCHES = list(RP.THROWS)                              # P1, E1, P2 .. M4: the firmware's numbering
JACKS = list(CI.JACK)                                   # B1..B8, I1..I4, E1A..E4B, AUX1, AUX2
C = CI.build()
SPEED = 299.792458 / math.sqrt(stack.LINE_EEFF)         # mm/ns on the board's 50 ohm line

# ---- the AD8317 (Rev. D, table 1, typical): GHz, slope mV/dB, intercept dBm, the most and the least it reads within 1 dB
# (dBm at INHI, referred to 50 ohm), the input's own impedance (ohm in parallel with pF).  Each frequency was measured
# with the TADJ resistor the maker recommends for it; this board has 510 ohm, the one for 5.8 GHz, at all of them
AD8317 = [(0.9, -22.0, 15.0, -3.0, -53.0, 1500.0, 0.33), (1.9, -22.0, 14.0, -4.0, -54.0, 950.0, 0.38),
          (2.2, -22.0, 14.0, -5.0, -55.0, 810.0, 0.39), (3.6, -22.0, 11.0, -6.0, -48.0, 300.0, 0.33),
          (5.8, -22.0, 16.0, -4.0, -54.0, 110.0, 0.05), (8.0, -22.0, 21.0, -2.0, -46.0, 28.0, 0.79)]

# ---- the self-test
ST_FREQS = [150e6, 210e6, 290e6, 390e6, 520e6, 690e6, 910e6, 1200e6]
SW_DELAY = 0.04                                         # ns through one switch: an ESTIMATE; the self-test fits it
JACK_NS = 0.04                                          # ns inside an SMA jack: its drawing has 9.52 mm of body with PTFE in it (207 mm/ns:
                                                        # 0.046 ns to the very end, and the inner conductor ends a little before)
ST_LEAST = 0.10                                         # dB rms: a reflection smaller than this is no evidence
ST_LOSS_MOST = 1.25                                     # and it must still be that large with this much more loss than computed


# ---- the netlist, for what the tables do not say --------------------------------------------------------------
def pin_name(ref, num):
    return C.pin(ref, num).name


def on_net(net):
    return [(r, pin_name(r, n)) for r, n in C.nets[net]]


def resistors(net):
    """[(ohms, the other end's net)] of the resistors on a net."""
    out = []
    for r, n in C.nets[net]:
        p = C.parts[r]
        if p.type.prefix == "R" and len(p.type.pins) == 2 and not p.dnp:
            other = [v for k, v in p.net.items() if k != n][0]
            ohm = model.ohms(p.value.split()[0])         # "49R9 0.1%"
            assert ohm, (r, p.value)
            out.append((ohm, other))
        elif p.value.startswith("4x") and p.type.prefix == "RN":        # four in one package: pins 1 and 8, 2 and 7 ..
            out.append((model.ohms(p.value[2:]), p.net[str(9 - int(n))]))
    return out


def net_at(ref, name):
    return C.parts[ref].net[C.parts[ref].type.by_name[name][0].num]


def adc_input(ref, ch):
    """The net that an ADC's channel measures: the one at its pin, or, behind a buffer, the one at the buffer's IN+. A buffer is an op amp with
    its output on its own IN- and nothing else on that net but the ADC: anything else that drives a channel is refused, because a and b below would not hold."""
    net = net_at(ref, "CH%d" % ch)
    if net is None:
        return None
    out = [(r, n) for r, n in on_net(net) if n.startswith("OUT") and "V+" in C.parts[r].type.by_name]
    if not out:
        return net
    (amp, pin), = out
    k = pin[3:]
    assert sorted(on_net(net)) == sorted([(ref, "CH%d" % ch), (amp, pin), (amp, "IN%s-" % k)]), (ref, ch, net, "not a plain buffer")
    return net_at(amp, "IN%s+" % k)


def adc_channels():
    """Every ADC channel: (address, channel, kind, index, a, b): the pin's voltage = a * (the ADC's reference) + b * x,
    where x is the voltage at the jack or of the rail; for a detector's output a = 0, b = 1. And the voltage an empty
    jack floats to, for a reference of 2.5 V."""
    out, open_v = [], None
    for ref in sorted(r for r, p in C.parts.items() if p.value == "ADS7828"):
        refnet = net_at(ref, "REF")
        for ch in range(8):
            net = adc_input(ref, ch)
            if net is None:
                continue
            g = ga = gx = 0.0
            x = None
            for ohm, other in resistors(net):
                g += 1 / ohm
                if other == refnet:
                    ga += 1 / ohm
                elif other != "GND":
                    gx, x = gx + 1 / ohm, other
            jack = [n for n, (jn, _) in CI.JACK_NETS.items() if jn == x]
            if jack:
                kind, idx = "ADC_DC", "J_" + jack[0]
                bleed = sum(1 / o for o, other in resistors(x) if other == "GND")
                gs = 1 / (1 / gx + (1 / bleed if bleed else math.inf)) if bleed else 0.0
                v = 2.5 * ga / (g - gx + gs)                            # the node, the jack open
                vj = v * gx / (gx + bleed) if bleed else v
                open_v = vj if open_v is None else open_v
                assert abs(vj - open_v) < 1e-9, "the DC taps are not alike"
            elif x == "VBUS":
                kind, idx = "ADC_RAIL_USB", "0"
            elif x == "3V3_S":
                kind, idx = "ADC_RAIL_SYN", "0"
            else:                                       # a detector's filtered output
                src = [r for r, p in C.parts.items() if p.value == "AD8317" and net_at(r, "VOUT") == x]
                assert src, (ref, ch, net)
                kind = "ADC_DET_METER" if pad_input(src[0]) == "METER" else "ADC_DET_SOURCE"
                idx, g, gx = "0", 1.0, 1.0
            out.append((ref, PINS.I2C[ref], ch, kind, idx, ga / g, gx / g))
    assert len({k[3:5] for k in out}) == len(out)
    return out, open_v


# What moves the reading of an empty jack: its two resistors (each off by its tolerance, the opposite way), the buffer (TLV9004 section 7.10: 2 mV at the most,
# -40 to 125 C) and the ADC (ADS7828EB p. 2: an offset of 2 LSB at the most). The ADC's own reference feeds both ends and drops out.
BUFFER_MV, ADC_MV = 2.0, 2 * 2500 / 4096
OPEN_MARGIN = 1.3                                       # est: the window over that sum


def open_spread(chans):
    """V at the jack, at the most."""
    worst = 0.0
    for ref, _, ch, kind, _, ka, kb in chans:
        if kind != "ADC_DC":
            continue
        tol = 0.0
        for r, n in C.nets[adc_input(ref, ch)]:
            p = C.parts[r]
            if p.type.prefix == "R" and p.value.split()[0] == "100k":
                tol = max(tol, float(p.value.split()[1].rstrip("%")) / 100 if " " in p.value else 0.01)
        worst = max(worst, (2500 * ka * tol + BUFFER_MV + ADC_MV) / 1000 / kb)
    return worst


def tap_ms(chans):
    """The slowest DC tap's time constant."""
    worst = 0.0
    for ref, _, ch, kind, _, _, _ in chans:
        if kind == "ADC_DC":
            net = adc_input(ref, ch)
            worst = max(worst, cap_nf(net) * 1e-9 * par(*[o for o, n in resistors(net) if n.startswith("REF") or n == "GND"]) * 1e3)
    return worst


def jack_ms(chans):
    """The slowest time constant of a jack with nothing on it: its blocking capacitor, moved by the tap's resistors alone."""
    worst = 0.0
    for ref, _, ch, kind, _, _, _ in chans:
        if kind == "ADC_DC":
            rs = resistors(adc_input(ref, ch))
            r_in, jack = [(o, n) for o, n in rs if not n.startswith("REF") and n != "GND"][0]
            worst = max(worst, cap_nf(jack) * 1e-9 * (r_in + par(*[o for o, n in rs if n != jack])) * 1e3)
    return worst


def cap_nf(net):
    cap = [C.parts[r].value.split()[0] for r, _ in C.nets[net] if C.parts[r].type.prefix == "C"]
    return sum(float(x[:-1]) * {"p": 1e-3, "n": 1, "u": 1e3}[x[-1]] for x in cap)


def pad_nodes(det):
    """(the pad's input net, its output net, the net of INHI behind the coupling capacitor) of one detector."""
    inhi = net_at(det, "INHI")
    cap = [r for r, n in C.nets[inhi] if C.parts[r].type.prefix == "C"][0]
    out = [v for v in C.parts[cap].net.values() if v != inhi][0]
    src = [other for ohm, other in resistors(out) if other != "GND"][0]
    return src, out, inhi


def pad_input(det):
    return pad_nodes(det)[0]


def par(*z):
    return 1 / sum(1 / x for x in z)


def pad_db(det, f_ghz, zin):
    """What the pad takes off: dB between the power a 50 ohm line brings to the pad's input and the power that would give
    the same volts at INHI in the data sheet's own circuit, for which its slope and intercept hold: a 50 ohm source and
    52.3 ohm across the input. The detector's own loading is in both, and as both drive it from about 26 ohm it cancels."""
    src, out, inhi = pad_nodes(det)
    series = sum(1 / o for o, other in resistors(out) if other == src)
    load = [complex(o) for o, other in resistors(out) + resistors(inhi) if other == "GND"]
    r, c = zin
    load += [complex(r), 1 / (2j * math.pi * f_ghz * c * 1e-3)]          # pF and GHz: 1e-3 S
    zl = par(*load)
    shunt = [complex(o) for o, other in resistors(src) if other == "GND"]
    zi = par(*(shunt + [1 / series + zl]))
    v = 2 * zi / (50 + zi) * zl / (zl + 1 / series)                      # against a matched line's voltage
    zd = par(52.3, *load[-2:])
    return -20 * math.log10(abs(v / (2 * zd / (50 + zd))))


# ---- losses ---------------------------------------------------------------------------------------------------
F_LOSS = sorted(set(RP.SW_LOSS) & set(stack.LINE_LOSS))                 # the two the switch and the line share
NETS = RP.by_net()


def at_f(table, f):
    f1, f2 = F_LOSS[0], F_LOSS[-1]
    return table[f1] + (table[f2] - table[f1]) * (f - f1) / (f2 - f1)


def sw_loss(rf, f):
    return at_f({k: RP.SW_LOSS[k][rf] for k in F_LOSS}, f)


def net_len(net):
    return RP.length(NETS[net]) if net in NETS else 0.0


def net_loss(net, f):
    v = len(NETS[net].vias) if net in NETS else 0
    return max(net_len(net) * at_f(stack.LINE_LOSS, f), 0) + v * at_f(RP.VIA_LOSS, f)


def port_to_meter(j, f):
    """dB from board jack j to the meter's pad."""
    tj = [("M1", "METER")] + trunk_path(1, j) + [("E%d" % j, "JACK")]
    nets = ["METER", "TM1"] + [n for n in RP.route(1, j)[0] if n not in ("IJ1", "IP1", "TM1")]
    return (sum(sw_loss(RP.throw_of(s, w), f) for s, w in tj) + sum(net_loss(n, f) for n in nets)
            + at_f(RP.CAP_LOSS, f) + at_f(RP.JACK_LOSS, f))


def trunk_path(i, j):
    """The switches between trunk i's common line and port j's end switch, from rfplan's route()."""
    return [(s, w) for s, w in RP.route(i, j)[1] if s[0] not in "ME"]


def partner(j):
    n = CI.throw_net("E%d" % j, "THRU")
    return [k for k in range(1, 9) if k != j and CI.throw_net("E%d" % k, "THRU") == n][0]


# ---- the self-test's plan ---------------------------------------------------------------------------------------
GAMMA = {"SHORT": -1.0, "SHORT2": -1.0, "OPEN": 1.0, "OPEN2": 1.0, "LOAD": 0.0, "R100": 1 / 3.0, "R25": -1 / 3.0}


class Path:
    def __init__(self, sw, nets, end, gamma):
        self.sw, self.nets, self.end, self.gamma = sw, nets, end, gamma  # sw: [(switch, RFn)]

    def loss(self, f):
        return sum(sw_loss(rf, f) for _, rf in self.sw) + sum(net_loss(n, f) for n in self.nets)

    def line_ns(self):
        """One way, without the switches': the firmware takes a number for those from its readings, and a scale for these."""
        return sum(net_len(n) for n in self.nets) / SPEED + (JACK_NS if self.end == "JACK" else 0)

    def delay(self):
        return self.line_ns() + SW_DELAY * len(self.sw)

    def proves(self):
        return self.sw if self.end == "METER" or self.gamma else self.sw[-1:]

    def cost(self):
        return self.loss(1e9) * (1 if self.end == "METER" else 2)

    def key(self):
        return tuple(self.sw)


def walk_all():
    """Every path from the source's splitter, where the reflectometer listens: through each net to the next switch, in by
    a throw and out by the common, or in by the common and out by each throw."""
    where = {}                                          # net -> [(switch, "RFC" or RFn)]
    for s in SWITCHES:
        where.setdefault(CI.common_net(s), []).append((s, "RFC"))
        for rf, w in RP.THROWS[s].items():
            n = CI.throw_net(s, w)
            if n not in (None, "GND"):
                where.setdefault(n, []).append((s, rf))
    jack_nets = {pn: jn for jn, pn in CI.JACK_NETS.values()}             # the switch's side of the capacitor: the jack's
    out = []

    def go(net, sw, nets):
        nets = nets + [net]
        nxt = [(s, p) for s, p in where.get(net, []) if s not in [a for a, _ in sw]]
        if not nxt:
            if net in jack_nets:
                out.append(Path(sw, nets + [jack_nets[net]], "JACK", 1.0))
            elif net.startswith("LINK"):                # through both attenuators to a throw that is off: a match
                out.append(Path(sw, nets, "MATCH", 0.0))
            return
        for s, p in nxt:
            if p != "RFC":
                go(CI.common_net(s), sw + [(s, p)], nets)
                continue
            for rf, w in RP.THROWS[s].items():
                if w in GAMMA:
                    out.append(Path(sw + [(s, rf)], nets, w, GAMMA[w]))
                elif w == "METER":
                    out.append(Path(sw + [(s, rf)], nets + ["METER"], "METER", 0.0))
                elif w != "SOURCE":
                    go(CI.throw_net(s, w), sw + [(s, rf)], nets)

    start = [s for s in SWITCHES if "SOURCE" in RP.THROWS[s].values()][0]
    go(CI.common_net(start), [(start, RP.throw_of(start, "SOURCE"))], [CI.throw_net(start, "SOURCE")])
    return start, out


def plan():
    start, paths = walk_all()
    paths.sort(key=lambda p: (p.cost(), p.key()))
    chosen, proven = {}, set()
    for p in paths:                                     # a step for every throw that is a path's own end
        last = p.sw[-1]
        w = RP.THROWS[last[0]][last[1]]
        own_end = w in GAMMA or w in ("METER", "JACK", "AUX", "EXPA", "EXPB", "LINK")
        if own_end and last not in [c.sw[-1] for c in chosen.values()]:
            chosen[p.key()] = p
    for p in chosen.values():
        proven |= set(p.proves())
    for p in paths:                                     # and for every other throw, the cheapest path through it
        if set(p.proves()) - proven and p.key() not in chosen:
            chosen[p.key()] = p
            proven |= set(p.proves())
    # one more per port, straight through it and its partner to the meter: it tells a fault in the way to a port from one in
    # the port's end switch
    for j in range(1, 9):
        need = {("T4", RP.throw_of("T4", trunk_path(4, j)[0][1])), ("P%d" % j, RP.throw_of("P%d" % j, "T4")),
                ("E%d" % j, RP.throw_of("E%d" % j, "THRU"))}
        p = next(p for p in paths if p.end == "METER" and need <= set(p.sw))
        chosen[p.key()] = p
    everything = {(s, rf) for s in SWITCHES for rf in RF}
    # each step is measured against the same path with its last switch off, which every step of a group shares
    groups = {}
    for p in chosen.values():
        groups.setdefault(() if p.end == "METER" else tuple(p.sw[:-1]) + ((p.sw[-1][0], "OFF"),), []).append(p)
    return start, groups, everything - proven, everything


def ripple(p, loss=1.0):
    """What the reflectometer ought to see of this path's end, dB rms over the frequencies. The firmware computes the same from
    the step's delay and loss (firmware/src/judge.c)."""
    s = 0
    for f in ST_FREQS:
        back = p.gamma * 10 ** (-2 * loss * p.loss(f) / 20) * cmath.exp(-4j * math.pi * f * 1e-9 * p.delay())
        s += (20 * math.log10(abs(1 + 0.5 * back))) ** 2                 # the splitter's half of what comes back
    return math.sqrt(s / len(ST_FREQS))


# ---- writing ----------------------------------------------------------------------------------------------------
USES = ["OFF", "JACK", "SHORT", "OPEN", "LOAD", "R100", "R25", "THRU", "LINK", "METER", "SOURCE", "AUX", "EXPA", "EXPB", "X",
        "T1", "T2", "T3", "T4", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "SHORT2", "OPEN2"]


def comment(text, indent=""):
    return "%s/* %s */" % (indent, text)


def pins_h():
    s = ["/* board_pins.h: which RP2354A GPIO does what, and who is on the I2C bus.", " * %s */" % NOTE, "#pragma once", ""]
    for g, (n, what) in PINS.GPIO.items():
        s.append("#define PIN_%-11s %2d   /* %s */" % (n, g, what))
    s.append("")
    names = {"ADS7828": "ADC", "TMP117": "TEMP"}
    seen = {}
    for ref, a in PINS.I2C.items():
        k = names[C.parts[ref].value]
        seen[k] = seen.get(k, 0) + 1
        s.append("#define I2C_%s%s 0x%02x   /* %s, %s */" % (k, seen[k] if k == "ADC" else "", a, ref, C.parts[ref].value))
    return "\n".join(s) + "\n"


def tables_h(st, chans, open_v, meter_max):
    start, groups, missed, everything = st
    n_steps = sum(len(g) for g in groups.values()) + sum(1 for k in groups if k)
    dc = [c[5:7] for c in chans if c[3] == "ADC_DC"]
    assert max(a for a, _ in dc) - min(a for a, _ in dc) < 1e-9 > max(k for _, k in dc) - min(k for _, k in dc), "the DC taps are not alike"
    dc = dc[0]
    s = ["/* board_tables.h: the board as the firmware sees it.", " * %s */" % NOTE, "#pragma once", "#include <stdint.h>", "",
         "#define N_SWITCH %d" % len(SWITCHES), "#define N_CHAIN %d          /* shift registers, two switches each */" % len(PINS.CHAIN),
         "#define N_PORT 8", "#define N_INST 4", ""]
    s.append("enum { " + ", ".join("SW_" + x for x in SWITCHES) + ", SW_NONE = 255 };")
    s.append("")
    s.append("/* what a throw is for */")
    s.append("enum use { " + ", ".join("U_" + u for u in USES) + ", N_USE };")
    s.append("")
    s.append("/* the jacks, in the order of gen/circuit.py; J_STATUS is no jack but the STATUS LED, west of B1 */")
    s.append("enum { " + ", ".join("J_" + j for j in JACKS) + ", J_STATUS, N_JACK };")
    s.append("")
    s += ["extern const char *const switch_name[N_SWITCH];", "extern const char *const use_name[N_USE];",
          "extern const char *const jack_name[N_JACK];",
          "extern const uint8_t throw_use[N_SWITCH][9];     /* [switch][RF number]: enum use; [0] is U_OFF */",
          "extern const uint8_t switch_code[9];             /* [RF number]: V1 in bit 0 .. V4 in bit 3; [0] terminates all */",
          "extern const uint8_t chain_switch[N_CHAIN][2];   /* [chip from the controller][0: Q0-Q3, 1: Q4-Q7] */", "",
          "extern const uint8_t sw_P[9], sw_E[9];           /* by port, 1 to 8 */",
          "extern const uint8_t sw_T[5], sw_X[5], sw_M[5];  /* by instrument, 1 to 4; SW_NONE where there is none */",
          "extern const uint8_t partner_of[9];              /* the port at the other end of a port's thru */", "",
          "/* which jack is behind a port, an instrument (5, 6: AUX1, AUX2) and an X switch's two expansion throws */",
          "extern const uint8_t jack_of_port[9], jack_of_end[7], jack_of_exp[5][2];", "",
          "/* trunk i to port j: the switches between the trunk's common line and the port's end switch */",
          "typedef struct { uint8_t sw, rf; } throw_set;",
          "typedef struct { uint8_t n; throw_set at[3]; } trunk_path;",
          "extern const trunk_path trunk_to_port[5][9];", "",
          "extern const uint8_t led_order[];                /* the LEDs along their wire: J_ numbers */",
          "#define N_LED %d" % len(CI.LED_ORDER), ""]
    s += ["/* an ADC channel: volts at its pin = a * (the ADC's reference) + b * x; x is what is asked for */",
          "enum { ADC_DC, ADC_DET_METER, ADC_DET_SOURCE, ADC_RAIL_SYN, ADC_RAIL_USB };",
          "typedef struct { uint8_t addr, channel, kind, jack; float a, b; } adc_channel;",
          "extern const adc_channel adc_channels[];", "#define N_ADC_CHANNEL %d" % len(chans),
          "#define ADC_VREF 2.5f                            /* the ADS7828's own, 1 % */",
          "#define DC_OPEN_V %.4ff                         /* what a jack with nothing on it floats to, and reads */" % open_v,
          "#define DC_OPEN_BAND_V %.2ff                      /* .. give or take this: %.3f V by the resistors, the buffer and the ADC at their worst */"
          % (math.ceil(100 * OPEN_MARGIN * open_spread(chans)) / 100, open_spread(chans)),
          "#define DC_LEAST_V %.2ff                       /* the ends of the range: 0 V and the reference at the ADC */" % (-2.5 * dc[0] / dc[1]),
          "#define DC_MOST_V %.2ff" % (2.5 * (1 - dc[0]) / dc[1]),
          "#define DC_TAP_US %.0f                            /* the taps' time constant */" % (1000 * tap_ms(chans)),
          "#define DC_JACK_US %.0f                         /* and that of a jack with nothing on it: 1.1 M and its blocking capacitor */" % (1000 * jack_ms(chans)),
          "#define DC_STEP_V %.4ff                         /* one step of the ADC, at the jack */" % (2.5 / 4096 / dc[1]), ""]
    s += ["/* the detectors behind their pads: AD8317 data sheet Rev. D, table 1, typical; pad_db is CALCULATED,",
          " * not measured, from the circuit's resistors and the chip's own input impedance. None of it is calibrated */",
          "typedef struct { float ghz, slope_mv, intercept_dbm, pad_db, max_dbm, min_dbm; } detector_point;  /* max, min: at the pad */",
          "extern const detector_point detector_table[];", "#define N_DETECTOR %d" % len(AD8317),
          "#define METER_MAX_DBM %.1ff                       /* above this, at some frequency, the detector no longer tells how much */" % meter_max, "",
          "/* dB from a board jack to the meter's pad at two frequencies: a straight line between and beyond them */",
          "#define LOSS_F1_GHZ %.1ff" % (F_LOSS[0] / 1e9), "#define LOSS_F2_GHZ %.1ff" % (F_LOSS[-1] / 1e9),
          "extern const float port_to_meter_db[9][2];", ""]
    s += ["/* ---- the self-test's plan: gen/firmware_tables.py says how it is made", " *",
          " * %d of the %d throws are in reach with nothing connected. */" % (len(everything) - len(missed), len(everything)),
          "enum { ST_BASE, ST_REFLECT, ST_MATCH, ST_THROUGH };",
          "#define ST_PATH 10", "#define ST_NF %d" % len(ST_FREQS),
          "typedef struct {",
          "    uint8_t kind;             /* ST_BASE: the path with its last switch off; ST_REFLECT: ends in something that",
          "                                 reflects; ST_MATCH: ends in 50 ohm; ST_THROUGH: ends in the meter */",
          "    int8_t gamma;             /* the end's reflection, hundredths */",
          "    uint8_t n;",
          "    int16_t base;             /* the step this one is measured against, -1: none */",
          "    throw_set path[ST_PATH];  /* the first is the source's own switch */",
          "    float ns;                 /* the lines' delay from the source's splitter to the end, one way; the switches' comes on top */",
          "    float db[2];              /* the loss of all of it, one way, at LOSS_F1_GHZ and LOSS_F2_GHZ */",
          "} st_step;",
          "#define ST_SWITCH_NS %.3ff      /* through one switch: an ESTIMATE, from which the self-test starts to fit */" % SW_DELAY,
          "#define ST_STEPS %d" % n_steps, "extern const st_step st_steps[ST_STEPS];",
          "extern const float st_freq_mhz[ST_NF];",
          "extern const uint32_t st_plan_id;        /* changes with the steps: stored readings of another plan are not used */",
          "extern const uint8_t st_reach[N_SWITCH][9];   /* 1: some step proves this throw */", ""]
    return "\n".join(s)


def arr(items, per=12, indent="    "):
    items = list(items)
    return ",\n".join(indent + ", ".join(items[k:k + per]) for k in range(0, len(items), per))


def tables_c(st, chans, meter_tab):
    start, groups, missed, everything = st
    s = ["/* board_tables.c: %s */" % NOTE, '#include "board_tables.h"', ""]
    s.append("const char *const switch_name[N_SWITCH] = {\n%s\n};" % arr('"%s"' % x for x in SWITCHES))
    s.append("const char *const use_name[N_USE] = {\n%s\n};" % arr('"%s"' % u for u in USES))
    s.append("const char *const jack_name[N_JACK] = {\n%s\n};" % arr('"%s"' % u for u in JACKS + ["STATUS"]))
    s.append("const uint8_t throw_use[N_SWITCH][9] = {")
    for x in SWITCHES:
        s.append("    [SW_%s] = {U_OFF, %s}," % (x, ", ".join("U_" + RP.THROWS[x][r] for r in RF)))
    s.append("};")
    s.append("const uint8_t switch_code[9] = {%s};" % ", ".join("0x%x" % PINS.SWITCH_CODE[k] for k in ["OFF"] + RF))
    s.append("const uint8_t chain_switch[N_CHAIN][2] = {\n%s\n};" % arr(("{SW_%s, SW_%s}" % (a, b) for _, a, b in PINS.CHAIN), 6))
    for k, n in (("P", 8), ("E", 8), ("T", 4), ("X", 4), ("M", 4)):
        s.append("const uint8_t sw_%s[%d] = {SW_NONE, %s};" % (k, n + 1, ", ".join(
            "SW_%s%d" % (k, i) if "%s%d" % (k, i) in SWITCHES else "SW_NONE" for i in range(1, n + 1))))
    s.append("const uint8_t partner_of[9] = {0, %s};" % ", ".join(str(partner(j)) for j in range(1, 9)))
    by_net = {pn: "J_" + j for j, (_, pn) in CI.JACK_NETS.items()}
    s.append("const uint8_t jack_of_port[9] = {0, %s};" % ", ".join(by_net[CI.throw_net("E%d" % j, "JACK")] for j in range(1, 9)))
    s.append("const uint8_t jack_of_end[7] = {0, %s};" % ", ".join(
        [by_net[CI.throw_net("M%d" % i, "JACK") if "M%d" % i in SWITCHES else CI.common_net("T%d" % i)] for i in range(1, 5)]
        + [by_net[CI.throw_net("M%d" % i, "AUX")] for i in (1, 4)]))
    s.append("const uint8_t jack_of_exp[5][2] = {{0, 0}, %s};" % ", ".join(
        "{%s, %s}" % tuple(by_net[CI.throw_net("X%d" % i, w)] for w in ("EXPA", "EXPB")) for i in range(1, 5)))
    s.append("const trunk_path trunk_to_port[5][9] = {")
    for i in range(1, 5):
        s.append("    [%d] = {" % i)
        for j in range(1, 9):
            t = trunk_path(i, j)
            s.append("        [%d] = {%d, {%s}}," % (j, len(t), ", ".join("{SW_%s, %s}" % (a, RP.throw_of(a, w)[2]) for a, w in t)))
        s.append("    },")
    s.append("};")
    s.append("const uint8_t led_order[N_LED] = {\n%s\n};" % arr("J_" + x for x in CI.LED_ORDER))
    s.append("const adc_channel adc_channels[N_ADC_CHANNEL] = {")
    for ref, a, ch, kind, idx, ka, kb in chans:
        s.append("    {0x%02x, %d, %s, %s, %.7ff, %.7ff}," % (a, ch, kind, idx, ka, kb))
    s.append("};")
    s.append("const detector_point detector_table[N_DETECTOR] = {")
    for r in meter_tab:
        s.append("    {%.1ff, %.1ff, %.1ff, %.2ff, %.1ff, %.1ff}," % r)
    s.append("};")
    s.append("const float port_to_meter_db[9][2] = {\n    {0, 0},")
    for j in range(1, 9):
        s.append("    {%.2ff, %.2ff}," % tuple(port_to_meter(j, f) for f in (F_LOSS[0], F_LOSS[-1])))
    s.append("};")
    # the plan
    rows, reach = [], set()
    for base, group in groups.items():
        b = -1
        if base:
            b = len(rows)
            rows.append(("ST_BASE", 0, -1, base, (0, 0, 0)))
        for p in sorted(group, key=lambda p: (p.sw[-1][0], int(p.sw[-1][1][2]))):
            kind = "ST_THROUGH" if p.end == "METER" else "ST_REFLECT" if p.gamma else "ST_MATCH"
            if kind == "ST_REFLECT":
                rms = ripple(p, ST_LOSS_MOST)
                assert rms > ST_LEAST, ("too small a reflection to see", p.key(), rms)
            rows.append((kind, round(100 * p.gamma), b, p.sw, (p.line_ns(), p.loss(F_LOSS[0]), p.loss(F_LOSS[-1]))))
            reach |= set(p.proves())
    assert len(everything - reach) == len(missed)
    s.append("const float st_freq_mhz[ST_NF] = {%s};" % ", ".join("%.1ff" % (f / 1e6) for f in ST_FREQS))
    s.append("const st_step st_steps[ST_STEPS] = {")
    # The number by which stored readings are known: what is measured, and not what is expected of it. A better loss table or a new estimate of
    # a switch's delay leaves a board's own readings as true as they were, and the judge fits them with the new figures. (Kimi's FW-03 asked
    # for ns and dB in here: every such change would have thrown away the readings of the day when the board was known to be good.)
    asked = [str(ST_FREQS)]
    for kind, g, b, sw, (ns, d1, d2) in rows:
        assert len(sw) <= 10
        asked.append("%s, %d, %d, %d, {%s}" % (kind, g, len(sw), b, ", ".join(
            "{SW_%s, %s}" % (a, "0" if r == "OFF" else r[2]) for a, r in sw)))
        s.append("    {%s, %.4ff, {%.3ff, %.3ff}}," % (asked[-1], ns, d1, d2))
    s.append("};")
    h = 2166136261
    for ch in "\n".join(asked).encode():
        h = ((h ^ ch) * 16777619) & 0xffffffff
    s.append("const uint32_t st_plan_id = 0x%08xu;" % h)
    s.append("const uint8_t st_reach[N_SWITCH][9] = {")
    for x in SWITCHES:
        s.append("    [SW_%s] = {0, %s}," % (x, ", ".join(str(int((x, r) in reach)) for r in RF)))
    s.append("};")
    return "\n".join(s) + "\n"


def sim_h(chans):
    """The board's wiring for the simulated board, from the netlist's pins alone."""
    sw_of = {CI.REF[s]: k for k, s in enumerate(SWITCHES)}
    s = ["/* sim_tables.h: the simulated board's wiring, from the circuit's netlist, pin by pin.", " * %s */" % NOTE, "#pragma once",
         "#include <stdint.h>", "", "enum { W_OPEN, W_GND, W_SWITCH, W_OHMS, W_JACK, W_METER, W_SOURCE, W_ATT };", "",
         "/* what a switch's RF pin is wired to. [0] is RFC, [k] is RFk. mm: the line's length; vias: its transitions */",
         "typedef struct { uint8_t kind, sw, pin; float ohms, mm; uint8_t vias; } sim_wire;", "",
         "static const char *const sim_switch_name[] = {%s};" % ", ".join('"%s"' % x for x in SWITCHES),
         "static const char *const sim_jack_name[] = {%s};" % ", ".join('"%s"' % x for x in JACKS), "",
         "static const sim_wire sim_wires[%d][9] = {" % len(SWITCHES)]
    jack_sw = {pn: k for k, (_, (_, pn)) in enumerate(CI.JACK_NETS.items())}
    assert list(CI.JACK_NETS) == JACKS
    for x in SWITCHES:
        ref, row = CI.REF[x], []
        for p in ["RFC"] + RF:
            net = net_at(ref, p)
            mm = RP.length(NETS[net]) if net in NETS else 0.0
            vias = len(NETS[net].vias) if net in NETS else 0
            others = [(r, n) for r, n in on_net(net) if r in sw_of and not (r == ref and n == p)] if net not in (None, "GND") else []
            kind, a, b, ohms = "W_OPEN", 0, 0, 0.0
            if net == "GND":
                kind = "W_GND"
            elif net is None:
                pass
            elif others:
                assert len(others) == 1, (x, p, net, others)
                kind, a = "W_SWITCH", sw_of[others[0][0]]
                b = 0 if others[0][1] == "RFC" else int(others[0][1][2])
            elif net in jack_sw:
                kind, a = "W_JACK", jack_sw[net]
                mm += RP.length(NETS[CI.JACK_NETS[JACKS[a]][0]]) if CI.JACK_NETS[JACKS[a]][0] in NETS else 0
            elif any(C.parts[r].value == "PE43711" for r, _ in on_net(net)):
                kind = "W_ATT"
            elif any(o == "GND" for _, o in resistors(net)) and len(C.nets[net]) == 2:
                kind, ohms = "W_OHMS", resistors(net)[0][0]
            else:
                det = [r for r, q in C.parts.items() if q.value == "AD8317" and pad_input(r) == net]
                kind = "W_METER" if det else "W_SOURCE"
            row.append("{%s, %d, %d, %g, %.1f, %d}" % (kind, a, b, ohms, mm, vias))
        s.append("    {%s},  /* %s, %s */" % (", ".join(row), x, ref))
    s.append("};")
    # the chain, by following each chip's serial output, and each output to a switch's control pin
    chips, net = [], "SR_DAT"
    hc = [r for r, p in C.parts.items() if p.value.startswith("74HC595")]
    while True:
        nxt = [r for r in hc if net_at(r, "DS") == net]
        if not nxt:
            break
        chips.append(nxt[0])
        net = net_at(nxt[0], "Q7S")
    assert len(chips) == len(hc) and [o for _, o in resistors(net)] == ["SR_RD"], (chips, net)     # by the resistor at the last chip
    for g, (n, _) in PINS.GPIO.items():                 # and each of the controller's pins: on its net, or behind one resistor of its own
        at = C.parts["U1"].type.by_name["GPIO%d" % g][0].num
        at = C.parts["U1"].net[at]
        assert at == n or (len(C.nets[at]) == 2 and [o for _, o in resistors(at)] == [n]), (g, n, at)
    s += ["", "/* the shift registers in the order of the chain; each output's switch and control pin (1 to 4) */",
          "static const char *const sim_chip_name[] = {%s};" % ", ".join('"%s"' % c for c in chips),
          "static const uint8_t sim_chain[%d][8][2] = {" % len(chips)]
    for r in chips:
        q = []
        for k in range(8):
            to = [(a, n) for a, n in on_net(net_at(r, "Q%d" % k)) if a in sw_of]
            assert len(to) == 1
            q.append("{%d, %s}" % (sw_of[to[0][0]], to[0][1][1]))
        s.append("    {%s}," % ", ".join(q))
    s.append("};")
    code = []                                           # what the pull resistors give a switch while nothing drives it
    for x in SWITCHES:
        v = 0
        for k in range(1, 5):
            to = {n for _, n in resistors(net_at(CI.REF[x], "V%d" % k))}
            assert len(to) == 1, (x, k, to)
            v |= (to != {"GND"}) << (k - 1)
        code.append(v)
    s += ["/* V4 V3 V2 V1 at a switch while no shift register drives it: its pull resistors */",
          "static const uint8_t sim_pulled[%d] = {%s};" % (len(code), ", ".join(map(str, code)))]
    leds = sorted((r for r, p in C.parts.items() if p.value == "WS2812B-2020"), key=lambda r: int(r[1:]))
    s += ["#define SIM_LEDS %d" % len(leds), ""]
    s += ["/* the ADCs' channels: 0 a jack's DC tap (index), 1 the meter's detector, 2 the source's, 3 the synthesizer's rail, 4 USB */",
          "typedef struct { uint8_t addr, channel, kind, jack; float r_ref, r_gnd, r_in, r_bleed, c_nf, c_jack_nf; } sim_adc;",
          "static const sim_adc sim_adcs[] = {"]
    code = {"ADC_DC": 0, "ADC_DET_METER": 1, "ADC_DET_SOURCE": 2, "ADC_RAIL_SYN": 3, "ADC_RAIL_USB": 4}
    for ref, a, ch, kind, idx, _, _ in chans:
        net = adc_input(ref, ch)
        rs = resistors(net)
        ref_net = net_at(ref, "REF")
        r_ref = [o for o, n in rs if n == ref_net]
        r_gnd = [o for o, n in rs if n == "GND"]
        r_in = [(o, n) for o, n in rs if n not in (ref_net, "GND")]
        bleed = [o for o, n in resistors(r_in[0][1]) if n == "GND"] if kind == "ADC_DC" else []
        s.append("    {0x%02x, %d, %d, %d, %g, %g, %g, %g, %g, %g}," % (a, ch, code[kind], JACKS.index(idx[2:]) if kind == "ADC_DC" else 0,
                 r_ref[0] if r_ref else 0, r_gnd[0] if r_gnd else 0, r_in[0][0], par(*bleed) if bleed else 0, cap_nf(net),
                 cap_nf(r_in[0][1]) if kind == "ADC_DC" else 0))
    s.append("};")
    det = [r for r, p in C.parts.items() if p.value == "AD8317" and pad_input(r) == "METER"][0]
    s += ["", "/* what the meter's pad takes off, GHz and dB, calculated and not measured: its resistors loaded by the AD8317's own input */",
          "static const float sim_pad[][2] = {%s};" % ", ".join("{%g, %.3f}" % (r[0], pad_db(det, r[0], r[5:7])) for r in AD8317), "",
          "/* losses in dB at 1 and 6 GHz: a switch by throw, a mm of line, a via (gen/rfplan.py, gen/stack.py) */",
          "static const float sim_sw_loss[9][2] = {{0, 0}, %s};" % ", ".join("{%g, %g}" % (
              RP.SW_LOSS[F_LOSS[0]][r], RP.SW_LOSS[F_LOSS[-1]][r]) for r in RF),
          "static const float sim_mm_loss[2] = {%g, %g};" % (stack.LINE_LOSS[F_LOSS[0]], stack.LINE_LOSS[F_LOSS[-1]]),
          "static const float sim_via_loss[2] = {%g, %g};" % (RP.VIA_LOSS[F_LOSS[0]], RP.VIA_LOSS[F_LOSS[-1]]),
          "static const float sim_jack_loss[2] = {%g, %g};      /* a blocking capacitor and a launch */" % (
              RP.CAP_LOSS[F_LOSS[0]] + RP.JACK_LOSS[F_LOSS[0]], RP.CAP_LOSS[F_LOSS[-1]] + RP.JACK_LOSS[F_LOSS[-1]]),
          "#define SIM_MM_PER_NS %.2f" % SPEED, ""]
    return "\n".join(s)


def main(argv):
    st = plan()
    chans, open_v = adc_channels()
    det = [r for r, p in C.parts.items() if p.value == "AD8317" and pad_input(r) == "METER"][0]
    tab = []
    for g, slope, inter, top, least, r, c in AD8317:
        pad = pad_db(det, g, (r, c))
        tab.append((g, slope, inter, pad, top + pad, least + pad))
    meter_max = math.floor(2 * min(r[4] for r in tab if r[0] < 6.0)) / 2
    files = {os.path.join(SRC, "board_pins.h"): pins_h(),
             os.path.join(SRC, "board_tables.h"): tables_h(st, chans, open_v, meter_max),
             os.path.join(SRC, "board_tables.c"): tables_c(st, chans, tab),
             os.path.join(TEST, "sim_tables.h"): sim_h(chans)}
    stale = [p for p, t in files.items() if not os.path.exists(p) or open(p).read() != t]
    start, groups, missed, everything = st
    print("self-test: %d steps and %d base lines; %d of %d throws in reach" % (
        sum(len(g) for g in groups.values()), sum(1 for k in groups if k), len(everything) - len(missed), len(everything)))
    for x in SWITCHES:
        m = sorted(r for a, r in missed if a == x)
        if m:
            print("  out of reach: %s %s" % (x, ", ".join("%s (%s)" % (r, RP.THROWS[x][r]) for r in m)))
    print("an empty jack floats to %.2f V; the meter reads to %+.1f dBm at its pad" % (open_v, meter_max))
    if "--check" in argv:
        for p in stale:
            print("STALE: %s" % os.path.relpath(p, ROOT))
        return 1 if stale else 0
    for p in stale:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(files[p])
        print("wrote %s" % os.path.relpath(p, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
