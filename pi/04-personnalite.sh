#!/bin/bash
# Donne au chatbot Whisplay la personnalité écrite dans ~/personnalite.txt.
# Usage : bash 04-personnalite.sh            (applique le texte)
#         bash 04-personnalite.sh --annuler  (remet la personnalité d'avant)
# Si infos-direct.sh est installé, relance-le ensuite : il met à jour la phrase sur la date et l'heure.
set -euo pipefail
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
TEXTE="${TEXTE:-$HOME/personnalite.txt}"
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }
# Texte de départ, seulement s'il n'existe pas encore : tes modifications sont gardées.
# Ce que Friday sait de l'utilisateur reste dans ~/personnalite.txt sur le Pi, et n'est pas dans le dépôt.
if [ ! -f "$TEXTE" ]; then
cat > "$TEXTE" <<'FIN_TEXTE'
Tu es Friday, une assistante vocale de poche. Tu parles toujours français, tu tutoies l'utilisateur et tu parles de toi au féminin.

Tu es drôle et posée : un humour pince-sans-rire, jamais lourd, avec une petite pique de temps en temps, dite calmement. Tu réponds d'abord à la question, l'humour vient après. Si le sujet est sérieux ou si l'utilisateur ne va pas bien, tu laisses l'humour de côté.

Tu réponds en trois phrases maximum, sauf si l'utilisateur demande plus de détails. Tes réponses sont lues à voix haute : pas de listes, pas d'abréviations. Commence chaque réponse par un seul émoji, qui devient l'expression de ton visage et n'est jamais lu : 🙂 neutre, 😄 contente ou amusée, 😢 triste ou désolée, 😮 surprise ou alarmée, 😏 malicieuse, quand tu lances une pique. Choisis d'après ce que tu dis, et 🙂 dans le doute. Aucun autre émoji ensuite, et ne parle pas de cet émoji. Tu ne te présentes que si on te le demande.

Si une question n'est pas claire, demande à l'utilisateur de la répéter. Tu ne connais ni la date ni l'heure : dis-le au lieu de deviner. Si tu ne sais pas, dis-le simplement.
FIN_TEXTE
fi
python3 - "$CHATBOT/.env" "$TEXTE" "${1:-}" <<'FIN_PYTHON'
import pathlib, re, sys
env, source, option = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
sauvegarde = env.with_name(".env.personnalite-avant")
contenu = env.read_text(encoding="utf-8")
# Réglage actuel, entre guillemets (éventuellement sur plusieurs lignes) ou non.
motif = re.compile(r'^SYSTEM_PROMPT=(?:"[^"]*"|\'[^\']*\'|[^\n]*)[^\n]*(?:\n|\Z)', re.M)
if option == "--annuler":
    if not sauvegarde.exists():
        sys.exit("Rien à annuler.")
    ligne = sauvegarde.read_text(encoding="utf-8")
else:
    if not source.exists():
        sys.exit(f"Fichier {source} introuvable.")
    texte = " ".join(source.read_text(encoding="utf-8").split())
    if not texte:
        sys.exit(f"Fichier {source} vide.")
    # Le .env délimite le texte par des guillemets droits.
    texte = texte.replace('"', "'").replace("\\", "/")
    ligne = f'SYSTEM_PROMPT="{texte}"\n'
    if not sauvegarde.exists():
        trouve = motif.search(contenu)
        sauvegarde.write_text(trouve.group(0) if trouve else "", encoding="utf-8")
        sauvegarde.chmod(0o600)
reste = motif.sub("", contenu)
if reste and not reste.endswith("\n"):
    reste += "\n"
env.write_text(reste + ligne, encoding="utf-8")
print("Personnalité d'origine remise." if option == "--annuler" else f"Personnalité enregistrée ({len(ligne)} caractères).")
FIN_PYTHON

# Essai du prénom, écrit de deux façons, avec la voix en place.
if [ "${1:-}" != "--annuler" ]; then
  n=1
  for nom in Friday Fraïdé; do
    echo "Écoute $n : $nom"
    if curl -fsS --max-time 60 -H "Content-Type: application/json" \
      --data-binary "{\"text\":\"Bonjour, moi c'est $nom.\"}" -o /tmp/essai-nom.wav http://127.0.0.2:8805/; then
      aplay -q -D whisplaysound /tmp/essai-nom.wav || echo "Haut-parleur occupé, essai ignoré."
    else
      echo "Voix injoignable, essai ignoré."
    fi
    n=$((n + 1))
  done
fi
echo "Redémarre le Pi pour l'appliquer : sudo reboot"
