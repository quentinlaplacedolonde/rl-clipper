# Journal des décisions

Une ligne par décision qui change ou précise les specs. Plus récente en haut.

| Date | Décision | Raison | Specs mises à jour ? |
| --- | --- | --- | --- |
| 2026-12-12 | Storage : version du schéma SQLite dans `PRAGMA user_version` (pas de table de migrations), une transaction par migration, numéros contigus obligatoires ; clés étrangères actives, mode WAL. Hors Windows (dev, CI), le workspace est `~/.local/share/RLClipper`. `write_json_atomic` refuse un JSON sans `schema_version` | Le plus simple qui tient la règle « migrations numérotées » ; WAL laisse le serveur lire pendant qu'une étape écrit | Non |
| 2026-12-12 | `config` ne dépend pas de `scoring` : les types du barème sont un `Literal` recopié, un test vérifie qu'il reste égal à `MomentKind` | Sens des dépendances du tableau des modules | Non |
| 2026-12-12 | Config : `config.toml` du dossier courant prioritaire (développement), sinon `%LOCALAPPDATA%\RLClipper\config.toml` ; fichier absent = défauts ; aucune variable d'environnement lue ; sections strictes (clé inconnue = erreur). Config invalide = `ConfigError` (pas un `ClipperError` : le problème est au démarrage, aucun code des specs ne le couvre) | Le commentaire de `config.example.toml` autorise les deux emplacements ; une faute de frappe doit se voir tout de suite | Non |
| 2026-12-12 | **ffmpeg devient l'enregistreur par défaut, OBS passe en option** (`recorder = "ffmpeg"`). ffmpeg 9.1 (gyan.dev, `ddagrab`, NVENC/AMF/QSV) installé via winget. Le jour 4 du spike mesure `offset_s`/`drift_s` avec ffmpeg | Choix de Quentin : ne pas installer OBS. Pertes acceptées : pas d'aperçu en direct, son du jeu dépendant de WASAPI loopback, début de fichier moins précis (à mesurer au spike) | Oui : config.toml, règles d'enregistrement, spike, dépendances |
| 2026-12-12 | Les specs écrivent maintenant `subtr_actor.get_replay_meta` (au lieu de `subtr_actor_py.`) | Correction de la ligne ci-dessous | Oui |
| 2026-12-12 | Branche par défaut `main` (et non `master`), suivie sur `origin` (GitHub) ; CI vérifiée verte sur Windows et Ubuntu | Alignement sur la branche créée par GitHub | — |
| 2026-12-12 | Outils de dev : `uv` installé via `winget install astral-sh.uv`, Python 3.12 fourni par uv ; Git LFS activé (`git lfs install`) | Ni Python ni uv n'étaient présents sur le PC ; uv gère lui-même la version de Python du projet | — |
| 2026-12-12 | Le paquet `subtr-actor-py` 3.1.2 s'importe avec `import subtr_actor` ; les fonctions citées par les specs (`get_replay_meta`, `get_ndarray_with_info_from_replay_filepath`, `get_stats_events`) existent | Vérifié en installant le paquet ; les specs écrivent `subtr_actor_py.` | Oui (corrigé) |
| 2026-12-12 | Les protocoles `ReplayParser`, `GameController`, `Recorder`, `AiPlanner` vivent dans `rlclipper/adapters.py`, et `ClipperError` + codes dans `rlclipper/errors.py` | Les specs les définissent sans leur donner de fichier ; un module commun évite les imports circulaires | Non (choix du kit de démarrage) |
| 2026-12-12 | Paquet `rlclipper/` à la racine (pas de dossier `src/`) | Conforme à la structure du dépôt des specs | — |
| 2026-12-12 | Architecture 100 % locale (un agent Python), pas de backend distant | Cahier des charges, projet perso non commercial | Oui (specs d'origine) |
