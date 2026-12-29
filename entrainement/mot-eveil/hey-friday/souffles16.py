# Souffles de bouche, aspirations, gresillement de resistance, clics de bouton, « pops » pres du micro.
from flux16 import *
from scipy.signal import iirpeak,sosfilt
def env(n,rng):
    a=int(n*rng.uniform(.03,.5));d=int(n*rng.uniform(.1,.5));e=np.ones(n);e[:a]=np.linspace(0,1,a)**rng.uniform(.5,2);e[n-d:]*=np.linspace(1,0,d)**rng.uniform(.5,2)
    k=rng.integers(3,14);return e*np.interp(np.arange(n),np.linspace(0,n,k),rng.uniform(.3,1,k))
def souffle(rng,d=None):
    n=int(16000*(d or rng.uniform(.15,2.8)));w=rng.normal(size=n)
    b,a=butter(1,[rng.uniform(60,900)/8000,rng.uniform(1500,7600)/8000],"band");y=lfilter(b,a,w);y/=y.std()
    # resonances de la bouche, qui glissent pendant le souffle
    f0=rng.uniform([300,900,2200],[900,2200,3800]);f1=f0*rng.uniform(.6,1.6,3);B=640;out=np.zeros(n);zi=[np.zeros(2)]*3;g=rng.uniform(0,2.5,3)
    for i in range(0,n,B):
        for r in range(3):
            f=np.clip(f0[r]+(f1[r]-f0[r])*i/n,150,7000);b,a=iirpeak(f/8000,rng.uniform(3,4) if r else 3.5);s,zi[r]=lfilter(b,a,w[i:i+B],zi=zi[r]);out[i:i+B]+=g[r]*s*3
    return (y*rng.uniform(.1,1)+out)*env(n,rng)
def gresil(rng):
    n=int(16000*rng.uniform(.4,2.5));p=(rng.random(n)<rng.uniform(.002,.03))*rng.exponential(1,n)*rng.choice([-1,1],n)
    b,a=butter(2,[rng.uniform(500,2000)/8000,rng.uniform(3500,7500)/8000],"band");y=lfilter(b,a,p);return y/(y.std()+1e-9)
def clic(rng):
    n=int(16000*rng.uniform(.01,.06));t=np.arange(n)/16000;return np.sin(2*np.pi*rng.uniform(800,5000)*t)*np.exp(-t*rng.uniform(100,600))*4+rng.normal(size=n)*np.exp(-t*400)
def pop(rng):
    n=int(16000*rng.uniform(.04,.25));t=np.arange(n)/16000;y=np.cumsum(rng.normal(size=n));y-=y.mean();return y/y.std()*np.exp(-t*rng.uniform(8,40))*rng.uniform(1,4)
def scene(rng):
    z=np.zeros(16000*7);p=int(16000*rng.uniform(.1,.8))
    while p<16000*5:
        c=rng.random()
        if c<.35:  # bouffee : clic, aspiration avec gresillement, pause, expiration
            L=[clic(rng)*rng.uniform(0,1)];a=souffle(rng,rng.uniform(.6,2.2))*rng.uniform(.2,1);g=gresil(rng)*rng.uniform(0,.6);m=min(len(a),len(g));a[:m]+=g[:m];L+=[a,np.zeros(int(16000*rng.uniform(.1,1)))]
            if rng.random()<.4:L+=[pop(rng)]
            L+=[souffle(rng,rng.uniform(.5,2.8))];y=np.concatenate(L)
        elif c<.8: y=souffle(rng)
        elif c<.88: y=gresil(rng)
        elif c<.94: y=clic(rng)
        else: y=pop(rng)
        y=y[:len(z)-p];z[p:p+len(y)]+=y*10**rng.uniform(-.6,0);p+=len(y)+int(16000*rng.uniform(.02,1.3))
    return z/(np.percentile(abs(z),99.7)+1e-9)*10**rng.uniform(2.7,4.7)   # sature parfois, comme pres du micro
if __name__=="__main__":
    k,n,te=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]);import feat;rng=feat.rng=np.random.default_rng(700+k+1000*te);F=[];C=[];t0=[]
    for i in range(n):
        y=scene(rng)
        if rng.random()<.3: y=aug(y,None).astype(float)
        z=np.concatenate([np.zeros(56000),y,np.zeros(4000)]);f,t=passe(z+piece(len(z),rng));F.append(f);C+=[i]*len(f);t0.append(t.max(initial=0))
    np.save(f"h/S{te}_{k}.npy",np.concatenate(F));np.save(f"h/SC{te}_{k}.npy",C);t0=np.array(t0);print(k,te,n,"scenes ; reveils ancien modele .85/.9/.95 :",[(t0>=s).sum() for s in(.85,.9,.95)],flush=True)
