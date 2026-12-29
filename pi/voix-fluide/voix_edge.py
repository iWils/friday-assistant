#!/usr/bin/env python3
"""Serveur de voix local pour le chatbot Whisplay.

Le chatbot l'appelle comme un serveur Piper (TTS_SERVER=piper-http).
Dans l'ordre : Sarah (Supertonic 3, sur le VPS, si elle est branchée), Edge TTS
(Microsoft), puis SVOX Pico, sur le Pi. Une voix en panne est réessayée en
arrière-plan et revient dès la réponse suivante. Une réponse qui a changé de
voix se termine avec la nouvelle.
"""
import asyncio
import io
import itertools
import logging
import os
import tempfile
import time
import wave

import aiohttp
import edge_tts
from aiohttp import web

VOIX = os.environ.get("VOIX", "fr-FR-EloiseNeural")
VITESSE = os.environ.get("VITESSE", "+0%")
ADRESSE = os.environ.get("ADRESSE", "127.0.0.2")
PORT = int(os.environ.get("PORT", "8805"))
VPS_URL = os.environ.get("VPS_URL", "")
VPS_JETON = os.environ.get("VPS_JETON", "")
# Durées en secondes.
DELAI_DEBUT = 10  # attente du premier son d'une réponse
DELAI_SUITE = 20  # pour les phrases suivantes, préparées pendant que la première est lue
DELAI_VPS_DEBUT = 8  # le VPS envoie la phrase d'un bloc
DELAI_VPS_SUITE = 10
DELAI_VPS_CONNEXION = 3  # VPS éteint : on passe vite à la voix suivante
DELAI_BLOCAGE = 5  # sans nouveau son, une fois la phrase commencée
REESSAIS = (2, 5, 10, 20, 40, 60)  # entre deux essais d'une voix en panne
PRECHAUFFAGES = (0, 30, 30)  # au démarrage du Pi, tant que le chatbot se charge
NOUVELLE_REPONSE = 5  # sans demande du chatbot : la réponse précédente est finie
SIMULTANEES = 2  # phrases demandées à une même voix en même temps
SANS_SILENCE = (
    "silence 1 0.02 0.3% reverse silence 1 0.02 0.3% reverse pad 0.02 0.2".split()
)

journal = logging.getLogger("voix")
taches = set()  # garde une référence aux tâches de fond


def en_fond(coroutine):
    def finie(tache):
        taches.discard(tache)
        if not tache.cancelled():
            tache.exception()

    tache = asyncio.create_task(coroutine)
    taches.add(tache)
    tache.add_done_callback(finie)
    return tache


async def lancer(*commande, entree=None):
    p = await asyncio.create_subprocess_exec(
        *commande,
        stdin=asyncio.subprocess.PIPE if entree is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    sortie, erreur = await p.communicate(entree)
    if p.returncode:
        raise RuntimeError(f"{commande[0]} : {erreur.decode(errors='replace').strip()}")
    return sortie


class Reponse:
    """Phrases d'une même réponse du chatbot, à lire avec une seule voix."""

    def __init__(self):
        self.pannes = {v: asyncio.Event() for v in VOIX_EN_LIGNE}  # voix abandonnées pour cette réponse
        self.phrases = 0
        self.en_cours = 0
        self.derniere_demande = time.monotonic()

    def finie(self):
        return not self.en_cours and time.monotonic() - self.derniere_demande > NOUVELLE_REPONSE


reponse = None
session = None


class RienADire(Exception):
    """La voix fonctionne, mais n'a rien à dire pour ce texte."""


class ReponseVps(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


class Voix:
    """Une voix en ligne, et ce qu'on sait de son état."""

    def __init__(self, nom, mp3, delai_debut, delai_suite):
        self.nom, self.mp3 = nom, mp3
        self.delai_debut, self.delai_suite = delai_debut, delai_suite
        self.disponible = True
        self.places = asyncio.Semaphore(SIMULTANEES)

    def en_panne(self, e):
        if self.disponible:
            self.disponible = False
            journal.warning("%s indisponible (%s)", self.nom, raison(e))
            en_fond(self.retrouver())

    async def retrouver(self):
        """La réessaie en arrière-plan, de moins en moins souvent, jusqu'à ce qu'elle réponde."""
        derniere = None
        for delai in itertools.chain(REESSAIS, itertools.repeat(REESSAIS[-1])):
            await asyncio.sleep(delai)
            try:
                await self.mp3("Oui.", self.delai_debut)
            except Exception as e:
                if raison(e) != derniere:
                    derniere = raison(e)
                    journal.warning("%s toujours indisponible (%s)", self.nom, derniere)
            else:
                self.disponible = True
                journal.info("%s répond de nouveau", self.nom)
                return

    async def prechauffer(self):
        """Le premier appel après le démarrage du Pi est lent : autant le faire à l'avance."""
        for delai in PRECHAUFFAGES:
            await asyncio.sleep(delai)
            debut = time.monotonic()
            try:
                await sans_silence(await self.mp3("Bonjour.", self.delai_suite))
                journal.info("%s préchauffée en %.1f s", self.nom, time.monotonic() - debut)
            except Exception as e:
                self.en_panne(e)
                return

    async def phrase(self, texte, actuelle, delai):
        """Renvoie le son, ou None s'il faut passer à la voix suivante."""
        async with self.places:
            debut = time.monotonic()
            second_essai = False
            while True:
                try:
                    return await sans_silence(await self.mp3(texte, delai))
                except Exception as e:
                    if texte_sans_son(e):
                        journal.warning("%s n'a rien dit pour ce texte (%s)", self.nom, raison(e))
                        return None
                    # Une coupure brève mérite un second essai, pas une longue attente ni un refus.
                    refus = 400 <= (getattr(e, "status", None) or 0) < 500
                    if second_essai or refus or time.monotonic() - debut > 3:
                        self.en_panne(e)
                        actuelle.pannes[self].set()
                        return None
                    second_essai = True
                    journal.warning("%s a échoué (%s), second essai", self.nom, raison(e))
                    await asyncio.sleep(0.3)


async def mp3_edge(texte, delai_debut=DELAI_DEBUT):
    mp3 = bytearray()

    async def recevoir():
        async for morceau in edge_tts.Communicate(texte, VOIX, rate=VITESSE).stream():
            if morceau["type"] == "audio":
                mp3.extend(morceau["data"])

    # Une phrase longue peut prendre du temps : seul un vrai blocage compte.
    reception = en_fond(recevoir())
    delai, recu = delai_debut, 0
    try:
        while not (await asyncio.wait({reception}, timeout=delai))[0]:
            if len(mp3) == recu:
                raise TimeoutError(f"aucun son pendant {delai} s")
            delai, recu = DELAI_BLOCAGE, len(mp3)
    finally:
        reception.cancel()  # sans attendre la fermeture de la connexion
    reception.result()
    return bytes(mp3)


async def mp3_vps(texte, delai=DELAI_VPS_DEBUT):
    global session
    if session is None:  # gardée ouverte : évite une négociation HTTPS par phrase
        session = aiohttp.ClientSession(headers={"Authorization": f"Bearer {VPS_JETON}"})
    temps = aiohttp.ClientTimeout(total=delai, connect=DELAI_VPS_CONNEXION)
    async with session.post(f"{VPS_URL}/voix", json={"text": texte}, timeout=temps, allow_redirects=False) as r:
        if r.status == 204:
            raise RienADire()
        if r.status != 200 or r.content_type != "audio/mpeg":
            raise ReponseVps(r.status)
        return await r.read()


async def sans_silence(mp3):
    with tempfile.TemporaryDirectory() as dossier:
        wav = os.path.join(dossier, "voix.wav")
        # Les voix ajoutent du silence au début et à la fin : on n'en garde qu'un souffle.
        await lancer("sox", "-t", "mp3", "-", wav, *SANS_SILENCE, entree=mp3)
        with open(wav, "rb") as f:
            return f.read()


async def voix_pico(texte):
    with tempfile.TemporaryDirectory() as dossier:
        wav = os.path.join(dossier, "voix.wav")
        await lancer("pico2wave", "-l", "fr-FR", "-w", wav, "--", texte)
        with open(wav, "rb") as f:
            return f.read()


def silence():
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(3200))
    return tampon.getvalue()


def raison(e):
    code = getattr(e, "status", None)
    return f"{type(e).__name__} : {f'code {code}' if code else str(e)[:200]}"


def texte_sans_son(e):
    """La voix fonctionne, mais n'a rien à dire pour ce texte."""
    coupure = getattr(edge_tts.exceptions, "ConnectionClosedBeforeAudio", ())
    return isinstance(e, RienADire) or (
        isinstance(e, edge_tts.exceptions.NoAudioReceived) and not isinstance(e, coupure)
    )


async def voix_en_ligne(texte, actuelle):
    """Essaie les voix dans l'ordre. Si l'une tombe, toute la réponse passe à la suivante."""
    premiere = actuelle.phrases == 1
    for voix in VOIX_EN_LIGNE:
        panne = actuelle.pannes[voix]
        if not voix.disponible:
            panne.set()
        if panne.is_set():
            continue
        phrase = en_fond(voix.phrase(texte, actuelle, voix.delai_debut if premiere else voix.delai_suite))
        secours = en_fond(panne.wait())
        await asyncio.wait({phrase, secours}, return_when=asyncio.FIRST_COMPLETED)
        wav = None if panne.is_set() else phrase.result()
        phrase.cancel()
        secours.cancel()
        if wav is not None:
            return wav, voix.nom
    return None, None


VOIX_EN_LIGNE = [Voix("Edge", mp3_edge, DELAI_DEBUT, DELAI_SUITE)]
if VPS_URL and VPS_JETON:
    VOIX_EN_LIGNE.insert(0, Voix("Sarah", mp3_vps, DELAI_VPS_DEBUT, DELAI_VPS_SUITE))


async def synthese(requete):
    global reponse
    texte = str((await requete.json()).get("text", "")).strip()
    if not any(c.isalnum() for c in texte):
        return web.Response(body=silence(), content_type="audio/wav")

    if reponse is None or reponse.finie():
        reponse = Reponse()
    actuelle = reponse
    actuelle.derniere_demande = debut = time.monotonic()
    actuelle.phrases += 1
    actuelle.en_cours += 1
    try:
        wav, nom = await voix_en_ligne(texte, actuelle)
        if wav is None:
            wav, nom = await voix_pico(texte), "Pico"
    finally:
        actuelle.en_cours -= 1
    journal.info("%s : %d caractères en %.1f s", nom, len(texte), time.monotonic() - debut)
    return web.Response(body=wav, content_type="audio/wav")


async def au_demarrage(_appli):
    for voix in VOIX_EN_LIGNE:
        en_fond(voix.prechauffer())


async def a_l_arret(_appli):
    if session is not None:
        await session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    appli = web.Application()
    appli.router.add_post("/", synthese)
    appli.on_startup.append(au_demarrage)
    appli.on_cleanup.append(a_l_arret)
    ordre = ", puis ".join(v.nom if v.nom != "Edge" else f"Edge {VOIX}" for v in VOIX_EN_LIGNE)
    journal.info("Voix : %s, puis Pico, sur http://%s:%d", ordre, ADRESSE, PORT)
    web.run_app(appli, host=ADRESSE, port=PORT, print=None, access_log=None)
