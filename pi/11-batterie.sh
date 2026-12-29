#!/bin/bash
# Mesure la batterie de Friday et la fait durer.
# Usage : bash 11-batterie.sh                      installe la mesure (une ligne par minute)
#         bash 11-batterie.sh --bilan              autonomie mesurée, réglage par réglage
#         bash 11-batterie.sh --conso              ce qui fait travailler le Pi au repos (1 minute)
#         bash 11-batterie.sh --nuit 23:00 07:00   micro, écran et LED au repos à ces heures
#         bash 11-batterie.sh --nuit jamais        retire le mode nuit
#         bash 11-batterie.sh --ecran 60           éteint l'écran après 60 s de veille (0 = jamais)
#         bash 11-batterie.sh --hdmi couper        coupe la sortie HDMI, inutilisée (ou : remettre)
#         bash 11-batterie.sh --annuler            retire le module, mais garde les mesures
#
# En mode nuit, dire « Friday » ne marche plus. Le bouton, les minuteurs, les rappels et SSH marchent.
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/batterie du chatbot, sans toucher à son code ni à .env ;
#   - les mesures vont dans ~/friday-batterie/mesures.csv, lisibles par ton seul compte ;
#   - --ecran change une valeur de python/friday_ecran.json (style et couleur gardés) ;
#   - --hdmi change une ligne de config.txt, avec sudo (copie : config.txt.avant-batterie).
# Rien n'est envoyé sur Internet.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/batterie"
MESURES="$HOME/friday-batterie/mesures.csv"
ECRAN="$CHATBOT/python/friday_ecran.json"
CONFIG="${CONFIG:-/boot/firmware/config.txt}"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }
installe() { [ -f "$MODULE/index.js" ] || { echo "Lance d'abord : bash $0"; exit 1; }; }
aide() { sed -n '3,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }

regler_ecran() { # regler_ecran SECONDES
  [ -f "$ECRAN" ] || { echo "Le visage de Friday n'est pas installé : lance d'abord 03-ecran.sh."; return 1; }
  python3 - "$ECRAN" "$1" <<'FIN_PYTHON'
import json, sys
chemin, secondes = sys.argv[1], int(sys.argv[2])
with open(chemin, encoding="utf-8") as f:
    reglages = json.load(f)
reglages["eteindre_apres_s"] = secondes
with open(chemin, "w", encoding="utf-8") as f:
    json.dump(reglages, f, ensure_ascii=False, indent=2)
FIN_PYTHON
}

case "${1:-}" in
  "") ;;
  --bilan)
    installe
    [ -f "$MESURES" ] || { echo "Aucune mesure pour l'instant : la première arrive une minute après le démarrage de Friday."; exit 0; }
    node -e 'const m = require(process.argv[1] + "/mesure"); console.log(m.decrire(m.bilan(require("fs").readFileSync(process.argv[2], "utf8"))));' "$MODULE" "$MESURES"
    exit 0 ;;
  --conso)
    installe
    node "$MODULE/conso.js" "${2:-60}"
    if command -v iw > /dev/null || [ -x /usr/sbin/iw ]; then
      echo "Économie d'énergie du Wi-Fi : $(PATH="$PATH:/usr/sbin" iw dev wlan0 get power_save 2>/dev/null | sed 's/.*: *//; s/^on$/active/; s/^off$/inactive/')"
    fi
    exit 0 ;;
  --nuit)
    installe
    if [ "${2:-}" = jamais ]; then
      rm -f "$MODULE/reglages.json"
      echo "Mode nuit retiré. Redémarre le Pi : sudo reboot"
      exit 0
    fi
    node -e '
      const { minutes } = require(process.argv[1] + "/nuit");
      const [debut, fin] = process.argv.slice(2);
      if (minutes(debut) === null || minutes(fin) === null || minutes(debut) === minutes(fin)) process.exit(1);
      require("fs").writeFileSync(process.argv[1] + "/reglages.json", JSON.stringify({ nuit: { debut, fin } }) + "\n");' \
      "$MODULE" "${2:-}" "${3:-}" || { echo "Donne deux heures différentes, par exemple : bash $0 --nuit 23:00 07:00"; exit 1; }
    echo "Mode nuit de $2 à $3 : « Friday » ne l'appelle plus, le bouton et les rappels marchent."
    if [ -f "$ECRAN" ] && grep -Eq '"eteindre_apres_s": *0' "$ECRAN"; then
      regler_ecran 60
      echo "L'écran s'éteint maintenant après 60 s de veille, le jour aussi. Pour changer : bash $0 --ecran SECONDES"
    fi
    echo "Redémarre le Pi : sudo reboot"
    exit 0 ;;
  --ecran)
    [[ "${2:-}" =~ ^[0-9]{1,5}$ ]] || aide
    regler_ecran "$2" || exit 1
    echo "Réglé : $([ "$2" -eq 0 ] && echo "l'écran reste allumé" || echo "l'écran s'éteint après $2 s de veille"). Redémarre le Pi : sudo reboot"
    exit 0 ;;
  --hdmi)
    [ -f "$CONFIG" ] || { echo "Fichier $CONFIG introuvable."; exit 1; }
    case "${2:-}" in
      couper)
        ! grep -Eq '^dtoverlay=vc4-kms-v3d.*,nohdmi' "$CONFIG" || { echo "Le HDMI est déjà coupé."; exit 0; }
        [ "$(grep -Ec '^dtoverlay=vc4-kms-v3d(,|[[:space:]]*$)' "$CONFIG")" = 1 ] || { echo "Ligne vc4-kms-v3d introuvable ou en double : je ne change rien. Envoie-moi ce message."; exit 1; }
        sudo cp "$CONFIG" "$CONFIG.avant-batterie"
        sudo sed -i -E 's/^(dtoverlay=vc4-kms-v3d(,[^[:space:]]*)?)[[:space:]]*$/\1,nohdmi/' "$CONFIG"
        grep -Eq '^dtoverlay=vc4-kms-v3d.*,nohdmi$' "$CONFIG" || { sudo cp "$CONFIG.avant-batterie" "$CONFIG"; echo "Changement refusé, fichier d'origine remis. Envoie-moi ce message."; exit 1; }
        echo "HDMI coupé au prochain démarrage. Un écran branché sur le Pi resterait noir. Pour revenir : bash $0 --hdmi remettre" ;;
      remettre)
        sudo sed -i -E '/^dtoverlay=vc4-kms-v3d/s/,nohdmi//' "$CONFIG"
        echo "HDMI remis au prochain démarrage." ;;
      *) aide ;;
    esac
    echo "Redémarre le Pi : sudo reboot"
    exit 0 ;;
  --annuler)
    rm -rf "$MODULE"
    echo "Module retiré, mesures gardées dans $MESURES."
    ! grep -Eq '^dtoverlay=vc4-kms-v3d.*,nohdmi' "$CONFIG" 2>/dev/null || echo "Le HDMI reste coupé. Pour le remettre : bash $0 --hdmi remettre"
    echo "Redémarre le Pi : sudo reboot"
    exit 0 ;;
  *) aide ;;
esac

if ! grep -q 'class FlowStateMachine' "$CHATBOT/dist/core/chat-flow/stateMachine.js" 2>/dev/null ||
   ! grep -q 'class WakeWordListener' "$CHATBOT/dist/device/wakeword.js" 2>/dev/null ||
   ! grep -q '^exports.display = ' "$CHATBOT/dist/device/display.js" 2>/dev/null; then
  echo "Cette version du chatbot n'est pas compatible : rien n'a été installé. Envoie-moi ce message."; exit 1
fi
mkdir -p "$MODULE"
cp "$ICI/batterie/nuit.js" "$MODULE/nuit.js"
cp "$ICI/batterie/mesure.js" "$MODULE/mesure.js"
cp "$ICI/batterie/conso.js" "$MODULE/conso.js"
cp "$ICI/batterie/index.js" "$MODULE/index.js"
node -e '
  require(process.argv[1] + "/mesure").batterie().then((b) => {
    if (!b) { console.log("Batterie illisible : envoie-moi ce message. Pour tout retirer : --annuler"); process.exit(1); }
    console.log(`Batterie lue : ${b.pct} %, ${(b.mv / 1000).toFixed(2)} V, ${b.branche ? "branchée" : "sur batterie"}.`);
  });' "$MODULE"
echo "Mesure installée. Redémarre le Pi : sudo reboot"
