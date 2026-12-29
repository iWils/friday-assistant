import sys,os,threading,numpy as np,time,resource
os.environ.update(FRIDAY_JETON="x"*64,MODELE="sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8")
src=open("/home/user/w/vps/src/serveur.py").read().replace('ThreadingHTTPServer(("0.0.0.0", 8080), Requete).serve_forever()','')
exec(src)
rng=np.random.default_rng(0);res={}
for v,p,x in np.load("cmds.npy",allow_pickle=True):
    if len(p)>13: continue
    i=np.flatnonzero(abs(x)>.02); x=x[i[0]:i[-1]]
    x=np.concatenate([np.zeros(6400),x,np.zeros(8000)]);x=x+rng.normal(size=len(x))*.004
    res.setdefault(p,[]).append(ecouter((x*.7/abs(x).max()).astype(np.float32)))
for p,l in res.items(): print(p,l)
print("bruit",[ecouter((rng.normal(size=24000)*a).astype(np.float32)) for a in(.01,.1,.3)])
print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
X=np.concatenate([x for v,p,x in np.load("cmds.npy",allow_pickle=True)]).astype(np.float32)
for d in(20,60):
    t=time.time();ecouter(X[:16000*d]);print(d,time.time()-t,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
