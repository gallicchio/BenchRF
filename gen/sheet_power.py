#!/usr/bin/env python3
"""Power and USB: the connector on the left, its data lines through the ESD array, three regulators on the right."""
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
TITLE = "USB and power"
SAYS = "USB-C, its ESD array, three 3.3 V regulators, the test pads."


def pad_on(net):
    return next(r for r, n in sch.M.nets[net] if r.startswith("TP"))


def regulator(c, ref, x, y, words):
    """One regulator: in at (x, y)."""
    u = chip(ref, x, y, pin="IN")
    rail, en = netof(ref, "OUT"), netof(ref, "EN")
    n = ref[1:]
    q, p = xy(u, "IN"), xy(u, "EN")
    W(q, (q[0] - 8 * G, q[1]))
    flag("VBUS", q[0] - 8 * G, q[1], rot=0)
    down("C%s1" % n, q[0] - 8 * G, q[1], text="left")
    if en == "VBUS":
        W(p, (p[0] - 2 * G, p[1]), (p[0] - 2 * G, q[1]))
        J(q[0] - 2 * G, q[1])
    else:
        W(p, (p[0] - 15 * G, p[1]))
        port(p[0] - 15 * G, p[1], en, face="left", shape="input")
        down(one(en, "GND", "R"), p[0] - 10 * G, p[1])
    o = xy(u, "OUT")
    W(o, (o[0] + 12 * G, o[1]))
    down("C%s2" % n, o[0] + 3 * G, o[1])
    tp(pad_on(rail), o[0] + 8 * G, o[1])
    flag(rail, o[0] + 12 * G, o[1], rot=0)
    finish(u)
    note(o[0] + 18 * G, o[1] - 3 * G, words, cols=44)
    return u


def draw(c):
    title(20.32, 20.32, "USB and power: 5 V from the USB connector, three quiet 3.3 V supplies from it")
    x, y = 60.96, 66.04
    j = chip("J51", x, y, pin="A4")
    pins = [xy(j, p) for p in ("A4", "A9", "B4", "B9")]
    xb = pins[0][0] + G
    bar(pins, xb)
    W((xb, y), (xb + 16 * G, y))
    flag("VBUS", xb + 16 * G, y, rot=0)
    down("C906", xb + 13 * G, y)
    tp(pad_on("VBUS"), xb + 8 * G, y)
    sch.mark(xb + 4 * G, y, "VBUS")
    for pin in ("CC1", "CC2"):
        q, net = xy(j, pin), netof("J51", pin)
        W(q, (q[0] + 4 * G, q[1]))
        tag(q[0] + G, q[1], net, size=0.8)
        down(one(net, "GND", "R"), q[0] + 4 * G, q[1])
    dp, dm = [xy(j, p) for p in ("A6", "B6")], [xy(j, p) for p in ("A7", "B7")]
    d = chip("D51", dp[0][0] + 16 * G, dp[0][1], pin="1")
    for pts, a, b in ((dp, "1", "6"), (dm, "3", "4")):
        bar(pts, xb)
        W((xb, pts[0][1]), xy(d, a))
        net = netof("D51", a)
        tag(xb + 2 * G, pts[0][1], net, size=0.8)
        q = xy(d, b)
        W(q, (q[0] + 3 * G, q[1]))
        port(q[0] + 3 * G, q[1], net, face="right", shape="bidirectional")
    grounds(j, ["A1", "A12", "B1", "B12", "SH"])
    finish(d)
    about(j, "USB-C receptacle, USB 2.0, a device: 5.1 k from each CC pin to ground asks for 5 V.\n"
             "- The two pins of each data line and of each supply are joined, so the plug fits either way round.", cols=46, dy=3 * G)
    about(d, "USBLC6-2SC6, ESD array: clamps the two data lines to VBUS and ground.", cols=34, dy=G)
    gx, gy = x + 4 * G, y + 58 * G
    W((gx, gy), (gx, gy + G))
    tp(pad_on("GND"), gx, gy)
    gnd(gx, gy + G)
    W((gx, gy), (gx + 4 * G, gy))
    sch.mark(gx + 4 * G, gy, "GND")
    word(gx + 5.5 * G, gy, "A diamond is a mark for KiCad's rule check: a supply comes from here. No part.")
    xr = 232.41
    r0 = "TPS7A2033, low-noise regulator, 3.3 V, 300 mA (data sheet, front page).\n"
    regulator(c, "U2", xr, y, r0 + "3V3_D: the controller, the flash and the trigger's buffer.")
    regulator(c, "U3", xr, y + 25 * G, "3V3_RF: the switches, their shift registers, the attenuators, the detectors and the sensors, apart from the "
              "controller's noise.")
    regulator(c, "U4", xr, y + 50 * G, "3V3_S: the synthesizer and its oscillator, on only while SYN_PWR_EN is high; 100 k holds it off with no "
              "firmware. Nothing on the board makes a tone during a measurement.")
