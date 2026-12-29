#!/usr/bin/env python3
"""Sensing: the two ADCs that read the jacks' DC taps, the detectors and two supplies, and the temperature sensor."""
import circuit
import pins as PINS
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import dc_range

G = 2.54
PAPER = (431.8, 269.24)
TITLE = "the DC voltages, the levels and the temperature"
SAYS = "Two ADCs for the jacks' DC, the two detectors and two supplies; the temperature sensor; the I2C bus."


def divider(node, x, y, xe):
    """A supply halved or so: its flag and resistor over the node at (x, y), a resistor and a capacitor under it."""
    top = next(r for r in on_net(node) if far_net(r, node) != "GND")
    up(top, x, y, text="left")
    down(one(node, "GND", "R"), x, y, text="left")
    W((x, y), (x + 4 * G, y), (xe, y))
    down(one(node, "GND", "C"), x + 4 * G, y)
    tag(x + G, y, node)


def adc(ref, x, y):
    u = chip(ref, x, y, pin="CH0")
    decouple(u, ["VDD"], caps_of(ref), side=+1, rise=4 * G)
    q, net = xy(u, "REF"), netof(ref, "REF")
    W(q, (q[0] + 8 * G, q[1]))
    port(q[0] + 8 * G, q[1], net, face="right", shape="output")
    down(one(net, "GND", "C"), q[0] + 3 * G, q[1])
    return u


def draw(c):
    title(15.24, 18.415, "Sensing", sub="The DC on each board and instrument jack, how strong the signals are, how warm the board is: two ADCs and a sensor on one I2C bus")
    N, Y = sch.NOTE, sch.WHY
    y0, h1, xe = 38.1, 78.74, PAPER[0] - 12.7
    y2 = y0 + h1 + G
    x1, x2 = 121.92, 279.4                                # where the second and the third frame of the lower row begin
    section(12.7, y0, xe - 12.7, h1, "DC BUFFERS", "a jack's 1.1 M tap (on its own sheet) -> DC_x -> op amp -> ADC_x -> ADC")
    section(12.7, y2, x1 - G - 12.7, PAPER[1] - 12.7 - y2, "ADC FOR THE BOARD PORTS", "8 x DC", chain_x=0)
    section(x1, y2, x2 - G - x1, PAPER[1] - 12.7 - y2, "ADC FOR THE REST", "4 x DC, 2 detectors, 2 supplies")
    section(x2, y2, xe - x2, PAPER[1] - 50.8 - y2, "TEMPERATURE, AND THE BUS'S PULL-UPS", "")
    # the taps' buffers
    yb = y0 + 14 * G
    for k, (ref, says) in enumerate(((next(iter(circuit.BUFFERS)), "board ports 1 to 4"), ("U97", "board ports 5 to 8"), ("U98", "the instruments"))):
        u = chip(ref, 45.72 + k * 28 * G, yb, pin="IN1+")
        decouple(u, ["V+"], caps_of(ref), side=+1, rise=4 * G)
        for n in range(1, 5):
            o, m = xy(u, "OUT%d" % n), xy(u, "IN%d-" % n)
            W(m, (m[0] + 2 * G, m[1]), (m[0] + 2 * G, o[1]))
            W(o, (o[0] + 5 * G, o[1]))
            J(m[0] + 2 * G, o[1])
            port(o[0] + 5 * G, o[1], netof(ref, "OUT%d" % n), face="right", shape="output", size=1.0)
        finish(u, shapes={"IN%d+" % n: "input" for n in range(1, 5)})
        word(xy(u, "IN1+")[0], xy(u, "IN1+")[1] - 3.5 * G, says, side=-1)
    xs, ws = 251.46, (xe - 251.46 - 2 * G) / 2
    stack(xs, y0 + 8.89, ws, [
        (N, "TLV9004, four CMOS op amps, rail to rail in and out, 2 mV of offset at the most."),
        (Y, "WHY A BUFFER?\nThe ADC's inputs leak 1 uA (typical; its data sheet gives no limit). In 1.1 M that is 1.1 V at the jack. The buffer takes 5 pA, and the ADC's "
            "sampling charge no longer moves the tap either."),
        (Y, "WHY IS 25 V SAFE WITH THE POWER OFF?\nThen the buffer's input clamps carry the 1.1 M's 23 uA; they are rated for 10 mA. The ADC's have no rating."),
    ], gap=1.27)
    zero, slope, lo, hi = dc_range("B1")
    stack(xs + ws + G, y0 + 8.89, ws, [
        (sch.SIG, "DC_x and ADC_x: %.2f V for 0 V at the jack, %.1f mV more for each volt; 1.25 V with nothing plugged in. So -25 V is %.2f V and +25 V is %.2f V." % (
            zero, slope, zero - 25 * slope / 1e3, zero + 25 * slope / 1e3)),
        (Y, "WHY NO RESISTOR OR CAPACITOR AT THE OUTPUTS?\nThe ADC samples for a moment only: straight from the op amp its 25 pF settle in time; behind 100 ohm and 1 nF every "
            "reading would be off (simulated)."),
        (sch.WARN, "KEEP A PROBE OFF ADC_x: with more than 100 pF there the op amp begins to ring."),
    ], gap=1.27)
    # the board ports' ADC
    y = y2 + 17 * G
    a = adc("U91", 45.72, y)
    finish(a, shapes={"SCL": "input", "SDA": "bidirectional"})
    w1 = x1 - G - 12.7 - 2 * G
    stack(15.24, y + 17 * G, w1, [
        (N, "ADS7828, 12-bit ADC, eight channels, I2C address 0x%02X: the DC on the eight board ports." % PINS.I2C["U91"]),
        (Y, "WHY DO THE TAPS HANG ON ITS REFERENCE?\nREF_91, 2.5 V, feeds their dividers and is what the ADC measures against. So an empty jack reads half, whatever "
            "the reference really is: that is how the board knows that a jack is empty."),
        (N, "The reference is off when the chip wakes: the command byte's PD1 turns it on (data sheet, Reading with Reference On/Off)."),
    ], gap=1.27)
    # the other, with two supplies, divided, on its last two channels
    b = adc("U92", x1 + 32 * G, y)
    q, r = xy(b, "CH6"), xy(b, "CH7")
    nets = netof("U92", "CH6"), netof("U92", "CH7")
    xd = x1 + 9 * G
    divider(nets[0], xd, q[1], q[0])
    yv = r[1] + 14 * G
    W(r, (r[0] - 4 * G, r[1]), (r[0] - 4 * G, yv))
    divider(nets[1], xd, yv, r[0] - 4 * G)
    finish(b, shapes={"SCL": "input", "SDA": "bidirectional"})
    xw = xy(b, "CH0")[0] - 2 * G
    stack(xw, y + 17 * G, x2 - G - xw - G, [
        (N, "ADS7828, I2C address 0x%02X: the DC on the four instrument jacks, the two detectors, and two supplies." % PINS.I2C["U92"]),
        (Y, "WHY MEASURE TWO SUPPLIES?\nV_SYN, half of 3V3_S, says whether the self-test source has power. V_USB, a third of VBUS, shows a weak USB port or cable."),
        (Y, "WHY ON 3V3_RF?\nADCs, buffers and detectors stand on the RF side's supply, away from the controller's noise."),
    ], gap=1.27)
    # temperature
    yt = y + 2 * G
    t = chip("U93", x2 + 24 * G, yt, pin="SCL")
    decouple(t, ["V+"], caps_of("U93"), side=+1, rise=4 * G)
    s, d, ad = xy(t, "SCL"), xy(t, "SDA"), xy(t, "ADD0")
    W(ad, (ad[0] - 2 * G, ad[1]), (ad[0] - 2 * G, d[1]))
    W(d, (d[0] - 2 * G, d[1]))
    J(d[0] - 2 * G, d[1])
    for p, net, k in ((s, netof("U93", "SCL"), 11), (d, netof("U93", "SDA"), 6)):
        x0 = p[0] - 15 * G
        W((p[0] - (0 if p is s else 2 * G), p[1]), (x0, p[1]))
        up(one("3V3_RF", net, "R"), p[0] - k * G, p[1], rise=(1 if p is s else 2) * G, text="left")
        port(x0, p[1], net, face="left", shape="input" if p is s else "bidirectional")
    grounds(t, ["2", "7"])
    finish(t)
    sig(x2 + 2 * G, yt - 12 * G, "3.3 V logic, 400 kHz or less", at=(s[0] - 14 * G, s[1]), cols=20)
    xw = xy(t, "ALERT")[0] + 7 * G
    stack(xw, y2 + 8.89, xe - xw - 1.5 * G, [
        (N, "TMP117, 0.1 degC (data sheet, front page), I2C address 0x%02X (ADD0 on SDA)." % PINS.I2C["U93"]),
        (Y, "WHY A SENSOR?\nThe switches' and the lines' loss move with temperature. It tells how far the board is from the temperature its calibration was taken at."),
        (Y, "WHY 2.2 k?\nThe bus is 198 mm long. With 4.7 k an edge could take 0.36 us (simulated, worst parts), and 400 kHz allows 0.30. With 2.2 k: 0.15."),
    ], gap=1.27)
