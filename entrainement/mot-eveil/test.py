import numpy as np,glob,re,collections,sys
f=np.load("friday.npz");p={k:f[k].astype(np.float32) for k in f.files};W=int(p["n"])
from feat import *
import feat;feat.rng=np.random.default_rng(5)
def score(E):
    E=(E.astype(np.float32)-p["moy"])/p["ect"];X=np.lib.stride_tricks.sliding_window_view(E,(W,96)).reshape(-1,W*96)
    h=np.maximum(X@p["a1"].T+p["b1"],0);h=np.maximum(h@p["a2"].T+p["b2"],0);return 1/(1+np.exp(-(h@p["a3"].T+p["b3"])[:,0]))
R=collections.defaultdict(list)
for fn in sorted(glob.glob("/tmp/w/t/pos_*.wav")):
    v=re.match(r".*pos_(.*?)_[\d.]+_\d+.wav",fn)[1];x=rd(fn)
    for m in ("propre","degrade"):
        z=np.concatenate([np.zeros(24000,np.int16),x,np.zeros(8000,np.int16)])
        if m=="degrade": z=aug(z,None)
        R[m,v].append(score(emb(np.concatenate([feat.rng.normal(0,3,1000).astype(np.int16),z]))).max())
T=[.3,.5,.7,.8,.9,.95]
print("seuil",T)
for k,v in R.items(): print(*k,[f"{np.mean(np.array(v)>=t):.0%}" for t in T])
for name,g in(("parole réelle FLEURS test","neg_test_*.npy"),("FLEURS train","neg_train_*.npy")):
    fa=np.zeros(len(T));h=0
    for q in glob.glob(g):
        s=score(np.load(q));h+=len(s)*.08/3600
        for i,t in enumerate(T):
            last=-99
            for j in np.flatnonzero(s>=t):
                if j-last>15: fa[i]+=1
                last=j
    print(name,f"{h:.1f} h, fausses alertes/h",(fa/h).round(1))
