#!/usr/bin/env python3
"""The controller: an RP2354A with its core supply, crystal, USB, debug connector and BOOT button on the left; the
calibration flash, the two buttons and every line to the rest of the board on the right."""
import pins as PINS
import sch
from sch import *      # noqa: F401,F403

G = 2.54
PAPER = "A3"
TITLE = "the controller, its flash and its buttons"
SAYS = "RP2354A: USB, the switches' chain, the I2C bus, the synthesizer; the flash that keeps the calibrations."
INPUTS = ("SR_RD", "SYN_LD", "SYN_MUX", "TRIG_IN", "BTN_PORT", "BTN_STATE", "FL_MISO")


def draw(c):
    title(20.32, 20.32, "The controller: what sets the switches, reads the sensors and answers on USB")
    x, y = 124.46, 82.55
    u = chip("U1", x, y, pin="VREG_VIN")
    t = sch.M.parts["U1"].type
    of = lambda net: next(p.num for p in t.pins if sch.M.parts["U1"].net.get(p.num) == net)          # noqa: E731
    dvdd = [p.num for p in t.pins if p.name == "DVDD"]
    v33 = [p.num for p in t.pins if p.name in ("IOVDD", "QSPI_IOVDD", "USB_OTP_VDD", "ADC_AVDD")]
    core = between("1V1", "GND", "C")
    small = [r for r in core if r != "C13"]              # C13 stands at the inductor; C14 to C16 at the DVDD pins
    decouple(u, dvdd, small, side=-1, rise=4 * G, first=6 * G)
    io = [r for r in between("3V3_D", "GND", "C") if int(r[1:]) in range(60, 69)]
    decouple(u, v33, io, side=+1, rise=13 * G)
    # the core's regulator
    q = xy(u, "VREG_VIN")
    a = xy(u, "VREG_AVDD")
    avdd = netof("U1", "VREG_AVDD")
    W(q, (q[0] - 13 * G, q[1]))
    flag("3V3_D", q[0] - 13 * G, q[1], rot=270)
    down("C12", q[0] - 12 * G, q[1], text="left")
    down(one(avdd, "GND", "C"), a[0] - 5 * G, a[1], text="right")
    W(a, (a[0] - 5 * G, a[1]))
    e = ser(one("3V3_D", avdd, "R"), a[0] - 5 * G, a[1], dx=-1, lead=G, text="inline")
    W(e, (e[0], q[1]))
    J(e[0], q[1])
    tag(a[0] - 4.5 * G, a[1], avdd, size=0.8)
    lx, fb = xy(u, "VREG_LX"), xy(u, "VREG_FB")
    e = ser(one(netof("U1", "VREG_LX"), "1V1", "L"), lx[0], lx[1], dx=-1, lead=4 * G, text="below")
    tag(lx[0] - 3.5 * G, lx[1], netof("U1", "VREG_LX"), up=False, size=0.8)
    xb = e[0] - 2 * G
    W(e, (xb, e[1]), (xb, fb[1]), fb)
    flag("1V1", xb, e[1], rot=0)
    W((xb, e[1]), (xb - 3 * G, e[1]))
    sch.mark(xb - 3 * G, e[1], "1V1")
    J(xb, e[1])
    big = next(r for r in core if r not in small)
    down(big, xb, fb[1], text="left")
    # the crystal: XIN's line above, XOUT's below, the crystal lying between their left ends
    xi, xo = xy(u, "XIN"), xy(u, "XOUT")
    nx, no = netof("U1", "XIN"), netof("U1", "XOUT")
    r12 = on_net(no)[0]
    n12 = far_net(r12, no)
    e = ser(r12, xo[0], xo[1], dx=-1, lead=2 * G, text="inline")
    tag(xo[0] - 1.8 * G, xo[1], no, up=False, size=0.8)
    cx, cy = xi[0] - 12 * G, xo[1]
    yk = chip("Y1", cx, cy, ref_at=(cx - 5.08, cy - 8.89), val_at=(cx - 5.08, cy - 6.35), justify="left")
    p1, p3 = xy(yk, "1"), xy(yk, "3")
    W(e, p3)
    tag(p3[0] + 0.5 * G, p3[1], n12, size=0.8)
    W(xi, (p1[0] - G, xi[1]), (p1[0] - G, p1[1]), p1)
    tag(xi[0] - 5 * G, xi[1], nx, size=0.8)
    down(one(nx, "GND", "C"), p1[0] - G, p1[1], text="left")
    down(one(n12, "GND", "C"), p3[0] + 0.5 * G, p3[1], drop=G)
    finish(yk)
    # USB
    for pin in ("USB_DP", "USB_DM"):
        q, net = xy(u, pin), netof("U1", pin)
        r = on_net(net)[0]
        e = ser(r, q[0], q[1], dx=-1, lead=6 * G, text="inline")
        tag(q[0] - 4 * G, q[1], net, size=0.8)
        W(e, (e[0] - G, e[1]))
        port(e[0] - G, e[1], far_net(r, net), face="left", shape="bidirectional", size=1.0)
    # debug
    q = xy(u, "SWCLK")
    j = chip("J52", q[0] - 14 * G, q[1], pin="SWCLK")
    for pin in ("SWCLK", "SWDIO"):
        W(xy(j, pin), xy(u, pin))
        tag(q[0] - 6 * G, xy(u, pin)[1], netof("U1", pin), size=0.8)
    finish(j)
    # boot
    q, net = xy(u, "QSPI_SS"), netof("U1", "QSPI_SS")
    e = ser(on_net(net)[0], q[0], q[1], dx=-1, lead=6 * G, text="inline")
    boot = far_net(on_net(net)[0], net)
    tag(q[0] - 4 * G, q[1], net, size=0.8)
    W(e, (e[0] - 3 * G, e[1]))
    tag(e[0] - 2 * G, e[1], boot, size=0.8)
    down(one(boot, "GND", "SW"), e[0] - 3 * G, e[1], text="left")
    word(e[0] - 8 * G, e[1] + 2.5 * G, "BOOT: hold while plugging", side=-1)
    word(e[0] - 8 * G, e[1] + 3.5 * G, "in to load firmware", side=-1)
    # the flash, its lines straight across
    f0 = xy(u, of("FL_CS_N"))
    f = chip("U94", f0[0] + 19 * G, f0[1], pin="CS")
    for pin in ("CS", "CLK", "DI", "DO"):
        p, net = xy(f, pin), netof("U94", pin)
        W(xy(u, of(net)), p)
        tag(f0[0] + 2 * G, p[1], net, size=0.8)
    up(one("3V3_D", "FL_CS_N", "R"), f0[0] + 9 * G, f0[1], text="right")
    decouple(f, ["VCC"], [one_cap(c)], side=+1)
    finish(f)
    about(f, "W25Q128JV, 16 MB flash on SPI0: the calibrations, taken on this board and kept with it.\n- The firmware is in the "
             "controller's own 2 MB.\n- 10 k holds it unselected while the controller is in reset.", cols=44, dx=2 * G, dy=0)
    # the buttons
    for net, dx, what in (("BTN_PORT", 13, "PORT"), ("BTN_STATE", 5, "STATE")):
        q = xy(u, of(net))
        W(q, (q[0] + dx * G, q[1]))
        tag(q[0] + 0.5 * G, q[1], net, size=0.8)
        down(one(net, "GND", "SW"), q[0] + dx * G, q[1])
        word(q[0] + (dx + 1.1) * G, q[1] + 4.3 * G, what)
    # every other line: its name and what it is
    for g, (net, what) in PINS.GPIO.items():
        q = xy(u, str(PINS.QFN[g]))
        if net.startswith(("FL_", "BTN_")):
            continue
        tpad = [r for r, n in sch.M.nets[net] if r.startswith("TP")]
        if tpad:
            xt = q[0] + (3 if tpad[0] == "TP6" else 6) * G
            W(q, (xt, q[1]))
            tag(q[0] + 0.5 * G, q[1], net, size=0.8, up=False)
            tp(tpad[0], xt, q[1])
            word(q[0] + 9 * G, q[1], what)
            continue
        real = netof("U1", str(PINS.QFN[g]))
        if real != net:                                 # its series resistor, then the line itself
            tag(q[0] + 0.3 * G, q[1], real, size=0.8)
            r, xr = next(r for r in on_net(real)), q[0] + 8.5 * G + 3.81
            e = ser(r, q[0], q[1], dx=1, lead=8.5 * G, text="none", ref_at=(xr - 3.4 * G, q[1] - 0.45 * G), val_at=(xr + 2.6 * G, q[1] - 0.45 * G),
                    justify="center", fsize=0.8)
            W(e, (e[0] + 3 * G, e[1]))
            e = (e[0] + 3 * G, e[1])
            port(e[0], e[1], net, face="right", size=1.0, shape="output")
            word(q[0] + 21 * G, q[1], what)
            continue
        W(q, (q[0] + 2 * G, q[1]))
        port(q[0] + 2 * G, q[1], real, face="right", size=1.0,
             shape="input" if net in INPUTS else "bidirectional" if net == "SDA" else "output")
        word(q[0] + 9 * G, q[1], what)
    finish(u)
    about(u, "RP2354A, microcontroller: two 150 MHz cores, USB, 2 MB of flash inside, 60 pins (RP2350 data sheet).\n"
             "- Its core runs from 1.1 V, made by its own switching regulator with L1: parts and layout as Raspberry Pi's "
             "hardware design guide draws them.\n- 27 ohm in each USB line, 12 MHz crystal with 1 k in its drive.\n- RUN is left "
             "to its own pull-up; the debug connector is Raspberry Pi's three-pin JST-SH.", cols=66, dy=2 * G)


def one_cap(c):
    """The flash's capacitor: the one on 3V3_D whose number the controller and the trigger do not use."""
    return next(r for r in between("3V3_D", "GND", "C") if r.startswith("C94"))
