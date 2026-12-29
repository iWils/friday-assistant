# « Friday » a travers la veille, avec augmentation : fenetres ou le mot vient de finir
from flux import *
from souffles import souffle
import feat,re
k=int(sys.argv[1]);rng=feat.rng=np.random.default_rng(300+k);P=[];V=[]
L=[(x,e,"synth") for f in sorted(glob.glob("pos_fr_[1-9]*.pkl")+glob.glob("pos_en_[1-9]*.pkl")) for x,e in pickle.load(open(f,"rb"))][k::4]
for fn in sorted(glob.glob("/tmp/w/t/pos_*.wav")+glob.glob("miro/pos_*.wav")):
    i=int(re.search(r"_(\d+)\.wav",fn)[1]);v=re.search(r"pos_(.*?)_[\d.]+_\d+",fn)[1]
    if i in(0,6) or (v.startswith("en") and i in(0,)):
        if sum(map(ord,fn))%4!=k: continue
        x=rd(fn);nz=np.flatnonzero(abs(x)>900);L.append((x[:nz[-1]+200],nz[-1],v))
for x,e,v in L:
    for rep in range(1 if v=="synth" else 8):
        f=rng.uniform(.85,1.18) if v!="synth" else 1;n=int(len(x)/f);y=np.interp(np.arange(n)*f,np.arange(len(x)),x);en=int(e/f)
        lead=64000+int(rng.integers(0,1280));z=np.concatenate([np.zeros(lead),y,np.zeros(9000)]);z=aug(z,None).astype(float)
        if rng.random()<.15: s=souffle(rng)*z.std()*rng.uniform(.3,1.5);a=max(0,lead-len(s)-int(rng.integers(0,8000)));z[a:a+len(s)]+=s[:len(z)-a]
        z+=piece(len(z),rng,rng.uniform(8,60));fi=lead+en
        # fenetres terminees 30 a 300 ms apres le mot
        D.vider();v2=ecoute.Veille(D);zi=z.clip(-32768,32767).astype(np.int16)
        for i in range(0,len(zi)-1279,1280):
            D.F=[];D.T=[];v2.note(zi[i:i+1280]);dt=i+1280-fi
            if 300<=dt<=4900 and D.F: P.append(D.F[-1]);V.append(v)
np.save(f"PV_{k}.npy",np.array(P));np.save(f"PVn_{k}.npy",V);print(k,len(P),flush=True)
