# corpus.py train|test debut fin : scènes continues où l'on parle par-dessus Friday -> empreintes + étiquettes
import sys,glob,os,numpy as np,re
import sim,echo; E=sim.E; from scipy.signal import butter,sosfilt,fftconvolve
from functools import lru_cache
lit=lru_cache(maxsize=400)(sim.lit)
TEST=re.compile(r"tom|miro|upmc-medium_1|sup_2_|sup_7_|en_8")
def rogner(v):
    a=np.flatnonzero(abs(v)>.04*abs(v).max()); return v[a[0]:a[-1]+1]
def scene(jeu,k):
    r=np.random.default_rng((0 if jeu=="train" else 10**6)+k); T=jeu=="test"
    pos=[f for f in sorted(glob.glob("pos/*")) if bool(TEST.search(f))==T]; neg=[f for f in sorted(glob.glob("neg/*")) if bool(TEST.search(f))==T]
    fr=[f for f in pos if "/en_" not in f]; en=[f for f in pos if "/en_" in f]
    voix=sorted(glob.glob("sarah/*")) if T else sorted(glob.glob("par/*"))+[f for f in neg if "siwis" in f and r.random()<.3]
    a=[.01,.5,1.2][k%3] if T else r.choice([.01,.3,.5,.8,1.2]); b=a*r.uniform(.1,.4)
    ser=(lambda: [-5,-10,-15,-20,-25][(k//3)%5]) if T else (lambda: r.uniform(-25,-2))
    h=np.convolve(sim.rir(r,r.uniform(.01,.04),r.uniform(3,9),800),sim.rir(r,r.uniform(.2,.6),r.uniform(12,22))); sos=butter(2,[r.uniform(200,700),r.uniform(5000,7500)],"band",fs=16000,output="sos")
    N=16000*120; mic=r.normal(0,r.uniform(8,60),N).astype(np.float32); ev=[];t=8000
    while t<N-16000*3:
        x=lit(voix[r.integers(len(voix))]); d=t+int(r.uniform(.1,.6)*16000)
        y=x/np.sqrt(np.mean(x**2))*.3; y=np.tanh(a*y+b*y*y)/a; y=sosfilt(sos,y-y.mean()); f=r.uniform(); y=np.interp(np.arange(len(y))-f,np.arange(len(y)),y); y=fftconvolve(y,h); y*=3000/np.sqrt(np.mean(y**2)); y=y[:N-d]
        mic[d:d+len(y)]+=y; ev.append((t,x)); t=d+len(x)+int(r.uniform(.05,.8)*16000)
    lab=[];t=16000*25
    while t<N-16000*4:
        u=r.uniform(); gen="appel" if u<.6 else "autre" if u<.85 else "rien"
        if gen!="rien":
            L=neg if gen=="autre" else (fr if r.uniform()<.6 else en)
            f=L[r.integers(len(L))]; v=rogner(lit(f)); s=ser(); n=len(v); w=fftconvolve(v,sim.rir(r,r.uniform(.2,.6),r.uniform(-2,8))); w*=3000*10**(s/20)/np.sqrt(np.mean(v**2))/np.sqrt(np.mean(w[:n]**2)/np.mean(v**2)); w=w[:N-t]
            mic[t:t+len(w)]+=w; lab.append((gen,t,t+n,s,f)); t+=n
        t+=int(r.uniform(2.0,3.5)*16000)
    return np.clip(mic,-32767,32767),ev,lab,a
def nettoyer(mic,ev,brut=False):
    ec=echo.Echo(); ev=list(ev); out=[]
    if brut: return mic,ec
    for i in range(0,len(mic)-1279,1280):
        while ev and ev[0][0]<=i: ec.jouer(ev.pop(0)[1])
        out.append(ec.entendre(mic[i:i+1280]))
    return np.concatenate(out),ec
if __name__=="__main__":
    jeu,d,f=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); D=E.Detecteur()
    for k in range(d,f):
        mic,ev,lab,a=scene(jeu,k); s,ec=nettoyer(mic,ev); D.vider(); emb=[];notes=[]
        for i in range(0,len(s)-1279,1280): notes.append(D.note(np.clip(s[i:i+1280],-32767,32767))); emb.append(D.emp[-1].copy())
        n=len(emb); fin=(np.arange(n)+1)*1280; y=np.zeros(n,np.int8); y[:16000*20//1280]=-1
        for g,t0,t1,_,_ in lab:
            if g=="appel": y[(fin>t0+3000)&(fin<t1+16000)]=-1; y[(fin>=t1+320)&(fin<=t1+7000)]=1
        np.savez(f"{os.environ.get("FEAT","feat")}/{jeu}_{k}.npz",emb=np.array(emb,np.float16),y=y,notes=np.array(notes,np.float32),lab=np.array([(1 if g=="appel" else 0,t0,t1,s_) for g,t0,t1,s_,_ in lab],float),qui=np.array([l[4] for l in lab]),a=a,red=10*np.log10(ec.forces[0]/ec.forces[1]))
