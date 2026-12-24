#!/usr/bin/env python3
"""The eight board ports, two neighbours to a sheet: one tile each, drawn by one function. A route comes in from the trunks on the
left, through the port switch P and the end switch E, to the jack on the right. The two switches stand common to common,
so what is drawn to the left of P is what the board can be shown, and what is drawn to the right of E is what the analyzer
can be shown: a switch's throws are seen from its common pin and from nowhere else."""
import circuit
import rfplan as RP
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import rf_switch, standards, throw_pin, jack_line, driver_of, dc_range

G = 2.54
SAYS = "Port switch, end switch, the standards that face each way, ESD diode, blocking capacitor, DC tap, jack."


def tile(j, x, y):
    """Board port j, its left edge at x and its RF line at y."""
    p_, e_, b = "P%d" % j, "E%d" % j, "B%d" % j
    xp = x + 32.5 * G                                     # the commons, face to face
    xe = xp + 30 * G
    p, e = rf_switch(p_, xp, y, "right"), rf_switch(e_, xe, y, "left")
    W((xp, y), (xe, y))
    xm = (xp + xe) / 2
    tag(xm - G, y, netof(p.ref, "RFC"), up=False)
    # which way each switch looks
    ya = y - 7 * G
    arrow(xm - 2 * G, ya, xm - 13 * G)
    word(xm - 2 * G, ya - 5.0, "%s's common faces the BOARD:" % p_, side=-1)
    word(xm - 2 * G, ya - 2.5, "the board sees what %s selects" % p_, side=-1)
    arrow(xm + 2 * G, ya, xm + 13 * G)
    word(xm + 2 * G, ya - 5.0, "%s's common faces the ANALYZER:" % e_)
    word(xm + 2 * G, ya - 2.5, "it sees what %s selects" % e_)
    # the trunks into P
    for t, what in RP.THROWS[p_].items():
        if what[0] == "T":
            q = xy(p, t)
            W(q, (q[0] - 4 * G, q[1]))
            port(q[0] - 4 * G, q[1], netof(p.ref, t), face="left", shape="bidirectional", size=1.0)
            word(q[0] - 8 * G, q[1], "instrument %s" % what[1], side=-1)
    standards(p)
    standards(e)
    # the partner port, and the jack
    q, t = throw_pin(e, "THRU")
    W(q, (q[0] + 4 * G, q[1]))
    port(q[0] + 4 * G, q[1], netof(e.ref, t), face="right", shape="bidirectional", size=1.0)
    other = j + 1 if j % 2 else j - 1
    word(q[0] + 8 * G, q[1], "THRU, to E%d" % other)
    q, _ = throw_pin(e, "JACK")
    jack_line(b, q, 1, 14 * G, tap=True)
    text(20.32, y - 13 * G, "Board port %d" % j, size=2.5, bold=True)
    about(p, "%s, PE42482, SP8T RF switch: the port switch.\n- Joins board port %d to one instrument's trunk, or shows the "
             "board a short, an open or 50 ohm.\n- Set by %s (sheet 'chain')." % (p_, j, driver_of(p_)), cols=46, dy=2 * G)
    about(e, "%s, PE42482: the end switch.\n- Joins the route to %s, or ends it here in a standard: the analyzer calibrates at the "
             "far end of the route it measures with.\n- Set by %s." % (e_, b, driver_of(e_)), cols=46, dy=2 * G)


def draw(c, ports):
    title(20.32, 20.32, "Board ports %d and %d: the trunks on the left, the boards under test on the right" % ports)
    for k, j in enumerate(ports):
        tile(j, 7.62, 66.04 + k * 47 * G)
    x = 307.34
    note(x, 40.64,
         "Which way a standard faces\n"
         "- A standard on a switch's throw is seen from that switch's common pin and from nowhere else. Follow a route from the "
         "left: it enters P by a throw and leaves by P's common, so it can never meet P's standards. It enters E by the common, so it can "
         "be ended in E's.\n"
         "- E's standards are what the analyzer calibrates with: short, open, 50 ohm, and 100 and 25 ohm to check the "
         "result.\n"
         "- P's standards are what the board under test is loaded with, through E's JACK throw.\n"
         "- THRU joins the two ports' end switches, for a two-port calibration.", cols=72)
    zero, slope, lo, hi = dc_range("B%d" % ports[0])
    note(x, 101.6,
         "The jacks\n"
         "- 50 ohm, at most " + sch.BI.RF_LIMIT + " and " + sch.BI.DC_LIMIT + ".\n"
         "- AC coupled: the switches' RF pins must stay at 0 V DC (PE42482 data sheet, front page), so every jack has a 10 nF, 50 V "
         "capacitor.\n"
         "- The ESD diode, ESD103-B1, stands behind the capacitor, where a board's DC does not reach it: 15 V working, 21 V "
         "trigger, 0.13 pF typical (its data sheet).\n"
         "- The DC tap reads the jack's own voltage from %.1f to %+.1f V: %.2f V at the ADC with 0 V on the jack and %.1f mV more for "
         "each volt. The jack sees 1.1 M; a buffer on the sensing sheet stands before the ADC.\n"
         "- 10 k to ground behind the capacitor: DC that comes on after a route is made does not leave the switches floating." % (lo, hi, zero, slope), cols=72)
    note(x, 160.02,
         "The switch, PE42482 (data sheet DOC-75785-5)\n"
         "- Loss at 4 to 6 GHz: 1.1 to 1.4 dB typical by throw, 2.3 dB at most (Table 3).\n"
         "- A throw that is off ends in 50 ohm inside the chip.\n"
         "- Power: 33 dBm through it; 20 dBm into a throw that is off, 18.5 dBm at 10 MHz (Figure 2).\n"
         "- LS is low. V3 V2 V1 choose the throw with V4 low; V4 high with the others low turns every throw off (Table 5). The four "
         "10 k resistors hold that code until the shift registers drive the lines: with no firmware every board sees "
         "50 ohm.", cols=72)
