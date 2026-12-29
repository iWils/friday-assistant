import sys,json,base64,io,re,time,resource,numpy as np,sherpa_onnx as so,soundfile as sf,unicodedata
def rss(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024
def cur(): return int(open("/proc/self/statm").read().split()[1])*4//1024
m=sys.argv[1];P="/home/user/p/"
C=[(p,x.astype(np.float32)) for v,p,x in np.load("cmds.npy",allow_pickle=True) if v in(0,2,5)]
F=[]
for t,b in json.load(open("clips/clips.json")):
    x,sr=sf.read(io.BytesIO(base64.b64decode(b)),dtype="float32"); assert sr==16000,sr; F.append((t,x))
b0=cur()
if m=="kroko": d=P+"sherpa-onnx-streaming-zipformer-fr-kroko-2025-08-06/";r=so.OnlineRecognizer.from_transducer(encoder=d+"encoder.onnx",decoder=d+"decoder.onnx",joiner=d+"joiner.onnx",tokens=d+"tokens.txt",num_threads=1)
if m=="zip23": d=P+"sherpa-onnx-streaming-zipformer-fr-2023-04-14/";k="-epoch-29-avg-9-with-averaged-model.int8.onnx";r=so.OnlineRecognizer.from_transducer(encoder=d+"encoder"+k,decoder=d+"decoder"+k,joiner=d+"joiner"+k,tokens=d+"tokens.txt",num_threads=1)
if m in("tiny","base"): d=P+f"sherpa-onnx-whisper-{m}/{m}-";r=so.OfflineRecognizer.from_whisper(encoder=d+"encoder.int8.onnx",decoder=d+"decoder.int8.onnx",tokens=d+"tokens.txt",language="fr",num_threads=1)
if m=="parakeet": d="sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/";r=so.OfflineRecognizer.from_transducer(encoder=d+"encoder.int8.onnx",decoder=d+"decoder.int8.onnx",joiner=d+"joiner.int8.onnx",tokens=d+"tokens.txt",num_threads=1,model_type="nemo_transducer")
def dec(x):
    s=r.create_stream()
    if m in("kroko","zip23"):
        s.accept_waveform(16000,np.concatenate([x,np.zeros(12800,np.float32)]));s.input_finished()
        while r.is_ready(s): r.decode_stream(s)
        return r.get_result(s).strip()
    s.accept_waveform(16000,x);r.decode_stream(s);return s.result.text.strip()
N={"dix-huit":"18","dix":"10"}
def norm(t):
    t=t.lower().replace("’","'"); t=re.sub(r"dix[- ]huit","18",t);t=re.sub(r"\bdix\b","10",t)
    return re.sub(r"[^\w]+"," ",t).split()
def ed(a,b):
    D=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        p,D[0]=D[0],i
        for j,y in enumerate(b,1): p,D[j]=D[j],min(D[j]+1,D[j-1]+1,p+(x!=y))
    return D[-1]
rng=np.random.default_rng(0);cpu=time.process_time();sec=0;out=[]
for nom,L in(("questions",C),("lues",F)):
    e=n=juste=0
    for t,x in L:
        y=np.concatenate([np.zeros(6400),x,np.zeros(8000)]);y=(y+rng.normal(size=len(y))*.004).astype(np.float32);sec+=len(y)/16000
        h=dec(y);a,b=norm(t),norm(h);k=ed(a,b);e+=k;n+=len(a);juste+=k==0
        if nom=="questions" and k and len(out)<14: out.append(f"{t} => {h}")
    print(m,nom,f"mots faux {100*e/n:.0f} %, phrases exactes {juste}/{len(L)}")
c=time.process_time()-cpu
print(m,f"CPU {c/sec:.3f} s par s de son, mémoire max {rss()} Mo (avant modèle {b0})");print("\n".join(out))
