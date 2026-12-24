#!/usr/bin/env python3
"""The whole matrix from its windows: every solved window, the switches (switch.py) and the plain pieces of line between the windows are
joined pin to pin and plane to plane, and the board is solved as one network of about 900 ports for a state of its switches.

    ~/.local/micromamba/envs/em/bin/python sim/field/chain.py          the 32 routes, the link and the standards: routes.json, and a print
        --jobs 6     in so many processes (with OMP_NUM_THREADS=1), a quarter of an hour in one; the figures are the same
        --out PATH   write there and leave routes.json as it is

- A window that is not solved is taken from its mirror image (the board is close to symmetrical left to right) or, for a via or a south
  jack, from one of its kind; both are listed in the print as "stand-in".
- Loss: the windows have none. Each millimetre inside and between them gets the 2D solution's (sim/lines/line_study.json, 0.32 mm line,
  0.25 mm gap, masked), and the difference in phase between the 2D solution and the solver's mesh (relative permittivity 3.12, proof.py).
- Nothing of the capacitors' and jacks' own loss: gen/rfplan.py estimates 0.12 dB each at 6 GHz.
"""
import json
import math
import multiprocessing
import os
import re
import sys

import numpy as np
from shapely.geometry import Point, box

import model as FM                                                      # noqa: E402  (sets the paths)
import rfplan as RP
import switch as SW
import windows as W

HERE = FM.HERE
F = np.arange(0.3e9, 8.01e9, 0.1e9)
C0 = 299.792458e9                                                       # mm/s
EE_MESH = 3.12
PIN_NAME = {str(v): k for k, v in RP.SW_RF.items()}
REF = {}                                                                # switch -> ref
for _i in range(1, 5):
    REF["T%d" % _i], REF["X%d" % _i] = "U1%d" % _i, "U2%d" % _i
for _j in range(1, 9):
    REF["P%d" % _j], REF["E%d" % _j] = "U4%d" % _j, "U5%d" % _j
REF["M1"], REF["M4"], REF["A1"], REF["A2"] = "U31", "U34", "U61", "U62"
NAME = {v: k for k, v in REF.items()}
COAX = {"J%d" % j: "B%d" % j for j in range(1, 9)}
COAX.update({"J11": "I1", "J12": "I2", "J13": "I3", "J14": "I4", "J31": "AUX1", "J32": "AUX4", "J21": "X1A", "J22": "X1B", "J23": "X2A", "J24": "X2B",
             "J25": "X3A", "J26": "X3B", "J27": "X4A", "J28": "X4B"})


def _line():
    d = next(q for q in json.load(open(os.path.join(FM.ROOT, "sim", "lines", "line_study.json"))) if q["kind"] == "std" and q["w"] == 0.32 and q["s"] == 0.25 and q["mask"])
    f = np.array(d["f"])
    A = np.stack([np.sqrt(f), f], 1)
    c, g = np.linalg.lstsq(A, np.array(d["db_mm"]), rcond=None)[0]
    return c * np.sqrt(F) + g * F, np.interp(np.log(F), np.log(f), d["eeff"])


DB_MM, EEFF = _line()


def piece(mm):
    """A plain piece of line, in its own impedance."""
    return 10 ** (-DB_MM * mm / 20) * np.exp(-2j * np.pi * F * np.sqrt(EEFF) / C0 * mm)


def correct(mm):
    """What a window's line lacks: loss, and the phase its mesh leaves out."""
    return 10 ** (-DB_MM * mm / 20) * np.exp(-2j * np.pi * F * (np.sqrt(EEFF) - math.sqrt(EE_MESH)) / C0 * mm)


def place(net, layer, c):
    """mm along the net from its first pad to the point c."""
    s, best = 0.0, None
    for l, pts in RP.by_net()[net].segs:
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            L = math.hypot(xb - xa, yb - ya)
            if l == layer and L:
                t = min(1, max(0, ((c[0] - xa) * (xb - xa) + (c[1] - ya) * (yb - ya)) / L / L))
                d = math.hypot(xa + t * (xb - xa) - c[0], ya + t * (yb - ya) - c[1])
                if best is None or d < best[0]:
                    best = (d, s + t * L)
            s += L
    assert best and best[0] < 0.6, (net, layer, c, best)
    return best[1]


# ---- which window stands in for which
def mirror_net(n):
    n = re.sub(r"T(\d)", lambda m: "T%d" % (5 - int(m.group(1))), n)
    n = re.sub(r"X(\d)", lambda m: "X%d" % (5 - int(m.group(1))), n)
    n = re.sub(r"(?<![XIA])P(\d)", lambda m: "P%d" % (9 - int(m.group(1))), n) if not re.match(r"[XIA]P", n) else n
    n = re.sub(r"^(IP|TM|LINK|AP)(\d)", lambda m: m.group(1) + str(5 - int(m.group(2))), n)
    n = re.sub(r"^XP(\d)", lambda m: "XP%d" % (5 - int(m.group(1))), n)
    return {"THRU12": "THRU78", "THRU78": "THRU12", "THRU34": "THRU56", "THRU56": "THRU34", "METER": "SOURCE", "SOURCE": "METER"}.get(n, n)


def mirror_spec(s):
    if s[0] == "line":
        return ("line", mirror_net(s[1]), {"x0": "x1", "x1": "x0"}.get(s[2], s[2]))
    if s[0] == "coax":
        return s
    r, p = s[1], s[2]
    r = {"U31": "U34", "U34": "U31", "U61": "U62", "U62": "U61"}.get(r) or r[:2] + str((5 if r[1] in "12" else 9) - int(r[2]))
    return ("pad", r, {"24": "19", "19": "24", "2": "17", "17": "2", "4": "15", "15": "4", "6": "13", "13": "6"}.get(p, p))


def mirror_window(name):
    m = re.match(r"(col|jackB)(\d)$", name)
    if m:
        return m.group(1) + str(9 - int(m.group(2)))
    m = re.match(r"via(\d)_(.*)$", name)
    if m:
        return "via%s_%s" % (m.group(1), mirror_net(m.group(2)))
    return {"T1M1": "T4M4", "T4M4": "T1M1", "T2": "T3", "T3": "T2", "X1": "X4", "X4": "X1", "X2": "X3S", "X3S": "X2", "jackS11": "jackS14", "jackS14": "jackS11",
            "jackS12": "jackS13", "jackS13": "jackS12", "jackS31": "jackS32", "jackS32": "jackS31"}.get(name)


KIND = [(r"jackB\d", ["jackB3", "jackB4"]), (r"jackS(2\d|3\d)", ["jackS21", "jackS31", "jackS23"]), (r"jackS1\d", ["jackS11", "jackS12"]), (r"via\d_", ["via2_T1_P7", "via1_T1_P7"])]


def use_of(ref, pin):
    """What a throw is for: LOAD, SHORT, ... by the plan's names."""
    return RP.THROWS.get(NAME.get(ref), {}).get(PIN_NAME.get(pin), "")


_STD = {}


def standard(use):
    """A standard's reflection at the switch's pad, from col3's E switch (0 where it is not solved yet, or for a line)."""
    if not _STD:
        w = W.window("col3")
        _STD[""] = 0 * F + 0j
        try:
            f, S, z, driven = FM.solved(w)
            for n, t in w.ports.items():
                if t[0] == "pad" and t[1] == "U53" and driven[n - 1]:
                    _STD[use_of(t[1], t[2])] = S[[int(round(q / 1e8)) - 1 for q in F], n - 1, n - 1]
        except FileNotFoundError:
            pass
    if use in _STD:
        return _STD[use]
    return {"SHORT": -1 + 0j, "SHORT2": -1 + 0j, "OPEN": 1 + 0j, "OPEN2": 1 + 0j, "R100": 1 / 3 + 0j, "R25": -1 / 3 + 0j}.get(use, 0j) + 0 * F


def ideal(w):
    """A window as if it were nothing but line: what the switches do by themselves, and a stand-in for one that is not solved."""
    sp = list(w.ports.values())
    net = [w.P[n + 1]["net"] for n in range(len(sp))]
    S = np.zeros((len(F), len(sp), len(sp)), complex)
    for i in range(len(sp)):
        if sp[i][0] == "pad" and sp[i][1] in NAME and use_of(sp[i][1], sp[i][2]) in ("SHORT", "SHORT2", "OPEN", "OPEN2", "R100", "R25"):
            S[:, i, i] = {"S": -1, "O": 1}.get(use_of(sp[i][1], sp[i][2])[0], 1 / 3 if "100" in use_of(sp[i][1], sp[i][2]) else -1 / 3)
        for j in range(len(sp)):
            coax = sp[i][0] == "coax" or sp[j][0] == "coax"
            if i != j and net[i] != "GND" and (net[i] == net[j] or coax):
                a, b = (w.P[k + 1].get("c", w.P[k + 1].get("xy")) for k in (i, j))
                mm = 14.0 if coax else RP.length(RP.by_net()[net[i]]) if net[i][:2] in ("EP", "TM") else abs(a[0] - b[0]) + abs(a[1] - b[1])
                S[:, i, j] = np.exp(-2j * np.pi * F * math.sqrt(EE_MESH) / C0 * mm)
    return S


def role(w, n):
    """What a port of a column or of a T window is, the same for its like at another place: T and P switches have the same pins everywhere, E and M
    switches (some laid as mirror images) go by the net's purpose. A plane on a line is its pad's."""
    s, net = w.ports[n], w.P[n]["net"]
    if s[0] == "pad":
        sw = NAME.get(s[1])
        if not sw or net == "GND" or net.startswith("unconnected"):
            return None
        kind = "METER" if net in ("METER", "SOURCE") else re.sub(r"\d", "", net) if not re.search(r"_(R\d+|LOAD)$", net) else net.split("_")[1]
        return (sw[0], s[2]) if sw[0] in "TP" else (sw[0], kind)
    own = [m for m, t in w.ports.items() if t[0] == "pad" and w.P[m]["net"] == net]
    return ("line", role(w, own[0])) if len(own) == 1 else None


def borrow(w, sources):
    """w's S out of windows of its kind: ideal() where nothing is known, over it the solved pads, with the difference in length between pad and plane put right."""
    R = ideal(w)
    mine = {role(w, n): n - 1 for n in w.ports}
    for v in sources:
        f, S, z, _ = FM.solved(v)
        S, I, V = S[[int(round(q / 1e8)) - 1 for q in F]], ideal(w), ideal(v)
        pairs = [(mine[role(v, n)], n - 1) for n in v.ports if role(v, n) and role(v, n) in mine
                 and not (v.name == "meter" and role(v, n)[1] == "IP")]     # the meter window's edge cuts IP1's line along its length
        for a, p in pairs:
            for b, q in pairs:
                if not np.isnan(S[0, p, q]):
                    both = a != b and abs(I[0, a, b]) > 0 and abs(V[0, p, q]) > 0
                    R[:, a, b] = S[:, p, q] * (I[:, a, b] / V[:, p, q] if both else 1)
    for n, t in w.ports.items():
        if t[0] == "pad" and t[1] in NAME and use_of(t[1], t[2]) in ("SHORT", "SHORT2", "OPEN", "OPEN2", "R100", "R25", "LOAD"):
            R[:, n - 1, n - 1] = standard(use_of(t[1], t[2]))
    return R


LIKE = [(r"col\d", [["col3"], ["col1"]]), (r"T1M1|T4M4", [["T2", "meter"]]), (r"T3", [["T2"]])]


def loaded(name, only_ideal=False):
    """(specs, planes by port, S, note): a window's result with the lines' own reflections filled in, or its stand-in's."""
    w = W.window(name)
    if only_ideal:
        return w, ideal(w), ""
    for cand in [name, mirror_window(name)] + [k for pat, ks in KIND if re.match(pat, name) for k in ks]:
        if not cand or cand not in W.rects():
            continue
        v = W.window(cand)
        if not all(os.path.exists(v.file(n)) for n in v.need):
            continue
        f, S, z, driven = FM.solved(v)
        S = S[[int(round(q / 1e8)) - 1 for q in F]]
        sp = list(v.ports.values())
        for i, t in enumerate(sp):                                      # a standard not driven here reflects as the same one where it was
            if t[0] == "pad" and np.isnan(S[0, i, i]) and name != "meter":
                S[:, i, i] = standard(use_of(t[1], t[2]))
        S = np.where(np.isnan(S), 0, S)
        if cand == name:
            return w, S, ""
        mine = list(w.ports.values())
        if re.match(r"via|jack", name):                                 # its own two ports only: near the start of the net first
            def order(win):
                own = win.drive if name[0] == "v" else list(win.ports)
                return sorted((n - 1 for n in own), key=lambda k: (win.P[k + 1].get("layer") != "F.Cu", ) if name[0] == "v" else k)
            a, b = order(w), order(v)
            R = np.zeros((len(F), len(mine), len(mine)), complex)
            for p, q in zip(a, b):
                for p2, q2 in zip(a, b):
                    R[:, p, p2] = S[:, q, q2]
            return w, R, cand
        ms = [mirror_spec(s) for s in sp]
        R = np.zeros((len(F), len(mine), len(mine)), complex)
        ix = [ms.index(s) if s in ms else None for s in mine]
        for p, q in enumerate(ix):
            for p2, q2 in enumerate(ix):
                if q is not None and q2 is not None:
                    R[:, p, p2] = S[:, q, q2]
        return w, R, cand + "'"
    for pat, sets in LIKE:
        for names in sets if re.fullmatch(pat, name) else []:
            vs = [W.window(q) for q in names]
            if all(os.path.exists(v.file(n)) for v in vs for n in v.need):
                return w, borrow(w, vs), "+".join(names) + "~"
    return w, ideal(w), "ideal"


VIA_AT = 0.6                                                            # mm from a via's middle to the planes of its block


def both():
    """Via windows that hold both vias of their own net: one solved via is no stand-in for them, so each via gets its own block."""
    out = []
    for net, o in RP.by_net().items():
        c = [a[1][-1] for a, b in zip(o.segs, o.segs[1:]) if a[0] != b[0]]
        for k, (r, kw) in W.rects().items():
            if k.startswith("via") and k.endswith("_" + net) and sum(box(*r).contains(Point(q)) for q in c) > 1:
                out.append(k)
    return out


def lone_vias():
    """The vias that lie in no window (other vias are too near to cut one out): (name, net, mm along the net)."""
    names = {k: v for k, v in W.rects().items() if k not in both()}
    R = {k: box(*r) for k, (r, kw) in names.items() if not k.startswith(("board", "whole", "island", "pair", "via"))}       # a via window drives its own net's via only
    for net, o in RP.by_net().items():
        for k, (one, two) in enumerate(zip(o.segs, o.segs[1:]), 1):
            c = one[1][-1]
            if one[0] != two[0] and "via%d_%s" % (k, net) not in names and not any(r.contains(Point(c)) for r in R.values()):
                yield "lone%d_%s" % (k, net), net, sum(math.hypot(b[0] - a[0], b[1] - a[1]) for l, pts in o.segs[:k] for a, b in zip(pts, pts[1:]))


def via_block():
    """The solved via of T1_P7 with the line of its window taken off again, down to VIA_AT on both sides."""
    v = W.window("via1_T1_P7")
    if not all(os.path.exists(v.file(n)) for n in v.need):
        return None
    f, S, z, _ = FM.solved(v)
    S = S[[int(round(q / 1e8)) - 1 for q in F]]
    own = [n for n in v.ports if v.P[n]["net"] == "T1_P7"]
    o = RP.by_net()["T1_P7"]
    c = o.segs[0][1][-1]
    t = np.stack([np.exp(2j * np.pi * F * math.sqrt(EE_MESH) / C0 * (abs(v.P[n]["c"][0] - c[0]) + abs(v.P[n]["c"][1] - c[1]) - VIA_AT)) * correct(VIA_AT) for n in own], 1)
    i = [n - 1 for n in own]
    return S[:, i][:, :, i] * t[:, :, None] * t[:, None, :]


FAR, NEAR, PITCH = 0.00144, 0.0052, 1.3                                 # two lines 1.3 mm apart: far end a mm at 6 GHz, backward coefficient (sim/aslaid, solved)


def beside(pieces):
    """All plain pieces of line as one component, with the coupling of those that run side by side on one layer, to first order. It is
    solved at 1.3 mm; further off it is taken to fall as the cube of the distance (est.), and nothing is counted past 3 mm."""
    pts = []
    step = 0.5
    for k, (net, a, b, _, _, _) in enumerate(pieces):
        s = 0.0
        for l, ps in RP.by_net()[net].segs:
            for (xa, ya), (xb, yb) in zip(ps, ps[1:]):
                L = math.hypot(xb - xa, yb - ya)
                if L:
                    lo, hi = max(a, s), min(b, s + L)
                    for q in np.arange(lo + step / 2, hi, step):
                        pts.append((k, l, xa + (q - s) / L * (xb - xa), ya + (q - s) / L * (yb - ya), (xb - xa) / L, (yb - ya) / L, q - a))
                s += L
    N = 2 * len(pieces)
    S = np.zeros((len(F), N, N), complex)
    for k, p in enumerate(pieces):
        S[:, 2 * k, 2 * k + 1] = S[:, 2 * k + 1, 2 * k] = p[5]
    beta = 2 * np.pi * F * np.sqrt(EEFF) / C0
    X = np.array([p[2:4] for p in pts])
    for i, p in enumerate(pts):
        d = np.hypot(*(X - X[i]).T)
        for j in np.nonzero((d > 0.5) & (d < 3.0))[0]:
            q = pts[j]
            if q[0] <= p[0] or q[1] != p[1]:
                continue
            along = (q[2] - p[2]) * p[4] + (q[3] - p[3]) * p[5]
            same = p[4] * q[4] + p[5] * q[5]
            if abs(along) > step / 2 or abs(same) < 0.99:
                continue
            k = (PITCH / d[j]) ** 3 * step
            n, m = 2 * p[0], 2 * q[0]
            Ln, Lm = (pieces[p[0]][2] - pieces[p[0]][1]), (pieces[q[0]][2] - pieces[q[0]][1])
            sn, sm = p[6], q[6]
            for from_b in (0, 1):                                       # a wave into n's first end, then into its last
                run = Ln - sn if from_b else sn
                fwd_to_b = (same > 0) != bool(from_b)
                for to_b in (0, 1):
                    c = -1j * FAR * F / 6e9 if bool(to_b) == fwd_to_b else 2j * beta * NEAR
                    v = c * k * np.exp(-1j * beta * (run + (Lm - sm if to_b else sm)))
                    S[:, m + to_b, n + from_b] += v
                    S[:, n + from_b, m + to_b] += v
    return [w for p in pieces for w in (("line", p[3]), ("line", p[4]))], S


JOBS, _WORK = 1, None


def _call(q):
    return _WORK(q)


def spread(fn, items):
    """fn of every item, in their order, by JOBS processes that share what is loaded (forked, so fn may be any function): no solve needs another's."""
    global _WORK
    if JOBS < 2:
        yield from map(fn, items)
        return
    _WORK = fn
    with multiprocessing.get_context("fork").Pool(JOBS) as pool:
        yield from pool.imap(_call, items)


class Net:
    """All components and their connections. state: {switch: use of the throw that is on} as gen/rfplan.py names them ("P3": "T1")."""

    def __init__(self, only_ideal=False):
        self.S, self.names, self.notes, self.conn, ends = [], [], {}, [], {}
        rects, two = W.rects(), [] if only_ideal else both()
        for name in rects:
            if name in two or name == "vco" or name.startswith(("board", "whole", "island", "pair")):
                continue
            w, S, note = loaded(name, only_ideal)
            if note:
                self.notes[name] = note
            if S is None:
                continue
            S = S.copy()
            sp = w.ports
            for n, s in sp.items():
                net = w.P[n]["net"]
                k = n - 1
                if s[0] == "line" and net in RP.by_net():
                    c = w.P[n]["c"]
                    at = place(net, w.P[n]["layer"], c)
                    pads = [place(net, "F.Cu", w.P[m]["xy"]) for m, t in sp.items() if t[0] == "pad" and w.P[m]["net"] == net]
                    twin = [place(net, w.P[m]["layer"], w.P[m]["c"]) for m, t in sp.items() if t[0] == "line" and m != n and w.P[m]["net"] == net]
                    if name.startswith("jack"):
                        y = RP.by_net()[net].segs[0][1][0][1]           # the plan draws some of these from the jack, some to it
                        other = 0.0 if y < 7 or y > RP.H - 7 else RP.length(RP.by_net()[net])
                        d = abs(at - other) + 6.0                       # and the 6 mm of launch and capacitor
                    elif pads:
                        other = pads[0]
                        d = abs(at - other)
                    elif twin and n in w.drive:
                        other = twin[0]
                        d = abs(at - other) / 2                         # half at each end
                    else:
                        continue
                    t = correct(d)
                    S[:, k, :] *= t[:, None]
                    S[:, :, k] *= t[:, None]
                    ends.setdefault(net, []).append((at, other, (name, n)))
                elif s[0] == "pad" and net in RP.by_net():
                    twin = [m for m, t in sp.items() if t[0] == "pad" and w.P[m]["net"] == net and m != n]
                    if twin and net[:2] in ("EP", "TM", "LI"):
                        t = correct(RP.length(RP.by_net()[net]) / 2)
                        S[:, k, :] *= t[:, None]
                        S[:, :, k] *= t[:, None]
            self.add(name, [(name, n) for n in sp], S)
            for n, s in sp.items():                                     # the chips' pins; the meter's window has the meter's, T1M1 all others
                if s[0] == "pad" and s[1] in NAME and (name != "meter" or s[2] == "24") and not (name == "T1M1" and s[1] == "U31" and s[2] == "24"):
                    self.conn.append(((name, n), (NAME[s[1]], PIN_NAME.get(s[2], s[2]))))
        block = None if only_ideal else via_block()
        if block is not None:
            for name, net, at in lone_vias():
                self.add(name, [(name, 1), (name, 2)], block)
                ends.setdefault(net, []).extend([(at - VIA_AT, at, (name, 1)), (at + VIA_AT, at, (name, 2))])
                self.notes[name] = "via1_T1_P7"
        self.ends = ends
        self.plain, pieces = {}, []
        for net, e in ends.items():
            e.sort(key=lambda q: (round(q[0], 2), q[1] > q[0]))           # at one place, the window that lies before it first
            done = set()
            for (a, ao, pa), (b, bo, pb) in zip(e, e[1:]):              # ends that face each other: a's window lies before a, b's after b
                if ao <= a + 1e-6 and bo >= b - 1e-6 and pa not in done and pb not in done:
                    mm = b - a
                    if mm < -0.02:
                        print("OVERLAP", net, pa, pb, round(mm, 2))
                    t = piece(max(mm, 0))
                    pieces.append((net, a, max(b, a), pa, pb, t))
                    self.conn += [(pa, ("line", pa)), (pb, ("line", pb))]
                    self.plain[net] = self.plain.get(net, 0) + mm
                    done |= {pa, pb}
            loose = [q[2] for q in e if q[2] not in done]
            if loose:
                print("NOT JOINED", net, loose, [(round(q[0], 1), round(q[1], 1), q[2][0]) for q in e])
        self.add("lines", *beside(pieces))
        self.index = {p: k for k, p in enumerate(self.names)}
        self.jacks = {COAX[W.window(n).ports[1][1]]: (n, 1) for n in rects if n.startswith("jack") and "+" not in n and (n, 1) in self.index}

    def add(self, name, ports, S):
        self.S.append(S)
        self.names += list(ports)

    def solve(self, state, extra=None, att=0.0, x=None, jacks=None, at=None, ports=None):
        """S between the jacks, [k, n, n], and their names. at: only these places of F. ports: between these ports of windows, with no switch in the board."""
        if x is None:
            x, _ = SW.load()
        blocks, names = list(self.S), list(self.names)
        for s in REF if ports is None else ():
            if s[0] == "A":
                q = np.zeros((len(F), 2, 2), complex)
                q[:, 0, 1] = q[:, 1, 0] = 10 ** (-(att + 1.3 + 0.5 * F / 6e9) / 20)      # est: PE43711's own loss, matched
                blocks.append(q)
                names += [(s, "RF1" if False else "5"), (s, "14")]
                continue
            on = RP.throw_of(s, state[s])
            ex = None if extra is None else [tuple(e) for e in extra]
            key = (on, None if ex is None else str(ex), str(x[:4]))
            if key not in _CACHE:
                full = SW.smatrix(x, F, on, None if ex is None else ex[SW.CLASS[on]])
                _CACHE[key] = full
            blocks.append(_CACHE[key])
            names += [(s, "RFC")] + [(s, t) for t in SW.THROWS]
        ix = {p: k for k, p in enumerate(names)}
        N = len(names)
        P = np.full(N, -1)
        for a, b in self.conn:
            if a in ix and b in ix:
                assert P[ix[a]] == -1 and P[ix[b]] == -1, (a, b)
                P[ix[a]], P[ix[b]] = ix[b], ix[a]
        inner = np.where(P >= 0)[0]
        pos = {k: q for q, k in enumerate(inner)}
        jn = jacks or list(self.jacks)
        ext = [ix[self.jacks[j]] for j in jn] if ports is None else [ix[p] for p in ports]
        at = range(len(F)) if at is None else at
        out = np.zeros((len(at), len(ext), len(ext)), complex)
        perm = np.array([pos[P[k]] for k in inner])
        offs = np.cumsum([0] + [b.shape[1] for b in blocks])
        for r, k in enumerate(at):
            S = np.zeros((N, N), complex)
            for o, b in zip(offs, blocks):
                S[o:o + b.shape[1], o:o + b.shape[1]] = b[k]
            Sii = S[np.ix_(inner, inner)]
            M = np.eye(len(inner), dtype=complex)
            M = M[perm] - Sii                                           # a = P b: b_i = S_ii a_i + S_ie a_e and a_i = P b_i, so (P - S_ii) a_i = S_ie a_e
            ai = np.linalg.solve(M, S[np.ix_(inner, ext)])
            out[r] = S[np.ix_(ext, ext)] + S[np.ix_(ext, inner)] @ ai
        return out, jn


_CACHE = {}
IDLE = {}
for _j in range(1, 9):
    IDLE["P%d" % _j], IDLE["E%d" % _j] = "LOAD", "JACK"                 # as the pull resistors leave them
for _i in range(1, 5):
    IDLE["T%d" % _i], IDLE["X%d" % _i] = "X", "LOAD"
IDLE["M1"] = IDLE["M4"] = "LOAD"


def state_of(pairs):
    st = dict(IDLE)
    for i, j in pairs:
        for s, w in RP.route(i, j)[1]:
            st[s] = w
    return st


db = lambda v: 20 * np.log10(np.abs(v) + 1e-12)                         # noqa: E731


WANT = {1: 60.0, 6: 45.0}                                                # PLAN.md, section 7


def isolation(N):
    """Two routes on together, all 336 pairs: what goes in at one's instrument and comes out at the other's port, the worse of the two ways,
    the largest within 0.2 GHz of 1 and of 6 GHz. In dB, against what goes in (the routes' own loss is in it), as sim/aslaid/cascade.py.

    "with_jacks": the same with what goes from a jack to the one beside it, which no window here has (each holds one jack). From
    two_jacks.py, to first order and in the worst phase: where the two instruments' jacks are neighbours, what the first puts into the
    second's line goes on along the second route; where the two ports' jacks are, what comes along the first route goes out of the second
    jack. The same for jacks two apart (28 mm), where that is solved; three apart is taken for nothing. The amplitudes are added to the
    chain's, so it is an upper bound."""
    import two_jacks as TJ
    R = [(i, j) for i in range(1, 5) for j in range(1, 9)]
    at = {g: [int(np.argmin(abs(F - (g + d) * 1e9))) for d in (-0.2, 0, 0.2)] for g in WANT}
    out = {g: [] for g in WANT}
    both = {g: [] for g in WANT}
    jack = {(kind, d): TJ.leak(kind, F, apart=d) for kind in "IB" for d in (1, 2)}
    solved = all(jack[kind, 1] is not None for kind in "IB")
    near = lambda kind, d, ks: jack[kind, d][ks] if (kind, d) in jack and jack[kind, d] is not None else 0.0   # noqa: E731

    def pair(q):
        (i, j), (k, l) = q
        try:
            st = state_of([(i, j), (k, l)])
        except KeyError:
            return []
        got = []
        for g, ks in at.items():
            S, _ = N.solve(st, jacks=["I%d" % i, "B%d" % j, "I%d" % k, "B%d" % l], at=ks)
            v = [max(abs(S[:, 3, 0]).max(), abs(S[:, 1, 2]).max())]
            if solved:
                ci, cb = near("I", abs(i - k), ks), near("B", abs(j - l), ks)
                v.append(max((abs(S[:, 3, 0]) + ci * abs(S[:, 3, 2]) + cb * abs(S[:, 1, 0])).max(),
                             (abs(S[:, 1, 2]) + ci * abs(S[:, 1, 0]) + cb * abs(S[:, 3, 2])).max()))
            got.append((g, [(round(-float(db(x)), 1), "I%d-B%d" % (i, j), "I%d-B%d" % (k, l)) for x in v]))
        return got
    for got in spread(pair, [(p, r) for q, p in enumerate(R) for r in R[q + 1:] if p[0] != r[0] and p[1] != r[1]]):
        for g, v in got:
            for keep, x in zip((out, both), v):
                keep[g].append(x)
    res = {}
    for g, L in out.items():
        L.sort()
        res["%d" % g] = dict(worst=L[:8], middle=L[len(L) // 2][0], under=sum(x[0] < WANT[g] for x in L), pairs=len(L))
        print("routes on together at %d GHz: worst %.1f dB (%s with %s), middle %.1f; %d of %d under the wanted %.0f dB" % (g, *L[0], L[len(L) // 2][0], res["%d" % g]["under"], len(L), WANT[g]), flush=True)
        print("   ", "  ".join("%.1f %s/%s" % x for x in L[:8]))
        if solved:
            J = sorted(both[g])
            moved = sorted((a[0] - b[0], b[1], b[2]) for a, b in zip(sorted(out[g], key=lambda x: x[1:]), sorted(both[g], key=lambda x: x[1:])))
            res["%d" % g]["with_jacks"] = dict(worst=J[:8], middle=J[len(J) // 2][0], under=sum(x[0] < WANT[g] for x in J),
                                               most_moved=[[round(m[0], 1), m[1], m[2]] for m in moved[-3:]],
                                               jack_db={"%s%d" % k: round(-float(db(v[at[g][1]])), 1) for k, v in jack.items() if v is not None})
            print("    with the jacks' own coupling, an upper bound: worst %.1f dB (%s with %s), middle %.1f; %d under the wanted %.0f dB; "
                  "a pair loses at most %.1f dB (%s with %s)" % (*J[0], J[len(J) // 2][0], res["%d" % g]["with_jacks"]["under"], WANT[g], *moved[-1]), flush=True)
            print("   ", "  ".join("%.1f %s/%s" % x for x in J[:8]))
    return res


def link(N, j=3, k=6):
    """Port j to port k by way of trunk 1, the two attenuators and trunk 4 (M1's and M4's commons are the trunks): loss at 0 dB, and what
    comes by other ways when they are set to 63 dB."""
    st = dict(IDLE, M1="LINK", M4="LINK", T1="P%d" % j, T4="P%d" % k)
    st.update({"P%d" % j: "T1", "P%d" % k: "T4"})
    r, steps = {}, (0, 20, 40, 63)
    for a, S in zip(steps, spread(lambda a: N.solve(st, att=a / 2, jacks=["B%d" % j, "B%d" % k])[0], steps)):      # two in a row, half each
        at = [int(np.argmin(abs(F - g * 1e9))) for g in (1, 3, 6)]
        r["%d" % a] = dict(through=[round(-float(db(S[q, 1, 0])), 2) for q in at], rl=[round(-float(db(S[q, 0, 0])), 1) for q in at])
        print("link B%d to B%d, %2d dB set: %s dB through at 1, 3, 6 GHz; return loss at the first %s" % (j, k, a, r["%d" % a]["through"], r["%d" % a]["rl"]), flush=True)
    return r


def links(N, only=None):
    """Every link the switches allow, port j on trunk 1 and port k on trunk 4: the loss with 0 dB set, what still comes with the attenuators taken out
    (the largest within 0.2 GHz), and the setting up to which that leak makes less than 1 dB of error (it is 19.3 dB under the signal there).
    "good_to_with_jacks", for two ports whose jacks are neighbours or two apart: the same with what goes from one jack's coax straight out
    of the other's (two_jacks.py, B3 with B4 and with B5), added in the worst phase: an upper bound of the leak."""
    import two_jacks as TJ
    at = [int(np.argmin(abs(F - (g + d) * 1e9))) for g in (1, 3, 6) for d in (-0.2, 0, 0.2)]
    cc = {d: TJ.leak("B", F[at], to="coax", apart=d) for d in (1, 2)}
    out = {}

    def one(q):
        j, k = q
        try:
            [RP.throw_of(*q) for q in (("T1", "P%d" % j), ("P%d" % j, "T1"), ("T4", "P%d" % k), ("P%d" % k, "T4"))]
        except Exception:                                               # trunk 1 does not reach port 1, nor trunk 4 port 8
            return None
        st = dict(IDLE, M1="LINK", M4="LINK", T1="P%d" % j, T4="P%d" % k)
        st.update({"P%d" % j: "T1", "P%d" % k: "T4"})
        a, b = (-db(N.solve(st, att=q, jacks=["B%d" % j, "B%d" % k], at=at)[0][:, 1, 0]) for q in (0, 200))
        t, l = [float(a[q]) for q in (1, 4, 7)], [float(b[q:q + 3].min()) for q in (0, 3, 6)]
        r = dict(through=[round(v, 1) for v in t], leak=[round(v, 1) for v in l], good_to=[round(y - x - 19.3, 1) for x, y in zip(t, l)])
        if cc.get(abs(j - k)) is not None:
            lj = [float((-db(10 ** (-b[q:q + 3] / 20) + cc[abs(j - k)][q:q + 3])).min()) for q in (0, 3, 6)]
            r.update(good_to_with_jacks=[round(y - x - 19.3, 1) for x, y in zip(t, lj)], jacks_apart=abs(j - k))
        return "B%d-B%d" % (j, k), r
    out.update(q for q in spread(one, only or [(j, k) for j in range(1, 9) for k in range(1, 9) if j != k]) if q)
    for q, g in enumerate((1, 3, 6)):
        v = sorted((o["good_to"][q], n) for n, o in out.items())
        print("links at %d GHz: loss %.1f to %.1f dB; under 1 dB of error to a setting of %.1f dB (%s), middle %.1f" % (
            g, min(o["through"][q] for o in out.values()), max(o["through"][q] for o in out.values()), *v[0], v[len(v) // 2][0]), flush=True)
        for d, words in ((1, "neighbours"), (2, "two apart")):
            v = sorted((o["good_to_with_jacks"][q], n) for n, o in out.items() if o.get("jacks_apart") == d)
            if v:
                print("    two ports whose jacks are %s, with the jacks' own coupling (an upper bound of the leak): to a setting of %.1f dB (%s) at the "
                      "least, %.1f at the most (%s)" % (words, *v[0], *v[-1]), flush=True)
    return out


def main():
    global JOBS
    alone = "ideal" in sys.argv                                         # every window as plain line: what the switches and lines do alone
    JOBS = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 1
    N = Net(only_ideal=alone)
    print("windows: %d; ports %d; stand-ins: %s" % (len(W.rects()) - 1, len(N.names), ", ".join("%s<%s" % q for q in sorted(N.notes.items()))))
    x, ext = SW.load()
    G = [1, 3, 6]
    k = [int(np.argmin(abs(F - g * 1e9))) for g in G]
    out = dict(routes={}, stand_ins=N.notes, plain_mm={n: round(v, 1) for n, v in N.plain.items()})
    both_ways = [((i, j), e) for i in range(1, 5) for j in range(1, 9) for e in (None, ext)]
    got = spread(lambda q: N.solve(state_of([q[0]]), extra=q[1], jacks=["I%d" % q[0][0], "B%d" % q[0][1]])[0], both_ways)
    for i in range(1, 5):
        for j in range(1, 9):
            S, M = next(got), next(got)
            gd = -np.gradient(np.unwrap(np.angle(S[:, 1, 0])), 2 * np.pi * F) * 1e9
            band = F <= 6.01e9
            r = dict(loss=[round(-float(db(S[q, 1, 0])), 2) for q in k], loss_max=[round(-float(db(M[q, 1, 0])), 2) for q in k],
                     rl_board=[round(-float(db(S[q, 1, 1])), 1) for q in k], rl_inst=[round(-float(db(S[q, 0, 0])), 1) for q in k],
                     rl_board_worst=[round(-float(db(S[band, 1, 1]).max()), 1), round(float(F[band][np.argmax(db(S[band, 1, 1]))]) / 1e9, 1)],
                     rl_inst_worst=[round(-float(db(S[band, 0, 0]).max()), 1), round(float(F[band][np.argmax(db(S[band, 0, 0]))]) / 1e9, 1)],
                     delay_ns=[round(float(gd[band].min()), 3), round(float(np.median(gd[band])), 3), round(float(gd[band].max()), 3)])
            out["routes"]["I%d-B%d" % (i, j)] = r
            print("I%d-B%d  loss %5.2f %5.2f %5.2f (most %5.2f %5.2f %5.2f)  RL board %4.1f %4.1f %4.1f, worst %4.1f at %.1f | inst %4.1f %4.1f %4.1f, worst %4.1f at %.1f | delay %.3f..%.3f ns" % (
                (i, j) + tuple(r["loss"]) + tuple(r["loss_max"]) + tuple(r["rl_board"]) + tuple(r["rl_board_worst"]) + tuple(r["rl_inst"]) + tuple(r["rl_inst_worst"]) + (r["delay_ns"][0], r["delay_ns"][2])), flush=True)
    out["link"], out["links"], out["isolation"] = link(N), links(N), isolation(N)
    import two_jacks as TJ                                              # what no window here has: a jack and the one beside it, 14 mm away
    hz = [g * 1e9 for g in G]
    for d, key, words in ((1, "jacks", "next"), (2, "jacks_two_apart", "next but one")):
        if all(TJ.leak(kind, hz, apart=d) is not None for kind in "IB"):
            out[key] = {kind: {to: [round(-float(db(v)), 1) for v in TJ.leak(kind, hz, to, apart=d)] for to in ("coax", "line")} for kind in "IB"}
            print("from a jack's coax, dB at 1, 3, 6 GHz: out of the %s instrument jack's coax %s, into its line %s; board ports %s, %s" % (
                words, out[key]["I"]["coax"], out[key]["I"]["line"], out[key]["B"]["coax"], out[key]["B"]["line"]), flush=True)
    to = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(HERE, "routes_switches_only.json" if alone else "routes.json")
    json.dump(out, open(to, "w"), indent=1)


if __name__ == "__main__":
    main()
