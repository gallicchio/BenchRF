#!/usr/bin/env python3
"""The eight board ports, two neighbours to a sheet: one tile each, drawn by one function. A route comes in from the trunks on the
left, through the port switch P and the end switch E, to the jack on the right. The two switches stand common to common,
so what is drawn to the left of P is what the board can be shown, and what is drawn to the right of E is what the analyzer
can be shown: a switch's throws are seen from its common pin and from nowhere else. Why it is so stands in the column on the right."""
import circuit
import rfplan as RP
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import rf_switch, standards, throw_pin, jack_line, driver_of, dc_range

G = 2.54
PAPER = (441.96, 312.42)                                  # A3 and a twentieth: two ports under one another, the reasons in a column beside them
SAYS = "Port switch, end switch, the standards that face each way, ESD diode, blocking capacitor, DC tap, jack."
SWITCH = (sch.NOTE, "PE42482, one line to eight, 10 MHz to 8 GHz (data sheet DOC-75785-5)\n- Loss 1.1 to 1.4 dB typical at 4 to 6 GHz, 2.3 dB at most (Table 3).\n"
          "- It passes up to 33 dBm from 100 MHz, but a throw that is off takes 20 dBm, and 18.5 dBm at 10 MHz (Figure 2): that sets the jacks' limit.")
X0, W_TILE, H_TILE, Y0 = 12.7, 287.02, 127.0, 38.1      # the ports' frames; the column stands to their right


def tile(j, x, y):
    """Board port j: its frame's corner at (x, y)."""
    p_, e_, b = "P%d" % j, "E%d" % j, "B%d" % j
    section(x, y, W_TILE, H_TILE, "BOARD PORT %d" % j, "trunks of the 4 instruments -> port switch %s -> end switch %s -> DC block -> DC tap -> jack" % (p_, e_))
    x, y = x - 2 * G, y + 17 * G                          # the RF line's height
    xp = x + 33.5 * G                                     # the commons, face to face
    xe = xp + 30 * G
    p, e = rf_switch(p_, xp, y, "right"), rf_switch(e_, xe, y, "left")
    W((xp, y), (xe, y))
    xm = (xp + xe) / 2
    tag(xm - G, y, netof(p.ref, "RFC"), up=False)
    # which way each switch looks
    ya = y - 6 * G
    arrow(xm - 13 * G, ya, xm - 2 * G)
    word(xm - 2 * G, ya - 5.0, "%s's common faces the BOARD:" % p_, side=-1)
    word(xm - 2 * G, ya - 2.5, "the board sees what %s selects" % p_, side=-1)
    arrow(xm + 13 * G, ya, xm + 2 * G)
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
    about(p, "%s, PE42482, SP8T RF switch: the port switch.\n- Joins board port %d to one instrument's trunk, or shows the "
             "board a short, an open or 50 ohm.\n- Set by %s (sheet 'chain')." % (p_, j, driver_of(p_)), cols=46, dy=G)
    about(e, "%s, PE42482: the end switch.\n- Joins the route to %s, or ends it here in a standard: the analyzer calibrates at the "
             "far end of the route it measures with.\n- Set by %s." % (e_, b, driver_of(e_)), cols=46, dy=G)
    zero, slope, lo, hi = dc_range(b)
    xc, xt = q[0] + 14 * G, q[0] + 14 * G + 2 * G + 7.62 + 5 * G        # the capacitor's near end; the tap's node
    sig(q[0] + 6.5 * G, q[1] - 5 * G, "0 V DC, held\nby the 10 k", at=(q[0] + 8 * G, q[1]))
    sig(xt - 2.5 * G, q[1] - 5 * G, "the DC of the\nboard under test", at=(xt + G, q[1]))
    sig(xt - 9 * G, q[1] + 19 * G, "%.2f V with the jack at 0 V, %.1f mV more a volt; 1.25 V with nothing plugged in" % (zero, slope),
        at=(xt + 4 * G, q[1] + 2 * G + 7.62 + G), cols=34)
    warn(X0 + W_TILE - 26 * G, y - 13.5 * G, "%s AT MOST\n%s\n%s, connected before it is switched on" % (b, sch.BI.RF_LIMIT, sch.BI.DC_LIMIT), cols=46)


def draw(c, ports):
    title(15.24, 18.415, "Board ports %d and %d" % ports, sub="The trunks come in on the left, the boards under test plug in on the right; the two ports are alike")
    for k, j in enumerate(ports):
        tile(j, X0, Y0 + k * (H_TILE + G))
    x, w = X0 + W_TILE + G, PAPER[0] - 12.7 - (X0 + W_TILE + G)
    zero, slope, lo, hi = dc_range("B%d" % ports[0])
    y = section(x, Y0, w, 114.3, "THE TWO SWITCHES", "why they are drawn, and joined, like this")
    stack(x + G, y, w - 2 * G, [
        (sch.WHY, "WHY TWO SWITCHES, COMMON TO COMMON?\n"
         "A standard on a throw is seen from that switch's common pin and from nowhere else. A route from the left enters P by a throw and leaves by its "
         "common: it never meets P's standards, which face the board. It enters E by the common, so E can end it in a standard."),
        (sch.WHY, "WHY STANDARDS HERE, AT THE FAR END OF THE ROUTE?\n"
         "A route loses about 6 to 10 dB each way at 6 GHz (computed), and a reflection is seen through it twice. With short, open and 50 ohm "
         "at its end, what the route has drifted since its full calibration is corrected in seconds, and no cable is moved."),
        (sch.WHY, "WHY 100 AND 25 OHM AS WELL?\n"
         "They check the correction and take no part in it: both reflect a third (9.5 dB return loss), on opposite sides of 50 ohm. If both read right, it is right (what is right at 6 GHz: docs/COMMANDS.md, Standards)."),
        (sch.WHY, "WHY THE THRU?\n"
         "It joins the routes to ports %d and %d at their far ends, not the two jacks: a two-port calibration is refreshed with nothing plugged in or out." % ports),
        SWITCH,
        (sch.WHY, "WHY THE PE42482?\nIt has eight ways, works from 10 MHz to 8 GHz and ends what is off in 50 ohm. The eight-way SKY13418 begins at 100 MHz and ends at 3.8 GHz; of "
                  "pSemi's own PE42582, which fits the same pads, JLCPCB had one (docs/EVIDENCE.md)."),
        (sch.WHY, "WHY FOUR 10 k AT EACH SWITCH?\n"
         "V4 high with V3 V2 V1 low is the one code that ends every throw in 50 ohm (data sheet, Table 5). The resistors hold it until the shift "
         "registers drive: with no firmware every board sees 50 ohm."),
    ], gap=1.27)
    y = Y0 + 114.3 + G
    y = section(x, y, w, PAPER[1] - 50.8 - y, "THE JACK, FROM THE SWITCH OUT", "10 k and ESD diode -> 10 nF -> DC tap")
    stack(x + G, y, w - 2 * G, [
        (sch.WHY, "WHY A CAPACITOR, AND WHY ONLY 10 nF?\n"
         "The switches' RF pins must stay at 0 V DC (data sheet, Table 9, note 1). A DC level plugged in live charges the capacitor through the switch: 100 nF "
         "would send it ten times the charge. The price of 10 nF is 1.6 ohm at 10 MHz."),
        (sch.WHY, "WHY THE ESD DIODE BEHIND THE CAPACITOR?\n"
         "There it sits at 0 V whatever the board puts on the jack. It works to 15 V either way, and +30 dBm is 10 V peak, so it clips nothing. 0.13 pF."),
        (sch.WHY, "WHY 10 k TO GROUND THERE?\n"
         "Without it the switches float to half or more of any DC that comes on after a route was made, and stay there (simulated)."),
        (sch.WHY, "WHY THE DC TAP ON THE JACK ITSELF?\n"
         "The firmware reads a board jack's DC before it connects the jack, and refuses more than the limit that is set (0.5 V unless told otherwise, or FORCE). Range %.1f to %+.1f V. "
         "1.1 M is no load for a board; a buffer (sheet 'sense') stands before the ADC." % (lo, hi)),
        (sch.WHY, "WHY +20 dBm, WHEN A ROUTE STANDS +30?\n"
         "Every \"all off\" (a new route, a fault, a watchdog reset) sends what arrives into a switch's own 50 ohm, and that takes 20 dBm. More than that needs "
         "a pad outside, at the jack."),
    ], gap=1.27)
