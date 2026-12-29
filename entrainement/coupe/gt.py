# corpus : python gt.py quoi part/parts
import sys,glob,sherpa_onnx as s,ecr,unicodedata,numpy as np,subprocess,os,random
quoi=sys.argv[1];part,parts=map(int,sys.argv[2].split("/")); random.seed(quoi+str(part))
def piper(v):
    d=f"dl/vits-piper-{v}"; return s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(num_threads=1,vits=s.OfflineTtsVitsModelConfig(model=glob.glob(d+"/*.onnx")[0],tokens=d+"/tokens.txt",noise_scale=.8,noise_scale_w=.9))))
def ipa(t,l="fr"): 
    o=subprocess.run(["espeak-ng","--ipa","-q","-v",l,t],capture_output=True,text=True).stdout.replace("\n",", "); import re; return re.sub(r"\([a-z-]+\)","",o).strip(" ,")+"."
def dis(t,x,sid,sp,phon=True):
    g=s.GenerationConfig(); g.sid,g.speed=sid,sp
    if phon: g.phoneme_codepoints=[[ord(z) for z in unicodedata.normalize("NFD",x)]]
    return t.generate(x,g)
def sup():
    m="dl/sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
    return s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(num_threads=1,supertonic=s.OfflineTtsSupertonicModelConfig(duration_predictor=f"{m}/duration_predictor.int8.onnx",text_encoder=f"{m}/text_encoder.int8.onnx",vector_estimator=f"{m}/vector_estimator.int8.onnx",vocoder=f"{m}/vocoder.int8.onnx",tts_json=f"{m}/tts.json",unicode_indexer=f"{m}/unicode_indexer.bin",voice_style=f"{m}/voice.bin"))))
def garder(d,nom,a):
    x=np.asarray(a.samples,np.float32).ravel()
    if len(x)>2000: ecr.write(f"{d}/{nom}.wav",x,a.sample_rate)
FR=["ˈɛj fʁajdˈe.","ˈe fʁajdˈɛ.","ˈɛj, fʁaidˈe.","hˈɛj fʁˈajde.","ˈej fʁajdˈɛj.","ˈɛ fɹajdˈe!"]
N=open("neg.txt").read().strip().split("\n")
FV=["fr_FR-tom-medium","fr_FR-siwis-medium","fr_FR-gilles-low","fr_FR-miro-high"]
if quoi=="posfr":
    for vi,v in enumerate(FV+["fr_FR-upmc-medium"]):
        if vi%parts!=part: continue
        t=piper(v)
        for sid in ([0,1] if "upmc" in v else [0]):
            for i in range(36): garder("pos",f"{v}_{sid}_{i}",dis(t,FR[i%6],sid,random.uniform(.8,1.3)))
if quoi=="posen":
    t=piper("en_US-libritts_r-medium")
    for sid in range(part,900,parts*2): 
        for i in range(2): garder("pos",f"en_{sid}_{i}",dis(t,["hˈeɪ fɹˈaɪdeɪ.","hˈeɪ, fɹaɪdˈeɪ!"][i],sid,random.uniform(.85,1.25)))
if quoi=="possup":
    t=sup()
    for sid in range(10):
        if sid%parts!=part: continue
        for i in range(24):
            g=s.GenerationConfig(); g.sid,g.num_steps,g.speed,g.extra=sid,5,random.uniform(.85,1.3),{"lang":"fr" if i%3 else "en"}
            garder("pos",f"sup_{sid}_{i}",t.generate(["Hey Friday.","Hé Fraïdé !","Hey, Fraïdè."][i%3],g))
if quoi=="neg":
    vs=FV+["fr_FR-upmc-medium"]; 
    for vi,v in enumerate(vs):
        if vi%parts!=part: continue
        t=piper(v)
        for i,p in enumerate(N): garder("neg",f"{v}_{i}",dis(t,ipa(p),i%2 if "upmc" in v else 0,random.uniform(.85,1.2)))
if quoi=="par": # voix de l'assistante, autres phrases
    t=sup(); P=open(sys.argv[3] if len(sys.argv)>3 else "par.txt").read().strip().split("\n")
    for i,p in enumerate(P):
        if i%parts!=part: continue
        g=s.GenerationConfig(); g.sid,g.num_steps,g.speed,g.extra=0,6,1.05,{"lang":"fr"}; garder("par",f"{(sys.argv[3] if len(sys.argv)>3 else str())[:4]}{i:02d}",t.generate(p,g))
