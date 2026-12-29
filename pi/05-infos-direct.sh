#!/bin/bash
# Donne à Friday l'heure, la météo, l'actualité et la recherche sur Internet.
# Usage : bash 05-infos-direct.sh                garde ta ville, ou Paris la première fois
#         bash 05-infos-direct.sh "Ta ville"     météo de ta ville par défaut
#         bash 05-infos-direct.sh "Ta ville, Ton département"    ... si plusieurs villes portent ce nom
#         bash 05-infos-direct.sh --annuler      retire tout
#
# Ce que ce script change sur le Pi :
#   - il crée le dossier plugins/infos-direct du chatbot (5 fichiers de code lisibles, et la ville) ;
#   - dans .env, il règle WEB_SEARCH_ENABLED=false (la recherche d'origine, en
#     chinois pour l'actualité, est remplacée) ;
#   - il remplace la phrase « Tu ne connais ni la date ni l'heure » dans
#     SYSTEM_PROMPT et dans ~/personnalite.txt.
# Il ne touche pas au code du chatbot, et ne lit ni n'envoie aucune clé.
#
# À qui Friday parle ensuite, et seulement quand tu lui poses la question :
#   - météo : Open-Meteo reçoit la ville demandée ou les coordonnées de la tienne ;
#   - actualité : franceinfo (rien d'autre que la page demandée), ou Google
#     Actualités, qui reçoit le sujet cherché ;
#   - recherche : DuckDuckGo reçoit les mots cherchés (Google Actualités en secours) ;
#   - lecture d'une page : le site de cette page.
#   Comme pour toute visite, ces sites voient l'adresse Internet de ta box.
#   L'heure est lue sur le Pi. Les résultats sont ensuite envoyés à Claude, comme
#   le reste de la conversation, pour qu'il rédige la réponse.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
TEXTE="${TEXTE:-$HOME/personnalite.txt}"
MODULE="$CHATBOT/plugins/infos-direct"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }

phrases() { # remplace une phrase par l'autre dans SYSTEM_PROMPT et ~/personnalite.txt
  python3 - "$1" "$CHATBOT/.env" "$TEXTE" <<'FIN_PYTHON'
import pathlib, sys
avant = "Tu ne connais ni la date ni l'heure : dis-le au lieu de deviner."
apres = ("Pour la date, l'heure, la météo, l'actualité et tout ce qui a pu changer récemment, "
         "utilise tes outils au lieu de deviner. Ne lis jamais une adresse de site à voix haute.")
if sys.argv[1] == "annuler":
    avant, apres = apres, avant
for nom in sys.argv[2:]:
    f = pathlib.Path(nom)
    if not f.exists():
        continue
    texte = f.read_text(encoding="utf-8")
    if avant in texte:
        f.write_text(texte.replace(avant, apres), encoding="utf-8")
        print(f"{f.name} : phrase sur la date et l'heure mise à jour")
    elif apres in texte:
        print(f"{f.name} : déjà à jour")
    else:
        print(f"{f.name} : phrase introuvable, non modifié (à me signaler)")
FIN_PYTHON
}

if [ "${1:-}" = --annuler ]; then
  rm -rf "$MODULE"
  sed -i '/^WEB_SEARCH_ENABLED=/d' "$CHATBOT/.env"
  phrases annuler
  echo "Infos en direct retirées. Redémarre le Pi : sudo reboot"
  exit 0
fi

mkdir -p "$MODULE"
cp "$ICI/infos-direct/index.js" "$MODULE/index.js"
cp "$ICI/infos-direct/reseau.js" "$MODULE/reseau.js"
cp "$ICI/infos-direct/heure.js" "$MODULE/heure.js"
cp "$ICI/infos-direct/meteo.js" "$MODULE/meteo.js"
cp "$ICI/infos-direct/web.js" "$MODULE/web.js"

# Ville par défaut : cherchée une seule fois, ici, puis gardée sur le Pi.
VILLE="${1:-}"
if [ -n "$VILLE" ] || [ ! -f "$MODULE/.env" ]; then
  node - "$MODULE" "${VILLE:-Paris}" <<'FIN_VILLE'
const [module_, demande] = process.argv.slice(2);
const [ville, departement] = demande.split(",").map((x) => x.trim());
const pareil = (a, b) => (a || "").toLowerCase() === (b || "").toLowerCase();
require(module_ + "/meteo.js").chercherVille(ville, "FR").then((villes) => {
  if (departement) villes = villes.filter((x) => pareil(x.admin2, departement));
  const v = villes.find((x) => pareil(x.name, ville)) || villes[0];
  if (!v) throw new Error("ville introuvable en France" + (departement ? ", dans ce département" : ""));
  require("fs").writeFileSync(module_ + "/.env", `INFOS_VILLE="${v.name}"\nINFOS_LATITUDE=${v.latitude}\nINFOS_LONGITUDE=${v.longitude}\n`);
  console.log(`Ville par défaut : ${v.name} (${v.admin2 || v.admin1})`);
}).catch((e) => { console.log(`Ville « ${demande} » : ${e.message}. Je garde le réglage précédent, ou Paris.`); });
FIN_VILLE
fi

if grep -q '^WEB_SEARCH_ENABLED=' "$CHATBOT/.env"; then
  sed -i 's/^WEB_SEARCH_ENABLED=.*/WEB_SEARCH_ENABLED=false/' "$CHATBOT/.env"
else
  [ -z "$(tail -c1 "$CHATBOT/.env")" ] || echo >> "$CHATBOT/.env"
  echo "WEB_SEARCH_ENABLED=false" >> "$CHATBOT/.env"
fi
phrases installer

echo "Essai de chaque outil (gratuit, sans appeler Claude)..."
node - "$MODULE" <<'FIN_ESSAI'
const fs = require("fs");
const dossier = process.argv[2];
const env = {};
if (fs.existsSync(dossier + "/.env"))
  for (const [, cle, valeur] of fs.readFileSync(dossier + "/.env", "utf8").matchAll(/^(\w+)="?(.*?)"?$/gm)) env[cle] = valeur;
console.warn = console.error = () => {};
(async () => {
  const outils = Object.fromEntries(require(dossier).activate({ env }).getTools().map((t) => [t.function.name, t.func]));
  let echecs = 0;
  for (const [nom, params, lignes] of [["heure", {}, [0, 1]], ["meteo", {}, [0, 2]], ["actualites", {}, [1, 4]],
    ["recherche_internet", { recherche: "Raspberry Pi Zero 2 W" }, [1, 4]], ["lire_page", { adresse: "https://www.franceinfo.fr/meteo/" }, [1, 2]]]) {
    const debut = Date.now();
    const rendu = await outils[nom](params);
    const ok = rendu.startsWith("[success]") && !rendu.includes("indisponible.");
    if (!ok) echecs++;
    console.log(`\n${ok ? "OK    " : "ÉCHEC "} ${nom} (${((Date.now() - debut) / 1000).toFixed(1)} s)`);
    console.log(rendu.replace(/^\[\w+\]/, "").split("\n").slice(...(ok ? lignes : [0, 3])).map((l) => "  " + l.slice(0, 160)).join("\n"));
  }
  console.log(echecs ? `\n${echecs} outil(s) en échec : envoie-moi ce texte.` : "\nTout fonctionne.");
})();
FIN_ESSAI
echo "Redémarre le Pi pour l'appliquer : sudo reboot"
