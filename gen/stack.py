"""The board's copper layers and the two solved lines, in one place for the copper, the router, the checks and the
field solves.

Six layers on JLCPCB's JLC06161H-7628 (jlcpcb.com/impedance, six-layer table):

    F.Cu    0.035    parts; the 50 ohm lines that run north-south; the switches' escapes
            0.2104   7628 prepreg
    In1.Cu  0.0152   ground, solid: the reference of every line on the top
            0.4      core
    In2.Cu  0.0152   control lines and supplies
            0.2028   prepreg
    In3.Cu  0.0152   control lines and supplies
            0.4      core
    In4.Cu  0.0152   ground, solid: the reference of every line on the bottom
            0.2104   7628 prepreg
    B.Cu    0.035    the 50 ohm lines that run east-west; no parts

The control layers lie between two solid grounds, so nothing digital shares a dielectric with an RF line.

The line: sim/lines/line_study.py (2D field solve with the copper's thickness and the mask; not measured).
"""
N = 6
NAME = "JLC06161H-7628"
# name, what it is, mm: JLCPCB's table for this stack-up, top down (the drawing above)
STACKUP = [("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104), ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 0.4),
           ("In2.Cu", "copper", 0.0152), ("dielectric 3", "prepreg", 0.2028), ("In3.Cu", "copper", 0.0152), ("dielectric 4", "core", 0.4),
           ("In4.Cu", "copper", 0.0152), ("dielectric 5", "prepreg", 0.2104), ("B.Cu", "copper", 0.035)]
ER = {"prepreg": 4.4, "core": 4.6}                    # JLCPCB's impedance calculator, 7628 and core; measured by nobody here
MASK = 0.01
THICKNESS = round(sum(t for _, _, t in STACKUP), 4)   # mm: 1.5544
GROUND = ["In1.Cu", "In4.Cu"]                         # solid planes
CONTROL = ["In2.Cu", "In3.Cu"]
FILLS = ["F.Cu", "In2.Cu", "In3.Cu", "B.Cu"]          # ground wherever nothing else is
INNER = ["In%d.Cu" % k for k in range(1, N - 1)]      # top down
COPPER = ["F.Cu"] + INNER + ["B.Cu"]

LINE_W, LINE_GAP = 0.32, 0.25                         # mm: 50.6 ohm on F.Cu over In1, and on B.Cu over In4
LINE_Z0 = 50.6
LINE_LOSS = {1e9: 0.0055, 3e9: 0.0143, 6e9: 0.0266}   # dB/mm, from the same solve
LINE_EEFF = 3.15                                      # sim/em_lib/stacks.py, eeff_outer: a round figure, for lengths in waves
LINE_EEFF_AT = {1e9: 3.2925, 3e9: 3.2372, 6e9: 3.2045}    # the same solve as LINE_Z0 (sim/lines/line_study.json, 0.32 mm, 0.25 gap, mask)

VIA_D, VIA_DRILL = 0.45, 0.25                         # the RF through via and the ground stitching

# ---- the grid router's view (gen/router.py): its layers by index, and what a horizontal and a vertical step cost on each
ROUTE = ["F.Cu", "In2.Cu", "B.Cu", "In3.Cu"]
POWER = 3                                             # In3 carries the 3.3 V pour of the RF side
DIR_PENALTY = {0: (1.0, 1.0), 1: (1.0, 1.15), 2: (1.15, 1.0), 3: (1.15, 1.0)}
ANY = {0: 1.5, 1: 1.0, 2: 1.6, 3: 1.7}                # control lines: In2 first, In3 where they must cross
RAILS = {0: 1.6, 1: 1.0, 2: 1.4, 3: 1.4}
