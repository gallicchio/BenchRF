#!/usr/bin/env python3
"""Nets that are in more than one piece on the finished board, by KiCad's own connectivity: what is in each smaller piece.

    python3 tools/islands.py [NET ...]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "gen"))
import kienv                                                            # noqa: E402
if "--inside" not in sys.argv:
    import subprocess
    sys.exit(subprocess.run(kienv.python() + [os.path.abspath(__file__), "--inside"] + sys.argv[1:]).returncode)
import pcbnew                                                           # noqa: E402
import board_info as BI                                                 # noqa: E402
from routing import pieces                                              # noqa: E402

ORIGIN = (150.0, 60.0)


def at(v):
    return "(%.2f, %.2f)" % (pcbnew.ToMM(v.x) - ORIGIN[0], pcbnew.ToMM(v.y) - ORIGIN[1])


def main():
    b = pcbnew.LoadBoard(BI.PCB)
    b.BuildConnectivity()
    nets = [a for a in sys.argv[1:] if a != "--inside"] or sorted(str(n) for n in b.GetNetsByName() if str(n))
    for n in nets:
        ps = pieces(b, n)
        if len(ps) > 1:
            print("%s: %d pieces of %s items" % (n, len(ps), [len(p) for p in ps]))
            for p in ps[1:5]:
                print("    " + ", ".join("%s %s" % (i.GetParentFootprint().GetReference() + "." + i.GetNumber() if i.GetClass() == "PAD" else i.GetClass()[4:].lower(),
                                                    at(i.GetPosition())) for i in p[:8]))
    sys.stdout.flush()
    os._exit(0)


main()
