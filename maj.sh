#!/bin/bash
# Récupère la dernière version du dépôt, et dit quels scripts relancer. N'installe rien toute seule.
# Usage : bash ~/friday-pi/maj.sh
# Marche sur le Pi (scripts de pi/) et sur le VPS (scripts de vps/).
set -euo pipefail
version() { git show "$1:CHANGELOG.md" 2>/dev/null | sed -nE 's/^## \[([0-9.]+)\].*/\1/p' | sed -n 1p; }
main() { # tout est lu avant de commencer : git peut remplacer ce fichier sans risque
  cd "$(dirname "$(readlink -f "$0")")"
  if [ -d "$HOME/whisplay-ai-chatbot" ]; then ou=pi; elif [ -d "$HOME/friday-vps" ]; then ou=vps; else ou=; fi
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Des fichiers du dépôt ont été modifiés sur cette machine :"
    git status --short --untracked-files=no
    echo "Je ne change rien. Pour mettre ces modifications de côté : git -C $PWD stash, puis relance ce script."
    exit 1
  fi
  local avant apres scripts s nom
  avant="$(git rev-parse HEAD)"
  git pull --quiet --ff-only || { echo "Mise à jour impossible, rien n'a changé. Envoie-moi ce message."; exit 1; }
  apres="$(git rev-parse HEAD)"
  [ "$avant" != "$apres" ] || { echo "Déjà à jour : version $(version HEAD) ($(git log -1 --format='%h du %cd' --date=format:'%d/%m à %H:%M'))."; exit 0; }
  local v1 v2
  v1="$(version "$avant")"; v2="$(version "$apres")"
  if [ "$v1" = "$v2" ]; then echo "Nouveautés (version $v2) :"; else echo "Nouveautés de la version $v2 (avant : ${v1:-1.0.0}) :"; fi
  git log --reverse --no-merges --format='  - %s' "$avant..$apres"
  scripts=
  for s in "${ou:-aucun}"/*.sh; do
    [ -f "$s" ] || continue
    nom="$(basename "$s" .sh)"
    # 13-ecoute.sh installe pi/ecoute, vps-voix.sh installe vps/voix.
    git diff --quiet "$avant" "$apres" -- "$s" "$ou/${nom#*-}" || scripts+="  bash $PWD/$s"$'\n'
  done
  if [ -n "$scripts" ]; then
    echo "À relancer pour installer ces changements, dans cet ordre :"
    printf '%s' "$scripts"
  else
    echo "Rien à relancer sur cette machine."
  fi
  exit 0
}
main "$@"
