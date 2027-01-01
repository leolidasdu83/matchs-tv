# Matchs à la télé

Un script rassemble les calendriers et les chaînes, puis publie `docs/matches.json`. GitHub le lance 5 fois par jour.

## Changer de saison (chaque été)
1. Dans `config/regles.json`, passer `saison_debut` à la nouvelle année (2027 pour 2027-2028).
2. Dans `config/equipes.json`, ajouter les équipes promues. Une équipe oubliée apparaît dans `alertes` de `matches.json`.
3. Dans `config/prime_video.json`, effacer les anciens matchs.

## Modifier un diffuseur
- Règles générales : `config/regles.json`.
- Match NBA annoncé sur Prime Video : ajouter une ligne dans `config/prime_video.json`.

## Réparer une source
1. Ouvrir `docs/matches.json` : la partie `sources` indique `ok` ou `panne`, la date des données et l'erreur.
2. En cas de panne, les dernières données valides restent affichées.
3. Chaque source a sa fonction dans `collecte/sources.py` (`collecter_top14`, `collecter_nba`, etc.).

La clé balldontlie est dans GitHub : Settings > Secrets and variables > Actions > `BALLDONTLIE_API_KEY`. Ne jamais l'écrire dans un fichier.

Lancer les tests : `python -m unittest discover -s tests`
