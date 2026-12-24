#!/usr/bin/env python3
"""The LEDs: one beside each jack and one for the board's state, on one data wire that runs through them all."""
import circuit
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
TITLE = "the LEDs"
SAYS = "An RGB LED beside each jack and one for status, on one data wire."
PER_ROW = 6


def draw(c):
    leds = [r for r, i in c.parts.items() if i.type.value == "WS2812B-2020"]
    title(20.32, 20.32, "The LEDs: one beside each jack shows the route that is set; one data wire through all %d" % len(leds))
    x0, y0, dx, dy = 66.04, 63.5, 23 * G, 18 * G
    caps = [r for r in between("VLED", "GND", "C") if r != "C1000"]
    assert len(caps) == len(leds)
    for k, (ref, cap, name) in enumerate(zip(leds, caps, circuit.LED_ORDER)):
        row, col = divmod(k, PER_ROW)
        u = chip(ref, x0 + col * dx, y0 + row * dy, pin="DI")
        decouple(u, ["VDD"], [cap], side=+1)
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
    x, y = x0 + 5 * dx - 6 * G, y0 + 3 * dy + 2 * G         # after the last LED
    flag("VBUS", x, y, rot=0)
    e = ser("D100", x, y, lead=2 * G)
    W(e, (e[0] + 9 * G, y))
    down("C1000", e[0] + 4 * G, y)
    down("R1000", e[0] + 7.5 * G, y)
    flag("VLED", e[0] + 9 * G, y, rot=0)
    sch.mark(e[0] + 2 * G, y, "VLED")
    note(20.32, y0 + 4 * dy - 2 * G,
         "WS2812B-2020, RGB LED with its driver inside, on 5 V less a diode.\n- Each takes the first 24 bits it hears and passes the rest on. The order "
         "is circuit.py's LED_ORDER: once round the board, the status LED last.\n- A 3.3 V high is enough: it asks for "
         "0.55 x VDD (data sheet), 2.86 V at most.\n- D100: a USB-C source may give 5.5 V and the LEDs take 5.3 V. A silicon diode takes that off; R1000 keeps 2 mA in it when they are dark.", cols=72)
