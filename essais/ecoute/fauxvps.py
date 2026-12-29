# faux VPS : ne répond que si /tmp/tr/marche existe
import http.server,ssl,json,os
class H(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def r(s,c,b): s.send_response(c);s.send_header("Content-Length",str(len(b)));s.end_headers();s.wfile.write(b)
    def do_GET(s): s.r(200 if os.path.exists("/tmp/tr/marche") else 503,b"OK")
    def do_POST(s):
        n=int(s.headers["Content-Length"]);s.rfile.read(n)
        s.r(200,json.dumps({"texte":"" if n<20000 else "du VPS"}).encode()) if os.path.exists("/tmp/tr/marche") else s.r(503,b"")
    def log_message(s,*a):pass
h=http.server.ThreadingHTTPServer(("127.0.0.1",8443),H);c=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);c.load_cert_chain("/tmp/tr/c.pem","/tmp/tr/k.pem");h.socket=c.wrap_socket(h.socket,server_side=True);h.serve_forever()
