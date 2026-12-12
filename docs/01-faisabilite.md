# Faisabilité RL Clipper

12 décembre 2026 · Quentin

## Verdict

Le projet est faisable, mais pas sous forme d'outil 100 % web. Il n'existe aucune API publique Psyonix/Epic pour lire l'historique d'un joueur depuis un site, et un replay Rocket League ne contient pas de vidéo : il faut le rejouer dans le jeu pour obtenir des images.

La voie réaliste est donc hybride : un petit agent Windows installé sur le PC du joueur, qui utilise la **Stats API officielle** (arrivée en avril 2026) pour détecter les actions et piloter la lecture des replays, plus une application web et un backend qui analysent, choisissent les moments et montent le clip.

- **Connexion au compte** : possible pour l'identité (Epic), pas pour récupérer les données de jeu.
- **Historique** : à reconstituer via l'agent local, pas via une API.
- **Clip IA 30 s à 1 min** : faisable, avec un rendu de qualité « caméra du jeu » si l'agent filme les replays.
- **Joueurs console** : seulement via l'envoi de leurs propres enregistrements vidéo.
- **Monétisation** : zone grise juridique tant qu'il n'y a pas d'accord avec Psyonix.

## API officielles : aucune API web, une API locale utile

Psyonix ne publie aucune API web pour l'historique, les stats ou les replays d'un joueur. Une [demande d'accès développeur](https://forums.unrealengine.com/t/request-for-access-to-rocket-league-api-for-developer-use/2591761) postée en juillet 2025 sur les forums Epic n'a toujours aucune réponse officielle fin 2026.

| Source | Ce qu'elle donne | Utilisable par un site web ? |
| --- | --- | --- |
| [Stats API](https://www.rocketleague.com/en/developer/stats-api) (officielle, avril 2026) | Websocket local (ports 49123/49124) : buts, touches, arrêts, démos, stats en direct jusqu'à 120 fois/s. Commandes LoadReplay, SeekReplay, SetGameSpeed, ChangePOV, SetHUDVisibility | Non, seulement par un programme sur le PC du joueur |
| [Match History](https://www.rocketleague.com/news/introducing-rocket-league-match-history-and-player-profiles) en jeu (v2.45, oct. 2024) | 20 derniers matchs sur 30 jours, sauvegarde du replay depuis cet écran | Non, interface du jeu uniquement |
| Profil joueur sur rocketleague.com | Carrière, saison, 10 derniers matchs | Non, pas d'API |
| Connexion Epic (Epic Online Services) ou Steam OpenID | Identité du joueur (id, pseudo) | Oui, mais sans données de jeu |
| API non officielles : [rlapi](https://pkg.go.dev/github.com/dank/rlapi) (Go), [psynet](https://docs.rs/crate/psynet/0.1.9/source/README.md) (Rust) | Historique de matchs avec URL du replay, profils, MMR, via le backend PsyNet rétro-ingéniéré | Techniquement oui, mais voir les risques |

Les API non officielles exigent le jeton d'accès du joueur, une signature HMAC et un secret qui change à chaque mise à jour du jeu. Elles reposent sur de la rétro-ingénierie, interdite par les CGU : à écarter pour un produit public.

La Stats API est la seule brique officielle intéressante. Elle permet à un agent local de savoir exactement quand un but ou un arrêt a lieu, puis de rejouer un replay en choisissant le moment, la vitesse et la caméra.

## Replays : des données riches, mais pas d'images

Un fichier .replay contient les positions de la balle et des voitures, les touches, les buts et les arrêts, image par image. Il ne contient aucune vidéo : un lecteur multimédia ne peut pas l'ouvrir.

- **Fichiers locaux** : sur PC, dans `Documents\My Games\Rocket League\TAGame\Demos` ([guide DOR](https://clip.dor.gg/en/blog/rocket-league-replay-to-video)). Le joueur doit sauvegarder le replay, par exemple depuis l'écran Match History. La sauvegarde automatique passait souvent par BakkesMod, qui ne fonctionne plus en ligne depuis le 28 avril 2026.
- **Analyse** : les parseurs open source [boxcars / rrrocket](https://www.github.com/nickbabcock/rrrocket) (Rust) et [subtr-actor](https://github.com/blastorg/subtr-actor) extraient tout le contenu en JSON. C'est la base idéale pour noter chaque action (vitesse de tir, hauteur d'aérien, enchaînements) et choisir les meilleurs moments.
- **[ballchasing.com](https://ballchasing.com/doc/api)** : API d'envoi, de recherche, de stats et de téléchargement de replays, avec quotas selon le palier Patreon et une limite quotidienne de téléchargements. Utile pour les joueurs qui y envoient déjà leurs replays, mais pas une source de vidéo. Un usage commercial demande un accord avec son auteur.
- **Trackers (RLTracker et autres)** : rang et stats agrégées seulement, pas de replays, et le scraping n'est pas autorisé.

L'historique de l'outil se construit donc à partir de ce que l'agent voit passer : les événements Stats API de chaque partie, et les replays sauvegardés.

## Produire la vidéo : faire filmer les replays par le jeu

Aucun outil ne transforme aujourd'hui un replay en vidéo automatiquement ([DOR le confirme](https://clip.dor.gg/en/blog/rocket-league-replay-to-video)). C'est justement l'ouverture du projet. Quatre façons d'obtenir les images :

| Option | Fonctionnement | Avantages | Limites | Verdict |
| --- | --- | --- | --- | --- |
| A. Rendu piloté dans le jeu | L'agent charge le replay (LoadReplay), saute au moment (SeekReplay), choisit la caméra (ChangePOV), cache le HUD, ralentit (SetGameSpeed) et filme avec OBS ou ffmpeg | Images officielles du jeu, plusieurs angles, ralentis, vue sans HUD | PC Windows avec RL requis, rendu en temps réel, jeu occupé pendant le rendu | Recommandé, cœur du produit |
| B. Enregistrement continu + événements | Comme Medal ou Outplayed : tampon vidéo pendant la partie, découpe autour des buts signalés par la Stats API | Simple, rapide à livrer | Vue du joueur seulement, HUD visible, pas de ralenti caméra libre | Bon MVP ou complément |
| C. Rendu 3D maison depuis les données | Reconstituer la scène en three.js (comme [rocket-viewer](https://github.com/Longi94/rocket-viewer)), Unreal ou Blender, sur serveur | 100 % cloud, aucune installation | Pas le droit de réutiliser voitures et arènes du jeu, rendu stylisé, effort important | Piste long terme, style assumé |
| D. Envoi d'une vidéo par le joueur | Le joueur envoie son enregistrement, l'IA (vision, audio, OCR du HUD) trouve les actions | Marche sur console et mobile | Qualité dépendante de l'enregistrement, détection moins fiable | Pour couvrir les consoles |

Point à vérifier en premier : Psyonix indique que les replays peuvent être utilisés avec des outils de montage [quand EAC est désactivé](https://www.rocketleague.com/news/easy-anti-cheat-comes-to-rocket-league-on-pc-today). Il faut confirmer que les commandes de replay de la Stats API marchent dans ce mode, et ce que cela impose au joueur (relancer le jeu sans EAC pour le rendu, par exemple).

## Risques juridiques : la voie officielle est sûre, la monétisation ne l'est pas

Ce qui suit est une lecture des textes publics, pas un avis juridique.

- **Identifiants** : les [CGU Epic](https://legal.epicgames.com/psyonix/tou) interdisent de partager ses identifiants. L'outil ne doit jamais demander un mot de passe Epic ou Steam ; utiliser la connexion OAuth officielle.
- **Rétro-ingénierie et automatisation** : interdites par les CGU (sections 3 et 4). Cela exclut PsyNet non officiel et les mods qui modifient le jeu.
- **Mods et EAC** : depuis le 28 avril 2026, EAC est obligatoire en ligne sur PC et [BakkesMod est arrêté](https://www.pcgamer.com/games/easy-anti-cheat-arrives-in-rocket-league-and-marks-the-end-of-the-games-most-popular-mod-the-right-time-to-bring-things-to-a-close/). Les mods restent possibles hors ligne, en LAN et pour les replays, EAC désactivé. La Stats API, elle, est officielle.
- **Usage commercial des images** : la [politique de contenu de fans d'Epic](https://legal.epicgames.com/epicgames/fan-art-policy) exige un contenu non commercial et des applis de fans gratuites. Seule la monétisation publicitaire de vidéos par des particuliers est permise. Un abonnement payant basé sur des images de RL est donc en zone grise, même si Medal, Eklipse ou Overwolf le pratiquent pour de nombreux jeux. Contacter Psyonix avant de facturer.
- **Marque** : ne pas utiliser « Rocket League » ni le logo dans le nom ou l'identité visuelle, et afficher clairement que l'outil n'est pas officiel. « RL Clipper » est à vérifier pour cette raison.
- **Musique** : utiliser une bibliothèque sous licence (libre de droits ou payante), sinon les clips risquent d'être bloqués ou rendus muets sur TikTok.
- **Données personnelles (RGPD)** : jetons de connexion, vidéos et pseudos de joueurs adverses à gérer proprement (conservation, suppression).

## Outils existants : personne ne fait du replay au clip monté

Les outils actuels découpent une vidéo déjà enregistrée (stream ou capture) ; aucun ne filme le replay sous plusieurs angles ni ne note les actions à partir des données du replay.

| Outil | Ce qu'il fait pour RL | Source des images | Manque |
| --- | --- | --- | --- |
| [Medal](https://medal.tv/developer/rocket-league) | Clips auto des buts, arrêts, démos, passes ; export vertical ; éditeur avec musique et effets | Capture d'écran en direct, ou touche F8 pendant un replay | Pas de compilation automatique d'une partie, pas de caméra choisie |
| [Outplayed](https://overwolf.com/oneapp/Overwolf-Outplayed) (Overwolf), SteelSeries Moments | Capture auto sur événements (buts) | Capture en direct | Bugs signalés (buts contre son camp), pas de montage IA |
| [Eklipse](https://eklipse.gg/use-case/rocket-league-highlights/) | Détection d'aériens, musty flicks, flip resets ; recadrage 9:16, sous-titres, mèmes ; 24,99 $/mois | VOD de stream Twitch, YouTube, Kick | Réservé aux streamers |
| [Clypse](https://clypse.ai/tools/rocket-league-clipper) | Note les moments (réactions, audio, cadrage), clips 9:16 sous-titrés | Lien de stream ou fichier OBS | Ne reconnaît pas les figures par leur nom |
| [DOR](https://clip.dor.gg/en/blog/rocket-league-replay-to-video) | Enregistreur Windows gratuit des sessions RL | Capture en direct | Pas d'IA de montage |
| [rl-clipper](https://github.com/Youssof-Kandil/rl-clipper) (open source) | Détection buts et arrêts via replays rrrocket synchronisés avec la vidéo, 16:9 et 9:16, sous-titres Whisper | Enregistrement OBS + replays | Projet perso (0 étoile), même nom que ton projet |
| [ballchasing.com](https://ballchasing.com/doc/api), [rocket-viewer](https://github.com/Longi94/rocket-viewer) | Stats et visualisation 3D web des replays | Données du replay | Pas de vidéo exportée |
| NVIDIA Highlights via [bakelite](https://github.com/sruon/bakelite) | Clips auto GeForce | Plugin BakkesMod | Mort depuis EAC |

L'espace libre : un clip qui part du replay (caméras et ralentis choisis), note les actions avec les données exactes du jeu, monte sur le rythme de la musique, et vise les joueurs qui ne streament pas.

## Architecture recommandée : agent local + backend de montage

> Schéma reconstitué en Mermaid à partir du texte (le diagramme d'origine est dans le document en ligne).

```mermaid
flowchart LR
  A["Agent local Windows<br/>Stats API, rejeu, capture OBS/ffmpeg"] -- "replays + événements" --> B["Backend d'analyse et de montage<br/>notation, choix des moments, montage"]
  B -- "liste de plans (moment, caméra, vitesse)" --> A
  A -- "rushes filmés" --> B
  B -- "clip final" --> C["App web<br/>récupération du clip"]
```

> Note : cette architecture (backend distant + app web) a ensuite été simplifiée dans le cahier des charges : tout tourne dans un seul agent local.

L'agent envoie replays et événements au backend, qui choisit les moments et lui renvoie une liste de plans à filmer (moment, caméra, vitesse). L'agent fait jouer ces plans par le jeu, les filme, et le backend monte le clip final que l'utilisateur récupère dans l'app web.

**Choix techniques suggérés**

- Agent : Tauri ou Electron (Windows), client websocket Stats API, pilotage d'OBS via obs-websocket ou capture ffmpeg directe.
- Analyse : rrrocket ou subtr-actor pour extraire les données, puis un score par action (but, aérien, arrêt décisif, démo, vitesse de tir). Un LLM peut ensuite choisir l'ordre, le rythme et les sous-titres.
- Montage : ffmpeg ou Remotion, modèles 9:16, détection du tempo de la musique pour caler les coupes, transitions et zooms.
- Web : connexion Epic pour l'identité, liaison avec l'agent par un code d'appairage, publication via l'API de publication de TikTok.

**Parcours MVP**

1. Preuve de concept locale : un script qui écoute la Stats API pendant une partie, puis charge un replay, va à un but, change de caméra et le filme. Valide le point le plus risqué (commandes de replay et EAC).
2. MVP : agent + backend + un modèle de clip unique (sélection des 3 à 6 meilleures actions, une musique libre, sous-titres), historique alimenté par l'agent.
3. V2 : reconnaissance des figures (flip reset, musty, ceiling shot) à partir des données, plusieurs styles de montage, synchronisation au rythme, publication directe.
4. Ouverture console : envoi de vidéos enregistrées, analysées par vision IA (option D).

## Variante simplifiée : projet perso, replays envoyés à la main

Sans monétisation, l'outil entre dans le cadre de la politique de contenu de fans d'Epic : il doit rester gratuit et afficher qu'il n'est pas officiel. Envoyer soi-même ses fichiers .replay supprime la connexion au compte, l'historique automatique et l'agent pour la partie données. Le backend analyse le replay et trouve les meilleurs moments sans aucune API.

Le replay ne contient toujours pas d'images. Il reste trois façons d'obtenir la vidéo :

| Option | Ce que l'utilisateur envoie | Rendu | Effort de dev | Pour qui |
| --- | --- | --- | --- | --- |
| 1. Replay + vidéo de la partie | Le .replay et l'enregistrement de la partie (OBS, Medal, NVIDIA) | Vraies images du jeu, vue joueur avec HUD | Faible : synchroniser les événements du replay avec la vidéo, découper, monter | Recommandé pour démarrer |
| 2. Replay seul, rendu 3D maison | Le .replay uniquement | Scène reconstituée (three.js ou Babylon) avec des modèles simples faits maison, filmée sur serveur | Élevé : moteur de rendu, caméras, effets | Si l'objectif est « un replay, un clip » sans rien d'autre |
| 3. Replay seul, enregistrement guidé | Le .replay, puis les plans filmés à la main | Vraies images, caméras libres | Faible côté dev, plus de travail manuel | Pour tester l'idée vite |

Architecture minimale de l'option 1 : une page web d'envoi, un backend Python qui parse le replay (rrrocket ou subtr-actor), note les actions, aligne les horodatages sur la vidéo (horloge de match lue par OCR, comme le fait rl-clipper), puis monte le clip 9:16 avec ffmpeg, une musique libre et des sous-titres. Aucun agent, aucune connexion, aucune API Rocket League.

Pour le rendu 3D (option 2), les modèles de voitures et d'arènes doivent être faits maison : extraire ceux du jeu reste de la rétro-ingénierie interdite par les CGU, même sans but commercial.

## Questions ouvertes

- Les commandes LoadReplay, SeekReplay et ChangePOV de la Stats API fonctionnent-elles avec EAC activé, ou faut-il relancer le jeu sans EAC pour le rendu ?
- Le jeu propose-t-il nativement une sauvegarde automatique des replays depuis la fin de BakkesMod, ou le joueur doit-il sauvegarder chaque partie à la main ?
- Psyonix accepterait-il un partenariat ou une autorisation pour un usage commercial ?

## Sources

- [Rocket League Stats API](https://www.rocketleague.com/en/developer/stats-api)
- [Easy Anti-Cheat arrive sur PC (28 avril 2026)](https://www.rocketleague.com/news/easy-anti-cheat-comes-to-rocket-league-on-pc-today)
- [Fin de BakkesMod, PC Gamer](https://www.pcgamer.com/games/easy-anti-cheat-arrives-in-rocket-league-and-marks-the-end-of-the-games-most-popular-mod-the-right-time-to-bring-things-to-a-close/)
- [Match History et profils joueurs](https://www.rocketleague.com/news/introducing-rocket-league-match-history-and-player-profiles)
- [Demande d'API développeur, forums Epic](https://forums.unrealengine.com/t/request-for-access-to-rocket-league-api-for-developer-use/2591761)
- [Conditions d'utilisation Epic / Psyonix](https://legal.epicgames.com/psyonix/tou)
- [Politique de contenu de fans Epic](https://legal.epicgames.com/epicgames/fan-art-policy)
- [Politique sur les mods Rocket League](https://www.epicgames.com/help/rocket-league-c-202300000001622/a202300000015983)
- [rlapi](https://pkg.go.dev/github.com/dank/rlapi) et [psynet](https://docs.rs/crate/psynet/0.1.9/source/README.md)
- [API ballchasing.com](https://ballchasing.com/doc/api)
- [Guide replay vers MP4, DOR](https://clip.dor.gg/en/blog/rocket-league-replay-to-video)
- [Medal pour Rocket League](https://medal.tv/developer/rocket-league), [Eklipse](https://eklipse.gg/use-case/rocket-league-highlights/), [Clypse](https://clypse.ai/tools/rocket-league-clipper), [rl-clipper](https://github.com/Youssof-Kandil/rl-clipper), [rocket-viewer](https://github.com/Longi94/rocket-viewer)
