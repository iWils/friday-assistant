# Essai final : tout le programme, en flux ; voix (dont upmc, jamais entendue), en silence, bruit et apres un souffle
import sys;npz=sys.argv[1]
from flux import *
from souffles import souffle
import re,collections
f=np.load(npz);D.poids={k:f[k].astype(np.float32) for k in f.files if k!="n"};k=int(sys.argv[2]);R=collections.defaultdict(list)
for j,fn in enumerate(sorted(glob.glob("/tmp/w/t/pos_fr*.wav"))[k::2]):
    if int(re.search(r"_(\d+)\.wav",fn)[1]) not in(0,3,5,6,7,9): continue
    rng=np.random.default_rng(j);x=rd(fn).astype(float);v="inconnue" if "upmc" in fn else "connue"
    for m in("calme","loin","apres souffle"):
        z=np.concatenate([np.zeros(64000),x,np.zeros(16000)])*(.05 if m=="loin" else .25);z+=piece(len(z),rng,20)
        if m=="apres souffle": s=souffle(rng,1.0)*1500;z[40000:40000+len(s)]+=s
        R[v,m].append(passe(z)[1].max())
print("\n".join(f"{npz} {a} {b} {[round(float(np.mean(np.array(v)>=t)),2) for t in(.85,.9,.95)]} n={len(v)}" for (a,b),v in sorted(R.items())))
