"""Pads of one part of each kind as placed, in the footprint's own frame (y down, rotation taken out), from the board file.
KiCad's python: ~/.local/kicad10/AppDir/AppRun python3.11 work/pads.py   (run in project/)"""
import pcbnew, sys, math
b = pcbnew.LoadBoard('hardware/BenchRF.kicad_pcb')
O = (150.0, 60.0)
want = sys.argv[1:] or ['U1','U2','U5','U11','U61','U63','U65','U71','U91','U93','U94','Y1','Y2','D51','D100','D101','D1','D41','J51','J52','J1','J11','J41','L1','RN11','SW1']
for r in want:
    f = b.FindFootprintByReference(r)
    p = f.GetPosition(); a = f.GetOrientationDegrees()
    print('== %s %s at (%.2f, %.2f) rot %.0f side %s' % (r, f.GetFPIDAsString(), pcbnew.ToMM(p.x)-O[0], pcbnew.ToMM(p.y)-O[1], a, 'B' if f.IsFlipped() else 'F'))
    t = math.radians(a)
    for d in f.Pads():
        q = d.GetPosition(); x, y = pcbnew.ToMM(q.x-p.x), pcbnew.ToMM(q.y-p.y)
        X, Y = x*math.cos(t)-y*math.sin(t), x*math.sin(t)+y*math.cos(t)
        s = d.GetSize()
        print('  %-4s (%6.3f,%6.3f) %.2fx%.2f r%.0f %s %s %s' % (d.GetNumber(), X, Y, pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), d.GetOrientationDegrees()-a, d.GetNetname(), '' if d.GetDrillSize().x == 0 else 'drill %.2f' % pcbnew.ToMM(d.GetDrillSize().x), ''.join('F' if d.IsOnLayer(pcbnew.F_Cu) else '') + ('B' if d.IsOnLayer(pcbnew.B_Cu) else '')))
