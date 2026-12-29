"""Écoute « Hey Friday » pendant que Friday parle, en retirant sa propre voix du micro.
Lancé par le chatbot au début de chaque réponse, arrêté à la fin. Aucun son n'est enregistré ni envoyé :
~/mot-eveil/echo.npz ne contient que la façon dont le boîtier déforme sa voix.

Reçoit, une ligne à la fois :  {"joue": "fichier.wav", "t": instant, "nom": [0.4]}   elle commence une phrase,
                                                        et y dit son propre nom à 40 % du texte
                               {"tais": 1}                             le haut-parleur vient de se taire
Écrit « COUPE » quand l'appel est reconnu, puis donne la suite du micro au chatbot par suite.sock.
"""
import fcntl, json, os, queue, select, signal, socket, struct, sys, threading, time, wave
from pathlib import Path

import numpy as np

EVEIL = Path(os.environ.get("MOT_EVEIL_DOSSIER") or Path.home() / "mot-eveil")
ICI = Path(__file__).resolve().parent
sys.path[:0] = [str(EVEIL), str(ICI)]
import ecoute  # noqa: E402  le programme du mot d'éveil : micro et modèles
from echo import HZ, Echo  # noqa: E402

BLOC = ecoute.BLOC
VIF = Path("/dev/shm/friday-echo.npz")      # en mémoire, à chaque réponse
FROID = EVEIL / "echo.npz"                  # sur la carte, une fois par jour au plus
SEUIL = float(os.environ.get("COUPE_SEUIL") or "0.75")


def temps_des_fils():
    """Secondes de calcul du fil principal et de celui qui cherche l'appel."""
    def temps(fil):
        champs = Path(f"/proc/self/task/{fil}/stat").read_text().rpartition(")")[2].split()
        return (int(champs[11]) + int(champs[12])) / os.sysconf("SC_CLK_TCK")
    return [temps(os.getpid()), temps(FIL_APPEL[0]) if FIL_APPEL else 0.0]


def lire_wav(fichier):
    """Le son que va jouer le haut-parleur, ramené à 16 kHz."""
    with wave.open(str(fichier)) as w:
        if w.getsampwidth() != 2:
            raise ValueError("16 bits attendus")
        cadence, voies = w.getframerate(), w.getnchannels()
        son = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, voies)[:, 0].astype(np.float32)
    if cadence == HZ:
        return son
    # par morceaux de 160 ms, dont on garde le milieu : de petits calculs, que le Pi fait vite
    demi, sortie = 4 * (cadence // 50), 4 * (HZ // 50)
    n = -(-len(son) // demi)
    son = np.concatenate([np.zeros(demi // 2, np.float32), son, np.zeros((n + 2) * demi - len(son), np.float32)])
    morceaux = np.lib.stride_tricks.sliding_window_view(son, 2 * demi)[::demi][:n]
    spectres = np.fft.rfft(morceaux, axis=1).astype(np.complex64)
    garde = np.zeros((n, sortie + 1), np.complex64)
    m = min(sortie, spectres.shape[1])
    garde[:, :m] = spectres[:, :m]
    rendu = np.fft.irfft(garde, 2 * sortie, axis=1)[:, sortie // 2 : sortie // 2 + sortie]
    return (rendu.reshape(-1) * (sortie / demi)).astype(np.float32)


FIL_APPEL = []


class Oreille(ecoute.Detecteur):
    """Mêmes modèles que le mot d'éveil, avec une dernière couche entraînée par-dessus la voix de Friday."""

    def __init__(self):
        super().__init__()
        with np.load(ICI / "oreille.npz") as f:
            self.poids = {k: f[k].astype(np.float32) for k in f.files}
        self.n = int(self.poids.pop("n"))
        self.voix = None
        self.vider()


class Ecoute:
    def __init__(self):
        self.oreille, self.echo = Oreille(), Echo()
        self.reste = np.zeros(0, np.float32)
        self.nets, self.premier = [], 0   # sons nettoyés gardés (3 s au plus), et numéro du premier
        self.a_noter = queue.SimpleQueue()
        self.notes = []         # [(numéro, note)], rempli par l'autre fil
        self.noms = []          # [(début de la phrase, instants où elle dit elle-même « Friday »)]
        self.retard = 0         # au pire, en blocs de 80 ms
        self.appris = False     # tant qu'elle ne sait pas effacer sa propre voix, elle ne se coupe pas
        for f in (VIF, FROID):
            try:
                with np.load(f) as a:
                    self.echo.reprendre({k: a[k] for k in a.files})
                self.appris = self.echo.connu
                break
            except (OSError, ValueError, KeyError):
                pass
        threading.Thread(target=self.noter, daemon=True).start()   # un coeur efface sa voix, un autre cherche l'appel

    def noter(self):
        FIL_APPEL[:] = [threading.get_native_id()]
        os.nice(5)   # pour ce fil seulement : le micro et le haut-parleur passent d'abord
        while True:
            i, net = self.a_noter.get()
            self.notes.append((i, self.oreille.note(net)))

    def jouer(self, son, en_cours=False, noms=()):
        self.echo.jouer(son, en_cours)
        self.noms = [*self.noms[-1:], [None, [p * len(son) for p in noms]]]

    def son_nom(self, i):
        """Le bloc i tombe-t-il quand elle vient de dire son propre nom ?"""
        t = (i + 1) * BLOC
        return any(d is not None and -0.8 * HZ < t - d - p < 2.2 * HZ for d, ps in self.noms for p in ps)

    def entendre(self, bloc, chercher=True):
        """Rend les nouveaux blocs de son nettoyé (80 ms)."""
        self.reste = np.concatenate([self.reste, self.echo.entendre(bloc)])
        if self.noms and self.echo.ref is not None and not self.echo.a_placer:
            self.noms[-1][0] = self.echo.debut
        neufs = []
        while len(self.reste) >= BLOC:
            net = np.clip(self.reste[:BLOC], -32767, 32767).astype(np.int16)
            self.reste = self.reste[BLOC:]
            neufs.append(net)
            if chercher:
                self.a_noter.put((self.premier + len(self.nets), net))
            self.nets.append(net)
        if len(self.nets) > 160:
            self.premier += len(self.nets) - 120
            del self.nets[:-120]
        self.retard = max(self.retard, self.a_noter.qsize() - len(neufs))
        self.appris = self.appris or self.reduction() >= 5
        return neufs

    def appels(self):
        """Les notes arrivées depuis la dernière fois."""
        n = len(self.notes)
        vues, self.notes[:n] = self.notes[:n], []
        return [(i, note if self.appris and not self.son_nom(i) else 0.0) for i, note in vues]

    def reduction(self):
        avant, apres = self.echo.forces
        return 10 * float(np.log10(avant / apres)) if apres > 0 and avant > 0 else 0.0

    def garder(self):
        appris = self.echo.garder()
        if not appris or self.reduction() < 4:
            return
        vieux = not FROID.exists() or time.time() - FROID.stat().st_mtime > 86400
        for f in [VIF] + [FROID] * vieux:
            tmp = f.with_name(f.name + ".tmp")
            try:
                with open(tmp, "wb") as sortie:
                    np.savez(sortie, **appris)
                tmp.replace(f)
            except OSError:
                pass


def ouvrir_micro(patience=4.0):
    """Le mot d'éveil peut mettre un instant à rendre le micro."""
    fin = time.monotonic() + patience
    while True:
        son = ecoute.Micro()
        if select.select([son.sox.stdout], [], [], 2)[0] and son.sox.stdout.peek(1):
            try:   # 8 secondes de son peuvent attendre : rien ne se perd si le Pi est occupé ailleurs
                fcntl.fcntl(son.sox.stdout, fcntl.F_SETPIPE_SZ, 262144)
            except OSError:
                pass
            return son
        son.rendre()
        if time.monotonic() > fin:
            raise SystemExit("le micro ne répond pas")
        time.sleep(0.3)


class Passage:
    """Donne la suite du micro, nettoyée, au module d'écoute du chatbot (même protocole que le mot d'éveil)."""

    def __init__(self, avant):
        ecoute.SUITE_SOCK.unlink(missing_ok=True)
        self.porte = socket.socket(socket.AF_UNIX)
        self.porte.bind(str(ecoute.SUITE_SOCK))
        os.chmod(ecoute.SUITE_SOCK, 0o600)
        self.porte.listen(1)
        self.client = None
        self.attente = bytearray(struct.pack("<I", len(avant)) + avant)
        self.debut = time.monotonic()

    def suivre(self, son):
        """Rend False quand c'est fini : phrase reçue, ou personne au bout de 6 secondes."""
        self.attente += son
        lire, ecrire, _ = select.select([self.client or self.porte], [self.client] if self.client else [], [], 0)
        try:
            if self.client is None:
                if lire:
                    self.client = self.porte.accept()[0]
                    self.client.setblocking(False)
            elif lire and not self.client.recv(64):
                return False
            elif ecrire and self.attente:
                del self.attente[: self.client.send(self.attente)]
        except OSError:
            return False
        return time.monotonic() - self.debut < (60 if self.client else 6)


def quitter(code):
    """Sort tout de suite : une sortie normale attendrait l'autre fil au milieu d'un calcul, et planterait."""
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


def noter_pid():
    ecoute.SUITE_PID.write_text(str(os.getpid()))   # le bouton et le mot d'éveil savent ainsi à qui reprendre le micro


def oublier_pid():
    try:
        if int(ecoute.SUITE_PID.read_text()) == os.getpid():
            ecoute.SUITE_PID.unlink()
            ecoute.SUITE_SOCK.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def attendre():
    e = Ecoute()
    son = ouvrir_micro()
    noter_pid()

    def arret(*_):
        son.rendre()
        oublier_pid()
        os._exit(0)

    signal.signal(signal.SIGTERM, arret)
    signal.signal(signal.SIGINT, arret)
    print("PRET", flush=True)
    os.set_blocking(0, False)
    recu, passage, ouvert = b"", None, True
    while True:
        lire, _, _ = select.select([son.sox.stdout] + [0] * ouvert, [], [], 2)
        if not lire:
            break
        if 0 in lire:
            morceau = os.read(0, 65536)
            if not morceau:
                ouvert = False
                if not passage:
                    break
            recu += morceau
            *lignes, recu = recu.split(b"\n")
            for ligne in lignes:
                try:
                    m = json.loads(ligne)
                    if "tais" in m:
                        e.echo.taire()
                    elif not passage:
                        e.jouer(lire_wav(m["joue"]), time.time() - m["t"] / 1000 > 0.3, m.get("nom", []))
                except (OSError, ValueError, KeyError, EOFError, wave.Error) as x:
                    print(f"phrase ignorée : {x}", file=sys.stderr, flush=True)
        if son.sox.stdout not in lire:
            continue
        neufs = e.entendre(son.bloc(), chercher=not passage)
        if passage:
            if not passage.suivre(b"".join(n.tobytes() for n in neufs)):
                break
            continue
        for i, note in e.appels():
            if note >= SEUIL:
                e.garder()
                k = i - e.premier + 1
                passage = Passage(b"".join(n.tobytes() for n in e.nets[max(0, k - 20) : k]))   # 1,6 s, avec l'appel
                passage.attente += b"".join(n.tobytes() for n in e.nets[k:])
                print(f"COUPE {note:.2f}, sa voix baissée de {e.reduction():.0f} dB", flush=True)
                break
    son.rendre()
    oublier_pid()
    print("LIBRE", flush=True)   # le chatbot peut reprendre le micro
    if not passage:
        e.garder()
        if e.echo.bilans:
            print(f"sa voix baissée de {e.reduction():.0f} dB, retard {0.08 * e.retard:.1f} s", flush=True)


if __name__ == "__main__":
    if "--essai" in sys.argv:
        import essai
        quitter(essai.essai(sys.argv[sys.argv.index("--essai") + 1 :]))
    else:
        attendre()
        quitter(0)
