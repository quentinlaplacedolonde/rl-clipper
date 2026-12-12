# Résultats du spike Stats API + EAC

À remplir pendant la semaine du spike (voir `docs/ROADMAP.md`, phase 1). Une case vide = pas encore testé.

- Version du jeu :
- Plateforme (Steam / Epic) :
- Version d'OBS :
- Date :

## Jour 1 · Événements reçus

`PacketSendRate` utilisé : 30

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
| LoadReplay | | | | | |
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
