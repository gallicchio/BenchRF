#!/usr/bin/env python3
"""Blocks that several sheets draw, one function each, so that every copy is drawn alike: an RF switch with its supply,
its four control lines and the resistors that hold them; what stands on its throws; a jack's line with its blocking
capacitor; the DC tap; the padded detector. Parts are asked for by the switch's or the jack's name in the plan
(gen/rfplan.py) and by the nets they join, so nothing here is typed from memory."""
import math

import circuit
from model import ohms
import pins as PINS
import rfplan as RP
import sch
from sch import *      # noqa: F401,F403

G = 2.54
SAYS = {"LOAD": "LOAD, 50 ohm", "R100": "CHECK, 100 ohm", "R25": "CHECK, 25 ohm", "SHORT": "SHORT", "OPEN": "OPEN",
        "SHORT2": "short (spare)", "OPEN2": "open (spare)"}


def driver_of(name):
    """The shift register that drives a switch's control pins."""
    return next(ref for ref, a, b in PINS.CHAIN if name in (a, b))


def rf_switch(name, x, y, common):
    """The switch `name` with its common pin at (x, y), on the page's side `common`: the throws face the other way. Its
    supply capacitors over the throws' side, its grounds in one bar, and on the common's side the four control lines
    with the resistors that hold them. Returns its handle."""
    ref = circuit.REF[name]
    s = 1 if common == "left" else -1                      # the way the throws face
    u = chip(ref, x, y, pin="RFC", mirror=None if s > 0 else "y")
    decouple(u, ["VDD"], caps_of(ref), side=s, rise=4 * G)
    t = sch.M.parts[ref].type
    grounds(u, [p.num for p in t.pins if sch.side_on_page(u, p.num) == "bottom"])
    v1 = netof(ref, "V1")
    rn = next(r for r, inst in sch.M.parts.items() if inst.type.prefix == "RN" and v1 in inst.net.values())
    q = xy(u, "V1")
    a = chip(rn, q[0] - s * 5 * G, q[1], pin=sch.RN_ROWS[0], mirror="y" if s > 0 else None)
    for k, near in enumerate(sch.RN_ROWS):
        p, r = xy(u, "V%d" % (k + 1)), xy(a, near)
        W(p, r)
        tag(min(p[0], r[0]) + 0.5 * G, p[1], netof(ref, "V%d" % (k + 1)), shape="input")
        far = str(9 - int(near))
        e, net = xy(a, far), netof(rn, far)
        if net == "GND":
            gnd(e[0], e[1], rot=270 if s > 0 else 90)
        else:
            flag(net, e[0], e[1], rot=270 if s > 0 else 90)
    finish(a, size=1.0)
    finish(u, skip=[p.num for p in t.pins if p.name in RP.SW_RF], shapes={"V%d" % k: "input" for k in (1, 2, 3, 4)})
    return u


def throw_pin(u, what):
    """Where the throw with the job `what` comes out of the placed switch u: (its pin's point, its name)."""
    name = circuit.NAME_OF[u.ref]
    t = RP.throw_of(name, what)
    return xy(u, t), t


def standards(u, only=None):
    """The standards on a switch's throws, each lying on its throw's line with its name at the end: a resistor to
    ground, the pin itself grounded, or the pin left open."""
    name = circuit.NAME_OF[u.ref]
    s = -1 if u.mirror == "y" else 1
    for t, what in RP.THROWS[name].items():
        if what not in SAYS or (only and what not in only):
            continue
        q, net = xy(u, t), netof(u.ref, t)
        if net is None:
            nc(*q)
            word(q[0] + s * G, q[1], SAYS[what], side=s)
        elif net == "GND":
            W(q, (q[0] + s * 2 * G, q[1]))
            gnd(q[0] + s * 2 * G, q[1], rot=90 if s > 0 else 270)
            word(q[0] + s * 3.5 * G, q[1], SAYS[what], side=s)
        else:
            e = ser(one(net, "GND", "R"), q[0], q[1], dx=s, lead=4 * G, text="inline", shift=-s * G)
            gnd(e[0], e[1], rot=90 if s > 0 else 270)
            tag(min(q[0] + s * 0.5 * G, q[0] + s * 3 * G), q[1], net, up=False, size=0.8)
            word(e[0] + s * 1.5 * G, e[1], SAYS[what], side=s)


def dc_tap(name, x, y, s):
    """The DC tap of the jack `name`, hanging from its line at (x, y): 1.1 M down to the middle of two equal resistors
    across the ADC's own reference, and the capacitor there; its reading leaves the way s points."""
    node = "DC_" + name
    jack_net = circuit.JACK_NETS[name][0]
    b = down(one(jack_net, node, "R"), x, y, drop=2 * G, text="right" if s > 0 else "left", end=False)
    n = (b[0], b[1] + G)
    W(b, n)
    down(one(node, "GND", "R"), n[0], n[1], text="right" if s > 0 else "left")
    xc = n[0] + s * 6 * G
    W(n, (xc, n[1]))
    down(one(node, "GND", "C"), xc, n[1], text="right" if s > 0 else "left")
    W((xc, n[1]), (xc + s * 1.5 * G, n[1]))
    port(xc + s * 1.5 * G, n[1], node, face="right" if s > 0 else "left", shape="output", size=1.0)
    r = next(p for p in on_net(node) if far_net(p, node) not in ("GND", jack_net))
    e = ser(r, n[0], n[1], dx=-s, lead=2 * G, text="inline")
    port(e[0], e[1], far_net(r, node), face="left" if s > 0 else "right", shape="input", size=1.0)


def dc_range(name):
    """What a DC tap reads, from the model's values and the ADC's 2.5 V reference: (V at its pin with the jack at 0 V, mV
    a volt, the lowest and the highest jack voltage that still reads)."""
    node, jack_net = "DC_" + name, circuit.JACK_NETS[name][0]
    r1 = ohms(sch.M.parts[one(jack_net, node, "R")].value)
    r3 = ohms(sch.M.parts[one(node, "GND", "R")].value)
    r2 = ohms(sch.M.parts[next(p for p in on_net(node) if far_net(p, node) not in ("GND", jack_net))].value)
    g = 1 / r1 + 1 / r2 + 1 / r3
    zero, slope = 2.5 / r2 / g, 1 / r1 / g
    return zero, slope * 1e3, -zero / slope, (2.5 - zero) / slope


def jack_line(name, start, s, lead, tap=False, says=""):
    """The line from a switch's pin at `start` out to the jack `name`, the way s points: `lead` of wire, the ESD diode if
    the jack has one, the blocking capacitor, the DC tap, the jack with its name."""
    jn, pn = circuit.JACK_NETS[name]
    y = start[1]
    x = start[0] + s * lead
    W(start, (x, y))
    for d in between(pn, "GND", "D"):
        down(d, x, y, text="right" if s > 0 else "left")   # away from the resistor beside it
    for r in between(pn, "GND", "R"):                   # the switches' way to ground at DC
        down(r, x - s * 5 * G, y, text="right" if s < 0 else "left")
    e = ser(one(jn, pn, "C"), x, y, dx=s, lead=2 * G)
    tag(x - 3 * G if s > 0 else x + 0.5 * G, y, pn, size=0.8)
    xt = e[0] + s * (5 if tap else 0) * G
    xj = xt + s * 4 * G
    W(e, (xj, y))
    tag(e[0] + G if s > 0 else e[0] - 3.5 * G, y, jn, size=0.8)
    if tap:
        dc_tap(name, xt, y, s)
    p = sch.jack(circuit.JACK[name], xj, y, face="left" if s > 0 else "right")
    word(p[0] + s * 3 * G, y, name, side=s, size=3.0, bold=True)
    if says:
        word(p[0] + s * 3 * G, y + 1.5 * G, says, side=s)
    return p


def pi_pad(src, out, x, y, xe):
    """The resistive pad between the nets src and out, from (x, y) to the right: a shunt from each end, the series part
    between them, and whatever other shunt the model has at its output. Returns the output's node."""
    n1 = (x + 3 * G, y)
    W((x, y), n1)
    down(one(src, "GND", "R"), n1[0], n1[1], text="left")
    e = ser(one(src, out, "R"), n1[0], n1[1], lead=2 * G)
    x2 = e[0] + 2 * G
    W(e, (x2, y))
    for r in between(out, "GND", "R"):
        down(r, x2, y, text="right")
        W((x2, y), (x2 + 4 * G, y))
        x2 += 4 * G
    W((x2, y), (max(x2, xe), y))
    return (max(x2, xe), y)


# the AD8317's own input, from Table 1 of its data sheet: GHz, ohm in parallel with pF
AD8317_ZIN = ((0.9, 1500, 0.33), (5.8, 110, 0.05))


def pad_loss(src, out):
    """What the pad takes off the detector's reading, in dB, at the frequencies of AD8317_ZIN: from the model's values
    with the detector's own input as the pad's load."""
    def ohm(r):
        v = re.fullmatch(r"(\d+)R(\d*)", sch.M.parts[r].value.split()[0])
        return float(v.group(1) + "." + (v.group(2) or "0"))
    shunt = [ohm(r) for r in between(out, "GND", "R")]
    ser_ = ohm(one(src, out, "R"))
    got = []
    for f, r, c in AD8317_ZIN:
        z = 1 / (sum(1 / v for v in shunt) + 1 / r + 2j * math.pi * f * 1e-3 * c)
        got.append(-20 * math.log10(abs(z / (z + ser_))))
    return got


def padded_detector(ref, x, y):
    """An AD8317 behind its pad, fed from the point (x, y): the pad, the coupling capacitor into INHI, INLO's to ground,
    TADJ's resistor, the filter capacitor, the supply, VOUT tied to VSET, and the filtered output. Returns its handle."""
    inhi = netof(ref, "INHI")
    c_in = on_net(inhi)[0]
    pad = far_net(c_in, inhi)
    r_ser = next(r for r in on_net(pad) if r != c_in and far_net(r, pad) != "GND")
    src = far_net(r_ser, pad)
    n = pi_pad(src, pad, x, y, 0)
    tag(n[0] - 4 * G, y, pad, size=0.8)
    e = ser(c_in, n[0], n[1], lead=0)
    u = chip(ref, e[0] + 4 * G, y, pin="INHI")
    W(e, xy(u, "INHI"))
    tag(e[0] + 0.5 * G, y, inhi, size=0.8)
    for pin in ("INLO", "TADJ", "CLPF"):                   # each part lies on its pin's line, the far end at its supply
        q, net = xy(u, pin), netof(ref, pin)
        part = on_net(net)[0]
        e = ser(part, q[0], q[1], dx=-1, lead=4 * G, text="inline")
        other = far_net(part, net)
        if other == "GND":
            gnd(e[0], e[1], rot=270)
        else:
            flag(other, e[0], e[1], rot=270)
        tag(q[0] - 3.5 * G, q[1], net, size=0.7)
    decouple(u, ["VPOS"], caps_of(ref), side=+1, rise=4 * G)
    grounds(u, ["2", "9"])
    vo, vs = xy(u, "VOUT"), xy(u, "VSET")
    xm = vo[0] + 3 * G
    W(vo, (xm, vo[1]))
    W(vs, (xm, vs[1]), (xm, vo[1]))
    out = netof(ref, "VOUT")
    r = next(p for p in on_net(out) if sch.M.parts[p].type.prefix == "R")
    tag(vo[0] + 0.5 * G, vo[1], out, size=0.7)
    e = ser(r, xm, vo[1], lead=2 * G, text="inline")
    filt = far_net(r, out)
    W(e, (e[0] + 6 * G, e[1]))
    down(one(filt, "GND", "C"), e[0] + 2 * G, e[1])
    port(e[0] + 6 * G, e[1], filt, face="right", shape="output")
    finish(u)
    return u
