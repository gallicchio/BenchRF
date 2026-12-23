#!/usr/bin/env python3
"""Plant review faults in the private clone; backups are made separately."""
import os
import re
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(D, "project")
BOARD = os.path.join(P, "hardware", "BenchRF.kicad_pcb")
NETLIST = os.path.join(P, "hardware", "checks", "netlist.net")


def footprint(text, ref):
    starts = list(re.finditer(r"(?m)^\t\(footprint ", text))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        block = text[m.start():end]
        if '"Reference" "' + ref + '"' in block:
            return m.start(), end, block
    raise RuntimeError("footprint not found: " + ref)


def control_swap():
    text = open(BOARD, encoding="utf-8").read()
    start, end, block = footprint(text, "U31")
    nets = {}
    for pad in ("9", "11"):
        pad_at = block.index('(pad "' + pad + '"')
        net_at = block.index('(net ', pad_at)
        value_at = net_at + len('(net ')
        value_end = block.index(')', value_at)
        nets[pad] = block[value_at:value_end]
        block = block[:value_at] + "__NET_" + pad + "__" + block[value_end:]
    for pad, other in (("9", "11"), ("11", "9")):
        block = block.replace("__NET_" + pad + "__", nets[other], 1)
    text = text[:start] + block + text[end:]
    open(BOARD, "w", encoding="utf-8").write(text)
    print("U31 V1/V3 nets exchanged:", nets["9"], "<->", nets["11"])


def reverse_diode():
    text = open(NETLIST, encoding="utf-8").read()
    pat = re.compile(r'\(node\s+\(ref "D100"\)\s+\(pin "([12]")\)')
    nodes = list(pat.finditer(text))
    if len(nodes) != 2 or {m.group(1) for m in nodes} != {'1"', '2"'}:
        raise RuntimeError("expected exactly two D100 nodes, got %d" % len(nodes))
    for m in reversed(nodes):
        old = m.group(1)[0]
        new = "2" if old == "1" else "1"
        text = text[:m.start(1)] + new + '"' + text[m.end(1):]
    open(NETLIST, "w", encoding="utf-8").write(text)
    print("D100 pin 1/2 reversed in netlist")


def change_load():
    text = open(BOARD, encoding="utf-8").read()
    start, end, block = footprint(text, "R511")
    pat = re.compile(r'(\(property "Value" ")([^"]*)(")')
    m = pat.search(block)
    if not m:
        raise RuntimeError("R511 value not found")
    old = m.group(2)
    block = block[:m.start(2)] + "100R 0.1%" + block[m.end(2):]
    open(BOARD, "w", encoding="utf-8").write(text[:start] + block + text[end:])
    print("R511 LOAD value changed:", old, "-> 100R 0.1%")


def cut_ground_via():
    text = open(BOARD, encoding="utf-8").read()
    start, end, block = footprint(text, "U51")
    pat = re.compile(r'(?ms)^\t\t\(pad "25" thru_hole circle\n.*?^\t\t\)')
    matches = [m for m in pat.finditer(block) if "(at 0 0 180)" in m.group(0)]
    if len(matches) != 1:
        raise RuntimeError("expected one U51 center paddle via, got %d" % len(matches))
    m = matches[0]
    block = block[:m.start()] + block[m.end():]
    open(BOARD, "w", encoding="utf-8").write(text[:start] + block + text[end:])
    print("Deleted U51 pad-25 center through via at PCB (101,74.4) mm; eight paddle vias remain")


if __name__ == "__main__":
    {"control": control_swap, "diode": reverse_diode, "load": change_load, "via": cut_ground_via}[sys.argv[1]]()
