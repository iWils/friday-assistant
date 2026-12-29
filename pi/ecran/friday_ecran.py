"""Visage animé, textes français et couleurs de Friday pour l'écran du Whisplay HAT.

Chargé par chatbot-ui.py. Réglages dans friday_ecran.json, à côté de ce fichier.
Si ce module échoue au démarrage, chatbot-ui.py garde l'écran d'origine.
Il n'utilise pas Internet et n'enregistre rien.
"""
import json
import math
import os
import re
import sys
import time
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

L, H = 240, 120  # taille du visage
S = 2  # dessiné deux fois plus grand, puis réduit pour lisser les bords
NOIR = (0, 0, 0)
GRIS = (150, 158, 170)
BLANC = (240, 244, 250)

COULEURS = {
    "Yeux": {"parole": "#35c8ff", "reflexion": "#ffa020"},
    "Orbe": {"parole": "#ff7a2f", "reflexion": "#ffd23f"},
    "Brique": {"parole": "#ffcf20", "reflexion": "#ff9020"},
    "Terminal": {"parole": "#3dff7c", "reflexion": "#ffc83d"},
}
COMMUNES = {"ecoute": "#22e06f", "musique": "#ff4fa3", "erreur": "#ff4040"}

# état : (nombre d'images de la boucle, images par seconde)
BOUCLES = {
    "veille": (12, 2),
    "ecoute": (24, 12),
    "reflexion": (24, 12),
    "calme": (48, 12),
    "parole": (24, 12),
    "musique": (24, 12),
    "erreur": (1, 1),
}

STATUTS = {
    "starting": ("calme", "Démarrage"),
    "hello": ("calme", "Bonjour"),
    "idle": ("veille", "Friday"),
    "listening": ("ecoute", "Je t'écoute"),
    "detecting": ("ecoute", "Je t'écoute"),
    "app voice": ("ecoute", "Je t'écoute"),
    "recognizing": ("reflexion", "Je transcris"),
    "thinking": ("reflexion", "Je réfléchis"),
    "tool calling": ("reflexion", "Je cherche"),
    "answering...": ("reflexion", "Je réfléchis"),
    "answering": ("calme", "Friday"),
    "music": ("musique", "Musique"),
    "camera": ("calme", "Photo"),
    "confirm": ("calme", "Je confirme ?"),
    "error": ("erreur", "Erreur"),
}

TEXTES = [
    (r"Long Press the button to say something.*", "Maintiens le bouton pour me parler"),
    (r"Press the button to start listening\.", "Appuie sur le bouton pour me parler"),
    (r"(\(Detect level: \d+%\) )?Listening\.\.\.", ""),
    (r"Detecting voice level\.\.\.", ""),
    (r"Waiting for message\.\.\.", ""),
    (r"Music mode\. Press the button to talk\.", "Appuie sur le bouton pour me parler"),
    (r"Now playing: (.*)", r"\1"),
]

# Couleurs de LED envoyées par le chatbot, et l'état qu'elles signalent.
LED = {
    (0, 0, 0x55): "veille",
    (0, 0xFF, 0): "ecoute",
    (0xFF, 0x68, 0): "reflexion",
    (0, 0xC8, 0xA3): "reflexion",
    (0, 0, 0xFF): "parole",
    (0, 0x66, 0xAA): "musique",
}

# L'émoji du début de la réponse, ou celui d'une annonce (minuteur, point du matin, panne).
HUMEURS = {
    "joie": "😀😃😄😁😆😅😂🤣😊😍🥰😎🤩🎉❤😋🥳☀⏰",
    "triste": "😢😭😞😔😟🙁☹😕😥😿💔🪫",
    "surprise": "😮😯😲😱😳🤯😨😧🙀⚠",
    "malice": "😏😉😜😝🙃🤭😈",
}
HUMEUR = {emoji: humeur for humeur, emojis in HUMEURS.items() for emoji in emojis}
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u23E9-\u23FA\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+ ?")

JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
MOIS = ("janvier février mars avril mai juin juillet août septembre "
        "octobre novembre décembre").split()


def rvb(hexa):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def teinte(c, k):
    """k < 1 assombrit, k > 1 éclaircit vers le blanc."""
    if k <= 1:
        return tuple(int(v * k) for v in c)
    return tuple(int(v + (255 - v) * (k - 1)) for v in c)


def traduire(texte):
    for motif, remplacement in TEXTES:
        if re.fullmatch(motif, texte, re.S):
            return re.sub(motif, remplacement, texte, flags=re.S)
    return texte


def lire_humeur(texte, emoji):
    """Humeur du dernier émoji de la réponse, sinon de celui envoyé par le chatbot."""
    trouves = EMOJI.findall(texte)
    return HUMEUR.get((trouves[-1] if trouves else emoji or " ")[0], "")


def octets565(image):
    a = np.asarray(image.convert("RGB")).astype(np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.byteswap().tobytes()


def halo(image, rayon=5):
    """Ajoute une lueur, calculée en petit pour ménager le Pi."""
    petit = image.resize((L // 2, H // 2), Image.BILINEAR)
    flou = petit.filter(ImageFilter.GaussianBlur(rayon)).resize((L, H), Image.BILINEAR)
    return ImageChops.add(image, flou, scale=1.3)


def onde(p, i):
    """Mouvement de bouche irrégulier mais qui boucle, entre 0 et 1."""
    a = 2 * math.pi * p
    v = math.sin(3 * a + i) + 0.7 * math.sin(5 * a + 2.1 * i) + 0.4 * math.sin(8 * a + 0.7 * i)
    return min(1.0, abs(v) / 1.8)


def clignement(p):
    """Ouverture des yeux : 1 presque tout le temps, 0 au clignement."""
    return min(1.0, abs(p - 0.85) / 0.05)


class Dessin:
    """Raccourcis de dessin en coordonnées de l'écran."""

    def __init__(self):
        self.image = Image.new("RGB", (L * S, H * S), NOIR)
        self.d = ImageDraw.Draw(self.image)

    def rond(self, x, y, rx, ry, c):
        self.d.ellipse([(x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S], fill=c)

    def bloc(self, x, y, l, h, r, c):
        """Rectangle arrondi centré en x, y."""
        if l <= 0 or h <= 0:
            return
        r = min(r, l / 2, h / 2)
        self.d.rounded_rectangle([(x - l / 2) * S, (y - h / 2) * S, (x + l / 2) * S, (y + h / 2) * S], r * S, fill=c)

    def arc(self, x, y, rx, ry, a, b, c, e):
        self.d.arc([(x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S], a, b, fill=c, width=int(e * S))
        for angle in (a, b):  # bouts arrondis
            rad = math.radians(angle)
            self.rond(x + (rx - e / 2) * math.cos(rad), y + (ry - e / 2) * math.sin(rad), e / 2, e / 2, c)

    def cercle(self, x, y, r, c, e):
        self.d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], outline=c, width=max(1, int(e * S)))

    def trait(self, x1, y1, x2, y2, c, e):
        self.d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=c, width=max(1, int(e * S)))
        self.rond(x1, y1, e / 2, e / 2, c)
        self.rond(x2, y2, e / 2, e / 2, c)

    def forme(self, points, c):
        self.d.polygon([(x * S, y * S) for x, y in points], fill=c)

    def texte(self, x, y, t, police, c):
        self.d.text((x * S, y * S), t, font=police, fill=c, anchor="mm")

    def fini(self):
        return self.image.resize((L, H), Image.BOX)


def note(g, x, y, c):
    g.rond(x, y, 5, 4, c)
    g.trait(x + 4, y, x + 4, y - 17, c, 2)
    g.trait(x + 4, y - 17, x + 11, y - 13, c, 3)


def dormir(g, p, c, police):
    """Trois « z » qui montent."""
    for i in range(3):
        q = (p + i / 3) % 1
        g.texte(178 + 22 * q, 46 - 32 * q, "z", police[int(q * 3)], teinte(c, math.sin(math.pi * q)))


def clin(p):
    """Clin d'œil : l'œil droit reste fermé un court moment à chaque boucle."""
    return 0.2 < p < 0.42


def yeux(g, etat, humeur, p, c, police):
    cy, dx, lo, ha = 58, 42, 44, 60
    if etat == "veille":
        y = cy + 3 * math.sin(2 * math.pi * p)
        for s in (-1, 1):
            g.arc(120 + s * dx, y - 8, 22, 16, 20, 160, teinte(c, 0.7), 6)
        dormir(g, p, c, police)
    elif etat == "musique":
        y = cy + 5 * math.sin(4 * math.pi * p)
        for s in (-1, 1):
            g.arc(120 + s * dx, y + 10, 23, 24, 200, 340, c, 8)
        note(g, 24, 60 - 10 * math.sin(2 * math.pi * p), teinte(c, 0.8))
        note(g, 206, 60 + 10 * math.sin(2 * math.pi * p), teinte(c, 0.8))
    elif etat == "erreur":
        for s in (-1, 1):
            x = 120 + s * dx
            g.trait(x - 15, cy - 15, x + 15, cy + 15, c, 8)
            g.trait(x + 15, cy - 15, x - 15, cy + 15, c, 8)
    elif etat == "reflexion":
        regard = 12 * math.sin(2 * math.pi * p)
        for s in (-1, 1):
            h = 40 if s * regard > 0 else 32
            g.bloc(120 + s * dx + regard, cy - 12, lo, h, 14, c)
        for i in range(3):
            saut = max(0, math.sin(2 * math.pi * (2 * p - i / 6)))
            g.rond(104 + 16 * i, 100 - 7 * saut, 4, 4, teinte(c, 0.5 + 0.5 * saut))
    elif etat == "ecoute":
        k = 1 + 0.06 * math.sin(4 * math.pi * p)
        for s in (-1, 1):
            g.bloc(120 + s * dx, cy, lo * k, (ha + 6) * k, 17, c)
            for i in range(2):
                q = (2 * p + i / 2) % 1
                debut = -40 if s > 0 else 140
                g.arc(120 + s * 70, cy, 14 + 26 * q, 14 + 26 * q, debut, debut + 80, teinte(c, 0.8 * (1 - q)), 3)
    else:
        parle = etat == "parole"
        y = cy - 8
        ouvert = clignement(p) if not parle else 1
        for s in (-1, 1):
            x = 120 + s * dx
            if humeur == "joie":
                g.arc(x, y + 14, 23, 26, 200, 340, c, 9)
                continue
            if humeur == "surprise":
                g.rond(x, y + 6, 25, max(3, 27 * ouvert), c)
                g.arc(x, y - 19, 24, 17, 215, 325, teinte(c, 0.8), 6)
                continue
            if humeur == "malice":
                if s > 0 and clin(p):
                    g.arc(x, y + 14, 23, 20, 200, 340, c, 9)
                    continue
                g.bloc(x, y + 6, lo, max(6, 42 * ouvert), 15, c)
                if ouvert > 0.5:  # paupière mi-close, un sourcil levé
                    g.bloc(x, y - 14, lo + 6, 26, 0, NOIR)
                    g.trait(x - 21, y - 11 - 9 * (s > 0), x + 21, y - 11 - 9 * (s > 0), teinte(c, 0.8), 6)
                continue
            g.bloc(x, y, lo, max(6, (ha - 6) * ouvert), 15, c)
            if humeur == "triste" and ouvert > 0.5:
                g.forme([(x - s * 30, y - 34), (x + s * 30, y - 34), (x + s * 30, y - 4)], NOIR)
        for i in range(9):
            h = 4 + (22 * onde(p, i) * (1 - abs(i - 4) / 7) if parle else 0)
            # Au repos, la bouche se courbe avec l'humeur.
            courbe = {"joie": 7, "triste": -7, "malice": 4}.get(humeur, 0) * (1 - ((i - 4) / 4) ** 2)
            if humeur == "malice":  # sourire en coin
                courbe = 5 - 1.4 * i
            if parle:
                courbe *= 0.6
            if humeur == "surprise" and not parle:
                continue
            g.bloc(88 + 8 * i, 102 + courbe, 5, h, 2.5, teinte(c, 0.85))
        if humeur == "surprise" and not parle:
            g.cercle(120, 102, 9, teinte(c, 0.85), 4)
    return halo(g.fini())


def orbe(g, etat, humeur, p, c, police):
    cx, cy, a = 120, 60, 360 * p
    fort = {"veille": 0.35, "erreur": 0.8}.get(etat, 1)
    c2 = teinte(c, fort)
    r = 19 + 1.5 * math.sin(2 * math.pi * p)
    if etat == "parole":
        r = 17 + 7 * onde(p, 1)
        for i in range(36):
            h = 3 + 16 * onde(p, i % 9 + (i // 9) * 0.4)
            t = math.radians(10 * i)
            g.trait(cx + 36 * math.cos(t), cy + 36 * math.sin(t), cx + (36 + h) * math.cos(t), cy + (36 + h) * math.sin(t), c2, 2.5)
    else:
        tours = {"reflexion": 2, "musique": 1, "ecoute": 1}.get(etat, 0)
        base = a * tours if tours else 120 * p  # un tiers de tour suffit : trois arcs identiques
        longueur = 70 if etat == "reflexion" else 95
        for i in range(3):
            g.arc(cx, cy, 34, 34, base + 120 * i, base + 120 * i + longueur, c2, 4)
        for i in range(3):
            g.arc(cx, cy, 44, 44, -base + 120 * i, -base + 120 * i + 50, teinte(c2, 0.6), 2.5)
        for i in range(24):
            t = math.radians(15 * i)
            actif = etat == "reflexion" and (i - 24 * p) % 24 > 17
            g.rond(cx + 53 * math.cos(t), cy + 53 * math.sin(t), 1.6, 1.6, c2 if actif else teinte(c2, 0.4))
    if etat == "ecoute":
        for i in range(3):
            q = (p + i / 3) % 1
            for s in (-1, 1):
                debut = -35 if s > 0 else 145
                g.arc(cx, cy, 60 + 45 * q, 60 + 45 * q, debut, debut + 70, teinte(c, 1 - q), 3)
    if etat == "musique":
        for s in (-1, 1):
            for i in range(5):
                h = 8 + 40 * onde(p, i + 5 * (s > 0))
                g.bloc(cx + s * (68 + 10 * i), cy, 5, h, 2.5, teinte(c, 0.8))
    g.rond(cx, cy, r + 5, r + 5, teinte(c2, 0.45))
    g.rond(cx, cy, r, r, c2)
    g.rond(cx, cy, r * 0.55, r * 0.55, teinte(c2, 1.6) if fort == 1 else c2)
    if etat == "erreur":
        g.bloc(cx, cy - 4, 5, 16, 2, NOIR)
        g.rond(cx, cy + 10, 3, 3, NOIR)
    return halo(g.fini(), 6)


def brique(g, etat, humeur, p, c, police):
    jaune, ombre, encre = (255, 205, 25), (214, 160, 0), (25, 20, 15)
    y = {"musique": 3 * math.sin(4 * math.pi * p), "veille": 1.5 * math.sin(2 * math.pi * p)}.get(etat, 0)
    if etat == "ecoute":
        for s in (-1, 1):
            for i in range(2):
                q = (2 * p + i / 2) % 1
                debut = -40 if s > 0 else 140
                g.arc(120 + s * 52, 66, 12 + 26 * q, 12 + 26 * q, debut, debut + 80, teinte(c, 1 - q), 3)
    g.bloc(120, 15 + y, 46, 16, 4, ombre)
    g.bloc(120, 13 + y, 46, 12, 4, jaune)
    g.bloc(120, 66 + y, 104, 88, 20, ombre)
    g.bloc(118, 65 + y, 98, 86, 19, jaune)
    ye, x = 56 + y, 119
    if etat == "veille":
        for s in (-1, 1):
            g.arc(x + s * 21, ye, 9, 6, 15, 165, encre, 3.5)
        g.rond(x, 84 + y, 5, 4 + 2 * math.sin(2 * math.pi * p), encre)
        dormir(g, p, BLANC, police)
        return g.fini()
    if etat == "erreur":
        for s in (-1, 1):
            g.trait(x + s * 21 - 7, ye - 7, x + s * 21 + 7, ye + 7, encre, 4)
            g.trait(x + s * 21 + 7, ye - 7, x + s * 21 - 7, ye + 7, encre, 4)
        g.arc(x, 96 + y, 18, 11, 200, 340, encre, 4)
        return g.fini()
    regard = 5 * math.sin(2 * math.pi * p) if etat == "reflexion" else 0
    ouvert = clignement(p) if etat == "calme" else 1
    for s in (-1, 1):
        if etat == "musique" or humeur == "joie" or (humeur == "malice" and s > 0 and clin(p)):
            g.arc(x + s * 21, ye + 5, 9, 10, 200, 340, encre, 4)
        else:
            haut = -4 if etat == "reflexion" else 0
            taille = 1.25 if humeur == "surprise" else 1
            g.rond(x + s * 21 + regard, ye + haut, 6.5 * taille, max(1.5, 7.5 * taille * ouvert), encre)
            if ouvert > 0.6:
                g.rond(x + s * 21 + regard + 2, ye + haut - 3, 2, 2, (255, 255, 255))
        leve = {"reflexion": 6 if s > 0 else 0, "ecoute": 4}.get(etat, 0)
        leve += {"surprise": 6, "malice": 6 if s > 0 else -3}.get(humeur, 0)
        pente = 4 * s if humeur == "triste" else 0
        g.trait(x + s * 21 - 8, ye - 15 - leve - pente, x + s * 21 + 8, ye - 15 - leve + pente, encre, 3)
    if etat == "parole":
        o = onde(p, 1)
        g.bloc(x, 86 + y, 30 - 6 * o, 4 + 17 * o, 9, encre)
        if o > 0.35:
            g.rond(x, 86 + y + 6 * o, 7, 3.5 * o, (225, 70, 60))
    elif etat == "reflexion":
        g.trait(x - 10, 87 + y, x + 12, 84 + y, encre, 4)
    elif humeur == "triste":
        g.arc(x, 96 + y, 18, 11, 200, 340, encre, 4)
    elif humeur == "surprise":
        g.rond(x, 90 + y, 8, 9, encre)
    elif humeur == "malice":
        g.arc(x + 6, 76 + y, 20, 14, 25, 120, encre, 4)
    else:
        g.arc(x, 74 + y, 23, 19, 25, 155, encre, 4)
    if etat == "musique":
        g.arc(x, 62 + y, 60, 58, 195, 345, (70, 70, 80), 6)
        for s in (-1, 1):
            g.bloc(x + s * 55, 66 + y, 16, 34, 7, c)
        note(g, 30, 50 - 9 * math.sin(2 * math.pi * p), c)
        note(g, 204, 50 + 9 * math.sin(2 * math.pi * p), c)
    return g.fini()


def terminal(g, etat, humeur, p, c, police):
    grande, petite = police[4], police[3]
    n = int(p * 24)
    if etat == "veille":
        figure, commande = "(-_-)", "sleep infinity"
    elif etat == "ecoute":
        figure, commande = ("(o_o)", "(O_O)")[n // 6 % 2], "tail -f micro"
    elif etat == "reflexion":
        figure, commande = ("(o_O)", "(O_o)")[n // 12], "claude --think " + "|/-\\"[n // 2 % 4]
    elif etat == "musique":
        figure, commande = ("\\(^o^)", "(^o^)/")[n // 6 % 2], "play jazz.mp3"
    elif etat == "erreur":
        figure, commande = "(x_x)", "exit 1"
    else:
        oeil = {"joie": "^", "triste": ";", "surprise": "O", "malice": "~"}.get(humeur, "o")
        if etat == "calme" and clignement(p) < 0.6:
            oeil = "-"
        bouche = ("O" if oeil == "o" else "o") if etat == "parole" and onde(p, 1) > 0.35 else "_"
        droit = "^" if humeur == "malice" and clin(p) else oeil
        figure, commande = f"({oeil}{bouche}{droit})", "friday --parle"
    pas = 27
    x0 = 120 - pas * (len(figure) - 1) / 2
    for i, car in enumerate(figure):  # chasse fixe, quelle que soit la police
        g.texte(x0 + pas * i, 46, car, grande, c)
    ligne = "$ " + commande
    clignote = "" if n // (3 if etat == "veille" else 6) % 2 else "_"
    g.d.text((24 * S, 100 * S), ligne + clignote, font=petite, fill=teinte(c, 0.75), anchor="lm")
    image = halo(g.fini(), 3)
    lignes = Image.new("L", (L, H), 255)
    d = ImageDraw.Draw(lignes)
    for y in range(0, H, 3):
        d.line([0, y, L, y], fill=165)
    return ImageChops.multiply(image, Image.merge("RGB", [lignes] * 3))


STYLES = {"Yeux": yeux, "Orbe": orbe, "Brique": brique, "Terminal": terminal}


class Visage:
    """Dessine les images du visage et garde les dernières en mémoire."""

    def __init__(self, reglages, chemin_police):
        self.style = reglages.get("style") if reglages.get("style") in STYLES else "Yeux"
        couleurs = {**COMMUNES, **COULEURS[self.style], **(reglages.get("couleurs") or {})}
        self.couleurs = {etat: rvb(c) for etat, c in couleurs.items()}
        self.couleurs["calme"] = self.couleurs["parole"]
        self.couleurs.setdefault("veille", self.couleurs["parole"])
        self.polices = [ImageFont.truetype(chemin_police, t * S) for t in (12, 16, 21, 15, 44)]
        self.memoire = OrderedDict()

    def image(self, etat, humeur, n):
        p = n / BOUCLES[etat][0]
        return STYLES[self.style](Dessin(), etat, humeur, p, self.couleurs[etat], self.polices)

    def octets(self, etat, humeur, n):
        cle = (etat, humeur, n)
        if cle in self.memoire:
            self.memoire.move_to_end(cle)
        else:
            self.memoire[cle] = octets565(self.image(*cle))
            if len(self.memoire) > 200:  # 200 images de 57 Ko : 11 Mo au plus
                self.memoire.popitem(last=False)
        return self.memoire[cle]


def lire_reglages():
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "friday_ecran.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"[Friday] Réglages illisibles, valeurs par défaut : {e}")
        return {}


def installer(ui):
    """Renvoie la classe d'affichage de Friday, qui remplace celle de chatbot-ui.py."""
    reglages = lire_reglages()
    chemin_police = os.getenv("CUSTOM_FONT_PATH") or "NotoSansSC-Bold.ttf"
    visage = Visage(reglages, chemin_police)
    visage.image("calme", "", 0)  # en cas de problème, autant échouer ici
    extinction = float(reglages.get("eteindre_apres_s") or 0)
    ecran = ui.whisplay
    led_origine, lumiere_origine = ecran.set_rgb_fade, ecran.set_backlight
    lumiere = {"eteinte": False, "niveau": 100}

    def led(r, v, b, duration_ms=100):
        etat = LED.get((r, v, b))
        if etat == "veille":
            r, v, b = teinte(visage.couleurs["veille"], 0.25)
        elif etat:
            r, v, b = visage.couleurs[etat]
        led_origine(r, v, b, duration_ms=duration_ms)

    def retroeclairage(niveau):
        # Le chatbot envoie 100 à chaque message : ne pas rallumer pour la batterie.
        lumiere["niveau"] = niveau
        if not lumiere["eteinte"]:
            lumiere_origine(niveau)

    ecran.set_rgb_fade, ecran.set_backlight = led, retroeclairage

    class EcranFriday(ui.RenderThread):
        def __init__(self, whisplay, font_path, fps=30):
            super().__init__(whisplay, font_path, fps=12)
            police = lambda t: ImageFont.truetype(font_path, t)
            self.f_statut, self.f_heure, self.f_date, self.f_aide = police(16), police(50), police(16), police(12)
            self.zones, self.disposition = {}, None
            self.etat, self.debut = None, time.monotonic()
            self.origine_active = False

        # -- affichage par zones : seules celles qui changent sont renvoyées à l'écran
        def zone(self, nom, cle, y, hauteur, dessiner):
            if self.zones.get(nom) == cle:
                return
            self.zones[nom] = cle
            image = Image.new("RGBA", (L, hauteur), NOIR + (255,))
            dessiner(image, ImageDraw.Draw(image))
            self.whisplay.draw_image(0, y, L, hauteur, octets565(image))

        def disposer(self, nom):
            if self.disposition != nom:
                self.disposition = nom
                self.zones = {}
                self.whisplay.draw_image(0, 0, L, 280, bytes(L * 280 * 2))

        def situation(self):
            statut = (ui.current_status or "").strip()
            etat, libelle = STATUTS.get(statut.lower(), ("calme", statut))
            if etat == "calme" and time.time() < ui.current_scroll_sync_hold_until - 0.2:
                etat = "parole"
            humeur = ""
            if etat in ("calme", "parole") and statut.lower() == "answering":
                humeur = lire_humeur(ui.current_text or "", ui.current_emoji)
            return etat, humeur, libelle

        def build_main_text_lines(self, draw, text, font, max_width):
            """Coupe les lignes entre les mots ; l'original coupe au milieu."""
            if ui.TOOL_TAG_RE.search(text):
                return super().build_main_text_lines(draw, text, font, max_width)
            largeur = lambda t: sum(ui.TextUtils.get_char_size(font, car)[0] for car in t)
            lignes = []
            for paragraphe in text.split("\n"):
                ligne = ""
                for mot in paragraphe.split(" "):
                    essai = f"{ligne} {mot}" if ligne else mot
                    if largeur(essai) <= max_width:
                        ligne = essai
                        continue
                    if ligne:
                        lignes.append(ligne)
                    while largeur(mot) > max_width:  # mot plus long que l'écran
                        n = next(i for i in range(1, len(mot) + 1) if largeur(mot[:i]) > max_width)
                        lignes.append(mot[:max(1, n - 1)])
                        mot = mot[max(1, n - 1):]
                    ligne = mot
                lignes.append(ligne)
            return lignes

        def image_suivante(self):
            """Affiche l'état actuel et renvoie le délai avant l'image suivante."""
            etat, humeur, libelle = self.situation()
            if etat != self.etat:
                self.etat, self.debut = etat, time.monotonic()
            nombre, cadence = BOUCLES[etat]
            ecoule = time.monotonic() - self.debut

            eteindre = bool(extinction) and etat == "veille" and ecoule > extinction
            if eteindre != lumiere["eteinte"]:
                lumiere["eteinte"] = eteindre
                lumiere_origine(0 if eteindre else lumiere["niveau"])
            if eteindre:
                return 5

            texte = EMOJI.sub("", traduire(ui.apply_tool_placeholders(ui.current_text)))
            if etat == "veille":
                y_visage, nom = 28, "veille"
            elif texte.strip() or ui.current_music_progress is not None:
                y_visage, nom = 26, "texte"
            else:
                y_visage, nom = 76, "seul"
            self.disposer(nom)

            n = int(ecoule * cadence) % nombre
            if self.zones.get("visage") != (etat, humeur, n):
                self.zones["visage"] = (etat, humeur, n)
                self.whisplay.draw_image(0, y_visage, L, H, visage.octets(etat, humeur, n))
            self.bandeau(etat, libelle)
            defile = False
            if etat == "veille":
                self.horloge(texte)
            elif nom == "texte":
                defile = self.texte(texte)
            return 1 / 15 if defile else 1 / cadence

        def bandeau(self, etat, libelle):
            contexte = {
                "battery_level": ui.current_battery_level, "battery_color": ui.current_battery_color,
                "battery_charging": ui.current_battery_charging, "battery_font": self.battery_font,
                "status_font_size": ui.status_font_size, "network_connected": ui.current_network_connected,
                "wifi_signal_level": ui.current_wifi_signal_level, "vpn_connected": ui.current_vpn_connected,
                "rag_icon_visible": ui.current_rag_icon_visible, "image_icon_visible": ui.current_image_icon_visible,
            }

            def dessiner(image, d):
                d.text((20, 14), libelle, font=self.f_statut, fill=visage.couleurs[etat], anchor="lm")
                self.render_status_icons(d, self.build_status_icons(contexte), L)

            cle = (etat, libelle) + tuple(v for k, v in contexte.items() if k != "battery_font")
            self.zone("bandeau", cle, 0, 26, dessiner)

        def horloge(self, aide):
            t = time.localtime()
            heure = time.strftime("%H:%M", t)
            jour = "1er" if t.tm_mday == 1 else t.tm_mday
            date = f"{JOURS[t.tm_wday]} {jour} {MOIS[t.tm_mon - 1]}"
            # Après une réponse, le chatbot laisse le texte en place : seule une aide est montrée ici.
            aide = aide if aide.startswith(("Maintiens", "Appuie")) else ""

            def dessiner(image, d):
                d.text((120, 32), heure, font=self.f_heure, fill=BLANC, anchor="mm")
                d.text((120, 76), date, font=self.f_date, fill=GRIS, anchor="mm")
                d.text((120, 108), aide, font=self.f_aide, fill=teinte(GRIS, 0.7), anchor="mm")

            self.zone("horloge", (heure, date, aide), 150, 130, dessiner)

        def texte(self, texte):
            musique = ui.current_music_progress
            bas = 24 if musique is not None else 0
            hauteur = 280 - 150 - bas
            image = Image.new("RGBA", (L, hauteur), NOIR + (255,))
            defile = False
            if texte.strip():
                # Vitesse d'origine prévue pour 30 images par seconde.
                defile = self.render_main_text(image, hauteur, ImageDraw.Draw(image), texte, ui.current_scroll_speed * 2)
            cle = (texte, int(ui.current_scroll_top), hauteur)
            self.zone("texte", cle, 150, hauteur, lambda fond, d: fond.paste(image))
            if musique is not None:
                avance = min(1.0, max(0.0, musique))
                total = (ui.current_music_duration_ms or 0) // 1000
                fait = int(total * avance)

                def dessiner(fond, d):
                    d.text((20, 6), f"{fait // 60}:{fait % 60:02d}", font=self.f_aide, fill=GRIS, anchor="lm")
                    d.text((220, 6), f"{total // 60}:{total % 60:02d}", font=self.f_aide, fill=GRIS, anchor="rm")
                    d.rounded_rectangle([20, 15, 220, 19], 2, fill=(60, 60, 66))
                    if avance > 0.02:
                        d.rounded_rectangle([20, 15, 20 + 200 * avance, 19], 2, fill=visage.couleurs["musique"])

                self.zone("musique", (fait, total), 256, 24, dessiner)
            return defile

        def ecran_origine(self):
            """Photo, image, commande ou confirmation : l'affichage d'origine s'en charge."""
            return ui.camera_mode or ui.current_image_path or ui.current_terminal_text or ui.current_approval_mode

        def run(self):
            erreurs = 0
            while self.running:
                debut = time.monotonic()
                try:
                    if self.ecran_origine():
                        self.disposition, self.etat = None, None
                        if lumiere["eteinte"]:
                            lumiere["eteinte"] = False
                            lumiere_origine(lumiere["niveau"])
                        anime = self.render_frame(
                            ui.current_status, ui.current_emoji, ui.current_text, ui.current_scroll_top,
                            ui.current_battery_level, ui.current_battery_color, ui.current_battery_charging)
                        delai = 1 / 12 if anime else 1
                    else:
                        delai = self.image_suivante()
                    erreurs = 0
                except Exception as e:
                    erreurs += 1
                    if erreurs <= 3:
                        print(f"[Friday] Erreur d'affichage : {type(e).__name__}: {e}")
                    self.disposition, delai = None, 1
                self.render_event.wait(max(0.01, delai - (time.monotonic() - debut)))
                self.render_event.clear()

    print(f"[Friday] Visage {visage.style} chargé.")
    return EcranFriday
