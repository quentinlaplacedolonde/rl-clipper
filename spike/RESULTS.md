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
| LoadReplay | `{"Path": "C:\\...\\DemosEpic\\48A28682….replay"}` (18:34:34 UTC) | aucun message en 30 s ; effet à l'écran à confirmer | — | | depuis les menus |
| SeekReplay (Frame) | | | | | |
| SeekReplay (TimeSeconds) | | | | | |
| SetGameSpeed | | | | | |
| ChangePOV | | | | | |
| SetHUDVisibility | | | | | |
| SetMatchPaused | | | | | |

- Valeurs de `Perspective` qui marchent :
- Format de `Focus` :
- Caméra libre pilotable (position, angle) : oui / non
- `Game.Frame` = frames de subtr-actor-py : oui / non / écart de …

## Jour 4 · Enregistrement OBS (10 plans)

| Plan | offset_s | drift_s | Durée fichier | OK ? |
| --- | --- | --- | --- | --- |
| 1 | | | | |

- Précision de coupe ± 0,2 s atteinte : oui / non
- Taille disque par minute de rush (CQP 18, 1080p60) :

## Jour 5 · Mode retenu

- [ ] Tout marche avec EAC actif
- [ ] Marche seulement sans EAC (procédure de lancement pour le joueur : …)
- [ ] Pas de caméra libre / pas de vitesse (ralenti au montage)
- [ ] Commandes de replay inutilisables : bascule sur `VideoImporter`

## Critère de passage

Un but filmé automatiquement, sans toucher au jeu, caméra et ralenti appliqués, coupe à ± 0,2 s, avec EAC actif ou dans un mode sans EAC acceptable.

**Résultat :** à remplir
