#!/usr/bin/env python3
"""How each chip's symbol is arranged: which pins on which side, in what order, with what gaps.

A symbol is drawn the way its sheet flows: what comes in on the left, what goes out on the right, supplies on
top, grounds below, and empty places (None) where a pin's line carries parts that need the room (a pull-down
hanging from it, a resistor standing on it). Only pin NUMBERS are given here: names and electrical types come from
the part's definition (gen/lib.py), and gen/sch.py define() stops if a pin of the part is missing from its
arrangement or is there twice. A part type with no entry is arranged by the kinds of its pins.
"""
import lib
import pins as PINS
import sch
from kisch import _poly

N = None
A = sch.ARR


def gap(n):
    return [N] * n


def _circle(x, y, r=0.381):
    return ('(circle (center %.3f %.3f) (radius %.3f) (stroke (width 0.2) (type default)) (fill (type none)))' % (x, y, r))


# ---- the RF switch: the common on one side with the four control pins under it, the eight throws on the other, 7.62 mm
#      apart: a standard lies on its throw's line. The fan inside says what the chip does, and which way it faces: a
#      throw is seen from the common pin and from nowhere else. Drawn mirrored where the common is on the right.
SW_ROW = {"RF%d" % (k + 1): 3 * k for k in range(8)}        # each throw's row
RFC_ROW = SW_ROW["RF2"]


def _by_name(ptype):
    return {p.name: p.num for p in ptype.pins}


def _switch_art(hw, y):
    xc, xt = -hw + 6.35, hw - 5.08
    out = [_circle(xc, y(RFC_ROW))]
    for r in SW_ROW.values():
        out.append(_circle(xt, y(r)))
        dx, dy = xt - xc, y(r) - y(RFC_ROW)
        d = (dx * dx + dy * dy) ** 0.5
        out.append(_poly([(xc + 0.5 * dx / d, y(RFC_ROW) + 0.5 * dy / d), (xt - 0.5 * dx / d, y(r) - 0.5 * dy / d)], width=0.1))
    return out


def _switch(ptype):
    n = _by_name(ptype)
    right = [N] * (SW_ROW["RF8"] + 1)
    for name, r in SW_ROW.items():
        right[r] = n[name]
    left = [N] * (SW_ROW["RF8"] + 1)
    left[RFC_ROW] = n["RFC"]
    for k in range(4):
        left[12 + 2 * k] = n["V%d" % (k + 1)]
    grounds = [p.num for p in ptype.pins if p.kind == sch.GND and p.name == "GND"]
    return dict(w=30.48, left=left, right=right, top=[n["VDD"]], bottom=[n["LS"]] + grounds + [n["NC"], n["EP"]],
                art=_switch_art)


A["PE42482"] = _switch(lib.pe42482())

# ---- the link and the detectors
# PE43711: RF1 in on the left, RF2 out on the right, the serial port under the input; the parallel port's seven pins,
# all grounded in serial mode, below that; the grounds along the bottom
A["PE43711"] = dict(w=33.02, left=["5", N, N, "17", "18", "16"] + gap(6) + ["1", "24", "23", "22", "21", "20", "19"], right=["14"],
                    top=["2", "3"], top_x=[-2.54, 2.54], bottom=["4", "6", "7", "8", "9", "10", "11", "12", "13", "15", "25"])
A["AD8317"] = dict(w=17.78, left=["1", N, N, "8", N, N, "6", N, N, "3"], right=["5", N, N, "4"], top=["7"], bottom=["2", "9"])

# ---- the synthesizer: the reference and the controller's lines on the left, the loop filter's pins under them; the
#      outputs on the right, far enough apart for a resistor to stand on each; the three filter pins under those
A["MAX2871"] = dict(
    w=40.64,
    left=["29", N, N, "25", N, "30", N, "1", N, "2", N, "3", N, "4"] + gap(5) + ["26"] + gap(5) + ["22", N, N, N, N, "7", "5"] + gap(5) + ["20"],
    right=gap(5) + ["12"] + gap(9) + ["13"] + gap(5) + ["14", "15"] + gap(5) + ["19", N, N, "23", N, N, "24"],
    top=["6", "10", "28", "32", "17", "16"], top_pitch=5.08, bottom=["8", "9", "27", "31", "21", "18", "11", "33"], bottom_pitch=3.81)
A["25 MHz"] = dict(w=15.24, left=[N, N], right=["3", N], top=["4", "1"], top_x=[-2.54, 2.54], bottom=["2"])

# ---- the shift registers: data straight through from DS to Q7S on the bottom row, the three common lines underneath
A["74HC595BQ"] = dict(w=20.32, left=gap(10) + ["14"], right=["15", "1", "2", "3", N, "4", "5", "6", "7", N, "9"],
                      top=["16", "10"], top_x=[-2.54, 2.54], bottom=["11", "12", "13", "8", "17"], bottom_x=[-7.62, -5.08, -2.54, 5.08, 7.62])

# ---- sensing
A["ADS7828"] = dict(w=20.32, left=[str(k) for k in range(1, 9)] + [N, "11"], right=["14", "15", N, "12", "13", N, N, "10"],
                    top=["16"], bottom=["9"])
A["TLV9004"] = dict(w=20.32, left=["3", N, N, "5", N, N, "10", N, N, "12", N], right=["1", "2", N, "7", "6", N, "8", "9", N, "14", "13"],
                    top=["4"], bottom=["11"])
A["TMP117"] = dict(w=15.24, left=["1", "6", N, "4"], right=["3"], top=["5"], bottom=["2", "7"])

# ---- the controller: the core's regulator, the crystal, USB and the debug port on the left, where their parts are; every
#      GPIO on the right, in groups by where its line goes, whatever its number (gen/pins.py decides that)
GROUPS = [["FL_CS_N", "FL_SCK", "FL_MOSI", "FL_MISO"], ["BTN_PORT", "BTN_STATE"], ["TRIG_IN", "TRIG_OUT"], ["LED_DAT"],
          ["SR_DAT", "SR_CLK", "SR_LATCH", "SR_OE_N", "SR_RD"], ["RF_CLK", "RF_DAT", "ATT1_LE", "ATT2_LE"], ["SCL", "SDA"],
          ["SYN_PWR_EN", "SYN_CLK", "SYN_DAT", "SYN_LE", "SYN_CE", "SYN_RFEN", "SYN_LD", "SYN_MUX"]]


def _rp2354a(ptype):
    n = _by_name(ptype)
    of = {net: str(PINS.QFN[g]) for g, net in PINS.NET.items()}
    right, seen = [], set()
    rest = [[net for net in PINS.NET.values() if not any(net in g for g in GROUPS)]]
    for g in GROUPS + [r for r in rest if r]:
        rows = [of[net] for net in g if net in of]
        if g[0] in ("FL_CS_N", "BTN_PORT"):                 # these lines are wired on the sheet: room for their names
            rows = [x for r in rows for x in (r, N)]
        right += rows + gap(6 if g[0] in ("FL_CS_N", "BTN_PORT") else 1)
        seen |= set(g)
    right += [str(PINS.QFN[g]) for g in range(30) if g not in PINS.NET]                 # the spares, left open
    left = [n["VREG_VIN"], N, N, n["VREG_AVDD"]] + gap(5) + [n["VREG_LX"], N, N, n["VREG_PGND"], N, n["VREG_FB"]] + gap(6) + \
        [n["XIN"]] + gap(5) + [n["XOUT"]] + gap(6) + [n["USB_DP"], N, N, n["USB_DM"]] + gap(3) + [n["SWCLK"], N, n["SWDIO"], N, n["RUN"]] + gap(2) + \
        [n["QSPI_SS"], N] + [n[k] for k in ("QSPI_SCLK", "QSPI_SD0", "QSPI_SD1", "QSPI_SD2", "QSPI_SD3")]
    nums = lambda name: [p.num for p in ptype.pins if p.name == name]                    # noqa: E731
    return dict(w=50.8, left=left, right=right,
                top=nums("DVDD") + [N] + nums("IOVDD") + [n["QSPI_IOVDD"], n["USB_OTP_VDD"], n["ADC_AVDD"]],
                bottom=nums("GND"))


A["RP2354A"] = _rp2354a(lib.rp2354a())
A["W25Q128JV"] = dict(w=17.78, left=["1", N, "6", N, "5", N, "2"], right=["3", N, "7"], top=["8"], bottom=["4"])
A["DEBUG"] = dict(w=12.7, right=["1", N, "3", N, "2"], bottom=["MP"])

# ---- power and USB
A["TPS7A2033"] = dict(w=15.24, left=["1"] + gap(5) + ["3"], right=["5"] + gap(5) + ["4"], bottom=["2"])
A["USB-C"] = dict(w=17.78, right=["A4", "A9", "B4", "B9", N, N, "A5"] + gap(5) + ["B5"] + gap(5) + ["A6", "B6", N, "A7", "B7", N, "A8", "B8"],
                  bottom=["A1", "A12", "B1", "B12", "SH"])
A["USBLC6-2SC6"] = dict(w=15.24, left=["1", N, N, "3"], right=["6", N, N, "4"], top=["5"], bottom=["2"])


# ---- the trigger's buffer, one gate for each direction
def _two_buffers(hw, y):
    out = []
    for r in (0, 8):
        out.append(_poly([(-7.62, y(r) + 2.032), (-3.048, y(r)), (-7.62, y(r) - 2.032), (-7.62, y(r) + 2.032)]))
        out.append(_poly([(-6.98, y(r) - 0.5), (-6.08, y(r) - 0.5), (-6.08, y(r) + 0.5), (-5.18, y(r) + 0.5)], width=0.15))
        out.append(_poly([(-6.48, y(r) - 0.5), (-6.48, y(r) + 0.5), (-6.08, y(r) + 0.5)], width=0.15))
    return out


A["SN74LVC2G17"] = dict(w=25.4, left=["1"] + gap(7) + ["3"], right=["6"] + gap(7) + ["4"], top=["5"], bottom=["2"], art=_two_buffers)
A["WS2812B-2020"] = dict(w=12.7, left=[N, "3"], right=[N, "1"], top=["4"], bottom=["2"])
