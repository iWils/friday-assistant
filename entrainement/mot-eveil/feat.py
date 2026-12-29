import numpy as np,onnxruntime as ort,wave,glob,pickle,sys,random
from scipy.signal import fftconvolve,butter,lfilter
from scipy.io import wavfile
o=ort.SessionOptions();o.intra_op_num_threads=1;o.inter_op_num_threads=1
D="/tmp/w/dl/oww/"
ME=ort.InferenceSession(D+"melspectrogram.onnx",o);EM=ort.InferenceSession(D+"embedding_model.onnx",o)
mi,ei=ME.get_inputs()[0].name,EM.get_inputs()[0].name
def emb(x):  # x int16 -> embeddings ; emb[k] se termine a l'echantillon ~ (76+8k)*160+240
    mel=ME.run(None,{mi:x.astype(np.float32)[None]})[0].squeeze()/10+2
    n=(len(mel)-76)//8+1
    w=np.stack([mel[i*8:i*8+76] for i in range(n)])[...,None].astype(np.float32)
    return np.concatenate([EM.run(None,{ei:w[i:i+64]})[0].reshape(-1,96) for i in range(0,n,64)])
endk=lambda e:(e-240)/1280-76/8   # indice d'embedding dont la fin tombe a e
def rd(f):
    sr,x=wavfile.read(f);assert sr==16000
    if x.dtype!=np.int16: x=(x*32767).clip(-32768,32767).astype(np.int16)
    return x
rng=np.random.default_rng()
def noise(n):
    w=rng.normal(size=n)
    c=rng.random()
    if c<.4: w=lfilter([1],[1,-rng.uniform(.8,.97)],w)
    return w/(w.std()+1e-9)
def aug(x,bg):
    x=x.astype(np.float64)
    if rng.random()<.5:
        t=rng.uniform(.08,.5);r=rng.normal(size=int(16000*t))*np.exp(-6.9*np.arange(int(16000*t))/(16000*t));r[0]=0;r*=rng.uniform(.2,.9)/np.sqrt((r**2).sum()+1e-9);r[0]=1;x=fftconvolve(x,r)[:len(x)]
    if rng.random()<.5:
        b,a=butter(1,[rng.uniform(80,350)/8000,rng.uniform(3000,7500)/8000],"band");x=lfilter(b,a,x)
    pk=abs(x).max()+1e-6;lvl=10**rng.uniform(-1.6,-.1)*32767;x*=lvl/pk
    rms=np.sqrt((x**2).mean());y=x+noise(len(x))*rms*10**(-rng.uniform(5,60)/20)
    if bg is not None and rng.random()<.35:
        b=bg.astype(float);b=np.resize(b,len(x));y+=b/(b.std()+1e-6)*rms*10**(-rng.uniform(5,20)/20)
    return y.clip(-32768,32767).astype(np.int16)
