# pos16.py k test? : « Hey Friday » à travers le vrai programme. Phrase d'avant : silence, bruit de pièce ou parole réelle.
from flux16 import *
from souffles16 import souffle
import feat,re
k,te=int(sys.argv[1]),int(sys.argv[2]);rng=feat.rng=np.random.default_rng(300+k+50*te);P=[];V=[];I=[]
bgf=sorted(glob.glob("/tmp/w/dl/fleurs/fr_fr/audio/train/*.wav"))[::7]
rep=int(sys.argv[3]);L=[]
for f in sorted(glob.glob("hf/pos_*.pkl")):
    s=int(f[:-4].split("_")[-1])
    if s==0 or (s>=100)!=bool(te): continue
    L+=[(x,e,"synth",rep) for x,e in pickle.load(open(f,"rb"))]
for fn in sorted(glob.glob("hfp/pos_*.wav")):
    i=int(re.search(r"_(\d+)\.wav",fn)[1]);v=re.search(r"pos_(.*?)_[\d.]+_\d+",fn)[1];t=v.startswith("fr_FR-upmc") or v.endswith("_810")
    if t!=bool(te) or i>=(6 if v.startswith("fr") else 3): continue
    x=rd(fn);nz=np.flatnonzero(abs(x)>900);L.append((x[:nz[-1]+200],nz[-1],v,10))
L=L[k::4];c=0
for x,e,v,r in L:
    for _ in range(r):
        f=rng.uniform(.85,1.18);n=int(len(x)/f);y=np.interp(np.arange(n)*f,np.arange(len(x)),x);en=int(e/f)
        lead=int(rng.integers(40000,60000));pre=np.zeros(lead)
        if rng.random()<.35:
            b=np.resize(rd(random.choice(bgf)).astype(float),lead);pre=b*rng.uniform(.05,.8);g=int(rng.integers(0,16000));pre[lead-g:]*=.02
        z=aug(np.concatenate([pre,y,np.zeros(9000)]),None).astype(float)
        if rng.random()<.1:
            s=souffle(rng)*z.std()*rng.uniform(.3,1.5);a=max(0,lead-len(s)-int(rng.integers(0,8000)));z[a:a+len(s)]+=s[:len(z)-a]
        z+=piece(len(z),rng,rng.uniform(8,60));fi=lead+en;c+=1
        D.vider();v2=ecoute.Veille(D);zi=z.clip(-32768,32767).astype(np.int16)
        for i in range(0,len(zi)-1279,1280):
            D.F=[];D.T=[];v2.note(zi[i:i+1280]);dt=i+1280-fi
            if 300<=dt<=5000 and D.F: P.append(D.F[-1]);V.append(v);I.append(c*4+k)
np.save(f"h/P{te}_{k}.npy",np.array(P));np.savez(f"h/Pn{te}_{k}.npz",v=V,i=I);print(k,te,c,len(P),flush=True)
