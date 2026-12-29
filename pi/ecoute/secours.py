"""Kroko, l'écoute de secours : reçoit des WAV sur son entrée, rend une ligne de texte pour chacun.
Se ferme avec le chatbot. Rien n'est écrit sur la carte."""
import io
import json
import struct
import sys
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx

try:  # si la mémoire manque malgré tout, le Pi arrête ce programme avant les autres
    Path("/proc/self/oom_score_adj").write_text("1000")
except OSError:
    pass
ici = Path(__file__).parent / "modele"
kroko = sherpa_onnx.OnlineRecognizer.from_transducer(
    encoder=f"{ici}/encoder.onnx", decoder=f"{ici}/decoder.onnx", joiner=f"{ici}/joiner.onnx",
    tokens=f"{ici}/tokens.txt", num_threads=2)


def comprendre(corps):
    with wave.open(io.BytesIO(corps)) as w:
        octets, hz = w.getsampwidth(), w.getframerate()
        son = np.frombuffer(w.readframes(w.getnframes()), {2: "<i2", 4: "<i4"}[octets]).astype(np.float32) / 2 ** (8 * octets - 1)
    flux = kroko.create_stream()
    flux.accept_waveform(hz, son)
    flux.accept_waveform(hz, np.zeros(hz, np.float32))  # sans ce silence, il avale la fin
    flux.input_finished()
    while kroko.is_ready(flux):
        kroko.decode_stream(flux)
    return kroko.get_result(flux).strip()


print("pret", flush=True)
while len(tete := sys.stdin.buffer.read(4)) == 4:
    corps = sys.stdin.buffer.read(struct.unpack("<I", tete)[0])
    try:
        texte = comprendre(corps)
    except Exception as e:
        print(f"{type(e).__name__} : {e}", file=sys.stderr, flush=True)
        texte = ""
    print(json.dumps({"texte": texte}), flush=True)
