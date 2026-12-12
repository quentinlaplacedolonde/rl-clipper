"""Configuration structlog en JSON Lines (journal global avec rotation 10 Mo x 5, journal par job).

Specs : « Journalisation ». Une ligne = un objet JSON avec `ts` (ISO 8601 UTC, ms), `mono_ns`,
`level`, `job_id`, `stage`, `source` (core, statsapi, obs, ffmpeg, ai), `event`, champs libres.

- `jobs/<id>/job.log.jsonl` reçoit tout ce qui concerne un clip (lignes avec ce `job_id`)
  tant que `job_log(...)` est ouvert ; `logs/agent.log.jsonl` reçoit le reste.
- `job_id` et `stage` viennent du contexte (`bind_job`), `source` vaut `core` par défaut.
- Ne jamais journaliser le mot de passe OBS : toute clé qui ressemble à un secret est masquée.
"""

from __future__ import annotations

import logging
import logging.handlers
import re
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from pydantic import SecretStr
from structlog.typing import EventDict, Processor, WrappedLogger

LOGGER_NAME = "rlclipper"
ROTATE_BYTES = 10 * 1024 * 1024
ROTATE_COUNT = 5
REDACTED = "***"
_SECRET_KEY = re.compile(r"pass(word)?|secret|token|api_?key", re.IGNORECASE)


def _add_clocks(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    event_dict["ts"] = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    event_dict["mono_ns"] = time.perf_counter_ns()
    return event_dict


def _defaults(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    event_dict.setdefault("job_id", None)
    event_dict.setdefault("stage", None)
    event_dict.setdefault("source", "core")
    return event_dict


def _redact_value(key: str, value: Any) -> Any:
    if isinstance(value, SecretStr) or (_SECRET_KEY.search(key) and value not in (None, "")):
        return REDACTED
    if isinstance(value, Mapping):
        return {k: _redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact_value(key, v) for v in value]
    return value


def redact_secrets(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    """Masque les secrets, y compris dans les dictionnaires imbriqués (charges utiles)."""
    return {k: _redact_value(k, v) for k, v in event_dict.items()}


SHARED_PROCESSORS: list[Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.processors.add_log_level,
    _add_clocks,
    _defaults,
    redact_secrets,
    structlog.processors.format_exc_info,
]


class _JobRouter(logging.Filter):
    """Filtre du journal global : écarte les lignes d'un job dont le journal est ouvert."""

    def __init__(self) -> None:
        super().__init__()
        self.open_jobs: set[str] = set()

    def filter(self, record: logging.LogRecord) -> bool:
        return _job_id(record) not in self.open_jobs


class _OnlyJob(logging.Filter):
    def __init__(self, job_id: str) -> None:
        super().__init__()
        self.job_id = job_id

    def filter(self, record: logging.LogRecord) -> bool:
        return _job_id(record) == self.job_id


def _job_id(record: logging.LogRecord) -> str | None:
    msg = record.msg
    return msg.get("job_id") if isinstance(msg, dict) else None


_router = _JobRouter()


def _formatter() -> structlog.stdlib.ProcessorFormatter:
    return structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        foreign_pre_chain=SHARED_PROCESSORS,
    )


def setup_logging(logs_dir: Path, level: str = "INFO") -> Path:
    """Configure structlog et le journal global. Idempotent. Renvoie le chemin du journal."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    path = logs_dir / "agent.log.jsonl"
    root = logging.getLogger(LOGGER_NAME)
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    handler = logging.handlers.RotatingFileHandler(
        path, maxBytes=ROTATE_BYTES, backupCount=ROTATE_COUNT, encoding="utf-8"
    )
    handler.setFormatter(_formatter())
    handler.addFilter(_router)
    root.addHandler(handler)
    root.setLevel(level.upper())
    root.propagate = False
    _router.open_jobs.clear()

    structlog.configure(
        processors=[*SHARED_PROCESSORS, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    return path


def get_logger(source: str = "core", **bound: Any) -> structlog.stdlib.BoundLogger:
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(LOGGER_NAME)
    return logger.bind(source=source, **bound)


@contextmanager
def bind_job(job_id: str, stage: str | None = None) -> Iterator[None]:
    """Ajoute `job_id` (et `stage`) à toutes les lignes écrites dans ce bloc."""
    ctx: dict[str, Any] = {"job_id": job_id}
    if stage is not None:
        ctx["stage"] = stage
    with structlog.contextvars.bound_contextvars(**ctx):
        yield


@contextmanager
def job_log(path: Path, job_id: str) -> Iterator[Path]:
    """Ouvre jobs/<id>/job.log.jsonl : les lignes de ce job y vont au lieu du journal global."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(_formatter())
    handler.addFilter(_OnlyJob(job_id))
    root = logging.getLogger(LOGGER_NAME)
    root.addHandler(handler)
    _router.open_jobs.add(job_id)
    try:
        yield path
    finally:
        _router.open_jobs.discard(job_id)
        root.removeHandler(handler)
        handler.close()
