"""Constantes de la Stats API Rocket League.

Seuls les noms ci-dessous viennent de la documentation officielle
(https://www.rocketleague.com/en/developer/stats-api), tels que repris dans les specs.
Tout ce qui est marqué TODO(spike) est INCONNU : ne pas deviner, le spike le relève.
"""

from typing import Final

# Ports par défaut (section [TAGame.MatchStatsExporter_TA] du fichier ini)
TCP_PORT_DEFAULT: Final = 49123  # option `Port`
WEB_PORT_DEFAULT: Final = 49124  # option `WebPort`, utilisé par l'agent
INI_SECTION: Final = "TAGame.MatchStatsExporter_TA"
INI_FILES: Final = ("TAStatsAPI.ini", "DefaultStatsAPI.ini")  # dans <jeu>\TAGame\Config\
PACKET_SEND_RATE_AGENT: Final = 30  # 120 max

# Événements entrants : {"Event": "<Nom>", "Data": {...}}
EVT_UPDATE_STATE: Final = "UpdateState"  # champs utilisés : Game.bReplay, Game.Frame,
#                                          Game.Elapsed, Game.TimeSeconds, Game.Ball
EVT_GOAL_SCORED: Final = "GoalScored"
EVT_BALL_HIT: Final = "BallHit"
EVT_REPLAY_CREATED: Final = "ReplayCreated"

# Commandes sortantes : {"Command": "<Nom>", "Data": {...}}
CMD_LOAD_REPLAY: Final = "LoadReplay"  # {"Path": "C:\\...\\Demos\\X.replay"}
CMD_SEEK_REPLAY: Final = "SeekReplay"  # {"Frame": 4210} (repli {"TimeSeconds": ...})
CMD_SET_GAME_SPEED: Final = "SetGameSpeed"  # {"Speed": 0.5}
CMD_CHANGE_POV: Final = "ChangePOV"  # {"Focus": "<joueur>", "Perspective": "<vue>"}
CMD_SET_HUD_VISIBILITY: Final = "SetHUDVisibility"  # {"bVisible": false}
CMD_SET_MATCH_PAUSED: Final = "SetMatchPaused"  # {"bPaused": true}

# Observé au spike (12/12/2026) : valeurs de ChangePOV.Perspective acceptées, avec le nom de la
# vue dans le menu du replay (jeu en français). « Réalisateur » : nom interne non trouvé.
# Refusées : Default, BallCam, Player, Director, Directors, DirectorCam, FreeCam, Free, Auto, Car...
PERSPECTIVE_VALUES: Final[dict[str, str]] = {
    "PlayerView": "Vue du joueur",
    "AutoCam": "Caméra Auto",
    "Fly": "Vol",
    "SoftAttach": "Fixation souple",
    "HardAttach": "Fixation dur",
}

# Correspondance avec Shot.pov. Pas de ballcam parmi les vues du replay ; `{"Focus": n}` seul
# remet la vue joueur sur le joueur n. La caméra « Vol » existe mais aucune commande ne règle
# sa position ni son angle : caméra libre non pilotable.
PERSPECTIVES: Final[dict[str, str | None]] = {
    "player": "PlayerView",
    "ballcam": None,
    "free": "Fly",
}

# Observé au spike (12/12/2026) : Focus = entier, le `Shortcut` du joueur
# (UpdateState.Players[].Shortcut, Game.Target.Shortcut). Une chaîne fait perdre la cible.
FOCUS_FORMAT: Final[str | None] = "shortcut:int"

# Observé au spike : Game.Frame = numéro de frame du fichier lu par subtr-actor (identique),
# Game.Elapsed = temps de la frame (± 0,03 s), Game.TimeSeconds = chrono restant.
# SeekReplay {"Frame": n} marche ; {"TimeSeconds": x} a un sens inconnu : ne pas l'utiliser.
SEEK_BY_FRAME_EXACT: Final[bool | None] = True

# Observé au spike (EAC actif, version Epic) : LoadReplay, SeekReplay (Frame), SetGameSpeed,
# SetMatchPaused, ChangePOV (Focus), SetHUDVisibility acceptés. Le HUD masqué laisse la
# barre de contrôle du replay, la jauge de boost et les pseudos au-dessus des voitures :
# la touche H du jeu masque tout (étape manuelle, aucune commande ne le fait).
WORKS_WITH_EAC: Final[bool | None] = True

# Observé au spike : le jeu ré-analyse `Data` sans les échappements JSON. Une chaîne ne doit
# donc contenir aucune barre inverse : chemins avec des barres obliques (C:/Users/...).
PATH_SEPARATOR: Final = "/"

# Observé au spike : le WebSocket du jeu ne répond pas aux pings (connexion coupée sinon).
WS_PING_INTERVAL: Final = None

# Observé au spike : `Data` des événements entrants est une chaîne JSON à décoder à nouveau.
EVENT_DATA_IS_JSON_STRING: Final = True

# Mesuré au spike (jour 4, 10 plans) : après un SeekReplay, le replay cale ~0,4 s puis
# rattrape ; ensuite horloge replay = horloge PC (pente 1,000, résidu <= 2 ms).
# Les mesures d'horloge prises avant ce délai sont à ignorer.
SEEK_SETTLE_S: Final = 0.5

# Mesuré au spike (ffmpeg ddagrab + h264_nvenc, RTX 3050) : l'image filmée retarde de ~0,34 s
# sur l'instant prédit par l'horloge replay à la 1re image annoncée par `-progress`.
# À soustraire de l'offset (temps replay à la 1re image) avant de couper.
CAPTURE_LAG_S: Final = 0.34

# Observé au spike : en lecture de replay, le ralenti de but automatique est sauté.
# ~3 s après GoalScored arrivent GoalReplayStart puis GoalReplayEnd (50 ms) et Elapsed
# bondit de ~8,7 s : un plan doit finir avant ce saut.
GOAL_REPLAY_JUMP_AFTER_S: Final = 3.0
