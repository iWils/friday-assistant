from feat import *
k,sp,lim=int(sys.argv[1]),sys.argv[2],int(sys.argv[3]);rng=np.random.default_rng(k);import feat;feat.rng=rng
fs=sorted(glob.glob(f"/tmp/w/dl/fleurs/fr_fr/audio/{sp}/*.wav"))[:lim][k::4];O=[];n=0
for i,f in enumerate(fs):
    x=rd(f);n+=len(x)
    if sp=="train" and i%2: x=aug(x,None)
    O.append(emb(np.concatenate([rng.normal(0,3,8000).astype(np.int16),x])).astype(np.float16))
np.save(f"neg_{sp}_{k}.npy",np.concatenate(O));print(sp,k,round(n/16000/60),"min",flush=True)
