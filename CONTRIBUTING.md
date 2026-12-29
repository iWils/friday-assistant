# Modifier Friday

Une règle passe avant les autres : **aucune clé, aucun jeton, aucun souvenir dans le dépôt**. Voir [SECURITY.md](SECURITY.md).

## Proposer un changement

1. Pars de `main` à jour, sur une nouvelle branche.
2. Modifie le code, et le [guide](docs/installation.md) si une étape ou une commande change.
3. Ajoute une version en haut de [CHANGELOG.md](CHANGELOG.md), avec les scripts à relancer.
4. Ouvre une demande de changement (« pull request ») vers `main`.

Après la fusion, l'étiquette `vX.Y.Z` se pose toute seule. Sur le Pi et le VPS, `bash ~/friday-pi/maj.sh` récupère le changement.

### Choisir le numéro de version

| Numéro | Quand | Exemple |
| --- | --- | --- |
| Premier | Il faut faire quelque chose à la main, en plus de relancer un script | 1.4.2 devient 2.0.0 |
| Deuxième | Une nouveauté | 1.4.2 devient 1.5.0 |
| Troisième | Une correction | 1.4.2 devient 1.4.3 |

Pour voir une ancienne version : `git show v1.0.0:pi/13-ecoute.sh`.

## Ranger le code

- Un fichier de code va dans le dossier de sa fonction (`pi/ecoute/micro.js`). Le script du même nom le copie à sa place.
- Un nouveau fichier demande aussi une ligne `cp` dans le script.
- Un nouveau script du Pi prend le numéro suivant, avec un dossier du même nom : `15-exemple.sh` et `pi/exemple/`. `maj.sh` s'en sert pour savoir quoi relancer.
- `entrainement/` et `essais/` gardent les chemins des machines où ils ont servi (`/tmp/w/...`) : à adapter avant de les relancer.

## Écrire un script

- L'usage et les options sont dans les premières lignes, en français.
- Le relancer ne casse rien et garde les réglages.
- `--annuler` remet la machine comme avant.
- Il s'arrête à la première erreur (`set -euo pipefail`) et dit quoi faire.
- Le Pi Zero 2 W a peu de mémoire : mesure ce que prend un nouveau programme avant de le laisser tourner.

## Vérifier avant de proposer

Sur un ordinateur, depuis le dossier du dépôt :

```bash
for f in maj.sh pi/*.sh vps/*.sh; do bash -n "$f" || echo "À corriger : $f"; done
for f in pi/*/*.js; do node --check "$f" || echo "À corriger : $f"; done
python3 -m compileall -q pi vps
```

Ces commandes ne trouvent que les fautes d'écriture. Dans la demande de changement, dis ce qui a été essayé sur le vrai Pi, et ce qui ne l'a pas été.

## Le guide

[docs/installation.md](docs/installation.md) fait foi.

## Licence

Ce que tu ajoutes est publié sous [GPL-3.0](LICENSE). Si tu reprends du code, un modèle ou des sons, note leur origine dans [LICENCES-TIERS.md](LICENCES-TIERS.md).
