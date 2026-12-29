import numpy as np,sys
F=[np.load(f) for f in sys.argv[2:]]
np.savez_compressed(sys.argv[1],n=16,moy=F[0]["moy"].astype(np.float16),ect=F[0]["ect"].astype(np.float16),**{k:np.stack([f[k] for f in F]).astype(np.float16) for k in("a1","b1","a2","b2","a3","b3")})
