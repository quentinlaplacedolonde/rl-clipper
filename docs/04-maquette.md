# Maquette RL Clipper (description des écrans)

12 décembre 2026 · Quentin

L'interface locale tient en quatre écrans, un par étape du parcours, servis par l'agent sur `http://localhost:8765`. Cette page décrit chaque écran en texte pour servir de référence à l'implémentation de `rlclipper/web/`. La maquette interactive d'origine est ici : [Maquette RL Clipper](https://claude.ai/artifact/98oCAFYb9gPZFtR86hLmtD). Les sources HTML des quatre écrans sont copiées dans [`maquette/`](maquette/) (format « Design Component » : elles ne s'ouvrent pas seules dans un navigateur, mais leurs styles en ligne donnent couleurs, tailles et disposition).

Les valeurs affichées (DFH Stadium, Quentin_RL, scores, durées) sont des **données d'exemple** de la maquette, pas des données réelles.

## Éléments communs à tous les écrans

- **En-tête** : logo texte « RL Clipper » et navigation en 4 étapes : `1 Bibliothèque`, `2 Moments`, `3 Capture`, `4 Aperçu`. L'étape courante est mise en avant.
- **Bandeau d'état** (en haut, permanent) : trois pastilles « Rocket League », « Stats API », « OBS » avec leur état (ex. « OBS non lancé »). Alimenté par `GET /api/status` puis les messages WS `env` toutes les 2 s.
- **Pied de page** : « Outil non officiel, non affilié à Psyonix ou Epic Games. Tout reste sur ce PC. » (mention obligatoire, cf. cahier des charges).
- Mise en page web fluide (largeur de référence 1280 px), utilisable à largeur réduite.

## Écran 1 · Bibliothèque et analyse

But : choisir un replay et voir son analyse. Sortie : bouton « Choisir les moments → ».

**Colonne gauche, « Replays »**

- Bouton « Importer un .replay » (glisser-déposer ou sélecteur, F2).
- Ligne d'info : « Dossier surveillé : Documents\My Games\Rocket League\TAGame\Demos » (F1).
- Champ « Rechercher ».
- Liste des replays, plus récents en premier. Chaque carte : arène et mode (« DFH Stadium · 2v2 classé »), score (« 4 – 3 »), date et durée (« Aujourd'hui 14:12 · 6:21 (prolong.) »), badge résultat (Victoire / Défaite / Égalité). Un replay non analysé affiche « non analysé » à la place de la durée.

**Zone principale, analyse du replay sélectionné**

- Bandeau « Analyse terminée en 6 s ».
- Titre du match : « DFH Stadium · Victoire 4 – 3 ».
- « Joueur suivi : Quentin_RL (équipe orange) » (F4).
- Quatre compteurs : buts (2), arrêts (3), démo (1), moments notés (11).
- **Frise du match** : axe de 0:00 à la fin (avec zone « prolong. »), un trait par moment, coloré par type (But, Arrêt, Démo, légende), **hauteur du trait = score du moment**.
- **Meilleurs moments** (top 3) : score dans une pastille, libellé, durée. Exemples : « 92 · But aérien à 0:52, balle à 640 uu, 118 km/h · 6 s », « 81 · Arrêt décisif en prolongation, balle à 0,6 s de la ligne · 4,5 s », « 74 · Arrêt aérien à 3:31 · 4,5 s ».

API utilisées : `GET /api/replays`, `POST /api/replays/import`, `POST /api/replays/{sha}/analyze`, `GET /api/replays/{sha}/moments`.

## Écran 2 · Moments et style

But : ajuster la sélection et le style. Sortie : bouton « Générer le clip ».

**Tableau « Moments du clip »** — « Sélection proposée : 5 moments. Glissez pour changer l'ordre. »

Colonnes : case à cocher, Score, Moment (libellé + détail), Caméra, Durée. Lignes d'exemple :

| Score | Moment | Détail | Caméra | Durée |
| --- | --- | --- | --- | --- |
| 92 | But aérien · accroche | 0:52 · balle à 640 uu · 118 km/h | Ballcam + ralenti | 6 s |
| 61 | Arrêt | 1:34 · tir à 104 km/h | Vue joueur | 4,5 s |
| 74 | Arrêt aérien | 3:31 · en l'air, score serré | Vue joueur | 4,5 s |
| 66 | But égalisateur | 4:21 · 3 – 3 | Ballcam | 6 s |
| 81 | Arrêt décisif · final | Prolongation +0:38 · balle à 0,6 s de la ligne | Caméra libre 0,5x | 4,5 s |
| 48 | Démo (non cochée) | 2:05 · sur un adversaire qui allait tirer | Vue joueur | 3 s |

Sous le tableau : « + 5 autres moments sous le seuil de 40 points » (dépliable).

**Panneau « Style du clip »**

- Durée cible : 30 s / 45 s / 60 s (choix segmenté).
- Montage : « Hype » (coupes rapides, zooms) ou « Clean » (sobre, fond flou).
- Musique (dossier `music/`) : liste déroulante, ex. « Neon Drive · 128 BPM · libre de droits ».
- Texte d'accroche : champ texte.
- « Suggestions Claude Code — ordre et textes, via ton abonnement » : interrupteur « Activer » (désactivé par défaut).

**Barre de bas de page** : résumé « 5 moments · ≈ 41 s au montage · capture ≈ 1 min » et bouton principal « Générer le clip » (`POST /api/jobs`).

## Écran 3 · Capture automatique

But : suivre la capture sans toucher au PC. Sortie : passage automatique au montage (« Montage automatique ensuite → »).

- **Bandeau d'alerte** : « Capture en cours : ne touchez ni au clavier ni à la souris. Rocket League est piloté par RL Clipper. » + bouton « Annuler (Échap) » (`POST /api/jobs/{id}/cancel`).
- **Plan courant** : « Plan 3 sur 5 · Arrêt aérien · 3:31 · Vue joueur · vitesse 1,0 · HUD masqué ».
- **Retour OBS en direct** (1920x1080, 60 i/s) avec badge « REC 00:03,2 » — alimenté par les messages WS `preview` (1 image/s).
- **Progression totale** : barre « 52 % · reste ≈ 30 s » (messages WS `stage`/`shot`).
- **Journal des commandes** (messages WS `log`), format `heure  commande  argument  état  détail` :
  - `14:20:11  LoadReplay  DFH_4-3.replay  ok  1,8 s`
  - `14:20:13  SetHUDVisibility  false  ok`
  - `14:20:31  SeekReplay  3:30.0  ok  recalé à 3:30.04`
  - `14:20:31  ChangePOV  Quentin_RL  ok`
  - `14:20:32  StartRecord  plan_03.mkv  en cours…`
- **Vérifications** (F7), chacune avec « OK » : Rocket League lancé, Stats API joignable, Résolution 1920x1080, OBS connecté (4455), Espace disque (38 Go libres).
- **Plans** : liste avec état (✓ fait, ● en cours, ○ à venir) et durée : « 1 · But aérien (ballcam 0,5x) 6,0 s », « 2 · Arrêt 4,5 s », « 3 · Arrêt aérien en cours », « 4 · But égalisateur 6,0 s », « 5 · Arrêt décisif (libre 0,5x) 4,5 s ».
- Note : « Un plan décalé de plus de 0,5 s est refilmé une fois automatiquement. »

> Écart à corriger : la maquette affiche « Stats API joignable (49123) », alors que les specs techniques font utiliser le **WebSocket sur 49124** (49123 est la socket TCP). L'UI doit afficher le port réellement utilisé (`statsapi.url` de `config.toml`).

## Écran 4 · Aperçu et export

But : vérifier le clip et l'exporter. Sorties : « Exporter le MP4 » ou « Modifier le montage » (sans refilmer).

- Bandeau « Montage terminé en 38 s ».
- **Lecteur 9:16** (`GET /api/jobs/{id}/clip`, avec Range) avec option « Zones sûres TikTok » (superposition des zones à éviter : haut 150 px, bas 400 px, colonne droite). Exemple de légende : « Plan 1 · but aérien en ballcam · recadré sur la balle », textes incrustés « 0,6 s de la défaite… », « 118 km/h », compteur « 0:02 / 0:41 ».
- **Timeline** : blocs de plans « Accroche · but | Arrêt | Arrêt aérien | But 3 – 3 | Final », et piste musique « ♪ Neon Drive · −14 LUFS · son du jeu −12 dB ».
- **Fiche Export** : Format « MP4 H.264, 1080x1920 », Cadence « 60 i/s », Durée « 41 s », Taille « ≈ 28 Mo ». Boutons « Exporter le MP4 » et « Ouvrir le dossier de sortie » (`POST /api/jobs/{id}/reveal`).
- **Ajuster sans refilmer** (F11) : « Musique, ordre, textes et style réutilisent les rushes déjà filmés. Nouveau rendu en moins d'une minute. » + bouton « Modifier le montage » (`POST /api/jobs/{id}/reedit`).
- Rappel : « Publication : le fichier se poste à la main sur TikTok. Vérifie que la musique est libre de droits. »

## Fichiers de la maquette

| Fichier | Écran |
| --- | --- |
| [`maquette/1-bibliotheque.dc.html`](maquette/1-bibliotheque.dc.html) | 1 · Bibliothèque et analyse |
| [`maquette/2-moments.dc.html`](maquette/2-moments.dc.html) | 2 · Moments et style |
| [`maquette/3-capture.dc.html`](maquette/3-capture.dc.html) | 3 · Capture automatique |
| [`maquette/4-apercu.dc.html`](maquette/4-apercu.dc.html) | 4 · Aperçu et export |
| [`maquette/canvas.json`](maquette/canvas.json) | Index de la maquette (titres et tailles des écrans) |

## Palette et typographie relevées dans la maquette

Thème sombre. Valeurs extraites des styles des fichiers HTML (les plus fréquentes) ; à reprendre dans `rlclipper/web/styles.css` sous forme de variables CSS.

| Rôle (déduit) | Couleur |
| --- | --- |
| Fond de page | `#0F1218` |
| Fond de panneau | `#171B23`, `#1E232D` |
| Bordures | `#262C38`, `#343C4A` |
| Texte principal | `#E8ECF2` |
| Texte secondaire | `#A9B3C2`, `#8C97A8` |
| Accent (boutons, sélection) | `#FF8A3D` (survol `#FF9A52`) |
| Succès / OK | `#3FCF8E` |
| Info (ex. arrêts sur la frise) | `#4DA3FF` |
| Avertissement | `#F2B33D` |

Polices : titres en **Space Grotesk**, texte courant en **Inter**, journal des commandes en police monospace (`ui-monospace, Consolas`). Pour rester 100 % local, embarquer les polices dans `web/` plutôt que de les charger depuis Google Fonts.
