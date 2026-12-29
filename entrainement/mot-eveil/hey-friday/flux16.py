# Fait passer des sons dans le vrai programme d'ecoute (veille comprise) et garde ce que voit le modele.
import sys;sys.path.insert(0,"/tmp/w/eveil/m16")
import ecoute;from feat import *
class Rec(ecoute.Detecteur):
    def note(self,b):
        n=super().note(b)
        if self.vus>=self.n+9: self.F.append(self.emp.astype(np.float16));self.T.append(n)
        return n
D=Rec()
def piece(n,rng,niv=None):   # bruit de fond irregulier d'une piece
    niv=niv or 10**rng.uniform(1.2,2.3);g=np.repeat(10**(rng.normal(0,rng.uniform(.5,2),n//1280+1)/20),1280)[:n]
    w=rng.normal(size=n);w=lfilter([1],[1,-rng.uniform(0,.9)],w);return w/w.std()*niv*g
def passe(x):
    D.vider();D.F=[];D.T=[];v=ecoute.Veille(D);x=x.clip(-32768,32767).astype(np.int16)
    for i in range(0,len(x)-1279,1280): v.note(x[i:i+1280])
    return np.array(D.F,np.float16).reshape(-1,D.n,96),np.array(D.T)
