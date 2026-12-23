"""netlist.py: KiCad's netlist as the emulator wants it, and faults planted in it.

The parts are known by their value, and by the pin numbers of their data sheets (parts.c). What a part is called in our own library, its
pins' names and gen/ are not looked at: those are among the things under test."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from sexp import kid, kids, parse, val                                  # noqa: E402

CHIP, HC595, SWITCH, ADC, TEMP, FLASH, SYNTH, ATT, DET, LED, BUFFER, LDO, USBC, BUTTON, JACK, OPAMP, DIODE, OSC, XTAL, ESD, TEST = range(1, 22)
KIND = [(r"RP2354A", CHIP, 61), (r"74HC595BQ", HC595, 17), (r"PE42482", SWITCH, 25), (r"ADS7828", ADC, 16), (r"TMP117", TEMP, 7), (r"W25Q128JV", FLASH, 8),
        (r"MAX2871", SYNTH, 33), (r"PE43711", ATT, 25), (r"AD8317", DET, 9), (r"WS2812B-2020", LED, 4), (r"SN74LVC2G17", BUFFER, 6), (r"TPS7A2033", LDO, 5),
        (r"USB-C", USBC, 0), (r"button", BUTTON, 2), (r"SMA", JACK, 2), (r"TLV9004", OPAMP, 14), (r"B5819W|M7", DIODE, 2), (r"25 MHz", OSC, 4), (r"12 MHz", XTAL, 4),
        (r"ESD103.*|PESD.*|USBLC6.*", ESD, 6), (r"TP|DEBUG", TEST, 3)]
USB_PINS = ["", "A4", "A9", "B4", "B9", "A5", "B5", "A6", "B6", "A7", "B7"]
SUPPLY_OUT = {LDO: (5,), USBC: (1, 2, 3, 4), DIODE: (1,), CHIP: (48,)}      # the pins that make a supply


def field(node, name):
    k = kid(node, name)
    return val(k) if k else ""


def number(text):
    """'4k7', '49R9 0.1%', '100n', '10n 50V', '0R47', '4u7', '3u3', '1M1' in ohms, farads, henries."""
    m = re.match(r"(\d+)([RkMpnumK]?)(\d*)", text)
    return float("%s.%s" % (m[1], m[3] or 0)) * {"": 1, "R": 1, "k": 1e3, "K": 1e3, "M": 1e6, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3}[m[2]]


class Netlist:
    def __init__(self, path=os.path.join(ROOT, "hardware", "checks", "netlist.net")):
        tree = parse(open(path).read())[0]
        self.value = {field(c, "ref"): field(c, "value") for c in kids(kid(tree, "components"), "comp")}
        self.pins = {r: {} for r in self.value}
        for n in kids(kid(tree, "nets"), "net"):
            for d in kids(n, "node"):
                self.pins[field(d, "ref")][field(d, "pin")] = field(n, "name").lstrip("/")
        self.extra = []                                                 # planted: (net, net, ohms)
        self.planted = []

    # ---- faults
    def swap(self, a, b):
        """Two pins, 'U71.11' and 'U71.12', change places."""
        (r, p), (s, q) = a.split("."), b.split(".")
        self.pins[r][p], self.pins[s][q] = self.pins[s][q], self.pins[r][p]
        self.planted.append("swap %s %s" % (a, b))
        return self

    def open(self, a):
        r, p = a.split(".")
        self.pins[r][p] = "open at %s" % a
        self.planted.append("open " + a)
        return self

    def short(self, a, b, ohms=0.1):
        """A bridge of solder makes one net of two. Between supplies it stays a resistor: board.c looks at what hangs on a supply through one."""
        if ohms < 1 and not any(n == "GND" or re.match(r"\dV|V[A-Z]+$|\dV_|USB_5V", n) for n in (a, b)):
            for d in self.pins.values():
                d.update({p: a for p, n in d.items() if n == b})
        else:
            self.extra.append((a, b, ohms))
        self.planted.append("short %s %s" % (a, b))
        return self

    def change(self, ref, value):
        self.planted.append("%s: %s in place of %s" % (ref, value, self.value[ref]))
        self.value[ref] = value
        return self

    def move(self, a, net):
        r, p = a.split(".")
        self.pins[r][p] = net
        self.planted.append("%s on %s" % (a, net))
        return self

    def remove(self, ref):
        self.planted.append("no " + ref)
        del self.value[ref], self.pins[ref]
        return self

    # ---- what is where
    def kind(self, ref):
        for pat, k, n in KIND:
            if re.fullmatch(pat, self.value[ref]):
                return k, n
        return None, 0

    def of(self, kind):
        return sorted((r for r in self.value if self.kind(r)[0] == kind), key=lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0)))

    def passive(self):
        """Every resistor and coil as (net, net, ohms), every capacitor as (net, net, farads), and what is neither these nor in KIND."""
        res, cap, unknown = [], [], []
        for r, v in self.value.items():
            p = self.pins[r]
            if re.match(r"RN\d", r):
                n, each = v.split("x")
                res += [(p[str(i)], p[str(9 - i)], number(each)) for i in range(1, int(n) + 1)]
            elif re.match(r"R\d", r):
                res.append((p["1"], p["2"], number(v)))
            elif re.match(r"L\d", r):
                res.append((p["1"], p["2"], 0.1))
            elif re.match(r"C\d", r):
                cap.append((p["1"], p["2"], number(v)))
            elif self.kind(r)[0] is None:
                unknown.append(r)
        return res + self.extra, cap, unknown

    def ends(self, net, skip, hops=6):
        """What a signal on this net meets: through every capacitor of 1 nF or more, up to the pins of anything else."""
        seen, todo, out = {net}, [(net, hops)], []
        while todo:
            n, h = todo.pop()
            for r, p in self.at.get(n, ()):
                if (r, p) == skip:
                    continue
                if re.match(r"C\d", r) and number(self.value[r]) >= 1e-9 and h:
                    m = self.pins[r]["2" if p == "1" else "1"]
                    if m not in seen and m != "GND":
                        seen.add(m)
                        todo.append((m, h - 1))
                else:
                    out.append((r, p))
        return out

    def index(self):
        self.at = {}
        for r, d in self.pins.items():
            for p, n in d.items():
                self.at.setdefault(n, []).append((r, p))
        return self.at

    def chain(self):
        """The shift registers in the order in which their serial pins are wired, from the one that the controller feeds."""
        chips = self.of(HC595)
        by_in = {self.pins[r].get("14"): r for r in chips}
        outs = {self.pins[r].get("9") for r in chips}
        first = [r for n, r in by_in.items() if n not in outs]
        order = first[:1]
        while order and self.pins[order[-1]].get("9") in by_in and len(order) < len(chips) and by_in[self.pins[order[-1]]["9"]] not in order:
            order.append(by_in[self.pins[order[-1]]["9"]])
        return order + [r for r in chips if r not in order]
