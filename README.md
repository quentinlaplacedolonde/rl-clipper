# RL Clipper — kit de démarrage

Agent local pour PC Windows qui transforme un fichier `.replay` Rocket League en **clip vertical 9:16 de 30 à 60 s**, prêt à poster sur TikTok. Le jeu rejoue lui-même les meilleurs moments (Stats API officielle), OBS ou ffmpeg les filme, et ffmpeg monte le clip.

> Outil perso, gratuit et **non officiel**, non affilié à Psyonix ou Epic Games. Aucune donnée ne quitte le PC.

**État : rien n'est encore développé.** Ce dossier contient les documents du projet, le squelette du dépôt et tout ce qu'il faut pour confier le développement à Claude Code.

## Contenu du kit

```text
rl-clipper-startkit/
  README.md                 ce fichier
  CLAUDE.md                 instructions lues automatiquement par Claude Code (importe AGENTS.md)
  AGENTS.md                 règles du projet pour tout agent de code
  docs/
    01-faisabilite.md       rapport de faisabilité (contexte, API, risques juridiques)
    02-cahier-des-charges.md exigences F1-F16, barème, montage, risques, plan de livraison
    03-specifications-techniques.md  SOURCE DE VÉRITÉ technique
    04-maquette.md          description des 4 écrans + palette
    maquette/               sources HTML des écrans de la maquette
    ROADMAP.md              phases et tâches cochables, en commençant par le spike
    DECISIONS.md            journal des décisions
  .claude/
    settings.json           permissions Claude Code (tests autorisés, config.toml protégé)
    commands/               /next, /check, /spike, /spec
  pyproject.toml, uv.lock   dépendances (uv), ruff, mypy, pytest
  config.example.toml       configuration par défaut (à copier en config.toml)
  rlclipper/                paquet Python : modèles et protocoles écrits, autres modules en stubs
  spike/                    script et fiche de résultats du jalon 1
  tests/                    tests de départ, dossiers des niveaux de test, faux adaptateurs
  tools/  packaging/  music/  .github/workflows/ci.yml
```

Ce qui est **déjà écrit** (repris tel quel des specs) : modèles pydantic (`analysis/models.py`, `scoring/models.py`, `capture/models.py`), les 4 protocoles d'adaptateurs (`adapters.py`), les codes d'erreur (`errors.py`), les constantes Stats API avec les inconnues marquées `TODO(spike)`, le barème `scoring.yaml`, la migration SQLite, la config par défaut, un script de spike utilisable pour les jours 1-2. Tout le reste est un fichier vide avec une docstring qui pointe vers la bonne section des specs.

## Démarrer

Prérequis sur le PC Windows : Python 3.12 via [uv](https://docs.astral.sh/uv/), Git (+ Git LFS), Rocket League, ffmpeg 7+ avec `ddagrab` (capture et montage ; OBS 30+ en option), et [Claude Code](https://claude.com/claude-code).

```powershell
cd rl-clipper-startkit
git init; git lfs install
uv sync
uv run pytest          # 6 tests de départ doivent passer
copy config.example.toml config.toml
git add -A; git commit -m "Kit de démarrage RL Clipper"
claude                 # ouvre Claude Code dans le dépôt
```

Puis, dans Claude Code :

- `/next` : réalise la prochaine tâche de la ROADMAP (tests d'abord, puis code, puis coche la case).
- `/spike 1` : te guide pour le jour 1 du spike. Tu lances les commandes sur ton PC, tu colles le résultat, Claude remplit `spike/RESULTS.md`.
- `/check` : ruff + mypy + pytest.
- `/spec SeekReplay` : ce que disent les docs sur un sujet.

## Par où commencer

**Le spike d'une semaine (phase 1) décide de tout** : si les commandes de replay de la Stats API (`LoadReplay`, `SeekReplay`, `ChangePOV`...) ne marchent pas avec EAC actif, la capture automatique change de forme. Lance-le en premier, sur ton PC avec le jeu. Pendant ce temps, Claude Code peut avancer la phase 2 (analyse et notation), qui ne dépend pas du jeu ; elle aura besoin de **20 de tes replays** dans `tests/fixtures/replays/`.

## Ce qui reste inconnu

Les documents ne fixent pas encore : les valeurs de `ChangePOV.Perspective` et le format de `Focus`, le comportement des commandes avec EAC, l'existence d'une caméra libre pilotable, la correspondance exacte des frames entre le jeu et subtr-actor-py, la police et la bibliothèque musicale par défaut. La liste complète est en bas de `docs/ROADMAP.md`. Les agents ont pour consigne de ne pas les deviner.

## Documents en ligne

Les fichiers de `docs/` sont des copies du 12 décembre 2026. Les originaux (avec les schémas d'architecture dessinés, ici reconstitués en Mermaid) :

- [Rapport de faisabilité](https://claude.ai/artifact/94Ho33rFNA6dkFbTKDwcsH)
- [Cahier des charges](https://claude.ai/artifact/D7UKwk6grCkGPBR4EnzSTH)
- [Spécifications techniques](https://claude.ai/artifact/S2JQzkxkAPgrAiBqLKktFA)
- [Maquette](https://claude.ai/artifact/98oCAFYb9gPZFtR86hLmtD)
