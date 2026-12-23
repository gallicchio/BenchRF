"""Small-signal calculations for the review. Run with EM after physical.py and wiring.py."""
from collections import Counter, defaultdict
from cmath import phase
from itertools import product
from math import degrees, dist, log10, pi
import sys

import numpy as np
from scipy.optimize import brentq
import skrf

from physical import load, root

values, pins, parts, tracks, vias, zones = load()
sys.path.insert(0, str(root / "sim/aslaid"))
import cascade as model


def db(x):
    return -20 * log10(abs(x))


def par(a, b):
    return a*b/(a+b)


lengths = defaultdict(float)
count = Counter(net for net, *_ in vias)
for net, layer, width, a, b in tracks:
    if width == .32:
        lengths[net] += dist(a, b)


# PE42482 T3, 1/8, 2/7, 3/6, 4/5. Mean line loss from the project's 2D solution.
typ = {1: [.8, .9, .9, 1.1], 3: [.9, 1., 1.1, 1.3], 6: [1.1, 1.3, 1.2, 1.4]}
maximum = {1: [1, 1.1, 1.1, 1.3], 3: [1.5, 1.6, 1.7, 1.9], 6: [1.9, 2.3, 2.2, 2.2]}
att = {1: .0055, 3: .0143, 6: .0266}
throws = [24, 2, 4, 6, 13, 15, 17, 19]


def selected(u, net):
    return next(i for i, p in enumerate(throws, 1) if pins["U"+str(u)][str(p)] == net)


def leg(i, j):
    x = (i <= 2 and j == 1) or (i >= 3 and j == 8)
    bus = f"{'X' if x else 'T'}{i}_P{j}"
    nodes = [bus, f"EP{j}", f"BP{j}", f"BJ{j}"]
    if i in (1, 4):
        nodes.insert(0, f"TM{i}")
    seq = [selected(40+j, bus), selected(50+j, f"BP{j}")]
    if x:
        nodes.append(f"T{i}_X{i}")
        seq += [selected(10+i, nodes[-1]), selected(20+i, bus)]
    else:
        seq.append(selected(10+i, bus))
    return nodes, seq


def calc(g, nodes, seq, jacks):
    f = g * 1e9
    pieces = [db(model.launch(f)[0, 1, 0]) for _ in jacks]
    pieces.extend(db(model.group(k, f)[0, 1, 0]) for k in jacks)
    nv = sum(count[n] for n in nodes)
    assert all(lengths[n] for n in nodes)
    pieces.extend([nv*db(model.via(f)[0, 1, 0]), sum(lengths[n] for n in nodes)*att[g]])
    for table in (typ, maximum):
        pieces.append(sum(table[g][min(s, 9-s)-1] for s in seq))
    return pieces


nodes, seq = leg(2, 4)
nodes = ["IJ2", "IP2"] + nodes
print("I2-B4 widths .32", [(n, round(lengths[n], 4), count[n]) for n in nodes], "throws P,E,T", seq)
for g in typ:
    p = calc(g, nodes, seq, ["inst", "board"])
    print(g, "GHz launches, groups, transitions, line, sw typ/max", np.round(p, 4),
          "IL typ/max", round(sum(p[:-1]), 4), round(sum(p[:-2])+p[-1], 4))
    f = g * 1e9
    rng = np.random.default_rng(818)
    for w in [False, True]:
        m = model.route_s(2, 4, f, lengths, w, rng)
        print("  phase draws, maximum losses?", w, "IL p50/95/max; RL p5/50",
              np.percentile(-20*np.log10(abs(m[:, 1, 0])), [50, 95, 100]).round(3),
              np.percentile(-20*np.log10(abs(m[:, 1, 1])), [5, 50]).round(3))
    print("  nonpassive /400, RF1..4:", [sum(np.linalg.svd(
        model.switch(f"RF{k}", f, rng, False, True), compute_uv=False)[:, 0] > 1) for k in range(1, 5)])


for g in (1, 6):
    def half(i, j, mode):
        n, s = leg(i, j)
        sw = s + [selected(30+i, mode)]
        if mode in ("METER", "SOURCE"):
            n.append(mode)
        return sum(calc(g, n, sw, ["board"])[:-1])

    meter = [half(1, j, "METER") for j in range(1, 9)]
    source = [half(4, j, "SOURCE") for j in range(1, 9)]
    feed = lengths["SRC_A"]*att[g]+2*db(model.via(g*1e9)[0, 1, 0])
    print(g, "GHz meter to pad B1-8", np.round(meter, 3))
    print(g, "GHz source after splitter to B1-8", np.round(source, 3), "feed to splitter", round(feed, 3))
    middle = sum(calc(g, ["LINK1", "LINKM", "LINK4"], [], [])[:-1]) + 2*{1: 1.3, 6: 2.4}[g]
    links = {(j, k): middle + half(1, j, "LINK1") + half(4, k, "LINK4")
             for j in range(1, 9) for k in range(1, 9) if j != k}
    print(g, "GHz link middle, min, max, B4-B5, B5-B4",
          np.round([middle, min(links.values()), max(links.values()), links[4, 5], links[5, 4]], 3))


for g, r, c in ((.9, 1500, .33), (1.9, 950, .38), (2.2, 810, .39), (3.6, 300, .33), (5.8, 110, .05)):
    zin = 1/(1/r + 2j*pi*g*c*.001)
    vt = 2*par(50, 82.5)/(50*(1+(93.1+par(50, 82.5))/par(33, zin)))
    vref = 2*par(52.3, zin)/(50 + par(52.3, zin))
    zp = par(82.5, 93.1+par(33, zin))
    print(g, "GHz Zin", round(zp, 3) if not isinstance(zp, complex) else np.round(zp, 3),
          "RL, relative pad dB", round(db((zp-50)/(zp+50)), 2), round(db(vt/vref), 3))
rs = 16.5
print("star Zin, IL", rs+(50+rs)/2, db(2*50/(3*(50+rs))))
for nh, pf in [(0, 0), (.15, 0), (.3, 0), (.3, .1), (.6, 0)]:
    w = 2*pi*6e9
    z = 1/(1/(49.9+1j*w*nh*1e-9) + 1j*w*pf*1e-12)
    print(nh, "nH", pf, "pF load RL dB", round(db((z-50)/(z+50)), 2))
for nh in (.2, .4, .6):
    x = 2*pi*6*nh
    print("block", nh, "nH at 6GHz: IL,RL", round(db(100/(100+1j*x)), 3), round(db(x/(100+1j*x)), 2))


def loop(n, kv=1., rset=5100, r2=820, r3=2000, c1=330e-12, c2=6.8e-9, c3=150e-12):
    def gain(f):
        s = 2j*pi*f
        y = s*(c1 + c2/(1+s*r2*c2) + c3/(1+s*r3*c3))
        return (1.63*4/rset)*kv*1e8/(n*s*y*(1+s*r3*c3))
    fc = brentq(lambda f: abs(gain(f))-1, 1e3, 2e6)
    bw = brentq(lambda f: abs(gain(f)/(1+gain(f)))-.5**.5, fc, 5e6)
    return fc/1e3, 180+degrees(phase(gain(fc))), bw/1e3


for n in (120, 180, 240):
    for kv in (.5, 1., 1.5):
        mid = loop(n, kv)
        corners = [loop(n, kv, *vals) for vals in product(*[
            [v*(1-t), v*(1+t)] for v, t in zip((5100, 820, 2000, 330e-12, 6.8e-9, 150e-12),
                                                (.01, .01, .01, .05, .10, .05))])]
        print("N, Kv multiplier; crossover kHz, PM deg, closed -3dB kHz (central, low, high)", n, kv,
              np.round(mid, 2), np.min(corners, axis=0).round(2), np.max(corners, axis=0).round(2))


for v in [-25, 0, 25]:
    vals = []
    for rv, rs, rt, rb in product((2.475, 2.525), (.99, 1.01), (.99, 1.01), (.99, 1.01)):
        pin = (v/rs + rv*10/rt)/(1/rs + 10/rt + 10/rb)
        reported = 2.5*(21*pin/rv-10)
        zero = 2.5*(21*rb/(rt+rb)-10)-1.25
        vals.append([pin, reported, reported-zero, rv-pin])
    print("Vjack, Vpin, raw, zeroed, headroom; corners no droop", v,
          np.min(vals, axis=0).round(5), np.max(vals, axis=0).round(5))


for w, gap, h in [(.32, .25, .2104), (.30, .27, .2104), (.34, .23, .2104),
                  (.32, .25, .19), (.32, .25, .23), (.32, 1., .2104)]:
    line = skrf.media.CPW(skrf.Frequency(1, 6, 6, "GHz"), w=w/1000, s=gap/1000, h=h/1000,
                          t=35e-6, ep_r=4.4, tand=.02, has_metal_backside=True)
    print("bare CPWG", w, gap, h, "Z0 (1,3,6 GHz)", line.z0[[0, 2, 5]].round(2),
          "loss dB/mm", (line.alpha[[0, 2, 5]]*8.686e-3).round(5))
