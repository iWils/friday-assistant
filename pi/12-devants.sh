#!/bin/bash
# Friday prend les devants : un point chaque matin, et une alerte à voix haute quand un service tombe
# ou que sa batterie baisse.
# Usage : bash 12-devants.sh                      installe le module (ou le met à jour) et montre le point
#         bash 12-devants.sh --point              montre le point du moment, sans le dire
#         bash 12-devants.sh --ecouter point      le fait dire par Friday (ou : alerte, batterie)
#         bash 12-devants.sh --heure 7:30 9:00    règle l'heure en semaine, puis le week-end (non : pas de point)
#         bash 12-devants.sh --silence 22:00      elle ne parle plus d'elle-même de cette heure au point du matin
#         bash 12-devants.sh --alertes non        coupe les alertes de panne (oui : les remet)
#         bash 12-devants.sh --verifier 10        minutes entre deux vérifications des serveurs
#         bash 12-devants.sh --batterie 20        demande à être branchée à ce pourcentage (non : ne dit rien)
#         bash 12-devants.sh --annuler            retire le module, garde les réglages
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/devants du chatbot (6 fichiers de code lisibles) ;
#   - il crée ~/friday-devants : reglages.txt (à corriger avec nano si tu préfères) et etat.json.
#   Il ne touche ni au code du chatbot, ni à .env. Il se sert de la ville de 05-infos-direct.sh, des
#   rappels de 07-minuteurs.sh et des serveurs de 09-maison.sh.
#   La batterie est lue par 11-batterie.sh. S'il en manque un, Friday s'en passe.
#
# Ce qui sort du Pi :
#   - une fois par point : tes coordonnées vers Open-Meteo, pour la météo ;
#   - toutes les 10 minutes, hors silence : une connexion à chaque service surveillé. Si l'un d'eux
#     semble en panne, aussi une question au DNS de la maison, et une connexion vide à
#     api.anthropic.com pour savoir si Internet marche ;
#   - les phrases annoncées partent au service de voix, comme toutes ses réponses ;
#   - vers Claude, à chaque question : tes réglages et, pendant 15 minutes, ce qu'elle vient
#     d'annoncer. Le point et les alertes eux-mêmes n'appellent pas Claude : ils ne coûtent rien.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
MODULE="$CHATBOT/plugins/devants"
DOSSIER="$HOME/friday-devants"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

aide() { sed -n '4,12p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
installe() { [ -f "$MODULE/index.js" ] || { echo "Lance d'abord bash $0"; exit 1; }; }
regler() { # clé valeur [clé valeur]
  installe
  node - "$MODULE" "$DOSSIER" "$@" <<'FIN_REGLER' || exit 1
const [module_, dossier, ...reste] = process.argv.slice(2);
try {
  const { Reglages } = require(module_ + "/reglages.js");
  const r = new Reglages(dossier);
  const c = {};
  for (let i = 0; i < reste.length; i += 2) c[reste[i]] = reste[i + 1];
  r.regler(c);
  console.log(`C'est réglé : ${r.decrire()}.`);
} catch (e) { console.log(`Rien n'est changé. ${e.message}.`); process.exit(1); }
FIN_REGLER
  echo "Friday en tient compte dans la minute, sans redémarrer."
  exit 0
}
point() {
  node - "$MODULE" "$DOSSIER" <<'FIN_POINT'
const [module_, dossier] = process.argv.slice(2);
const { Reglages } = require(module_ + "/reglages.js");
const { Veille } = require(module_ + "/veille.js");
const { composer, lieu } = require(module_ + "/point.js");
(async () => {
  const r = new Reglages(dossier);
  const { texte, serveurs } = await composer(new Veille(r), { salut: "Bonjour.", pause: 3000 });
  console.log(`\n  ${texte}\n`);
  console.log(`Ville : ${lieu().nom}. Serveurs surveillés : ${serveurs ? serveurs.length : "aucun, il faut 09-maison.sh"}.`);
  console.log('Pour changer de ville : bash ~/scripts/05-infos-direct.sh "Ta ville", puis sudo reboot');
  const { Batterie } = require(module_ + "/batterie.js");
  const b = new Batterie(r);
  await b.relever();
  console.log(`Batterie : ${b.etat ? `${Math.round(b.etat.pct)} %, ${b.etat.branche ? "branchée" : "sur batterie"}` : b.mesurer ? "illisible, envoie-moi ce message" : "pas d'alerte, il faut 11-batterie.sh"}.`);
  console.log(`Réglages : ${r.decrire()}.`);
})().catch((e) => { console.log(`Échec : ${e.message}. Envoie-moi ce message.`); process.exit(1); });
FIN_POINT
}

case "${1:-}" in
  "") ;;
  --point) installe; point; exit 0 ;;
  --ecouter)
    installe
    case "${2:-point}" in point|alerte|batterie) ;; *) aide ;; esac
    echo "${2:-point}" > "$DOSSIER/ecouter"
    echo "Friday parle dans la minute, si elle est au repos. Sinon, elle attend."
    exit 0 ;;
  --heure) [ $# -ge 2 ] || aide; if [ $# -ge 3 ]; then regler semaine "$2" week-end "$3"; else regler semaine "$2"; fi ;;
  --silence|--alertes|--verifier|--batterie) [ $# = 2 ] || aide; regler "${1#--}" "$2" ;;
  --annuler)
    rm -rf "$MODULE"
    echo "Point du matin et alertes retirés. Tes réglages restent dans $DOSSIER."
    echo "Redémarre le Pi : sudo reboot"
    exit 0 ;;
  *) aide ;;
esac

command -v sox > /dev/null || { echo "Le programme sox est introuvable : sudo apt install sox"; exit 1; }
[ -f "$CHATBOT/dist/core/chat-flow/stateMachine.js" ] || { echo "Cette version du chatbot n'est pas compatible. Envoie-moi ce message."; exit 1; }
[ "$(date +%z)" = "$(TZ=Europe/Paris date +%z)" ] || { echo "Le Pi n'est pas à l'heure de Paris. Corrige puis relance : sudo timedatectl set-timezone Europe/Paris"; exit 1; }
mkdir -p "$MODULE"
cp "$ICI/devants/index.js" "$MODULE/index.js"
cp "$ICI/devants/reglages.js" "$MODULE/reglages.js"
cp "$ICI/devants/veille.js" "$MODULE/veille.js"
cp "$ICI/devants/point.js" "$MODULE/point.js"
cp "$ICI/devants/batterie.js" "$MODULE/batterie.js"
cp "$ICI/devants/parole.js" "$MODULE/parole.js"

echo "Voici ce que Friday dirait maintenant (sans appeler Claude)..."
point
echo "Point du matin installé. Redémarre le Pi : sudo reboot"
echo "Puis, deux minutes après, pour l'entendre : bash $0 --ecouter point"
