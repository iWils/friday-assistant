#!/bin/bash
# Installe l'écoute de Friday (Parakeet v3) sur ton VPS, à côté de la voix Sarah.
# Usage : bash vps-ecoute.sh              installe ou met à jour
#         bash vps-ecoute.sh --bilan      état, mémoire, dernières durées
#         bash vps-ecoute.sh --annuler    retire tout
#
# À lancer après vps-voix.sh : il reprend ses réglages (nom, jeton, Traefik) et ne pose aucune question.
#
# Ce que ce script change sur le VPS :
#   - il crée ~/friday-vps/ecoute, avec une copie du modèle ;
#   - il construit et lance un conteneur « friday-ecoute » : 1,3 Go de mémoire au plus, 3 cœurs,
#     sans droits, système en lecture seule, aucun port ouvert ;
#   - il l'expose par ton Traefik sur https://<nom>/ecoute. Sans le jeton, il refuse tout.
#   Il ne touche ni à Traefik, ni à la voix, ni à tes autres conteneurs.
#
# Tes phrases : le son reste en mémoire le temps de l'écrire en texte. Rien n'est gardé, ni son ni texte.
# Ce qui sort du VPS : le téléchargement du modèle (GitHub), de Python (Docker Hub, PyPI). Ensuite, rien.
# Modèle : NVIDIA Parakeet TDT 0.6B v3, licence CC BY 4.0, converti par le projet sherpa-onnx.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
umask 077
BASE="$HOME/friday-vps"
DOSSIER="$BASE/ecoute"
REGLAGES="$BASE/.env"
MODELE_URL="${MODELE_URL:-https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2}"
MODELE_SHA=45894326b0394a80b928be7f80dad937e94275acd0ebbd8de356c95f4d539f9d

for c in docker curl; do command -v "$c" >/dev/null || { echo "Il manque « $c » sur ce VPS."; exit 1; }; done
if docker info >/dev/null 2>&1; then D=(docker); elif sudo docker info >/dev/null 2>&1; then D=(sudo docker); else echo "Docker ne répond pas."; exit 1; fi
"${D[@]}" compose version >/dev/null 2>&1 || { echo "Il manque « docker compose »."; exit 1; }
lire() { [ ! -f "$REGLAGES" ] || sed -n "s/^$1=//p" "$REGLAGES" | head -1; }
compose() { "${D[@]}" compose -p friday-ecoute -f "$DOSSIER/compose.yml" "$@"; }

case "${1:-}" in
  "") ;;
  --bilan)
    [ -f "$DOSSIER/compose.yml" ] || { echo "Installe d'abord : bash $0"; exit 1; }
    compose ps
    "${D[@]}" stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' friday-ecoute || true
    compose logs --tail 15 --no-log-prefix; exit 0 ;;
  --annuler)
    [ ! -f "$DOSSIER/compose.yml" ] || compose down --rmi local
    rm -rf "$DOSSIER"
    if [ -d "$BASE/voix" ]; then echo "Écoute retirée. La voix garde les réglages de $BASE/.env."; else rm -f "$REGLAGES"; rmdir "$BASE" 2>/dev/null || true; echo "Écoute retirée, réglages et jeton compris."; fi
    echo "Friday ne peut plus t'écouter tant que le Pi compte sur ce VPS."
    exit 0 ;;
  *) sed -n '3,5p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

for v in FRIDAY_NOM FRIDAY_JETON TRAEFIK_RESEAU TRAEFIK_ENTREE TRAEFIK_CERTIFICAT TRAEFIK_MIDDLEWARES; do
  printf -v "$v" '%s' "$(lire "$v")"
  [ -n "${!v}" ] || { echo "Les réglages communs manquent. Lance d'abord : bash vps-voix.sh, puis relance ce script."; exit 1; }
done
[ "$(uname -m)" = x86_64 ] || echo "Attention : ce script a été essayé sur x86_64, pas sur $(uname -m)."
"${D[@]}" network inspect "$TRAEFIK_RESEAU" >/dev/null 2>&1 || { echo "Le réseau Docker « $TRAEFIK_RESEAU » n'existe pas."; exit 1; }
if [ -z "$("${D[@]}" ps -q -f name='^friday-ecoute$')" ]; then
  libre=$(awk '/^MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ "$libre" -ge 1600 ] || { echo "Seulement $libre Mo de mémoire disponibles : il en faut 1600 pour ne pas gêner tes autres conteneurs."; exit 1; }
fi
[ "$(df -Pm "$HOME" | awk 'NR==2{print $4}')" -ge 4000 ] || { echo "Il faut 4 Go libres sur le disque."; exit 1; }

mkdir -p "$DOSSIER"
cd "$DOSSIER"
if ! echo "$MODELE_SHA  modele.tar.bz2" | sha256sum -c --status 2>/dev/null; then
  echo "Téléchargement du modèle (490 Mo)..."
  curl -fL --progress-bar -o modele.tar.bz2 "$MODELE_URL"
  echo "$MODELE_SHA  modele.tar.bz2" | sha256sum -c --status || { rm -f modele.tar.bz2; echo "Le modèle téléchargé n'est pas celui attendu : je m'arrête."; exit 1; }
fi
cp "$ICI/ecoute/serveur.py" serveur.py
cp "$ICI/ecoute/Dockerfile" Dockerfile
{ cat <<FIN
name: friday-ecoute
services:
  ecoute:
    build: .
    image: friday-ecoute:local
    container_name: friday-ecoute
    restart: unless-stopped
    environment:
      FRIDAY_JETON: \${FRIDAY_JETON:?}
    networks: [traefik]
    mem_limit: 1300m
    memswap_limit: 1300m
    cpus: 3
    pids_limit: 100
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    logging:
      options: {max-size: "1m", max-file: "2"}
    labels:
      - "traefik.enable=true"
      - "traefik.docker.network=$TRAEFIK_RESEAU"
      - "traefik.http.routers.friday-ecoute.rule=Host(\`$FRIDAY_NOM\`) && Path(\`/ecoute\`)"
      - "traefik.http.routers.friday-ecoute.entrypoints=$TRAEFIK_ENTREE"
      - "traefik.http.services.friday-ecoute.loadbalancer.server.port=8080"
FIN
# Même HTTPS que la voix, qui marche déjà.
if [ "$TRAEFIK_CERTIFICAT" != aucun ] || grep -q 'friday-voix\.tls=true' "$BASE/voix/compose.yml" 2>/dev/null; then
  echo "      - \"traefik.http.routers.friday-ecoute.tls=true\""
fi
[ "$TRAEFIK_CERTIFICAT" = aucun ] || echo "      - \"traefik.http.routers.friday-ecoute.tls.certresolver=$TRAEFIK_CERTIFICAT\""
[ "$TRAEFIK_MIDDLEWARES" = aucun ] || echo "      - \"traefik.http.routers.friday-ecoute.middlewares=$TRAEFIK_MIDDLEWARES\""
cat <<FIN
networks:
  traefik:
    external: true
    name: $TRAEFIK_RESEAU
FIN
} > compose.yml
ln -sfn ../.env .env

echo "Construction (3 à 5 minutes la première fois)..."
compose build --quiet
compose up -d
echo "Attente de l'écoute..."
for i in $(seq 1 90); do
  compose logs --no-log-prefix 2>/dev/null | grep -q '^Écoute prête' && break
  [ "$i" != 90 ] || { echo "ÉCHEC : l'écoute ne démarre pas."; compose logs --tail 20; exit 1; }
  sleep 1
done
echo "OK : l'écoute tourne"

url="https://$FRIDAY_NOM/ecoute"
for i in $(seq 1 30); do
  recu="$(curl -s --max-time 10 -o /dev/null -D - -w 'code %{http_code}' "$url" 2>&1 || true)"
  if grep -qi '^x-friday: ecoute' <<<"$recu"; then break; fi
  [ "$i" != 30 ] || {
    code="$(sed -n 's/.*code //p' <<<"$recu")"
    echo "ÉCHEC : le conteneur marche, mais $url ne mène pas à lui (réponse $code)."
    case "$code" in
      000) echo "Regarde le DNS, ou le certificat : curl -v $url" ;;
      30*) echo "Une redirection arrive avant : Authelia est sans doute imposée au point d'entrée $TRAEFIK_ENTREE. Il faut l'exempter pour $FRIDAY_NOM." ;;
      404) echo "Traefik ne connaît pas la route. Si la voix répond, envoie-moi ce message." ;;
    esac
    exit 1; }
  sleep 3
done
grep -q 'code 401' <<<"$recu" || { echo "ÉCHEC : sans jeton, l'écoute aurait dû refuser. J'arrête le conteneur."; compose down; exit 1; }
echo "OK : sans jeton, l'écoute refuse"

# Une phrase en français fournie avec le modèle. Le jeton passe par l'entrée standard, hors de la liste des processus.
essai="$(mktemp)"; trap 'rm -f "$essai"' EXIT
"${D[@]}" exec friday-ecoute sh -c 'cat "$MODELE/test_wavs/fr.wav"' > "$essai"
rep="$(printf 'header = "Authorization: Bearer %s"\n' "$FRIDAY_JETON" | curl -sS --max-time 60 -K - -w ' (%{time_total} s, réponse %{http_code})' -H 'Content-Type: audio/wav' -H 'Expect:' --data-binary "@$essai" "$url")" || true
grep -q 'réponse 200' <<<"$rep" || { echo "ÉCHEC de l'essai : ${rep:-aucune réponse}"; exit 1; }
echo "OK : phrase d'essai comprise : $rep"
"${D[@]}" stats --no-stream --format 'Mémoire : {{.MemUsage}}' friday-ecoute
echo
echo "C'est prêt. Sur le Pi, lance maintenant 13-ecoute.sh."
