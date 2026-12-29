import numpy as np,torch,glob,sys,torch.nn as nn
torch.manual_seed(0);np.random.seed(0);W=12
P=np.concatenate([np.load(f) for f in glob.glob("P_*.npy")]).astype(np.float32)
Pen=len(np.concatenate([np.load(f) for f in glob.glob("P_pos_en*.npy")]))
N=np.concatenate([np.load(f) for f in glob.glob("N_*.npy")]).astype(np.float32)
S=np.concatenate([np.load(f) for f in sorted(glob.glob("neg_train_*.npy"))]).astype(np.float32)
print(P.shape,"dont anglais",Pen,N.shape,S.shape,flush=True)
mu,sd=S.mean(0),S.std(0)+1e-3
P,N,S=[torch.tensor((a-mu)/sd) for a in(P,N,S)]
net=nn.Sequential(nn.Linear(W*96,64),nn.ReLU(),nn.Dropout(.3),nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
opt=torch.optim.AdamW(net.parameters(),1e-3,weight_decay=2e-2);bce=nn.BCEWithLogitsLoss(reduction="none")
idx=torch.arange(W);T=len(S)-W;hard=torch.randint(0,T,(4000,));ST=4000
sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,ST)
def win(j): return S[j[:,None]+idx].reshape(len(j),-1)
hn=torch.randint(0,len(N),(2000,))
for st in range(ST):
    if st%500==0 and st:      # negatifs difficiles
        net.eval()
        with torch.no_grad():
            sc=torch.cat([net(win(torch.arange(i,min(i+8192,T)))).squeeze(1) for i in range(0,T,8192)]);hard=sc.topk(3000).indices
            sn=torch.cat([net(N[i:i+8192].reshape(-1,W*96)).squeeze(1) for i in range(0,len(N),8192)]);hn=sn.topk(min(3000,len(N)//5)).indices
        net.train()
    p=P[torch.randint(0,len(P),(256,))].reshape(256,-1)
    x=torch.cat([p,win(torch.randint(0,T,(512,))),win(hard[torch.randint(0,len(hard),(192,))]),N[torch.randint(0,len(N),(192,))].reshape(192,-1),N[hn[torch.randint(0,len(hn),(128,))]].reshape(128,-1)])
    x=x+.05*torch.randn_like(x);y=torch.zeros(len(x));y[:256]=.98
    w=torch.ones(len(x));w[256:]=1+2*st/ST
    l=(bce(net(x).squeeze(1),y)*w).mean();opt.zero_grad();l.backward();opt.step();sch.step()
    if st%1000==999: print(st+1,float(l),flush=True)
net.eval();a,b,c=net[0],net[3],net[5];g=lambda t:t.detach().numpy()
np.savez("friday.npz",n=W,moy=mu,ect=sd,a1=g(a.weight),b1=g(a.bias),a2=g(b.weight),b2=g(b.bias),a3=g(c.weight),b3=g(c.bias))
