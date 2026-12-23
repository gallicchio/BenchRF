#!/usr/bin/env python3
"""The trunk side: instrument 1, instruments 2 and 3, instrument 4. The instrument's jack is on the left; its trunk switch T
sends it to a board port or on to the extras switch X (the expansion jacks, port 1 or 8, standards). Instruments 1 and 4 pass a
mode switch M first, which can turn their trunk to the attenuator link, the meter or the source, or the AUX jack instead: they
have a sheet each, with X in a second row."""
import circuit
import rfplan as RP
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import rf_switch, standards, throw_pin, jack_line, driver_of, dc_range

G = 2.54


def out_port(u, t, words, s=1):
    """A throw's line to another sheet, its name and where it goes."""
    q = xy(u, t)
    W(q, (q[0] + s * 4 * G, q[1]))
    port(q[0] + s * 4 * G, q[1], netof(u.ref, t), face="right" if s > 0 else "left", shape="bidirectional", size=1.0)
    word(q[0] + s * 8 * G, q[1], words, side=s)


def looks(x, y, s, a, b):
    """An arrow over a line and the two lines of words on it: which way a common pin faces."""
    arrow(x + s * 2 * G, y, x + s * 13 * G)
    word(x + s * 2 * G, y - 5.0, a, side=s)
    word(x + s * 2 * G, y - 2.5, b, side=s)


def tile(i, x, y, xx, yx):
    """Instrument i: its trunk switch's common pin at (x, y), its extras switch's at (xx, yx)."""
    t_, x_, m_, name = "T%d" % i, "X%d" % i, "M%d" % i, "I%d" % i
    t = rf_switch(t_, x, y, "left")
    if m_ in RP.THROWS:
        xm = x - 30 * G
        m = rf_switch(m_, xm, y, "right")
        W((xm, y), (x, y))
        tag((xm + x) / 2 - G, y, netof(m.ref, "RFC"), up=False)
        looks((xm + x) / 2, y - 7 * G, -1, "%s's common faces the TRUNK:" % m_, "the board ports see what %s selects" % m_)
        standards(m)
        q, _ = throw_pin(m, "JACK")
        jack_line(name, q, -1, (16 if i == 1 else 17) * G, tap=True, says="instrument %d" % i)
        aux = "AUX1" if i == 1 else "AUX2"
        jack_line(aux, throw_pin(m, "AUX")[0], -1, (12 if i == 1 else 2) * G)       # AUX2 lies under I4's line, clear of its DC tap
        out_port(m, throw_pin(m, "LINK")[1], "attenuator link", -1)
        other = "METER" if i == 1 else "SOURCE"
        out_port(m, throw_pin(m, other)[1], "power meter" if i == 1 else "self-test source", -1)
        about(m, "%s, PE42482, SP8T RF switch: the mode switch.\n- Turns trunk %d to the instrument's jack, to the attenuator link "
                 "(through it to the other end's trunk), to the %s, or to %s, where an outside filter or amplifier can be put in.\n"
                 "- Set by %s." % (m_, i, "power meter" if i == 1 else "self-test source", aux, driver_of(m_)), cols=46, dy=2 * G)
    else:
        jack_line(name, (x, y), -1, 9 * G, tap=True, says="instrument %d" % i)
    # the board ports, and on to X
    for thr, what in RP.THROWS[t_].items():
        if what[0] == "P":
            out_port(t, thr, "board port %s" % what[1])
    ex = rf_switch(x_, xx, yx, "left")
    q, _ = throw_pin(t, "X")
    words = "%s's common faces the INSTRUMENT:" % x_, "it sees what %s selects" % x_
    if yx == y:                                            # X stands beside T
        xr = xx - 16 * G
        looks(xr + 2 * G, yx - 7 * G, 1, *words)
        tag(xr + 2 * G, yx, netof(ex.ref, "RFC"), up=False)
    else:                                                  # X stands in the row below
        xr = q[0] + 2 * G
        arrow(xr - 13 * G, yx - 7 * G, xr - 2 * G)
        word(xr - 2 * G, yx - 7 * G - 5.0, words[0], side=-1)
        word(xr - 2 * G, yx - 7 * G - 2.5, words[1], side=-1)
        side_tag(xr, (q[1] + yx) / 2, netof(ex.ref, "RFC"), size=1.0)
    Z(q, (xx, yx), xr)
    standards(ex)
    for thr, what in RP.THROWS[x_].items():
        if what[0] == "P":
            out_port(ex, thr, "board port %s" % what[1])
    for ab in "AB":
        jack_line("E%d%s" % (i, ab), throw_pin(ex, "EXP" + ab)[0], 1, 13 * G)
    far = [w for w in RP.THROWS[x_].values() if w[0] == "P"][0][1]
    about(t, "%s, PE42482: the trunk switch.\n- Sends instrument %d to one of seven board ports, or on to %s.\n- The other trunks reach the "
             "same port switches, so four routes can stand at once.\n- Set by %s." % (t_, i, x_, driver_of(t_)), cols=46, dy=2 * G,
          dx=0 if yx == y else -7 * G)
    says = ("%s, PE42482: the extras switch.\n- Board port %s, the two expansion jacks (a cable from each to an instrument jack of a second "
              "board), and standards that check the instrument and its cable alone.\n- Set by %s." % (x_, far, driver_of(x_)))
    if yx == y:
        about(ex, says, cols=46, dy=2 * G)
    else:
        note(xx - 45 * G, yx + 14 * G, says, cols=46)


Y1, Y2 = 66.04, 66.04 + 47 * G


def facing(m):
    zero, slope, lo, hi = dc_range("I1")
    return ("Which way the standards face\n- X's common faces T, and T's faces the instrument: X's short, open, 50 and 100 ohm are what the "
            "instrument sees.\n" + ("- M's common faces the trunk: its short and its 50 ohm are what a board port sees through T, at the "
            "instrument's end of a route.\n" if m else "") + "- The DC tap reads %.0f to %+.0f V, as the board ports' do." % (lo, hi))


LINES = ("Every line here is 50 ohm, AC coupled at its jack (10 nF, 50 V): the switches' RF pins must stay at 0 V DC (PE42482 data sheet, front "
         "page). At a jack at most " + sch.BI.RF_LIMIT + " and " + sch.BI.DC_LIMIT + ".\n- Loss at 4 to 6 GHz: 1.1 to 1.4 dB typical in each switch "
         "(Table 3).\n- With no firmware the 10 k resistors hold V4 high and V3 V2 V1 low, which ends every throw of every switch in 50 "
         "ohm (Table 5).")


def one_instrument(c, i):
    """Instrument 1 or 4: M and T in the first row, X in the second."""
    title(20.32, 20.32, "Instrument %d: the instrument on the left, the board ports and the next board on the right" % i)
    tile(i, 91 * G, Y1, 111 * G, Y2)
    note(20.32, Y2 - 5 * G, LINES, cols=66)
    note(20.32, Y2 + 9 * G, facing(True), cols=66)


def two_instruments(c, which):
    """Instruments 2 and 3: T and X beside each other, a row each."""
    title(20.32, 20.32, "Instruments %d and %d: the instruments on the left, the board ports and the next board on the right" % which)
    for i, y in zip(which, (Y1, Y2)):
        tile(i, 37 * G, y, 85 * G, y)
        text(20.32, y - 13 * G, "Instrument %d" % i, size=2.5, bold=True)
    note(337.82, 40.64, LINES, cols=56)
    note(337.82, 86.36, facing(False), cols=56)
