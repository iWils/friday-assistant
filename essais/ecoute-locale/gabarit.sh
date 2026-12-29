#!/bin/bash
# Mesure si ce VPS peut écouter et parler pour Friday, sans Google. À lancer sur le VPS.
# Usage : bash essai-ecoute-vps.sh
#
# Tout se passe dans un conteneur jetable : 2 Gio de mémoire au plus, processeur laissé en priorité
# à tes autres conteneurs, aucun port ouvert, aucun dossier du VPS partagé. Il télécharge environ
# 1,9 Go (github.com, pypi.org), puis tout est effacé. Si la mémoire manque, c'est lui qui s'arrête.
# Les phrases d'essai viennent du corpus public FLEURS (Google, licence CC BY 4.0). Rien de toi n'est utilisé.
set -euo pipefail
IMAGE=python:3.12-slim
docker info >/dev/null 2>&1 || { echo "Docker ne répond pas. Essaie : sudo bash $0"; exit 1; }
libre=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
disque=$(df -Pm "$(docker info -f '{{.DockerRootDir}}' 2>/dev/null)" 2>/dev/null | awk 'NR==2 {print $4}' || true)
[ "$libre" -ge 2350 ] || { echo "Il reste $libre Mo de mémoire, il en faut 2350 pour essayer sans risque. Je n'ai rien lancé."; exit 1; }
[ "${disque:-9999}" -ge 6000 ] || { echo "Il reste $disque Mo de disque, il en faut 6000. Je n'ai rien lancé."; exit 1; }
echo "$(sed -n 's/^model name.*: //p' /proc/cpuinfo | head -1), $(nproc) coeurs, $libre Mo libres, charge $(cut -d' ' -f1 /proc/loadavg)"
avant=oui; docker image inspect "$IMAGE" >/dev/null 2>&1 || avant=non
nettoyer() {
  docker rm -f friday-essai >/dev/null 2>&1 || true
  [ "$avant" = oui ] || docker rmi "$IMAGE" >/dev/null 2>&1 || true
}
trap nettoyer EXIT
echo "Compte 5 à 10 minutes..."
docker run -i --rm --name friday-essai --memory 2g --memory-swap 2g --cpu-shares 128 --oom-score-adj 1000 \
  --pids-limit 200 --cap-drop ALL --security-opt no-new-privileges -w /tmp @@TEST@@"$IMAGE" \
  sh -c 'cat > /tmp/essai.py && exec python /tmp/essai.py' <<'FIN_ESSAI'
@@PROG@@
FIN_ESSAI
echo
echo "Fini, tout est effacé. Colle-moi ce résultat."
