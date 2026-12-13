"""Modèles de l'étape Analyse (spécifications techniques, « Modèles de données »).

Tous les temps sont en secondes de replay (`t`) et en numéro de frame (`frame`).
Les positions sont en unités Unreal (uu, 1 uu = 1 cm).
"""

from typing import Literal

from pydantic import BaseModel


class Vec3(BaseModel):
    x: float
    y: float
    z: float


class PlayerInfo(BaseModel):
    id: str  # identifiant plateforme du replay
    name: str
    team: Literal[0, 1]
    is_tracked: bool  # joueur suivi (réglage F4)


class Touch(BaseModel):
    t: float
    frame: int
    player_id: str
    ball_pos: Vec3
    ball_speed_kmh: float
    aerial: bool


class GoalEvent(BaseModel):
    t: float
    frame: int
    scorer_id: str
    assister_id: str | None
    team: Literal[0, 1]
    speed_kmh: float
    score_after: tuple[int, int]
    clock_s: float  # chrono restant ; en prolongation, temps joué depuis son coup d'envoi
    overtime: bool


class DemoEvent(BaseModel):
    t: float
    frame: int
    attacker_id: str
    victim_id: str
    aerial: bool


class MatchData(BaseModel):
    schema_version: Literal[1] = 1
    replay_sha256: str
    arena: str
    duration_s: float
    fps: float
    frame_count: int
    players: list[PlayerInfo]
    goals: list[GoalEvent]
    touches: list[Touch]
    demos: list[DemoEvent]
    ball_track: str  # chemin vers ball.npz (t, x, y, z), une ligne par frame du fichier
    players_track: str  # chemin vers players.npz (t, ids, x, y, z), par frame du fichier
    parser: str  # ex. "subtr-actor-py 3.1.2"


UU_PER_S_TO_KMH = 0.036  # 1 uu = 1 cm, donc km/h = uu/s x 0,036
AERIAL_Z = 300.0  # voiture au-dessus de 300 uu = en l'air (specs, « Détection des actions »)
