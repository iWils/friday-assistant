import numpy as np,glob,sys;from fa import tete;exec(open("evalv.py").read().split("def multi")[0]);exec("def multi"+open("evalv.py").read().split("def multi")[1].split("\nfor m in")[0])
f=np.load("h/m5.npz");mu,sd=f["moy"],f["ect"];nz=lambda E:((np.asarray(E,np.float32)-mu)/sd).reshape(len(E),-1);sig=lambda x:1/(1+np.exp(-np.clip(x,-30,30)))
exec("def fit"+open("perso.py").read().split("def fit")[1].split("rng=")[0]);sc=multi(sys.argv[1]);rng=np.random.default_rng(0)
Ts=[(np.asarray(E),z["j"],float(z["h"])) for E,z in T];ts=[sc(E) for E,_,_ in Ts]
SP=np.concatenate([E[:60000] for E,_,_ in Ts[:1]]);
for v in sorted(set(V)-{"synth"})+["mls"]:
    sel=(V=="synth") if v=="mls" else V==v
    ids=np.unique(I[sel]);rng.shuffle(ids);U=ids[10:] if v!="mls" else ids[10:];tr=np.isin(I,ids[:10]);te=np.isin(I,U)
    own=Ts[0][0][:400];s=ts[0][:400];Xn=np.concatenate([nz(own[::4]),nz(own[np.argsort(-s)[:60]]),nz(S[0][0][::100][:100])])
    w,b=fit(nz(X[tr]),Xn,.003);bs=sc(X[te]);a=sig(nz(X[te])@w+b);It=I[te]
    for t in (.3,.5,.7,.8,.9):
        for u in (0,.5,.6,.7,.8):
            r=np.mean([((bs>=t)&(a>=u))[It==i].any() for i in U]);n=0;h=0
            for (E,J,hh),s in zip(Ts[1:],ts[1:]):
                k=np.flatnonzero(s>=t);k=k[sig(nz(E[k])@w+b)>=u] if len(k) else k;j=np.unique(J[k]);n+=0 if len(j)==0 else 1+int((np.diff(j)>25).sum());h+=hh
            print(f"{v} base>={t} avis>={u} rappel {r:.2f} faux {n} en {h:.1f} h")
