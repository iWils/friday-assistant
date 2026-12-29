import json, os, subprocess, sys, tarfile, time, urllib.request
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
MODELES = {
    "Parakeet v3": "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
    "Whisper small": "sherpa-onnx-whisper-small",
    "Whisper turbo": "sherpa-onnx-whisper-turbo",
}
VOIX = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
CLIPS = json.loads(r'''@@CLIPS@@''')
dire = lambda *a: print(*a, flush=True)


def mots(s):
    import re, unicodedata
    return re.findall(r"[a-z0-9]+", unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode())


def ecart(a, b):
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        q = [i]
        for j, y in enumerate(b, 1):
            q.append(min(p[j] + 1, q[-1] + 1, p[j - 1] + (x != y)))
        p = q
    return p[-1]


def mesurer(nom):
    import base64, io, numpy as np, sherpa_onnx as so, soundfile as sf
    d, n = MODELES[nom], os.cpu_count()
    if nom.startswith("Whisper"):
        k = d.rsplit("-", 1)[1]
        r = so.OfflineRecognizer.from_whisper(encoder=f"{d}/{k}-encoder.int8.onnx", decoder=f"{d}/{k}-decoder.int8.onnx", tokens=f"{d}/{k}-tokens.txt", language="fr", num_threads=n)
    else:
        r = so.OfflineRecognizer.from_transducer(encoder=f"{d}/encoder.int8.onnx", decoder=f"{d}/decoder.int8.onnx", joiner=f"{d}/joiner.int8.onnx", tokens=f"{d}/tokens.txt", num_threads=n, model_type="nemo_transducer")

    def lire(x):
        s = r.create_stream()
        if nom.startswith("Whisper"):   # sans quoi la fin des phrases dites vite est coupée
            s.set_option("max_tokens_per_second", "25")
        s.accept_waveform(16000, np.asarray(x, np.float32))
        t = time.time()
        r.decode_stream(s)
        return s.result.text.strip(), time.time() - t
    lire(np.zeros(16000))
    temps, faux, total, exemples = [], 0, 0, []
    for texte, b in CLIPS:
        x, _ = sf.read(io.BytesIO(base64.b64decode(b)))
        lu, t = lire(x)
        temps.append(t)
        faux += ecart(mots(texte), mots(lu))
        total += len(mots(texte))
        exemples.append(lu)
    memoire = next(int(l.split()[1]) // 1024 for l in open("/proc/self/status") if l.startswith("VmHWM"))
    print("RESULTAT" + json.dumps([sorted(temps)[len(temps) // 2], max(temps), 100 * faux / total, memoire, exemples[:3], lire(np.zeros(48000))[0]]))


def voix():
    import sherpa_onnx as so
    f = lambda n: f"{VOIX}/{n}"
    m = so.OfflineTtsSupertonicModelConfig(duration_predictor=f("duration_predictor.int8.onnx"), text_encoder=f("text_encoder.int8.onnx"), vector_estimator=f("vector_estimator.int8.onnx"), vocoder=f("vocoder.int8.onnx"), tts_json=f("tts.json"), unicode_indexer=f("unicode_indexer.bin"), voice_style=f("voice.bin"))
    tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(supertonic=m, num_threads=2)))
    o = []
    for p in ["Bonjour.", "Il fait huit degrés dans le Rhône, et la pluie arrive vers dix-huit heures.", "J'ai vérifié tes serveurs : Traefik, Grafana et Home Assistant répondent tous, sauf un conteneur qui a redémarré deux fois cette nuit."]:
        g = so.GenerationConfig()
        g.sid, g.num_steps, g.speed, g.extra = 0, 8, 1.05, {"lang": "fr"}
        t = time.time()
        a = tts.generate(p, g)
        o.append([len(a.samples) / a.sample_rate, time.time() - t])
    print("RESULTAT" + json.dumps([o[1:], next(int(l.split()[1]) // 1024 for l in open("/proc/self/status") if l.startswith("VmHWM"))]))


if len(sys.argv) > 1:
    voix() if sys.argv[1] == "voix" else mesurer(sys.argv[1])
    sys.exit()


def essayer(nom, adresse, dossier, garder, argument):
    dire(f"  {nom} : téléchargement...")
    try:
        with urllib.request.urlopen(adresse, timeout=60) as u, tarfile.open(fileobj=u, mode="r|bz2") as t:
            for f in t:
                if f.name.endswith(garder):
                    t.extract(f, filter="data")
        dire(f"  {nom} : mesure...")
        p = subprocess.run([sys.executable, __file__, argument], capture_output=True, text=True, timeout=400)
        ligne = [l for l in p.stdout.splitlines() if l.startswith("RESULTAT")]
        return json.loads(ligne[0][8:]) if ligne else ("dépasse la mémoire permise" if p.returncode == -9 else "échec : " + p.stderr[-200:])
    except Exception as e:
        return f"échec : {e}"
    finally:
        subprocess.run(["rm", "-rf", dossier])


dire("  Installation dans le conteneur...")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-cache-dir", "--root-user-action=ignore", "--disable-pip-version-check", "sherpa-onnx==2.0.4", "numpy", "soundfile"], check=True)
resultats = {}
for nom, d in MODELES.items():
    resultats[nom] = essayer(nom, BASE + d + ".tar.bz2", d, (".int8.onnx", "tokens.txt"), nom)
v = essayer("Voix Sarah", BASE.replace("asr-models", "tts-models") + VOIX + ".tar.bz2", VOIX, (".int8.onnx", ".json", ".bin"), "voix")
dire(f"\n{'Modèle':<15}{'Réponse':>9}{'Au pire':>9}{'Mots faux':>11}{'Mémoire':>10}")
for nom, r in resultats.items():
    dire(f"{nom:<15}{r}" if isinstance(r, str) else f"{nom:<15}{r[0]:>7.1f} s{r[1]:>7.1f} s{r[2]:>9.0f} %{r[3]:>7} Mo")
dire("\nPhrases dites :")
for texte, _ in CLIPS[:3]:
    dire(f"  « {texte} »")
for nom, r in resultats.items():
    if not isinstance(r, str):
        dire(f"{nom} :")
        for l in r[4]:
            dire(f"  « {l} »")
        dire(f"  Dans le silence : « {r[5]} »")
dire("\nVoix Sarah : " + (v if isinstance(v, str) else ", ".join(f"{s:.0f} s de son en {t:.1f} s" for s, t in v[0]) + f", {v[1]} Mo"))
