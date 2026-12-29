#!/bin/bash
# Couper la parole à Friday à la voix : « Hey Friday » marche aussi pendant qu'elle parle.
# Usage : bash 14-coupe.sh              essaie, puis installe si l'essai est bon (2 minutes)
#         bash 14-coupe.sh --installer  installe sans refaire l'essai
#         bash 14-coupe.sh --essai      refait seulement l'essai
#         bash 14-coupe.sh --seuil 0.8  plus bas : entend mieux ; plus haut : se coupe moins pour rien
#         bash 14-coupe.sh --annuler    retire tout, seul le bouton la coupe
#
# « Hey Friday » l'arrête et elle t'écoute. « Hey Friday, stop » l'arrête, et elle se rendort sans répondre.
# Marche aussi pendant un rappel, une alerte ou le point du matin.
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/coupe du chatbot (4 fichiers de code lisibles et un petit modèle).
#     Il ne touche ni au code du chatbot, ni à .env ;
#   - ~/mot-eveil/echo.npz garde la façon dont le boîtier déforme la voix de Friday : des nombres, aucun son.
#
# Le micro est donc ouvert pendant qu'elle parle, dans la mémoire du Pi seulement : rien n'est enregistré,
# et rien ne part sur Internet tant que « Hey Friday » n'est pas reconnu. Ce que tu dis ensuite part vers
# ton VPS, comme d'habitude. La nuit aussi, l'écoute dure le temps de ses phrases.
# À lancer après 08-mot-eveil.sh et 13-ecoute.sh.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/coupe"
EVEIL="${EVEIL:-$HOME/mot-eveil}"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

seul=non; direct=non
case "${1:-}" in
  "") ;;
  --essai) seul=oui ;;
  --installer) direct=oui ;;
  --seuil)
    [[ "${2:-}" =~ ^0\.[0-9]+$ ]] || { echo "Donne un nombre entre 0 et 1, par exemple : bash $0 --seuil 0.8"; exit 1; }
    [ -d "$MODULE" ] || { echo "Lance d'abord : bash $0"; exit 1; }
    echo "COUPE_SEUIL=$2" > "$MODULE/.env"
    echo "Seuil réglé sur $2. Redémarre le Pi : sudo reboot"; exit 0 ;;
  --annuler)
    rm -rf "$MODULE"; rm -f "$EVEIL/echo.npz" /dev/shm/friday-echo.npz
    echo "Retiré : seul le bouton lui coupe la parole. Redémarre le Pi : sudo reboot"; exit 0 ;;
  *) sed -n '3,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

grep -q 'def passer(' "$EVEIL/ecoute.py" 2>/dev/null && [ -x "$EVEIL/venv/bin/python" ] || {
  echo "Il manque le mot d'éveil ou sa mise à jour : lance d'abord 08-mot-eveil.sh, puis 13-ecoute.sh."; exit 1; }
[ -f "$CHATBOT/plugins/ecoute/micro.js" ] || { echo "Lance d'abord 13-ecoute.sh."; exit 1; }
grep -q 'exports.waitForPlaybackToStop' "$CHATBOT/dist/device/audio.js" 2>/dev/null && grep -q 'startWakeSession' "$CHATBOT/dist/core/ChatFlow.js" || {
  echo "Cette version du chatbot n'est pas compatible. Envoie-moi ce message."; exit 1; }

essai=$(mktemp -d)
arrete=non
fin() { rm -rf "$essai"; [ "$arrete" = non ] || sudo systemctl start chatbot.service || true; }
trap fin EXIT
echo "1/3 Préparation (version 3, du 26 décembre)"
if [ "$direct" = non ] && systemctl is-active --quiet chatbot.service 2>/dev/null; then
  echo "  J'arrête le chatbot le temps de l'essai."
  sudo systemctl stop chatbot.service && arrete=oui
fi
[ "$direct" = oui ] || pkill -f "$EVEIL/ecoute.py" 2>/dev/null || true
mkdir -p "$essai/module" "$essai/voix"
cp "$ICI/coupe/index.js" "$essai/module/index.js"
cp "$ICI/coupe/coupe.py" "$essai/module/coupe.py"
cp "$ICI/coupe/echo.py" "$essai/module/echo.py"
cp "$ICI/coupe/essai.py" "$essai/module/essai.py"

# Le petit modèle, entraîné pour ce projet sur des voix de synthèse : des nombres seulement, aucun code.
cp "$ICI/coupe/oreille.npz" "$essai/module/oreille.npz"
[ ! -f "$MODULE/.env" ] || cp "$MODULE/.env" "$essai/module/.env"

if [ "$direct" = non ]; then
carte=$(sed -nE 's/^ *[0-9]+ \[([^] ]*(whisplaysound|wm8960soundcard|es8389soundcard)[^] ]*) *\].*/\1/Ip' /proc/asound/cards 2>/dev/null | head -1 || true)
entree=$(sed -n 's/^ALSA_INPUT_DEVICE=//p' "$CHATBOT/.env" | tail -1)
sortie=$(sed -n 's/^ALSA_OUTPUT_DEVICE=//p' "$CHATBOT/.env" | tail -1)
if [ -z "$sortie" ]; then
  sortie="plughw:$carte,0"
  if [ "$carte" = whisplaysound ] && aplay -L 2>/dev/null | grep -Fxq playback; then sortie=playback; fi
fi

i=0
while IFS= read -r phrase; do
  i=$((i + 1)); f="$essai/voix/$i.wav"
  # la même voix que d'habitude ; Pico si elle ne répond pas
  curl -sf --max-time 40 -H 'Content-Type: application/json' --data-binary "{\"text\":\"$phrase\"}" -o "$essai/brut.wav" http://127.0.0.2:8805/ \
    || pico2wave -l fr-FR -w "$essai/brut.wav" "$phrase"
  sox -v 0.9 "$essai/brut.wav" -r 48000 -c 2 -b 16 "$f"
done <<'FIN_PHRASES'
Je vais parler un petit moment, pour apprendre à reconnaître le son de ma propre voix dans le micro.
Demain matin, le ciel sera couvert, puis le soleil reviendra dans l'après-midi, avec douze degrés au plus chaud.
Les baleines à bosse chantent pendant des heures, et leurs chants changent un peu chaque année.
Pour réussir une bonne omelette, il faut des œufs frais, un peu de beurre, et surtout ne pas trop la cuire.
La lumière met environ huit minutes pour voyager du Soleil jusqu'à la Terre.
Le train de neuf heures est supprimé, mais celui de neuf heures vingt circule normalement.
Un trou noir est si dense que même la lumière ne peut pas s'en échapper.
Tes serveurs répondent tous, et la température du salon est de vingt degrés.
FIN_PHRASES

echo "2/3 Essai (elle parle sans s'arrêter, c'est normal : pendant l'essai, elle ne se coupe pas)"
seuil=$(sed -n 's/^COUPE_SEUIL=//p' "$essai/module/.env" 2>/dev/null || true)
code=0
MOT_EVEIL_DOSSIER="$EVEIL" ALSA_INPUT_DEVICE="$entree" COUPE_SEUIL="$seuil" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  "$EVEIL/venv/bin/python" "$essai/module/coupe.py" --essai "$sortie" "$essai"/voix/*.wav || code=$?
echo
[ "$seul" = non ] || exit 0
if [ "$code" != 0 ] && [ "$code" != 3 ]; then
  echo "Le programme s'est arrêté sur une erreur (code $code) : je n'installe rien, tout reste comme avant."
  echo "Envoie-moi ce qui est affiché ici."
  exit 1
fi
if [ "$code" = 3 ]; then
  echo "Elle ne t'entend pas assez bien par-dessus sa voix : je n'installe rien, tout reste comme avant."
  echo "Envoie-moi ce qui est affiché ici, je m'en sers pour la régler."
  exit 1
fi
fi
echo "3/3 Installation"
rm -rf "$MODULE"; mkdir -p "$(dirname "$MODULE")"
rm -rf "$essai/module/__pycache__"; cp -r "$essai/module" "$MODULE"
echo "C'est installé. Redémarre le Pi : sudo reboot"
echo "Ensuite, demande-lui une longue histoire, et coupe-la : « Hey Friday, stop. »"
