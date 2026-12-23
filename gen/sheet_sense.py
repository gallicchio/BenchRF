#!/usr/bin/env python3
"""Sensing: the two ADCs that read the jacks' DC taps, the detectors and two supplies, and the temperature sensor."""
import circuit
import pins as PINS
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
TITLE = "the DC voltages, the levels and the temperature"
SAYS = "Two ADCs for the jacks' DC, the two detectors and two supplies; the temperature sensor; the I2C bus."


def divider(node, x, y, xe):
    """A supply halved or so: its flag and resistor over the node at (x, y), a resistor and a capacitor under it."""
    top = next(r for r in on_net(node) if far_net(r, node) != "GND")
    up(top, x, y, text="left")
    down(one(node, "GND", "R"), x, y, text="left")
    W((x, y), (x + 4 * G, y), (xe, y))
    down(one(node, "GND", "C"), x + 4 * G, y)
    tag(x + G, y, node)


def adc(ref, x, y):
    u = chip(ref, x, y, pin="CH0")
    decouple(u, ["VDD"], caps_of(ref), side=+1)
    q, net = xy(u, "REF"), netof(ref, "REF")
    W(q, (q[0] + 8 * G, q[1]))
    port(q[0] + 8 * G, q[1], net, face="right", shape="output")
    down(one(net, "GND", "C"), q[0] + 3 * G, q[1])
    return u


def draw(c):
    title(20.32, 20.32, "Sensing: what is on each jack at DC, how strong the signals are, how warm the board is")
    y = 71.12
    a = adc("U91", 71.12, y)
    finish(a, shapes={"SCL": "input", "SDA": "bidirectional"})
    about(a, "ADS7828, 12-bit ADC, eight channels, I2C address 0x%02X: the DC on the eight board ports.\n"
             "- Its own 2.5 V reference feeds the taps' dividers (sheets ports_a, ports_b), so what they read is a ratio and the "
             "reference's error drops out of the zero.\n- The reference is off when the chip wakes: the command byte's PD1 "
             "turns it on (data sheet, Internal Reference)." % PINS.I2C["U91"], cols=58, dy=5 * G)
    b = adc("U92", 71.12 + 78 * G, y)
    # two supplies, divided, on the last two channels
    q, r = xy(b, "CH6"), xy(b, "CH7")
    nets = netof("U92", "CH6"), netof("U92", "CH7")
    divider(nets[0], q[0] - 15 * G, q[1], q[0])
    yb = r[1] + 14 * G
    W(r, (r[0] - 4 * G, r[1]), (r[0] - 4 * G, yb))
    divider(nets[1], q[0] - 15 * G, yb, r[0] - 4 * G)
    finish(b, shapes={"SCL": "input", "SDA": "bidirectional"})
    about(b, "ADS7828, I2C address 0x%02X: the DC on the four instrument jacks, the two detectors, and two supplies.\n"
             "- V_SYN is half the synthesizer's 3V3_S: it says whether the self-test source has power.\n- V_USB is a third of "
             "VBUS: a weak USB port or cable shows here." % PINS.I2C["U92"], cols=52, dy=5 * G)
    # temperature
    yt = y + 55 * G
    t = chip("U93", 71.12, yt, pin="SCL")
    decouple(t, ["V+"], caps_of("U93"), side=+1)
    s, d, ad = xy(t, "SCL"), xy(t, "SDA"), xy(t, "ADD0")
    W(ad, (ad[0] - 2 * G, ad[1]), (ad[0] - 2 * G, d[1]))
    W(d, (d[0] - 2 * G, d[1]))
    J(d[0] - 2 * G, d[1])
    for p, net, k in ((s, netof("U93", "SCL"), 11), (d, netof("U93", "SDA"), 6)):
        x0 = p[0] - 12 * G
        W((p[0] - (0 if p is s else 2 * G), p[1]), (x0, p[1]))
        up(one("3V3_RF", net, "R"), p[0] - k * G, p[1], rise=(1 if p is s else 2) * G, text="left")
        port(x0, p[1], net, face="left", shape="input" if p is s else "bidirectional")
    grounds(t, ["2", "7"])
    finish(t)
    about(t, "TMP117, temperature sensor, 0.1 degC (data sheet, front page), I2C address 0x%02X (ADD0 on SDA).\n"
             "- It says when the board has drifted from the temperature its calibration was taken at.\n- The bus's two pull-ups stand "
             "here; the bus runs at 400 kHz or less." % PINS.I2C["U93"], cols=52, dy=2 * G)
