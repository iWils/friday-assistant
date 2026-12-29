# perso.py modele : simule une voix inconnue qui s'enregistre 10 fois ; effet du 2e avis sur le rappel et les faux réveils
import numpy as np,glob,sys
from fa import *
m=sys.argv[1];W,sc=tete(m);f=np.load(m);mu,sd=f["moy"],f["ect"]
nz=lambda E:((E.astype(np.float32)-mu)/sd).reshape(len(E),-1)
P=np.concatenate([np.load(f"h/P1_{k}.npy") for k in range(4)]);z=[np.load(f"h/Pn1_{k}.npz") for k in range(4)];V=np.concatenate([a["v"] for a in z]);I=np.concatenate([a["i"] for a in z])
def fit(Xp,Xn,C):   # logistique L2, classes équilibrées ; noyau linéaire
    X=np.concatenate([Xp,Xn]);y=np.r_[np.ones(len(Xp)),np.zeros(len(Xn))];w=np.where(y>0,.5/len(Xp),.5/len(Xn));K=X@X.T/X.shape[1]+0;a=np.zeros(len(X));b=0.
    for _ in range(400):
        s=1/(1+np.exp(-np.clip(K@a+b,-30,30)));g=w*(s-y);a-=8*(g+C*a);b-=4*g.sum()
    return (X.T@a)/X.shape[1],b
rng=np.random.default_rng(0)
bulk=[np.load(x) for x in sorted(glob.glob("bulk/it_it_test_*.npy")+glob.glob("bulk/fr_fr_test_*.npy")+glob.glob("bulk/mswc_test_*.npy"))]
cand=[];h=0
for E in bulk:
    w=np.lib.stride_tricks.sliding_window_view(E,(W,96)).reshape(-1,W,96);s=sc(w);h+=len(s)*.08/3600;j=np.flatnonzero(s>.3);cand.append((j,s[j],w[j].copy()))
G=np.concatenate([np.load(f"h/N0_{k}.npy")[::400] for k in range(4)])
for v in sorted(set(V)-{"synth"}):
    ids=np.unique(I[V==v]);rng.shuffle(ids);tr=np.isin(I,ids[:10]);te=np.isin(I,ids[10:])
    b=sc(P[te]);own=bulk[0][:400];Xn=np.concatenate([nz(np.lib.stride_tricks.sliding_window_view(own,(W,96)).reshape(-1,W,96)[::2]),nz(G)])
    for C in (.003,.02):
        w,bb=fit(nz(P[tr]),Xn,C);a=1/(1+np.exp(-(nz(P[te])@w+bb)))
        for t in (.5,.8,.9):
            mx=lambda s:np.mean([s[I[te]==i].max() for i in ids[10:]]);r0=np.mean([b[I[te]==i].max()>=t for i in ids[10:]]);r1=np.mean([(np.minimum(b,2*a))[I[te]==i].max()>=t for i in ids[10:]])
            f0=f1=0
            for j,s,E in cand[1:]:
                q=np.minimum(s,2/(1+np.exp(-(nz(E)@w+bb)))) if len(j) else s
                for ss,k in ((s,0),(q,1)):
                    jj=j[ss>=t];n=0 if len(jj)==0 else 1+int((np.diff(jj)>25).sum())
                    if k:f1+=n
                    else:f0+=n
            print(v,"C",C,"seuil",t,"rappel %.2f -> %.2f"%(r0,r1),"faux/h %.2f -> %.2f"%(f0/h,f1/h))
