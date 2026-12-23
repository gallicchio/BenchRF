#!/usr/bin/env python3
"""The root sheet: a block diagram. The boxes stand in the order a signal takes, the link and the source on the left, the
instruments' sheets, the board ports on the right, and what sets and reads them below. Global labels join the sheets, so
the arrows here are drawings, not wires."""
import re

import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
W_, H_ = 86.36, 22.86
X = [25.4, 25.4 + 53 * G, 25.4 + 106 * G]                  # three columns
Y = [50.8, 50.8 + 19 * G, 50.8 + 40 * G, 50.8 + 59 * G]    # four rows
PLACE = {"link": (0, 0), "source": (0, 1), "trunk_a": (1, 0), "trunk_b": (1, 1), "ports_a": (2, 0), "ports_b": (2, 1),
         "controller": (0, 2), "chain": (1, 2), "sense": (2, 2), "power": (0, 3), "leds": (1, 3), "trigger": (2, 3), "loose": None}


def across(root, col, row, up_words, down_words, both=False):
    """An arrow from a column's box to the next one's, with a line of words over it and one under it."""
    x0, x1, y = X[col] + W_ + G, X[col + 1] - G, Y[row] + H_ / 2
    sch.arrow(x0, y, x1)
    if both:
        sch.arrow(x1, y, x0)
    for k, w in enumerate(up_words):
        root.text((x0 + x1) / 2, y - 2.54 - 2.54 * (len(up_words) - 1 - k), w, justify="bottom")
    for k, w in enumerate(down_words):
        root.text((x0 + x1) / 2, y + 3.81 + 2.54 * k, w, justify="bottom")


def draw(root, c, sheets, pages):
    """The root's boxes, one for each sheet; returns what is wrong with the drawing."""
    sch.begin(root, c, "root")
    title(20.32, 20.32, "BenchRF: 4 instrument ports to 8 board ports, 10 MHz to 6 GHz, 50 ohm")
    text(20.32, 27.94, "The sheets stand in the order a signal takes, from the instruments on the left to the boards on the right. The same global "
         "label on two sheets is one net.", size=1.5)
    out = []
    for name, sh in sheets.items():
        at = PLACE.get(name)
        if at:
            x, y = X[at[0]], Y[at[1]]
        else:
            x, y = X[2], Y[0] - 12 * G                    # the sheet of parts without a place: over the rest, to be seen
        root.sheet(x, y, W_, H_, name, name + ".kicad_sch", pages[name])
        head = sh.title[0].upper() + sh.title[1:]
        lines = kisch.wrap(head, 48).split("\n")
        for k, line in enumerate(lines):
            root.text(x + G, y + 5.08 + 2.54 * k, line, size=1.5, bold=True)
        y1 = y + 5.08 + 2.54 * len(lines) + 1.27
        for k, line in enumerate(kisch.wrap(sh.says, 56).split("\n")):
            if y1 + 2.54 * k > y + H_ - 0.5:
                out.append("root: the words in the box %s run out of it" % name)
            root.text(x + G, y1 + 2.54 * k, line)
    across(root, 0, 0, ["attenuator", "link"], ["LINK1, METER;", "LINK4 to trunk_b"], both=True)
    across(root, 0, 1, ["self-test tone"], ["SOURCE"])
    for row, pair in ((0, "12"), (1, "34")):
        nets = sorted(n for n in c.nets if re.fullmatch("[TX][%s]_P\\d" % pair, n))
        across(root, 1, row, ["RF, both ways,", "to all eight ports"], ["%d lines:" % len(nets), "%s to %s" % (nets[0], nets[-1])], both=True)
    across(root, 0, 2, ["clock, data, latch"], ["SR_DAT, SR_CLK_MCU,", "SR_LATCH_MCU, SR_OE_N"])
    xm = X[1] + W_ / 2
    y0, y1 = Y[2] - 3 * G, Y[1] + H_ + 3 * G
    root.line(xm, y0, xm, y1, width=0.4)
    root.line(xm - 1.27, y1 + 1.27, xm, y1, width=0.4)
    root.line(xm + 1.27, y1 + 1.27, xm, y1, width=0.4)
    root.text(xm + 2 * G, (y0 + y1) / 2 + 1.0, "%d control lines to the %d switches" % (
        4 * sum(i.type.value == "PE42482" for i in c.parts.values()), sum(i.type.value == "PE42482" for i in c.parts.values())))
    xs = X[2] + W_ / 2
    y0, y1 = Y[1] + H_ + 3 * G, Y[2] - 3 * G
    root.line(xs, y0, xs, y1, width=0.4)
    root.line(xs - 1.27, y1 - 1.27, xs, y1, width=0.4)
    root.line(xs + 1.27, y1 - 1.27, xs, y1, width=0.4)
    root.text(xs + 2 * G, (y0 + y1) / 2 + 1.0, "each jack's DC")
    return out + ["root: " + m for m in root.overlaps()]
