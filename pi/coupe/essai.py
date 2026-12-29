"""Essai lancé par l'installation : Friday parle, d'abord seule, puis l'utilisateur l'appelle par-dessus.
Aucun son n'est gardé. Rend 0 si elle entend assez bien pour servir, 3 sinon."""
import select, subprocess, sys, time

import numpy as np

import coupe
from echo import HZ

APPELS = 6


def dB(x):
    return 20 * float(np.log10(max(x, 1e-6)))


class Scene:
    def __init__(self, sortie, fichiers):
        self.e, self.son = coupe.Ecoute(), coupe.ouvrir_micro()
        coupe.noter_pid()
        self.sortie, self.fichiers, self.i, self.jeu = sortie, fichiers, 0, None

    def tourner(self, duree, parler=True):
        """Fait vivre la scène ; rend (force du micro, force après nettoyage, part saturée, notes)."""
        fin, bruts, nets, notes = time.monotonic() + duree, [], [], []
        while time.monotonic() < fin or (not parler and self.jeu):
            if self.jeu and self.jeu.poll() is not None:
                self.jeu = None
            if parler and not self.jeu:
                f = self.fichiers[self.i % len(self.fichiers)]
                self.i += 1
                self.e.jouer(coupe.lire_wav(f))
                self.jeu = subprocess.Popen(["sox", "-q", f, "-t", "alsa", self.sortie], stderr=subprocess.DEVNULL)
            if not select.select([self.son.sox.stdout], [], [], 2)[0]:
                raise SystemExit("le micro ne répond plus")
            b = self.son.bloc()
            bruts.append(b)
            nets += self.e.entendre(b)
            notes += [n for _, n in self.e.appels()]
        b, n = np.concatenate(bruts).astype(np.float32), np.concatenate(nets or [np.zeros(1)]).astype(np.float32)
        # après nettoyage, on retient la demi-seconde la plus forte
        c = np.concatenate([[0.0], np.cumsum(n.astype(np.float64) ** 2)])
        fort = np.sqrt((c[HZ // 2 :] - c[: -(HZ // 2)]).max() / (HZ // 2)) if len(n) > HZ // 2 else 0.0
        return np.sqrt(np.mean(b ** 2)), fort, float(np.mean(np.abs(b) > 32000)), notes or [0.0]


def essai(args):
    sortie, fichiers = args[0], args[1:]
    s = Scene(sortie, fichiers)
    print("  Ne dis rien pendant 20 secondes : elle apprend à reconnaître sa propre voix.", flush=True)
    bruit = s.tourner(1.5, parler=False)[0]
    s.tourner(12)
    s.e.echo.forces[:] = 0
    fort, reste, sature, notes = s.tourner(8)
    s.e.appris = True
    fils = coupe.temps_des_fils
    depart, horloge, lu = fils(), time.monotonic(), s.e.echo.lu
    print(f"  Bruit de la pièce {dB(bruit):.0f} dB, sa voix {dB(fort):.0f} dB, réduite à {dB(reste):.0f} dB"
          f" ({s.e.reduction():.0f} dB de moins). Saturation {100 * sature:.1f} %. Fausse alerte la plus haute : {max(notes):.2f}.")
    s.e.garder()
    print(f"\n  Maintenant, dis « Hey Friday » par-dessus sa voix, {APPELS} fois, quand je te le demande.")
    print("  Parle comme d'habitude, à ta distance habituelle, sans crier.\n", flush=True)
    s.tourner(3)
    recus, forces = [], []
    for k in range(APPELS):
        print(f"  {k + 1}/{APPELS}  Dis « Hey Friday »...", end=" ", flush=True)
        _, net, _, notes = s.tourner(4)
        recus.append(max(notes))
        forces.append(net)
        print("entendu." if recus[-1] >= coupe.SEUIL else "pas entendu.", flush=True)
        s.tourner(1.5)
    duree = time.monotonic() - horloge
    charge = [100 * (b - a) / duree for a, b in zip(depart, fils())]
    perdu = duree - (s.e.echo.lu - lu) / HZ
    if s.jeu:
        s.jeu.kill()
    s.e.garder()
    s.son.rendre()
    coupe.oublier_pid()
    bons = sum(n >= coupe.SEUIL for n in recus)
    ta_voix = float(np.median(forces))
    volume = (f"Ta voix : {dB(ta_voix) - dB(fort):.0f} dB par rapport à la sienne" if ta_voix > 1.3 * reste
              else "Ta voix dépasse à peine ce qui reste de la sienne")
    print(f"\n  {bons} sur {APPELS}. Notes : {' '.join(f'{n:.2f}' for n in recus)} (seuil {coupe.SEUIL}). "
          f"{volume}. Retard au pire : {0.08 * s.e.retard:.1f} s.")
    print(f"  Calcul : sa voix {charge[0]:.0f} % d'un coeur, l'appel {charge[1]:.0f} %. Son perdu : {max(0, perdu):.1f} s.")
    if s.e.retard > 50 or perdu > 1:
        print("  Le Pi n'arrive pas à suivre.")
        return 3
    return 0 if bons >= 3 else 3
