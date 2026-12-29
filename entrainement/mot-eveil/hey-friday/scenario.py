# fabrique son.raw pour --ma-voix : 50 blocs, 10 fenêtres de 44 blocs avec l'appel, 375 blocs de parole, 250 de bruits
import numpy as np,glob,sys;sys.path.insert(0,"/tmp/w/tr");from scipy.io import wavfile
r=np.random.default_rng(1);B=1280;rd=lambda f:wavfile.read(f)[1].astype(float)
v=sys.argv[1];F=[f for f in sorted(glob.glob(f"/tmp/w/tr/hfp/pos_{v}_*.wav")) if f[-5] in "01235"];r.shuffle(F);Z=[np.zeros(50*B)]
for i in range(10):
    x=rd(F[i])*(.3 if i<6 else .06);x=x[:36*B];z=np.zeros(44*B);p=r.integers(2*B,4*B);z[p:p+len(x)]=x[:len(z)-p];Z.append(z)
b=np.concatenate([rd(f) for f in sorted(glob.glob("/tmp/w/dl/fleurs/fr_fr/audio/test/*.wav"))[:9]])[:375*B]*.8;Z.append(np.resize(b,375*B))
sys.argv=["x","0","1","0"];from souffles16 import scene;s=np.concatenate([scene(r) for _ in range(4)]);Z.append(np.resize(s,250*B)*.5)
if len(F)>10: x=rd(F[11])*.2;Z+= [np.zeros(30*B),x,np.zeros(40*B)]
z=np.concatenate(Z);(z+r.normal(0,20,len(z))).clip(-32768,32767).astype("<i2").tofile("/tmp/w/eveil/pi/son.raw")
