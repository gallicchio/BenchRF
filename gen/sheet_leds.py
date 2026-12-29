#!/usr/bin/env python3
"""The LEDs: one beside each jack and one for the board's state, on one data wire that runs through them all; under them
their supply, and why it goes through a diode."""
import circuit
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = (426.72, 287.02)
TITLE = "the LEDs"
SAYS = "An RGB LED beside each RF jack and one for status, on one data wire."
PER_ROW = 6


def draw(c):
    leds = [r for r, i in c.parts.items() if i.type.value == "WS2812B-2020"]
    title(15.24, 18.415, "The LEDs", sub="One beside each RF jack shows the route that is set, one more the board's state")
    N, Y = sch.NOTE, sch.WHY
    y0, xe, ye = 38.1, PAPER[0] - 12.7, PAPER[1] - 12.7
    x1, y1, dx, dy = 60.96, y0 + 14 * G, 23 * G, 18 * G
    hc = 4 * dy + 3 * G
    section(12.7, y0, xe - 12.7, hc, "ONE DATA WIRE THROUGH ALL %d" % len(leds), "LED_DAT -> B1 -> ... -> B8 -> back along the instruments -> STATUS")
    caps = [r for r in between("VLED", "GND", "C") if r != "C1000"]
    assert len(caps) == len(leds)
    for k, (ref, cap, name) in enumerate(zip(leds, caps, circuit.LED_ORDER)):
        row, col = divmod(k, PER_ROW)
        u = chip(ref, x1 + col * dx, y1 + row * dy, pin="DI")
        decouple(u, ["VDD"], [cap], side=+1, rise=4 * G)
        din, dout = xy(u, "DI"), xy(u, "DO")
        net, out = netof(ref, "DI"), netof(ref, "DO")
        if k == 0:
            r = next(r for r in on_net(net))
            e = ser(r, din[0], din[1], dx=-1, lead=3 * G, text="inline")
            tag(din[0] - 2.5 * G, din[1], net, up=False, size=0.8)
            port(e[0], e[1], far_net(r, net), face="left", shape="input", size=1.0)
        elif col == 0:
            W(din, (din[0] - 3 * G, din[1]))
            port(din[0] - 3 * G, din[1], net, face="left", size=1.0)
        if out and col < PER_ROW - 1:
            W(dout, (din[0] + dx, dout[1]))
            tag(dout[0] + G, dout[1], out, up=False, size=0.8)
        finish(u, size=1.0)
        word(din[0] - 0.5 * G, din[1] - 4.7 * G, name, size=1.8, bold=True)
    xn = x1 + 5 * dx - 4 * G                                 # the last row's free place
    stack(xn, y1 + 3 * dy - 6 * G, xe - xn - G, [
        (N, "WS2812B-2020, RGB LED with its driver inside. Each takes the first 24 bits it hears and passes the rest on."),
        (N, "I1 red, I2 green, I3 blue, I4 amber: at the instrument and at its port."),
    ], gap=1.27)
    # their supply
    ys, xs = y0 + hc + G, 149.86
    section(12.7, ys, xs - G - 12.7, ye - ys, "THEIR SUPPLY", "VBUS -> silicon diode -> VLED")
    x, y = 25.4, ys + 8 * G
    flag("VBUS", x, y, rot=0)
    e = ser("D100", x, y, lead=2 * G)
    W(e, (e[0] + 11 * G, y))
    down("C1000", e[0] + 4 * G, y)
    down("R1000", e[0] + 8 * G, y)
    flag("VLED", e[0] + 11 * G, y, rot=0)
    sch.mark(e[0] + 2 * G, y, "VLED")
    sig(e[0] + 14 * G, y - 3 * G, "VLED: 5.11 V at the most, from 5.5 V and all dark (simulated); 3.4 V at the least, all lit from a weak port", at=(e[0] + 10 * G, y), cols=30)
    xr = PAPER[0] - 128.0
    w = (xr - xs - 3 * G) / 2
    yb = section(xs, ys, xr - xs, ye - ys, "WHY IT IS DONE THIS WAY")
    stack(xs + G, yb, w, [
        (Y, "WHY A SILICON DIODE?\nUSB-C may give 5.5 V and the LEDs are rated for 5.3. A Schottky diode drops almost nothing when little current flows."),
        (Y, "WHY R1000?\nIt keeps 2 mA in the diode when all are dark, so that it goes on dropping."),
    ], gap=1.27)
    stack(xs + 2 * G + w, yb, w, [
        (Y, "WHY IS 3.3 V DATA ENOUGH?\nThe LED asks for 0.55 x VDD (data sheet): 2.81 V at the most, thanks to the diode. No level shifter."),
        (sch.WARN, "THE FIRMWARE KEEPS ALL LEDS TOGETHER UNDER 78 mA, for weak USB ports."),
    ], gap=1.27)
