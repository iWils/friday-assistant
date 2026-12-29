import numpy as np,subprocess,os,sys,time,json,wave,glob,shutil
W="/home/user/w/test"; C="/home/user/up/whisplay-ai-chatbot"
def lit(f):
    w=wave.open(f); return np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(float)
def lance(nom,mode,pause,bruit,volume,voix="piper-tom",dit=True,port="0"):
    T=f"/tmp/sc/{nom}-{mode}"; shutil.rmtree(T,ignore_errors=True); os.makedirs(T+"/me")
    shutil.copy(W+"/mot-eveil/ecoute.py",T+"/me/")
    r=np.random.default_rng(1)
    v=lit(f"{W}/{voix}.wav"); a=np.flatnonzero(abs(v)>600); v=v[a[0]:]; cmd=v[:int(16000*2.6)].copy(); cmd*=volume/np.abs(cmd).max()
    ap=lit(W+"/piper-jessica.wav"); a=np.flatnonzero(abs(ap)>600); ap=ap[a[0]:a[0]+11000]; ap=ap*volume/np.abs(ap).max()
    s=r.normal(0,bruit,16000*40)
    t=6.0; s[int(t*16000):][:len(ap)]+=ap; fin=t+len(ap)/16000
    d=fin+pause
    if dit: s[int(d*16000):][:len(cmd)]+=cmd
    np.clip(s,-32767,32767).astype(np.int16).tofile(T+"/scene.raw")
    open(T+"/appel","w").write(str(fin+0.25)); open(T+"/t0","w").write(str(time.time()))
    e=dict(os.environ,T=T,PATH=W+"/bin:"+os.environ["PATH"],MOT_EVEIL_DOSSIER=T+"/me",WAKE_WORD_ENABLED="true",WAKE_WORD_PYTHON_PATH=W+"/ecouter.py",ALSA_INPUT_DEVICE="FAUXMIC",ALSA_OUTPUT_DEVICE="HP",ASR_SERVER="parakeet",GEMINI_API_KEY="x",GEMINI_MODEL="gemini-3.5-flash-lite",HOME=T)
    if port!="0": e.update(API="1",ECOUTE_VPS="/tmp/tr/vps.env",NODE_EXTRA_CA_CERTS="/tmp/tr/c.pem")
    D=C if mode=="neuf" else C+"-origine"
    p=subprocess.run(["node","dist/essai.js"],cwd=D,env=e,capture_output=True,text=True,timeout=60)
    L=[l for l in (p.stdout+p.stderr).splitlines() if any(k in l for k in("[ecoute]","WAKE","Ambient","Error","busy","DELAI","TEXTE","WakeWord","Starting rec"))]
    res=json.load(open(T+"/resultat")) if os.path.exists(T+"/resultat") else {}
    f=res.get("fichier"); out=dict(nom=nom,mode=mode)
    if f and os.path.exists(f) and os.path.getsize(f)>200:
        subprocess.run(["/usr/bin/sox",f,"-r","16000","-c","1",T+"/x.wav"],check=True); x=lit(T+"/x.wav")
        # part de la phrase gardée : corrélation par tranches de 0,2 s
        g=0;tot=0;prem=None
        n=len(x)+len(cmd); c=np.fft.irfft(np.fft.rfft(x,n)*np.conj(np.fft.rfft(cmd,n)),n); k=int(c.argmax()); k=k-n if k>len(x) else k
        for i in range(0,len(cmd)-3200+1,3200):
            m=cmd[i:i+3200]
            if m.std()<volume*0.03: continue
            tot+=1; j=k+i; seg=x[max(j,0):max(j+3200,0)]
            ok=len(seg)==3200 and np.corrcoef(seg,m)[0,1]>.6
            g+=ok
            if ok and prem is None: prem=i/16000
        out.update(garde=f"{g}/{tot}",debut_perdu=prem,duree=round(len(x)/16000,1),fin_a=round(res["t"]-float(open(T+"/t0").read())-d-2.6,1))
    else: out["fichier"]=f and os.path.basename(f)[-10:]
    out["busy"]=os.path.exists(T+"/busy"); out["etat"]=res.get("etat"); out["reste"]=os.listdir(T+"/me")
    return out,L
if __name__=="__main__":
    from concurrent.futures import ThreadPoolExecutor
    cas=[("enchaine",0.1,40,6000),("pause05",.5,40,6000),("pause1",1,40,6000),("pause3",3,40,6000),("bruyant",.3,250,6000),("faible",.3,15,500),("faible3",3,15,500),("seul",0,40,6000,"piper-tom",False),("s3",.2,60,3000,"s3-0")]
    modes=sys.argv[1:] or ["origine","neuf"]
    with ThreadPoolExecutor(9) as ex:
        fs=[ex.submit(lance,c[0],m,*c[1:],**({"port":"1"} if m=="neuf" else {})) for m in modes for c in cas]
        for f in fs:
            o,L=f.result(); print(o); 
            if "-v" in os.environ.get("V",""): print("   ","\n    ".join(L))
