import pcbnew as K, math, collections, re
b=K.LoadBoard("hardware/BenchRF.kicad_pcb"); mm=K.ToMM
F={f.GetReference():f for f in b.GetFootprints()}
V=[(mm(t.GetPosition().x),mm(t.GetPosition().y),t.GetNetname(),mm(t.GetDrillValue())) for t in b.GetTracks() if t.Type()==K.PCB_VIA_T]
seen=collections.defaultdict(list)
for r,f in F.items():
    if r[0]!="U": continue
    for p in f.Pads():
        s=p.GetSize(); a=mm(s.x)*mm(s.y)
        if a>1.0 and p.GetNumber() and p.GetNetname()=="GND" and p.IsOnLayer(K.F_Cu):
            bb=p.GetBoundingBox(); n=sum(1 for x,y,nn,_ in V if nn=="GND" and mm(bb.GetLeft())<x<mm(bb.GetRight()) and mm(bb.GetTop())<y<mm(bb.GetBottom()))
            q=p.GetEffectivePolygon(K.F_Cu,K.ERROR_INSIDE)
            near=sum(1 for x,y,nn,_ in V if nn=="GND" and mm(int(math.sqrt(q.SquaredDistance(K.VECTOR2I(K.FromMM(x),K.FromMM(y)),False))))<0.6)
            seen[str(f.GetFPID().GetLibItemName()),f.GetValue(),"%.2fx%.2f"%(mm(s.x),mm(s.y))].append((n,near,r))
for k,v in sorted(seen.items()): print(k,"vias in the pad",sorted({x[0] for x in v}),"in or within 0.6 mm",min(x[1] for x in v),"to",max(x[1] for x in v),len(v),"chips")
# decoupling: each supply pin of a chip to the nearest capacitor pad on the same net, pad to pad
SUP=("3V3_RF","3V3_D","3V3_S","1V1","VLED","VBUS","5V_REG")
caps=[]
for r,f in F.items():
    if re.match(r"C\d",r):
        ps=list(f.Pads()); nets={p.GetNetname() for p in ps}
        if "GND" in nets:
            for p in ps:
                if p.GetNetname()!="GND": caps.append((p.GetNetname(),p.GetPosition(),r,f.GetValue()))
rows=[]
for r,f in F.items():
    if r[0] in "UY" or r[:2]=="D1":
        for p in f.Pads():
            n=p.GetNetname()
            if n.startswith("GND") or "unconnected" in n: continue
            c=[(math.hypot(mm(p.GetPosition().x-q.x),mm(p.GetPosition().y-q.y)),cr,v) for nn,q,cr,v in caps if nn==n]
            if c and (n in SUP or any(k in n for k in ("VCC","VDD","AVDD","VREG"))): rows.append((round(min(c)[0],2),r,p.GetNumber(),n,min(c)[1],min(c)[2]))
rows.sort(reverse=True)
print("supply pins farthest from a capacitor:"); [print("  ",x) for x in rows[:26]]; print(len(rows))
