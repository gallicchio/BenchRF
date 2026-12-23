#!/usr/bin/env python3
"""The toolbox the sheets are drawn with: hand-arranged drawings of the model.

After CostasLink-PYNQ-Z2's gen/sch_util.py and gen/sch_blocks.py, which drew that board's sheets the way Jason
asked for over many prompts (CLAUDE_PCB.md section 4): the signal left to right on wires, a series part lying on
its line, a shunt hanging from its node, each supply pin's capacitors at the pin, a note under each chip saying
what it is and what it is for. On that board the drawing was the source of the circuit. Here the model is
(gen/blocks.py), so every helper takes a part's REFERENCE and draws that part of the model: its value, footprint
and nets are looked up, never typed. What is drawn is then compared with the model twice: by check() here, at
once and with coordinates, and by KiCad's own netlist of the saved sheets (gen/draw.py).

A sheet module calls begin(), places chips with chip(), two-pin parts with H(), V(), down(), up() and ser(), draws
wires with W(), names nets with port() and tag(), writes notes with note() and about(), and ends with done().
Coordinates are millimetres, x to the right, y DOWN, on the 1.27 mm grid.
"""
import collections
import inspect
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import kisch                                                            # noqa: E402
from kisch import _hdr, _pin, _rect, _poly                              # noqa: E402
from model import PWR, GND, IN, OUT, IO, OD, PAS, ANA, NC, LVDS_IN, LVDS_OUT   # noqa: E402

NAME = "CostasLink-FMC"
G = 2.54
NOTE = (255, 255, 194)          # yellow: explanation
SIG = (214, 236, 255)           # blue: what is on the wire
ETYPE = {PWR: "power_in", GND: "power_in", IN: "input", LVDS_IN: "input", OUT: "output", LVDS_OUT: "output",
         IO: "bidirectional", OD: "open_collector", PAS: "passive", ANA: "passive", NC: "no_connect"}
SHAPE = {IN: "input", LVDS_IN: "input", OUT: "output", LVDS_OUT: "output", IO: "bidirectional", OD: "output"}
# KiCad's own two-pin symbols, copied into the project's library under the project's name
STOCK_FROM = {"R": "Device:R", "C": "Device:C", "L": "Device:L", "FB": "Device:FerriteBead", "D": "Device:D",
              "LED": "Device:LED", "TH": "Device:Thermistor_NTC", "J": "Connector:Conn_Coaxial"}
STOCK = {k: "%s:%s" % (NAME, v.split(":")[1]) for k, v in STOCK_FROM.items()}
FOOT = {("R", "0402"): "Resistor_SMD:R_0402_1005Metric", ("R", "0603"): "Resistor_SMD:R_0603_1608Metric",
        ("C", "0402"): "Capacitor_SMD:C_0402_1005Metric", ("C", "0603"): "Capacitor_SMD:C_0603_1608Metric",
        ("C", "0805"): "Capacitor_SMD:C_0805_2012Metric", ("C", "1206"): "Capacitor_SMD:C_1206_3216Metric",
        ("FB", "0603"): "Inductor_SMD:L_0603_1608Metric", ("FB", "0402"): "Inductor_SMD:L_0402_1005Metric",
        ("L", "0402"): "Inductor_SMD:L_0402_1005Metric", ("L", "0603"): "Inductor_SMD:L_0603_1608Metric",
        ("L", "4020"): "Inductor_SMD:L_Changjiang_FNR4020S",       # a shielded 4 x 4 x 2 mm power inductor
        ("D", "SMA"): "Diode_SMD:D_SMA", ("D", "SOD-123F"): "Diode_SMD:D_SOD-123F", ("D", "SOD-123"): "Diode_SMD:D_SOD-123",
        ("L", "1008"): "Inductor_SMD:L_1008_2520Metric",
        ("R", "0805"): "Resistor_SMD:R_0805_2012Metric", ("R", "1206"): "Resistor_SMD:R_1206_3216Metric",
        ("LED", "0603"): "LED_SMD:LED_0603_1608Metric",
        ("TH", "0402"): "Resistor_SMD:R_0402_1005Metric"}
POLAR = ("D", "LED")            # two-pin parts that are not the same either way round

S = None                        # the kisch.Sch being drawn
M = None                        # the model
SHEET = None                    # this sheet's short name
DRAWN = {}                      # reference -> the sheet it is drawn on, over every sheet
PENDING = []                    # notes wait until the sheet is drawn; flush() then places each clear of everything
WIRE_ORIGIN = {}                # (x0, y0, x1, y1) -> "file:line" of the call that drew the wire
GLABELS = []                    # (x, y, name) of this sheet's global labels
PLACED = {}                     # reference -> its handle, this sheet
SOURCES = set()                 # (part type's value, pin name): a regulator's output, drawn as a power output
TRISTATE = {("LMG1025-Q1", "OUTH")}
UNIT_OF = {}
SIDE_OF = {}
ARR = {}                        # a part type's value -> how its symbol is arranged (gen/sch_sym.py fills it)
FLAGS = []                      # nets given a PWR_FLAG, over every sheet
_flag_n = [0]


def snap(v):
    return kisch.snap(v)


def foot(ptype):
    """The footprint's full name: a two-pin part's from its package, an IC's as its definition gives it."""
    fp = ptype.footprint or ""
    return fp if ":" in fp or not fp else FOOT[(ptype.prefix, fp)]


def lib_id(ptype):
    return "%s:%s" % (NAME, re.sub(r"[^A-Za-z0-9_+.-]", "_", ptype.value))


# nodes behind a ferrite that read as rails of their own and are drawn with a rail's flag (the others the model
# calls "derived" are a chip's bias node or an amplifier's output: wires)
FLAG_AS_RAIL = {"5V5_GB_RX", "5V5_GB_TX", "12V_PA", "JACK_IN"}


def is_supply(net):
    return net == "GND" or net in M.rails or net in FLAG_AS_RAIL


# ---- symbols ----------------------------------------------------------------------------------------------------------
# Pins whose direction this design fixes: the eight-bit translator's DIR pins are strapped A to B, so its A side is
# inputs (D+2 grounds three of them: bidirectional pins on ground were ERC warnings) and its B side outputs
FIXED_DIR = {("SN74AXC8T245", "A%d" % k): "input" for k in range(1, 9)}
FIXED_DIR.update({("SN74AXC8T245", "B%d" % k): "output" for k in range(1, 9)})


def _etype(ptype, p, src):
    et = "tri_state" if (ptype.value, p.name) in TRISTATE else FIXED_DIR.get((ptype.value, p.name), ETYPE[p.kind])
    if (ptype.value, p.name) in SOURCES:
        et = "passive" if p.name in src else "power_out"
        src.add(p.name)
    return et


def _default_arr(ptype):
    a = {"left": [], "right": [], "top": [], "bottom": []}
    for p in ptype.pins:
        where = ("top" if p.kind == PWR else "bottom" if p.kind == GND else
                 "left" if p.kind in (IN, LVDS_IN, ANA, PAS) else "right")
        a[where].append(p.num)
    return a


def define(ptype):
    """The symbol of an IC: a box arranged as ARR says (pin numbers on each side, None for an empty place), or by
    the kinds of its pins: inputs left, outputs right, supplies on top, grounds below. Names and electrical types
    come from the part's definition. Every pin of the part must be in the arrangement exactly once."""
    lid = lib_id(ptype)
    if kisch.SYMS.has(lid):
        return lid
    name = lid.split(":", 1)[1]
    a = ARR.get(ptype.value) or _default_arr(ptype)
    by = {p.num: p for p in ptype.pins}
    stacked = [m for v in a.get("stack", {}).values() for m in v]   # drawn hidden on a visible pin's own point
    if a.get("hide") == "nc":                              # every no-connect pin the arrangement does not place
        placed = {n for side in ("left", "right", "top", "bottom") for n in a.get(side, []) if n} | set(stacked)
        a = dict(a, hide=[n for n in by if by[n].kind == NC and n not in placed])
    used = [n for side in ("left", "right", "top", "bottom", "hide") for n in a.get(side, []) if n] + stacked
    assert sorted(used) == sorted(by), "symbol %s: pins %s missing, %s not the part's or twice" % (
        ptype.value, sorted(set(by) - set(used)), sorted(n for n in used if n not in by or used.count(n) > 1))
    assert all(by[n].kind == NC for n in a.get("hide", [])), "symbol %s hides a pin that is not a no-connect" % ptype.value
    if a.get("shape") == "amp":
        return _define_amp(ptype, a, by, lid, name)
    left, right, top, bottom = (a.get(k, []) for k in ("left", "right", "top", "bottom"))
    names = [by[n].name for n in left + right if n] or [""]
    longl = max([len(by[n].name) for n in left if n] + [0])
    longr = max([len(by[n].name) for n in right if n] + [0])
    tp, bp = a.get("top_pitch", G), a.get("bottom_pitch", G)
    w = a.get("w") or max(15.24, (longl + longr + 3) * 1.27 * 0.95, (len(top) + 1) * tp, (len(bottom) + 1) * bp)
    w = math.ceil(w / (2 * G)) * 2 * G                     # the sides on the 2.54 mm grid whatever the centre
    rows = max(len(left), len(right), 1)
    hw = w / 2.0
    tp_, bp_ = a.get("top_pitch", G), a.get("bottom_pitch", G)
    xs_t = a.get("top_x") or [-(len(top) - 1) * tp_ / 2.0 + i * tp_ for i in range(len(top))]
    xs_b = a.get("bottom_x") or [-(len(bottom) - 1) * bp_ / 2.0 + i * bp_ for i in range(len(bottom))]
    # A top or bottom pin's name reads up or down into the body from its edge; a side pin's name reads in from its
    # side. Where the two meet at a corner, the side rows start (or end) clear of the vertical names: the body gets
    # empty space above the first row and below the last (sch_text_check.py found 'OVLO' on 'DVDT').
    nw = lambda n: kisch.text_w(by[n].name, 1.02) + 0.9                            # noqa: E731
    reach_l = -hw + max([nw(n) for n in left if n] + [0]) + 0.6
    reach_r = hw - max([nw(n) for n in right if n] + [0]) - 0.6
    def pad(lst, xs):
        hit = [nw(n) for n, x in zip(lst, xs) if n and (x < reach_l or x > reach_r)]
        return math.ceil((max(hit) + 0.4) / G) * G if hit else 0.0
    pad_t, pad_b = pad(top, xs_t), pad(bottom, xs_b)
    hh = (rows * G + G + pad_t + pad_b) / 2.0
    if top and bottom:
        tl = max([nw(n) for n in top if n] + [0])
        bl = max([nw(n) for n in bottom if n] + [0])
        hh = max(hh, math.ceil((tl + bl + 2.0) / 2.0 / G) * G)
    hh = math.ceil(hh / 1.27 - 1e-9) * 1.27
    src = set()
    out = _hdr(name, ptype.prefix, ptype.value, hh + 3.81, keywords=(ptype.desc or "")[:80].replace('"', "'"))
    out.append('(symbol "%s_0_1"' % name)
    out.append(_rect(-hw, hh, hw, -hh))
    out.append(')')
    out.append('(symbol "%s_1_1"' % name)
    side_of = {}
    y0 = hh - G - pad_t
    y0 = math.floor(y0 / 1.27 + 1e-9) * 1.27                # the rows on the 1.27 mm grid
    for i, n in enumerate(left):
        if n:
            out.append(_pin(n, by[n].name, -hw - 5.08, y0 - i * G, 0, 5.08, _etype(ptype, by[n], src)))
            side_of[n] = "left"
    for i, n in enumerate(right):
        if n:
            out.append(_pin(n, by[n].name, hw + 5.08, y0 - i * G, 180, 5.08, _etype(ptype, by[n], src)))
            side_of[n] = "right"

    def grid(v):
        return round(round(v / 1.27) * 1.27, 2)
    for lst, pitch, yy, ang, side in ((top, tp, hh + 5.08, 270, "top"), (bottom, bp, -hh - 5.08, 90, "bottom")):
        xs = a.get(side + "_x") or [grid(-(len(lst) - 1) * pitch / 2.0 + i * pitch) for i in range(len(lst))]
        assert len(xs) == len(lst), ptype.value
        for x, n in zip(xs, lst):
            if n:
                out.append(_pin(n, by[n].name, grid(x), yy, ang, 5.08, _etype(ptype, by[n], src)))
                side_of[n] = side
    _hidden_pins(out, a, by, hw, side_of)
    out.append(')')
    out += ['(embedded_fonts no)', ')']
    kisch.SYMS.define(lid, "\n".join(out))
    SIDE_OF[lid] = side_of
    UNIT_OF[lid] = {p.num: 1 for p in ptype.pins}
    return lid


HIDDEN = {}                     # a symbol's lib id -> the numbers of its no-connect pins that are not drawn


def _hidden_pins(out, a, by, hw, side_of):
    """No-connect pins the arrangement does not draw: in the symbol, hidden, each at a place of its own inside the
    body (pins at one place would be joined), where no wire goes."""
    for i, n in enumerate(a.get("hide", [])):
        x = round((-hw + 1.27 * (1 + i % 8)) / 1.27) * 1.27
        out.append('(pin no_connect line (at %.2f %.2f 0) (length 0) (hide yes) (name "%s" %s) (number "%s" %s))'
                   % (x, 1.27 * (i // 8), by[n].name, kisch._eff(1.02), n, kisch._eff(1.02)))
        side_of[n] = "hidden"


def _define_amp(ptype, a, by, lid, name):
    """An amplifier's or a comparator's symbol: a trapezoid narrowing to the right (a triangle when hr is 0), the
    inputs on its tall side, the outputs on its short one, supply pins reaching its sloping edges. Pin names are
    not printed (the body is small); `texts` puts marks inside it."""
    left, right = a["left"], a["right"]
    hw = a.get("w", 15.24) / 2.0
    hh = a.get("hh", 7.62)
    hr = a.get("hr", 2.54)
    src, side_of = set(), {}
    out = _hdr(name, ptype.prefix, ptype.value, hh + 3.81, keywords=(ptype.desc or "")[:80].replace('"', "'"))
    out[1] = '(pin_names (offset 0.762) (hide yes))'
    out.append('(symbol "%s_0_1"' % name)
    out.append(_poly([(-hw, hh), (hw, hr), (hw, -hr), (-hw, -hh), (-hw, hh)], fill="background"))
    for (tx, ty, ts, size) in a.get("texts", []):
        out.append('(text "%s" (at %.2f %.2f 0) (effects (font (size %.2f %.2f))))' % (ts, tx, ty, size, size))
    out.append(')')
    out.append('(symbol "%s_1_1"' % name)
    for y, n in zip(a["left_y"], left):
        out.append(_pin(n, by[n].name, -hw - 5.08, y, 0, 5.08, _etype(ptype, by[n], src)))
        side_of[n] = "left"
    for y, n in zip(a["right_y"], right):
        out.append(_pin(n, by[n].name, hw + 5.08, y, 180, 5.08, _etype(ptype, by[n], src)))
        side_of[n] = "right"

    def edge(x):
        return hh - (hh - hr) * (x + hw) / (2 * hw)
    yend = math.ceil((hh + 2.54) / 1.27 - 1e-9) * 1.27
    for x, n in zip(a.get("top_x", []), a.get("top", [])):
        out.append(_pin(n, by[n].name, x, yend, 270, yend - edge(x), _etype(ptype, by[n], src)))
        side_of[n] = "top"
    for x, n in zip(a.get("bottom_x", []), a.get("bottom", [])):
        out.append(_pin(n, by[n].name, x, -yend, 90, yend - edge(x), _etype(ptype, by[n], src)))
        side_of[n] = "bottom"
        # pins joined to this one on the board (a gain block's "not connected" pads, grounded as on its maker's test
        # board): hidden, on this pin's own end, so that its wire joins them too
        for m in a.get("stack", {}).get(n, []):
            out.append('(pin passive line (at %.2f %.2f 90) (length %.2f) (hide yes) (name "%s" %s) (number "%s" %s))'
                       % (x, -yend, yend - edge(x), by[m].name, kisch._eff(1.02), m, kisch._eff(1.02)))
            side_of[m] = "bottom"
    _hidden_pins(out, a, by, hw, side_of)
    out.append(')')
    out += ['(embedded_fonts no)', ')']
    kisch.SYMS.define(lid, "\n".join(out))
    SIDE_OF[lid] = side_of
    UNIT_OF[lid] = {p.num: 1 for p in ptype.pins}
    return lid


def define_dual_opamp(ptype, units):
    """A dual op-amp: units 1 and 2 are triangles (inverting input above the non-inverting one, the output on the
    right), unit 3 the supply pins in a small box. units: [(in-, in+, out), (in-, in+, out), (v+, v-)] by number."""
    lid = lib_id(ptype)
    if kisch.SYMS.has(lid):
        return lid
    name = lid.split(":", 1)[1]
    by = {p.num: p for p in ptype.pins}
    used = [n for u in units for n in u]
    assert sorted(used) == sorted(by), (ptype.value, used)
    src = set()
    out = _hdr(name, ptype.prefix, ptype.value, 7.62, keywords=(ptype.desc or "")[:80].replace('"', "'"))
    out[1] = '(pin_names (offset 0.762) (hide yes))'
    side_of, unit_of = {}, {}
    for ui, u in enumerate(units, 1):
        out.append('(symbol "%s_%d_1"' % (name, ui))
        if ui <= 2:
            m, pl, o = u
            out.append(_poly([(-5.08, 5.08), (5.08, 0), (-5.08, -5.08), (-5.08, 5.08)], fill="background"))
            out.append('(text "-" (at -3.8 2.54 0) (effects (font (size 1.6 1.6))))')
            out.append('(text "+" (at -3.8 -2.54 0) (effects (font (size 1.6 1.6))))')
            out.append(_pin(m, by[m].name, -10.16, 2.54, 0, 5.08, _etype(ptype, by[m], src)))
            out.append(_pin(pl, by[pl].name, -10.16, -2.54, 0, 5.08, _etype(ptype, by[pl], src)))
            out.append(_pin(o, by[o].name, 10.16, 0, 180, 5.08, _etype(ptype, by[o], src)))
            side_of.update({m: "left", pl: "left", o: "right"})
            unit_of.update({m: ui, pl: ui, o: ui})
        else:
            vp, vn = u
            out.append(_rect(-3.81, 3.81, 3.81, -3.81))
            out.append('(text "V+" (at 0 1.6 0) (effects (font (size 1.0 1.0))))')
            out.append('(text "V-" (at 0 -1.6 0) (effects (font (size 1.0 1.0))))')
            out.append(_pin(vp, by[vp].name, 0, 8.89, 270, 5.08, _etype(ptype, by[vp], src)))
            out.append(_pin(vn, by[vn].name, 0, -8.89, 90, 5.08, _etype(ptype, by[vn], src)))
            side_of.update({vp: "top", vn: "bottom"})
            unit_of.update({vp: ui, vn: ui})
        out.append(')')
    out += ['(embedded_fonts no)', ')']
    kisch.SYMS.define(lid, "\n".join(out))
    SIDE_OF[lid] = side_of
    UNIT_OF[lid] = unit_of
    return lid


def define_clamp(ptype):
    """A BAV99 (two diodes in series): the common pin (3) on top, the lower rail's anode (1) to the left, the upper
    rail's cathode (2) to the right; drawn as the two diodes, both pointing right."""
    lid = lib_id(ptype)
    if kisch.SYMS.has(lid):
        return lid
    name = lid.split(":", 1)[1]
    by = {p.num: p for p in ptype.pins}
    assert by["1"].name == "A" and by["2"].name == "K" and by["3"].name == "K/A", [(p.num, p.name) for p in ptype.pins]
    out = _hdr(name, ptype.prefix, ptype.value, 5.08, keywords="two diodes in series: 1 anode, 2 cathode, 3 common")
    out[1] = '(pin_numbers (hide yes)) (pin_names (offset 0.762) (hide yes))'
    out.append('(symbol "%s_0_1"' % name)
    for x0 in (-3.81, 1.27):                               # each diode: a triangle pointing right, a bar at its tip
        out.append(_poly([(x0, 1.27), (x0 + 2.54, 0), (x0, -1.27), (x0, 1.27)], fill="outline"))
        out.append(_poly([(x0 + 2.54, 1.27), (x0 + 2.54, -1.27)]))
    out.append(_poly([(-5.08, 0), (5.08, 0)]))
    out.append(')')
    out.append('(symbol "%s_1_1"' % name)
    out.append(_pin("3", "K/A", 0, 5.08, 270, 5.08, "passive"))
    out.append(_pin("1", "A", -7.62, 0, 0, 2.54, "passive"))
    out.append(_pin("2", "K", 7.62, 0, 180, 2.54, "passive"))
    out.append(')')
    out += ['(embedded_fonts no)', ')']
    kisch.SYMS.define(lid, "\n".join(out))
    SIDE_OF[lid] = {"3": "top", "1": "left", "2": "right"}
    UNIT_OF[lid] = {"1": 1, "2": 1, "3": 1}
    return lid


def define_nmos(ptype):
    """An N-channel MOSFET (D+2's termination and link switches): the gate on the left, the drain on top, the source
    below, drawn as KiCad's Q_NMOS: gate plate, channel, the body arrow pointing into the channel."""
    lid = lib_id(ptype)
    if kisch.SYMS.has(lid):
        return lid
    name = lid.split(":", 1)[1]
    by = {p.num: p for p in ptype.pins}
    assert by["1"].name == "G" and by["2"].name == "S" and by["3"].name == "D", [(p.num, p.name) for p in ptype.pins]
    out = _hdr(name, ptype.prefix, ptype.value, 5.08, keywords="N-channel MOSFET: 1 gate, 2 source, 3 drain")
    out[1] = '(pin_numbers (hide yes)) (pin_names (offset 0.762) (hide yes))'
    out.append('(symbol "%s_0_1"' % name)
    out.append(_poly([(-2.54, 0), (-1.524, 0)]))
    out.append(_poly([(-1.524, 1.905), (-1.524, -1.905)]))
    for y0, y1 in ((1.27, 2.286), (-0.508, 0.508), (-2.286, -1.27)):      # the channel, three segments (enhancement)
        out.append(_poly([(-0.762, y0), (-0.762, y1)]))
    out.append(_poly([(-0.762, 1.778), (2.54, 1.778), (2.54, 2.54)]))
    out.append(_poly([(-0.762, -1.778), (2.54, -1.778), (2.54, -2.54)]))
    out.append(_poly([(-0.762, 0), (2.54, 0), (2.54, -1.778)]))
    out.append(_poly([(-0.762, 0), (0.254, 0.508), (0.254, -0.508), (-0.762, 0)], fill="outline"))
    out.append(')')
    out.append('(symbol "%s_1_1"' % name)
    out.append(_pin("1", "G", -5.08, 0, 0, 2.54, "passive"))
    out.append(_pin("3", "D", 2.54, 5.08, 270, 2.54, "passive"))
    out.append(_pin("2", "S", 2.54, -5.08, 90, 2.54, "passive"))
    out.append(')')
    out += ['(embedded_fonts no)', ')']
    kisch.SYMS.define(lid, "\n".join(out))
    SIDE_OF[lid] = {"1": "left", "3": "top", "2": "bottom"}
    UNIT_OF[lid] = {"1": 1, "2": 1, "3": 1}
    return lid


def define_connector(ptype):
    """A connector with rows: one unit per row of the connector, pins in position order, all on the right."""
    lid = lib_id(ptype)
    if kisch.SYMS.has(lid):
        return lid
    rows = collections.OrderedDict()
    for p in ptype.pins:
        rows.setdefault(re.match(r"[A-Za-z]*", p.num).group(0), []).append(p)
    units, unit_of = [], {}
    for ui, (row, pins) in enumerate(rows.items(), 1):
        units.append(dict(right=[(p.num, p.name, "no_connect" if p.kind == NC else "passive") for p in pins]))
        for p in pins:
            unit_of[p.num] = ui
    kisch.make_box(lid, units, ref=ptype.prefix, value=ptype.value)
    SIDE_OF[lid] = {p.num: "right" for p in ptype.pins}
    UNIT_OF[lid] = unit_of
    return lid


def flag_sym():
    lid = NAME + ":PWR_FLAG"
    if not kisch.SYMS.has(lid):
        kisch.SYMS.define(lid, "\n".join([
            '(symbol "PWR_FLAG"', '(power)', '(pin_numbers (hide yes))', '(pin_names (offset 0) (hide yes))',
            '(exclude_from_sim no) (in_bom yes) (on_board yes)',
            '(property "Reference" "#FLG" (at 0 1.905 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            '(property "Value" "PWR_FLAG" (at 0 3.81 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            '(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            '(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            '(symbol "PWR_FLAG_0_0" (pin power_out line (at 0 0 90) (length 0) (name "pwr" (effects (font (size 1.27 1.27)))) '
            '(number "1" (effects (font (size 1.27 1.27))))))',
            '(symbol "PWR_FLAG_0_1" (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) '
            '(stroke (width 0) (type default)) (fill (type none))))',
            '(embedded_fonts no)', ')']))
    return lid


# ---- a sheet ----------------------------------------------------------------------------------------------------------
def begin(sch, model, name):
    global S, M, SHEET
    S, M, SHEET = sch, model, name
    PENDING.clear()
    GLABELS.clear()
    PLACED.clear()
    WIRE_ORIGIN.clear()


def _where():
    for fr in inspect.stack()[2:]:
        if os.path.basename(fr.filename) != "sch.py":
            return "%s:%d" % (os.path.basename(fr.filename), fr.lineno)
    return "?"


def _take(ref):
    assert ref in M.parts, "%s is not in the model" % ref
    assert ref not in DRAWN, "%s is drawn twice (%s, %s)" % (ref, DRAWN.get(ref), SHEET)
    DRAWN[ref] = SHEET
    return M.parts[ref]


def num_of(ref, pin):
    """A pin's number from its number or its name (a name must be one pin's)."""
    t = M.parts[ref].type
    pin = str(pin)
    if any(p.num == pin for p in t.pins):
        return pin
    got = [p.num for p in t.pins if p.name == pin]
    assert len(got) == 1, "%s (%s): pin %r is %s" % (ref, t.value, pin, "not there" if not got else "pins %s" % got)
    return got[0]


def chip(ref, x, y, pin=None, rot=0, mirror=None, unit=1, **kw):
    """Place the model's part `ref` (three pins or more). With `pin`, (x, y) is where that pin lands; without, the
    symbol's centre. Returns its handle; xy(handle, pin) gives a pin's place."""
    if ref in DRAWN and DRAWN[ref] == SHEET and ref in PLACED and unit not in [h.unit for h in PLACED[ref]]:
        inst = M.parts[ref]                               # another unit of a part already on this sheet
    else:
        inst = _take(ref)
    if kw.get("connector"):
        kw.pop("connector")
        lid = define_connector(inst.type)
    elif inst.type.value in DUAL:
        lid = define_dual_opamp(inst.type, DUAL[inst.type.value])
    elif inst.type.value == "BAV99":
        lid = define_clamp(inst.type)
    elif inst.type.value == "AO3400A":
        lid = define_nmos(inst.type)
    else:
        lid = define(inst.type)
    if pin is not None:
        n = num_of(ref, pin)
        node, pins = kisch.SYMS.get(lid)
        p = [q for q in pins if q["num"] == n and q["unit"] in (0, unit)][0]
        dx, dy = kisch._xform(p["x"], p["y"], rot, mirror)
        x, y = x - dx, y - dy
    if "ref_at" not in kw and "val_at" not in kw:
        kw.update(_label_kw(lid, snap(x), snap(y), rot, mirror, unit, ref, inst.value, kw.get("fsize", 1.27)))
    pl = S.sym(lid, x, y, rot=rot, mirror=mirror, ref=ref, value=inst.value, footprint=foot(inst.type), unit=unit,
               dnp=inst.dnp, lcsc=inst.type.lcsc or None, **kw)
    PLACED.setdefault(ref, []).append(pl)
    return pl


DUAL = {}                       # a part type's value -> its dual op-amp's units (gen/sch_sym.py fills it)


def _label_kw(lid, x, y, rot, mirror, unit, ref, value, fsize):
    """Where a chip's reference and value go: above its top-left corner and below its bottom-left corner, as KiCad
    puts them, unless a pin on the top (or the bottom) stands where the text would be: then to the left of that
    corner, ending at the body's edge."""
    node, pins = kisch.SYMS.get(lid)
    bb = kisch._body_bbox(node, unit, with_pins=False)
    cs = [kisch._xform(px, py, rot, mirror) for px, py in ((bb[0], bb[1]), (bb[2], bb[3]), (bb[0], bb[3]), (bb[2], bb[1]))]
    bx0, by0 = x + min(c[0] for c in cs), y + min(c[1] for c in cs)
    by1 = y + max(c[1] for c in cs)
    ends = [(x + d[0], y + d[1]) for d in (kisch._xform(p["x"], p["y"], rot, mirror) for p in pins if p["unit"] in (0, unit))]
    tops = [ex for ex, ey in ends if ey < by0 - 0.1]
    bots = [ex for ex, ey in ends if ey > by1 + 0.1]
    wr, wv = kisch.text_w(ref, fsize), kisch.text_w(value, fsize)
    ref_left = any(bx0 - 1.0 <= t <= bx0 + wr + 2.0 for t in tops)
    val_left = any(bx0 - 1.0 <= t <= bx0 + wv + 2.0 for t in bots)
    if not (ref_left or val_left):
        return {}
    return dict(justify="right",
                ref_at=(bx0 - 1.27, by0 - 1.27) if ref_left else (bx0 + wr, by0 - 0.6),
                val_at=(bx0 - 0.8, by1 + 0.3) if val_left else (bx0 + wv, by1 + 0.6))


def xy(pl, pin):
    return pl.pin(num_of(pl.ref, pin))


def box_of(pl):
    """A placed symbol's body on the page: (x0, y0, x1, y1)."""
    hit = [it for it in S.items if it[4] == pl.ref]
    if not hit:
        raise KeyError(pl.ref)
    # a part drawn as several units has several bodies: the one this handle stands in
    return min(hit, key=lambda it: abs((it[0] + it[2]) / 2 - pl.x) + abs((it[1] + it[3]) / 2 - pl.y))[:4]


FLIP = set()                    # two-pin parts to draw turned half round: their pin 1 then lands on the model's pin-1 net


def _two(ref, x, y, rot, text, fsize, **kw):
    inst = _take(ref)
    if ref in FLIP and inst.type.prefix not in POLAR:
        rot = (rot + 180) % 360                           # the same picture, the pins' numbers swapped (KiCad's parity)
    assert len(inst.type.pins) == 2, "%s has %d pins" % (ref, len(inst.type.pins))
    sym = STOCK[inst.type.prefix]
    wide = inst.type.prefix in ("C", "LED", "D")
    if text == "right":
        dx = 3.6 if inst.type.prefix == "TH" else 2.8 if wide else 1.9
        kw.setdefault("ref_at", (x + dx, y - 0.3))
        kw.setdefault("val_at", (x + dx, y + 0.3))
    elif text == "left":
        dx = 3.6 if inst.type.prefix == "TH" else 2.8 if wide else 1.9
        kw.setdefault("ref_at", (x - dx, y - 0.3))
        kw.setdefault("val_at", (x - dx, y + 0.3))
        kw.setdefault("justify", "right")
    elif text == "above":
        kw.setdefault("ref_at", (x, y - 4.3))
        kw.setdefault("val_at", (x, y - 3.9))
        kw.setdefault("justify", "center")
    elif text == "below":
        kw.setdefault("ref_at", (x, y + 3.9))
        kw.setdefault("val_at", (x, y + 4.3))
        kw.setdefault("justify", "center")
    value = inst.value + (" DNP" if inst.dnp else "")
    pl = S.sym(sym, x, y, rot=rot, ref=ref, value=value, footprint=foot(inst.type), dnp=inst.dnp,
               lcsc=inst.type.lcsc or None, fsize=fsize, **kw)
    PLACED.setdefault(ref, []).append(pl)
    return pl


def H(ref, xc, y, text="above", fsize=1.0, flip=False, **kw):
    """A two-pin part lying on a horizontal line, centred at xc; returns (left end, right end). A diode's anode is
    on the left unless flip."""
    pre = M.parts[ref].type.prefix
    rot = 90
    if pre in POLAR:
        rot = 0 if flip else 180                       # KiCad's diode lies down, cathode (pin 1) on the left at rot 0
    pl = _two(ref, xc, y, rot, text, fsize, **kw)
    a, b = sorted((pl.pin("1"), pl.pin("2")), key=lambda q: q[0])
    return a, b


def V(ref, x, yc, text="right", fsize=1.0, flip=False, **kw):
    """A two-pin part standing on a vertical line, centred at yc; returns (top end, bottom end). A diode's cathode
    is on top unless flip."""
    pre = M.parts[ref].type.prefix
    rot = 0
    if pre in POLAR:
        rot = 90 if flip else 270
    pl = _two(ref, x, yc, rot, text, fsize, **kw)
    a, b = sorted((pl.pin("1"), pl.pin("2")), key=lambda q: q[1])
    return a, b


def jack(ref, x, y, face="right", fsize=1.0, **kw):
    """A coaxial jack with its centre pin at (x, y), facing the line (CLAUDE_PCB.md section 4): face "right" for an
    input at the left end of its line (the symbol mirrored), "left" for an output at the right end. The shield goes
    to ground below. Returns the centre pin's place."""
    inst = _take(ref)
    sym = STOCK["J"]
    node, pins = kisch.SYMS.get(sym)
    mirror = "y" if face == "right" else None
    p1 = [q for q in pins if q["num"] == "1"][0]
    dx, dy = kisch._xform(p1["x"], p1["y"], 0, mirror)
    cx, cy = x - dx, y - dy
    kw.setdefault("ref_at", (cx - 3.0, cy - 4.4))
    kw.setdefault("val_at", (cx - 3.0, cy - 4.0))
    pl = S.sym(sym, cx, cy, mirror=mirror, ref=ref, value=inst.value, footprint=foot(inst.type), dnp=inst.dnp,
               lcsc=inst.type.lcsc or None, fsize=fsize, **kw)
    PLACED.setdefault(ref, []).append(pl)
    gx, gy = pl.pin("2")
    other = inst.net["2"] if inst.net["1"] != "GND" else inst.net["1"]
    assert other == "GND", "%s: its shield is on %s" % (ref, other)
    W((gx, gy), (gx, gy + G))
    gnd(gx, gy + G)
    return pl.pin("1")


def W(*pts):
    """A wire through the points (each leg horizontal or vertical)."""
    where = _where()
    for a, b in zip(pts, pts[1:]):
        a, b = (snap(a[0]), snap(a[1])), (snap(b[0]), snap(b[1]))
        assert abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6, "a slanted wire %s to %s (%s)" % (a, b, where)
        WIRE_ORIGIN[(a[0], a[1], b[0], b[1])] = where
        WIRE_ORIGIN[(b[0], b[1], a[0], a[1])] = where
    S.wires(*pts)


def L(a, b, first="h"):
    """An L-shaped wire from a to b, the horizontal leg first (or the vertical one)."""
    if abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6:
        W(a, b)
    elif first == "h":
        W(a, (b[0], a[1]), b)
    else:
        W(a, (a[0], b[1]), b)


def Z(a, b, xm):
    """A wire from a to b with its vertical leg at x = xm."""
    W(a, (xm, a[1]), (xm, b[1]), b)


def J(x, y):
    S.junction(x, y)


def gnd(x, y, rot=0):
    return S.power("GND", x, y, rot=rot)


def flag(net, x, y, rot=0):
    assert is_supply(net), "%s is not a supply: a flag would hide a signal" % net
    return S.power(net, x, y, rot=rot)


def supply(net, x, y, rot=0):
    """A ground or a rail's flag, whichever the net is."""
    return S.power(net, x, y, rot=rot)


def nc(x, y):
    S.nc(x, y)


def port(x, y, net, face="right", shape="passive", size=1.27):
    """A net that leaves the sheet (or goes far across it): a global label at the wire's end, its flag extending the
    way `face` says. shape says which way the signal goes: "input" comes onto the sheet here, "output" leaves it."""
    assert not is_supply(net), "%s is a supply: use flag()" % net
    rot = {"right": 0, "left": 180, "up": 90, "down": 270}[face]
    S.glabel(x, y, net, shape=shape, rot=rot, size=size)
    GLABELS.append((snap(x), snap(y), net))


def tag(x, y, net, up=True, right=True, size=1.0, lead=1.27):
    """A wired net's name: a small global label on a short leader standing on the wire at (x, y) (below it with
    up=False), reading to the right (or ending at the leader with right=False). Global, so that KiCad's name for
    the net is the model's; on a leader, so that the wire is not struck through."""
    y2 = y - lead if up else y + lead
    W((x, y), (x, y2))
    S.glabel(x, y2, net, shape="passive", rot=0 if right else 180, size=size)
    GLABELS.append((snap(x), snap(y2), net))


def pwr_flag(x, y, net=None):
    """Tell KiCad's ERC the net at (x, y) is driven (a rail that comes from outside, through an inductor or a bead)."""
    _flag_n[0] += 1
    if net:
        FLAGS.append(net)
    return S.sym(flag_sym(), x, y, ref="#FLG%03d" % _flag_n[0], value="PWR_FLAG", footprint="", in_bom=False,
                 on_board=False, hide_ref=True, hide_value=True)


def far_net(ref, near=None):
    """A two-pin part's nets: (the supply or other net, ...). With `near`, the net at its other end."""
    n1, n2 = M.parts[ref].net["1"], M.parts[ref].net["2"]
    if near is not None:
        assert near in (n1, n2), "%s is between %s and %s, not on %s" % (ref, n1, n2, near)
        return n2 if near == n1 else n1
    return n1, n2


def _end_net(ref, want_gnd):
    """Which supply a hanging part ends on: ground for down(), a rail for up(); None if its far end is a signal."""
    n1, n2 = far_net(ref)
    if want_gnd and "GND" in (n1, n2):
        return "GND"
    sup = [n for n in (n1, n2) if is_supply(n) and n != "GND"]
    if not want_gnd and sup:
        return sup[0]
    if want_gnd and len(sup) == 1 and not is_supply(n1 if sup[0] == n2 else n2):
        return sup[0]            # hanging down to a negative rail
    return None


def tee(x, y):
    """A junction at (x, y) if it lies inside a wire already drawn (a part or a wire attached to a line's middle)."""
    x, y = snap(x), snap(y)
    for (x0, y0, x1, y1) in S._segs:
        if (abs(x0 - x1) < 1e-6 and abs(x - x0) < 1e-6 and min(y0, y1) + 1e-6 < y < max(y0, y1) - 1e-6) or \
                (abs(y0 - y1) < 1e-6 and abs(y - y0) < 1e-6 and min(x0, x1) + 1e-6 < x < max(x0, x1) - 1e-6):
            J(x, y)
            return True
    return False


def down(ref, x, y, drop=G, text="right", fsize=1.0, end=True, **kw):
    """A two-pin part hanging from the node (x, y): a short drop, the part, then the ground symbol if the model
    says its far end is ground (or the flag of a negative rail). Returns the part's bottom end."""
    tee(x, y)
    t, b = V(ref, x, y + drop + 3.81, text=text, fsize=fsize, **kw)
    if drop:
        W((x, y), t)
    net = _end_net(ref, True)
    if end and net:
        supply(net, *b) if net == "GND" else S.power(net, b[0], b[1], rot=180)
    return b


def up(ref, x, y, rise=G, text="right", fsize=1.0, end=True, **kw):
    """A two-pin part standing on the node (x, y), its rail's flag on top if the model says its far end is a rail.
    Returns the part's top end."""
    tee(x, y)
    t, b = V(ref, x, y - rise - 3.81, text=text, fsize=fsize, **kw)
    if rise:
        W(b, (x, y))
    net = _end_net(ref, False)
    if end and net:
        flag(net, *t)
    return t


def ser(ref, x, y, dx=1, lead=G, text="above", fsize=1.0, **kw):
    """A series part on a horizontal line: from (x, y) a lead, the part, and its far end is returned (dx = -1: to the
    left)."""
    tee(x, y)
    xc = x + dx * (lead + 3.81)
    a, b = H(ref, xc, y, text=text, fsize=fsize, **kw)
    near, far = (a, b) if dx > 0 else (b, a)
    if lead:
        W((x, y), near)
    return far


def vser(ref, x, y, dy=1, lead=G, text="right", fsize=1.0, **kw):
    """A series part on a vertical line: from (x, y) a lead, the part; its far end is returned (dy = -1: upward)."""
    yc = y + dy * (lead + 3.81)
    a, b = V(ref, x, yc, text=text, fsize=fsize, **kw)
    near, far = (a, b) if dy > 0 else (b, a)
    if lead:
        W((x, y), near)
    return far


def stub(pl, pin, dx=0.0, dy=0.0):
    """A wire straight out of a pin by (dx, dy); returns its far end."""
    x, y = xy(pl, pin)
    e = (snap(x + dx), snap(y + dy))
    W((x, y), e)
    return e


def bar(pts, at, net=None, vertical=None):
    """Join several pins' ends with one bar: each pin's end is wired straight out to the bar at coordinate `at` (an
    x for pins on a side, a y for pins on the top or bottom), the bar joins them. Returns the bar's two ends."""
    pts = [(snap(p[0]), snap(p[1])) for p in pts]
    if vertical is None:
        vertical = len({p[0] for p in pts}) == 1
    if vertical:                                        # pins on a side: a vertical bar at x = at
        ys = sorted(p[1] for p in pts)
        for p in pts:
            W(p, (at, p[1]))
        for a, b in zip(ys, ys[1:]):
            W((at, a), (at, b))
        return (at, ys[0]), (at, ys[-1])
    xs = sorted(p[0] for p in pts)
    for p in pts:
        W(p, (p[0], at))
    for a, b in zip(xs, xs[1:]):
        W((a, at), (b, at))
    return (xs[0], at), (xs[-1], at)


def decouple(pl, pins, caps, side=1, rise=3 * G, pitch=4 * G, rail=None, first=None, text=None):
    """A supply pin (or several on one rail) on a chip's top with its capacitors AT the pin: a riser from each pin
    to a bar, the rail's flag standing on the bar over the first pin, and the capacitors hanging from the bar to
    one side (side +1: to the right of the last pin; -1: to the left of the first), each to its own ground.
    Returns the bar's y."""
    pts = [xy(pl, p) for p in pins]
    inst = M.parts[pl.ref]
    net = rail or inst.net[num_of(pl.ref, pins[0])]
    yb = snap(min(p[1] for p in pts) - rise)
    bar(pts, yb, vertical=False)
    xs = sorted(p[0] for p in pts)
    x0 = xs[0]
    W((x0, yb), (x0, yb - G))
    flag(net, x0, yb - G)
    x = xs[-1] if side > 0 else xs[0]
    xe = x + side * (first if first is not None else pitch)
    for k, c in enumerate(caps):
        xc = xe + side * k * pitch
        W((x, yb), (xc, yb))
        x = xc
        n1, n2 = far_net(c)
        assert net in (n1, n2), "%s is on %s and %s, not on %s" % (c, n1, n2, net)
        down(c, xc, yb, drop=G, text=text or ("right" if side > 0 else "left"))
    return yb


def grounds(pl, pins, drop=G):
    """Ground pins on a chip's bottom: joined by one bar, one ground symbol under the first."""
    pts = [xy(pl, p) for p in pins]
    yb = snap(max(p[1] for p in pts) + drop)
    a, b = bar(pts, yb, vertical=False)
    W(a, (a[0], yb + G))
    gnd(a[0], yb + G)
    return yb


# ---- notes ------------------------------------------------------------------------------------------------------------
def note(x, y, text, cols=60, size=1.0):
    """A yellow note asked for at (x, y) (its top-left corner); placed at the nearest clear spot when the sheet is done.
    Lines are wrapped at `cols` characters (never more than 80); a line starting with "- " is a list item."""
    assert cols <= 80
    PENDING.append((x, y, text, cols, size, NOTE))


def sig(x, y, text, cols=28, size=1.0):
    """A blue note: what is on the wire beside it (frequency, level, impedance, logic family)."""
    PENDING.append((x, y, text, cols, size, SIG))


def about(pl, text, cols=60, dx=0.0, dy=0.0, size=1.0):
    """The note under a chip: what the part is, what it is for here, what a reader should know. Asked for just below
    the symbol's body, at its left edge."""
    x0, y0, x1, y1 = box_of(pl)
    note(x0 + dx, y1 + 7.62 + dy, text, cols=cols, size=size)


def text(x, y, s, size=1.27, bold=False, **kw):
    """Plain text at (x, y) (its bottom-left corner)."""
    S.text(x, y, s, size=size, bold=bold, **kw)


def netof(ref, pin):
    """The model's net on a pin (by number or name)."""
    return M.parts[ref].net.get(num_of(ref, pin))


def title(x, y, text, size=2.5):
    S.text(x, y, text, size=size, bold=True)


def heading(x, y, text, size=1.8):
    S.text(x, y, text, size=size, bold=True)


def frame(x, y, w, h):
    S.rect(x, y, w, h, style="dash", width=0.2)


def _wrap(text, cols):
    """Wrap to cols; a list item's later lines are indented under its text."""
    out = []
    for para in str(text).split("\n"):
        if para.startswith("- - "):                       # a list inside a list item
            lines = kisch.wrap(para[4:], cols - 4).split("\n")
            out.append("  - " + lines[0])
            out.extend("    " + ln for ln in lines[1:])
            continue
        if para.startswith("- "):
            lines = kisch.wrap(para[2:], cols - 2).split("\n")
            out.append("- " + lines[0])
            out.extend("  " + ln for ln in lines[1:])
        else:
            out.append(kisch.wrap(para, cols))
    return "\n".join(out)


def _note_box(x, y, s, size):
    ww = kisch.text_w(s, size) * 1.15 + 2.5
    h = kisch.text_h(s, size) * 1.05 + 2.4
    ww, h = math.ceil(ww / kisch.GRID) * kisch.GRID, math.ceil(h / kisch.GRID) * kisch.GRID
    return (x, y, x + ww, y + h)


def _area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if (w > 0 and h > 0) else 0.0


def _cost(box, texts, items, segs, Wp, Hp):
    c = 0.0
    for t in texts:
        c += _area(box, t)
    for it in items:
        c += _area(box, it)
    x0, y0, x1, y1 = box[0] - 0.6, box[1] - 0.6, box[2] + 0.6, box[3] + 0.6
    for (a, b, cc, d) in segs:
        if min(a, cc) < x1 and x0 < max(a, cc) and min(b, d) < y1 and y0 < max(b, d):
            c += 30.0
    if x0 < 12 or y0 < 12 or x1 > Wp - 12 or y1 > Hp - 12:
        c += 1000.0
    if x1 > Wp - 125 and y1 > Hp - 50:                     # the title block
        c += 1000.0
    return c


def flush(radius_x=60.0, radius_y=45.0):
    """Place every pending note at the nearest clear spot (texts, symbols, wires, the page) within the radius of
    where it was asked for; returns the report's lines."""
    report = []
    Wp, Hp = S.W, S.H
    sx = [0.0] + [s * d for s in [G * k for k in range(1, 40)] if s <= radius_x for d in (1, -1)]
    sy = [0.0] + [s * d for s in [G * k for k in range(1, 40)] if s <= radius_y for d in (1, -1)]
    cands = sorted(((dx, dy) for dx in sx for dy in sy), key=lambda d: (abs(d[0]) + 1.5 * abs(d[1]), abs(d[1]), abs(d[0])))
    for x, y, text, cols, size, color in list(PENDING):
        s = _wrap(text, cols)
        box0 = _note_box(snap(x), snap(y), s, size)
        win = (box0[0] - radius_x - 5, box0[1] - radius_y - 5, box0[2] + radius_x + 5, box0[3] + radius_y + 5)
        near = lambda b: b[0] < win[2] and b[2] > win[0] and b[1] < win[3] and b[3] > win[1]     # noqa: E731
        texts = [t for t in S.texts if near(t)]
        items = [it for it in S.items if not it[4].startswith("sheet:") and near(it)]
        segs = [sg for sg in S._segs if near((min(sg[0], sg[2]), min(sg[1], sg[3]), max(sg[0], sg[2]), max(sg[1], sg[3])))]
        best = None
        for dx, dy in cands:
            box = (box0[0] + dx, box0[1] + dy, box0[2] + dx, box0[3] + dy)
            c = _cost(box, texts, items, segs, Wp, Hp)
            if best is None or c < best[0]:
                best = (c, dx, dy)
            if c == 0:
                break
        c, dx, dy = best
        S.note(box0[0] + dx, box0[1] + dy, s, size=size, cols=200, color=color)
        if c > 0:
            report.append("%s: a note found no clear place (cost %.0f): %r at (%.0f, %.0f)" % (SHEET, c, text[:40], x + dx, y + dy))
    PENDING.clear()
    return report


# ---- finishing a chip: every pin the sheet's own wires did not reach ---------------------------------------------------------
DIR = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


def _reached():
    pts = set()
    for (x0, y0, x1, y1) in S._segs:
        pts.add((x0, y0))
        pts.add((x1, y1))
    cnt = collections.Counter((x, y) for (x, y, ref, num, pw) in S.pinpts)
    pts |= {p for p, n in cnt.items() if n > 1}
    pts |= {(x, y) for (x, y, nm) in GLABELS}
    return pts


def finish(pl, stub=G, skip=(), shapes=None, face=None, size=1.27):
    """Every pin of the chip that nothing has been drawn on yet gets what the model says: an open mark, a ground or
    a rail's flag (pins on a side: the symbol turned sideways at the end of a stub), or a stub with a global label
    pointing the way the pin's kind says. Consecutive side pins on one supply share a bar."""
    inst = M.parts[pl.ref]
    reached = _reached()
    side_of = SIDE_OF[pl.lib_id]
    shapes = shapes or {}
    todo = []
    for p in inst.type.pins:
        if UNIT_OF[pl.lib_id].get(p.num, 1) != pl.unit or p.num in skip or p.name in skip:
            continue
        if side_of[p.num] == "hidden":
            assert inst.net.get(p.num) is None, "%s pin %s is hidden in its symbol and on %s" % (pl.ref, p.num, inst.net.get(p.num))
            continue
        x, y = pl.pin(p.num)
        if (snap(x), snap(y)) in reached:
            continue
        todo.append((p, snap(x), snap(y), inst.net.get(p.num), side_of[p.num]))
    for p, x, y, net, side in todo:
        dx, dy = DIR[side]
        if net is None:
            nc(x, y)
            continue
        x2, y2 = x + dx * stub, y + dy * stub
        W((x, y), (x2, y2))
        if net == "GND":
            if side == "top":
                raise SystemExit("%s pin %s: a ground pin on the top of its symbol" % (pl.ref, p.num))
            gnd(x2, y2, rot={"bottom": 0, "left": 270, "right": 90}[side])
        elif is_supply(net):
            if side == "bottom":
                S.power(net, x2, y2, rot=180)
            else:
                flag(net, x2, y2, rot={"top": 0, "left": 270, "right": 90}[side])
        else:
            f = (face or {}).get(p.num) or {"left": "left", "right": "right", "top": "up", "bottom": "down"}[side]
            port(x2, y2, net, face=f, shape=shapes.get(p.num) or shapes.get(p.name) or SHAPE.get(p.kind, "passive"), size=size)


# ---- the sheet against the model ------------------------------------------------------------------------------------------
def reversed_parts():
    """The two-pin parts this sheet drew with pin 1 on the model's pin-2 net (the drawing check accepts either way
    round; KiCad's schematic-to-board parity does not)."""
    net_of_pin = {}
    for g in drawn_groups():
        names = sorted(g["names"])
        for p in g["pins"]:
            net_of_pin[p] = names[0] if names else None
    out = set()
    for ref, pls in PLACED.items():
        inst = M.parts[ref]
        if len(inst.type.pins) == 2 and inst.type.prefix not in POLAR:
            if net_of_pin.get((ref, "1")) == inst.net["2"] and net_of_pin.get((ref, "2")) == inst.net["1"] \
                    and inst.net["1"] != inst.net["2"]:
                out.add(ref)
    return out


def drawn_groups():
    """This sheet's nets as drawn: a list of dicts(pins=[(ref, num)], names={rail and label names}, pts=[...])."""
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    segs = list(S._segs)
    ends = collections.Counter()
    for x0, y0, x1, y1 in segs:
        ends[(x0, y0)] += 1
        ends[(x1, y1)] += 1
    hs = collections.defaultdict(list)
    vs = collections.defaultdict(list)
    for sg in segs:
        if sg[1] == sg[3]:
            hs[sg[1]].append(sg)
        else:
            vs[sg[0]].append(sg)
    for (x0, y0, x1, y1) in segs:
        union(("p", x0, y0), ("p", x1, y1))
    pts = set(ends) | set(S._manual_j) | {(x, y) for (x, y, ref, num, pw) in S.pinpts} | {(x, y) for (x, y, nm) in GLABELS}
    for (px, py) in pts:                       # a point on a wire joins it: a wire's end, a junction, a pin, a label
        for sg in hs.get(py, ()):
            if min(sg[0], sg[2]) <= px <= max(sg[0], sg[2]):
                union(("p", px, py), ("p", sg[0], sg[1]))
        for sg in vs.get(px, ()):
            if min(sg[1], sg[3]) <= py <= max(sg[1], sg[3]):
                union(("p", px, py), ("p", sg[0], sg[1]))
    for (x, y, ref, num, pw) in S.pinpts:
        union(("p", x, y), ("rail", ref[5:]) if pw else ("pin", ref, num))
    for (x, y, nm) in GLABELS:
        union(("p", x, y), ("name", nm))
    groups = collections.defaultdict(lambda: dict(pins=[], names=set(), pts=[]))
    for k in list(parent):
        g = groups[find(k)]
        if k[0] == "pin" and not k[1].startswith("#"):
            g["pins"].append((k[1], k[2]))
        elif k[0] in ("rail", "name"):
            g["names"].add(k[1])
        elif k[0] == "p":
            g["pts"].append((k[1], k[2]))
    return list(groups.values())


def check():
    """This sheet as drawn against the model; returns the problems (each with a place on the sheet)."""
    out = []
    crossed = set()
    # a pin that lands inside a wire, and wires of two nets one on the other
    for m in S.touches():
        out.append("%s: %s" % (SHEET, m))
    net_of_pin = {}
    for g in drawn_groups():
        where = "(%.1f, %.1f)" % min(g["pts"]) if g["pts"] else "?"
        want = set()
        for ref, num in g["pins"]:
            inst = M.parts.get(ref)
            if inst is None:
                continue
            if len(inst.type.pins) > 2 or inst.type.prefix in POLAR:
                want.add(inst.net.get(num))
        names = set(g["names"])
        if len(names) > 1:
            out.append("%s: %s are joined at %s" % (SHEET, " and ".join(sorted(names)), where))
        if len(want) > 1:
            out.append("%s: pins of %s are joined at %s (%s)" % (SHEET, " and ".join(sorted(str(w) for w in want)), where,
                                                                 " ".join("%s.%s" % p for p in sorted(g["pins"])[:8])))
        if want and names and names != want:
            out.append("%s: the net named %s at %s has pins of %s (%s)" % (
                SHEET, "/".join(sorted(names)), where, "/".join(sorted(str(w) for w in want)),
                " ".join("%s.%s" % p for p in sorted(g["pins"])[:8])))
        name = (sorted(names) or sorted(str(w) for w in want) or [None])[0]
        if g["pins"] and not names:
            real = [p for p in g["pins"] if p[0] in M.parts]
            if real and not (len(real) == 1 and M.parts[real[0][0]].net.get(real[0][1]) is None):
                out.append("%s: a net without a name at %s (%s): give it a tag() or a port()" % (
                    SHEET, where, " ".join("%s.%s" % p for p in sorted(real)[:8])))
        for p in g["pins"]:
            net_of_pin[p] = name
    for ref, pls in PLACED.items():
        inst = M.parts[ref]
        pl = pls[0]
        if len(inst.type.pins) == 2 and inst.type.prefix not in POLAR:
            have = sorted(str(net_of_pin.get((ref, n))) for n in ("1", "2"))
            want = sorted(str(inst.net[n]) for n in ("1", "2"))
            if have != want:
                out.append("%s: %s is drawn between %s and %s; the model has it between %s and %s (at %.1f, %.1f)" % (
                    SHEET, ref, have[0], have[1], want[0], want[1], pl.x, pl.y))
        else:
            units = {h.unit for h in pls}
            for p in inst.type.pins:
                if UNIT_OF.get(pl.lib_id, {}).get(p.num, 1) not in units:
                    out.append("%s: %s pin %s (%s): its unit %d is not drawn" % (
                        SHEET, ref, p.num, p.name, UNIT_OF.get(pl.lib_id, {}).get(p.num, 1)))
                    continue
                have, want = net_of_pin.get((ref, p.num)), inst.net.get(p.num)
                if want is not None and have != want:
                    out.append("%s: %s pin %s (%s) is on %s; the model has it on %s" % (SHEET, ref, p.num, p.name, have, want))
    return out


NEED = set()                    # nets KiCad cannot see a source for (gen/draw.py fills it): each gets one PWR_FLAG


def drive_flags():
    """One PWR_FLAG on each net in NEED that this sheet draws and no sheet has flagged yet: at the net's power
    symbol if it has one here, else at the end of one of its wires."""
    for g in drawn_groups():
        names = set(g["names"])
        # the group's net: its names, or its pins' nets (a two-pin part may be drawn either way round: not those)
        nets = names | {M.parts[r].net.get(n) for r, n in g["pins"]
                        if r in M.parts and (len(M.parts[r].type.pins) > 2 or M.parts[r].type.prefix in POLAR)}
        for net in sorted(n for n in nets if n in NEED and n not in FLAGS)[:1]:
            pw = [(x, y) for (x, y, ref, num, p_) in S.pinpts if p_ and ref == "#PWR:" + net]
            ends = set()
            for (x0, y0, x1, y1) in S._segs:
                ends.add((x0, y0))
                ends.add((x1, y1))
            taken = {(x, y) for (x, y, ref, num, p_) in S.pinpts if not p_}
            pts = [p for p in pw if p not in taken] or sorted(p for p in g["pts"] if p in ends and p not in taken)
            if not pts:
                continue
            x, y = pts[0]
            pwr_flag(x, y, net)


def done():
    """End the sheet: the notes placed, the drawing checked against the model, what overlaps reported with the line
    that drew it. Returns the list of problems."""
    drive_flags()
    out = flush()
    out += check()
    for m in S.overlaps():
        out.append("%s: %s" % (SHEET, m))
    for m in S.nets():
        if m.startswith("OVERLAP"):
            c = [float(v) for v in re.findall(r"-?\d+\.\d+", m)]

            def origin(q):
                best = min(WIRE_ORIGIN, key=lambda k: sum(abs(a - b) for a, b in zip(k, q)), default=None)
                return WIRE_ORIGIN[best] if best and sum(abs(a - b) for a, b in zip(best, q)) < 0.3 else "?"
            who = {origin(c[i:i + 4]) for i in (0, 4)}
            out.append("%s: %s [%s]" % (SHEET, m, ", ".join(sorted(who))))
    return out
