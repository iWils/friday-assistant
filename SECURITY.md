# Sécurité

## Ce qui n'entre jamais dans le dépôt

- Les clés Claude et Gemini, le jeton Home Assistant, le jeton du VPS, le fichier WireGuard.
- Les souvenirs, les conversations, les enregistrements et `~/personnalite.txt`.
- Les journaux (`chatbot.log`) : ils contiennent ce qui a été dit à Friday.

`.gitignore` écarte les noms de fichiers habituels, mais ne lit pas leur contenu. Regarde `git diff --staged` avant chaque envoi.

## Une clé est partie dans le dépôt

La supprimer du fichier ne suffit pas : elle reste dans l'historique. Remplace-la tout de suite.

| Secret | Où le remplacer |
| --- | --- |
| Clé Claude | [console.anthropic.com](https://console.anthropic.com/), API Keys |
| Clé Gemini | [Google AI Studio](https://aistudio.google.com/apikey) |
| Jeton Home Assistant | Profil de l'utilisateur friday, Sécurité, puis relancer `09-maison.sh` |
| Jeton du VPS | Effacer la ligne `FRIDAY_JETON=` de `~/friday-vps/.env`, relancer `vps-voix.sh` (il en crée un autre) et `vps-ecoute.sh`, puis `01-voix-fluide.sh --sarah` sur le Pi |
| Accès WireGuard | Supprimer le client friday dans UniFi, en créer un autre, puis relancer `10-dehors.sh` |

## Le boîtier est perdu ou volé

1. Dans UniFi, supprime le client WireGuard friday.
2. Dans Home Assistant, supprime l'utilisateur friday.
3. Révoque les clés Claude et Gemini, et change le jeton du VPS.
4. Dans les « Deploy keys » de ton dépôt GitHub, supprime la clé du Pi.
5. Change le mot de passe du Wi-Fi : il est sur la carte microSD, avec les souvenirs.

## Signaler un problème

Ouvre un ticket, sans y coller de secret : il est visible de tous. Seule la dernière version est corrigée.
