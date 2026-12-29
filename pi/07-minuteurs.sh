#!/bin/bash
# Donne à Friday des minuteurs et des rappels : elle sonne et parle d'elle-même au moment voulu.
# Usage : bash 07-minuteurs.sh                        installe le module (ou le met à jour)
#         bash 07-minuteurs.sh --liste                affiche ce qui est programmé
#         bash 07-minuteurs.sh --volume faible|normal|fort   règle la cloche et la fait entendre
#         bash 07-minuteurs.sh --annuler              retire le module, mais garde la liste
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/minuteurs du chatbot (3 fichiers de code lisibles, et le volume) ;
#   - la liste est dans ~/friday-minuteurs/minuteurs.json, lisible par ton seul compte.
#   Il ne touche ni au code du chatbot, ni à .env.
#
# Ce qui sort du Pi :
#   - à chaque question, la liste des minuteurs et rappels est jointe à ce que le chatbot envoie
#     déjà à Claude (Anthropic) ;
#   - au moment de sonner, la phrase annoncée part au service de voix, comme toutes ses réponses.
#   L'installation fait un essai réel de 2 questions avec ta clé, sur une liste temporaire,
#   et te fait entendre la cloche une fois.
#
# À savoir : rien ne sonne si le Pi est éteint. Friday annonce alors le retard au démarrage suivant.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/minuteurs"
LISTE="$HOME/friday-minuteurs/minuteurs.json"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

sonner() {
  echo "Écoute la cloche..."
  (cd "$CHATBOT" && DOTENV_CONFIG_QUIET=true node -e '
    require("dotenv").config();
    const { alsaOutputDevice } = require("./dist/device/audio-device");
    const { gain } = require(process.argv[1] + "/volume.json");
    require(process.argv[1] + "/sonnerie").cloche(alsaOutputDevice, gain).then((ok) => process.exit(ok ? 0 : 1));' "$MODULE") \
    || echo "La cloche n'a pas pu sonner. Envoie-moi ce message ; Friday parlera quand même."
}

case "${1:-}" in
  "") ;;
  --liste)
    [ -f "$MODULE/index.js" ] || { echo "Lance d'abord bash $0"; exit 1; }
    node -e '
      const { Agenda } = require(process.argv[1] + "/agenda");
      const a = new Agenda(process.argv[2]);
      const l = a.liste.sort((x, y) => x.echeance - y.echeance);
      console.log(l.length ? l.map((e) => a.decrire(e)).join("\n") : "Rien de programmé.");' "$MODULE" "$(dirname "$LISTE")"
    exit 0 ;;
  --volume)
    [ -f "$MODULE/index.js" ] || { echo "Lance d'abord bash $0"; exit 1; }
    case "${2:-}" in faible) g=-20 ;; normal) g=-10 ;; fort) g=-3 ;; *) echo "Choisis faible, normal ou fort."; exit 1 ;; esac
    echo "{ \"gain\": $g }" > "$MODULE/volume.json"
    sonner
    echo "Volume réglé. Redémarre le Pi : sudo reboot"
    exit 0 ;;
  --annuler)
    rm -rf "$MODULE"
    echo "Minuteurs retirés. La liste reste dans $LISTE."
    echo "Redémarre le Pi : sudo reboot"
    exit 0 ;;
  *) sed -n '3,6p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

command -v sox > /dev/null || { echo "Le programme sox est introuvable : sudo apt install sox"; exit 1; }
[ -f "$CHATBOT/dist/core/chat-flow/stateMachine.js" ] || { echo "Cette version du chatbot n'est pas compatible. Envoie-moi ce message."; exit 1; }
mkdir -p "$MODULE"
cp "$ICI/minuteurs/index.js" "$MODULE/index.js"
cp "$ICI/minuteurs/agenda.js" "$MODULE/agenda.js"
cp "$ICI/minuteurs/sonnerie.js" "$MODULE/sonnerie.js"

[ -f "$MODULE/volume.json" ] || echo '{ "gain": -10 }' > "$MODULE/volume.json"

echo "Essai avec Claude, sur une liste temporaire..."
cd "$CHATBOT"
timeout 120 node - "$MODULE" <<'FIN_ESSAI' || { echo "L'essai a échoué. Envoie-moi ce message. Pour tout retirer : bash $0 --annuler"; exit 1; }
const fs = require("fs"), os = require("os"), path = require("path"), Module = require("module");
process.env.DOTENV_CONFIG_QUIET = "true"; // pas de message de dotenv dans l'essai
require("dotenv").config();
const dist = path.resolve("dist");
const dossier = fs.mkdtempSync(path.join(os.tmpdir(), "essai-minuteurs-"));
process.on("exit", () => fs.rmSync(dossier, { recursive: true, force: true }));
const { agenda, ...module_ } = require(process.argv[2]).activate({ env: { MINUTEURS_DOSSIER: dossier, MINUTEURS_SANS_SONNERIE: "1" } });
const outils = module_.getTools();
const remplacements = {
  "config/llm-config": { maxToolRounds: 3, updateLastMessageTime() {}, shouldResetChatHistory: () => false, systemPrompt: process.env.SYSTEM_PROMPT || "Tu es Friday, une assistante vocale de poche." },
  "config/llm-tools": { llmTools: outils, llmFuncMap: Object.fromEntries(outils.map((o) => [o.function.name, o.func])) },
  "utils/dir": { chatHistoryDir: dossier },
};
const charger = Module._load;
Module._load = function (nom, parent, ...reste) {
  const cle = nom.startsWith(".") && parent?.filename && path.relative(dist, path.resolve(path.dirname(parent.filename), nom));
  return remplacements[cle] || charger.call(this, nom, parent, ...reste);
};
const dire = (t) => process.stdout.write(t + "\n");
console.log = () => {};
const erreurs = [];
console.error = (...a) => erreurs.push(a.join(" "));
const { default: claude } = require(path.join(dist, "cloud-api/anthropic/anthropic-llm.js"));
const demander = async (question) => {
  let reponse = "";
  dire(`  Toi : ${question}`);
  await new Promise((fin) => claude.chatWithLLMStream([{ role: "user", content: question }], (t) => { reponse += t; }, fin));
  if (erreurs.length) { dire(erreurs.join("\n")); process.exit(1); }
  dire(`  Friday : ${reponse.trim()}`);
};
(async () => {
  await demander("Mets un minuteur de dix minutes pour les pâtes, et rappelle-moi demain à 7 h 30 de sortir les poubelles.");
  dire(agenda.liste.map((e) => `  Programmé : ${agenda.decrire(e)}`).join("\n") || "  Rien n'a été programmé.");
  await demander("Combien de temps reste-t-il pour les pâtes ?");
  const pates = agenda.liste.find((e) => e.type === "minuteur" && Math.abs(e.echeance - Date.now() - 600000) < 90000);
  const demain = new Date(); demain.setDate(demain.getDate() + 1); demain.setHours(7, 30, 0, 0);
  const poubelles = agenda.liste.find((e) => e.echeance === demain.getTime());
  dire(pates && poubelles ? "Tout fonctionne." : "À vérifier, envoie-moi ce texte.");
  process.exit(0);
})();
FIN_ESSAI
sonner
echo "Trop fort ou pas assez ? bash $0 --volume faible|normal|fort"
echo "Minuteurs installés. Redémarre le Pi : sudo reboot"
