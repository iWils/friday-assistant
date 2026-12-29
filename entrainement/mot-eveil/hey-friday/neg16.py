from feat import *
import feat
k=int(sys.argv[1]);rng=feat.rng=np.random.default_rng(100+k);random.seed(k);W=16
for te in (0,1):
    N=[]
    for f in sorted(glob.glob("hf/neg_*.pkl")+glob.glob("neg_fr_[1-9]*.pkl")+glob.glob("neg_en_[1-9]*.pkl")):
        s=int(f[:-4].split("_")[-1])
        if s==0 or (s>=100)!=bool(te): continue
        for x,e in pickle.load(open(f,"rb"))[k::4]:
          for r in range(2 if f.startswith("hf") and not te else 1):
            z=np.concatenate([np.zeros(int(rng.integers(26000,30000)),np.int16),x,np.zeros(6000,np.int16)]);E=emb(aug(z,None))
            N+=[E[i-W+1:i+1] for i in range(W-1,len(E))]
    # début du mot seul (« hey » / « hey fri… ») : contre-exemple aussi
    if not te:
        for f in sorted(glob.glob("hf/pos_*.pkl")):
            if f.endswith("_0.pkl") or "_101" in f: continue
            for x,e in pickle.load(open(f,"rb"))[k::4]:
                z=np.concatenate([np.zeros(46000,np.int16),x,np.zeros(6000,np.int16)]);E=emb(aug(z,None));c=endk(46000+e)
                N+=[E[int(c-d)-W+1:int(c-d)+1] for d in (3.5,5,7) if 0<int(c-d)<len(E) and int(c-d)-W+1>=0]
    np.save(f"h/N{te}_{k}.npy",np.array(N,np.float16));print(k,te,len(N),flush=True)
