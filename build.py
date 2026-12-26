#!/usr/bin/env python3
"""Make everything and check it, in order. The first step whose check fails stops the build.

    python3 build.py                 everything (about 15 minutes; the board's routing is 5 of them)
    python3 build.py --from board    from one step on
    python3 build.py --only checks   that step alone
    python3 build.py --list          the steps

Needs KiCad 10 (tools/kienv.py finds it), OpenSCAD, arm-none-eabi-gcc 12 or later with cmake for the firmware, and for the RF steps
a Python with numpy, scipy, shapely, scikit-rf and Pillow: $BENCHRF_EM names it, else the micromamba environment "em" is tried. The
field solves themselves (sim/lines, sim/launch, sim/aslaid/windows.py) are not run here: their results are committed.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
EM = os.environ.get("BENCHRF_EM") or os.path.expanduser("~/.local/micromamba/envs/em/bin/python")

# step: (what it makes and what makes it fail, its commands)
STEPS = [
    ("circuit", "the parts and nets, checked for levels, supplies and loads in three states of the board", [[PY, "gen/circuit.py"]]),
    ("schematic", "hardware/*.kicad_sch: its netlist must equal the circuit's, KiCad's rule check must be clean, no text may overlap",
     [[PY, "gen/draw.py"]]),
    ("board", "hardware/BenchRF.kicad_pcb, placed and routed, with its 3D bodies: every net must be routed",
     [[PY, "gen/footprints.py"], [PY, "gen/models3d.py"], [PY, "gen/board.py", "--planned"], [PY, "tools/pcb_check.py", "--planned"], [PY, "gen/board.py"]]),
    ("checks", "the built board: design rules and parity; the RF plan; every path and control line against the firmware's tables; every pin "
     "against its data sheet; the jacks against their outline and the board's edge; loss, match, isolation and ground from the copper",
     [[PY, "tools/pcb_check.py"], [EM, "tools/rfplan_check.py"], [PY, "tools/path_walk.py"], [PY, "tools/pin_audit/pin_audit.py", "tools/pin_audit/BenchRF.py"], [PY, "tools/straps_check.py"],
      [PY, "tools/jack_lands.py"], [EM, "tools/ground_check.py"], [EM, "tools/etch_check.py"], [EM, "sim/aslaid/cascade.py"]]),
    ("jacks", "bringup/jacks.json: what each jack is and stands, for the bench's route layer; its figures must be the ones on the board and in "
     "docs/COMMANDS.md", [[PY, "gen/jacks.py"]]),
    ("firmware", "firmware/build/benchrf.uf2 and the simulated board, with every test", [[PY, "firmware/build.py", "--test"]]),
    ("case", "mech/base.stl, lid.stl and buttons.stl, checked against every part, jack, screw and text", [[EM, "mech/build.py"]]),
    ("pictures", "the schematic's PDF in docs/, and README.md's pictures: the board and its case, ray-traced, and the schematic's first page", [[PY, "tools/readme_figures.py"]]),
    ("release", "mfg/release_jacks_by_hand: what goes to JLCPCB, without the SMA jacks, with live stock and prices", [[PY, "mfg/make_release.py"]]),
]


def main(argv):
    names = [s[0] for s in STEPS]
    if "--list" in argv:
        print("\n".join("%-10s %s" % (n, w) for n, w, _ in STEPS))
        return 0
    todo = names
    for flag in ("--only", "--from"):
        if flag in argv:
            k = names.index(argv[argv.index(flag) + 1])
            todo = names[k:] if flag == "--from" else [names[k]]
    env = dict(os.environ, OMP_NUM_THREADS="4", OPENBLAS_NUM_THREADS="4")
    t0 = time.time()
    for n, what, cmds in STEPS:
        if n not in todo:
            continue
        print("== %s: %s" % (n, what), flush=True)
        if n == "checks":                               # they only read the board: side by side
            with ThreadPoolExecutor(len(cmds)) as pool:
                got = list(pool.map(lambda c: (c, subprocess.run(c, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)), cmds))
            for c, r in got:
                print("  $ " + " ".join(["python"] + c[1:]) + "\n" + r.stdout, end="", flush=True)
            failed = [c[1] for c, r in got if r.returncode]
            if failed:
                print("STOPPED at %s: %s" % (n, ", ".join(failed)))
                return 1
            continue
        for c in cmds:
            t = time.time()
            print("  $ " + " ".join(["python"] + c[1:]), flush=True)
            if subprocess.run(c, cwd=ROOT, env=env).returncode:
                print("STOPPED at %s: %s" % (n, c[1]))
                return 1
            print("    %.0f s" % (time.time() - t), flush=True)
    print("DONE in %.0f min: %s" % ((time.time() - t0) / 60, ", ".join(todo)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
