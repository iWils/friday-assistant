# embeddings des mots (positifs / pieges), avec augmentation
from feat import *
import feat
k=int(sys.argv[1]);feat.rng=np.random.default_rng(100+k);rng=feat.rng;random.seed(k)
bgf=sorted(glob.glob("/tmp/w/dl/fleurs/fr_fr/audio/train/*.wav"))[2000:]
W=12
for f in sorted(glob.glob("pos_fr_[1-9]*.pkl")+glob.glob("pos_en_[1-9]*.pkl")+glob.glob("neg_fr_[1-9]*.pkl")+glob.glob("neg_en_[1-9]*.pkl"))[k::4]:
    P=[];N=[];pos=f.startswith("pos")
    for x,e in pickle.load(open(f,"rb")):
        for rep in range(3 if pos else 1):
            bg=rd(random.choice(bgf));lead=rng.integers(16000,29000)
            pre=(bg[:lead]*rng.uniform(0,.5)).astype(np.int16) if rng.random()<.35 else np.zeros(lead,np.int16)
            if len(pre)<lead: pre=np.resize(pre,lead)
            z=np.concatenate([pre,x,np.zeros(9000,np.int16)]);E=emb(aug(z,bg))
            if pos:
                c=endk(lead+e)
                for i in range(int(np.ceil(c+.3)),int(np.ceil(c+.3))+4):
                    if W-1<=i<len(E): P.append(E[i-W+1:i+1])
                for i in (int(c-4),int(c-6)):      # debut du mot seulement : negatif
                    if i>=W-1: N.append(E[i-W+1:i+1])
            else:
                for i in range(W-1,len(E),1): N.append(E[i-W+1:i+1])
    b=f[:-4]
    if P: np.save(f"P_{b}.npy",np.array(P,np.float16))
    np.save(f"N_{b}.npy",np.array(N,np.float16)); print(b,len(P),len(N),flush=True)
