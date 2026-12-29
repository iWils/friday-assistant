#!/bin/bash
# Appeler Friday à la voix, en disant « Hey Friday », sans appuyer sur le bouton.
# Usage : bash 08-mot-eveil.sh              installe et règle le chatbot
#         bash 08-mot-eveil.sh --essai      montre ce que le micro reconnaît (Ctrl+C pour finir)
#         bash 08-mot-eveil.sh --seuil 0.8  plus haut : moins de fausses alertes ; plus bas : entend mieux
#         bash 08-mot-eveil.sh --ma-voix    réapprend ta voix (2 minutes, proposé à l'installation)
#         bash 08-mot-eveil.sh --maison 60  écoute la maison 60 minutes et compte les faux réveils
#         bash 08-mot-eveil.sh --oublier    efface ce qui a été appris de ta voix et de la maison
#         bash 08-mot-eveil.sh --annuler    retire tout, le bouton redevient le seul moyen
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier ~/mot-eveil (le programme d'écoute, trois petits modèles
#     et la bibliothèque onnxruntime, environ 150 Mo) ;
#   - dans le .env du chatbot, il ajoute ou règle les lignes WAKE_WORD_ENABLED,
#     WAKE_WORD_PYTHON_PATH, WAKE_WORD_THRESHOLD, WAKE_WORD_IDLE_TIMEOUT_SEC et
#     WAKE_WORD_RECORD_MAX_SEC, et la première fois WAKE_WORD_END_KEYWORDS, les
#     mots qui terminent la discussion (copie de l'ancien fichier : .env.avant-eveil).
# Il ne touche pas au code du chatbot, et ne lit ni n'envoie aucune clé.
#
# Ce qui passe par Internet :
#   - pendant l'installation seulement : onnxruntime et numpy (pypi.org), et deux
#     modèles du projet libre openWakeWord (github.com), dont l'empreinte est vérifiée ;
#   - en veille, le micro écoute en continu mais le son reste dans la mémoire du Pi :
#     il n'est ni enregistré ni envoyé ;
#   - --ma-voix et --maison travaillent entièrement sur le Pi. Ils ne gardent aucun son,
#     seulement des listes de nombres qui servent à comparer (~/mot-eveil/voix.npz).
#     On ne peut pas les réécouter, mais elles viennent des voix entendues :
#     préviens les gens de la maison avant --maison. --oublier efface tout ;
#   - après « Hey Friday », comme après un appui sur le bouton, ta question part chez
#     Gemini (écoute) puis chez Claude. Après chaque réponse, Friday écoute encore
#     jusqu'à 20 secondes sans que tu la rappelles : ce qui se dit alors part aussi chez Gemini.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
DOSSIER="${DOSSIER:-$HOME/mot-eveil}"
ENVF="$CHATBOT/.env"
SEUIL=0.90
# Les deux formes de l'apostrophe : la transcription utilise l'une ou l'autre.
FIN="au revoir,stop,c'est tout,c’est tout,merci friday"
OWW="https://github.com/dscripka/openWakeWord/releases/download/v0.5.1"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$ENVF" ] || { echo "Fichier $ENVF introuvable."; exit 1; }

regler() { # regler CLE VALEUR : change la ligne dans .env, ou l'ajoute
  if grep -q "^$1=" "$ENVF"; then
    sed -i "s|^$1=.*|$1=$2|" "$ENVF"
  else
    [ -z "$(tail -c1 "$ENVF")" ] || echo >> "$ENVF"
    echo "$1=$2" >> "$ENVF"
  fi
}

ecoute() { # ecoute --essai|--ma-voix|--maison N : lance le programme d'écoute à la main
  [ -x "$DOSSIER/ecouter" ] || { echo "Lance d'abord : bash $0"; exit 1; }
  grep -q 'ma-voix' "$DOSSIER/ecoute.py" || { echo "Ancienne version installée. Lance d'abord : bash $0"; exit 1; }
  # Le chatbot garde le micro quand il attend l'appel : on le lui reprend le temps de l'essai.
  pkill -f "$DOSSIER/ecoute.py" 2>/dev/null && sleep 1 || true
  local s; s=$(sed -n 's/^WAKE_WORD_THRESHOLD=//p' "$ENVF" | tail -1)
  WAKE_WORD_THRESHOLD="${s:-$SEUIL}" "$DOSSIER/venv/bin/python" "$DOSSIER/ecoute.py" "$@"
}

case "${1:-}" in
  --essai)
    echo "Dis « Hey Friday » à ta façon, de près puis de loin. Ne touche pas au bouton pendant l'essai."
    ecoute --essai || true
    echo "Fin de l'essai. Pour que le chatbot reprenne le micro : sudo reboot"; exit 0 ;;
  --ma-voix) ecoute --ma-voix; echo "Redémarre le Pi : sudo reboot"; exit 0 ;;
  --maison)
    [[ "${2:-60}" =~ ^[0-9]+$ ]] || { echo "Donne un nombre de minutes, par exemple : bash $0 --maison 60"; exit 1; }
    ecoute --maison "${2:-60}"; echo "Redémarre le Pi : sudo reboot"; exit 0 ;;
  --oublier)
    rm -f "$DOSSIER/voix.npz" "$DOSSIER/voix.tmp.npz"
    echo "Voix oubliée. Redémarre le Pi : sudo reboot"; exit 0 ;;
  --seuil)
    [[ "${2:-}" =~ ^0\.[0-9]+$ ]] || { echo "Donne un nombre entre 0 et 1, par exemple : bash $0 --seuil 0.8"; exit 1; }
    regler WAKE_WORD_THRESHOLD "$2"
    echo "Seuil réglé sur $2. Redémarre le Pi : sudo reboot"; exit 0 ;;
  --annuler)
    pkill -f "$DOSSIER/ecoute.py" 2>/dev/null || true
    sed -i -E '/^WAKE_WORD_(ENABLED|PYTHON_PATH|THRESHOLD|IDLE_TIMEOUT_SEC|RECORD_MAX_SEC)=/d' "$ENVF"
    if [ -f "$DOSSIER/fin.avant" ]; then
      sed -i '/^WAKE_WORD_END_KEYWORDS=/d' "$ENVF"
      cat "$DOSSIER/fin.avant" >> "$ENVF"
    fi
    rm -rf "$DOSSIER"
    echo "Mot d'éveil retiré. Redémarre le Pi : sudo reboot"; exit 0 ;;
  "") ;;
  *) echo "Option inconnue : $1. Lis le début du script pour l'usage."; exit 1 ;;
esac

command -v sox >/dev/null || { echo "sox est introuvable : le chatbot est-il bien installé ?"; exit 1; }
mkdir -p "$DOSSIER"
echo "1/4 Bibliothèque de calcul (quelques minutes sur le Pi)..."
[ -x "$DOSSIER/venv/bin/python" ] || python3 -m venv "$DOSSIER/venv" || {
  echo "Il manque un paquet : sudo apt install -y python3-venv, puis relance ce script."; rm -rf "$DOSSIER/venv"; exit 1; }
"$DOSSIER/venv/bin/python" -m pip install -q --disable-pip-version-check --only-binary :all: "onnxruntime>=1.17,<2" "numpy>=1.24,<3"

echo "2/4 Modèles d'écoute..."
telecharger() {
  if ! echo "$2  $DOSSIER/$1" | sha256sum -c --status 2>/dev/null; then
    curl -fsSL --retry 3 -o "$DOSSIER/$1" "$OWW/$1"
    echo "$2  $DOSSIER/$1" | sha256sum -c --status || { echo "$1 ne correspond pas au fichier attendu, je m'arrête."; rm -f "$DOSSIER/$1"; exit 1; }
  fi
}
telecharger melspectrogram.onnx ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f
telecharger embedding_model.onnx 70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f

echo "3/4 Programme d'écoute..."
cp "$ICI/mot-eveil/ecoute.py" "$DOSSIER/ecoute.py"
# Le chatbot lance « python wakeword.py » ; ce relais lance notre programme à la place.
cat > "$DOSSIER/ecouter" <<FIN_RELAIS
#!/bin/bash
exec nice -n 5 "$DOSSIER/venv/bin/python" "$DOSSIER/ecoute.py"
FIN_RELAIS
chmod +x "$DOSSIER/ecouter"
# Le modèle « Hey Friday », entraîné pour ce projet : des nombres seulement, aucun code.
cp "$ICI/mot-eveil/friday.npz" "$DOSSIER/friday.npz"

echo "4/4 Vérification et réglage du chatbot..."
"$DOSSIER/venv/bin/python" - "$DOSSIER" <<'FIN_VERIF'
import sys, time
sys.path.insert(0, sys.argv[1])
import numpy as np, ecoute
d = ecoute.Detecteur()
bruit = np.random.default_rng(0).normal(0, 300, (50, ecoute.BLOC)).astype(np.int16)
debut = time.process_time()
notes = [d.note(b) for b in bruit]
charge = 100 * (time.process_time() - debut) / (50 * 0.08)
memoire = next(int(l.split()[1]) // 1024 for l in open("/proc/self/status") if l.startswith("VmRSS"))
print(f"    Mémoire : {memoire} Mo. Processeur quand quelqu'un parle : {charge:.0f} % d'un coeur sur 4, moins dans une pièce calme.")
if charge > 80:
    sys.exit("    C'est trop lourd pour ce Pi : je n'active pas le mot d'éveil.")
if max(notes) > 0.5:
    sys.exit("    Le modèle réagit à du bruit : je n'active pas le mot d'éveil.")
FIN_VERIF
[ -f "$ENVF.avant-eveil" ] || cp -p "$ENVF" "$ENVF.avant-eveil"
if [ ! -f "$DOSSIER/fin.avant" ]; then # une seule fois, pour respecter tes changements ensuite
  # Première version déjà installée : les mots d'origine sont dans la copie du .env.
  origine="$ENVF"; grep -q '^WAKE_WORD_PYTHON_PATH=' "$ENVF" && origine="$ENVF.avant-eveil"
  { grep '^WAKE_WORD_END_KEYWORDS=' "$origine" || true; } | tail -1 > "$DOSSIER/fin.avant"
  regler WAKE_WORD_END_KEYWORDS "$FIN"
fi
regler WAKE_WORD_ENABLED true
regler WAKE_WORD_PYTHON_PATH "$DOSSIER/ecouter"
# Un ancien réglage du seuil ne vaut plus rien avec ce modèle : on repart du bon, une seule fois.
if ! grep -q '^WAKE_WORD_THRESHOLD=' "$ENVF" || [ "$(cat "$DOSSIER/appel" 2>/dev/null)" != "hey friday" ]; then
  regler WAKE_WORD_THRESHOLD "$SEUIL"
  echo "hey friday" > "$DOSSIER/appel"
fi
regler WAKE_WORD_IDLE_TIMEOUT_SEC 15
regler WAKE_WORD_RECORD_MAX_SEC 20
echo
echo "Seuil : $(sed -n 's/^WAKE_WORD_THRESHOLD=//p' "$ENVF" | tail -1)"
echo "Pour finir une discussion : $(sed -n 's/^WAKE_WORD_END_KEYWORDS=//p' "$ENVF" | tail -1)"
echo "C'est installé : on l'appelle maintenant en disant « Hey Friday »."
if [ -t 0 ] && [ ! -f "$DOSSIER/voix.npz" ]; then
  echo
  read -rp "Apprendre ta voix maintenant ? Deux minutes, tout reste sur le Pi. [O/n] " rep
  case "$rep" in [nN]*) ;; *) ecoute --ma-voix || true ;; esac
fi
echo "Puis redémarre le Pi : sudo reboot"
