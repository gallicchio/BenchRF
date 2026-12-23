#!/usr/bin/env python3
"""The end-launch SMA (Amphenol RF 132322, LCSC C42394535) onto CostasLink-FMC's six-layer stack, in openEMS.

    python3 sim/launch/endlaunch.py --voids In1,In2 [--void-w 3.0] [--void-len 4.25] [--taper 1.0] [--threads 4]

Why: the through-hole right-angle jack's launch onto a top-layer line is a 0.8-1.0 pF shunt at 5.8 GHz (S11 -3 to
-4 dB, sim/launch/antipad_*.log): the trace leaves the pad on the top and the barrel and the pin below the board hang
off it as an open stub. An end-launch jack has no hole: its pin lies on a pad at the board's edge.

The drawing (datasheets/rf/end_launch/amphenol_132322_C42394535.pdf, read 2026-11-26): pin 0.76 mm round, reaching
3.81 mm onto the board; the recommended layout's top pads 1.50 mm wide on a 2.77 mm pitch, the centre pad 4.25 mm long
from the edge, the ground pads 3.95 mm long from 0.30 mm in; on the bottom two 1.50 x 3.95 mm pads on 5.54 mm; board
1.57 mm (slot 1.73); flange 6.35 mm square; 50 ohm, DC-18 GHz, VSWR 1.3 max (the connector's own).

The model, x along the line (0 at the board's edge, the board at x > 0), z up (B.Cu at 0, F.Cu at Z_F):
  - a 50 ohm PTFE coax (1.27 / 4.10 mm, the SMA's) along x inside the connector, its axis one pin radius above F.Cu,
    stepping to the 0.76 mm pin at the face; the flange a metal plate at the face with the coax's bore;
  - the pin on the centre pad; the four legs (0.81 mm) on the ground pads, top and bottom;
  - the top pour with the layout's 1.27 mm gap beside the centre pad, then a taper from 1.50 mm to the 0.30 mm line
    and from the 1.27 mm gap to the line's 0.25 mm (sim/xsec.py: 49.8 ohm), along which a via fence runs;
  - voids in the inner planes named by --voids under the centre pad (the pad's reference then lies deeper: In3 at
    0.81 mm below the top with In1 and In2 voided, In4 at 1.21 mm with In3 too);
  - ground vias down each ground pad (three, 0.45 mm on 0.25 mm drills) and the fence (0.675 mm off the line's
    centre, 1.2 mm apart: gen/copper.fences).
Reports |S11| over 3.9-7.2 GHz (CLAUDE_PCB.md section 14's band), at 5.0 / 5.5 / 5.8 / 6.0 / 6.5 GHz, and the pass
(better than 15 dB return loss throughout 4.9-6.0 GHz), as JSON on the last line.
"""
import argparse
import json
import os
import shutil
import tempfile

import numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS

import launch_fmc as LF

Z_B, Z_F = LF.Z_B, LF.Z_F
PLANE_Z = dict(LF.PLANES)
COAX = dict(d_inner=1.27, d_outer=4.10, er_ptfe=2.05)
PIN_D, PIN_LEN = 0.76, 3.81
PAD_W, PAD_LEN = 1.50, 4.25
GPAD_W, GPAD_LEN, GPAD_X0, PITCH = 1.50, 3.95, 0.30, 2.77
LEG_W, LEG_T = 0.81, 0.30
FLANGE = 6.35
LINE_W, LINE_GAP = 0.30, 0.25
VIA_D = 0.45
FENCE_Y, FENCE_PITCH = 0.675, 1.2
P_SUB, P_PLANE, P_VOID, P_PORT, P_GAP, P_METAL, P_VIA = 1, 5, 20, 40, 45, 50, 55
NPML = 8


def poly_y(xs, ys):
    return np.array([xs, ys], dtype=float)


def build(CSX, FDTD, mesh, voids=("In1.Cu", "In2.Cu"), void_w=3.0, void_len=PAD_LEN, taper=1.0, f0=6e9,
          x_line=6.0, coax_len=6.0, res=0.07, res_z=0.05, res_far=0.40, res_coax=0.20):
    x_pad_end = PAD_LEN
    x_taper_end = PAD_LEN + taper
    x_hi = x_taper_end + x_line
    pad_uni = (NPML + 2) * res_far
    x_lo = -coax_len - pad_uni
    x_hi_dom = x_hi + pad_uni
    y_half = FLANGE / 2 + 2.0 + pad_uni
    z_c = Z_F + PIN_D / 2                           # the pin rests on the pad
    r_i, r_o = COAX["d_inner"] / 2, COAX["d_outer"] / 2
    z_lo = min(Z_B - LEG_T, z_c - FLANGE / 2) - 1.0 - pad_uni
    z_hi = max(z_c + FLANGE / 2, Z_F + 2.0) + 1.0 + pad_uni

    pec = CSX.AddMetal("PEC")
    air = CSX.AddMaterial("air_void", epsilon=1.0)
    for i, (zl, zh, er, td) in enumerate(LF.SLABS):
        m = CSX.AddMaterial("FR4_%d" % i, epsilon=er, kappa=LF.kappa(er, td, f0))
        m.AddBox([0.0, -y_half, zl], [x_hi_dom, y_half, zh], priority=P_SUB)

    # ---- the board's copper: every plane and pour stops EDGE short of the board's edge (JLCPCB's copper-to-edge
    # clearance); only the centre pad runs to the edge, and the flange meets ground through the legs
    EDGE = 0.3
    g_pad = PITCH - (PAD_W + GPAD_W) / 2            # 1.27 mm: the layout's gap beside the centre pad
    # top: a full pour, the clearance cut from it, then the centre pad, the taper and the line drawn on top
    pec.AddBox([EDGE, -y_half, Z_F], [x_hi_dom, y_half, Z_F], priority=P_PLANE)
    cx = [0.0, x_pad_end, x_taper_end, x_hi_dom, x_hi_dom, x_taper_end, x_pad_end, 0.0]
    hw0, hw1 = PAD_W / 2 + g_pad, LINE_W / 2 + LINE_GAP
    cy = [-hw0, -hw0, -hw1, -hw1, hw1, hw1, hw0, hw0]
    air.AddLinPoly(poly_y(cx, cy), norm_dir="z", elevation=Z_F - 1e-4, length=2e-4, priority=P_VOID)
    tx = [0.0, x_pad_end, x_taper_end, x_hi_dom, x_hi_dom, x_taper_end, x_pad_end, 0.0]
    ty = [-PAD_W / 2, -PAD_W / 2, -LINE_W / 2, -LINE_W / 2, LINE_W / 2, LINE_W / 2, PAD_W / 2, PAD_W / 2]
    pec.AddPolygon(poly_y(tx, ty), norm_dir="z", elevation=Z_F, priority=P_METAL)
    # the inner planes, voided under the pad where asked; the bottom pour whole (the bottom pads are part of it)
    for name, z in LF.PLANES:
        pec.AddBox([EDGE, -y_half, z], [x_hi_dom, y_half, z], priority=P_PLANE)
        if name in voids:
            air.AddBox([0.0, -void_w / 2, z - 1e-4], [void_len, void_w / 2, z + 1e-4], priority=P_VOID)
    pec.AddBox([EDGE, -y_half, Z_B], [x_hi_dom, y_half, Z_B], priority=P_PLANE)
    # ground vias down each ground pad, and the fence along the taper and the line
    vias = []
    for sy in (-1, 1):
        for xv in (0.9, 2.1, 3.3):
            vias.append((xv, sy * PITCH))
        xv = x_pad_end + 0.6
        while xv < x_hi - 0.3:
            t = min(max((xv - x_pad_end) / max(taper, 1e-6), 0.0), 1.0)
            yv = (PAD_W / 2 + g_pad) * (1 - t) + (LINE_W / 2 + LINE_GAP) * t + VIA_D / 2 + 0.05
            vias.append((xv, sy * max(yv, FENCE_Y)))
            xv += FENCE_PITCH
    for (xv, yv) in vias:
        pec.AddBox([xv - VIA_D / 2, yv - VIA_D / 2, Z_B], [xv + VIA_D / 2, yv + VIA_D / 2, Z_F], priority=P_VIA)

    # ---- the connector: flange plate with the coax's bore, the PTFE, the legs, the pin
    t_fl = 0.6
    # priorities: the flange plate (30) under the PTFE (35) under the coax port's own conductors (40), so the bore is
    # PTFE and the port keeps its centre conductor (PTFE at 56 had overridden it: "Unused primitive (Cylinder)")
    pec.AddBox([-t_fl, -FLANGE / 2, z_c - FLANGE / 2], [0.0, FLANGE / 2, z_c + FLANGE / 2], priority=30)
    ptfe = CSX.AddMaterial("PTFE", epsilon=COAX["er_ptfe"])
    ptfe.AddCylinder([x_lo, 0, z_c], [0.0, 0, z_c], radius=r_o, priority=35)   # the bore through the flange
    for sy in (-1, 1):
        y0 = sy * PITCH
        pec.AddBox([-t_fl, y0 - LEG_W / 2, Z_F], [GPAD_X0 + GPAD_LEN, y0 + LEG_W / 2, Z_F + LEG_T], priority=P_METAL)
        pec.AddBox([-t_fl, y0 - LEG_W / 2, Z_B - LEG_T], [GPAD_X0 + GPAD_LEN, y0 + LEG_W / 2, Z_B], priority=P_METAL)
    pec.AddCylinder([-t_fl - 0.05, 0, z_c], [0.0, 0, z_c], radius=r_i, priority=P_VIA + 2)   # through the bore
    pec.AddCylinder([-0.05, 0, z_c], [PIN_LEN, 0, z_c], radius=PIN_D / 2, priority=P_VIA + 2)

    # ---- mesh
    xs = [0.0, EDGE, -t_fl, x_pad_end, x_taper_end, PIN_LEN, GPAD_X0, GPAD_X0 + GPAD_LEN, void_len, x_hi]
    xs += [v[0] + s * VIA_D / 2 for v in vias for s in (-1, 1)]
    ys = [0.0, PAD_W / 2, -PAD_W / 2, void_w / 2, -void_w / 2]
    for sy in (-1, 1):
        ys += [sy * (PAD_W / 2 + g_pad), sy * PITCH, sy * (PITCH - LEG_W / 2), sy * (PITCH + LEG_W / 2),
               sy * (PITCH + GPAD_W / 2), sy * FLANGE / 2, sy * r_i, sy * r_o, sy * (VIA_D / 2 + PITCH)]
        for e in (LINE_W / 2,):
            ys += [sy * (e - res / 3), sy * (e + 2 * res / 3), sy * (e + LINE_GAP)]
    ys += [v[1] + s * VIA_D / 2 for v in vias for s in (-1, 1)]
    # fine only where the fields bend (the pin, the pad, the taper, the voids' edges), graded outward from there
    x_fine = x_taper_end + 0.6
    mesh.AddLine("x", LF.uniq([v for v in xs if v <= x_fine], 0.015))
    mesh.SmoothMeshLines("x", res, ratio=1.3)
    mesh.AddLine("x", LF.uniq([v for v in xs if v > x_fine], 0.015))
    mesh.AddLine("x", list(np.arange(x_hi_dom, x_hi_dom - pad_uni - 1e-9, -res_far)) +
                 list(np.arange(x_lo, x_lo + pad_uni + 1e-9, res_coax)) + [x_lo + pad_uni + coax_len * 0.5])
    mesh.SmoothMeshLines("x", 0.25, ratio=1.3)
    mesh.AddLine("y", LF.uniq([v for v in ys if abs(v) <= 3.7], 0.015))
    mesh.SmoothMeshLines("y", res, ratio=1.3)
    mesh.AddLine("y", list(np.arange(y_half, y_half - pad_uni - 1e-9, -res_far)) +
                 list(np.arange(-y_half, -y_half + pad_uni + 1e-9, res_far)))
    mesh.SmoothMeshLines("y", res_far, ratio=1.3)
    zl = [Z_B, Z_F, z_c, z_c + PIN_D / 2, z_c - r_i, z_c + r_i, Z_B - LEG_T, Z_F + LEG_T] + [z for _, z in LF.PLANES]
    for (za, zb) in zip(LF.ZS, LF.ZS[1:]):
        zl += list(np.linspace(za, zb, max(3, int(round((zb - za) / res_z)) + 1)))
    mesh.AddLine("z", LF.uniq(zl, 0.02))           # (0.008 kept two lines 8 um apart: the time step is the smallest cell's)
    mesh.SmoothMeshLines("z", res, ratio=1.3)
    mesh.AddLine("z", [z_c - FLANGE / 2, z_c + FLANGE / 2] +
                 list(np.arange(z_hi, z_hi - pad_uni - 1e-9, -res_far)) + list(np.arange(z_lo, z_lo + pad_uni + 1e-9, res_far)))
    mesh.SmoothMeshLines("z", res_coax, ratio=1.3)
    mesh.SmoothMeshLines("z", res_far, ratio=1.3)

    # ---- ports: the coax inside the connector, the line at the far end
    port1 = FDTD.AddCoaxialPort(1, pec, None, [x_lo + pad_uni * 0.5, 0, z_c], [-t_fl, 0, z_c], "x", r_i, r_o,
                                r_o + 0.35, excite=1, FeedShift=(NPML + 1) * res_coax,
                                MeasPlaneShift=(-t_fl) - (x_lo + pad_uni * 0.5), priority=P_PORT)
    port2 = FDTD.AddMSLPort(2, pec, [x_hi_dom - pad_uni * 0.5, -LINE_W / 2, Z_F], [x_hi - 1.0, LINE_W / 2, LF.Z_IN1],
                            "x", "z", MeasPlaneShift=(x_hi_dom - pad_uni * 0.5) - (x_taper_end + 0.5), priority=P_METAL)
    return port1, port2


def add_field_dumps(CSX, f=5.8e9):
    """Frequency-domain E-field dumps at f for the README's picture: the xz plane through the pin's axis (the pin,
    the pad, the voids, the planes' edges) and the xy plane 0.05 mm above the top copper."""
    d1 = CSX.AddDump("E_xz", dump_type=10, frequency=[f], file_type=1, dump_mode=2)
    d1.AddBox([-3.0, 0.0, Z_B - 1.0], [PAD_LEN + 4.0, 0.0, Z_F + 2.5])
    d2 = CSX.AddDump("E_xy", dump_type=10, frequency=[f], file_type=1, dump_mode=2)
    d2.AddBox([-1.0, -4.5, Z_F + 0.05], [PAD_LEN + 6.0, 4.5, Z_F + 0.05])


def run(threads=4, nrts=120000, end_crit=1e-4, f_max=12e9, keep=False, dump_dir=None, **geo):
    sim_path = dump_dir or tempfile.mkdtemp(prefix="oems_el_")
    os.makedirs(sim_path, exist_ok=True)
    FDTD = openEMS(NrTS=nrts, EndCriteria=end_crit)
    FDTD.SetGaussExcite(f_max / 2, f_max / 2)
    FDTD.SetBoundaryCond(["PML_%d" % NPML] * 6)
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(1e-3)
    p1, p2 = build(CSX, FDTD, mesh, **geo)
    if dump_dir:
        add_field_dumps(CSX)
    print("grid %s" % ([len(mesh.GetLines(a)) for a in "xyz"],), flush=True)
    FDTD.Run(sim_path, cleanup=True, numThreads=threads, verbose=0)
    f = np.linspace(1e9, f_max, 2201)
    p1.CalcPort(sim_path, f, ref_impedance=50)
    p2.CalcPort(sim_path, f, ref_impedance=50)
    s11 = p1.uf_ref / p1.uf_inc
    s21 = p2.uf_ref / p1.uf_inc
    if not keep and not dump_dir:
        shutil.rmtree(sim_path, ignore_errors=True)
    return f, s11, s21


def report(f, s11, s21, geo):
    db = 20 * np.log10(np.abs(s11) + 1e-15)
    band = (f >= 3.9e9) & (f <= 7.2e9)
    core = (f >= 4.9e9) & (f <= 6.0e9)
    at = {"%.1f" % (g / 1e9): float(db[int(np.argmin(abs(f - g)))]) for g in (5.0e9, 5.5e9, 5.8e9, 6.0e9, 6.5e9)}
    out = dict(geo=geo, s11_db=at, worst_3p9_7p2=float(db[band].max()), worst_4p9_6p0=float(db[core].max()),
               passive_58=float(abs(s11[int(np.argmin(abs(f - 5.8e9)))]) ** 2 + abs(s21[int(np.argmin(abs(f - 5.8e9)))]) ** 2),
               pass_15db=bool(db[core].max() < -15.0))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--voids", default="In1,In2")
    ap.add_argument("--void-w", type=float, default=3.0)
    ap.add_argument("--void-len", type=float, default=PAD_LEN)
    ap.add_argument("--taper", type=float, default=1.0)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--dump", default=None, help="a directory to keep the run in, with 5.8 GHz field dumps")
    a = ap.parse_args()
    geo = dict(voids=tuple(v.strip() + ".Cu" for v in a.voids.split(",") if v.strip()), void_w=a.void_w,
               void_len=a.void_len, taper=a.taper)
    f, s11, s21 = run(threads=a.threads, dump_dir=a.dump, **geo)
    np.savez(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "el_%s_w%.1f_l%.2f_t%.1f.npz" % (a.voids.replace(",", ""), a.void_w, a.void_len, a.taper)),
             f=f, s11=s11, s21=s21)
    print(json.dumps(report(f, s11, s21, {k: (list(v) if isinstance(v, tuple) else v) for k, v in geo.items()})))
