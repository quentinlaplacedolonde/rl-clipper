# AGENTS.md — RL Clipper

Instructions pour tout agent de code (Claude Code, Codex, Cursor…) qui travaille sur ce dépôt. Claude Code lit `CLAUDE.md`, qui importe ce fichier.

## Le projet en 5 lignes

- RL Clipper est un **outil perso, gratuit, non commercial**, pour **PC Windows uniquement**.
- Un **agent Python 3.12 local** transforme un fichier `.replay` Rocket League en **clip vertical 9:16 de 30 à 60 s** (MP4 1080x1920).
- Pipeline en 4 étapes relançables : **analyse** du replay → **notation/sélection** des moments → **capture** (le jeu rejoue les moments via la Stats API officielle, OBS ou ffmpeg filme) → **montage** ffmpeg.
- Interface web locale (FastAPI + HTML statique + HTMX) sur `127.0.0.1:8765`. Rien ne sort du PC, sauf l'appel optionnel à Claude Code (`claude -p`).
- **Le premier jalon est un spike d'une semaine** qui vérifie que les commandes de replay de la Stats API marchent avec EAC actif. Tout le reste en dépend.

## Documents de référence (à lire avant de coder)

| Fichier | Contenu | Quand le lire |
| --- | --- | --- |
| [`docs/03-specifications-techniques.md`](docs/03-specifications-techniques.md) | **Source de vérité** : modules, modèles pydantic, API HTTP/WS, Stats API, OBS, formats de fichiers, codes d'erreur, tests, structure du dépôt, protocole du spike | Toujours, pour la section concernée |
| [`docs/02-cahier-des-charges.md`](docs/02-cahier-des-charges.md) | Exigences F1–F16, barème de notation, gabarit de montage, risques, plan de livraison | Pour les critères d'acceptation |
| [`docs/04-maquette.md`](docs/04-maquette.md) | Description des 4 écrans de l'UI, palette | Pour `rlclipper/web/` et `server/` |
| [`docs/01-faisabilite.md`](docs/01-faisabilite.md) | Contexte, API existantes, risques juridiques | Contexte seulement |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phases et tâches cochables, dans l'ordre | Pour choisir la prochaine tâche |

En cas de contradiction : **specs techniques > cahier des charges > maquette > faisabilité**. La faisabilité décrit une architecture avec backend distant qui a été abandonnée : ne pas la suivre.

## Règles absolues

1. **N'invente pas d'API.** Pour la Stats API, n'utilise que les noms documentés dans `docs/03-specifications-techniques.md` (section « Stats API (jeu) ») : événements `UpdateState`, `GoalScored`, `BallHit`, `ReplayCreated` ; commandes `LoadReplay`, `SeekReplay`, `SetGameSpeed`, `ChangePOV`, `SetHUDVisibility`, `SetMatchPaused`. Les valeurs de `ChangePOV.Perspective`, le format de `Focus` et le comportement avec EAC sont **inconnus** jusqu'au spike : laisse-les dans `capture/statsapi_constants.py` marqués `TODO(spike)`. Même règle pour les fonctions de `subtr_actor_py` : vérifie leurs signatures dans le paquet avant de t'appuyer dessus. Attention : le paquet PyPI `subtr-actor-py` s'importe avec `import subtr_actor` (et non `subtr_actor_py` comme l'écrivent les specs).
2. **Aucune API non officielle, aucun mod.** Pas de PsyNet, rlapi, BakkesMod, injection, lecture mémoire du jeu, ni modification des fichiers du jeu (seule exception prévue : écrire `TAStatsAPI.ini` **après accord explicite de l'utilisateur**, avec sauvegarde de l'original).
3. **Aucun identifiant de jeu.** Jamais de mot de passe Epic/Steam. Le mot de passe OBS vient de `config.toml` et n'est jamais journalisé.
4. **Local uniquement.** Le serveur écoute sur `127.0.0.1`, CORS fermé, aucun appel réseau sortant hors `claude -p` optionnel. Pas d'API Claude payante.
5. **Pas de marque.** Ne pas utiliser le logo Rocket League. Garder la mention « Outil non officiel, non affilié à Psyonix ou Epic Games » dans l'UI.
6. **Règles d'abord, IA en option.** Notation, sélection et montage doivent marcher sans IA. Tout échec de Claude Code retombe silencieusement sur les règles (`E_AI_FALLBACK`).
7. **Ne pas sauter de jalon.** Tant que le spike (phase 1) n'est pas validé dans `spike/RESULTS.md`, n'écris que les modules `analysis`, `scoring`, `config`, `storage`, `logs` et les faux (`tests/fakes/`). La capture réelle attend le résultat du spike.

## Architecture (rappel)

```
server → orchestrator → analysis → scoring → capture → edit
                                     ↘ ai (option)
```

- Dépendances **toujours de haut en bas** du tableau « Modules et responsabilités » des specs. Le cœur métier (`analysis`, `scoring`, `edit/planner.py`) n'importe **ni** FastAPI, **ni** OBS, **ni** websockets.
- Les dépendances externes passent par 4 protocoles (`rlclipper/adapters.py`) : `ReplayParser`, `GameController`, `Recorder`, `AiPlanner`. Chacun a une implémentation réelle **et un faux** dans `tests/fakes/`.
- Chaque étape lit des fichiers d'entrée et écrit des fichiers de sortie dans le dossier du job (`%LOCALAPPDATA%\RLClipper\jobs\<id>\`). Écriture **atomique** (`.tmp` puis `os.replace`), champ `schema_version` dans chaque JSON.
- Temps en secondes de replay (`t: float`) et en frames (`frame: int`).
- Erreurs attendues : `ClipperError(code, message, hint, retryable)` avec les codes stables de `rlclipper/errors.py` (liste dans les specs). Ne pas inventer de nouveau code sans l'ajouter aux specs.
- Expressions `when` de `scoring.yaml` : évaluateur sûr maison, **jamais `eval`**.

## Commandes

Gestionnaire : **uv**. Python 3.12.

```bash
uv sync                                   # installe tout (dev inclus)
uv run pytest                             # tests (hors jeu), doit rester < 2 min
uv run pytest -m game                     # tests qui demandent Rocket League (à la main, Windows)
uv run ruff check . && uv run ruff format --check .
uv run mypy rlclipper                     # mode strict
uv run python -m rlclipper                # lance l'agent (serveur + navigateur)
uv run python spike/spike_statsapi.py     # script du spike (Windows + RL lancé)
```

Avant de déclarer une tâche finie : `ruff`, `mypy` et `pytest` passent.

## Environnement de développement

- Le code tourne en **production sur Windows 10/11** seulement, mais la suite de tests par défaut doit passer **sous Linux et Windows** (CI sur les deux). Donc : `pathlib` partout, pas de chemins Windows en dur hors `config`, imports Windows (`pywin32`) protégés et isolés dans `env/` et `capture/`.
- Les tests marqués `@pytest.mark.game` demandent le jeu ; ne les lance pas automatiquement.
- Si tu travailles depuis Linux/macOS (ou dans le cloud), tu ne peux **pas** valider la capture réelle : écris le code contre les faux et laisse l'utilisateur lancer le spike et les tests `game` sur son PC.
- Les replays de référence vont dans `tests/fixtures/replays/`, **hors de Git** (ils contiennent les pseudos d'autres joueurs et le dépôt est public), tout comme `CHOIX.md` et les instantanés qui en dérivent (`tests/snapshot/__snapshots__/`). Les tests qui en ont besoin utilisent la fixture `reference_replays` et sont sautés quand le dossier est vide (CI).

## Style de code

- Python 3.12, typage complet (`mypy --strict`), pydantic v2, `async` pour tout ce qui touche au jeu, à OBS et au serveur.
- Fonctions pures pour la logique (notation, sélection, planification de timeline, génération du script ffmpeg) : faciles à tester par instantané.
- Pas d'abstraction spéculative : implémente ce que les specs demandent, rien de plus.
- Code et identifiants en anglais ; messages utilisateur, docs et commentaires de haut niveau en **français**.
- Journaux : structlog JSON Lines (`ts`, `mono_ns`, `level`, `job_id`, `stage`, `source`, `event`).

## Façon de travailler

1. Choisis la première tâche non cochée de `docs/ROADMAP.md` (ou celle que l'utilisateur demande).
2. Relis la section des specs concernée. Si une info manque, **ne devine pas** : ajoute une ligne dans « Questions ouvertes » de la ROADMAP et pose la question.
3. Écris d'abord les tests (unitaires ou instantanés), puis le code.
4. Coche la tâche dans `docs/ROADMAP.md` quand ruff + mypy + pytest passent.
5. Petits commits, un par tâche, message en français à l'impératif (« Ajoute l'évaluateur de règles when »).
6. Si une décision change une spec (ex. résultat du spike), mets à jour `docs/03-specifications-techniques.md` **et** note-la dans `docs/DECISIONS.md`.
