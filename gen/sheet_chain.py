#!/usr/bin/env python3
"""The shift-register chain that sets the switches: the data runs straight through every chip from left to right, the
clock, the latch and the output enable are three rails under them."""
import pins as PINS
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = (419.1, 317.5)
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
        decouple(u, ["VCC", "MR"], caps_of(ref), side=+1, rise=4 * G)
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
    return y + (10 + 1.5 * r) * G


def draw(c):
    title(15.24, 18.415, "The switches' control lines", sub="One serial chain of %d shift registers, two switches to each: %d bits set all 26" % (len(PINS.CHAIN), 8 * len(PINS.CHAIN)))
    x, y0, xe = 76.2, 38.1, PAPER[0] - 12.7
    rows = [PINS.CHAIN[k:k + PER_ROW] for k in range(0, len(PINS.CHAIN), PER_ROW)]
    ys = [y0 + 20.5 * G + 35 * G * k for k in range(len(rows))]
    x3 = 266.7                                            # the third row is shorter: the reasons stand beside it
    for k, (name, chain) in enumerate((("PORTS 1 TO 5", "the way in: SR_DAT -> U71 to U75"), ("PORTS 6 TO 8, X3, I4", "U76 to U80"), ("INSTRUMENTS 1 TO 3", "U81 to U83 -> the way out: SR_RD"))):
        section(12.7, y0 + 35 * G * k, (x3 if k == 2 else xe) - 12.7, 34.5 * G, name, chain, chain_x=0)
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
    b = up(res, x - 7 * G, yr, rise=5 * G, text="right")
    # the data in, and between the rows
    q = (x, y1)
    W((x - 6 * G, y1), q)
    port(x - 6 * G, y1, netof(u0, "DS"), face="left", shape="input", size=1.0)
    for ch, y in zip(rows[1:], ys[1:]):
        port(x - 4 * G, y, netof(ch[0][0], "DS"), face="left", size=1.0)
    N, Y = sch.NOTE, sch.WHY
    w = x - 15.24 - G
    stack(15.24, y0 + 15.24, w, [(N, "74HC595, 8-bit shift register with an output latch and three-state outputs (Nexperia data sheet). Q0 to Q3 are V1 to V4 of one switch, Q4 "
          "to Q7 of the next. Their codes: PE42482 data sheet, Table 5.")])
    stack(15.24, y0 + 35 * G + 15.24, w, [(Y, "WHY THIS ORDER?\nIt follows the board: along the ports, then back along the instruments. The firmware's tables are made from the same list "
          "(gen/pins.py).")])
    stack(15.24, y0 + 70 * G + 15.24, w, [(Y, "WHY 330 OHM AT THE WAY OUT?\nU83 runs from 3V3_RF, the controller from 3V3_D: with 3V3_D missing, 7 mA can flow and not 30 (computed).")])
    for k, words in enumerate(("clock: 3.3 V, half a period is 150 ns or more", "latch: its rising edge moves all 26 switches", "enable: low lets the outputs drive; high in reset")):
        sig(x + k * PITCH + 11 * G, y1 + 5.5 * G, words, at=(x + k * PITCH + 13 * G, rail_y(y1, k)), cols=26)
    yc = y0 + 70 * G
    wc = (xe - x3 - G - 3 * G) / 2
    y = section(x3 + G, yc, xe - x3 - G, PAPER[1] - 50.8 - yc, "WHY IT IS DONE THIS WAY")
    stack(x3 + 2 * G, y, wc, [
        (Y, "WHY SHIFT REGISTERS, NOT I2C EXPANDERS?\nOne edge of SR_LATCH moves all 26 switches at once, and what is in the chain comes back on SR_RD to be compared before it is latched."),
        (Y, "WHY 4.7 k ON SR_OE_N, AND NOT 10 k?\nIn reset the controller pulls down with 36 k at the least: 10 k would leave 2.54 V, 4.7 k leaves 2.88. The registers ask for 2.33 V."),
    ], gap=1.27)
    stack(x3 + 3 * G + wc, y, wc, [
        (Y, "WHY SAFE WITH NO FIRMWARE?\nThe registers wake with anything in them. R701 keeps their outputs off, and the 10 k at each switch then hold it at \"all off\": every "
            "board port in 50 ohm."),
        (Y, "WHY ARE SWITCHES THAT CHANGE ALL OFF FOR 0.1 ms?\nSo that two instruments never meet in a port on the way. Switches that do not change stay as they are."),
    ], gap=1.27)
