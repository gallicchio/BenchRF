#!/usr/bin/env python3
"""Blocks that several sheets draw: one function each, so that every copy is drawn alike (CLAUDE_PCB.md section 4:
"draw every copy with one function"). Each takes the model's references of its parts."""
from sch import *      # noqa: F401,F403
import sch

G = 2.54


def gain_block(ref, src, lead, choke, feed, c_node, c_rail, text, skip=()):
    """A gain block whose output pin is also its supply pin, on the RF line that arrives at the point `src`: the
    chip `lead` further on, the choke standing on the output node up to the bias node, the bias node's capacitors
    to its right, the 0 ohm up to the rail, the rail's capacitor to its left. Returns (handle, the output node on
    the RF line)."""
    u = chip(ref, src[0] + lead, src[1], pin="RF-IN")
    W(src, xy(u, "RF-IN"))
    o = xy(u, "8")
    n = (o[0] + 2 * G, o[1])
    W(o, n)
    t = up(choke, n[0], n[1], rise=2 * G, text="left")              # the choke: RF sees an open, DC a short
    yb = t[1] - 4 * G                                               # the bias node, clear of the RF line below
    W(t, (n[0], yb))
    xe = n[0]
    for k, c in enumerate(c_node):
        xc = n[0] + (k + 1) * 4 * G
        W((xe, yb), (xc, yb))
        xe = xc
        down(c, xc, yb)
    tag(n[0] + 2 * G, yb, far_net(choke, netof(ref, "8")))
    top = up(feed, n[0], yb, text="right", end=False)
    rail = far_net(feed, far_net(choke, netof(ref, "8")))
    W(top, (top[0], top[1] - G))
    flag(rail, top[0], top[1] - G)
    xe = top[0]
    for k, c in enumerate(c_rail):
        xc = top[0] - (k + 1) * 4 * G
        W((xe, top[1]), (xc, top[1]))
        xe = xc
        down(c, xc, top[1], text="left")
    grounds(u, ["13"])
    finish(u, skip=skip)
    about(u, text, cols=44, dy=2 * G)
    return u, n


def comparator(ref, x, y, r_th, c_th, c_vcc, src, shape_out="output"):
    """One TLV3801 with its IN- pin at (x, y), wired from the point `src` on its arm's trunk (same y). The threshold
    comes in below it, through its 100 ohm and past its 1 uF, to IN+; the supply's capacitor stands at the supply
    pins; the LVDS pair leaves to the right as two ports. Returns the handle."""
    u = chip(ref, x, y, pin="IN-")
    W(src, (x, y))
    ip = xy(u, "IN+")
    x_th = x - 7 * G
    a, b = H(r_th, x_th + 3.81, ip[1], text="below")
    W(b, ip)
    th = netof(ref, "IN+")
    port(a[0], a[1], far_net(r_th, th), face="left", shape="input", size=1.0)
    down(c_th, b[0] + 2 * G, ip[1], drop=G)
    tag(b[0] + G, ip[1], th, size=0.7)
    decouple(u, ["6", "7"], [c_vcc], side=+1, rise=4 * G, pitch=5 * G)
    grounds(u, ["3", "2", "9"])
    for pin in ("OUT+", "OUT-"):
        q = xy(u, pin)
        W(q, (q[0] + 3 * G, q[1]))
        port(q[0] + 3 * G, q[1], netof(ref, pin), face="right", shape=shape_out, size=1.0)
    return u


def fda(ref, x, y, r_in, r_fb, c_fb, r_out, r_vocm, c_vocm, caps, xin):
    """One THS4541 centred at (x, y) with its entourage: the two input resistors (from x = xin), the two feedback
    resistors arcing from each output back to the input beside it, the unfitted capacitors across them, the
    common-mode pin's filter, the supply's capacitors, the two output resistors. r_in, r_fb, c_fb and r_out are
    (the upper one, the lower one). Returns dict(inn, inp: the input resistors' left ends; outp, outn: the
    amplifier's output nodes; armp, armn: the far ends of the output resistors)."""
    u = chip(ref, x, y)
    im, ip = xy(u, "IN-"), xy(u, "IN+")
    op, om = xy(u, "OUT+"), xy(u, "OUT-")
    out = {}
    for (pin_i, pin_o, rin, rfb, cfb, rout, sgn, key) in ((im, op, r_in[0], r_fb[0], c_fb[0], r_out[0], -1, "p"),
                                                         (ip, om, r_in[1], r_fb[1], c_fb[1], r_out[1], +1, "n")):
        ni = (pin_i[0] - 3 * G, pin_i[1])                 # the summing node
        W(pin_i, ni)
        a, b = H(rin, ni[0] - 2 * G - 3.81, ni[1], text="above" if sgn < 0 else "below")
        W(b, ni)
        W((xin, a[1]), a)
        out["in" + ("n" if sgn < 0 else "p")] = (xin, a[1])
        no = (pin_o[0] + 4 * G, pin_o[1])                 # the output node
        W(pin_o, no)
        yr = y + sgn * 8 * G                              # the feedback resistor's arc
        yc = y + sgn * 12 * G                             # the unfitted capacitor's, outside it
        xm = x + 4 * G                                    # right of the supply pins' risers, which cross these arcs
        ra, rb = H(rfb, xm, yr, text="above" if sgn < 0 else "below")
        W(ni, (ni[0], yr), ra)
        W(rb, (no[0], yr), no)
        ca, cb = H(cfb, xm, yc, text="above" if sgn < 0 else "below")
        W((ni[0], yr), (ni[0], yc), ca)
        W(cb, (no[0], yc), (no[0], yr))
        e = ser(rout, no[0], no[1], lead=3 * G, text="above" if sgn < 0 else "below")
        out["out" + key] = no
        out["arm" + key] = e
    # the supply: Vs+ up through the feedback's arcs to the rail and its capacitors; PD beside it to its own rail
    # (the comparators': the amplifier is on when they are)
    vs, pd = xy(u, "Vs+"), xy(u, "PD")
    yb = y - 20 * G                                       # above the arcs: the capacitors hang clear of them
    W(vs, (vs[0], yb))
    W((vs[0], yb), (vs[0], yb - G))
    flag(netof(ref, "Vs+"), vs[0], yb - G)
    if netof(ref, "PD") == netof(ref, "Vs+"):
        W(pd, (pd[0], yb), (vs[0], yb))
    else:                                                 # through its resistor, up to the comparators' rail
        net = netof(ref, "PD")
        rpd = [r for r, n in sch.M.nets[net] if r != ref and len(sch.M.parts[r].type.pins) == 2]
        if rpd:
            x2 = pd[0] + 4 * G                            # a jog east, where the node's name can stand
            W(pd, (pd[0], yb), (x2, yb))
            top = vser(rpd[0], x2, yb, dy=-1, lead=0)
            flag(far_net(rpd[0], net), *top)
            tag(pd[0] + G, yb, net)
        else:
            W(pd, (pd[0], yb - 6 * G))
            flag(net, pd[0], yb - 6 * G)
    xe = vs[0]
    for k, c in enumerate(caps):                          # to the left: PD rises on the right to its own rail
        xc = vs[0] - (k + 1) * 4 * G
        W((xe, yb), (xc, yb))
        xe = xc
        down(c, xc, yb, text="left")
    # Vs- to ground; the common-mode pin from the mid-supply reference
    g = xy(u, "Vs-")
    yg = y + 16 * G
    W(g, (g[0], yg))
    gnd(g[0], yg)
    vo = xy(u, "Vocm")
    yv = y + 18 * G
    W(vo, (vo[0], yv))
    down(c_vocm, vo[0], yv)
    e = ser(r_vocm, vo[0], yv, lead=2 * G)
    out["vocm"] = e
    out["u"] = u
    finish(u)
    return out


def synthesizer(ref, x, y, p, text):
    """One MAX2871 with its RFOUTA_N pin at (x, y) and everything round it (sim/pll_loop: the loop filter's values).
    p: dict of the model's references: caps (the supply's, nearest first), ce, rfen (the pull-ups), rset, nf, bf,
    reg, c1 (the charge pump's shunt), r2, c2 (the series shunt), r3, c3 (to TUNE), cref (the reference's
    coupling capacitor), lp, ln (the output chokes on RFOUTA_P and RFOUTA_N), cp, cn (their DC blocks). Returns
    dict(u, top: the upper output's far end (from RFOUTA_N), bottom: the lower one's, ref: the reference's port
    point)."""
    u = chip(ref, x, y, pin="RFOUTA_N")
    rail = netof(ref, "VCC_PLL")
    # the supply: a bar over the six supply pins, the capacitors to the left, CE and RFOUT_EN pulled up to it
    yb = decouple(u, ["6", "10", "28", "32", "17", "16"], p["caps"], side=-1, rise=5 * G, first=6 * G)
    for pin, r in (("CE", p["ce"]), ("RFOUT_EN", p["rfen"])):
        q = xy(u, pin)
        t, b = V(r, q[0], q[1] - 5.08, text="right" if pin == "RFOUT_EN" else "left")
        W(q, b)
        W(t, (q[0], yb))
        port(q[0], q[1], netof(ref, pin), face="right" if pin == "RFOUT_EN" else "left", size=0.7)
    W(xy(u, "16")[0:1] + (yb,), (xy(u, "RFOUT_EN")[0], yb))
    grounds(u, ["8", "9", "27", "31", "21", "18", "11", "33"])
    # the reference in through its coupling capacitor
    q = xy(u, "REF_IN")
    a = ser(p["cref"], q[0], q[1], dx=-1, lead=2 * G)
    tag(q[0] - G, q[1], netof(ref, "REF_IN"), up=False, size=0.8)
    W(a, (a[0] - 2 * G, a[1]))
    refpt = (a[0] - 2 * G, a[1])
    # the serial port, the lock detect
    for pin in ("CLK", "DATA", "LE"):
        e = stub(u, pin, dx=-4 * G)
        port(e[0], e[1], netof(ref, pin), face="left", shape="input", size=1.0)
    e = stub(u, "LD", dx=-4 * G)
    port(e[0], e[1], netof(ref, "LD"), face="left", shape="output", size=1.0)
    # RSET to ground
    e = stub(u, "RSET", dx=-2 * G)
    down(p["rset"], e[0], e[1], drop=0, text="left")
    tag(e[0] + G, e[1], netof(ref, "RSET"), up=False, size=0.7)
    # the loop filter: CP_OUT to a node 4 grid west; R3 down from the node to the TUNE row and back to TUNE with
    # C3 hanging from that line; C1 and the series R2 + C2 hang from the CP line west of the node
    cpp, tp = xy(u, "CP_OUT"), xy(u, "TUNE")
    xn = cpp[0] - 4 * G
    W(cpp, (xn, cpp[1]))
    t, b = V(p["r3"], xn, cpp[1] + 3.81, text="left")
    W(b, (xn, tp[1]), tp)
    down(p["c3"], tp[0] - G, tp[1], drop=G, text="right")
    W((xn, cpp[1]), (xn - 4 * G, cpp[1]))
    down(p["c1"], xn - 4 * G, cpp[1], text="left")
    W((xn - 4 * G, cpp[1]), (xn - 9 * G, cpp[1]))
    b2 = down(p["r2"], xn - 9 * G, cpp[1], end=False, text="left")
    down(p["c2"], b2[0], b2[1], drop=G, text="left")
    port(b2[0], b2[1] + 1.27, far_net(p["r2"], netof(ref, "CP_OUT")), face="right", size=0.7)
    tag(xn - 6 * G, cpp[1], netof(ref, "CP_OUT"), size=0.8)
    tag(xn + G, tp[1], netof(ref, "TUNE"), size=0.7)
    # the three filter pins: 1 uF each, lying on its pin's line, its ground at the far end
    for pin, c, lead, txt in (("NOISE_FILT", p["nf"], 3, "above"), ("BIAS_FILT", p["bf"], 8, "above"),
                              ("REG", p["reg"], 3, "below")):
        q = xy(u, pin)
        e = ser(c, q[0], q[1], lead=lead * G, text=txt)
        gnd(e[0], e[1], rot=90)
        tag(q[0] + G, q[1], netof(ref, pin), size=0.7)
    # the outputs: open collectors, a choke to the rail at each, then the 1.5 pF DC block
    out = {}
    for pin, choke, cap, key in (("RFOUTA_N", p["ln"], p["cn"], "top"), ("RFOUTA_P", p["lp"], p["cp"], "bottom")):
        q = xy(u, pin)
        n = (q[0] + 4 * G, q[1])
        W(q, n)
        up(choke, n[0], n[1], rise=G, text="right")
        tag(q[0] + 2 * G, q[1], netof(ref, pin), up=False, size=0.8)
        e = ser(cap, n[0], n[1], lead=2 * G)
        out[key] = e
    finish(u)
    about(u, text, cols=60, dy=8 * G)
    note(xn - 16 * G, tp[1] + 14 * G,
         "The loop filter (third order): C1 on the charge pump, R2 and C2 in series to ground, R3 and C3 to the "
         "VCO's tuning pin. Values from sim/pll_loop. All C0G.", cols=40)
    out.update(u=u, ref=refpt)
    return out


def mast_feed(ref, tee, parts, en, text):
    """The DC feed up a coax: the eFuse `ref` to the left of the point `tee` (the foot of the bias tee's 1 uH), its
    output's capacitor and bleeder at the tee, its programming parts under it. parts = (output capacitor, bleeder,
    input capacitor, enable's pull-down, dV/dt capacitor, limit resistor, timer capacitor)."""
    c_out, r_bleed, c_in, r_en, c_dvdt, r_ilm, c_tim = parts
    e = chip(ref, tee[0] - 14 * G, tee[1], pin="OUT")
    W(xy(e, "OUT"), tee)
    down(c_out, tee[0] - 4 * G, tee[1])
    W(tee, (tee[0] + 4 * G, tee[1]))
    down(r_bleed, tee[0] + 4 * G, tee[1])
    tag(tee[0] - 7 * G, tee[1], netof(ref, "OUT"))
    ei = xy(e, "IN")
    xi = ei[0] - 8 * G
    W(ei, (xi, ei[1]), (xi, ei[1] - 2 * G))
    flag(netof(ref, "IN"), xi, ei[1] - 2 * G)
    down(c_in, ei[0] - 4 * G, ei[1], text="left", drop=G)
    q = xy(e, "EN/UVLO")
    W(q, (q[0] - 14 * G, q[1]))
    port(q[0] - 14 * G, q[1], en, face="left", shape="input")
    down(r_en, q[0] - 10 * G, q[1], text="left", drop=5 * G)
    fl = xy(e, "FLT")
    W(fl, (fl[0] + 3 * G, fl[1]), (fl[0] + 3 * G, fl[1] + 12 * G))
    port(fl[0] + 3 * G, fl[1] + 12 * G, "FLT_N", face="down", shape="output", size=1.0)
    for pin, part in (("DVDT", c_dvdt), ("ILM", r_ilm), ("ITIMER", c_tim)):
        q = xy(e, pin)
        down(part, q[0], q[1], drop=G)
        port(q[0], q[1] + 1.27, netof(ref, pin), face="right", size=0.8)       # the node's name, on its stub
    finish(e)
    about(e, text, cols=58, dy=16 * G, dx=-30.0)
    return e


def log_detector(ref, node, r_term, c_hi, c_lo, r_tadj, caps, text, dx_note=0.0):
    """An AD8317 fed from the point `node` on its input line (after the line's coupling capacitor): the 51 ohm
    termination hanging from the node, the 47 nF into INHI, INLO's 47 nF to ground, TADJ's resistor, the supply's
    capacitors, VSET tied to VOUT and VOUT leaving to the right. Returns the handle."""
    n = (node[0] + 2 * G, node[1])
    W(node, n)
    down(r_term, n[0], n[1])
    d = ser(c_hi, n[0], n[1], lead=2 * G)
    u = chip(ref, d[0] + 6 * G, n[1], pin="INHI")
    W(d, xy(u, "INHI"))
    tag(d[0] + 2 * G, n[1], netof(ref, "INHI"))
    lo = stub(u, "INLO", dx=-4 * G)
    down(c_lo, lo[0], lo[1], drop=0.0, text="left")
    tag(lo[0] + 2 * G, lo[1], netof(ref, "INLO"), size=0.8)
    ta = stub(u, "TADJ", dx=-9 * G)
    down(r_tadj, ta[0], ta[1], drop=0.0, text="left")
    tag(ta[0] + 4 * G, ta[1], netof(ref, "TADJ"), size=0.8)
    decouple(u, ["VPOS"], caps, side=+1)
    grounds(u, ["2", "9"])
    vo, vs = xy(u, "VOUT"), xy(u, "VSET")
    W(vo, (vo[0] + 8 * G, vo[1]))
    W(vs, (vs[0] + 3 * G, vs[1]), (vs[0] + 3 * G, vo[1]))
    port(vo[0] + 8 * G, vo[1], netof(ref, "VOUT"), face="right", shape="output")
    finish(u)
    about(u, text, cols=56, dy=2 * G, dx=dx_note)
    return u


def bead_feed(bead, cap, x, y, text_side="right"):
    """A rail made from another through a ferrite bead: the source rail's flag on the left at (x, y), the bead lying
    on the line, the new rail's flag and its bulk capacitor after it."""
    src, dst = far_net(bead)
    if not is_supply(src) or (is_supply(dst) and dst in sch.M.rails and src not in sch.M.rails):
        src, dst = dst, src
    W((x, y), (x, y - G))
    flag(src, x, y - G)
    e = ser(bead, x, y, lead=2 * G)
    xn = e[0] + 4 * G
    W(e, (xn, y))
    down(cap, e[0] + 2 * G, y, text=text_side)
    W((xn, y), (xn, y - G))
    flag(dst, xn, y - G)
    return (xn, y)
