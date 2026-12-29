import base64, glob, os, resource, subprocess, sys, time
import numpy as np
import sherpa_onnx

dossier, enregistrements = sys.argv[1:]
HZ = 16000


def occupe():
    return int(open("/proc/self/statm").read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6


def son(entree, genre=(), donnees=None):
    r = subprocess.run(["sox", *genre, entree, "-r", str(HZ), "-c", "1", "-b", "16", "-e", "signed-integer", "-t", "raw", "-"],
                       input=donnees, capture_output=True)
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768


def ecouter(x, direct=False):
    """Rend le texte et le temps de calcul. direct : le son arrive à la vitesse de la parole."""
    fin = len(x)
    x = np.concatenate([x, np.zeros(HZ, np.float32)])  # sans ce silence, il avale la fin
    flux = r.create_stream()
    calcul, depart = 0, time.monotonic()
    for i in range(0, len(x), HZ // 10):
        if direct and i < fin:
            time.sleep(max(0, depart + i / HZ - time.monotonic()))
        t = time.monotonic()
        flux.accept_waveform(HZ, x[i:i + HZ // 10])
        while r.is_ready(flux):
            r.decode_stream(flux)
        calcul += time.monotonic() - t
    t = time.monotonic()
    flux.input_finished()
    while r.is_ready(flux):
        r.decode_stream(flux)
    calcul += time.monotonic() - t
    return r.get_result(flux).strip(), calcul, time.monotonic() - depart - fin / HZ


avant = occupe()
for fils in (1, 2):
    t = time.monotonic()
    r = sherpa_onnx.OnlineRecognizer.from_transducer(
        encoder=f"{dossier}/encoder.onnx", decoder=f"{dossier}/decoder.onnx", joiner=f"{dossier}/joiner.onnx",
        tokens=f"{dossier}/tokens.txt", num_threads=fils)
    charge = time.monotonic() - t
    phrases = []
    for ligne in open(f"{dossier}/clips.txt"):
        texte, mp3 = ligne.rstrip("\n").split("|")
        phrases.append((texte, son("-", ("-t", "mp3"), base64.b64decode(mp3))))
    if any(len(x) < HZ for _, x in phrases):
        sys.exit("sox ne lit pas les MP3 d'essai.")
    ecouter(phrases[0][1])  # la première fois est plus lente
    duree = calcul = 0
    for texte, x in phrases:
        compris, c, _ = ecouter(x)
        duree += len(x) / HZ + 1
        calcul += c
        if fils == 1:
            print(f"  Dit     : {texte}\n  Compris : {compris}")
    attente = ecouter(phrases[0][1], direct=True)[2]
    print(f"  {fils} fil{'s' if fils > 1 else ''} : chargé en {charge:.1f} s, {calcul / duree:.2f} s de calcul par seconde de son, "
          f"texte prêt {max(0, attente):.1f} s après la phrase", flush=True)
    if fils == 1:
        print(f"  Mémoire prise par Kroko : {occupe() - avant:.0f} Mo", flush=True)
        fichiers = sorted((f for g in ("wav", "mp3") for f in glob.glob(f"{enregistrements}/user-*.{g}")), key=os.path.getmtime)
        miens = [x for x in (son(f) for f in fichiers[-20:]) if HZ < len(x) < 15 * HZ and np.abs(x).max() > 0.02][-6:]
        print(f"\n  Tes {len(miens)} dernières questions, relues sur le Pi (efface ce que tu ne veux pas m'envoyer) :" if miens
              else "\n  Pas d'enregistrement de ta voix à relire.")
        for x in miens:
            x = x * min(12, 0.7 / np.abs(x).max())
            print(f"    « {ecouter(x)[0]} »", flush=True)
        print()
    del r  # un seul modèle en mémoire à la fois
print("FIN", flush=True)
