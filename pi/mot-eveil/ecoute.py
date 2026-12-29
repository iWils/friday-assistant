#!/usr/bin/env python3
"""Attend « Hey Friday » au micro. Tout se passe dans la mémoire du Pi :
ce programme n'ouvre aucune connexion Internet et n'enregistre aucun son.

Lancé par le chatbot : écrit « WAKE friday <note> » quand l'appel est reconnu,
rend le micro et s'arrête.
  --essai        affiche les notes en continu
  --ma-voix      apprend la voix de la personne qui parle (2 minutes)
  --maison N     écoute la maison N minutes et apprend à ignorer ce qui ressemble à l'appel
Les deux apprentissages gardent des listes de nombres (voix.npz), jamais de son.
"""
import collections, os, re, select, signal, socket, struct, subprocess, sys, time
from pathlib import Path

import numpy as np
import onnxruntime as ort

ICI = Path(__file__).resolve().parent
BLOC = 1280          # 80 ms à 16 kHz
CONTEXTE = 480       # 30 ms gardées d'un bloc à l'autre pour le calcul du spectre
MEMOIRE = 4          # blocs gardés pendant un silence (0,3 s), pour ne pas rater le début du mot
SUITE = 12           # blocs encore analysés après le dernier son (1 s)
MARGE = 2.5          # un bloc plus fort que le bruit de fond x MARGE compte comme un son
REGUL = 0.003         # retenue de l'apprentissage de la voix : plus haut, plus prudent


def seuil():
    try:
        return min(0.99, max(0.05, float(os.getenv("WAKE_WORD_THRESHOLD") or "0.90")))
    except ValueError:
        return 0.90


def micro():
    choisi = os.getenv("WAKE_WORD_ALSA_DEVICE") or os.getenv("ALSA_INPUT_DEVICE")
    if choisi:
        return choisi
    try:
        for ligne in open("/proc/asound/cards", encoding="utf-8"):
            nom = re.search(r"\[(\S*(?:whisplaysound|wm8960soundcard|es8389soundcard)\S*)\s*\]", ligne, re.I)
            if nom:
                return f"hw:{nom[1]},0"
    except OSError:
        pass
    return "default"


def sigmoide(x):
    return 1 / (1 + float(np.exp(-np.clip(x, -30, 30))))


class Detecteur:
    """Son -> spectre -> empreinte de la voix -> note entre 0 et 1."""

    def __init__(self):
        o = ort.SessionOptions()
        o.intra_op_num_threads = o.inter_op_num_threads = 1
        o.enable_cpu_mem_arena = False
        ouvrir = lambda nom: ort.InferenceSession(str(ICI / nom), o, providers=["CPUExecutionProvider"])
        self.spectre, self.empreinte = ouvrir("melspectrogram.onnx"), ouvrir("embedding_model.onnx")
        self.e_spectre, self.e_empreinte = (s.get_inputs()[0].name for s in (self.spectre, self.empreinte))
        with np.load(ICI / "friday.npz") as f:
            self.poids = {k: f[k].astype(np.float32) for k in f.files}
        self.n = int(self.poids.pop("n"))
        self.voix = None
        try:
            with np.load(ICI / "voix.npz") as f:
                if f["modele"] == self.empreinte_modele():
                    self.voix = f["w"], float(f["b"])
        except (OSError, KeyError, ValueError):
            pass
        self.vider()

    def empreinte_modele(self):
        """Change quand le modèle change : une voix apprise avec un autre modèle est ignorée."""
        return f"{self.n}-{float(np.abs(self.poids['a1']).sum()):.3f}"

    def vider(self):
        self.reste = np.zeros(CONTEXTE, np.float32)
        self.mel = np.zeros((76, 32), np.float32)
        self.emp = np.zeros((self.n, 96), np.float32)
        self.vus = 0

    def note(self, bloc):
        son = np.concatenate([self.reste, bloc.astype(np.float32)])
        self.reste = son[-CONTEXTE:]
        m = self.spectre.run(None, {self.e_spectre: son[None]})[0].reshape(-1, 32) / 10 + 2
        self.mel = np.concatenate([self.mel, m])[-76:]
        e = self.empreinte.run(None, {self.e_empreinte: self.mel[None, :, :, None]})[0].reshape(1, 96)
        self.emp = np.concatenate([self.emp[1:], e])
        self.vus += 1
        if self.vus < self.n + 9:   # pas encore assez de son
            return 0.0
        note = self.noter(self.emp)
        return self.ensemble(note, self.emp) if self.voix else note

    def ensemble(self, note, emp):
        """Voix apprise : les deux avis doivent être d'accord, ce qui permet d'exiger moins du premier.
        Au seuil 0,9, cela revient à demander au moins 0,5 au modèle et 0,6 à la voix apprise."""
        if note < 0.3:
            return note
        return float(min(np.interp(note, [0, 0.5, 1], [0, 0.9, 1]), np.interp(self.avis(emp), [0, 0.6, 1], [0, 0.9, 1])))

    def normer(self, emp):
        return ((emp - self.poids["moy"]) / self.poids["ect"]).reshape(-1)

    def noter(self, emp):
        """Deux petits réseaux entraînés séparément ; la note est celle de leur avis moyen."""
        p = self.poids
        x = np.maximum(p["a1"] @ self.normer(emp) + p["b1"], 0)[..., None]
        x = np.maximum((p["a2"] @ x)[..., 0] + p["b2"], 0)[..., None]
        return sigmoide(np.mean((p["a3"] @ x)[..., 0] + p["b3"]))

    def avis(self, emp):
        w, b = self.voix
        return sigmoide(w @ self.normer(emp) + b)


class Veille:
    """N'analyse le son que s'il se passe quelque chose, pour ménager la batterie."""

    def __init__(self, detecteur):
        self.d = detecteur
        self.niveaux = collections.deque(maxlen=125)   # 10 s
        self.attente = collections.deque(maxlen=MEMOIRE)
        self.actif = SUITE
        self.analyses = self.total = 0

    def note(self, bloc):
        niveau = float(np.sqrt(np.mean(bloc.astype(np.float32) ** 2)))
        self.niveaux.append(niveau)
        fond = float(np.percentile(self.niveaux, 20))
        self.total += 1
        self.attente.append(bloc)
        if niveau > fond * MARGE + 1 or len(self.niveaux) < 40:
            self.actif = SUITE
        if not self.actif:
            return 0.0
        self.actif -= 1
        # Au réveil, le passé du détecteur est le dernier silence analysé.
        if len(self.attente) > 1:
            self.d.emp[:] = self.d.emp[-1]
        notes = [self.d.note(b) for b in self.attente]
        self.analyses += len(notes)
        self.attente.clear()
        return max(notes)


class Micro:
    """Le micro du HAT, lu par sox et rendu dès qu'on n'en a plus besoin."""

    def __init__(self):
        reprendre_micro()
        self.sox = subprocess.Popen(
            ["sox", "-q", "-t", "alsa", micro(), "-r", "16000", "-b", "16", "-e", "signed-integer", "-c", "1", "-t", "raw", "-"],
            stdout=subprocess.PIPE,
        )
        signal.signal(signal.SIGTERM, self.arret)
        signal.signal(signal.SIGINT, self.arret)

    def bloc(self):
        brut = self.sox.stdout.read(BLOC * 2)
        if len(brut) < BLOC * 2:
            self.rendre()
            print("[friday] le micro ne répond plus", file=sys.stderr, flush=True)
            sys.exit(1)
        return np.frombuffer(brut, np.int16)

    def rendre(self):
        if self.sox.poll() is None:
            self.sox.terminate()
            try:
                self.sox.wait(1)
            except subprocess.TimeoutExpired:
                self.sox.kill()
                self.sox.wait(1)

    def arret(self, *_):
        self.rendre()
        sys.exit(0)


SUITE_SOCK = ICI / "suite.sock"
SUITE_PID = ICI / "suite.sock.pid"


def reprendre_micro():
    """Un passage de micro resté sans réponse le garderait encore quelques secondes."""
    try:
        os.kill(int(SUITE_PID.read_text()), signal.SIGTERM)
        time.sleep(0.2)
    except (OSError, ValueError):
        pass


def passer(son, passe):
    """Après l'appel, un double de ce programme garde le micro ouvert et donne la suite du son au
    chatbot, avec les 10 dernières secondes de veille. Tout reste en mémoire. Sans chatbot au bout
    de 6 secondes, ou après 60 secondes, il rend le micro."""
    SUITE_SOCK.unlink(missing_ok=True)
    porte = socket.socket(socket.AF_UNIX)
    porte.bind(str(SUITE_SOCK))
    os.chmod(SUITE_SOCK, 0o600)
    porte.listen(1)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    pid = os.fork()
    if pid:
        SUITE_PID.write_text(str(pid))
        return
    sox = son.sox.pid
    micro_ = son.sox.stdout.fileno()
    client = None

    def finir(*_):
        try:
            os.kill(sox, signal.SIGTERM)
            for _ in range(100):   # attend que sox ait vraiment rendu le micro
                if open(f"/proc/{sox}/stat").read().rpartition(")")[2].split()[0] == "Z":
                    break
                time.sleep(0.01)
        except OSError:
            pass
        SUITE_SOCK.unlink(missing_ok=True)
        SUITE_PID.unlink(missing_ok=True)
        os._exit(0)

    try:
        os.setsid()
        signal.signal(signal.SIGTERM, finir)
        vide = os.open(os.devnull, os.O_WRONLY)
        os.dup2(vide, 1)
        os.dup2(vide, 2)
        avant = b"".join(b.tobytes() for b in passe)
        attente = bytearray(struct.pack("<I", len(avant)) + avant)
        debut = time.monotonic()
        while time.monotonic() - debut < (60 if client else 6):
            lire, ecrire, _ = select.select([micro_, client or porte], [client] if client and attente else [], [], 0.5)
            if micro_ in lire:
                morceau = os.read(micro_, 65536)
                if not morceau:
                    break
                attente += morceau
            if client is None and porte in lire:
                client = porte.accept()[0]
                client.setblocking(False)
            elif client in lire and not client.recv(64):
                break
            if client in ecrire:
                del attente[: client.send(attente)]
    except BaseException:
        pass
    finir()


def attendre():
    """Ce que lance le chatbot : se tait jusqu'à l'appel, puis rend le micro."""
    limite, son, veille = seuil(), Micro(), Veille(Detecteur())
    print("[friday] à l'écoute", flush=True)
    suite = os.getenv("FRIDAY_SUITE") == "1"   # posé par le module d'écoute du chatbot
    passe = collections.deque(maxlen=125)      # 10 s
    while True:
        bloc = son.bloc()
        note = veille.note(bloc)
        if suite:
            passe.append(bloc)
        if note >= limite:
            if suite:
                passer(son, passe)
            else:
                son.rendre()
            print(f"WAKE friday {note:.3f}", flush=True)
            if suite:
                os._exit(0)   # sans fermer sox : le double s'en sert
            return


def essai():
    limite, son, veille = seuil(), Micro(), Veille(Detecteur())
    appris = "avec ta voix apprise" if veille.d.voix else "sans apprentissage de ta voix"
    print(f"[friday] à l'écoute, seuil {limite}, {appris}. Dis « Hey Friday ». Ctrl+C pour finir.", flush=True)
    depart, cpu, meilleure, pause = time.time(), time.process_time(), 0.0, 0
    while True:
        note = veille.note(son.bloc())
        pause -= 1
        if pause <= 0:   # juste après RECONNU, les notes hautes sont la fin du même appel
            meilleure = max(meilleure, note)
        if note >= limite and pause <= 0:
            print(f"  RECONNU   note {note:.2f}", flush=True)
            pause, meilleure = 15, 0.0
        elif veille.total % 25 == 0:
            if meilleure >= 0.1 and pause <= 0:
                print(f"  (presque : {meilleure:.2f})", flush=True)
            meilleure = 0.0
        if veille.total % 125 == 0:
            charge = 100 * (time.process_time() - cpu) / (time.time() - depart)
            print(f"  [processeur : {charge:.0f} % d'un coeur sur 4, analyse active {100 * veille.analyses / veille.total:.0f} % du temps]", flush=True)


def apprendre(d, oui, non):
    """Régression logistique sur ce que le détecteur voit : « Hey Friday » dit par la personne, contre tout le reste."""
    x = np.concatenate([[d.normer(e) for e in oui], [d.normer(e) for e in non]]).astype(np.float32)
    y = np.r_[np.ones(len(oui)), np.zeros(len(non))]
    poids = np.where(y > 0, 0.5 / len(oui), 0.5 / len(non))
    noyau, a, b = x @ x.T / x.shape[1], np.zeros(len(x)), 0.0
    for _ in range(400):
        ecart = poids * (1 / (1 + np.exp(-np.clip(noyau @ a + b, -30, 30))) - y)
        a -= 8 * (ecart + REGUL * a)
        b -= 4 * ecart.sum()
    return (x.T @ a / x.shape[1]).astype(np.float32), b


def garder(d, oui, non):
    w, b = apprendre(d, oui, non)
    d.voix = w, b
    provisoire = ICI / "voix.tmp.npz"
    np.savez(provisoire, modele=d.empreinte_modele(), w=w, b=b, oui=np.array(oui, np.float16), non=np.array(non, np.float16))
    os.chmod(provisoire, 0o600)
    provisoire.replace(ICI / "voix.npz")


def suivre(son, veille, blocs):
    """Passe des blocs dans le détecteur et rend [(note du modèle seul, ce qu'il a vu)]."""
    vus = []
    for _ in range(blocs):
        avant = veille.analyses
        veille.note(son.bloc())
        if veille.analyses > avant and veille.d.vus >= veille.d.n + 9:
            vus.append((veille.d.noter(veille.d.emp), veille.d.emp.copy()))
    return vus


def pires(vus, n):
    """Les moments qui ressemblent le plus à l'appel, plus quelques-uns au hasard."""
    ordre = sorted(range(len(vus)), key=lambda i: -vus[i][0])
    choix = set(ordre[: n // 2]) | set(range(0, len(vus), max(1, 2 * len(vus) // n)))
    return [vus[i][1] for i in sorted(choix)]


def ma_voix():
    son, veille = Micro(), Veille(Detecteur())
    d = veille.d
    d.voix = None
    print("Pose Friday à sa place habituelle. Je te guide, ça dure deux minutes.\n", flush=True)
    suivre(son, veille, 50)
    appels, rates = [], 0
    consignes = ["à ta façon"] * 4 + ["un peu plus vite"] * 2 + ["à deux ou trois mètres"] * 4
    while len(appels) < len(consignes):
        print(f"  {len(appels) + 1}/{len(consignes)}  Dis « Hey Friday », {consignes[len(appels)]}...", end=" ", flush=True)
        vus = suivre(son, veille, 44)   # 3,5 s
        k = max(range(len(vus)), key=lambda i: vus[i][0], default=None)
        if k is None or vus[k][0] < 0.2:
            rates += 1
            print("pas entendu, on recommence.", flush=True)
            if rates > 8 and len(appels) >= 6:
                break   # assez d'appels de près pour apprendre
            if rates > 8:
                son.rendre()
                print("\nJe n'entends pas assez bien l'appel : rien n'a été changé. Envoie-moi ce qui est affiché ici.")
                sys.exit(1)
            continue
        print("entendu.", flush=True)
        appels.append([vus[i][1] for i in (k - 1, k, k + 1) if 0 <= i < len(vus) and vus[i][0] > 0.2])
    print("\nMaintenant, parle normalement pendant 30 secondes, SANS dire « Hey Friday ».")
    print("Raconte ta journée, ou lis ceci : « Hey, ça va ? Il fait froid, je vais travailler vendredi. "
          "Et Frédéric a des frais. Friday est une assistante. »", flush=True)
    non = pires(suivre(son, veille, 375), 120)
    print("\nPour finir, 20 secondes de bruits : racle-toi la gorge, tousse, vapote, bouge des objets.", flush=True)
    non += pires(suivre(son, veille, 250), 80)
    son.rendre()
    garder(d, [e for a in appels for e in a], non)
    limite = seuil()
    reussis = sum(max(d.ensemble(d.noter(e), e) for e in a) >= limite for a in appels)
    genants = sum(d.ensemble(d.noter(e), e) >= limite for e in non)
    print(f"\nC'est appris. Au seuil {limite}, je reconnais {reussis} de tes {len(appels)} appels, "
          f"et {genants} de tes autres sons me réveilleraient.")
    print("Aucun son n'a été enregistré : seulement des nombres, dans ~/mot-eveil/voix.npz, sur ce Pi.")


def maison(minutes):
    son, veille = Micro(), Veille(Detecteur())
    d, limite = veille.d, seuil()
    try:
        with np.load(ICI / "voix.npz") as f:
            oui, non = list(f["oui"].astype(np.float32)), list(f["non"].astype(np.float32))
    except OSError:
        oui, non = [], []
    print(f"J'écoute la maison pendant {minutes} minutes. Vis normalement, et ne dis pas « Hey Friday ».", flush=True)
    reveils, dernier, proches, fin = 0, -99, [], time.time() + 60 * minutes
    signal.signal(signal.SIGINT, lambda *_: globals().__setitem__("STOP", True))
    globals()["STOP"] = False
    debut, tour = time.time(), 0
    while time.time() < fin and not STOP:
        note = veille.note(son.bloc())
        tour += 1
        if note >= 0.3 and tour - dernier > 12:
            proches.append((note, d.emp.copy()))
            dernier = tour
        if note >= limite and (reveils == 0 or tour - dernier_reveil > 25):
            reveils, dernier_reveil = reveils + 1, tour
            print(f"  {time.strftime('%H:%M:%S')}  un son m'aurait réveillée (note {note:.2f})", flush=True)
    son.rendre()
    heures = (time.time() - debut) / 3600
    print(f"\n{reveils} faux réveil(s) en {60 * heures:.0f} minutes.")
    if oui and proches:
        garder(d, oui, (non + [e for _, e in sorted(proches, key=lambda p: -p[0])[:60]])[-400:])
        print(f"{min(len(proches), 60)} sons ressemblants ajoutés à ce que je dois ignorer.")
    print("Aucun son n'a été enregistré.")


if __name__ == "__main__":
    if "--ma-voix" in sys.argv:
        ma_voix()
    elif "--maison" in sys.argv:
        maison(float(sys.argv[-1]))
    elif "--essai" in sys.argv:
        essai()
    else:
        attendre()
