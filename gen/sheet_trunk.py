#!/usr/bin/env python3
"""The trunk side: instrument 1, instruments 2 and 3, instrument 4. The instrument's jack is on the left; its trunk switch T
sends it to a board port or on to the extras switch X (the expansion jacks, port 1 or 8, standards). Instruments 1 and 4 pass a
mode switch M first, which can turn their trunk to the attenuator link, the meter or the source, or the AUX jack instead: they
have a sheet each, with X in a second row. Why it is so stands in the column on the right."""
import circuit
import rfplan as RP
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import rf_switch, standards, throw_pin, jack_line, driver_of, dc_range

G = 2.54
PAPER = (464.82, 312.42)
X0, Y0, W_ALL, H_ROW = 12.7, 38.1, 325.12, 127.0          # the frames' corner, their width together, a row's height
XC = X0 + W_ALL + G                                       # the column of reasons


def out_port(u, t, words, s=1):
    """A throw's line to another sheet, its name and where it goes."""
    q = xy(u, t)
    W(q, (q[0] + s * 4 * G, q[1]))
    port(q[0] + s * 4 * G, q[1], netof(u.ref, t), face="right" if s > 0 else "left", shape="bidirectional", size=1.0)
    word(q[0] + s * 8 * G, q[1], words, side=s)


def looks(x, y, s, a, b):
    """The two lines of words on which way a common pin faces, and an arrow that way; they stand on the side s of x, the arrow points to x."""
    arrow(x + s * 13 * G, y, x + s * 2 * G)
    word(x + s * 2 * G, y - 5.0, a, side=s)
    word(x + s * 2 * G, y - 2.5, b, side=s)


def limit(name, x, y):
    warn(x, y, "%s AT MOST\n%s\n%s, connected before it is switched on" % (name, sch.BI.RF_LIMIT, sch.BI.DC_LIMIT), cols=46)


def mode(i, x, y):
    """The mode switch of instrument 1 or 4, its common pin at (x, y), with everything on its throws."""
    m_, name, aux, other = "M%d" % i, "I%d" % i, "AUX1" if i == 1 else "AUX2", "power meter" if i == 1 else "self-test source"
    m = rf_switch(m_, x, y, "right")
    looks(x + 12 * G, y - 6 * G, -1, "%s's common faces the TRUNK:" % m_, "the board ports see what %s selects" % m_)
    standards(m)
    q, _ = throw_pin(m, "JACK")
    lead = (16 if i == 1 else 17) * G
    jack_line(name, q, -1, lead, tap=True, says="instrument %d" % i)
    jack_line(aux, throw_pin(m, "AUX")[0], -1, (12 if i == 1 else 2) * G)       # AUX2 lies under I4's line, clear of its DC tap
    out_port(m, throw_pin(m, "LINK")[1], "attenuator link", -1)
    out_port(m, throw_pin(m, "METER" if i == 1 else "SOURCE")[1], other, -1)
    about(m, "%s, PE42482, SP8T RF switch: the mode switch.\n- Turns trunk %d to the instrument's jack, to the attenuator link "
             "(through it to the other end's trunk), to the %s, or to %s, where an outside filter or amplifier can be put in.\n"
             "- Set by %s (sheet 'chain')." % (m_, i, other, aux, driver_of(m_)), cols=80, dx=-20 * G)
    return m


def trunk(i, x, y, beside=False):
    """Instrument i's trunk switch, its common pin at (x, y), with the lines to the board ports. beside: its box to the right of its throws."""
    t_ = "T%d" % i
    t = rf_switch(t_, x, y, "left")
    for thr, what in RP.THROWS[t_].items():
        if what[0] == "P":
            out_port(t, thr, "board port %s" % what[1])
    says = ("%s, PE42482: the trunk switch.\n- Sends instrument %d to one of seven board ports, or on to X%d.\n- The other trunks reach the "
            "same port switches, so four routes can stand at once.\n- Set by %s." % (t_, i, i, driver_of(t_)))
    if beside:
        note(xy(t, "RF1")[0] + 3 * G, y + 19 * G, says, cols=30)
    else:
        about(t, says, cols=42, dy=G)
    return t


def extras(i, x, y):
    """Instrument i's extras switch, its common pin at (x, y), with everything on its throws."""
    x_ = "X%d" % i
    ex = rf_switch(x_, x, y, "left")
    standards(ex)
    for thr, what in RP.THROWS[x_].items():
        if what[0] == "P":
            out_port(ex, thr, "board port %s" % what[1])
            far = what[1]
    for ab in "AB":
        jack_line("E%d%s" % (i, ab), throw_pin(ex, "EXP" + ab)[0], 1, 13 * G)
    about(ex, "%s, PE42482: the extras switch.\n- Board port %s, the two expansion jacks (a cable from each to an instrument jack of another "
              "board), and standards that check the instrument, its cable and the first switches.\n- Set by %s." % (x_, far, driver_of(x_)), cols=50, dy=G)
    return ex


def faces(i):
    return "X%d's common faces the INSTRUMENT:" % i, "it sees what X%d selects" % i


ANY = (sch.WHY, "WHY A SWITCH FOR EACH INSTRUMENT AND ONE FOR EACH PORT?\n"
       "Any instrument then reaches any board port, and four routes stand at once: each trunk T fans out to all eight port switches P, by a line of "
       "its own.")
EXTRA = (sch.WHY, "WHY THE SECOND SWITCH X IN THE ROW?\n"
         "T has eight throws; eight ports, two expansion jacks and four standards ask for more. The end port on the "
         "instrument's own side goes through X: 1 for I1 and I2, 8 for I3 and I4. The far end port has the longest line and is spared the extra switch.")
NEXT = (sch.WHY, "WHY EXPANSION JACKS?\n"
        "A cable from E%dA to an instrument jack of a second board, one from E%dB to a third: 16 or 24 board ports, and no switch more "
        "on this board. The price at 6 GHz is the way to the expansion jack, on top of the next board's route: about 5 dB from I2 or I3, 7 dB from I1 or I4 (computed), and the cable.")
SELF = (sch.WHY, "WHY SHORT, OPEN, 50 AND 100 OHM ON X?\n"
        "The end switches' standards check the whole route; these check the analyzer, its cable and the first switches, without the lines to the ports. Together they say which part has drifted.")
SIDE = (sch.WHY, "WHERE DOES A TWO-PORT ANALYZER GO?\n"
        "On I1 and I3, or on I2 and I4: not on two jacks side by side. At 6 GHz a jack leaks into its neighbour at -56 dB, into the one after that at -64 dB "
        "(computed).")
NO10K = (sch.WHY, "WHY NO 10 k BEHIND THESE JACKS?\n"
         "The boards under test bring the DC, and a route to a board jack passes the 10 k of that jack.")
PARKED = (sch.WHY, "WHY THE FOUR 10 k AT EACH SWITCH?\n"
          "V4 high with V3 V2 V1 low ends every throw in 50 ohm (data sheet, Table 5). The resistors hold that code until the shift registers drive.")
SWITCH = (sch.NOTE, "PE42482, one line to eight, 10 MHz to 8 GHz (data sheet DOC-75785-5)\n- Loss 1.1 to 1.4 dB typical at 4 to 6 GHz, 2.3 dB at most "
          "(Table 3): a route from I1 or I4 passes four of them, one from I2 or I3 three, and one more to the port behind X.\n"
          "- It passes up to 33 dBm from 100 MHz, but a throw that is off takes 20 dBm, and 18.5 dBm at 10 MHz (Figure 2): that sets the jacks' limit.\n"
          "- Its RF pins must stay at 0 V DC (Table 9, note 1): hence 10 nF, 50 V, at every jack.")


def tap_says(i):
    zero, slope, lo, hi = dc_range("I%d" % i)
    return (sch.NOTE, "The DC tap reads the instrument's own DC, %.1f to %+.1f V, through 1.1 M and a buffer (sheet 'sense'). `:MEASure:VOLTage? I%d` shows a bias left on in "
            "an instrument. The firmware does not refuse it; it disconnects when the DC changes." % (lo, hi, i))


def column(name, chain, boxes, y=Y0, h=None):
    reasons(XC, y, PAPER[0] - 12.7 - XC, h or PAPER[1] - 50.8 - y, name, boxes, chain)


def one_instrument(c, i):
    """Instrument 1 or 4: M and T in the first row, X in the second."""
    title(15.24, 18.415, "Instrument %d" % i, sub="The instrument plugs in on the left; on the right are the board ports, and the jacks to the next board")
    aux, other = ("AUX1", "meter") if i == 1 else ("AUX2", "source")
    wm, y1, y2 = 187.96, Y0 + 17 * G, Y0 + H_ROW + G + 17 * G
    section(X0, Y0, wm, H_ROW, "MODE SWITCH", "jack -> DC tap -> DC block -> M%d: jack, %s, link or %s" % (i, aux, other))
    section(X0 + wm + G, Y0, W_ALL - wm - G, H_ROW, "TRUNK SWITCH", "T%d: one of seven ports, or X%d" % (i, i))
    xm = X0 + 57 * G
    m = mode(i, xm, y1)
    xt = xm + 33 * G
    t = trunk(i, xt, y1, beside=True)
    W((xm, y1), (xt, y1))
    tag(xm + 13 * G, y1, netof(m.ref, "RFC"), up=False)
    sig(X0 + wm + 3 * G, y1 - 5 * G, "0 V DC, 50 ohm", at=(X0 + wm + 6 * G, y1))
    limit("I%d AND %s" % (i, aux), X0 + 2 * G, Y0 + 5 * G)
    # X in the row below, its line from T round under T's words
    xx, yf = X0 + W_ALL - 57 * G, Y0 + H_ROW + G
    y = section(X0, yf, W_ALL, H_ROW, "EXTRAS SWITCH", "X%d: one more port, the expansion jacks E%dA and E%dB, standards for the instrument" % (i, i, i), chain_x=xx - 3 * G)
    ex = extras(i, xx, y2)
    q, _ = throw_pin(t, "X")
    low = q[1] > y1 + 10 * G                              # T1's throw to X is its last, T4's its first: that one passes right of the ports' names
    xr, yh, xl = q[0] + (2 if low else 20) * G, Y0 + H_ROW - 2 * G, xx - 6 * G
    W(q, (xr, q[1]), (xr, yh), (xl, yh), (xl, y2), (xx, y2))
    side_tag(xl, y2 - 5 * G, netof(ex.ref, "RFC"), size=1.0)
    arrow(xl - 2 * G, y2, xl - 13 * G)
    for k, words in enumerate(faces(i)):
        word(xl - 2 * G, y2 - 5.0 + 2.5 * k, words, side=-1)
    stack(X0 + G, y, 109.22, [EXTRA, (NEXT[0], NEXT[1] % (i, i)), SELF, NO10K], gap=1.27)
    column("WHY IT IS DONE THIS WAY", "", [
        (sch.WHY, "WHY A MODE SWITCH?\nThe link, the meter, the source and the AUX jacks reach every board port through the trunks that are there: one switch "
         "more, and no second set of lines."),
        (sch.WHY, "WHY ONLY ON 1 AND 4?\nIt costs its own loss and its own reflection in every route. I2 and I3 go without: they have the short routes."),
        (sch.NOTE, "M%d's short and 50 ohm face the trunk: a board port could see them through T%d (no command sets this yet)." % (i, i)),
        ANY, SIDE, PARKED, SWITCH, tap_says(i)], h=H_ROW)


def two_instruments(c, which):
    """Instruments 2 and 3: T and X beside each other, a row each."""
    title(15.24, 18.415, "Instruments %d and %d" % which, sub="The instruments plug in on the left; on the right are the board ports, and the jacks to the next board")
    for k, i in enumerate(which):
        yf = Y0 + k * (H_ROW + G)
        section(X0, yf, W_ALL, H_ROW, "INSTRUMENT %d" % i, "jack -> DC tap -> DC block -> trunk switch T%d: one of seven ports, or X%d: a port, "
                "expansion jacks, standards" % (i, i))
        y, x = yf + 17 * G, X0 + 32 * G
        t = trunk(i, x, y)
        jack_line("I%d" % i, (x, y), -1, 9 * G, tap=True, says="instrument %d" % i)
        xx = x + 48 * G
        ex = extras(i, xx, y)
        q, _ = throw_pin(t, "X")
        xr = xx - 16 * G
        looks(xr + 2 * G, y - 6 * G, 1, *faces(i))
        tag(xr + 2 * G, y, netof(ex.ref, "RFC"), up=False)
        Z(q, (xx, y), xr)
        limit("I%d" % i, X0 + 2 * G, yf + 5 * G)
        warn(X0 + 2 * G, yf + 37 * G, "WITH NO FIRMWARE, I%d SEES AN OPEN: a switch's common pin has no 50 ohm inside (data sheet's figure; to be measured). The firmware parks an idle I%d on "
             "X%d's 50 ohm." % (i, i, i), cols=30)
    column("WHY IT IS DONE THIS WAY", "", [
        (sch.WHY, "WHY NO MODE SWITCH ON THESE TWO?\nI2 and I3 have the short routes: three switches where I1 and I4 have four, so less loss and one reflection "
         "fewer. The link, the meter and the source are needed once each, and sit on I1 and I4."),
        SIDE,
        ANY, EXTRA, (NEXT[0], (NEXT[1] % (2, 2)).replace("E2A", "E2A or E3A").replace("E2B", "E2B or E3B")), SELF, NO10K, PARKED, SWITCH, tap_says(2)])
