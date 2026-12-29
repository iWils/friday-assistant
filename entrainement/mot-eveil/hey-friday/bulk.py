# bulk.py k : empreintes de toutes les langues FLEURS ; un fichier par langue/partie/k ; 50% bruts, 50% modifiés
from feat import *
import feat,os,csv
k=int(sys.argv[1]);J=[]
for lang,root in [("fr_fr","fleurs/fr_fr"),("en_us","fl_en_us/en_us"),("es_419","fl_es_419/es_419"),("it_it","fl_it_it/it_it"),("de_de","fl_de_de/de_de")]:
    for sp in ("test","dev","train"): J.append((lang,sp,"/tmp/w/dl/"+root))
for lang,sp,root in J:
    out=f"/tmp/w/tr/bulk/{lang}_{sp}_{k}.npy"
    if os.path.exists(out): continue
    rng=feat.rng=np.random.default_rng(k)
    bad={r[1] for r in csv.reader(open(f"{root}/{sp}.tsv"),delimiter="\t",quoting=3) if "friday" in " ".join(r).lower()}
    fs=[f for f in sorted(glob.glob(f"{root}/audio/{sp}/*.wav")) if os.path.basename(f) not in bad][k::4]
    O=[];n=0;buf=[]
    def flush():
        global buf
        if buf: O.append(emb(np.concatenate(buf)).astype(np.float16));buf=[]
    for i,f in enumerate(fs):
        x=rd(f);x=np.concatenate([rng.normal(0,3,4000).astype(np.int16),x])
        if i%2: x=aug(x,None)
        n+=len(x);buf.append(x)
        if len(buf)==8: flush()
    flush();np.save(out,np.concatenate(O));print(lang,sp,k,round(n/16000/3600,2),"h",flush=True)
