#!/bin/bash
# Choisit le cerveau du chatbot Whisplay et l'adapte aux modèles Claude récents.
# Usage : bash 02-cerveau.sh Sonnet      Claude Sonnet 5.6
#         bash 02-cerveau.sh Haiku       Claude Haiku 5.5
#         bash 02-cerveau.sh --annuler   code d'origine, avec Haiku 5.5
# À relancer après toute mise à jour ou reconstruction du chatbot.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
case "${1:-}" in
  Sonnet) MODELE=claude-sonnet-5-6 ;;
  Haiku|--annuler) MODELE=claude-haiku-5-5 ;;
  *) echo "Usage : bash 02-cerveau.sh Sonnet | Haiku | --annuler"; exit 1 ;;
esac
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

# Corrige les deux fichiers qui parlent à Claude, ou aucun si la version diffère.
# Copies d'origine en .avant-cerveau.
python3 "$ICI/cerveau/corriger.py" "$CHATBOT" "$1"

# Réglages. La première version du .env est gardée dans .env.avant-cerveau.
[ -f "$CHATBOT/.env.avant-cerveau" ] || cp -p "$CHATBOT/.env" "$CHATBOT/.env.avant-cerveau"
regler() {
  if grep -q "^$1=" "$CHATBOT/.env"; then
    sed -i "s|^$1=.*|$1=$2|" "$CHATBOT/.env"
  else
    [ -z "$(tail -c1 "$CHATBOT/.env")" ] || echo >> "$CHATBOT/.env"
    echo "$1=$2" >> "$CHATBOT/.env"
  fi
}
regler ANTHROPIC_LLM_MODEL "$MODELE"
regler ENABLE_THINKING false  # true afficherait un résumé de la réflexion à l'écran
if [ "$1" = --annuler ]; then
  regler ANTHROPIC_MAX_TOKENS 1024
  sed -i '/^ANTHROPIC_EFFORT=/d' "$CHATBOT/.env"
  echo "Code d'origine remis, avec Haiku 5.5. Redémarre le Pi : sudo reboot"
  exit 0
fi
regler ANTHROPIC_MAX_TOKENS 4096  # la réflexion compte dans cette limite
regler ANTHROPIC_EFFORT low       # low, medium ou high : plus haut, plus lent et plus cher

echo "Essai de $MODELE avec ta clé et un faux outil (moins d'un centime)..."
cd "$CHATBOT"
timeout 120 node - <<'FIN_ESSAI' || { echo "L'essai a échoué. Envoie-moi ce message, ou reviens en arrière : bash $0 --annuler"; exit 1; }
const path = require("path"), Module = require("module");
const dist = path.resolve("dist");
let appels = 0;
const heure = {
  type: "function",
  function: { name: "lireHeure", description: "Donne l'heure actuelle.", parameters: { type: "object", properties: {} } },
};
const remplacements = {
  "config/llm-config": { maxToolRounds: 3, shouldResetChatHistory: () => false, updateLastMessageTime() {}, systemPrompt: "Tu es un assistant vocal. Réponds en une phrase courte." },
  "config/llm-tools": { llmTools: [heure], llmFuncMap: { lireHeure: async () => { appels++; return "[success]14 h 32"; } } },
  "utils/dir": { chatHistoryDir: require("os").tmpdir() },
};
const charger = Module._load;
Module._load = function (nom, parent, ...reste) {
  const cle = nom.startsWith(".") && path.relative(dist, path.resolve(path.dirname(parent.filename), nom));
  return remplacements[cle] || charger.call(this, nom, parent, ...reste);
};
const dire = (texte) => process.stdout.write(texte + "\n");
console.log = () => {};
const erreurs = [];
console.error = (...a) => erreurs.push(a.join(" "));
const { default: claude } = require(path.join(dist, "cloud-api/anthropic/anthropic-llm.js"));
const demander = async (question) => {
  const debut = Date.now();
  let reponse = "", premier = 0;
  await new Promise((fin) => claude.chatWithLLMStream([{ role: "user", content: question }], (t) => { premier ||= Date.now(); reponse += t; }, fin));
  if (erreurs.length) { dire(erreurs.join("\n")); process.exit(1); }
  dire(`  « ${reponse.trim()} » (premiers mots en ${((premier - debut) / 1000).toFixed(1)} s)`);
};
(async () => {
  await demander("Dis-moi bonjour.");
  await demander("Utilise ton outil pour me donner l'heure.");
  if (!appels) dire("  L'outil n'a pas été appelé, cet essai-là ne prouve donc rien.");
  process.exit(0);
})();
FIN_ESSAI
echo "C'est prêt. Redémarre le Pi pour que le chatbot l'utilise : sudo reboot"
