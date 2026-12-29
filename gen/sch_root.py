#!/usr/bin/env python3
"""The root sheet: the board's block diagram, and the way to every other sheet. The boxes are the sheets, and in them stands
what is on each: the switches, the jacks, the standards. Which switch reaches which is asked of the plan (gen/rfplan.py), so
that the picture is the board's. Global labels join the sheets: the lines here are drawings, not wires."""
import board_info as BI
import rfplan as RP
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = (502.92, 297.18)
COLOR = {1: (190, 40, 40), 2: (20, 130, 70), 3: (20, 95, 190), 4: (205, 110, 0)}      # the instruments', as their LEDs
DARK = (110, 20, 20)
CHIP = (255, 255, 194)
X_SIDE, W_SIDE = 20.32, 60.96                             # the link and the source
X_INST, W_INST = 101.6, 101.6                             # the instruments' sheets
X_PORT, W_PORT = 271.78, 127.0                            # the board ports'
TOP = 45.72
H_PORT, H_ONE, H_TWO, GAP = 35.56, 40.64, 66.04, 8.89
PORT_Y = {j: TOP + ((j - 1) // 2) * (H_PORT + 7.62) + (13.97 if j % 2 else 27.94) for j in range(1, 9)}
INST = {"instrument_1": TOP, "instruments_2_3": TOP + H_ONE + GAP, "instrument_4": TOP + H_ONE + H_TWO + 2 * GAP}
T_Y = {1: INST["instrument_1"] + 13.97, 2: INST["instruments_2_3"] + 13.97, 3: INST["instruments_2_3"] + 43.18, 4: INST["instrument_4"] + 13.97}
XT = X_INST + 60.96                                       # the T and X switches' left side
XB = 12.7                                                 # a switch's width
BELOW = [["controller", "chain", "sense"], ["power", "leds", "trigger"]]


def switch(root, name, x, y, h=8.89, color=DARK):
    """A switch: its box's left side at x, its middle at y."""
    root.shape([(x, y - h / 2), (x + XB, y - h / 2), (x + XB, y + h / 2), (x, y + h / 2)], width=0.35, color=color, fill=CHIP)
    root.text(x + XB / 2, y, name, size=2.2, bold=True, justify="center", color=color)


def jack(root, name, x, y, side, size=2.5, color=DARK):
    root.circle(x, y, R, width=0.35, color=color, fill=(255, 255, 255))
    root.circle(x, y, 0.3, width=0.6, color=color)          # solid by its stroke: KiCad paints fills in an order of its own, strokes after them
    root.text(x + side * 3.2, y, name, size=size, bold=True, justify="left" if side > 0 else "right", color=color)


R = 1.6                                                   # a jack's ring
HT, HX = 8.89, 11.43                                      # the heights of a switch and of an extras switch


def path(root, pts, color, width=0.35):
    for a, b in zip(pts, pts[1:]):
        root.line(*a, *b, width=width, color=color)


def fan(root, i, sw, x, y):
    """The lines from instrument i's switch `sw`, whose way out of its sheet is at (x, y), to the board ports it reaches."""
    for what in RP.THROWS[sw].values():
        if what[0] == "P":
            j = int(what[1])
            path(root, [(x, y), (X_PORT, PORT_Y[j] + (i - 2.5) * 1.6), (X_PORT + 7.62, PORT_Y[j] + (i - 2.5) * 1.6)], COLOR[i], 0.25)


def instrument(root, i):
    c, y, xr = COLOR[i], T_Y[i], X_INST + W_INST
    t, x, m = "T%d" % i, "X%d" % i, "M%d" % i
    yx = y + (16.51 if m in RP.THROWS else 13.97)
    xj = X_INST + 19.05
    if m in RP.THROWS:
        xm = X_INST + 33.02
        aux = "AUX1" if i == 1 else "AUX2"
        path(root, [(xj + R, y), (xm, y)], c)
        path(root, [(xm + XB, y), (XT, y)], c)
        path(root, [(xj + R, y + 6.35), (xm, y + 6.35)], c)
        path(root, [(X_SIDE + W_SIDE if i == 1 else X_SIDE + W_SIDE + 10.16, y + 12.7), (xm, y + 12.7)], c)
        path(root, [(X_SIDE + W_SIDE, y + 19.05), (xm, y + 19.05)], c)
        switch(root, m, xm, y + 9.525, h=26.67, color=c)
        jack(root, aux, xj, y + 6.35, -1, size=2.0, color=c)
        for k, words in enumerate(("link", "meter" if i == 1 else "source")):
            root.text(X_INST + 2.54, y + 12.7 + 6.35 * k - 0.6, words, size=1.5, color=c)
    else:
        path(root, [(xj + R, y), (XT, y)], c)
    jack(root, "I%d" % i, xj, y, -1, size=3.0, color=c)
    path(root, [(XT + XB / 2, y + HT / 2), (XT + XB / 2, yx - HX / 2)], c)
    path(root, [(XT + XB, y), (xr, y)], c)
    path(root, [(XT + XB, yx - 3.175), (xr, yx - 3.175)], c)
    for k, ab in enumerate("AB"):
        yk = yx + 3.175 * k * 1.3 + 0.4
        path(root, [(XT + XB, yk), (XT + XB + 7.6, yk)], c)
        jack(root, "E%d%s" % (i, ab), XT + XB + 9.2, yk, 1, size=1.8, color=c)
    switch(root, t, XT, y, color=c)
    switch(root, x, XT, yx, h=HX, color=c)
    fan(root, i, t, xr, y)
    fan(root, i, x, xr, yx - 3.175)


NAMES = {"SHORT": "short", "OPEN": "open", "LOAD": "50", "R100": "100", "R25": "25"}


def standards(sw):
    got = [NAMES[k] for k in ("SHORT", "OPEN", "LOAD", "R100", "R25") if k in RP.THROWS[sw].values()]
    return ", ".join(got) + " ohm"


def board_port(root, j):
    y, xp, xe, xj = PORT_Y[j], X_PORT + 7.62, X_PORT + 53.34, X_PORT + 105.41
    for a, b in ((xp + XB, xe), (xe + XB, xj - R)):
        path(root, [(a, y), (b, y)], DARK, 0.45)
    if j % 2:                                              # the line that joins two neighbours, for a two-port calibration
        path(root, [(xe + XB / 2, y + HT / 2), (xe + XB / 2, PORT_Y[j + 1] - HT / 2)], DARK)
        root.text(xe + XB / 2 + 1.0, (y + PORT_Y[j + 1]) / 2 + 0.75, "thru", size=1.5, color=DARK)
    switch(root, "P%d" % j, xp, y)
    switch(root, "E%d" % j, xe, y)
    jack(root, "B%d" % j, xj, y, 1, size=3.4)
    root.text(xp + XB + 1.9, y + 3.2, standards("P%d" % j), size=1.5)
    root.text(xe + XB + 1.9, y + 3.2, standards("E%d" % j), size=1.5)


def head(root, x, y, words, size=2.0):
    root.text(x + G, y + 5.08, words, size=size, bold=True)


def box(root, name, x, y, w, h, words, pages, says=None, cols=0):
    """A sheet's box with its heading, and in it, if asked, what the sheet says of itself; returns what does not fit."""
    root.sheet(x, y, w, h, name, name + ".kicad_sch", pages[name])
    head(root, x, y, words)
    lines = kisch.wrap(says, cols).split("\n") if says else []
    for k, line in enumerate(lines):
        root.text(x + G, y + 9.2 + 2.6 * k, line, size=1.5)
    return ["root: the words in the box %s run out of it" % name] if lines and 9.2 + 2.6 * (len(lines) - 1) > h - 0.8 else []


def draw(root, c, sheets, pages):
    """The root's boxes, one for each sheet; returns what is wrong with the drawing."""
    sch.begin(root, c, "root")
    n = sum(i.type.value == "PE42482" for i in c.parts.values())
    title(15.24, 18.415, "BenchRF", sub="4 instruments to 8 board ports, 10 MHz to 6 GHz: every box is a sheet")
    N, Y = sch.NOTE, sch.WHY
    stack(162.56, 15.24, 241.3, [
        (N, "%d switches, one to eight each: M mode, T trunk, X extras, P port, E end. Each instrument has a line of its own to every board port, here in the colour of its LED." % n),
        (N, "What P and E can end a line in is written beside them (X and M: on their sheets). P's standards face the board under test, E's face the instrument."),
    ], gap=1.27)
    xw = X_PORT + W_PORT + 10.16
    reasons(xw, 38.1, PAPER[0] - 12.7 - xw, PORT_Y[8] + 7.62 - 38.1, "WHY IT IS BUILT THIS WAY", [
        (Y, "WHY A LINE FROM EVERY INSTRUMENT TO EVERY PORT?\nFour routes can stand at once, to any four ports, and none has to give way to another."),
        (Y, "WHY ARE THE STANDARDS IN HERE?\nShort, open and 50 ohm stand at the far end of every route: what lies before them can be checked, and corrected for, with every "
            "cable left where it is, once the whole has been calibrated."),
        (Y, "WHY ON BOTH P AND E?\nA standard on a switch is seen only from that switch's common side. P's common side is towards the board under test, E's towards the "
            "instruments: each side sees standards of its own."),
        (Y, "WHY IS A LINE BETWEEN TWO NEIGHBOURS THERE?\nThe thru joins the two routes at their far ends, not the two jacks: a two-port calibration is refreshed with no cable moved."),
        (Y, "WHY SAFE WITH NO FIRMWARE?\nResistors at every switch hold it at \"all off\": every board port ends in 50 ohm from the moment there is power."),
        (Y, "WHY PLAIN FR-4?\nIt was chosen for this first revision. At 6 GHz its lines take 1.6 to 3.4 dB of a route's 6.3 to 10.1 (computed); the switches take most of the rest."),
        (sch.WARN, "RF JACKS: %s, %s AT MOST. Connect DC first, then switch it on. A port that is off ends in its switch's own 50 ohm, and that is what sets the limit." % (
            BI.RF_LIMIT, BI.DC_LIMIT)),
        (sch.WARN, "THIS BOARD'S POWER COMES ON FIRST AND GOES OFF LAST: without it the switches are neither on nor ended."),
    ])
    out = []
    # the four instruments, and what their mode switches reach
    out += box(root, "instrument_1", X_INST, INST["instrument_1"], W_INST, H_ONE, "Instrument 1", pages)
    out += box(root, "instruments_2_3", X_INST, INST["instruments_2_3"], W_INST, H_TWO, "Instruments 2 and 3", pages)
    out += box(root, "instrument_4", X_INST, INST["instrument_4"], W_INST, H_ONE, "Instrument 4", pages)
    y1, y4 = T_Y[1] + 12.7, T_Y[4] + 12.7
    out += box(root, "link", X_SIDE, y1 - 12.7, W_SIDE, 43.18, "Link and power meter", pages,
               "Two step attenuators in series, 0 to 63.5 dB, between M1 and M4: any two board ports joined through a known loss. A log detector for M1's "
               "line.", 36)
    out += box(root, "source", X_SIDE, y4 - 17.78, W_SIDE, 30.48, "Self-test source", pages, "A synthesizer, 23.5 MHz to 6 GHz, and a detector that hears "
               "what comes back.", 36)
    xl = X_SIDE + W_SIDE
    path(root, [(xl, y1 + 20.32), (xl + 10.16, y1 + 20.32), (xl + 10.16, y4)], COLOR[4])
    # the board ports
    for j in (1, 3, 5, 7):
        out += box(root, "ports_%d_%d" % (j, j + 1), X_PORT, PORT_Y[j] - 13.97, W_PORT, H_PORT, "Board ports %d and %d" % (j, j + 1), pages)
    for i in (1, 2, 3, 4):
        instrument(root, i)
    for j in range(1, 9):
        board_port(root, j)
    # what sets and feeds them
    w, h, x0, y0 = 86.36, 17.78, 20.32, 223.52
    for r, names in enumerate(BELOW):
        for k, name in enumerate(names):
            sh = sheets[name]
            out += box(root, name, x0 + k * (w + 5.08), y0 + r * (h + 10.16), w, h, sh.title[0].upper() + sh.title[1:], pages, sh.says, 50)
    if "loose" in sheets:                                 # the sheet of parts without a place: over the rest, to be seen
        out += box(root, "loose", X_PORT, 2 * G, 60.96, 5 * G, "Parts without a place", pages)
    return out + ["root: " + m for m in root.overlaps()]
