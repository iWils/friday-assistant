#!/bin/bash
# Installe la voix de Friday (Supertonic 3, « Sarah ») sur ton VPS, derrière ton Traefik.
# Usage : bash vps-voix.sh                  installe ou met à jour
#         bash vps-voix.sh --essai "Texte"  fait un MP3 d'essai
#         bash vps-voix.sh --bilan          état, mémoire, dernières durées
#         bash vps-voix.sh --jeton          affiche ce qu'il faut saisir sur le Pi
#         bash vps-voix.sh --annuler        retire tout
#
# Ce que ce script change sur le VPS :
#   - il crée ~/friday-vps : réglages et jeton secret (.env, lisible par toi seul), et voix/ avec une
#     copie du modèle, pour ne plus dépendre du projet, archivé depuis septembre 2026 ;
#   - il construit et lance un conteneur « friday-voix » : 700 Mo de mémoire au plus, 2 cœurs,
#     sans droits, système en lecture seule, aucun port ouvert ;
#   - il l'expose par ton Traefik, avec des étiquettes comme pour tes autres services, sur
#     https://<nom>/voix. Sans le jeton, il refuse tout.
#   Il ne touche ni à Traefik, ni à tes autres conteneurs.
#
# Ce qui sort du VPS : le téléchargement du modèle (GitHub), de Python (Docker Hub, PyPI). Ensuite, rien.
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
umask 077
BASE="$HOME/friday-vps"
DOSSIER="$BASE/voix"
REGLAGES="$BASE/.env"
MODELE_URL="${MODELE_URL:-https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2}"
MODELE_SHA=82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427

for c in docker curl openssl; do command -v "$c" >/dev/null || { echo "Il manque « $c » sur ce VPS."; exit 1; }; done
if docker info >/dev/null 2>&1; then D=(docker); elif sudo docker info >/dev/null 2>&1; then D=(sudo docker); else echo "Docker ne répond pas."; exit 1; fi
"${D[@]}" compose version >/dev/null 2>&1 || { echo "Il manque « docker compose »."; exit 1; }
lire() { [ ! -f "$REGLAGES" ] || sed -n "s/^$1=//p" "$REGLAGES" 2>/dev/null | head -1 || true; }
compose() { "${D[@]}" compose -p friday-voix -f "$DOSSIER/compose.yml" "$@"; }
installe() { [ -f "$DOSSIER/compose.yml" ] || { echo "Installe d'abord : bash $0"; exit 1; }; }

# Le jeton passe par l'entrée standard, pour ne pas apparaître dans la liste des processus.
appeler() { local jeton="$1"; shift; printf 'header = "Authorization: Bearer %s"\n' "$jeton" | curl -sS --max-time 60 -K - "$@"; }

montrer_jeton() {
  echo "À saisir sur le Pi, quand 01-voix-fluide.sh --sarah le demande :"
  echo "  adresse : https://$(lire FRIDAY_NOM)"
  echo "  jeton   : $(lire FRIDAY_JETON)"
  echo "Garde ce jeton pour toi : ne le colle pas dans une conversation."
}

essayer() {
  local corps code
  corps="$(printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n\t' '  ')"
  code="$(appeler "$(lire FRIDAY_JETON)" -o "$BASE/essai.mp3" -w '%{http_code} %{time_total}' -H 'Content-Type: application/json' --data-binary "{\"text\":\"$corps\"}" "https://$(lire FRIDAY_NOM)/voix")" || true
  case "$code" in
    200\ *) echo "OK : la voix répond en ${code#* } s. Le son est dans $BASE/essai.mp3" ;;
    *) echo "ÉCHEC de l'essai (réponse : ${code:-aucune})."; return 1 ;;
  esac
}

case "${1:-}" in
  "") ;;
  --essai) installe; essayer "${2:-Salut, c\'est Friday. Il est 15h12 et il fait 8 °C.}"; exit ;;
  --jeton) installe; montrer_jeton; exit 0 ;;
  --bilan)
    installe; compose ps
    "${D[@]}" stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' friday-voix || true
    compose logs --tail 15 --no-log-prefix; exit 0 ;;
  --annuler)
    [ -f "$DOSSIER/compose.yml" ] && compose down --rmi local
    rm -rf "$DOSSIER" "$BASE/essai.mp3"
    if [ -d "$BASE/ecoute" ]; then echo "Voix retirée. L'écoute garde les réglages de $BASE/.env."; else rm -f "$REGLAGES"; rmdir "$BASE" 2>/dev/null || true; echo "Voix retirée, réglages et jeton compris."; fi
    echo "Sur le Pi : bash ~/scripts/01-voix-fluide.sh --sans-sarah"
    exit 0 ;;
  *) sed -n '3,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

[ "$(uname -m)" = x86_64 ] || echo "Attention : ce script a été essayé sur x86_64, pas sur $(uname -m)."
if [ -z "$("${D[@]}" ps -q -f name='^friday-voix$')" ]; then
  libre=$(awk '/^MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ "$libre" -ge 1000 ] || { echo "Seulement $libre Mo de mémoire disponibles : il en faut 1000 pour ne pas gêner tes autres conteneurs."; exit 1; }
fi
[ "$(df -Pm "$HOME" | awk 'NR==2{print $4}')" -ge 3000 ] || { echo "Il faut 3 Go libres sur le disque."; exit 1; }
mkdir -p "$DOSSIER"

# Réglages : on reprend ceux de tes services déjà derrière Traefik, et tu confirmes.
etiquettes="$("${D[@]}" ps -q | xargs -r "${D[@]}" inspect --format '{{range $k, $v := .Config.Labels}}{{$k}}={{$v}}{{"\n"}}{{end}}' | grep -i '^traefik\.' || true)"
frequent() { sort | uniq -c | sort -rn | awk 'NR==1{$1="";sub(/^ /,"");print}'; }
valeurs() { { grep -iE "^traefik\.$1=" || true; } <<<"$etiquettes" | cut -d= -f2-; }
traefik="$("${D[@]}" ps --format '{{.ID}} {{.Image}}' | awk '$2 ~ /(^|\/)traefik(:|@|$)/{print $1; exit}')"
[ -n "$traefik" ] || { echo "Je ne trouve pas de conteneur Traefik en marche."; exit 1; }

demander() { # nom, question, proposition
  local actuel rep; actuel="$(lire "$1")"; actuel="${actuel:-$3}"
  read -r -p "$2${actuel:+ [$actuel]} : " rep || true
  printf -v "$1" '%s' "${rep:-$actuel}"
}
reseau="$(valeurs 'docker\.network' | frequent)"
[ -n "$reseau" ] || reseau="$("${D[@]}" inspect --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}' "$traefik" | grep -viE '^(bridge|host|none)$|socket' | head -1 || true)"
entree="$(valeurs 'http\.routers\.[^.]+\.entrypoints' | tr ',' '\n' | grep -viE '^(web|http|traefik)$' | frequent || true)"
certificat="$(valeurs 'http\.routers\.[^.]+\.tls\.certresolver' | frequent)"
tls="$(valeurs 'http\.routers\.[^.]+\.tls' | grep -i true | frequent || true)"
protection="$(valeurs 'http\.routers\.[^.]+\.middlewares' | tr ',' '\n' | grep -iE 'crowdsec|bouncer' | frequent || true)"
domaine="$(valeurs 'http\.routers\.[^.]+\.rule' | grep -oE '`[A-Za-z0-9.-]+\.[A-Za-z]+`' | tr -d '`' | sed 's/^[^.]*\.//' | grep -F . | frequent || true)"

echo "Réglages trouvés dans tes services. Entrée pour garder la proposition, ou tape une autre valeur."
demander FRIDAY_NOM "Nom public pour Friday" "${domaine:+friday.$domaine}"
demander TRAEFIK_RESEAU "Réseau Docker de Traefik" "$reseau"
demander TRAEFIK_ENTREE "Point d'entrée HTTPS de Traefik" "${entree:-websecure}"
demander TRAEFIK_CERTIFICAT "Certificat (certresolver, « aucun » s'il n'y en a pas)" "${certificat:-aucun}"
demander TRAEFIK_MIDDLEWARES "Protection CrowdSec (middleware, « aucun » sinon)" "${protection:-aucun}"
propre() { [[ "$2" =~ $3 ]] || { echo "Valeur refusée pour $1 : « $2 »"; exit 1; }; }
propre "le nom" "$FRIDAY_NOM" '^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$'
# Un middleware inconnu rend toute la route introuvable (404). Ceux d'un fichier (@file) ne se vérifient pas d'ici.
connu() {
  local n
  for n in ${1//,/ }; do
    case "$n" in
      aucun|*@file) ;;
      *) grep -qiF "traefik.http.middlewares.${n%@docker}." <<<"$etiquettes" || { echo "Traefik ne connaît pas de middleware « $n » parmi tes conteneurs. S'il est dans un fichier de Traefik, écris « $n@file »."; return 1; } ;;
    esac
  done
}
until connu "$TRAEFIK_MIDDLEWARES"; do
  rep=; read -r -p "Protection CrowdSec (middleware) [aucun] : " rep || true
  TRAEFIK_MIDDLEWARES="${rep:-aucun}"
done
for v in TRAEFIK_RESEAU TRAEFIK_ENTREE TRAEFIK_CERTIFICAT TRAEFIK_MIDDLEWARES; do propre "$v" "${!v}" '^[A-Za-z0-9_.@,-]+$'; done
"${D[@]}" network inspect "$TRAEFIK_RESEAU" >/dev/null 2>&1 || { echo "Le réseau Docker « $TRAEFIK_RESEAU » n'existe pas."; exit 1; }
FRIDAY_JETON="$(lire FRIDAY_JETON)"
[ -n "$FRIDAY_JETON" ] || FRIDAY_JETON="$(openssl rand -hex 32)"
{ grep -vE '^(FRIDAY_NOM|FRIDAY_JETON|TRAEFIK_(RESEAU|ENTREE|CERTIFICAT|MIDDLEWARES))=' "$REGLAGES" 2>/dev/null || true
  for v in FRIDAY_NOM FRIDAY_JETON TRAEFIK_RESEAU TRAEFIK_ENTREE TRAEFIK_CERTIFICAT TRAEFIK_MIDDLEWARES; do echo "$v=${!v}"; done
} > "$REGLAGES.neuf"
mv "$REGLAGES.neuf" "$REGLAGES"

if ! getent ahosts "$FRIDAY_NOM" >/dev/null; then
  echo "Le nom $FRIDAY_NOM n'existe pas encore dans ton DNS. Crée-le chez ton fournisseur de nom de domaine (même adresse que tes autres services), attends quelques minutes, puis relance ce script. Tes réponses sont gardées."
  exit 1
fi

cd "$DOSSIER"
if ! echo "$MODELE_SHA  modele.tar.bz2" | sha256sum -c --status 2>/dev/null; then
  echo "Téléchargement du modèle..."
  curl -fL --progress-bar -o modele.tar.bz2 "$MODELE_URL"
  echo "$MODELE_SHA  modele.tar.bz2" | sha256sum -c --status || { rm -f modele.tar.bz2; echo "Le modèle téléchargé n'est pas celui attendu : je m'arrête."; exit 1; }
fi
cp "$ICI/voix/texte.py" texte.py
cp "$ICI/voix/serveur.py" serveur.py
cp "$ICI/voix/Dockerfile" Dockerfile
{ cat <<FIN
name: friday-voix
services:
  voix:
    build: .
    image: friday-voix:local
    container_name: friday-voix
    restart: unless-stopped
    environment:
      FRIDAY_JETON: \${FRIDAY_JETON:?}
    networks: [traefik]
    mem_limit: 700m
    memswap_limit: 700m
    cpus: 2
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
      - "traefik.http.routers.friday-voix.rule=Host(\`$FRIDAY_NOM\`) && Path(\`/voix\`)"
      - "traefik.http.routers.friday-voix.entrypoints=$TRAEFIK_ENTREE"
      - "traefik.http.services.friday-voix.loadbalancer.server.port=8080"
FIN
if [ "$TRAEFIK_CERTIFICAT" != aucun ]; then
  echo "      - \"traefik.http.routers.friday-voix.tls=true\""
  echo "      - \"traefik.http.routers.friday-voix.tls.certresolver=$TRAEFIK_CERTIFICAT\""
elif [ -n "$tls" ]; then
  echo "      - \"traefik.http.routers.friday-voix.tls=true\""
fi
[ "$TRAEFIK_MIDDLEWARES" = aucun ] || echo "      - \"traefik.http.routers.friday-voix.middlewares=$TRAEFIK_MIDDLEWARES\""
cat <<FIN
networks:
  traefik:
    external: true
    name: $TRAEFIK_RESEAU
FIN
} > compose.yml
ln -sfn ../.env .env

echo "Construction (2 à 3 minutes la première fois)..."
compose build --quiet
compose up -d
echo "Attente de la voix..."
for i in $(seq 1 60); do
  compose logs --no-log-prefix 2>/dev/null | grep -q '^Voix prête' && break
  [ "$i" != 60 ] || { echo "ÉCHEC : la voix ne démarre pas."; compose logs --tail 20; exit 1; }
  sleep 1
done
echo "OK : la voix tourne"

url="https://$FRIDAY_NOM/voix"
for i in $(seq 1 30); do
  recu="$(curl -s --max-time 10 -o /dev/null -D - -w 'code %{http_code}' "$url" 2>&1 || true)"
  if grep -qi '^x-friday: voix' <<<"$recu"; then break; fi
  [ "$i" != 30 ] || {
    code="$(sed -n 's/.*code //p' <<<"$recu")"
    echo "ÉCHEC : le conteneur marche, mais $url ne mène pas à lui (réponse $code)."
    case "$code" in
      000)
        if [ "$(curl -sk --max-time 10 -o /dev/null -w '%{http_code}' "$url" || true)" = 404 ]; then
          echo "Traefik répond, mais ne connaît pas ce conteneur. S'il ne voit plus Docker, son journal contient « Provider error » ou « unable to parse docker host » :"
          echo "vérifie alors que DOCKER_HOST vaut une adresse complète dans son compose, par exemple tcp://dockersocket:2375."
        else
          echo "Regarde le DNS, ou le certificat : curl -v $url"
        fi ;;
      30*) echo "Une redirection arrive avant : Authelia est sans doute imposée au point d'entrée $TRAEFIK_ENTREE. Il faut l'exempter pour $FRIDAY_NOM." ;;
      404) echo "Traefik ne connaît pas la route : vérifie le réseau, le point d'entrée et le middleware (« aucun » dans le doute), puis relance ce script." ;;
    esac
    exit 1; }
  sleep 3
done
grep -q 'code 401' <<<"$recu" || { echo "ÉCHEC : sans jeton, la voix aurait dû refuser. J'arrête le conteneur."; compose down; exit 1; }
echo "OK : sans jeton, la voix refuse"
essayer "Salut, c'est Friday. Il est 15h12 et il fait 8 °C."
essayer "Oui, bien sûr." # la mesure qui compte : une phrase courte
"${D[@]}" stats --no-stream --format 'Mémoire : {{.MemUsage}}' friday-voix
echo
montrer_jeton
