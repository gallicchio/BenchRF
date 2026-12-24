#!/usr/bin/env python3
"""Where every pull, strap and setting resistor goes, from the schematic's netlist, against the data sheets.

    python3 tools/straps_check.py            exit 1 on a fault. STRAPS_NETLIST in the environment names another netlist

The pin audit reads supply pins and pairs, the path walk the RF paths. Neither sees a resistor or capacitor on the wrong net,
and "every board port is terminated with no firmware" rests on such resistors.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.environ.get("STRAPS_NETLIST") or os.path.join(HERE, "..", "hardware", "checks", "netlist.net")

# (from this pin, through a part of this kind, to this net or pin, why)
WANT = [
    ("U71.13", "R", "3V3_RF", "74HC595 OE high: outputs off until the firmware has filled the chain"),
    ("U61.16", "R", "GND", "PE43711 LE low"),
    ("U62.16", "R", "GND", "PE43711 LE low"),
    ("U4.3", "R", "GND", "the synthesizer's supply off"),
    ("U94.1", "R", "3V3_D", "W25Q128 CS high"),
    ("U63.6", "R", "GND", "AD8317 TADJ: its supply would switch the detector off"),
    ("U64.6", "R", "GND", "AD8317 TADJ"),
    ("U63.3", "C", "GND", "AD8317 CLPF: a ground-referenced capacitor"),
    ("U64.3", "C", "GND", "AD8317 CLPF"),
    ("U65.22", "R", "GND", "MAX2871 RSET"),
    ("U65.7", "R", "U65.20", "MAX2871 loop filter: CP_OUT to TUNE through the last pole"),
    ("U65.20", "C", "GND", "MAX2871 loop filter: the last pole"),
    ("U1.21", "C", "GND", "crystal"),
    ("U1.22", "R", "Y1.3", "crystal: the drive resistor"),
    ("Y1.3", "C", "GND", "crystal"),
    ("U1.46", "R", "3V3_D", "RP2354A VREG_AVDD"),
    ("U93.1", "R", "3V3_RF", "I2C clock"),
    ("U93.6", "R", "3V3_RF", "I2C data"),
    ("J51.A5", "R", "GND", "USB-C CC1"),
    ("J51.B5", "R", "GND", "USB-C CC2"),
]
# (this pin, on this net, why)
TIED = [
    ("U91.12", "GND", "ADS7828 A0: 0x48"), ("U91.13", "GND", "ADS7828 A1"),
    ("U92.12", "3V3_RF", "ADS7828 A0: 0x49"), ("U92.13", "GND", "ADS7828 A1"),
    ("U65.23", "BF", "MAX2871 BIAS_FILT"), ("D100.1", "VLED", "the LEDs behind their diode"), ("D100.2", "VBUS", "the LEDs behind their diode"),
    ("D90.1", "5V_REG", "the regulators behind their diode"), ("D90.2", "VBUS", "the regulators behind their diode"),
    ("U2.3", "5V_REG", "TPS7A2033 EN: always on"), ("U3.3", "5V_REG", "TPS7A2033 EN: always on"),
]


def main():
    text = open(FILE, encoding="utf-8").read()
    net_of, nets = {}, {}
    for block in re.split(r'\(net\s+\(code', text)[1:]:
        name = re.search(r'\(name "/?([^"]*)"', block).group(1)
        for ref, pin in re.findall(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"', block):
            net_of[ref + "." + pin] = name
            nets.setdefault(name, []).append((ref, pin))
    switches = [r for r, v in re.findall(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"', text) if v == "PE42482"]
    want = WANT + [(u + "." + p, "R", n, "PE42482 V%d: all ports terminated is V4 = 1, V1 to V3 = 0" % (k + 1))
                   for u in switches for k, (p, n) in enumerate((("9", "GND"), ("10", "GND"), ("11", "GND"), ("12", "3V3_RF")))]
    tied = TIED + [("U%d.13" % k, "SR_OE_N", "74HC595 OE") for k in range(71, 84)]

    def through(net, kind):
        """The nets on the far side of every two-pin part (or one resistor of an array) of this kind."""
        far = set()
        for ref, pin in nets.get(net, ()):
            if ref.startswith("RN") and kind == "R":
                far.add(net_of.get("%s.%d" % (ref, 9 - int(pin))))
            elif re.fullmatch(kind + r"\d+", ref):
                far.add(net_of.get(ref + (".2" if pin == "1" else ".1")))
        return far

    bad = [] if len(switches) == 26 else ["%d switches found, not 26" % len(switches)]
    for pin, kind, to, why in want:
        goal = net_of.get(to) if "." in to else to
        if goal is None or goal not in through(net_of.get(pin), kind):
            bad.append("%s has no %s to %s (%s)" % (pin, {"R": "resistor", "C": "capacitor"}[kind], to, why))
    for pin, net, why in tied:
        if net_of.get(pin) != net:
            bad.append("%s is on %s, not %s (%s)" % (pin, net_of.get(pin), net, why))
    for b in bad:
        print("  FAULT " + b)
    print("straps: %d resistors, capacitors and ties looked at, %d faults" % (len(want) + len(tied), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
