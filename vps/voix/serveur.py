"""Voix de Friday : POST /voix {"text": "..."} renvoie un MP3. Le jeton est obligatoire partout.
Aucun texte n'est écrit dans le journal, aucun son n'est gardé."""
import hmac
import io
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import sherpa_onnx as s
import soundfile as sf

from texte import lisible

JETON = os.environ["FRIDAY_JETON"].encode()
VOIX = ["Sarah", "Lily", "Jessica", "Olivia", "Emily", "Alex", "James", "Robert", "Sam", "Daniel"].index(os.environ.get("VOIX", "Sarah"))
ETAPES = int(os.environ.get("ETAPES", "8"))
VITESSE = float(os.environ.get("VITESSE", "1.05"))
MODELE = os.environ.get("MODELE", "/modele")
LIMITE = 3000  # caractères par demande
if len(JETON) < 20:
    sys.exit("FRIDAY_JETON manque ou est trop court.")

m = MODELE
tts = s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(num_threads=2, supertonic=s.OfflineTtsSupertonicModelConfig(
    duration_predictor=f"{m}/duration_predictor.int8.onnx", text_encoder=f"{m}/text_encoder.int8.onnx",
    vector_estimator=f"{m}/vector_estimator.int8.onnx", vocoder=f"{m}/vocoder.int8.onnx",
    tts_json=f"{m}/tts.json", unicode_indexer=f"{m}/unicode_indexer.bin", voice_style=f"{m}/voice.bin"))))
une_a_la_fois = threading.Lock()


def dire(texte):
    texte = lisible(texte)
    if not any(c.isalnum() for c in texte):
        return b""
    g = s.GenerationConfig()
    g.sid, g.num_steps, g.speed, g.extra = VOIX, ETAPES, VITESSE, {"lang": "fr"}
    with une_a_la_fois:
        a = tts.generate(texte, g)
    if not len(a.samples):
        return b""
    mp3 = io.BytesIO()
    sf.write(mp3, a.samples, a.sample_rate, format="MP3")
    return mp3.getvalue()


class Requete(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 120
    server_version, sys_version = "friday", ""

    def repondre(self, code, corps=b"", genre="text/plain; charset=utf-8", fermer=False):
        self.send_response(code)
        self.send_header("X-Friday", "voix")
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(corps)))
        if fermer:  # le corps de la demande n'a pas été lu
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(corps)

    def permis(self):
        recu = (self.headers.get("Authorization") or "").encode("latin-1", "replace")
        if hmac.compare_digest(recu, b"Bearer " + JETON):
            return True
        self.repondre(401, b"Jeton absent ou faux.\n", fermer=True)
        return False

    def do_GET(self):
        if self.permis():
            self.repondre(200, b"OK\n") if self.path == "/voix" else self.repondre(404)

    def do_POST(self):
        if not self.permis():
            return
        try:
            taille = int(self.headers.get("Content-Length", ""))
        except ValueError:
            taille = -1
        if self.path != "/voix" or not 0 < taille <= 20000:
            return self.repondre(404 if self.path != "/voix" else 413, fermer=True)
        try:
            texte = str(json.loads(self.rfile.read(taille))["text"]).strip()
        except (ValueError, KeyError, TypeError):
            return self.repondre(400, "Demande illisible.\n".encode())
        if len(texte) > LIMITE:
            return self.repondre(413, "Texte trop long.\n".encode())
        debut = time.monotonic()
        try:
            mp3 = dire(texte)
        except Exception as e:
            print(f"échec : {type(e).__name__}", flush=True)
            return self.repondre(500, "La voix a échoué.\n".encode())
        print(f"{len(texte)} caractères en {time.monotonic() - debut:.1f} s", flush=True)
        self.repondre(200 if mp3 else 204, mp3, "audio/mpeg")

    def log_message(self, *_):
        pass


signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
dire("Bonjour.")  # la première phrase est plus lente : autant la faire maintenant
print("Voix prête.", flush=True)
ThreadingHTTPServer(("0.0.0.0", 8080), Requete).serve_forever()
