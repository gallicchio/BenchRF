#!/usr/bin/env python3
"""bringup/jacks.json: what each jack of the board is and the most it stands, in the words of the bench's route layer (the format
"bench-jacks 1": bench/bench_jacks.py in lab-instrument-control). Written from the circuit, so that a jack which gains a diode or loses
its DC tap changes here by itself. The limits are those printed on the board (gen/board_info.py) and given in docs/COMMANDS.md.

    python3 gen/jacks.py                      writes it; fails if a figure here is not the one in the documents it names
    python3 gen/jacks.py --check              writes nothing; fails if the file is not what the design says now
    python3 gen/jacks.py --with BENCH_JACKS   and loads the result with the route layer's own bench_jacks.py, given by its path

Every figure is a design figure, computed or from a data sheet: no board exists yet. A source is written beside each.
"""
import importlib.util
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board_info as BI                                                 # noqa: E402
import circuit as CI                                                    # noqa: E402
import firmware_tables as FT                                            # noqa: E402
import rfplan as RP                                                     # noqa: E402

OUT = os.path.join(BI.ROOT, "bringup", "jacks.json")
FIELDS = ("direction", "coupling", "impedance_ohm", "dc_v", "max_in_dbm", "max_in_v", "max_out_dbm", "max_out_v", "open_ok")

# The limits as numbers. said() holds each against the words that people read: a change there without one here stops the build.
RF_DBM = [[0, 18], [100e6, 20]]         # at any RF jack while the board has power
DC_V = 25                               # at any RF jack, either sign, connected before it is switched on
LIVE_V = 5                              # the most that may be plugged in live
QUIET_DBM = 0                           # an estimate: the most while switches move at 100 MHz and below
SOURCE_DBM = -4                         # the board's own source, largest setting, where it reaches the switches; the jack gets less
REF_V, REF_TOL = 2.5, 0.01              # the ADS7828's own reference: ADC_VREF in firmware/src/board_tables.h
TRIG_IN_V = [0, 5]
LOGIC_V = 3.3                           # TRIG OUT's driver, on 3V3_D
BAND_HZ = [10e6, 6e9]

SAID = [
    ("gen/board_info.py", lambda: BI.RF_LIMIT, "+%d dBm (+%d dBm under 100 MHz)" % (RF_DBM[1][1], RF_DBM[0][1])),
    ("gen/board_info.py", lambda: BI.DC_LIMIT, "%d V DC" % DC_V),
    ("gen/board_info.py", lambda: " ".join(BI.LIMITS), "TRIG IN: %d to %d V" % tuple(TRIG_IN_V)),
    ("gen/board_info.py", lambda: " ".join(BI.LIMITS), "TRIG OUT: %.1f V output" % LOGIC_V),
    ("gen/board_info.py", lambda: BI.TAGLINE, "10 MHz to 6 GHz"),
    ("docs/COMMANDS.md", None, "+20 dBm from 100 MHz, +18 dBm below"),
    ("docs/COMMANDS.md", None, "Up to %d V may be plugged in live" % LIVE_V),
    ("docs/COMMANDS.md", None, "at %d dBm at the most (an estimate)" % QUIET_DBM),
    ("docs/COMMANDS.md", None, "switching at 100 MHz and below"),
    ("docs/COMMANDS.md", None, "| TRIG IN | %d to %d V |" % tuple(TRIG_IN_V)),
    ("firmware/src/source.h", None, "at its largest setting about %d to -7 dBm reach the switches" % SOURCE_DBM),
    ("gen/firmware_tables.py", None, "#define ADC_VREF %.1ff" % REF_V),
]


def said():
    """Every figure above, in the words of the file that people read."""
    bad = []
    for path, get, words in SAID:
        text = get() if get else open(os.path.join(BI.ROOT, path), encoding="utf-8").read()
        if words not in text:
            bad.append("%s no longer says %r" % (path, words))
    return bad


def ohms(value):
    """'1M1', '49R9 0.1%', '10k' -> ohms."""
    m = re.fullmatch(r"(\d+)([RkM])(\d*)", value.split()[0])
    return float("%s.%s" % (m[1], m[3] or "0")) * {"R": 1, "k": 1e3, "M": 1e6}[m[2]]


class Walk:
    """The circuit, asked what hangs on a net."""

    def __init__(self):
        self.c = CI.build()
        self.at = {}                                                    # (ref, pin) -> net
        for net, nodes in self.c.nets.items():
            for ref, pin in nodes:
                self.at[(ref, pin)] = net

    def two(self, net, prefix):
        """[(ref, value, the net at its other end)] of the two-pin parts of a kind on a net."""
        out = []
        for ref, pin in self.c.nets.get(net, []):
            p = self.c.parts[ref]
            if p.type.prefix == prefix and not p.dnp:
                other = [n for (r, q), n in self.at.items() if r == ref and q != pin]
                if len(other) == 1:
                    out.append((ref, p.value, other[0]))
        return out

    def rf_jack(self, name):
        """What is at an RF jack: the capacitor in series, a diode behind it, a DC tap before it and where that floats to."""
        jn, pn = CI.JACK_NETS[name]
        caps = [(r, v) for r, v, o in self.two(jn, "C") if o == pn]
        assert len(caps) == 1 and len(self.c.nets[jn]) == 2 + len(self.two(jn, "R")), (name, "more than a jack, a capacitor and a tap on its net")
        got = dict(ref=CI.JACK[name], cap=caps[0], diode=[(r, v) for r, v, o in self.two(pn, "D") if o == "GND"],
                   bleed=[(r, v) for r, v, o in self.two(pn, "R") if o == "GND"], tap=None)
        taps = self.two(jn, "R")
        if taps:
            (ref, value, node), = taps
            legs = [(r, v, o) for r, v, o in self.two(node, "R") if r != ref]
            up = [(r, v) for r, v, o in legs if o.startswith("REF_")]
            down = [(r, v) for r, v, o in legs if o == "GND"]
            assert len(up) == 1 and len(down) == 1, (name, "the tap is not two resistors across a reference")
            tol = max(float(v.split()[1].rstrip("%")) / 100 if " " in v else 0.01 for _, v in up + down)
            ru, rd = ohms(up[0][1]), ohms(down[0][1])
            volts = [REF_V * (1 + s * REF_TOL) * rd * (1 + s * tol) / (ru * (1 - s * tol) + rd * (1 + s * tol)) for s in (-1, 1)]
            got["tap"] = dict(ref=ref, ohm=ohms(value) + ru * rd / (ru + rd), volts=volts, parts="%s, %s and %s" % (ref, up[0][0], down[0][0]))
        return got


def jack_table():
    w = Walk()
    chans, open_v = FT.adc_channels()
    band = math.ceil(100 * FT.OPEN_MARGIN * FT.open_spread(chans)) / 100
    reads = [round(open_v - band, 2), round(open_v + band, 2)]
    peak = 2 * math.sqrt(2 * 50 * 10 ** (SOURCE_DBM / 10) / 1000)       # the source into an open circuit, volts
    jacks = {}
    classes = {}
    for name in CI.JACK:
        j = w.rf_jack(name)
        tap = j["tap"]
        kind = (j["cap"][1], bool(j["diode"]), bool(j["bleed"]), bool(tap), name in ("I2", "I3"))
        if kind in classes:
            jacks[name] = {"same_as": classes[kind]}
            continue
        classes[kind] = name
        volts = int(j["cap"][1].split()[1].rstrip("V"))
        assert volts >= 2 * DC_V, (name, "the capacitor's voltage is less than twice the DC limit")
        dc = [round(tap["volts"][0] - 0.005, 2), round(tap["volts"][1] + 0.005, 2)] if tap else [0, 0]
        out_v = [round(dc[0] - peak - 0.05, 1), round(dc[1] + peak + 0.05, 1)]
        made = "gen/circuit.py, jacks(): %s with %s (%s) in series%s" % (
            j["ref"], j["cap"][0], j["cap"][1],
            ", and behind that %s (%s) and %s (%s) to ground" % (j["diode"][0][0], j["diode"][0][1], j["bleed"][0][0], j["bleed"][0][1]) if j["diode"] else "")
        note = ("It puts out nothing by itself, except in a self-test (*TST?) and while the board's own source is at it (:SOURce:PORT): "
                "max_out is that. Below 10 MHz it is out of the board's band, and nobody has rated it there. ")
        if tap:
            note += ("An empty jack floats to %.2f V through %.2f Mohm, about a microampere into a short; the board itself reads %.2f to %.2f V "
                     "there as OPEN, and a bias in that band looks the same to it." % (open_v, tap["ohm"] / 1e6, reads[0], reads[1]))
        else:
            note += "Nothing on the board reads its DC, and nothing watches it."
        if name in ("I2", "I3"):
            note += " Until the firmware runs it is an open circuit, not 50 ohm: its switch has no resistor that parks it."
        jacks[name] = {
            "direction": "both", "coupling": "AC", "impedance_ohm": 50, "dc_v": dc, "max_in_dbm": RF_DBM, "max_in_v": [-DC_V, DC_V],
            "max_out_dbm": SOURCE_DBM, "max_out_v": out_v, "open_ok": True,
            "sources": {
                "direction": "gen/rfplan.py: every route is switches and lines, which pass both ways",
                "coupling": made,
                "impedance_ohm": "docs/COMMANDS.md, \"Routes\": 50 ohm, connected or not, while the board has power; computed, with the PE42482's data sheet",
                "dc_v": ("gen/circuit.py, dc_sense(): %s, half of the ADC's 2.5 V reference (1 %%) through %.2f Mohm; computed"
                         % (tap["parts"], tap["ohm"] / 1e6)) if tap else "gen/circuit.py, jacks(): nothing but the capacitor is on the jack",
                "max_in_dbm": "gen/board_info.py, RF_LIMIT, as printed at the jacks; docs/COMMANDS.md, \"How much it stands\", has the reasons "
                              "(the PE42482's data sheet). From a 50 ohm source, with the board powered",
                "max_in_v": "gen/board_info.py, DC_LIMIT: %d V DC, connected before it is switched on; at most %d V may be plugged in live "
                            "(docs/COMMANDS.md, computed in sim/spice/NOTES.md)" % (DC_V, LIVE_V),
                "max_out_dbm": "firmware/src/source.h: the board's own source at its largest setting, where it reaches the switches; the jack "
                               "gets less by the way to it. Computed, not measured",
                "max_out_v": "computed here: dc_v, and that source into an open circuit (%.2f V peak)" % peak,
                "open_ok": "docs/COMMANDS.md, \"Routes\": a port that is not connected ends in 50 ohm inside the board",
            },
            "note": note,
        }

    # the two trigger jacks: held against the circuit, part by part
    j_in = {r: (v, o) for r, v, o in w.two("TRIG_J", "R")}
    pull = [ohms(v) for v, o in j_in.values() if o == "GND"]
    assert len(pull) == 1 and w.two("TRIG_J", "D") and w.c.nets["TRIG_J"][0][0] == "J41", "TRIG IN is not a jack, a diode, a pull-down and a series resistor"
    j_out = w.two("TRIG_O", "R")
    assert len(j_out) == 1 and j_out[0][2] == "TRIG_Y" and "J42" in [r for r, _ in w.c.nets["TRIG_O"]], "TRIG OUT is not a driver behind one resistor"
    jacks["TRIG IN"] = {
        "direction": "in", "coupling": "DC", "impedance_ohm": pull[0], "dc_v": [0, 0], "max_in_dbm": None, "max_in_v": TRIG_IN_V,
        "max_out_dbm": "none", "max_out_v": "none", "open_ok": True,
        "sources": {
            "direction": "gen/circuit.py, trigger(): J41 into a Schmitt buffer",
            "coupling": "gen/circuit.py, trigger(): no capacitor",
            "impedance_ohm": "gen/circuit.py, trigger(): %s to ground" % [r for r, (v, o) in j_in.items() if o == "GND"][0],
            "dc_v": "gen/circuit.py, trigger(): pulled to ground",
            "max_in_v": "gen/board_info.py, LIMITS, as printed at the jack; docs/COMMANDS.md, \"How much it stands\"",
            "max_out_dbm": "it is an input", "max_out_v": "it is an input",
            "open_ok": "gen/circuit.py, trigger(): the pull-down holds it low",
        },
        "note": "A logic input for edges now and then: a rising edge steps a list. No RF limit is given, because a sine about 0 V goes below 0 V.",
    }
    jacks["TRIG OUT"] = {
        "direction": "out", "coupling": "DC", "impedance_ohm": round(ohms(j_out[0][1])), "dc_v": [0, LOGIC_V], "max_in_dbm": None, "max_in_v": [0, 0],
        "max_out_dbm": "none", "max_out_v": [0, LOGIC_V], "open_ok": True,
        "sources": {
            "direction": "gen/circuit.py, trigger(): a buffer's output to J42",
            "coupling": "gen/circuit.py, trigger(): no capacitor",
            "impedance_ohm": "gen/circuit.py, trigger(): %s (%s) in series" % (j_out[0][0], j_out[0][1]),
            "dc_v": "gen/circuit.py, trigger(): 3.3 V logic, low but for a pulse of 10 us after each step",
            "max_in_v": "docs/COMMANDS.md, \"How much it stands\": nothing may drive it; another output on it, 5 V or a short can destroy its driver",
            "max_out_dbm": "it puts out pulses, no RF",
            "max_out_v": "gen/board_info.py, LIMITS: 3.3 V into a high impedance, about 1.4 V into 50 ohm (docs/COMMANDS.md)",
            "open_ok": "an output behind its series resistor",
        },
        "note": "max_in_v of 0 to 0 means: connect it to inputs only.",
    }

    routes = json.load(open(os.path.join(BI.ROOT, "sim", "aslaid", "routes.json")))["routes"]
    assert len(routes) == 32
    loss = [[g * 1e9] + [round(f(r["loss%d" % g][k] for r in routes), 1) for f, k in ((min, 0), (max, 0), (max, 2))] for g in (1, 3, 6)]
    matrix = {
        "band_hz": BAND_HZ,
        "max_switching_dbm": [[0, QUIET_DBM], [100e6 + 1, RF_DBM[1][1]]],
        "live_plug_v": LIVE_V,
        "loss_db": [x[:3] for x in loss],
        "loss_most_db": [[x[0], x[3]] for x in loss],
        "empty_reads_v": reads,
        "dc_refused_v": 0.5,
        "source_dbm": SOURCE_DBM,
        "own_file_sets": ["BOARD", "SELFTEST", "FACTORY"],
        "leaks": leaks(),
        "sources": {
            "band_hz": "gen/board_info.py, TAGLINE",
            "max_switching_dbm": "docs/COMMANDS.md, \"How much it stands\": while switches move at 100 MHz and below the RF is off, or at "
                                 "%d dBm at the most, which is an estimate; above 100 MHz the jacks' own limit" % QUIET_DBM,
            "live_plug_v": "docs/COMMANDS.md, \"How much it stands\"; computed in sim/spice/NOTES.md",
            "loss_db": "sim/aslaid/routes.json: the 32 routes at 1, 3 and 6 GHz, the least and the most, with typical switches; computed from the copper as laid",
            "loss_most_db": "the same, the longest route with every switch at its data sheet's largest loss",
            "empty_reads_v": "gen/firmware_tables.py, DC_OPEN_V and DC_OPEN_BAND_V: what the board's own reading of a jack calls OPEN",
            "dc_refused_v": "docs/COMMANDS.md, \"DC\": the limit at power-up (:LIMit:DC), either sign",
            "source_dbm": "firmware/src/source.h: see the jacks' max_out_dbm",
            "leaks": "sim/field/routes.json, jacks and jacks_two_apart: out of one jack's coax into the other's, computed by field solves of I1 with I2 "
                     "and I3 and of B3 with B4 and B5, good to about 2 dB; the other pairs are taken to be like them (docs/COMMANDS.md, \"What "
                     "leaks\"). Not computed, so not here: jacks further apart, and AUX1, AUX2 and the expansion jacks, which stand on the "
                     "instruments' edge at the same 14 mm",
            "own_file_sets": "docs/COMMANDS.md, \"Calibration files\": no file of a user's is written into these (-258)",
        },
    }
    assert "anything from %.2f to %.2f V is taken for an empty jack" % tuple(reads) in open(os.path.join(BI.ROOT, "docs", "COMMANDS.md"), encoding="utf-8").read(), reads
    return {
        "format": "bench-jacks 1",
        "board": BI.NAME,
        "made_from": "gen/jacks.py of %s, revision %s of %s: from gen/circuit.py, gen/board_info.py, gen/firmware_tables.py, sim/aslaid/routes.json and the "
                     "documents each source names. Design figures, computed or from data sheets: no board exists yet" % (BI.URL, BI.REV, BI.DATE),
        "note": beside(),
        "jacks": jacks,
        "matrix": matrix,
    }


def leaks():
    """What goes from one jack to another through the air, for the route layer: [side by side, one jack between], [Hz, dB], of each edge's jacks."""
    solved = json.load(open(os.path.join(BI.ROOT, "sim", "field", "routes.json")))
    return [{"jacks": ["%s%d" % (kind, n) for n in range(1, last + 1)],
             "leak_db": [[[hz, -round(db)] for hz, db in zip((1e9, 3e9, 6e9), solved[key][kind]["coax"])] for key in ("jacks", "jacks_two_apart")]}
            for kind, last in (("I", 4), ("B", 8))]


def beside():
    """For people: which jacks stand side by side, and what goes from one into the next through the air. The format has no field for it."""
    north = sorted((n for n in CI.JACK if n[0] == "B"), key=lambda n: RP.PORT_X[int(n[1:])])
    south = sorted(RP.SOUTH_X, key=RP.SOUTH_X.get)
    for row, at in ((north, lambda n: RP.PORT_X[int(n[1:])]), (south, RP.SOUTH_X.get)):
        assert all(abs(at(q) - at(p) - 14.0) < 1e-6 for p, q in zip(row, row[1:])), row     # the two solved pairs stand 14 mm apart: so do all others
    solved = json.load(open(os.path.join(BI.ROOT, "sim", "field", "routes.json")))
    leak, far = ({k: solved[key][k]["coax"] for k in "IB"} for key in ("jacks", "jacks_two_apart"))   # dB down at 1, 3 and 6 GHz, out of the other jack's coax
    less = {k: [f - n for f, n in zip(far[k], leak[k])] for k in "IB"}
    words = ("between two instruments' jacks -%.0f dB at 1 GHz, -%.0f dB at 3 GHz and -%.0f dB at 6 GHz; between two board ports -%.0f, -%.0f and -%.0f dB"
             % (*leak["I"], *leak["B"]))
    more = ("With one jack between them, 28 mm, it is %.0f to %.0f dB less between two instruments' jacks (-%.0f, -%.0f and -%.0f dB) and %.0f to %.0f dB less "
            "between two board ports (-%.0f, -%.0f and -%.0f dB)" % (min(less["I"]), max(less["I"]), *far["I"], min(less["B"]), max(less["B"]), *far["B"]))
    said = " ".join(open(os.path.join(BI.ROOT, "docs", "COMMANDS.md"), encoding="utf-8").read().split())
    for w in (words, more):
        if w not in said:
            sys.exit("docs/COMMANDS.md, \"What leaks\", no longer says what sim/field/routes.json has: %s" % w)
    return ("Two jacks side by side, 14 mm apart, leak into each other through the air, whatever is routed (computed: sim/field/NOTES.md, item 17; "
            "docs/COMMANDS.md, \"What leaks\"): %s. %s. Along one edge the jacks stand in this order: %s. Along the other: %s. An analyzer's two "
            "ports, and an output and a sensitive input of a board under test, go on jacks that are not side by side."
            % (words, more, ", ".join(south), ", ".join(north)))


def problems(table):
    """The format's own rules, as bench_jacks.py has them: every field written down, and a source for every one that is not null."""
    out = []
    for name, j in table["jacks"].items():
        if set(j) == {"same_as"}:
            if "same_as" in table["jacks"].get(j["same_as"], {"same_as": 0}):
                out.append("%s: same_as %s, which has no fields of its own" % (name, j["same_as"]))
            continue
        out += ["%s: %s is missing" % (name, f) for f in FIELDS if f not in j]
        out += ["%s: %s has no source" % (name, f) for f in FIELDS if j.get(f) is not None and not j["sources"].get(f)]
        out += ["%s: a source for %s, which is null" % (name, f) for f in j["sources"] if j.get(f) is None]
    out += ["matrix: %s has no source" % k for k in table["matrix"] if k != "sources" and k not in table["matrix"]["sources"]]
    return out


def main(argv):
    bad = said()
    table = jack_table()
    bad += problems(table)
    text = json.dumps(table, indent=1, ensure_ascii=False) + "\n"
    if "--check" in argv:
        if not os.path.exists(OUT) or open(OUT, encoding="utf-8").read() != text:
            bad.append("bringup/jacks.json is not what the design says now: python3 gen/jacks.py")
    elif not bad:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(text)
    if "--with" in argv and not bad:
        spec = importlib.util.spec_from_file_location("bench_jacks", argv[argv.index("--with") + 1])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        try:
            loaded = mod.load(OUT)
            left = {n: loaded.jack(n).unknown() for n in loaded.names() if loaded.jack(n).unknown()}
            print("bench_jacks.py loads it: %d jacks; still unknown: %s" % (len(loaded.names()), left or "nothing"))
        except mod.TableError as e:
            bad.append("bench_jacks.py refuses it: %s" % e)
    for b in bad:
        print("WRONG:", b)
    full = [n for n, j in table["jacks"].items() if "same_as" not in j]
    print("bringup/jacks.json: %d jacks, %d kinds (%s); an empty jack reads %.2f to %.2f V; loss at 6 GHz %.1f to %.1f dB"
          % (len(table["jacks"]), len(full), ", ".join(full), *table["matrix"]["empty_reads_v"], *table["matrix"]["loss_db"][2][1:]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
