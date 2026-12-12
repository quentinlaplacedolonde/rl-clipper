"""Journaux JSON Lines : format, routage global / job, rotation, secrets masqués."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from rlclipper.logs import setup as logs
from rlclipper.logs.setup import bind_job, get_logger, job_log, setup_logging


@pytest.fixture
def agent_log(tmp_path: Path) -> Iterator[Path]:
    path = setup_logging(tmp_path / "logs")
    yield path
    for h in list(logging.getLogger(logs.LOGGER_NAME).handlers):
        h.close()
        logging.getLogger(logs.LOGGER_NAME).removeHandler(h)


def lines(path: Path) -> list[dict[str, Any]]:
    for h in logging.getLogger(logs.LOGGER_NAME).handlers:
        h.flush()
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]


def test_line_has_required_fields(agent_log: Path) -> None:
    get_logger().info("agent_started", version="0.0.1")
    (line,) = lines(agent_log)
    assert line["event"] == "agent_started"
    assert line["level"] == "info"
    assert line["source"] == "core"
    assert line["job_id"] is None
    assert line["stage"] is None
    assert line["version"] == "0.0.1"
    assert isinstance(line["mono_ns"], int)
    assert line["ts"].endswith("Z")
    assert len(line["ts"]) == len("2026-12-12T10:00:00.000Z")


def test_source_and_context(agent_log: Path) -> None:
    with bind_job("j1", stage="capture"):
        get_logger("statsapi").info("command_sent", command="SeekReplay")
    (line,) = lines(agent_log)
    assert (line["job_id"], line["stage"], line["source"]) == ("j1", "capture", "statsapi")


def test_job_lines_go_to_job_log(agent_log: Path, tmp_path: Path) -> None:
    job_path = tmp_path / "jobs" / "j1" / "job.log.jsonl"
    with job_log(job_path, "j1"):
        with bind_job("j1", stage="analyze"):
            get_logger().info("in_job")
        get_logger().info("outside_job")
        with bind_job("j2"):
            get_logger().info("other_job")
    with bind_job("j1"):
        get_logger().info("after_close")
    assert [x["event"] for x in lines(job_path)] == ["in_job"]
    assert [x["event"] for x in lines(agent_log)] == ["outside_job", "other_job", "after_close"]


def test_secrets_are_masked(agent_log: Path) -> None:
    get_logger("obs").info(
        "obs_connect",
        password="s3cret",
        cfg={"obs": {"password": "s3cret", "url": "ws://127.0.0.1:4455"}},
        secret_obj=SecretStr("s3cret"),
        token="",
    )
    raw = agent_log.read_text("utf-8")
    assert "s3cret" not in raw
    (line,) = lines(agent_log)
    assert line["password"] == "***"
    assert line["cfg"]["obs"] == {"password": "***", "url": "ws://127.0.0.1:4455"}
    assert line["secret_obj"] == "***"
    assert line["token"] == ""


def test_exception_is_logged(agent_log: Path) -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        get_logger().exception("unexpected")
    (line,) = lines(agent_log)
    assert line["level"] == "error"
    assert "RuntimeError: boom" in line["exception"]


def test_level_filter(tmp_path: Path) -> None:
    path = setup_logging(tmp_path / "logs", level="warning")
    get_logger().info("hidden")
    get_logger().warning("shown")
    assert [x["event"] for x in lines(path)] == ["shown"]


def test_rotation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logs, "ROTATE_BYTES", 2000)
    path = setup_logging(tmp_path / "logs")
    for i in range(100):
        get_logger().info("filler", i=i, pad="x" * 50)
    assert (tmp_path / "logs" / "agent.log.jsonl.1").exists()
    assert not (tmp_path / "logs" / "agent.log.jsonl.6").exists()
    assert lines(path)
