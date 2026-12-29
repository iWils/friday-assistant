import sys,time,csv,re,unicodedata,numpy as np,soundfile as sf,sherpa_onnx as so
nom,th=sys.argv[1],int(sys.argv[2])
t=time.time()
d={"small":"sherpa-onnx-whisper-small","turbo":"sherpa-onnx-whisper-turbo"}.get(nom)
if d: r=so.OfflineRecognizer.from_whisper(encoder=f"{d}/{nom}-encoder.int8.onnx",decoder=f"{d}/{nom}-decoder.int8.onnx",tokens=f"{d}/{nom}-tokens.txt",language="fr",num_threads=th)
else:
    d="sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"; r=so.OfflineRecognizer.from_transducer(encoder=d+"/encoder.int8.onnx",decoder=d+"/decoder.int8.onnx",joiner=d+"/joiner.int8.onnx",tokens=d+"/tokens.txt",num_threads=th,model_type="nemo_transducer")
ch=time.time()-t
def mots(s): return re.findall(r"[a-z0-9]+",unicodedata.normalize("NFD",s.lower()).encode("ascii","ignore").decode())
def dist(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1): q.append(min(p[j]+1,q[-1]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1]
L=[l.split("\t") for l in open("fl/fr_fr/dev.tsv")]
import os
L=[l for l in L if os.path.exists("fl/fr_fr/audio/dev/"+l[1]) and int(l[5])<16000*7 and not re.search(r"\d",l[2])]
L.sort(key=lambda l:l[1]); L=L[:int(sys.argv[3])]
rng=np.random.default_rng(0)
def dire(x):
    s=r.create_stream(); (d.startswith("sherpa-onnx-whisper") and s.set_option("max_tokens_per_second","25")); s.accept_waveform(16000,x.astype(np.float32)); t=time.time(); r.decode_stream(s); return s.result.text.strip(),time.time()-t
dire(np.zeros(16000))
for bruit in (0,1):
    e=n=0;T=[];pire=[]
    for l in L:
        x,_=sf.read("fl/fr_fr/audio/dev/"+l[1])
        if bruit: b=np.cumsum(rng.normal(size=len(x))); b=b-np.convolve(b,np.ones(400)/400,"same"); x=x+b*x.std()/b.std()*10**(-8/20)
        h,dt=dire(x); T.append(dt); k=dist(mots(l[2]),mots(h)); e+=k;n+=len(mots(l[2])); pire.append((k,l[1],len(x)/16000,l[2],h))
    print(f"{nom} th{th} bruit{bruit} n{len(L)} WER {100*e/n:.1f}% temps med {np.median(T):.2f} max {max(T):.2f} charge {ch:.1f}s",flush=True)
print([x for x in open("/proc/self/status") if "HWM" in x][0].strip())
for z in ([np.zeros(48000),rng.normal(size=48000)*.01]): print("vide:",dire(z))
if len(sys.argv)>4:
    for p in sorted(pire,key=lambda p:p[2])[:14]: print(p)
