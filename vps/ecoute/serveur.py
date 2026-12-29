"""Écoute de Friday : POST /ecoute reçoit un son WAV et renvoie {"texte": "..."}. Le jeton est obligatoire partout.
Aucun son n'est gardé, aucun texte n'est écrit dans le journal."""
import hmac
import io
import json
import os
import signal
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import sherpa_onnx as s

JETON = os.environ["FRIDAY_JETON"].encode()
MODELE = os.environ.get("MODELE", "/modele")
DUREE = 60  # secondes par demande
OCTETS = DUREE * 64000 + 4096
if len(JETON) < 20:
    sys.exit("FRIDAY_JETON manque ou est trop court.")

parakeet = s.OfflineRecognizer.from_transducer(
    encoder=f"{MODELE}/encoder.int8.onnx", decoder=f"{MODELE}/decoder.int8.onnx", joiner=f"{MODELE}/joiner.int8.onnx",
    tokens=f"{MODELE}/tokens.txt", num_threads=3, model_type="nemo_transducer")
une_a_la_fois = threading.Lock()


def lire(corps):
    with wave.open(io.BytesIO(corps)) as w:
        hz = w.getframerate()
        octets = w.getsampwidth()
        if not 8000 <= hz <= 48000 or w.getnchannels() != 1 or octets not in (2, 4):  # 16 ou 32 bits, selon le micro
            raise ValueError("format")
        brut = np.frombuffer(w.readframes(w.getnframes()), {2: "<i2", 4: "<i4"}[octets])
        return brut.astype(np.float32) / 2 ** (8 * octets - 1), hz


def comprendre(son, hz=16000):
    flux = parakeet.create_stream()
    flux.accept_waveform(hz, son)
    parakeet.decode_stream(flux)
    return flux.result.text.strip()


def morceaux(son, hz):
    """Un long son demande beaucoup de mémoire : on le coupe au moment le plus calme, entre 9 et 15 s."""
    while len(son) > 16 * hz:
        pas = hz // 5
        bouts = son[9 * hz:15 * hz]
        bouts = bouts[:len(bouts) // pas * pas].reshape(-1, pas)
        ici = 9 * hz + int((bouts ** 2).mean(1).argmin()) * pas + pas // 2
        yield son[:ici]
        son = son[ici:]
    yield son


def ecouter(son, hz=16000):
    with une_a_la_fois:
        texte = " ".join(t for m in morceaux(son, hz) if (t := comprendre(m, hz)))
        # Un mot seul (« oui », « stop ») se perd parfois dans le silence qui l'entoure : on resserre.
        if not texte and 0.8 * hz < len(son) < 3 * hz:
            texte = comprendre(son[hz // 5:-hz * 3 // 10], hz)
    return texte


class Requete(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    server_version, sys_version = "friday", ""

    def repondre(self, code, corps=b"", genre="text/plain; charset=utf-8", fermer=False):
        self.send_response(code)
        self.send_header("X-Friday", "ecoute")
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
            self.repondre(200, b"OK\n") if self.path == "/ecoute" else self.repondre(404)

    def do_POST(self):
        if not self.permis():
            return
        try:
            taille = int(self.headers.get("Content-Length", ""))
        except ValueError:
            taille = -1
        if self.path != "/ecoute" or not 0 < taille <= OCTETS:
            return self.repondre(404 if self.path != "/ecoute" else 413, fermer=True)
        corps = self.rfile.read(taille)
        try:
            son, hz = lire(corps)
            if len(son) > DUREE * hz:
                raise ValueError("trop long")
        except (ValueError, EOFError, wave.Error):
            return self.repondre(400, "Il faut un WAV mono, 16 ou 32 bits.\n".encode())
        debut = time.monotonic()
        try:
            texte = ecouter(son, hz) if len(son) >= hz / 10 else ""
        except Exception as e:
            print(f"échec : {type(e).__name__}", flush=True)
            return self.repondre(500, "L'écoute a échoué.\n".encode())
        print(f"{len(son) / hz:.1f} s de son en {time.monotonic() - debut:.2f} s", flush=True)
        self.repondre(200, json.dumps({"texte": texte}, ensure_ascii=False).encode(), "application/json")

    def log_message(self, *_):
        pass


signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
comprendre(np.zeros(32000, np.float32))  # la première fois est plus lente : autant la faire maintenant
print("Écoute prête.", flush=True)
ThreadingHTTPServer(("0.0.0.0", 8080), Requete).serve_forever()
