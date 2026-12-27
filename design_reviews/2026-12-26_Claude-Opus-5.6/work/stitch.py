"""Gate 30: how far a point of the outer ground pours is from the nearest ground via, near RF lines and elsewhere."""
import sys, os; sys.path[:0]=["tools","gen"]
import numpy as np, shapely, json
from shapely import STRtree
import plotted as P
d=P.read(os.path.join(P.RELEASE,"BenchRF_gerbers.zip")); want,_=P.circuit(); bad,named,j=P.nets(d,want)
gv=[h.centroid for i,h in enumerate(d["PTH"]) if named.get(j.find(j.at+i))=="GND"]
V=STRtree(gv)
rfn={p["pattern"] for p in json.load(open("hardware/BenchRF.kicad_pro"))["net_settings"]["netclass_patterns"] if p["netclass"]=="RF50"}
print(len(gv),"ground holes")
g=0.2; xs=np.arange(g/2,200,g); ys=np.arange(g/2,74,g); X,Y=np.meshgrid(xs,ys); pts=shapely.points(X.ravel(),Y.ravel())
for l in ("F_Cu","B_Cu"):
    tiles=[j.tile[l][k] for k in range(len(j.tile[l])) if named.get(j.group(l,k))=="GND"]
    T=STRtree(tiles); q=T.query(pts,predicate="within"); on=np.unique(q[0])
    p=pts[on]
    _,dv=V.query_nearest(p,return_distance=True,all_matches=False)
    rf=STRtree([t.shape for t in d[l] if t.net in rfn]); _,dr=rf.query_nearest(p,return_distance=True,all_matches=False)
    near=dr<10
    for name,m in (("within 10 mm of a line",near),("within 2 mm of a line",dr<2),("elsewhere",~near)):
        v=dv[m]; 
        if not len(v): continue
        k=np.argsort(-np.where(m,dv,0))[:4000]; seen=[]
        for i in k:
            x,y=p[i].x,p[i].y
            if all((x-a)**2+(y-b)**2>9 for a,b,_ in seen): seen.append((x,y,dv[i]))
            if len(seen)>7: break
        print(l,name,"worst %.2f mm; over 1.8 mm %.2f %%; over 2.5 mm %.2f %%"%(v.max(),100*(v>1.8).mean(),100*(v>2.5).mean())," ".join("(%.0f,%.0f) %.1f"%s for s in seen))
