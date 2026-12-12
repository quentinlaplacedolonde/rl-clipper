"""Les quatre protocoles qui isolent la logique métier des dépendances externes.

Source : spécifications techniques, « Interfaces et protocoles > Adaptateurs internes ».
Chaque protocole a une implémentation réelle et un faux dans `tests/fakes/`.
L'implémentation est choisie au démarrage selon `config.toml`.

`StatsEvent`, `AiRequest` et `AiPlan` ne sont pas détaillés dans les specs :
leur forme exacte est à fixer (StatsEvent après le spike, AiRequest/AiPlan en phase 4).
"""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel

from rlclipper.analysis.models import MatchData


class StatsEvent(BaseModel):
    """Message entrant de la Stats API : `{"Event": "<Nom>", "Data": {...}}`."""

    event: str
    data: dict[str, Any]
    mono_ns: int  # instant de réception (time.perf_counter_ns)


class AiRequest(BaseModel):
    """Entrée de Claude Code : moments notés, durée cible, style. Jamais de vidéo.

    TODO(phase 4) : détailler les champs (type, score, horodatage, contexte du score).
    """

    moments: list[dict[str, Any]]
    target_s: float
    style: str


class AiPlan(BaseModel):
    """Sortie validée de Claude Code (schéma des specs, section « Claude Code (option) »)."""

    order: list[str]
    hook_text: str
    captions: dict[str, str]
    slowmo: list[str]


class ReplayParser(Protocol):
    name: str

    def parse(self, path: Path) -> MatchData: ...  # SubtrActorParser, RrrocketParser


class GameController(Protocol):
    async def connect(self, timeout_s: float = 5) -> None: ...

    async def load_replay(self, path: Path) -> None: ...  # attend bReplay=true dans UpdateState

    async def seek(self, t: float) -> None: ...

    async def set_speed(self, speed: float) -> None: ...

    async def set_pov(self, perspective: str, focus: str | None) -> None: ...

    async def set_hud(self, visible: bool) -> None: ...

    async def replay_clock(self) -> float: ...  # dernier Game.Elapsed/Frame reçu

    def events(self) -> AsyncIterator[StatsEvent]: ...


class Recorder(Protocol):
    async def prepare(self, out_dir: Path) -> None: ...

    async def start(self) -> float: ...  # renvoie l'instant monotone de début

    async def stop(self) -> Path: ...  # renvoie le fichier écrit


class AiPlanner(Protocol):
    async def plan(self, req: AiRequest) -> AiPlan | None: ...  # None = repli règles
