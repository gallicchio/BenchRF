#!/usr/bin/env python3
"""A picture of the two halves and the board from their STL files, without a display: mech/view.py OUT.png [turn tilt]"""
import math
import os
import re
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


def stl(path):
    v = np.array(re.findall(r"vertex (\S+) (\S+) (\S+)", open(path).read()), float)
    return v.reshape(-1, 3, 3)


def block(x0, y0, z0, x1, y1, z1):
    P = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([P[[a, b, c]] for a, b, c, d in q] + [P[[a, c, d]] for a, b, c, d in q])


def draw(things, out, turn=20, tilt=45, scale=8):
    a, b = math.radians(turn), math.radians(tilt)
    R = np.array([[1, 0, 0], [0, math.sin(b), math.cos(b)], [0, -math.cos(b), math.sin(b)]]) @ np.array(
        [[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    T = [(t @ R.T, col) for t, col in things]
    lo = np.min([t.reshape(-1, 3).min(0) for t, _ in T], 0)
    hi = np.max([t.reshape(-1, 3).max(0) for t, _ in T], 0)
    w, h = int((hi[0] - lo[0]) * scale) + 20, int((hi[1] - lo[1]) * scale) + 20
    Z, img = np.full((h, w), -1e9), np.full((h, w, 3), 255, np.uint8)
    light = np.array([-0.3, 0.5, 0.81])
    for tri, col in T:
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        L = np.linalg.norm(n, axis=1)
        for t, nn, l in zip(tri, n, L):
            if l < 1e-9 or nn[2] <= 0:
                continue
            p = (t[:, :2] - lo[:2]) * scale + 10
            x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0)
            x1, y1 = np.ceil(p.max(0)).astype(int) + 1
            X, Y = np.meshgrid(np.arange(x0, min(x1, w)), np.arange(y0, min(y1, h)))
            d = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
            if abs(d) < 1e-9 or not X.size:
                continue
            u = ((p[1, 1] - p[2, 1]) * (X - p[2, 0]) + (p[2, 0] - p[1, 0]) * (Y - p[2, 1])) / d
            v = ((p[2, 1] - p[0, 1]) * (X - p[2, 0]) + (p[0, 0] - p[2, 0]) * (Y - p[2, 1])) / d
            z = u * t[0, 2] + v * t[1, 2] + (1 - u - v) * t[2, 2]
            m = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (z > Z[Y, X])
            Z[Y[m], X[m]] = z[m]
            img[Y[m], X[m]] = np.clip(np.array(col) * (0.35 + 0.65 * max(0, nn @ light / l)), 0, 255)
    Image.fromarray(img[::-1]).save(out)


if __name__ == "__main__":
    up = np.array([0, 90, 0])
    things = [(stl(os.path.join(HERE, "base.stl")), (150, 150, 160)), (block(-100, -74, -1.6, 100, 0, 0), (40, 120, 60)),
              (stl(os.path.join(HERE, "lid.stl")) + up, (120, 170, 220))]
    draw(things, sys.argv[1], *[float(v) for v in sys.argv[2:4]])
