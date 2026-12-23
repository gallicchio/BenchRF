#!/usr/bin/env python3
"""The self-test source: an oscillator, a synthesizer and its loop filter, a resistive splitter to instrument 4's mode
switch and to a detector, which so hears what comes back as well."""
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import padded_detector

G = 2.54
PAPER = "A3"
TITLE = "the self-test source and its detector"
SAYS = "A synthesizer, 23.5 MHz to 6 GHz, through a splitter into trunk 4; a detector on the splitter's other arm."


def control(u, pin, pull=False):
    """One of the controller's lines into the synthesizer: a port, 1 k, the pin; and a 10 k to ground behind the 1 k."""
    q, net = xy(u, pin), netof(u.ref, pin)
    r = next(p for p in on_net(net) if far_net(p, net) != "GND")
    e = ser(r, q[0], q[1], dx=-1, lead=9 * G, text="inline")
    W(e, (e[0] - G, e[1]))
    out = pin in ("LD", "MUX")
    port(e[0] - G, e[1], far_net(r, net), face="left", shape="output" if out else "input", size=1.0)
    tag(q[0] - 8 * G, q[1], net, size=0.8)
    if pull:
        down(one(net, "GND", "R"), q[0] - 2 * G, q[1], text="left")


def draw(c):
    title(20.32, 20.32, "The self-test source: with nothing connected, it sends a tone through any route and hears what comes back")
    x, y = 116.84, 81.28
    u = chip("U65", x, y, pin="REF_IN")
    rail = netof("U65", "VCC_PLL")
    caps = [r for r in caps_of("U65") if r != "C664"]
    decouple(u, ["VCC_CP", "VCC_PLL", "VCC_DIG", "VCC_SD", "VCC_VCO", "VCC_RF"], caps, side=+1, rise=5 * G, first=6 * G)
    grounds(u, [p.num for p in sch.M.parts["U65"].type.pins if sch.side_on_page(u, p.num) == "bottom"])
    # the reference
    ref = netof("U65", "REF_IN")
    cc = on_net(ref)[0]
    e = ser(cc, x, y, dx=-1, lead=4 * G)
    tag(x - 3 * G, y, ref, size=0.8)
    xo_r = far_net(cc, ref)
    rr = next(r for r in on_net(xo_r) if r != cc)
    e2 = ser(rr, e[0], e[1], dx=-1, lead=3 * G, text="inline")
    tag(e[0] - 2.5 * G, y, xo_r, size=0.8)
    osc = chip("Y2", e2[0] - 4 * G, y, pin="OUT")
    W(e2, xy(osc, "OUT"))
    tag(e2[0] - 3 * G, y, netof("Y2", "OUT"), size=0.8)
    decouple(osc, ["VDD", "OE"], ["C664"], side=-1)
    finish(osc)
    about(osc, "SiT1602, 25 MHz oscillator, on the synthesizer's switched supply: the reference, 10 MHz to 210 MHz allowed, AC "
               "coupled (MAX2871 data sheet).", cols=32, dy=G, dx=-9 * G)
    # the controller's lines
    for pin in ("LD", "MUX", "CLK", "DATA", "LE"):
        control(u, pin)
    control(u, "CE", pull=True)
    control(u, "RFOUT_EN", pull=True)
    q = xy(u, "RSET")
    W(q, (q[0] - 2 * G, q[1]))
    down(one(netof("U65", "RSET"), "GND", "R"), q[0] - 2 * G, q[1], text="left")
    tag(q[0] - 1.5 * G, q[1], netof("U65", "RSET"), size=0.8)
    # the loop filter
    cp, tune = netof("U65", "CP_OUT"), netof("U65", "TUNE")
    a, t = xy(u, "CP_OUT"), xy(u, "TUNE")
    xn = a[0] - 6 * G
    W(a, (xn, a[1]))
    tp_, bt = V(one(cp, tune, "R"), xn, a[1] + 3.81 + G, text="left")
    W((xn, a[1]), tp_)
    W(bt, (xn, t[1]), t)
    down(one(tune, "GND", "C"), xn + 3 * G, t[1], text="right")
    tag(xn + 3.5 * G, t[1], tune, size=0.8)
    x1 = xn - 6 * G
    W((xn, a[1]), (x1, a[1]))
    down(one(cp, "GND", "C"), x1, a[1], text="left")
    x2 = x1 - 7 * G
    W((x1, a[1]), (x2, a[1]))
    lf = next(far_net(r, cp) for r in on_net(cp) if sch.M.parts[r].type.prefix == "R" and far_net(r, cp) != tune)
    b = down(one(cp, lf, "R"), x2, a[1], text="left", end=False)
    down(one(lf, "GND", "C"), b[0], b[1], text="left")
    side_tag(b[0], b[1], lf)
    tag(x1 + 2 * G, a[1], cp, size=0.8)
    note(x2 - 12 * G, t[1] + 8 * G, "The loop filter, third order: 70 to 120 kHz wide at a 25 MHz detector, with 49 degrees or more of phase margin "
         "(gen/circuit.py).", cols=46)
    # the outputs: 50 ohm to the supply at each, a capacitor, then the splitter on one and a load on the other
    q, net = xy(u, "RFOUTA_P"), netof("U65", "RFOUTA_P")
    n = (q[0] + 4 * G, q[1])
    W(q, n)
    up(one(net, rail, "R"), *n)
    tag(q[0] + G, q[1], net, up=False, size=0.8)
    cap = next(r for r in on_net(net) if sch.M.parts[r].type.prefix == "C")
    sa = far_net(cap, net)
    e = ser(cap, n[0], n[1], lead=4 * G)
    r1 = next(r for r in on_net(sa) if r != cap)
    star = far_net(r1, sa)
    k = ser(r1, e[0], e[1], lead=4 * G, text="inline")
    tag(e[0] + G, e[1], sa, size=0.8)
    st = (k[0] + 4 * G, k[1])
    W(k, st)
    tag(k[0] + G, k[1], star, size=0.8)
    o = ser(one(star, "SOURCE", "R"), st[0], st[1], lead=2 * G, text="inline")
    W(o, (o[0] + 24 * G, o[1]))
    port(o[0] + 24 * G, o[1], "SOURCE", face="right", shape="output")
    word(o[0] + 24 * G, o[1] - 1.5 * G, "to M4, trunk 4")
    arm = next(r for r in on_net(star) if r not in (r1, one(star, "SOURCE", "R")))
    refl = far_net(arm, star)
    b = down(arm, st[0], st[1], drop=2 * G, end=False)
    yd = b[1] + 9 * G
    W(b, (b[0], yd), (b[0] + 4 * G, yd))
    tag(b[0] + G, yd, refl, up=False, size=0.8)
    d = padded_detector("U64", b[0] + 4 * G, yd)
    about(d, "AD8317 with its pad, as on the link's sheet, on the splitter's third arm: it hears the source and what trunk 4 sends "
             "back, one voltage for both. A short, an open and a load at the far end of a route read differently: a scalar "
             "reflectometer.", cols=56, dy=2 * G)
    q, net = xy(u, "RFOUTA_N"), netof("U65", "RFOUTA_N")
    n = (q[0] + 4 * G, q[1])
    W(q, n)
    up(one(net, rail, "R"), *n)
    tag(q[0] + G, q[1], net, up=False, size=0.8)
    cap = next(r for r in on_net(net) if sch.M.parts[r].type.prefix == "C")
    sb = far_net(cap, net)
    e = ser(cap, n[0], n[1], lead=4 * G)
    W(e, (e[0] + 4 * G, e[1]))
    tag(e[0] + G, e[1], sb, size=0.8)
    down(one(sb, "GND", "R"), e[0] + 4 * G, e[1])
    q1, q2 = xy(u, "RFOUTB_P"), xy(u, "RFOUTB_N")
    bar([q1, q2], q1[0] + G)
    W((q1[0] + G, q1[1]), (q1[0] + 2 * G, q1[1]))
    flag(rail, q1[0] + 2 * G, q1[1], rot=90)
    for pin in ("NOISE_FILT", "BIAS_FILT", "REG"):
        q, net = xy(u, pin), netof("U65", pin)
        e = ser(one(net, "GND", "C"), q[0], q[1], lead=3 * G, text="inline")
        gnd(e[0], e[1], rot=90)
        tag(q[0] + 0.5 * G, q[1], net, up=False, size=0.8)
    finish(u)
    about(u, "MAX2871, frequency synthesizer with its own oscillator, 23.5 MHz to 6 GHz.\n"
             "- Its supply, 3V3_S, is off unless a self-test runs: nothing on the board then makes a tone. The 1 k in each line to the "
             "controller limits what a high line can push into the unpowered chip.\n"
             "- The outputs are open collectors: 50 ohm to the supply at each, which is flat from the bottom of the band to the top. The "
             "one not used ends in 50 ohm like the other; output B, off, goes to the supply (data sheet, RFOUTA and "
             "RFOUTB).\n"
             "- 16.5 ohm in each arm of the splitter keeps each of its three lines at 50 ohm and costs 6 dB.", cols=66, dy=2 * G)
