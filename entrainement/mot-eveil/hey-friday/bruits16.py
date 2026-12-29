from flux16 import *
import csv
from scipy.signal import resample_poly
k=int(sys.argv[1]);R=list(csv.DictReader(open("/tmp/w/dl/esc/meta/esc50.csv")))[k::4]
import feat;rng=feat.rng=np.random.default_rng(50+k);F={0:[],1:[]};M={0:[],1:[]}
for j,r in enumerate(R):
    sr,x=wavfile.read("/tmp/w/dl/esc/audio/"+r["filename"]);x=resample_poly(x.astype(float),160,441);te=int(r["fold"]=="5")
    x*=10**rng.uniform(-1.3,0)*32767/(abs(x).max()+1)
    if not te and rng.random()<.4: x=aug(x,None).astype(float)
    z=np.concatenate([np.zeros(64000),x,np.zeros(12000)]);z+=piece(len(z),rng)
    f,t=passe(z);F[te].append(f);M[te]+=[(r["category"],j*4+k)]*len(f)
for te in F: np.save(f"h/B{te}_{k}.npy",np.concatenate(F[te]));np.save(f"h/M{te}_{k}.npy",np.array(M[te]))
print(k,sum(map(len,F[0])),sum(map(len,F[1])),flush=True)
