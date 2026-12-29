#!/bin/bash
# Friday entend mieux : elle ne perd plus le début des phrases, et c'est Parakeet, sur ton VPS, qui les écrit.
# Usage : bash 13-ecoute.sh              installe ou met à jour, et essaie
#         bash 13-ecoute.sh --bilan      montre comment elle a entendu tes dernières questions
#         bash 13-ecoute.sh --mots       ouvre la liste des mots à corriger
#         bash 13-ecoute.sh --sans-secours  retire Kroko, l'écoute de secours
#         bash 13-ecoute.sh --annuler    remet l'écoute d'origine, chez Google
#
# À lancer après vps-ecoute.sh, sur le VPS. Remplace la première version, installée ou non.
#
# Ce que ce script change sur le Pi :
#   - il met le dossier plugins/ecoute dans le chatbot (5 fichiers de code lisibles), et ASR_SERVER=parakeet
#     dans son .env. Le code du chatbot ne change pas ;
#   - il ajoute à ~/mot-eveil/ecoute.py de quoi passer le micro au chatbot sans le couper ;
#   - il crée ~/friday-ecoute : les corrections, les phrases dites si le VPS ne répond pas, et Kroko
#     (150 Mo), un petit modèle qui écoute sur le Pi. Il n'est chargé en mémoire que si le VPS tombe.
#   À relancer après 08-mot-eveil.sh, si tu réinstalles une ancienne version de celui-ci.
#
# Ce qui sort du Pi : tes questions, vers ton VPS et nulle part ailleurs. S'il ne répond pas, Kroko
# prend le relais sur le Pi, sans rien envoyer. Ta voix ne part plus chez Google.
# Téléchargé une seule fois : Kroko (GitHub, 57 Mo) et sherpa-onnx (PyPI, 19 Mo).
# Le chatbot garde tes questions sur la carte (data/recordings). Ce module n'en laisse que 30 des siennes.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/ecoute"
DOSSIER="$HOME/friday-ecoute"
EVEIL="${EVEIL:-$HOME/mot-eveil}"
VPS="$HOME/voix/vps.env"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }
regler() { sed -i "s|^$1=.*|$1=$2|" "$CHATBOT/.env"; }

bilan() {
  python3 - "$CHATBOT" <<'FIN_BILAN'
import collections, pathlib, re, sys
racine = pathlib.Path(sys.argv[1])
try:
    with open(racine / "chatbot.log", "rb") as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 8_000_000))
        lignes = f.read().decode("utf-8", "replace").splitlines()
except OSError:
    lignes = []
trouve = lambda motif: [m for l in lignes if (m := re.search(motif, l))]
niveaux = [int(m[1]) for m in trouve(r"voiceDetectLevel=(\d+)%")]
sons = [p.stat().st_size for p in (racine / "data/recordings").glob("user-*.mp3")]
if sons: print("Écoute d'origine :")
if sons: print(f"  {len(sons)} enregistrements, dont {sum(s < 1500 for s in sons)} vides ou presque")
if niveaux:
    print(f"  seuil de départ entre {min(niveaux)} et {max(niveaux)} % ; {sum(n > 3 for n in niveaux)} fois sur {len(niveaux)} au-dessus de 3 %")
print(f"  {len(trouve('sox FAIL|Device or resource busy'))} fois où le micro était occupé ou en panne")
neuf = trouve(r"\[ecoute\] (.*)")
if neuf:
    print("Nouvelle écoute :")
    print(f"  {len(trouve(r'phrase de [0-9.]+ s'))} phrases, dont {len(trouve('sans coupure après'))} juste après l'appel, et {len(trouve('personne n.a parlé'))} silences")
    for l, n in collections.Counter(re.sub(r" : [0-9.]+ s$", " : réponses", m[1]) for m in neuf if re.match("gemini|parakeet|kroko|secours|VPS", m[1])).most_common(5):
        print(f"  {n} x {l}")
    for m in neuf[-4:]:
        print(f"    {m[1]}")
print("Les 8 dernières phrases comprises (efface ce que tu ne veux pas m'envoyer) :")
for m in trouve(r"Audio recognized result: ?(.*)")[-8:]:
    print(f"  « {m[1]} »")
FIN_BILAN
}

case "${1:-}" in
  "") ;;
  --bilan) bilan; exit 0 ;;
  --mots)
    [ -f "$DOSSIER/corrections.txt" ] || { echo "Lance d'abord : bash $0"; exit 1; }
    nano "$DOSSIER/corrections.txt"; echo "Friday en tient compte dès la prochaine question."; exit 0 ;;
  --sans-secours)
    rm -rf "$DOSSIER/kroko"
    echo "Kroko est retiré. Si le VPS ne répond pas, Friday te le dit. Pas besoin de redémarrer."; exit 0 ;;
  --annuler)
    echo "L'écoute d'origine envoie ta voix à Google (Gemini)."
    read -r -p "Pour la remettre quand même, tape oui : " rep || true
    [ "${rep:-}" = oui ] || { echo "Rien n'a changé."; exit 0; }
    rm -rf "$MODULE" "$DOSSIER/kroko"; regler ASR_SERVER gemini
    echo "Écoute d'origine remise. Tes corrections restent dans $DOSSIER. Redémarre le Pi : sudo reboot"; exit 0 ;;
  *) sed -n '3,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

grep -qE '^ASR_SERVER=(gemini|parakeet)$' "$CHATBOT/.env" || { echo "Je ne reconnais pas le réglage ASR_SERVER du .env. Envoie-moi ce message."; exit 1; }
grep -q 'recordAudioManually' "$CHATBOT/dist/device/audio.js" 2>/dev/null && grep -q 'playWakeupChime' "$CHATBOT/dist/device/audio.js" || {
  echo "Cette version du chatbot n'est pas compatible. Envoie-moi ce message."; exit 1; }
command -v pico2wave >/dev/null || { echo "Pico manque : sudo apt install -y libttspico-utils"; exit 1; }

echo "1/5 Le VPS"
neuf=non
if [ -f "$VPS" ]; then
  VPS_URL="$(sed -n 's/^VPS_URL=//p' "$VPS")"; VPS_JETON="$(sed -n 's/^VPS_JETON=//p' "$VPS")"
else # mêmes questions que 01-voix-fluide.sh --sarah
  echo "  Sur le VPS, « bash vps-voix.sh --jeton » affiche les deux réponses."
  read -r -p "  Adresse du VPS (https://...) : " VPS_URL
  VPS_URL="${VPS_URL%/}"; VPS_URL="${VPS_URL%/voix}"; VPS_URL="${VPS_URL%/ecoute}"
  [[ "$VPS_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || { echo "Il faut une adresse comme https://friday.mondomaine.fr"; exit 1; }
  read -r -s -p "  Jeton (il ne s'affiche pas) : " VPS_JETON; echo
  [[ "$VPS_JETON" =~ ^[0-9a-f]{64}$ ]] || { echo "Ce jeton n'est pas complet : 64 caractères attendus, ${#VPS_JETON} reçus."; exit 1; }
  neuf=oui
fi
code="$(printf 'header = "Authorization: Bearer %s"\n' "$VPS_JETON" | curl -s --max-time 15 -K - -o /dev/null -w '%{http_code}' "$VPS_URL/ecoute" || true)"
case "$code" in
  200) echo "  Il reconnaît le Pi." ;;
  401) echo "Le VPS refuse ce jeton. Rien n'a changé."; exit 1 ;;
  404) echo "L'écoute n'est pas encore sur le VPS. Lance d'abord vps-ecoute.sh là-bas. Rien n'a changé."; exit 1 ;;
  *) echo "Le VPS ne répond pas comme prévu à $VPS_URL/ecoute (réponse $code). Rien n'a changé."; exit 1 ;;
esac
if [ "$neuf" = oui ]; then
  mkdir -p "$(dirname "$VPS")"
  (umask 077; printf 'VPS_URL=%s\nVPS_JETON=%s\n' "$VPS_URL" "$VPS_JETON" > "$VPS.neuf")
  mv "$VPS.neuf" "$VPS"
fi

echo "2/5 Le micro et le haut-parleur ensemble"
pkill -f "$EVEIL/ecoute.py" 2>/dev/null || true
sleep 1
carte=$(sed -nE 's/^ *[0-9]+ \[([^] ]*(whisplaysound|wm8960soundcard|es8389soundcard)[^] ]*) *\].*/\1/Ip' /proc/asound/cards 2>/dev/null | head -1 || true)
entree=$(sed -n 's/^ALSA_INPUT_DEVICE=//p' "$CHATBOT/.env" | tail -1); entree="${entree:-hw:$carte,0}"
sortie=$(sed -n 's/^ALSA_OUTPUT_DEVICE=//p' "$CHATBOT/.env" | tail -1)
if [ -z "$sortie" ]; then
  sortie="plughw:$carte,0"
  if [ "$carte" = whisplaysound ] && aplay -L 2>/dev/null | grep -Fxq playback; then sortie=playback; fi
fi
essai=$(mktemp -d); trap 'rm -rf "$essai"' EXIT
(timeout -s INT 6 sox -q -t alsa "$entree" -r 16000 -c 1 "$essai/micro.wav" trim 0 2.5 2>"$essai/micro.txt" || true) &
sleep 1
bip=oui
timeout 4 sox -q -n -r 48000 -c 2 -t alsa "$sortie" synth 0.3 sine 720-1320 vol 0.35 fade q 0.02 0.30 0.08 gain -30 2>"$essai/bip.txt" || bip=non
wait
duree=$(soxi -D "$essai/micro.wav" 2>/dev/null | cut -d. -f1 || true)
if [ "${duree:-0}" -lt 2 ]; then
  echo "  Le micro n'a pas répondu : $(tail -1 "$essai/micro.txt")"
  echo "  Rien n'a changé. Redémarre le Pi (sudo reboot), relance ce script, et envoie-moi ce message si ça recommence."
  exit 1
elif [ "$bip" = non ]; then
  echo "  Le micro marche, mais pas en même temps que le haut-parleur : elle ne fera pas de bip après l'appel."
else
  echo "  Les deux marchent ensemble."
fi

echo "3/5 Essai de Parakeet, avec une phrase dite par Pico"
mkdir -p "$DOSSIER" "$essai/module"
MODULE_FINAL="$MODULE"; MODULE="$essai/module"
cp "$ICI/ecoute/index.js" "$MODULE/index.js"
cp "$ICI/ecoute/micro.js" "$MODULE/micro.js"
cp "$ICI/ecoute/oreille.js" "$MODULE/oreille.js"
cp "$ICI/ecoute/transcrire.js" "$MODULE/transcrire.js"
cp "$ICI/ecoute/secours.js" "$MODULE/secours.js"

MODULE="$MODULE_FINAL"
[ "$bip" = oui ] || echo "ECOUTE_BIP=non" > "$essai/module/.env"
if [ ! -f "$DOSSIER/corrections.txt" ]; then cat > "$DOSSIER/corrections.txt" <<'FIN_MOTS'
# Quand Friday entend mal un nom : ce qu'elle a compris = ce qu'il fallait écrire. Un par ligne.
# « bash 13-ecoute.sh --bilan » montre ses dernières phrases. Évite de corriger un mot courant tout seul.
conteneur trafic = conteneur Traefik
très fic = Traefik
homassistant = Home Assistant
Rome Assistant = Home Assistant
proxmos = Proxmox
proxmo = Proxmox
FIN_MOTS
fi
pico2wave -l fr-FR -w "$DOSSIER/panne.wav" "Je ne peux pas t'écouter, mon serveur ne répond pas."
pico2wave -l fr-FR -w "$DOSSIER/attente.wav" "Mon serveur ne répond pas. Je me prépare à t'écouter toute seule, ça prend moins d'une minute."
pico2wave -l fr-FR -w "$essai/phrase.wav" "Est-ce que Grafana et Home Assistant fonctionnent bien ce matin ?"
node -e '
const { transcrire } = require(process.argv[1] + "/transcrire.js");
transcrire(require("fs").readFileSync(process.argv[2]), process.argv[3]).then((t) => {
  console.log(`  Dit : « Est-ce que Grafana et Home Assistant fonctionnent bien ce matin ? »\n  Compris : « ${t} »`);
  process.exit(t ? 0 : 1);
}).catch((e) => { console.log(`  Échec : ${e.message}`); process.exit(1); });' "$essai/module" "$essai/phrase.wav" "$DOSSIER/corrections.txt" || {
  echo "L'essai n'a pas abouti. Rien n'a changé. Envoie-moi ce qui est affiché ici."; exit 1; }

echo "4/5 Installation"
if [ -f "$EVEIL/ecoute.py" ]; then
  python3 "$ICI/ecoute/suite.py" "$EVEIL/ecoute.py"
else
  echo "  Mot d'éveil absent : seul le bouton sert."
fi
rm -rf "$MODULE"
mkdir -p "$(dirname "$MODULE")"
cp -r "$essai/module" "$MODULE"
regler ASR_SERVER parakeet
echo "  Fait."

echo "5/5 Kroko, l'écoute de secours"
K="$DOSSIER/kroko"
URL="${KROKO_URL:-https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-fr-kroko-2025-08-06.tar.bz2}"
SHA=e6ffd3dc43725cd6c8137b05c739f15607d0df946b9b90eb141e10059efca024
libre() { awk '/^MemAvailable/{print int($2/1024)}' /proc/meminfo; }
surveiller() { # arrête le programme $1 si la mémoire du Pi devient trop juste
  while kill -0 "$1" 2>/dev/null; do
    [ "$(libre)" -ge "${PLANCHER:-40}" ] || { kill -9 "$1" || true; touch "$essai/memoire"; }
    sleep 0.3
  done
  wait "$1"
} 2>/dev/null
installer_kroko() {
  local py="$EVEIL/venv/bin/python" paquets=(sherpa-onnx==2.0.4)
  [ -x "$py" ] || py="$(command -v python3)"
  [ "$(df -Pm "$HOME" | awk 'NR==2{print $4}')" -ge 600 ] || { echo "  Il faut 600 Mo libres sur la carte."; return 1; }
  rm -rf "$K.neuf"; mkdir -p "$K.neuf/modele" "$K.neuf/tmp"
  echo "  Téléchargement..."
  curl -fsSL -o "$K.neuf/m.tar.bz2" "$URL" || return 1
  echo "$SHA  $K.neuf/m.tar.bz2" | sha256sum -c --status || { echo "  Le modèle téléchargé n'est pas celui attendu."; return 1; }
  "$py" -c "import numpy" 2>/dev/null || paquets+=(numpy)
  TMPDIR="$K.neuf/tmp" "$py" -m pip install -q --no-cache-dir --disable-pip-version-check --only-binary :all: --target "$K.neuf/py" "${paquets[@]}" || return 1
  "$py" - "$K.neuf" <<'FIN_TAR' || return 1
import os, sys, tarfile
t = sys.argv[1]
with tarfile.open(f"{t}/m.tar.bz2", "r|bz2") as a:
    for m in a:
        nom = os.path.basename(m.name)
        if nom in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt"):
            with open(f"{t}/modele/{nom}", "wb") as f:
                e = a.extractfile(m)
                while b := e.read(1 << 20):
                    f.write(b)
FIN_TAR
  rm -rf "$K.neuf/m.tar.bz2" "$K.neuf/tmp"
  rm -rf "$K"; mv "$K.neuf" "$K"
}
essayer_kroko() { # rend la phrase comprise, ou rien
  python3 -c 'import struct, sys; d = open(sys.argv[1], "rb").read(); sys.stdout.buffer.write(struct.pack("<I", len(d)) + d)' "$essai/phrase.wav" > "$essai/demande"
  "$K/lancer" < "$essai/demande" > "$essai/kroko.txt" 2> "$essai/kroko.err" &
  surveiller $! || true
  python3 - "$essai/kroko.txt" <<'FIN_LIRE'
import json, sys
for l in open(sys.argv[1]):
    if l.startswith("{"): print(json.loads(l)["texte"])
FIN_LIRE
}
kroko=oui
if [ ! -f "$K/modele/tokens.txt" ] || [ ! -d "$K/py/sherpa_onnx" ]; then installer_kroko || kroko=non; fi
rm -rf "$K.neuf"
if [ "$kroko" = oui ]; then
  py="$EVEIL/venv/bin/python"; [ -x "$py" ] || py="$(command -v python3)"
  cp "$ICI/ecoute/secours.py" "$K/secours.py"
  printf '#!/bin/bash\nPYTHONPATH="%s/py" exec nice -n 5 "%s" "%s/secours.py"\n' "$K" "$py" "$K" > "$K/lancer"
  chmod +x "$K/lancer"
  # Le chatbot prend beaucoup de mémoire : on l'arrête le temps de préparer et d'essayer Kroko.
  arrete=non
  if systemctl is-active --quiet chatbot.service 2>/dev/null; then sudo systemctl stop chatbot.service && arrete=oui; fi
  # Une version préparée du modèle se charge deux fois plus vite. Elle dépend du processeur, d'où ce passage sur le Pi.
  if [ ! -f "$K/modele/prepare" ] && "$py" -c "import onnxruntime" 2>/dev/null; then
    echo "  Préparation du modèle (une minute environ)..."
    "$py" - "$K/modele" 2>/dev/null <<'FIN_PREPARER' &
import sys
import onnxruntime as o
d = sys.argv[1]
r = o.SessionOptions()
r.graph_optimization_level = o.GraphOptimizationLevel.ORT_ENABLE_EXTENDED
r.enable_cpu_mem_arena = False
r.log_severity_level = 3
r.optimized_model_filepath = f"{d}/encoder.neuf"
o.InferenceSession(f"{d}/encoder.onnx", r, providers=["CPUExecutionProvider"])
FIN_PREPARER
    if surveiller $! && [ -s "$K/modele/encoder.neuf" ]; then
      mv "$K/modele/encoder.onnx" "$K/modele/encoder.origine"; mv "$K/modele/encoder.neuf" "$K/modele/encoder.onnx"
      if [ -n "$(essayer_kroko)" ]; then touch "$K/modele/prepare"; rm -f "$K/modele/encoder.origine"
      else mv "$K/modele/encoder.origine" "$K/modele/encoder.onnx"; fi
    fi
    rm -f "$K/modele/encoder.neuf"
  fi
  debut=$(date +%s); compris="$(essayer_kroko)"
  if [ -n "$compris" ]; then echo "  Compris : « $compris », en $(($(date +%s) - debut)) s, chargement compris."
  else kroko=non; [ ! -f "$essai/memoire" ] || echo "  La mémoire du Pi est trop juste."; tail -2 "$essai/kroko.err"; fi
  [ "$arrete" = non ] || sudo systemctl start chatbot.service || true
fi
[ "$kroko" = oui ] || { rm -rf "$K"; echo "  Kroko n'est pas installé, le reste marche : si le VPS tombe, Friday te le dira. Envoie-moi ce qui est affiché ici."; }
echo
echo "C'est installé. Redémarre le Pi : sudo reboot"
echo "Ensuite, parle d'une traite, sans attendre le bip : « Hey Friday, quelle heure est-il ? »"
