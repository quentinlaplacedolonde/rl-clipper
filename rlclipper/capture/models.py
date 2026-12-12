"""Modèles de l'étape Capture (spécifications techniques, « Modèles de données »).

`capture.json` est le format commun : si le spike échoue, un `VideoImporter`
produira le même `CaptureResult` à partir d'un enregistrement existant.
"""

from typing import Literal

from pydantic import BaseModel


class Rush(BaseModel):
    shot_index: int
    file: str  # rushes/shot_02.mkv
    status: Literal["ok", "retried", "failed"]
    offset_s: float  # décalage mesuré entre début du fichier et rec_start_t
    replay_t_at_file_start: float
    drift_s: float  # écart max observé pendant le plan
    commands: list[str]  # ids des lignes de log des commandes envoyées


class CaptureResult(BaseModel):
    job_id: str
    recorder: Literal["obs", "ffmpeg"]
    width: int
    height: int
    fps: int
    rushes: list[Rush]
