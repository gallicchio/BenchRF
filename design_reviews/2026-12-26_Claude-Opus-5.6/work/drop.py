"""Each rail's drop through its plotted copper: resistor sheet on a raster, vias as barrels. Computed, 20 C, 35 um outer / 15.2 um inner."""
import sys, os, math, collections; sys.path[:0]=["tools","gen"]
import numpy as np, shapely, scipy.sparse as sp, scipy.sparse.linalg as sl
from PIL import Image, ImageDraw
import plotted as P, circuit as made
H=float(os.environ.get("H","0.1"))
d=P.read(os.path.join(P.RELEASE,"BenchRF_gerbers.zip")); want,_=P.circuit(); c=made.build()
j=P.Joined(d); RHO=1.72e-5  # ohm mm
T={"F_Cu":0.035,"B_Cu":0.035}; 
SRC={"USB_5V":("J51",None),"VBUS":("R908","2"),"5V_REG":("D90",None),"3V3_D":("U2",None),"3V3_RF":("U3",None),"3V3_S":("U4",None)}
def loads(net):
    out={}
    for r,i in c.parts.items():
        if i.dnp: continue
        for sup,ma in i.type.current.items():
            pins=[p.num for p in i.type.by_name.get(sup,[]) if i.net.get(p.num)==net]
            for p in pins: out[r,p]=out.get((r,p),0)+ma/len(pins)
    return out
padat=collections.defaultdict(list)
for l in P.LAYERS:
    for t in d[l]:
        if t.pad and t.pad[1] is not None: padat[t.pad].append((l,t.shape))
def solve(net,src,sinks):
    gs=set()
    for (pad,n) in want.items():
        if n==net:
            for l,s in padat[pad]: gs|=j.of(l,s)
    cells={}; n=0; A=[];B=[];G=[]
    idx={}
    for l in P.LAYERS:
        pcs=[j.pieces[l][k] for k in range(len(j.pieces[l])) if j.find(j.first[l]+k) in gs]
        if not pcs: continue
        NX,NY=int(200/H),int(74/H)
        im=Image.new("L",(NX,NY),0); dr=ImageDraw.Draw(im)
        for p in pcs:
            q=lambda ring:[(x/H-0.5,y/H-0.5) for x,y in ring.coords]
            dr.polygon(q(p.exterior),fill=1)
            for h in p.interiors: dr.polygon(q(h),fill=0)
        m=np.array(im)>0
        for h in d["PTH"]: pass
        ix=-np.ones(m.shape,int); k=m.sum(); ix[m]=np.arange(n,n+k); n+=k; idx[l]=ix
        g=T.get(l,0.0152)/RHO
        for a,b in ((ix[:,:-1],ix[:,1:]),(ix[:-1],ix[1:])):
            ok=(a>=0)&(b>=0); A.append(a[ok]);B.append(b[ok]);G.append(np.full(ok.sum(),g))
    def at(l,x,y):
        i,k=int(y/H),int(x/H)
        ix=idx.get(l)
        if ix is None: return -1
        for r in range(0,4):
            w=ix[max(0,i-r):i+r+1,max(0,k-r):k+r+1]; w=w[w>=0]
            if len(w): return w[0]
        return -1
    vias=[]
    for hi,h in enumerate(d["PTH"]):
        if j.find(j.at+hi) not in gs: continue
        x,y=h.centroid.x,h.centroid.y; dia=2*math.sqrt(h.area/math.pi)
        nodes=[(z,at(l,x,y)) for z,l in enumerate(P.LAYERS) if l in idx and j.trees[l].query(h.buffer(0.01),predicate="intersects").size and any(j.group(l,t) in gs for t in j.trees[l].query(h.buffer(0.01),predicate="intersects"))]
        zz=[0,0.245,0.45,1.1,1.31,1.55]
        for (z1,a),(z2,b) in zip(nodes,nodes[1:]):
            if a>=0 and b>=0:
                r=RHO*(zz[z2]-zz[z1])/(math.pi*dia*0.018); A.append([a]);B.append([b]);G.append([1/r]); vias.append((a,b,1/r,x,y))
    A=np.concatenate(A);B=np.concatenate(B);G=np.concatenate(G)
    def padnode(pad):
        for l,s in padat[pad]:
            if l in idx:
                p=s.representative_point(); v=at(l,p.x,p.y)
                if v>=0: return v,s,l
        return None
    I=np.zeros(n)
    for pad,ma in sinks.items():
        v=padnode(pad); I[v[0]]-=ma/1000
    sp_=[]
    for pad in src:
        v=padnode(pad); b=v[1].bounds; ix=idx[v[2]]
        w=ix[int(b[1]/H)+1:int(b[3]/H),int(b[0]/H)+1:int(b[2]/H)]; w=w[w>=0]; sp_+=list(w)
    L=sp.coo_matrix((np.r_[G,G,-G,-G],(np.r_[A,B,A,B],np.r_[A,B,B,A])),shape=(n,n)).tocsr()
    big=np.zeros(n); big[sp_]=1e6; L=L+sp.diags(big+1e-9)
    V=sl.spsolve(L.tocsc(),I,permc_spec="MMD_AT_PLUS_A")
    top=max((abs((V[a]-V[b])*g),x,y) for a,b,g,x,y in vias) if vias else (0,0,0)
    # density: worst cell current per mm
    e=np.abs((V[A]-V[B])*G); 
    dn=e[:len(e)-len(vias)].max()/H if len(e)>len(vias) else 0
    lost=[(V[padnode(p)[0]]*1000,p) for p in sinks]
    return n,min(lost),sum(sinks.values()),top,dn
for net,(ref,_) in SRC.items():
    if len(sys.argv)>1 and net not in sys.argv[1:]: continue
    sinks=loads(net); 
    src=[p for p,nn in want.items() if p[0]==ref and nn==net]
    if ref in ("U2","U3","U4"): src=[p for p in src if p in padat]
    down={"USB_5V":("R908",254),"VBUS":("D90",220),}
    if net=="USB_5V": sinks={p:254 for p,nn in want.items() if p[0]=="R908" and nn==net}
    if net=="VBUS": sinks=dict(sinks); sinks.update({p:220 for p,nn in want.items() if p[0]=="D90" and nn==net})
    if net=="5V_REG": sinks={p:{"U2":45,"U3":49,"U4":126}[p[0]] for p,nn in want.items() if p[0] in ("U2","U3","U4") and nn==net and p[1]=="1"}
    if not sinks: print(net,"no loads known"); continue
    n,low,tot,top,dn=solve(net,src,sinks)
    print("%-7s %6.0f mA in %d pins; worst pin %s.%s %.1f mV down; fullest via %.0f mA at (%.1f, %.1f); densest %.2f A/mm; %d cells"%(net,tot,len(sinks),*low[1],-low[0],1000*top[0],top[1],top[2],dn,n),flush=True)
