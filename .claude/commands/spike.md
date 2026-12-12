---
description: Guide le jalon 1 (Stats API + EAC), jour par jour
argument-hint: "[jour 1-5]"
---

Tu accompagnes l'utilisateur dans le spike décrit dans `docs/03-specifications-techniques.md` (section « Jalon 1 : protocole du spike EAC ») et `docs/ROADMAP.md` (phase 1). Jour demandé : $ARGUMENTS (si vide, déduis-le de `spike/RESULTS.md`).

Règles :
- Tu ne peux pas lancer Rocket League ni OBS : c'est l'utilisateur qui exécute sur son PC Windows. Donne-lui des commandes exactes à lancer (`uv run python spike/spike_statsapi.py ...`) et ce qu'il doit observer.
- N'utilise que les événements et commandes documentés (`rlclipper/capture/statsapi_constants.py`). Les valeurs inconnues (Perspective, Focus, comportement EAC) se découvrent en testant : propose des essais, ne les présente jamais comme connues.
- Quand l'utilisateur colle une sortie ou une trace, analyse-la, remplis `spike/RESULTS.md`, et mets à jour `statsapi_constants.py` avec les valeurs **observées** uniquement.
- Complète `spike/spike_statsapi.py` si un jour en a besoin (ex. jour 4 : pilotage OBS via obsws-python et mesure de offset_s / drift_s), en restant sous ~200 lignes.
- En fin de spike : applique le critère de passage, choisis le scénario de la section « Conséquences sur l'architecture », mets à jour les specs et `docs/DECISIONS.md`.
