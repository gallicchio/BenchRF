"""Where parts stand round a chip, in board coordinates, and each bypass capacitor's distance to its pin. KiCad's python: near.py REF [mm]"""
import pcbnew, sys, math
b = pcbnew.LoadBoard('hardware/BenchRF.kicad_pcb'); O = (150.0, 60.0)
ref, r = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 6
c = b.FindFootprintByReference(ref)
pads = {}
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNumber(): pads.setdefault(f.GetReference(), []).append((p.GetNumber(), p.GetNetname(), pcbnew.ToMM(p.GetPosition().x)-O[0], pcbnew.ToMM(p.GetPosition().y)-O[1]))
mine = pads[ref]
for o, ps in sorted(pads.items()):
    if o == ref: continue
    best = min(((math.hypot(q[2]-p[2], q[3]-p[3]), p, q) for p in ps for q in mine if p[1] == q[1] and p[1] != 'GND'), default=None)
    if best and best[0] < r:
        print('%-6s pad %-3s %-12s to pin %-3s %5.2f mm   at (%.2f, %.2f)' % (o, best[1][0], best[1][1], best[2][0], best[0], best[1][2], best[1][3]))
