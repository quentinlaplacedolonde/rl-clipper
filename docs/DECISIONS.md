# Journal des décisions

Une ligne par décision qui change ou précise les specs. Plus récente en haut.

| Date | Décision | Raison | Specs mises à jour ? |
| --- | --- | --- | --- |
| 2026-12-12 | Le paquet `subtr-actor-py` 3.1.2 s'importe avec `import subtr_actor` ; les fonctions citées par les specs (`get_replay_meta`, `get_ndarray_with_info_from_replay_filepath`, `get_stats_events`) existent | Vérifié en installant le paquet ; les specs écrivent `subtr_actor_py.` | À corriger dans les specs |
| 2026-12-12 | Les protocoles `ReplayParser`, `GameController`, `Recorder`, `AiPlanner` vivent dans `rlclipper/adapters.py`, et `ClipperError` + codes dans `rlclipper/errors.py` | Les specs les définissent sans leur donner de fichier ; un module commun évite les imports circulaires | Non (choix du kit de démarrage) |
| 2026-12-12 | Paquet `rlclipper/` à la racine (pas de dossier `src/`) | Conforme à la structure du dépôt des specs | — |
| 2026-12-12 | Architecture 100 % locale (un agent Python), pas de backend distant | Cahier des charges, projet perso non commercial | Oui (specs d'origine) |
