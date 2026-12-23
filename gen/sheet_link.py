#!/usr/bin/env python3
"""The attenuator link between the mode switches of instruments 1 and 4, and the power meter on instrument 1's."""
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import padded_detector, pad_loss

G = 2.54
PAPER = "A3"
TITLE = "the attenuator link and the power meter"
SAYS = "Two step attenuators between trunks 1 and 4; a log detector on trunk 1."


def attenuator(ref, x, y):
    """A PE43711 with RF1 at (x, y): serial mode, its seven parallel pins on one ground, the latch held low by 10 k."""
    u = chip(ref, x, y, pin="RF1")
    decouple(u, ["VDD", "P/S"], caps_of(ref), side=+1)
    grounds(u, [p.num for p in sch.M.parts[ref].type.pins if sch.side_on_page(u, p.num) == "bottom"])
    par = [xy(u, p) for p in ("C0.25", "C0.5", "C1", "C2", "C4", "C8", "C16")]
    xb = par[0][0] - 2 * G
    a, b = bar(par, xb)
    W(b, (xb, b[1] + G))
    gnd(xb, b[1] + G)
    for pin in ("CLK", "SI", "LE"):
        q = xy(u, pin)
        W(q, (q[0] - 7 * G, q[1]))
        port(q[0] - 7 * G, q[1], netof(ref, pin), face="left", shape="input", size=1.0)
    q = xy(u, "LE")
    down(one(netof(ref, "LE"), "GND", "R"), q[0] - 4.5 * G, q[1], text="left")
    return u


def draw(c):
    title(20.32, 20.32, "The attenuator link and the power meter")
    y = 60.96
    a = attenuator("U61", 78.74, y)
    b = attenuator("U62", 78.74 + 56 * G, y)
    p, q = xy(a, "RF1"), xy(a, "RF2")
    W(p, (p[0] - 8 * G, y))
    port(p[0] - 8 * G, y, netof("U61", "RF1"), face="left", shape="bidirectional")
    W(q, xy(b, "RF1"))
    tag(q[0] + 14 * G, y, netof("U61", "RF2"))
    e = xy(b, "RF2")
    W(e, (e[0] + 14 * G, y))
    port(e[0] + 14 * G, y, netof("U62", "RF2"), face="right", shape="bidirectional")
    word(p[0] - 12 * G, y - 1.5 * G, "to M1, trunk 1", side=1)
    word(e[0] + 14 * G, y - 1.5 * G, "to M4, trunk 4", side=1)
    about(a, "PE43711, digital step attenuator, 0 to 31.75 dB in 0.25 dB steps; two in series give 0 to 63.5 dB between trunk 1 and "
             "trunk 4: a loopback, or a receiver's sensitivity sweep.\n"
             "- Loss at 0 dB: 1.3 dB below 1 GHz, 2.4 dB typical at 4 to 6 GHz, each (Table 3). At most +23 dBm in, "
             "48 MHz to 6 GHz (Table 2).\n"
             "- It wakes at its full 31.75 dB (data sheet, Power-up control settings).", cols=58, dy=2 * G)
    about(b, "The second PE43711. The two share the clock and the data; each takes the word when its own latch line, ATT1_LE or "
             "ATT2_LE, rises.\n"
             "- P/S high selects the serial port; the parallel pins are then grounded, as the data sheet asks. The "
             "word is 4 x the attenuation in dB, lowest bit first.\n- The 10 k holds LE low while the controller "
             "is in reset.", cols=58, dy=2 * G)
    y2 = y + 56 * G
    x2 = 53.34
    port(x2, y2, "METER", face="left", shape="input")
    u = padded_detector("U63", x2, y2)
    lo, hi = pad_loss("METER", "METER_PAD")
    word(x2 - 6 * G, y2 - 1.5 * G, "from M1, trunk 1")
    note(203.2, y2 - 9 * G,
         "AD8317, logarithmic power detector, 1 MHz to 10 GHz: the level on trunk 1, read before a port is joined to an "
         "instrument.\n"
         "- Its output falls 22 mV for each dB more (Table 1): a high voltage is a weak signal. VSET is tied to VOUT, "
         "which makes it a meter.\n- It reads -50 to 0 dBm at INHI, as if across 50 ohm. With the chip's own input "
         "(Table 1) as its load the pad takes off %.1f dB at 0.9 GHz and %.1f dB at 5.8 GHz.\n"
         "- TADJ's 510 ohm is the data sheet's 500 ohm for 5.8 GHz (Table 4)." % (lo, hi), cols=52)
