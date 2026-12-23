#!/usr/bin/env python3
"""Parts that no sheet draws yet (new in gen/circuit.py): each in a place of its own with its nets' names at its pins,
so that the drawing still holds the whole circuit. When this sheet appears, give its parts a place on their own sheet."""
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
TITLE = "parts without a place on their sheets yet"
SAYS = "Parts new in the circuit, not yet drawn on their own sheets."


def end(x, y, net, top):
    if net is None:
        nc(x, y)
    elif sch.is_supply(net):
        sch.S.power(net, x, y, rot=(180 if top else 0) if net == "GND" else (0 if top else 180))
    else:
        port(x, y, net, face="up" if top else "down", size=1.0)


def draw(c):
    title(20.32, 20.32, "Parts new in the circuit, without a place on their own sheets yet")
    left = [r for r in c.parts if r not in sch.DRAWN]
    small = [r for r in left if len(c.parts[r].type.pins) == 2 and c.parts[r].type.prefix in sch.STOCK and c.parts[r].type.prefix != "J"]
    for k, r in enumerate(small):
        x, y = 30.48 + (k % 24) * 6 * G, 63.5 + (k // 24) * 18 * G
        t, b = V(r, x, y)
        for pt, top in ((t, True), (b, False)):
            num = "1" if abs(sch.PLACED[r][-1].pin("1")[1] - pt[1]) < 0.01 else "2"
            end(pt[0], pt[1], c.parts[r].net[num], top)
    y = 63.5 + ((len(small) + 23) // 24) * 18 * G + 10 * G
    x = 60.96
    for r in left:
        if r in small:
            continue
        if x > 370.0:                                     # the next row
            x, y = 60.96, y + 28 * G
        if c.parts[r].type.prefix == "TP":
            tp(r, x, y)
            end(x, y, c.parts[r].net["1"], False)
        else:
            finish(chip(r, x, y), size=1.0)
        x += 40 * G
