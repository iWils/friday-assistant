# Guide d'installation de Friday

Les noms en majuscules, les adresses comme `192.168.1.0/24` et `voix.exemple.fr` sont des exemples : remplace-les par les tiens.

- [Vue d'ensemble](#vue-densemble)
- [Avant de commencer : les deux clés](#avant-de-commencer--les-deux-clés)
- [Installation pas à pas](#installation-pas-à-pas)
- [Utilisation et Wi-Fi en déplacement](#utilisation-et-wi-fi-en-déplacement)
- [Les scripts du Pi](#les-scripts-du-pi)
- [Le code sur GitHub](#le-code-sur-github)
- [Personnalité : Friday](#personnalité--friday)
- [Infos en direct](#infos-en-direct)
- [Visage et écran](#visage-et-écran)
- [Mémoire](#mémoire)
- [Appeler Friday sans bouton](#appeler-friday-sans-bouton)
- [Mieux entendre les questions](#mieux-entendre-les-questions)
- [Couper la parole à Friday](#couper-la-parole-à-friday)
- [Voix Sarah sur le VPS](#voix-sarah-sur-le-vps)
- [Maison et serveurs](#maison-et-serveurs)
- [Friday et la maison, depuis l'extérieur](#friday-et-la-maison-depuis-lextérieur)
- [Minuteurs et rappels](#minuteurs-et-rappels)
- [Apple Music sur les HomePod](#apple-music-sur-les-homepod)
- [Batterie et mode nuit](#batterie-et-mode-nuit)
- [Point du matin et alertes](#point-du-matin-et-alertes)
- [Sauvegarder la carte microSD](#sauvegarder-la-carte-microsd)
- [Dépannage](#dépannage)

## Vue d'ensemble

Le boîtier est un talkie-walkie relié à Claude : tu appuies sur le bouton, tu parles, il répond à voix haute. Il fonctionne avec le logiciel libre [whisplay-ai-chatbot](https://github.com/PiSugar/whisplay-ai-chatbot) de PiSugar.

| Rôle | Service | Coût |
| --- | --- | --- |
| Écoute (voix vers texte) | Gemini 3.5 Flash-Lite au départ, puis Parakeet sur ton VPS | Gratuit (offre gratuite Google AI Studio), hors prix du VPS |
| Cerveau | Claude Haiku 5.5 | Payant à l'usage, une fraction de centime par échange |
| Voix (texte vers voix) | Edge TTS, voix Microsoft au choix : Éloïse, Denise ou Henri (SVOX Pico en secours hors ligne), ou Sarah sur ton VPS | Gratuit, sans compte. L'accès n'est pas officiel : si Microsoft le coupe, Pico prend le relais |

Matériel : Raspberry Pi Zero 2 WH, Whisplay HAT (version standard, pas HAT+), batterie PiSugar 3, carte microSD 32 Go, lecteur de carte pour l'ordinateur. Le boîtier imprimé en 3D vient en dernier : [modèle officiel PiSugar](https://github.com/PiSugar/suit-cases/tree/main/pisugar3-whisplay-chatbot-fdm). La liste complète, avec les quantités et les liens, est dans le [README](../README.md#le-matériel).

La configuration de départ ([`pi/env.exemple`](../pi/env.exemple)) et les scripts viennent de ce dépôt.

## Avant de commencer : les deux clés

Ces deux clés se créent dès maintenant, avant l'arrivée du matériel. Garde-les pour toi : ne les partage avec personne.

- [ ] **Clé Gemini (gratuite)** : sur [Google AI Studio](https://aistudio.google.com/apikey), connecte-toi avec un compte Google, puis « Create API key ». Aucune carte bancaire n'est nécessaire pour l'offre gratuite.
- [ ] **Clé Claude (payante à l'usage)** : sur [console.anthropic.com](https://console.anthropic.com/), crée un compte, ajoute un petit crédit (5 € suffisent pour commencer) dans Billing, puis crée une clé dans API Keys. Ton abonnement Claude Pro ne couvre pas l'API.
- [ ] Note aussi le nom et le mot de passe de ta box Wi-Fi, et active « Maximiser la compatibilité » dans le partage de connexion de ton iPhone.

## Installation pas à pas

Compte environ une heure la première fois. PiSugar fournit une image système où tout est déjà installé, ce qui évite la compilation sur le Pi.

1. **Assembler.** La PiSugar 3 se visse sous le Pi Zero 2 WH (contacts à ressort, sans soudure). Le Whisplay HAT s'enfiche sur le connecteur GPIO, au-dessus. Ne branche rien tant que tout n'est pas en place.
2. **Télécharger l'image.** Sur la [page des versions](https://github.com/PiSugar/whisplay-ai-chatbot/releases/latest), prends `whisplay-basic.img.xz` (pas la version « plus »).
3. **Graver la carte.** Installe [Raspberry Pi Imager](https://www.raspberrypi.com/software/) sur ton ordinateur, choisis « Use custom », sélectionne l'image, puis la carte microSD. Imager ne propose pas de personnalisation pour cette image, et c'est normal : elle est déjà préréglée avec SSH activé, l'utilisateur `pi` et le mot de passe `raspberry`.
4. **Premier démarrage et Wi-Fi par Bluetooth.** Insère la carte, puis allume la PiSugar : un appui court suivi aussitôt d'un appui long, jusqu'à ce que les 4 LED s'allument une par une (un simple appui ne fait rien). Si rien ne s'allume, charge la PiSugar par son port USB-C quelques minutes. Si la LED verte du Pi reste éteinte, desserre les vis et décale légèrement la PiSugar pour que ses pointes à ressort touchent bien le Pi. Attends 2 à 3 minutes : au premier démarrage, le Pi agrandit la carte puis redémarre. Ensuite, dans l'app **PiSugar** sur iPhone (version 1.1.0 ou plus récente), ouvre la configuration Wi-Fi, choisis l'appareil `raspberrypi`, entre le code `pisugar`, puis le nom et le mot de passe de ta box. L'app affiche l'adresse IP du Pi : note-la. Autre possibilité, depuis Chrome sur ordinateur, Bluetooth activé : [pisugar.com/sugar-wifi-conf](https://www.pisugar.com/sugar-wifi-conf).
5. **Se connecter depuis l'ordinateur.** Dans PowerShell (Windows) ou Terminal (Mac) : `ssh pi@<adresse-du-pi>`, mot de passe `raspberry`. Change-le tout de suite avec la commande `passwd`.

   Garde le compte `pi` : le chatbot et ses services sont installés dans `/home/pi`. Pour un compte à ton nom, crée-en un second (`sudo adduser ton-nom` puis `sudo usermod -aG sudo ton-nom`).

   Mets ensuite tout à jour, chargeur branché sur la PiSugar (20 à 40 minutes sur un Pi Zero 2) :

   ```bash
   sudo apt update && sudo apt full-upgrade -y
   sudo reboot
   ```

   Ne lance pas `whisplay update` : l'image est figée sur une version testée du chatbot, et la commande refuse de s'exécuter (« You are not currently on a branch »). C'est normal, garde cette version.

   Si le test micro affiche « Recording could not start » et que `aplay -l` ne montre aucune carte « whisplaysound », deux causes sont possibles. Certains HAT ont la puce audio ES8389 (adresse 0x10) au lieu de la WM8960 : réinstalle alors le pilote récent, qui détecte les deux. Si le problème persiste, c'est souvent la PiSugar mal positionnée qui brouille la communication (`sudo i2cdetect -y 1` doit montrer 10 ou UU, 57 et 68) : retire-la pour tester, puis repositionne-la pointe par pointe.

   ```bash
   cd ~/Whisplay && git pull
   cd audio/whisplay-soundcard/scripts
   sudo bash install.sh
   sudo reboot
   ```

   Le logiciel de la batterie (PiSugar Power Manager) est déjà installé et réglé pour la PiSugar 3 : ne lance pas son installateur. Son interface web est sur `http://<adresse-du-pi>:8421`, avec l'identifiant `admin` et le mot de passe `admin`. Change ce mot de passe :

   ```bash
   sudo jq '.digest_auth=["admin","TON_MOT_DE_PASSE"]' /etc/pisugar-server/config.json > /tmp/ps.json
   sudo install -m 600 /tmp/ps.json /etc/pisugar-server/config.json && rm /tmp/ps.json
   sudo systemctl restart pisugar-server
   ```
6. **Installer les programmes de voix.** Edge TTS parle par Internet, SVOX Pico sert de secours hors ligne. Sur le Pi :

   ```bash
   python3 -m pip install "edge-tts>=7.4.2" --break-system-packages
   sudo apt install -y libttspico-utils
   ```
7. **Relier le Pi au dépôt**, avec la section [Le code sur GitHub](#le-code-sur-github).
8. **Copier la configuration.** Sur le Pi (cette commande remplace le `.env` en place) :

   ```bash
   cp ~/friday-pi/pi/env.exemple ~/whisplay-ai-chatbot/.env
   chmod 600 ~/whisplay-ai-chatbot/.env
   ```
9. **Mettre tes clés.** Sur le Pi : `nano ~/whisplay-ai-chatbot/.env`, remplace les deux `A_REMPLACER`, puis Ctrl+O, Entrée, Ctrl+X.
10. **Brancher la voix.** Le script règle le chatbot sur Edge TTS et corrige son découpage à chaque virgule, qui hache les réponses. Sur le Pi, avec `Eloise`, `Denise` ou `Henri` (sans prénom, la voix en place est gardée, Eloise au départ) :

    ```bash
    bash ~/scripts/01-voix-fluide.sh Eloise
    ```

    Tu dois voir quatre lignes « corrigé » et entendre « Ma nouvelle voix est prête ».
11. **Lancer.** Cette commande ajoute « AI Chatbot » au menu et le démarre à chaque allumage. Si elle propose de désactiver l'interface graphique, réponds `y`.

    ```bash
    cd ~/whisplay-ai-chatbot && bash startup.sh
    sudo reboot
    ```

    Appuie ensuite sur le bouton, parle, relâche.

## Utilisation et Wi-Fi en déplacement

Le boîtier n'a pas de 4G : il passe par le Wi-Fi 2,4 GHz, celui de ta box à la maison et celui de ton iPhone dehors.

- **Ajouter le partage de connexion de l'iPhone** : dans Réglages > Partage de connexion, active « Autoriser d'autres utilisateurs » et « Maximiser la compatibilité ». Le nom du réseau est celui de l'iPhone : évite les apostrophes et les accents. Puis, sur le Pi, avec ton nom de réseau et ton mot de passe :

  ```bash
  sudo nmcli connection add type wifi ifname wlan0 con-name iphone ssid 'NOM_DE_L_IPHONE' wifi-sec.key-mgmt wpa-psk wifi-sec.psk 'TON_MOT_DE_PASSE' connection.autoconnect-priority -1
  ```

  La box reste prioritaire à la maison. Pour tester, laisse l'écran « Partage de connexion » ouvert et lance `sudo nmcli connection up iphone` : le Terminal se fige, car le Pi change de réseau, puis le boîtier doit répondre. Pour revenir sur la box, coupe le partage et redémarre le boîtier.

  Dehors, ouvre cet écran sur l'iPhone avant d'allumer le boîtier.
- **Parler** : appui sur le bouton, tu parles, il répond. Après 5 minutes sans échange, il oublie la conversation.
- **Terminer** une conversation en écoute automatique : « au revoir », « stop » ou « c'est tout ».
- **Changer de voix** : relance `bash ~/scripts/01-voix-fluide.sh` sur le Pi avec un autre prénom. Pas besoin de redémarrer.
- **Changer de cerveau** : lance `bash ~/scripts/02-cerveau.sh Sonnet` pour des réponses plus poussées, ou `bash ~/scripts/02-cerveau.sh Haiku` pour des réponses moins chères. Redémarre ensuite le Pi. Le script adapte aussi le chatbot à ces modèles : changer seulement le nom du modèle dans le `.env` ne suffit pas. `bash ~/scripts/02-cerveau.sh --annuler` remet le code d'origine. Pour un boîtier 100 % gratuit, mets `LLM_SERVER=gemini` dans le `.env`.

## Les scripts du Pi

Les scripts sont dans `~/scripts`, numérotés dans l'ordre d'installation. Après une mise à jour ou une réinstallation du chatbot, relance les trois premiers, puis redémarre.

| Script | Rôle | À relancer après une mise à jour du chatbot |
| --- | --- | --- |
| `01-voix-fluide.sh` | Voix : Sarah si elle est branchée, sinon Eloise, puis Pico | Oui |
| `02-cerveau.sh` | Modèle Claude | Oui |
| `03-ecran.sh` | Visage et écran | Oui |
| `04-personnalite.sh` | Caractère de Friday | Non |
| `05-infos-direct.sh` | Heure, météo, actualité, recherche | Non, mais après `04-personnalite.sh` |
| `06-memoire.sh` | Souvenirs et conversations | Non |
| `07-minuteurs.sh` | Minuteurs et rappels | Non |
| `08-mot-eveil.sh` | Appel à la voix | Non |
| `09-maison.sh` | Home Assistant, serveurs, musique | Non |
| `10-dehors.sh` | Accès à la maison depuis l'extérieur | Non |
| `11-batterie.sh` | Mesure de la batterie, mode nuit | Non |
| `12-devants.sh` | Point du matin et alertes de panne | Non |
| `13-ecoute.sh` | Garde le début des phrases, transcrit en français | Non, mais après une réinstallation de 08 |
| `14-coupe.sh` | Lui couper la parole à la voix | Non |

## Le code sur GitHub

Mets d'abord ta propre copie de ce code dans un dépôt privé de ton compte GitHub, ici `TON_COMPTE/friday-pi` : les clés de lecture se créent dans un dépôt à toi. Branche chaque machine une seule fois, avant de lancer les scripts de ce guide. Ensuite, une seule commande récupère les changements.

1. **Créer une clé de lecture**, une sur le Pi et une autre sur le VPS. La commande affiche la partie publique, sans secret :

```bash
ssh-keygen -t ed25519 -N "" -C "friday-$(hostname)" -f ~/.ssh/friday-depot
cat ~/.ssh/friday-depot.pub
```

2. **L'ajouter au dépôt**, dans Settings > Deploy keys de ton dépôt : colle la ligne affichée et laisse « Allow write access » décoché. La clé ne peut alors que lire ce dépôt.
3. **Copier le dépôt**, sur chaque machine :

```bash
git clone -b main -c core.sshCommand="ssh -i ~/.ssh/friday-depot -o IdentitiesOnly=yes" git@github.com:TON_COMPTE/friday-pi.git ~/friday-pi
```

À la première connexion, réponds `yes` si l'empreinte affichée est `SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU`, celle de GitHub.

4. **Sur le Pi seulement**, faire pointer `~/scripts` vers le dépôt. L'ancien dossier est gardé à côté (sur une installation neuve, il n'existe pas : lance seulement la partie qui commence par ln) :

```bash
mv ~/scripts ~/scripts-avant-git && ln -s ~/friday-pi/pi ~/scripts
```

Les commandes de ce guide ne changent pas. Pour mettre à jour, sur le Pi comme sur le VPS :

```bash
bash ~/friday-pi/maj.sh
```

Elle affiche les nouveautés et les scripts à relancer, sans rien installer elle-même.

- **Tes réglages ne bougent pas :** clés, jetons, souvenirs et listes sont hors du dépôt.
- **Sur le VPS**, les scripts sont dans `~/friday-pi/vps`, par exemple `bash ~/friday-pi/vps/vps-voix.sh --bilan`.
- **Revenir en arrière sur le Pi :** `rm ~/scripts && mv ~/scripts-avant-git ~/scripts`.

## Personnalité : Friday

L'assistante s'appelle Friday. Elle est drôle et posée. Le script `04-personnalite.sh` installe ce texte dans le chatbot. Ce qu'elle doit savoir de toi s'ajoute dans `~/personnalite.txt`, qui reste sur le Pi.

Sur le Pi :

```bash
bash ~/scripts/04-personnalite.sh
sudo reboot
```

- **Modifier le texte :** `nano ~/personnalite.txt`, puis relancer les deux commandes du Pi.
- **Revenir à l'ancienne personnalité :** `bash ~/scripts/04-personnalite.sh --annuler`, puis `sudo reboot`.
- **Mémoire :** Friday oublie la conversation après 5 minutes de silence. Seul ce texte reste, et il est envoyé à Anthropic à chaque question : n'y mettre aucun mot de passe.

## Infos en direct

Friday donne l'heure, la météo et l'actualité, et cherche sur Internet, sans compte ni abonnement. Le script `05-infos-direct.sh` ajoute ces outils au chatbot sans modifier son code.

Sur le Pi, avec ta ville pour la météo (sans ville, le script garde celle déjà réglée, ou Paris la première fois) :

```bash
bash ~/scripts/05-infos-direct.sh "TA_VILLE"
sudo reboot
```

Le script essaie chaque outil et doit finir par « Tout fonctionne ».

| Demande | Service contacté | Ce qu'il reçoit |
| --- | --- | --- |
| Heure et date | Aucun, l'horloge du Pi suffit | Rien |
| Météo | [Open-Meteo](https://open-meteo.com/en/terms) | La ville demandée ou les coordonnées de la tienne |
| Actualité | franceinfo, ou Google Actualités pour un sujet précis | La rubrique ou le sujet |
| Recherche | DuckDuckGo (Google Actualités en secours) | Les mots cherchés |
| Lecture d'une page | Le site de la page | L'adresse de la page |

Ces sites voient aussi l'adresse Internet de ta box, comme pour toute visite. Les résultats partent ensuite chez Anthropic avec la conversation, pour que Claude rédige la réponse. Le script ne lit et n'envoie aucune clé.

DuckDuckGo bloque les recherches trop rapprochées pendant un moment. Friday se rabat alors sur les titres de Google Actualités.

- **Changer de ville :** relancer le script avec une autre ville, puis redémarrer. Si plusieurs villes portent ce nom, ajoute le département : `"TA_VILLE, TON_DEPARTEMENT"`.
- **Tout retirer :** `bash ~/scripts/05-infos-direct.sh --annuler`, puis `sudo reboot`.

## Visage et écran

Le script `03-ecran.sh` remplace l'emoji d'origine par un visage animé, met l'écran en français et affiche l'heure en veille.

Sur le Pi, avec le style de ton choix (Yeux, Orbe, Brique ou Terminal) :

```bash
bash ~/scripts/03-ecran.sh Yeux
sudo reboot
```

- Autre style : relance le script avec un autre nom, puis redémarre.
- Autre couleur : ajoute `--couleur "#ff4fa3"`. Elle colore la veille et la parole, sur l'écran et la LED. La tête du style Brique reste jaune.
- Écran éteint après deux minutes de veille : ajoute `--eteindre 120`.
- Retour à l'écran d'origine : `bash ~/scripts/03-ecran.sh --annuler`.

Le script ajoute deux fichiers et cinq lignes à `chatbot-ui.py`. Il change aussi la phrase sur les émojis dans la personnalité, puis pose quatre questions à Claude avec ta clé pour vérifier les expressions (environ un centime).

**Expressions.** Friday paraît contente, triste, surprise ou malicieuse selon sa réponse. Claude commence sa réponse par un émoji, que l'écran change en expression : il n'est ni affiché, ni lu à voix haute. Le style Orbe n'a pas d'expression.

Pour mettre à jour le visage en gardant tes réglages : `bash ~/scripts/03-ecran.sh`, sans rien d'autre, puis `sudo reboot`.

## Mémoire

Avec `06-memoire.sh`, Friday retient des faits sur toi et retrouve vos conversations des 90 derniers jours.

Sur le Pi :

```bash
bash ~/scripts/06-memoire.sh
sudo reboot
```

À la voix, dis « retiens que… », « qu'est-ce que tu sais de moi ? », « de quoi on a parlé hier ? » ou « oublie que… ».

| Pour… | Commande sur le Pi |
| --- | --- |
| Voir les souvenirs | `bash ~/scripts/06-memoire.sh --voir` |
| Voir les conversations gardées | `bash ~/scripts/06-memoire.sh --conversations` |
| Effacer le souvenir 3 | `bash ~/scripts/06-memoire.sh --effacer 3` |
| Effacer souvenirs, conversations et enregistrements audio | `bash ~/scripts/06-memoire.sh --tout-effacer` |
| Retirer la mémoire, en gardant les fichiers | `bash ~/scripts/06-memoire.sh --annuler` |

La mémoire est stockée dans `~/friday-memoire`, sur le Pi. La liste des souvenirs part chez Anthropic avec chaque question, et des extraits de conversations quand Friday fait une recherche. Anthropic supprime en principe ces données sous 30 jours, avec des exceptions ([durée de conservation](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data)).

## Appeler Friday sans bouton

Le script `08-mot-eveil.sh` permet de dire « Hey Friday » au lieu d'appuyer sur le bouton, qui continue de fonctionner. Il ne modifie pas le code du chatbot.

Sur le Pi :

```bash
bash ~/scripts/08-mot-eveil.sh
bash ~/scripts/08-mot-eveil.sh --essai
sudo reboot
```

La première commande installe, mesure la charge du processeur, puis propose d'apprendre ta voix : dix « Hey Friday », 30 secondes de parole, 20 secondes de bruits. Tout reste sur le Pi et aucun son n'est enregistré. La deuxième affiche « RECONNU » quand Friday entend l'appel ; Ctrl+C pour finir.

Dis « Hey Friday », attends le petit bip, puis pose ta question. Après une réponse, tu peux enchaîner sans la rappeler. Pour finir, dis « au revoir », « stop », « c'est tout » ou « merci Friday » : elle répond une dernière fois, puis se remet en veille. Sinon, laisse passer 20 secondes de silence. Pendant qu'elle parle, le bouton la coupe, et la voix aussi avec `14-coupe.sh` (section [Couper la parole à Friday](#couper-la-parole-à-friday)). Ces mots se changent dans le `.env`, ligne `WAKE_WORD_END_KEYWORDS`.

- **Vie privée :** en veille, le micro écoute en continu, mais le son reste dans la mémoire du Pi, sans enregistrement ni envoi. Après « Hey Friday », et jusqu'à 20 secondes après chaque réponse, ce qui se dit est écrit par ton VPS (par Gemini sans 13-ecoute.sh), puis part chez Claude.
- **Elle n'entend pas l'appel :** `bash ~/scripts/08-mot-eveil.sh --ma-voix` pour réapprendre ta voix, ou `--seuil 0.8`, puis `sudo reboot`.
- **Elle se réveille toute seule :** `bash ~/scripts/08-mot-eveil.sh --maison 60` écoute la maison une heure, compte les faux réveils et apprend à ignorer ces sons. Aucun son n'est enregistré, mais préviens les gens de la maison : leurs voix servent à fabriquer des listes de nombres, gardées sur le Pi. `--oublier` efface tout, ta voix comprise.
- **Batterie :** l'écoute permanente consomme davantage, surtout dans une pièce bruyante ou avec la télé.
- **Tout retirer :** `bash ~/scripts/08-mot-eveil.sh --annuler`, puis `sudo reboot`.

## Mieux entendre les questions

Le micro reste ouvert après « Hey Friday » : la question peut suivre d'une traite. Parakeet v3 l'écrit en français sur ton VPS, et ta voix ne va plus chez Google. Installe d'abord la [voix Sarah sur le VPS](#voix-sarah-sur-le-vps), car l'écoute reprend ses réglages.

Sur le VPS, sans aucune question à remplir :

```bash
bash ~/friday-pi/vps/vps-ecoute.sh
```

Enfin sur le Pi :

```bash
bash ~/scripts/13-ecoute.sh
sudo reboot
```

- **Si le VPS ne répond pas :** Friday te prévient avec la voix Pico, charge Kroko, un petit modèle gardé sur le Pi, puis répond à ta question. Compte jusqu'à 40 secondes la première fois, puis environ 1 seconde par phrase. Kroko rend la mémoire quand le VPS revient, ou après 10 minutes sans question. Sans Internet, ou si la mémoire manque, elle dit seulement qu'elle ne peut pas t'écouter. Pour retirer Kroko, ajoute `--sans-secours` à la commande du Pi.
- **Noms mal écrits :** `bash ~/scripts/13-ecoute.sh --mots` ouvre la liste de corrections, une par ligne : « ce qu'elle comprend = ce qu'il faut écrire ». Ctrl+O enregistre, Ctrl+X ferme.
- **Elle comprend encore mal :** `bash ~/scripts/13-ecoute.sh --bilan` montre ce qu'elle a entendu.
- **Voir l'état du VPS :** `bash ~/friday-pi/vps/vps-ecoute.sh --bilan` donne la mémoire et les dernières durées.
- **Revenir à l'écoute de Google :** `bash ~/scripts/13-ecoute.sh --annuler` sur le Pi, puis `sudo reboot`. Ensuite, `bash ~/friday-pi/vps/vps-ecoute.sh --annuler` sur le VPS.
- **Ce qui sort du Pi :** les questions, avec les deux secondes autour de « Hey Friday », vers ton VPS seulement. Il ne garde ni le son ni le texte. Si personne ne parle, rien n'est envoyé.

## Couper la parole à Friday

Le script `14-coupe.sh` permet de l'arrêter à la voix pendant qu'elle parle. Il se lance après `08-mot-eveil.sh` et `13-ecoute.sh`, et ne modifie pas le code du chatbot.

Sur le Pi :

```bash
bash ~/scripts/14-coupe.sh
```

L'essai dure environ 2 minutes. Friday parle sans s'arrêter : reste silencieux 20 secondes, puis dis « Hey Friday » à chaque signal, 6 fois. Le script s'installe seulement si elle t'entend au moins 3 fois. Pour le réinstaller sans refaire l'essai, ajoute `--installer` à la commande. Termine alors par `sudo reboot`.

- **« Hey Friday » pendant qu'elle parle :** elle s'arrête et t'écoute. Tu peux enchaîner ta question sans attendre.
- **« Hey Friday, stop » :** elle s'arrête et se rendort sans répondre. « Tais-toi », « c'est bon » et « merci » marchent aussi.
- **Rappels, alertes et point du matin :** ils se coupent de la même façon.
- **Elle ne s'arrête pas :** répète, plus près du boîtier. Dans nos essais simulés, elle entend 7 à 8 appels sur 10 quand ta voix arrive presque aussi fort que la sienne, et environ la moitié ou moins si tu es loin.
- **Régler :** `bash ~/scripts/14-coupe.sh --seuil 0.65` l'aide à mieux t'entendre, `--seuil 0.85` évite qu'elle se coupe pour rien. Le réglage de départ est 0.75. Redémarre ensuite.
- **Refaire l'essai ou retirer :** ajoute `--essai` ou `--annuler` à la commande du Pi.
- **Vie privée :** le micro est ouvert pendant qu'elle parle, dans la mémoire du Pi seulement. Rien n'est enregistré, et rien ne part vers ton VPS avant « Hey Friday ».

## Voix Sarah sur le VPS

**Facultatif.** Sarah (Supertonic 3) parle depuis ton VPS. Si le VPS ne répond pas, Friday passe à Eloise, puis à Pico, et revient à Sarah dès la réponse suivante.

Il faut un nom public, par exemple `voix.exemple.fr`, dirigé vers le VPS dans le DNS de ton nom de domaine.

Sur le VPS. Le script propose les réglages trouvés dans Traefik, installe la voix, l'essaie et affiche l'adresse et le jeton :

```bash
bash ~/friday-pi/vps/vps-voix.sh
```

Enfin sur le Pi, avec cette adresse et ce jeton :

```bash
bash ~/scripts/01-voix-fluide.sh --sarah
```

- **Le jeton est un mot de passe :** `bash ~/friday-pi/vps/vps-voix.sh --jeton` le réaffiche sur le VPS. Ne le colle pas dans une conversation.
- **Voir l'état :** `bash ~/friday-pi/vps/vps-voix.sh --bilan` donne la mémoire et les dernières durées.
- **Revenir à Eloise :** `bash ~/scripts/01-voix-fluide.sh --sans-sarah` sur le Pi, puis `bash ~/friday-pi/vps/vps-voix.sh --annuler` sur le VPS.
- **Vie privée :** le texte des réponses va sur ton VPS, qui n'en garde rien. Il ne part chez Microsoft que si Eloise prend le relais.
- **Limite :** Supertonic n'est [plus mis à jour depuis septembre 2026](https://github.com/supertone-inc/supertonic). Une copie du modèle reste sur le VPS.

**Si le script dit que l'adresse « ne mène pas » au conteneur :** Traefik ne voit peut-être pas tes conteneurs. C'est le cas si son journal contient « unable to parse docker host ». Depuis Traefik 3.6, `DOCKER_HOST` doit être une adresse complète dans son fichier compose : `tcp://dockersocket:2375`, et non `dockersocket`. Recrée ensuite Traefik avec `docker compose up -d`, puis relance `bash ~/friday-pi/vps/vps-voix.sh`.

## Maison et serveurs

Avec `09-maison.sh`, Friday lit et pilote Home Assistant, et vérifie que tes serveurs répondent. Cela marche sur le réseau de la maison ; l'accès de l'extérieur est dans la section suivante.

1. **Créer un utilisateur limité.** Dans Home Assistant : Paramètres > Personnes > Utilisateurs > Ajouter un utilisateur. Nomme-le friday, coche « Local uniquement » et laisse « Administrateur » décoché.
2. **Créer son jeton.** Dans une fenêtre de navigation privée, connecte-toi avec friday, clique sur son nom en bas à gauche, puis Sécurité > Jetons d'accès longue durée > Créer un jeton. Copie-le : il ne s'affiche qu'une fois. Ne l'envoie à personne.

Ensuite, sur le Pi. Le script demande le jeton, sans l'afficher, et refuse celui d'un administrateur :

```bash
bash ~/scripts/09-maison.sh
bash ~/scripts/09-maison.sh --appareils
bash ~/scripts/09-maison.sh --decouvrir 192.168.1.0/24
sudo reboot
```

`--appareils` montre ce que Friday peut piloter. `--decouvrir` cherche les services sur ce réseau (mets le tien, ou plusieurs à la suite) et te laisse choisir ceux à surveiller. UniFi peut signaler cette recherche comme un balayage de ports.

Si l'API du tableau de bord Traefik est ouverte sur ton réseau, `--decouvrir` propose aussi, par leur nom, les sites qu'il sert. Relancer le script après une mise à jour garde le jeton et les réglages.

| Appareils | Ce que fait Friday |
| --- | --- |
| Lumières, scènes, télés, enceintes, ventilateurs, chauffage de 15 à 24 °C | Elle agit tout de suite |
| Prises, volets, serrures, alarme | Elle demande ton « oui » à voix haute, valable 90 secondes |
| Les appareils interdits dans `reglages.txt` | Elle n'y touche jamais |

- **Changer ces règles :** `nano ~/friday-maison/reglages.txt`, pris en compte aussitôt.
- **Changer les services surveillés :** `nano ~/friday-maison/serveurs.txt`.
- **Cacher un appareil à Friday :** retire-le des appareils exposés à Assist dans Home Assistant.
- **Vie privée :** le jeton reste sur le Pi et ne sert qu'avec Home Assistant. Quand tu poses une question sur la maison, le nom et l'état des appareils concernés partent chez Anthropic, y compris les détecteurs de mouvement exposés.
- **Tout retirer :** `bash ~/scripts/09-maison.sh --annuler`, puis supprime l'utilisateur friday dans Home Assistant.

Dans `serveurs.txt`, écris une ligne par site : `Nom | https://adresse`. Un site derrière Traefik qui répond 404 comme un nom inconnu est annoncé en panne. Si 404 est sa réponse normale, ajoute `| 404` à la fin de la ligne.

## Friday et la maison, depuis l'extérieur

Avec `10-dehors.sh`, Friday joint Home Assistant et tes serveurs par le VPN WireGuard de ta passerelle UniFi. Il s'allume seul hors du Wi-Fi de la maison et s'éteint au retour. Seul ce qui va vers la maison y passe.

1. **Dans UniFi**, section VPN, crée un serveur WireGuard s'il n'y en a pas (port UDP 51820), ajoute un client nommé friday et télécharge son fichier. Il contient une clé privée : ne l'envoie à personne.
2. **Dans le Terminal du Mac**, avec le nom exact du fichier téléchargé :

```bash
scp ~/Downloads/FICHIER_UNIFI.conf pi@ADRESSE_DU_PI:friday.conf
```

Puis sur le Pi, chez toi. Pour l'essai, garde l'iPhone à côté avec l'écran « Partage de connexion » ouvert :

```bash
bash ~/scripts/10-dehors.sh ~/friday.conf
bash ~/scripts/10-dehors.sh --essai
```

Le Terminal se coupe pendant l'essai. Deux minutes après, reconnecte-toi :

```bash
bash ~/scripts/10-dehors.sh --resultat
rm ~/friday.conf
```

Le script ouvre le réseau du Wi-Fi et celui de Home Assistant, et garde ceux déjà réglés quand tu le relances. Pour en choisir d'autres : `--reseaux 192.168.1.0/24,10.0.0.0/24`. Pour les noms en .lan, l'installation note le DNS de la maison. Friday lui demande seulement les noms de `serveurs.txt`, à travers le VPN ; le DNS du Pi ne change pas. Si le VPN était déjà installé, ou si ton DNS change, lance chez toi :

```bash
bash ~/scripts/10-dehors.sh --dns
```

- **Passerelle derrière une box :** le script le signale. Redirige alors le port UDP 51820 de la box vers la passerelle, puis relance avec `--adresse IP_PUBLIQUE:51820`.
- **Boîtier perdu ou volé :** supprime le client friday dans UniFi, et son utilisateur dans Home Assistant. Le boîtier n'a alors plus accès à la maison.
- **Tout retirer :** `bash ~/scripts/10-dehors.sh --annuler`.

## Minuteurs et rappels

Avec `07-minuteurs.sh`, Friday sonne et parle d'elle-même au moment voulu.

Sur le Pi. Le script fait un essai avec Claude et te fait entendre la cloche :

```bash
bash ~/scripts/07-minuteurs.sh
sudo reboot
```

Tu peux dire par exemple « mets un minuteur de dix minutes pour les pâtes », « rappelle-moi lundi à 14 h d'appeler le dentiste », « tous les jours ouvrés à 8 h, rappelle-moi… », « combien de temps reste-t-il ? » ou « annule le minuteur ».

- **Quand ça sonne :** une cloche, puis l'annonce, jusqu'à trois fois à 20 secondes d'intervalle. Appuie sur le bouton ou parle-lui pour arrêter. Elle attend la fin de sa réponse ou de ta phrase avant de sonner.
- **Pi éteint :** rien ne sonne. Friday annonce le rappel manqué, avec son retard, au démarrage suivant.
- **Régler la cloche :** `bash ~/scripts/07-minuteurs.sh --volume faible`, `normal` ou `fort`, puis `sudo reboot`.
- **Voir la liste :** `bash ~/scripts/07-minuteurs.sh --liste`.
- **Vie privée :** la liste reste sur le Pi, mais elle est jointe à chaque question envoyée à Anthropic. La phrase annoncée part au service de voix.
- **Tout retirer :** `bash ~/scripts/07-minuteurs.sh --annuler`, puis `sudo reboot`.

## Apple Music sur les HomePod

**Facultatif.** Rien d'autre dans ce guide n'en dépend. Ces étapes n'ont pas encore été essayées avec de vrais HomePod.

Music Assistant, une appli gratuite de Home Assistant, cherche dans Apple Music et envoie le son aux HomePod par AirPlay. Friday lui parle avec le jeton qu'elle a déjà. Il faut un abonnement Apple Music, et les HomePod sur le même réseau que Home Assistant.

1. **Régler AirPlay.** Sur l'iPhone, dans l'app Maison, ouvre les réglages du domicile, puis « Enceintes et TV », et choisis « Toute personne sur le même réseau ». Sinon, tout semble marcher mais aucun son ne sort.
2. **Installer.** Dans Home Assistant : Paramètres > Appareils et services > Ajouter une intégration > Music Assistant. Laisse cochée l'option de l'application officielle (elle peut s'afficher en anglais), puis termine la configuration dans l'onglet qui s'ouvre.
3. **Ouvrir le port 8095.** Dans la page de l'application Music Assistant, onglet Configuration, section Réseau : mets 8095, enregistre et redémarre l'application. Apple en a besoin pour la connexion.
4. **Connecter Apple Music.** Ouvre `http://ADRESSE_DE_HOME_ASSISTANT:8095`, et pas le raccourci de Home Assistant. Dans les réglages, ajoute la source de musique Apple Music, puis « Authenticate with Apple Music ». Tu peux refermer le port ensuite.
5. **Vérifier les HomePod.** Toujours dans Music Assistant : Settings > Players. S'il est écrit « Pairing required », clique sur « Start setup ». Lance un titre sur chaque HomePod.
6. **Les montrer à Friday.** Dans Home Assistant : Paramètres > Assistants vocaux > entités exposées. Expose les HomePod de Music Assistant, et retire leurs doublons venus de l'intégration Apple TV, sinon Friday demandera lequel choisir. Donne-leur le nom de leur pièce.

Puis mets à jour le module de Friday.

Sur le Pi. La deuxième commande cherche sans rien lancer :

```bash
bash ~/scripts/09-maison.sh
bash ~/scripts/09-maison.sh --musique jazz
sudo reboot
```

Tu peux dire « mets du jazz dans la cuisine », « mets Daft Punk dans le bureau », puis « pause », « suivant » ou « baisse le volume à 20 ».

- **Tous les 180 jours :** la connexion à Apple Music expire. Refais l'étape 4.
- **Limites :** Apple ne prend pas officiellement en charge cette connexion. Un silence de quelques secondes est possible entre deux titres, et un compte ne joue qu'un flux à la fois.
- **Vie privée :** ce que tu demandes et les titres trouvés passent par Anthropic. Les mots cherchés partent aussi chez Apple.

## Batterie et mode nuit

Avec `11-batterie.sh`, Friday note l'état de sa batterie chaque minute et se met au repos la nuit.

Sur le Pi, avec tes heures de nuit :

```bash
bash ~/scripts/11-batterie.sh
bash ~/scripts/11-batterie.sh --nuit 23:00 07:00
sudo reboot
```

En mode nuit, dire « Hey Friday » ne l'appelle plus, et la LED de veille s'éteint. Le bouton, les minuteurs, les rappels et SSH marchent toujours. Si l'écran restait allumé en veille, le script le règle pour s'éteindre après 60 secondes, le jour aussi.

Pour mesurer l'autonomie, charge Friday, débranche-la et utilise-la normalement jusqu'à 20 ou 30 %. Ne la vide pas complètement : une coupure nette peut abîmer la carte microSD.

| Pour… | Commande sur le Pi |
| --- | --- |
| Voir l'autonomie mesurée | `bash ~/scripts/11-batterie.sh --bilan` |
| Voir ce qui fait travailler le Pi | `bash ~/scripts/11-batterie.sh --conso` |
| Éteindre l'écran après 60 s de veille (0 : jamais) | `bash ~/scripts/11-batterie.sh --ecran 60` |
| Couper la sortie HDMI, inutilisée | `bash ~/scripts/11-batterie.sh --hdmi couper` |
| Retirer le mode nuit | `bash ~/scripts/11-batterie.sh --nuit jamais` |
| Tout retirer, en gardant les mesures | `bash ~/scripts/11-batterie.sh --annuler` |

Chaque réglage demande un `sudo reboot`. Relancer `03-ecran.sh` garde l'extinction choisie ; `--eteindre 0` rallume l'écran en permanence.

Couper le HDMI a fait gagner 14 mA sur 137 sur un Pi Zero 2 W ([mesure de Kittenlabs](https://kittenlabs.de/blog/2024/09/01/extreme-pi-boot-optimization/)). Baisser la vitesse du processeur au repos n'a rien changé ([mesure de CNX Software](https://www.cnx-software.com/2021/12/09/raspberry-pi-zero-2-w-power-consumption/)) : le script n'y touche pas.

Les mesures restent sur le Pi, dans `~/friday-batterie`.

## Point du matin et alertes

Avec `12-devants.sh`, Friday donne chaque matin la météo, tes rappels du jour et l'état de tes serveurs, et prévient à voix haute quand un service tombe.

Sur le Pi :

```bash
bash ~/scripts/12-devants.sh
sudo reboot
```

Le script affiche ce que Friday dirait maintenant. Deux ou trois minutes après le redémarrage, fais-le-lui dire :

```bash
bash ~/scripts/12-devants.sh --ecouter point
bash ~/scripts/12-devants.sh --ecouter alerte
```

À la voix, dis par exemple « Fais-moi le point », « Fais-moi le point à 8 heures en semaine » ou « Coupe les alertes pendant deux heures ».

| Pour… | Commande sur le Pi |
| --- | --- |
| Changer l'heure, en semaine puis le week-end (`non` : pas de point) | `bash ~/scripts/12-devants.sh --heure 7:30 9:00` |
| Changer le début du silence du soir | `bash ~/scripts/12-devants.sh --silence 22:00` |
| Couper ou remettre les alertes de panne | `bash ~/scripts/12-devants.sh --alertes non` |
| Espacer les vérifications, en minutes | `bash ~/scripts/12-devants.sh --verifier 10` |
| Changer le seuil de l'alerte de batterie (`non` : pas d'alerte) | `bash ~/scripts/12-devants.sh --batterie 20` |
| Tout retirer, puis `sudo reboot` | `bash ~/scripts/12-devants.sh --annuler` |

Les réglages comptent dans la minute, sans redémarrer.

- **Quand elle alerte :** après quatre échecs en trois minutes, une seule fois, puis elle annonce le retour. Avec une vérification toutes les 10 minutes, une panne est annoncée au plus tard après environ 13 minutes.
- **Service instable :** après deux alertes en trois heures, elle n'en parle plus pendant trois heures.
- **La nuit :** du début du silence au point du matin, elle ne vérifie rien et ne dit rien. Une panne encore présente au réveil est dans le point.
- **Hors de la maison :** si le VPN est coupé, elle ne conclut pas à une panne. Elle a besoin du DNS noté par `10-dehors.sh --dns`.
- **Pi éteint à l'heure du point :** elle le fait au démarrage, jusqu'à trois heures après.
- **Coût :** le point et les alertes sont composés sur le Pi, sans appeler Claude. « Fais-moi le point » compte comme une question normale.
- **Vie privée :** tes coordonnées vont à Open-Meteo pour la météo, et les phrases dites au service de voix. Tes réglages, et pendant 15 minutes la dernière annonce, sont joints à tes questions envoyées à Anthropic.

**Alerte de batterie :** à 20 %, Friday demande à être branchée. Si elle ne l'est toujours pas vers 13 %, elle le redit une dernière fois, avant l'arrêt propre réglé à 10 %. La nuit, elle se tait et s'éteint proprement si la batterie se vide. Il faut `11-batterie.sh`. Pour essayer : `bash ~/scripts/12-devants.sh --ecouter batterie`.

## Sauvegarder la carte microSD

Une copie complète de la carte permet de tout remettre en place sans refaire l'installation. Fais-la sur le Mac, avec un lecteur de carte et jusqu'à 130 Go libres pour une carte de 128 Go.

1. Éteins le Pi avec `sudo poweroff`, attends que sa LED verte soit éteinte, coupe la PiSugar, puis mets la carte dans le Mac. Si le Mac propose d'initialiser la carte, choisis « Ignorer ».
2. Dans le Terminal du Mac, repère la carte par sa taille, par exemple `/dev/disk4` :

```bash
diskutil list external physical
```

Si la liste est vide, lance `diskutil list` : un lecteur intégré peut apparaître comme interne.

Remplace ensuite le `4` de la première ligne par le numéro de ta carte. La copie lit la carte sans la modifier :

```bash
N=4
diskutil unmountDisk /dev/disk$N
(umask 077; sudo dd if=/dev/rdisk$N bs=4m | gzip > ~/assistant-poche.img.gz)
gzip -t ~/assistant-poche.img.gz && echo "Archive lisible"
diskutil eject /dev/disk$N
```

Ctrl+T affiche l'avancement. La copie est complète si `dd` annonce la taille de la carte sans erreur et si « Archive lisible » s'affiche.

Ce fichier contient tes clés Gemini et Claude et tes mots de passe Wi-Fi : garde-le pour toi, idéalement sur un disque externe chiffré.

Pour restaurer, choisis ce fichier avec « Use custom » dans Raspberry Pi Imager, puis une carte au moins aussi grande. Son contenu sera effacé. Refuse toute personnalisation proposée.

## Dépannage

| Symptôme | Piste |
| --- | --- |
| Il ne comprend rien de ce que je dis | Vérifie la connexion Wi-Fi, puis la clé Gemini, ou le VPS si 13-ecoute.sh est installé. |
| Il comprend mais ne répond pas | Vérifie la clé Claude et le crédit sur la console Anthropic. |
| Il ne répond pas et le journal affiche une erreur 400 avec « thinking » | Relance 02-cerveau.sh avec Sonnet ou Haiku, puis redémarre : une mise à jour du chatbot efface la correction. |
| Silence au moment de la réponse | Regarde ce que dit le service de voix : `journalctl -u voix-edge -n 20 --no-pager -o cat`. |
| La voix est hachée, avec des blancs aux virgules | Relance `01-voix-fluide.sh` puis redémarre : une réinstallation du chatbot efface la correction. |
| La voix devient robotique | C'est Pico, la voix de secours : Edge TTS ne répond pas. La voix normale revient seule dès qu'Edge répond. Si ça dure, vérifie Internet, puis refais la première commande de l'étape 6 en ajoutant --upgrade, et relance 01-voix-fluide.sh. |
| Le Pi se fige puis redémarre avec une voix Piper | Les voix Piper « medium » demandent trop de mémoire pour le Pi Zero 2. Reste sur Edge TTS. |
| « AI Chatbot » n'est pas dans le menu | Lance la commande startup.sh de l'étape 11. |
| Invisible sur le partage iPhone | Active « Maximiser la compatibilité » sur l'iPhone. |

Pour voir ce qui se passe : `tail -f ~/whisplay-ai-chatbot/chatbot.log` sur le Pi. Ce journal contient ce que tu as dit à Friday : relis les lignes avant de les partager.
