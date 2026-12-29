"""Retire la voix de Friday de ce qu'entend son micro. On connaît exactement le son qu'elle joue :
on cherche où il commence dans le micro, on apprend comment la pièce et le boîtier le déforment, et on le soustrait."""
import numpy as np

HZ = 16000
PAS = 640            # 40 ms
PARTIES = 5          # l'écho est suivi pendant 0,2 s
AVANCE = 48          # marge avant le premier son, en échantillons
CHERCHE = int(2.5 * HZ)   # au-delà, on admet que le son n'est pas arrivé au micro
MOTIF = int(0.6 * HZ)     # longueur de voix qui sert à trouver le départ
BLOC_ESSAI = 1280         # on ne cherche qu'une fois sur deux blocs reçus


class Filtre:
    """Filtre de Kalman en fréquence, découpé en parties : il reste stable quand quelqu'un parle par-dessus."""

    def __init__(self, a=0.999):
        self.a2 = a * a
        self.x = np.zeros(2 * PAS, np.float32)
        self.X = np.zeros((PARTIES, PAS + 1), np.complex64)
        self.H = np.zeros((PARTIES, PAS + 1), np.complex64)
        self.P = np.ones((PARTIES, PAS + 1), np.float32)
        self.fuite = np.full(PAS + 1, 0.1, np.float32)
        self.fen = np.sqrt(np.hanning(2 * PAS + 1)[:-1]).astype(np.float32)
        self.avant_e = np.zeros(PAS, np.float32)
        self.avant_y = np.zeros(PAS, np.float32)
        self.queue = np.zeros(PAS, np.float32)

    def reponse(self):
        """Ce que le filtre a appris : la déformation du son entre le haut-parleur et le micro."""
        return np.fft.irfft(self.H, axis=1)[:, :PAS].reshape(-1).astype(np.float32)

    def passer(self, ref, mic):
        """ref et mic : 40 ms. Rend le son sans l'écho, et l'écho estimé."""
        self.x = np.concatenate([self.x[PAS:], ref])
        self.X = np.concatenate([np.fft.rfft(self.x)[None].astype(np.complex64), self.X[:-1]])
        y = np.fft.irfft((self.H * self.X).sum(0))[PAS:].astype(np.float32)
        e = mic - y
        if float(self.x @ self.x) > 1:
            E = np.fft.rfft(np.concatenate([np.zeros(PAS, np.float32), e])).astype(np.complex64)
            X2 = np.abs(self.X) ** 2
            mu = self.P / (0.5 * (self.P * X2).sum(0) + np.abs(E) ** 2 + 1e-3)
            g = np.fft.irfft(mu * np.conj(self.X) * E, axis=1)
            g[:, PAS:] = 0
            self.H = self.H + np.fft.rfft(g, axis=1).astype(np.complex64)
            self.P = self.a2 * (1 - 0.5 * mu * X2) * self.P + (1 - self.a2) * np.abs(self.H) ** 2
        return e, y

    def finir(self, e, y):
        """Baisse ce qui reste de l'écho, fréquence par fréquence (sortie retardée de 40 ms)."""
        E = np.fft.rfft(np.concatenate([self.avant_e, e]) * self.fen)
        Y2 = np.abs(np.fft.rfft(np.concatenate([self.avant_y, y]) * self.fen)) ** 2
        self.avant_e, self.avant_y = e, y
        E2 = np.abs(E) ** 2
        if Y2.sum() > 1e3:
            r = np.where(Y2 > 1e-3 * Y2.max(), E2 / (Y2 + 1e-9), self.fuite)
            # la fuite suit vite vers le bas, lentement vers le haut : une voix par-dessus ne la gonfle pas
            self.fuite += np.where(r < self.fuite, 0.2, 0.01) * (np.minimum(r, 4 * self.fuite) - self.fuite)
            g = np.maximum(1 - 2.0 * self.fuite * Y2 / (E2 + 1e-9), 0.05)
            E = E * np.sqrt(g)
        s = np.fft.irfft(E) * self.fen
        sortie = self.queue + s[:PAS]
        self.queue = s[PAS:]
        return sortie.astype(np.float32)


def rond(n):
    """Longueur un peu plus grande, pour laquelle la transformée de Fourier est rapide."""
    p = 1 << max(0, int(n).bit_length() - 4)
    return -(-int(n) // p) * p


def spectre_croise(motif, son, n, a, b):
    c = np.fft.rfft(son, n)[a:b] * np.conj(np.fft.rfft(motif, n)[a:b])
    return c / (np.abs(c) ** 0.8 + 1e-9)


GROS = 4   # la première recherche se fait à 4 kHz : le Pi n'aurait pas le temps de tout comparer à 16 kHz
_t = np.arange(-24, 25)
BAS = (np.sinc(_t * 0.23) * np.hanning(51)[1:-1] * 0.23).astype(np.float32)
FIN = 8192               # la seconde, précise, sur une demi-seconde
N_FIN, A_FIN, B_FIN = 2 * FIN, int(200 * 2 * FIN / HZ), int(6000 * 2 * FIN / HZ)
DIXIEMES = np.arange(-10, 11) / 10
PHASES = np.exp(2j * np.pi / N_FIN * np.outer(DIXIEMES, np.arange(A_FIN, B_FIN))).astype(np.complex64)


def reduire(son):
    return np.convolve(son, BAS, "same")[::GROS]


def chercher(motif, son):
    """À peu près où le motif commence dans le son (tous deux à 4 kHz), et netteté du résultat."""
    n = rond(len(motif) + len(son))
    a, b = int(200 * n * GROS / HZ), int(1750 * n * GROS / HZ)
    plein = np.zeros(n // 2 + 1, np.complex64)
    plein[a:b] = spectre_croise(motif, son, n, a, b)
    r = np.abs(np.fft.irfft(plein, n)[: max(1, len(son) - len(motif) // 2)])
    k = int(r.argmax())
    return k * GROS, float(r[k] / (np.sqrt(np.mean(r ** 2)) + 1e-9))


def preciser(motif, son, k, marge=160):
    """La même chose au dixième d'échantillon près, autour de k."""
    motif, i = motif[:FIN], max(0, k - marge)
    c = spectre_croise(motif, son[i : k + marge + len(motif)], N_FIN, A_FIN, B_FIN)
    plein = np.zeros(N_FIN // 2 + 1, np.complex64)
    plein[A_FIN:B_FIN] = c
    r = np.abs(np.fft.irfft(plein, N_FIN))
    j = int(r[: k - i + marge].argmax())
    net = float(r[j] / (np.sqrt(np.mean(r ** 2)) + 1e-9))
    fin = PHASES @ (c * np.exp(2j * np.pi / N_FIN * j * np.arange(A_FIN, B_FIN)).astype(np.complex64))
    return i + j + float(DIXIEMES[np.abs(fin.real).argmax()]), net


def filtrer(son, h):
    n = rond(len(son) + len(h))
    return np.fft.irfft(np.fft.rfft(son, n) * np.fft.rfft(h, n), n)[: len(son)].astype(np.float32)


def decaler(son, d):
    """Retarde un son d'une fraction d'échantillon."""
    h = np.sinc(np.arange(-24, 25) - d) * np.kaiser(49, 6)
    return np.convolve(np.append(son, np.zeros(24, np.float32)), (h / h.sum()).astype(np.float32), "same")


class Echo:
    def __init__(self, finir=True):
        self.filtre = Filtre()
        self.avec_fin = finir
        self.lu = 0             # échantillons du micro reçus
        self.fait = 0           # échantillons rendus
        self.attente = np.zeros(0, np.float32)   # reçus, pas encore traités
        self.ref = self.debut = None             # phrase en cours et sa place dans le temps
        self.avant = None                        # la précédente : sa fin arrive parfois après le début de la suivante
        self.a_placer = None    # phrase dont on cherche le départ : (depuis, premier son, motif réduit, motif entier, son)
        self.essaye = 0         # échantillons reçus au dernier essai
        self.patience = 1       # secondes entre deux recalages, de plus en plus long s'ils ne donnent rien
        self.passe = np.zeros(0, np.float32)     # la dernière seconde du micro, avant nettoyage
        self.derniers = []      # énergie avant et après, sur la dernière seconde de voix
        self.coupee = False
        self.connu = False      # le filtre a déjà appris
        self.bilans = []        # (décalage en s, netteté)
        self.forces = np.zeros(2)   # énergie avant et après, pendant qu'elle parle

    def garder(self):
        """L'apprentissage, à garder d'une réponse à l'autre."""
        return {"H": self.filtre.H, "P": self.filtre.P, "fuite": self.filtre.fuite} if self.connu else None

    def reprendre(self, appris):
        if appris and appris["H"].shape == self.filtre.H.shape and np.isfinite(appris["H"]).all():
            self.filtre.H, self.filtre.P, self.filtre.fuite = (np.array(appris[c]) for c in ("H", "P", "fuite"))
            self.connu = True

    def jouer(self, son, en_cours=False):
        """Friday commence une phrase (16 kHz, float32). en_cours : elle a commencé avant que le micro soit ouvert."""
        fort = np.flatnonzero(np.abs(son) > 0.05 * np.abs(son).max()) if len(son) else []
        if len(fort):
            self.coupee = False
            self.derniers = []
            self.patience = 1
            if en_cours:
                self.ref, self.debut, self.a_placer = son, None, None
            else:
                d = int(fort[0])
                motif = son[d : d + MOTIF]
                # le son tel qu'il arrive au micro : on le retrouve pile à la même place que d'habitude
                attendu = filtrer(motif, self.filtre.reponse()) if self.connu else motif
                self.a_placer = self.lu, d, reduire(attendu), attendu, son
                self.essaye = 0

    def taire(self):
        """On vient de lui couper la parole. Le micro a un peu de retard : on retire encore sa voix un instant."""
        self.coupee, self.a_placer = True, None
        if self.ref is not None and self.debut is not None:
            self.avant = None
            self.ref = self.ref[: max(0, int(self.lu + 0.4 * HZ - self.debut))]

    def placer(self):
        depuis, d, gros, motif, son = self.a_placer
        recu = self.attente[max(depuis - self.fait, 0) :]
        if len(recu) < len(motif) + 1600 or len(recu) < self.essaye + 2 * BLOC_ESSAI and self.essaye:
            return False
        self.essaye = len(recu)
        k, net = chercher(gros, reduire(recu))
        # tout le motif doit être arrivé, sinon un morceau pourrait se placer au mauvais endroit
        if net > 7 and k + len(motif) <= len(recu):
            k, net = preciser(motif, recu, k)
        else:
            net = 0.0
        if net > 12:
            debut = max(depuis, self.fait) + k - d - (0 if self.connu else AVANCE)
            entier = int(np.floor(debut))
            self.avant = self.ref, self.debut
            self.ref, self.debut, self.connu = decaler(son, debut - entier), entier, True
            self.bilans.append((k / HZ, net))
        elif len(recu) < CHERCHE + len(motif):
            return False
        else:
            self.bilans.append((None, net))
        self.a_placer = None
        return True

    def recaler(self):
        """Retrouve où on en est dans la phrase, d'après la dernière seconde du micro : au démarrage en cours
        de phrase, ou si le haut-parleur a hoqueté."""
        d = 0
        son, passe = self.ref, self.passe
        if self.debut is not None:   # un hoquet : c'est forcément tout près
            d = max(0, self.fait - len(passe) - self.debut - 12000)
            son = son[d : d + len(passe) + 24000]
        if len(son) <= len(passe):
            return False
        k, net = chercher(reduire(passe), reduire(son))
        if net < 7:
            return False
        # la demi-seconde la plus forte, comparée au son tel qu'il arrive au micro
        m = 0 if passe[:FIN] @ passe[:FIN] > passe[-FIN:] @ passe[-FIN:] else len(passe) - FIN
        if self.connu:
            i = max(0, k + m - 4000)
            bout = np.append(np.zeros(i, np.float32), filtrer(son[i : k + m + FIN + 400], self.filtre.reponse()))
            k, net = preciser(passe[m : m + FIN], bout, max(0, k + m - AVANCE))
        else:
            k, net = preciser(passe[m : m + FIN], son, k + m)
        debut = self.fait - len(passe) - (k - m) - d - (0 if self.connu else AVANCE)
        if net > 12 and (self.debut is None or abs(debut - self.debut) > 1.5):
            entier = int(np.floor(debut))
            self.ref, self.debut, self.connu = decaler(self.ref, debut - entier), entier, True
            self.bilans.append(("recalé", net))
            return True
        return False

    def reference(self, n):
        r = np.zeros(PAS, np.float32)
        for son, debut in (self.avant or (None, None)), (self.ref, self.debut):
            if son is None or debut is None:
                continue
            i = n - debut
            a, b = max(0, -i), min(PAS, len(son) - i)
            if b > a:
                r[a:b] += son[i + a : i + b]
        return r

    def entendre(self, bloc):
        """Reçoit le micro, rend le son nettoyé (parfois rien, parfois plusieurs blocs d'un coup)."""
        self.attente = np.concatenate([self.attente, bloc.astype(np.float32)])
        self.lu += len(bloc)
        if self.a_placer and not self.placer():
            return np.zeros(0, np.float32)
        sortie = []
        while len(self.attente) >= PAS:
            mic, self.attente = self.attente[:PAS], self.attente[PAS:]
            ref = self.reference(self.fait)
            self.fait += PAS
            e, y = self.filtre.passer(ref, mic)
            self.passe = np.concatenate([self.passe, mic])[-HZ:]
            em, ee = float(mic @ mic), float(e @ e)
            if self.ref is not None and (ref.any() or self.debut is None):
                self.derniers.append((em, ee))
                if len(self.derniers) >= self.patience * HZ // PAS:
                    avant, apres = np.sum(self.derniers, 0)
                    if apres > 0.5 * avant and len(self.passe) == HZ:
                        self.patience = 1 if self.recaler() else min(4, 2 * self.patience)
                    else:
                        self.patience = 1
                    self.derniers = []
            if ref.any() and not self.coupee:
                self.forces += em, ee
            if ee > em:     # estimation moins bonne que rien (son coupé net, par exemple)
                e, y = mic, np.zeros_like(y)
            sortie.append(self.filtre.finir(e, y) if self.avec_fin else e)
        return np.concatenate(sortie) if sortie else np.zeros(0, np.float32)
