#!/usr/bin/env python3
"""Every signal path of the built board, hop by hop, from the pads of hardware/BenchRF.kicad_pcb: docs/PATHS.md.

    python3 tools/path_walk.py          writes docs/PATHS.md; exits 1 if a path is missing or wrong

It reads the board file and nothing of gen/: the copper that will be made, not the plan it was made from. The switch's pins are
typed here from the PE42482 data sheet (DOC-75785-5, pin table), a second time and on purpose. What it checks:

1. each instrument jack reaches each board jack, by how many switches, and through which pins;
2. what each end switch shows the instrument, and that every such standard hangs on a throw, never on the common pin;
3. what each port and extras switch can show, and to which side;
4. every RF pin of every switch: nothing on it but RF parts, and no resistor from it to a supply (the pins must sit at 0 V DC);
5. the control lines, from the controller through the shift registers to each switch, against the firmware's tables;
6. each jack's DC side: the tap, the bias, the ADC input it ends at, and the volts there with 0, 3.3 and 25 V on the jack.
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import kids, parse, val                                        # noqa: E402

RFC, THROW = "22", {"24": 1, "2": 2, "4": 3, "6": 4, "13": 5, "15": 6, "17": 7, "19": 8}      # PE42482 pin -> RFn
GND = "GND"


def ohms(v):
    v = v.replace("\u03a9", "").strip()
    for i, ch in enumerate(v):
        if ch in "RrkKM":
            s = v.replace(ch, ".", 1).split()[0].rstrip(".")
            return float("".join(c for c in s if c in "0123456789.")) * {"R": 1, "r": 1, "k": 1e3, "K": 1e3, "M": 1e6}[ch]
    return float(v.split()[0])


class Board:
    def __init__(self):
        d = parse(open(os.environ.get("WALK_BOARD") or os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb"), encoding="utf-8").read())[0]
        self.pads, self.value, self.on = {}, {}, collections.defaultdict(list)
        for f in kids(d, "footprint"):
            p = {val(k, 1): val(k, 2) for k in kids(f, "property")}
            ref = p["Reference"]
            self.value[ref], self.pads[ref] = p.get("Value", ""), {}
            for q in kids(f, "pad"):
                n = kids(q, "net")
                if n and val(q, 1):
                    self.pads[ref][val(q, 1)] = val(n[0], len(n[0]) - 1)
        for ref, ps in self.pads.items():
            for pin, net in ps.items():
                self.on[net].append((ref, pin))

    def two(self, ref):
        return ref[0] in "RCLD" and not ref.startswith("RN") and len(self.pads[ref]) == 2

    def other(self, ref, net):
        return next(n for n in self.pads[ref].values() if n != net) if len(set(self.pads[ref].values())) == 2 else net


def kind(B, ref):
    return "switch" if "PE42482" in B.value[ref] else "jack" if ref[0] == "J" else "part"


def reach(B, net, came, deep, seen=()):
    """All the ways on from `net` that carry RF: a list of (hops, end net, end ref)."""
    out = []
    for ref, pin in B.on[net]:
        if ref == came or ref in seen:
            continue
        if kind(B, ref) == "jack":
            out.append(([(ref, pin, None)], net, ref))
        elif kind(B, ref) == "switch" and deep:
            nexts = THROW if pin == RFC else ({RFC: 0} if pin in THROW else {})
            for q in nexts:
                n2 = B.pads[ref].get(q, "")
                if not n2 or n2.startswith("unconnected") or n2 == GND:
                    continue
                for h, e, r in reach(B, n2, ref, deep - 1, seen + (ref,)):
                    out.append(([(ref, pin, q)] + h, e, r))
        elif ref[0] == "C" and B.two(ref) and B.other(ref, net) != GND:
            for h, e, r in reach(B, B.other(ref, net), ref, deep, seen + (ref,)):
                out.append(([(ref, pin, None)] + h, e, r))
    return out


def shunts(B, net, but=()):
    """What hangs on a net: to ground, to a supply, or away through a resistor."""
    s = []
    for ref, pin in B.on[net]:
        if ref in but or not B.two(ref) or ref[0] == "C" and B.other(ref, net) != GND:
            continue
        s.append("%s %s to %s" % (ref, B.value[ref].split()[0], B.other(ref, net)))
    return s


def throw_shows(B, sw, pin):
    net = B.pads[sw].get(pin, "")
    if net == GND:
        return "SHORT"
    parts = [(r, p) for r, p in B.on[net] if r != sw]
    if not net or net.startswith("unconnected") or not parts:
        return "open"
    rs = [r for r, _ in parts if r[0] == "R" and B.two(r) and B.other(r, net) == GND]
    if rs and len(rs) == len(parts):
        g = sum(1 / ohms(B.value[r]) for r in rs)
        return "%.4g ohm (%s)" % (1 / g, " | ".join(rs))
    return "line " + net


CODE = {0: (1, 0, 0, 0), 1: (0, 0, 0, 0), 2: (0, 1, 0, 0), 3: (0, 0, 1, 0), 4: (0, 1, 1, 0), 5: (0, 0, 0, 1), 6: (0, 1, 0, 1),
        7: (0, 0, 1, 1), 8: (0, 1, 1, 1)}                # the data sheet's Table 5: throw -> V4, V3, V2, V1, with LS low


def uses(B, name, bad):
    """Every throw of every switch: what the firmware's table says is there, against what the board has there."""
    src = open(os.path.join(ROOT, "firmware", "src", "board_tables.c")).read().split("throw_use[N_SWITCH][9] = {")[1].split("\n};")[0]
    pin_of, n = {v: k for k, v in THROW.items()}, 0
    ref_of = {v: k for k, v in name.items()}
    for row in src.strip().split("\n"):
        sw, us = row.split("[SW_")[1].split("]")[0], [u.strip(" },").replace("U_", "") for u in row.split("{")[1].split(",") if u.strip(" },")]
        ref = ref_of[sw]
        for k in range(1, 9):
            net, use, got = B.pads[ref].get(pin_of[k], ""), us[k], throw_shows(B, ref, pin_of[k])
            if got.startswith("line"):
                far = [(r, p) for r, p in B.on[net] if r != ref and r[0] != "D"
                       and not (r[0] == "R" and B.value[r].startswith("10k"))]       # the ESD diode, and the way to ground at DC
                end = far[0][0] if far else ""
                if end[:1] == "C":                       # through the blocking capacitor to a jack
                    end = next((r for r, _ in B.on[B.other(end, net)] if r[0] == "J"), "")
                e = name.get(end, end)
                other = [r for r, _ in B.on[net] if r in name and r != ref]
                ok = (use == e or (use[0] == "T" and use[1:].isdigit() and e == "X" + use[1:]) or (use == "X" and e == "X" + sw[1:])
                      or (use == "THRU" and sw[0] == "E" and e == "E%d" % (int(sw[1:]) + (1 if int(sw[1:]) % 2 else -1)))
                      or (use == "JACK" and e == ("J" + sw[1:] if sw[0] == "E" else "J1" + sw[1:]))
                      or (use == "AUX" and e == {"M1": "J31", "M4": "J32"}.get(sw))
                      or (use in ("EXPA", "EXPB") and e == "J2%d" % (2 * int(sw[1:]) - (use == "EXPA")))
                      or (use == "LINK" and e == {"M1": "U61", "M4": "U62"}.get(sw))
                      or (use in ("METER", "SOURCE") and not other and end[:1] == "R"))
            else:
                ok = {"SHORT": "SHORT", "SHORT2": "SHORT", "OPEN": "open", "OPEN2": "open"}.get(use) == got or (
                    {"LOAD": "49.9 ohm", "R100": "100 ohm", "R25": "24.9 ohm"}.get(use, "-") in got)
            n += ok
            if not ok:
                bad.append("%s RF%d: the firmware has %s there, the board %s" % (sw, k, use, got))
    return n


def control(B, name, bad):
    """From the controller's data line through the chain to every V pin, against the firmware's tables. Lines that agree."""
    src = open(os.path.join(ROOT, "firmware", "src", "board_tables.c")).read()
    code = [int(x, 16) for x in src.split("switch_code[9] = {")[1].split("}")[0].split(",")]
    want = [(CODE[k][0] << 3) | (CODE[k][1] << 2) | (CODE[k][2] << 1) | CODE[k][3] for k in range(9)]
    if code != want:
        bad.append("the firmware's codes %s are not the data sheet's %s" % (code, want))
    pairs = [[t.strip(" {}\n").replace("SW_", "") for t in x.split(",")] for x in
             src.split("chain_switch[N_CHAIN][2] = {")[1].split("};")[0].replace("\n", " ").split("},")]
    ref_of = {v: k for k, v in name.items()}
    net, order, n = "SR_DAT", [], 0
    while True:                                          # 74HC595BQ: 14 DS, 9 Q7S, 15 Q0, 1 to 7 Q1 to Q7
        r = [x for x, p in B.on[net] if "595" in B.value[x] and p == "14"]
        if not r:
            break
        order.append(r[0])
        net = B.pads[r[0]]["9"]
        two = [x for x, p in B.on[net] if x[0] == "R"]                  # through a series resistor, as at the last one
        if len(two) == 1:
            net = B.pads[two[0]][{"1": "2", "2": "1"}[next(p for x, p in B.on[net] if x == two[0])]]
    if len(order) != len(pairs) or not any("RP2354" in B.value[x] for x, _ in B.on[net]):
        bad.append("the chain: %d registers, ends at %s" % (len(order), net))
    for reg, two in zip(order, pairs):
        for k, sw in enumerate(two):
            for v in range(4):
                q = B.pads[reg][("15", "1", "2", "3", "4", "5", "6", "7")[4 * k + v]]
                pin = str(9 + v)                         # PE42482: 9 to 12 are V1 to V4
                if B.pads[ref_of[sw]][pin] == q:
                    n += 1
                else:
                    bad.append("%s Q%d is %s, not %s's V%d" % (reg, 4 * k + v, q, sw, v + 1))
                ends = [B.pads[x][str(9 - int(p))] for x, p in B.on[q] if x.startswith("RN")]
                if len(ends) != 1 or (ends[0] == GND) != (v < 3):
                    bad.append("%s V%d: pulled to %s" % (sw, v + 1, ends))
    for r in ref_of.values():
        if B.pads[r]["1"] != GND:
            bad.append("%s: LS is not low" % name[r])
    return n


AMP = {"3": ("2", "1"), "5": ("6", "7"), "10": ("9", "8"), "12": ("13", "14")}        # TLV9004: IN+ to (IN-, OUT)


def buffered(B, net):
    """The output net of the op amp whose input this net is, if its other input is tied to that output (gain 1)."""
    for ref, pin in B.on[net]:
        if "TLV9004" in B.value[ref] and pin in AMP:
            m, o = (B.pads[ref].get(p) for p in AMP[pin])
            return o if m == o else None
    return None


def main():
    B, bad, L = Board(), [], []
    name = {}
    for ref in B.pads:                                   # the switches by what the board's silkscreen calls them: the common's net
        if kind(B, ref) == "switch":
            name[ref] = {"U1": "T", "U2": "X", "U3": "M", "U4": "P", "U5": "E"}[ref[:2]] + ref[2:]
    say = lambda h: "%s.%s>%s" % (name[h[0]], "RFC" if h[1] == RFC else "RF%d" % THROW[h[1]], "RFC" if h[2] == RFC else "RF%d" % THROW[h[2]]) if h[2] else h[0]      # noqa: E731
    L += ["# Every path, hop by hop", "",
          "Written by `python3 tools/path_walk.py` from the pads and nets of `hardware/BenchRF.kicad_pcb`: do not edit. The switches' pins are",
          "typed there from the data sheet, apart from the generator's. `T1.RFC>RF7` is: into switch T1 at its common pin, out at throw 7.", "",
          "## 1. Instrument to board port", "", "| | Shortest way | Switches |", "|---|---|---|"]
    for i in range(1, 5):
        j = "J1%d" % i
        pin = next(p for p, n in B.pads[j].items() if n != GND)
        ways = collections.defaultdict(list)
        for h, _, end in reach(B, B.pads[j][pin], j, 5):
            ways[end].append(h)
        for b in range(1, 9):
            w = sorted(ways.get("J%d" % b, []), key=lambda h: sum(1 for x in h if x[2]))
            if not w:
                bad.append("I%d cannot reach B%d" % (i, b))
                continue
            n = sum(1 for x in w[0] if x[2])
            if n > 3 + (i in (1, 4)) + ((i, b) in ((1, 1), (2, 1), (3, 8), (4, 8))):
                bad.append("I%d to B%d takes %d switches" % (i, b, n))
            L.append("| I%d-B%d | %s | %d |" % (i, b, " ".join(say(x) for x in w[0][:-1]) + " J%d" % b, n))
    L += ["", "## 2. What each switch's throws lead to", "", "| Switch | Common pin | " + " | ".join("RF%d" % k for k in range(1, 9)) + " |", "|---" * 10 + "|"]
    pin_of = {v: k for k, v in THROW.items()}
    for ref in sorted(name, key=lambda r: name[r]):
        c = throw_shows(B, ref, RFC)
        if not c.startswith("line"):
            bad.append("%s: its common pin shows %s" % (name[ref], c))
        L.append("| %s | %s | %s |" % (name[ref], c, " | ".join(throw_shows(B, ref, pin_of[k]) for k in range(1, 9))))
        got = [throw_shows(B, ref, pin_of[k]) for k in range(1, 9)]
        if name[ref][0] == "E":
            res = sorted(float(g.split()[0]) for g in got if "ohm" in g)
            if got.count("SHORT") != 1 or got.count("open") < 1 or len(res) != 3 or not (24 < res[0] < 26 and 49 < res[1] < 51 and 99 < res[2] < 101):
                bad.append("%s: standards are %s" % (name[ref], got))
        for pin in [RFC] + list(THROW):
            net = B.pads[ref].get(pin, "")
            for r, _ in B.on.get(net, []):
                if net != GND and r[0] == "R" and B.two(r) and B.other(r, net) in ("3V3_RF", "3V3_D", "3V3_S", "VBUS"):
                    bad.append("%s pin %s: %s ties it to %s" % (name[ref], pin, r, B.other(r, net)))
    L += ["", "Read a throw's standard as seen from the switch's common pin, and from nowhere else: an E switch's common pin faces the",
          "instrument, a P switch's and an X switch's as the table's second column says.", "",
          "## 3. The DC side of each jack", "", "| Jack | Its blocking capacitor; what hangs on the switches' side of it | Tap ends at | Volts at the ADC with 0 / open / 3.3 / 25 V on the jack |", "|---|---|---|---|"]
    for j in ["J%d" % b for b in range(1, 9)] + ["J1%d" % i for i in range(1, 5)]:
        net = next(n for n in B.pads[j].values() if n != GND)
        taps = [r for r, _ in B.on[net] if r[0] == "R" and B.other(r, net) != GND]
        block = [r for r, _ in B.on[net] if r[0] == "C" and B.other(r, net) != GND]
        if len(taps) != 1 or len(block) != 1:
            bad.append("%s: taps %s, blocks %s" % (j, taps, block))
            continue
        chain, n, at = [], net, None
        r, seen = taps[0], set()
        while True:                                      # along the resistors to the net with an ADC pin on it
            chain.append(r)
            seen.add(r)
            n = B.other(r, n)
            node = n                                     # where the resistors meet; a buffer may stand between it and the ADC
            n = buffered(B, n) or n
            at = [(a, p) for a, p in B.on[n] if "ADS7828" in B.value[a]]
            more = [x for x, _ in B.on[n] if x[0] == "R" and B.two(x) and x not in seen and B.other(x, n) not in (GND,) and not B.other(x, n).startswith("REF")]
            if at or not more:
                break
            r = more[0]
        if not at:
            bad.append("%s: its tap ends at %s with no ADC" % (j, n))
            continue
        top = sum(ohms(B.value[x]) for x in chain)
        legs = [(ohms(B.value[x]), 2.5 if B.other(x, node).startswith("REF") else 0.0) for x, _ in B.on[node]
                if x[0] == "R" and B.two(x) and x not in seen]
        far = lambda v: (sum(e / q for q, e in legs) + (0 if v is None else v / top)) / (sum(1 / q for q, _ in legs) + (0 if v is None else 1 / top))      # noqa: E731
        vs = [far(v) for v in (0.0, None, 3.3, 25.0)]
        extra = shunts(B, net, but=chain)
        if extra:
            bad.append("%s: also on the jack itself: %s" % (j, extra))
        if len(j) == 2 and not any(x.startswith("D") for x in shunts(B, B.other(block[0], net))):
            bad.append("%s: no ESD diode" % j)
        if not (0 <= vs[0] and vs[3] < 3.3):
            bad.append("%s: the ADC sees %.2f to %.2f V" % (j, vs[0], vs[3]))
        L.append("| %s | %s %s; %s | %s pin %s through %s | %s |" % (
            j, block[0], B.value[block[0]].split()[0], "; ".join(shunts(B, B.other(block[0], net))) or "nothing", at[0][0], at[0][1],
            " ".join("%s %s" % (x, B.value[x].split()[0]) for x in chain), " / ".join("%.2f" % v for v in vs)))
    L += ["", "The reference is taken as 2.50 V and the ADC's input as no load."]
    n, u = control(B, name, bad), uses(B, name, bad)
    L += ["", "## 4. The control lines", "", "Followed on the board from the controller through the thirteen shift registers' outputs to each switch's V1 to V4, and compared",
          "with the firmware's own tables (`firmware/src/board_tables.c`) and the data sheet's truth table (Table 5): %d of 104 lines agree," % n,
          "and with no firmware each switch's resistors give V4 high and V1 to V3 low, which is \"off, every throw terminated\".", "",
          "What the firmware's table says each throw leads to (`throw_use`) is what the board has there: %d of 208 throws." % u]
    L += ["", "## Result", "", "**%s**" % ("%d faults: " % len(bad) + "; ".join(bad) if bad else "0 faults.")]
    open(os.path.join(ROOT, "docs", "PATHS.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(bad) or "every path as it should be")
    print("docs/PATHS.md: %d faults" % len(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
