#!/bin/bash
# Donne un visage animé à Friday, avec expressions, textes français, couleurs et horloge en veille.
# Usage : bash 03-ecran.sh                            installe ou met à jour, en gardant tes réglages
#         bash 03-ecran.sh Yeux | Orbe | Brique | Terminal   change de style
#         bash 03-ecran.sh --couleur "#ff4fa3"        couleur du visage et de la LED (origine = celle du style)
#         bash 03-ecran.sh --eteindre 120             éteint l'écran après 120 s de veille (0 = jamais)
#         bash 03-ecran.sh --annuler                  remet l'écran d'origine
#
# Les expressions : Claude commence sa réponse par un émoji. L'écran le change en expression
# (contente, triste, surprise, malicieuse) et ne l'affiche pas ; le chatbot le retire déjà de ce
# qui est lu à voix haute. L'Orbe n'a pas de visage, donc pas d'expression.
#
# Ce que ce script change sur le Pi, dans ~/whisplay-ai-chatbot/python :
#   - il ajoute friday_ecran.py (le visage) et friday_ecran.json (tes réglages) ;
#   - il ajoute 5 lignes à chatbot-ui.py pour charger ce visage (copie d'origine
#     dans chatbot-ui.py.avant-ecran). Si le visage échoue, l'écran d'origine revient ;
#   - il change la phrase sur les émojis dans la personnalité (SYSTEM_PROMPT du .env, et
#     ~/personnalite.txt). Le reste du texte et du .env ne bouge pas.
# Il n'installe aucun paquet. L'installation fait un essai réel de 4 questions avec ta clé
# Claude (environ un centime) ; rien d'autre ne sort du Pi.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
DOSSIER="$CHATBOT/python"
REGLAGES="$DOSSIER/friday_ecran.json"
TEXTE="${TEXTE:-$HOME/personnalite.txt}"
usage() { sed -n '3,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$DOSSIER/chatbot-ui.py" ] || { echo "Fichier $DOSSIER/chatbot-ui.py introuvable."; exit 1; }

STYLE=""; COULEUR=""; ETEINDRE=""
case "${1:-}" in
  Yeux|Orbe|Brique|Terminal|--annuler) STYLE="$1"; shift ;;
  ""|--couleur|--eteindre) ;;
  *) usage ;;
esac
while [ $# -gt 0 ]; do
  case "$1" in
    --couleur) COULEUR="${2:-}"; [[ "$COULEUR" =~ ^(origine|#[0-9a-fA-F]{6})$ ]] || { echo 'Couleur attendue entre guillemets, par exemple "#ff4fa3", ou origine.'; exit 1; } ;;
    --eteindre) ETEINDRE="${2:-}"; [[ "$ETEINDRE" =~ ^[0-9]+$ ]] || { echo "Nombre de secondes attendu après --eteindre."; exit 1; } ;;
    *) usage ;;
  esac
  shift 2
done

# Ajoute ou retire les 5 lignes de chatbot-ui.py.
python3 - "$DOSSIER/chatbot-ui.py" "$STYLE" <<'FIN_CORRECTIF'
import pathlib, shutil, sys
fichier, option = pathlib.Path(sys.argv[1]), sys.argv[2]
copie = fichier.with_name(fichier.name + ".avant-ecran")
repere = "    render_thread = RenderThread(whisplay,"
ajout = """    try:  # visage de Friday (ecran.sh)
        import friday_ecran
        RenderThread = friday_ecran.installer(sys.modules[__name__])
    except Exception as e:
        print(f"[Friday] Visage non chargé, écran d'origine : {e}")
"""
code = fichier.read_bytes().decode("utf-8")
if "\r\n" in code:  # garde les fins de ligne du fichier
    ajout = ajout.replace("\n", "\r\n")
if option == "--annuler":
    fichier.write_bytes(code.replace(ajout, "").encode("utf-8"))
elif ajout not in code:
    if code.count(repere) != 1:
        sys.exit("Cette version du chatbot est différente : rien n'a été modifié. Envoie-moi ce message.")
    shutil.copy2(fichier, copie)
    fichier.write_bytes(code.replace(repere, ajout + repere).encode("utf-8"))
FIN_CORRECTIF

# Autorise l'émoji du visage dans la personnalité, ou remet la phrase d'avant.
if [ ! -f "$CHATBOT/.env" ]; then
  echo "Fichier $CHATBOT/.env introuvable : les expressions resteront éteintes."
else
python3 - "$CHATBOT/.env" "$TEXTE" "$STYLE" <<'FIN_PHRASE'
import pathlib, re, sys
AVANT = "pas de listes, pas d'émojis, pas d'abréviations."
APRES = "pas de listes, pas d'abréviations."
CONSIGNE = (" Commence chaque réponse par un seul émoji, qui devient l'expression de ton visage et n'est jamais lu : "
            "🙂 neutre, 😄 contente ou amusée, 😢 triste ou désolée, 😮 surprise ou alarmée, 😏 malicieuse, quand tu lances une pique. "
            "Choisis d'après ce que tu dis, et 🙂 dans le doute. Aucun autre émoji ensuite, et ne parle pas de cet émoji.")
def changer(texte):
    if sys.argv[3] == "--annuler":
        return texte.replace(APRES + CONSIGNE, AVANT).replace(CONSIGNE, "")
    if CONSIGNE in texte:
        return texte
    if AVANT in texte:
        return texte.replace(AVANT, APRES + CONSIGNE, 1)
    fin = texte.rstrip()  # texte personnalisé : la consigne va à la fin
    return fin + CONSIGNE + texte[len(fin):]
env, source = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
contenu = env.read_text(encoding="utf-8")
trouve = re.search(r'^SYSTEM_PROMPT="([^"]*)"', contenu, re.M)
if trouve:
    neuf = contenu[:trouve.start(1)] + changer(trouve.group(1)) + contenu[trouve.end(1):]
    if neuf != contenu:
        env.write_text(neuf, encoding="utf-8")
    if source.exists():
        texte = source.read_text(encoding="utf-8")
        if changer(texte) != texte:
            source.write_text(changer(texte), encoding="utf-8")
    print("Personnalité : " + ("phrase d'origine remise." if sys.argv[3] == "--annuler" else "les expressions sont autorisées."))
elif sys.argv[3] != "--annuler":
    print("Pas de personnalité dans le .env : lance 04-personnalite.sh, puis relance ce script pour les expressions.")
FIN_PHRASE
fi
if [ "$STYLE" = --annuler ]; then
  rm -f "$DOSSIER/friday_ecran.py" "$DOSSIER/friday_ecran.json" "$DOSSIER/chatbot-ui.py.avant-ecran"
  echo "Écran d'origine remis. Redémarre le Pi : sudo reboot"
  exit 0
fi

cp "$ICI/ecran/friday_ecran.py" "$DOSSIER/friday_ecran.py"

python3 - "$REGLAGES" "$STYLE" "$COULEUR" "$ETEINDRE" <<'FIN_REGLAGES'
import json, sys
chemin, style, couleur, eteindre = sys.argv[1:]
try:
    with open(chemin, encoding="utf-8") as f:
        reglages = json.load(f)
except (OSError, ValueError):
    reglages = {}
reglages = {"style": "Yeux", "couleurs": {}, "eteindre_apres_s": 0, **reglages}
if style and style != reglages["style"]:
    reglages.update(style=style, couleurs={})  # chaque style a ses couleurs
if couleur:
    reglages["couleurs"] = {} if couleur == "origine" else {"parole": couleur}
if eteindre:
    reglages["eteindre_apres_s"] = int(eteindre)
with open(chemin, "w", encoding="utf-8") as f:
    json.dump(reglages, f, ensure_ascii=False, indent=2)
FIN_REGLAGES
STYLE="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["style"])' "$REGLAGES")"

echo "Essai du visage $STYLE sur le Pi (sans toucher à l'écran)..."
cd "$DOSSIER"
python3 - <<'FIN_ESSAI'
import os, sys, time
sys.path.insert(0, os.getcwd())
import friday_ecran as f
police = os.getenv("CUSTOM_FONT_PATH") or "NotoSansSC-Bold.ttf"
visage = f.Visage(f.lire_reglages(), police)
pire = 0
essais = [(etat, "") for etat in f.BOUCLES] + [("parole", humeur) for humeur in f.HUMEURS]
for etat, humeur in essais:
    nombre = min(f.BOUCLES[etat][0], 6)
    debut = time.time()
    for n in range(nombre):
        visage.octets(etat, humeur, n)
    pire = max(pire, (time.time() - debut) / nombre)
debut = time.time()
for _ in range(20):
    visage.octets("parole", "", 0)
print(f"OK. Image nouvelle : {pire * 1000:.0f} ms au pire (gardée ensuite en mémoire), image déjà vue : {(time.time() - debut) * 50:.2f} ms.")
FIN_ESSAI

# Quatre questions à Claude, avec la vraie personnalité, pour voir quelles expressions il choisit.
if [ -f "$CHATBOT/.env" ] && [ "$STYLE" != Orbe ]; then
echo "Essai des expressions avec Claude (4 questions, environ un centime)..."
cd "$CHATBOT"
timeout 120 node - "$DOSSIER" <<'FIN_CLAUDE' || echo "L'essai avec Claude a échoué. Le visage est quand même installé. Envoie-moi ce message."
const { execFileSync } = require("child_process");
const os = require("os"), path = require("path"), Module = require("module");
process.env.DOTENV_CONFIG_QUIET = "true"; // pas de message de dotenv dans l'essai
require("dotenv").config();
const dist = path.resolve("dist");
const remplacements = {
  // Chaque question est posée seule, sans l'historique ni les outils.
  "config/llm-config": { maxToolRounds: 1, updateLastMessageTime() {}, shouldResetChatHistory: () => true, systemPrompt: process.env.SYSTEM_PROMPT },
  "config/llm-tools": { llmTools: [], llmFuncMap: {} },
  "utils/dir": { chatHistoryDir: require("fs").mkdtempSync(path.join(os.tmpdir(), "essai-visage-")) },
};
process.on("exit", () => require("fs").rmSync(remplacements["utils/dir"].chatHistoryDir, { recursive: true, force: true }));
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
const { purifyTextForTTS } = require(path.join(dist, "utils"));
const humeur = (texte) => execFileSync("python3", ["-c", "import sys; sys.path.insert(0, sys.argv[1]); import friday_ecran as f; print(f.lire_humeur(sys.argv[2], '') or 'neutre')", process.argv[2], texte], { encoding: "utf8" }).trim();
(async () => {
  let emojis = 0;
  for (const question of ["J'ai enfin eu ma promotion, je suis trop content !", "Mon chat est mort ce matin.", "Je viens de voir une girafe dans mon jardin, je te jure !", "Quelle est la capitale du Pérou ?"]) {
    let reponse = "";
    dire(`  Toi : ${question}`);
    await new Promise((fin) => claude.chatWithLLMStream([{ role: "user", content: question }], (t) => { reponse += t; }, fin));
    if (erreurs.length) { dire(erreurs.join("\n")); process.exit(1); }
    if (/^\s*\p{Extended_Pictographic}/u.test(reponse)) emojis++;
    dire(`  Friday [${humeur(reponse)}] : ${purifyTextForTTS(reponse)}`);
  }
  dire(emojis === 4 ? "Les expressions fonctionnent." : `À vérifier, envoie-moi ce texte (${emojis} émoji sur 4 réponses).`);
  process.exit(0);
})();
FIN_CLAUDE
fi
echo "Visage $STYLE installé. Redémarre le Pi pour le voir : sudo reboot"
