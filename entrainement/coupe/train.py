import numpy as np,torch,glob,sys,torch.nn as nn
seed,out,ST=int(sys.argv[1]),sys.argv[2],int(sys.argv[3]); torch.manual_seed(seed);torch.set_num_threads(1);W=16
f0=np.load("me/friday.npz");mu,sd=f0["moy"].astype(np.float32),f0["ect"].astype(np.float32)
X,Y,off=[],[],0
for f in sorted(glob.glob("feat/train_*.npz")):
    a=np.load(f);y=a["y"].copy();y[:W]=-1;q=y[W:250];q[q==-1]=0;X.append((a["emb"].astype(np.float32)-mu)/sd);Y.append(y)
X=torch.from_numpy(np.concatenate(X));Y=np.concatenate(Y);idx=torch.arange(-W+1,1)
P=torch.from_numpy(np.flatnonzero(Y==1));N=torch.from_numpy(np.flatnonzero(Y==0));w=lambda j:X[j[:,None]+idx].reshape(len(j),-1)
net=nn.Sequential(nn.Linear(W*96,64),nn.ReLU(),nn.Dropout(.5),nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
with torch.no_grad(): # part du modèle du mot d'éveil
    c=seed%2; net[0].weight.copy_(torch.tensor(f0["a1"][c]).float());net[0].bias.copy_(torch.tensor(f0["b1"][c]).float());net[3].weight.copy_(torch.tensor(f0["a2"][c]).float());net[3].bias.copy_(torch.tensor(f0["b2"][c]).float());net[5].weight.copy_(torch.tensor(f0["a3"][c]).float());net[5].bias.copy_(torch.tensor(f0["b3"][c]).float())
opt=torch.optim.AdamW(net.parameters(),5e-4,weight_decay=5e-2);sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,ST);bce=nn.BCEWithLogitsLoss()
r=lambda t,k:t[torch.randint(0,len(t),(k,))];hard=N
for st in range(ST):
    if st%500==0 and st:
        net.eval()
        with torch.no_grad(): s=torch.cat([net(w(N[i:i+8192])).squeeze(1) for i in range(0,len(N),8192)])
        hard=N[s.topk(max(1000,len(N)//50)).indices];net.train()
    x=torch.cat([w(r(P,256)),w(r(N,256)),w(r(hard,256))]);x=x+.15*torch.randn_like(x);y=torch.zeros(len(x));y[:256]=.97;y[256:]=.01
    l=bce(net(x).squeeze(1),y);opt.zero_grad();l.backward();opt.step();sch.step()
net.eval();g=lambda t:t.detach().numpy()
np.savez(out,n=W,moy=mu,ect=sd,a1=g(net[0].weight),b1=g(net[0].bias),a2=g(net[3].weight),b2=g(net[3].bias),a3=g(net[5].weight),b3=g(net[5].bias));print(len(P),len(N),float(l))
