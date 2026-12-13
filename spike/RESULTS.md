# Résultats du spike Stats API + EAC

À remplir pendant la semaine du spike (voir `docs/ROADMAP.md`, phase 1). Une case vide = pas encore testé.

- Version du jeu :
- Plateforme (Steam / Epic) : Epic (`C:\Program Files\Epic Games\rocketleague`)
- Enregistreur : ffmpeg 9.1 (gyan.dev), OBS abandonné (voir DECISIONS.md)
- Date : début le 12/12/2026

## Jour 1 · Événements reçus

Observations du 12/12/2026 (jeu lancé normalement depuis Epic, `EasyAntiCheat_EOS.exe` actif) :

- Le journal du jeu confirme l'activation : `StatsAPI: PacketSendRate=(30.0000) Port=(49123) WebPort=(49124)`. Les deux ports écoutent sur `0.0.0.0`.
- **Le WebSocket ne répond pas aux pings** : avec les réglages par défaut de `websockets` (ping toutes les 20 s), la connexion est coupée (`1011 keepalive ping timeout`). Le client doit se connecter avec `ping_interval=None`.
- **Dans les menus : aucun message** (0 en 20 s, puis 0 en 40 s). Pas d'`UpdateState` hors partie ou replay.
- Version Epic : les replays sont dans `Documents\My Games\Rocket League\TAGame\DemosEpic` (et non `Demos`).

`PacketSendRate` utilisé : 30, dans `TAGame\Config\DefaultStatsAPI.ini` (pas de `TAStatsAPI.ini` dans cette installation ; valeur d'origine 0, sauvegarde `DefaultStatsAPI.ini.bak` à côté). Ports d'origine : `Port=49123`, `WebPort=49124`.

| Événement | Reçu hors ligne ? | Reçu en ligne ? | Reçu pendant un replay ? | Fréquence observée | Remarques |
| --- | --- | --- | --- | --- | --- |
| UpdateState | | | | | |
| GoalScored | | | | | |
| BallHit | | | | | |
| ReplayCreated | | | | | |

Structure réelle de `UpdateState.Data.Game` (coller un exemple) :

```json
```

## Jours 2-3 · Commandes

| Commande | Données envoyées | EAC actif : résultat (acceptée / ignorée / refusée) | Délai de confirmation | Sans EAC : résultat | Remarques |
| --- | --- | --- | --- | --- | --- |
| LoadReplay | `{"Path": "C:\\Users\\...\\X.replay"}` (barres inverses) | **refusée** : le jeu ré-analyse `Data` sans les échappements → `Failed to parse JSON … Invalid escape character` puis `LoadRepaly missing FileName or Path` (journal du jeu) | — | | Ce n'est pas EAC : erreur de format |
| LoadReplay | `{"Path": "C:/Users/.../DemosEpic/X.replay"}` (barres obliques) | **acceptée** depuis les menus | 5,6 s jusqu'au 1er `UpdateState` avec `bReplay=true` | | Événements à l'ouverture : `ReplayCreated`, `MatchCreated`, `MatchInitialized`, `PlayerJoined`×4, `CountdownBegin`, `RoundStarted` |
| SeekReplay (Frame) | `{"Frame": 3000}` | **acceptée** | ≈ 0,55 s ; 1re frame vue 3006 (la lecture continue pendant le saut) | | |
| SeekReplay (TimeSeconds) | `{"TimeSeconds": 120}` | acceptée mais **sens inconnu** : arrivée frame 3606 (temps 195,7 s, chrono 169), ni temps 120 ni chrono 120 | ≈ 0,5 s | | **Ne pas utiliser** |
| SetGameSpeed | `{"Speed": 0.5}` puis `{"Speed": 1.0}` | **acceptée** : 11 frames/s réelles à 0,5 contre 22 à 1,0 | < 0,1 s | | |
| ChangePOV | `{"Focus": 5}` (entier = `Shortcut` du joueur) | **acceptée** : `Game.Target.Shortcut` passe à 5 | < 3 s | | `{"Focus": "6"}` (texte) : cible perdue (`Target.Shortcut` = null) ; `{}` sans effet |
| SetHUDVisibility | `{"bVisible": false}` | **acceptée** : score et chrono masqués. **Restent affichés : la barre d'avancement du replay et le nom du joueur suivi** | — | | Gênant pour un clip propre : à résoudre (recadrage, autre réglage) |
| SetMatchPaused | `{"bPaused": true}` puis `false` | **acceptée** : frame figée à 5290 pendant 4 s, puis reprise | < 0,1 s | | |

- **Toute commande reçue est écrite dans `Launch.log`** (`StatsAPI: CommandJson=(…)`), avec l'erreur éventuelle : c'est le meilleur moyen de diagnostic. Le journal est écrit par paquets (plusieurs dizaines de secondes de retard).
- **`Data` des événements entrants est une chaîne JSON** (double encodage), à décoder une seconde fois.
- Valeurs de `Perspective` qui marchent : **`PlayerView`** (« Vue du joueur »), **`AutoCam`** (« Caméra Auto »), **`Fly`** (« Vol »), **`SoftAttach`** (« Fixation souple »), **`HardAttach`** (« Fixation dur »). « Réalisateur » : nom non trouvé. `{"Focus": n}` seul ramène la vue joueur sur le joueur n (vu à l'écran). `Focus` et `Perspective` s'envoient ensemble ou séparément ; sans aucun des deux : `missing Focus or Perspective`. Refusées (`unknown Perspective`) : Default, BallCam, Ballcam, Player, Player View, Director, Directors, DirectorCam, FreeCam, Free, Spectator, Auto, Auto Cam, Car, Ball, Follow, Chase, Cinematic, Overhead, Behind, FirstPerson, TopDown, Static, Goal, Attach, SoftLock, HardLock, Lock…
- Format de `Focus` : **entier = `Shortcut`** du joueur (présent dans `UpdateState.Players[].Shortcut` et `Game.Target.Shortcut`)
- Caméra libre pilotable (position, angle) : **non** : la vue « Vol » existe, mais aucune commande documentée ne règle sa position ni son angle. **Pas de ballcam** parmi les vues du replay.
- `Game.Frame` = frames de subtr-actor-py : **oui, identique** (9 points comparés, frames 44 à 4068). `Game.Elapsed` = `time` de la frame du fichier (± 0,03 s), `Game.TimeSeconds` = chrono restant (`seconds_remaining`). Le replay n'est **pas** à 30 frames/s : 8305 frames pour 439,9 s (≈ 19 à 22 frames/s, variable) malgré `RecordFPS = 30`.

Structure observée de `UpdateState.Data` (types seulement) : `MatchGuid` ; `Players[]` : `Name`, `PrimaryId`, `Shortcut`, `TeamNum`, `Score`, `Goals`, `Shots`, `Assists`, `Saves`, `Touches`, `CarTouches`, `Demos`, `bHasCar`, `Speed`, `Boost`… ; `Game` : `Teams[]`, `PlaylistId`, `TimeSeconds`, `bOvertime`, `Frame`, `Elapsed`, `Ball {Speed, TeamNum}` (pas de position), `bReplay`, `bHasWinner`, `Winner`, `Arena`, `bHasTarget`, `Target {Name, Shortcut, TeamNum}`. Fréquence : ≈ 31/s avec `PacketSendRate=30`.

Événements non listés par les specs mais reçus : `BoostPickup`, `ClockUpdatedSeconds`, `CrossbarHit`, `MatchCreated`, `MatchInitialized`, `PlayerJoined`, `CountdownBegin`, `RoundStarted`.

## Jour 4 · Enregistrement ffmpeg (10 plans)

Essai 1 (12/12/2026, `record --frame 2560 --seconds 8`, h264_nvenc, RTX 3050, écran 1920x1080) :

- **ffmpeg `ddagrab` filme l'écran tel quel : le jeu doit être au premier plan.** Ici, VS Code était devant : vidéo inutilisable (supprimée). D'où `--delay` (compte à rebours) et, dans l'agent, la surveillance du focus prévue par les specs.
- ffmpeg met **1,1 s** entre son lancement et sa première image.
- Recalage sur la partie continue (241 `UpdateState`) : pente horloge replay / horloge PC = 1,0034, **`drift_s` = 0,08 s** (limite 0,5 s).
- **`Game.Elapsed` saute pendant le ralenti de but du jeu** (`GoalReplayStart` / `GoalReplayEnd`) : +8,8 s alors que `Frame` avance normalement. Le recalage doit s'arrêter au premier saut, et un plan ne doit pas inclure le ralenti de but automatique.
- Un saut en arrière depuis la fin du replay recrée le match (`MatchDestroyed`, `PlayerLeft`, `MatchCreated`, `PlayerJoined`).


Essais 2 à 11 (13/12/2026, même réglage, Rocket League au premier plan, replay « clipper », vue joueur, HUD masqué). Recalage sur les `UpdateState` reçus **0,5 s après** le lancement d'ffmpeg (`--settle`) :

- **Après un `SeekReplay`, le replay cale environ 0,4 s puis rattrape** (Elapsed avance de 0,16 s en 0,36 s, puis bondit). Passé ce délai, la pente est **1,000** et le résidu **≤ 2 ms** sur tous les plans. Le pré-roll de 1 s des plans couvre ce calage.
- **Retard image constant d'environ 0,34 s** entre l'instant prédit par la Stats API (`offset_s` = temps replay à la 1re image annoncée par `-progress`) et l'image réellement filmée. Mesuré sur 3 touches de balle visibles (étincelle au contact) : 0,29 / 0,37 / 0,37 s, précision de lecture ± 0,05 s. Cause probable : `-progress` annonce la 1re image avec la latence de l'encodeur. Une correction fixe suffit : `CAPTURE_LAG_S = 0,34` dans `statsapi_constants.py`.
- ffmpeg met **0,61 à 0,74 s** entre son lancement et sa 1re image annoncée (1,1 s à l'essai 1, jeu en arrière-plan).
- **Ralenti de but en mode replay : sauté.** `GoalScored` arrive au but, puis ~3 s plus tard `GoalReplayStart` et `GoalReplayEnd` à 50 ms d'écart, `Elapsed` bondit de ~8,7 s et le coup d'envoi suivant commence (`CountdownBegin`). Un plan qui contient un but doit donc finir moins de ~3 s après lui.
- **Restent à l'écran malgré `SetHUDVisibility false` :** la barre de contrôle du replay en bas (vitesse « MAJ GAUCHE 100 % », vue, nom du joueur suivi, frise des buts), « F Effets spéciaux » en bas à gauche, la jauge de boost en bas à droite et les étiquettes de pseudo au-dessus des voitures. Un recadrage 9:16 au centre garde le bas de la barre et le nom du joueur.

| Plan | Frame de départ | offset_s (temps replay à la 1re image) | drift_s | Durée fichier | OK ? |
| --- | --- | --- | --- | --- | --- |
| 1 | 2560 | 134,208 | 0,001 | 7,6 s | oui |
| 2 | 2900 | 157,626 | 0,0007 | 5,7 s | oui |
| 3 | 3280 | 180,954 | 0,0009 | 5,9 s | oui |
| 4 | 4000 | 214,621 | 0,0011 | 5,7 s | oui |
| 5 | 1000 | 62,095 | 0,0008 | 5,7 s | oui |
| 6 | 4380 | 240,819 | 0,002 | 5,7 s | oui |
| 7 | 4830 | 270,298 | 0,0009 | 5,7 s | oui |
| 8 | 5500 | 309,915 | 0,001 | 5,7 s | oui |
| 9 | 6050 | 335,155 | 0,0022 | 5,7 s | oui |
| 10 | 7460 | 408,675 | 0,0007 | 5,7 s | oui |

- Précision de coupe ± 0,2 s atteinte : **oui**, avec la correction fixe de 0,34 s (écart résiduel observé ≤ 0,05 s, à la précision de lecture près).
- Taille disque par minute de rush (h264_nvenc `-cq 18`, 1080p60) : **~326 Mo/min** (321,5 Mo pour 59,2 s).
- Son du jeu : **non capté**. Cette version d'ffmpeg n'a pas d'entrée WASAPI (périphériques : `dshow`, `gdigrab`, `openal`…) et Windows ne montre qu'un micro en `dshow` (pas de « Mixage stéréo »). Comme prévu par les specs, le plan est muet et le montage utilise la musique seule. Piste pour plus tard : capter la sortie son en WASAPI loopback depuis Python, à côté d'ffmpeg (nouvelle dépendance à valider).

## Jour 5 · Mode retenu

Comparaison `gdigrab` (13/12/2026, `record --grabber gdigrab`, fenêtre « Rocket League (64-bit, DX11, Cooked) ») : **inutilisable**. 2 lancements sur 3 échouent (`Error opening input: I/O error`, fenêtre introuvable) ; le seul fichier obtenu (1 Mo pour 6 s, 42 i/s) montre une **image figée** après 1,5 s (`freezedetect`) : le jeu DX11 ne se rafraîchit pas en GDI. **Mode retenu : `ddagrab`**, sans repli `gdigrab`.

Ralenti pendant l'enregistrement : `SetGameSpeed {"Speed": 0.5}` puis `record` : pente horloge replay / horloge PC = **0,49997** (résidu 6 ms). Le contrôle à l'image n'a pas pu être fait (le jeu n'était plus au premier plan, vidéo supprimée).

Ralenti, 2e essai (13/12/2026) : pente **0,5** (157,016 − 156,691 en 0,65 s), résidu 0,4 ms. Touche de balle prédite à 8,92 s de vidéo ((161,30 − 157,016) / 0,5 + 0,34), vue à **8,85 s** : écart 0,07 s ; le mouvement est bien ralenti à l'image. Le 1er essai était resté figé : le replay était en pause (aucun `MatchUnpaused` après le saut). **Le saut ne relance pas un replay en pause : envoyer `SetMatchPaused {"bPaused": false}` avant de filmer.**

HUD : la **touche H** du jeu (appuis successifs : plus ou moins d'informations) masque tout, y compris la barre de contrôle du replay, la jauge de boost et les pseudos (vérifié à l'image). Aucune commande Stats API ne le fait : c'est une étape manuelle avant la capture.

- [x] Tout marche avec EAC actif
- [ ] Marche seulement sans EAC (procédure de lancement pour le joueur : …)
- [x] Pas de caméra libre (vue joueur seulement) ; la vitesse marche (ralenti en jeu)
- [ ] Commandes de replay inutilisables : bascule sur `VideoImporter`

## Critère de passage

Un but filmé automatiquement, sans toucher au jeu, caméra et ralenti appliqués, coupe à ± 0,2 s, avec EAC actif ou dans un mode sans EAC acceptable.

**Résultat (13/12/2026) : critère de passage atteint.**

- Atteint : but filmé automatiquement (plan 2, but du joueur suivi visible à 4,85 s pour 4,815 s prédit, soit 0,035 s d'écart), sans toucher au jeu, caméra joueur appliquée, coupe à ± 0,2 s avec la correction fixe de 0,34 s, EAC actif.
- Ralenti : appliqué (pente 0,5) et vu à l'image (écart 0,07 s).
- HUD : masqué en entier par la touche H du jeu, à presser à la main avant la capture (l'interface le demandera).
- Scénario retenu : **« pas de caméra libre »** (vue joueur seulement, ralenti en jeu possible).
