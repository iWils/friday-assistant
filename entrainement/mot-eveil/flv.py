from flux import *
k=int(sys.argv[1]);rng=np.random.default_rng(k);F=[]
for f in sorted(glob.glob("/tmp/w/dl/fleurs/fr_fr/audio/train/*.wav"))[2000:2320][k::4]:
    x=rd(f)*rng.uniform(.1,1);F.append(passe(np.concatenate([piece(56000,rng,20),x+piece(len(x),rng,20)]))[0])
np.save(f"FV_{k}.npy",np.concatenate(F));print("fleurs",k,sum(map(len,F)),flush=True)
