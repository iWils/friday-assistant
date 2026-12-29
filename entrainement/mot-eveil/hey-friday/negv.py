from flux16 import *
import feat
k=int(sys.argv[1]);rng=feat.rng=np.random.default_rng(900+k)
for te in (1,0):
    N=[];C=[];c=0
    for f in sorted(glob.glob("hf/neg_*.pkl")):
        s=int(f[:-4].split("_")[-1])
        if (s>=100)!=bool(te): continue
        for x,e in pickle.load(open(f,"rb"))[k::4]:
            c+=1;z=aug(np.concatenate([np.zeros(int(rng.integers(40000,46000))),x,np.zeros(8000)]),None).astype(float);z+=piece(len(z),rng,rng.uniform(8,60));f1,t=passe(z);N.append(f1);C+=[c*4+k]*len(f1)
    np.save(f"v/N{te}_{k}.npy",np.concatenate(N));np.save(f"v/NC{te}_{k}.npy",C);print(k,te,c,len(C),flush=True)
