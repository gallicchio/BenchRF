#!/usr/bin/env python3
"""extract.py - what the decks need of the board file, as JSON: every net's tracks, vias and pads. Runs in KiCad's Python (kienv);
laid.py starts it. The board is the one named by SPICE_BOARD, a frozen copy, never the file that a build may be writing.

    extract.py <board.kicad_pcb> <out.json>
"""
import json
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM
o = b.GetDesignSettings().GetAuxOrigin()
nets = {}


def net(n):
    return nets.setdefault(n, dict(tracks=[], vias=[], pads=[]))


def xy(p):
    return [round(mm(p.x - o.x), 4), round(mm(o.y - p.y), 4)]


for t in b.GetTracks():
    n = net(t.GetNetname())
    if t.Type() == pcbnew.PCB_VIA_T:
        n["vias"].append(dict(at=xy(t.GetPosition()), d=mm(t.GetWidth(pcbnew.F_Cu)), drill=mm(t.GetDrillValue()),
                              layers=[b.GetLayerName(l) for l in (t.TopLayer(), t.BottomLayer())]))
    else:
        n["tracks"].append(dict(a=xy(t.GetStart()), b=xy(t.GetEnd()), w=mm(t.GetWidth()), layer=b.GetLayerName(t.GetLayer()),
                                length=mm(t.GetLength())))
npads = 0
for f in b.GetFootprints():
    for p in f.Pads():
        npads += 1
        bb = p.GetBoundingBox()
        net(p.GetNetname())["pads"].append(dict(ref=f.GetReference(), num=p.GetNumber(), at=xy(p.GetPosition()),
                                                size=[mm(bb.GetWidth()), mm(bb.GetHeight())],
                                                layers=[b.GetLayerName(l) for l in p.GetLayerSet().CuStack()]))
json.dump(dict(board=sys.argv[1], pads=npads, nets=nets), open(sys.argv[2], "w"))
print("%d nets, %d tracks, %d vias, %d pads" % (len(nets), sum(len(n["tracks"]) for n in nets.values()),
                                                sum(len(n["vias"]) for n in nets.values()), npads))
