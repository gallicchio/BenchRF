"""G3. Run stock gates on deliberately broken *copies*, never on the release tree."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from physical import root, load


def swap(text, a, b):
    assert text.count(a) == text.count(b) == 1 and "SWAP_HERE" not in text
    return text.replace(a, "SWAP_HERE").replace(b, a).replace("SWAP_HERE", b)


def exchange_nodes(net, ref, a, b):
    prefix = f'(ref "{ref}")\n\t\t\t\t'
    return swap(net, prefix + a, prefix + b)


def challenge(name, pcb, net):
    if name.startswith("via"):
        if name == "via-shunt":
            x, y = -46.760001, 17.3
        else:
            vs = load()[4]
            xy = next(q for n, _, _, q in vs if n == "T2_P7" and q == [32.2, 45.2])
            close = [q for n, _, _, q in vs if n == "GND" and math.dist(q, xy) < 1.15]
            assert len(close) == 2
            x, y = close[0]
        loc = "(at " + " ".join(f"{v:.6f}".rstrip("0").rstrip(".") for v in (150+x, 60+y)) + ")"
        pos = pcb.index("\t(via\n\t\t" + loc + "\n")
        end = pcb.index("\n\t)\n", pos) + 4
        assert '(net "GND")' in pcb[pos:end]
        print("GND via removed at", x, y)
        return pcb[:pos] + pcb[end:], net

    ref = {"control": "U71", "diode": "D100", "load": "R511"}[name]
    p = pcb.index(f'(property "Reference" "{ref}"')
    start, end = pcb.rindex("\n\t(footprint ", 0, p), pcb.index("\n\t)\n", p)
    fp = pcb[start:end]
    if name == "control":
        fp = swap(fp, '(net "P1_V1")', '(net "P1_V2")')
        net = exchange_nodes(net, ref, '(pin "15")\n\t\t\t\t(pinfunction "Q0_15")',
                             '(pin "1")\n\t\t\t\t(pinfunction "Q1_1")')
    elif name == "diode":
        assert '(at 80 106.5 180)' in fp
        fp = re.sub(r'(\(at [^)\n]+) 180\)', r'\1)', fp)
        fp = swap(fp, '(net "VBUS")', '(net "VLED")')
        net = exchange_nodes(net, ref, '(pin "1")\n\t\t\t\t(pinfunction "K_1")',
                             '(pin "2")\n\t\t\t\t(pinfunction "A_2")')
    else:
        fp = fp.replace('"49R9 0.1%"', '"100R 0.1%"')
        a = '(ref "R511")\n\t\t\t(value "49R9 0.1%")'
        assert net.count(a) == 1
        net = net.replace(a, a.replace("49R9", "100R"))
    assert fp != pcb[start:end]
    return pcb[:start] + fp + pcb[end:], net


def gate(base, args):
    result = subprocess.run(args, cwd=base, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = result.stdout.splitlines()
    print(Path(args[1]).name, "exit", result.returncode)
    if result.returncode not in (0, 1) or not lines or "Traceback" in result.stdout:
        raise RuntimeError(result.stdout[-800:])
    if "pin_audit" in args[1]:
        lines = [s.split(" | ")[0] for s in lines if s.lstrip().startswith(("FAIL", "fail", "=="))]
    if "cascade" in args[1]:
        lines = [s for s in lines if "FINDING" in s or s.startswith("lines as laid")]
    for s in lines[:9]:
        print(" ", s[:180])


def main(base):
    for folder in ("hardware", "gen", "sim", "tools", "firmware/src", "mfg"):
        shutil.copytree(root / folder, base / folder, ignore=shutil.ignore_patterns("release", "__pycache__"))
    (base / "docs").mkdir()
    board, export = base / "hardware/BenchRF.kicad_pcb", base / "hardware/checks/netlist.net"
    pcb, net = board.read_text(), export.read_text()
    probes = [(name, *challenge(name, pcb, net)) for name in
              ("control", "diode", "via-shunt", "via-transition", "load")]
    for name, changed, edited in probes:
        print("\nTEST", name)
        board.write_text(changed)
        export.write_text(edited)
        gate(base, [sys.executable, "tools/path_walk.py"])
        if edited != net:
            gate(base, [sys.executable, "tools/pin_audit/pin_audit.py", "tools/pin_audit/BenchRF.py"])
            gate(base, [sys.executable, "tools/straps_check.py"])
        if name.startswith("via"):
            gate(base, [os.environ["EM"], "sim/aslaid/cascade.py"])
        if name == "load":
            sys.path.insert(0, str(base / "mfg"))
            import make_release as m
            m.jlc_api.MAX_AGE_H = float("inf")
            row = next(r for r in m.components() if r["ref"] == "R511")
            assert row["value"] == "100R 0.1%" and row["lcsc"] == "C2073524"
            assert m.jlc_api._cache["s:5:C2073524"]["list"]
            print("code_value_check", row["ref"], row["value"], row["lcsc"], m.code_value_check([row], False))
        gate(base, [sys.executable, "tools/pcb_check.py"])
        board.write_text(pcb)
        export.write_text(net)
    assert board.read_text() == pcb and export.read_text() == net


if __name__ == "__main__":
    with TemporaryDirectory(dir=root / "build", prefix="g3-") as here:
        main(Path(here))
