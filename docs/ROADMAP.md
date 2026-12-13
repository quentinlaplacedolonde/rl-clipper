# Feuille de route RL Clipper

Tâches dans l'ordre, tirées du plan de livraison du [cahier des charges](02-cahier-des-charges.md#plan-de-livraison) et du [protocole du spike](03-specifications-techniques.md#jalon-1--protocole-du-spike-eac-1-semaine). Chaque phase a un **critère de passage** : on ne commence pas la suivante tant qu'il n'est pas atteint. Durées estimées pour un développeur seul sur son temps libre.

Légende : `[ ]` à faire · `[x]` fait · 🎮 demande le PC Windows avec Rocket League (à faire par Quentin, pas par l'agent).

## Phase 0 · Mise en place (½ journée)

- [x] `git init`, premier commit du kit, `git lfs install` et `git lfs track "tests/fixtures/replays/*.replay"`.
- [x] `uv sync` puis `uv run pytest` : la suite de départ passe.
- [x] CI GitHub Actions verte (ruff, mypy, pytest sur Windows et Ubuntu).
- [x] ~~🎮 Installer OBS 30+~~ → abandonné (décision du 12/12/2026 : ffmpeg par défaut). ffmpeg 9.1 (build gyan.dev, avec `ddagrab`) installé via `winget install Gyan.FFmpeg`.

## Phase 1 · Spike EAC et Stats API (1 semaine) — décide de tout le projet

Livrables : `spike/spike_statsapi.py` (~200 lignes), traces `spike/traces/*.jsonl`, `spike/RESULTS.md` rempli.

- [ ] Jour 1 🎮 — Activer la Stats API (`PacketSendRate=30` dans `TAStatsAPI.ini`, relancer le jeu). Client WebSocket (`ws://127.0.0.1:49124`) qui journalise tous les messages en JSONL. Partie hors ligne puis en ligne. → liste des événements reçus et fréquence.
- [x] Jour 2 🎮 — `LoadReplay`, `SeekReplay` (par `Frame` puis `TimeSeconds`), `SetGameSpeed`, EAC actif (lancement normal). → pour chaque commande : acceptée / ignorée / refusée, délai de confirmation via `UpdateState`. Vérifier si `Game.Frame` = frames lues par subtr-actor-py.
- [x] Jour 3 🎮 — `ChangePOV` : relever les valeurs de `Perspective` et le format de `Focus` qui marchent ; `SetHUDVisibility`, `SetMatchPaused`. → remplir `rlclipper/capture/statsapi_constants.py` ; caméra libre pilotable ou non.
- [x] Jour 4 🎮 — Enregistrement ffmpeg (`ddagrab`) d'un but (`spike_statsapi.py record`), mesure de `offset_s` et `drift_s` sur 10 plans. → précision de coupe ± 0,2 s confirmée ou non ; son du jeu capté ou non ; taille disque par minute de rush.
- [x] Jour 5 🎮 — Si refus aux jours 2–3 : refaire avec le jeu lancé sans EAC (hors ligne, dédié au rendu). Sinon : refaire le jour 4 avec `gdigrab` pour comparer. → mode retenu documenté.
- [ ] Remplir `spike/RESULTS.md`, copier les traces dans `tests/fixtures/statsapi_traces/` pour les tests de contrat.
- [ ] Mettre à jour `docs/03-specifications-techniques.md` et `docs/DECISIONS.md` selon le scénario obtenu (voir « Conséquences sur l'architecture » dans les specs).

**Critère de passage** : un but filmé automatiquement, sans toucher au jeu, caméra et ralenti appliqués, coupe à ± 0,2 s, avec EAC actif ou dans un mode sans EAC acceptable (lancement simple, aucun mod). **Sinon** : bascule sur le mode « replay + vidéo de la partie » (`VideoImporter`), Analyse/Notation/Montage inchangés.

> Ce que l'agent de code peut faire pendant la phase 1 sans le jeu : écrire `spike_statsapi.py`, le faux serveur Stats API (`tests/fakes/fake_statsapi.py`), et avancer la phase 2 en parallèle.

## Phase 2 · Analyse et notation (1 semaine)

- [ ] 🎮 Fournir 20 replays de référence variés dans `tests/fixtures/replays/` (buts aériens, arrêts, démos, prolongation) + une fiche `tests/fixtures/replays/CHOIX.md` avec les 3 moments que Quentin aurait choisis pour chacun. Ces fichiers restent **hors de Git** (dépôt public).
- [x] `config` : chargement et validation de `config.toml` (pydantic-settings) et de `scoring.yaml`.
- [x] `storage` : SQLite, migration `001_init.sql` (tables `replay`, `job`, `stage_run`), chemins du workspace.
- [x] `logs` : structlog JSON Lines, journal global + journal par job.
- [ ] `analysis` : `SubtrActorParser` → `MatchData` (`import subtr_actor` ; lire les signatures de get_replay_meta, get_ndarray_with_info_from_replay_filepath, get_stats_events), `ball.npz` à 30 Hz, conversion uu/s → km/h (× 0,036).
- [ ] `analysis` : parseur de repli `RrrocketParser` (binaire optionnel).
- [x] `scoring/rules.py` : évaluateur sûr des expressions `when` (variables, comparaisons, `and`/`or`/`abs`), tests unitaires + hypothesis.
- [x] `scoring/detect.py` : détection but, passe, tir cadré, arrêt, tir arrêté, démo, aérien (règles du tableau des specs).
- [x] `scoring/score.py` et `select.py` : notation, fusion des fenêtres, sélection 3–6 moments, ordre accroche/corps/final, élargissement si < 30 s.
- [x] `scoring/shots.py` : moments → `ShotList` selon le style (Clean / Hype).
- [ ] CLI de débogage : `python -m rlclipper.analysis <replay>` qui affiche la frise et les moments en texte.
- [ ] Tests instantanés (`syrupy`) de `moments.json` sur les 20 replays.
- [ ] `tools/calibrate_scoring.py` : compare le top 6 aux choix de `CHOIX.md`.

**Critère de passage** : sur 20 replays, les 3 moments choisis par Quentin sont dans le top 6 au moins 8 fois sur 10. Analyse + notation < 10 s pour un match de 5 min.

## Phase 3 · MVP de bout en bout (3 semaines)

Semaine 1 — capture
- [ ] `capture/statsapi_client.py` : `GameController` réel (websockets, reconnexion 1/2/4 s, confirmation par `UpdateState`, délai 3 s).
- [ ] Tests de contrat contre `tests/fakes/fake_statsapi.py` qui rejoue les traces du spike.
- [ ] `capture/obs_recorder.py` (obsws-python) et `capture/ffmpeg_recorder.py` (repli).
- [ ] `capture/sync.py` : régression linéaire horloge monotone ↔ horloge replay, `offset_s`, `drift_s`.
- [ ] `capture/runner.py` : machine à états (vérifications, chargement, préparation, boucle par plan, contrôle, reprise ×1, restauration en `finally`), surveillance du focus.
- [ ] `env/checks.py` : RL lancé, résolution, Stats API, OBS/ffmpeg, disque ; codes d'erreur.

Semaine 2 — montage
- [ ] `edit/planner.py` : `capture.json` + réglages → `timeline.json` (coupe fine à la frame, gabarit accroche/corps/final, durée ramenée dans [30, 60] s, textes en zone sûre).
- [ ] `edit/filters.py` + `render.py` : style « Clean » (fond flou), `-filter_complex_script`, loudnorm -14 LUFS, encodeur matériel avec repli libx264, progression via `-progress pipe:1`.
- [ ] Faux enregistreur (`testsrc2` + horloge incrustée) et test d'intégration analyse → capture simulée → vrai MP4 vérifié par ffprobe.
- [ ] `orchestrator` : file de jobs (1 à la fois), étapes relançables, annulation, reedit sans refilmer (F11).

Semaine 3 — interface
- [ ] `server` : endpoints REST et WebSocket `/ws` des specs ; tests httpx.
- [ ] `library` : index du dossier Demos + watchdog (nouveau replay visible < 5 s), import par glisser-déposer.
- [ ] `web/` : les 4 écrans de la [maquette](04-maquette.md) en HTML statique + HTMX, bandeau d'état, mention « non officiel ».
- [ ] `__main__` : démarre le serveur et ouvre le navigateur (< 3 s).

**Critère de passage** : 🎮 10 clips générés sans intervention, moins de 1 plan sur 20 à refilmer.

## Phase 4 · Finition (2 semaines)

- [ ] Style « Hype » : flash blanc, zoom d'impact, tremblement, rampe de ralenti.
- [ ] Cadrage qui suit la balle (option, calibré sur des captures réelles ; « fond flou » reste le défaut).
- [ ] Option Claude Code : `ai/claude_code.py` (`claude -p --output-format json --max-turns 1`, délai 60 s), validation du schéma, repli règles.
- [ ] Bouton « Copier le diagnostic », purge des rushes après 7 jours.
- [ ] Exécutable PyInstaller avec ffmpeg embarqué (`packaging/rlclipper.spec`, `tools/fetch_ffmpeg.py`).
- [ ] Vérifier les cibles de performance du tableau des specs.

## Phase 5 · V2

- [ ] F12 Multi-angles (joueur, ballcam, libre au ralenti).
- [ ] F13 Calage des coupes sur le tempo (librosa).
- [ ] F14 Reconnaissance de figures (flip reset, ceiling shot, musty, double touch).
- [ ] F15 Compilation de plusieurs replays.
- [ ] F16 Historique des clips.

## Questions ouvertes

Reprises des documents ; à compléter au fil de l'eau. Ne pas coder de réponse supposée.

- [x] Les commandes de replay de la Stats API fonctionnent-elles avec EAC actif ? → **oui** (spike du 12/12/2026)
- [x] Quelles valeurs accepte `ChangePOV.Perspective`, quel format pour `Focus`, et existe-t-il une caméra libre pilotable ? → `PlayerView`, `AutoCam`, `Fly`, `SoftAttach`, `HardAttach` ; `Focus` = `Shortcut` entier ; caméra libre non pilotable, pas de ballcam
- [ ] HUD : `SetHUDVisibility` masque score et chrono mais **pas la barre d'avancement du replay ni le nom du joueur suivi**. Les cacher autrement (réglage du jeu ?) ou recadrer au montage ?
- [x] `Game.Frame` pendant un replay correspond-il exactement aux frames lues par subtr-actor-py ? → **oui, identique** ; `TimeSeconds` = chrono, à ne pas utiliser pour sauter
- [ ] `get_stats_events` de subtr-actor-py expose-t-il les arrêts et les tirs ? (phase 2)
- [ ] Le jeu sauvegarde-t-il automatiquement les replays, ou faut-il le faire à la main après chaque partie ?
- [ ] Quelle police de titre (Anton ou Archivo Black) et quelle bibliothèque de musiques libres par défaut ?
- [ ] Nom définitif sans « RL » ni « Rocket League » si l'outil est un jour partagé.
- [ ] Port affiché dans la maquette (49123) vs WebSocket utilisé (49124) : l'UI affiche le port de `config.toml`.
- [ ] Structure réelle des dictionnaires renvoyés par `subtr_actor.get_replay_meta` et `get_stats_events` (les stubs ne donnent que `dict[str, Any]`) : à relever sur un vrai replay avant d'écrire `SubtrActorParser` (phase 2).
- [x] Détection : `MatchData` ne garde que la trajectoire de la balle. Or « aérien sans retour au sol » et la variable `attacker_z` (démo en l'air) demandent la hauteur des voitures. Proposition : ajouter `players.npz` (t, id, x, y, z à 30 Hz) au cache, à côté de `ball.npz`.
- [x] Détection « tir cadré » / « arrêt » : dimensions du but non données par les specs. Proposition : constantes de terrain connues de la communauté (but en y = ±5120 uu, demi-largeur 893 uu, hauteur 643 uu, gravité 650 uu/s², équipe 0 = bleu qui défend y < 0), à vérifier sur les replays de référence.
- [x] `ball_z` du bonus « but aérien » : hauteur de la balle à la dernière touche du buteur (proposé) ou au passage de la ligne ?
