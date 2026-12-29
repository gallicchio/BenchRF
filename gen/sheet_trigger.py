#!/usr/bin/env python3
"""The trigger's two jacks and the buffer between them and the controller: in above, out below, both left to right; under
them why each is made as it is."""
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = (337.82, 187.96)
TITLE = "the trigger input and output"
SAYS = "Trigger in and out, 3.3 V logic through a Schmitt buffer."


def draw(c):
    title(15.24, 18.415, "The trigger", sub="In: a pulse steps a running list to its next route. Out: a pulse of 10 us when that step's switches have settled")
    N, Y = sch.NOTE, sch.WHY
    y0, xe, ye = 38.1, PAPER[0] - 12.7, PAPER[1] - 12.7
    hc = 71.12
    section(12.7, y0, xe - 12.7, hc, "IN AND OUT", "J41 -> U5 -> controller; controller -> U5 -> J42")
    x, y = 144.78, y0 + 13 * G
    u = chip("U5", x, y, pin="1A")
    decouple(u, ["VCC"], ["C905"], side=+1, rise=4 * G)
    # in
    q = xy(u, "1A")
    nb = netof("U5", "1A")
    r = on_net(nb)[0]
    e = ser(r, q[0], q[1], dx=-1, lead=7 * G, text="inline")
    tag(q[0] - 2.5 * G, q[1], nb, size=0.8)
    down(one(nb, "GND", "C"), q[0] - 5 * G, q[1], text="left")
    nj = far_net(r, nb)
    xj = e[0] - 15 * G
    p = sch.jack("J41", xj, y, face="right")
    W(e, p)
    tag(e[0] - 3 * G, y, nj, size=0.8)
    down(one(nj, "GND", "R"), e[0] - 4 * G, y, text="right")
    down(one(nj, "GND", "D"), e[0] - 9 * G, y, text="left")
    word(xj - 3 * G, y, "IN", side=-1, size=3.0, bold=True)
    sig(xj - 2 * G, y - 6 * G, "TRIG_J: 0 to 5 V, logic", at=(xj + 5 * G, y), cols=24)
    sig(q[0] - 9 * G, y - 6 * G, "4.9 V at the most, with fast 5 V logic through 1 m of cable (simulated)", at=(q[0] - 4 * G, y), cols=30)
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
    p = sch.jack("J42", e[0] + 15 * G, b[1], face="left")
    W(e, p)
    tag(e[0] + 1.5 * G, e[1], no, size=0.8)
    down(one(no, "GND", "D"), e[0] + 6 * G, e[1], text="left")
    word(p[0] + 3 * G, p[1], "OUT", size=3.0, bold=True)
    sig(e[0] + 8 * G, e[1] - 6 * G, "TRIG_O: 3.3 V into a high impedance, about 1.4 V into 50 ohm (simulated)", at=(e[0] + 9 * G, e[1]), cols=30)
    finish(u)
    # why
    yw = y0 + hc + G
    xm = 116.84
    xr = PAPER[0] - 128.0
    reasons(12.7, yw, xm - G - 12.7, ye - yw, "THE WAY IN", [
        (N, "SN74LVC2G17, two Schmitt-trigger buffers on 3.3 V."),
        (Y, "WHY A SCHMITT BUFFER?\nIts inputs stand 5.5 V whatever its supply (data sheet, recommended operating conditions), so 3.3 V and 5 V logic both do; a slow or noisy edge "
            "counts once."),
        (Y, "WHY 1 k AND 22 pF?\n5 V edges ring in a cable: 7.0 V at U5 without the 22 pF, and it takes 6.5 (simulated). The 1 k limits what a larger pulse can push in. "
            "Together they delay an edge by 22 ns."),
        (N, "10 k holds it low with nothing connected; D41 takes a spark from the jack."),
    ])
    reasons(xm, yw, xr - xm, ye - yw, "THE WAY OUT", [
        (Y, "WHY %s IN SERIES?\nWith the buffer's own 20 ohm or so it comes near a 50 ohm cable: most of an edge that comes back from an open far end stops here." % val(r).replace(" ohm", " OHM")),
        (Y, "WHY 10 k AT ITS INPUT?\nIn reset nothing holds this line but the controller's weak pull-down. 10 k keeps the output low, so that starting up triggers nothing."),
        (sch.WARN, "TRIG OUT IS AN OUTPUT: 5 V or another output on it can destroy its driver (5 V: 71 mA, 50 allowed; simulated). A short is close to the limit (47 mA, computed)."),
    ])
