#!/bin/bash
# Mesure Kroko, un petit modèle d'écoute, sur ton Pi : vitesse, mémoire, et ce qu'il comprend de ta voix.
# Usage : bash essai-kroko.sh     (à lancer sur le Pi, sans sudo, 5 à 10 minutes)
#
# Rien n'est installé ni modifié : tout va dans un dossier temporaire, effacé à la fin, même avec Ctrl+C.
# Téléchargé : le modèle (GitHub, 57 Mo) et sherpa-onnx (PyPI, 19 Mo). Rien n'est envoyé :
# tes dernières questions, déjà gardées par le chatbot, sont relues sur place.
# Si la mémoire libre du Pi passe sous 40 Mo, l'essai s'arrête tout seul.
set -euo pipefail
[ "$(id -u)" != 0 ] || [ -n "${FORCER:-}" ] || { echo "Lance ce script sans sudo."; exit 1; }
CHATBOT="${CHATBOT:-$HOME/whisplay-ai-chatbot}"
URL=https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-fr-kroko-2025-08-06.tar.bz2
SHA=e6ffd3dc43725cd6c8137b05c739f15607d0df946b9b90eb141e10059efca024
PY="$HOME/mot-eveil/venv/bin/python"; [ -x "$PY" ] || PY=python3
libre() { awk '/^MemAvailable/{print int($2/1024)}' /proc/meminfo; }
echange() { awk '/^SwapTotal/{t=$2}/^SwapFree/{f=$2}END{print int((t-f)/1024)}' /proc/meminfo; }
command -v sox >/dev/null || { echo "Il manque sox."; exit 1; }
[ "$(df -Pm "$HOME" | awk 'NR==2{print $4}')" -ge 500 ] || { echo "Il faut 500 Mo libres sur la carte."; exit 1; }

T="$(mktemp -d "$HOME/.essai-kroko.XXXXXX")"; pid=
trap '[ -z "$pid" ] || kill -9 "$pid" 2>/dev/null || true; rm -rf "$T"' EXIT
trap 'exit 130' INT TERM
export TMPDIR="$T"

echo "1/3 Téléchargement..."
curl -fsSL -o "$T/m.tar.bz2" "$URL"
echo "$SHA  $T/m.tar.bz2" | sha256sum -c --status || { echo "Le modèle téléchargé n'est pas celui attendu : je m'arrête."; exit 1; }
paquets=(sherpa-onnx==2.0.4); "$PY" -c "import numpy" 2>/dev/null || paquets+=(numpy)
"$PY" -m pip install -q --no-cache-dir --disable-pip-version-check --only-binary :all: --target "$T/py" "${paquets[@]}"
mkdir "$T/m"
"$PY" - "$T" <<'FIN_TAR'
import os, sys, tarfile
t = sys.argv[1]
with tarfile.open(f"{t}/m.tar.bz2", "r|bz2") as a:
    for m in a:
        nom = os.path.basename(m.name)
        if nom in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt"):
            with open(f"{t}/m/{nom}", "wb") as f:
                e = a.extractfile(m)
                while b := e.read(1 << 20):
                    f.write(b)
FIN_TAR
rm "$T/m.tar.bz2"
cat > "$T/m/clips.txt" <<'FIN_CLIPS'
@@CLIPS@@
FIN_CLIPS
cat > "$T/essai.py" <<'FIN_PY'
@@PROG@@
FIN_PY

echo "2/3 Mesure, pendant que Friday reste en marche. Évite de lui parler."
depart=$(libre); ech=$(echange); mini=$depart
PYTHONPATH="$T/py" nice -n 5 "$PY" "$T/essai.py" "$T/m" "$CHATBOT/data/recordings" > "$T/sortie" 2> "$T/erreurs" &
pid=$!; arrete=non; vu=0
montrer() { local n; n=$(wc -l < "$T/sortie"); [ "$n" -le "$vu" ] || { sed -n "$((vu + 1)),${n}p" "$T/sortie" | grep -v '^FIN$' || true; vu=$n; }; }
while kill -0 "$pid" 2>/dev/null; do
  m=$(libre); [ "$m" -ge "$mini" ] || mini=$m
  if [ "$m" -lt "${PLANCHER:-40}" ]; then kill -9 "$pid" 2>/dev/null || true; arrete=oui; break; fi
  montrer; sleep 0.3
done
wait "$pid" 2>/dev/null || true; pid=
montrer

echo "3/3 Mémoire du Pi"
echo "  Libre avant : $depart Mo. Au plus bas pendant l'essai : $mini Mo. Mémoire d'échange en plus : $(($(echange) - ech)) Mo."
command -v vcgencmd >/dev/null && echo "  Température : $(vcgencmd measure_temp | cut -d= -f2)"
if [ "$arrete" = oui ]; then echo "J'ai arrêté l'essai : le Pi manquait de mémoire. C'est déjà une réponse."
elif ! grep -q '^FIN$' "$T/sortie"; then echo "ÉCHEC de l'essai :"; tail -5 "$T/erreurs"
else echo "Terminé."; fi
echo "Copie-moi tout ce qui est affiché. Le dossier temporaire est effacé."
