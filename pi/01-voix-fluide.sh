#!/bin/bash
# Branche la voix de Friday sur le chatbot Whisplay et rend la voix fluide.
# Ordre des voix : Sarah sur ton VPS (si elle est branchée), puis Edge TTS, puis SVOX Pico.
# Usage : bash 01-voix-fluide.sh [Henri|Denise|Eloise]   choisit la voix d'Edge (sans prénom : garde tout en place)
#         bash 01-voix-fluide.sh --sarah                 branche Sarah (demande l'adresse et le jeton du VPS)
#         bash 01-voix-fluide.sh --sans-sarah            la débranche et efface le jeton
set -euo pipefail
ICI="$(dirname "$(readlink -f "$0")")"  # le dépôt : le code installé est dans le dossier voisin
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
UNITE=/etc/systemd/system/voix-edge.service
VPS="$HOME/voix/vps.env"
SARAH=
case "${1:-}" in --sarah|--sans-sarah) SARAH="$1"; shift ;; esac
VOIX="${1:-$(sed -n 's/^Environment=VOIX=fr-FR-\(.*\)Neural$/\1/p' "$UNITE" 2>/dev/null || true)}"
VOIX="${VOIX:-Eloise}"
case "$VOIX" in Henri|Denise|Eloise) ;; *) echo "Voix inconnue : $VOIX (choisis Henri, Denise ou Eloise)"; exit 1 ;; esac
[ "$(id -u)" != 0 ] || { echo "Lance ce script sans sudo."; exit 1; }
[ -f "$CHATBOT/.env" ] || { echo "Fichier $CHATBOT/.env introuvable."; exit 1; }
command -v pico2wave >/dev/null || { echo "Pico manque : sudo apt install -y libttspico-utils"; exit 1; }
python3 -c "import edge_tts" 2>/dev/null || { echo "Edge TTS manque : python3 -m pip install 'edge-tts>=7.4.2' --break-system-packages"; exit 1; }

if [ "$SARAH" = --sarah ]; then
  read -r -p "Adresse du VPS (https://...) : " VPS_URL
  VPS_URL="${VPS_URL%/}"; VPS_URL="${VPS_URL%/voix}"
  [[ "$VPS_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || { echo "Il faut une adresse comme https://friday.mondomaine.fr"; exit 1; }
  read -r -s -p "Jeton (il ne s'affiche pas) : " VPS_JETON; echo
  [[ "$VPS_JETON" =~ ^[0-9a-f]{64}$ ]] || { echo "Ce jeton n'est pas complet : 64 caractères attendus, ${#VPS_JETON} reçus."; exit 1; }
  code="$(printf 'header = "Authorization: Bearer %s"\n' "$VPS_JETON" | curl -s --max-time 15 -K - -o /dev/null -w '%{http_code}' "$VPS_URL/voix" || true)"
  case "$code" in
    200) echo "OK : le VPS reconnaît le Pi" ;;
    401) echo "Le VPS refuse ce jeton. Rien n'a changé."; exit 1 ;;
    *) echo "Le VPS ne répond pas comme prévu à $VPS_URL/voix (réponse $code). Rien n'a changé."; exit 1 ;;
  esac
  mkdir -p "$HOME/voix"
  (umask 077; printf 'VPS_URL=%s\nVPS_JETON=%s\n' "$VPS_URL" "$VPS_JETON" > "$VPS.neuf")
  mv "$VPS.neuf" "$VPS"
elif [ "$SARAH" = --sans-sarah ]; then
  rm -f "$VPS"
fi

empreinte() { { cat "$CHATBOT/.env" "$CHATBOT"/dist/utils/index.js "$CHATBOT"/dist/core/StreamResponsor.js 2>/dev/null || true; } | sha256sum; }
AVANT=$(empreinte)

mkdir -p "$HOME/voix"
cp "$ICI/voix-fluide/voix_edge.py" "$HOME/voix/voix_edge.py"

sudo tee "$UNITE" >/dev/null <<FIN_SERVICE
[Unit]
Description=Voix de Friday (Sarah sur le VPS, Edge TTS, Pico)
After=network.target

[Service]
User=$USER
Environment=VOIX=fr-FR-${VOIX}Neural
EnvironmentFile=-$VPS
ExecStart=$(command -v python3) $HOME/voix/voix_edge.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
FIN_SERVICE
sudo systemctl daemon-reload
sudo systemctl enable voix-edge.service
sudo systemctl restart voix-edge.service

# Réglages du chatbot. La première version du .env est gardée dans .env.avant-edge.
[ -f "$CHATBOT/.env.avant-edge" ] || cp -p "$CHATBOT/.env" "$CHATBOT/.env.avant-edge"
regler() {
  if grep -q "^$1=" "$CHATBOT/.env"; then
    sed -i "s|^$1=.*|$1=$2|" "$CHATBOT/.env"
  else
    [ -z "$(tail -c1 "$CHATBOT/.env")" ] || echo >> "$CHATBOT/.env"
    echo "$1=$2" >> "$CHATBOT/.env"
  fi
}
regler TTS_SERVER piper-http
# 127.0.0.2 désigne aussi le Pi. Avec 127.0.0.1, le chatbot lancerait Piper lui-même.
regler PIPER_HTTP_HOST http://127.0.0.2
regler PIPER_HTTP_PORT 8805

# Le chatbot coupe la réponse à chaque virgule et attend entre les morceaux.
# On le fait parler par phrases entières. Copies d'origine en .avant-fluide.
python3 - "$CHATBOT" <<'FIN_CORRECTIF'
import pathlib, shutil, sys
racine = pathlib.Path(sys.argv[1])
decoupe = [
    (r"/.*?([。！？!?，,]|(?<!\d)\.)(?=\s|$)/gs", r"/.*?([。！？!?]|(?<!\d)\.)(?=\s|$)/gs"),
    ("text.slice(lastIndex).trim()", "text.slice(lastIndex).trimStart()"),
]
file_attente = [
    ("return (this.firstTTSPromise || Promise.resolve({ duration: 0 })).then(enqueue, enqueue);",
     "return Promise.resolve().then(enqueue);"),
]
for nom, changements in (
    ("dist/utils/index.js", decoupe),
    ("src/utils/index.ts", decoupe),
    ("dist/core/StreamResponsor.js", file_attente),
    ("src/core/StreamResponsor.ts", file_attente),
):
    f = racine / nom
    if not f.exists():
        print(f"{nom} : introuvable, non modifié")
        continue
    texte = f.read_text(encoding="utf-8")
    neuf, faits, deja = texte, 0, 0
    for avant, apres in changements:
        if neuf.count(avant) == 1:
            neuf = neuf.replace(avant, apres)
            faits += 1
        elif apres in neuf:
            deja += 1
    if faits:
        copie = f.with_name(f.name + ".avant-fluide")
        if not copie.exists():
            shutil.copy2(f, copie)
        f.write_text(neuf, encoding="utf-8")
    etat = "corrigé" if faits + deja == len(changements) else "VERSION DIFFÉRENTE, à me signaler"
    print(f"{nom} : {etat}")
FIN_CORRECTIF

echo "Essai de la voix..."
for i in $(seq 1 20); do
  curl -s --max-time 1 -o /dev/null http://127.0.0.2:8805/ && break
  sleep 1
done
curl -fsS --max-time 60 -H "Content-Type: application/json" \
  --data-binary '{"text":"Ma nouvelle voix est prête."}' -o /tmp/essai-voix.wav http://127.0.0.2:8805/
aplay -q -D whisplaysound /tmp/essai-voix.wav || echo "La voix est prête, mais le haut-parleur était occupé."
journalctl -u voix-edge.service -n 4 --no-pager -o cat || true
if [ -f "$VPS" ]; then QUI="Sarah, puis $VOIX, puis Pico"; else QUI="$VOIX, puis Pico"; fi
if [ "$(empreinte)" = "$AVANT" ]; then
  echo "C'est installé avec ces voix : $QUI. Pas besoin de redémarrer."
else
  echo "C'est installé avec ces voix : $QUI. Redémarre le Pi pour que le chatbot les utilise : sudo reboot"
fi
