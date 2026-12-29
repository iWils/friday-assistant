import numpy as np,soundfile as sf,subprocess,base64
C=np.load("/home/user/v/cmds.npy",allow_pickle=True)
Q=[(0,"Quel temps fera-t-il demain à Lyon ?"),(5,"Allume la lampe de la chambre."),(2,"Mets un minuteur de dix minutes."),(0,"Raconte-moi une blague.")]
L=[]
for v0,q in Q:
    x=[x for v,p,x in C if v==v0 and p==q][0]; sf.write("a.wav",np.concatenate([np.zeros(6400),x]).astype(np.float32),16000)
    subprocess.run("ffmpeg -y -loglevel error -i a.wav -b:a 32k a.mp3",shell=True,check=True)
    L.append(q+"|"+base64.b64encode(open("a.mp3","rb").read()).decode())
open("clips.txt","w").write("\n".join(L)+"\n")
