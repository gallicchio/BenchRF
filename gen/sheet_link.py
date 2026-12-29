#!/usr/bin/env python3
"""The attenuator link between the mode switches of instruments 1 and 4, and the power meter on instrument 1's."""
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import padded_detector, pad_loss

G = 2.54
PAPER = (419.1, 276.86)
TITLE = "the attenuator link and the power meter"
SAYS = "Two step attenuators between trunks 1 and 4; a log detector on trunk 1."


def attenuator(ref, x, y):
    """A PE43711 with RF1 at (x, y): serial mode, its seven parallel pins on one ground, the latch held low by 10 k."""
    u = chip(ref, x, y, pin="RF1")
    decouple(u, ["VDD", "P/S"], caps_of(ref), side=+1, rise=4 * G)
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
    title(15.24, 18.415, "The attenuator link and the power meter", sub="Both hang on the mode switches: M1 turns trunk 1 to the meter, M1 and M4 together join trunks 1 and 4 through the link")
    x0, y0, w, h1 = 12.7, 38.1, 274.32, 127.0
    section(x0, y0, w, h1, "ATTENUATOR LINK", "a port on trunk 1 <-> M1 <-> 0 to 31.75 dB <-> 0 to 31.75 dB <-> M4 <-> a port on trunk 4")
    y = y0 + 13 * G
    a = attenuator("U61", 63.5, y)
    b = attenuator("U62", 63.5 + 53 * G, y)
    p, q = xy(a, "RF1"), xy(a, "RF2")
    W(p, (p[0] - 8 * G, y))
    port(p[0] - 8 * G, y, netof("U61", "RF1"), face="left", shape="bidirectional")
    W(q, xy(b, "RF1"))
    tag(q[0] + 5 * G, y, netof("U61", "RF2"))
    e = xy(b, "RF2")
    W(e, (e[0] + 8 * G, y))
    port(e[0] + 8 * G, y, netof("U62", "RF2"), face="right", shape="bidirectional")
    word(p[0] - 12 * G, y - 1.5 * G, "to M1, trunk 1", side=1)
    word(e[0] + 8 * G, y - 1.5 * G, "to M4, trunk 4", side=1)
    sig(q[0] + 9 * G, y - 6 * G, "0 V DC all along the link, so it needs no capacitor (data sheet)", at=(q[0] + 11 * G, y), cols=36)
    about(a, "PE43711, digital step attenuator: 0 to 31.75 dB in 0.25 dB steps.\n"
             "- Loss at 0 dB: 1.3 dB below 1 GHz, 2.4 dB typical at 4 to 6 GHz, each (Table 3).\n"
             "- It wakes at its full 31.75 dB (data sheet, Power-up control settings).", cols=54, dy=G)
    about(b, "The second PE43711. The two share the clock and the data; each takes the word when its own latch line, ATT1_LE or "
             "ATT2_LE, rises.\n"
             "- The word is 4 x the attenuation in dB, lowest bit first.\n- The 10 k holds LE low while the controller is in reset.", cols=54, dy=G)
    yf = y0 + h1 + G
    section(x0, yf, w, PAPER[1] - 12.7 - yf, "POWER METER", "a port on trunk 1 -> M1 -> 12 dB pad -> log detector -> filter -> ADC U92")
    y2 = yf + 16 * G
    x2 = 45.72
    port(x2, y2, "METER", face="left", shape="input")
    u = padded_detector("U63", x2, y2)
    lo, hi = pad_loss("METER", "METER_PAD")
    word(x2 - 6 * G, y2 - 1.5 * G, "from M1, trunk 1")
    o = xy(u, "VOUT")
    sig(o[0] + 10 * G, y2 - 8 * G, "0.58 V for %+.0f dBm at M1, 1.27 V for %.0f dBm (0.9 GHz, typical): 22 mV less for each dB more" % (lo - 10, lo - 40),
        at=(o[0] + 13 * G, y2), cols=46)
    note(o[0] + 6 * G, y2 + 7 * G,
         "AD8317, logarithmic power detector, 1 MHz to 10 GHz.\n"
         "- It reads about -50 to -5 dBm at INHI, as if across 50 ohm, and its output falls as the power rises (Table 1): a high voltage is a weak signal. "
         "VSET tied to VOUT makes it a meter.\n"
         "- 1 k and 10 nF average what the ADC sees.\n"
         "- TADJ's 510 ohm is the data sheet's 500 ohm for 5.8 GHz (Table 4): lower down the reading drifts a little more with temperature.", cols=66)
    x, w = x0 + w + G, PAPER[0] - 12.7 - (x0 + w + G)
    reasons(x, y0, w, 91.44, "THE LINK", [
        (sch.WHY, "WHY A LINK ON THE BOARD?\nIt joins two board ports through a loss that is set by command: a transmitter into its own receiver, a receiver's "
         "sensitivity swept, without a cable or a pad being moved."),
        (sch.WHY, "WHY TWO PE43711?\nThey work from 9 kHz to 6 GHz in steps of 0.25 dB; the HMC624 begins at 100 MHz. One ends at 31.75 dB; two in a row reach 63.5, from a strong signal to a weak one."),
        (sch.WHY, "WHY BETWEEN M1 AND M4?\nThe trunks already reach every port, so any two ports can be joined. The price: the link takes the places "
         "of instruments 1 and 4."),
        (sch.WHY, "WHY ARE THE PARALLEL PINS GROUNDED?\nP/S high chooses the serial port, and the data sheet then asks for its seven parallel inputs low. Three "
         "lines set each chip instead of seven."),
        (sch.WARN, "HIGH SETTINGS ARE NOT TRUE AT HIGH FREQUENCY\nThe board leaks round the attenuators. For less than 1 dB of error from that alone, a middling pair of ports is good up to "
         "56 dB at 1 GHz and 21 dB at 6 GHz; between the worst neighbours, B4 and B5, 29 and 5 dB (computed)."),
    ])
    yr = y0 + 91.44 + G
    reasons(x, yr, w, PAPER[1] - 50.8 - yr, "THE METER", [
        (sch.WHY, "WHY A PAD BEFORE THE DETECTOR?\nIt moves the detector's range up to what boards send, about -36 to +10 dBm at a jack at 1 GHz, "
         "and gives the line its 50 ohm: the chip alone is 1500 ohm at 0.9 GHz and 110 at 5.8 (Table 1). It takes off about 12 dB on the data sheet's scale (computed)."),
        (sch.WHY, "WHY 33 OHM AT ITS END?\nThe pad asks for 82.5 ohm there, the data sheet for 52.3 ohm across the input: both at once are 32 ohm, and 33 is the nearest common value."),
        (sch.WHY, "WHY A LOG DETECTOR?\nOne voltage tells 40 to 50 dB of level, from 1 MHz to 10 GHz and with nothing to tune: enough to say whether a board transmits before it is "
         "joined to an instrument."),
        (sch.WARN, "IT ADDS UP ALL THAT ARRIVES, and it reads right only if the frequency is known: the losses before it change with it."),
    ])
