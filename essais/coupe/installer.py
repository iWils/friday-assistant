import subprocess,os,sys,time,threading,http.server,glob,numpy as np,json
P="/tmp/w/essai/pi"; T=sys.argv[1]; NIV=float(sys.argv[2]); os.makedirs(T+"/joue",exist_ok=True); open(T+"/voix.json","w").write("0")
S=sorted(glob.glob("/tmp/w/sim/sarah/*")); k=[0]
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(s):
        s.rfile.read(int(s.headers["Content-Length"])); b=open(S[k[0]%16],"rb").read(); k[0]+=1; s.send_response(200); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
    def log_message(*a): pass
sv=http.server.ThreadingHTTPServer(("127.0.0.2",8805),H); threading.Thread(target=sv.serve_forever,daemon=True).start()
V=sorted(glob.glob("/tmp/w/sim/pos/fr_FR-tom*"))+sorted(glob.glob("/tmp/w/sim/pos/fr_FR-miro*")); open(T+"/voix.raw","w").close()
e=dict(os.environ,T=T,HOME=P,EVEIL=P+"/mot-eveil",CHATBOT="/tmp/w/bot",FORCER="1",PATH="/tmp/w/essai/bin:"+os.environ["PATH"])
p=subprocess.Popen(["bash","/tmp/w/coupe/coupe.sh"]+sys.argv[3:],env=e,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
buf=b"";n=0
while c:=p.stdout.read(1):
    buf+=c; sys.stdout.buffer.write(c); sys.stdout.flush()
    if buf.endswith("Dis « Hey Friday »...".encode()):
        x=np.frombuffer(subprocess.run(["/usr/bin/sox",V[(n*7)%len(V)],"-r","16000","-c","1","-t","raw","-e","signed","-b","16","-"],capture_output=True).stdout,np.int16).astype(float); n+=1
        x*=NIV/np.sqrt(np.mean(x[abs(x)>300]**2)); x.astype(np.int16).tofile(T+"/voix.raw"); open(T+"/voix.quand","w").write(str(time.time()+.8))
print("code",p.wait())
