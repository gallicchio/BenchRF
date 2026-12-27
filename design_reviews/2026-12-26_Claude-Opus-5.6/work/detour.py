"""Gate 24: every RF net's routed length against the shortest tree through its pads. usage: BOARD (KiCad's python)"""
import sys, json, math, pcbnew as K
b=K.LoadBoard(sys.argv[1]); mm=K.ToMM
pro=json.load(open(sys.argv[2])); rf={p["pattern"] for p in pro["net_settings"]["netclass_patterns"] if p["netclass"]=="RF50"}
L,P={}, {}
for t in b.GetTracks():
    n=t.GetNetname()
    if n in rf and t.Type()!=K.PCB_VIA_T: L[n]=L.get(n,0)+mm(t.GetLength())
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname() in rf: P.setdefault(p.GetNetname(),[]).append((mm(p.GetPosition().x),mm(p.GetPosition().y)))
rows=[]
for n in rf:
    q=P.get(n,[]); 
    if len(q)<2: rows.append((0,0,0,n,"%d pads"%len(q))); continue
    inn=[q[0]]; out=q[1:]; tree=0
    while out:
        d,k=min((min(math.dist(a,o) for a in inn),i) for i,o in enumerate(out)); tree+=d; inn.append(out.pop(k))
    rows.append((L.get(n,0)-tree,L.get(n,0),tree,n,""))
bad=[r for r in rows if r[2]>0 and r[1]>1.5*r[2] and r[0]>10]
print(len(rf),"RF nets; over 1.5 x the tree and 10 mm extra:",len(bad))
for r in sorted(rows,reverse=True)[:8]: print("  %-10s %.1f mm of track, tree %.1f, %.1f more"%(r[3],r[1],r[2],r[0]),r[4])
