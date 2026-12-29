# fa.py modele... : faux réveils par heure sur les fichiers bulk choisis
import numpy as np,glob,sys,re
def tete(m):
    f=np.load(m);p={k:f[k].astype(np.float32) for k in f.files};W=int(p.pop("n"))
    def sc(E):   # E: (N,W,96)
        out=[]
        for i in range(0,len(E),8192):
            X=((E[i:i+8192].astype(np.float32)-p["moy"])/p["ect"]).reshape(-1,W*96);h=np.maximum(X@p["a1"].T+p["b1"],0);h=np.maximum(h@p["a2"].T+p["b2"],0);out.append(1/(1+np.exp(-np.clip((h@p["a3"].T+p["b3"])[:,0],-30,30))))
        return np.concatenate(out) if out else np.zeros(0)
    return W,sc
def ev(x,t,g=25):
    j=np.flatnonzero(x>=t);return 0 if len(j)==0 else 1+int((np.diff(j)>g).sum())
def suite(E,W,sc): return sc(np.lib.stride_tricks.sliding_window_view(E,(W,96)).reshape(-1,W,96))
Q=[.5,.7,.8,.9,.95,.98]
if __name__=="__main__":
    pat=sys.argv[1]
    for m in sys.argv[2:]:
        W,sc=tete(m);T={}
        for f in sorted(glob.glob("/tmp/w/tr/bulk/"+pat)):
            k=re.sub(r"_\d\.npy","",f.split("/")[-1]);x=suite(np.load(f),W,sc);a=T.setdefault(k,[0]+[0]*len(Q));a[0]+=len(x)*.08/3600
            for i,t in enumerate(Q):a[i+1]+=ev(x,t)
        print(m,"seuils",Q)
        for k,a in T.items():print(f"  {k:14s} {a[0]:5.1f} h  faux/h",[round(v/a[0],2) for v in a[1:]])
