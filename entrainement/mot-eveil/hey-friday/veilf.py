# veil.py test|train k secondes : parole réelle à travers la veille. test : garde toutes les fenêtres ; train : seulement les reprises après silence
from fluxf import *
import csv,os,time
part,k,lim=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]);rng=feat_rng=np.random.default_rng(77+k+(1000 if part=="train" else 0))
import feat;feat.rng=rng
P={"fr":"fleurs/fr_fr","en":"fl_en_us/en_us","es":"fl_es_419/es_419","it":"fl_it_it/it_it","de":"fl_de_de/de_de"}
S={"test":[("fr","test"),("fr","dev"),("en","test"),("it","test"),("de","test"),("de","dev"),("it","dev"),("it","train"),("mswc","")],"train":[("fr","train"),("en","train"),("es","train"),("de","train"),("mswc","")]}[part]
L=[]
for l,sp in S:
    if l=="mswc":
        for d in (range(0,8) if part=="test" else range(8,64)):
            fs=sorted(glob.glob(f"/tmp/w/dl/mswc/fr/{d}/*.opus"));random.Random(d+7).shuffle(fs);fs=fs[:1500 if part=="test" else 700]
            L+=[("m",fs[i:i+60]) for i in range(0,len(fs),60)]
    else:
        root="/tmp/w/dl/"+P[l];bad={r[1] for r in csv.reader(open(f"{root}/{sp}.tsv"),delimiter="\t",quoting=3) if "friday" in " ".join(r).lower()}
        fs=[f for f in sorted(glob.glob(f"{root}/audio/{sp}/*.wav")) if os.path.basename(f) not in bad];random.Random(3).shuffle(fs);L+=[("f",fs[i:i+5]) for i in range(0,len(fs),5)]
random.Random(2).shuffle(L);L=L[k::4]
import subprocess
def mots(fs):   # mots isolés, vrais micros
    p=f"/tmp/w/dl/mswc/vf{part}{k}.txt";open(p,"w").write("".join("file '%s'\n"%f.replace("'","'\\''") for f in fs))
    return np.frombuffer(subprocess.run(["ffmpeg","-v","quiet","-f","concat","-safe","0","-i",p,"-ar","16000","-ac","1","-f","s16le","-"],stdout=subprocess.PIPE).stdout,np.int16)
class V2(ecoute.Veille):
    depuis=99;b=0
    def note(self,bloc):
        D.F=[];D.T=[];n0=len(self.attente);self.b+=1;nn=super().note(bloc);TT.append(nn)
        if len(self.attente)==0 and n0>0:self.depuis=0
        for f in D.F:
            self.depuis+=1
            if part=="test" or self.depuis<=22: pass
TT=[];O=[];J=[];Q=[];v=V2(D);t0=time.time();h=0
for typ,fs in L:
    if time.time()-t0>lim:break
    x=[]
    if typ=="m":
        y=mots(fs).astype(float)
        for s in np.array_split(y,20): x+=[s*rng.uniform(.3,1.2),np.zeros(int(rng.integers(8000,40000)))]
    else:
        for f in fs:
            y=rd(f).astype(float);y=y/(abs(y).max()+1)*32767*10**rng.uniform(-1.8,-.1)
            c=int(rng.integers(0,3))   # coupe la phrase : plus de reprises, à des endroits variés
            for s in np.split(y,sorted(rng.integers(0,len(y),c))): x+=[s,np.zeros(int(rng.integers(6000,40000)))]
    x=np.concatenate(x)
    if rng.random()<.4:x=aug(x,None).astype(float)
    x=(x+piece(len(x),rng)).clip(-32768,32767).astype(np.int16);h+=len(x)/57.6e6
    a=v.b
    for i in range(0,len(x)-1279,1280):v.note(x[i:i+1280])
print(part,k,round(h,2),"h",len(O),flush=True)
a=np.array(TT);print("NOUVEAU",[(t,1+int((np.diff(np.flatnonzero(a>=t))>25).sum()) if (a>=t).any() else 0) for t in (.7,.8,.9)],round(h,2))
