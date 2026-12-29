from feat import *
import feat;rng=feat.rng=np.random.default_rng(9);W=12;P=[];N=[]
def vit(x,f): n=int(len(x)/f);return np.interp(np.arange(n)*f,np.arange(len(x)),x)
import re
VIC={0,1,6,9-1}   # phrases ou « Friday » est seul ou en fin
for fn in glob.glob(sys.argv[1]+"/pos_"+sys.argv[2]+"*.wav"):
    i=int(re.search(r"_(\d+)\.wav",fn)[1])
    if i not in (0,1,2,6): continue
    x=rd(fn).astype(float);nz=np.flatnonzero(abs(x)>900);x=x[:nz[-1]+200]
    for rep in range(int(sys.argv[3])):
        y=vit(x,rng.uniform(.82,1.22));l=rng.integers(18000,26000);z=np.concatenate([np.zeros(l),y,np.zeros(9000)]).astype(np.int16)
        E=emb(aug(z,None));c=endk(l+len(y))
        for k in range(int(np.ceil(c+.3)),int(np.ceil(c+.3))+4):
            if k<len(E):P.append(E[k-W+1:k+1])
np.save(f"P_{sys.argv[4]}.npy",np.array(P,np.float16));print(len(P))
