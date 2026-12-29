import sys,glob,sherpa_onnx as s,numpy as np,wave
name,sids=sys.argv[1],[int(x) for x in sys.argv[2].split(',')]
d=f"/tmp/w/dl/vits-piper-{name}"
on=[f for f in glob.glob(d+"/*.onnx")][0]
t=s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(vits=s.OfflineTtsVitsModelConfig(model=on,tokens=d+"/tokens.txt",data_dir=d+"/espeak-ng-data"),num_threads=1)))
fr=name.startswith("fr")
POS=(["Hé Fraïdé.","Hé Fraïdé !","Eille Fraïdé.","Hé, Fraïdé.","Hé Fraillde é.","Eille Fraïdeille.","Hé Fraïdé, quelle heure est-il ?","Eille, Fraïdé !"] if fr else ["Hey Friday.","Hey Friday!","Hey, Friday.","Hey Friday, tell me a joke."])
NEG=("J'ai froid, il fait frais dehors et la fraise des bois est mûre. Le frère d'Amélie a freiné devant la friterie. Il a fait des frites hier. C'est effrayant, dit-elle. Vendredi, nous irons au marché avec Frédéric et Freddy. "
"Elle a essayé de m'aider, mais ça ne servait à rien. Tu as rallumé la télé ? Oui, je regardais les informations. Les frais d'envoi sont offerts. On a trouvé un vrai délai raisonnable. Je dois préparer le déploiement du serveur avant midi. "
"La série était géniale, surtout l'épisode avec l'homme de fer. Il faudrait payer la facture. J'ai failli tomber. Un rail des chemins de fer. Le travail d'équipe, c'est vrai, aide beaucoup. Il était effrayé, Didier. Ils ont frayé des passages. Fais des efforts. Vraiment, dis-moi tout. "
"Bonjour, je voudrais réserver une table pour deux personnes samedi soir. Le jazz et le blues, j'adore ça. Où sont passées mes clés ? Regarde sous le canapé.")
def w(fn,a,sr):
    a=np.array(a);n=int(len(a)*16000/sr);a=np.interp(np.arange(n)*sr/16000,np.arange(len(a)),a)
    a=a/(abs(a).max()+1e-6)*.5
    with wave.open("/tmp/w/tr/hfp/"+fn,"wb") as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes((a*32767).astype("<i2").tobytes())
for sid in sids:
  for sp in (0.85,1.0,1.2):
    for i,p in enumerate(POS):
        g=t.generate(p,sid=sid,speed=sp);w(f"pos_{name}_{sid}_{sp}_{i}.wav",g.samples,g.sample_rate)
    if fr:
        g=t.generate(NEG,sid=sid,speed=sp);w(f"neg_{name}_{sid}_{sp}.wav",g.samples,g.sample_rate)
