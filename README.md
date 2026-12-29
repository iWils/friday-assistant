# Friday

Le code de Friday, l'assistante vocale de poche : Raspberry Pi Zero 2 W, Whisplay HAT et PiSugar 3, avec le chatbot [whisplay-ai-chatbot](https://github.com/PiSugar/whisplay-ai-chatbot). La voix et l'écoute tournent sur un VPS.

Pour l'installer : [le guide pas à pas](docs/installation.md).

## Le matériel

| Pièce | Quantité | À savoir |
| --- | --- | --- |
| [Raspberry Pi Zero 2 WH](https://kubii.com/en/nano-computers/3455-raspberry-pi-zero-2-w-wh.html) | 1 | Le « H » veut dire que le connecteur 40 broches est déjà soudé. Le premier Zero W est trop faible |
| [Whisplay HAT](https://www.tindie.com/products/pisugar/whisplay-hat-for-raspberry-pi-zero-w2w-audio) | 1 | Écran, micros, haut-parleur et bouton. La version standard, pas le HAT+ |
| [PiSugar 3](https://www.tindie.com/products/pisugar/pisugar-3-battery-for-raspberry-pi-zero) | 1 | La batterie, 1200 mAh, livrée avec 4 vis. Elle se fixe sous le Pi, sans soudure |
| Carte microSD 32 Go | 1 | |
| Lecteur de carte microSD | 1 | Pour graver la carte depuis l'ordinateur |
| Câble et chargeur USB-C | 1 | Pour recharger la PiSugar |
| [Boîtier PiSugar](https://github.com/PiSugar/suit-cases/tree/main/pisugar3-whisplay-chatbot-fdm) | 1 | À imprimer en 3D (imprimante à filament, PLA) |
| Vis M2×3 à tête fraisée | 8 | Pour fermer le boîtier |

Les liens ont été vérifiés le 29 décembre 2026. Le Zero 2 WH était alors en rupture chez Kubii : n'importe quel revendeur convient, si c'est bien le modèle « 2 WH ».

Il faut aussi :

- **Du Wi-Fi 2,4 GHz** : celui de la box, ou le partage de connexion d'un téléphone.
- **Une clé Claude**, payante à l'usage, et **une clé Gemini**, gratuite. Le guide explique comment les créer.
- **Un VPS, facultatif**, pour la voix Sarah et l'écoute : Docker, Traefik, un nom de domaine, environ 2 Go de mémoire disponible et 7 Go de disque. Sans lui, Friday parle avec Eloise et écoute par Gemini.
- **Home Assistant, facultatif**, pour piloter la maison.

## Ce qu'il y a ici

| Dossier | Contenu |
| --- | --- |
| `pi/` | Un script d'installation numéroté par fonction, et à côté le dossier du code qu'il installe |
| `vps/` | Les deux scripts du VPS : la voix, puis l'écoute |
| `docs/` | Le guide d'installation |
| `CHANGELOG.md` | Les versions, et ce que chacune change |
| `maj.sh` | Récupère la dernière version et dit quels scripts relancer |
| `entrainement/` | Comment les modèles « Hey Friday » et la coupure à la voix ont été entraînés |
| `essais/` | Les essais faits hors du Pi |

### Les scripts du Pi

| Script | Rôle | À savoir |
| --- | --- | --- |
| `01-voix-fluide.sh` | La voix : Sarah, puis Eloise, puis Pico | À relancer après une mise à jour du chatbot |
| `02-cerveau.sh` | Le modèle Claude (`Sonnet` ou `Haiku`) | À relancer après une mise à jour du chatbot |
| `03-ecran.sh` | Le visage et ses expressions | À relancer après une mise à jour du chatbot |
| `04-personnalite.sh` | Le caractère de Friday | Relancer `05` ensuite |
| `05-infos-direct.sh` | Heure, météo, actualité, recherche | |
| `06-memoire.sh` | Les souvenirs et les conversations | |
| `07-minuteurs.sh` | Minuteurs et rappels | |
| `08-mot-eveil.sh` | « Hey Friday » | |
| `09-maison.sh` | Home Assistant et serveurs | |
| `10-dehors.sh` | Le VPN hors de la maison | Après `09` |
| `11-batterie.sh` | Mesure de la batterie, mode nuit | |
| `12-devants.sh` | Point du matin et alertes | |
| `13-ecoute.sh` | L'écoute, par le VPS | Après `08` et `vps-ecoute.sh` |
| `14-coupe.sh` | Lui couper la parole à la voix | Après `08` et `13` |

L'usage de chaque script est écrit dans ses premières lignes.

## Mettre à jour

```bash
bash ~/friday-pi/maj.sh
```

La commande récupère les changements et affiche les scripts à relancer. Rien ne s'installe tant qu'ils ne sont pas relancés.

Sur le Pi, `~/scripts` est un lien vers `~/friday-pi/pi` : `bash ~/scripts/13-ecoute.sh` marche comme avant.

## Ce qui n'est jamais ici

Les clés, les jetons, les souvenirs et les réglages restent sur chaque machine, hors du dépôt. `git pull` n'y touche pas.

| Où | Fichier | Contenu |
| --- | --- | --- |
| Pi | `~/whisplay-ai-chatbot/.env` | Clé Claude et réglages du chatbot |
| Pi | `~/whisplay-ai-chatbot/plugins/maison/.env` | Jeton Home Assistant |
| Pi | `~/voix/vps.env` | Adresse et jeton du VPS |
| Pi | `~/personnalite.txt` | Le caractère de Friday et ce qu'elle sait de l'utilisateur |
| Pi | `~/friday-memoire/` | Souvenirs et conversations |
| Pi | `~/friday-maison/`, `~/friday-minuteurs/`, `~/friday-devants/`, `~/friday-ecoute/`, `~/friday-batterie/`, `~/mot-eveil/` | Réglages et mesures |
| VPS | `~/friday-vps/.env` | Nom public, jeton, réglages Traefik |

## Modifier le code

Les règles sont dans [CONTRIBUTING.md](CONTRIBUTING.md), et ce qu'il faut faire si une clé fuit ou si le boîtier est perdu dans [SECURITY.md](SECURITY.md).

## Licence

Code sous [GPL-3.0](LICENSE), comme le chatbot de PiSugar. Les modèles de voix entraînés (`.npz`) sont réservés à un usage non commercial : voir [LICENCES-TIERS.md](LICENCES-TIERS.md).
