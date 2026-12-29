#!/bin/bash
# Relie Friday à ta maison (Home Assistant) et à tes serveurs.
# Usage : bash 09-maison.sh                      installe (ou met à jour) et demande le jeton Home Assistant
#         bash 09-maison.sh --appareils          montre ce que Friday pilote librement, sur accord, ou jamais
#         bash 09-maison.sh --decouvrir          cherche les services à surveiller sur le réseau du Pi
#         bash 09-maison.sh --decouvrir 192.168.1.0/24 10.0.0.0/24    ... sur les réseaux de ton choix
#         bash 09-maison.sh --serveurs           vérifie tout de suite les services surveillés
#         bash 09-maison.sh --musique jazz       cherche ces mots dans Music Assistant, sans rien lancer
#         bash 09-maison.sh --jeton              change l'adresse ou le jeton de Home Assistant
#         bash 09-maison.sh --annuler            retire le module et le jeton, garde tes réglages
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/maison du chatbot (7 fichiers de code lisibles, et un fichier .env
#     avec l'adresse et le jeton de Home Assistant, lisible par ton seul compte) ;
#   - il crée ~/friday-maison, avec deux fichiers à corriger avec nano :
#       reglages.txt  les appareils que Friday ne touche jamais, ou qu'elle pilote sans demander
#       serveurs.txt  les services à surveiller (dehors.sh y ajoute dns.txt, le DNS de la maison).
#   Il ne touche ni au code du chatbot, ni à son .env.
#
# Ce que Friday peut faire :
#   - lire et piloter seulement les appareils exposés à Assist dans Home Assistant ;
#   - lumières, scènes, télés, enceintes, ventilateurs, chauffage de 15 à 24 °C : tout de suite ;
#   - chercher et lancer de la musique sur les enceintes de Music Assistant, s'il est installé ;
#   - prises, volets, serrures, alarme et le reste : après ton « oui » à voix haute ;
#   - les appareils « interdit » de reglages.txt : jamais.
#
# Ce qui sort du Pi :
#   - le jeton : seulement vers ton Home Assistant, jamais vers Claude ;
#   - vers Claude (Anthropic), quand tu poses une question sur la maison ou les serveurs : les noms
#     et l'état des appareils concernés (y compris les détecteurs de mouvement exposés), les noms des
#     services et s'ils répondent. Pas leurs adresses ;
#   - vers Apple Music, par ton Home Assistant : les mots cherchés quand tu demandes de la musique.
#     Les titres trouvés vont aussi à Claude ;
#   - vers tes serveurs : une simple connexion, sans identifiant.
#   L'installation fait un essai réel en lecture seule avec ta clé (une question, moins d'un centime).
#   --decouvrir essaie 20 ports par machine du réseau : ta passerelle UniFi peut le signaler
#   comme un balayage de ports. C'est normal, c'est toi. Si le tableau de bord de Traefik est ouvert
#   sur ton réseau, le script y lit aussi le nom de tes sites.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/maison"
DOSSIER="$HOME/friday-maison"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

installe() { [ -f "$MODULE/index.js" ] && [ -f "$MODULE/.env" ] || { echo "Le module n'est pas installé : lance d'abord bash $0"; exit 1; }; }

demander_jeton() {
  local adresse jeton connue
  connue="$(sed -n 's/^HA_URL=//p' "$MODULE/.env" 2>/dev/null || true)"
  echo "Le jeton se crée dans Home Assistant, avec un utilisateur « friday » NON administrateur (voir le guide)."
  local indice="par exemple http://ADRESSE:8123"
  [ -z "$connue" ] || indice="Entrée pour garder $connue"
  read -r -p "Adresse de Home Assistant ($indice) : " adresse
  adresse="${adresse:-$connue}"
  [[ "$adresse" =~ ^https?://[^[:space:]\'\"]+$ ]] || { echo "Adresse incomprise : elle commence par http:// ou https://"; exit 1; }
  read -rs -p "Colle le jeton (rien ne s'affiche), puis Entrée : " jeton; echo
  [[ "$jeton" =~ ^[A-Za-z0-9._-]{20,}$ ]] || { echo "Ce n'est pas un jeton Home Assistant. Rien n'a été enregistré."; exit 1; }
  (umask 077; printf 'HA_URL=%s\nHA_JETON=%s\n' "$adresse" "$jeton" > "$MODULE/.env.nouveau")
  verifier_jeton "$MODULE/.env.nouveau" || { rm -f "$MODULE/.env.nouveau"; exit 1; }
  mv "$MODULE/.env.nouveau" "$MODULE/.env"
}

verifier_jeton() {
  node - "$MODULE" "$1" <<'FIN_JETON'
const fs = require("fs");
const env = Object.fromEntries(fs.readFileSync(process.argv[3], "utf8").trim().split("\n").map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]));
const { maison } = require(process.argv[2]).activate({ env });
(async () => {
  const n = (await maison.appareils()).length;
  // Seul un administrateur a le droit de calculer un modèle : c'est notre test, sans effet.
  const r = await fetch(`${maison.url}/api/template`, { method: "POST", redirect: "error", headers: { Authorization: `Bearer ${env.HA_JETON}`, "Content-Type": "application/json" }, body: '{"template":"1"}', signal: AbortSignal.timeout(8000) });
  if (r.ok) {
    console.log("Refusé : ce jeton est celui d'un administrateur, il donnerait tous les droits. Crée-le avec l'utilisateur « friday ».");
    process.exit(1);
  }
  console.log(`Home Assistant répond : ${n} appareils exposés, jeton sans droits d'administrateur.`);
})().catch((e) => { console.log(`Échec : ${e.message}.`); process.exit(1); });
FIN_JETON
}

ecrire_module() {
  mkdir -p "$MODULE"
  cp "$ICI/maison/index.js" "$MODULE/index.js"
  cp "$ICI/maison/reglages.js" "$MODULE/reglages.js"
  cp "$ICI/maison/garde.js" "$MODULE/garde.js"
  cp "$ICI/maison/domotique.js" "$MODULE/domotique.js"
  cp "$ICI/maison/musique.js" "$MODULE/musique.js"
  cp "$ICI/maison/serveurs.js" "$MODULE/serveurs.js"
  cp "$ICI/maison/decouverte.js" "$MODULE/decouverte.js"
}

case "${1:-}" in
  "") ;;
  --appareils)
    installe
    node - "$MODULE" <<'FIN_APPAREILS'
const path = require("path");
process.env.DOTENV_CONFIG_QUIET = "true";
const fs = require("fs");
const env = Object.fromEntries(fs.readFileSync(path.join(process.argv[2], ".env"), "utf8").trim().split("\n").map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]));
const { maison } = require(process.argv[2]).activate({ env });
const { ACTIONS } = require(path.join(process.argv[2], "domotique.js"));
const pilotables = new Set(Object.values(ACTIONS).flatMap((a) => a.types));
(async () => {
  const groupes = { "Pilotés tout de suite": [], "Pilotés après ton oui": [], "Jamais pilotés (interdit)": [], "Seulement lus": [] };
  for (const a of await maison.appareils()) {
    const r = maison.regle(a);
    const g = r === "interdit" ? 2 : !pilotables.has(a.type) ? 3 : r === "libre" ? 0 : 1;
    Object.values(groupes)[g].push(`  ${a.nom}${a.pieces[0] ? `, ${a.pieces[0]}` : ""} (${a.type})`);
  }
  for (const [titre, l] of Object.entries(groupes)) console.log(`${titre} : ${l.length}\n${l.sort().join("\n")}`);
})().catch((e) => { console.log(`Échec : ${e.message}.`); process.exit(1); });
FIN_APPAREILS
    echo "Pour changer : nano $DOSSIER/reglages.txt. Pour cacher un appareil à Friday : retire-le d'Assist dans Home Assistant."
    exit 0 ;;
  --decouvrir)
    installe; shift
    if [ $# = 0 ]; then
      mapfile -t ici < <(ip -o -4 addr show scope global up | awk '$2 ~ /^(wlan|eth)/ {print $4}')
      [ ${#ici[@]} -gt 0 ] || { echo "Pas de réseau trouvé : donne-le, par exemple --decouvrir 192.168.1.0/24"; exit 1; }
      set -- "${ici[@]}"
    fi
    exec node "$MODULE/decouverte.js" "$DOSSIER/serveurs.txt" "$@" ;;
  --serveurs)
    installe
    node -e '
      const { etatServeurs } = require(process.argv[1] + "/serveurs.js");
      const { Reglages } = require(process.argv[1] + "/reglages.js");
      const liste = new Reglages(process.argv[2]).serveurs();
      if (!liste.length) console.log("Aucun service surveillé. Lance --decouvrir, ou remplis serveurs.txt.");
      etatServeurs(liste).then((r) => r.forEach((s) => console.log(s.ok ? "OK   " : "PANNE", s.nom, "|", s.adresse, "|", s.ok ? s.ms + " ms" : s.detail, s.notes.join(", "))));' "$MODULE" "$DOSSIER"
    exit 0 ;;
  --musique)
    [ -f "$MODULE/index.js" ] || { echo "Lance d'abord bash $0"; exit 1; }
    cd "$CHATBOT"
    DOTENV_CONFIG_QUIET=true node - "$MODULE" "${*:2}" <<'FIN_MUSIQUE'
const path = require("path"), fs = require("fs");
const env = require("dotenv").parse(fs.readFileSync(path.join(process.argv[2], ".env")));
const { maison, musique } = require(process.argv[2]).activate({ env });
const recherche = process.argv[3] || "jazz";
(async () => {
  const noms = [...new Set((await maison.appareils()).filter((a) => a.type === "media_player").map((a) => a.noms[0]))];
  const trouvees = (await Promise.all(noms.map((nom) => musique.chercher(recherche, nom)))).filter(Boolean);
  if (!trouvees.length) throw new Error("aucune enceinte de Music Assistant n'est exposée à Assist");
  console.log(`Enceintes où Friday peut lancer de la musique : ${trouvees.map((t) => t.nom).join(", ")}`);
  const { resultats } = trouvees[0];
  console.log(`Résultats pour « ${recherche} », rien n'est lancé :`);
  console.log(resultats.slice(0, 20).map((r) => `  ${r.media_content_type} : ${r.title}`).join("\n") || "  aucun : vérifie la connexion à Apple Music dans Music Assistant.");
})().catch((e) => { console.error(`Échec : ${e.message}.`); process.exit(1); });
FIN_MUSIQUE
    exit 0 ;;
  --jeton) [ -f "$MODULE/index.js" ] || { echo "Lance d'abord bash $0"; exit 1; }; demander_jeton; echo "Redémarre le Pi : sudo reboot"; exit 0 ;;
  --annuler)
    rm -rf "$MODULE"
    echo "Module et jeton retirés du Pi. Supprime aussi le jeton dans Home Assistant (profil de l'utilisateur friday, Sécurité)."
    echo "Tes réglages restent dans $DOSSIER. Redémarre le Pi : sudo reboot"
    exit 0 ;;
  *) sed -n '3,11p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

node -e 'process.exit(typeof fetch === "function" ? 0 : 1)' || { echo "Il faut Node 18 ou plus récent."; exit 1; }
ecrire_module
mkdir -p -m 700 "$DOSSIER"
[ -f "$DOSSIER/reglages.txt" ] || cat > "$DOSSIER/reglages.txt" <<'FIN_REGLAGES'
# Une règle par ligne. « interdit » : Friday n'y touche jamais. « libre » : elle agit sans demander.
# Sans règle, une prise, un volet ou une serrure demande ton « oui » à voix haute.
# Un mot suffit pour interdire (Frigo vaut pour « Frigo Cuisine ») ; pour libre, écris le nom exact.
interdit: Frigo
interdit: Serveurs
# Ajoute ici les tiens, un par ligne.
FIN_REGLAGES
[ -f "$DOSSIER/serveurs.txt" ] || cat > "$DOSSIER/serveurs.txt" <<'FIN_SERVEURS'
# Un service par ligne : Nom | adresse. Trois formes possibles :
#   Mon site | https://exemple.fr
#   Proxmox | https://192.168.1.20:8006
#   SSH du NAS | 192.168.1.30:22
# Un site derrière un proxy qui répond 404 comme un nom inconnu compte comme arrêté. Si 404 est sa
# réponse normale, ajoute le code attendu à la fin :
#   Mon API | https://api.exemple.fr | 404
FIN_SERVEURS

if [ -f "$MODULE/.env" ]; then
  echo "Jeton déjà enregistré, je le garde (pour le changer : --jeton)."
  verifier_jeton "$MODULE/.env" || exit 1
else
  demander_jeton
fi

echo "Essai avec Claude, en lecture seule..."
cd "$CHATBOT"
timeout 120 node - "$MODULE" <<'FIN_ESSAI' || { echo "L'essai a échoué. Envoie-moi ce message. Pour tout retirer : bash $0 --annuler"; exit 1; }
const fs = require("fs"), os = require("os"), path = require("path"), Module = require("module");
process.env.DOTENV_CONFIG_QUIET = "true"; // pas de message de dotenv dans l'essai
const dotenv = require("dotenv");
dotenv.config();
const dist = path.resolve("dist");
const historique = fs.mkdtempSync(path.join(os.tmpdir(), "essai-maison-"));
process.on("exit", () => fs.rmSync(historique, { recursive: true, force: true }));
const env = dotenv.parse(fs.readFileSync(path.join(process.argv[2], ".env")));
const appels = [];
// Seulement les deux outils de lecture : l'essai ne peut rien allumer ni éteindre.
const outils = require(process.argv[2]).activate({ env }).getTools().filter((o) => o.function.name.startsWith("etat_"))
  .map((o) => ({ ...o, func: async (p) => { const r = await o.func(p); appels.push(r); return r; } }));
const remplacements = {
  "config/llm-config": { maxToolRounds: 3, updateLastMessageTime() {}, shouldResetChatHistory: () => false, systemPrompt: process.env.SYSTEM_PROMPT || "Tu es Friday, une assistante vocale de poche." },
  "config/llm-tools": { llmTools: outils, llmFuncMap: Object.fromEntries(outils.map((o) => [o.function.name, o.func])) },
  "utils/dir": { chatHistoryDir: historique },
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
(async () => {
  const question = "Quelles lumières sont allumées à la maison ?";
  let reponse = "";
  dire(`  Toi : ${question}`);
  await new Promise((fin) => claude.chatWithLLMStream([{ role: "user", content: question }], (t) => { reponse += t; }, fin));
  if (erreurs.length) { dire(erreurs.join("\n")); process.exit(1); }
  dire(`  Friday : ${reponse.trim()}`);
  dire(appels.some((a) => a.startsWith("[success]")) ? "Tout fonctionne." : "À vérifier, envoie-moi ce texte : Friday a répondu sans regarder la maison.");
  process.exit(0);
})();
FIN_ESSAI
echo "Maison installée. Regarde ce que Friday peut piloter : bash $0 --appareils"
echo "Puis choisis les serveurs à surveiller : bash $0 --decouvrir"
echo "Et redémarre le Pi : sudo reboot"
