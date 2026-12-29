import numpy as np,glob,sys
def noter(M,emb):
    o=[]
    for f in M:
        x=((emb-f["moy"])/f["ect"]).astype(np.float32);w=np.stack([x[i-15:i+1].reshape(-1) for i in range(15,len(x))])
        A=[f[k] for k in("a1","b1","a2","b2","a3","b3")]
        for c in range(len(A[0]) if A[0].ndim==3 else 1):
            a1,b1,a2,b2,a3,b3=[a[c] if A[0].ndim==3 else a for a in A]
            h=np.maximum(w@a1.T+b1,0);h=np.maximum(h@a2.T+b2,0);o.append((h@a3.T+b3)[:,0])
    z=np.mean(o,0);return np.r_[np.zeros(15),1/(1+np.exp(-z))]
def bilan(M,titre):
    par={};H=0;fa={t:0 for t in(.7,.73,.76,.8)};fv=dict(fa);hv=0
    for g in sorted(glob.glob(__import__("os").environ.get("FEAT","feat")+"/test_*.npz")):
        a=np.load(g);z=noter(M,a["emb"].astype(np.float32)) if M else a["notes"];n=len(z);fin=(np.arange(n)+1)*1280;d=float(a["a"])
        libre=fin>16000*20;autre=np.zeros(n,bool)
        for (app,t0,t1,s),q in zip(a["lab"],a["qui"]):
            m=(fin>t0)&(fin<t1+16000*1.2)
            if app: par.setdefault((d,s),[]).append(z[m].max());libre&=~m
            else: autre|=m
        H+=(libre&~autre).sum()*.08/3600;hv+=autre.sum()*.08/3600
        for t in fa:
            for mask,dst in((libre&~autre,fa),(libre&autre,fv)):
                i=np.flatnonzero((z>=t)&mask);dst[t]+=len([j for k,j in enumerate(i) if k==0 or j-i[k-1]>12])
    print("==",titre);
    for t in fa:
        print(f"seuil {t}: "+" | ".join(f"dist {d}: "+" ".join(f"{s:.0f}dB {np.mean(np.array(par[d,s])>=t):.0%}" for dd,s in sorted(par,reverse=True) if dd==d) for d in(.01,.5,1.2))+f" | faux: {fa[t]} en {H*60:.0f} min d'elle seule, {fv[t]} en {hv*60:.0f} min d'autres gens")
if __name__=="__main__": bilan([],"modèle actuel");bilan([np.load(f) for f in sys.argv[1:]],"nouveau") if sys.argv[1:] else None
