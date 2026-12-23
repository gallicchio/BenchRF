"""Static, symmetric half line. Compare charge per volt in air and in dielectric.

Dimensions in mm; a rectangular strip at the mean of top and bottom widths.
This uses rectangular flux cells, not the project's field solver.
"""
from math import ceil, sqrt

import numpy as np
from scipy.constants import c, epsilon_0
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve


def grid(pieces):
    start = pieces[0]
    mesh = [start]
    for stop, step in pieces[1:]:
        mesh.extend(np.linspace(start, stop, ceil((stop-start)/step)+1)[1:])
        start = stop
    return np.asarray(mesh)


def line(h=.2104, a=.15555, b=.41445, mask=3.80, er=4.40, ds=.004):
    t, coat = .035, .0152
    x = grid([0, (a, ds), (a+coat, ds), (b-coat, ds), (b, ds),
              (b+.12, ds), (b+.35, 4*ds), (4, 16*ds)])
    y = grid([-h, (0, ds), (.0305, ds), (t, ds), (t+coat, ds),
              (.18, ds), (.6, 4*ds), (4, 16*ds)])
    X, Y = np.meshgrid(x, y)
    idx = np.arange(X.size).reshape(X.shape)
    # Fix V=0 at the backside plane and coplanar ground, +1 at the trace.
    # Zero normal flux at symmetry plane, top and far lateral boundary.
    sig = (X <= a) & (Y >= 0) & (Y <= t)
    gnd = (Y == -h) | ((X >= b) & (Y >= 0) & (Y <= t))
    unknown = ~(sig | gnd).ravel()
    xx, yy = np.meshgrid((x[1:]+x[:-1])/2, (y[1:]+y[:-1])/2)
    covered = (yy < .0305) | ((yy < t+coat) & ((xx < a+coat) | (xx > b-coat)))
    eps = np.where(yy < 0, er, np.where(covered, mask, 1.))
    left = np.r_[idx[:, :-1].ravel(), idx[:-1, :].ravel()]
    right = np.r_[idx[:, 1:].ravel(), idx[1:, :].ravel()]
    ratio = np.diff(y)[:, None]/np.diff(x)

    def capacitance(e):
        # Each cell contributes half the corresponding face flux to either node.
        ex = np.pad(e*ratio/2, ((1, 1), (0, 0)))
        ey = np.pad(e/ratio/2, ((0, 0), (1, 1)))
        k = np.r_[(ex[1:]+ex[:-1]).ravel(), (ey[:, 1:]+ey[:, :-1]).ravel()]
        mat = coo_matrix((np.r_[k, -k, -k, k],
                          (np.r_[left, left, right, right], np.r_[left, right, left, right]))).tocsr()
        voltage = sig.astype(float).ravel()
        voltage[unknown] = spsolve(mat[unknown, :][:, unknown], -(mat @ voltage)[unknown])
        return 2*epsilon_0*np.dot(voltage, mat @ voltage)

    air, board = capacitance(1.), capacitance(eps)
    print(f"mesh {ds*1000:.1f}um, h={h}, w={2*a:.4f}, gap={b-a:.4f}, mask={mask}, er={er}, "
          f"C0={air*1e12:.3f}, C={board*1e12:.3f} pF/m, eeff={board/air:.3f}, Z={1/(c*sqrt(air*board)):.3f}")


for ds in (.008, .004, .002):
    line(ds=ds)
line(mask=1.)
line(a=.16, b=.41)
line(h=.274)
line(b=.87155)
line(er=4.30, mask=3.71)
