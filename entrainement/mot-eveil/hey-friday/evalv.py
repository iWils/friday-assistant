# evalv.py modele... : mesure dans le vrai programme (fenêtres vues par la veille)
import numpy as np,glob,sys
from fa import tete,ev
Q=[.5,.6,.7,.8,.9,.95]
T=[(np.load(f"v/test_{k}.npy",mmap_mode="r"),np.load(f"v/testn_{k}.npz")) for k in range(4)]
P=[(np.load(f"h/P1_{k}.npy"),np.load(f"h/Pn1_{k}.npz")) for k in range(4)];X=np.concatenate([p for p,_ in P]);V=np.concatenate([z["v"] for _,z in P]);I=np.concatenate([z["i"] for _,z in P])
C=[(np.load(f"h/B1_{k}.npy"),np.load(f"h/M1_{k}.npy")[:,1]) for k in range(4)];S=[(np.load(f"h/S1_{k}.npy"),np.load(f"h/SC1_{k}.npy")) for k in range(4)]
NN=[(np.load(f"v/N1_{k}.npy"),np.load(f"v/NC1_{k}.npy")) for k in range(4) if glob.glob(f"v/NC1_{k}.npy")]
def multi(ms):   # plusieurs modèles : moyenne des avis
    L=[tete(m)[1] for m in ms.split("+")];lo=lambda p:np.log(np.clip(p,1e-9,1-1e-9)/(1-np.clip(p,1e-9,1-1e-9)))
    return L[0] if len(L)==1 else (lambda E:1/(1+np.exp(-np.mean([lo(l(E)) for l in L],0))))
for m in sys.argv[1:]:
    sc=multi(m);print("==",m,Q);h=0;a=np.zeros(len(Q),int)
    for E,z in T:
        s=sc(np.asarray(E));J=z["j"];h+=float(z["h"])
        for i,t in enumerate(Q):
            j=np.unique(J[s>=t]);a[i]+=0 if len(j)==0 else 1+int((np.diff(j)>25).sum())
    print(f"  parole {h:.1f} h",a,"par heure",(a/h).round(2));s=sc(X)
    for nom,sel in (("inconnues MLS",V=="synth"),("upmc",V!="synth")):
        ids=np.unique(I[sel]);mx=np.array([s[I==i].max() for i in ids]);print("  rappel",nom,[round(float((mx>=t).mean()),2) for t in Q])
    for nom,D in (("bruits",C),("souffles",S),("mots proches",NN)):
        r={}
        for k,(E,c) in enumerate(D):
            for key,v in zip(c,sc(E)): r[k,str(key)]=max(r.get((k,str(key)),0),v)
        print("  "+nom,[int(sum(v>=t for v in r.values())) for t in Q],"/",len(r))
