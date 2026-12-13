"""Modèles de l'étape Notation (spécifications techniques, « Modèles de données »)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class MomentKind(StrEnum):
    GOAL = "goal"
    SAVE = "save"
    ASSIST = "assist"
    DEMO = "demo"
    AERIAL = "aerial"
    SHOT_SAVED = "shot_saved"


class Action(BaseModel):
    """Action détectée (sortie de detect.py, entrée de score.py).

    `ctx` porte les variables lues par les règles `when` / `per` de scoring.yaml.
    Fenêtre selon `window.anchor` : aucune = autour de `t_event` ; `goal` = autour de `goal_t`
    (passe décisive) ; `chain` = de `chain_start` - before à `chain_end` + after (aérien).
    """

    kind: MomentKind
    t_event: float  # instant clé (contact, but)
    player_id: str
    ctx: dict[str, float | bool]
    goal_t: float | None = None
    chain_start: float | None = None
    chain_end: float | None = None


class Moment(BaseModel):
    id: str  # "m03"
    kind: MomentKind
    t_event: float  # instant clé (contact, but)
    t_start: float  # fenêtre filmée
    t_end: float
    score: int  # 0..100
    label: str  # "But aérien · 112 km/h"
    reasons: list[str]  # ["base:50", "aerial:+15", "speed:+10"]
    selected: bool

    @property
    def duration(self) -> float:
        return self.t_end - self.t_start


class Shot(BaseModel):
    """Un plan à filmer."""

    moment_id: str
    seek_t: float  # t_start - marge (pre_roll_s, 1 s)
    rec_start_t: float
    rec_end_t: float
    pov: Literal["player"]  # spike : ni ballcam ni caméra libre pilotable (F12 réduite)
    focus_player: str | None
    speed: float = 1.0  # 0.5 pour un ralenti


class ShotList(BaseModel):
    job_id: str
    replay_path: str
    shots: list[Shot]
