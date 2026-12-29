import sys,json,random,unicodedata,numpy as np,torch,pickle
sys.path.insert(0,"/tmp/w/dl/psg"); import logging
if not hasattr(torch.jit,"script"): torch.jit.script=lambda f:f
import piper_sample_generator.__main__ as g
logging.disable(logging.DEBUG)
import inspect;exec(inspect.getsource(g.generate_audio).replace('* x_mask * length_scale','* x_mask * length_scale;w=torch.clamp(w,max=12*length_scale)'),g.__dict__)
kind,lang,seed,n=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
random.seed(seed);torch.manual_seed(seed);torch.set_num_threads(1);torch.set_flush_denormal(True)
P={"fr":("/tmp/w/dl/fr_mls.pt","fr_FR-mls-medium"),"en":("/tmp/w/dl/en_libri.pt","en_US-libritts_r-medium")}[lang]
m=torch.load(P[0],weights_only=False);m.eval();c=json.load(open(f"/tmp/w/dl/psg/models/{P[1]}.pt.json"));idm=c["phoneme_id_map"];ns=c["num_speakers"]
ns=min(ns,850) if lang=="en" else ns
if lang=="fr":
    W=["fʁajdˈe"]*4+["fʁajdˈɛ"]*3+["fʁaidˈe"]*2+["fʁˈajde","fʁˈajdɛ","fʁajdˈɛj","fɹajdˈe","fɹajdˈɛ","fʁaˈidɛ","fʁɑjdˈe"]
    PRE=(["ˈɛj ","ˈɛj ","ˈej ","ˈe ","ˈe ","ˈɛ ","ɛj ","e ","ˈɛj, ","ˈe, ","hˈɛj ","hˈej ","hˈe "] if kind=="pos" else [""])
    SUF=["","","",""," kɛl œʁ ɛ til"," kɛl tɑ̃ fɛ til dəmˈɛ̃"," ʁakˈɔ̃t mwa yn blˈaɡ"," ty mɑ̃tˈɑ̃"," mɛ də la myzˈik"," ɛskə ty pø mɛdˈe"," ki ɛ lə pʁezidˈɑ̃"," sa vˈa"," ɛ sə kil va pløvwˈaʁ"]
    NEG=("Hey.|Hey, ça va ?|Hey, salut.|Hey, viens.|Hey, regarde.|Hey, frérot.|Hey, Freddy.|Hey, Fred.|Hey, vendredi.|Hey Google.|Hey Siri.|Hey Jarvis.|Hey, travaille.|Hey, trois.|Hey, froid.|Hey, fais-le.|Hey, demain.|Hey, bravo.|Hey, dis.|Hey, frites.|Hey, Frida.|Hey, fraise.|Eh, frère.|Et fraîche.|Et frais.|Et froid, hein.|Et vrai, dis.|Et vraiment.|Et freiné.|Et Frédéric.|Et trailer.|Et trail.|Et train.|Des frais.|Les frais de dossier.|Les frites.|Des friandises.|Effrayé.|Effrayant.|Je vais travailler.|Merveille.|Réveil.|Soleil.|Pareil.|Bouteille.|C'est vrai, dis.|C'est froid.|C'est fragile.|Elle est fraîche.|Les Frères.|Friday.|Friday.|Friday.|Friday.|Friday.|Bonjour Friday.|Salut Friday.|Avec Friday.|Black Friday.|Black Friday.|Black Friday.|Pour Friday.|Oh Friday.|Non Friday.|Alors Friday.|Demande à Friday.|OK Friday.|Dis Friday.|Hey.|Hey, ça va ?|Hey, salut.|Hey, viens.|Hey, regarde.|Hey, frérot.|Hey, Freddy.|Hey, Fred.|Hey, vendredi.|Hey Google.|Hey Siri.|Hey Jarvis.|Hey, travaille.|Hey, trois.|Hey, froid.|Hey, fais-le.|Hey, demain.|Hey, bravo.|Hey, dis.|Hey, frites.|Hey, Frida.|Hey, fraise.|Eh, frère.|Et fraîche.|Et frais.|Et froid, hein.|Et vrai, dis.|Et vraiment.|Et freiné.|Et Frédéric.|Et trailer.|Et trail.|Et train.|Des frais.|Les frais de dossier.|Les frites.|Des friandises.|Effrayé.|Effrayant.|Je vais travailler.|Merveille.|Réveil.|Soleil.|Pareil.|Bouteille.|C'est vrai, dis.|C'est froid.|C'est fragile.|Elle est fraîche.|Les Frères.|Friday.|Friday.|Friday.|Friday.|Friday.|Bonjour Friday.|Salut Friday.|Avec Friday.|Black Friday.|Black Friday.|Black Friday.|Pour Friday.|Oh Friday.|Non Friday.|Alors Friday.|Demande à Friday.|OK Friday.|Dis Friday.|Il fait froid.|Les frais d'envoi.|La fraise des bois.|Frédéric arrive.|Freddy est là.|Vendredi, on verra.|J'ai travaillé dur.|Il a freiné.|C'est effrayant.|Les rails des trains.|Du travail d'équipe.|Aide-moi.|Ça m'aide.|Une friandise.|Frotte des mains.|Fragile, dis-tu.|Je vais t'aider.|Il l'a frappé.|Faille de sécurité.|Paille de fer.|Ail des ours.|Des frites.|La friterie.|Le frère d'Hélène.|Frayer un chemin.|Il est effrayé.|Faïence décorée.|Naïf, dis-moi.|Maïs doux.|Caraïbe.|Le portail d'entrée.|Un détail décisif.|Bataille décisive.|Médaille d'or.|Ferraille des usines.|Braille déjà.|Mitraille déjà.|Vrai délai.|Vraie idée.|Froide et grise.|Trois dés.|Droit devant.|Frida Kahlo.|Freud est mort.|Fred est parti.|Fais-le, dis.|Il fallait décider.|Faites des essais.|Frère Didier.|Fraude évidente.|Haïti.|Aïda.|Laïcité.|Des frais divers.|Frites et poulet.|Trop froid dehors.|Prends des risques.|Crayon de couleur.|Rayon des frais.|Payer d'avance.|Franck est d'accord.|Ça s'effrite.|Pour y aider.|On va y aller.|Taille d'été.|Fermer le portail.|Lundi, mardi, mercredi, jeudi, samedi, dimanche.|Hé, regarde !|Dis, écoute.|OK, d'accord.|Bonjour Claude.|Salut Alexa.|Dis Siri.|Ok Google.").split("|")
else:
    W=["fɹˈaɪdeɪ"]*3+["fɹˈaɪdi","fɹaɪdˈeɪ"];PRE=["hˈeɪ ","hˈeɪ ","heɪ ","hˈeɪ, "];SUF=["","",""," wˌʌt tˈaɪm ɪz ɪt"," tˈɛl mˌiː ɐ dʒˈoʊk"," wˌʌts ðə wˈɛðɚ lˈaɪk"]
    NEG="Hey.|Hey, right.|Hey, fine.|Hey, try it.|Hey, five days.|Hey, fly away.|Hey, Freddy.|Hey, Monday.|Hey, today.|Hey, Google.|Hey, bye.|Hey, friend.|Hey, great.|Black Friday.|On Friday.|Friday.|Friday.|Good Friday.|Last Friday.|By Friday.|OK Friday.|A fried egg.|They fried it.|Hey, Frida.|Hey, frightening.|Fry it.|Frieda came.|Try day by day.|Right away.|Five days ago.|Fried eggs.|Freight train.|Bright day.|Dry day.|Front door.|Monday.|Tuesday.|Sunday.|Thursday.|Saturday.|Birthday.|Holiday.|Fly away.|Flight delay.|I'd say.|Frightening.|Friendly.|Hey Siri.|Okay Google.|Alexa.|Hey Jarvis.|Right, they said.|For a day.|Afraid.|Freddy.|Try to stay.".split("|")
def ids(ph):
    o=list(idm["^"])+list(idm["_"])
    for p in ph:
        q=idm.get(p)
        if q is not None:o+=list(q)+list(idm["_"])
    return o

CAR=['Bonjour à tous, ','Bon, écoute-moi, ','Il est tard, ','On commence, ','Dis-moi, mon ami, '] if lang=='fr' else ['Good morning, ','Listen to me, ']
FIN=[', quelle heure est-il ?',', quel temps fait-il ?',', raconte une blague.',', tu peux aider ?',', mets la musique.'] if lang=='fr' else [', what time is it?',', tell me a joke.']
esp="fr" if lang=="fr" else "en-us"
def ph(t):
    if lang=="fr" and "Friday" in t:
        a,b=t.split("Friday",1);return (ph(a)+[" "] if a.strip() else [])+list(unicodedata.normalize("NFD",random.choice(W)))+(ph(b) if b.strip(" .") else [])
    return [p for z in g._PHONEMIZER.phonemize(esp,t) for p in z]
CARP=[ph(c) for c in CAR];FINP=[[","," "]+ph(c[2:]) for c in FIN]
raw=lambda ps:ids(ps)[len(idm["^"])+len(idm["_"]):]
out=[];B=8
while len(out)<n:
    for _ in range(1):
        a=ids(random.choice(CARP)+[" "])
        w=raw(unicodedata.normalize("NFD",random.choice([p for p in PRE])+random.choice(W))) if kind=="pos" else raw([p for p in ph(random.choice(NEG)) if p not in "!?."])
        b=raw(random.choice(FINP));L=[a+w+b+list(idm["$"])]*B;A=[len(a)]*B;E=[len(a)+len(w)]*B
    mx=max(map(len,L));PL=[l+[1]*(mx-len(l)) for l in L]
    sc=random.choice([.8,.9,1,1.1,1.2])
    lo,hi=((0,105) if seed<100 else (105,ns)) if lang=="fr" else ((0,750) if seed<100 else (750,ns))
    s1=torch.randint(lo,hi,(B,));s2=s1 if lang=="fr" else torch.randint(0,ns,(B,))
    with torch.no_grad(): au,ps=g.generate_audio(m,s1,s2,PL,0 if lang=="fr" else .3,random.choice([.25,.333]),random.choice([.05,.15,.25]),sc,None)
    au=au[:,0].numpy();ps=ps.reshape(B,-1).numpy()
    for i in range(B):
        c=np.concatenate([[0],np.cumsum(ps[i])]).astype(int);st,en,tot=c[A[i]],c[E[i]],c[len(L[i])]
        if tot/22050>.1*sc*len(L[i])/2: rej=globals().get('rej',0)+1; continue
        lo=max(0,st-700) if random.random()<.75 else 0           # le plus souvent, sans la phrase d'avant
        hi=tot if random.random()<.5 else min(tot,en+900)
        x=au[i,lo:hi];r=16000/22050;x=np.interp(np.arange(int(len(x)*r))/r,np.arange(len(x)),x);x=x/(abs(x).max()+1e-6)
        out.append(((x*30000).astype(np.int16),int((en-lo)*r)))
pickle.dump(out[:n],open(f"hf/{kind}_{lang}_{seed}.pkl","wb"));print(kind,lang,seed,len(out),"rejets",globals().get("rej",0),"durée moy",np.mean([len(o[0]) for o in out])/16000,flush=True)
