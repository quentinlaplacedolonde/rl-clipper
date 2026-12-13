# Spécifications techniques RL Clipper

12 décembre 2026 · Quentin

RL Clipper est un agent Python 3.12 unique, lancé sur le PC Windows du joueur, qui enchaîne quatre étapes isolées et relançables : analyser un .replay, noter et choisir les moments, les faire rejouer et filmer par le jeu, puis monter un MP4 9:16 de 30 à 60 s. Ce document fixe comment le construire ; le quoi et le pourquoi sont dans le [cahier des charges](https://claude.ai/artifact/D7UKwk6grCkGPBR4EnzSTH), la [maquette](https://claude.ai/artifact/98oCAFYb9gPZFtR86hLmtD) et le [rapport de faisabilité](https://claude.ai/artifact/94Ho33rFNA6dkFbTKDwcsH).

Le premier jalon est un spike d'une semaine qui vérifie que la Stats API pilote la lecture des replays avec EAC actif. Tant qu'il n'est pas passé, seuls les modules Analyse et Notation sont écrits ; la Capture est conçue derrière une interface pour pouvoir changer de forme selon son résultat.

Principes qui guident tous les choix ci-dessous :

- **Local d'abord** : le serveur écoute sur 127.0.0.1 uniquement, aucune donnée ne quitte le PC, sauf l'appel optionnel à Claude Code.
- **Étapes idempotentes** : chaque étape lit des fichiers d'entrée et écrit des fichiers de sortie dans un dossier de job ; relancer une étape ne refait jamais les précédentes.
- **Règles d'abord, IA en option** : notation, sélection et montage fonctionnent sans IA ; Claude Code (`claude -p`) ne fait qu'améliorer l'ordre et les textes, et tout échec retombe sur les règles.
- **Adaptateurs remplaçables** : le jeu, l'enregistreur (OBS ou ffmpeg) et le parseur de replay sont derrière des interfaces Python, avec un faux pour chaque, ce qui rend tout testable sans Rocket League.

## Architecture : un processus, quatre étapes, des adaptateurs aux bords

> Schéma reconstitué en Mermaid à partir du texte (le diagramme d'origine est dans le document en ligne).

```mermaid
flowchart TB
  UI["Navigateur (UI HTMX)"] -- "HTTP + WS 127.0.0.1:8765" --> SRV["server (FastAPI)"]
  SRV --> ORCH["orchestrator (1 job à la fois)"]
  ORCH --> AN["analysis"] --> SC["scoring"] --> CAP["capture"] --> ED["edit"]
  SC -.-> AI["ai (option)"]
  AN -- "ReplayParser" --> P["subtr-actor-py / rrrocket"]
  CAP -- "GameController" --> G["Rocket League Stats API"]
  CAP -- "Recorder" --> R["OBS (obs-websocket v5) / ffmpeg"]
  AI -- "AiPlanner" --> C["Claude Code"]
  ED --> F["ffmpeg"]
```

Un seul processus Python héberge le serveur, l'orchestrateur et les quatre étapes. L'orchestrateur exécute un job à la fois (le jeu ne peut filmer qu'un plan à la fois) et écrit l'état de chaque étape en base. Les dépendances externes ne sont jamais appelées directement par la logique métier : chacune passe par un adaptateur (`ReplayParser`, `GameController`, `Recorder`, `AiPlanner`) qui a une implémentation réelle et un faux pour les tests.

## Modules et responsabilités

Chaque module est un paquet Python sous `rlclipper/` avec une seule responsabilité ; les dépendances vont toujours de haut en bas du tableau, jamais l'inverse (le cœur métier n'importe ni FastAPI, ni OBS, ni websockets).

| Module | Rôle | Entrée | Sortie | Dépend de |
| --- | --- | --- | --- | --- |
| `server` | API REST, WebSocket de progression, fichiers statiques de l'UI | Requêtes HTTP | JSON, événements WS | `orchestrator`, `storage` |
| `orchestrator` | File de jobs, exécution des étapes, reprise, annulation | `JobRequest` | États de job en base, événements | toutes les étapes |
| `library` | Indexe le dossier Demos, surveille les nouveaux fichiers, calcule l'empreinte SHA-256 | Dossier Demos | Lignes `replay` en base | `analysis` (en-tête seulement), `storage` |
| `analysis` | Parse le .replay et le normalise en `MatchData` | Fichier .replay | `match.json` | adaptateur `ReplayParser` |
| `scoring` | Détecte les actions, les note, fusionne et sélectionne | `MatchData`, `scoring.yaml` | `moments.json` | `analysis.models` |
| `ai` | Option Claude Code : réordonne et écrit les textes | Moments sélectionnés | `EditPlan` partiel | adaptateur `AiPlanner` |
| `capture` | Prépare le jeu, joue et filme chaque plan, recale les rushes | `ShotList` | `capture.json`, `rushes/*.mkv` | adaptateurs `GameController`, `Recorder` |
| `edit` | Construit la timeline puis la rend avec ffmpeg | `capture.json`, `EditSettings` | `timeline.json`, `clip.mp4` | ffmpeg |
| `env` | Vérifications d'environnement (RL, Stats API, OBS, disque, ffmpeg) | — | `EnvStatus` | adaptateurs |
| `storage` | SQLite, chemins du workspace, purge des rushes | — | — | sqlite3 |
| `config` | Charge et valide `config.toml` et `scoring.yaml` | Fichiers | Objets pydantic | pydantic |
| `logs` | Journal JSON par job et journal global | — | `*.jsonl` | structlog |

## Modèles de données

Les objets qui passent d'une étape à l'autre sont des modèles pydantic v2 sérialisés en JSON dans le dossier du job ; SQLite ne garde que l'index (replays, jobs, états) pour l'interface. Tous les temps sont en secondes de replay (`t`, float) et en numéro de frame (`frame`, int), car `SeekReplay` accepte les deux.

```python
# rlclipper/analysis/models.py
class Vec3(BaseModel):
    x: float
    y: float
    z: float  # unités Unreal (uu)


class PlayerInfo(BaseModel):
    id: str  # identifiant plateforme du replay
    name: str
    team: Literal[0, 1]
    is_tracked: bool  # joueur suivi (réglage F4)


class Touch(BaseModel):
    t: float
    frame: int
    player_id: str
    ball_pos: Vec3
    ball_speed_kmh: float
    aerial: bool


class GoalEvent(BaseModel):
    t: float
    frame: int
    scorer_id: str
    assister_id: str | None
    team: Literal[0, 1]
    speed_kmh: float
    score_after: tuple[int, int]
    clock_s: float
    overtime: bool


class DemoEvent(BaseModel):
    t: float
    frame: int
    attacker_id: str
    victim_id: str
    aerial: bool


class MatchData(BaseModel):
    schema_version: Literal[1] = 1
    replay_sha256: str
    arena: str
    duration_s: float
    fps: float
    frame_count: int
    players: list[PlayerInfo]
    goals: list[GoalEvent]
    touches: list[Touch]
    demos: list[DemoEvent]
    ball_track: str  # chemin vers ball.npz (t, x, y, z), une ligne par frame du fichier
    players_track: str  # chemin vers players.npz (t, ids, x, y, z), par frame
    parser: str  # "subtr-actor-py 3.1.2"


# rlclipper/scoring/models.py
class MomentKind(StrEnum):
    GOAL = "goal"
    SAVE = "save"
    ASSIST = "assist"
    DEMO = "demo"
    AERIAL = "aerial"
    SHOT_SAVED = "shot_saved"


class Moment(BaseModel):
    id: str  # "m03"
    kind: MomentKind
    t_event: float  # instant clé (contact, but)
    t_start: float
    t_end: float  # fenêtre filmée
    score: int  # 0..100
    label: str  # "But aérien · 112 km/h"
    reasons: list[str]  # ["base:50", "aerial:+15", "speed:+10"]
    selected: bool


class Shot(BaseModel):  # un plan à filmer
    moment_id: str
    seek_t: float  # t_start - marge (1 s)
    rec_start_t: float
    rec_end_t: float
    pov: Literal["player"]  # spike : ni ballcam ni caméra libre pilotable
    focus_player: str | None
    speed: float = 1.0  # 0.5 pour un ralenti


class ShotList(BaseModel):
    job_id: str
    replay_path: str
    shots: list[Shot]


# rlclipper/capture/models.py
class Rush(BaseModel):
    shot_index: int
    file: str  # rushes/shot_02.mkv
    status: Literal["ok", "retried", "failed"]
    offset_s: float  # décalage mesuré entre début du fichier et rec_start_t
    replay_t_at_file_start: float
    drift_s: float  # écart max observé pendant le plan
    commands: list[str]  # ids des lignes de log des commandes envoyées


class CaptureResult(BaseModel):
    job_id: str
    recorder: Literal["obs", "ffmpeg"]
    width: int
    height: int
    fps: int
    rushes: list[Rush]
```

Schéma SQLite (fichier `rlclipper.db`, migrations numérotées dans `storage/migrations/`) :

```sql
CREATE TABLE replay (
  sha256      TEXT PRIMARY KEY,
  path        TEXT NOT NULL,
  played_at   TEXT,            -- ISO 8601, lu dans l'en-tête
  arena       TEXT, score_blue INTEGER, score_orange INTEGER,
  duration_s  REAL,
  analyzed_at TEXT             -- NULL tant que match.json n'existe pas
);
CREATE TABLE job (
  id          TEXT PRIMARY KEY,   -- ULID
  replay_sha  TEXT NOT NULL REFERENCES replay(sha256),
  created_at  TEXT NOT NULL,
  stage       TEXT NOT NULL,      -- analyze | score | capture | edit | done
  state       TEXT NOT NULL,      -- pending | running | failed | cancelled | ok
  error_code  TEXT, settings_json TEXT NOT NULL,
  output_path TEXT
);
CREATE TABLE stage_run (
  job_id TEXT REFERENCES job(id), stage TEXT, attempt INTEGER,
  started_at TEXT, ended_at TEXT, state TEXT, error_code TEXT,
  PRIMARY KEY (job_id, stage, attempt)
);
```

## Interfaces et protocoles

### Adaptateurs internes

La logique métier ne connaît que ces quatre protocoles Python ; l'implémentation est choisie au démarrage selon `config.toml`.

```python
class ReplayParser(Protocol):
    name: str

    def parse(self, path: Path) -> MatchData: ...  # SubtrActorParser, RrrocketParser


class GameController(Protocol):
    async def connect(self, timeout_s: float = 5) -> None: ...
    async def load_replay(self, path: Path) -> None: ...  # attend bReplay=true dans UpdateState
    async def seek(self, t: float) -> None: ...
    async def set_speed(self, speed: float) -> None: ...
    async def set_pov(self, perspective: str, focus: str | None) -> None: ...
    async def set_hud(self, visible: bool) -> None: ...
    async def replay_clock(self) -> float: ...  # dernier Game.Elapsed/Frame reçu
    def events(self) -> AsyncIterator[StatsEvent]: ...


class Recorder(Protocol):
    async def prepare(self, out_dir: Path) -> None: ...
    async def start(self) -> float: ...  # renvoie l'instant monotone de début
    async def stop(self) -> Path: ...  # renvoie le fichier écrit


class AiPlanner(Protocol):
    async def plan(self, req: AiRequest) -> AiPlan | None: ...  # None = repli règles
```

### API HTTP locale

FastAPI sur `127.0.0.1:8765`, sans authentification (écoute locale seulement), CORS fermé. Les réponses d'erreur suivent `{"error": {"code": "E_CAPTURE_SEEK", "message": "...", "hint": "..."}}`.

| Méthode et chemin | Rôle | Corps ou réponse |
| --- | --- | --- |
| `GET /api/status` | Bandeau d'état : RL, Stats API, OBS, ffmpeg, disque | `EnvStatus` |
| `GET /api/replays?limit=50` | Bibliothèque, plus récents en premier | liste de `replay` |
| `POST /api/replays/import` | Import par glisser-déposer (multipart) | `replay` créé |
| `POST /api/replays/{sha}/analyze` | Lance l'analyse et la notation | `{"job_id"}` |
| `GET /api/replays/{sha}/moments` | Frise et moments notés | `moments.json` |
| `POST /api/jobs` | Crée un clip : moments retenus, style, musique, durée cible, option IA | `JobRequest` → `{"job_id"}` |
| `GET /api/jobs/{id}` | État détaillé du job et de ses étapes | `JobView` |
| `POST /api/jobs/{id}/cancel` | Annule ; la capture remet le jeu dans son état | `204` |
| `POST /api/jobs/{id}/reedit` | Remonte sans refilmer (F11) | `EditSettings` → `{"job_id"}` |
| `POST /api/jobs/{id}/retry?stage=capture` | Relance une étape | `{"job_id"}` |
| `GET /api/jobs/{id}/clip` | Fichier MP4, avec Range pour le lecteur | `video/mp4` |
| `POST /api/jobs/{id}/reveal` | Ouvre le dossier de sortie dans l'Explorateur | `204` |
| `GET /api/music` | Titres du dossier `music/` avec durée | liste |
| `GET/PUT /api/settings` | Lit et écrit `config.toml` | `Settings` |

### WebSocket de progression

`ws://127.0.0.1:8765/ws` diffuse des messages JSON `{"type", "job_id", "ts", ...}` ; l'interface reconstruit son état à partir de `GET /api/jobs/{id}` après une reconnexion.

- `env` : `{rl, stats_api, obs, ffmpeg, disk_gb}` toutes les 2 s.
- `stage` : `{stage, state, progress: 0..1}`.
- `shot` : `{index, total, state: seeking|countdown|recording|ok|retry|failed}`.
- `log` : `{level, source: statsapi|obs|ffmpeg|core, text}` pour le journal affiché sur l'écran Capture.
- `preview` : `{jpeg_b64}` une image par seconde pendant la capture (via `GetSourceScreenshot` d'OBS).
- `done` / `error` : `{output_path}` ou `{code, message, hint}`.

### Stats API (jeu)

D'après la [documentation officielle](https://www.rocketleague.com/en/developer/stats-api) : le jeu ouvre une socket TCP (port `Port`, défaut 49123) et un WebSocket (port `WebPort`, défaut 49124). L'agent utilise le WebSocket.

- **Activation** : section `[TAGame.MatchStatsExporter_TA]` de `<dossier du jeu>\TAGame\Config\TAStatsAPI.ini` (ou `DefaultStatsAPI.ini`), avec `PacketSendRate` > 0 (30 par défaut côté agent, 120 max). Le jeu doit être relancé après modification ; l'agent propose d'écrire le fichier, après accord, avec sauvegarde de l'original.
- **Messages entrants** : `{"Event": "<Nom>", "Data": {...}}`. L'agent lit `UpdateState` (champs `Game.bReplay`, `Game.Frame`, `Game.Elapsed`, `Game.TimeSeconds`, `Game.Ball`) et, pour le diagnostic, `GoalScored`, `BallHit`, `ReplayCreated`.
- **Commandes sortantes** : `{"Command": "<Nom>", "Data": {...}}`.

| Commande | Données envoyées par l'agent | Usage |
| --- | --- | --- |
| `LoadReplay` | `{"Path": "C:/.../DemosEpic/X.replay"}` (barres obliques obligatoires, voir spike) | Ouvrir le replay du job |
| `SeekReplay` | `{"Frame": 4210}` (seulement `Frame` ; `TimeSeconds` a un sens inconnu) | Aller au début du plan moins 1 s |
| `SetGameSpeed` | `{"Speed": 0.5}` | Ralenti, puis retour à 1.0 |
| `ChangePOV` | `{"Focus": <Shortcut entier>, "Perspective": "<vue>"}` | Caméra du plan |
| `SetHUDVisibility` | `{"bVisible": false}` | Masquer le HUD |
| `SetMatchPaused` | `{"bPaused": true}` | Figer l'image pendant le compte à rebours |

Les valeurs acceptées par `Perspective` et le format de `Focus` ne sont pas documentés : le spike les relève et les fige dans `capture/statsapi_constants.py`.

**Résultats du spike (12/12/2026, EAC actif, version Epic)** : les commandes de replay marchent avec EAC. `Game.Frame` est le numéro de frame du fichier (identique à subtr-actor), `Game.Elapsed` le temps de cette frame, `Game.TimeSeconds` le chrono restant ; un replay a environ 19 à 22 frames/s, variable. Donc : un plan se positionne par **frame** (conversion temps → frame avec les temps des frames du fichier), jamais en supposant 30 frames/s. Le jeu ré-analyse `Data` sans échappements : aucune barre inverse dans les chaînes (chemins en `/`). Le WebSocket ne répond pas aux pings : client avec `ping_interval=None`. `Data` des événements entrants est une chaîne JSON à redécoder. `Focus` = `Shortcut` entier du joueur ; `Perspective` accepte `PlayerView`, `AutoCam`, `Fly`, `SoftAttach`, `HardAttach` ; pas de ballcam, caméra libre non pilotable, donc scénario « pas de caméra libre » : `pov` limité à `player` (F12 réduite). `SetHUDVisibility` laisse à l'écran la barre de contrôle du replay (avec le nom du joueur suivi), la jauge de boost et les pseudos au-dessus des voitures ; la **touche H** du jeu masque tout (étape manuelle avant la capture, demandée par l'interface). Toute commande reçue est écrite dans `Launch.log` (`StatsAPI: CommandJson=…`). Détails : `spike/RESULTS.md`. La Stats API ne renvoie aucun accusé de réception : chaque commande est confirmée en observant `UpdateState` (frame qui saute après un seek, `bReplay` après un chargement).

**Capture (spike du 13/12/2026, ffmpeg `ddagrab` + `h264_nvenc`)** : sur 10 plans, horloge replay = horloge PC (pente 1,000, résidu ≤ 2 ms) une fois passé le calage de ~0,4 s qui suit chaque `SeekReplay` (`SEEK_SETTLE_S` = 0,5 s, couvert par le pré-roll). L'image filmée retarde de ~0,34 s sur l'instant prédit par la 1re image annoncée par `-progress` (`CAPTURE_LAG_S`, mesuré sur 3 touches et 1 but) : avec cette correction, coupe à ± 0,05 s. ffmpeg met 0,6 à 0,7 s à produire sa 1re image. `ddagrab` filme l'écran : le jeu doit rester au premier plan (une vidéo du bureau a été obtenue deux fois). **`gdigrab` est abandonné** (fenêtre introuvable 2 fois sur 3, image figée). Pas de son du jeu : ffmpeg n'a pas d'entrée WASAPI et aucun périphérique de bouclage n'existe ; plan muet, musique seule. Environ 326 Mo par minute de rush. En lecture de replay, le ralenti de but est sauté : `Elapsed` bondit de ~8,7 s environ 3 s après `GoalScored`, un plan doit finir avant. `SetGameSpeed 0.5` donne une pente de 0,5 pendant l'enregistrement, ralenti vu à l'image. Un `SeekReplay` ne relance pas un replay en pause : envoyer `SetMatchPaused {"bPaused": false}` avant chaque plan.

### OBS (obs-websocket v5)

Client `obsws-python` sur `127.0.0.1:4455`, mot de passe lu dans `config.toml` (jamais affiché). Requêtes utilisées : `GetVersion`, `GetProfileList`, `SetCurrentProfile` (profil « RL Clipper »), `SetCurrentSceneCollection`, `SetRecordDirectory`, `StartRecord`, `StopRecord` (renvoie `outputPath`), `GetRecordStatus`, `GetSourceScreenshot`. Événement écouté : `RecordStateChanged` (état `OBS_WEBSOCKET_OUTPUT_STARTED` = instant de début réel du fichier).

### Claude Code (option)

Appel unique par clip : `claude -p --output-format json --max-turns 1` avec le prompt et le JSON des moments sur l'entrée standard, sans outils activés, délai 60 s. La réponse (champ `result`) doit valider ce schéma, sinon repli sur les règles :

```json
{
  "order": ["m03", "m01", "m02", "m05"],
  "hook_text": "0,4 S RESTANTES",
  "captions": {"m01": "112 KM/H", "m05": "LE BUT DE LA VICTOIRE"},
  "slowmo": ["m03"]
}
```

Contraintes vérifiées : `order` est une permutation des moments envoyés, textes de 32 caractères au plus, aucune autre clé. Les vidéos ne sont jamais envoyées.

## Formats de fichiers et configuration

Tout vit sous `%LOCALAPPDATA%\RLClipper` ; chaque job a son dossier, ce qui rend chaque étape relançable en relisant les fichiers de l'étape précédente. Les JSON portent un champ `schema_version` et sont écrits de façon atomique (fichier `.tmp` puis renommage).

```text
%LOCALAPPDATA%\RLClipper\
  config.toml              réglages utilisateur
  scoring.yaml             barème (copié depuis le défaut au premier lancement)
  rlclipper.db             index SQLite
  music\                   titres libres de droits (mp3, wav, flac)
  cache\<sha256>\          match.json, ball.npz, players.npz, moments.json (par replay)
  jobs\<job_id>\
    request.json           JobRequest figé à la création
    shots.json             ShotList
    rushes\shot_01.mkv     un fichier par plan (purgé après 7 jours)
    capture.json           CaptureResult
    ai_plan.json           réponse Claude Code validée (si option active)
    timeline.json          montage à rendre
    clip.mp4               sortie 1080x1920
    job.log.jsonl          journal du job
  logs\agent.log.jsonl     journal global, rotation 10 Mo x 5
```

### config.toml

```toml
[general]
demos_dir = "%USERPROFILE%\\Documents\\My Games\\Rocket League\\TAGame\\Demos"
output_dir = "%USERPROFILE%\\Videos\\RLClipper"
tracked_player = ""          # pseudo du joueur suivi (F4), rempli au premier replay
port = 8765
rush_retention_days = 7

[parser]
engine = "subtr-actor"       # ou "rrrocket"
rrrocket_path = ""

[statsapi]
url = "ws://127.0.0.1:49124"
connect_timeout_s = 5
command_confirm_timeout_s = 3

[capture]
recorder = "ffmpeg"          # ou "obs" (option)
pre_roll_s = 1.0
countdown_s = 5
max_drift_s = 0.5
retries_per_shot = 1

[obs]
url = "ws://127.0.0.1:4455"
password = ""
profile = "RL Clipper"

[ffmpeg]
grab = "ddagrab"             # ou "gdigrab"
encoder = "auto"             # h264_nvenc | hevc_amf | h264_qsv | libx264

[edit]
fps = 60
style = "clean"              # clean | hype
framing = "blur"             # blur | follow_ball
target_s = 45
music_db = 0
game_audio_db = -12
loudness_lufs = -14

[ai]
mode = "rules"               # rules | claude_code
claude_bin = "claude"
timeout_s = 60
```

### scoring.yaml

Reprend le barème du cahier des charges ; chaque bonus est une règle nommée qui apparaît dans `Moment.reasons`. Les seuils seront recalibrés sur 20 replays pendant le jalon 2.

```yaml
version: 1
max_score: 100
kinds:
  goal:
    base: 50
    window: {before: 4.0, after: 2.0}
    bonus:
      aerial: {points: 15, when: "ball_z > 300"}
      fast_shot: {points: 10, when: "shot_kmh > 100"}
      late: {points: 10, when: "clock_s <= 10 or overtime"}
      decisive: {points: 10, when: "equalizer or winner"}
  save:
    base: 35
    window: {before: 3.0, after: 1.5}
    bonus:
      on_line: {points: 15, when: "time_to_goal_s < 1.0"}
      aerial: {points: 10, when: "ball_z > 300"}
      close_game: {points: 10, when: "abs(score_diff) <= 1"}
  assist:
    base: 30
    window: {before: 4.0, after: 2.0, anchor: goal}
    bonus:
      aerial_pass: {points: 10, when: "ball_z > 300"}
  demo:
    base: 25
    window: {before: 2.0, after: 1.0}
    bonus:
      denied_shot: {points: 15, when: "victim_had_shot_within_1s"}
      aerial: {points: 10, when: "attacker_z > 300"}
  aerial:
    base: 20
    window: {before: 2.0, after: 1.0, anchor: chain}
    bonus:
      chain: {points: 10, per: "extra_aerial_touch"}
      high: {points: 10, when: "max_ball_z > 1200"}
  shot_saved:
    base: 15
    window: {before: 3.0, after: 1.0}
    bonus:
      fast_shot: {points: 10, when: "shot_kmh > 110"}
selection:
  min_moments: 3
  max_moments: 6
  max_total_s: 55
```

Les expressions `when` sont évaluées par un petit évaluateur sûr (variables nommées, comparaisons, `and`/`or`/`abs`), jamais par `eval`.

### timeline.json

La timeline est la seule entrée du rendu ; remonter un clip (F11) revient à réécrire ce fichier puis relancer le rendu.

```json
{
  "schema_version": 1,
  "output": {"width": 1080, "height": 1920, "fps": 60, "path": "clip.mp4"},
  "style": "hype",
  "framing": "follow_ball",
  "music": {"file": "music/track.mp3", "start_s": 12.0, "gain_db": 0},
  "segments": [
    {"rush": "rushes/shot_03.mkv", "in_s": 2.10, "out_s": 4.60, "speed": 0.5,
     "zoom": {"at_s": 3.2, "scale": 1.15}, "shake": true,
     "text": {"value": "0,4 S RESTANTES", "pos": "top_safe"},
     "transition_in": "cut"},
    {"rush": "rushes/shot_01.mkv", "in_s": 0.95, "out_s": 6.95, "speed": 1.0,
     "transition_in": "flash", "text": null}
  ],
  "duck": [{"from_s": 4.0, "to_s": 5.5, "game_audio_db": 0}]
}
```

## Analyse, notation et sélection

La notation est déterministe : même replay et même `scoring.yaml` donnent toujours les mêmes moments, ce qui permet des tests par instantané (snapshot).

### Extraction (module analysis)

1. `subtr_actor.get_replay_frames_data(path)` (le paquet PyPI `subtr-actor-py` s'importe sous le nom `subtr_actor`) donne, en un appel, toutes les frames du fichier (numéro et temps), la balle et les voitures par frame, les joueurs (`meta.team_zero/team_one`), les en-têtes (`MapName`, `NumFrames`…), les buts (`goal_events`), les touches (`touch_events`), les démos (`demolish_infos`) et les passes (`player_stat_events` de type `Assist`). Décision du 13/12/2026 : on n'utilise ni `get_ndarray_with_info_from_replay_filepath` ni `get_stats_events`.
2. Trajectoires gardées **aux frames du fichier** (indice = numéro de frame, `t` = temps de la frame, qui ne commence pas à 0) et non rééchantillonnées à 30 Hz : `ball.npz` (balle ; une frame vide reprend la dernière position connue) et `players.npz` (voitures : `t` (N), `ids` (P), `x`, `y`, `z` de forme (N, P), NaN quand la voiture n'existe pas). Ainsi temps ↔ frame est exact pour `SeekReplay`.
3. Identifiant d'un joueur : `Plateforme:id` (`Epic:…`, `Xbox:…`, `PlayStation:<online_id>`). Une touche sans joueur est attribuée à la voiture la plus proche de la balle dans l'équipe indiquée. Vitesse d'une touche : balle 2 frames après ; d'un but : maximum sur les 3 frames qui le précèdent. But en prolongation : le coup d'envoi qui le précède (balle posée au centre) a eu lieu chrono à 0 ; en prolongation `clock_s` compte le temps joué depuis ce coup d'envoi. Le joueur suivi est marqué par son pseudo (`mark_tracked`, sinon `E_PLAYER_NOT_FOUND`).
4. Conversion des vitesses : 1 uu = 1 cm, donc km/h = uu/s x 0,036.
5. Le résultat est normalisé en `MatchData`, indépendant du parseur ; le parseur de repli `rrrocket` (`rrrocket --network-parse`, v0.11.9) produit le même modèle à partir des données réseau brutes : positions par `ReplicatedRBState`, voiture → joueur par `Pawn:PlayerReplicationInfo`, touches par `Ball_TA:HitTeamNum` (voiture la plus proche de l'équipe), démos par `ReplicatedDemolishExtended`, passes par la hausse de `PRI_TA:MatchAssists` dans les 20 frames qui suivent un but, buts par l'en-tête `Goals`. Binaire rangé dans `%LOCALAPPDATA%\RLClipper\tools\rrrocket\` (chemin dans `rrrocket_path`). Sur les 14 replays locaux : mêmes buts (± 1 frame), mêmes démos, touches à ± 1.

### Détection des actions

| Action | Règle de détection |
| --- | --- |
| But | Liste des buts du replay ; `scorer_id` = joueur suivi |
| Passe décisive | `assister_id` = joueur suivi |
| Tir cadré | Touche après laquelle la trajectoire extrapolée (balistique simple sur 2 s) croise le cadre adverse |
| Arrêt | Touche du joueur suivi sur une balle dont la trajectoire croisait son propre cadre en moins de 2 s, sans but dans les 3 s |
| Tir arrêté | Tir cadré du joueur suivi suivi d'un arrêt adverse |
| Démo | Événement de démolition dont l'attaquant est le joueur suivi |
| Aérien | Série de touches du joueur suivi avec la voiture au-dessus de 300 uu, sans retour au sol entre elles |

Précisions (décision du 12/12/2026, seuils à calibrer sur les replays de référence) :

- **Terrain** : buts en y = ±5120 uu, demi-largeur 893 uu, hauteur 643 uu ; gravité 650 uu/s² ; l'équipe 0 (bleue) défend le but en y < 0. Balistique sans rebond ; une trajectoire qui passe sous le sol est comptée comme roulante.
- **Hauteurs** : la hauteur des voitures vient de `players.npz`. Voiture « au sol » sous 50 uu ; une voiture à moins de 150 uu d'un mur latéral ou de fond n'est pas en l'air.
- **Variables des règles** : `ball_z` d'un but = hauteur de la balle à la dernière touche du buteur ; `shot_kmh` d'un tir arrêté = vitesse de la balle après la touche ; `attacker_z` = hauteur de la voiture de l'attaquant à la démo ; `victim_had_shot_within_1s` = la victime a fait un tir cadré dans la seconde avant la démo ; `score_diff` = écart (équipe du joueur suivi - adversaire) avant l'action ; `winner` = but qui donne à l'équipe gagnante l'avance finale décisive.
- **Aérien sans but** : une série suivie d'un but du joueur suivi dans les 3 s n'est pas un moment « aérien » (le but le couvre déjà).

### Notation

```python
def score(action, rules) -> Moment:
    k = rules.kinds[action.kind]
    pts, reasons = k.base, [f"base:{k.base}"]
    for name, b in k.bonus.items():
        n = b.count(action.ctx) if b.per else int(b.when(action.ctx))
        if n:
            pts += b.points * n
            reasons.append(f"{name}:+{b.points * n}")
    return Moment(kind=action.kind, score=min(pts, rules.max_score),
                  t_start=action.anchor_t - k.window.before,
                  t_end=action.anchor_t + k.window.after, reasons=reasons, ...)
```

L'étiquette affichée se construit à partir des raisons (« But aérien · 112 km/h · dernière seconde »).

### Sélection

```python
def select(moments, sel) -> list[Moment]:
    merged = merge_overlaps(
        sorted(moments, key=t_start)
    )  # union des fenêtres, score max, raisons cumulées
    picked, total = [], 0.0
    for m in sorted(merged, key=lambda m: (-m.score, m.t_start)):
        if len(picked) >= sel.max_moments:
            break
        if total + m.duration > sel.max_total_s and len(picked) >= sel.min_moments:
            continue
        picked.append(m)
        total += m.duration
    hook = max(picked, key=score)
    body = sorted((m for m in picked if m is not hook), key=t_start)
    last_goal = next((m for m in reversed(body) if m.kind == "goal"), None)
    if last_goal:
        body.remove(last_goal)
        body.append(last_goal)
    return [hook, *body]
```

Si le replay contient moins de 3 moments, la sélection garde tout ce qui existe et l'interface l'indique ; si la durée totale reste sous 30 s, les fenêtres sont élargies de 0,5 s de chaque côté jusqu'à l'atteindre ou jusqu'à +2 s par moment.

Le passage de moments à plans (`ShotList`) applique le style : en « Clean » un plan par moment, caméra joueur, vitesse 1,0 ; en « Hype » le moment d'accroche et le dernier but reçoivent un second plan au ralenti (0,5) sur les 1,5 s autour du contact.

## Séquence de capture

> Schéma reconstitué en Mermaid à partir du déroulé ci-dessous (le diagramme d'origine est dans le document en ligne).

```mermaid
stateDiagram-v2
  [*] --> Verifications
  Verifications --> Chargement: env OK
  Chargement --> Preparation: Game.bReplay = true
  Preparation --> Saut
  state "Boucle par plan" as Boucle {
    Saut --> CameraVitesse: Frame à ±2 de la cible
    CameraVitesse --> Enregistrement
    Enregistrement --> Controle: StopRecord à rec_end_t
    Controle --> Saut: plan suivant
    Controle --> Saut: invalide, 1 reprise
  }
  Controle --> Restauration: dernier plan
  Restauration --> [*]
```

La capture est une machine à états asynchrone (`capture/runner.py`) ; chaque transition est journalisée avec l'horloge monotone du PC (`time.perf_counter_ns`) et l'horloge du replay reçue dans le dernier `UpdateState`.

### Déroulé détaillé

1. **Vérifications** (`env`) : processus `RocketLeague.exe` présent, fenêtre en 1920x1080, WebSocket Stats API ouvert et `UpdateState` reçu en moins de 5 s, OBS joignable et profil présent (ou ffmpeg trouvé), au moins 2 Go libres par minute de rushes prévue. Chaque échec renvoie un code et une action à faire.
2. **Chargement** : copie du replay dans Demos s'il vient d'ailleurs, `LoadReplay` avec le chemin, attente de `Game.bReplay = true` (délai 30 s).
3. **Préparation** : `SetHUDVisibility {bVisible: false}`, `SetGameSpeed {Speed: 1}`.
4. **Saut** : `SeekReplay` sur `seek_t` (début de la fenêtre moins `pre_roll_s`), confirmé quand `Game.Frame` est à moins de 2 frames de la cible.
5. **Caméra et vitesse** : `ChangePOV` puis `SetGameSpeed`, puis `SetMatchPaused {bPaused: true}` pour le compte à rebours de 5 s affiché dans l'interface (au premier plan seulement).
6. **Enregistrement** : `StartRecord` ; l'instant réel de début est celui de `RecordStateChanged` (OBS) ou de la première frame (ffmpeg). Reprise de la lecture, puis `StopRecord` quand l'horloge du replay atteint `rec_end_t`. Pendant l'enregistrement, l'agent associe chaque `UpdateState` reçu à son instant monotone.
7. **Contrôle** : l'agent calcule `offset_s` (où se trouve `rec_start_t` dans le fichier) par régression linéaire entre horloge monotone et horloge replay, et `drift_s` (écart max à cette droite). Plan valide si le fichier existe, dure au moins la fenêtre et `drift_s` ≤ 0,5 s.
8. **Reprise** : un plan invalide est refilmé une fois ; au second échec il est marqué `failed`, la capture continue, et le montage s'en passe en le signalant.
9. **Restauration**, toujours exécutée (bloc `finally`, y compris après une annulation) : vitesse 1, HUD visible, pause levée. Le replay reste ouvert ; l'agent ne quitte jamais le jeu.

### Règles d'enregistrement

> **Décision du 12/12/2026** : ffmpeg est l'enregistreur **par défaut** (`recorder = "ffmpeg"`), OBS devient optionnel (`recorder = "obs"`). Le joueur n'installe pas OBS. Conséquences : pas d'aperçu `preview` via `GetSourceScreenshot` (l'écran Capture affiche le journal seul), pas de `GetStats` pour les images perdues, et l'instant de début du fichier est celui de la première frame écrite par ffmpeg (précision à confirmer au spike, jour 4).

- **OBS (option)** : profil dédié créé au premier lancement après accord ; scène avec une seule source « Capture de jeu » sur `RocketLeague.exe` ; sortie MKV 1920x1080 60 i/s ; encodeur matériel (NVENC, AMF ou QuickSync) en CQP 18 ; piste audio du jeu seule.
- **ffmpeg (défaut)** : `ffmpeg -f lavfi -i ddagrab=output_idx=0:framerate=60 -c:v h264_nvenc -cq 18 shot.mkv` (repli `gdigrab` abandonné au spike : image figée) ; l'audio passe par WASAPI loopback quand il est disponible, sinon le plan est muet et le montage utilise la musique seule.
- **Pendant la capture** : surveillance du focus de la fenêtre du jeu toutes les 250 ms ; perte de focus = plan annulé et repris après retour du focus.
- **Ralenti sans SetGameSpeed** : si le spike montre que la commande est indisponible, le plan est filmé à vitesse 1 et le ralenti est fait au montage (`minterpolate` puis `setpts`).

## Pipeline de montage

Le montage se fait en deux temps : `edit/planner.py` transforme `capture.json` + réglages (+ `ai_plan.json` s'il existe) en `timeline.json`, puis `edit/render.py` traduit la timeline en une commande ffmpeg. Les deux sont des fonctions pures testées séparément ; seule la seconde lance un processus.

### Planification de la timeline

1. Ordre des segments : celui de la sélection (accroche, corps, final), ou `ai_plan.order` s'il est valide.
2. Coupe fine : `in_s = offset_s + (t_start - rec_start_t)`, `out_s = in_s + (t_end - t_start) / speed`, arrondis à la frame (1/60 s).
3. Gabarit : accroche 2 à 3 s (ralenti sur le contact en « Hype »), corps dans l'ordre du match, final sur le dernier but ; durée totale ramenée dans \[30, 60\] s en rognant les fins de fenêtre de 0,25 s en 0,25 s.
4. Effets selon le style : « Clean » = coupes franches, cadrage flou ; « Hype » = flash blanc de 3 images, zoom 110 à 120 % sur l'impact, tremblement de 0,3 s sur les buts, rampe vers 0,5x avant la touche.
5. Textes : gabarits de règles (« DERNIÈRE SECONDE », « 112 KM/H ») ou textes de Claude Code, placés dans la zone sûre TikTok (y entre 150 et 1520 px, x entre 60 et 900 px).
6. Musique : début choisi pour que l'accroche tombe sur le premier temps fort détecté par l'énergie RMS (V1) ; calage sur le tempo avec librosa en V2.

### Rendu ffmpeg

Une seule passe `filter_complex`, écrite dans un fichier script (`-filter_complex_script`) pour éviter la limite de longueur de ligne Windows. Par segment :

```text
[0:v] trim=start=IN:end=OUT, setpts=(PTS-STARTPTS)/SPEED,
      <cadrage>, <zoom>, <texte> [v0]
[0:a] atrim=start=IN:end=OUT, asetpts=PTS-STARTPTS, atempo=SPEED, volume=-12dB [a0]
```

| Étape | Filtres ffmpeg |
| --- | --- |
| Cadrage « fond flou » | `split` → fond `scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=30` ; avant `scale=1080:-2` ; `overlay=(W-w)/2:(H-h)/2` |
| Cadrage qui suit la balle | `crop=1080*ih/1920:ih:x='expr':0` puis `scale=1080:1920` ; `x` vient de la position écran de la balle, lissée sur 0,5 s, écrite dans un fichier `sendcmd` |
| Zoom d'impact | `zoompan` sur 0,4 s autour de `zoom.at_s` |
| Tremblement | `crop` avec décalage sinusoïdal de 8 px pendant 0,3 s |
| Ralenti sans SetGameSpeed | `minterpolate=fps=120:mi_mode=mci`, puis `setpts=2*PTS` |
| Transitions | `concat` pour les coupes ; flash = `fade=t=out:c=white` sur 3 images |
| Textes | `drawtext` avec la police embarquée (Anton ou Archivo Black, licence OFL), contour 6 px |
| Son | `amix` musique + jeu, `sidechaincompress` ou `volume` par plage pour les explosions de but, `loudnorm=I=-14:TP=-1.5:LRA=11` en deux passes |
| Encodage | `h264_nvenc -preset p5 -cq 20` (ou `hevc_amf`, `h264_qsv`, repli `libx264 -crf 20 -preset veryfast`), `-pix_fmt yuv420p -movflags +faststart`, AAC 192 kb/s |

La position écran de la balle pour le cadrage qui suit la balle est estimée en projetant la position 3D du replay avec la caméra du plan ; comme les paramètres exacts de la caméra du jeu ne sont pas exposés, ce mode est calibré pendant la phase de finition et reste en V1 une option, le « fond flou » étant le défaut.

La progression du rendu est lue sur `-progress pipe:1` (champ `out_time_ms`) et relayée sur le WebSocket. Un échec ffmpeg garde la timeline et les rushes ; seul le rendu est à relancer.

## Gestion des erreurs et journalisation

Toute erreur attendue est une `ClipperError(code, message, hint, retryable)` ; le code est stable, affiché dans l'interface avec l'action à faire, et sert de clé dans les tests. Une exception inattendue est convertie en `E_INTERNAL` avec la trace dans le journal, et le job passe en `failed` sans toucher aux fichiers déjà produits.

| Code | Étape | Cause | Comportement |
| --- | --- | --- | --- |
| `E_REPLAY_PARSE` | Analyse | Replay corrompu ou format de saison non géré | Essai avec rrrocket, puis message « mettre à jour l'outil » |
| `E_PLAYER_NOT_FOUND` | Analyse | Joueur suivi absent du replay | Demande de choisir le joueur dans la liste |
| `E_NO_MOMENTS` | Notation | Aucun moment au-dessus de 0 | Proposition d'élargir aux touches aériennes |
| `E_RL_NOT_RUNNING` | Vérifications | Processus du jeu absent | « Lance Rocket League » ; nouvel essai toutes les 2 s |
| `E_STATSAPI_DISABLED` | Vérifications | Aucune connexion sur 49124 ou `PacketSendRate` à 0 | Proposition d'écrire l'ini, puis relancer le jeu |
| `E_STATSAPI_LOST` | Capture | WebSocket fermé pendant la capture | 3 reconnexions avec attente de 1, 2, 4 s, puis plan en échec |
| `E_REPLAY_LOAD` | Capture | `bReplay` jamais vrai après 30 s | Job en échec, rushes conservés |
| `E_COMMAND_REFUSED` | Capture | Seek, caméra ou vitesse sans effet observé en 3 s | Une reprise ; si EAC est en cause, lien vers la procédure du spike |
| `E_OBS_UNREACHABLE` | Vérifications | OBS fermé ou mauvais mot de passe | Proposition du repli ffmpeg |
| `E_RECORD_FAILED` | Capture | Fichier absent ou vide après `StopRecord` | Une reprise, puis plan en échec |
| `E_DRIFT` | Capture | `drift_s` > 0,5 s | Une reprise, puis plan en échec |
| `E_FOCUS_LOST` | Capture | Fenêtre du jeu sans focus | Pause, reprise du plan au retour du focus |
| `E_DISK_FULL` | Vérifications, Capture | Moins de 2 Go par minute prévue | Arrêt propre, proposition de purger les rushes |
| `E_FFMPEG` | Montage | Code de sortie non nul | Timeline et rushes conservés ; rendu relançable |
| `E_AI_FALLBACK` | Notation (IA) | Claude Code absent, délai dépassé ou JSON invalide | Avertissement seulement, mode règles |
| `E_CANCELLED` | Toutes | Bouton Annuler | Restauration du jeu, job `cancelled` |

### Journalisation

- **Format** : JSON Lines via structlog, un objet par ligne : `ts` (ISO 8601, ms), `mono_ns`, `level`, `job_id`, `stage`, `source` (`core`, `statsapi`, `obs`, `ffmpeg`, `ai`), `event`, champs libres.
- **Fichiers** : `jobs/<id>/job.log.jsonl` pour tout ce qui concerne un clip, `logs/agent.log.jsonl` pour le reste, rotation 10 Mo x 5.
- **Trace des commandes** : chaque commande Stats API envoyée et chaque requête OBS est journalisée avec son instant, sa charge utile et l'instant de sa confirmation ; les `UpdateState` ne sont journalisés qu'à 1 Hz, sauf pendant un enregistrement (tous, pour recalculer le recalage).
- **Sortie ffmpeg** : stderr complet dans `jobs/<id>/ffmpeg.log`.
- **Données sensibles** : le mot de passe OBS n'est jamais journalisé ; les pseudos des joueurs restent locaux.
- **Diagnostic** : bouton « Copier le diagnostic » qui assemble `request.json`, `capture.json` et les 200 dernières lignes du journal du job.

## Tests

La suite par défaut tourne sans Rocket League ni OBS, sur Windows et Linux, en moins de 2 minutes ; les tests qui demandent le jeu sont marqués `@pytest.mark.game` et lancés à la main.

| Niveau | Ce qui est testé | Outils et données |
| --- | --- | --- |
| Unitaire | Évaluateur des règles `when`, notation, fusion et sélection, calcul de `in_s`/`out_s`, recalage par régression, validation du JSON de Claude Code | pytest, hypothesis pour les fenêtres qui se chevauchent |
| Instantané | `moments.json` de 20 replays de référence ; `timeline.json` et script ffmpeg générés pour 5 cas | syrupy ; replays dans `tests/fixtures/replays/`, hors de Git (décision du 12/12/2026) : ces tests ne tournent que sur le PC du joueur |
| Contrat | Le faux serveur Stats API rejoue des traces enregistrées pendant le spike ; le `GameController` réel doit s'y comporter comme prévu (confirmations, délais, reconnexion) | `tests/fakes/fake_statsapi.py` (websockets), traces `.jsonl` |
| Intégration | Job complet analyse → capture simulée → montage réel : le faux enregistreur produit des rushes synthétiques (`testsrc2` + horloge incrustée) et ffmpeg monte un vrai MP4 | ffmpeg, ffprobe pour vérifier 1080x1920, durée, -14 LUFS ± 1 |
| API | Endpoints REST et WebSocket | httpx `AsyncClient`, pytest-asyncio |
| Jeu (manuel) | Capture réelle d'un replay de référence, mesure du décalage et de la dérive | `pytest -m game`, rapport dans `reports/` |
| Acceptation | Critères de passage des jalons (8 sur 10 pour la sélection, 10 clips sans intervention, moins de 1 plan sur 20 refilmé) | script `tools/acceptance.py` + fiche manuelle |

Le faux enregistreur incruste l'horloge du replay dans chaque image ; un test lit cette horloge par OCR minimal (chiffres 7 segments) sur la première et la dernière image du clip pour vérifier la précision de coupe à ± 0,2 s.

CI GitHub Actions : ruff, mypy `--strict` sur `rlclipper/`, pytest (hors `game`), sur `windows-latest` et `ubuntu-latest` ; build PyInstaller sur Windows à chaque tag.

## Structure du dépôt et dépendances

Un seul dépôt, géré avec uv ; le script du spike vit dans `spike/` et n'est pas importé par l'agent.

```text
rl-clipper/
  pyproject.toml            dépendances, scripts, config ruff/mypy/pytest
  uv.lock
  README.md
  rlclipper/
    __main__.py             python -m rlclipper : démarre le serveur, ouvre le navigateur
    config/                 settings.py (pydantic-settings), defaults/scoring.yaml
    storage/                db.py, migrations/001_init.sql, workspace.py, purge.py
    logs/                   setup.py (structlog)
    library/                index.py, watcher.py
    analysis/               models.py, parsers/subtr_actor.py, parsers/rrrocket.py
    scoring/                models.py, rules.py (évaluateur), detect.py, score.py, select.py, shots.py
    ai/                     claude_code.py, schema.json, prompt.md
    capture/                models.py, runner.py, sync.py, statsapi_client.py,
                            statsapi_constants.py, obs_recorder.py, ffmpeg_recorder.py
    edit/                   planner.py, render.py, filters.py, fonts/
    env/                    checks.py
    orchestrator/           jobs.py, stages.py
    server/                 app.py, routes/, ws.py
    web/                    index.html, app.js, styles.css (écrans de la maquette)
  spike/
    spike_statsapi.py       script du jalon 1
    traces/                 traces enregistrées, réutilisées par les tests de contrat
    RESULTS.md
  tests/
    unit/  snapshot/  contract/  integration/  api/  game/
    fakes/                  fake_statsapi.py, fake_recorder.py, fake_ai.py
    fixtures/replays/       20 replays de référence (hors de Git)
  tools/
    acceptance.py  calibrate_scoring.py  fetch_ffmpeg.py
  packaging/
    rlclipper.spec          PyInstaller, ffmpeg.exe embarqué
  .github/workflows/ci.yml
```

L'interface reprend les quatre écrans de la maquette (Bibliothèque, Moments et style, Capture, Aperçu) en HTML statique + HTMX, sans étape de build JavaScript, pour garder un seul langage à maintenir.

| Dépendance | Version | Usage | Licence |
| --- | --- | --- | --- |
| Python | 3.12 | Langage | PSF |
| subtr-actor-py | 3.1.x (3.1.2 du 10 déc. 2026), épinglée | Parsing des replays | MIT |
| rrrocket | dernière version, binaire optionnel | Parseur de repli | MIT |
| numpy | 2.x | Trajectoires, détection | BSD |
| pydantic, pydantic-settings | 2.x | Modèles, config | MIT |
| PyYAML, tomli-w | — | scoring.yaml, écriture de config.toml | MIT |
| websockets | 13+ | Client Stats API | BSD |
| obsws-python | 1.8 | Client obs-websocket v5 | GPL-3.0 |
| FastAPI, uvicorn | récentes | Serveur local | MIT, BSD |
| htmx | 2.x (fichier statique) | Interface | BSD-0 |
| watchdog | 5+ | Surveillance du dossier Demos | Apache-2.0 |
| structlog | — | Journaux JSON | MIT/Apache |
| psutil, pywin32 | — | Processus du jeu, focus de fenêtre | BSD, PSF |
| ffmpeg | 7.x (build gyan.dev ou BtbN, embarqué) | Capture de repli, rendu | GPL (build complet) |
| librosa | V2 seulement | Tempo de la musique | ISC |
| pytest, pytest-asyncio, hypothesis, syrupy, httpx, ruff, mypy | — | Développement | divers |
| PyInstaller | 6.x | Exécutable Windows | GPL avec exception |
| OBS Studio | 30+ (installé par le joueur, optionnel) | Capture optionnelle ; ffmpeg est le défaut | GPL-2.0 |
| Claude Code | installé par le joueur, optionnel | Option IA | abonnement Claude |

obsws-python et le build ffmpeg complet sont sous GPL : sans importance pour un outil perso non distribué, à revoir (licence GPL du projet ou build ffmpeg LGPL) si l'exécutable est un jour partagé.

## Performances cibles

Un clip de 45 s à partir de 5 moments doit sortir en moins de 3 minutes après le clic « Générer », dont l'essentiel est la capture en temps réel. Mesures sur la configuration minimale du cahier des charges (GPU avec encodeur matériel, SSD).

| Mesure | Cible | Comment elle est mesurée |
| --- | --- | --- |
| Nouveau replay visible dans la bibliothèque | < 5 s | Horodatage watchdog → événement WS |
| Analyse + notation d'un match de 5 min | < 10 s (cible interne 5 s) | Chronomètre de l'étape, test instantané |
| Démarrage de l'agent jusqu'à l'UI | < 3 s | `__main__` → première réponse HTTP |
| Capture | ≤ 1,3 x la durée des plans (+ compte à rebours) | Somme des plans / durée de l'étape |
| Confirmation d'une commande Stats API | < 500 ms (délai max 3 s) | Envoi → `UpdateState` qui la confirme |
| Précision de coupe | ± 0,2 s | Test d'intégration avec horloge incrustée ; mesure réelle pendant le spike |
| Rendu d'un clip de 45 s | < 60 s avec encodeur matériel, < 180 s en libx264 | Chronomètre de l'étape |
| Remontage sans refilmer (F11) | < 60 s | Clic → événement `done` |
| Impact sur le jeu pendant la capture | 60 i/s tenus, moins de 1 % d'images perdues | Statistiques d'OBS (`GetStats`) |
| Mémoire de l'agent | < 500 Mo hors ffmpeg | psutil |
| Disque par minute de rushes | ≈ 0,5 à 1 Go (CQP 18, 1080p60), à confirmer au spike | Taille des fichiers ; purge après 7 jours |

## Jalon 1 : protocole du spike EAC (1 semaine)

Le spike répond à une question binaire : les commandes de replay de la Stats API fonctionnent-elles avec EAC actif ? Il livre `spike/spike_statsapi.py` (environ 200 lignes), des traces `.jsonl` réutilisées par les tests de contrat, et `spike/RESULTS.md` qui remplit le tableau ci-dessous.

| Jour | Travail | Résultat attendu |
| --- | --- | --- |
| 1 | Activer la Stats API (`PacketSendRate=30`), client WebSocket qui journalise tout, partie hors ligne puis en ligne | Liste des événements réellement reçus et de leur fréquence |
| 2 | `LoadReplay`, `SeekReplay` (Frame et TimeSeconds), `SetGameSpeed`, avec EAC actif (lancement normal) | Pour chaque commande : acceptée, ignorée ou refusée ; délai de confirmation |
| 3 | `ChangePOV` : relever les valeurs de `Perspective` et le format de `Focus` qui marchent ; `SetHUDVisibility`, `SetMatchPaused` | `statsapi_constants.py` rempli ; caméra libre pilotable ou non |
| 4 | Enregistrement ffmpeg (`ddagrab`, repli `gdigrab`) d'un but, mesure de `offset_s` et `drift_s` sur 10 plans | Précision de coupe mesurée, confirmation du ± 0,2 s ; son du jeu capté ou non |
| 5 | Si un refus au jour 2 ou 3 : refaire les tests avec le jeu lancé sans EAC (mode hors ligne dédié au rendu) ; sinon refaire le jour 4 avec `gdigrab` pour comparer | Mode retenu documenté, avec ses contraintes pour le joueur |

**Critère de passage** : un but filmé automatiquement, sans toucher au jeu, caméra et ralenti appliqués, coupe à ± 0,2 s, avec EAC actif ou dans un mode sans EAC acceptable (lancement simple, aucun mod).

**Conséquences sur l'architecture** :

- **Tout marche avec EAC** : la conception ci-dessus s'applique telle quelle.
- **Marche seulement sans EAC** : ajout d'une vérification « jeu lancé en mode rendu » dans `env`, et d'un guide dans l'interface ; aucun autre module ne change.
- **Pas de caméra libre ou pas de vitesse** : `pov` limité à `player`/`ballcam`, ralenti fait au montage ; F12 réduite.

**Scénario retenu au spike (13/12/2026)** : tout marche avec EAC, sauf la caméra : pas de ballcam ni de caméra libre pilotable, donc `pov` limité à `player`. La vitesse marche : le ralenti reste fait en jeu (`SetGameSpeed`). Capture ffmpeg `ddagrab` seule.
- **Commandes de replay inutilisables** : la Capture est remplacée par un `VideoImporter` qui découpe un enregistrement existant de la partie, aligné sur le replay par les événements de but ; Analyse, Notation et Montage restent identiques, grâce au format `capture.json` commun.

## Questions ouvertes

- ~~Les commandes de replay fonctionnent-elles avec EAC actif ?~~ Oui (spike, jour 2).
- ~~Quelles valeurs accepte `ChangePOV.Perspective`, et existe-t-il une caméra libre pilotable ?~~ `PlayerView`, `AutoCam`, `Fly`, `SoftAttach`, `HardAttach` ; pas de caméra libre pilotable (spike, jour 3).
- ~~`Game.Frame` correspond-il aux frames du fichier lues par subtr-actor-py ?~~ Oui, exactement (spike, jour 2).
- ~~Comment masquer la barre du replay, la jauge de boost et les pseudos ?~~ Touche H du jeu, à la main (spike, jour 4).
- Les modules de `get_stats_events` de subtr-actor-py exposent-ils déjà les arrêts et les tirs, ce qui éviterait la détection maison ? (jalon 2)
- Quelle police de titre et quelle bibliothèque de musiques libres embarquer par défaut ?
- subtr-actor ne trouve que 33 des 49 passes décisives des en-têtes (rrrocket : 48). Faut-il compléter les passes de subtr-actor par celles de rrrocket quand il est installé ? (13/12/2026)

## Sources

- [Documentation Rocket League Stats API](https://www.rocketleague.com/en/developer/stats-api) : ports, fichier ini, format des messages, liste des événements et commandes
- [subtr-actor-py sur PyPI](https://pypi.org/project/subtr-actor-py/) : version 3.1.2 et fonctions Python exposées
- [subtr-actor sur GitHub](https://github.com/blastorg/subtr-actor)
- [Cahier des charges RL Clipper](https://claude.ai/artifact/D7UKwk6grCkGPBR4EnzSTH)
- [Maquette RL Clipper](https://claude.ai/artifact/98oCAFYb9gPZFtR86hLmtD)
- [Rapport de faisabilité RL Clipper](https://claude.ai/artifact/94Ho33rFNA6dkFbTKDwcsH)
