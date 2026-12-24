#!/usr/bin/env python3
"""The launch's pad section in 2D, with no 3D mesh in it: the jack's round pin on its pad, the voids, the pour below. Laplace on a square grid.

    python3 sim/field/pad2d.py           the section's impedance for some voids, and what a jack - pad section - line then reflects

It leaves out what is at the two ends (the ground's way from the flange through the legs, the taper), so it checks the size of the
3D solves' answer and which way each change goes, not the third figure.
"""
import os
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as FM                                                      # noqa: E402

LG, C0 = FM.LG, 299.792458                                              # mm/ns
ZF0, ZF1, ZB0, ZB1, ZPL = FM.ZF0, FM.ZF1, FM.ZB0, FM.ZB1, FM.em3d.ZPL


def section(void_w=3.0, voids="1234", pad_w=1.5, pin=True, er=None, h=0.02, X=7.0, up=4.0, down=2.0):
    """(Z0, eeff) of the pad's cross-section, half of it by symmetry."""
    er = dict(FM.ER, **(er or {}))
    x = np.arange(0, X + h / 2, h)
    z = np.arange(-down, ZF1 + up + h / 2, h)
    xx, zz = np.meshgrid(x, z, indexing="ij")
    t = h / 2 + 1e-9
    lay = lambda a, b: (zz > a - t) & (zz < b + t)                      # noqa: E731
    hot = lay(ZF0, ZF1) & (xx < pad_w / 2 + 1e-9)
    if pin:
        hot |= xx ** 2 + (zz - ZF1 - LG.PIN_D / 2) ** 2 < (LG.PIN_D / 2) ** 2 + 1e-9
    gnd = lay(ZB0, ZB1) | lay(ZF0, ZF1) & (xx > LG.PAD_W / 2 + LG.GAP_PAD - 1e-9)
    leg = abs(xx - LG.PITCH) < FM.LEG_W / 2
    gnd |= leg & (lay(ZF1, ZF1 + FM.LEG_T) | lay(ZB0 - FM.LEG_T, ZB0))
    for q in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu"):
        gnd |= (abs(zz - ZPL[q]) < t) & (xx > (void_w / 2 if q[2] in voids else 0) - 1e-9)
    gnd |= (xx > X - t) | (zz < -down + t) | (zz > ZF1 + up - t)
    cz = (z[:-1] + z[1:]) / 2                                           # cells: a constant in each
    cell = np.ones(len(cz))
    for a, b, m in FM.LS.SLABS:
        cell[(cz > a) & (cz < b)] = er[m]
    nx, nz = xx.shape
    idx = np.arange(nx * nz).reshape(nx, nz)

    def cap(ec):
        w = np.ones((nx, 1))
        w[0] = 0.5                                                      # half cells on the symmetry line
        ez = np.repeat(ec[None], nx, 0) * w                             # links along z, between z[k] and z[k+1]
        side = np.r_[ec[0], (ec[:-1] + ec[1:]) / 2, ec[-1]]
        ex = np.repeat(side[None], nx - 1, 0)
        i = np.r_[idx[:, :-1].ravel(), idx[:-1].ravel()]
        j = np.r_[idx[:, 1:].ravel(), idx[1:].ravel()]
        v = np.r_[ez.ravel(), ex.ravel()]
        L = sp.coo_matrix((np.r_[v, v], (np.r_[i, j], np.r_[j, i])), (nx * nz,) * 2).tocsr()
        L = sp.diags(np.asarray(L.sum(1)).ravel()) - L
        phi = np.where(hot, 1.0, 0.0).ravel()
        fix = (hot | gnd).ravel()
        A = L[~fix][:, ~fix]
        phi[~fix] = sl.spsolve(A.tocsc(), -(L[~fix][:, fix] @ phi[fix]))
        return 2 * float(phi @ (L @ phi)) * 8.8541878e-12               # F/m, both halves
    c, c0 = cap(cell), cap(np.ones(len(cz)))
    return 1 / (299792458.0 * np.sqrt(c * c0)), c / c0


def reflects(secs, zl=49.9, zc=50.0, f=(1, 2, 3, 4, 5, 6, 8)):
    """|S11| in 50 ohm of sections [(Z, eeff, mm)] between the jack and the line."""
    out = []
    for g in f:
        z = zl
        for Z, e, L in reversed(secs):
            t = np.tan(2 * np.pi * g * np.sqrt(e) * L / C0)
            z = Z * (z + 1j * Z * t) / (Z + 1j * z * t)
        out.append(abs((z - zc) / (z + zc)))
    return np.array(out)


if __name__ == "__main__":
    for name, k, zl in (("as laid", {}, 49.9), ("half the step", dict(h=0.01), 49.9), ("sim/launch's laminate and line", dict(er={"prepreg": 4.4, "core": 4.6}), 53.0),
                        ("void 2.4", dict(void_w=2.4), 49.9), ("void 2.0", dict(void_w=2.0), 49.9), ("void 1.6", dict(void_w=1.6), 49.9),
                        ("voids in In1, In2 only", dict(voids="12"), 49.9)):
        a = section(**k)
        b = section(pin=False, **k)
        r = reflects([(*a, LG.PIN_LEN), (*b, LG.PAD_LEN - LG.PIN_LEN)], zl)
        print("%-34s pin and pad %.1f ohm, eeff %.2f; |S11| at 1 2 3 4 5 6 8 GHz: %s" % (name, *a, " ".join("%.3f" % v for v in r)), flush=True)
