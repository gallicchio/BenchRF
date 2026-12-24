#!/usr/bin/env python3
"""The shift-register chain that sets the switches: the data runs straight through every chip from left to right, the
clock, the latch and the output enable are three rails under them."""
import pins as PINS
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
TITLE = "the shift registers that set the switches"
SAYS = "Thirteen 74HC595 in one chain: four control lines for each of the 26 switches."
PER_ROW = 5
PITCH = 27 * G


def row(chain, x, y, first, last):
    """Some chips of the chain, their data line at y, from x."""
    for k, (ref, a, b) in enumerate(chain):
        u = chip(ref, x + k * PITCH, y, pin="DS")
        q = xy(u, "DS")
        if k or not first:
            W((q[0] - (14 if k else 4) * G, y), q)
        decouple(u, ["VCC", "MR"], caps_of(ref), side=+1)
        for i in range(8):
            p = xy(u, "Q%d" % i)
            W(p, (p[0] + 2 * G, p[1]))
            port(p[0] + 2 * G, p[1], netof(ref, "Q%d" % i), face="right", shape="output", size=1.0)
        g1, g2 = xy(u, "8"), xy(u, "17")
        bar([g1, g2], g1[1] + G, vertical=False)
        W((g1[0], g1[1] + G), (g1[0], g1[1] + 2 * G))
        gnd(g1[0], g1[1] + 2 * G)
        word(xy(u, "Q0")[0] + 6.5 * G, xy(u, "Q0")[1] + 1.5 * G, a)
        word(xy(u, "Q0")[0] + 6.5 * G, xy(u, "Q4")[1] + 1.5 * G, b)
        out = xy(u, "Q7S")
        if k < len(chain) - 1:
            W(out, (q[0] + PITCH - 14 * G, y))
            tag(out[0] + G, y, netof(ref, "Q7S"), up=False, size=0.8)
        else:
            W(out, (out[0] + 2 * G, y))
            net = netof(ref, "Q7S")
            if last:
                r = next(p for p in on_net(net))
                tag(out[0] + 0.5 * G, y, net, up=False, size=0.8)
                e = ser(r, out[0] + 2 * G, y, lead=G, text="inline")
                port(e[0], y, far_net(r, net), face="right", shape="output", size=1.0)
            else:
                port(out[0] + 2 * G, y, net, face="right", shape="passive", size=1.0)
        for r, pin in enumerate(("SHCP", "STCP", "OE")):
            p = xy(u, pin)
            W(p, (p[0], rail_y(y, r)))
    xs = [x + k * PITCH for k in range(len(chain))]
    return xs


def rail_y(y, r):
    return y + (9 + 2 * r) * G


def draw(c):
    title(20.32, 20.32, "The switches' control lines: one serial chain of %d shift registers, two switches to each" % len(PINS.CHAIN))
    x = 63.5
    rows = [PINS.CHAIN[k:k + PER_ROW] for k in range(0, len(PINS.CHAIN), PER_ROW)]
    ys = [68.58 + 33 * G * k for k in range(len(rows))]
    y1 = ys[0]
    u0 = PINS.CHAIN[0][0]
    nets = [netof(u0, p) for p in ("SHCP", "STCP", "OE")]
    pins_x = lambda k, r: x + k * PITCH + 5.08 + 10.16 + (-7.62, -5.08, -2.54)[r]          # noqa: E731
    for n, (ch, y) in enumerate(zip(rows, ys)):
        row(ch, x, y, n == 0, n == len(rows) - 1)
        for r, net in enumerate(nets):
            yr = rail_y(y, r)
            x0 = x - 10 * G
            W((x0, yr), (pins_x(len(ch) - 1, r), yr))
            if n:
                port(x0, yr, net, face="left", size=1.0)
    # where the rails begin (their series resistors are at the controller), and the pull-up on the enable
    for r, net in enumerate(nets[:2]):
        yr = rail_y(y1, r)
        W((x - 10 * G, yr), (x - 14 * G, yr))
        port(x - 14 * G, yr, net, face="left", shape="input", size=1.0)
    yr = rail_y(y1, 2)
    W((x - 10 * G, yr), (x - 14 * G, yr))
    port(x - 14 * G, yr, nets[2], face="left", shape="input", size=1.0)
    res = one(nets[2], "3V3_RF", "R")
    b = down(res, x - 7 * G, yr, drop=G, text="right", end=False)
    flag("3V3_RF", b[0], b[1], rot=180)
    # the data in, and between the rows
    q = (x, y1)
    W((x - 6 * G, y1), q)
    port(x - 6 * G, y1, netof(u0, "DS"), face="left", shape="input", size=1.0)
    for ch, y in zip(rows[1:], ys[1:]):
        port(x - 4 * G, y, netof(ch[0][0], "DS"), face="left", size=1.0)
    xn, yn = 266.7, ys[2] - 17 * G
    note(xn, yn,
         "74HC595, 8-bit shift register with an output latch and three-state outputs (Nexperia data sheet).\n"
         "- Each chip sets two switches: Q0 to Q3 are V1 to V4 of the first, Q4 to Q7 of the second. The order of the "
         "chain follows the board (gen/pins.py).\n"
         "- The controller shifts in %d bits, the last chip's first, and one rising edge of SR_LATCH moves every switch at "
         "once. What falls out of the last chip, SR_RD, goes back to the controller: the chain is read back before it "
         "is latched." % (8 * len(PINS.CHAIN)), cols=78)
    note(xn, yn + 11 * G,
         "Safe with no firmware: the registers wake with anything in them, so %s's %s holds SR_OE_N high and their outputs "
         "off, and the 10 k resistors at each switch hold it at all throws off, every port in 50 ohm. The firmware fills the "
         "chain, latches it, then pulls SR_OE_N low." % (res, val(res)), cols=78)
