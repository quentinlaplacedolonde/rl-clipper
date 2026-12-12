# Cahier des charges RL Clipper

12 décembre 2026 · Quentin

RL Clipper est un outil perso et gratuit, sur PC Windows, qui transforme un fichier .replay en clip vertical de 30 à 60 s prêt pour TikTok, sans filmer à la main. Un agent Python local analyse le replay, fait rejouer les meilleurs moments par le jeu via la Stats API officielle, les enregistre, puis monte le clip.

## Objectif et périmètre

L'outil sert un seul joueur, sur son propre PC, sans compte ni serveur distant. Il reste gratuit et non commercial pour rester dans la [politique de contenu de fans d'Epic](https://legal.epicgames.com/epicgames/fan-art-policy), et affiche qu'il n'est pas un produit officiel.

**Dans le périmètre**

- PC Windows avec Rocket League installé (Steam ou Epic).
- Entrée : fichiers .replay choisis par le joueur dans `Documents\My Games\Rocket League\TAGame\Demos`.
- Analyse locale du replay et notation des moments (buts, arrêts, démos, aériens).
- Rejeu automatique dans le jeu via la [Stats API officielle](https://www.rocketleague.com/en/developer/stats-api) et enregistrement avec OBS ou ffmpeg, sans intervention manuelle.
- Montage automatique d'un clip 9:16 de 30 à 60 s avec musique et effets.
- Interface web locale servie par l'agent (navigateur sur `localhost`).

**Hors périmètre**

- Consoles et Mac.
- Connexion à un compte Epic ou Steam, API non officielles (PsyNet, rlapi), mods ou BakkesMod.
- Hébergement cloud, monétisation, multi-utilisateurs.
- Publication automatique sur TikTok (export du fichier seulement en V1).
- Appels payants à l'API Claude par défaut.

## Parcours utilisateur

Le joueur ne touche ni au jeu ni à OBS entre l'étape 3 et l'étape 6 : l'agent fait tout et affiche sa progression.

1. Après une partie, le joueur sauvegarde le replay en jeu (écran Match History ou fin de match).
2. Il ouvre RL Clipper dans son navigateur (`http://localhost:8765`) ; la bibliothèque liste les replays du dossier Demos, les plus récents en premier.
3. Il choisit un replay. L'agent l'analyse en moins de 10 s et affiche la frise du match avec les moments notés.
4. Il garde la sélection proposée (3 à 6 moments) ou coche et décoche, puis choisit un style et une musique.
5. Il clique « Générer ». L'agent vérifie que Rocket League et OBS sont prêts, charge le replay, filme chaque plan (caméra, ralenti, HUD masqué).
6. L'agent monte le clip 9:16 et l'affiche dans un lecteur vertical.
7. Le joueur ajuste au besoin (ordre, texte, musique) et relance le montage seul, sans refilmer.
8. Il exporte le MP4 (1080x1920) et le poste lui-même sur TikTok.

## Architecture

> Schéma reconstitué en Mermaid à partir du texte (le diagramme d'origine est dans le document en ligne).

```mermaid
flowchart LR
  subgraph Agent["Agent Python local (127.0.0.1)"]
    SRV["Serveur local + UI web"] --> ORCH["Orchestrateur"]
    ORCH --> AN["Analyse"] --> SC["Notation"] --> CAP["Capture"] --> ED["Montage"]
  end
  CAP <-- "Stats API (websocket local)" --> RL["Rocket League"]
  CAP <-- "obs-websocket" --> OBS["OBS / ffmpeg"]
  ED --> FF["ffmpeg"]
  SC -. "optionnel" .-> CC["Claude Code (claude -p)"]
```

Le replay suit une chaîne linéaire de quatre modules ; seule la Capture parle au jeu et à OBS, et c'est elle que le spike EAC doit valider en premier. Le serveur local orchestre les étapes et sert l'interface ; rien ne sort du PC, sauf l'appel optionnel à Claude Code.

## Exigences fonctionnelles

MVP = indispensable pour la première version utilisable ; V2 = après validation du MVP.

| ID | Exigence | Critère d'acceptation | Priorité |
| --- | --- | --- | --- |
| F1 | Lister les replays du dossier Demos | Date, arène, score, durée affichés ; nouveau fichier visible en moins de 5 s (surveillance du dossier) | MVP |
| F2 | Importer un .replay depuis un autre dossier | Glisser-déposer ou sélecteur de fichier ; copie dans l'espace de travail | MVP |
| F3 | Analyser le replay localement | Buts, tirs, arrêts, démos, touches et positions extraits en moins de 10 s pour un match de 5 min | MVP |
| F4 | Identifier le joueur suivi | Pseudo choisi une fois dans les réglages, détecté ensuite automatiquement | MVP |
| F5 | Noter chaque moment | Score de 0 à 100 et étiquette (but aérien, arrêt décisif…) selon le barème | MVP |
| F6 | Proposer une sélection | 3 à 6 moments, durée totale estimée entre 30 et 60 s, modifiable à la main | MVP |
| F7 | Contrôler l'environnement avant capture | RL lancé, Stats API joignable, OBS connecté ou ffmpeg présent, espace disque suffisant | MVP |
| F8 | Rejouer et filmer chaque plan sans intervention | Chargement du replay, saut au moment, caméra, vitesse, HUD masqué, découpe précise à ± 0,2 s | MVP |
| F9 | Monter le clip 9:16 | MP4 1080x1920, 30 ou 60 i/s, 30 à 60 s, musique et texte d'accroche | MVP |
| F10 | Prévisualiser et exporter | Lecteur vertical dans l'interface, bouton d'export, ouverture du dossier de sortie | MVP |
| F11 | Remonter sans refilmer | Changer musique, ordre ou textes réutilise les rushes déjà filmés | MVP |
| F12 | Plusieurs angles pour un même moment | Caméra joueur, ballcam, caméra libre en ralenti, enchaînées | V2 |
| F13 | Caler les coupes sur le tempo | Détection BPM de la musique, coupes et zooms sur les temps forts | V2 |
| F14 | Reconnaître des figures | Flip reset, ceiling shot, musty, double touch détectés depuis les données | V2 |
| F15 | Compiler plusieurs replays | Un clip « meilleurs moments de la session » à partir de N replays | V2 |
| F16 | Historique | Liste des clips générés avec leurs réglages, relance en un clic | V2 |

## Notation des moments

La notation est un calcul à règles, sans IA : score = base de l'action + bonus, plafonné à 100. Les poids vivent dans un fichier `scoring.yaml` que le joueur peut modifier.

| Action | Base | Bonus possibles | Fenêtre filmée |
| --- | --- | --- | --- |
| But du joueur suivi | 50 | +15 aérien (balle > 300 uu), +10 tir > 100 km/h, +10 dans les 10 dernières secondes ou en prolongation, +10 égalisation ou but de la victoire | 4 s avant à 2 s après |
| Arrêt | 35 | +15 balle à moins de 1 s de la ligne, +10 en l'air, +10 score serré | 3 s avant à 1,5 s après |
| Passe décisive | 30 | +10 passe aérienne | 4 s avant le but à 2 s après |
| Démo | 25 | +15 démo sur un adversaire qui allait tirer, +10 en l'air | 2 s avant à 1 s après |
| Aérien sans but | 20 | +10 par touche aérienne enchaînée, +10 hauteur > 1 200 uu | Première touche -2 s à dernière +1 s |
| Tir cadré arrêté | 15 | +10 tir > 110 km/h | 3 s avant à 1 s après |

Règles de sélection :

- Les fenêtres qui se chevauchent sont fusionnées, avec le score le plus haut.
- On garde les moments par score décroissant tant que la durée totale reste sous 55 s, au moins 3 moments.
- Le meilleur moment ouvre le clip (accroche des 2 premières secondes) ; les autres suivent l'ordre du match, le dernier but fermant le clip si possible.
- Les uu (unités Unreal) et vitesses viennent des données du replay ; les seuils seront calibrés sur 20 replays réels pendant le MVP.

## Pilotage du jeu et capture

L'agent parle au jeu par le websocket local de la Stats API (ports 49123/49124) et à OBS par obs-websocket v5 (port 4455). Les noms de commandes ci-dessous viennent de la [documentation Stats API](https://www.rocketleague.com/en/developer/stats-api) ; leur format exact et leur comportement avec EAC sont à confirmer par le spike.

Séquence pour un clip :

1. Vérifier que Rocket League tourne, en 1920x1080, et que la Stats API répond ; sinon afficher l'action à faire.
2. Copier le replay dans le dossier Demos si besoin, puis `LoadReplay`.
3. Attendre l'événement de replay chargé, puis `SetHUDVisibility` (masqué).
4. Pour chaque plan : `SeekReplay` au début de la fenêtre moins 1 s de marge, `ChangePOV` (joueur suivi, ballcam ou caméra libre), `SetGameSpeed` (1,0 ou 0,5 pour un ralenti).
5. Démarrer l'enregistrement OBS (`StartRecord`), laisser jouer la fenêtre, arrêter (`StopRecord`) ; l'horodatage réel de chaque commande est journalisé.
6. Recaler chaque rush avec l'horloge du replay lue par l'API (découpe fine à ± 0,2 s lors du montage).
7. Après le dernier plan : remettre la vitesse à 1, réafficher le HUD, quitter le replay.

Règles de capture :

- Capture du jeu seul (source « capture de jeu » d'OBS) en 1920x1080, 60 i/s, encodeur matériel (NVENC, AMF ou QuickSync), qualité CQP 18.
- Mode de repli sans OBS : ffmpeg `gdigrab` ou `ddagrab` sur la fenêtre du jeu.
- Un plan raté (événement manquant, décalage > 0,5 s) est refilmé une fois, puis signalé à l'utilisateur.
- Le joueur ne doit pas toucher clavier ni souris pendant la capture ; un compte à rebours de 5 s et un bouton « Annuler » le rappellent.

## Montage 9:16

Le montage est décrit par une « timeline » JSON (plans, découpes, textes, musique) puis rendu par ffmpeg. Changer un réglage regénère la timeline et le rendu, sans refilmer.

Gabarit du clip par défaut :

| Partie | Durée | Contenu |
| --- | --- | --- |
| Accroche | 2 à 3 s | Meilleur moment, ralenti au moment du contact, texte court (« 0,4 s restantes … ») |
| Corps | 20 à 45 s | Autres moments dans l'ordre du match, coupes franches ou flash blanc de 3 images |
| Final | 3 à 5 s | Dernier but en ralenti, score final, explosion du but en vitesse normale |

Traitement de l'image :

- Recadrage 1080x1920 qui suit la balle (position à l'écran calculée depuis les données, lissage sur 0,5 s), ou mode « fond flou » : image 16:9 au centre sur un fond agrandi et flouté.
- Effets : zoom de 110 à 120 % sur l'impact, léger tremblement sur les buts, rampe de vitesse vers 0,5x avant la touche.
- Textes : police grasse lisible sur mobile, dans la zone sûre TikTok (ni le haut 150 px ni le bas 400 px, ni la colonne droite des boutons).

Son :

- Musique choisie dans un dossier local `music/` de titres libres de droits ; le joueur reste responsable des licences.
- Son du jeu baissé à -12 dB sous la musique, remonté sur les explosions de but.
- Normalisation à -14 LUFS.

Styles prévus : « Hype » (coupes rapides, zooms), « Clean » (peu d'effets, fond flou), « Montage » (V2, calé sur le tempo).

## IA sans API payante

Par défaut l'outil fonctionne sans aucune IA : notation, sélection et montage sont des règles. L'IA est une option qui améliore la sélection et les textes, sans jamais bloquer le pipeline.

| Mode | Ce qu'il fait | Coût | Défaut |
| --- | --- | --- | --- |
| Règles | Barème `scoring.yaml`, gabarits de textes (« DERNIÈRE SECONDE », « 112 km/h ») | Gratuit | Oui |
| Claude Code local | L'agent appelle `claude -p` en mode non interactif avec la liste des moments notés (JSON) ; Claude renvoie l'ordre, le rythme et les textes d'accroche au format JSON | Inclus dans l'abonnement Claude, compte dans ses limites d'usage | Non, à activer |
| API Claude | Même rôle via clé API | Facturé à l'usage | Désactivé, non prévu |

Contrat du mode Claude Code :

- Entrée : moments (type, score, horodatage, contexte du score), durée cible, style ; jamais les fichiers vidéo.
- Sortie : JSON validé par un schéma ; si invalide ou si Claude Code est absent, retour silencieux au mode Règles.
- Délai maximum 60 s, un seul appel par clip.

Claude Code peut aussi servir d'outil de développement de l'agent lui-même, ce qui est hors du périmètre fonctionnel.

## Stack technique et exigences non fonctionnelles

Tout est en Python 3.12, livré en un seul exécutable Windows (PyInstaller) avec ffmpeg embarqué.

| Brique | Choix | Remarque |
| --- | --- | --- |
| Analyse du replay | [subtr-actor-py](https://pypi.org/project/subtr-actor-py/) 3.1 (bindings Python de subtr-actor, basé sur boxcars) | Maintenu (version du 10 déc. 2026) ; carball est abandonné depuis 2020. Repli : binaire rrrocket qui sort du JSON |
| Stats API | `websockets` + asyncio | Client unique, reconnexion automatique |
| OBS | [obsws-python](https://pypi.org/project/obsws-python/) 1.8 (obs-websocket v5) | OBS 30+ requis, profil « RL Clipper » créé par l'agent |
| Montage | ffmpeg 7 (filtres crop, zoompan, xfade, loudnorm) piloté depuis Python | Analyse du tempo avec librosa en V2 |
| Serveur et UI | FastAPI + page web statique (HTMX ou Svelte), WebSocket pour la progression | Écoute uniquement sur 127.0.0.1 |
| Stockage | SQLite + dossier de travail `%LOCALAPPDATA%\RLClipper` | Rushes purgés après 7 jours (réglable) |
| Surveillance du dossier Demos | watchdog |  |

Exigences non fonctionnelles :

- Performance : analyse < 10 s ; capture ≈ 1,3x la durée des plans ; rendu d'un clip de 45 s < 60 s avec encodage matériel.
- Configuration minimale : Windows 10/11 64 bits, GPU capable de faire tourner RL en 1080p 60 i/s et d'encoder en matériel, 5 Go libres.
- Fiabilité : chaque étape (analyse, capture, montage) peut être relancée seule ; aucune perte de rush si le montage plante.
- Sécurité : aucun envoi réseau hors Claude Code optionnel ; aucun identifiant de jeu demandé ; aucune modification des fichiers du jeu.
- Journalisation : un fichier de log par clip, avec la trace des commandes Stats API et OBS, pour diagnostiquer un plan raté.
- Mentions : « Outil non officiel, non affilié à Psyonix ou Epic Games » dans l'interface ; nom et logo sans marque Rocket League (nom « RL Clipper » provisoire).

## Maquette

L'interface tient en quatre écrans, un par étape du parcours ; la [maquette RL Clipper](https://claude.ai/artifact/98oCAFYb9gPZFtR86hLmtD) les montre et se parcourt en cliquant (mode Prototype).

| Écran | Contenu principal | Action de sortie |
| --- | --- | --- |
| 1 · Bibliothèque et analyse | Liste des replays du dossier Demos, résumé du match, frise des moments colorés par type, top 3 | Choisir les moments |
| 2 · Moments et style | Moments cochés avec score, caméra et durée ; durée cible, style Hype ou Clean, musique, texte d'accroche, option Claude Code | Générer le clip |
| 3 · Capture automatique | Bandeau « ne touchez à rien », retour OBS en direct, progression, journal des commandes Stats API, vérifications, liste des plans | Montage lancé seul |
| 4 · Aperçu et export | Lecteur 9:16 avec zones sûres TikTok, timeline des plans et de la musique, fiche d'export | Exporter le MP4 ou modifier sans refilmer |

Le bandeau d'état en haut de chaque écran indique en permanence si Rocket League, la Stats API et OBS sont prêts.

## Risques

Le risque n° 1 décide de tout le projet : si les commandes de replay de la Stats API ne marchent pas avec EAC actif, la capture automatique change de forme. Psyonix indique que les outils de montage de replays fonctionnent [quand EAC est désactivé](https://www.rocketleague.com/news/easy-anti-cheat-comes-to-rocket-league-on-pc-today), sans préciser le cas de la Stats API.

| Risque | Impact | Probabilité | Parade |
| --- | --- | --- | --- |
| Commandes LoadReplay, SeekReplay, ChangePOV refusées avec EAC actif | Capture automatique impossible en l'état | Inconnue, à mesurer en semaine 1 | Spike dès le départ ; si refus, tester le lancement sans EAC (hors ligne) dédié au rendu ; dernier repli : mode « replay + vidéo de la partie » (découpe d'un enregistrement existant) |
| Commandes de replay absentes ou incomplètes dans l'API (pas de caméra libre, pas de vitesse) | Moins d'angles et pas de ralenti | Moyenne | Ralenti fait au montage (interpolation ffmpeg) ; caméra joueur et ballcam seulement |
| Mise à jour du jeu qui casse l'analyse du replay | Analyse en erreur jusqu'à mise à jour de subtr-actor | Moyenne, après chaque saison | Épingler la version, message clair, repli rrrocket |
| Dérive de synchronisation entre commande et image | Plans décalés, but coupé | Moyenne | Marge de 1 s, recalage sur l'horloge du replay, refilmage automatique |
| Le joueur touche le PC pendant la capture | Plan gâché | Faible | Compte à rebours, détection de perte de focus, reprise du plan |
| Musique non libre bloquée par TikTok | Clip muet ou retiré | Moyenne | Dossier de titres libres, rappel à l'export |
| Nom ou visuel trop proche de la marque | Demande de retrait | Faible en usage perso | Nom neutre avant toute diffusion publique de l'outil |

## Plan de livraison

Chaque phase se termine par un critère de passage ; on ne commence pas la suivante tant qu'il n'est pas atteint. Durées estimées pour un développeur seul sur son temps libre.

1. **Spike EAC et Stats API (1 semaine).** Un script Python de 200 lignes : connexion au websocket, LoadReplay, SeekReplay, ChangePOV, SetGameSpeed, SetHUDVisibility, enregistrement OBS d'un but.
   - Passage : un but filmé automatiquement avec EAC actif, ou un mode sans EAC documenté et acceptable. Sinon, bascule sur le mode « replay + vidéo ».
2. **Analyse et notation (1 semaine).** subtr-actor-py, barème, frise du match en ligne de commande.
   - Passage : sur 20 replays, les 3 moments que le joueur aurait choisis sont dans le top 6 au moins 8 fois sur 10.
3. **MVP de bout en bout (3 semaines).** Capture automatique de N plans, montage 9:16 style « Clean », interface locale (bibliothèque, sélection, progression, export).
   - Passage : 10 clips générés sans intervention, moins de 1 plan sur 20 à refilmer.
4. **Finition (2 semaines).** Style « Hype », recadrage qui suit la balle, option Claude Code, exécutable PyInstaller.
5. **V2.** Multi-angles, calage sur le tempo, figures, compilation de session, historique.

## Questions ouvertes

- Les commandes de replay de la Stats API fonctionnent-elles avec EAC actif ? (réponse attendue du spike)
- La Stats API expose-t-elle une caméra libre pilotable (position, angle), ou seulement les vues de joueurs ?
- Le jeu permet-il de sauvegarder automatiquement chaque replay, ou faut-il le faire à la main après chaque partie ?
- Quelle bibliothèque de musiques libres utiliser par défaut ?
- Quel nom définitif, sans « RL » ni « Rocket League », si l'outil est un jour partagé ?

## Sources

- [Rocket League Stats API](https://www.rocketleague.com/en/developer/stats-api)
- [Easy Anti-Cheat sur PC, 28 avril 2026](https://www.rocketleague.com/news/easy-anti-cheat-comes-to-rocket-league-on-pc-today)
- [Politique de contenu de fans Epic](https://legal.epicgames.com/epicgames/fan-art-policy)
- [subtr-actor-py sur PyPI](https://pypi.org/project/subtr-actor-py/), [obsws-python sur PyPI](https://pypi.org/project/obsws-python/)
- [Rapport de faisabilité RL Clipper](https://claude.ai/artifact/94Ho33rFNA6dkFbTKDwcsH)
