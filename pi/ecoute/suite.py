"""Ajoute à ecoute.py le passage du micro au chatbot, sans coupure. Sans effet si c'est déjà fait."""
import os, sys
from pathlib import Path

CHANGEMENTS = [
    ("import collections, os, re, signal, subprocess, sys, time\n",
     "import collections, os, re, select, signal, socket, struct, subprocess, sys, time\n"),
    ("    def __init__(self):\n        self.sox = subprocess.Popen(\n",
     "    def __init__(self):\n        reprendre_micro()\n        self.sox = subprocess.Popen(\n"),
    ("def attendre():\n", '''SUITE_SOCK = ICI / "suite.sock"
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
'''),
    ('''    limite, son, veille = seuil(), Micro(), Veille(Detecteur())
    print("[friday] à l'écoute", flush=True)
    while True:
        note = veille.note(son.bloc())
        if note >= limite:
            son.rendre()
            print(f"WAKE friday {note:.3f}", flush=True)
            return
''', '''    limite, son, veille = seuil(), Micro(), Veille(Detecteur())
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
'''),
]


def corriger(texte):
    if "def passer(" in texte:
        return texte
    for ancien, nouveau in CHANGEMENTS:
        if texte.count(ancien) != 1:
            raise SystemExit("Le programme du mot d'éveil n'est pas la version attendue. Relance d'abord 08-mot-eveil.sh.")
        texte = texte.replace(ancien, nouveau)
    return texte


if __name__ == "__main__":
    f = Path(sys.argv[1])
    neuf = corriger(f.read_text(encoding="utf-8"))
    compile(neuf, str(f), "exec")
    tmp = f.with_suffix(".tmp")
    tmp.write_text(neuf, encoding="utf-8")
    tmp.replace(f)
