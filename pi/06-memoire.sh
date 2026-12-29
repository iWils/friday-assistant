#!/bin/bash
# Donne une mémoire à Friday : elle retient des faits sur toi et retrouve vos conversations.
# Usage : bash 06-memoire.sh                  installe la mémoire (ou la met à jour)
#         bash 06-memoire.sh --voir           affiche tous les souvenirs, numérotés
#         bash 06-memoire.sh --conversations  affiche les conversations gardées
#         bash 06-memoire.sh --effacer 3      efface le souvenir numéro 3
#         bash 06-memoire.sh --tout-effacer   efface souvenirs, conversations et enregistrements audio
#         bash 06-memoire.sh --annuler        retire la mémoire, mais garde les fichiers
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/memoire du chatbot (4 fichiers de code lisibles) ;
#   - la mémoire elle-même est dans ~/friday-memoire, lisible par ton seul compte :
#       souvenirs.txt        un souvenir par ligne, corrigeable avec nano
#       conversations.jsonl  vos échanges écrits, effacés au bout de 90 jours.
#   Il ne touche ni au code du chatbot, ni à .env.
#
# Ce qui sort du Pi : la mémoire n'est stockée nulle part ailleurs, mais Claude (Anthropic)
# doit la lire pour s'en servir.
#   - À CHAQUE question, la liste des souvenirs est jointe à ce que le chatbot lui envoie déjà
#     (6 000 caractères au plus) ;
#   - des extraits de conversations passées, seulement quand Friday fait une recherche.
#   L'installation fait un essai réel de 2 questions avec ta clé, sur une mémoire temporaire.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/memoire"
MEMOIRE="$HOME/friday-memoire"
SOUVENIRS="$MEMOIRE/souvenirs.txt"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

case "${1:-}" in
  "") ;;
  --voir)
    if [ -s "$SOUVENIRS" ]; then grep -v '^\s*\(#\|$\)' "$SOUVENIRS" | nl -w3 -s'. '; else echo "Aucun souvenir."; fi
    exit 0 ;;
  --conversations)
    [ -s "$MEMOIRE/conversations.jsonl" ] || { echo "Aucune conversation gardée."; exit 0; }
    python3 -c '
import json, sys
for ligne in open(sys.argv[1], encoding="utf-8"):
    try:
        m = json.loads(ligne)
        print(m["date"], m["qui"], ":", m["texte"])
    except (ValueError, KeyError):
        pass' "$MEMOIRE/conversations.jsonl"
    exit 0 ;;
  --effacer)
    [[ "${2:-}" =~ ^[0-9]+$ ]] || { echo "Donne le numéro affiché par --voir, par exemple : --effacer 3"; exit 1; }
    python3 - "$SOUVENIRS" "$2" <<'FIN_EFFACER'
import os, sys
fichier, numero = sys.argv[1], int(sys.argv[2])
lignes = open(fichier, encoding="utf-8").read().splitlines() if os.path.exists(fichier) else []
utiles = [i for i, l in enumerate(lignes) if l.strip() and not l.strip().startswith("#")]
if not 1 <= numero <= len(utiles):
    sys.exit("Aucun souvenir ne porte ce numéro.")
print("Effacé :", lignes.pop(utiles[numero - 1]))
with open(fichier, "w", encoding="utf-8") as f:
    f.writelines(l + "\n" for l in lignes)
FIN_EFFACER
    exit 0 ;;
  --tout-effacer)
    echo "Seront effacés pour de bon : les souvenirs, les conversations gardées,"
    echo "et les fichiers du chatbot (dernières conversations et enregistrements de ta voix)."
    read -r -p "Tape oui pour confirmer : " reponse
    [ "$reponse" = oui ] || { echo "Rien n'a été effacé."; exit 0; }
    rm -f "$SOUVENIRS" "$MEMOIRE/conversations.jsonl" "$CHATBOT"/data/chat_history/*.json
    find "$CHATBOT/data/recordings" -maxdepth 1 -type f -name 'user-*' -delete 2>/dev/null || true
    echo "Tout est effacé. Redémarre le Pi pour oublier aussi la conversation en cours : sudo reboot"
    exit 0 ;;
  --annuler)
    rm -rf "$MODULE"
    echo "Mémoire retirée. Tes souvenirs restent dans $MEMOIRE : supprime ce dossier si tu n'en veux plus."
    echo "Redémarre le Pi : sudo reboot"
    exit 0 ;;
  *) sed -n '3,8p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

mkdir -p "$MODULE"
mkdir -p -m 700 "$MEMOIRE"
cp "$ICI/memoire/index.js" "$MODULE/index.js"
cp "$ICI/memoire/fichiers.js" "$MODULE/fichiers.js"
cp "$ICI/memoire/souvenirs.js" "$MODULE/souvenirs.js"
cp "$ICI/memoire/journal.js" "$MODULE/journal.js"

echo "Essai avec ta clé, sur une mémoire temporaire (2 questions, environ un centime)..."
cd "$CHATBOT"
timeout 180 node - "$MODULE" <<'FIN_ESSAI' || { echo "L'essai a échoué. Envoie-moi ce message. Pour retirer la mémoire : bash $0 --annuler"; exit 1; }
const fs = require("fs"), os = require("os"), path = require("path"), Module = require("module");
process.env.DOTENV_CONFIG_QUIET = "true"; // pas de message de dotenv dans l'essai
require("dotenv").config();
const dist = path.resolve("dist");
const dossier = fs.mkdtempSync(path.join(os.tmpdir(), "essai-memoire-"));
process.on("exit", () => fs.rmSync(dossier, { recursive: true, force: true }));
const historique = path.join(dossier, "historique");
const outils = require(process.argv[2]).activate({ env: { MEMOIRE_DOSSIER: dossier, MEMOIRE_HISTORIQUE: historique, MEMOIRE_DELAI_MS: "0" } }).getTools();
let nouvelle = false; // true : le chatbot oublie la conversation, comme après 5 minutes
const remplacements = {
  "config/llm-config": { maxToolRounds: 3, updateLastMessageTime() {}, systemPrompt: process.env.SYSTEM_PROMPT || "Tu es Friday, une assistante vocale de poche.",
    shouldResetChatHistory: () => { const v = nouvelle; nouvelle = false; return v; } },
  "config/llm-tools": { llmTools: outils, llmFuncMap: Object.fromEntries(outils.map((o) => [o.function.name, o.func])) },
  "utils/dir": { chatHistoryDir: historique },
};
const charger = Module._load;
Module._load = function (nom, parent, ...reste) {
  const cle = nom.startsWith(".") && parent?.filename && path.relative(dist, path.resolve(path.dirname(parent.filename), nom));
  return remplacements[cle] || charger.call(this, nom, parent, ...reste);
};
const dire = (texte) => process.stdout.write(texte + "\n");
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
  return reponse;
};
const pause = (ms) => new Promise((f) => setTimeout(f, ms));
(async () => {
  await demander("Au fait, je ne mets jamais de sucre dans mon café.");
  await pause(600);
  const fichier = path.join(dossier, "souvenirs.txt");
  const note = fs.existsSync(fichier) ? fs.readFileSync(fichier, "utf8").trim() : "";
  dire(note ? `  Souvenir enregistré : ${note}` : "  Aucun souvenir enregistré.");
  nouvelle = true;
  const reponse = await demander("Tu te souviens comment je prends mon café ?");
  const journal = path.join(dossier, "conversations.jsonl");
  const suivi = fs.existsSync(journal) && fs.readFileSync(journal, "utf8").includes("café");
  dire(note && /sucre/i.test(reponse) && suivi ? "Tout fonctionne." : `À vérifier, envoie-moi ce texte (conversation recopiée : ${suivi ? "oui" : "non"}).`);
  process.exit(0);
})();
FIN_ESSAI
echo "Mémoire installée. Redémarre le Pi : sudo reboot"
