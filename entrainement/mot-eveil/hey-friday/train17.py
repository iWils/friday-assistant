import numpy as np,torch,glob,sys,torch.nn as nn,re
seed=int(sys.argv[1]);out=sys.argv[2];ST=int(sys.argv[3]);WN=float(sys.argv[4]) if len(sys.argv)>4 else 3
torch.manual_seed(seed);np.random.seed(seed);torch.set_num_threads(2 if len(sys.argv)<6 else int(sys.argv[5]));W=16
ld=lambda g:np.concatenate([np.load(f) for f in sorted(sum([glob.glob(x) for x in g.split()],[]))])
nm=np.concatenate([np.load(f"h/Pn0_{k}.npz")["v"] for k in range(4)]);P=ld("h/P0_*.npy");A=P[nm=="synth"];Bp=P[nm!="synth"]
G=[ld(g) for g in ("h/N0_*.npy","h/B0_*.npy","h/S0_*.npy","v/N0_*.npy")]
R=np.concatenate([np.load(f) for f in sorted(glob.glob("v/train_*.npy"))])
# parole réelle, en flux continu : toutes les langues d'entraînement + mots isolés de vrais micros
S=ld("bulk/fr_fr_train_*.npy bulk/en_us_train_*.npy bulk/es_419_train_*.npy bulk/de_de_train_*.npy bulk/mswc_train_*.npy")
print([len(a) for a in(A,Bp,S,R,*G)],flush=True)
mu=S[::50].astype(np.float32).mean(0);sd=S[::50].astype(np.float32).std(0)+1e-3;MU,SD=map(torch.from_numpy,(mu,sd))
t=lambda a:(torch.from_numpy(a).float()-MU)/SD
A,Bp,S=t(A),t(Bp),t(S);G=[t(g) for g in G];nz=lambda x:x.reshape(len(x),-1);R=torch.from_numpy(R);rz=lambda j:((R[j].float()-MU)/SD).reshape(len(j),-1)
net=nn.Sequential(nn.Linear(W*96,64),nn.ReLU(),nn.Dropout(.3),nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
opt=torch.optim.AdamW(net.parameters(),1.5e-3,weight_decay=2e-2);sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,ST);bce=nn.BCEWithLogitsLoss(reduction="none")
idx=torch.arange(W);T=len(S)-W;sw=lambda j:nz(S[j[:,None]+idx]);rnd=lambda n,k:torch.randint(0,n,(k,))
@torch.no_grad()
def note(f,n,b=16384):return torch.cat([net(f(torch.arange(i,min(i+b,n)))).squeeze(1) for i in range(0,n,b)])
@torch.no_grad()
def flux():   # la 1re couche vue comme une convolution : tout le flux de parole d'un coup
    out=[]
    for i in range(0,T,100000):
        x=S[i:min(i+100000+W-1,T+W-1)].T[None];h=nn.functional.conv1d(x,net[0].weight.reshape(64,W,96).transpose(1,2),net[0].bias)[0].T;out.append(net[1:](h).squeeze(1))
    return torch.cat(out)[:T]
hard=rnd(T,20000);hr=rnd(len(R),20000);H=[rnd(len(g),2000) for g in G]
for st in range(ST):
    if st and st%(ST//8)==0:
        net.eval();s=flux();sr=note(rz,len(R));hr=sr.topk(20000).indices;hard=s.topk(20000).indices;H=[note(lambda j,g=g:nz(g[j]),len(g)).topk(min(3000,len(g)//5)).indices for g in G]
        print(st,"parole >0.9 :",int((s>2.2).sum()),"reprises",int((sr>2.2).sum()),"autres",[int((net(nz(g[h]))>2.2).sum()) for g,h in zip(G,H)],flush=True);net.train()
    x=torch.cat([nz(A[rnd(len(A),192)]),nz(Bp[rnd(len(Bp),128)]),sw(rnd(T,192)),sw(hard[rnd(len(hard),192)]),rz(rnd(len(R),192)),rz(hr[rnd(len(hr),320)])]+[nz(g[rnd(len(g),64)]) for g in G]+[nz(g[h[rnd(len(h),96)]]) for g,h in zip(G,H)])
    x=x+.05*torch.randn_like(x);y=torch.zeros(len(x));y[:320]=.98;w=torch.ones(len(x));w[320:]=1+(WN-1)*st/ST
    l=(bce(net(x).squeeze(1),y)*w).mean();opt.zero_grad();l.backward();opt.step();sch.step()
net.eval();a,b,c=net[0],net[3],net[5];g=lambda t:t.detach().numpy()
np.savez(out,n=W,moy=mu,ect=sd,a1=g(a.weight),b1=g(a.bias),a2=g(b.weight),b2=g(b.bias),a3=g(c.weight),b3=g(c.bias));print("fini",float(l.detach()))
