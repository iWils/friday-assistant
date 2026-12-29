# scène simulée passée en temps réel à Ecoute, trace des retards. usage: lent.py F python trace.py
import sys,time,os,numpy as np; sys.path[:0]=["/tmp/w/sim/me","/tmp/w/lent/mod","/tmp/w/sim"]
import coupe
d=np.load("/tmp/w/lent/scene.npz"); mic=d["mic"]; T=[int(x) for x in d["t"]]
e=coupe.Ecoute(); W=d["w"]; t0=time.monotonic(); i=0; j=0; c0=coupe.temps_des_fils(); pire=0; L=[]
while i<len(mic)-1280:
    dispo=(time.monotonic()-t0)*16000
    if dispo<i+1280: time.sleep((i+1280-dispo)/16000); continue
    while j<len(T) and T[j]<=i: e.jouer(coupe.lire_wav(str(W[j]))); j+=1
    e.entendre(mic[i:i+1280]); e.appels(); i+=1280
    L.append(((time.monotonic()-t0)-i/16000, e.a_noter.qsize()*.08))
    if len(L)%25==0: x=np.array(L[-25:]); print(f"{i/16000:5.1f}s principal {x[:,0].mean():.2f} (pire {x[:,0].max():.2f})  file détecteur {x[:,1].mean():.2f} (pire {x[:,1].max():.2f})",flush=True)
c1=coupe.temps_des_fils(); D=time.monotonic()-t0; print("cpu",[round(100*(b-a)/D,1) for a,b in zip(c0,c1)],"%")
