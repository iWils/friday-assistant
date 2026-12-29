# mots français isolés (Common Voice, vrais micros), mis bout à bout : 8 dossiers sur 64 gardés pour le test
from feat import *
import feat,subprocess
k=int(sys.argv[1]);random.seed(k);rng=feat.rng=np.random.default_rng(k)
for part,D in (("test",[k,k+4]),("train",range(8+k,64,4))):
    O=[];n=0
    for d in D:
        fs=sorted(glob.glob(f"/tmp/w/dl/mswc/fr/{d}/*.opus"));random.Random(d).shuffle(fs);fs=fs[:4000 if part=="test" else 2200]
        for i in range(0,len(fs),200):
            lst=f"/tmp/w/dl/mswc/l{k}.txt";open(lst,"w").write("".join("file '%s'\n"%f.replace("'","'\\''") for f in fs[i:i+200]))
            r=subprocess.run(["ffmpeg","-v","quiet","-f","concat","-safe","0","-i",lst,"-ar","16000","-ac","1","-f","s16le","-"],stdout=subprocess.PIPE).stdout
            x=np.frombuffer(r,np.int16);n+=len(x)
            if len(x)<32000: continue
            if (i//200)%2: x=aug(x,None)
            O.append(emb(x).astype(np.float16))
    np.save(f"/tmp/w/tr/bulk/mswc_{part}_{k}.npy",np.concatenate(O));print(part,k,round(n/16000/3600,2),"h",flush=True)
