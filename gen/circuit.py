#!/usr/bin/env python3
"""The circuit, block by block, on the typed model of gen/model.py.

The RF switches' throws are not typed here: they come from gen/rfplan.py's tables, the same tables the copper is drawn
from and the firmware's route table is written from.

References: U1 the controller; U2 to U4 regulators; U11.. trunk switches, U21.. extras, U31 and U34 mode, U41.. port,
U51.. end switches; U61, U62 attenuators; U63, U64 detectors; U65 synthesizer; U71..U83 shift registers; U91, U92 ADCs,
U93 temperature, U94 flash, U96 to U98 the DC taps' buffers. A part that serves one chip carries its number: C411 and C412 are U41's capacitors.
Jacks: J1..J8 board ports B1..B8; J11..J14 instruments I1..I4; J21..J28 expansion; J31, J32 AUX; J41, J42 trigger.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib                                                              # noqa: E402
import model                                                            # noqa: E402
import pins as PINS                                                     # noqa: E402
import rfplan as RP                                                     # noqa: E402
from lib import C, R, rpi                                                   # noqa: E402

REF = {}                                                # the plan's name of an RF chip -> its reference
for _i in range(1, 5):
    REF["T%d" % _i], REF["X%d" % _i] = "U1%d" % _i, "U2%d" % _i
REF["M1"], REF["M4"] = "U31", "U34"
for _j in range(1, 9):
    REF["P%d" % _j], REF["E%d" % _j] = "U4%d" % _j, "U5%d" % _j
REF["A1"], REF["A2"] = "U61", "U62"
NAME_OF = {v: k for k, v in REF.items()}
JACK = {"B%d" % j: "J%d" % j for j in range(1, 9)}      # the plan's name of a jack -> its reference
JACK.update({"I%d" % i: "J1%d" % i for i in range(1, 5)})
JACK.update({"E%d%s" % (i, ab): "J2%d" % (2 * i - 1 + (ab == "B")) for i in range(1, 5) for ab in "AB"})
JACK.update({"AUX1": "J31", "AUX2": "J32"})

# what a jack is called on the board, and the plan's two nets either side of its blocking capacitor
JACK_NETS = {"B%d" % j: ("BJ%d" % j, "BP%d" % j) for j in range(1, 9)}
JACK_NETS.update({"I%d" % i: ("IJ%d" % i, "IP%d" % i) for i in range(1, 5)})
JACK_NETS.update({"E%d%s" % (i, ab): ("XJ%d%s" % (i, ab), "XP%d%s" % (i, ab)) for i in range(1, 5) for ab in "AB"})
JACK_NETS.update({"AUX1": ("AJ1", "AP1"), "AUX2": ("AJ4", "AP4")})
# the LEDs' order along their one wire: beside the jacks, once round the board, then the status LED
LED_ORDER = ["B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "E4B", "E4A", "E3B", "E3A", "AUX2", "I4", "I3", "I2", "I1",
             "AUX1", "E2A", "E2B", "E1A", "E1B", "STATUS"]


def rails(c):
    c.rail("USB_5V", 5.0, lo=4.5, hi=5.5, source="USB-C, at the board's connector")
    c.regulator("R908", "2", "VBUS", 5.0, 0.1, "USB_5V", kind="switch", dropout=0.16)      # 0.47 ohm at 0.34 A
    c.filtered("VLED", "VBUS", 1.0, least=0.3)          # D100, silicon, with R1000's 2 mA: 0.39 to 0.92 V from dark to 78 mA (sim/spice/power.py), so 5.5 V stays under the LEDs' 5.3


def throw_net(sw, what):
    """The net on a switch's throw whose job is `what` (None: left open; "GND": the pin itself is grounded)."""
    k, n = sw[0], int(sw[1])
    if what in ("SHORT", "SHORT2"):
        return "GND"
    if what in ("OPEN", "OPEN2"):
        return None
    if what in ("LOAD", "R100", "R25"):
        return "%s_%s" % (sw, what)
    if k == "P":
        return "X%s_P%d" % (what[1], n) if RP.throw_of("T%s" % what[1], "X") and (
            (n == 1 and what in ("T1", "T2")) or (n == 8 and what in ("T3", "T4"))) else "%s_P%d" % (what, n)
    if k == "E":
        return {"JACK": "BP%d" % n, "THRU": "THRU%d%d" % ((n, n + 1) if n % 2 else (n - 1, n))}[what]
    if k == "T":
        return "T%d_X%d" % (n, n) if what == "X" else "T%d_%s" % (n, what)
    if k == "X":
        return {"EXPA": "XP%dA" % n, "EXPB": "XP%dB" % n}.get(what) or "X%d_%s" % (n, what)
    return {"JACK": "IP%d" % n, "LINK": "LINK%d" % n, "AUX": "AP%d" % n, "METER": "METER", "SOURCE": "SOURCE"}[what]


def common_net(sw):
    k, n = sw[0], int(sw[1])
    return {"P": "EP%d", "E": "EP%d", "X": "T%d_X%d", "M": "TM%d", "T": "TM%d" if n in (1, 4) else "IP%d"}[k].replace(
        "%d", str(n))


def switches(c):
    """The 26 switches: throws and common from the plan's tables, 100 nF and 100 pF each, and four 10 k that hold the
    control pins at V4 = 1, V3 = V2 = V1 = 0, the one code that terminates every throw, until something drives them."""
    c.block = "switches"
    v = {"SHORT": "", "LOAD": "49R9 0.1%", "R100": "100R 0.1%", "R25": "24R9"}
    for sw, thr in RP.THROWS.items():
        ref = REF[sw]
        c.block = {"T": "trunk", "X": "trunk", "M": "trunk", "P": "ports", "E": "ports"}[sw[0]]
        conn = {t: throw_net(sw, w) for t, w in thr.items()}
        c.add(ref, lib.pe42482(), VDD="3V3_RF", LS="GND", GND="GND", NC="GND", EP="GND", RFC=common_net(sw),
              V1=sw + "_V1", V2=sw + "_V2", V3=sw + "_V3", V4=sw + "_V4", **conn)
        n = ref[1:]
        c.two("C%s1" % n, C("100n"), "3V3_RF", "GND")
        c.two("C%s2" % n, C("100p"), "3V3_RF", "GND")
        k = 1
        for t, w in sorted(thr.items()):
            if w in ("LOAD", "R100", "R25"):
                c.two("R%s%d" % (n, {"LOAD": 1, "R100": 2, "R25": 3}[w]), R(v[w]), conn[t], "GND")
                k += 1
        c.add("RN%s" % n, lib.rarray(), **{"4": sw + "_V1", "3": sw + "_V2", "2": sw + "_V3", "1": sw + "_V4",
                                          "5": "GND", "6": "GND", "7": "GND", "8": "3V3_RF"})   # as the pins face it


def jacks(c):
    """Every jack has a blocking capacitor (the switches' RF pins must sit at 0 V DC); the board ports have an ESD diode
    on the switch side of it as well. 10 nF and not more: a DC level plugged in live charges it through the switch
    (design_reviews/2026-12-23_Claude-Opus-5.6_values, finding 4). 1.6 ohm at 10 MHz. Board ports and instruments have a DC tap on the jack's side."""
    for name, ref in JACK.items():
        c.block = "ports" if name[0] == "B" else "trunk"
        jn, pn = JACK_NETS[name]
        c.add(ref, lib.sma(), SIG=jn, GND="GND")
        c.two("C12%s" % ref[1:].zfill(2), C("10n 50V"), jn, pn)
        if name[0] == "B":
            c.two("D%s" % ref[1:], lib.esd_rf(), pn, "GND")


# which four jacks each quad buffer serves, its amplifiers 1 to 4: by where they stand (gen/place.py)
BUFFERS = {"U96": ("B1", "B2", "B3", "B4"), "U97": ("B5", "B6", "B7", "B8"), "U98": ("I1", "I2", "I3", "I4")}


# Jacks with 10 k to ground on the switches' side of the blocking capacitor. Without one a route's switches float to half or more of any DC
# that comes on after the route is made, 12 to 20 V of 25, and stay there; the PE42482 asks for 0 V (sim/spice/hotplug.py). The boards bring
# the DC, and every connection of a board jack passes its own side, so the instruments' jacks go without. Its first pad is on the line, where
# it costs nothing (sim/field/NOTES.md); beside the capacitor, with a track, it cost 5 dB of return loss at 6 GHz. For what is faster than its
# 0.1 ms the firmware watches the DC of what is connected (firmware/src/watch.c).
BLEED = tuple("B%d" % j for j in range(1, 9))


def dc_sense(c):
    """1.1 M from the jack into the middle of 100 k and 100 k across the ADC's own 2.5 V reference: the node sits at 1.25 V
    with nothing on the jack and moves 43.5 mV a volt, so -27.5 to +30 V is the ADC's 0 to 2.5 V. A CMOS buffer stands between:
    the ADC's own inputs leak 1 uA (typical, no limit given), which is 1.1 V at the jack; the buffer's 5 pA. With 25 V on a jack
    and no power on the board it is the buffer's input clamps that carry the 23 uA, and they are rated for 10 mA
    (design_reviews, 2026-12-23: Astra 03, 04, 30; Kimi DC-01, DC-02). The 1.1 M also bleeds a cable's static."""
    c.block = "sense"
    chans = [("B%d" % j, "U91", j - 1) for j in range(1, 9)] + [("I%d" % i, "U92", i - 1) for i in range(1, 5)]
    for name, adc, ch in chans:
        n = "8%s" % JACK[name][1:].zfill(2)
        node = "DC_" + name
        c.two("R%s1" % n, R("1M1"), JACK_NETS[name][0], node)
        c.two("R%s2" % n, R("100k 0.1%"), "REF_%s" % adc[1:], node)        # 0.1 %: an open jack reads 1.25 V within 0.07; with 1 % within 0.33
        c.two("R%s3" % n, R("100k 0.1%"), node, "GND")
        if name in BLEED:
            c.two("R%s4" % n, R("10k"), JACK_NETS[name][1], "GND")
        c.two("C%s1" % n, C("10n"), node, "GND")           # 0.5 ms with the 48 k: sim/spice/dctap.py
    for u, names in BUFFERS.items():
        amp = {}
        for k, name in enumerate(names):
            amp.update({"IN%d+" % (k + 1): "DC_" + name, "IN%d-" % (k + 1): "ADC_" + name, "OUT%d" % (k + 1): "ADC_" + name})
        c.add(u, lib.tlv9004(), **{"V+": "3V3_RF", "V-": "GND"}, **amp)
        c.two("C%s1" % u[1:], C("100n"), "3V3_RF", "GND")
    c.add("U91", lib.ads7828(), VDD="3V3_RF", GND="GND", COM="GND", REF="REF_91", A0="GND", A1="GND", SCL="SCL", SDA="SDA",
          **{"CH%d" % k: "ADC_B%d" % (k + 1) for k in range(8)})
    c.add("U92", lib.ads7828(), VDD="3V3_RF", GND="GND", COM="GND", REF="REF_92", A0="3V3_RF", A1="GND", SCL="SCL",
          SDA="SDA", CH0="ADC_I1", CH1="ADC_I2", CH2="ADC_I3", CH3="ADC_I4", CH4="DET_METER", CH5="DET_SOURCE", CH6="V_SYN",
          CH7="V_USB")
    for u in ("91", "92"):
        c.two("C%s1" % u, C("100n"), "3V3_RF", "GND")
        c.two("C%s2" % u, C("1u"), "REF_" + u, "GND")
    # the synthesizer's supply and the USB's, halved and thirded
    for n, top, node, lo in (("94", "3V3_S", "V_SYN", "100k"), ("95", "VBUS", "V_USB", "49k9")):
        c.two("R%s1" % n, R("100k"), top, node)
        c.two("R%s2" % n, R(lo), node, "GND")
        c.two("C%s1" % n, C("100n"), node, "GND")
    c.add("U93", lib.tmp117(), **{"V+": "3V3_RF", "GND": "GND", "EP": "GND", "SCL": "SCL", "SDA": "SDA", "ADD0": "SDA",
                                 "ALERT": None})
    c.two("C931", C("100n"), "3V3_RF", "GND")
    c.two("R931", R("2k2"), "3V3_RF", "SCL")              # 0.15 us with 198 mm and pins of 10 pF; 4k7 gave 0.36, over the 0.30 allowed
    c.two("R932", R("2k2"), "3V3_RF", "SDA")


def link(c):
    """Two step attenuators in series between the mode switches of instruments 1 and 4: 0 to 63.5 dB."""
    c.block = "link"
    for ref, a, b, le in (("U61", "LINK1", "LINKM", "ATT1_LE"), ("U62", "LINKM", "LINK4", "ATT2_LE")):
        par = {k: "GND" for k in ("C0.25", "C0.5", "C1", "C2", "C4", "C8", "C16")}
        c.add(ref, lib.pe43711(), VDD="3V3_RF", GND="GND", RF1=a, RF2=b, LE=le, CLK="RF_CLK", SI="RF_DAT",
              **{"P/S": "3V3_RF"}, **par)
        c.two("C%s1" % ref[1:], C("100n"), "3V3_RF", "GND")
        c.two("C%s2" % ref[1:], C("100p"), "3V3_RF", "GND")
        c.two("R%s1" % ref[1:], R("10k"), le, "GND")


def detector(c, ref, src, out):
    """An AD8317 behind a pi pad: 1 MHz to 10 GHz, its output falls 22 mV a dB. The chip is specified with 52.3 ohm across
    its input (data sheet, Table 1 and "Input signal coupling"), which is high impedance without it. The pad's last shunt is
    82.5 ohm and that 52.3 ohm in one: 32.0, so 33 ohm. The chip then sees 12 dB less than the pad's input at 0.9 GHz and
    about 13.5 dB less at 5.8 GHz: -38 to +12 dBm at the throw."""
    n = ref[1:]
    a, b = "%s_PAD" % src, "%s_IN" % src
    c.two("R%s1" % n, R("82R5"), src, "GND")
    c.two("R%s2" % n, R("93R1"), src, a)
    c.two("R%s3" % n, R("33R"), a, "GND")
    c.two("C%s1" % n, C("47n"), a, b)
    c.two("C%s2" % n, C("47n"), "%s_LO" % src, "GND")
    c.two("R%s4" % n, R("510R"), "%s_TADJ" % src, "GND")
    c.two("C%s3" % n, C("1n"), "%s_CLPF" % src, "GND")
    c.two("C%s4" % n, C("100n"), "3V3_RF", "GND")
    c.two("C%s5" % n, C("100p"), "3V3_RF", "GND")
    c.two("C%s6" % n, C("10n"), out, "GND")
    c.two("R%s5" % n, R("1k"), "%s_OUT" % src, out)
    c.add(ref, lib.ad8317(), INHI=b, INLO="%s_LO" % src, COMM="GND", EPAD="GND", CLPF="%s_CLPF" % src, VSET="%s_OUT" % src,
          VOUT="%s_OUT" % src, TADJ="%s_TADJ" % src, VPOS="3V3_RF")


def source(c):
    """The self-test source: a MAX2871 (23.5 MHz to 6 GHz) on a supply of its own that is off unless a self-test runs.
    One output through a resistive splitter to instrument 4's mode switch and to a detector, which therefore also hears
    what comes back: a scalar reflectometer."""
    c.block = "source"
    rail = "3V3_S"
    c.add("U65", lib.max2871(), CLK="SYN_CLK_R", DATA="SYN_DAT_R", LE="SYN_LE_R", CE="SYN_CE_R", SW=None, CP_OUT="CP", VCC_CP=rail,
          VCC_PLL=rail, VCC_RF=rail, VCC_VCO=rail, VCC_DIG=rail, VCC_SD=rail, GND_CP="GND", GND_PLL="GND", GND_RF="GND",
          GND_VCO="GND", GND_TUNE="GND", GND_DIG="GND", GND_SD="GND", EP="GND", RFOUTA_P="RFA_P", RFOUTA_N="RFA_N",
          RFOUTB_P=rail, RFOUTB_N=rail, NOISE_FILT="NF", TUNE="TUNE", RSET="RSET", BIAS_FILT="BF", REG="VREG", LD="SYN_LD_R",
          RFOUT_EN="SYN_RFEN_R", REF_IN="REFIN", MUX="SYN_MUX_R")
    # 1 k in every line to the controller: the synthesizer's pins may not be above its supply, which is off most of the
    # time, so a slip in the firmware must not be able to push more than 3 mA into one
    for k, n in enumerate(("CLK", "DAT", "LE", "CE", "RFEN", "LD", "MUX")):
        c.two("R67%d" % (k + 1), R("1k"), "SYN_" + n, "SYN_%s_R" % n)
    for i in range(6):
        c.two("C65%d" % (i + 1), C("100n"), rail, "GND")
    c.two("C657", C("10u", "0603"), rail, "GND")
    c.two("R651", R("10k"), "SYN_CE_R", "GND")
    c.two("R652", R("10k"), "SYN_RFEN_R", "GND")
    c.two("R653", R("5k1"), "RSET", "GND")
    c.two("C658", C("1u"), "NF", "GND")
    c.two("C659", C("1u"), "BF", "GND")
    c.two("C660", C("1u"), "VREG", "GND")
    c.two("C661", C("330p"), "CP", "GND")               # the loop: 70 to 120 kHz at a 25 MHz detector, 49 degrees or more
    c.two("R654", R("820R"), "CP", "LF")
    c.two("C662", C("6n8"), "LF", "GND")
    c.two("R655", R("2k"), "CP", "TUNE")
    c.two("C663", C("150p"), "TUNE", "GND")
    c.add("Y2", lib.osc25(), VDD=rail, GND="GND", OE=rail, OUT="XO")
    c.two("C664", C("100n"), rail, "GND")
    c.two("R656", R("33R"), "XO", "XO_R")
    c.two("C665", C("100n"), "XO_R", "REFIN")
    # open-collector outputs: 50 ohm to the supply at each, flat from the bottom of the band to the top
    c.two("R657", R("49R9 0.1%"), rail, "RFA_P")
    c.two("R658", R("49R9 0.1%"), rail, "RFA_N")
    c.two("C666", C("10n 50V"), "RFA_P", "SRC_A")
    c.two("C667", C("10n 50V"), "RFA_N", "SRC_B")
    c.two("R659", R("49R9 0.1%"), "SRC_B", "GND")
    c.two("R660", R("16R5"), "SRC_A", "SRC_STAR")       # the splitter: 16.5 ohm in each arm, 6 dB to each
    c.two("R661", R("16R5"), "SRC_STAR", "SOURCE")
    c.two("R662", R("16R5"), "SRC_STAR", "REFL")


def detectors(c):
    c.block = "link"
    detector(c, "U63", "METER", "DET_METER")
    c.block = "source"
    detector(c, "U64", "REFL", "DET_SOURCE")


SERIES = {"R702": "SR_CLK", "R703": "SR_LATCH", "R705": "SR_OE_N", "R706": "SR_DAT", "R707": "RF_CLK", "R708": "RF_DAT", "R709": "ATT1_LE",
          "R710": "ATT2_LE"}


def chain(c):
    """Thirteen 74HC595, one after another: a byte is two switches. Their outputs are off until the firmware has filled the
    chain and pulled OE low; the last one's serial output goes back to the controller, which reads the chain back."""
    c.block = "chain"
    data = "SR_DAT"
    for k, (ref, a, b) in enumerate(PINS.CHAIN):
        last = k == len(PINS.CHAIN) - 1
        nxt = "SR_%d" % (k + 1)
        q = {"Q%d" % i: "%s_V%d" % (a, i + 1) for i in range(4)}
        q.update({"Q%d" % (i + 4): "%s_V%d" % (b, i + 1) for i in range(4)})
        c.add(ref, lib.hc595(), VCC="3V3_RF", GND="GND", EP="GND", DS=data, Q7S=nxt, SHCP="SR_CLK", STCP="SR_LATCH",
              OE="SR_OE_N", MR="3V3_RF", **q)
        c.two("C%s1" % ref[1:], C("100n"), "3V3_RF", "GND")
        data = nxt
    c.two("R701", R("4k7"), "3V3_RF", "SR_OE_N")            # against the RP2354A's own pull-down at reset, 36k at least
    # 330 ohm where each line leaves its driver (sim/spice/chain.py): the clock's 300 mm and 13 loads then never step back at the
    # threshold (33 ohm: 0.21 V, a register clocked twice), the attenuators' lines do not overshoot their 3.6 V, and either 3.3 V
    # supply can be missing or shorted with 7 mA in a pin at most
    for ref, net in SERIES.items():
        c.two(ref, R("330R"), net + "_MCU", net)
    c.two("R711", R("330R"), nxt, "SR_RD")


def leds(c):
    c.block = "leds"
    data = "LED_IN"
    c.two("R704", R("100R"), "LED_DAT", "LED_IN")
    c.add("D100", lib.led_diode(), K="VLED", A="VBUS")
    c.two("C1000", C("1u"), "VLED", "GND")
    c.two("R1000", R("2k2"), "VLED", "GND")             # 2 mA through D100 whatever the LEDs do: a drop that is there in the dark too
    for k, name in enumerate(LED_ORDER):
        n = k + 1
        last = k == len(LED_ORDER) - 1
        out = None if last else "LED_%d" % n
        c.add("D1%02d" % n, lib.ws2812(), VDD="VLED", GND="GND", DI=data, DO=out)
        c.two("C10%02d" % n, C("100n"), "VLED", "GND")
        data = out


def power(c):
    """Three TPS7A2033 from the USB's 5 V: the controller's, the RF side's, and the synthesizer's, which is switched.
    R908: a plug pushed in rings the ceramic capacitors to 7 V through the cable, and the regulators take 6.5 V: 0.47 ohm holds it
    to 5.4 V. D90: a port that is switched off or shorted pulls 5 V down faster than the 3.3 V rails, which would then run
    backwards through the regulators (sim/spice/power.py)."""
    c.block = "power"
    for ref, rail, en, imax in (("U2", "3V3_D", "5V_REG", 300), ("U3", "3V3_RF", "5V_REG", 300), ("U4", "3V3_S", "SYN_PWR_EN", 300)):
        c.add(ref, lib.tps7a20(), IN="5V_REG", GND="GND", EN=en, OUT=rail)
        c.regulator(ref, "OUT", rail, 3.3, 0.015, "5V_REG", dropout=0.2, imax=imax)
        n = ref[1:]
        c.two("C%s1" % n, C("1u"), "5V_REG", "GND")
        c.two("C%s2" % n, C("10u", "0603"), rail, "GND")
    c.two("R907", R("100k"), "SYN_PWR_EN", "GND")
    c.two("R908", R("0R47", "0805"), "USB_5V", "VBUS")
    c.add("D90", lib.schottky(), A="VBUS", K="5V_REG")
    c.regulator("D90", "K", "5V_REG", 5.0, 0.1, "VBUS", kind="switch", dropout=0.5)
    c.add("J51", lib.usb_c(), VBUS="USB_5V", GND="GND", CC1="CC1", CC2="CC2", DP="USB_CP", DM="USB_CM", SHIELD="GND")
    c.two("R905", R("5k1"), "CC1", "GND")
    c.two("R906", R("5k1"), "CC2", "GND")
    c.add("D51", lib.usblc6(), IO1="USB_CP", IO1B="USB_CP", IO2="USB_CM", IO2B="USB_CM", VBUS="VBUS", GND="GND")
    c.two("C906", C("1u"), "VBUS", "GND")                 # with C1000 and the regulators' own, about USB's 10 uF at plug-in
    for k, net in enumerate(("VBUS", "3V3_D", "3V3_RF", "3V3_S", "GND")):
        c.add("TP%d" % (k + 1), lib.test_pad(), **{"1": net})


def controller(c):
    """The RP2354A as GPiBridge built it: Raspberry Pi's core-regulator layout, crystal, debug connector and BOOT."""
    c.block = "controller"
    io = {"GPIO%d" % g: PINS.NET.get(g) for g in range(30)}         # None: a spare, left open
    for net in SERIES.values():
        io["GPIO%d" % PINS.GPIO_OF[net]] = net + "_MCU"
    c.add("U1", lib.rp2354a(), IOVDD="3V3_D", ADC_AVDD="3V3_D", USB_OTP_VDD="3V3_D", QSPI_IOVDD="3V3_D", VREG_VIN="3V3_D",
          VREG_AVDD="VREG_AVDD", VREG_PGND="GND", VREG_LX="VREG_LX", VREG_FB="1V1", DVDD="1V1", GND="GND", USB_DM="USB_DM",
          USB_DP="USB_DP", XIN="XIN", XOUT="XOUT", SWCLK="SWCLK", SWDIO="SWDIO", RUN=None, QSPI_SS="QSPI_SS", **io)
    c.two("L1", lib.core_inductor(), "1V1", "VREG_LX")      # its polarity matters: pad 1 to the 1.1 V, as Raspberry Pi has it
    c.two("R11", R("33R"), "3V3_D", "VREG_AVDD")
    c.two("C11", C("4u7"), "VREG_AVDD", "GND")
    c.two("C12", rpi(C("4u7")), "3V3_D", "GND")
    c.two("C13", rpi(C("4u7")), "1V1", "GND")
    for k in range(3):
        c.two("C%d" % (14 + k), C("4u7" if k == 1 else "100n"), "1V1", "GND")     # C15: the second 4.7 uF, at the far side (pin 23) as the data sheet asks
    for k in range(9):                                  # six IOVDD, QSPI, USB, ADC
        c.two("C%d" % (60 + k), C("100n"), "3V3_D", "GND")
    c.add("Y1", lib.crystal(), **{"1": "XIN", "3": "XO_12", "GND": "GND"})
    c.two("R12", R("1k"), "XOUT", "XO_12")
    c.two("C17", C("15p"), "XIN", "GND")
    c.two("C18", C("15p"), "XO_12", "GND")
    c.two("R13", R("27R"), "USB_DP", "USB_CP")
    c.two("R14", R("27R"), "USB_DM", "USB_CM")
    c.add("J52", lib.jst_debug(), SWCLK="SWCLK", GND="GND", SWDIO="SWDIO", MP="GND")
    c.two("R15", R("1k"), "QSPI_SS", "BOOT")
    c.two("SW3", lib.button(), "BOOT", "GND")
    c.two("SW1", lib.button(), "BTN_PORT", "GND")
    c.two("SW2", lib.button(), "BTN_STATE", "GND")
    c.add("U94", lib.w25q128(), VCC="3V3_D", GND="GND", CS="FL_CS_N", CLK="FL_SCK", DI="FL_MOSI", DO="FL_MISO", WP="3V3_D",
          HOLD="3V3_D")
    c.two("C943", C("100n"), "3V3_D", "GND")
    c.two("R943", R("10k"), "3V3_D", "FL_CS_N")


def trigger(c):
    """Trigger in: 1 k into a Schmitt buffer that takes 5 V, 10 k to ground. Trigger out: the other buffer through 49.9."""
    c.block = "trigger"
    c.add("J41", lib.sma(), SIG="TRIG_J", GND="GND")
    c.two("D41", lib.esd_io(), "TRIG_J", "GND")
    c.two("R901", R("1k"), "TRIG_J", "TRIG_B")
    c.two("R902", R("10k"), "TRIG_J", "GND")
    c.two("C907", C("22p"), "TRIG_B", "GND")            # fast 5 V logic through a metre of cable: 4.9 V at U5 in place of 7.0 (6.5 allowed)
    c.add("U5", lib.lvc2g17(), VCC="3V3_D", GND="GND", **{"1A": "TRIG_B", "1Y": "TRIG_IN", "2A": "TRIG_OUT", "2Y": "TRIG_Y"})
    c.two("C905", C("100n"), "3V3_D", "GND")
    c.two("R903", R("10k"), "TRIG_OUT", "GND")
    c.two("R904", R("49R9 0.1%"), "TRIG_Y", "TRIG_O")
    c.add("J42", lib.sma(), SIG="TRIG_O", GND="GND")
    c.two("D42", lib.esd_io(), "TRIG_O", "GND")


# the synthesizer's lines while its supply is off: the firmware's rule (firmware/src/synth.c, tested by the simulated board)
HELD_LOW = ("SYN_CLK", "SYN_DAT", "SYN_LE", "SYN_CE", "SYN_RFEN")
STATES = [
    dict(name="running, synthesizer off", off=("3V3_S",), held_low=HELD_LOW),
    dict(name="self-test, synthesizer on"),
    dict(name="blank or in reset", off=("3V3_S",), configured=False),
]


def build():
    c = model.Circuit("BenchRF")
    for blk in (rails, power, controller, trigger, chain, switches, jacks, dc_sense, link, source, detectors, leds):
        blk(c)
    return c


def main():
    c = build()
    found = c.check(STATES)
    for f in found:
        print("%-8s %-16s %s" % f)
    tree = c.tree({})
    for k, v in tree.items():
        print("  %-8s %s" % (k, {a: (round(b, 1) if isinstance(b, float) else b) for a, b in v.items() if not isinstance(b, (list, dict))}))
    n = sum(1 for p in c.parts.values())
    print("%d parts, %d nets, %d errors, %d other findings" % (
        n, len(c.nets), sum(f[0] == "error" for f in found), sum(f[0] != "error" for f in found)))
    os.makedirs(os.path.join(os.path.dirname(HERE), "build"), exist_ok=True)
    c.dump(os.path.join(os.path.dirname(HERE), "build", "model.json"))
    return 1 if any(f[0] == "error" for f in found) else 0


if __name__ == "__main__":
    sys.exit(main())
