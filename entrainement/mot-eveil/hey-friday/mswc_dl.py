import tarfile,sys,collections,urllib.request,os,hashlib
c=collections.Counter();n=0
r=urllib.request.urlopen("https://storage.googleapis.com/public-datasets-mswc/audio/fr.tar.gz")
t=tarfile.open(fileobj=r,mode="r|gz",bufsize=1<<20)
keep={"ok","okay","friday","vendredi","hey","dis"}
for m in t:
    if not m.isfile(): continue
    w=m.name.split("/")[-2]
    if c[w]>=(3000 if w in keep else 40): continue
    c[w]+=1;n+=1
    d=f"/tmp/w/dl/mswc/fr/{int(hashlib.md5(w.encode()).hexdigest(),16)%64}";os.makedirs(d,exist_ok=True)
    open(f"{d}/{w.replace('/','_')}__{c[w]}.opus","wb").write(t.extractfile(m).read())
    if n%50000==0: print(n,w,flush=True)
print("fini",n,{k:c[k] for k in keep},flush=True)
