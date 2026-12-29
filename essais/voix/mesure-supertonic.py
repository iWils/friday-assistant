import sys,time,resource,sherpa_onnx as s, soundfile as sf
d,th,steps,sid=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4])
t=time.time()
m=s.OfflineTtsSupertonicModelConfig(duration_predictor=d+"/duration_predictor.int8.onnx",text_encoder=d+"/text_encoder.int8.onnx",vector_estimator=d+"/vector_estimator.int8.onnx",vocoder=d+"/vocoder.int8.onnx",tts_json=d+"/tts.json",unicode_indexer=d+"/unicode_indexer.bin",voice_style=d+"/voice.bin")
tts=s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(supertonic=m,num_threads=th)))
print(f"threads={th} steps={steps} chargement {time.time()-t:.1f}s",end=" ")
P=["Bonjour, il est quinze heures douze.","Il fait huit degrés dans le Rhône, et la pluie arrive vers dix-huit heures.","J'ai vérifié tes serveurs : Traefik, Grafana et Home Assistant répondent tous, sauf un conteneur qui a redémarré deux fois cette nuit."]
import numpy as np;tot=[]
for i,p in enumerate(P):
    g=s.GenerationConfig();g.sid=sid;g.num_steps=steps;g.speed=1.05;g.extra={"lang":"fr"}
    t=time.time();a=tts.generate(p,g);e=time.time()-t;L=len(a.samples)/a.sample_rate
    print(f"| {L:.1f}s de son en {e:.2f}s",end=" ");tot+=list(a.samples)+[0]*int(.25*a.sample_rate)
print("| RAM max",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,"Mo")
if len(sys.argv)>5: sf.write(sys.argv[5],np.array(tot,dtype="float32"),a.sample_rate)
