import numpy as np,glob,sys
ld=lambda g:np.concatenate([np.load(f) for f in sorted(glob.glob(g))])
Bt=[(np.load(f"B1_{k}.npy"),np.load(f"M1_{k}.npy")) for k in range(4)];St=[(np.load(f"S1_{k}.npy"),np.load(f"SC1_{k}.npy")) for k in range(4)]
vn=ld("PVn_*.npy");PV=ld("PV_[0-9].npy");U=np.char.startswith(vn,"fr_FR-upmc");FT=[np.load(f).astype(np.float32) for f in glob.glob("neg_test_*.npy")]
q=[.85,.9,.95]
for m in sys.argv[1:]:
    f=np.load(m);p={k:f[k].astype(np.float32) for k in f.files};W=12
    def sc(E):
        out=[]
        for i in range(0,len(E),8192):
            X=((E[i:i+8192].astype(np.float32)-p["moy"])/p["ect"]).reshape(-1,W*96);h=np.maximum(X@p["a1"].T+p["b1"],0);h=np.maximum(h@p["a2"].T+p["b2"],0);out.append(1/(1+np.exp(-np.clip((h@p["a3"].T+p["b3"])[:,0],-30,30))))
        return np.concatenate(out)
    def clips(L):
        r={}
        for k,(E,c) in enumerate(L):
            s=sc(E);c=c if c.ndim==1 else c
            for key,v in zip((map(str,c) if c.ndim==1 else map(lambda t:t[0]+"/"+t[1],c)),s): r[k,key]=max(r.get((k,key),0),v)
        return r
    b=clips(Bt);s=clips(St);print("==",m)
    print(" bruits réels ESC (pli 5)",[sum(v>=t for v in b.values()) for t in q],"/",len(b),{k[1].split("/")[0] for k,v in b.items() if v>=.9})
    print(" souffles synth.",[sum(v>=t for v in s.values()) for t in q],"/",len(s))
    su=sc(PV[U]);sa=sc(PV[~U])
    # une reconnaissance = une des 4 fenêtres suivant le mot
    g=lambda s:[round(float(np.mean(s>=t)),2) for t in q]   # par fenêtre
    print(" Friday voix inconnue",g(su),"voix connues",g(sa))
    fa=[0]*3;h=0
    for E in FT:
        x=sc(np.lib.stride_tricks.sliding_window_view(E,(W,96)).reshape(-1,W,96));h+=len(x)*.08/3600
        for i,t in enumerate(q):
            la=-99
            for j in np.flatnonzero(x>=t):
                fa[i]+=j-la>15;la=j
    print(" parole réelle, fausses alertes/h",[round(float(a/h),1) for a in fa])
