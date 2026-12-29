#!/usr/bin/env python3
"""Power and USB: the connector on the left, its 5 V through what tames a plug pushed in and a port switched off, and the three
regulators, each in a frame of its own with what it feeds and why."""
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = (431.8, 231.14)
TITLE = "USB and power"
SAYS = "USB-C, its ESD array, three 3.3 V regulators, the test pads."


def pad_on(net):
    return next(r for r, n in sch.M.nets[net] if r.startswith("TP"))


def regulator(c, ref, x, y):
    """One regulator: in at (x, y)."""
    u = chip(ref, x, y, pin="IN")
    rail, en = netof(ref, "OUT"), netof(ref, "EN")
    n = ref[1:]
    q, p = xy(u, "IN"), xy(u, "EN")
    W(q, (q[0] - 8 * G, q[1]))
    flag("5V_REG", q[0] - 8 * G, q[1], rot=0)
    down("C%s1" % n, q[0] - 8 * G, q[1], text="left")
    if en == "5V_REG":
        W(p, (p[0] - 2 * G, p[1]), (p[0] - 2 * G, q[1]))
        J(q[0] - 2 * G, q[1])
    else:
        W(p, (p[0] - 7 * G, p[1]))
        port(p[0] - 7 * G, p[1], en, face="left", shape="input", size=1.0)
        down(one(en, "GND", "R"), p[0] - 5 * G, p[1], text="left")
    o = xy(u, "OUT")
    W(o, (o[0] + 10 * G, o[1]))
    down("C%s2" % n, o[0] + 3 * G, o[1])
    tp(pad_on(rail), o[0] + 6 * G, o[1])
    flag(rail, o[0] + 10 * G, o[1], rot=0)
    finish(u)
    return u


def draw(c):
    title(15.24, 18.415, "USB and power", sub="5 V from the USB connector, made safe against a plug and a port that is switched off; three quiet 3.3 V supplies from it")
    N, Y = sch.NOTE, sch.WHY
    y0, xe, ye = 38.1, PAPER[0] - 12.7, PAPER[1] - 12.7
    xb, hb = 142.24, 55.88                                # where the right part begins; the height of its upper row
    section(12.7, y0, xb - G - 12.7, ye - y0, "USB-C", "5 V in, data both ways")
    section(xb, y0, xe - xb, hb, "PLUG AND UNPLUG", "USB_5V -> 0.47 ohm -> VBUS -> Schottky -> 5V_REG")
    x, y = 48.26, y0 + 11 * G
    j = chip("J51", x, y, pin="A4")
    pins = [xy(j, p) for p in ("A4", "A9", "B4", "B9")]
    xp = pins[0][0] + G
    bar(pins, xp)
    tag(xp + 0.5 * G, y, "USB_5V", size=0.8)
    sch.mark(xp + 4 * G, y, "USB_5V")
    J(xp + 4 * G, y)
    # the 5 V: what a plug pushed in does, and what a port switched off would
    W((xp, y), (xb + 5 * G, y))
    e = ser("R908", xb + 5 * G, y, dx=1, lead=0)
    xv = e[0] + 12 * G
    W(e, (xv, y))
    sch.mark(e[0] + 2 * G, y, "VBUS")
    tp(pad_on("VBUS"), e[0] + 4 * G, y)
    down("C906", e[0] + 8 * G, y)
    flag("VBUS", xv, y, rot=0)
    d = ser("D90", xv, y, lead=4 * G)
    W(d, (d[0] + 5 * G, y))
    flag("5V_REG", d[0] + 5 * G, y, rot=0)
    sch.mark(d[0] + 2 * G, y, "5V_REG")
    sig(xb + G, y + 6 * G, "VBUS: 5 V less 0.14 V at 0.3 A; feeds the LEDs too", at=(e[0] + 6 * G, y), cols=26)
    sig(d[0] - 3 * G, y + 6 * G, "3.9 V at the least from a weak port (simulated)", at=(d[0] + 4 * G, y), cols=24)
    for pin in ("CC1", "CC2"):
        q, net = xy(j, pin), netof("J51", pin)
        W(q, (q[0] + 4 * G, q[1]))
        tag(q[0] + G, q[1], net, size=0.8)
        down(one(net, "GND", "R"), q[0] + 4 * G, q[1])
    dp, dm = [xy(j, p) for p in ("A6", "B6")], [xy(j, p) for p in ("A7", "B7")]
    a51 = chip("D51", dp[0][0] + 13 * G, dp[0][1], pin="1")
    for pts, a, b in ((dp, "1", "6"), (dm, "3", "4")):
        bar(pts, xp)
        W((xp, pts[0][1]), xy(a51, a))
        net = netof("D51", a)
        tag(xp + 6 * G, pts[0][1], net, size=0.8)
        q = xy(a51, b)
        W(q, (q[0] + G, q[1]))
        port(q[0] + G, q[1], net, face="right", shape="bidirectional", size=1.0)
    grounds(j, ["A1", "A12", "B1", "B12", "SH"])
    finish(a51)
    stack(15.24, y + 36 * G, xb - G - 12.7 - 2 * G, [
        (N, "USB-C receptacle, USB 2.0, a device. The two pins of each data line and the four of the supply are joined, so the plug fits either way round."),
        (Y, "WHY 5.1 k AT EACH CC PIN?\nIt says \"a device: give me 5 V\". One resistor for both pins would do with a plain cable; a cable with a chip in it "
            "is then taken for something else, and no 5 V come."),
        (Y, "WHY D51 BESIDE THE CONNECTOR?\nUSBLC6-2SC6 leads a finger's spark on the two data lines to VBUS and ground before it reaches the controller. The lines run through "
            "it, pin to pin."),
        (N, "The data lines go on to 27 ohm each at the controller (sheet 'controller')."),
        (N, "At plug-in the board takes the charge of 9.8 uF (simulated). USB allows 10."),
    ], gap=1.27)
    xs = d[0] + 15 * G
    stack(xs, y0 + 8.89, xe - xs - G, [
        (Y, "WHY 0.47 OHM IN THE 5 V?\nA plug pushed in rings the ceramic capacitors through the cable: 7.0 V, and the regulators take 6.5. With the resistor 5.3 V at VBUS, 5.0 V behind "
            "D90."),
        (Y, "WHY A SCHOTTKY BEFORE THE REGULATORS?\nA port that is switched off or shorted pulls 5 V down faster than 3.3 V falls, which would then run backwards through the "
            "regulators: up to 12 A for microseconds. With D90: 16 mA at the most, harmless."),
        (N, "Both simulated (sim/spice/NOTES.md, b and e)."),
    ], gap=1.27)
    # the three regulators
    yr, hr = y0 + hb + G, 83.82
    w = snap((xe - xb - 2 * G) / 3)
    for k, (ref, name, says, boxes) in enumerate((
            ("U2", "3V3_D", "logic", [
                (N, "TPS7A2033, low-noise regulator, 3.3 V, 300 mA (data sheet, front page).\n- Feeds the controller, the flash and the trigger's buffer."),
                (Y, "WHY LINEAR, NOT SWITCHING?\nA switching regulator's edges could stand as lines in an analyzer's picture. The three carry about 0.22 A together (computed): with 1.2 V lost in "
                    "each, 0.3 W.")]),
            ("U3", "3V3_RF", "all that touches RF", [
                (N, "Feeds the switches, their shift registers, the attenuators, the detectors, the ADCs, buffers and the temperature sensor."),
                (Y, "WHY APART FROM 3V3_D?\nThe detectors and the ADCs read millivolts; the controller's edges and its core regulator stay on the other side. 330 ohm in the control "
                    "lines between the two let either one fail without harm to the other.")]),
            ("U4", "3V3_S", "the self-test source, off unless used", [
                (N, "Feeds the synthesizer and its 25 MHz oscillator, only while SYN_PWR_EN is high."),
                (Y, "WHY SWITCHED?\nOff, it is certain that the source makes no tone during a measurement. 100 k holds it off with no firmware.")]))):
        xf = xb + k * (w + G)
        section(xf, yr, w if k < 2 else xe - xf, hr, name, says)
        regulator(c, ref, xf + 35.56, yr + 8.5 * G)
        stack(xf + G, yr + 21 * G, w - 2 * G, boxes, gap=1.27)
    # ground, and the marks
    yg = yr + hr + G
    section(xb, yg, PAPER[0] - 128.0 - xb, ye - yg, "TEST PADS AND MARKS", "")
    gx, gy = xb + 6 * G, yg + 9 * G
    W((gx, gy), (gx, gy + G))
    tp(pad_on("GND"), gx, gy)
    gnd(gx, gy + G)
    W((gx, gy), (gx + 4 * G, gy))
    sch.mark(gx + 4 * G, gy, "GND")
    stack(gx + 8 * G, yg + 8.89, PAPER[0] - 128.0 - gx - 9 * G, [
        (N, "First power-up, from a current-limited 5 V: 3.3 V within 2 % at TP2 and TP3; TP4 stays at 0 until the source is switched on (PLAN.md, section 10)."),
        (N, "A diamond is a mark for KiCad's rule check: a supply comes from here. It is no part."),
    ], gap=1.27)
