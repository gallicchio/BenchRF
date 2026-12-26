"""The end-launch SMA's land and launch, in one place for the footprint, the copper and the field solve.

Amphenol RF 132322 (LCSC C42394535; its drawing was read on 2026-11-26 for CostasLink-FMC): an SMA jack that clamps the
board's edge, its 0.76 mm pin lying 3.81 mm onto a pad; 50 ohm, DC-18 GHz, VSWR 1.3 max; made for a 1.57 mm board
(slot 1.73 mm: JLCPCB's 1.6 mm +-10 % reaches 1.76, so the board's thickness is a note on the order).

Frame: the board's edge on the y axis at x = 0, the board at x < 0, the connector's body at x > 0. Millimetres.
"""
import stack

# The maker's recommended layout, but moved to the edge: the drawing shows all its lands some 0.42 mm further in (scaled off it; it gives no figure), its 0.30 being
# how far the ground lands stand back from the centre one's end. Ours reach 0.44 mm beyond the pin's tip where the maker's reach 0.86. The launch was solved as it is here.
PAD_W, PAD_LEN = 1.50, 4.25            # the centre pad, from the edge
GPAD_W, GPAD_LEN, GPAD_X0 = 1.50, 3.95, 0.30    # the ground pads, top and bottom, from 0.30 mm in
PITCH = 2.77                           # centre to ground pad (5.54 between the bottom pair)
PIN_D, PIN_LEN = 0.76, 3.81
FLANGE = 6.35
BODY_LEN = 9.52                        # behind the flange's face

GAP_PAD = PITCH - (PAD_W + GPAD_W) / 2  # 1.27 mm: the top pour's gap beside the centre pad (the layout's)
VOID_LAYERS = tuple(stack.INNER)       # every inner layer voided under the pad: its reference is then B.Cu's pour
VOID_W, VOID_LEN = 3.0, PAD_LEN
# In1's void begins here, not at the edge: with the plane's own 0.30 mm from the edge that leaves a strip of ground 0.25 mm wide across the mouth. The
# planes reach the flange only through the jack's legs, some 0.35 nH; the strip under the pad's end answers it. |S11| at 6 GHz 0.02 to 0.03 with it, 0.14
# to 0.15 without, 0.10 when it reaches to 0.75 mm: its width matters (solved on two meshes, sim/field/NOTES.md)
STRIP_TO = {"In1.Cu": 0.55}
TAPER = 0.25                           # pad to line: 0.6 mm was 5 dB worse at 6 GHz (sim/launch/README.md)
GND_VIAS_X = (0.9, 2.1, 3.3)           # down each ground pad, distance from the edge
# In1's ground is opened under the parts behind each jack, so that their pads, wider than the line, do not load it; In2 has a
# patch of ground there and no tracks. x from the line's middle (a DC tap is on +x), y from the board's edge.
# Solved in sim/aslaid/jack_group.py (its board_g, inst_a and aux_d), by kind of jack
GROUP = {"board": [(-0.90, 4.70, 1.05, 6.60), (-0.90, 6.60, 0.30, 7.90)],       # odd ports: the diode's ground pad is on +x
         "even": [(-0.90, 4.70, 1.05, 6.60), (-0.30, 6.60, 0.90, 7.90)],        # even ports: it is on -x (gen/place.py)
         "inst": [(-0.45, 4.90, 1.05, 6.50)], "aux": [(-0.35, 4.90, 0.35, 6.50)]}


def group(name):
    """The openings under jack `name`'s parts."""
    return GROUP["inst" if name[0] == "I" else "aux" if name[0] != "B" else "board" if int(name[1:]) % 2 else "even"]



def bleed(n):
    """Board port n's 10 k from the line to ground, as sim/field solved it: which way it points from the port's axis, and what is
    open in In1 under its first pad: (x0, y0, x1, y1) from the axis and the edge."""
    e = -1 if n % 2 else 1
    x0, x1 = sorted((e * 2.58, e * 3.60))
    return e, (x0, 10.85, x1, 11.75)


STUB = 0.3                             # the line's start beyond the taper, for the router to meet
