"""Chemins du workspace %LOCALAPPDATA%\\RLClipper (cache/, jobs/, logs/, music/) et écriture
atomique.

Specs : « Formats de fichiers et configuration ». Chaque JSON porte `schema_version` et
s'écrit dans un `.tmp` puis `os.replace`, pour qu'une étape interrompue ne laisse jamais
un fichier à moitié écrit.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel

APP_DIR = "RLClipper"


def default_root() -> Path:
    """%LOCALAPPDATA%\\RLClipper sous Windows ; ~/.local/share/RLClipper ailleurs (dev, CI)."""
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / ".local" / "share"
    return base / APP_DIR


class Workspace:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or default_root()

    # Fichiers et dossiers globaux
    @property
    def config(self) -> Path:
        return self.root / "config.toml"

    @property
    def scoring(self) -> Path:
        return self.root / "scoring.yaml"

    @property
    def db(self) -> Path:
        return self.root / "rlclipper.db"

    @property
    def music_dir(self) -> Path:
        return self.root / "music"

    @property
    def cache_root(self) -> Path:
        return self.root / "cache"

    @property
    def jobs_root(self) -> Path:
        return self.root / "jobs"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def agent_log(self) -> Path:
        return self.logs_dir / "agent.log.jsonl"

    def ensure(self) -> Workspace:
        for d in (self.root, self.music_dir, self.cache_root, self.jobs_root, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)
        return self

    def cache(self, replay_sha256: str) -> ReplayCache:
        return ReplayCache(self.cache_root / _safe_name(replay_sha256))

    def job(self, job_id: str) -> JobDir:
        return JobDir(self.jobs_root / _safe_name(job_id))


class ReplayCache:
    """cache\\<sha256>\\ : match.json, ball.npz, players.npz, moments.json."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.match = path / "match.json"
        self.ball = path / "ball.npz"
        self.players = path / "players.npz"
        self.moments = path / "moments.json"


class JobDir:
    """jobs\\<job_id>\\ : un dossier par clip, chaque étape y lit et y écrit ses fichiers."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.request = path / "request.json"
        self.shots = path / "shots.json"
        self.rushes = path / "rushes"
        self.capture = path / "capture.json"
        self.ai_plan = path / "ai_plan.json"
        self.timeline = path / "timeline.json"
        self.clip = path / "clip.mp4"
        self.log = path / "job.log.jsonl"
        self.ffmpeg_log = path / "ffmpeg.log"

    def rush(self, shot_number: int) -> Path:
        """rushes/shot_01.mkv (numérotation à partir de 1, sur deux chiffres)."""
        return self.rushes / f"shot_{shot_number:02d}.mkv"


def _safe_name(name: str) -> str:
    if not name or any(c in name for c in "/\\:") or name in {".", ".."}:
        raise ValueError(f"nom de dossier invalide : {name!r}")
    return name


def write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, path)


def write_json_atomic(path: Path, data: BaseModel | dict[str, Any]) -> None:
    """Écrit un JSON de façon atomique ; refuse un objet sans `schema_version`."""
    payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    if "schema_version" not in payload:
        raise ValueError(f"{path.name} : champ schema_version manquant")
    write_text_atomic(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def read_json[M: BaseModel](path: Path, model: type[M]) -> M:
    return model.model_validate_json(path.read_text("utf-8"))
