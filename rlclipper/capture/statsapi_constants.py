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

# TODO(spike, jour 3) : valeurs acceptées par ChangePOV.Perspective.
# Correspondance avec Shot.pov ("player" | "ballcam" | "free") à remplir.
PERSPECTIVES: Final[dict[str, str | None]] = {
    "player": None,
    "ballcam": None,
    "free": None,  # peut ne pas exister : caméra libre pilotable non confirmée
}

# TODO(spike, jour 3) : format de ChangePOV.Focus (pseudo ? id plateforme ? index ?).
FOCUS_FORMAT: Final[str | None] = None

# TODO(spike, jour 2) : SeekReplay par Frame est-il exact par rapport aux frames de subtr-actor-py ?
SEEK_BY_FRAME_EXACT: Final[bool | None] = None

# TODO(spike, jour 2) : les commandes de replay marchent-elles avec EAC actif ?
WORKS_WITH_EAC: Final[bool | None] = None
