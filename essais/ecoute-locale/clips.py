import soundfile as sf,base64,json,os,re
L=[l.split("\t") for l in open("fl/fr_fr/dev.tsv")]
L=[l for l in L if os.path.exists("fl/fr_fr/audio/dev/"+l[1]) and int(l[5])<16000*7 and not re.search(r"\d",l[2])]
L.sort(key=lambda l:l[1]); vus=set(); o=[]
for l in sorted(L,key=lambda l:int(l[5])):
    if l[0] in vus: continue
    vus.add(l[0]); x,_=sf.read("fl/fr_fr/audio/dev/"+l[1]); sf.write("clips/c.mp3",x,16000,format="MP3",bitrate_mode="CONSTANT",compression_level=.75)
    o.append([l[2],base64.b64encode(open("clips/c.mp3","rb").read()).decode()])
    if len(o)==12: break
json.dump(o,open("clips/clips.json","w"),ensure_ascii=False); print(len(json.dumps(o)),[a for a,_ in o])
