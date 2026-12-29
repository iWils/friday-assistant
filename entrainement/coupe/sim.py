import sys,glob,numpy as np,subprocess,time
from scipy.signal import butter,sosfilt,fftconvolve
sys.path[:0]=["/tmp/w/sim/me","/tmp/w/coupe/src"]; import ecoute as E, importlib, os
echo=importlib.import_module(os.environ.get("ECHO","echo"))
from concurrent.futures import ProcessPoolExecutor
def lit(f,sr=16000): return np.frombuffer(subprocess.run(["sox",f,"-r",str(sr),"-t","raw","-e","signed","-b","16","-c","1","-"],capture_output=True).stdout,np.int16).astype(np.float32)
def rir(r,rt,drr,n=6400,d=0):
    h=r.normal(0,1,n)*np.exp(-6.9*np.arange(n)/(rt*16000)); h[:40]=0; h/=np.sqrt((h**2).sum()); h*=10**(-drr/20); h[0]=1; return h
def scene(k,ser,dist,dit=True,seed=0,chauffe=False):
    r=np.random.default_rng(seed*1000+k)
    S=sorted(glob.glob("/tmp/w/sim/sarah/*")); V=sorted(glob.glob("/tmp/w/sim/voix/*"))
    # trajet haut-parleur -> micro : bande passante, résonances du boîtier, pièce ; distorsion avant
    h=np.convolve(rir(r,.02,6,800),rir(r,.4,18)); sos=butter(2,[r.uniform(300,600),r.uniform(5500,7000)],"band",fs=16000,output="sos")
    o=r.permutation(len(S)); phr=[S[i] for i in (o[3:9] if chauffe else o[:3])]
    mic=np.zeros(16000*90,np.float32); ev=[]; t=int(1.0*16000)
    for f in phr:
        x=lit(f); fin=t+int(r.uniform(.15,.5)*16000); fr=r.uniform(0,1)
        y=x/3277*.3/ (np.sqrt(np.mean((x/3277)**2))+1e-9)   # rms .3
        a,b=dist; y=np.tanh(a*y+b*y*y)/max(a,1e-3) if a else y
        y=y-np.mean(y); y=sosfilt(sos,y); y=np.interp(np.arange(len(y))-fr,np.arange(len(y)),y)
        y=fftconvolve(y,h); y*=3000/np.sqrt(np.mean(y**2))
        ev.append((t,x)); mic[fin:fin+len(y)]+=y; t=fin+len(x)+int(r.uniform(.1,.6)*16000)
    fini=t; v=None
    if dit:
        v=lit(V[k%len(V)]); act=np.flatnonzero(abs(v)>.05*abs(v).max()); v=v[act[0]:]
        v=fftconvolve(v,rir(r,.4,4)); v*=3000*10**(ser/20)/np.sqrt(np.mean(v[:8000]**2))
        d=int(r.uniform(ev[0][0]+16000*1.5,fini-len(v)-8000)); mic[d:d+len(v)]+=v
    else: d=None
    mic=mic[:fini+16000]+r.normal(0,25,fini+16000)
    return np.clip(mic,-32767,32767),ev,d,None if v is None else len(v)
def juge(a):
    k,ser,dist,dit,mode=a; mic,ev,d,n=scene(k,ser,dist,dit)
    D=E.Detecteur(); ec=echo.Echo(finir=mode!="lin") ;
    if mode!="brut":
        m2,e2,_,_=scene(k,0,dist,False,chauffe=True); e0=echo.Echo(finir=mode!="lin")
        for i in range(0,len(m2)-1280,1280):
            while e2 and e2[0][0]<=i: e0.jouer(e2.pop(0)[1])
            e0.entendre(m2[i:i+1280])
        ec.reprendre(e0.garder())
    notes=[];rest=np.zeros(0,np.float32);ev=list(ev);cpu=0;pos=0
    for i in range(0,len(mic)-1280,1280):
        while ev and ev[0][0]<=i: ec.jouer(ev.pop(0)[1])
        t=time.process_time()
        s=mic[i:i+1280] if mode=="brut" else ec.entendre(mic[i:i+1280]); cpu+=time.process_time()-t
        rest=np.concatenate([rest,s])
        while len(rest)>=1280: notes.append((pos,D.note(np.clip(rest[:1280],-32767,32767)))); pos+=1280; rest=rest[1280:]
    if dit: z=[q for p,q in notes if d<=p<=d+n+16000]
    else: z=[q for p,q in notes]
    er=10*np.log10(ec.forces[0]/ec.forces[1]) if ec.forces[1] else 0
    return max(z),er,cpu/len(mic)*16000,[b[0] for b in ec.bilans],[round(b[1]) for b in ec.bilans]
if __name__=="__main__":
    N=int(sys.argv[1])
    with ProcessPoolExecutor(4) as ex:
        for nom,dist in (("propre",(0.01,0)),("17 dB",(.5,.1)),("13 dB",(1.2,.4))):
            for mode in sys.argv[2].split(","):
                for ser in ([-10,-20,-26] if len(sys.argv)<4 else eval(sys.argv[3])):
                    R=list(ex.map(juge,[(k,ser,dist,True,mode) for k in range(N)])); z=np.array([r[0] for r in R])
                    print(f"{nom:14s}{mode:5s} voix {ser} dB : >=.9 {np.mean(z>=.9):.0%}  >=.7 {np.mean(z>=.7):.0%}  >=.5 {np.mean(z>=.5):.0%}  réduction {np.mean([r[1] for r in R]):.0f} dB  cpu {np.mean([r[2] for r in R]):.1%}  ratés {sum(b is None for r in R for b in r[3])}",flush=True)
                R=list(ex.map(juge,[(k,0,dist,False,mode) for k in range(N)])); z=np.array([r[0] for r in R]); print(f"   sans appel : max {z.max():.2f}, au-dessus de .5 : {(z>=.5).sum()}/{N}",R[0][3:],flush=True)
