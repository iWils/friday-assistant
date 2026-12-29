import numpy as np,torch,glob,sys,torch.nn as nn
seed=int(sys.argv[1]);torch.manual_seed(seed);np.random.seed(seed);torch.set_num_threads(2);W=12
ld=lambda g:np.concatenate([np.load(f) for f in sorted(glob.glob(g))])
P1=ld("P_*.npy").astype(np.float32);vn=ld("PVn_*.npy");P2=ld("PV_[0-9].npy").astype(np.float32)[~np.char.startswith(vn,"fr_FR-upmc")]
N=ld("N_*.npy").astype(np.float32);S=ld("neg_train_*.npy").astype(np.float32);B=ld("B0_*.npy").astype(np.float32);R=ld("S0_*.npy").astype(np.float32);F=ld("FV_*.npy").astype(np.float32)
print([len(a) for a in(P1,P2,N,S,B,R,F)],flush=True)
mu,sd=S.mean(0),S.std(0)+1e-3
P1,P2,N,S,B,R,F=[torch.from_numpy((a-mu)/sd) for a in(P1,P2,N,S,B,R,F)]
net=nn.Sequential(nn.Linear(W*96,64),nn.ReLU(),nn.Dropout(.3),nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
ST=5000;opt=torch.optim.AdamW(net.parameters(),1e-3,weight_decay=2e-2);sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,ST);bce=nn.BCEWithLogitsLoss(reduction="none")
idx=torch.arange(W);T=len(S)-W;sw=lambda j:S[j[:,None]+idx].reshape(len(j),-1);G=[N,B,R,F]
rnd=lambda n,k:torch.randint(0,n,(k,));hard=rnd(T,3000);H=[rnd(len(g),2000) for g in G]
fl=lambda a:a.reshape(len(a),-1)
@torch.no_grad()
def note(f,n):return torch.cat([net(f(i,min(i+8192,n))).squeeze(1) for i in range(0,n,8192)])
for st in range(ST):
    if st and st%500==0:
        net.eval();hard=note(lambda a,b:sw(torch.arange(a,b)),T).topk(3000).indices;H=[note(lambda a,b,g=g:fl(g[a:b]),len(g)).topk(min(2500,len(g)//5)).indices for g in G];net.train()
    x=torch.cat([fl(P1[rnd(len(P1),128)]),fl(P2[rnd(len(P2),192)]),sw(rnd(T,384)),sw(hard[rnd(len(hard),160)])]+[fl(g[rnd(len(g),96)]) for g in G]+[fl(g[h[rnd(len(h),112)]]) for g,h in zip(G,H)])
    x=x+.05*torch.randn_like(x);y=torch.zeros(len(x));y[:320]=.98;w=torch.ones(len(x));w[320:]=1+2*st/ST
    l=(bce(net(x).squeeze(1),y)*w).mean();opt.zero_grad();l.backward();opt.step();sch.step()
net.eval();a,b,c=net[0],net[3],net[5];g=lambda t:t.detach().numpy()
np.savez(f"friday2_{seed}.npz",n=W,moy=mu,ect=sd,a1=g(a.weight),b1=g(a.bias),a2=g(b.weight),b2=g(b.bias),a3=g(c.weight),b3=g(c.bias));print("fini",float(l.detach()))
