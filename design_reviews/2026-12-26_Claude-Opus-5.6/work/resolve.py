"""The three windows solved on the board of before (58cd335) and on a frozen copy of the new one: how far apart are they? With the Python that has openEMS."""
import os,sys,subprocess,json,pickle
import numpy as np
names=["jackB6","jackS21","via2_T3_P7"]
code="""
import sys,pickle; sys.path[:0]=["sim/field"]
import windows as W, model as M, os
out={}
for n in sys.argv[1:]:
    w=W.window(n); ok=[k for k in w.drive if os.path.exists(w.file(k))]
    if len(ok)==len(w.drive): f,S,z,d=M.solved(w)[:4]; out[n]=(f,S,list(w.ports))
    else: print(n,"has",len(ok),"of",len(w.drive),file=sys.stderr)
pickle.dump(out,open(os.environ["OUT"],"wb"))
"""
def get(pcb,o):
    e=dict(os.environ,OUT=o); e.pop("EM_BOARD",None)
    if pcb: e["EM_BOARD"]=pcb
    subprocess.check_call([sys.executable,"-c",code]+names,env=e); return pickle.load(open(o,"rb"))
S=os.path.abspath("build")+"/"
a=get(None,S+"fa.pkl"); b=get(os.path.abspath("build/field/board/BenchRF_rev1226.kicad_pcb"),S+"fb.pkl")
for n in names:
    if n not in a or n not in b: print(n,"not both solved"); continue
    f,x,p=a[n]; _,y,_=b[n]; m=(f>=1e7)&(f<=6e9)
    for i in range(len(p)):
        for j in range(len(p)):
            u,v=x[m][:,i,j],y[m][:,i,j]
            if np.isnan(u).all() or i<j: continue
            print("%-12s S(%s,%s): |S| to %.4f; largest difference to 6 GHz %.5f; in dB at 6 GHz %.2f -> %.2f"%(n,p[i],p[j],np.nanmax(abs(u)),np.nanmax(abs(u-v)),20*np.log10(abs(u[-1])),20*np.log10(abs(v[-1]))))
