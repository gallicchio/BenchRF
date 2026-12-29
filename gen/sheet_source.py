#!/usr/bin/env python3
"""The self-test source: an oscillator, a synthesizer and its loop filter, a resistive splitter to instrument 4's mode
switch and to a detector, which so hears what comes back as well."""
import sch
from sch import *      # noqa: F401,F403
from sch_blocks import padded_detector

G = 2.54
PAPER = (449.58, 276.86)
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
    title(15.24, 18.415, "The self-test source", sub="With nothing plugged in, it sends a tone through any route and hears what comes back; by command it is a signal source for a board port")
    y0, y1 = 38.1, 215.9                                  # the frames' top, and the bottom of the tall ones
    xs, xr, xe = 101.6, 269.24, PAPER[0] - 12.7           # the synthesizer's frame, the splitter's, the page's end
    x, y = 149.86, y0 + 18 * G
    section(12.7, y0, xs - G - 12.7, 71.12, "REFERENCE", "25 MHz -> 33 ohm -> 100 nF")
    section(12.7, y0 + 71.12 + G, xs - G - 12.7, y1 - y0 - 71.12 - G, "LOOP FILTER", "pump -> filter -> TUNE")
    section(xs, y0, xr - G - xs, y1 - y0, "SYNTHESIZER", "25 MHz times N, divided by 1 to 128: 23.5 MHz to 6 GHz; off unless used")
    section(xr, y0, xe - xr, y1 - y0, "SPLITTER AND REFLECTION DETECTOR", "a quarter to trunk 4, a quarter to the detector")
    u = chip("U65", x, y, pin="REF_IN")
    rail = netof("U65", "VCC_PLL")
    caps = [r for r in caps_of("U65") if r != "C664"]
    decouple(u, ["VCC_CP", "VCC_PLL", "VCC_DIG", "VCC_SD", "VCC_VCO", "VCC_RF"], caps, side=+1, rise=5 * G, first=4 * G)
    grounds(u, [p.num for p in sch.M.parts["U65"].type.pins if sch.side_on_page(u, p.num) == "bottom"])
    # the reference
    ref = netof("U65", "REF_IN")
    cc = on_net(ref)[0]
    x9 = xs - 3 * G
    W((x, y), (x9, y))
    e = ser(cc, x9, y, dx=-1, lead=0)
    tag(x - 3 * G, y, ref, size=0.8)
    xo_r = far_net(cc, ref)
    rr = next(r for r in on_net(xo_r) if r != cc)
    e2 = ser(rr, e[0], e[1], dx=-1, lead=3 * G, text="inline")
    tag(e[0] - 2.5 * G, y, xo_r, size=0.8)
    osc = chip("Y2", e2[0] - 3 * G, y, pin="OUT")
    W(e2, xy(osc, "OUT"))
    tag(e2[0] - 2.5 * G, y, netof("Y2", "OUT"), up=False, size=0.8)
    decouple(osc, ["VDD", "OE"], ["C664"], side=-1)
    finish(osc)
    note(xy(osc, "OUT")[0] + 2 * G, y + 3 * G, "SiT1602, 25 MHz, on the synthesizer's supply. The MAX2871 takes 10 to 210 MHz, 0.7 V peak to peak or more.", cols=24)
    # the controller's lines
    for pin in ("LD", "MUX", "CLK", "DATA", "LE"):
        control(u, pin)
    control(u, "CE", pull=True)
    control(u, "RFOUT_EN", pull=True)
    q = xy(u, "RSET")
    e = ser(one(netof("U65", "RSET"), "GND", "R"), q[0], q[1], dx=-1, lead=4 * G, text="inline")
    gnd(e[0], e[1], rot=270)
    tag(q[0] - 2 * G, q[1], netof("U65", "RSET"), size=0.8)
    # the loop filter
    cp, tune = netof("U65", "CP_OUT"), netof("U65", "TUNE")
    a, t = xy(u, "CP_OUT"), xy(u, "TUNE")
    xn = 76.2
    W(a, (xn, a[1]))
    tp_, bt = V(one(cp, tune, "R"), xn, a[1] + 3.81 + G, text="left")
    W((xn, a[1]), tp_)
    W(bt, (xn, t[1]), t)
    down(one(tune, "GND", "C"), xn + 3 * G, t[1], text="right")
    tag(xn + 12 * G, t[1], tune, size=0.8)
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
    wl = xs - G - 12.7 - 2 * G
    stack(12.7 + G, y0 + 71.12 + G + 14.5, wl, [
        (sch.NOTE, "Third order: 70 to 120 kHz wide with a 25 MHz detector, about 50 degrees of phase margin; never under 41 with all tolerances (simulated)."),
        (sch.WHY, "WHY THE LAST RESISTOR AT THE TUNE PIN?\nOn the board R655 and C663 stand there. TUNE is the sensitive node and stays short; the pump's line may "
         "be long, for the filter's large capacitor is on it.")], gap=1.27)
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
    W(e, (xr + G, e[1]))
    k = ser(r1, xr + G, e[1], lead=0, text="inline")
    tag(e[0] + G, e[1], sa, size=0.8)
    st = (k[0] + 4 * G, k[1])
    W(k, st)
    tag(k[0] + G, k[1], star, size=0.8)
    o = ser(one(star, "SOURCE", "R"), st[0], st[1], lead=2 * G, text="inline")
    W(o, (o[0] + 14 * G, o[1]))
    port(o[0] + 14 * G, o[1], "SOURCE", face="right", shape="output")
    word(o[0] + 14 * G, o[1] - 1.5 * G, "to M4, trunk 4")
    sig(o[0] + 3 * G, o[1] - 6 * G, "-14 to -5 dBm at the switches: the chip's -4 to +5 dBm less about 10 dB (estimated, 9 to 12)", at=(o[0] + 8 * G, o[1]), cols=46)
    arm = next(r for r in on_net(star) if r not in (r1, one(star, "SOURCE", "R")))
    refl = far_net(arm, star)
    b = down(arm, st[0], st[1], drop=2 * G, end=False)
    yd = b[1] + 9 * G
    W(b, (b[0], yd), (b[0] + 4 * G, yd))
    tag(b[0] + G, yd, refl, up=False, size=0.8)
    d = padded_detector("U64", b[0] + 4 * G, yd)
    ws = xe - xr - 2 * G
    stack(xr + G, y + 35 * G, ws, [
        (sch.NOTE, "AD8317 behind the same pad as the power meter's (sheet 'link'). It hears the source, and what trunk 4 sends back, in one voltage."),
        (sch.WHY, "WHY A SPLITTER OF THREE RESISTORS, AND NO COUPLER?\nThree times 16.5 ohm keep every arm at 50 ohm from 23.5 MHz to 6 GHz, for 6 dB. The detector then hears "
         "both waves at once: against frequency the sum ripples, and the ripple tells how far away the reflection is, how large and of which sign. "
         "So a short, an open and 50 ohm at the end of a route are told apart."),
        (sch.WARN, "A BOARD THAT SENDS INTO THIS PORT CAN DESTROY U65: keep under +5 dBm. The firmware listens with the power meter before it connects the source, "
         "and refuses more; what begins to transmit later it does not notice."),
    ], gap=1.27)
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
    note(q[0] + 2 * G, q[1] + 4 * G, "MAX2871, frequency synthesizer with its own oscillators, 23.5 MHz to 6 GHz.\n"
         "- Output A sends its positive half to the splitter; output B is off and goes to the supply (data sheet, RFOUTA and RFOUTB).\n"
         "- RSET's 5.1 k sets the pump's current; the three 1 uF are what the data sheet asks for at NOISE_FILT, BIAS_FILT and REG.", cols=44)
    # the reasons, side by side under the frames
    yb = y1 + G
    wb, h = PAPER[0] - 12.7 - 113.0 - 12.7, PAPER[1] - 12.7 - yb
    y = section(12.7, yb, wb, h, "WHY IT IS DONE THIS WAY", "")
    wc = (snap(wb) - 4 * G) / 3
    for k, boxes in enumerate((
            [(sch.WHY, "WHY A SOURCE ON THE BOARD?\nA new board tests itself with nothing plugged in: the source reaches 180 of the 208 throws, and a "
              "standard that is open or shorted shows, as do most switches that do not move. It cannot reach the attenuators, for the link takes the switches the source and the meter are on."),
             (sch.WHY, "WHY A SUPPLY OF ITS OWN?\n3V3_S (sheet 'power') is off unless the source is used. So the synthesizer and its 25 MHz are silent while an analyzer measures. The controller's 12 MHz and USB are not: to be measured.")],
            [(sch.WHY, "WHY 1 k IN EVERY LINE TO THE CONTROLLER?\nThe chip's pins may not stand above its supply, and that is off most of the time. If the firmware ever "
              "left a line high, 1 k lets 3 mA into the pin and no more."),
             (sch.WHY, "WHY 10 k AT CE AND RFOUT_EN?\nThey hold the chip and its output off when its supply comes up and nobody has spoken to it yet.")],
            [(sch.WHY, "WHY 50 OHM TO THE SUPPLY, NOT COILS?\nThe outputs are open collectors. A coil gives more power in one band; 50 ohm gives the same match from 23.5 MHz "
              "to 6 GHz, and power is not short here."),
             (sch.WHY, "WHY A LOAD ON THE HALF THAT IS NOT USED?\nThe two halves of a differential stage want the same load: the unused one ends in 50 ohm like the other.")])):
        stack(12.7 + G + k * (wc + G), y, wc, boxes, gap=1.27)
