#!/usr/bin/env python3
"""The trigger's two jacks and the buffer between them and the controller: in above, out below, both left to right."""
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A4"
TITLE = "the trigger input and output"
SAYS = "Trigger in and out, 3.3 V logic through a Schmitt buffer."


def draw(c):
    title(20.32, 20.32, "The trigger: in from the bench above, out to it below")
    x, y = 124.46, 66.04
    u = chip("U5", x, y, pin="1A")
    decouple(u, ["VCC"], ["C905"], side=+1)
    # in
    q = xy(u, "1A")
    nb = netof("U5", "1A")
    r = on_net(nb)[0]
    e = ser(r, q[0], q[1], dx=-1, lead=6 * G, text="inline")
    tag(q[0] - 2 * G, q[1], nb, size=0.8)
    cap = one(nb, "GND", "C")
    b = (q[0] - 4 * G, q[1])
    W(b, (b[0], b[1] - 6 * G), (b[0] - 3 * G, b[1] - 6 * G))      # up and over: the way out's line is under it
    J(*b)
    down(cap, b[0] - 3 * G, b[1] - 6 * G, text="left")
    nj = far_net(r, nb)
    xj = e[0] - 15 * G
    p = sch.jack("J41", xj, y, face="right")
    W(e, p)
    tag(e[0] - 3 * G, y, nj, size=0.8)
    down(one(nj, "GND", "R"), e[0] - 4 * G, y, text="right")
    down(one(nj, "GND", "D"), e[0] - 9 * G, y, text="left")
    word(xj - 3 * G, y, "IN", side=-1, size=3.0, bold=True)
    o = xy(u, "1Y")
    W(o, (o[0] + 6 * G, o[1]))
    port(o[0] + 6 * G, o[1], netof("U5", "1Y"), face="right", shape="output")
    word(o[0] + 6 * G, o[1] - 1.5 * G, "to the controller")
    # out
    a = xy(u, "2A")
    na = netof("U5", "2A")
    W(a, (a[0] - 14 * G, a[1]))
    port(a[0] - 14 * G, a[1], na, face="left", shape="input")
    down(one(na, "GND", "R"), a[0] - 8 * G, a[1])
    word(a[0] - 20 * G, a[1] + 1.5 * G, "from the controller")
    b = xy(u, "2Y")
    ny = netof("U5", "2Y")
    r = on_net(ny)[0]
    e = ser(r, b[0], b[1], lead=4 * G, text="inline")
    tag(b[0] + G, b[1], ny, size=0.8)
    no = far_net(r, ny)
    p = sch.jack("J42", e[0] + 11 * G, b[1], face="left")
    W(e, p)
    tag(e[0] + 1.5 * G, e[1], no, size=0.8)
    down(one(no, "GND", "D"), e[0] + 6 * G, e[1], text="left")
    word(p[0] + 3 * G, p[1], "OUT", size=3.0, bold=True)
    finish(u)
    about(u, "SN74LVC2G17, two Schmitt-trigger buffers on 3.3 V.\n- In: takes 3.3 V or 5 V logic, its inputs stand 5.5 V whatever "
             "its supply (data sheet, recommended operating conditions); 1 k limits what a larger pulse can push into it, 22 pF takes the "
             "ringing off fast edges on a long cable, and 10 k holds it low with nothing connected.\n- Out: 3.3 V through %s, which matches a 50 ohm cable: 3.3 V into a high impedance, about 1.4 V into 50 ohm; 10 k holds it low while the "
             "controller is in reset." % val(r), cols=66, dy=2 * G)
